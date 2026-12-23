"""Scenario definition, validation, deterministic execution, and output policy."""

from __future__ import annotations

import copy
import json
import math
import numbers
import re
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from .geometry import BOX_MARGIN, resolve_verlet_rlist
from .observables import observable_value
from .pipeline import Simulation, StepOutcome

DEFAULT_NONBONDED: dict[str, Any] = {
    "lj": False,
    "coulomb": False,
    "cutoff": None,
    "rlist": None,
    "neighbor_rebuild": 1,
    "use_neighbor_list": False,
}

DEFAULT_RUN: dict[str, Any] = {
    "dt": 0.001,
    "steps": 100,
    "seed": 42,
    "ensemble": "NVE",
    "initial_temperature": None,
    "sample_stride": 10,
    "frame_stride": 50,
    "thermostat": None,
    "barostat": None,
}

ALLOWED_ENSEMBLES = ("NVE", "NVT", "NPT")
ALLOWED_CHECK_KINDS = ("energy_drift_percent", "observable_mean")
ALLOWED_OBSERVABLE_GROUPS = ("energy", "thermo", "structure")


class ScenarioError(ValueError):
    """Raised when a scenario definition or override is invalid."""


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ScenarioError(f"{label}: expected a JSON object, got {type(value).__name__}")
    return value


def _require_list(value: Any, label: str) -> list[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise ScenarioError(f"{label}: expected a list, got {type(value).__name__}")
    return list(value)


def _require_key(mapping: Mapping[str, Any], key: str, label: str) -> Any:
    if key not in mapping:
        raise ScenarioError(f"{label}.{key} is required")
    return mapping[key]


def _to_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ScenarioError(f"{label}: expected a number, got {value!r}")
    out = float(value)
    if not math.isfinite(out):
        raise ScenarioError(f"{label}: must be finite, got {value!r}")
    return out


def _to_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ScenarioError(f"{label}: expected an integer, got {value!r}")
    out = float(value)
    if not math.isfinite(out) or not out.is_integer():
        raise ScenarioError(f"{label}: expected an integer, got {value!r}")
    return int(out)


def _to_bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ScenarioError(f"{label}: expected true or false, got {value!r}")
    return value


def _to_str(value: Any, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ScenarioError(f"{label}: expected a string, got {value!r}")
    if not allow_empty and not value.strip():
        raise ScenarioError(f"{label}: must be a non-empty string")
    return value


def _to_vec3(value: Any, label: str) -> list[float]:
    if isinstance(value, (str, bytes)):
        raise ScenarioError(f"{label}: expected a 3-component vector")
    try:
        items = list(value)
    except TypeError as exc:
        raise ScenarioError(f"{label}: expected a 3-component vector") from exc
    if len(items) != 3:
        raise ScenarioError(f"{label}: expected 3 components, got {len(items)}")
    return [_to_float(item, f"{label}[{idx}]") for idx, item in enumerate(items)]


def _to_index(value: Any, n_atoms: int, label: str) -> int:
    idx = _to_int(value, label)
    if idx < 0 or idx >= n_atoms:
        raise ScenarioError(f"{label}: atom index {idx} out of range 0..{n_atoms - 1}")
    return idx


def _parse_path(path: str) -> list[str]:
    if not isinstance(path, str) or not path.strip():
        raise ScenarioError("parameter path must be a non-empty dot-separated string")
    parts = path.split(".")
    if any(part == "" for part in parts):
        raise ScenarioError(f"invalid parameter path {path!r}: empty segment")
    return parts


def _list_index(segment: str, path: str, length: int) -> int:
    try:
        index = int(segment)
    except ValueError as exc:
        raise ScenarioError(
            f"invalid parameter path {path!r}: list index {segment!r} is not an integer"
        ) from exc
    if index < 0 or index >= length:
        raise ScenarioError(
            f"invalid parameter path {path!r}: list index {index} out of range (length {length})"
        )
    return index


def _resolve_path(data: Any, path: str) -> Any:
    current = data
    for part in _parse_path(path):
        if isinstance(current, Mapping):
            if part not in current:
                raise ScenarioError(f"invalid parameter path {path!r}: key {part!r} not found")
            current = current[part]
        elif isinstance(current, list):
            current = current[_list_index(part, path, len(current))]
        else:
            raise ScenarioError(
                f"invalid parameter path {path!r}: cannot descend into "
                f"{type(current).__name__} at {part!r}"
            )
    return current


def _set_path(data: Any, path: str, value: Any) -> None:
    parts = _parse_path(path)
    current = data
    for part in parts[:-1]:
        if isinstance(current, Mapping):
            if part not in current:
                raise ScenarioError(f"invalid parameter path {path!r}: key {part!r} not found")
            current = current[part]
        elif isinstance(current, list):
            current = current[_list_index(part, path, len(current))]
        else:
            raise ScenarioError(
                f"invalid parameter path {path!r}: cannot descend into "
                f"{type(current).__name__} at {part!r}"
            )
    last = parts[-1]
    if isinstance(current, Mapping):
        if last not in current:
            raise ScenarioError(f"invalid parameter path {path!r}: key {last!r} not found")
        current[last] = value
    elif isinstance(current, list):
        current[_list_index(last, path, len(current))] = value
    else:
        raise ScenarioError(
            f"invalid parameter path {path!r}: cannot set into {type(current).__name__}"
        )


def _coerce_value_like(template: Any, value: Any, label: str) -> Any:
    """Coerce an override/parameter value to the type of the current config value."""
    if isinstance(template, bool):
        if not isinstance(value, bool):
            raise ScenarioError(f"{label}: expected a boolean, got {value!r}")
        return bool(value)
    if isinstance(template, str):
        if not isinstance(value, str):
            raise ScenarioError(f"{label}: expected a string, got {value!r}")
        return value
    if isinstance(template, numbers.Integral) and not isinstance(template, bool):
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ScenarioError(f"{label}: expected an integer, got {value!r}")
        fval = float(value)
        if not math.isfinite(fval) or not fval.is_integer():
            raise ScenarioError(f"{label}: expected an integer, got {value!r}")
        return int(fval)
    if isinstance(template, numbers.Real) and not isinstance(template, bool):
        if isinstance(value, bool) or not isinstance(value, numbers.Real):
            raise ScenarioError(f"{label}: expected a number, got {value!r}")
        fval = float(value)
        if not math.isfinite(fval):
            raise ScenarioError(f"{label}: must be finite, got {value!r}")
        return fval
    if template is None:
        if value is None:
            return None
        if isinstance(value, bool):
            return bool(value)
        if isinstance(value, numbers.Real):
            fval = float(value)
            if not math.isfinite(fval):
                raise ScenarioError(f"{label}: must be finite, got {value!r}")
            return fval
        if isinstance(value, str):
            return value
        raise ScenarioError(f"{label}: unsupported override value {value!r}")
    raise ScenarioError(f"{label}: unsupported config value type {type(template).__name__}")


def _values_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, numbers.Real) and isinstance(b, numbers.Real):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12)
    return a == b


# ---------------------------------------------------------------------------
# Section parsers / normalizers
# ---------------------------------------------------------------------------


