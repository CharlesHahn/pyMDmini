"""Content registry: scenario/lesson discovery, loading, and validation."""

from __future__ import annotations

import copy
import json
import math
import numbers
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .observables import observable_value
from .pipeline import Simulation
from .scenario import Scenario, ScenarioError

_JSON_OBJECT_ERROR = "expected a JSON object"


@dataclass
class ValidationResult:
    """Outcome of content validation."""

    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_scenarios: int = 0
    checked_lessons: int = 0


def builtin_content_dir() -> Path:
    """Return the packaged built-in content directory."""
    return Path(__file__).resolve().parent.parent / "content"


def content_dirs(extra: Any = None) -> list[Path]:
    """Return content roots: built-in directory followed by any extra dirs.

    ``extra`` may be a single path, a string, or an iterable of paths.
    Later directories take precedence when the same lesson directory name
    exists in multiple roots.
    """
    raw_extras: list[Any]
    if extra is None:
        raw_extras = []
    elif isinstance(extra, (str, Path)):
        raw_extras = [extra]
    else:
        raw_extras = list(extra)
    out: list[Path] = []
    seen: set[Path] = set()
    for item in [builtin_content_dir(), *raw_extras]:
        path = Path(item).expanduser().resolve()
        if path not in seen:
            seen.add(path)
            out.append(path)
    return out


def _root_list(extra: Any = None) -> list[Path]:
    dirs = content_dirs(extra)
    for path in dirs[1:]:
        if not path.exists() or not path.is_dir():
            raise FileNotFoundError(f"content directory not found: {path}")
    return dirs


def _lesson_dirs_in_root(root: Path) -> list[Path]:
    lessons_dir = root / "lessons"
    if lessons_dir.is_dir():
        return sorted(p for p in lessons_dir.iterdir() if p.is_dir())
    if (root / "scenario.json").is_file() or (root / "lesson.json").is_file():
        return [root]
    if root.is_dir():
        return sorted(
            p
            for p in root.iterdir()
            if p.is_dir()
            and ((p / "scenario.json").is_file() or (p / "lesson.json").is_file())
        )
    return []


