"""Shared runtime limits and finite-number validation helpers."""

from __future__ import annotations

import json
import math
import numbers
import re
from typing import Any

# Request/runtime caps shared by the CLI and the web session manager.
MAX_STEPS = 100_000
MAX_DT = 1.0  # ps; much larger than any physically meaningful MD time step
MAX_SEED = 2**32 - 1
MAX_SAMPLES = 50_000
MAX_FRAMES = 10_000
MAX_SESSIONS = 64
DEFAULT_SESSION_TTL = 3600.0
DEFAULT_IDLE_TTL = 900.0
MAX_BODY_BYTES = 2 * 1024 * 1024
DEFAULT_DEMO_FPS = 8
MAX_DEMO_FPS = 60

_ABS_PATH_TOKEN_RE = re.compile(
    r"(?<![\w.~:/-])/(?:[^\s:'\",;()\[\]{}<>]+/)*([^\s:'\",;()\[\]{}<>/]+)"
)


def sanitize_text_paths(text: Any) -> str:
    """Shorten absolute filesystem paths in log/error text to basenames."""

    def _replace(match: re.Match[str]) -> str:
        return match.group(1) or "..."

    return _ABS_PATH_TOKEN_RE.sub(_replace, str(text))


def parse_demo_fps(value: Any) -> int | float:
    """Validate a demo playback FPS value (0..60, finite number, not bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"demo_fps must be a finite number between 0 and {MAX_DEMO_FPS}"
        )
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0 or numeric > MAX_DEMO_FPS:
        raise ValueError(
            f"demo_fps must be a finite number between 0 and {MAX_DEMO_FPS}"
        )
    return int(numeric) if numeric.is_integer() else numeric


def resolve_demo_fps(request_value: Any, scenario_run: Any) -> int | float:
    """Resolve demo_fps from a request override or scenario default (fallback 8)."""
    if request_value is not None:
        return parse_demo_fps(request_value)
    raw = scenario_run.get("demo_fps") if isinstance(scenario_run, dict) else None
    if raw is None:
        return DEFAULT_DEMO_FPS
    try:
        return parse_demo_fps(raw)
    except ValueError:
        return DEFAULT_DEMO_FPS


def coerce_frame_stride(value: Any, default: int = 1) -> int:
    """Return a positive integer frame stride, falling back to ``default``."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, numbers.Integral):
        stride = int(value)
    elif isinstance(value, numbers.Real):
        numeric = float(value)
        if not math.isfinite(numeric) or not numeric.is_integer():
            return default
        stride = int(numeric)
    else:
        return default
    return stride if stride >= 1 else default


def compute_total_frames(total_steps: int, frame_stride: int) -> int:
    steps = int(total_steps)
    stride = coerce_frame_stride(frame_stride)
    return 1 + math.ceil(steps / stride) if steps > 0 else 1


class NonFiniteDataError(ValueError):
    """Raised when simulation results contain NaN/inf or cannot be serialized."""


def find_nonfinite(value: Any, path: str = "") -> str | None:
    """Return the dotted path of the first NaN/inf number in *value*, if any."""
    if value is None or isinstance(value, (bool, str, bytes, bytearray)):
        return None
    if isinstance(value, numbers.Integral):
        return None
    if isinstance(value, numbers.Real):
        try:
            finite = math.isfinite(float(value))
        except (TypeError, ValueError, OverflowError):
            return path or "value"
        return None if finite else (path or "value")
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            found = find_nonfinite(item, child)
            if found is not None:
                return found
        return None
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            found = find_nonfinite(item, f"{path}[{index}]")
            if found is not None:
                return found
        return None
    return None


def check_finite_payload(value: Any, label: str = "result") -> None:
    """Raise :class:`NonFiniteDataError` if *value* holds NaN/inf or bad JSON types."""
    bad = find_nonfinite(value)
    if bad is not None:
        raise NonFiniteDataError(f"{label} contains a non-finite value at {bad}")
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise NonFiniteDataError(f"{label} is not strict JSON serializable: {exc}") from None


def validate_run_size(total_steps: int, sample_stride: Any = 1, frame_stride: Any = 1) -> None:
    """Reject step counts that would generate an unreasonable amount of data."""
    total = int(total_steps)
    if total < 1:
        raise ValueError("steps must be a positive integer")
    if total > MAX_STEPS:
        raise ValueError(f"steps must be no greater than {MAX_STEPS:,}")
    try:
        s_stride = int(sample_stride)
    except (TypeError, ValueError):
        s_stride = 1
    try:
        f_stride = int(frame_stride)
    except (TypeError, ValueError):
        f_stride = 1
    s_stride = max(1, s_stride)
    f_stride = max(1, f_stride)
    n_samples = 1 + math.ceil(total / s_stride)
    n_frames = 1 + math.ceil(total / f_stride)
    if n_samples > MAX_SAMPLES:
        raise ValueError(
            f"steps={total} would generate {n_samples} samples (limit {MAX_SAMPLES}); "
            "increase sample_stride or reduce steps"
        )
    if n_frames > MAX_FRAMES:
        raise ValueError(
            f"steps={total} would generate {n_frames} frames (limit {MAX_FRAMES}); "
            "increase frame_stride or reduce steps"
        )