def _normalize_system(raw_system: Any) -> dict[str, Any]:
    system_raw = _require_mapping(raw_system, "system")
    atoms_raw = _require_key(system_raw, "atoms", "system")
    atoms_list = _require_list(atoms_raw, "system.atoms")
    if not atoms_list:
        raise ScenarioError("system.atoms must contain at least one atom")
    atoms: list[dict[str, Any]] = []
    for idx, atom_raw in enumerate(atoms_list):
        label = f"system.atoms[{idx}]"
        atom = _require_mapping(atom_raw, label)
        name = _to_str(_require_key(atom, "name", label), f"{label}.name")
        mass = _to_float(_require_key(atom, "mass", label), f"{label}.mass")
        if mass <= 0.0:
            raise ScenarioError(f"{label}.mass must be > 0, got {mass}")
        charge = _to_float(_require_key(atom, "charge", label), f"{label}.charge")
        position = _to_vec3(_require_key(atom, "position", label), f"{label}.position")
        velocity = _to_vec3(atom.get("velocity", [0.0, 0.0, 0.0]), f"{label}.velocity")
        sigma = _to_float(atom.get("sigma", 0.0), f"{label}.sigma")
        if sigma < 0.0:
            raise ScenarioError(f"{label}.sigma must be >= 0, got {sigma}")
        epsilon = _to_float(atom.get("epsilon", 0.0), f"{label}.epsilon")
        if epsilon < 0.0:
            raise ScenarioError(f"{label}.epsilon must be >= 0, got {epsilon}")
        atoms.append(
            {
                "name": name,
                "mass": mass,
                "charge": charge,
                "position": position,
                "velocity": velocity,
                "sigma": sigma,
                "epsilon": epsilon,
            }
        )

    box_raw = system_raw.get("box", None)
    if box_raw is None:
        box: float | None = None
    else:
        box = _to_float(box_raw, "system.box")
        if box <= 0.0:
            raise ScenarioError(f"system.box must be > 0, got {box}")

    n_atoms = len(atoms)
    bonds = _normalize_bonds(system_raw.get("bonds", []), n_atoms)
    angles = _normalize_angles(system_raw.get("angles", []), n_atoms)
    dihedrals = _normalize_dihedrals(system_raw.get("dihedrals", []), n_atoms)
    impropers = _normalize_impropers(system_raw.get("impropers", []), n_atoms)
    return {
        "box": box,
        "atoms": atoms,
        "bonds": bonds,
        "angles": angles,
        "dihedrals": dihedrals,
        "impropers": impropers,
    }


def _normalize_bonds(raw: Any, n_atoms: int) -> list[dict[str, Any]]:
    items = [] if raw is None else _require_list(raw, "system.bonds")
    bonds: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    for idx, item in enumerate(items):
        label = f"system.bonds[{idx}]"
        obj = _require_mapping(item, label)
        i = _to_index(_require_key(obj, "i", label), n_atoms, f"{label}.i")
        j = _to_index(_require_key(obj, "j", label), n_atoms, f"{label}.j")
        if i == j:
            raise ScenarioError(f"{label}: bond atom indices must be distinct")
        key = (i, j) if i < j else (j, i)
        if key in seen:
            raise ScenarioError(
                f"{label}: duplicate bond between atoms ({i}, {j})"
            )
        seen.add(key)
        k = _to_float(_require_key(obj, "k", label), f"{label}.k")
        if k < 0.0:
            raise ScenarioError(f"{label}.k must be >= 0, got {k}")
        r0 = _to_float(_require_key(obj, "r0", label), f"{label}.r0")
        if r0 <= 0.0:
            raise ScenarioError(f"{label}.r0 must be > 0, got {r0}")
        bonds.append({"i": i, "j": j, "k": k, "r0": r0})
    return bonds


def _normalize_angles(raw: Any, n_atoms: int) -> list[dict[str, Any]]:
    items = [] if raw is None else _require_list(raw, "system.angles")
    angles: list[dict[str, Any]] = []
    seen: set[tuple[int, int, int]] = set()
    for idx, item in enumerate(items):
        label = f"system.angles[{idx}]"
        obj = _require_mapping(item, label)
        i = _to_index(_require_key(obj, "i", label), n_atoms, f"{label}.i")
        j = _to_index(_require_key(obj, "j", label), n_atoms, f"{label}.j")
        k = _to_index(_require_key(obj, "k", label), n_atoms, f"{label}.k")
        if len({i, j, k}) != 3:
            raise ScenarioError(f"{label}: angle atom indices must be distinct")
        a, b = (i, k) if i < k else (k, i)
        key = (j, a, b)
        if key in seen:
            raise ScenarioError(
                f"{label}: duplicate angle on atoms ({i}, {j}, {k})"
            )
        seen.add(key)
        k_theta = _to_float(_require_key(obj, "k_theta", label), f"{label}.k_theta")
        if k_theta < 0.0:
            raise ScenarioError(f"{label}.k_theta must be >= 0, got {k_theta}")
        theta0 = _to_float(_require_key(obj, "theta0", label), f"{label}.theta0")
        if theta0 < -1e-9 or theta0 > math.pi + 1e-9:
            raise ScenarioError(
                f"{label}.theta0 must be in radians within [0, pi], got {theta0}; "
                "convert degrees with math.radians()"
            )
        theta0 = max(0.0, min(math.pi, theta0))
        angles.append({"i": i, "j": j, "k": k, "k_theta": k_theta, "theta0": theta0})
    return angles


def _normalize_dihedrals(raw: Any, n_atoms: int) -> list[dict[str, Any]]:
    items = [] if raw is None else _require_list(raw, "system.dihedrals")
    dihedrals: list[dict[str, Any]] = []
    seen: set[tuple[int, int, int, int]] = set()
    for idx, item in enumerate(items):
        label = f"system.dihedrals[{idx}]"
        obj = _require_mapping(item, label)
        i = _to_index(_require_key(obj, "i", label), n_atoms, f"{label}.i")
        j = _to_index(_require_key(obj, "j", label), n_atoms, f"{label}.j")
        k = _to_index(_require_key(obj, "k", label), n_atoms, f"{label}.k")
        l = _to_index(_require_key(obj, "l", label), n_atoms, f"{label}.l")
        if len({i, j, k, l}) != 4:
            raise ScenarioError(f"{label}: dihedral atom indices must be distinct")
        forward = (i, j, k, l)
        reverse = (l, k, j, i)
        key = forward if forward <= reverse else reverse
        if key in seen:
            raise ScenarioError(
                f"{label}: duplicate dihedral on atoms ({i}, {j}, {k}, {l})"
            )
        seen.add(key)
        k_phi = _to_float(_require_key(obj, "k_phi", label), f"{label}.k_phi")
        if k_phi < 0.0:
            raise ScenarioError(f"{label}.k_phi must be >= 0, got {k_phi}")
        n = _to_int(_require_key(obj, "n", label), f"{label}.n")
        if n < 1:
            raise ScenarioError(f"{label}.n must be an integer >= 1, got {n}")
        delta = _to_float(_require_key(obj, "delta", label), f"{label}.delta")
        dihedrals.append({"i": i, "j": j, "k": k, "l": l, "k_phi": k_phi, "n": n, "delta": delta})
    return dihedrals


