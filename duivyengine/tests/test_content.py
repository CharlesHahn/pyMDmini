"""Tests for built-in teaching content: scenarios, lessons, schemas, and physics.

The suite checks the packaged content under ``duivyengine/content`` through the
public engine registry/scenario API:

* validation/schema/metadata/lesson HTML hygiene;
* short runs for every scenario (observables, snapshot keys, frames);
* full default runs with all self-checks passing and narrative-critical numbers;
* parameter overrides (including adaptive self-checks, NPT boundary safety,
  zero-momentum NH3 initial velocities, and vacuum-water early aggregation).
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from duivyengine.engine import registry
from duivyengine.engine.scenario import Scenario, ScenarioError, ScenarioRunner

CONTENT_DIR = PROJECT_ROOT / "duivyengine" / "content" / "lessons"
SCHEMA_DIR = PROJECT_ROOT / "duivyengine" / "schema"

EXPECTED_IDS = [
    "01_inertia",
    "02_nonbonded",
    "03_bond",
    "04_angle",
    "05a_h2o2_dihedral",
    "05b_nh3_improper",
    "06_lj_nve",
    "07_lj_nvt",
    "08_lj_npt",
    "09_water_vacuum",
]
EXPECTED_ORDER = {
    "01_inertia": 10,
    "02_nonbonded": 20,
    "03_bond": 30,
    "04_angle": 40,
    "05a_h2o2_dihedral": 50,
    "05b_nh3_improper": 60,
    "06_lj_nve": 70,
    "07_lj_nvt": 80,
    "08_lj_npt": 90,
    "09_water_vacuum": 100,
}
EXPECTED_DEMO_FPS = {
    "01_inertia": 3,
    "02_nonbonded": 20,
    "03_bond": 15,
    "04_angle": 15,
    "05a_h2o2_dihedral": 30,
    "05b_nh3_improper": 20,
    "06_lj_nve": 10,
    "07_lj_nvt": 10,
    "08_lj_npt": 10,
    "09_water_vacuum": 4,
}
EXPECTED_FULL_COUNTS = {
    "01_inertia": 21,
    "02_nonbonded": 201,
    "03_bond": 91,
    "04_angle": 121,
    "05a_h2o2_dihedral": 301,
    "05b_nh3_improper": 161,
    "06_lj_nve": 101,
    "07_lj_nvt": 101,
    "08_lj_npt": 101,
    "09_water_vacuum": 41,
}
ALLOWED_GROUPS = {"energy", "thermo", "structure"}
ALLOWED_CATEGORIES = {"力学基础", "分子结构", "流体与系综"}
ALLOWED_HTML_TAGS = {"p", "strong", "em", "code", "ul", "ol", "li", "span"}
SHORT_STEPS = 25
KE_COUL = 138.935458
K_B = 0.008314462618
FULL_EVENTS: dict[str, list[dict]] = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _raw_path(lesson_id: str, filename: str) -> Path:
    return CONTENT_DIR / lesson_id / filename


def _load_raw(lesson_id: str, filename: str) -> dict:
    path = _raw_path(lesson_id, filename)
    assert path.is_file(), f"missing content file: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_path(data, path: str):
    cur = data
    for token in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(token)]
        elif isinstance(cur, dict):
            if token not in cur:
                raise KeyError(f"path {path!r} missing key {token!r}")
            cur = cur[token]
        else:
            raise KeyError(f"path {path!r} cannot descend at {token!r}")
    return cur


def _is_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _assert_energy_accounting(sample: dict) -> None:
    energy = sample["energy"]
    for key in ("potential", "kinetic", "total", "terms"):
        assert key in energy, f"missing energy field {key!r}"
    assert _is_number(energy["potential"])
    assert _is_number(energy["kinetic"])
    assert _is_number(energy["total"])
    terms = energy["terms"]
    assert isinstance(terms, dict)
    for name, value in terms.items():
        assert _is_number(value), f"energy term {name!r} is not finite: {value!r}"
    term_sum = sum(float(v) for v in terms.values())
    scale = max(1.0, abs(float(energy["potential"])))
    assert abs(term_sum - float(energy["potential"])) <= 1e-6 * scale, (
        f"potential {energy['potential']} != sum(terms) {term_sum}"
    )
    total_check = float(energy["potential"]) + float(energy["kinetic"])
    assert abs(total_check - float(energy["total"])) <= 1e-6 * max(
        1.0, abs(total_check)
    ), f"total {energy['total']} != potential + kinetic {total_check}"


def _assert_safe_html(html: str) -> None:
    assert isinstance(html, str) and html.strip()
    lowered = html.lower()
    assert "<script" not in lowered
    assert "javascript:" not in lowered
    tag_re = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)([^>]*)>")
    open_counts: dict[str, int] = {}
    close_counts: dict[str, int] = {}
    for match in tag_re.finditer(html):
        closing, name, attrs = match.groups()
        lname = name.lower()
        assert lname in ALLOWED_HTML_TAGS, f"disallowed HTML tag <{name}> in lesson"
        assert not re.search(r"\bon[a-z]+\s*=", attrs, flags=re.IGNORECASE), (
            f"event attr in <{name}>"
        )
        if lname == "span":
            assert attrs.strip() in ('class="formula"', ""), f"unexpected span attrs: {attrs!r}"
        else:
            assert attrs.strip() == "", f"unexpected attributes on <{name}>: {attrs!r}"
        if closing:
            close_counts[lname] = close_counts.get(lname, 0) + 1
        else:
            open_counts[lname] = open_counts.get(lname, 0) + 1
    for tag in set(open_counts) | set(close_counts):
        assert open_counts.get(tag, 0) == close_counts.get(tag, 0), (
            f"unbalanced <{tag}> tags: open={open_counts.get(tag, 0)} close={close_counts.get(tag, 0)}"
        )
    remainder = tag_re.sub("", html)
    assert "<" not in remainder and ">" not in remainder, "unescaped angle bracket in lesson HTML"


def _run(lesson_id: str, *, overrides=None, steps: int | None = None):
    scenario = registry.load_scenario(lesson_id)
    if steps is None:
        runner = ScenarioRunner(scenario, overrides=overrides)
    else:
        runner = ScenarioRunner(scenario, overrides=overrides, steps=steps)
    summary = runner.run()
    return scenario, runner, summary


def _short(lesson_id: str, *, overrides=None):
    return _run(lesson_id, overrides=overrides, steps=SHORT_STEPS)


def _tail_mean(samples: list[dict], key: str, tail_fraction: float = 0.5) -> float:
    count = max(1, math.ceil(len(samples) * tail_fraction))
    values = []
    for sample in samples[-count:]:
        cur = sample
        for token in key.split("."):
            cur = cur[token]
        values.append(float(cur))
    return float(np.mean(values))


def _parse_pdb_coords(frame: str) -> np.ndarray:
    coords = []
    for line in frame.splitlines():
        if line.startswith("ATOM"):
            coords.append(
                [
                    float(line[30:38]),
                    float(line[38:46]),
                    float(line[46:54]),
                ]
            )
    return np.asarray(coords, dtype=float) / 10.0  # Angstrom -> nm


def _parse_pdb_frame_step(frame: str) -> int:
    match = re.search(r"frame step (\d+)", frame)
    assert match, f"missing frame step in PDB title: {frame.splitlines()[0]!r}"
    return int(match.group(1))


def _water_cluster_metrics(coords_nm: np.ndarray) -> dict:
    pos = coords_nm.reshape(20, 3, 3)
    masses = np.array([16.0, 1.008, 1.008])
    coms = (pos * masses[None, :, None]).sum(axis=1) / masses.sum()
    rg = float(math.sqrt(((coms - coms.mean(axis=0)) ** 2).sum(axis=1).mean()))
    dmat = np.linalg.norm(coms[:, None, :] - coms[None, :, :], axis=-1) + np.eye(20) * 99.0
    hbond_contacts = 0
    min_oh = 99.0
    for i in range(20):
        for j in range(20):
            if i == j:
                continue
            for h in (1, 2):
                dist = float(np.linalg.norm(pos[j, h] - pos[i, 0]))
                min_oh = min(min_oh, dist)
                if dist < 0.25:
                    hbond_contacts += 1
    return {
        "rg": rg,
        "min_com": float(dmat.min()),
        "min_oh": min_oh,
        "hbond_contacts": hbond_contacts,
    }


@pytest.fixture(scope="module")
def short_runs():
    """Run every built-in scenario for a short number of steps once."""

    runs = {}
    for lesson_id in EXPECTED_IDS:
        runs[lesson_id] = _short(lesson_id)
    return runs


@pytest.fixture(scope="module")
def full_runs():
    """Run every built-in scenario once with its full default step count."""

    runs = {}
    for lesson_id in EXPECTED_IDS:
        scenario = registry.load_scenario(lesson_id)
        runner = ScenarioRunner(scenario)
        events: list[dict] = []
        summary = runner.run(on_event=events.append)
        FULL_EVENTS[lesson_id] = events
        runs[lesson_id] = (scenario, runner, summary)
    return runs


# ---------------------------------------------------------------------------
# Content validity, schemas, metadata
# ---------------------------------------------------------------------------


def test_validate_content_ok():
    result = registry.validate_content()
    assert result.ok is True, f"validation errors: {result.errors}"
    assert result.errors == []
    assert result.checked_scenarios >= len(EXPECTED_IDS)
    assert result.checked_lessons >= len(EXPECTED_IDS)


def test_all_builtin_ids_and_order():
    scenarios = registry.list_scenarios()
    ids = [scenario.id for scenario in scenarios]
    assert ids == EXPECTED_IDS
    for scenario in scenarios:
        assert scenario.order == EXPECTED_ORDER[scenario.id]
        assert scenario.id in EXPECTED_ORDER

    for lesson_id in EXPECTED_IDS:
        assert _raw_path(lesson_id, "scenario.json").is_file()
        assert _raw_path(lesson_id, "lesson.json").is_file()
    assert not list(CONTENT_DIR.glob(".gitkeep"))
    assert not list(SCHEMA_DIR.glob(".gitkeep"))
    assert (SCHEMA_DIR / "scenario.schema.json").is_file()
    assert (SCHEMA_DIR / "lesson.schema.json").is_file()


def test_schema_files_describe_contracts():
    scenario_schema = json.loads((SCHEMA_DIR / "scenario.schema.json").read_text(encoding="utf-8"))
    lesson_schema = json.loads((SCHEMA_DIR / "lesson.schema.json").read_text(encoding="utf-8"))

    for schema in (scenario_schema, lesson_schema):
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert schema["type"] == "object"
        assert isinstance(schema["required"], list)

    scenario_required = set(scenario_schema["required"])
    assert {
        "id", "title", "summary", "category", "concepts", "tags", "difficulty",
        "order", "system", "nonbonded", "run", "parameters", "observables", "checks",
    }.issubset(scenario_required)
    defs = scenario_schema.get("$defs", {})
    for name in (
        "atom", "bond", "angle", "dihedral", "improper", "system", "nonbonded",
        "run", "parameter", "observable", "check",
    ):
        assert name in defs, f"scenario schema missing $defs/{name}"
    assert defs["observable"]["properties"]["group"]["enum"] == ["energy", "thermo", "structure"]

    # Runtime-alignment details: chi0 radians range, strict rlist documentation,
    # ensemble consistency, adaptive observable_mean check fields.
    assert defs["improper"]["properties"]["chi0"]["minimum"] == pytest.approx(-math.pi)
    assert defs["improper"]["properties"]["chi0"]["maximum"] == pytest.approx(math.pi)
    assert "strictly greater" in defs["nonbonded"]["properties"]["rlist"]["description"].lower() or "严格大于" in defs["nonbonded"]["properties"]["rlist"]["description"]
    assert scenario_schema.get("allOf"), "scenario schema should encode ensemble consistency"
    assert scenario_schema.get("$comment") or "运行时" in scenario_schema.get("description", "")
    check_schema = defs["check"]
    assert "oneOf" in check_schema and len(check_schema["oneOf"]) == 3
    check_text = json.dumps(check_schema, ensure_ascii=False)
    for field in ("reference_path", "tolerance", "tail_fraction", "energy_scale", "observable_mean"):
        assert field in check_text
    # Generic barostat floor description must not hardcode a scenario-specific value.
    schema_text = json.dumps(scenario_schema, ensure_ascii=False)
    assert "2.245" not in schema_text
    barostat_desc = defs["run"]["properties"]["barostat"]["description"]
    assert "safe_min_box" in barostat_desc and "effective_rlist" in barostat_desc
    assert "cutoff" in barostat_desc and "随场景" in barostat_desc
    assert "already_at_floor" in barostat_desc and "拓扑" in barostat_desc
    observable_group_desc = defs["observable"]["properties"]["group"]["description"]
    assert "energy/thermo/structure" in observable_group_desc
    assert "引擎" in observable_group_desc
    assert "jsonschema" in scenario_schema["$comment"]

    lesson_required = set(lesson_schema["required"])
    assert {
        "id", "title", "subtitle", "category", "order", "summary",
        "concepts", "tags", "sections", "questions",
    }.issubset(lesson_required)
    section_item = lesson_schema["properties"]["sections"]["items"]
    assert {"heading", "html"}.issubset(set(section_item["required"]))
    assert lesson_schema["properties"]["sections"]["minItems"] == 3
    assert lesson_schema["properties"]["sections"]["maxItems"] == 5
    assert lesson_schema["properties"]["questions"]["minItems"] == 2
    assert lesson_schema["properties"]["questions"]["maxItems"] == 4
    sections_desc = lesson_schema["properties"]["sections"]["description"]
    questions_desc = lesson_schema["properties"]["questions"]["description"]
    assert "3–5" in sections_desc and "引擎" in sections_desc
    assert "2–4" in questions_desc and "引擎" in questions_desc
    assert "registry.validate_content" in lesson_schema["description"]
    assert "一致" in lesson_schema["description"]
    run_props = defs["run"]["properties"]
    assert "demo_fps" in run_props
    assert run_props["demo_fps"]["type"] == "integer"
    assert run_props["demo_fps"]["minimum"] == 1
    assert run_props["demo_fps"]["maximum"] == 60
    assert "帧率" in run_props["demo_fps"]["description"]
    assert "帧/秒" in run_props["demo_fps"]["description"]
    assert "frame_stride" in run_props["frame_stride"]["description"]
    assert "sample_stride" in run_props["sample_stride"]["description"]
    assert "frame_stride = sample_stride" in run_props["frame_stride"]["description"]
    assert "frame_stride = sample_stride" in defs["run"]["description"]
    assert "Web" in defs["run"]["description"]


def test_content_matches_json_schemas():
    jsonschema = pytest.importorskip("jsonschema")
    scenario_schema = json.loads((SCHEMA_DIR / "scenario.schema.json").read_text(encoding="utf-8"))
    lesson_schema = json.loads((SCHEMA_DIR / "lesson.schema.json").read_text(encoding="utf-8"))
    scenario_validator = jsonschema.Draft202012Validator(scenario_schema)
    lesson_validator = jsonschema.Draft202012Validator(lesson_schema)
    for lesson_id in EXPECTED_IDS:
        for filename, validator in (
            ("scenario.json", scenario_validator),
            ("lesson.json", lesson_validator),
        ):
            data = _load_raw(lesson_id, filename)
            errors = sorted(validator.iter_errors(data), key=lambda err: list(err.path))
            assert not errors, f"{lesson_id}/{filename}: {[err.message for err in errors]}"
            json.dumps(data, ensure_ascii=False)


def test_scenario_metadata_parameters_observables_checks():
    for lesson_id in EXPECTED_IDS:
        raw = _load_raw(lesson_id, "scenario.json")
        scenario = registry.load_scenario(lesson_id)

        assert raw["id"] == lesson_id == scenario.id
        assert isinstance(raw["title"], str) and raw["title"].strip()
        assert isinstance(raw["summary"], str) and raw["summary"].strip()
        assert raw["category"] in ALLOWED_CATEGORIES
        assert raw["difficulty"] in (1, 2, 3)
        assert raw["order"] == EXPECTED_ORDER[lesson_id]
        assert isinstance(raw["concepts"], list) and raw["concepts"]
        assert isinstance(raw["tags"], list) and raw["tags"]
        assert len(set(raw["tags"])) == len(raw["tags"])

        public = scenario.to_public_dict()
        json.dumps(public, ensure_ascii=False)
        assert public["id"] == lesson_id
        assert public["order"] == EXPECTED_ORDER[lesson_id]
        assert set(public["run"]) >= {
            "dt", "steps", "seed", "ensemble", "initial_temperature",
            "sample_stride", "frame_stride", "demo_fps",
        }
        raw_run = raw["run"]
        assert raw_run["frame_stride"] == raw_run["sample_stride"]
        assert raw_run["demo_fps"] == EXPECTED_DEMO_FPS[lesson_id]
        assert isinstance(raw_run["demo_fps"], int) and not isinstance(raw_run["demo_fps"], bool)
        assert 1 <= raw_run["demo_fps"] <= 60
        assert public["run"]["frame_stride"] == public["run"]["sample_stride"]
        assert public["run"]["demo_fps"] == EXPECTED_DEMO_FPS[lesson_id]
        assert {"lj", "coulomb", "cutoff", "rlist", "neighbor_rebuild", "use_neighbor_list"}.issubset(
            set(public.get("nonbonded", {}))
        )

        assert isinstance(raw["parameters"], list)
        seen_parameter_keys = set()
        for param in raw["parameters"]:
            for field in ("key", "path", "label", "unit", "value"):
                assert field in param, f"{lesson_id}: parameter missing {field}"
            key = param["key"]
            assert key not in seen_parameter_keys, f"{lesson_id}: duplicate parameter key {key!r}"
            seen_parameter_keys.add(key)
            path_value = _resolve_path(raw, param["path"])
            assert _is_number(path_value), f"{lesson_id}:{key} path resolves to non-number"
            assert path_value == pytest.approx(param["value"], rel=0, abs=1e-12), (
                f"{lesson_id}: parameter {key} value {param['value']} != config path {path_value}"
            )
            assert param["min"] <= param["value"] <= param["max"]
            assert param["min"] < param["max"]
            assert param["step"] > 0
            assert isinstance(param["description"], str) and param["description"].strip()

        assert isinstance(raw["observables"], list) and raw["observables"]
        obs_keys = [obs["key"] for obs in raw["observables"]]
        assert len(obs_keys) == len(set(obs_keys)), f"{lesson_id}: duplicate observable key"
        for obs in raw["observables"]:
            for field in ("key", "label", "unit", "group", "color"):
                assert field in obs and isinstance(obs[field], str) and obs[field].strip()
            assert obs["group"] in ALLOWED_GROUPS
            assert re.fullmatch(r"#[0-9a-fA-F]{6}", obs["color"])
            assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)*", obs["key"])

        assert isinstance(raw["checks"], list)
        for check in raw["checks"]:
            assert check["label"].strip()
            assert check["kind"] in ("energy_drift_percent", "observable_mean")
            if check["kind"] == "energy_drift_percent":
                assert _is_number(check["max"]) and check["max"] >= 0
            else:
                assert isinstance(check["key"], str) and check["key"]
                has_bounds = ("min" in check) or ("max" in check)
                has_ref = ("reference_path" in check) or ("tolerance" in check)
                assert has_bounds != has_ref, (
                    f"{lesson_id}: observable_mean check must use either min/max or "
                    "reference_path+tolerance, not both"
                )
                if has_bounds:
                    if "min" in check:
                        assert _is_number(check["min"])
                    if "max" in check:
                        assert _is_number(check["max"])
                    if "min" in check and "max" in check:
                        assert check["min"] < check["max"]
                else:
                    assert "reference_path" in check and "tolerance" in check
                    assert isinstance(check["reference_path"], str) and check["reference_path"]
                    assert _is_number(check["tolerance"]) and check["tolerance"] >= 0
                    ref_value = _resolve_path(raw, check["reference_path"])
                    assert _is_number(ref_value), f"{lesson_id}: reference_path does not resolve to a number"
                if "tail_fraction" in check:
                    assert 0.0 < check["tail_fraction"] <= 1.0
        if lesson_id in ("07_lj_nvt", "08_lj_npt"):
            adaptive = [c for c in raw["checks"] if c["kind"] == "observable_mean"]
            assert len(adaptive) == (1 if lesson_id == "07_lj_nvt" else 2)
            assert any("reference_path" in c for c in adaptive)
        if lesson_id == "08_lj_npt":
            box_checks = [c for c in raw["checks"] if c.get("key") == "structure.box_length"]
            assert len(box_checks) == 1
            assert box_checks[0]["min"] == pytest.approx(2.2)
            assert box_checks[0]["max"] == pytest.approx(40.0)
        if lesson_id == "07_lj_nvt":
            params = {p["key"]: p for p in raw["parameters"]}
            assert params["tau"]["min"] == pytest.approx(0.01)
            assert params["tau"]["max"] == pytest.approx(1.0)
            assert params["tau"]["step"] == pytest.approx(0.01)
            assert params["tau"]["value"] == pytest.approx(0.2)


def test_lesson_metadata_sections_and_questions():
    for lesson_id in EXPECTED_IDS:
        raw_scenario = _load_raw(lesson_id, "scenario.json")
        raw_lesson = _load_raw(lesson_id, "lesson.json")
        merged = registry.load_lesson(lesson_id)

        assert raw_lesson["id"] == lesson_id
        assert raw_lesson["title"] == raw_scenario["title"]
        assert raw_lesson["category"] == raw_scenario["category"]
        assert raw_lesson["order"] == raw_scenario["order"]
        assert raw_lesson["summary"] == raw_scenario["summary"]
        assert raw_lesson["concepts"] == raw_scenario["concepts"]
        assert raw_lesson["tags"] == raw_scenario["tags"]
        assert isinstance(raw_lesson["subtitle"], str) and raw_lesson["subtitle"].strip()

        assert merged["id"] == lesson_id
        assert merged["title"] == raw_scenario["title"]
        assert merged["sections"] == raw_lesson["sections"]
        assert merged["questions"] == raw_lesson["questions"]
        assert merged["parameters"] == raw_scenario["parameters"]
        assert merged["observables"] == raw_scenario["observables"]
        assert merged["checks"] == raw_scenario["checks"]

        sections = raw_lesson["sections"]
        assert 3 <= len(sections) <= 5, f"{lesson_id}: expected 3-5 sections, got {len(sections)}"
        combined_html = []
        for section in sections:
            assert isinstance(section["heading"], str) and section["heading"].strip()
            assert isinstance(section["html"], str)
            _assert_safe_html(section["html"])
            assert "<p" in section["html"] or "<ul" in section["html"]
            combined_html.append(section["html"])
        joined = "\n".join(combined_html)
        assert 'class="formula"' in joined or "<code>" in joined

        questions = raw_lesson["questions"]
        assert 2 <= len(questions) <= 4, f"{lesson_id}: expected 2-4 questions, got {len(questions)}"
        for question in questions:
            assert isinstance(question, str) and question.strip()
            assert question.rstrip().endswith(("？", "?")), (
                f"{lesson_id}: question should end with ?: {question!r}"
            )


# ---------------------------------------------------------------------------
# Short runs, snapshots, observables, frames
# ---------------------------------------------------------------------------


def test_all_scenarios_short_run_and_observables(short_runs):
    for lesson_id in EXPECTED_IDS:
        scenario, runner, summary = short_runs[lesson_id]
        assert runner.finished
        assert runner.total_steps == SHORT_STEPS
        assert runner.step == SHORT_STEPS
        assert len(runner.samples) >= 2
        assert len(runner.frames) == len(runner.samples) >= 2
        assert [_parse_pdb_frame_step(f) for f in runner.frames] == [
            s["step"] for s in runner.samples
        ]
        assert "ATOM" in runner.frames[0]
        assert "ENDMDL" in runner.frames[0]

        first = runner.samples[0]
        last = runner.samples[-1]
        assert first["step"] == 0
        assert first["time"] == pytest.approx(0.0, abs=1e-12)
        assert 0 < last["step"] <= SHORT_STEPS

        for sample in runner.samples:
            _assert_energy_accounting(sample)
            assert _is_number(sample["temperature"])

        box = scenario.config["system"]["box"]
        for sample in (first, last):
            for obs in scenario.observables:
                key = obs["key"]
                value = _resolve_path(sample, key)
                if value is None:
                    assert key == "pressure" and box is None, (
                        f"{lesson_id}: observable {key!r} is None but box={box}"
                    )
                else:
                    assert _is_number(value), f"{lesson_id}: observable {key!r} = {value!r}"

        assert set(summary) >= {
            "energy_initial", "energy_final", "energy_scale", "energy_drift_percent",
            "temperature_mean", "temperature_final", "box_initial", "box_final",
            "ensemble", "checks",
        }
        assert _is_number(summary["energy_initial"])
        assert _is_number(summary["energy_final"])
        assert _is_number(summary["energy_scale"]) and summary["energy_scale"] > 0
        assert _is_number(summary["energy_drift_percent"])
        assert _is_number(summary["temperature_mean"])
        assert _is_number(summary["temperature_final"])
        assert summary["ensemble"] == scenario.run["ensemble"]
        assert isinstance(summary["checks"], list)
        assert len(summary["checks"]) == len(scenario.checks)
        for item in summary["checks"]:
            assert {"label", "passed", "value", "description"}.issubset(item.keys())
            assert isinstance(item["passed"], bool)

        raw = _load_raw(lesson_id, "scenario.json")
        system = raw["system"]
        expected_structure_keys = set()
        for bond in system["bonds"]:
            expected_structure_keys.add(f"bond_{bond['i']}_{bond['j']}")
        for angle in system["angles"]:
            expected_structure_keys.add(f"angle_{angle['i']}_{angle['j']}_{angle['k']}")
        for dihedral in system["dihedrals"]:
            expected_structure_keys.add(
                f"dihedral_{dihedral['i']}_{dihedral['j']}_{dihedral['k']}_{dihedral['l']}"
            )
        for improper in system["impropers"]:
            expected_structure_keys.add(
                f"improper_{improper['i']}_{improper['j']}_{improper['k']}_{improper['l']}"
            )
        if box is not None:
            expected_structure_keys.add("box_length")
        assert set(last["structure"]) == expected_structure_keys
        for key, value in last["structure"].items():
            assert _is_number(value)
        if box is None:
            assert last["pressure"] is None
            assert "box_length" not in last["structure"]
        else:
            assert _is_number(last["pressure"])
            assert float(last["structure"]["box_length"]) > 0.0
            assert summary["box_initial"] == pytest.approx(float(first["structure"]["box_length"]))
            assert summary["box_final"] == pytest.approx(float(last["structure"]["box_length"]))


# ---------------------------------------------------------------------------
# Full default runs and self-checks
# ---------------------------------------------------------------------------


def test_full_default_runs_and_checks(full_runs):
    for lesson_id in EXPECTED_IDS:
        scenario, runner, summary = full_runs[lesson_id]
        raw = _load_raw(lesson_id, "scenario.json")
        run_cfg = raw["run"]
        assert runner.finished
        assert runner.total_steps == run_cfg["steps"]
        assert runner.step == run_cfg["steps"]
        expected_count = EXPECTED_FULL_COUNTS[lesson_id]
        assert run_cfg["frame_stride"] == run_cfg["sample_stride"]
        assert expected_count == run_cfg["steps"] // run_cfg["sample_stride"] + 1
        assert len(runner.samples) == expected_count
        assert len(runner.frames) == expected_count
        assert len(runner.samples) == len(runner.frames)
        assert [_parse_pdb_frame_step(f) for f in runner.frames] == [
            s["step"] for s in runner.samples
        ]
        assert runner.samples[-1]["step"] == run_cfg["steps"]
        assert runner.samples[0]["step"] == 0

        assert summary["ensemble"] == run_cfg["ensemble"]
        assert _is_number(summary["energy_scale"]) and summary["energy_scale"] > 0
        assert isinstance(summary["checks"], list)
        assert len(summary["checks"]) == len(raw["checks"])
        for item in summary["checks"]:
            assert item["passed"] is True, f"{lesson_id}: default check failed: {item}"
            assert _is_number(item["value"])
            assert isinstance(item["description"], str) and item["description"].strip()

        box = scenario.config["system"]["box"]
        for sample in runner.samples:
            _assert_energy_accounting(sample)
            assert _is_number(sample["temperature"])
            for obs in scenario.observables:
                value = _resolve_path(sample, obs["key"])
                if value is None:
                    assert obs["key"] == "pressure" and box is None
                else:
                    assert _is_number(value)

        assert "ATOM" in runner.frames[0] and "ATOM" in runner.frames[-1]


def test_full_01_inertia_numbers(full_runs):
    _, runner, summary = full_runs["01_inertia"]
    assert summary["energy_drift_percent"] == pytest.approx(0.0, abs=1e-12)
    assert summary["energy_scale"] == pytest.approx(1.0)
    particle = runner.simulation.system.particles[0]
    assert float(particle.position[0]) == pytest.approx(0.2, abs=1e-9)
    assert float(particle.position[1]) == pytest.approx(0.0, abs=1e-12)
    assert float(particle.position[2]) == pytest.approx(0.0, abs=1e-12)


def test_neighbor_list_event_cadence_and_reasons(full_runs):
    """Default 06/07 rebuild roughly twice per 20-step schedule (H2 displacement safety)."""

    expectations = {
        "06_lj_nve": {"steps": 1000, "total": 100, "schedule": 50, "displacement": 50, "first_disp": 14},
        "07_lj_nvt": {"steps": 1500, "total": 150, "schedule": 75, "displacement": 75, "first_disp": 11},
    }
    for lesson_id, expected in expectations.items():
        events = FULL_EVENTS[lesson_id]
        neighbor_events = [e for e in events if e.get("stage") == "neighbor_list"]
        assert len(neighbor_events) == expected["total"], lesson_id
        counts = Counter(e["reason"] for e in neighbor_events)
        assert counts == {
            "schedule": expected["schedule"],
            "displacement": expected["displacement"],
        }, f"{lesson_id}: {counts}"
        assert all(e.get("mode") == "verlet" for e in neighbor_events)
        assert all(isinstance(e.get("pairs"), int) and e["pairs"] > 0 for e in neighbor_events)
        assert all("phase" in e and "step" in e for e in neighbor_events)

        schedule_steps = [e["step"] for e in neighbor_events if e["reason"] == "schedule"]
        assert schedule_steps == list(range(1, expected["steps"] + 1, 20))
        assert all(
            e["phase"] == "start" for e in neighbor_events if e["reason"] == "schedule"
        )
        displacement_events = [
            e for e in neighbor_events if e["reason"] == "displacement"
        ]
        assert displacement_events[0]["step"] == expected["first_disp"]
        assert all(e["phase"] == "post_drift" for e in displacement_events)
        # Average interval ~10 steps (twice per scheduled 20-step rebuild), not 20.
        assert expected["steps"] / len(neighbor_events) == pytest.approx(10.0, abs=0.2)
        pairs = [e["pairs"] for e in neighbor_events]
        assert min(pairs) > 2000 and max(pairs) < 3500

    # 08 (NPT, gas-real beta) also rebuilds from box-length changes while the box
    # expands from the dense fluid to the 1 bar gas equilibrium.
    events = FULL_EVENTS["08_lj_npt"]
    neighbor_events = [e for e in events if e.get("stage") == "neighbor_list"]
    assert len(neighbor_events) == 340
    counts = Counter(e["reason"] for e in neighbor_events)
    assert counts == {"schedule": 150, "displacement": 136, "box_change": 54}
    assert all(e.get("mode") == "verlet" for e in neighbor_events)
    schedule_steps = [e["step"] for e in neighbor_events if e["reason"] == "schedule"]
    assert schedule_steps == list(range(1, 3001, 20))
    displacement_events = [e for e in neighbor_events if e["reason"] == "displacement"]
    assert displacement_events[0]["step"] == 34
    assert all(e["phase"] == "post_drift" for e in displacement_events)
    assert all(e["phase"] == "post_barostat" for e in neighbor_events if e["reason"] == "box_change")
    pairs = [e["pairs"] for e in neighbor_events]
    assert min(pairs) >= 1 and max(pairs) < 4400
    # At the 1 bar gas equilibrium the pair list is nearly empty.
    late_pairs = [e["pairs"] for e in neighbor_events if e["step"] >= 1500]
    assert max(late_pairs) <= 10


def test_sample_frame_alignment_demo_fps_and_narrative():
    old_separate_phrases = [
        "每 20 步输出一帧 PDB",
        "每 10 步（0.01 ps）采样一次，",
        "每 20 步输出 PDB 帧",
        "每 40 步输出一帧",
        "每 100 步输出一帧",
        "每 80 步输出一帧",
        "每 50 步输出一帧",
        "每 75 步输出一帧",
    ]
    for lesson_id in EXPECTED_IDS:
        raw = _load_raw(lesson_id, "scenario.json")
        lesson = _load_raw(lesson_id, "lesson.json")
        run = raw["run"]
        assert run["frame_stride"] == run["sample_stride"]
        fps = run["demo_fps"]
        assert fps == EXPECTED_DEMO_FPS[lesson_id]
        assert isinstance(fps, int) and 1 <= fps <= 60
        frames = EXPECTED_FULL_COUNTS[lesson_id]
        assert frames == run["steps"] // run["sample_stride"] + 1
        assert frames == run["steps"] // run["frame_stride"] + 1
        duration_s = frames / fps
        assert 6.0 <= duration_s <= 11.0, f"{lesson_id}: demo duration {duration_s:.2f}s outside ~6-11s"

        html = "\n".join(section["html"] for section in lesson["sections"])
        assert f"demo_fps = {fps}" in html, f"{lesson_id}: lesson should mention demo_fps = {fps}"
        assert "每帧 =" in html
        assert "同步" in html
        for old in old_separate_phrases:
            assert old not in html, f"{lesson_id}: stale frame-stride wording {old!r}"


def test_round2_narrative_consistency():
    def lesson_html(lesson_id: str) -> str:
        raw = _load_raw(lesson_id, "lesson.json")
        return "\n".join(section["html"] for section in raw["sections"])

    html06 = lesson_html("06_lj_nve")
    assert "100 个 <code>neighbor_list</code> 事件" in html06
    assert "50 个" in html06 and "displacement" in html06 and "post_drift" in html06
    assert "每 20 步出现一次 <code>neighbor_list</code> 事件" not in html06
    assert "其余步骤只做力计算与积分阶段" not in html06

    html07 = lesson_html("07_lj_nvt")
    assert "0.01–1.0 ps" in html07
    assert "1.16 K" in html07 and "482.6 bar" in html07
    assert "显式报错" in html07 and "不应缩放" not in html07
    assert "300–480 bar" not in html07 and "0.05–1.0 ps" not in html07
    assert "每 20 步重建邻居列表" not in html07
    assert "150 个 <code>neighbor_list</code> 事件" in html07

    html08 = lesson_html("08_lj_npt")
    assert "340 个 <code>neighbor_list</code> 事件" in html08
    assert "每 20 步重建邻居列表" not in html08
    assert "already_at_floor" in html08 and "floor_applied" in html08
    assert "energy_after" in html08

    html09 = lesson_html("09_water_vacuum")
    assert "0.59%" in html09 and "0.060%" in html09
    assert "581.7 K" in html09 and "1069.1 K" in html09
    assert "0.23%" not in html09


def test_full_02_nonbonded_numbers(full_runs):
    _, runner, summary = full_runs["02_nonbonded"]
    samples = runner.samples
    assert summary["energy_drift_percent"] == pytest.approx(2.98e-6, abs=1e-6)
    lj = np.array([s["energy"]["terms"]["lj"] for s in samples])
    coul = np.array([s["energy"]["terms"]["coulomb"] for s in samples])
    pot = np.array([s["energy"]["potential"] for s in samples])
    kin = np.array([s["energy"]["kinetic"] for s in samples])
    assert pot[0] == pytest.approx(-34.7353214, abs=1e-6)
    assert lj.max() == pytest.approx(71.728, abs=0.05)  # sampled stride misses exact turning point
    assert coul.min() == pytest.approx(-158.206, abs=0.05)
    assert pot.min() == pytest.approx(-124.696, abs=0.05)
    assert kin.max() == pytest.approx(89.959, abs=0.05)

    # Same-sign charges: repulsion turns the positive Coulomb energy into kinetic
    # energy (kinetic grows toward the total energy, not to a small value).
    _, same_runner, same_summary = _run(
        "02_nonbonded", overrides={"q_A": 0.5, "q_B": 0.5}
    )
    same0 = same_runner.samples[0]
    sameN = same_runner.samples[-1]
    expected_coulomb = KE_COUL * 0.5 * 0.5 / 1.0
    assert same0["energy"]["terms"]["coulomb"] == pytest.approx(expected_coulomb, abs=1e-9)
    assert same0["energy"]["potential"] == pytest.approx(expected_coulomb - 0.0014569, abs=1e-4)
    assert same0["energy"]["kinetic"] == pytest.approx(0.0, abs=1e-12)
    assert sameN["energy"]["kinetic"] == pytest.approx(28.746, abs=0.05)
    assert sameN["energy"]["potential"] == pytest.approx(5.986, abs=0.05)
    assert sameN["energy"]["total"] == pytest.approx(same0["energy"]["total"], abs=1e-4)
    assert same_summary["energy_drift_percent"] < 0.1


def test_full_03_bond_numbers(full_runs):
    _, runner, summary = full_runs["03_bond"]
    samples = runner.samples
    assert summary["energy_drift_percent"] == pytest.approx(9.52e-5, abs=5e-5)
    bonds = np.array([s["structure"]["bond_0_1"] for s in samples])
    assert bonds[0] == pytest.approx(0.15, abs=1e-12)
    # Sampled every 10 steps (0.002 ps), so the discrete minimum misses the exact
    # 0.09 nm turning point slightly; the every-step probe reaches 0.09000001.
    assert bonds.min() == pytest.approx(0.090414, abs=2e-4)
    assert bonds.min() > 0.0899
    assert bonds.max() == pytest.approx(0.15, abs=1e-3)
    assert samples[0]["energy"]["terms"]["bond"] == pytest.approx(135.0, abs=1e-9)


def test_full_04_angle_numbers(full_runs):
    _, runner, summary = full_runs["04_angle"]
    samples = runner.samples
    assert summary["energy_drift_percent"] == pytest.approx(0.00370, abs=0.001)
    angles = np.array([s["structure"]["angle_1_0_2"] for s in samples])
    b1 = np.array([s["structure"]["bond_0_1"] for s in samples])
    b2 = np.array([s["structure"]["bond_0_2"] for s in samples])
    assert angles.min() == pytest.approx(108.3220, abs=0.02)
    assert angles.max() == pytest.approx(110.6299, abs=0.02)
    assert b1.min() == pytest.approx(0.099320, abs=2e-5)
    assert b1.max() == pytest.approx(0.100678, abs=2e-5)
    assert np.allclose(b1, b2, atol=1e-9)
    assert samples[0]["energy"]["kinetic"] == pytest.approx(0.252, abs=1e-9)
    terms_bond = np.array([s["energy"]["terms"]["bond"] for s in samples])
    terms_angle = np.array([s["energy"]["terms"]["angle"] for s in samples])
    assert terms_bond.max() == pytest.approx(0.1755, abs=0.005)
    assert terms_angle.max() == pytest.approx(0.0943, abs=0.005)

    # k_theta override changes bending amplitude in the expected direction.
    _, k100, _ = _run("04_angle", overrides={"k_theta": 100.0})
    _, k1000, _ = _run("04_angle", overrides={"k_theta": 1000.0})
    a100 = np.array([s["structure"]["angle_1_0_2"] for s in k100.samples])
    a1000 = np.array([s["structure"]["angle_1_0_2"] for s in k1000.samples])
    assert (a100.max() - a100.min()) > (angles.max() - angles.min()) > (a1000.max() - a1000.min())


def test_full_05a_dihedral_numbers(full_runs):
    _, runner, summary = full_runs["05a_h2o2_dihedral"]
    samples = runner.samples
    assert summary["energy_drift_percent"] == pytest.approx(0.00597, abs=0.005)
    phi = np.array([s["structure"]["dihedral_0_1_2_3"] for s in samples])
    assert phi.min() == pytest.approx(-60.5372, abs=0.05)
    assert phi.max() == pytest.approx(60.9252, abs=0.05)
    assert np.all(np.abs(phi) < 75.0), "default H2O2 must stay inside the cis well"
    dip = np.array([s["energy"]["terms"]["dihedral"] for s in samples])
    assert dip.max() == pytest.approx(12.222, abs=0.05)
    assert dip.min() == pytest.approx(0.0000, abs=0.05)
    assert samples[0]["energy"]["terms"]["dihedral"] == pytest.approx(12.0, abs=1e-6)
    assert samples[0]["energy"]["kinetic"] == pytest.approx(2.016, abs=1e-9)

    # k=0 free rotor crosses the 90 degree barrier (unwrapped dihedral passes beyond it).
    _, free, _ = _run("05a_h2o2_dihedral", overrides={"dihedral_k": 0.0})
    free_phi = np.array([s["structure"]["dihedral_0_1_2_3"] for s in free.samples])
    assert np.abs(free_phi).max() > 150.0


def test_full_05b_nh3_zero_momentum_numbers(full_runs):
    raw = _load_raw("05b_nh3_improper", "scenario.json")
    _, runner, summary = full_runs["05b_nh3_improper"]
    atoms = raw["system"]["atoms"]
    v_n = atoms[3]["velocity"][2]
    v_h = atoms[0]["velocity"][2]
    assert atoms[1]["velocity"] == atoms[2]["velocity"] == [0.0, 0.0, v_h]
    total_momentum = 14.0 * v_n + 3.0 * 1.008 * v_h
    assert total_momentum == pytest.approx(0.0, abs=1e-9)
    expected_ekin = 0.5 * 14.0 * v_n**2 + 3.0 * 0.5 * 1.008 * v_h**2
    assert expected_ekin == pytest.approx(0.63, abs=1e-6)

    samples = runner.samples
    assert summary["energy_initial"] == pytest.approx(0.63, abs=1e-6)
    assert summary["energy_drift_percent"] == pytest.approx(0.02372, abs=0.005)
    chi = np.array([s["structure"]["improper_0_1_2_3"] for s in samples])
    assert chi[0] == pytest.approx(-37.65113, abs=0.02)
    assert chi.min() == pytest.approx(-39.6777, abs=0.05)
    assert chi.max() == pytest.approx(-35.4016, abs=0.05)
    bonds = np.array([s["structure"]["bond_3_0"] for s in samples])
    assert bonds.min() == pytest.approx(0.100409, abs=1e-4)
    assert bonds.max() == pytest.approx(0.101566, abs=1e-4)
    angle = np.array([s["structure"]["angle_1_3_2"] for s in samples])
    assert angle.min() == pytest.approx(105.2299, abs=0.05)
    assert angle.max() == pytest.approx(110.3086, abs=0.05)
    assert max(s["energy"]["terms"]["bond"] for s in samples) == pytest.approx(0.1311, abs=0.003)
    assert max(s["energy"]["terms"]["angle"] for s in samples) == pytest.approx(0.4960, abs=0.005)
    assert max(s["energy"]["terms"]["improper"] for s in samples) == pytest.approx(0.0925, abs=0.003)
    assert min(s["energy"]["kinetic"] for s in samples) == pytest.approx(0.0085, abs=0.003)

    # Centre of mass stays fixed (zero total momentum).
    sys = runner.simulation.system
    masses = np.array([p.mass for p in sys.particles])
    positions = np.array([p.position for p in sys.particles])
    com_final = (masses[:, None] * positions).sum(axis=0) / masses.sum()
    com_initial = masses @ np.array([a["position"] for a in atoms]) / masses.sum()
    assert np.allclose(com_final, com_initial, atol=1e-9)

    # k_improper trends: softer -> larger chi amplitude and smaller improper peak.
    _, soft, _ = _run("05b_nh3_improper", overrides={"improper_k": 30.0})
    _, stiff, _ = _run("05b_nh3_improper", overrides={"improper_k": 400.0})
    soft_chi = np.array([s["structure"]["improper_0_1_2_3"] for s in soft.samples])
    stiff_chi = np.array([s["structure"]["improper_0_1_2_3"] for s in stiff.samples])
    width = chi.max() - chi.min()
    assert (soft_chi.max() - soft_chi.min()) > width > (stiff_chi.max() - stiff_chi.min())
    assert max(s["energy"]["terms"]["improper"] for s in soft.samples) < (
        max(s["energy"]["terms"]["improper"] for s in samples)
    ) < max(s["energy"]["terms"]["improper"] for s in stiff.samples)


def test_full_06_nve_numbers_and_drift_normalization(full_runs):
    _, runner, summary = full_runs["06_lj_nve"]
    samples = runner.samples
    assert summary["energy_drift_percent"] == pytest.approx(0.33041, abs=0.005)
    assert summary["energy_scale"] == pytest.approx(411.904, abs=0.05)
    assert summary["energy_initial"] == pytest.approx(216.7015, abs=0.02)
    assert samples[0]["energy"]["terms"]["lj"] == pytest.approx(-195.2027, abs=0.01)
    temps = np.array([s["temperature"] for s in samples])
    pressure = np.array([s["pressure"] for s in samples])
    assert samples[0]["temperature"] == pytest.approx(266.348, abs=0.05)
    assert temps.min() == pytest.approx(249.708, abs=0.1)
    assert temps.max() == pytest.approx(295.938, abs=0.1)
    assert temps.mean() == pytest.approx(277.321, abs=0.1)
    assert pressure[0] == pytest.approx(-43.420, abs=0.1)
    assert pressure.max() == pytest.approx(414.26, abs=0.5)
    assert pressure.mean() == pytest.approx(281.45, abs=0.5)
    assert pressure[-1] == pytest.approx(290.38, abs=0.5)

    # Low initial temperatures have near-zero/negative total energy; the
    # normalized energy scale keeps the check meaningful and passing.
    for target, expected_t0, expected_scale, expected_drift in [
        (100.0, 88.78, 195.20, 0.6469),
        (150.0, 133.17, 205.95, 0.6214),
    ]:
        _, r, s = _run("06_lj_nve", overrides={"init_temperature": target})
        assert r.samples[0]["temperature"] == pytest.approx(expected_t0, abs=0.2)
        assert s["energy_scale"] == pytest.approx(expected_scale, abs=0.5)
        assert s["energy_drift_percent"] == pytest.approx(expected_drift, abs=0.02)
        assert s["energy_drift_percent"] < 1.0
        assert s["checks"][0]["passed"] is True
    _, r100, s100 = _run("06_lj_nve", overrides={"init_temperature": 100.0})
    assert s100["energy_initial"] < -50.0
    assert s100["energy_scale"] == pytest.approx(195.203, abs=0.1)  # dominated by |LJ term|, not |E_total|


def test_full_07_nvt_numbers_and_adaptive_checks(full_runs):
    _, runner, summary = full_runs["07_lj_nvt"]
    samples = runner.samples
    temps = np.array([s["temperature"] for s in samples])
    pressures = np.array([s["pressure"] for s in samples])
    tail = temps[-math.ceil(len(temps) * 0.5):]
    assert samples[0]["temperature"] == pytest.approx(443.913, abs=0.05)
    assert samples[-1]["temperature"] == pytest.approx(301.204, abs=0.1)
    assert summary["temperature_mean"] == pytest.approx(311.080, abs=0.1)
    assert summary["temperature_final"] == pytest.approx(301.204, abs=0.1)
    assert summary["checks"][0]["passed"] is True
    assert summary["checks"][0]["value"] == pytest.approx(_tail_mean(samples, "temperature"), abs=0.01)
    assert summary["checks"][0]["value"] == pytest.approx(299.96, abs=0.05)
    assert np.std(tail) == pytest.approx(4.96, abs=0.05)
    assert "relative tolerance 15%" in summary["checks"][0]["description"]
    assert "run.thermostat.target_temperature=300" in summary["checks"][0]["description"]
    assert summary["energy_final"] == pytest.approx(246.457, abs=0.1)
    assert pressures[0] == pytest.approx(152.7, abs=0.2)
    assert pressures.max() == pytest.approx(482.59, abs=0.5)
    assert pressures.mean() == pytest.approx(361.10, abs=0.5)
    assert pressures[-1] == pytest.approx(319.85, abs=0.5)

    # Adaptive check follows a changed target temperature (cold direction).
    _, cold, cold_summary = _run("07_lj_nvt", overrides={"target_temperature": 150.0})
    cold_check = cold_summary["checks"][0]
    assert cold_check["passed"] is True
    assert cold_check["value"] == pytest.approx(150.54, abs=0.5)
    assert "target_temperature=150" in cold_check["description"]

    # Warm override with a shorter run; tail_fraction still finds the target.
    _, warm, warm_summary = _run(
        "07_lj_nvt", overrides={"target_temperature": 450.0}, steps=750
    )
    warm_check = warm_summary["checks"][0]
    assert warm_check["passed"] is True
    assert warm_check["value"] == pytest.approx(_tail_mean(warm.samples, "temperature"), abs=0.01)
    assert warm_check["value"] == pytest.approx(450.0, rel=0.12)
    assert "target_temperature=450" in warm_check["description"]

    # tau=0.01 ps is now inside the declared allowed range (dt/tau = 0.2) and
    # converges to the target while strongly suppressing fluctuations.
    _, very_strong, very_strong_summary = _run("07_lj_nvt", overrides={"tau": 0.01})
    vs_temps = np.array([s["temperature"] for s in very_strong.samples])
    vs_tail = vs_temps[-math.ceil(len(vs_temps) * 0.5):]
    assert very_strong_summary["checks"][0]["passed"] is True
    assert very_strong_summary["checks"][0]["value"] == pytest.approx(299.99, abs=0.05)
    assert vs_temps[-1] == pytest.approx(300.33, abs=0.2)
    assert np.std(vs_tail) == pytest.approx(1.16, abs=0.05)
    assert vs_tail.min() == pytest.approx(297.45, abs=0.1)
    assert vs_tail.max() == pytest.approx(302.65, abs=0.1)
    assert very_strong_summary["temperature_mean"] == pytest.approx(301.51, abs=0.1)

    # tau=0.001 ps is outside the allowed range and would also violate dt/tau < 1.
    scenario7 = registry.load_scenario("07_lj_nvt")
    with pytest.raises(ScenarioError) as exc_tau:
        ScenarioRunner(scenario7, overrides={"tau": 0.001})
    assert "tau" in str(exc_tau.value)

    # tau=0.05 (strong coupling) still converges to the target; tail-50% std ~3.23 K.
    _, strong, strong_summary = _run("07_lj_nvt", overrides={"tau": 0.05})
    strong_temps = np.array([s["temperature"] for s in strong.samples])
    strong_tail = strong_temps[-math.ceil(len(strong_temps) * 0.5):]
    assert strong_summary["checks"][0]["passed"] is True
    assert strong_summary["checks"][0]["value"] == pytest.approx(299.9, abs=0.5)
    assert np.std(strong_tail) == pytest.approx(3.23, abs=0.05)
    assert strong_summary["temperature_mean"] == pytest.approx(303.24, abs=0.1)


def test_full_08_npt_numbers_checks_and_boundaries(full_runs):
    raw = _load_raw("08_lj_npt", "scenario.json")
    params = {p["key"]: p for p in raw["parameters"]}
    # Gas-real isothermal compressibility: beta = 1/P ~ 1 bar^-1 at the 1 bar target.
    assert params["beta"]["value"] == pytest.approx(1.0)
    assert params["beta"]["min"] == pytest.approx(0.01)
    assert params["beta"]["max"] == pytest.approx(2.0)
    assert params["tau_P"]["min"] == pytest.approx(0.5)
    assert params["target_pressure"]["max"] == pytest.approx(500.0)

    _, runner, summary = full_runs["08_lj_npt"]
    samples = runner.samples
    boxes = np.array([s["structure"]["box_length"] for s in samples])
    temps = np.array([s["temperature"] for s in samples])
    pressures = np.array([s["pressure"] for s in samples])
    assert summary["checks"][0]["passed"] is True
    assert summary["checks"][1]["passed"] is True
    assert summary["checks"][0]["value"] == pytest.approx(300.119, abs=0.1)
    assert summary["checks"][1]["value"] == pytest.approx(17.173, abs=0.01)
    assert "target_temperature=300" in summary["checks"][0]["description"]
    assert "relative tolerance 12%" in summary["checks"][0]["description"]
    assert summary["box_initial"] == pytest.approx(2.5, abs=1e-12)
    # The initial negative-pressure phase briefly pins the box at the safety floor,
    # then the box expands to the ~17.3 nm 1 bar gas equilibrium.
    assert boxes.min() == pytest.approx(2.2450, abs=1e-3)
    assert boxes[-1] == pytest.approx(17.2909, abs=0.01)
    assert summary["box_final"] == pytest.approx(17.2909, abs=0.01)
    assert temps[0] == pytest.approx(266.348, abs=0.05)
    assert temps.max() == pytest.approx(300.88, abs=0.2)
    assert summary["temperature_mean"] == pytest.approx(298.4, abs=0.1)
    assert temps[-1] == pytest.approx(300.16, abs=0.2)
    assert pressures[0] == pytest.approx(-43.42, abs=0.1)
    assert pressures.max() == pytest.approx(86.83, abs=0.5)
    assert pressures.min() == pytest.approx(-72.66, abs=0.5)
    assert pressures[-1] == pytest.approx(0.99, abs=0.05)
    assert pressures.mean() == pytest.approx(2.16, abs=0.1)
    half = len(pressures) // 2
    assert pressures[half:].mean() == pytest.approx(1.02, abs=0.05)
    assert summary["energy_initial"] == pytest.approx(216.7015, abs=0.02)
    assert summary["energy_final"] == pytest.approx(461.02, abs=0.5)

    # Compression demo with gas-real beta at 400 and 500 bar: the box hits the
    # safety floor, gets clamped, and both adaptive checks still pass.
    _, comp400, comp400_summary = _run("08_lj_npt", overrides={"target_pressure": 400.0})
    comp400_L = np.array([s["structure"]["box_length"] for s in comp400.samples])
    assert comp400_L[-1] == pytest.approx(2.4503, abs=0.005)
    assert all(s["passed"] for s in comp400_summary["checks"])

    _, comp, comp_summary = _run("08_lj_npt", overrides={"target_pressure": 500.0})
    comp_L = np.array([s["structure"]["box_length"] for s in comp.samples])
    assert comp_L[-1] == pytest.approx(2.3374, abs=0.005)
    assert comp_L.min() == pytest.approx(2.2450, abs=1e-3)
    assert comp_summary["checks"][0]["passed"] is True
    assert comp_summary["checks"][1]["passed"] is True

    # Worst-case parameter corner (and cold temperature) pins the box at the
    # engine's neighbor-list safety floor without crashing; checks remain valid.
    harsh_overrides = {
        "target_temperature": 150.0,
        "target_pressure": 500.0,
        "beta": 2.0,
        "tau_P": 0.5,
    }
    _, harsh, harsh_summary = _run("08_lj_npt", overrides=harsh_overrides)
    harsh_L = np.array([s["structure"]["box_length"] for s in harsh.samples])
    floor = 2.0 * (1.1125 + 0.01)
    assert floor == pytest.approx(2.245)
    assert harsh_L.min() >= floor - 1e-6
    assert harsh_L.min() == pytest.approx(2.2450, abs=1e-3)
    assert np.all(np.isfinite(harsh_L))
    assert all(s["passed"] for s in harsh_summary["checks"])
    assert harsh_summary["checks"][1]["value"] >= 2.2
    assert harsh_summary["checks"][1]["value"] <= 40.0

    # Warm target-temperature override converges to a larger equilibrium box.
    _, warm, warm_summary = _run("08_lj_npt", overrides={"target_temperature": 450.0})
    warm_L = np.array([s["structure"]["box_length"] for s in warm.samples])
    assert warm_L[-1] == pytest.approx(19.77, abs=0.02)
    warm_check = warm_summary["checks"][0]
    assert warm_check["passed"] is True
    assert warm_check["value"] == pytest.approx(_tail_mean(warm.samples, "temperature"), abs=0.01)
    assert warm_check["value"] == pytest.approx(450.0, rel=0.12)
    assert warm_summary["checks"][1]["passed"] is True

    # Hot expansion corner (600 K, max beta, min tau_P) stays within the box check.
    _, hot, hot_summary = _run(
        "08_lj_npt",
        overrides={"target_temperature": 600.0, "beta": 2.0, "tau_P": 0.5},
    )
    hot_L = np.array([s["structure"]["box_length"] for s in hot.samples])
    assert hot_L[-1] == pytest.approx(21.79, abs=0.05)
    assert all(s["passed"] for s in hot_summary["checks"])

    # Out-of-range barostat parameters are rejected at validation time.
    scenario = registry.load_scenario("08_lj_npt")
    with pytest.raises(ScenarioError) as excinfo:
        ScenarioRunner(scenario, overrides={"beta": 5.0})
    assert "maximum" in str(excinfo.value) or "beta" in str(excinfo.value)



def test_full_09_water_aggregation_numbers(full_runs):
    raw = _load_raw("09_water_vacuum", "scenario.json")
    assert "早期团聚" in raw["title"]
    assert "键与键角" in raw["summary"]
    assert "软化谐振键角" not in raw["summary"]
    _, runner, summary = full_runs["09_water_vacuum"]
    samples = runner.samples
    s0 = samples[0]
    sN = samples[-1]
    assert s0["energy"]["terms"]["coulomb"] == pytest.approx(-19.3647, abs=0.05)
    assert s0["energy"]["terms"]["lj"] == pytest.approx(-3.2219, abs=0.05)
    assert s0["energy"]["potential"] == pytest.approx(-22.5866, abs=0.05)
    assert s0["energy"]["kinetic"] == pytest.approx(83.739, abs=0.1)
    assert summary["energy_initial"] == pytest.approx(61.1526, abs=0.05)
    assert s0["temperature"] == pytest.approx(113.802, abs=0.1)
    assert sN["energy"]["terms"]["coulomb"] == pytest.approx(-83.599, abs=0.5)
    assert sN["energy"]["terms"]["lj"] == pytest.approx(-5.040, abs=0.05)
    assert sN["energy"]["kinetic"] == pytest.approx(125.755, abs=0.2)
    assert sN["temperature"] == pytest.approx(170.902, abs=0.2)
    assert summary["temperature_mean"] == pytest.approx(128.911, abs=0.2)
    assert summary["energy_scale"] == pytest.approx(83.739, abs=0.1)
    assert summary["energy_drift_percent"] == pytest.approx(0.00280, abs=0.001)
    assert summary["checks"][0]["passed"] is True

    bond_keys = [k for k in s0["structure"] if k.startswith("bond_")]
    angle_keys = [k for k in s0["structure"] if k.startswith("angle_")]
    assert len(bond_keys) == 40 and len(angle_keys) == 20
    bmin = min(min(s["structure"][k] for k in bond_keys) for s in samples)
    bmax = max(max(s["structure"][k] for k in bond_keys) for s in samples)
    amin = min(min(s["structure"][k] for k in angle_keys) for s in samples)
    amax = max(max(s["structure"][k] for k in angle_keys) for s in samples)
    assert bmin == pytest.approx(0.08131, abs=5e-4)
    assert bmax == pytest.approx(0.12129, abs=5e-4)
    assert amin == pytest.approx(86.94, abs=0.1)
    assert amax == pytest.approx(124.68, abs=0.1)
    mol0_bond = np.array([s["structure"]["bond_0_1"] for s in samples])
    mol0_angle = np.array([s["structure"]["angle_1_0_2"] for s in samples])
    assert mol0_bond.min() == pytest.approx(0.08937, abs=5e-4)
    assert mol0_bond.max() == pytest.approx(0.11281, abs=5e-4)
    assert mol0_angle.min() == pytest.approx(95.03, abs=0.1)
    assert mol0_angle.max() == pytest.approx(109.63, abs=0.1)

    # Initial/final cluster metrics from the actual PDB frames.
    m0 = _water_cluster_metrics(_parse_pdb_coords(runner.frames[0]))
    mN = _water_cluster_metrics(_parse_pdb_coords(runner.frames[-1]))
    assert m0["rg"] == pytest.approx(0.7826, abs=5e-4)
    assert mN["rg"] == pytest.approx(0.7802, abs=5e-4)
    assert m0["min_com"] == pytest.approx(0.500, abs=0.01)
    assert mN["min_com"] == pytest.approx(0.388, abs=0.01)
    assert mN["min_com"] < m0["min_com"] - 0.08
    assert m0["min_oh"] == pytest.approx(0.401, abs=0.01)
    assert mN["min_oh"] == pytest.approx(0.300, abs=0.02)
    assert m0["hbond_contacts"] == 0 and mN["hbond_contacts"] == 0
    assert mN["min_oh"] > 0.25, "0.2 ps shows approach but no sub-0.25 nm H-bond contacts"

    # All observations for the first molecule's angle are resolved in snapshots.
    assert "structure.angle_1_0_2" in {obs["key"] for obs in raw["observables"]}


def test_full_09_dt_001_claims(full_runs):
    """Lesson 09 distinguishes extending physical time from fixed-time step-size error."""

    scenario, default_runner, default_summary = full_runs["09_water_vacuum"]
    # Replace dt by constructing a runner with dt override (not a scenario parameter).
    runner_1ps = ScenarioRunner(scenario, dt=0.001, steps=1000)
    summary_1ps = runner_1ps.run()
    samples = runner_1ps.samples
    bond_keys = [k for k in samples[0]["structure"] if k.startswith("bond_")]
    angle_keys = [k for k in samples[0]["structure"] if k.startswith("angle_")]
    bmin = min(min(s["structure"][k] for k in bond_keys) for s in samples)
    bmax = max(max(s["structure"][k] for k in bond_keys) for s in samples)
    amin = min(min(s["structure"][k] for k in angle_keys) for s in samples)
    amax = max(max(s["structure"][k] for k in angle_keys) for s in samples)
    temps = np.array([s["temperature"] for s in samples])
    assert samples[-1]["time"] == pytest.approx(1.0, abs=1e-12)
    assert summary_1ps["energy_drift_percent"] == pytest.approx(0.5890, abs=0.01)
    assert summary_1ps["checks"][0]["passed"] is True
    assert temps.mean() == pytest.approx(581.67, abs=1.0)
    assert temps[-1] == pytest.approx(1069.08, abs=5.0)
    assert bmin == pytest.approx(0.0729, abs=0.002)
    assert bmax == pytest.approx(0.1631, abs=0.002)
    assert amin == pytest.approx(9.68, abs=0.5)
    assert amax == pytest.approx(148.74, abs=0.5)

    # Fixed physical time 0.2 ps with dt=0.001 (200 steps): drift ~0.060%, structure close to default.
    runner_02ps = ScenarioRunner(scenario, dt=0.001, steps=200)
    summary_02ps = runner_02ps.run()
    samples02 = runner_02ps.samples
    temps02 = np.array([s["temperature"] for s in samples02])
    bmin02 = min(min(s["structure"][k] for k in bond_keys) for s in samples02)
    bmax02 = max(max(s["structure"][k] for k in bond_keys) for s in samples02)
    amin02 = min(min(s["structure"][k] for k in angle_keys) for s in samples02)
    amax02 = max(max(s["structure"][k] for k in angle_keys) for s in samples02)
    assert samples02[-1]["time"] == pytest.approx(0.2, abs=1e-12)
    assert summary_02ps["energy_drift_percent"] == pytest.approx(0.0602, abs=0.005)
    assert summary_02ps["checks"][0]["passed"] is True
    assert temps02.mean() == pytest.approx(130.24, abs=0.5)
    assert temps02[-1] == pytest.approx(171.91, abs=0.5)
    assert bmin02 == pytest.approx(0.0834, abs=0.002)
    assert bmax02 == pytest.approx(0.1210, abs=0.002)
    assert amin02 == pytest.approx(87.15, abs=0.5)
    assert amax02 == pytest.approx(120.75, abs=0.5)
    # The default 0.2 ps physical time claim itself still holds.
    assert default_runner.samples[-1]["time"] == pytest.approx(0.2, abs=1e-12)
    assert default_summary["energy_drift_percent"] == pytest.approx(0.00280, abs=0.001)


# ---------------------------------------------------------------------------
# Validation errors and parameter override plumbing
# ---------------------------------------------------------------------------


def test_degree_misuse_is_rejected_with_radian_hint():
    raw04 = _load_raw("04_angle", "scenario.json")
    raw04["system"]["angles"][0]["theta0"] = 109.47  # degrees instead of radians
    with pytest.raises(ScenarioError) as exc04:
        Scenario.from_dict(raw04)
    assert "radians" in str(exc04.value) and "math.radians" in str(exc04.value)

    raw05b = _load_raw("05b_nh3_improper", "scenario.json")
    raw05b["system"]["impropers"][0]["chi0"] = -37.65  # degrees instead of radians
    with pytest.raises(ScenarioError) as exc05b:
        Scenario.from_dict(raw05b)
    assert "radians" in str(exc05b.value) and "math.radians" in str(exc05b.value)

    # Observable group enum is now enforced by the engine as well as the schema.
    raw01 = _load_raw("01_inertia", "scenario.json")
    raw01["observables"][0]["group"] = "weird"
    with pytest.raises(ScenarioError) as exc_group:
        Scenario.from_dict(raw01)
    assert "energy/thermo/structure" in str(exc_group.value)


def test_parameter_overrides_apply():
    # 01: atom velocity component override changes kinetic energy predictably.
    _, runner, _ = _short("01_inertia", overrides={"vx": 2.0})
    assert runner.samples[0]["energy"]["kinetic"] == pytest.approx(2.0, abs=1e-12)

    # 02: atom charge overrides (same-sign charges -> repulsive positive Coulomb term).
    _, runner, _ = _short("02_nonbonded", overrides={"q_A": 0.5, "q_B": 0.5})
    expected_coulomb = KE_COUL * 0.5 * 0.5 / 1.0
    assert runner.samples[0]["energy"]["terms"]["coulomb"] == pytest.approx(expected_coulomb, abs=1e-9)
    _, runner, _ = _short("02_nonbonded", overrides={"q_A": 0.0, "q_B": 0.0})
    assert runner.samples[0]["energy"]["terms"]["coulomb"] == pytest.approx(0.0, abs=1e-12)

    # 03: bond force constant override scales initial bond potential.
    _, runner, _ = _short("03_bond", overrides={"bond_k": 150000.0})
    assert runner.samples[0]["energy"]["terms"]["bond"] == pytest.approx(
        0.5 * 150000.0 * 0.03**2, abs=1e-9
    )

    # 04: bending force constant override changes angle amplitude (short check only).
    _, runner, _ = _short("04_angle", overrides={"k_theta": 100.0})
    assert runner.finished

    # 05a: dihedral k override changes initial potential 8[1 - cos(2*60 deg)] * (k/8).
    _, runner, _ = _short("05a_h2o2_dihedral", overrides={"dihedral_k": 4.0})
    assert runner.samples[0]["energy"]["terms"]["dihedral"] == pytest.approx(6.0, abs=1e-6)
    assert runner.samples[0]["energy"]["total"] == pytest.approx(8.016, abs=1e-6)

    # 06: run.initial_temperature override rescales MB velocities deterministically.
    _, runner, _ = _short("06_lj_nve", overrides={"init_temperature": 600.0})
    assert runner.samples[0]["temperature"] > 400.0

    # 08: run.barostat.target_pressure override changes box response direction.
    scenario = registry.load_scenario("08_lj_npt")
    runner = ScenarioRunner(scenario, overrides={"target_pressure": 500.0}, steps=50)
    runner.run()
    box_initial = runner.samples[0]["structure"]["box_length"]
    box_final = runner.samples[-1]["structure"]["box_length"]
    assert box_initial == pytest.approx(2.5, abs=1e-12)
    assert box_final < box_initial - 0.01

    # 09: run.initial_temperature override changes sampled temperature.
    _, runner, _ = _short("09_water_vacuum", overrides={"init_temperature": 300.0})
    assert runner.samples[0]["temperature"] > 150.0
