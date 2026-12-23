"""Session state machine, run registry, and recent-run discovery."""

from __future__ import annotations

import json
import math
import numbers
import re
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any

from ...engine import registry
from .content_loader import normalize_content_dirs
from .limits import (
    DEFAULT_IDLE_TTL,
    DEFAULT_SESSION_TTL,
    MAX_FRAMES,
    MAX_DT,
    MAX_SEED,
    MAX_SESSIONS,
    MAX_STEPS,
    coerce_frame_stride,
    compute_total_frames,
    parse_demo_fps,
    resolve_demo_fps,
    validate_run_size,
)
from .worker import SimulationError, SimulationWorker

RUN_DOWNLOAD_FILES = ("run.json", "observables.json", "trajectory.pdb", "run.log")
MAX_BROWSE_ENTRIES = 500
MAX_BROWSE_PATH_LEN = 4096
_SUMMARY_NUMERIC_FIELDS = (
    "energy_initial",
    "energy_final",
    "energy_drift_percent",
    "temperature_mean",
    "temperature_final",
    "box_initial",
    "box_final",
)
_RUN_NUMERIC_FIELDS = (
    "steps",
    "total_steps",
    "completed_steps",
    "n_frames",
    "n_samples",
    "dt",
    "seed",
)
_FRAME_CACHE_MAX_ENTRIES = 4
_FRAME_CACHE_MAX_BYTES = 8_000_000


class SessionError(Exception):
    """Error raised by session/run operations; carries an HTTP status hint."""

    status_code = 400

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = str(detail)
        if status_code is not None:
            self.status_code = status_code


class InvalidRequest(SessionError):
    status_code = 400


class SessionNotFound(SessionError):
    status_code = 404


class ScenarioNotFound(SessionError):
    status_code = 404


class RunNotFound(SessionError):
    status_code = 404


class FrameNotFound(SessionError):
    status_code = 404


class PathForbidden(SessionError):
    status_code = 403


def _iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _safe_name(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text)).strip("._")
    if not cleaned:
        return "scenario"
    if len(cleaned) > 80:
        cleaned = cleaned[:80].rstrip("._") or "scenario"
    return cleaned


def _scenario_id(scenario: Any) -> str:
    sid = getattr(scenario, "id", None)
    if sid:
        return str(sid)
    try:
        return str(scenario.to_public_dict().get("id", ""))
    except Exception:
        return ""


def _scenario_id_from_run(data: dict[str, Any], fallback: str) -> str:
    nested = data.get("scenario")
    nested_id = nested.get("id") if isinstance(nested, dict) else None
    value = (
        data.get("scenario_id")
        or nested_id
        or data.get("scenarioId")
        or data.get("id")
        or fallback
    )
    if isinstance(value, (dict, list)):
        return str(fallback)
    return str(value)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return None


