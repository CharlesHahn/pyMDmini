"""Background simulation worker owning a ``ScenarioRunner``.

The web runtime drives a display timeline: every sample is paired with one PDB
frame (``sample_stride == frame_stride``) and the worker advances the engine one
display frame at a time.  Pacing at ``demo_fps`` happens between frames with a
condition-variable wait, so pause/resume/stop/reset/step/set_fps stay
responsive; ``demo_fps == 0`` disables pacing (unthrottled fast path).
"""

from __future__ import annotations

import math
import numbers
import re
import threading
import time as _time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ...engine import scenario as scenario_module
from .limits import (
    MAX_FRAMES,
    MAX_STEPS,
    NonFiniteDataError,
    check_finite_payload,
    coerce_frame_stride,
    compute_total_frames,
    find_nonfinite,
    parse_demo_fps,
    resolve_demo_fps,
    sanitize_text_paths,
    validate_run_size,
)


class SimulationError(RuntimeError):
    """Raised when a control request is invalid for the current state."""


def _iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _scenario_id(scenario: Any) -> str:
    sid = getattr(scenario, "id", None)
    if sid:
        return str(sid)
    try:
        return str(scenario.to_public_dict().get("id", ""))
    except Exception:
        return ""


def _safe_name(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(text)).strip("._")
    return cleaned or "scenario"


def _scenario_run(scenario: Any) -> dict[str, Any]:
    run = getattr(scenario, "run", None)
    if isinstance(run, dict):
        return run
    try:
        run = scenario.to_public_dict().get("run")
    except Exception:
        run = None
    return run if isinstance(run, dict) else {}


