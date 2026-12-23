"""Command line interface for DuIvyEngine (``die``)."""

from __future__ import annotations

import argparse
import errno
import ipaddress
import math
import os
import re
import secrets
import socket
import sys
import threading
import time
import unicodedata
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.parse import quote

from . import __version__

WEB_TOKEN_BYTES = 16
WILDCARD_HOSTS = ("0.0.0.0", "::")
LOOPBACK_HOSTS = ("localhost", "::1")
LOCAL_HOST = "127.0.0.1"
IPV4_PROBE_TARGET = ("8.8.8.8", 80)
_INT_PATTERN = re.compile(r"^[+-]?\d+$")
_ABS_PATH_TOKEN_RE = re.compile(
    r"(?<![\w.~:/-])/(?:[^\s:'\",;()\[\]{}<>]+/)*([^\s:'\",;()\[\]{}<>/]+)"
)


def _sanitize_paths(text: Any) -> str:
    """Shorten absolute filesystem paths in user-facing CLI messages."""

    def _replace(match: re.Match[str]) -> str:
        return match.group(1) or "..."

    return _ABS_PATH_TOKEN_RE.sub(_replace, str(text))


def _normalize_host(host: Any) -> str:
    """Strip whitespace and optional brackets around an IPv6 literal."""
    value = str(host or "").strip()
    if value.startswith("[") and value.endswith("]") and ":" in value:
        value = value[1:-1]
    return value


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="die",
        description="DuIvyEngine - teaching-native molecular dynamics engine and web runtime",
    )
    parser.add_argument("--version", action="version", version=f"die {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    content_help = "extra content directory (repeatable)"

    p_list = sub.add_parser("list", help="list available scenarios")
    p_list.add_argument("--content", action="append", default=None, metavar="DIR", help=content_help)
    p_list.set_defaults(handler=_cmd_list)

    p_info = sub.add_parser("info", help="show scenario details")
    p_info.add_argument("scenario_id", help="scenario identifier")
    p_info.add_argument("--content", action="append", default=None, metavar="DIR", help=content_help)
    p_info.set_defaults(handler=_cmd_info)

    p_run = sub.add_parser("run", help="run a scenario and write outputs")
    p_run.add_argument("scenario_id", help="scenario identifier")
    p_run.add_argument("-o", "--output", default=None, metavar="DIR", help="output directory (default: ./die_runs/<scenario_id>-<timestamp>)")
    p_run.add_argument("--steps", type=int, default=None, metavar="N", help="override number of steps")
    p_run.add_argument("--seed", type=int, default=None, metavar="N", help="override random seed")
    p_run.add_argument("--dt", type=float, default=None, metavar="X", help="override time step in ps")
    p_run.add_argument(
        "--frame-stride",
        "--nstxout",
        dest="frame_stride",
        type=int,
        default=None,
        metavar="N",
        help="override output interval in steps (write one frame per N steps; GROMACS nstxout style)",
    )
    p_run.add_argument("--set", dest="sets", action="append", default=None, metavar="KEY=VALUE", help="override a scenario parameter (repeatable)")
    p_run.add_argument("--content", action="append", default=None, metavar="DIR", help=content_help)
    p_run.add_argument("--quiet", action="store_true", help="suppress progress output")
    p_run.set_defaults(handler=_cmd_run)

    p_validate = sub.add_parser("validate", help="validate content package")
    p_validate.add_argument("path", nargs="?", default=None, metavar="PATH", help="content directory or scenario to validate")
    p_validate.add_argument("--content", action="append", default=None, metavar="DIR", help=content_help)
    p_validate.set_defaults(handler=_cmd_validate)

    p_web = sub.add_parser("web", help="launch the web UI")
    p_web.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    p_web.add_argument("--port", type=int, default=8888, help="listen port (auto-advances if taken; default: 8888)")
    p_web.add_argument("--token", default="", help="access token (auto-generated for non-loopback binds)")
    p_web.add_argument("--root", default=None, metavar="DIR", help="restrict loading external runs to DIR")
    p_web.add_argument("--content", action="append", default=None, metavar="DIR", help=content_help)
    p_web.add_argument("--runs-dir", default=None, metavar="DIR", help="directory for saved runs (default: ./die_runs)")
    p_web.add_argument("--no-browser", action="store_true", help="do not open a browser automatically")
    p_web.set_defaults(handler=_cmd_web)

    return parser


# ---------------------------------------------------------------------------
# small formatting helpers
# ---------------------------------------------------------------------------
def _registry():
    from .engine import registry

    return registry


def _content_dirs(values: Sequence[str] | None) -> list[Path] | None:
    if not values:
        return None
    return [Path(item).expanduser() for item in values]


def _scenario_public(scenario: Any) -> dict[str, Any]:
    if hasattr(scenario, "to_public_dict"):
        public = scenario.to_public_dict()
        if isinstance(public, dict):
            return public
    return {
        "id": getattr(scenario, "id", ""),
        "title": getattr(scenario, "title", ""),
        "summary": getattr(scenario, "summary", ""),
        "category": getattr(scenario, "category", ""),
        "concepts": getattr(scenario, "concepts", []),
        "tags": getattr(scenario, "tags", []),
        "difficulty": getattr(scenario, "difficulty", None),
        "order": getattr(scenario, "order", None),
        "parameters": getattr(scenario, "parameters", []),
        "observables": getattr(scenario, "observables", []),
        "run": getattr(scenario, "run", {}),
    }


def _display_width(text: str) -> int:
    width = 0
    for char in str(text):
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _pad(text: Any, width: int, align: str = "left") -> str:
    value = "" if text is None else str(text)
    fill = max(0, width - _display_width(value))
    if align == "right":
        return " " * fill + value
    return value + " " * fill


def _format_table(headers: Sequence[str], rows: Sequence[Sequence[Any]], aligns: Sequence[str] | None = None) -> str:
    columns = len(headers)
    aligns = list(aligns) if aligns else ["left"] * columns
    widths = [_display_width(header) for header in headers]
    string_rows: list[list[str]] = []
    for row in rows:
        cells = ["" if cell is None else str(cell) for cell in row]
        cells += [""] * (columns - len(cells))
        string_rows.append(cells[:columns])
        for index, cell in enumerate(cells[:columns]):
            widths[index] = max(widths[index], _display_width(cell))
    lines = [
        "  ".join(_pad(headers[i], widths[i], aligns[i]) for i in range(columns)).rstrip(),
        "  ".join("-" * widths[i] for i in range(columns)),
    ]
    for row in string_rows:
        lines.append("  ".join(_pad(row[i], widths[i], aligns[i]) for i in range(columns)).rstrip())
    return "\n".join(lines)


def _fmt_num(value: Any, digits: int = 6) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return str(value)
        return f"{value:.{digits}g}"
    return str(value)


def _fmt_range(param: dict[str, Any]) -> str:
    low = param.get("min")
    high = param.get("max")
    if low is None and high is None:
        return "-"
    low_text = "-inf" if low is None else _fmt_num(low)
    high_text = "inf" if high is None else _fmt_num(high)
    return f"[{low_text}, {high_text}]"


def _join_list(values: Any) -> str:
    if values is None:
        return "-"
    if isinstance(values, str):
        return values or "-"
    if isinstance(values, (list, tuple)):
        return ", ".join(str(item) for item in values) or "-"
    return str(values)


def _parse_scalar(text: str) -> Any:
    value = text.strip()
    if value == "":
        return ""
    lowered = value.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if _INT_PATTERN.match(value):
        return int(value)
    try:
        return float(value)
    except ValueError:
        return value


def _parse_overrides(items: Sequence[str] | None) -> dict[str, Any] | None:
    if not items:
        return None
    overrides: dict[str, Any] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"invalid --set value '{item}' (expected KEY=VALUE)")
        key, _, raw = item.partition("=")
        key = key.strip()
        if not key:
            raise ValueError(f"invalid --set value '{item}' (empty key)")
        overrides[key] = _parse_scalar(raw)
    return overrides or None