def _collect_lesson_dirs(extra: Any = None) -> dict[str, Path]:
    """Map lesson directory name -> directory, with later roots overriding."""
    mapping: dict[str, Path] = {}
    for root in _root_list(extra):
        if not root.is_dir():
            continue
        for lesson_dir in _lesson_dirs_in_root(root):
            mapping[lesson_dir.name] = lesson_dir
    return mapping


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScenarioError(f"cannot read {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ScenarioError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ScenarioError(f"{path}: {_JSON_OBJECT_ERROR}")
    return dict(data)


def _load_scenario_file(path: Path) -> Scenario:
    scenario = Scenario.from_file(path)
    parent_name = path.parent.name
    if path.name == "scenario.json" and parent_name and scenario.id != parent_name:
        raise ScenarioError(
            f"{path}: scenario id {scenario.id!r} does not match directory name {parent_name!r}"
        )
    return scenario


def list_scenarios(extra_content_dirs: Any = None) -> list[Scenario]:
    """List all scenarios sorted by ``(order, id)``."""
    scenarios: list[Scenario] = []
    for lesson_dir in _collect_lesson_dirs(extra_content_dirs).values():
        scenario_path = lesson_dir / "scenario.json"
        if scenario_path.is_file():
            scenarios.append(_load_scenario_file(scenario_path))
    scenarios.sort(key=lambda scenario: (scenario.order, scenario.id))
    return scenarios


def load_scenario(scenario_id: str, extra_content_dirs: Any = None) -> Scenario:
    """Load one scenario by id; raises ``KeyError`` when it does not exist."""
    if not isinstance(scenario_id, str) or not scenario_id:
        raise KeyError(f"scenario not found: {scenario_id!r}")
    lesson_dir = _collect_lesson_dirs(extra_content_dirs).get(scenario_id)
    if lesson_dir is None:
        raise KeyError(f"scenario not found: {scenario_id}")
    scenario_path = lesson_dir / "scenario.json"
    if not scenario_path.is_file():
        raise KeyError(f"scenario {scenario_id!r} has no scenario.json")
    scenario = Scenario.from_file(scenario_path)
    if scenario.id != scenario_id:
        raise ScenarioError(
            f"{scenario_path}: scenario id {scenario.id!r} does not match directory name "
            f"{scenario_id!r}"
        )
    return scenario


def _merge_lesson(lesson_data: Mapping[str, Any], scenario: Scenario) -> dict[str, Any]:
    merged = copy.deepcopy(dict(lesson_data))
    public = scenario.to_public_dict()
    for key in ("id", "title", "category", "order", "summary", "concepts", "tags"):
        if key not in merged and key in public:
            merged[key] = copy.deepcopy(public[key])
    merged["difficulty"] = public["difficulty"]
    merged["run"] = copy.deepcopy(public["run"])
    merged["steps"] = public["run"]["steps"]
    merged["dt"] = public["run"]["dt"]
    merged["ensemble"] = public["run"]["ensemble"]
    merged["parameters"] = copy.deepcopy(public["parameters"])
    merged["observables"] = copy.deepcopy(public["observables"])
    merged["checks"] = copy.deepcopy(public["checks"])
    return merged


def _load_lesson_pair(lesson_dir: Path, lesson_id: str) -> dict[str, Any]:
    lesson_path = lesson_dir / "lesson.json"
    scenario_path = lesson_dir / "scenario.json"
    if not lesson_path.is_file():
        raise KeyError(f"lesson {lesson_id!r} has no lesson.json")
    lesson_data = _read_json_object(lesson_path)
    if not scenario_path.is_file():
        raise ScenarioError(f"{lesson_id!r}: missing scenario.json in {lesson_dir}")
    scenario = Scenario.from_file(scenario_path)
    if scenario.id != lesson_id:
        raise ScenarioError(
            f"{scenario_path}: scenario id {scenario.id!r} does not match lesson id {lesson_id!r}"
        )
    if "id" in lesson_data and lesson_data["id"] != lesson_id:
        raise ScenarioError(
            f"{lesson_path}: lesson id {lesson_data['id']!r} does not match lesson id {lesson_id!r}"
        )
    return _merge_lesson(lesson_data, scenario)


def list_lessons(extra_content_dirs: Any = None) -> list[dict[str, Any]]:
    """Return merged lesson metadata dicts sorted by ``(order, id)``."""
    lessons: list[dict[str, Any]] = []
    for lesson_id, lesson_dir in _collect_lesson_dirs(extra_content_dirs).items():
        if not (lesson_dir / "lesson.json").is_file():
            continue
        lessons.append(_load_lesson_pair(lesson_dir, lesson_id))
    lessons.sort(key=lambda item: (item.get("order", 100), item.get("id", "")))
    return lessons


def load_lesson(lesson_id: str, extra_content_dirs: Any = None) -> dict[str, Any]:
    """Load one merged lesson dict by id; raises ``KeyError`` if absent."""
    if not isinstance(lesson_id, str) or not lesson_id:
        raise KeyError(f"lesson not found: {lesson_id!r}")
    lesson_dir = _collect_lesson_dirs(extra_content_dirs).get(lesson_id)
    if lesson_dir is None:
        raise KeyError(f"lesson not found: {lesson_id}")
    return _load_lesson_pair(lesson_dir, lesson_id)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate_scenario_path(
    path: Path,
    result: ValidationResult,
    *,
    check_dir_name: bool = True,
) -> Scenario | None:
    result.checked_scenarios += 1
    label = str(path)
    try:
        scenario = Scenario.from_file(path)
    except ScenarioError as exc:
        result.errors.append(f"{label}: {exc}")
        return None
    if check_dir_name and path.name == "scenario.json":
        parent_name = path.parent.name
        if parent_name and scenario.id != parent_name:
            result.errors.append(
                f"{label}: scenario id {scenario.id!r} does not match directory name "
                f"{parent_name!r}"
            )
    try:
        simulation = Simulation(scenario)
        sample = simulation.sample()
    except Exception as exc:  # noqa: BLE001 - report any construction problem as validation error
        result.errors.append(f"{label}: failed to construct initial simulation: {exc}")
        return scenario
    for observable in scenario.observables:
        key = str(observable["key"])
        try:
            value = observable_value(sample, key)
        except KeyError:
            result.warnings.append(
                f"{label}: observable {key!r} not found in initial snapshot"
            )
            continue
        if value is None:
            result.warnings.append(
                f"{label}: observable {key!r} is null in initial snapshot"
            )
    for check in scenario.checks:
        if check["kind"] == "observable_mean":
            key = str(check["key"])
            try:
                value = observable_value(sample, key)
            except KeyError:
                result.errors.append(
                    f"{label}: check {check['label']!r} references unknown observable {key!r}"
                )
                continue
            if value is None:
                result.errors.append(
                    f"{label}: check {check['label']!r} references observable {key!r} "
                    "which is null in the initial snapshot"
                )
    return scenario


def _validate_lesson_path(
    path: Path,
    result: ValidationResult,
    *,
    check_dir_name: bool = True,
) -> dict[str, Any] | None:
    result.checked_lessons += 1
    label = str(path)
    try:
        data = _read_json_object(path)
    except ScenarioError as exc:
        result.errors.append(f"{label}: {exc}")
        return None

    def require_str(field_name: str, *, allow_empty: bool = False) -> None:
        if field_name not in data:
            result.errors.append(f"{label}: missing required field {field_name!r}")
            return
        value = data[field_name]
        if not isinstance(value, str):
            result.errors.append(f"{label}: field {field_name!r} must be a string")
        elif not allow_empty and not value.strip():
            result.errors.append(f"{label}: field {field_name!r} must not be empty")

    require_str("id")
    require_str("title")
    require_str("subtitle")
    require_str("category")
    require_str("summary")
    if "order" not in data:
        result.errors.append(f"{label}: missing required field 'order'")
    elif (
        isinstance(data["order"], bool)
        or not isinstance(data["order"], numbers.Real)
        or not math.isfinite(float(data["order"]))
    ):
        result.errors.append(f"{label}: field 'order' must be a finite number")

    for field_name in ("concepts", "tags"):
        if field_name not in data:
            result.errors.append(f"{label}: missing required field {field_name!r}")
            continue
        value = data[field_name]
        if not isinstance(value, list) or not value:
            result.errors.append(
                f"{label}: field {field_name!r} must be a non-empty list of strings"
            )
        elif any(not isinstance(item, str) or not item.strip() for item in value):
            result.errors.append(
                f"{label}: field {field_name!r} must contain non-empty strings"
            )
        elif len(set(value)) != len(value):
            result.errors.append(
                f"{label}: field {field_name!r} must not contain duplicates"
            )

    if "questions" not in data:
        result.errors.append(f"{label}: missing required field 'questions'")
    else:
        questions = data["questions"]
        if not isinstance(questions, list):
            result.errors.append(f"{label}: field 'questions' must be a list of strings")
        elif not 2 <= len(questions) <= 4:
            result.errors.append(
                f"{label}: field 'questions' must contain between 2 and 4 items, "
                f"got {len(questions)}"
            )
        elif any(not isinstance(item, str) or not item.strip() for item in questions):
            result.errors.append(
                f"{label}: field 'questions' must contain non-empty strings"
            )

    if "sections" not in data:
        result.errors.append(f"{label}: missing required field 'sections'")
    else:
        sections = data["sections"]
        if not isinstance(sections, list):
            result.errors.append(f"{label}: field 'sections' must be a list")
        elif not 3 <= len(sections) <= 5:
            result.errors.append(
                f"{label}: field 'sections' must contain between 3 and 5 items, "
                f"got {len(sections)}"
            )
        else:
            for idx, section in enumerate(sections):
                sec_label = f"{label}: sections[{idx}]"
                if not isinstance(section, Mapping):
                    result.errors.append(f"{sec_label} must be an object")
                    continue
                heading = section.get("heading")
                if not isinstance(heading, str) or not heading.strip():
                    result.errors.append(f"{sec_label}.heading must be a non-empty string")
                html = section.get("html")
                if not isinstance(html, str) or not html.strip():
                    result.errors.append(f"{sec_label}.html must be a non-empty string")

    if check_dir_name and path.name == "lesson.json":
        parent_name = path.parent.name
        lesson_id = data.get("id")
        if parent_name and isinstance(lesson_id, str) and lesson_id != parent_name:
            result.errors.append(
                f"{label}: lesson id {lesson_id!r} does not match directory name {parent_name!r}"
            )
    return data


def _scan_units(root: Path) -> list[Path]:
    return _lesson_dirs_in_root(root)


def validate_content(target: Any = None, extra_content_dirs: Any = None) -> ValidationResult:
    """Validate built-in content or a specific content path/directory.

    ``target`` may be ``None`` (validate packaged content plus extras), a
    content root directory, a lesson directory, or a ``scenario.json`` /
    ``lesson.json`` file.  Errors block validity; warnings (such as unknown
    observable keys) do not.
    """
    result = ValidationResult(ok=True)
    errors = result.errors
    warnings = result.warnings

    extra_roots: list[Path] = []
    if extra_content_dirs is not None:
        raw_extras = (
            [extra_content_dirs]
            if isinstance(extra_content_dirs, (str, Path))
            else list(extra_content_dirs)
        )
        for item in raw_extras:
            root = Path(item).expanduser().resolve()
            if not root.is_dir():
                errors.append(f"{root}: extra content directory not found")
            else:
                extra_roots.append(root)

    units: list[Path] = []
    single_files: list[Path] = []
    empty_target_dir: Path | None = None

    if target is not None:
        target_path = Path(target).expanduser().resolve()
        if not target_path.exists():
            errors.append(f"{target_path}: target path not found")
        elif target_path.is_file():
            if target_path.name in ("scenario.json", "lesson.json"):
                single_files.append(target_path)
            else:
                errors.append(
                    f"{target_path}: target file must be named scenario.json or lesson.json"
                )
        else:
            if (target_path / "scenario.json").is_file() or (
                target_path / "lesson.json"
            ).is_file():
                units.append(target_path)
            else:
                scanned = _scan_units(target_path)
                if scanned:
                    units.extend(scanned)
                else:
                    empty_target_dir = target_path
        for root in extra_roots:
            units.extend(_scan_units(root))
    else:
        roots = [builtin_content_dir(), *extra_roots]
        seen_roots: set[Path] = set()
        for root in roots:
            if root in seen_roots:
                continue
            seen_roots.add(root)
            if root.is_dir():
                units.extend(_scan_units(root))

    if empty_target_dir is not None and not errors:
        errors.append(f"{empty_target_dir}: no scenario.json or lesson.json found")

    unique_units: list[Path] = []
    seen_units: set[Path] = set()
    for unit in units:
        resolved = unit.resolve()
        if resolved not in seen_units:
            seen_units.add(resolved)
            unique_units.append(unit)

    for file_path in single_files:
        if file_path.name == "scenario.json":
            _validate_scenario_path(file_path, result, check_dir_name=False)
            sibling = file_path.parent / "lesson.json"
            if sibling.is_file():
                _validate_lesson_path(sibling, result, check_dir_name=False)
        else:
            _validate_lesson_path(file_path, result, check_dir_name=False)
            sibling = file_path.parent / "scenario.json"
            if sibling.is_file():
                _validate_scenario_path(sibling, result, check_dir_name=False)

    for directory in unique_units:
        scenario_path = directory / "scenario.json"
        lesson_path = directory / "lesson.json"
        scenario: Scenario | None = None
        lesson_data: dict[str, Any] | None = None
        if scenario_path.is_file():
            scenario = _validate_scenario_path(scenario_path, result)
        else:
            errors.append(f"{directory}: missing scenario.json")
        if lesson_path.is_file():
            lesson_data = _validate_lesson_path(lesson_path, result)
        else:
            errors.append(f"{directory}: missing lesson.json")
        if scenario is not None and lesson_data is not None:
            for field_name in ("title", "category", "order"):
                if field_name in lesson_data and lesson_data[field_name] != getattr(
                    scenario, field_name
                ):
                    warnings.append(
                        f"{directory}: lesson.json {field_name}="
                        f"{lesson_data[field_name]!r} differs from scenario "
                        f"{getattr(scenario, field_name)!r}"
                    )

    if not single_files and not unique_units and not errors:
        errors.append("no scenarios or lessons found to validate")
    result.ok = not errors
    return result