def _normalize_impropers(raw: Any, n_atoms: int) -> list[dict[str, Any]]:
    items = [] if raw is None else _require_list(raw, "system.impropers")
    impropers: list[dict[str, Any]] = []
    seen: set[tuple[int, int, int, int]] = set()
    for idx, item in enumerate(items):
        label = f"system.impropers[{idx}]"
        obj = _require_mapping(item, label)
        i = _to_index(_require_key(obj, "i", label), n_atoms, f"{label}.i")
        j = _to_index(_require_key(obj, "j", label), n_atoms, f"{label}.j")
        k = _to_index(_require_key(obj, "k", label), n_atoms, f"{label}.k")
        l = _to_index(_require_key(obj, "l", label), n_atoms, f"{label}.l")
        if len({i, j, k, l}) != 4:
            raise ScenarioError(f"{label}: improper atom indices must be distinct")
        key = (i, j, k, l)
        if key in seen:
            raise ScenarioError(
                f"{label}: duplicate improper on atoms ({i}, {j}, {k}, {l})"
            )
        seen.add(key)
        k_improper = _to_float(
            _require_key(obj, "k_improper", label), f"{label}.k_improper"
        )
        if k_improper < 0.0:
            raise ScenarioError(f"{label}.k_improper must be >= 0, got {k_improper}")
        chi0 = _to_float(_require_key(obj, "chi0", label), f"{label}.chi0")
        if chi0 < -math.pi - 1e-9 or chi0 > math.pi + 1e-9:
            raise ScenarioError(
                f"{label}.chi0 must be in radians within [-pi, pi], got {chi0}; "
                "convert degrees with math.radians()"
            )
        chi0 = max(-math.pi, min(math.pi, chi0))
        impropers.append(
            {"i": i, "j": j, "k": k, "l": l, "k_improper": k_improper, "chi0": chi0}
        )
    return impropers


def _normalize_nonbonded(raw: Any, box: float | None) -> dict[str, Any]:
    if raw is None:
        raw = {}
    nb_raw = _require_mapping(raw, "nonbonded")
    lj = _to_bool(nb_raw.get("lj", DEFAULT_NONBONDED["lj"]), "nonbonded.lj")
    coulomb = _to_bool(
        nb_raw.get("coulomb", DEFAULT_NONBONDED["coulomb"]), "nonbonded.coulomb"
    )
    cutoff_raw = nb_raw.get("cutoff", None)
    cutoff: float | None = (
        None if cutoff_raw is None else _to_float(cutoff_raw, "nonbonded.cutoff")
    )
    if cutoff is not None and cutoff <= 0.0:
        raise ScenarioError(f"nonbonded.cutoff must be > 0, got {cutoff}")
    max_r = None if box is None else box / 2.0 - BOX_MARGIN
    if cutoff is not None and max_r is not None and cutoff > max_r:
        raise ScenarioError(
            f"nonbonded.cutoff={cutoff:.4f} exceeds safe minimum-image range "
            f"box/2-{BOX_MARGIN}={max_r:.4f}"
        )
    rlist_raw = nb_raw.get("rlist", None)
    rlist: float | None = (
        None if rlist_raw is None else _to_float(rlist_raw, "nonbonded.rlist")
    )
    if rlist is not None and rlist <= 0.0:
        raise ScenarioError(f"nonbonded.rlist must be > 0, got {rlist}")
    if rlist is not None and cutoff is not None and rlist <= cutoff:
        raise ScenarioError(
            f"nonbonded.rlist ({rlist:.4f}) must be > nonbonded.cutoff ({cutoff:.4f})"
        )
    if rlist is not None and max_r is not None and rlist > max_r:
        raise ScenarioError(
            f"nonbonded.rlist={rlist:.4f} exceeds safe minimum-image range "
            f"box/2-{BOX_MARGIN}={max_r:.4f}"
        )
    neighbor_rebuild = _to_int(
        nb_raw.get("neighbor_rebuild", DEFAULT_NONBONDED["neighbor_rebuild"]),
        "nonbonded.neighbor_rebuild",
    )
    if neighbor_rebuild < 1:
        raise ScenarioError(
            f"nonbonded.neighbor_rebuild must be an integer >= 1, got {neighbor_rebuild}"
        )
    use_neighbor_list = _to_bool(
        nb_raw.get("use_neighbor_list", DEFAULT_NONBONDED["use_neighbor_list"]),
        "nonbonded.use_neighbor_list",
    )
    if use_neighbor_list:
        if cutoff is None:
            raise ScenarioError(
                "nonbonded.use_neighbor_list=true requires a positive nonbonded.cutoff"
            )
        try:
            resolve_verlet_rlist(cutoff, rlist, box)
        except ValueError as exc:
            raise ScenarioError(f"nonbonded: {exc}") from None
    return {
        "lj": lj,
        "coulomb": coulomb,
        "cutoff": cutoff,
        "rlist": rlist,
        "neighbor_rebuild": neighbor_rebuild,
        "use_neighbor_list": use_neighbor_list,
    }