# ---------------------------------------------------------------------------
# command handlers
# ---------------------------------------------------------------------------
def _cmd_list(args: argparse.Namespace) -> int:
    registry = _registry()
    try:
        scenarios = registry.list_scenarios(extra_content_dirs=_content_dirs(args.content))
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None
    if not scenarios:
        print("no scenarios found")
        return 0
    rows = []
    for scenario in scenarios:
        public = _scenario_public(scenario)
        run = public.get("run") if isinstance(public.get("run"), dict) else {}
        rows.append(
            [
                public.get("id", ""),
                public.get("title", ""),
                public.get("category", "") or "-",
                run.get("steps", ""),
                _fmt_num(run.get("dt")),
                run.get("ensemble", ""),
            ]
        )
    print(_format_table(["ID", "TITLE", "CATEGORY", "STEPS", "DT", "ENSEMBLE"], rows, ["left", "left", "left", "right", "right", "left"]))
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    registry = _registry()
    try:
        scenario = registry.load_scenario(args.scenario_id, extra_content_dirs=_content_dirs(args.content))
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None
    public = _scenario_public(scenario)
    print(f"ID:          {public.get('id', args.scenario_id)}")
    print(f"Title:       {public.get('title', '')}")
    print(f"Category:    {public.get('category', '') or '-'}")
    print(f"Difficulty:  {public.get('difficulty', '-')}")
    print(f"Order:       {public.get('order', '-')}")
    print(f"Summary:     {public.get('summary', '')}")
    print(f"Concepts:    {_join_list(public.get('concepts'))}")
    print(f"Tags:        {_join_list(public.get('tags'))}")

    parameters = public.get("parameters") or []
    print()
    print(f"Parameters ({len(parameters)}):")
    if parameters:
        rows = []
        for param in parameters:
            if not isinstance(param, dict):
                param = getattr(param, "__dict__", {})
            rows.append(
                [
                    param.get("key", ""),
                    param.get("label", ""),
                    _fmt_num(param.get("value")),
                    param.get("unit", "") or "-",
                    _fmt_range(param),
                    param.get("description", "") or "",
                ]
            )
        print(
            _format_table(
                ["KEY", "LABEL", "DEFAULT", "UNIT", "RANGE", "DESCRIPTION"],
                rows,
                ["left", "left", "right", "left", "left", "left"],
            )
        )
    else:
        print("  (none)")

    observables = public.get("observables") or []
    print()
    print(f"Observables ({len(observables)}):")
    if observables:
        rows = []
        for obs in observables:
            if not isinstance(obs, dict):
                obs = getattr(obs, "__dict__", {})
            rows.append(
                [
                    obs.get("key", ""),
                    obs.get("label", ""),
                    obs.get("unit", "") or "-",
                    obs.get("group", "") or "-",
                ]
            )
        print(_format_table(["KEY", "LABEL", "UNIT", "GROUP"], rows))
    else:
        print("  (none)")

    run = public.get("run") if isinstance(public.get("run"), dict) else {}
    print()
    print("Run defaults:")
    if run:
        preferred = ["steps", "dt", "seed", "ensemble", "initial_temperature", "sample_stride", "frame_stride"]
        ordered_keys = [key for key in preferred if key in run] + [key for key in run if key not in preferred]
        for key in ordered_keys:
            print(f"  {key}: {_fmt_num(run[key])}")
    else:
        print("  (none)")

    checks = public.get("checks") or []
    print()
    print(f"Checks ({len(checks)}):")
    if checks:
        for check in checks:
            if not isinstance(check, dict):
                check = getattr(check, "__dict__", {})
            label = check.get("label", "")
            kind = check.get("kind", "")
            extras = []
            for key in ("key", "max", "min"):
                if check.get(key) is not None:
                    extras.append(f"{key}={_fmt_num(check[key])}")
            suffix = f" ({', '.join(extras)})" if extras else ""
            print(f"  - [{kind}] {label}{suffix}")
            if check.get("description"):
                print(f"      {check['description']}")
    else:
        print("  (none)")
    return 0


