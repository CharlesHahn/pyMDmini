"""Load teaching content for pages and API responses.

The engine registry remains the single source of truth for scenario and
lesson parsing.  ``Catalog`` adds only what the web layer needs: a lesson
navigation list, scenario public dictionaries, and lazily loaded raw lesson
payloads.  Caching is per-instance so a new ``load_catalog`` call always
sees the current content on disk.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from ...engine import registry


def normalize_content_dirs(content_dirs: Any) -> list[Path] | None:
    """Normalise a single directory or an iterable of directories to paths."""
    if content_dirs is None:
        return None
    if isinstance(content_dirs, (str, Path)):
        items: Iterable[Any] = [content_dirs]
    else:
        items = content_dirs
    result = [Path(item).expanduser() for item in items if item is not None and str(item).strip()]
    return result or None


def _run_defaults(scenario_public: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(scenario_public, dict):
        return {}
    run = scenario_public.get("run")
    return run if isinstance(run, dict) else {}


class Catalog:
    """In-memory view of the lessons and scenarios available to the web app."""

    def __init__(self, extra_content_dirs: Any = None) -> None:
        self.extra_content_dirs = normalize_content_dirs(extra_content_dirs)
        self._loaded = False
        self._lesson_entries: list[dict[str, Any]] = []
        self._raw_lessons: dict[str, dict[str, Any]] = {}
        self._scenario_dicts: dict[str, dict[str, Any]] = {}
        self._scenarios: dict[str, Any] = {}
        self._lesson_scenario_ids: dict[str, str] = {}

    # -- loading -----------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self.reload()

    def reload(self) -> "Catalog":
        """Rebuild all cached views from the engine registry."""
        self._loaded = False
        lesson_items = registry.list_lessons(extra_content_dirs=self.extra_content_dirs) or []
        scenario_items = registry.list_scenarios(extra_content_dirs=self.extra_content_dirs) or []

        scenario_dicts: dict[str, dict[str, Any]] = {}
        scenarios: dict[str, Any] = {}
        for scenario in scenario_items:
            try:
                public = scenario.to_public_dict()
            except Exception:
                public = {}
            scenario_id = str(public.get("id") or getattr(scenario, "id", "") or "")
            if not scenario_id:
                continue
            public = dict(public)
            public.setdefault("id", scenario_id)
            scenario_dicts[scenario_id] = public
            scenarios[scenario_id] = scenario

        entries: list[dict[str, Any]] = []
        lesson_scenario_ids: dict[str, str] = {}
        for item in lesson_items:
            if not isinstance(item, dict):
                continue
            meta = dict(item)
            lesson_id = str(meta.get("id") or meta.get("lesson_id") or meta.get("scenario_id") or "")
            if not lesson_id:
                continue
            scenario_id = str(meta.get("scenario_id") or meta.get("scenario") or lesson_id)
            public = scenario_dicts.get(scenario_id) or scenario_dicts.get(lesson_id)
            if public is not None:
                scenario_id = str(public.get("id", scenario_id))
            lesson_scenario_ids[lesson_id] = scenario_id
            entry = self._build_nav_entry(lesson_id, meta, public)
            entries.append(entry)

        entries.sort(key=lambda item: (item.get("order", 9999), str(item.get("id", ""))))
        self._lesson_entries = entries
        self._lesson_scenario_ids = lesson_scenario_ids
        self._scenario_dicts = scenario_dicts
        self._scenarios = scenarios
        self._raw_lessons = {}
        self._loaded = True
        return self

    @staticmethod
    def _build_nav_entry(
        lesson_id: str,
        meta: dict[str, Any],
        scenario_public: dict[str, Any] | None,
    ) -> dict[str, Any]:
        entry: dict[str, Any] = {"id": lesson_id}
        for key in (
            "title",
            "subtitle",
            "category",
            "order",
            "difficulty",
            "summary",
            "concepts",
            "tags",
            "scenario_id",
        ):
            if meta.get(key) is not None:
                entry[key] = meta[key]
        run = _run_defaults(scenario_public)
        if scenario_public is not None:
            for key in ("title", "category", "difficulty", "summary", "concepts", "tags"):
                if entry.get(key) in (None, "") and scenario_public.get(key) is not None:
                    entry[key] = scenario_public[key]
            entry.setdefault("scenario_id", scenario_public.get("id", lesson_id))
            entry["param_count"] = len(scenario_public.get("parameters") or [])
            if run:
                entry["steps"] = run.get("steps")
                entry["dt"] = run.get("dt")
                entry["ensemble"] = run.get("ensemble")
        entry["title"] = entry.get("title") or lesson_id
        entry["category"] = entry.get("category") or "未分类"
        entry.setdefault("order", 9999)
        entry.setdefault("scenario_id", lesson_id)
        return entry

    # -- lookups -----------------------------------------------------------
    @property
    def lessons(self) -> list[dict[str, Any]]:
        """Navigation entries (sorted by order then id)."""
        self._ensure_loaded()
        return [dict(entry) for entry in self._lesson_entries]

    @property
    def scenario_dicts(self) -> list[dict[str, Any]]:
        self._ensure_loaded()
        return [dict(item) for item in self._scenario_dicts.values()]

    @property
    def scenarios_public(self) -> dict[str, dict[str, Any]]:
        self._ensure_loaded()
        return dict(self._scenario_dicts)

    @property
    def raw_lessons(self) -> dict[str, dict[str, Any]]:
        self._ensure_loaded()
        return {lesson_id: self.get_lesson(lesson_id) for lesson_id in self._lesson_scenario_ids}

    def get_lesson_meta(self, lesson_id: str) -> dict[str, Any] | None:
        self._ensure_loaded()
        for entry in self._lesson_entries:
            if entry.get("id") == lesson_id:
                return dict(entry)
        return None

    def get_lesson(self, lesson_id: str) -> dict[str, Any] | None:
        """Return raw lesson dict (including sections/questions) or None."""
        self._ensure_loaded()
        if lesson_id in self._raw_lessons:
            return self._raw_lessons[lesson_id]
        try:
            lesson = registry.load_lesson(lesson_id, extra_content_dirs=self.extra_content_dirs)
        except Exception:
            return None
        if not isinstance(lesson, dict):
            return None
        lesson = dict(lesson)
        lesson.setdefault("id", lesson_id)
        meta = self.get_lesson_meta(lesson_id) or {}
        for key in ("title", "subtitle", "category", "order", "difficulty", "summary", "concepts", "tags"):
            if lesson.get(key) in (None, "") and meta.get(key) is not None:
                lesson[key] = meta[key]
        self._raw_lessons[lesson_id] = lesson
        return lesson

    def get_scenario_public(self, scenario_id: str, *, lesson_id: str | None = None) -> dict[str, Any] | None:
        self._ensure_loaded()
        if lesson_id and lesson_id in self._lesson_scenario_ids:
            scenario_id = self._lesson_scenario_ids[lesson_id] or scenario_id
        if scenario_id in self._scenario_dicts:
            return dict(self._scenario_dicts[scenario_id])
        if lesson_id and lesson_id in self._scenario_dicts:
            return dict(self._scenario_dicts[lesson_id])
        return None

    def scenario_id_for_lesson(self, lesson_id: str) -> str | None:
        self._ensure_loaded()
        if lesson_id in self._lesson_scenario_ids:
            return self._lesson_scenario_ids[lesson_id]
        if lesson_id in self._scenario_dicts:
            return lesson_id
        return None

    def get_scenario(self, scenario_id: str) -> Any | None:
        self._ensure_loaded()
        if scenario_id in self._scenarios:
            return self._scenarios[scenario_id]
        try:
            scenario = registry.load_scenario(scenario_id, extra_content_dirs=self.extra_content_dirs)
        except Exception:
            return None
        self._scenarios[scenario_id] = scenario
        try:
            public = dict(scenario.to_public_dict())
            public.setdefault("id", scenario_id)
            self._scenario_dicts.setdefault(scenario_id, public)
        except Exception:
            pass
        return scenario

    def build_page_data(self, lesson: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
        return {"lesson": lesson, "scenario": scenario}


def load_catalog(extra_content_dirs: Any = None) -> Catalog:
    """Load a fresh catalog (existing instances are unaffected)."""
    catalog = Catalog(extra_content_dirs=extra_content_dirs)
    catalog.reload()
    return catalog