def _normalize_run(raw: Any, box: float | None) -> dict[str, Any]:
    if raw is None:
        raw = {}
    run_raw = _require_mapping(raw, "run")

    dt = _to_float(run_raw.get("dt", DEFAULT_RUN["dt"]), "run.dt")
    if dt <= 0.0:
        raise ScenarioError(f"run.dt must be > 0, got {dt}")
    steps = _to_int(run_raw.get("steps", DEFAULT_RUN["steps"]), "run.steps")
    if steps < 1:
        raise ScenarioError(f"run.steps must be an integer >= 1, got {steps}")
    seed = _to_int(run_raw.get("seed", DEFAULT_RUN["seed"]), "run.seed")
    if seed < 0:
        raise ScenarioError(f"run.seed must be a non-negative integer, got {seed}")

    thermostat: dict[str, float] | None = None
    thermostat_raw = run_raw.get("thermostat", None)
    if thermostat_raw is not None:
        th = _require_mapping(thermostat_raw, "run.thermostat")
        target = _to_float(
            _require_key(th, "target_temperature", "run.thermostat"),
            "run.thermostat.target_temperature",
        )
        if target <= 0.0:
            raise ScenarioError(f"run.thermostat.target_temperature must be > 0, got {target}")
        tau = _to_float(_require_key(th, "tau", "run.thermostat"), "run.thermostat.tau")
        if tau <= 0.0:
            raise ScenarioError(f"run.thermostat.tau must be > 0, got {tau}")
        if dt / tau >= 1.0:
            raise ScenarioError(
                f"run.dt/run.thermostat.tau must be < 1 for Berendsen thermostat "
                f"safety (dt={dt}, tau={tau}); reduce dt or increase tau"
            )
        thermostat = {"target_temperature": target, "tau": tau}

    barostat: dict[str, float] | None = None
    barostat_raw = run_raw.get("barostat", None)
    if barostat_raw is not None:
        ba = _require_mapping(barostat_raw, "run.barostat")
        target_p = _to_float(
            _require_key(ba, "target_pressure", "run.barostat"),
            "run.barostat.target_pressure",
        )
        tau_p = _to_float(_require_key(ba, "tau", "run.barostat"), "run.barostat.tau")
        if tau_p <= 0.0:
            raise ScenarioError(f"run.barostat.tau must be > 0, got {tau_p}")
        beta = _to_float(_require_key(ba, "beta", "run.barostat"), "run.barostat.beta")
        if beta <= 0.0:
            raise ScenarioError(f"run.barostat.beta must be > 0, got {beta}")
        if box is None:
            raise ScenarioError(
                "run.barostat requires a periodic box (system.box must be set for NPT)"
            )
        barostat = {"target_pressure": target_p, "tau": tau_p, "beta": beta}

    ensemble_raw = run_raw.get("ensemble", None)
    if ensemble_raw is None:
        if barostat is not None:
            ensemble = "NPT"
        elif thermostat is not None:
            ensemble = "NVT"
        else:
            ensemble = "NVE"
    else:
        if not isinstance(ensemble_raw, str):
            raise ScenarioError(f"run.ensemble must be a string, got {ensemble_raw!r}")
        ensemble = ensemble_raw.strip().upper()
        if ensemble not in ALLOWED_ENSEMBLES:
            raise ScenarioError(
                f"run.ensemble must be one of {'/'.join(ALLOWED_ENSEMBLES)}, "
                f"got {ensemble_raw!r}"
            )

    if ensemble == "NVE":
        if thermostat is not None or barostat is not None:
            raise ScenarioError(
                "run.ensemble='NVE' must not configure run.thermostat or run.barostat"
            )
    elif ensemble == "NVT":
        if thermostat is None:
            raise ScenarioError("run.ensemble='NVT' requires run.thermostat")
        if barostat is not None:
            raise ScenarioError("run.ensemble='NVT' must not configure run.barostat")
    elif ensemble == "NPT":
        if thermostat is None:
            raise ScenarioError("run.ensemble='NPT' requires run.thermostat")
        if barostat is None:
            raise ScenarioError("run.ensemble='NPT' requires run.barostat")

    init_t_raw = run_raw.get("initial_temperature", None)
    if init_t_raw is None:
        initial_temperature: float | None = None
    else:
        initial_temperature = _to_float(init_t_raw, "run.initial_temperature")
        if initial_temperature <= 0.0:
            raise ScenarioError(
                f"run.initial_temperature must be > 0, got {initial_temperature}"
            )

    sample_stride = _to_int(
        run_raw.get("sample_stride", DEFAULT_RUN["sample_stride"]), "run.sample_stride"
    )
    if sample_stride < 1:
        raise ScenarioError(f"run.sample_stride must be an integer >= 1, got {sample_stride}")
    frame_stride = _to_int(
        run_raw.get("frame_stride", DEFAULT_RUN["frame_stride"]), "run.frame_stride"
    )
    if frame_stride < 1:
        raise ScenarioError(f"run.frame_stride must be an integer >= 1, got {frame_stride}")

    normalized_run: dict[str, Any] = {
        "dt": dt,
        "steps": steps,
        "seed": seed,
        "ensemble": ensemble,
        "initial_temperature": initial_temperature,
        "sample_stride": sample_stride,
        "frame_stride": frame_stride,
        "thermostat": thermostat,
        "barostat": barostat,
    }
    if "demo_fps" in run_raw:
        demo_fps = _to_int(run_raw["demo_fps"], "run.demo_fps")
        if demo_fps < 1 or demo_fps > 60:
            raise ScenarioError(
                f"run.demo_fps must be an integer between 1 and 60, got {demo_fps}"
            )
        normalized_run["demo_fps"] = demo_fps
    return normalized_run


def _normalize_parameters(raw: Mapping[str, Any], config: dict[str, Any]) -> list[dict[str, Any]]:
    items_raw = raw.get("parameters", [])
    items = [] if items_raw is None else _require_list(items_raw, "parameters")
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for idx, item in enumerate(items):
        label = f"parameters[{idx}]"
        obj = _require_mapping(item, label)
        key = _to_str(_require_key(obj, "key", label), f"{label}.key")
        if key in seen_keys:
            raise ScenarioError(f"{label}.key: duplicate parameter key {key!r}")
        seen_keys.add(key)
        path = _to_str(_require_key(obj, "path", label), f"{label}.path")
        label_str = _to_str(_require_key(obj, "label", label), f"{label}.label")
        unit = _to_str(_require_key(obj, "unit", label), f"{label}.unit", allow_empty=True)
        if "value" not in obj:
            raise ScenarioError(f"{label}.value is required")
        target = _resolve_path(config, path)
        value = _coerce_value_like(target, obj["value"], f"{label}.value")
        if not _values_equal(value, target):
            raise ScenarioError(
                f"{label}.value ({value!r}) does not match current value at path "
                f"{path!r} ({target!r})"
            )
        cleaned = dict(obj)
        cleaned["key"] = key
        cleaned["path"] = path
        cleaned["label"] = label_str
        cleaned["unit"] = unit
        cleaned["value"] = value

        numeric = isinstance(value, numbers.Real) and not isinstance(value, bool)
        if "min" in obj and obj["min"] is not None:
            if not numeric:
                raise ScenarioError(f"{label}.min is only valid for numeric parameters")
            cleaned["min"] = _to_float(obj["min"], f"{label}.min")
        if "max" in obj and obj["max"] is not None:
            if not numeric:
                raise ScenarioError(f"{label}.max is only valid for numeric parameters")
            cleaned["max"] = _to_float(obj["max"], f"{label}.max")
        if numeric:
            lo = cleaned.get("min")
            hi = cleaned.get("max")
            if lo is not None and hi is not None and lo > hi:
                raise ScenarioError(f"{label}: min ({lo}) must be <= max ({hi})")
            if lo is not None and value < lo:
                raise ScenarioError(f"{label}.value ({value}) is below min ({lo})")
            if hi is not None and value > hi:
                raise ScenarioError(f"{label}.value ({value}) is above max ({hi})")
        if "step" in obj and obj["step"] is not None:
            if not numeric:
                raise ScenarioError(f"{label}.step is only valid for numeric parameters")
            step = _to_float(obj["step"], f"{label}.step")
            if step <= 0.0:
                raise ScenarioError(f"{label}.step must be > 0, got {step}")
            cleaned["step"] = step
        if "description" in obj and obj["description"] is not None:
            if not isinstance(obj["description"], str):
                raise ScenarioError(f"{label}.description must be a string")
            cleaned["description"] = obj["description"]
        out.append(cleaned)
    return out