def _default_output_dir(scenario_id: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(scenario_id)).strip("._") or "scenario"
    base = Path("die_runs") / f"{safe}-{stamp}"
    candidate = base
    suffix = 2
    while candidate.exists():
        candidate = Path("die_runs") / f"{safe}-{stamp}-{suffix}"
        suffix += 1
    return candidate


def _print_summary(summary: dict[str, Any], output: Path, saved: Any = None) -> None:
    print()
    print("Summary:")
    preferred = [
        "energy_initial",
        "energy_final",
        "energy_drift_percent",
        "temperature_mean",
        "temperature_final",
        "box_initial",
        "box_final",
    ]
    if isinstance(summary, dict):
        keys = [key for key in preferred if key in summary] + [
            key for key in summary if key not in preferred and key != "checks"
        ]
        for key in keys:
            value = summary[key]
            if isinstance(value, float):
                print(f"  {key}: {_fmt_num(value)}")
            else:
                print(f"  {key}: {value}")
        checks = summary.get("checks") or []
    else:
        checks = []
        print(f"  {summary}")
    if checks:
        print("Checks:")
        for check in checks:
            if not isinstance(check, dict):
                print(f"  [FAIL] {check}")
                continue
            passed = bool(check.get("passed"))
            label = check.get("label", "")
            value = check.get("value")
            value_text = f" (value={_fmt_num(value)})" if value is not None else ""
            print(f"  [{'PASS' if passed else 'FAIL'}] {label}{value_text}")
            if check.get("description"):
                print(f"      {check['description']}")
    final_path = Path(saved) if saved is not None else output
    print(f"Output: {final_path.resolve()}", flush=True)