class SimulationWorker:
    """Run a scenario on a background thread with pause/step/reset/stop."""

    def __init__(
        self,
        scenario: Any,
        *,
        overrides: dict[str, Any] | None = None,
        steps: int | None = None,
        dt: float | None = None,
        seed: int | None = None,
        demo_fps: Any = None,
        frame_stride: int | None = None,
        runs_dir: Path | str | None = None,
        run_id_factory: Callable[[str], str] | None = None,
        on_finished: Callable[[str | None, Path | None], None] | None = None,
        session_id: str = "",
    ) -> None:
        self.scenario = scenario
        self.scenario_id = _scenario_id(scenario)
        self.overrides = dict(overrides) if overrides else None
        self._steps_override = steps
        self._dt_override = dt
        self._seed_override = seed
        run_cfg = _scenario_run(scenario)
        self._demo_fps = resolve_demo_fps(demo_fps, run_cfg)
        self._frame_stride_override = frame_stride
        self._frame_stride = coerce_frame_stride(
            frame_stride if frame_stride is not None else run_cfg.get("frame_stride"),
            1,
        )
        self._runs_dir = Path(runs_dir) if runs_dir is not None else None
        self._run_id_factory = run_id_factory
        self._on_finished = on_finished
        self._session_id = session_id

        self._condition = threading.Condition(threading.RLock())
        self._generation = 0
        self._thread: threading.Thread | None = None
        self._runner: Any = None
        self._status = "ready"
        self._samples: list[dict[str, Any]] = []
        self._frames: list[str] = []
        self._logs: list[dict[str, Any]] = []
        self._stage_trace: list[dict[str, Any]] = []
        self._summary: dict[str, Any] | None = None
        self._run_id: str | None = None
        self._run_path: Path | None = None
        self._error: str | None = None
        self._started_at: str | None = None
        self._step = 0
        self._total_steps = 0
        self._total_frames = 0
        self._log_seq = 0
        self._epoch = 0
        self._next_frame_time: float | None = None

        self._rebuild_runner(clear_logs=False)

    # -- runner lifecycle --------------------------------------------------
    def _create_runner(self) -> Any:
        runner_cls = scenario_module.ScenarioRunner
        return runner_cls(
            self.scenario,
            overrides=dict(self.overrides) if self.overrides else None,
            steps=self._steps_override,
            dt=self._dt_override,
            seed=self._seed_override,
            frame_stride=self._frame_stride,
            sample_stride=self._frame_stride,
        )

    def _rebuild_runner(self, *, clear_logs: bool) -> None:
        runner = self._create_runner()
        self._runner = runner
        self._samples = list(getattr(runner, "samples", []) or [])
        self._frames = list(getattr(runner, "frames", []) or [])
        self._stage_trace = []
        self._summary = None
        self._run_id = None
        self._run_path = None
        self._error = None
        self._started_at = None
        self._next_frame_time = None
        self._step = int(getattr(runner, "step", 0) or 0)
        self._total_steps = int(getattr(runner, "total_steps", 0) or 0)
        if self._total_steps < 1:
            raise ValueError("scenario total_steps must be a positive integer")
        if self._total_steps > MAX_STEPS:
            raise ValueError(f"scenario total_steps exceeds the limit of {MAX_STEPS:,}")
        if len(self._samples) != 1 or len(self._frames) != 1:
            raise ValueError(
                "scenario initial state must contain exactly one sample and one frame"
            )
        simulation = getattr(runner, "simulation", None)
        sim_frame_stride = coerce_frame_stride(
            getattr(simulation, "frame_stride", None), self._frame_stride
        )
        sim_sample_stride = coerce_frame_stride(
            getattr(simulation, "sample_stride", None), sim_frame_stride
        )
        self._frame_stride = sim_frame_stride
        if sim_sample_stride != sim_frame_stride:
            raise ValueError(
                "scenario sample_stride must equal frame_stride for the web timeline"
            )
        raw_total_frames = getattr(runner, "total_frames", None)
        if (
            isinstance(raw_total_frames, numbers.Integral)
            and not isinstance(raw_total_frames, bool)
            and int(raw_total_frames) >= 1
        ):
            total_frames = int(raw_total_frames)
        elif (
            isinstance(raw_total_frames, numbers.Real)
            and not isinstance(raw_total_frames, bool)
            and math.isfinite(float(raw_total_frames))
            and float(raw_total_frames).is_integer()
            and int(raw_total_frames) >= 1
        ):
            total_frames = int(raw_total_frames)
        else:
            total_frames = compute_total_frames(self._total_steps, self._frame_stride)
        self._total_frames = total_frames
        if self._total_frames > MAX_FRAMES:
            raise ValueError(
                f"scenario total_frames ({self._total_frames:,}) exceeds the limit of {MAX_FRAMES:,}"
            )
        validate_run_size(self._total_steps, self._frame_stride, self._frame_stride)
        initial_bad = find_nonfinite(self._samples)
        if initial_bad is not None:
            raise NonFiniteDataError(
                f"initial state contains a non-finite value at {initial_bad}; check scenario parameters"
            )
        self._status = "ready"
        if clear_logs:
            self._logs = []
            self._log_seq = 0
        else:
            self._append_log(
                "info",
                f"session ready: {self.scenario_id or 'scenario'} "
                f"({self._total_steps} steps, {self._total_frames} frames)",
            )

    # -- internal helpers (caller holds the condition lock) ----------------
    def _append_log(self, level: str, message: str) -> None:
        self._logs.append(
            {
                "seq": self._log_seq,
                "level": level,
                "message": sanitize_text_paths(message),
            }
        )
        self._log_seq += 1

    def _format_log_lines(self) -> list[str]:
        return [f"[{entry['level']}] {entry['message']}" for entry in self._logs]

    def _ensure_started(self) -> None:
        if self._started_at is None:
            self._started_at = _iso_now()

    def _unique_run_id(self) -> str:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = f"{stamp}-{_safe_name(self.scenario_id)}"
        candidate = base
        suffix = 2
        if self._runs_dir is not None:
            while (self._runs_dir / candidate).exists():
                candidate = f"{base}-{suffix}"
                suffix += 1
        return candidate

    @staticmethod
    def _frame_deadline(fps: Any, now: float | None = None) -> float | None:
        try:
            numeric = float(fps)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(numeric) or numeric <= 0:
            return None
        base = _time.monotonic() if now is None else now
        return base + 1.0 / numeric

    def _pull_results(self, outcome: Any) -> None:
        runner = self._runner
        samples = getattr(runner, "samples", None)
        new_samples: list[Any] = []
        if isinstance(samples, list) and len(samples) > len(self._samples):
            new_samples = list(samples[len(self._samples):])
        frames = getattr(runner, "frames", None)
        new_frames: list[str] = []
        if isinstance(frames, list) and len(frames) > len(self._frames):
            new_frames = list(frames[len(self._frames):])
        step_value = getattr(runner, "step", self._step)
        try:
            self._step = int(step_value)
        except (TypeError, ValueError):
            pass

        events = getattr(outcome, "events", None)
        if events is None and isinstance(outcome, dict):
            events = outcome.get("events")
        new_trace: list[Any] | None = None
        if isinstance(events, list):
            new_trace = [
                dict(event) if isinstance(event, dict) else event for event in events
            ]

        # Validate before mutating observable state so a failed run never exposes NaN/inf.
        bad_sample = find_nonfinite(new_samples)
        if bad_sample is not None:
            raise NonFiniteDataError(
                f"simulation produced a non-finite observable at step {self._step} "
                f"({bad_sample}); reduce dt or check parameters"
            )
        bad_event = find_nonfinite(new_trace) if new_trace is not None else None
        if bad_event is not None:
            raise NonFiniteDataError(
                f"simulation produced a non-finite stage value at step {self._step} "
                f"({bad_event}); reduce dt or check parameters"
            )

        if new_samples:
            self._samples.extend(new_samples)
        if new_frames:
            self._frames.extend(new_frames)
        if new_trace is not None:
            self._stage_trace = new_trace

    def _is_finished(self) -> bool:
        if getattr(self._runner, "finished", False):
            return True
        total = self._total_steps
        return total > 0 and self._step >= total

    def _advance_display_frame_locked(self) -> bool:
        """Advance engine steps until the next display frame/sample is produced."""
        runner = self._runner
        if runner is None:
            raise RuntimeError("session has no simulation runner")
        if self._is_finished():
            raise SimulationError("simulation has reached the final frame")
        start_samples = len(self._samples)
        start_frames = len(self._frames)
        emitted = False
        while not getattr(runner, "finished", False):
            outcome = runner.step_once()
            self._pull_results(outcome)
            if (
                len(self._samples) > start_samples
                or len(self._frames) > start_frames
                or bool(getattr(outcome, "sampled", False))
                or bool(getattr(outcome, "framed", False))
            ):
                emitted = True
                break
        if self._is_finished():
            self._complete_run()
        return emitted

    def _complete_run(self) -> None:
        if self._status in ("finished", "error", "cancelled"):
            return
        if len(self._samples) != len(self._frames):
            self._set_error_locked(
                "simulation produced misaligned sample/frame counts; expected aligned strides"
            )
            return
        if len(self._frames) != self._total_frames:
            self._set_error_locked(
                f"simulation frame count mismatch: expected {self._total_frames}, "
                f"got {len(self._frames)}"
            )
            return
        try:
            summary = self._runner.summary()
            self._summary = summary if isinstance(summary, dict) else {"value": summary}
        except Exception as exc:  # pragma: no cover - defensive
            self._set_error_locked(f"failed to compute summary: {exc}")
            return
        try:
            check_finite_payload(
                {"samples": self._samples, "summary": self._summary},
                "simulation result",
            )
        except NonFiniteDataError as exc:
            self._summary = None
            self._set_error_locked(str(exc))
            return

        self._append_log(
            "info",
            f"simulation finished: {self._step}/{self._total_steps} steps, "
            f"{len(self._frames)}/{self._total_frames} frames",
        )
        if self._runs_dir is not None:
            try:
                if self._run_id_factory is not None:
                    run_id = self._run_id_factory(self.scenario_id)
                else:
                    run_id = self._unique_run_id()
                self._run_id = run_id
                if self._runs_dir.exists() and not self._runs_dir.is_dir():
                    raise NotADirectoryError("runs directory is not a directory")
                self._runs_dir.mkdir(parents=True, exist_ok=True)
                run_dir = self._runs_dir / run_id
                self._runner.write_run_dir(
                    run_dir,
                    status="finished",
                    started_at=self._started_at,
                    log_lines=self._format_log_lines(),
                    run_id=run_id,
                )
                self._run_path = run_dir
            except Exception as exc:
                self._run_id = None
                self._run_path = None
                self._set_error_locked(f"failed to save run: {exc}")
                return
        self._status = "finished"
        self._next_frame_time = None
        self._condition.notify_all()
        if self._on_finished is not None:
            try:
                self._on_finished(self._run_id, self._run_path)
            except Exception:
                pass

    def _set_error_locked(self, message: str) -> None:
        self._status = "error"
        self._next_frame_time = None
        self._error = sanitize_text_paths(message or "simulation error")
        self._append_log("error", self._error)
        self._condition.notify_all()

    def _spawn_thread_locked(self) -> None:
        generation = self._generation
        thread = threading.Thread(
            target=self._worker_loop,
            args=(generation,),
            name=f"die-worker-{self._session_id or id(self)}",
            daemon=True,
        )
        self._thread = thread
        thread.start()

    def _wait_for_frame_slot_locked(self, generation: int) -> bool:
        """Wait until the pacing deadline; returns False if state/generation changed."""
        while True:
            if generation != self._generation or self._status != "running":
                return False
            try:
                numeric = float(self._demo_fps)
            except (TypeError, ValueError):
                numeric = 0.0
            if not math.isfinite(numeric) or numeric <= 0:
                return True
            deadline = self._next_frame_time
            if deadline is None:
                return True
            remaining = deadline - _time.monotonic()
            if remaining <= 0:
                return True
            self._condition.wait(timeout=min(remaining, 0.25))

    def _worker_loop(self, generation: int) -> None:
        while True:
            with self._condition:
                if generation != self._generation:
                    return
                if self._status == "paused":
                    self._condition.wait()
                    continue
                if self._status != "running":
                    return
                if not self._wait_for_frame_slot_locked(generation):
                    continue
                try:
                    self._advance_display_frame_locked()
                except Exception as exc:
                    if generation == self._generation:
                        self._set_error_locked(str(exc) or type(exc).__name__)
                    return
                if generation != self._generation:
                    return
                if self._status != "running":
                    return
                self._next_frame_time = self._frame_deadline(self._demo_fps)
            # Yield so request threads can acquire the lock between frames.
            _time.sleep(0)

    # -- control API -------------------------------------------------------
    def start(self) -> None:
        with self._condition:
            if self._status == "running":
                return
            if self._status == "paused":
                self._resume_locked()
                return
            if self._status != "ready":
                raise SimulationError(
                    f"cannot start session in state '{self._status}'; reset first"
                )
            self._ensure_started()
            self._status = "running"
            self._next_frame_time = self._frame_deadline(self._demo_fps)
            self._append_log("info", "simulation started")
            if self._thread is None or not self._thread.is_alive():
                self._spawn_thread_locked()
            else:  # pragma: no cover - defensive
                self._condition.notify_all()

    def pause(self) -> None:
        with self._condition:
            if self._status == "paused":
                return
            if self._status != "running":
                raise SimulationError(f"cannot pause session in state '{self._status}'")
            self._status = "paused"
            self._next_frame_time = None
            self._append_log("info", "simulation paused")
            self._condition.notify_all()

    def _resume_locked(self) -> None:
        if self._status == "running":
            return
        if self._status != "paused":
            raise SimulationError(f"cannot resume session in state '{self._status}'")
        self._status = "running"
        # Reset the pacing deadline so the next frame follows immediately after resume.
        self._next_frame_time = _time.monotonic()
        self._append_log("info", "simulation resumed")
        if self._thread is None or not self._thread.is_alive():
            self._spawn_thread_locked()
        else:
            self._condition.notify_all()

    def resume(self) -> None:
        with self._condition:
            self._resume_locked()

    def step(self) -> None:
        with self._condition:
            if self._status == "running":
                raise SimulationError("session is running; pause before stepping")
            if self._status not in ("ready", "paused"):
                raise SimulationError(f"cannot step session in state '{self._status}'")
            if self._runner is None:
                raise SimulationError("session has no simulation runner")
            if self._is_finished():
                raise SimulationError("simulation has reached the final frame")
            self._ensure_started()
            self._next_frame_time = None
            try:
                self._advance_display_frame_locked()
            except SimulationError:
                raise
            except Exception as exc:
                self._set_error_locked(str(exc) or type(exc).__name__)
                raise SimulationError(self._error or "step failed") from None
            if self._status not in ("finished", "error", "cancelled"):
                self._status = "paused"
                self._append_log(
                    "info",
                    f"stepped to frame {len(self._frames)}/{self._total_frames} "
                    f"(step {self._step}/{self._total_steps}; paused)",
                )
            self._condition.notify_all()

    def set_fps(self, fps: Any) -> None:
        """Update demo playback FPS live and reset the pacing deadline.

        Accepted in every state; terminal sessions keep the stored value so
        state reflects the latest setting without changing a saved run.
        """
        try:
            parsed = parse_demo_fps(fps)
        except ValueError as exc:
            raise SimulationError(str(exc)) from None
        with self._condition:
            self._demo_fps = parsed
            if self._status == "running":
                self._next_frame_time = self._frame_deadline(parsed)
            self._condition.notify_all()

    def reset(self) -> None:
        with self._condition:
            self._generation += 1
            self._epoch += 1
            self._condition.notify_all()
            self._thread = None
            self._runner = None
            self._rebuild_runner(clear_logs=True)
            self._condition.notify_all()

    def stop(self) -> None:
        with self._condition:
            if self._status in ("finished", "error"):
                raise SimulationError(f"cannot stop session in state '{self._status}'")
            if self._status == "cancelled":
                return
            self._status = "cancelled"
            self._next_frame_time = None
            self._append_log("info", "simulation cancelled")
            self._condition.notify_all()

    def close(self) -> None:
        """Stop background work; used when a session is discarded/shut down."""
        with self._condition:
            self._generation += 1
            if self._status in ("ready", "running", "paused"):
                self._status = "cancelled"
            self._next_frame_time = None
            self._condition.notify_all()
            thread = self._thread
            self._thread = None
            self._runner = None
            self._samples = []
            self._frames = []
            self._stage_trace = []
            self._summary = None
            self._logs = []
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=1.0)

    # -- queries -----------------------------------------------------------
    @property
    def total_steps(self) -> int:
        with self._condition:
            return self._total_steps

    @property
    def total_frames(self) -> int:
        with self._condition:
            return self._total_frames

    @property
    def frame_stride(self) -> int:
        with self._condition:
            return self._frame_stride

    @property
    def demo_fps(self) -> int | float:
        with self._condition:
            return self._demo_fps

    @property
    def status(self) -> str:
        with self._condition:
            return self._status

    def state(self, since_sample: int = 0, since_log: int = 0) -> dict[str, Any]:
        with self._condition:
            sample_start = max(0, int(since_sample or 0))
            if sample_start > len(self._samples):
                # Stale cursor from before a reset: replay the current list.
                sample_start = 0
            log_start = max(0, int(since_log or 0))
            if log_start > len(self._logs):
                log_start = 0
            samples = self._samples[sample_start:] if sample_start < len(self._samples) else []
            logs = self._logs[log_start:] if log_start < len(self._logs) else []
            stage_trace = [
                dict(event) if isinstance(event, dict) else event for event in self._stage_trace
            ]
            return {
                "epoch": self._epoch,
                "status": self._status,
                "step": self._step,
                "total_steps": self._total_steps,
                "samples": list(samples),
                "frame_index": max(0, len(self._frames) - 1),
                "frame_count": len(self._frames),
                "frame_stride": self._frame_stride,
                "total_frames": self._total_frames,
                "demo_fps": self._demo_fps,
                "logs": [dict(entry) for entry in logs],
                "stage_trace": stage_trace,
                "summary": self._summary,
                "run_id": self._run_id,
                "error": self._error,
            }

    def frame(self, index: int) -> str:
        with self._condition:
            if index < 0 or index >= len(self._frames):
                raise IndexError("frame index out of range")
            return self._frames[index]