def _parse_timestamp(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _dir_has_run(directory: Path) -> bool:
    """True only for a regular, non-symlink ``run.json`` inside *directory*."""
    try:
        run_json = directory / "run.json"
        if run_json.is_symlink():
            return False
        return run_json.is_file()
    except (OSError, ValueError, RuntimeError):
        return False


def _sanitize_json(value: Any) -> Any:
    """Return a strict-JSON-safe copy: non-finite floats become None."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    if isinstance(value, dict):
        return {str(key): _sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(item) for item in value]
    return str(value)


def _as_text(value: Any, default: str = "") -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, numbers.Real):
        numeric = float(value)
        if not math.isfinite(numeric):
            return default
        return str(value)
    if isinstance(value, (list, dict)):
        return default
    return str(value)


def _as_number(value: Any) -> int | float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        numeric = float(value)
        return numeric if math.isfinite(numeric) else None
    return None


def _sanitize_checks(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    checks: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        label = _as_text(item.get("label"), "自检项") or "自检项"
        passed_raw = item.get("passed")
        if isinstance(passed_raw, str):
            passed = passed_raw.strip().lower() in ("true", "1", "yes", "pass", "passed")
        else:
            passed = bool(passed_raw)
        check: dict[str, Any] = {"label": label, "passed": passed}
        value_num = _as_number(item.get("value"))
        if value_num is not None:
            check["value"] = value_num
        description = item.get("description")
        if description is not None:
            check["description"] = _as_text(description, "")
        checks.append(check)
    return checks


def _sanitize_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    summary: dict[str, Any] = {}
    for key, item in value.items():
        name = str(key)
        if name in _SUMMARY_NUMERIC_FIELDS:
            numeric = _as_number(item)
            if numeric is not None:
                summary[name] = numeric
        elif name == "checks":
            summary["checks"] = _sanitize_checks(item)
        else:
            summary[name] = _sanitize_json(item)
    return summary


def _sanitize_run_record(data: dict[str, Any], run_id: str) -> dict[str, Any]:
    record = _sanitize_json(data)
    if not isinstance(record, dict):
        record = {}
    else:
        record = dict(record)
    scenario_id = _scenario_id_from_run(record, run_id)
    record["run_id"] = run_id
    record["scenario_id"] = scenario_id
    title = _as_text(record.get("title"), "")
    record["title"] = title or scenario_id
    record["status"] = _as_text(record.get("status"), "finished") or "finished"
    for key in ("started_at", "finished_at", "created_at"):
        if key not in record:
            continue
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            continue
        numeric = _as_number(value)
        if numeric is not None:
            record[key] = str(numeric)
        else:
            record.pop(key, None)
    for key in _RUN_NUMERIC_FIELDS:
        if key not in record:
            continue
        numeric = _as_number(record.get(key))
        if numeric is None:
            record.pop(key, None)
        else:
            record[key] = numeric
    summary = _sanitize_summary(record.get("summary"))
    record["summary"] = summary
    checks = _sanitize_checks(record.get("checks"))
    if not checks:
        checks = summary.get("checks") if isinstance(summary.get("checks"), list) else []
    record["checks"] = checks
    if "scenario" in record:
        scenario_value = record.get("scenario")
        if isinstance(scenario_value, dict):
            sanitized_scenario = _sanitize_json(scenario_value)
            if isinstance(sanitized_scenario, dict):
                record["scenario"] = sanitized_scenario
            else:
                record.pop("scenario", None)
        else:
            record.pop("scenario", None)
    if "total_steps" not in record and "steps" in record:
        record["total_steps"] = record["steps"]
    return record


def _extract_observables_payload(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("observables", "samples", "data", "records"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
        return [payload] if payload else []
    return []


def parse_pdb_frames(text: str) -> list[str]:
    """Split a concatenated PDB trajectory into frame strings."""
    if not text.strip():
        return []
    frames: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        current.append(line)
        if line.strip() == "ENDMDL":
            frames.append("\n".join(current) + "\n")
            current = []
    if any(line.strip() for line in current):
        frames.append("\n".join(current) + "\n")
    return frames


class WebSession:
    """A single web session wrapping a :class:`SimulationWorker`."""

    def __init__(
        self,
        session_id: str,
        scenario: Any,
        *,
        overrides: dict[str, Any] | None = None,
        steps: int | None = None,
        dt: float | None = None,
        seed: int | None = None,
        demo_fps: Any = None,
        frame_stride: int | None = None,
        runs_dir: Path | None = None,
        run_id_factory: Any = None,
        on_finished: Any = None,
    ) -> None:
        self.session_id = session_id
        self.scenario = scenario
        self.scenario_id = _scenario_id(scenario)
        self.created_at = _iso_now()
        self.created_ts = time.monotonic()
        self.last_access_ts = self.created_ts
        self.worker = SimulationWorker(
            scenario,
            overrides=overrides,
            steps=steps,
            dt=dt,
            seed=seed,
            demo_fps=demo_fps,
            frame_stride=frame_stride,
            runs_dir=runs_dir,
            run_id_factory=run_id_factory,
            on_finished=on_finished,
            session_id=session_id,
        )

    def state(self, since_sample: int = 0, since_log: int = 0) -> dict[str, Any]:
        payload = self.worker.state(since_sample=since_sample, since_log=since_log)
        return {"session_id": self.session_id, **payload}


class SessionManager:
    """Thread-safe cache of live sessions plus the run path registry."""

    def __init__(
        self,
        content_dirs: Any = None,
        runs_dir: Path | str | None = None,
        root: Path | str | None = None,
        *,
        max_sessions: int = MAX_SESSIONS,
        session_ttl: float = DEFAULT_SESSION_TTL,
        idle_ttl: float = DEFAULT_IDLE_TTL,
    ) -> None:
        self.content_dirs = normalize_content_dirs(content_dirs)
        self.runs_dir = Path(runs_dir).expanduser().resolve() if runs_dir else (Path.cwd() / "die_runs").resolve()
        raw_root = str(root).strip() if root is not None else ""
        self.root: Path | None = Path(raw_root).expanduser().resolve() if raw_root else None
        self.max_sessions = max(1, int(max_sessions))
        self.session_ttl = float(session_ttl) if session_ttl is not None else DEFAULT_SESSION_TTL
        self.idle_ttl = float(idle_ttl) if idle_ttl is not None else DEFAULT_IDLE_TTL
        self._lock = threading.RLock()
        self._sessions: dict[str, WebSession] = {}
        self._session_seq = 0
        self._run_paths: dict[str, Path] = {}
        self._reserved_run_ids: set[str] = set()
        self._frame_cache: OrderedDict[tuple[str, int, int], tuple[list[str], int]] = OrderedDict()
        self._frame_cache_bytes = 0

    # -- scenario / parameter validation ----------------------------------
    def _load_scenario(self, scenario_id: str) -> Any:
        try:
            return registry.load_scenario(scenario_id, extra_content_dirs=self.content_dirs)
        except Exception as exc:
            message = str(exc) or f"unknown scenario: {scenario_id}"
            raise ScenarioNotFound(f"unknown scenario '{scenario_id}': {message}") from None

    @staticmethod
    def _known_parameter_keys(scenario: Any) -> set[str] | None:
        params = getattr(scenario, "parameters", None)
        if params is None:
            try:
                params = scenario.to_public_dict().get("parameters")
            except Exception:
                params = None
        if params is None:
            return None
        keys: set[str] = set()
        for param in params:
            if isinstance(param, dict):
                key = param.get("key")
            else:
                key = getattr(param, "key", None)
            if key is not None:
                keys.add(str(key))
        return keys

    @classmethod
    def _validate_parameters(cls, scenario: Any, parameters: Any) -> dict[str, Any] | None:
        if parameters is None:
            return None
        if not isinstance(parameters, dict):
            raise InvalidRequest("parameters must be an object mapping parameter keys to values")
        if not parameters:
            return None
        known = cls._known_parameter_keys(scenario)
        cleaned: dict[str, Any] = {}
        for key, value in parameters.items():
            if not isinstance(key, str) or not key.strip():
                raise InvalidRequest("parameter keys must be non-empty strings")
            if known is not None and key not in known:
                raise InvalidRequest(f"unknown parameter: {key}")
            if isinstance(value, (dict, list)):
                raise InvalidRequest(f"parameter '{key}' must be a scalar value")
            if isinstance(value, float) and not math.isfinite(value):
                raise InvalidRequest(f"parameter '{key}' must be a finite number")
            cleaned[key] = value
        return cleaned

    @staticmethod
    def _validate_steps(steps: Any) -> int | None:
        if steps is None:
            return None
        if isinstance(steps, bool) or not isinstance(steps, int):
            raise InvalidRequest("steps must be an integer")
        if steps < 1 or steps > MAX_STEPS:
            raise InvalidRequest(f"steps must be an integer between 1 and {MAX_STEPS:,}")
        return steps

    @staticmethod
    def _validate_seed(seed: Any) -> int | None:
        if seed is None:
            return None
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise InvalidRequest("seed must be an integer")
        if seed < 0 or seed > MAX_SEED:
            raise InvalidRequest(f"seed must be an integer between 0 and {MAX_SEED}")
        return seed

    @staticmethod
    def _validate_dt(dt: Any) -> float | None:
        if dt is None:
            return None
        if isinstance(dt, bool) or not isinstance(dt, (int, float)):
            raise InvalidRequest("dt must be a number")
        value = float(dt)
        if not math.isfinite(value) or value <= 0:
            raise InvalidRequest("dt must be a positive finite number")
        if value > MAX_DT:
            raise InvalidRequest(f"dt must be no greater than {MAX_DT:g} ps")
        return value

    @staticmethod
    def _validate_frame_stride(frame_stride: Any) -> int | None:
        if frame_stride is None:
            return None
        if isinstance(frame_stride, bool) or not isinstance(frame_stride, int):
            raise InvalidRequest("frame_stride must be an integer")
        if frame_stride < 1 or frame_stride > MAX_STEPS:
            raise InvalidRequest(
                f"frame_stride must be an integer between 1 and {MAX_STEPS:,}"
            )
        return frame_stride

    # -- run ids -----------------------------------------------------------
    def _allocate_run_id(self, scenario_id: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{_safe_name(scenario_id)}"
        with self._lock:
            candidate = base
            suffix = 2
            while (
                candidate in self._reserved_run_ids
                or candidate in self._run_paths
                or (self.runs_dir / candidate).exists()
            ):
                candidate = f"{base}-{suffix}"
                suffix += 1
            self._reserved_run_ids.add(candidate)
            return candidate

    def _on_finished(self, run_id: str | None, run_path: Path | None) -> None:
        if run_id and run_path is not None:
            with self._lock:
                self._run_paths[run_id] = Path(run_path)

    def register_run(self, run_dir: Path) -> str:
        try:
            run_dir = Path(run_dir).resolve()
        except (OSError, ValueError, RuntimeError):
            raise InvalidRequest("invalid path") from None
        with self._lock:
            for existing_id, existing_path in self._run_paths.items():
                if existing_path == run_dir:
                    return existing_id
            base = _safe_name(run_dir.name)
            in_runs_dir = run_dir.parent == self.runs_dir
            candidate = base
            suffix = 2
            while True:
                mapped = self._run_paths.get(candidate)
                conflict = mapped is not None and mapped != run_dir
                if not conflict:
                    other = self.runs_dir / candidate
                    if (not in_runs_dir or candidate != base) and other.exists():
                        try:
                            other_resolved = other.resolve()
                        except (OSError, ValueError, RuntimeError):
                            other_resolved = other
                        if other_resolved != run_dir:
                            conflict = True
                if not conflict:
                    break
                candidate = f"{base}-{suffix}"
                suffix += 1
            self._run_paths[candidate] = run_dir
            return candidate

    # -- sessions ----------------------------------------------------------
    def create(
        self,
        scenario_id: Any,
        *,
        parameters: Any = None,
        steps: Any = None,
        seed: Any = None,
        dt: Any = None,
        demo_fps: Any = None,
        frame_stride: Any = None,
    ) -> WebSession:
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise InvalidRequest("scenario_id must be a non-empty string")
        self.cleanup_expired()
        scenario = self._load_scenario(scenario_id.strip())
        overrides = self._validate_parameters(scenario, parameters)
        steps_value = self._validate_steps(steps)
        seed_value = self._validate_seed(seed)
        dt_value = self._validate_dt(dt)
        frame_stride_value = self._validate_frame_stride(frame_stride)
        run_defaults = getattr(scenario, "run", None)
        if not isinstance(run_defaults, dict):
            try:
                run_defaults = scenario.to_public_dict().get("run", {})
            except Exception:
                run_defaults = {}
        if not isinstance(run_defaults, dict):
            run_defaults = {}
        try:
            demo_fps_value = resolve_demo_fps(demo_fps, run_defaults)
        except ValueError as exc:
            raise InvalidRequest(str(exc)) from None
        if frame_stride_value is None:
            frame_stride = coerce_frame_stride(run_defaults.get("frame_stride"), 1)
        else:
            frame_stride = frame_stride_value
        total_steps = steps_value if steps_value is not None else run_defaults.get("steps", 1)
        try:
            total_steps_int = int(total_steps)
        except (TypeError, ValueError):
            raise InvalidRequest("scenario steps must be a positive integer") from None
        if total_steps_int < 1:
            raise InvalidRequest("scenario steps must be a positive integer")
        total_frames = compute_total_frames(total_steps_int, frame_stride)
        if total_frames > MAX_FRAMES:
            raise InvalidRequest(
                f"steps={total_steps_int} would generate {total_frames} frames "
                f"(limit {MAX_FRAMES:,}); increase frame_stride or reduce steps"
            )
        try:
            validate_run_size(
                total_steps_int,
                frame_stride,
                frame_stride,
            )
        except ValueError as exc:
            raise InvalidRequest(str(exc)) from None
        session_id = secrets.token_hex(8)
        try:
            session = WebSession(
                session_id,
                scenario,
                overrides=overrides,
                steps=steps_value,
                dt=dt_value,
                seed=seed_value,
                demo_fps=demo_fps_value,
                frame_stride=frame_stride,
                runs_dir=self.runs_dir,
                run_id_factory=self._allocate_run_id,
                on_finished=self._on_finished,
            )
        except SessionError:
            raise
        except Exception as exc:
            raise InvalidRequest(f"invalid session parameters: {exc}") from None
        with self._lock:
            self._session_seq += 1
            session.seq = self._session_seq
            session.created_ts = time.monotonic()
            session.last_access_ts = session.created_ts
            self._sessions[session_id] = session
        self._prune_sessions(protect=session_id)
        self.cleanup_expired()
        return session

    def _prune_sessions(self, protect: str | None = None) -> None:
        while True:
            with self._lock:
                if len(self._sessions) <= self.max_sessions:
                    return
                snapshot = list(self._sessions.values())
            info: list[tuple[WebSession, str, int, float]] = []
            for session in snapshot:
                try:
                    status = session.worker.status
                except Exception:
                    status = "error"
                info.append(
                    (
                        session,
                        status,
                        int(getattr(session, "seq", 0)),
                        float(getattr(session, "last_access_ts", 0.0)),
                    )
                )
            terminal_statuses = ("finished", "error", "cancelled")
            terminal = sorted(
                (item for item in info if item[1] in terminal_statuses),
                key=lambda item: item[2],
            )
            active = sorted(
                (item for item in info if item[1] not in terminal_statuses),
                key=lambda item: (item[0].session_id == protect, item[3], item[2]),
            )
            removed = 0
            for session, _status, _seq, _last in terminal + active:
                with self._lock:
                    if len(self._sessions) <= self.max_sessions:
                        break
                    if self._sessions.get(session.session_id) is session:
                        self._sessions.pop(session.session_id, None)
                        removed += 1
                try:
                    session.worker.close()
                except Exception:
                    pass
            if removed == 0:
                return

    def cleanup_expired(self, *, now: float | None = None) -> int:
        """Close and remove sessions past their absolute TTL or idle TTL."""
        current = time.monotonic() if now is None else now
        victims: list[WebSession] = []
        with self._lock:
            for session_id, session in list(self._sessions.items()):
                created = float(getattr(session, "created_ts", current))
                last = float(getattr(session, "last_access_ts", created))
                expired = False
                if self.session_ttl > 0 and current - created > self.session_ttl:
                    expired = True
                elif self.idle_ttl > 0 and current - last > self.idle_ttl:
                    expired = True
                if expired:
                    if self._sessions.get(session_id) is session:
                        self._sessions.pop(session_id, None)
                        victims.append(session)
        for session in victims:
            try:
                session.worker.close()
            except Exception:
                pass
        return len(victims)

    def get(self, session_id: str) -> WebSession:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise SessionNotFound(f"session not found: {session_id}")
        return session

    def has_session(self, session_id: str) -> bool:
        with self._lock:
            return session_id in self._sessions

    def _touch(self, session: WebSession) -> None:
        with self._lock:
            session.last_access_ts = time.monotonic()

    def state(self, session_id: str, since_sample: int = 0, since_log: int = 0) -> dict[str, Any]:
        self.cleanup_expired()
        session = self.get(session_id)
        self._touch(session)
        return session.state(since_sample=since_sample, since_log=since_log)

    def control(self, session_id: str, action: Any, *, fps: Any = None) -> None:
        self.cleanup_expired()
        session = self.get(session_id)
        self._touch(session)
        if not isinstance(action, str) or not action.strip():
            raise InvalidRequest("action must be a non-empty string")
        action = action.strip()
        if action == "set_fps":
            try:
                parsed_fps = parse_demo_fps(fps)
            except ValueError as exc:
                raise InvalidRequest(str(exc)) from None
            try:
                session.worker.set_fps(parsed_fps)
            except SimulationError as exc:
                raise InvalidRequest(str(exc)) from None
            except Exception as exc:
                raise InvalidRequest(f"action 'set_fps' failed: {exc}") from None
            return
        handlers = {
            "start": session.worker.start,
            "pause": session.worker.pause,
            "resume": session.worker.resume,
            "step": session.worker.step,
            "reset": session.worker.reset,
            "stop": session.worker.stop,
        }
        handler = handlers.get(action)
        if handler is None:
            raise InvalidRequest(
                f"unknown action: {action} "
                "(expected start, pause, resume, step, reset, stop, or set_fps)"
            )
        try:
            handler()
        except SessionError:
            raise
        except SimulationError as exc:
            raise InvalidRequest(str(exc)) from None
        except Exception as exc:
            raise InvalidRequest(f"action '{action}' failed: {exc}") from None

    def session_frame(self, session_id: str, index: int) -> str:
        self.cleanup_expired()
        session = self.get(session_id)
        self._touch(session)
        if index < 0:
            raise FrameNotFound("frame index out of range")
        try:
            return session.worker.frame(index)
        except IndexError:
            raise FrameNotFound("frame index out of range") from None

    def close_session(self, session_id: str) -> bool:
        """Close a session (idempotent): stop its worker and release its data."""
        if not isinstance(session_id, str) or not session_id:
            return False
        self.cleanup_expired()
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        try:
            session.worker.close()
        except Exception:
            pass
        return True

    # -- runs --------------------------------------------------------------
    def _allowed_run_root(self, run_dir: Path) -> Path | None:
        if self.root is None:
            return None
        try:
            resolved_dir = run_dir.resolve()
        except (OSError, ValueError, RuntimeError):
            return self.root
        if _is_within(resolved_dir, self.runs_dir):
            return self.runs_dir
        return self.root

    def _archive_file(self, run_dir: Path, name: str, *, must_exist: bool = True) -> Path:
        path = run_dir / name
        try:
            if path.is_symlink():
                raise PathForbidden("run archive files must not be symbolic links")
        except (OSError, ValueError, RuntimeError):
            raise PathForbidden("run archive file could not be resolved") from None
        allowed = self._allowed_run_root(run_dir)
        if allowed is not None:
            try:
                resolved = path.resolve()
            except (OSError, ValueError, RuntimeError):
                raise PathForbidden("run archive file could not be resolved") from None
            if not _is_within(resolved, allowed):
                raise PathForbidden("run archive file resolves outside the allowed directory")
        if must_exist and not path.is_file():
            raise RunNotFound(f"file not found: {name}")
        return path

    def _validate_run_archive(self, run_dir: Path) -> None:
        for name in RUN_DOWNLOAD_FILES:
            self._archive_file(run_dir, name, must_exist=False)

    def load_run(self, raw_path: Any, *, loopback: bool = True) -> str:
        if not isinstance(raw_path, (str, Path)):
            raise InvalidRequest("path must be a non-empty string")
        raw = str(raw_path).strip()
        if not raw:
            raise InvalidRequest("path must be a non-empty string")
        try:
            candidate = Path(raw).expanduser()
            resolved = candidate.resolve()
        except (OSError, ValueError, RuntimeError):
            raise InvalidRequest("invalid path") from None
        if self.root is not None:
            if not _is_within(resolved, self.root):
                raise PathForbidden("path is outside the allowed root directory")
        elif not loopback:
            raise PathForbidden(
                "unrestricted run loading is only available on loopback; set --root to a directory"
            )
        if not resolved.exists():
            raise InvalidRequest("run path not found")
        if resolved.is_file():
            if resolved.name != "run.json":
                raise InvalidRequest("path must point to a run directory or run.json")
            run_dir = resolved.parent
        elif resolved.is_dir():
            run_dir = resolved
        else:
            raise InvalidRequest("path must point to a run directory or run.json")
        # Reject symlinked archive files and ensure every read path stays confined.
        self._validate_run_archive(run_dir)
        run_json = run_dir / "run.json"
        if not run_json.is_file():
            raise InvalidRequest("run.json not found at path")
        data = _read_json(run_json)
        if not isinstance(data, dict):
            raise InvalidRequest("invalid run.json")
        return self.register_run(run_dir)

    def _default_browse_dir(self) -> Path:
        candidates: list[Path] = []
        if self.root is None:
            candidates.append(self.runs_dir)
            try:
                candidates.append(Path.cwd())
            except (OSError, ValueError, RuntimeError):
                pass
            try:
                candidates.append(Path.home())
            except (OSError, ValueError, RuntimeError):
                pass
        else:
            if _is_within(self.runs_dir, self.root):
                candidates.append(self.runs_dir)
            candidates.append(self.root)
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except (OSError, ValueError, RuntimeError):
                continue
            if self.root is not None and not _is_within(resolved, self.root):
                continue
            try:
                if resolved.is_dir():
                    return resolved
            except (OSError, ValueError, RuntimeError):
                continue
        raise InvalidRequest("no browsable directory found")

    def browse_runs(self, raw_path: Any = None, *, loopback: bool = True) -> dict[str, Any]:
        """Browse directories for the run-path picker with load_run confinement."""
        if self.root is None and not loopback:
            raise PathForbidden("server browsing requires --root on non-loopback")
        if raw_path is None:
            raw = ""
        elif isinstance(raw_path, (str, Path)):
            raw = str(raw_path).strip()
            if len(raw) > MAX_BROWSE_PATH_LEN:
                raise InvalidRequest("path is too long")
        else:
            raise InvalidRequest("path must be a string")

        if not raw:
            current = self._default_browse_dir()
        else:
            try:
                resolved = Path(raw).expanduser().resolve()
            except (OSError, ValueError, RuntimeError):
                raise InvalidRequest("invalid path") from None
            if self.root is not None and not _is_within(resolved, self.root):
                raise PathForbidden("path is outside the allowed root directory")
            try:
                if resolved.is_file():
                    if resolved.name != "run.json":
                        raise InvalidRequest("path must point to a directory or run.json")
                    current = resolved.parent
                elif resolved.is_dir():
                    current = resolved
                else:
                    raise InvalidRequest("directory not found")
            except InvalidRequest:
                raise
            except (OSError, ValueError, RuntimeError):
                raise InvalidRequest("invalid path") from None
            if self.root is not None:
                try:
                    current = current.resolve()
                except (OSError, ValueError, RuntimeError):
                    raise InvalidRequest("invalid path") from None
                if not _is_within(current, self.root):
                    raise PathForbidden("path is outside the allowed root directory")
            try:
                if not current.is_dir():
                    raise InvalidRequest("directory not found")
            except InvalidRequest:
                raise
            except (OSError, ValueError, RuntimeError):
                raise InvalidRequest("invalid path") from None

        if self.root is not None:
            if current == self.root:
                parent: Path | None = None
            else:
                parent = current.parent
                if not _is_within(parent, self.root):
                    parent = self.root
        else:
            candidate_parent = current.parent
            parent = None if candidate_parent == current else candidate_parent

        try:
            children = list(current.iterdir())
        except (OSError, ValueError, RuntimeError):
            raise InvalidRequest("directory cannot be read") from None

        entries: list[dict[str, Any]] = []
        for child in children:
            try:
                name = child.name
                if not name or name.startswith("."):
                    continue
                if child.is_symlink():
                    continue
                if not child.is_dir():
                    continue
                child_resolved = child.resolve()
                if self.root is not None and not _is_within(child_resolved, self.root):
                    continue
                entries.append(
                    {
                        "name": name,
                        "path": str(child_resolved),
                        "has_run": _dir_has_run(child_resolved),
                    }
                )
            except (OSError, ValueError, RuntimeError):
                continue
        entries.sort(key=lambda item: (item["name"].casefold(), item["name"]))
        limit = int(MAX_BROWSE_ENTRIES)
        truncated = len(entries) > limit
        if truncated:
            entries = entries[: max(0, limit)]
        return {
            "path": str(current),
            "parent": str(parent) if parent is not None else None,
            "root": str(self.root) if self.root is not None else "",
            "restricted": self.root is not None,
            "has_run": _dir_has_run(current),
            "dirs": entries,
            "truncated": truncated,
        }

    def resolve_run(self, run_id: str) -> Path:
        if (
            not isinstance(run_id, str)
            or not run_id
            or run_id in (".", "..")
            or "/" in run_id
            or "\\" in run_id
            or "\x00" in run_id
        ):
            raise RunNotFound(f"run not found: {run_id}")
        with self._lock:
            registered = self._run_paths.get(run_id)
        if registered is not None:
            run_dir = registered if registered.is_dir() else registered.parent
            if run_dir.is_symlink():
                raise PathForbidden("run archives must not be symbolic links")
            run_json = run_dir / "run.json"
            if run_json.is_symlink():
                raise PathForbidden("run archive files must not be symbolic links")
            if run_json.is_file():
                self._validate_run_archive(run_dir)
                return run_dir
            with self._lock:
                self._run_paths.pop(run_id, None)
        candidate = self.runs_dir / run_id
        if candidate.is_symlink():
            raise PathForbidden("run archives must not be symbolic links")
        candidate_json = candidate / "run.json"
        if candidate_json.is_symlink():
            raise PathForbidden("run archive files must not be symbolic links")
        if candidate_json.is_file():
            self._validate_run_archive(candidate)
            return candidate
        raise RunNotFound(f"run not found: {run_id}")

    def _extract_run_meta(self, run_dir: Path, run_id: str) -> dict[str, Any] | None:
        run_json = run_dir / "run.json"
        if run_json.is_symlink():
            return None
        data = _read_json(run_json)
        if not isinstance(data, dict):
            return None
        try:
            mtime = run_json.stat().st_mtime
        except OSError:
            mtime = 0.0
        summary_raw = data.get("summary")
        summary = summary_raw if isinstance(summary_raw, dict) else {}
        scenario_id = _scenario_id_from_run(data, run_id)
        title = _as_text(data.get("title"), "") or _as_text(data.get("scenario_title"), "") or scenario_id
        created_raw = (
            data.get("created_at")
            or data.get("started_at")
            or data.get("timestamp")
            or data.get("finished_at")
        )
        created_text = _as_text(created_raw, "")
        if not created_text:
            created_text = datetime.fromtimestamp(mtime).astimezone().isoformat(timespec="seconds")
        checks_raw = data.get("checks")
        if not isinstance(checks_raw, list):
            checks_raw = summary.get("checks") if isinstance(summary.get("checks"), list) else []
        checks = _sanitize_checks(checks_raw)
        total_steps = _as_number(data.get("total_steps"))
        if total_steps is None:
            total_steps = _as_number(data.get("steps"))
        if total_steps is None:
            total_steps = _as_number(summary.get("total_steps"))
        meta: dict[str, Any] = {
            "run_id": run_id,
            "scenario_id": scenario_id,
            "title": title,
            "status": _as_text(data.get("status"), "finished") or "finished",
            "created_at": created_text,
            "started_at": _as_text(data.get("started_at"), "") or None,
            "total_steps": total_steps,
            "dt": _as_number(data.get("dt")),
            "checks_passed": sum(1 for check in checks if check.get("passed")),
            "checks_total": len(checks),
        }
        sort_ts = _parse_timestamp(created_text)
        meta["_sort"] = sort_ts if sort_ts is not None else mtime
        return meta

    def list_recent_runs(self, limit: int = 12) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        entries: dict[str, dict[str, Any]] = {}
        try:
            if self.runs_dir.is_dir():
                for child in self.runs_dir.iterdir():
                    try:
                        if child.is_symlink() or not child.is_dir():
                            continue
                        if not (child / "run.json").is_file():
                            continue
                        meta = self._extract_run_meta(child, child.name)
                    except (OSError, ValueError, RuntimeError):
                        continue
                    if meta is not None:
                        entries[child.name] = meta
        except OSError:
            pass
        with self._lock:
            registered = dict(self._run_paths)
        for run_id, run_path in registered.items():
            try:
                run_dir = run_path if run_path.is_dir() else run_path.parent
                meta = self._extract_run_meta(run_dir, run_id)
            except (OSError, ValueError, RuntimeError):
                continue
            if meta is not None:
                entries[run_id] = meta
        ordered = sorted(
            entries.values(),
            key=lambda item: (item.get("_sort", 0.0), item.get("run_id", "")),
            reverse=True,
        )
        result = ordered[:limit]
        for item in result:
            item.pop("_sort", None)
        return result

    def run_record(self, run_id: str) -> dict[str, Any]:
        run_dir = self.resolve_run(run_id)
        run_json = self._archive_file(run_dir, "run.json")
        data = _read_json(run_json)
        if not isinstance(data, dict):
            raise RunNotFound(f"run metadata unavailable: {run_id}")
        return _sanitize_run_record(data, run_id)

    def _load_frames(self, run_dir: Path) -> list[str]:
        pdb_path = self._archive_file(run_dir, "trajectory.pdb", must_exist=False)
        if not pdb_path.is_file():
            return []
        try:
            stat = pdb_path.stat()
        except OSError:
            return []
        cacheable = stat.st_size <= _FRAME_CACHE_MAX_BYTES
        key = (str(pdb_path), stat.st_mtime_ns, stat.st_size)
        if cacheable:
            with self._lock:
                cached = self._frame_cache.get(key)
                if cached is not None:
                    self._frame_cache.move_to_end(key)
                    return cached[0]
        try:
            text = pdb_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        frames = parse_pdb_frames(text)
        if cacheable:
            with self._lock:
                existing = self._frame_cache.pop(key, None)
                if existing is not None:
                    self._frame_cache_bytes -= existing[1]
                self._frame_cache[key] = (frames, stat.st_size)
                self._frame_cache_bytes += stat.st_size
                while (
                    len(self._frame_cache) > _FRAME_CACHE_MAX_ENTRIES
                    or self._frame_cache_bytes > _FRAME_CACHE_MAX_BYTES
                ):
                    if len(self._frame_cache) <= 1:
                        break
                    _old_key, old_value = self._frame_cache.popitem(last=False)
                    self._frame_cache_bytes -= old_value[1]
        return frames

    def _count_run_frames(self, run_dir: Path) -> int:
        pdb_path = self._archive_file(run_dir, "trajectory.pdb", must_exist=False)
        if not pdb_path.is_file():
            return 0
        endmdl = 0
        saw_any = False
        trailing = False
        try:
            with pdb_path.open("r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    saw_any = True
                    if stripped == "ENDMDL":
                        endmdl += 1
                        trailing = False
                    else:
                        trailing = True
        except OSError:
            return 0
        if endmdl:
            return endmdl + (1 if trailing else 0)
        return 1 if saw_any else 0

    def run_data(self, run_id: str) -> dict[str, Any]:
        run_dir = self.resolve_run(run_id)
        record = self.run_record(run_id)
        obs_path = self._archive_file(run_dir, "observables.json", must_exist=False)
        payload = _read_json(obs_path) if obs_path.is_file() else None
        observables = _sanitize_json(_extract_observables_payload(payload))
        if not isinstance(observables, list):
            observables = []
        n_frames = self._count_run_frames(run_dir)
        return {"run": record, "observables": observables, "n_frames": n_frames}

    def run_frame(self, run_id: str, index: int) -> str:
        run_dir = self.resolve_run(run_id)
        frames = self._load_frames(run_dir)
        if index < 0 or index >= len(frames):
            raise FrameNotFound("frame index out of range")
        return frames[index]

    def run_download_path(self, run_id: str, name: str) -> Path:
        if name not in RUN_DOWNLOAD_FILES:
            raise RunNotFound("file not allowed")
        run_dir = self.resolve_run(run_id)
        return self._archive_file(run_dir, name, must_exist=True)

    # -- lifecycle ---------------------------------------------------------
    def shutdown(self) -> None:
        self.cleanup_expired(now=time.monotonic() + max(self.session_ttl, self.idle_ttl) + 1e9)
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            try:
                session.worker.close()
            except Exception:
                pass
        with self._lock:
            self._frame_cache.clear()
            self._frame_cache_bytes = 0