def _cmd_run(args: argparse.Namespace) -> int:
    registry = _registry()
    try:
        scenario = registry.load_scenario(args.scenario_id, extra_content_dirs=_content_dirs(args.content))
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None
    try:
        overrides = _parse_overrides(args.sets)
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from None
    from .web.backend.limits import (
        MAX_DT,
        MAX_SEED,
        MAX_STEPS,
        NonFiniteDataError,
        check_finite_payload,
        find_nonfinite,
        validate_run_size,
    )

    if args.steps is not None and not (1 <= args.steps <= MAX_STEPS):
        raise SystemExit(f"error: --steps must be an integer between 1 and {MAX_STEPS:,}")
    if args.dt is not None and (not math.isfinite(args.dt) or args.dt <= 0 or args.dt > MAX_DT):
        raise SystemExit(
            f"error: --dt must be a positive finite number no greater than {MAX_DT:g} ps"
        )
    if args.seed is not None and not (0 <= args.seed <= MAX_SEED):
        raise SystemExit(f"error: --seed must be an integer between 0 and {MAX_SEED}")
    if args.frame_stride is not None and not (1 <= args.frame_stride <= MAX_STEPS):
        raise SystemExit(
            f"error: --frame-stride must be an integer between 1 and {MAX_STEPS:,}"
        )

    output = Path(args.output).expanduser() if args.output else _default_output_dir(args.scenario_id)
    if output.exists() and not output.is_dir():
        raise SystemExit(f"error: output path is not a directory: {output}")

    try:
        from .engine import scenario as scenario_module

        runner = scenario_module.ScenarioRunner(
            scenario,
            overrides=overrides,
            steps=args.steps,
            dt=args.dt,
            seed=args.seed,
            sample_stride=args.frame_stride,
            frame_stride=args.frame_stride,
        )
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None

    total = int(getattr(runner, "total_steps", 0) or 0)
    simulation = getattr(runner, "simulation", None)
    try:
        validate_run_size(
            total,
            getattr(simulation, "sample_stride", 1),
            getattr(simulation, "frame_stride", 1),
        )
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from None
    initial_bad = find_nonfinite(getattr(runner, "samples", []))
    if initial_bad is not None:
        raise SystemExit(
            f"error: initial state contains a non-finite value at {initial_bad}; "
            "check scenario parameters"
        )

    public = _scenario_public(scenario)
    started_at = datetime.now().astimezone().isoformat(timespec="seconds")
    if not args.quiet:
        title = public.get("title") or args.scenario_id
        print(f"scenario: {args.scenario_id} - {title}", flush=True)
        print(f"output: {output.resolve()}", flush=True)
        if overrides:
            print(
                "overrides: " + ", ".join(f"{key}={value}" for key, value in overrides.items()),
                flush=True,
            )

    interval = max(1, total // 10) if total > 0 else 1
    last_reported = -1
    samples_seen = len(getattr(runner, "samples", []) or [])
    try:
        while not getattr(runner, "finished", False) and int(getattr(runner, "step", 0) or 0) < total:
            outcome = runner.step_once()
            step = int(getattr(runner, "step", 0) or 0)
            samples = getattr(runner, "samples", None)
            new_samples = []
            if isinstance(samples, list) and len(samples) > samples_seen:
                new_samples = samples[samples_seen:]
                samples_seen = len(samples)
            events = getattr(outcome, "events", None)
            bad = find_nonfinite(new_samples)
            if bad is None and isinstance(events, list):
                bad = find_nonfinite(events)
            if bad is not None:
                raise SystemExit(
                    f"error: simulation produced a non-finite value at step {step} "
                    f"({bad}); reduce dt or check parameters"
                )
            if not args.quiet and (
                step == total or (step % interval == 0 and step != last_reported)
            ):
                percent = (100.0 * step / total) if total else 100.0
                print(f"  progress: {step}/{total} ({percent:.0f}%)", flush=True)
                last_reported = step
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None

    try:
        summary = runner.summary()
        if not isinstance(summary, dict):
            summary = {"summary": summary}
        check_finite_payload(
            {"summary": summary, "samples": list(getattr(runner, "samples", []) or [])},
            "simulation result",
        )
    except NonFiniteDataError as exc:
        raise SystemExit(f"error: {exc}; reduce dt or check parameters") from None
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None

    try:
        output.mkdir(parents=True, exist_ok=True)
        log_lines = [
            f"scenario: {args.scenario_id}",
            f"steps: {total}",
            f"overrides: {overrides or '{}'}",
            f"started_at: {started_at}",
        ]
        saved = runner.write_run_dir(
            output,
            status="finished",
            started_at=started_at,
            log_lines=log_lines,
        )
    except OSError as exc:
        raise SystemExit(f"error: cannot create output directory '{output}': {exc}") from None
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None

    _print_summary(summary, output, saved)
    return 0


def _format_validation_items(items: Iterable[Any]) -> list[str]:
    lines: list[str] = []
    for item in items or []:
        if isinstance(item, dict):
            message = item.get("message") or item.get("msg") or item.get("detail")
            if message is None:
                message = str(item)
            location = item.get("path") or item.get("target") or item.get("id")
            line = f"{location}: {message}" if location else str(message)
        else:
            line = str(item)
        lines.append(_sanitize_paths(line))
    return lines


def _cmd_validate(args: argparse.Namespace) -> int:
    registry = _registry()
    try:
        result = registry.validate_content(args.path, extra_content_dirs=_content_dirs(args.content))
    except Exception as exc:
        raise SystemExit(f"error: {exc}") from None

    def field(name: str, default: Any = None) -> Any:
        if isinstance(result, dict):
            return result.get(name, default)
        return getattr(result, name, default)

    ok = bool(field("ok", False))
    errors = list(field("errors", []) or [])
    warnings = list(field("warnings", []) or [])
    checked_scenarios = field("checked_scenarios", 0)
    checked_lessons = field("checked_lessons", 0)
    print("content validation")
    print(f"  scenarios checked: {checked_scenarios}")
    print(f"  lessons checked: {checked_lessons}")
    print(f"  warnings: {len(warnings)}")
    for line in _format_validation_items(warnings):
        print(f"  - {line}")
    print(f"  errors: {len(errors)}")
    for line in _format_validation_items(errors):
        print(f"  - {line}")
    if ok:
        print("OK: content valid")
        return 0
    print(f"FAILED: {len(errors)} error(s)")
    raise SystemExit(1)


# ---------------------------------------------------------------------------
# web helpers
# ---------------------------------------------------------------------------
def _free_port(host: str, port: int, tries: int = 10) -> int:
    value = _normalize_host(host)
    if not value:
        raise SystemExit("error: --host must not be empty")
    try:
        infos = socket.getaddrinfo(value, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError) as exc:
        detail = getattr(exc, "strerror", None) or str(exc)
        raise SystemExit(f"error: cannot resolve bind host {value!r}: {detail}") from None
    if not infos:
        raise SystemExit(f"error: cannot resolve bind host {value!r}")
    chosen = infos[0]
    if ":" not in value:
        for info in infos:
            if info[0] == socket.AF_INET:
                chosen = info
                break
    family, socktype, proto, _canonname, sockaddr = chosen
    bind_host = sockaddr[0]
    last = min(65535, port + max(1, tries) - 1)
    for candidate in range(port, last + 1):
        if family == socket.AF_INET6:
            address: tuple = (bind_host, candidate, sockaddr[2], sockaddr[3])
        else:
            address = (bind_host, candidate)
        with socket.socket(family, socktype, proto) as sock:
            try:
                sock.bind(address)
                return candidate
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE:
                    continue
                detail = exc.strerror or str(exc)
                raise SystemExit(
                    f"error: cannot bind to host {value!r} port {candidate}: {detail}"
                ) from None
    raise SystemExit(f"error: no free port in {port}..{last}")


def _validate_bind_host(host: str) -> str:
    value = _normalize_host(host)
    if not value:
        raise SystemExit("error: --host must not be empty")
    if any(char.isspace() for char in value):
        raise SystemExit(f"error: invalid bind host: {value!r}")
    try:
        infos = socket.getaddrinfo(value, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError) as exc:
        detail = getattr(exc, "strerror", None) or str(exc)
        raise SystemExit(f"error: cannot resolve bind host {value!r}: {detail}") from None
    if not infos:
        raise SystemExit(f"error: cannot resolve bind host {value!r}")
    return value


def _is_loopback_host(host: str) -> bool:
    name = _normalize_host(host).lower().rstrip(".")
    if name in LOOPBACK_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped.is_loopback
    return address.is_loopback


def _browse_root(root_arg: str | None, is_local: bool) -> str:
    if root_arg:
        return os.path.abspath(os.path.expanduser(root_arg))
    return "" if is_local else os.getcwd()


def _is_usable_ipv4(ip: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError:
        return False
    return not (addr.is_loopback or addr.is_unspecified)


def _collect_ipv4(target: set[str], value: Any) -> None:
    text = str(value or "").strip().split("%")[0]
    if not text:
        return
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if isinstance(address, ipaddress.IPv4Address) and _is_usable_ipv4(str(address)):
        target.add(str(address))


def _probe_ipv4() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(IPV4_PROBE_TARGET)
            return sock.getsockname()[0]
    except Exception:
        return ""


def _getaddrinfo_safe(host: str, port: Any, family: int = 0) -> list:
    kwargs: dict[str, Any] = {"type": socket.SOCK_STREAM}
    if family:
        kwargs["family"] = family
    try:
        return list(socket.getaddrinfo(host, port, **kwargs))
    except TypeError:
        try:
            infos = list(socket.getaddrinfo(host, port))
        except Exception:
            return []
        if family:
            return [info for info in infos if info[0] == family]
        return infos
    except (OSError, socket.gaierror):
        return []


def _local_ipv4s() -> list[str]:
    found: set[str] = set()
    hostname = socket.gethostname()
    for info in _getaddrinfo_safe(hostname, None, socket.AF_INET):
        try:
            _collect_ipv4(found, info[4][0])
        except (IndexError, TypeError):
            continue
    try:
        for address in socket.gethostbyname_ex(hostname)[2]:
            _collect_ipv4(found, address)
    except (OSError, socket.gaierror):
        pass
    # Enumerate every IPv4 interface address on POSIX systems (multi-NIC/offline).
    try:
        import fcntl
        import struct

        for _index, name in socket.if_nameindex():
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                try:
                    request = struct.pack("256s", name.encode("utf-8")[:15])
                    result = fcntl.ioctl(sock.fileno(), 0x8915, request)
                    _collect_ipv4(found, socket.inet_ntoa(result[20:24]))
                except OSError:
                    continue
    except (ImportError, AttributeError, OSError):
        pass
    probe = _probe_ipv4()
    if probe:
        _collect_ipv4(found, probe)
    return sorted(found)


def _local_ipv6s() -> list[str]:
    found: list[str] = []
    for info in _getaddrinfo_safe(socket.gethostname(), None, socket.AF_INET6):
        try:
            address = str(info[4][0]).split("%")[0].lower()
            parsed = ipaddress.IPv6Address(address)
        except (IndexError, TypeError, ValueError):
            continue
        if parsed.is_loopback or parsed.is_unspecified or parsed.is_link_local:
            continue
        if address not in found:
            found.append(address)
    return found


def _allowed_hosts(host: str) -> list[str]:
    hosts = [LOCAL_HOST, "localhost", "::1"] + _local_ipv4s() + _local_ipv6s()
    name = _normalize_host(host).lower().rstrip(".")
    if name and name not in WILDCARD_HOSTS:
        hosts.append(name)
    return list(dict.fromkeys(hosts))


def _url_host(host: str) -> str:
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def _access_urls(host: str, port: int) -> list[str]:
    name = _normalize_host(host)
    if not name:
        return []
    if name in WILDCARD_HOSTS:
        urls = [f"http://{LOCAL_HOST}:{port}"]
        if name == "::":
            urls.append(f"http://[::1]:{port}")
        urls += [f"http://{ip}:{port}" for ip in _local_ipv4s()]
    elif _is_loopback_host(name):
        urls = [f"http://{_url_host(name)}:{port}"]
    else:
        urls = [f"http://{_url_host(name)}:{port}"]
    return list(dict.fromkeys(urls))


def _print_web_banner(
    urls: Sequence[str],
    *,
    token_suffix: str,
    host: str,
    token: str,
    root: str,
    runs_dir: str,
    is_local: bool,
) -> None:
    for url in urls:
        print(f"[INFO] DuIvyEngine web serving at {url}{token_suffix}", flush=True)
    print(f"[INFO] root: {root if root else '(unrestricted, loopback only)'}", flush=True)
    print(f"[INFO] runs dir: {runs_dir}", flush=True)
    print(f"[INFO] token: {token if token else '(none)'}", flush=True)
    if not is_local:
        print(
            f"[WARN] binding to {host}: reachable from the network; token protects access",
            flush=True,
        )
    print("[INFO] press Ctrl+C to stop", flush=True)


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:
        pass


def _wait_for_server_ready(
    host: str, port: int, timeout: float = 5.0, interval: float = 0.05
) -> bool:
    probe_host = str(host or "").strip()
    if not probe_host or probe_host in WILDCARD_HOSTS:
        probe_host = LOCAL_HOST
    elif probe_host.lower().rstrip(".") == "localhost":
        probe_host = LOCAL_HOST
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        try:
            with socket.create_connection((probe_host, int(port)), timeout=min(0.25, max(0.05, remaining))):
                return True
        except OSError:
            if deadline - time.monotonic() <= 0:
                return False
            time.sleep(max(0.005, float(interval)))


def _schedule_browser_open(
    url: str, host: str, port: int, timeout: float = 5.0
) -> threading.Thread:
    def _worker() -> None:
        if _wait_for_server_ready(host, port, timeout=timeout):
            _open_browser(url)

    thread = threading.Thread(target=_worker, name="die-browser-open", daemon=True)
    thread.start()
    return thread


def _cmd_web(args: argparse.Namespace) -> int:
    if not 1 <= args.port <= 65535:
        raise SystemExit("error: --port must be between 1 and 65535")
    host = _validate_bind_host(args.host)
    port = _free_port(host, args.port)
    is_local = _is_loopback_host(host)
    token = args.token or ("" if is_local else secrets.token_urlsafe(WEB_TOKEN_BYTES))
    root = _browse_root(args.root, is_local)
    runs_dir = os.path.abspath(os.path.expanduser(args.runs_dir)) if args.runs_dir else os.path.abspath(os.path.join(os.getcwd(), "die_runs"))
    allowed_hosts = _allowed_hosts(host)
    urls = _access_urls(host, port)
    token_suffix = f"?token={quote(token, safe='')}" if token else ""

    from .web.backend.server import create_app

    app = create_app(
        content_dirs=_content_dirs(args.content),
        runs_dir=runs_dir,
        token=token,
        root=root,
        allowed_hosts=allowed_hosts,
    )
    _print_web_banner(
        urls,
        token_suffix=token_suffix,
        host=host,
        token=token,
        root=root,
        runs_dir=runs_dir,
        is_local=is_local,
    )

    if is_local and not args.no_browser:
        _schedule_browser_open(urls[0] + token_suffix, host, port)

    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = args.handler(args)
    except SystemExit as exc:
        if isinstance(exc.code, str) and exc.code:
            cleaned = _sanitize_paths(exc.code)
            if cleaned != exc.code:
                raise SystemExit(cleaned) from None
        raise
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    except Exception as exc:
        raise SystemExit(f"error: {_sanitize_paths(exc)}") from None
    return int(result or 0)


if __name__ == "__main__":
    raise SystemExit(main())