def _normalize_observables(raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    items_raw = raw.get("observables", [])
    items = [] if items_raw is None else _require_list(items_raw, "observables")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        label = f"observables[{idx}]"
        obj = _require_mapping(item, label)
        key = _to_str(_require_key(obj, "key", label), f"{label}.key")
        label_str = obj.get("label", key)
        if not isinstance(label_str, str) or not label_str.strip():
            raise ScenarioError(f"{label}.label must be a non-empty string")
        unit = obj.get("unit", "")
        if not isinstance(unit, str):
            raise ScenarioError(f"{label}.unit must be a string")
        group = obj.get("group", "energy")
        if not isinstance(group, str) or group not in ALLOWED_OBSERVABLE_GROUPS:
            raise ScenarioError(
                f"{label}.group must be one of "
                f"{'/'.join(ALLOWED_OBSERVABLE_GROUPS)}, got {group!r}"
            )
        color = obj.get("color", "#334155")
        if not isinstance(color, str):
            raise ScenarioError(f"{label}.color must be a string")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ScenarioError(f"{label}.color must be a #RRGGBB hex color, got {color!r}")
        if "description" in obj and obj["description"] is not None:
            if not isinstance(obj["description"], str):
                raise ScenarioError(f"{label}.description must be a string")
        cleaned = dict(obj)
        cleaned.update(
            {"key": key, "label": label_str, "unit": unit, "group": group, "color": color}
        )
        out.append(cleaned)
    return out


def _normalize_checks(
    raw: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    items_raw = raw.get("checks", [])
    items = [] if items_raw is None else _require_list(items_raw, "checks")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        label = f"checks[{idx}]"
        obj = _require_mapping(item, label)
        title = _to_str(_require_key(obj, "label", label), f"{label}.label")
        kind = _to_str(_require_key(obj, "kind", label), f"{label}.kind")
        if kind not in ALLOWED_CHECK_KINDS:
            raise ScenarioError(
                f"{label}.kind must be one of {'/'.join(ALLOWED_CHECK_KINDS)}, got {kind!r}"
            )
        cleaned = dict(obj)
        cleaned["label"] = title
        cleaned["kind"] = kind
        if "description" in obj and obj["description"] is not None:
            if not isinstance(obj["description"], str):
                raise ScenarioError(f"{label}.description must be a string")
        if kind == "energy_drift_percent":
            if "max" not in obj or obj["max"] is None:
                raise ScenarioError(f"{label}.max is required for energy_drift_percent checks")
            max_v = _to_float(obj["max"], f"{label}.max")
            if max_v < 0.0:
                raise ScenarioError(f"{label}.max must be >= 0, got {max_v}")
            cleaned["max"] = max_v
        else:  # observable_mean
            key = _to_str(_require_key(obj, "key", label), f"{label}.key")
            cleaned["key"] = key
            lo = obj.get("min", None)
            hi = obj.get("max", None)
            has_bounds = lo is not None or hi is not None
            has_ref_path = "reference_path" in obj and obj["reference_path"] is not None
            has_tolerance = "tolerance" in obj and obj["tolerance"] is not None
            if has_ref_path or has_tolerance:
                if has_bounds:
                    raise ScenarioError(
                        f"{label}: use either min/max bounds or "
                        "reference_path+tolerance, not both"
                    )
                if not has_ref_path or not has_tolerance:
                    raise ScenarioError(
                        f"{label}: reference_path and tolerance must be provided together"
                    )
                ref_path = _to_str(obj["reference_path"], f"{label}.reference_path")
                tolerance = _to_float(obj["tolerance"], f"{label}.tolerance")
                if tolerance < 0.0:
                    raise ScenarioError(
                        f"{label}.tolerance must be >= 0, got {tolerance}"
                    )
                try:
                    ref_value = _resolve_path(config, ref_path)
                except ScenarioError as exc:
                    raise ScenarioError(
                        f"{label}.reference_path is invalid: {exc}"
                    ) from None
                if (
                    isinstance(ref_value, bool)
                    or not isinstance(ref_value, numbers.Real)
                    or not math.isfinite(float(ref_value))
                ):
                    raise ScenarioError(
                        f"{label}.reference_path {ref_path!r} must resolve to a "
                        f"finite number, got {ref_value!r}"
                    )
                if float(ref_value) == 0.0:
                    raise ScenarioError(
                        f"{label}.reference_path {ref_path!r} resolves to 0; "
                        "relative tolerance is undefined at zero; use min/max bounds"
                    )
                cleaned["reference_path"] = ref_path
                cleaned["tolerance"] = tolerance
            else:
                if not has_bounds:
                    raise ScenarioError(
                        f"{label}: observable_mean checks require either "
                        "'min' and/or 'max', or 'reference_path' with 'tolerance'"
                    )
                if lo is not None:
                    cleaned["min"] = _to_float(lo, f"{label}.min")
                if hi is not None:
                    cleaned["max"] = _to_float(hi, f"{label}.max")
                if lo is not None and hi is not None and cleaned["min"] > cleaned["max"]:
                    raise ScenarioError(
                        f"{label}: min ({cleaned['min']}) must be <= max ({cleaned['max']})"
                    )
            if "tail_fraction" in obj and obj["tail_fraction"] is not None:
                tail_fraction = _to_float(
                    obj["tail_fraction"], f"{label}.tail_fraction"
                )
                if not (0.0 < tail_fraction <= 1.0):
                    raise ScenarioError(
                        f"{label}.tail_fraction must satisfy 0 < value <= 1, "
                        f"got {tail_fraction}"
                    )
                cleaned["tail_fraction"] = tail_fraction
        out.append(cleaned)
    return out


def _build_config(raw: Mapping[str, Any]) -> dict[str, Any]:
    system = _normalize_system(raw.get("system"))
    box = system["box"]
    nonbonded = _normalize_nonbonded(raw.get("nonbonded", {}), box)
    run = _normalize_run(raw.get("run", {}), box)
    return {"system": system, "nonbonded": nonbonded, "run": run}


# ---------------------------------------------------------------------------
# Scenario
# ---------------------------------------------------------------------------


class Scenario:
    """Validated, normalized teaching scenario parsed from scenario.json."""

    def __init__(self, data: Mapping[str, Any], *, source: str | None = None) -> None:
        if not isinstance(data, Mapping):
            raise ScenarioError("scenario definition must be a JSON object")
        self.source = source
        self.raw: dict[str, Any] = copy.deepcopy(dict(data))

        self.id = _to_str(_require_key(self.raw, "id", "scenario"), "id")
        if any(ch.isspace() for ch in self.id) or "/" in self.id or "\\" in self.id:
            raise ScenarioError(f"id must not contain whitespace or path separators: {self.id!r}")
        self.title = _to_str(_require_key(self.raw, "title", "scenario"), "title")
        summary_raw = self.raw.get("summary", "")
        if not isinstance(summary_raw, str):
            raise ScenarioError("summary must be a string")
        self.summary = summary_raw
        category_raw = self.raw.get("category", "")
        if not isinstance(category_raw, str):
            raise ScenarioError("category must be a string")
        self.category = category_raw
        self.concepts = self._str_list(self.raw.get("concepts", []), "concepts")
        self.tags = self._str_list(self.raw.get("tags", []), "tags")
        difficulty = _to_int(self.raw.get("difficulty", 1), "difficulty")
        if difficulty < 1:
            raise ScenarioError(f"difficulty must be an integer >= 1, got {difficulty}")
        self.difficulty = difficulty
        order_raw = self.raw.get("order", 100)
        if isinstance(order_raw, bool) or not isinstance(order_raw, numbers.Real):
            raise ScenarioError(f"order must be a finite number, got {order_raw!r}")
        order_f = float(order_raw)
        if not math.isfinite(order_f):
            raise ScenarioError(f"order must be finite, got {order_raw!r}")
        self.order: int | float = int(order_f) if order_f.is_integer() else order_f

        self.config = _build_config(self.raw)
        self.run: dict[str, Any] = self.config["run"]
        self.parameters = _normalize_parameters(self.raw, self.config)
        self.observables = _normalize_observables(self.raw)
        self.checks = _normalize_checks(self.raw, self.config)

        if (
            self.run["thermostat"] is not None
            and self.run["initial_temperature"] is None
        ):
            velocities = [
                float(component)
                for atom in self.config["system"]["atoms"]
                for component in atom["velocity"]
            ]
            if not any(component != 0.0 for component in velocities):
                raise ScenarioError(
                    "run.thermostat requires non-zero initial velocities when "
                    "run.initial_temperature is null"
                )

    @staticmethod
    def _str_list(value: Any, label: str) -> list[str]:
        items = _require_list(value, label)
        out: list[str] = []
        for idx, item in enumerate(items):
            if not isinstance(item, str):
                raise ScenarioError(f"{label}[{idx}] must be a string, got {item!r}")
            out.append(item)
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, source: str | None = None) -> "Scenario":
        """Parse and validate a scenario from an in-memory mapping."""
        return cls(data, source=source)

    @classmethod
    def from_file(cls, path: str | Path) -> "Scenario":
        """Load and validate a scenario JSON file (UTF-8)."""
        file_path = Path(path)
        try:
            text = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ScenarioError(f"cannot read scenario file {file_path}: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ScenarioError(f"invalid JSON in {file_path}: {exc}") from exc
        if not isinstance(data, Mapping):
            raise ScenarioError(f"{file_path}: scenario JSON root must be an object")
        return cls(data, source=str(file_path))

    # -- configuration helpers ------------------------------------------------

    def parameter_definition(self, key_or_path: str) -> dict[str, Any]:
        """Return the parameter definition matching a parameter key or path."""
        for param in self.parameters:
            if param["key"] == key_or_path or param["path"] == key_or_path:
                return param
        raise ScenarioError(
            f"unknown parameter override {key_or_path!r}; available keys: "
            f"{sorted(p['key'] for p in self.parameters)}"
        )

    def parameter_values(self, config: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Resolve all declared parameters against ``config`` (defaults to current)."""
        cfg = self.config if config is None else config
        return {
            param["key"]: copy.deepcopy(_resolve_path(cfg, param["path"]))
            for param in self.parameters
        }

    def resolve_config(
        self,
        *,
        overrides: Mapping[str, Any] | None = None,
        steps: int | None = None,
        dt: float | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        """Return a deep-copied config with validated parameter/runtime overrides."""
        config = copy.deepcopy(self.config)
        if overrides is not None:
            if not isinstance(overrides, Mapping):
                raise ScenarioError("overrides must be a mapping of parameter key to value")
            for name, raw_value in overrides.items():
                if not isinstance(name, str):
                    raise ScenarioError(f"override keys must be strings, got {name!r}")
                param = self.parameter_definition(name)
                base_target = _resolve_path(self.config, param["path"])
                converted = _coerce_value_like(base_target, raw_value, f"override {name!r}")
                if isinstance(converted, numbers.Real) and not isinstance(converted, bool):
                    lo = param.get("min")
                    hi = param.get("max")
                    if lo is not None and converted < lo:
                        raise ScenarioError(
                            f"override {name!r}={converted!r} is below minimum {lo!r}"
                        )
                    if hi is not None and converted > hi:
                        raise ScenarioError(
                            f"override {name!r}={converted!r} is above maximum {hi!r}"
                        )
                _set_path(config, param["path"], converted)

        run_cfg = config["run"]
        if steps is not None:
            steps_i = _to_int(steps, "steps override")
            if steps_i < 1:
                raise ScenarioError(f"steps override must be >= 1, got {steps_i}")
            run_cfg["steps"] = steps_i
        if dt is not None:
            dt_f = _to_float(dt, "dt override")
            if dt_f <= 0.0:
                raise ScenarioError(f"dt override must be > 0, got {dt_f}")
            run_cfg["dt"] = dt_f
        if seed is not None:
            seed_i = _to_int(seed, "seed override")
            if seed_i < 0:
                raise ScenarioError(f"seed override must be >= 0, got {seed_i}")
            run_cfg["seed"] = seed_i

        # Re-validate the resolved configuration so overrides cannot violate
        # topology indices, box/cutoff safety or run parameters.
        system_norm = _normalize_system(config["system"])
        box = system_norm["box"]
        nonbonded_norm = _normalize_nonbonded(config["nonbonded"], box)
        run_norm = _normalize_run(config["run"], box)
        return {"system": system_norm, "nonbonded": nonbonded_norm, "run": run_norm}

    # -- serialization --------------------------------------------------------

    def to_public_dict(self) -> dict[str, Any]:
        """JSON-serializable metadata for UI/API consumption (includes run defaults)."""
        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "category": self.category,
            "concepts": list(self.concepts),
            "tags": list(self.tags),
            "difficulty": self.difficulty,
            "order": self.order,
            "parameters": copy.deepcopy(self.parameters),
            "observables": copy.deepcopy(self.observables),
            "checks": copy.deepcopy(self.checks),
            "run": copy.deepcopy(self.run),
            "nonbonded": copy.deepcopy(self.config["nonbonded"]),
        }

    def to_dict(self) -> dict[str, Any]:
        """Full normalized scenario dictionary (metadata + simulation config)."""
        public = self.to_public_dict()
        return {
            **public,
            "system": copy.deepcopy(self.config["system"]),
            "nonbonded": copy.deepcopy(self.config["nonbonded"]),
        }


# ---------------------------------------------------------------------------
# ScenarioRunner
# ---------------------------------------------------------------------------


class ScenarioRunner:
    """Deterministic sequential runner around a :class:`Simulation`."""

    def __init__(
        self,
        scenario: Scenario | Mapping[str, Any],
        *,
        overrides: Mapping[str, Any] | None = None,
        steps: int | None = None,
        dt: float | None = None,
        seed: int | None = None,
        sample_stride: int | None = None,
        frame_stride: int | None = None,
    ) -> None:
        if isinstance(scenario, Mapping):
            scenario = Scenario.from_dict(scenario)
        if not isinstance(scenario, Scenario):
            raise TypeError("ScenarioRunner expects a Scenario or mapping")
        self.scenario = scenario
        self.simulation = Simulation(
            scenario,
            overrides=overrides,
            steps=steps,
            dt=dt,
            seed=seed,
            sample_stride=sample_stride,
            frame_stride=frame_stride,
        )
        self.total_steps = self.simulation.total_steps
        self.sample_stride = int(self.simulation.sample_stride)
        self.frame_stride = int(self.simulation.frame_stride)
        self.step = int(self.simulation.system.step)
        self.finished = self.step >= self.total_steps
        self.samples: list[dict[str, Any]] = [self.simulation.sample()]
        self.frames: list[str] = [self.simulation.frame_pdb()]
        self.overrides: dict[str, Any] = copy.deepcopy(self.simulation.overrides_applied)

    @property
    def total_frames(self) -> int:
        """Number of frames for the configured schedule.

        For ``total_steps`` S and ``frame_stride`` F this is 1 when S == 0,
        otherwise ``1 + ceil(S / F)``: the initial frame at step 0 plus every
        stride multiple and the always-appended final frame (which adds one
        frame only when S is not divisible by F).
        """
        if self.total_steps <= 0:
            return 1
        return 1 + int(math.ceil(self.total_steps / self.frame_stride))

    def step_once(self) -> StepOutcome:
        """Advance one simulation step and append any due sample/frame.

        In addition to the regular ``sample_stride`` / ``frame_stride``
        schedule, the final step always appends a final sample and frame so
        summaries and trajectories never end on an earlier state.
        """
        if self.finished:
            return StepOutcome(events=[], sampled=False, framed=False)
        events = self.simulation.step()
        new_step = int(self.simulation.system.step)
        self.step = new_step
        is_final = new_step >= self.total_steps
        sampled = new_step % self.simulation.sample_stride == 0 or is_final
        framed = new_step % self.simulation.frame_stride == 0 or is_final
        if sampled:
            self.samples.append(self.simulation.sample())
        if framed:
            self.frames.append(self.simulation.frame_pdb())
        if is_final:
            self.finished = True
        return StepOutcome(events=list(events), sampled=sampled, framed=framed)

    def run(
        self,
        on_event: Any = None,
        on_sample: Any = None,
        on_frame: Any = None,
        cancel: Any = None,
    ) -> dict[str, Any]:
        """Run until complete or cancelled, invoking optional callbacks."""
        while not self.finished:
            if cancel is not None and cancel():
                break
            outcome = self.step_once()
            if on_event is not None:
                for event in outcome.events:
                    on_event(event)
            if outcome.sampled and on_sample is not None:
                on_sample(self.samples[-1])
            if outcome.framed and on_frame is not None:
                on_frame(self.frames[-1])
        return self.summary()

    def _energy_metrics(self) -> tuple[float, float, float, float]:
        """Return ``(E_initial, E_final, energy_scale, energy_drift_percent)``.

        The scale denominator is
        ``max(|E_initial|, E_kinetic_initial, sum(|term energies initial|), 1.0)``
        so that systems whose net total energy is small (e.g. a cold LJ fluid
        where potential and kinetic energies nearly cancel) still report a
        physically meaningful drift percentage.
        """
        first = self.samples[0]
        last = self.samples[-1]
        e_initial = float(first["energy"]["total"])
        e_final = float(last["energy"]["total"])
        e_kinetic = float(first["energy"].get("kinetic", 0.0))
        terms = first["energy"].get("terms", {})
        try:
            term_abs_sum = (
                float(sum(abs(float(value)) for value in terms.values()))
                if isinstance(terms, Mapping)
                else float("nan")
            )
        except (TypeError, ValueError):
            term_abs_sum = float("nan")
        components = [abs(e_initial), e_kinetic, term_abs_sum, 1.0]
        if any(not math.isfinite(value) for value in components) or not math.isfinite(
            e_final
        ):
            return e_initial, e_final, float("nan"), float("nan")
        energy_scale = float(max(components))
        drift = abs(e_final - e_initial) / energy_scale * 100.0
        return e_initial, e_final, energy_scale, float(drift)

    def _evaluate_checks(self) -> list[dict[str, Any]]:
        def merge_description(custom: Any, reason: str) -> str:
            if isinstance(custom, str) and custom:
                return f"{custom}; {reason}"
            return reason

        _, _, energy_scale, drift = self._energy_metrics()
        results: list[dict[str, Any]] = []
        for check in self.scenario.checks:
            label = str(check["label"])
            kind = check["kind"]
            custom_description = check.get("description")
            item: dict[str, Any] = {"label": label}
            value: float | None = None
            passed = True
            description: str | None = None
            if kind == "energy_drift_percent":
                limit = float(check["max"])
                if not math.isfinite(drift) or not math.isfinite(energy_scale):
                    passed = False
                    value = None
                    description = merge_description(
                        custom_description,
                        "non-finite energy drift (energy/kinetic/terms contain NaN or Inf)",
                    )
                else:
                    value = drift
                    passed = value <= limit
                    default_description = (
                        f"|E_final - E_initial| / energy_scale = {value:.4f}% "
                        f"(max {limit}%; scale={energy_scale:.6g})"
                    )
                    if isinstance(custom_description, str) and custom_description:
                        description = (
                            custom_description
                            if passed
                            else merge_description(custom_description, default_description)
                        )
                    else:
                        description = default_description
            elif kind == "observable_mean":
                key = str(check["key"])
                tail_fraction = float(check.get("tail_fraction", 1.0))
                n_samples = len(self.samples)
                values_all: list[float] = []
                missing_count = 0
                null_count = 0
                nonfinite_count = 0
                invalid_count = 0
                for sample in self.samples:
                    try:
                        raw = observable_value(sample, key)
                    except KeyError:
                        missing_count += 1
                        continue
                    if raw is None:
                        null_count += 1
                        continue
                    if isinstance(raw, bool) or not isinstance(raw, numbers.Real):
                        invalid_count += 1
                        continue
                    fval = float(raw)
                    if not math.isfinite(fval):
                        nonfinite_count += 1
                        continue
                    values_all.append(fval)

                failure: str | None = None
                if nonfinite_count:
                    failure = (
                        f"observable {key!r} contains non-finite values (NaN/Inf) "
                        f"in {nonfinite_count} of {n_samples} samples"
                    )
                elif null_count == n_samples:
                    failure = (
                        f"observable {key!r} is null for this scenario "
                        f"(all {n_samples} samples)"
                    )
                elif null_count:
                    failure = (
                        f"observable {key!r} is null in {null_count} of "
                        f"{n_samples} samples for this scenario"
                    )
                elif missing_count == n_samples:
                    failure = f"observable {key!r} not found in samples"
                elif missing_count:
                    failure = (
                        f"observable {key!r} missing in {missing_count} of "
                        f"{n_samples} samples"
                    )
                elif invalid_count:
                    failure = (
                        f"observable {key!r} is non-numeric in {invalid_count} of "
                        f"{n_samples} samples"
                    )
                elif not values_all:
                    failure = f"observable {key!r} has no numeric samples"

                if failure is not None:
                    passed = False
                    value = None
                    description = merge_description(custom_description, failure)
                else:
                    count = max(1, int(math.ceil(len(values_all) * tail_fraction)))
                    values = values_all[-count:]
                    mean = float(sum(values) / len(values))
                    if not math.isfinite(mean):
                        passed = False
                        value = None
                        description = merge_description(
                            custom_description,
                            f"mean of observable {key!r} is non-finite",
                        )
                    else:
                        value = mean
                        ref_path = check.get("reference_path")
                        if ref_path is not None:
                            try:
                                target_raw = _resolve_path(
                                    self.simulation.config, str(ref_path)
                                )
                                if (
                                    isinstance(target_raw, bool)
                                    or not isinstance(target_raw, numbers.Real)
                                    or not math.isfinite(float(target_raw))
                                ):
                                    raise ValueError(
                                        f"reference value is not a finite number: {target_raw!r}"
                                    )
                                target = float(target_raw)
                            except Exception as exc:  # noqa: BLE001
                                passed = False
                                value = None
                                description = merge_description(
                                    custom_description,
                                    f"reference_path {ref_path!r} could not be "
                                    f"resolved: {exc}",
                                )
                            else:
                                if target == 0.0:
                                    passed = False
                                    value = None
                                    description = merge_description(
                                        custom_description,
                                        f"reference_path {ref_path!r} resolves to 0; "
                                        "relative tolerance is undefined",
                                    )
                                else:
                                    tolerance = float(check["tolerance"])
                                    passed = (
                                        abs(mean - target) <= tolerance * abs(target)
                                    )
                                    default_description = (
                                        f"mean({key}) over last {len(values)}/"
                                        f"{n_samples} samples = {mean:.6g}; "
                                        f"reference {ref_path}={target:.6g}, "
                                        f"relative tolerance {tolerance * 100:g}%"
                                    )
                                    if isinstance(
                                        custom_description, str
                                    ) and custom_description:
                                        description = (
                                            custom_description
                                            if passed
                                            else merge_description(
                                                custom_description, default_description
                                            )
                                        )
                                    else:
                                        description = default_description
                        else:
                            lo = check.get("min")
                            hi = check.get("max")
                            passed = True
                            if lo is not None and mean < float(lo):
                                passed = False
                            if hi is not None and mean > float(hi):
                                passed = False
                            bounds = []
                            if lo is not None:
                                bounds.append(f"min {lo}")
                            if hi is not None:
                                bounds.append(f"max {hi}")
                            default_description = (
                                f"mean({key}) over last {len(values)}/"
                                f"{n_samples} samples = {mean:.6g} "
                                f"({', '.join(bounds)})"
                            )
                            if isinstance(custom_description, str) and custom_description:
                                description = (
                                    custom_description
                                    if passed
                                    else merge_description(
                                        custom_description, default_description
                                    )
                                )
                            else:
                                description = default_description
            else:  # pragma: no cover - rejected by Scenario parsing
                raise ScenarioError(f"unsupported check kind: {kind!r}")
            if not self.finished:
                passed = False
                incomplete = f"run incomplete ({self.step}/{self.total_steps} steps)"
                description = (
                    incomplete if not description else f"{incomplete}: {description}"
                )
            item["passed"] = bool(passed)
            item["value"] = value
            item["description"] = description
            results.append(item)
        return results

    def summary(self) -> dict[str, Any]:
        """Return final energy/temperature/box summary and evaluated checks.

        ``energy_drift_percent`` is the relative drift between the initial and
        final samples normalized by ``energy_scale``.  It is physically
        meaningful as a conservation diagnostic for NVE; for NVT/NPT it is
        still reported for contract compatibility but reflects thermostat /
        barostat energy exchange as well as numeric drift.  ``ensemble`` and
        ``energy_scale`` are included so consumers can label/interpret drift.
        """
        first = self.samples[0]
        last = self.samples[-1]
        e_initial, e_final, energy_scale, drift = self._energy_metrics()
        temperatures = [float(sample["temperature"]) for sample in self.samples]
        try:
            temp_mean = float(sum(temperatures) / len(temperatures))
        except (TypeError, ValueError):
            temp_mean = float("nan")
        temp_final = temperatures[-1]
        box_initial = first["structure"].get("box_length")
        box_final = last["structure"].get("box_length")
        return {
            "energy_initial": e_initial,
            "energy_final": e_final,
            "energy_scale": energy_scale,
            "energy_drift_percent": float(drift),
            "temperature_mean": temp_mean,
            "temperature_final": temp_final,
            "box_initial": None if box_initial is None else float(box_initial),
            "box_final": None if box_final is None else float(box_final),
            "ensemble": self.simulation.ensemble,
            "checks": self._evaluate_checks(),
        }

    def _default_log_lines(self, status: str, started_at: str) -> list[str]:
        summary = self.summary()
        lines = [
            f"[info] scenario={self.scenario.id} steps={self.total_steps} "
            f"dt={self.simulation.dt} seed={self.simulation.seed} "
            f"ensemble={self.simulation.ensemble}",
            f"[info] started_at={started_at}",
            f"[info] status={status} completed_steps={self.step} "
            f"samples={len(self.samples)} frames={len(self.frames)}",
            f"[info] energy_initial={summary['energy_initial']:.6f} "
            f"energy_final={summary['energy_final']:.6f} "
            f"energy_drift_percent={summary['energy_drift_percent']:.6f}",
        ]
        for check in summary["checks"]:
            state = "PASS" if check["passed"] else "FAIL"
            lines.append(
                f"[info] check label={check['label']!r} passed={state} "
                f"value={check['value']!r}"
            )
        return lines

    def write_run_dir(
        self,
        directory: str | Path,
        *,
        status: str = "finished",
        started_at: str | None = None,
        log_lines: list[str] | None = None,
        run_id: str | None = None,
    ) -> Path:
        """Write ``run.json``, ``trajectory.pdb``, ``observables.json`` and ``run.log``."""
        directory_path = Path(directory)
        directory_path.mkdir(parents=True, exist_ok=True)
        now = datetime.now().astimezone()
        if started_at is None:
            started_at_str = now.isoformat(timespec="seconds")
        elif isinstance(started_at, datetime):
            started_at_str = started_at.isoformat(timespec="seconds")
        else:
            started_at_str = str(started_at)
        finished_at_str = now.isoformat(timespec="seconds")
        if run_id is None:
            run_id = directory_path.name or self.scenario.id
        run_id = str(run_id)

        summary = self.summary()
        scenario_public = self.scenario.to_public_dict()
        run_data: dict[str, Any] = {
            "run_id": run_id,
            "scenario_id": self.scenario.id,
            "title": self.scenario.title,
            "category": self.scenario.category,
            "status": str(status),
            "started_at": started_at_str,
            "finished_at": finished_at_str,
            "steps": int(self.total_steps),
            "total_steps": int(self.total_steps),
            "completed_steps": int(self.step),
            "dt": float(self.simulation.dt),
            "seed": int(self.simulation.seed),
            "ensemble": str(self.simulation.ensemble),
            "sample_stride": int(self.sample_stride),
            "frame_stride": int(self.frame_stride),
            "scenario": scenario_public,
            "overrides": copy.deepcopy(self.overrides),
            "summary": summary,
            "checks": copy.deepcopy(summary["checks"]),
            "n_samples": len(self.samples),
            "n_frames": len(self.frames),
            "files": {
                "trajectory": "trajectory.pdb",
                "observables": "observables.json",
                "log": "run.log",
            },
        }
        (directory_path / "run.json").write_text(
            json.dumps(run_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (directory_path / "trajectory.pdb").write_text(
            "".join(self.frames), encoding="utf-8"
        )
        (directory_path / "observables.json").write_text(
            json.dumps(self.samples, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        logs = (
            list(log_lines)
            if log_lines is not None
            else self._default_log_lines(str(status), started_at_str)
        )
        log_text = "\n".join(str(line) for line in logs)
        if log_text and not log_text.endswith("\n"):
            log_text += "\n"
        (directory_path / "run.log").write_text(log_text, encoding="utf-8")
        return directory_path
