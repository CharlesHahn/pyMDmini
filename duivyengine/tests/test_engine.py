"""Comprehensive tests for the DuIvyEngine engine core.

The tests are self-contained: synthetic scenarios and synthetic content
directories are built in memory / under pytest's ``tmp_path`` so that the
engine is verified independently of the built-in lesson content.
"""

from __future__ import annotations

import copy
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pytest

# Allow running from the package project root or the repository root.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from duivyengine.engine import (  # noqa: E402
    BAR_CONV,
    K_B,
    KE_COUL,
    Angle,
    AngleTerm,
    BerendsenBarostat,
    BerendsenThermostat,
    Bond,
    BondTerm,
    CoulombTerm,
    Dihedral,
    DihedralTerm,
    ExternalPotentialTerm,
    ForceEvaluation,
    ForceField,
    Improper,
    ImproperTerm,
    LennardJonesTerm,
    Particle,
    Scenario,
    ScenarioError,
    ScenarioRunner,
    Simulation,
    StepOutcome,
    System,
    TermEvaluation,
    ValidationResult,
    angle_energy,
    bond_energy,
    build_pair_list,
    build_verlet_list,
    builtin_content_dir,
    content_dirs,
    coulomb_pair,
    coulomb_pair_dudr,
    dihedral_energy,
    distance_pbc,
    drift,
    flatten_sample,
    format_observables_csv,
    frame_pdb,
    half_kick,
    improper_energy,
    kinetic_energy,
    list_lessons,
    list_scenarios,
    lj_pair,
    lj_pair_dudr,
    load_lesson,
    load_scenario,
    lorentz_berthelot,
    maxwell_boltzmann_velocities,
    minimum_image,
    observable_value,
    pressure_from_virial,
    snapshot,
    structure_observables,
    temperature,
    vec_angle,
    vec_dihedral,
    vec_length,
    validate_content,
    wrap_positions,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _particle(
    name: str = "A",
    mass: float = 12.0,
    charge: float = 0.0,
    position=(0.0, 0.0, 0.0),
    velocity=(0.0, 0.0, 0.0),
    sigma: float = 0.0,
    epsilon: float = 0.0,
) -> Particle:
    return Particle(
        name=name,
        mass=mass,
        charge=charge,
        position=np.array(position, dtype=float),
        velocity=np.array(velocity, dtype=float),
        sigma=sigma,
        epsilon=epsilon,
    )


def _atom(
    name: str = "C",
    mass: float = 12.0,
    charge: float = 0.0,
    position=(0.0, 0.0, 0.0),
    velocity=(0.0, 0.0, 0.0),
    sigma: float = 0.0,
    epsilon: float = 0.0,
) -> dict:
    return {
        "name": name,
        "mass": mass,
        "charge": charge,
        "position": list(position),
        "velocity": list(velocity),
        "sigma": sigma,
        "epsilon": epsilon,
    }


def _nonbonded(**overrides) -> dict:
    data = {
        "lj": False,
        "coulomb": False,
        "cutoff": None,
        "rlist": None,
        "neighbor_rebuild": 1,
        "use_neighbor_list": False,
    }
    data.update(overrides)
    return data


def _run(**overrides) -> dict:
    data = {
        "dt": 0.001,
        "steps": 10,
        "seed": 42,
        "ensemble": "NVE",
        "initial_temperature": None,
        "sample_stride": 1,
        "frame_stride": 5,
    }
    data.update(overrides)
    return data


def _scenario_data(
    *,
    scenario_id: str = "synth",
    atoms: list[dict] | None = None,
    box: float | None = None,
    bonds: list[dict] | None = None,
    angles: list[dict] | None = None,
    dihedrals: list[dict] | None = None,
    impropers: list[dict] | None = None,
    nonbonded: dict | None = None,
    run: dict | None = None,
    parameters: list[dict] | None = None,
    observables: list[dict] | None = None,
    checks: list[dict] | None = None,
    title: str = "Synthetic Scenario",
    order: int | float = 10,
) -> dict:
    return {
        "id": scenario_id,
        "title": title,
        "summary": "synthetic test scenario",
        "category": "test",
        "concepts": ["test"],
        "tags": ["NVE"],
        "difficulty": 1,
        "order": order,
        "system": {
            "box": box,
            "atoms": atoms if atoms is not None else [_atom("C")],
            "bonds": bonds or [],
            "angles": angles or [],
            "dihedrals": dihedrals or [],
            "impropers": impropers or [],
        },
        "nonbonded": nonbonded or _nonbonded(),
        "run": run or _run(),
        "parameters": parameters or [],
        "observables": observables
        or [
            {
                "key": "energy.total",
                "label": "Total energy",
                "unit": "kJ/mol",
                "group": "energy",
                "color": "#334155",
            }
        ],
        "checks": checks or [],
    }


def _lesson_data(
    lesson_id: str = "synth",
    *,
    order: int = 10,
    title: str | None = None,
    category: str = "test",
    summary: str = "synthetic lesson",
) -> dict:
    return {
        "id": lesson_id,
        "title": title or lesson_id,
        "subtitle": "synthetic subtitle",
        "category": category,
        "order": order,
        "summary": summary,
        "concepts": ["test"],
        "tags": ["NVE"],
        "sections": [
            {"heading": "Heading 1", "html": "<p>Body 1</p>"},
            {"heading": "Heading 2", "html": "<p>Body 2</p>"},
            {"heading": "Heading 3", "html": "<p>Body 3</p>"},
        ],
        "questions": ["Question 1?", "Question 2?"],
    }


def _write_lesson(
    root: Path,
    lesson_id: str,
    scenario_data: dict | None = None,
    lesson_data: dict | None = None,
    *,
    write_scenario: bool = True,
    write_lesson: bool = True,
) -> Path:
    directory = root / "lessons" / lesson_id
    directory.mkdir(parents=True, exist_ok=True)
    if write_scenario:
        payload = scenario_data if scenario_data is not None else _scenario_data(scenario_id=lesson_id)
        (directory / "scenario.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if write_lesson:
        payload = lesson_data if lesson_data is not None else _lesson_data(lesson_id)
        (directory / "lesson.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return directory


def _system_with_positions(template: System, positions: np.ndarray) -> System:
    positions = np.asarray(positions, dtype=float)
    particles = [
        Particle(
            name=p.name,
            mass=p.mass,
            charge=p.charge,
            position=positions[idx],
            velocity=p.velocity,
            sigma=p.sigma,
            epsilon=p.epsilon,
        )
        for idx, p in enumerate(template.particles)
    ]
    return System(
        particles=particles,
        box=template.box,
        bonds=list(template.bonds),
        angles=list(template.angles),
        dihedrals=list(template.dihedrals),
        impropers=list(template.impropers),
        pairs=list(template.pairs),
    )


def _fd_forces(energy_fn, positions: np.ndarray, h: float = 1e-6) -> np.ndarray:
    positions = np.asarray(positions, dtype=float)
    grad = np.zeros_like(positions)
    for idx in np.ndindex(positions.shape):
        xp = positions.copy()
        xm = positions.copy()
        xp[idx] += h
        xm[idx] -= h
        grad[idx] = (energy_fn(xp) - energy_fn(xm)) / (2.0 * h)
    return -grad


def _assert_term_fd(term, template: System, positions: np.ndarray, tol: float = 1e-6):
    positions = np.asarray(positions, dtype=float)

    def energy(x):
        return term.evaluate(_system_with_positions(template, x)).energy

    ev = term.evaluate(_system_with_positions(template, positions))
    fd = _fd_forces(energy, positions)
    rel = np.linalg.norm(ev.forces - fd) / max(np.linalg.norm(fd), 1e-12)
    assert rel < tol, f"{getattr(term, 'name', term)!s} force vs FD relative error {rel:.3e}"
    return ev


def _standard_dihedral(points: np.ndarray) -> float:
    b1 = points[1] - points[0]
    b2 = points[2] - points[1]
    b3 = points[3] - points[2]
    n1 = np.cross(b1, b2)
    n2 = np.cross(b2, b3)
    x = np.dot(n1, n2)
    y = np.dot(np.cross(n1, n2), b2 / np.linalg.norm(b2))
    return float(np.arctan2(y, x))


# ---------------------------------------------------------------------------
# Core data model / units
# ---------------------------------------------------------------------------


def test_constants_and_core_dataclasses():
    assert K_B == pytest.approx(0.008314462618)
    assert KE_COUL == pytest.approx(138.935458)
    assert BAR_CONV == pytest.approx(16.6054)

    p = _particle("Ar", 39.95, 0.1, (0.1, 0.2, 0.3), (0.4, 0.5, 0.6), 0.34, 0.98)
    assert p.mass == pytest.approx(39.95)
    assert p.position.shape == (3,)
    assert p.force.shape == (3,)
    assert np.allclose(p.force, 0.0)
    # force arrays are not shared between instances
    p2 = _particle("Ar2")
    p.force[0] = 5.0
    assert p2.force[0] == 0.0
    p.force[:] = 0.0

    with pytest.raises(ValueError):
        Particle("bad", 1.0, 0.0, [0.0, 0.0], [0.0, 0.0, 0.0])
    with pytest.raises(ValueError):
        Particle("bad", 0.0, 0.0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0])
    with pytest.raises(ValueError):
        Particle("bad", 1.0, 0.0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], sigma=-0.1)
    with pytest.raises(ValueError):
        Particle("bad", 1.0, 0.0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], epsilon=-0.1)

    with pytest.raises(ValueError):
        System([p], box=0.0)
    system = System(
        [p, _particle("B", position=(0.2, 0.0, 0.0))],
        box=2.5,
        pairs=[(0, 1)],
    )
    assert system.natoms == 2 and system.n_atoms == 2

    # snapshot/restore covers position, velocity, force, step, time, virial, pairs, box
    system.step = 7
    system.time = 0.7
    system.virial = 1.5
    snap = system.snapshot()
    assert snap["step"] == 7 and snap["time"] == pytest.approx(0.7)
    assert snap["virial"] == pytest.approx(1.5)
    assert snap["pairs"] == [(0, 1)]
    assert snap["box"] == pytest.approx(2.5)
    p.position[:] = 9.0
    p.velocity[:] = 8.0
    p.force[:] = 7.0
    system.step = 0
    system.time = 0.0
    system.virial = 0.0
    system.pairs = []
    system.box = 1.0
    system.restore(snap)
    assert np.allclose(system.particles[0].position, [0.1, 0.2, 0.3])
    assert np.allclose(system.particles[0].velocity, [0.4, 0.5, 0.6])
    assert np.allclose(system.particles[0].force, 0.0)
    assert system.box == pytest.approx(2.5)
    assert system.step == 7 and system.time == pytest.approx(0.7)
    assert system.pairs == [(0, 1)]
    with pytest.raises(ValueError):
        system.restore({"positions": [1, 2, 3]})


# ---------------------------------------------------------------------------
# Geometry, PBC, dihedral, neighbor lists
# ---------------------------------------------------------------------------


def test_pbc_and_minimum_image():
    ri = np.array([2.45, 0.02, 1.25])
    rj = np.array([0.05, 2.48, 1.20])
    box = 2.5
    dr = distance_pbc(ri, rj, box)
    raw = ri - rj
    expected = raw - box * np.round(raw / box)
    assert np.allclose(dr, expected)
    assert dr[0] == pytest.approx(-0.1)  # wrapped into [-1.25, 1.25]
    assert np.all(np.abs(dr) <= box / 2.0 + 1e-12)
    # from j to i: antisymmetric
    assert np.allclose(dr, -distance_pbc(rj, ri, box))
    # no box
    assert np.allclose(distance_pbc(ri, rj, None), raw)
    # vectorized minimum image
    batch = np.array([raw, -raw])
    assert np.allclose(minimum_image(batch, box), np.array([expected, -expected]))
    assert np.allclose(minimum_image(batch, None), batch)
    with pytest.raises(ValueError):
        distance_pbc(ri, rj, 0.0)

    assert vec_length([3.0, 4.0, 0.0]) == pytest.approx(5.0)
    assert vec_angle([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]) == pytest.approx(math.pi / 2)
    assert np.degrees(vec_angle([1.0, 0.0, 0.0], [-1.0, 0.0, 0.0])) == pytest.approx(180.0)
    # degenerate vectors are handled gracefully
    assert vec_angle([0.0, 0.0, 0.0], [1.0, 0.0, 0.0]) == 0.0
    assert vec_dihedral([1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 1.0]) == 0.0


def test_dihedral_definition_cis_trans_and_scale_invariance():
    # cis: i and l on the same side of the central j-k bond -> phi = 0
    cis_points = np.array(
        [
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 1.0],
        ]
    )
    phi_cis = vec_dihedral(
        cis_points[1] - cis_points[0],
        cis_points[2] - cis_points[1],
        cis_points[3] - cis_points[2],
    )
    assert abs(phi_cis) < 1e-12

    # trans: i and l on opposite sides -> |phi| = pi
    trans_points = cis_points.copy()
    trans_points[3] = [-1.0, 0.0, 1.0]
    phi_trans = vec_dihedral(
        trans_points[1] - trans_points[0],
        trans_points[2] - trans_points[1],
        trans_points[3] - trans_points[2],
    )
    assert abs(abs(phi_trans) - math.pi) < 1e-12

    rng = np.random.default_rng(17)
    for _ in range(5):
        points = rng.uniform(-2.0, 2.0, size=(4, 3))
        expected = _standard_dihedral(points)
        got = vec_dihedral(
            points[1] - points[0], points[2] - points[1], points[3] - points[2]
        )
        assert abs(got - expected) < 1e-12

    # Scale invariance of the dihedral angle: uniformly scaling all chain
    # vectors (and scaling only the central bond length) leaves phi unchanged.
    points = rng.uniform(-1.0, 1.0, size=(4, 3))
    base = _standard_dihedral(points)
    for scale in (1e-3, 1e-2, 0.5, 2.0, 100.0, 1e3):
        scaled = points * scale
        phi = vec_dihedral(
            scaled[1] - scaled[0], scaled[2] - scaled[1], scaled[3] - scaled[2]
        )
        assert abs(phi - base) < 1e-10, (scale, phi, base)

    b1 = rng.uniform(-0.1, 0.1, size=3)
    direction = np.array([1.0, 0.0, 0.0])
    b3 = rng.uniform(-0.1, 0.1, size=3)
    angles = []
    for length in (0.15, 1.0, 2.0, 50.0):
        p = np.array([np.zeros(3), b1, b1 + length * direction, b1 + length * direction + b3])
        angles.append(
            vec_dihedral(p[1] - p[0], p[2] - p[1], p[3] - p[2])
        )
    assert max(angles) - min(angles) < 1e-12


def test_verlet_list_exclusions_pbc_and_validation():
    template = System(
        [
            _particle("C", position=(0.50, 1.00, 1.00)),
            _particle("C", position=(0.60, 1.00, 1.00)),
            _particle("C", position=(0.70, 1.00, 1.00)),
            _particle("C", position=(0.80, 1.00, 1.00)),
            _particle("He", position=(0.55, 1.10, 1.00)),
        ],
        box=2.5,
        bonds=[Bond(0, 1, 1.0, 0.1), Bond(1, 2, 1.0, 0.1), Bond(2, 3, 1.0, 0.1)],
        angles=[Angle(0, 1, 2, 1.0, 1.9), Angle(1, 2, 3, 1.0, 1.9)],
        dihedrals=[Dihedral(0, 1, 2, 3, 1.0, 2, math.pi)],
    )
    pairs = build_verlet_list(template, 0.5, rlist=0.6)
    assert pairs == sorted(pairs)
    assert all(i < j for i, j in pairs)
    assert all(isinstance(i, int) and isinstance(j, int) for i, j in pairs)
    # 1-2, 1-3 and 1-4 pairs are all excluded
    for excluded in ((0, 1), (1, 2), (2, 3), (0, 2), (1, 3), (0, 3)):
        assert excluded not in pairs
    # atom 4 is not part of the chain and is within rlist of all chain atoms
    for atom_idx in range(4):
        assert (atom_idx, 4) in pairs
    assert template.pairs == pairs

    # Exclusion follows the bond graph even when angle/dihedral lists are empty
    graph_only = System(
        [
            _particle("C", position=(0.50, 1.00, 1.00)),
            _particle("C", position=(0.60, 1.00, 1.00)),
            _particle("C", position=(0.70, 1.00, 1.00)),
            _particle("C", position=(0.80, 1.00, 1.00)),
            _particle("He", position=(0.55, 1.10, 1.00)),
        ],
        box=2.5,
        bonds=[Bond(0, 1, 1.0, 0.1), Bond(1, 2, 1.0, 0.1), Bond(2, 3, 1.0, 0.1)],
    )
    graph_pairs = build_pair_list(graph_only, 0.6)
    assert (0, 3) not in graph_pairs
    assert (0, 2) not in graph_pairs
    assert (1, 3) not in graph_pairs
    assert (0, 4) in graph_pairs

    # Minimum-image neighbor search across the periodic boundary
    pbc_system = System(
        [
            _particle("A", position=(0.05, 1.0, 1.0)),
            _particle("B", position=(2.45, 1.0, 1.0)),
            _particle("C", position=(1.20, 1.0, 1.0)),
        ],
        box=2.5,
    )
    pbc_pairs = build_verlet_list(pbc_system, rcut=0.2, rlist=0.3)
    assert (0, 1) in pbc_pairs
    assert (0, 2) not in pbc_pairs
    assert pbc_pairs == [(0, 1)]

    # build_pair_list without rlist returns all non-excluded pairs
    all_pairs = build_pair_list(template, None)
    assert (0, 4) in all_pairs and (0, 3) not in all_pairs
    assert len(all_pairs) == len(pairs)

    # validation errors
    with pytest.raises(ValueError):
        build_verlet_list(template, 0.0)
    with pytest.raises(ValueError):
        build_verlet_list(template, -0.2)
    with pytest.raises(ValueError):
        build_verlet_list(template, float("nan"))
    with pytest.raises(ValueError):
        build_verlet_list(template, 0.5, rlist=0.5)
    with pytest.raises(ValueError):
        build_verlet_list(template, 0.5, rlist=0.4)
    with pytest.raises(ValueError):
        build_verlet_list(template, 1.3)  # > box/2 - 0.01 = 1.24
    with pytest.raises(ValueError):
        build_verlet_list(template, 0.5, rlist=1.3)
    # no room for the default 0.05 skin at the safety boundary
    with pytest.raises(ValueError):
        build_verlet_list(template, 1.24)
    small_box = System([_particle("A"), _particle("B")], box=0.1)
    with pytest.raises(ValueError):
        build_verlet_list(small_box, 0.05)


# ---------------------------------------------------------------------------
# Scalar reference functions and force-field terms (finite differences)
# ---------------------------------------------------------------------------


def test_scalar_reference_functions_and_combining_rules():
    sigma, epsilon = lorentz_berthelot(0.34, 0.30, 0.98, 0.72)
    assert sigma == pytest.approx(0.32)
    assert epsilon == pytest.approx(math.sqrt(0.98 * 0.72))
    r = 0.31
    sr6 = (sigma / r) ** 6
    u = lj_pair(r, sigma, epsilon)
    assert u == pytest.approx(4.0 * epsilon * (sr6 * sr6 - sr6))
    h = 1e-6
    dudr_fd = (lj_pair(r + h, sigma, epsilon) - lj_pair(r - h, sigma, epsilon)) / (2 * h)
    assert lj_pair_dudr(r, sigma, epsilon) == pytest.approx(dudr_fd, rel=1e-6)
    assert lj_pair(2 ** (1 / 6) * sigma, sigma, epsilon) == pytest.approx(-epsilon, rel=1e-12)
    with pytest.raises(ValueError):
        lj_pair(0.0, sigma, epsilon)
    with pytest.raises(ValueError):
        lj_pair_dudr(0.0, sigma, epsilon)

    qi, qj = 0.5, -0.3
    assert coulomb_pair(r, qi, qj) == pytest.approx(KE_COUL * qi * qj / r)
    dudr_fd = (coulomb_pair(r + h, qi, qj) - coulomb_pair(r - h, qi, qj)) / (2 * h)
    assert coulomb_pair_dudr(r, qi, qj) == pytest.approx(dudr_fd, rel=1e-6)
    with pytest.raises(ValueError):
        coulomb_pair(0.0, qi, qj)

    assert bond_energy(0.15, 300000.0, 0.12) == pytest.approx(135.0)
    assert angle_energy(1.9, 460.0, 1.8) == pytest.approx(0.5 * 460.0 * 0.1**2)
    assert dihedral_energy(0.0, 8.0, 2, math.pi) == pytest.approx(0.0)
    assert dihedral_energy(math.pi / 2, 8.0, 2, math.pi) == pytest.approx(16.0)
    assert improper_energy(0.5, 120.0, 0.2) == pytest.approx(0.5 * 120.0 * 0.3**2)


def test_lj_and_coulomb_terms_fd_cutoff_and_pbc():
    rng = np.random.default_rng(11)
    positions = rng.uniform(-0.8, 0.8, size=(2, 3))
    positions[1] = positions[0] + np.array([0.42, -0.17, 0.29])
    template = System(
        [
            _particle("A", 39.95, 0.0, positions[0], sigma=0.34, epsilon=0.98),
            _particle("B", 39.95, 0.0, positions[1], sigma=0.31, epsilon=0.72),
        ],
        pairs=[(0, 1)],
    )
    ev = _assert_term_fd(LennardJonesTerm(), template, positions)
    sigma_ij, eps_ij = lorentz_berthelot(0.34, 0.31, 0.98, 0.72)
    r = np.linalg.norm(positions[0] - positions[1])
    assert ev.energy == pytest.approx(lj_pair(r, sigma_ij, eps_ij), rel=1e-12)
    dr = positions[0] - positions[1]
    assert np.allclose(
        ev.forces[0], -lj_pair_dudr(r, sigma_ij, eps_ij) * dr / r, rtol=1e-12, atol=1e-12
    )
    assert np.allclose(ev.forces[1], -ev.forces[0])
    assert ev.virial == pytest.approx(float(np.dot(dr, ev.forces[0])), rel=1e-12)

    # cutoff filter (r <= cutoff)
    far_positions = positions.copy()
    far_positions[1] = far_positions[0] + np.array([0.8, 0.0, 0.0])
    far_template = _system_with_positions(template, far_positions)
    cutoff_ev = LennardJonesTerm().evaluate(far_template, cutoff=0.5)
    assert cutoff_ev.energy == 0.0
    assert np.allclose(cutoff_ev.forces, 0.0)
    assert cutoff_ev.virial == 0.0
    included = LennardJonesTerm().evaluate(far_template, cutoff=0.8 + 1e-9)
    assert included.energy != 0.0
    with pytest.raises(ValueError):
        LennardJonesTerm().evaluate(template, cutoff=0.0)

    # inactive LJ parameters are skipped
    no_lj = System(
        [
            _particle("A", 39.95, 0.0, positions[0], sigma=0.0, epsilon=0.98),
            _particle("B", 39.95, 0.0, positions[1], sigma=0.34, epsilon=0.98),
        ],
        pairs=[(0, 1)],
    )
    assert LennardJonesTerm().evaluate(no_lj).energy == 0.0

    # Coulomb term
    coul_template = System(
        [
            _particle("A", 12.0, 0.5, positions[0]),
            _particle("B", 12.0, -0.3, positions[1]),
        ],
        pairs=[(0, 1)],
    )
    cev = _assert_term_fd(CoulombTerm(), coul_template, positions)
    assert cev.energy == pytest.approx(coulomb_pair(r, 0.5, -0.3), rel=1e-12)
    assert np.allclose(
        cev.forces[0], -coulomb_pair_dudr(r, 0.5, -0.3) * dr / r, rtol=1e-12, atol=1e-12
    )
    assert cev.virial == pytest.approx(float(np.dot(dr, cev.forces[0])), rel=1e-12)
    assert CoulombTerm().evaluate(coul_template, cutoff=0.01).energy == 0.0
    neutral = System(
        [
            _particle("A", 12.0, 0.0, positions[0]),
            _particle("B", 12.0, -0.3, positions[1]),
        ],
        pairs=[(0, 1)],
    )
    assert CoulombTerm().evaluate(neutral).energy == 0.0

    # Periodic boundary: pair across the box edge equals direct-image pair
    pbc_template = System(
        [
            _particle("A", 39.95, 0.5, (0.05, 1.0, 1.0), sigma=0.30, epsilon=0.5),
            _particle("B", 39.95, -0.3, (2.40, 1.0, 1.0), sigma=0.30, epsilon=0.5),
        ],
        box=2.5,
        pairs=[(0, 1)],
    )
    direct_template = System(
        [
            _particle("A", 39.95, 0.5, (0.05, 1.0, 1.0), sigma=0.30, epsilon=0.5),
            _particle("B", 39.95, -0.3, (-0.10, 1.0, 1.0), sigma=0.30, epsilon=0.5),
        ],
        pairs=[(0, 1)],
    )
    for term in (LennardJonesTerm(), CoulombTerm()):
        pbc_ev = term.evaluate(pbc_template)
        direct_ev = term.evaluate(direct_template)
        assert pbc_ev.energy == pytest.approx(direct_ev.energy, rel=1e-12)
        assert np.allclose(pbc_ev.forces, direct_ev.forces, rtol=1e-12, atol=1e-12)
        assert pbc_ev.virial == pytest.approx(direct_ev.virial, rel=1e-12)


def test_bond_angle_dihedral_improper_terms_fd_and_virial():
    rng = np.random.default_rng(23)

    # Bond
    x2 = rng.uniform(-0.5, 0.5, size=(2, 3))
    x2[1] = x2[0] + np.array([0.12, 0.08, -0.05])
    bond_template = System(
        [
            _particle("C", 12.0, 0.0, x2[0]),
            _particle("O", 16.0, 0.0, x2[1]),
        ],
        bonds=[Bond(0, 1, 300000.0, 0.12)],
    )
    bev = _assert_term_fd(BondTerm(), bond_template, x2)
    r = np.linalg.norm(x2[1] - x2[0])
    assert bev.energy == pytest.approx(bond_energy(r, 300000.0, 0.12), rel=1e-12)
    dr = x2[0] - x2[1]
    assert bev.virial == pytest.approx(float(np.dot(dr, bev.forces[0])), rel=1e-12)
    assert np.allclose(bev.forces[0], -bev.forces[1])

    # Angle
    x3 = rng.uniform(-0.6, 0.6, size=(3, 3))
    x3[1] = x3[0] + np.array([0.15, 0.02, 0.0])
    x3[2] = x3[0] + np.array([0.02, 0.16, 0.04])
    angle_template = System(
        [_particle(f"A{i}", 12.0, 0.0, x3[i]) for i in range(3)],
        angles=[Angle(0, 1, 2, 460.0, 1.9)],
    )
    aev = _assert_term_fd(AngleTerm(), angle_template, x3)
    theta = vec_angle(x3[0] - x3[1], x3[2] - x3[1])
    assert aev.energy == pytest.approx(angle_energy(theta, 460.0, 1.9), rel=1e-12)
    assert np.linalg.norm(aev.forces.sum(axis=0)) < 1e-9
    r_ji = x3[0] - x3[1]
    r_jk = x3[2] - x3[1]
    assert aev.virial == pytest.approx(
        float(np.dot(r_ji, aev.forces[0]) + np.dot(r_jk, aev.forces[2])), rel=1e-12
    )

    # Dihedral
    x4 = rng.uniform(-0.8, 0.8, size=(4, 3))
    dihedral_template = System(
        [_particle(f"A{i}", 12.0, 0.0, x4[i]) for i in range(4)],
        dihedrals=[Dihedral(0, 1, 2, 3, 7.3, 2, 0.4)],
    )
    dev = _assert_term_fd(DihedralTerm(), dihedral_template, x4)
    phi = vec_dihedral(x4[1] - x4[0], x4[2] - x4[1], x4[3] - x4[2])
    assert dev.energy == pytest.approx(dihedral_energy(phi, 7.3, 2, 0.4), rel=1e-12)
    assert np.linalg.norm(dev.forces.sum(axis=0)) < 1e-9
    r_ij = x4[1] - x4[0]
    r_jk = x4[2] - x4[1]
    r_kl = x4[3] - x4[2]
    expected_virial = (
        -np.dot(r_ij, dev.forces[0])
        + np.dot(r_jk, dev.forces[2])
        + np.dot(r_jk + r_kl, dev.forces[3])
    )
    assert dev.virial == pytest.approx(float(expected_virial), rel=1e-10, abs=1e-10)

    # Improper
    improper_template = System(
        [_particle(f"A{i}", 12.0, 0.0, x4[i]) for i in range(4)],
        impropers=[Improper(0, 1, 2, 3, 120.0, 0.25)],
    )
    iev = _assert_term_fd(ImproperTerm(), improper_template, x4)
    chi = vec_dihedral(x4[1] - x4[0], x4[2] - x4[1], x4[3] - x4[2])
    assert iev.energy == pytest.approx(improper_energy(chi, 120.0, 0.25), rel=1e-12)
    assert np.linalg.norm(iev.forces.sum(axis=0)) < 1e-9
    expected_virial = (
        -np.dot(r_ij, iev.forces[0])
        + np.dot(r_jk, iev.forces[2])
        + np.dot(r_jk + r_kl, iev.forces[3])
    )
    assert iev.virial == pytest.approx(float(expected_virial), rel=1e-10, abs=1e-10)

    # Empty topology terms return exact zeros
    empty_system = System([_particle("A")])
    for term in (BondTerm(), AngleTerm(), DihedralTerm(), ImproperTerm()):
        ev = term.evaluate(empty_system)
        assert ev.energy == 0.0 and ev.virial == 0.0
        assert np.allclose(ev.forces, 0.0)


def test_external_potential_term_and_force_field_aggregation():
    positions = np.array([[0.1, -0.2, 0.3], [-0.4, 0.5, 0.1], [0.2, 0.2, -0.3]])
    template = System([_particle(f"A{i}", 12.0, 0.0, positions[i]) for i in range(3)])
    k_trap = 3.5

    def trap(system):
        pos = np.array([p.position for p in system.particles])
        energy = 0.5 * k_trap * float(np.sum(pos * pos))
        forces = -k_trap * pos
        return {"energy": energy, "forces": forces}

    term = ExternalPotentialTerm(trap, name="trap")
    assert term.name == "trap"
    ev = _assert_term_fd(term, template, positions)
    assert ev.energy == pytest.approx(0.5 * k_trap * float(np.sum(positions**2)))
    assert ev.virial == pytest.approx(float(np.sum(positions * ev.forces)))
    # uniform scaling derivative -dU/dlambda = sum r.F = -2 U for a quadratic trap
    h = 1e-6

    def scaled_energy(scale):
        s = _system_with_positions(template, positions * scale)
        return ExternalPotentialTerm(trap).evaluate(s).energy

    numerical = -(scaled_energy(1 + h) - scaled_energy(1 - h)) / (2 * h)
    assert ev.virial == pytest.approx(numerical, rel=1e-7)
    assert ForceField([term]).evaluate(template).virial == pytest.approx(ev.virial)

    # tuple and object result protocols
    def tuple_potential(system):
        return 2.0, np.zeros((len(system.particles), 3)), 5.0

    tev = ExternalPotentialTerm(tuple_potential).evaluate(template)
    assert tev.energy == 2.0 and tev.virial == 5.0
    assert np.allclose(tev.forces, 0.0)

    class Result:
        energy = 3.0
        forces = np.ones((3, 3))

    oev = ExternalPotentialTerm(lambda system: Result()).evaluate(template)
    assert oev.energy == 3.0
    assert np.allclose(oev.forces, 1.0)

    with pytest.raises(TypeError):
        ExternalPotentialTerm("not callable")
    with pytest.raises(ValueError):
        ExternalPotentialTerm(lambda system: {"energy": 1.0}).evaluate(template)
    with pytest.raises(ValueError):
        ExternalPotentialTerm(
            lambda system: (1.0, np.zeros((2, 3)))
        ).evaluate(template)

    # ForceField clears and accumulates forces, sums energies/virial, passes cutoff
    positions2 = np.array([[0.0, 0.0, 0.0], [0.15, 0.0, 0.0]])
    system = System(
        [
            _particle("C", 12.0, 0.4, positions2[0], sigma=0.3, epsilon=0.5),
            _particle("O", 16.0, -0.4, positions2[1], sigma=0.3, epsilon=0.5),
        ],
        bonds=[Bond(0, 1, 12345.0, 0.12)],
        pairs=[(0, 1)],
    )
    for p in system.particles:
        p.force[:] = 123.0
    terms = [LennardJonesTerm(), CoulombTerm(), BondTerm()]
    ff = ForceField(terms)
    fe = ff.evaluate(system)
    assert isinstance(fe, ForceEvaluation)
    assert set(fe.term_energies) == {"lj", "coulomb", "bond"}
    assert fe.total_energy == pytest.approx(sum(fe.term_energies.values()))
    assert system.virial == pytest.approx(fe.virial)
    expected_forces = sum(
        term.evaluate(system).forces for term in terms
    )
    assert np.allclose(
        np.array([p.force for p in system.particles]), expected_forces, rtol=1e-12, atol=1e-12
    )
    assert fe.virial == pytest.approx(
        sum(term.evaluate(system).virial for term in terms), rel=1e-12, abs=1e-12
    )
    # cutoff is forwarded to nonbonded terms
    tiny_cut = ForceField(terms, cutoff=1e-6).evaluate(system)
    assert tiny_cut.term_energies["lj"] == 0.0
    assert tiny_cut.term_energies["coulomb"] == 0.0
    assert tiny_cut.term_energies["bond"] == pytest.approx(fe.term_energies["bond"])
    with pytest.raises(ValueError):
        ForceField([LennardJonesTerm(), LennardJonesTerm()])
    with pytest.raises(ValueError):
        ForceField([LennardJonesTerm()], cutoff=-1.0)
    with pytest.raises(ValueError):
        ForceField([LennardJonesTerm(name="")])


def test_virial_matches_uniform_scaling_derivative_all_terms():
    rng = np.random.default_rng(21)
    positions = rng.uniform(-0.6, 0.6, size=(5, 3))
    positions[1] = positions[0] + np.array([0.25, 0.05, -0.03])
    positions[2] = positions[1] + np.array([0.08, 0.24, 0.06])
    positions[3] = positions[2] + np.array([-0.05, 0.03, 0.22])
    particles = [
        _particle(
            f"A{i}",
            12.0 + i,
            (0.2 if i % 2 == 0 else -0.1),
            positions[i],
            sigma=0.3 + 0.01 * i,
            epsilon=0.5 + 0.05 * i,
        )
        for i in range(5)
    ]
    template = System(
        particles,
        bonds=[Bond(0, 1, 500.0, 0.2), Bond(1, 2, 700.0, 0.3)],
        angles=[Angle(0, 1, 2, 200.0, 1.9), Angle(1, 2, 3, 300.0, 1.8)],
        dihedrals=[Dihedral(0, 1, 2, 3, 5.0, 2, 0.3)],
        impropers=[Improper(1, 2, 3, 4, 100.0, 0.5)],
        pairs=[(0, 3), (0, 4), (2, 4), (3, 4)],
    )
    all_terms = [
        LennardJonesTerm(),
        CoulombTerm(),
        BondTerm(),
        AngleTerm(),
        DihedralTerm(),
        ImproperTerm(),
    ]
    h = 1e-6

    def energy_at_scale(ff: ForceField, scale: float) -> float:
        scaled = _system_with_positions(template, positions * scale)
        return ff.evaluate(scaled).total_energy

    for terms in [[term] for term in all_terms] + [all_terms]:
        ff = ForceField(terms)
        base = _system_with_positions(template, positions)
        fe = ff.evaluate(base)
        assert base.virial == pytest.approx(fe.virial)
        numerical = -(energy_at_scale(ff, 1 + h) - energy_at_scale(ff, 1 - h)) / (2 * h)
        scale = max(abs(numerical), 1.0)
        assert abs(fe.virial - numerical) / scale < 1e-6, (
            [t.name for t in terms],
            fe.virial,
            numerical,
        )


# ---------------------------------------------------------------------------
# Observables, snapshot schema, PDB and CSV
# ---------------------------------------------------------------------------


def _observable_test_system(box: float | None = 2.5) -> System:
    positions = np.array(
        [
            [0.50, 0.50, 0.50],
            [0.65, 0.50, 0.50],
            [0.75, 0.62, 0.55],
            [0.62, 0.72, 0.68],
        ]
    )
    particles = [
        _particle("C", 12.0, 0.1, positions[0], sigma=0.3, epsilon=0.5),
        _particle("O", 16.0, -0.1, positions[1], sigma=0.3, epsilon=0.5),
        _particle("H", 1.008, 0.05, positions[2], sigma=0.0, epsilon=0.0),
        _particle("N", 14.0, -0.05, positions[3], sigma=0.3, epsilon=0.5),
    ]
    return System(
        particles,
        box=box,
        bonds=[Bond(0, 1, 1000.0, 0.15), Bond(1, 2, 1000.0, 0.15)],
        angles=[Angle(0, 1, 2, 200.0, 1.9)],
        dihedrals=[Dihedral(0, 1, 2, 3, 5.0, 2, 0.5)],
        impropers=[Improper(0, 2, 1, 3, 80.0, 0.2)],
        pairs=[(0, 2), (0, 3), (2, 3)],
        step=5,
        time=0.05,
    )


def test_snapshot_schema_structure_and_box_length():
    system = _observable_test_system(box=2.5)
    ff = ForceField(
        [
            LennardJonesTerm(),
            CoulombTerm(),
            BondTerm(),
            AngleTerm(),
            DihedralTerm(),
            ImproperTerm(),
        ]
    )
    fe = ff.evaluate(system)
    snap = snapshot(system, fe)
    assert set(snap.keys()) == {
        "step",
        "time",
        "energy",
        "temperature",
        "virial",
        "pressure",
        "structure",
    }
    assert snap["step"] == 5
    assert snap["time"] == pytest.approx(0.05)
    assert set(snap["energy"].keys()) == {"potential", "kinetic", "total", "terms"}
    assert snap["energy"]["potential"] == pytest.approx(fe.total_energy)
    assert snap["energy"]["kinetic"] == pytest.approx(kinetic_energy(system))
    assert snap["energy"]["total"] == pytest.approx(
        snap["energy"]["potential"] + snap["energy"]["kinetic"]
    )
    assert snap["energy"]["terms"] == pytest.approx(fe.term_energies)
    assert snap["temperature"] == pytest.approx(temperature(system))
    assert snap["virial"] == pytest.approx(fe.virial)
    expected_pressure = (
        (len(system.particles) * K_B * snap["temperature"] + fe.virial / 3.0)
        / 2.5**3
        * BAR_CONV
    )
    assert snap["pressure"] == pytest.approx(expected_pressure, rel=1e-12)

    structure = snap["structure"]
    assert set(structure.keys()) == {
        "bond_0_1",
        "bond_1_2",
        "angle_0_1_2",
        "dihedral_0_1_2_3",
        "improper_0_2_1_3",
        "box_length",
    }
    assert structure["box_length"] == pytest.approx(2.5)
    p = [particle.position for particle in system.particles]
    assert structure["bond_0_1"] == pytest.approx(float(np.linalg.norm(p[0] - p[1])))
    expected_angle = math.degrees(vec_angle(p[0] - p[1], p[2] - p[1]))
    assert structure["angle_0_1_2"] == pytest.approx(expected_angle)
    expected_dihedral = math.degrees(
        vec_dihedral(p[1] - p[0], p[2] - p[1], p[3] - p[2])
    )
    assert structure["dihedral_0_1_2_3"] == pytest.approx(expected_dihedral)
    assert structure["improper_0_2_1_3"] == pytest.approx(
        math.degrees(vec_dihedral(p[2] - p[0], p[1] - p[2], p[3] - p[1]))
    )
    assert structure == pytest.approx(structure_observables(system))
    # JSON serializable and primitive python types
    text = json.dumps(snap, ensure_ascii=False)
    loaded = json.loads(text)
    assert loaded["structure"]["box_length"] == pytest.approx(2.5)
    assert isinstance(snap["step"], int) and isinstance(snap["time"], float)

    # explicit temperature override is respected
    snap_temp = snapshot(system, fe, temperature=123.0)
    assert snap_temp["temperature"] == 123.0
    assert snap_temp["pressure"] == pytest.approx(
        (
            len(system.particles) * K_B * 123.0 + fe.virial / 3.0
        )
        / 2.5**3
        * BAR_CONV,
        rel=1e-12,
    )

    # vacuum system: pressure null and no box_length key
    vacuum = _observable_test_system(box=None)
    fe_vac = ff.evaluate(vacuum)
    snap_vac = snapshot(vacuum, fe_vac)
    assert snap_vac["pressure"] is None
    assert "box_length" not in snap_vac["structure"]
    assert "bond_0_1" in snap_vac["structure"]


def test_observable_value_flatten_and_csv():
    system = _observable_test_system(box=2.5)
    ff = ForceField([BondTerm(), AngleTerm()])
    fe = ff.evaluate(system)
    snap_box = snapshot(system, fe)
    vacuum = _observable_test_system(box=None)
    snap_vac = snapshot(vacuum, ff.evaluate(vacuum))

    assert observable_value(snap_box, "energy.terms.bond") == pytest.approx(
        fe.term_energies["bond"]
    )
    assert observable_value(snap_box, "structure.box_length") == pytest.approx(2.5)
    assert observable_value(snap_box, "temperature") == pytest.approx(
        temperature(system)
    )
    with pytest.raises(KeyError):
        observable_value(snap_box, "structure.not_there")
    with pytest.raises(KeyError):
        observable_value(snap_box, "")

    flat = flatten_sample(snap_box)
    assert "energy.terms.bond" in flat
    assert "structure.bond_0_1" in flat
    assert flat["pressure"] == pytest.approx(snap_box["pressure"])

    csv_text = format_observables_csv([snap_vac, snap_box])
    lines = csv_text.splitlines()
    assert len(lines) == 3
    header = lines[0].split(",")
    assert header[:2] == ["step", "time"]
    assert "energy.terms.bond" in header
    assert "pressure" in header
    assert "structure.box_length" in header
    rows = [dict(zip(header, line.split(","))) for line in lines[1:]]
    pressure_idx = header.index("pressure")
    assert rows[0][header[pressure_idx]] == ""
    assert rows[1][header[pressure_idx]] != ""
    assert format_observables_csv([]) == ""


def test_frame_pdb_box_and_vacuum_format():
    system = _observable_test_system(box=2.5)
    pdb = frame_pdb(system, step=7)
    lines = pdb.splitlines()
    assert lines[0].startswith("TITLE")
    assert lines[1].startswith("CRYST1")
    cryst = lines[1]
    assert len(cryst) == 70
    assert float(cryst[6:15]) == pytest.approx(25.0)
    assert float(cryst[15:24]) == pytest.approx(25.0)
    assert float(cryst[24:33]) == pytest.approx(25.0)
    assert lines[2].startswith("MODEL")
    atom_lines = [line for line in lines if line.startswith("ATOM")]
    assert len(atom_lines) == 4
    for line, particle in zip(atom_lines, system.particles):
        assert len(line) == 78
        x = float(line[30:38]) / 10.0
        y = float(line[38:46]) / 10.0
        z = float(line[46:54]) / 10.0
        assert (x, y, z) == pytest.approx(tuple(particle.position), abs=1e-3)
        if particle.name == "C":
            assert line[76:78].strip() == "C"
    conect_lines = [line for line in lines if line.startswith("CONECT")]
    assert conect_lines
    conect_pairs = set()
    for line in conect_lines:
        numbers = [int(line[k : k + 5]) for k in range(6, len(line), 5)]
        for partner in numbers[1:]:
            conect_pairs.add((numbers[0], partner))
    assert (1, 2) in conect_pairs and (2, 1) in conect_pairs
    assert (2, 3) in conect_pairs and (3, 2) in conect_pairs
    assert lines[-1] == "ENDMDL"
    assert not any(line.strip() == "END" for line in lines)

    # concatenation gives a multi-model trajectory PDB (one ENDMDL per frame)
    traj = frame_pdb(system, 0) + frame_pdb(system, 10)
    assert traj.count("MODEL") == 2
    assert traj.count("ENDMDL") == 2
    assert traj.count("CRYST1") == 2

    vacuum = _observable_test_system(box=None)
    vac_pdb = frame_pdb(vacuum, 0)
    assert "CRYST1" not in vac_pdb
    assert vac_pdb.splitlines()[0].startswith("TITLE")
    assert vac_pdb.splitlines()[1].startswith("MODEL")
    assert vac_pdb.endswith("ENDMDL\n")


# ---------------------------------------------------------------------------
# Ensembles and integrator primitives
# ---------------------------------------------------------------------------


def test_temperature_kinetic_energy_pressure_and_maxwell_boltzmann():
    one = System([_particle("A", 12.0, 0.0, (0, 0, 0), (1.0, 2.0, 3.0))])
    assert temperature(one) == 0.0
    assert kinetic_energy(one) == pytest.approx(0.5 * 12.0 * (1 + 4 + 9))

    two = System(
        [
            _particle("A", 12.0, 0.0, (0, 0, 0), (1.0, 0.0, 0.0)),
            _particle("B", 16.0, 0.0, (0.2, 0, 0), (0.0, 2.0, 0.0)),
        ],
        box=2.5,
    )
    e_kin = 0.5 * 12.0 * 1.0 + 0.5 * 16.0 * 4.0
    assert kinetic_energy(two) == pytest.approx(e_kin)
    t_expected = 2.0 * e_kin / ((3 * 2 - 3) * K_B)
    assert temperature(two) == pytest.approx(t_expected)
    two.virial = 10.0
    p_expected = (2 * K_B * 300.0 + 10.0 / 3.0) / 2.5**3 * BAR_CONV
    assert pressure_from_virial(two, 300.0, 2.5) == pytest.approx(p_expected)
    assert pressure_from_virial(two, 300.0, 2.5, virial=20.0) == pytest.approx(
        (2 * K_B * 300.0 + 20.0 / 3.0) / 2.5**3 * BAR_CONV
    )
    with pytest.raises(ValueError):
        pressure_from_virial(two, 300.0, None)
    with pytest.raises(ValueError):
        pressure_from_virial(two, 300.0, 0.0)

    # Maxwell-Boltzmann velocities: reproducible, mass-weighted COM removed,
    # and statistically centered on the target temperature.
    n_atoms = 200
    atoms = [
        _particle(f"A{i}", 20.0 + 0.1 * i, 0.0, (0, 0, 0), (9.0, -4.0, 2.0))
        for i in range(n_atoms)
    ]
    sys_a = System(atoms)
    sys_b = System(
        [
            _particle(f"A{i}", 20.0 + 0.1 * i, 0.0, (0, 0, 0), (0, 0, 0))
            for i in range(n_atoms)
        ]
    )
    maxwell_boltzmann_velocities(sys_a, 300.0, np.random.default_rng(123))
    maxwell_boltzmann_velocities(sys_b, 300.0, 123)
    assert np.allclose(
        np.array([p.velocity for p in sys_a.particles]),
        np.array([p.velocity for p in sys_b.particles]),
    )
    masses = np.array([p.mass for p in sys_a.particles])
    velocities = np.array([p.velocity for p in sys_a.particles])
    momentum = np.sum(masses[:, None] * velocities, axis=0)
    assert np.allclose(momentum, 0.0, atol=1e-10)
    # 200 atoms: instantaneous temperature should be close to the target
    assert abs(temperature(sys_a) - 300.0) < 40.0

    # different seed gives different velocities
    sys_c = System(
        [
            _particle(f"A{i}", 20.0 + 0.1 * i, 0.0, (0, 0, 0), (0, 0, 0))
            for i in range(n_atoms)
        ]
    )
    maxwell_boltzmann_velocities(sys_c, 300.0, np.random.default_rng(124))
    assert not np.allclose(
        np.array([p.velocity for p in sys_c.particles]), velocities
    )

    # T = 0 yields zero velocities; one particle COM removal yields zero velocity
    maxwell_boltzmann_velocities(sys_c, 0.0, 5)
    assert np.allclose([p.velocity for p in sys_c.particles], 0.0)
    single = System([_particle("A", 12.0, 0.0, (0, 0, 0), (0, 0, 0))])
    maxwell_boltzmann_velocities(single, 300.0, 1)
    assert np.allclose(single.particles[0].velocity, 0.0)
    with pytest.raises(ValueError):
        maxwell_boltzmann_velocities(single, -1.0, 1)
    with pytest.raises(TypeError):
        maxwell_boltzmann_velocities(single, 300.0, "bad-rng")


def test_half_kick_drift_and_wrap_primitives():
    system = System(
        [
            _particle("A", 2.0, 0.0, (1.0, 2.0, 3.0), (0.5, 0.0, 0.0)),
            _particle("B", 4.0, 0.0, (-0.1, 2.4, 3.1), (0.0, -0.2, 0.1)),
        ],
        box=2.5,
    )
    system.particles[0].force[:] = np.array([2.0, -4.0, 6.0])
    system.particles[1].force[:] = np.array([0.0, 8.0, -4.0])
    dt = 0.1
    half_kick(system, dt)
    assert np.allclose(system.particles[0].velocity, [0.5 + 0.5 * dt * 2.0 / 2.0, -0.1, 0.15])
    assert np.allclose(system.particles[1].velocity, [0.0, -0.2 + 0.5 * dt * 8.0 / 4.0, 0.1 - 0.05])
    drift(system, dt)
    assert np.allclose(system.particles[0].position[:2], [1.0 + dt * 0.55, 2.0 - 0.01])
    wrap_positions(system)
    for particle in system.particles:
        assert np.all(particle.position >= 0.0)
        assert np.all(particle.position < 2.5)
    # wrapping is a no-op without a box
    no_box = System([_particle("A", 1.0, 0.0, (-1.0, -2.0, -3.0))])
    wrap_positions(no_box)
    assert np.allclose(no_box.particles[0].position, [-1.0, -2.0, -3.0])
    with pytest.raises(ValueError):
        half_kick(system, 0.0)
    with pytest.raises(ValueError):
        drift(system, -0.1)


def test_berendsen_thermostat_behavior():
    system = System(
        [
            _particle("A", 12.0, 0.0, (0, 0, 0), (0.4, 0.1, -0.2)),
            _particle("B", 16.0, 0.0, (0.2, 0, 0), (-0.1, 0.3, 0.2)),
            _particle("C", 10.0, 0.0, (0, 0.2, 0), (0.2, -0.2, 0.1)),
        ]
    )
    t_before = temperature(system)
    thermostat = BerendsenThermostat(target_temperature=300.0, tau=0.2)
    dt = 0.002
    lam_expected = math.sqrt(1.0 + (dt / 0.2) * (300.0 / t_before - 1.0))
    report = thermostat.apply(system, dt)
    assert report.temperature_before == pytest.approx(t_before)
    assert report.lam == pytest.approx(lam_expected, rel=1e-12)
    assert thermostat.last_lambda == pytest.approx(lam_expected)
    assert thermostat.temperature_before == pytest.approx(t_before)
    assert temperature(system) == pytest.approx(t_before * lam_expected**2, rel=1e-12)
    assert report.temperature_after == pytest.approx(temperature(system), rel=1e-12)
    assert thermostat.last_report == report

    # warm system cools toward target over repeated steps
    hot = System(
        [
            _particle("A", 12.0, 0.0, (0, 0, 0), (0.8, 0.2, -0.2)),
            _particle("B", 12.0, 0.0, (0.2, 0, 0), (-0.3, 0.7, 0.1)),
        ]
    )
    t0 = temperature(hot)
    assert t0 > 400.0
    therm = BerendsenThermostat(300.0, 0.2)
    for _ in range(600):
        therm.apply(hot, 0.002)
    assert abs(temperature(hot) - 300.0) < 2.0

    # zero temperature and non-positive sqrt argument are rejected clearly
    cold = System([_particle("A", 12.0, 0.0, (0, 0, 0), (0.0, 0.0, 0.0))])
    with pytest.raises(ValueError):
        BerendsenThermostat(300.0, 0.2).apply(cold, 0.001)

    hot_arg = System(
        [
            _particle("A", 12.0, 0.0, (0, 0, 0), (1.0, 0.0, 0.0)),
            _particle("B", 12.0, 0.0, (0.2, 0, 0), (-1.0, 0.0, 0.0)),
        ]
    )
    t_hot = temperature(hot_arg)
    before_vel = np.array([p.velocity.copy() for p in hot_arg.particles])
    with pytest.raises(ValueError):
        BerendsenThermostat(300.0, 0.2).apply(hot_arg, 2.0)  # dt/tau=10 -> arg < 0
    assert np.allclose([p.velocity for p in hot_arg.particles], before_vel)
    assert t_hot > 0.0

    with pytest.raises(ValueError):
        BerendsenThermostat(300.0, 0.0)
    with pytest.raises(ValueError):
        BerendsenThermostat(-10.0, 0.2)
    with pytest.raises(ValueError):
        BerendsenThermostat(0.0, 0.2)
    with pytest.raises(ValueError):
        therm.apply(hot, 0.0)


def test_berendsen_barostat_behavior_scaling_clipping_and_errors():
    system = System(
        [
            _particle("A", 12.0, 0.0, (1.10, 1.15, 1.20), (0.3, 0.1, -0.2)),
            _particle("B", 12.0, 0.0, (1.35, 1.40, 1.30), (-0.1, 0.25, 0.15)),
        ],
        box=2.5,
    )
    # choose a virial giving a known non-zero pressure
    system.virial = 25.0
    t_before = temperature(system)
    p_before = pressure_from_virial(system, t_before, 2.5)
    target_p = 1.0
    tau, beta, dt = 1.0, 0.01, 0.005
    barostat = BerendsenBarostat(target_pressure=target_p, tau=tau, beta=beta)
    exp_arg = 1.0 - beta * (dt / tau) * (target_p - p_before)
    mu_expected = float(np.cbrt(exp_arg))
    mu_expected = float(np.clip(mu_expected, 0.99, 1.01))
    old_positions = np.array([p.position.copy() for p in system.particles])
    old_box = system.box
    report = barostat.apply(system, dt)
    assert report.mu == pytest.approx(mu_expected, rel=1e-12)
    assert report.pressure_before == pytest.approx(p_before, rel=1e-12)
    assert report.box_before == pytest.approx(old_box)
    assert system.box == pytest.approx(old_box * mu_expected, rel=1e-12)
    assert report.box_after == pytest.approx(system.box)
    assert barostat.last_mu == pytest.approx(mu_expected)
    assert barostat.pressure_before == pytest.approx(p_before)
    # coordinates scaled about the old box center (and wrapped in the new box)
    center = old_box / 2.0
    for expected_old, particle in zip(old_positions, system.particles):
        expected = center + (expected_old - center) * mu_expected
        expected = expected - system.box * np.floor(expected / system.box)
        assert np.allclose(particle.position, expected, rtol=1e-12, atol=1e-12)
        assert np.all(particle.position >= 0.0) and np.all(particle.position < system.box)

    # Lower/upper ±1% clipping
    shrink = System(
        [_particle("A", 12.0, 0.0, (1.0, 1.0, 1.0), (0.1, 0.0, 0.0))], box=2.5
    )
    shrink.virial = -5000.0  # strongly negative pressure -> compression
    rep_shrink = BerendsenBarostat(10000.0, 1.0, 0.5).apply(shrink, 1.0)
    assert rep_shrink.mu == 0.99
    assert shrink.box == pytest.approx(2.5 * 0.99)
    grow = System(
        [_particle("A", 12.0, 0.0, (1.0, 1.0, 1.0), (0.1, 0.0, 0.0))], box=2.5
    )
    grow.virial = 5000.0
    rep_grow = BerendsenBarostat(-10000.0, 1.0, 0.5).apply(grow, 1.0)
    assert rep_grow.mu == 1.01
    assert grow.box == pytest.approx(2.5 * 1.01)
    assert np.all(grow.particles[0].position < grow.box)

    # when target pressure equals current pressure mu == 1
    eq = System(
        [
            _particle("A", 12.0, 0.0, (1.0, 1.0, 1.0), (0.2, 0.0, 0.0)),
            _particle("B", 12.0, 0.0, (1.4, 1.2, 1.1), (-0.2, 0.1, 0.0)),
        ],
        box=2.0,
    )
    eq.virial = 15.0
    p_eq = pressure_from_virial(eq, temperature(eq), 2.0)
    eq_box = eq.box
    eq_pos = np.array([p.position.copy() for p in eq.particles])
    rep_eq = BerendsenBarostat(p_eq, 1.0, 5e-4).apply(eq, 0.001)
    assert rep_eq.mu == pytest.approx(1.0, abs=1e-14)
    assert eq.box == pytest.approx(eq_box)
    assert np.allclose(np.array([p.position for p in eq.particles]), eq_pos)

    with pytest.raises(ValueError):
        BerendsenBarostat(1.0, 0.0, 5e-4)
    with pytest.raises(ValueError):
        BerendsenBarostat(1.0, 1.0, 0.0)
    no_box = System([_particle("A", 12.0, 0.0, (0, 0, 0), (0.1, 0.0, 0.0))])
    with pytest.raises(ValueError):
        BerendsenBarostat(1.0, 1.0, 5e-4).apply(no_box, 0.001)


# ---------------------------------------------------------------------------
# Scenario parsing, defaults, overrides, and validation
# ---------------------------------------------------------------------------


def test_scenario_parsing_defaults_and_public_dict():
    data = _scenario_data(
        scenario_id="parse_test",
        atoms=[_atom("C", position=(0, 0, 0)), _atom("O", position=(0.12, 0, 0))],
        bonds=[{"i": 0, "j": 1, "k": 1000.0, "r0": 0.12}],
        parameters=[
            {
                "key": "bond_k",
                "path": "system.bonds.0.k",
                "label": "k",
                "unit": "kJ/(mol·nm²)",
                "value": 1000.0,
                "min": 100.0,
                "max": 5000.0,
                "step": 100.0,
                "description": "force constant",
            }
        ],
    )
    # minimal run leaves optional keys to defaults
    data["run"] = {"dt": 0.002, "steps": 20, "seed": 7}
    scenario = Scenario.from_dict(data)
    assert scenario.id == "parse_test"
    assert scenario.title == "Synthetic Scenario"
    assert scenario.difficulty == 1 and scenario.order == 10
    assert scenario.run["ensemble"] == "NVE"
    assert scenario.run["initial_temperature"] is None
    assert scenario.run["sample_stride"] == 10
    assert scenario.run["frame_stride"] == 50
    assert scenario.run["thermostat"] is None and scenario.run["barostat"] is None
    assert scenario.config["system"]["atoms"][0]["name"] == "C"
    assert scenario.config["nonbonded"]["lj"] is False
    public = scenario.to_public_dict()
    json.dumps(public, ensure_ascii=False)
    assert set(public["run"].keys()) >= {
        "dt",
        "steps",
        "seed",
        "ensemble",
        "initial_temperature",
        "sample_stride",
        "frame_stride",
        "thermostat",
        "barostat",
    }
    assert public["parameters"][0]["key"] == "bond_k"
    assert public["observables"][0]["key"] == "energy.total"
    assert len(scenario.to_dict()["system"]["atoms"]) == 2

    # ensemble is inferred from configured thermostat/barostat
    nvt_data = _scenario_data(
        atoms=[_atom("A", velocity=(0.1, 0, 0))],
        box=2.0,
        run={"dt": 0.001, "steps": 5, "seed": 1, "thermostat": {"target_temperature": 300.0, "tau": 0.1}},
    )
    nvt = Scenario.from_dict(nvt_data)
    assert nvt.run["ensemble"] == "NVT"


def test_scenario_from_file_and_invalid_json(tmp_path):
    data = _scenario_data(scenario_id="file_scenario")
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    scenario = Scenario.from_file(path)
    assert scenario.id == "file_scenario"

    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ScenarioError):
        Scenario.from_file(bad)
    with pytest.raises(ScenarioError):
        Scenario.from_file(tmp_path / "missing.json")
    with pytest.raises(ScenarioError):
        Scenario.from_dict([1, 2, 3])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("id"),
        lambda d: d.pop("title"),
        lambda d: d.pop("system"),
        lambda d: d["system"].update(atoms=[]),
        lambda d: d["system"]["atoms"][0].update(position=[0.0, 0.0]),
        lambda d: d["system"]["atoms"][0].update(mass=0.0),
        lambda d: d["system"]["atoms"][0].update(sigma=-1.0),
        lambda d: d["system"].update(box=-1.0),
        lambda d: d["system"].update(bonds=[{"i": 0, "j": 5, "k": 1.0, "r0": 0.1}]),
        lambda d: d["system"].update(bonds=[{"i": 0, "j": 0, "k": 1.0, "r0": 0.1}]),
        lambda d: d["system"].update(bonds=[{"i": 0, "j": 1, "k": -1.0, "r0": 0.1}]),
        lambda d: d["system"].update(bonds=[{"i": 0, "j": 1, "k": 1.0, "r0": 0.0}]),
        lambda d: d["system"].update(
            atoms=_dst_atoms(3),
            angles=[{"i": 0, "j": 1, "k": 0, "k_theta": 1.0, "theta0": 1.9}],
        ),
        lambda d: d["system"].update(
            atoms=_dst_atoms(3),
            angles=[{"i": 0, "j": 1, "k": 2, "k_theta": 1.0, "theta0": 109.5}],
        ),
        lambda d: d["system"].update(
            atoms=_dst_atoms(4),
            dihedrals=[{"i": 0, "j": 1, "k": 2, "l": 3, "k_phi": 1.0, "n": 0, "delta": 0.0}],
        ),
        lambda d: d["system"].update(
            atoms=_dst_atoms(4),
            dihedrals=[{"i": 0, "j": 1, "k": 2, "l": 3, "k_phi": 1.0, "n": 1.5, "delta": 0.0}],
        ),
        lambda d: d["system"].update(
            atoms=_dst_atoms(4),
            impropers=[{"i": 0, "j": 1, "k": 2, "l": 3, "k_improper": 1.0, "chi0": 100.0}],
        ),
        lambda d: d["nonbonded"].update(use_neighbor_list=True, cutoff=None),
        lambda d: d["nonbonded"].update(cutoff=0.0),
        lambda d: d["nonbonded"].update(cutoff=1.3) if d["system"].update(box=2.5) is None else None,
        lambda d: d["nonbonded"].update(cutoff=0.5, rlist=0.4),
        lambda d: d["nonbonded"].update(cutoff=0.5, rlist=1.3) if d["system"].update(box=2.5) is None else None,
        lambda d: d["nonbonded"].update(neighbor_rebuild=0),
        lambda d: d["run"].update(steps=0),
        lambda d: d["run"].update(seed=-1),
        lambda d: d["run"].update(ensemble="XYZ"),
        lambda d: d["run"].update(dt=-0.001),
        lambda d: d["run"].update(sample_stride=0),
        lambda d: d["run"].update(frame_stride=0),
        lambda d: d["run"].update(thermostat={"target_temperature": 0.0, "tau": 0.1}),
        lambda d: d["run"].update(thermostat={"target_temperature": 300.0, "tau": 0.0}),
        lambda d: d["system"].update(box=None)
        or d["run"].update(barostat={"target_pressure": 1.0, "tau": 1.0, "beta": 5e-4}),
        lambda d: d["system"].update(box=None)
        or d["run"].update(
            ensemble="NPT",
            barostat={"target_pressure": 1.0, "tau": 1.0, "beta": 5e-4},
        ),
        lambda d: d.update(
            parameters=[
                {"key": "k", "path": "system.nope", "label": "k", "unit": "x", "value": 1.0}
            ]
        ),
        lambda d: d.update(
            parameters=[
                {"key": "k", "path": "system.bonds.0.k", "label": "k", "unit": "x", "value": 1.0}
            ]
        ),
        lambda d: d.update(
            parameters=[
                {"key": "k", "path": "system.bonds.0.k", "label": "k", "unit": "x", "value": 2.0}
            ]
        ),
        lambda d: d.update(
            parameters=[
                {"key": "k", "path": "system.bonds.0.k", "label": "k", "unit": "x", "value": 1.0},
                {"key": "k", "path": "system.bonds.0.k", "label": "k2", "unit": "x", "value": 1000.0},
            ]
        ),
        lambda d: d.update(checks=[{"label": "bad", "kind": "unknown_kind"}]),
        lambda d: d.update(checks=[{"label": "bad", "kind": "energy_drift_percent"}]),
        lambda d: d.update(checks=[{"label": "bad", "kind": "observable_mean", "key": "temperature"}]),
        lambda d: d.update(observables=[{"key": "energy.total", "label": "x", "unit": "kJ", "group": "energy", "color": "not-a-color"}]),
    ],
)
def test_scenario_validation_rejects_invalid_definitions(mutate):
    data = _scenario_data(
        atoms=[
            _atom("C", position=(0, 0, 0)),
            _atom("O", position=(0.12, 0, 0)),
        ],
        box=2.5,
        bonds=[{"i": 0, "j": 1, "k": 1000.0, "r0": 0.12}],
        parameters=[
            {
                "key": "bond_k",
                "path": "system.bonds.0.k",
                "label": "k",
                "unit": "kJ/(mol·nm²)",
                "value": 1000.0,
            }
        ],
    )
    # make a fresh deep copy for each mutation
    mutated = copy.deepcopy(data)
    mutate(mutated)
    with pytest.raises(ScenarioError):
        Scenario.from_dict(mutated)


def _dst_atoms(count: int) -> list[dict]:
    positions = [(i * 0.12, 0.0, 0.0) for i in range(count)]
    return [_atom("C", position=pos) for pos in positions]


def test_scenario_override_semantics_and_errors():
    data = _scenario_data(
        scenario_id="override_test",
        atoms=[
            _atom("C", position=(0, 0, 0), velocity=(0.1, 0.0, 0.0)),
            _atom("O", position=(0.12, 0, 0), velocity=(-0.1, 0.0, 0.0)),
        ],
        box=3.0,
        bonds=[{"i": 0, "j": 1, "k": 1000.0, "r0": 0.12}],
        nonbonded=_nonbonded(),
        run={
            "dt": 0.001,
            "steps": 5,
            "seed": 42,
            "thermostat": {"target_temperature": 300.0, "tau": 0.2},
        },
        parameters=[
            {
                "key": "bond_k",
                "path": "system.bonds.0.k",
                "label": "k",
                "unit": "kJ/(mol·nm²)",
                "value": 1000.0,
                "min": 100.0,
                "max": 5000.0,
            },
            {
                "key": "vx",
                "path": "system.atoms.0.velocity.0",
                "label": "vx",
                "unit": "nm/ps",
                "value": 0.1,
                "min": -2.0,
                "max": 2.0,
            },
            {
                "key": "target_T",
                "path": "run.thermostat.target_temperature",
                "label": "T",
                "unit": "K",
                "value": 300.0,
                "min": 150.0,
                "max": 600.0,
            },
            {
                "key": "n_mult",
                "path": "system.bonds.0.k",
                "label": "same path alt",
                "unit": "kJ/(mol·nm²)",
                "value": 1000.0,
                "min": 100.0,
                "max": 5000.0,
            },
        ],
    )
    # Remove duplicate-path parameter for this test (it is valid but redundant)
    data["parameters"] = data["parameters"][:3]
    scenario = Scenario.from_dict(data)
    original_k = scenario.config["system"]["bonds"][0]["k"]

    sim = Simulation(
        scenario,
        overrides={"bond_k": 2500, "vx": 0.5, "target_T": 350.0},
        steps=12,
        dt=0.002,
        seed=99,
    )
    assert sim.config["system"]["bonds"][0]["k"] == pytest.approx(2500.0)
    assert sim.config["system"]["atoms"][0]["velocity"][0] == pytest.approx(0.5)
    assert sim.config["run"]["thermostat"]["target_temperature"] == pytest.approx(350.0)
    assert sim.config["run"]["steps"] == 12
    assert sim.config["run"]["dt"] == pytest.approx(0.002)
    assert sim.config["run"]["seed"] == 99
    assert sim.total_steps == 12 and sim.dt == pytest.approx(0.002) and sim.seed == 99
    # the original scenario is never mutated
    assert scenario.config["system"]["bonds"][0]["k"] == pytest.approx(original_k)
    assert scenario.run["steps"] == 5
    assert sim.overrides_applied["bond_k"] == pytest.approx(2500.0)
    assert sim.overrides_applied["target_T"] == pytest.approx(350.0)
    # the override took effect in the simulation model
    assert sim.system.bonds[0].k == pytest.approx(2500.0)
    assert sim.system.particles[0].velocity[0] == pytest.approx(0.5)
    # path fallback also works
    sim_path = Simulation(scenario, overrides={"system.bonds.0.k": 2000.0})
    assert sim_path.system.bonds[0].k == pytest.approx(2000.0)
    # overrides do not leak between simulations
    sim_again = Simulation(scenario, overrides={"bond_k": 1500.0})
    assert sim_again.system.bonds[0].k == pytest.approx(1500.0)
    assert sim.system.bonds[0].k == pytest.approx(2500.0)

    # invalid overrides
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"nope": 1.0})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"bond_k": 50.0})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"bond_k": 9999.0})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"bond_k": "strong"})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"bond_k": True})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"bond_k": float("nan")})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"vx": float("inf")})
    with pytest.raises(ScenarioError):
        Simulation(scenario, overrides={"target_T": 700.0})
    with pytest.raises(ScenarioError):
        Simulation(scenario, steps=0)
    with pytest.raises(ScenarioError):
        Simulation(scenario, dt=-1.0)
    with pytest.raises(ScenarioError):
        Simulation(scenario, seed=-2)
    with pytest.raises(ScenarioError):
        scenario.resolve_config(overrides="not-a-mapping")


def test_scenario_integer_parameter_and_revalidation():
    # dihedral multiplicity n is an integer parameter; float 3.0 should coerce,
    # 2.5 must be rejected, and invalid final configs after overrides are caught.
    data = _scenario_data(
        atoms=_dst_atoms(4),
        box=3.0,
        dihedrals=[{"i": 0, "j": 1, "k": 2, "l": 3, "k_phi": 5.0, "n": 2, "delta": 0.5}],
        parameters=[
            {
                "key": "mult",
                "path": "system.dihedrals.0.n",
                "label": "n",
                "unit": "",
                "value": 2,
                "min": 1,
                "max": 6,
                "step": 1,
            }
        ],
    )
    scenario = Scenario.from_dict(data)
    config = scenario.resolve_config(overrides={"mult": 3})
    assert config["system"]["dihedrals"][0]["n"] == 3
    assert isinstance(config["system"]["dihedrals"][0]["n"], int)
    config = scenario.resolve_config(overrides={"mult": 4.0})
    assert config["system"]["dihedrals"][0]["n"] == 4
    with pytest.raises(ScenarioError):
        scenario.resolve_config(overrides={"mult": 2.5})
    with pytest.raises(ScenarioError):
        scenario.resolve_config(overrides={"mult": 7})


# ---------------------------------------------------------------------------
# Simulation pipeline: events, initial force, determinism, NVE/NVT/NPT
# ---------------------------------------------------------------------------


def _bond_scenario(**run_overrides) -> Scenario:
    data = _scenario_data(
        scenario_id="bond_synth",
        atoms=[
            _atom("C", mass=12.0, position=(0.0, 0.0, 0.0), velocity=(0.0, 0.0, 0.0)),
            _atom("O", mass=16.0, position=(0.15, 0.0, 0.0), velocity=(0.0, 0.0, 0.15)),
        ],
        bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
        run=_run(dt=0.0002, steps=1500, sample_stride=10, frame_stride=100, **run_overrides),
    )
    return Scenario.from_dict(data)


def test_velocity_verlet_uses_initial_force_exactly():
    scenario = _bond_scenario()
    sim = Simulation(scenario, steps=1)
    assert sim.system.step == 0 and sim.system.time == 0.0
    dt = sim.dt
    pos0 = np.array([p.position.copy() for p in sim.system.particles])
    vel0 = np.array([p.velocity.copy() for p in sim.system.particles])
    masses = np.array([p.mass for p in sim.system.particles])
    force0 = np.array([p.force.copy() for p in sim.system.particles])
    # initial forces were computed in __init__
    expected0_system = _system_with_positions(sim.system, pos0)
    ForceField([BondTerm()]).evaluate(expected0_system)
    assert np.allclose(
        force0, np.array([p.force for p in expected0_system.particles])
    )
    assert np.linalg.norm(force0[0]) > 0.0

    events = sim.step()
    stages = [event["stage"] for event in events]
    assert stages == ["half_kick_1", "drift", "force_eval", "half_kick_2"]
    assert all(event["event"] == "stage" and event["step"] == 1 for event in events)
    json.dumps(events)

    v_half = vel0 + 0.5 * dt * force0 / masses[:, None]
    r1_expected = pos0 + dt * v_half
    assert np.allclose(
        np.array([p.position for p in sim.system.particles]), r1_expected, rtol=1e-12
    )
    expected1_system = _system_with_positions(sim.system, r1_expected)
    ForceField([BondTerm()]).evaluate(expected1_system)
    expected_f1 = np.array([p.force for p in expected1_system.particles])
    v1_expected = v_half + 0.5 * dt * expected_f1 / masses[:, None]
    assert np.allclose(
        np.array([p.velocity for p in sim.system.particles]), v1_expected, rtol=1e-12
    )
    # force_final stored in the system is the force at the new positions
    assert np.allclose(np.array([p.force for p in sim.system.particles]), expected_f1)
    assert sim.system.step == 1 and sim.system.time == pytest.approx(dt)
    # a zero initial force would give a clearly different result
    assert not np.allclose(
        np.array([p.position for p in sim.system.particles]), pos0 + dt * vel0
    )


def test_energy_conservation_nve_and_events_json():
    scenario = _bond_scenario()
    runner = ScenarioRunner(scenario)
    initial_energy = runner.samples[0]["energy"]["total"]
    # potential at t=0: 0.5 * 300000 * (0.15-0.12)^2
    assert runner.samples[0]["energy"]["potential"] == pytest.approx(135.0)
    # kinetic at t=0: 0.5 * 16.0 * 0.15^2
    assert runner.samples[0]["energy"]["kinetic"] == pytest.approx(0.18)
    assert initial_energy == pytest.approx(135.18)
    while not runner.finished:
        outcome = runner.step_once()
        assert isinstance(outcome, StepOutcome)
        json.dumps(outcome.events)
    summary = runner.summary()
    assert summary["energy_initial"] == pytest.approx(initial_energy)
    assert summary["energy_drift_percent"] < 1.0
    assert summary["temperature_mean"] > 0.0
    assert runner.samples[-1]["structure"]["bond_0_1"] > 0.0
    assert not runner.finished or runner.step == runner.total_steps == 1500


def test_simulation_determinism_and_initial_temperature_override(tmp_path):
    data = _scenario_data(
        scenario_id="det_test",
        atoms=[
            _atom("Ar", mass=39.95, position=(0.5, 0.5, 0.5), sigma=0.34, epsilon=0.98),
            _atom("Ar", mass=39.95, position=(1.1, 0.5, 0.5), sigma=0.34, epsilon=0.98),
            _atom("Ar", mass=39.95, position=(0.8, 1.1, 0.5), sigma=0.34, epsilon=0.98),
        ],
        box=2.0,
        nonbonded=_nonbonded(lj=True, cutoff=0.8, rlist=0.85, neighbor_rebuild=2, use_neighbor_list=True),
        run=_run(dt=0.001, steps=4, seed=5, initial_temperature=300.0, sample_stride=1, frame_stride=2),
    )
    scenario = Scenario.from_dict(data)
    runner_a = ScenarioRunner(scenario)
    runner_b = ScenarioRunner(scenario)
    assert runner_a.samples[0] == runner_b.samples[0]
    while not runner_a.finished:
        runner_a.step_once()
    while not runner_b.finished:
        runner_b.step_once()
    assert runner_a.samples == runner_b.samples
    assert runner_a.frames == runner_b.frames
    # initial_temperature supersedes JSON velocities and is seeded deterministically
    sim_preset = Simulation(scenario, steps=1, seed=9)
    sim_reset = Simulation(scenario, steps=1, seed=9)
    assert np.allclose(
        [p.velocity for p in sim_preset.system.particles],
        [p.velocity for p in sim_reset.system.particles],
    )
    # seed override changes the generated velocities
    sim_other = Simulation(scenario, steps=1, seed=10)
    assert not np.allclose(
        [p.velocity for p in sim_preset.system.particles],
        [p.velocity for p in sim_other.system.particles],
    )
    # without initial_temperature, JSON velocities are preserved
    data_explicit = copy.deepcopy(data)
    data_explicit["run"]["initial_temperature"] = None
    data_explicit["system"]["atoms"][0]["velocity"] = [0.1, 0.2, 0.3]
    sim_explicit = Simulation(Scenario.from_dict(data_explicit), steps=1)
    assert np.allclose(sim_explicit.system.particles[0].velocity, [0.1, 0.2, 0.3])


def test_pipeline_stage_events_neighbor_schedule_thermostat_barostat():
    data = _scenario_data(
        scenario_id="lj_liquid_small",
        atoms=[
            _atom("Ar", mass=39.95, position=pos, sigma=0.34, epsilon=0.98)
            for pos in [
                (0.3, 0.3, 0.3),
                (0.7, 0.3, 0.3),
                (0.3, 0.7, 0.3),
                (0.7, 0.7, 0.3),
                (0.3, 0.3, 0.7),
                (0.7, 0.3, 0.7),
                (0.3, 0.7, 0.7),
                (0.7, 0.7, 0.7),
            ]
        ],
        box=1.2,
        nonbonded=_nonbonded(
            lj=True, cutoff=0.5, rlist=0.55, neighbor_rebuild=3, use_neighbor_list=True
        ),
        run=_run(
            dt=0.002,
            steps=6,
            seed=11,
            ensemble="NPT",
            initial_temperature=400.0,
            sample_stride=1,
            frame_stride=2,
            thermostat={"target_temperature": 200.0, "tau": 0.1},
            barostat={"target_pressure": 1.0, "tau": 0.5, "beta": 5e-4},
        ),
    )
    scenario = Scenario.from_dict(data)
    assert scenario.run["ensemble"] == "NPT"
    sim = Simulation(scenario)
    assert len(sim.system.pairs) > 0
    initial_pairs = list(sim.system.pairs)
    all_events = []
    for step_number in range(1, 7):
        events = sim.step()
        all_events.append(events)
        json.dumps(events)
        stages = [event["stage"] for event in events]
        if step_number in (1, 4):
            assert stages == [
                "neighbor_list",
                "half_kick_1",
                "drift",
                "force_eval",
                "half_kick_2",
                "thermostat",
                "barostat",
            ]
            nl = events[0]
            assert nl["event"] == "stage" and nl["step"] == step_number
            assert nl["mode"] == "verlet"
            assert nl["pairs"] == len(sim.system.pairs)
            if step_number == 1:
                assert nl["pairs"] == len(initial_pairs)
                assert nl["pairs"] == len(build_verlet_list(sim.system, 0.5, 0.55))
        else:
            assert stages == [
                "half_kick_1",
                "drift",
                "force_eval",
                "half_kick_2",
                "thermostat",
                "barostat",
            ]
            assert all("neighbor_list" not in event["stage"] for event in events)
        force_ev = next(e for e in events if e["stage"] == "force_eval")
        assert set(force_ev["term_energies"]) == {"lj"}
        assert "virial" in force_ev and "total_energy" in force_ev
        therm_ev = next(e for e in events if e["stage"] == "thermostat")
        assert therm_ev["lambda"] > 0.0
        assert therm_ev["temperature_before"] >= 0.0
        assert therm_ev["temperature_after"] == pytest.approx(
            therm_ev["temperature_before"] * therm_ev["lambda"] ** 2, rel=1e-9
        )
        baro_ev = next(e for e in events if e["stage"] == "barostat")
        assert 0.99 <= baro_ev["mu"] <= 1.01
        assert baro_ev["box_after"] == pytest.approx(
            baro_ev["box_before"] * baro_ev["mu"], rel=1e-12
        )
        assert 0.99 <= baro_ev["box_after"] / baro_ev["box_before"] <= 1.01
        assert any(s["stage"] == "barostat" and s["mu"] != 1.0 for s in events)
        # coordinates are wrapped into the current periodic box
        for particle in sim.system.particles:
            assert np.all(particle.position >= -1e-12)
            assert np.all(particle.position < sim.system.box + 1e-12)
    # step counter/time increments
    assert sim.system.step == 6
    assert sim.system.time == pytest.approx(6 * 0.002)
    snap = sim.sample()
    assert snap["step"] == 6
    assert snap["structure"]["box_length"] == pytest.approx(sim.system.box)
    assert snap["pressure"] is not None
    # NVT-style run includes thermostat but no barostat, and temperature moves toward target
    data_nvt = copy.deepcopy(data)
    data_nvt["id"] = "nvt_small"
    data_nvt["run"]["barostat"] = None
    data_nvt["run"]["ensemble"] = "NVT"
    data_nvt["run"]["steps"] = 300
    data_nvt["run"]["thermostat"] = {"target_temperature": 200.0, "tau": 0.05}
    sim_nvt = Simulation(Scenario.from_dict(data_nvt))
    t_start = temperature(sim_nvt.system)
    nvt_temperatures = []
    for _ in range(300):
        events = sim_nvt.step()
        assert "thermostat" in [e["stage"] for e in events]
        assert "barostat" not in [e["stage"] for e in events]
        nvt_temperatures.append(temperature(sim_nvt.system))
    assert t_start > 240.0
    assert abs(float(np.mean(nvt_temperatures[-50:])) - 200.0) < 10.0
    assert sim_nvt.system.box == pytest.approx(1.2)

    # use_neighbor_list=false emits a single all_pairs event at step 1
    data_all = copy.deepcopy(data)
    data_all["id"] = "all_pairs_small"
    data_all["nonbonded"] = _nonbonded(
        lj=True, cutoff=0.5, neighbor_rebuild=3, use_neighbor_list=False
    )
    data_all["run"]["barostat"] = None
    data_all["run"]["thermostat"] = None
    data_all["run"]["ensemble"] = "NVE"
    data_all["run"]["steps"] = 3
    sim_all = Simulation(Scenario.from_dict(data_all))
    step1 = sim_all.step()
    assert step1[0]["stage"] == "neighbor_list"
    assert step1[0]["mode"] == "all_pairs"
    step2 = sim_all.step()
    assert "neighbor_list" not in [e["stage"] for e in step2]


# ---------------------------------------------------------------------------
# ScenarioRunner sampling, frames, summaries, run directory, snapshot/restore
# ---------------------------------------------------------------------------


def test_scenario_runner_sampling_frames_summary_and_cancel():
    scenario = Scenario.from_dict(
        _scenario_data(
            scenario_id="runner_test",
            atoms=[
                _atom("C", position=(0, 0, 0)),
                _atom("O", position=(0.15, 0, 0), velocity=(0.0, 0.0, 0.15)),
            ],
            bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
            run=_run(dt=0.0002, steps=20, sample_stride=5, frame_stride=10),
            checks=[
                {"label": "energy", "kind": "energy_drift_percent", "max": 5.0},
                {
                    "label": "bond length",
                    "kind": "observable_mean",
                    "key": "structure.bond_0_1",
                    "min": 0.10,
                    "max": 0.20,
                },
                {
                    "label": "temperature positive",
                    "kind": "observable_mean",
                    "key": "temperature",
                    "min": 0.0,
                },
            ],
        )
    )
    runner = ScenarioRunner(scenario)
    assert runner.total_steps == 20
    assert runner.step == 0 and not runner.finished
    assert len(runner.samples) == 1 and runner.samples[0]["step"] == 0
    assert len(runner.frames) == 1 and "frame step 0" in runner.frames[0]
    assert isinstance(runner.simulation, Simulation)

    sampled_steps = []
    framed_steps = []
    while not runner.finished:
        outcome = runner.step_once()
        assert isinstance(outcome, StepOutcome)
        if outcome.sampled:
            sampled_steps.append(runner.samples[-1]["step"])
        if outcome.framed:
            framed_steps.append(runner.step)
    assert sampled_steps == [5, 10, 15, 20]
    assert framed_steps == [10, 20]
    assert [s["step"] for s in runner.samples] == [0, 5, 10, 15, 20]
    assert len(runner.frames) == 3
    assert runner.finished and runner.step == 20
    # calling step_once after finishing is a no-op
    noop = runner.step_once()
    assert noop.events == [] and not noop.sampled and not noop.framed
    assert runner.step == 20

    summary = runner.summary()
    assert set(summary.keys()) == {
        "energy_initial",
        "energy_final",
        "energy_scale",
        "energy_drift_percent",
        "temperature_mean",
        "temperature_final",
        "box_initial",
        "box_final",
        "ensemble",
        "checks",
    }
    assert summary["box_initial"] is None and summary["box_final"] is None
    assert summary["energy_initial"] == pytest.approx(runner.samples[0]["energy"]["total"])
    assert summary["energy_final"] == pytest.approx(runner.samples[-1]["energy"]["total"])
    first = runner.samples[0]
    expected_scale = max(
        abs(summary["energy_initial"]),
        first["energy"]["kinetic"],
        sum(abs(v) for v in first["energy"]["terms"].values()),
        1.0,
    )
    assert summary["energy_scale"] == pytest.approx(expected_scale)
    assert summary["ensemble"] == "NVE"
    assert summary["energy_drift_percent"] == pytest.approx(
        abs(summary["energy_final"] - summary["energy_initial"])
        / expected_scale
        * 100.0
    )
    expected_temp_mean = float(
        np.mean([sample["temperature"] for sample in runner.samples])
    )
    assert summary["temperature_mean"] == pytest.approx(expected_temp_mean)
    assert summary["temperature_final"] == pytest.approx(
        runner.samples[-1]["temperature"]
    )
    assert [c["label"] for c in summary["checks"]] == [
        "energy",
        "bond length",
        "temperature positive",
    ]
    assert all(c["passed"] for c in summary["checks"])
    json.dumps(summary)
    for check in summary["checks"]:
        assert set(check.keys()) >= {"label", "passed", "value", "description"}

    # run() with callbacks and cancel
    runner2 = ScenarioRunner(scenario)
    events_seen = []
    samples_seen = []
    frames_seen = []
    result = runner2.run(
        on_event=events_seen.append,
        on_sample=samples_seen.append,
        on_frame=frames_seen.append,
        cancel=lambda: runner2.step >= 7,
    )
    assert runner2.step == 7 and not runner2.finished
    assert result["checks"] == runner2.summary()["checks"]
    assert len(samples_seen) == 1  # step 5 only
    assert len(frames_seen) == 0
    assert any(e["stage"] == "force_eval" for e in events_seen)
    assert len(events_seen) == 7 * 4  # 4 stages per step for bond-only NVE

    runner3 = ScenarioRunner(scenario)
    summary3 = runner3.run()
    assert runner3.finished
    assert summary3 == runner3.summary()
    assert summary3["energy_drift_percent"] < 1.0


def test_scenario_runner_failing_check_and_missing_observable():
    scenario = Scenario.from_dict(
        _scenario_data(
            scenario_id="fail_check",
            atoms=[
                _atom("C", position=(0, 0, 0)),
                _atom("O", position=(0.15, 0, 0), velocity=(0.0, 0.0, 0.15)),
            ],
            bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
            run=_run(dt=0.0002, steps=10, sample_stride=1, frame_stride=5),
            checks=[
                {"label": "impossible", "kind": "observable_mean", "key": "temperature", "max": -1.0},
                {
                    "label": "missing key",
                    "kind": "observable_mean",
                    "key": "structure.nope",
                    "min": 0.0,
                    "max": 1.0,
                },
            ],
        )
    )
    runner = ScenarioRunner(scenario)
    summary = runner.run()
    assert not summary["checks"][0]["passed"]
    assert not summary["checks"][1]["passed"]
    assert summary["checks"][1]["value"] is None


def test_scenario_runner_write_run_dir_and_pdb_split(tmp_path):
    scenario = Scenario.from_dict(
        _scenario_data(
            scenario_id="write_test",
            atoms=[
                _atom("C", position=(0, 0, 0)),
                _atom("O", position=(0.15, 0, 0), velocity=(0.0, 0.0, 0.15)),
            ],
            bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
            run=_run(dt=0.0002, steps=20, sample_stride=5, frame_stride=10),
            checks=[{"label": "energy", "kind": "energy_drift_percent", "max": 5.0}],
        )
    )
    runner = ScenarioRunner(scenario)
    runner.run()
    out = tmp_path / "run_dir"
    returned = runner.write_run_dir(
        out,
        status="finished",
        started_at="2026-01-02T03:04:05+08:00",
        log_lines=["line one", "line two"],
        run_id="custom-run-id",
    )
    assert returned == out
    for name in ("run.json", "trajectory.pdb", "observables.json", "run.log"):
        assert (out / name).is_file()
    run_data = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run_data["run_id"] == "custom-run-id"
    assert run_data["scenario_id"] == "write_test"
    assert run_data["title"] == "Synthetic Scenario"
    assert run_data["status"] == "finished"
    assert run_data["started_at"] == "2026-01-02T03:04:05+08:00"
    assert run_data["steps"] == 20 and run_data["total_steps"] == 20
    assert run_data["completed_steps"] == 20
    assert run_data["dt"] == pytest.approx(0.0002)
    assert run_data["seed"] == 42
    assert run_data["ensemble"] == "NVE"
    assert run_data["summary"] == runner.summary()
    assert run_data["checks"] == runner.summary()["checks"]
    assert run_data["n_samples"] == len(runner.samples)
    assert run_data["n_frames"] == len(runner.frames)
    assert run_data["scenario"]["id"] == "write_test"
    assert "trajectory" in run_data["files"]

    traj = (out / "trajectory.pdb").read_text(encoding="utf-8")
    assert traj == "".join(runner.frames)
    assert traj.count("MODEL") == len(runner.frames) == 3
    assert traj.count("ENDMDL") == 3
    assert "CONECT    1    2" in traj
    assert (out / "run.log").read_text(encoding="utf-8") == "line one\nline two\n"
    observables = json.loads((out / "observables.json").read_text(encoding="utf-8"))
    assert observables == runner.samples

    # default log lines and run_id derived from the directory name
    out2 = tmp_path / "auto_run_id"
    runner.write_run_dir(out2, status="cancelled")
    run_data2 = json.loads((out2 / "run.json").read_text(encoding="utf-8"))
    assert run_data2["run_id"] == "auto_run_id"
    assert run_data2["status"] == "cancelled"
    log2 = (out2 / "run.log").read_text(encoding="utf-8")
    assert "scenario=write_test" in log2
    assert "status=cancelled" in log2
    assert "check" in log2


def test_simulation_snapshot_restore_exact_continuation():
    scenario = Scenario.from_dict(
        _scenario_data(
            scenario_id="restore_test",
            atoms=[
                _atom("C", position=(0, 0, 0), velocity=(0.0, 0.0, 0.0)),
                _atom("O", position=(0.15, 0, 0), velocity=(0.05, 0.0, 0.1)),
                _atom("H", position=(0.25, 0.12, 0.05), velocity=(-0.02, 0.03, 0.0)),
            ],
            bonds=[
                {"i": 0, "j": 1, "k": 300000.0, "r0": 0.12},
                {"i": 1, "j": 2, "k": 100000.0, "r0": 0.10},
            ],
            angles=[
                {"i": 0, "j": 1, "k": 2, "k_theta": 400.0, "theta0": 1.9},
            ],
            run=_run(dt=0.0002, steps=30, sample_stride=1, frame_stride=10),
        )
    )
    sim = Simulation(scenario)
    for _ in range(10):
        sim.step()
    checkpoint = sim.snapshot_state()
    checkpoint_sample = sim.sample()
    checkpoint_pdb = sim.frame_pdb()
    assert checkpoint["system"]["step"] == 10
    # mutate state by running further
    later_samples = []
    for _ in range(10):
        sim.step()
        later_samples.append(sim.sample())
    sim.restore_state(copy.deepcopy(checkpoint))
    assert sim.system.step == 10
    assert sim.sample() == checkpoint_sample
    assert sim.frame_pdb() == checkpoint_pdb
    # restored continuation reproduces the same samples exactly
    repeated = []
    for _ in range(10):
        sim.step()
        repeated.append(sim.sample())
    assert repeated == later_samples
    # restoring another snapshot again works
    sim.restore_state(checkpoint)
    assert sim.system.step == 10
    assert sim.sample() == checkpoint_sample
    with pytest.raises(ValueError):
        sim.restore_state({"not": "a state"})
    with pytest.raises(ValueError):
        sim.restore_state("bad state")  # type: ignore[arg-type]


def test_simulation_box_wrapping_and_run_dir_box_length(tmp_path):
    data = _scenario_data(
        scenario_id="box_wrap",
        atoms=[
            _atom("Ar", mass=39.95, position=(0.05, 0.05, 0.05), velocity=(-0.6, 0.0, 0.0), sigma=0.34, epsilon=0.98),
            _atom("Ar", mass=39.95, position=(1.95, 1.95, 1.95), velocity=(0.5, 0.0, 0.0), sigma=0.34, epsilon=0.98),
        ],
        box=2.0,
        nonbonded=_nonbonded(lj=True, cutoff=0.8, rlist=0.85, neighbor_rebuild=1, use_neighbor_list=True),
        run=_run(dt=0.001, steps=10, sample_stride=1, frame_stride=5, initial_temperature=None),
    )
    runner = ScenarioRunner(Scenario.from_dict(data))
    summary = runner.run()
    assert summary["box_initial"] == pytest.approx(2.0)
    assert summary["box_final"] == pytest.approx(2.0)
    assert runner.samples[-1]["structure"]["box_length"] == pytest.approx(2.0)
    for particle in runner.simulation.system.particles:
        assert np.all(particle.position >= 0.0) and np.all(particle.position < 2.0)
    for frame in runner.frames:
        assert "CRYST1" in frame
        assert "ENDMDL" in frame
    out = tmp_path / "wrap_run"
    runner.write_run_dir(out)
    run_data = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run_data["summary"]["box_initial"] == pytest.approx(2.0)
    assert run_data["summary"]["box_final"] == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# Registry and validation with synthetic content directories
# ---------------------------------------------------------------------------


def _synthetic_content_root(tmp_path: Path, name: str = "content_a") -> tuple[Path, Path]:
    root = tmp_path / name
    bond_atoms = [
        _atom("C", position=(0, 0, 0)),
        _atom("O", position=(0.15, 0, 0), velocity=(0.0, 0.0, 0.15)),
    ]
    first = _scenario_data(
        scenario_id="synth_alpha",
        title="Alpha",
        atoms=bond_atoms,
        bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
        run=_run(dt=0.0002, steps=20, sample_stride=10, frame_stride=10),
        parameters=[
            {
                "key": "bond_k",
                "path": "system.bonds.0.k",
                "label": "k",
                "unit": "kJ/(mol·nm²)",
                "value": 300000.0,
                "min": 50000.0,
                "max": 600000.0,
                "step": 10000.0,
            }
        ],
        observables=[
            {"key": "energy.total", "label": "E", "unit": "kJ/mol", "group": "energy", "color": "#334155"},
            {"key": "structure.bond_0_1", "label": "r", "unit": "nm", "group": "structure", "color": "#7c3aed"},
        ],
        checks=[{"label": "energy conserved", "kind": "energy_drift_percent", "max": 5.0}],
        order=20,
    )
    second = _scenario_data(
        scenario_id="synth_beta",
        title="Beta",
        atoms=[_atom("A", position=(0, 0, 0), velocity=(0.5, 0.0, 0.0))],
        run=_run(dt=0.002, steps=10, sample_stride=5, frame_stride=5),
        observables=[
            {"key": "energy.kinetic", "label": "KE", "unit": "kJ/mol", "group": "energy", "color": "#d97706"},
        ],
        checks=[],
        order=10,
    )
    _write_lesson(root, "synth_alpha", first, _lesson_data("synth_alpha", order=20, title="Alpha"))
    _write_lesson(root, "synth_beta", second, _lesson_data("synth_beta", order=10, title="Beta"))
    return root, Path(first["id"])


def test_registry_lists_loads_merges_and_overrides(tmp_path):
    root, _ = _synthetic_content_root(tmp_path)

    builtin = builtin_content_dir()
    assert builtin.is_dir() and builtin.name == "content"
    dirs = content_dirs([root])
    assert dirs[0] == builtin.resolve()
    assert root.resolve() in dirs
    assert content_dirs(root) == content_dirs([root])
    assert content_dirs(None)[0] == builtin.resolve()

    scenarios = list_scenarios(extra_content_dirs=[root])
    ids = [scenario.id for scenario in scenarios]
    assert "synth_alpha" in ids and "synth_beta" in ids
    # sorted by (order, id) across all content
    keys = [(scenario.order, scenario.id) for scenario in scenarios]
    assert keys == sorted(keys)
    assert ids.index("synth_beta") < ids.index("synth_alpha")
    assert all(isinstance(s, Scenario) for s in scenarios)

    alpha = load_scenario("synth_alpha", extra_content_dirs=[root])
    assert alpha.title == "Alpha"
    assert alpha.parameters[0]["key"] == "bond_k"
    beta = load_scenario("synth_beta", extra_content_dirs=[root])
    assert beta.run["ensemble"] == "NVE"
    with pytest.raises(KeyError):
        load_scenario("does_not_exist", extra_content_dirs=[root])
    with pytest.raises(FileNotFoundError):
        list_scenarios(extra_content_dirs=[tmp_path / "missing_root"])

    lessons = list_lessons(extra_content_dirs=[root])
    lesson_ids = [item["id"] for item in lessons]
    assert "synth_alpha" in lesson_ids and "synth_beta" in lesson_ids
    assert lesson_ids.index("synth_beta") < lesson_ids.index("synth_alpha")
    lesson_a = load_lesson("synth_alpha", extra_content_dirs=[root])
    assert lesson_a["id"] == "synth_alpha"
    assert lesson_a["subtitle"] == "synthetic subtitle"
    assert lesson_a["sections"] == _lesson_data("synth_alpha")["sections"]
    assert lesson_a["questions"] == ["Question 1?", "Question 2?"]
    # merged scenario metadata
    assert lesson_a["difficulty"] == 1
    assert lesson_a["run"]["steps"] == 20
    assert lesson_a["steps"] == 20
    assert lesson_a["dt"] == pytest.approx(0.0002)
    assert lesson_a["ensemble"] == "NVE"
    assert lesson_a["parameters"][0]["key"] == "bond_k"
    assert any(o["key"] == "structure.bond_0_1" for o in lesson_a["observables"])
    assert lesson_a["checks"][0]["kind"] == "energy_drift_percent"
    json.dumps(lesson_a, ensure_ascii=False)
    with pytest.raises(KeyError):
        load_lesson("does_not_exist", extra_content_dirs=[root])

    # later extra content roots override earlier ones
    root_b = tmp_path / "content_b"
    override_data = _scenario_data(scenario_id="synth_override", title="From A", order=5)
    _write_lesson(root_b, "synth_override", override_data, _lesson_data("synth_override", order=5, title="From A"))
    root_c = tmp_path / "content_c"
    override_data_c = _scenario_data(scenario_id="synth_override", title="From C", order=5)
    _write_lesson(root_c, "synth_override", override_data_c, _lesson_data("synth_override", order=5, title="From C"))
    assert load_scenario("synth_override", extra_content_dirs=[root_b, root_c]).title == "From C"
    assert load_scenario("synth_override", extra_content_dirs=[root_c, root_b]).title == "From A"
    assert load_lesson("synth_override", extra_content_dirs=[root_b, root_c])["title"] == "From C"


def test_validate_content_synthetic_ok_warnings_errors_and_targets(tmp_path):
    root, _ = _synthetic_content_root(tmp_path)
    result = validate_content(root)
    assert isinstance(result, ValidationResult)
    assert result.ok and not result.errors and not result.warnings
    assert result.checked_scenarios == 2 and result.checked_lessons == 2

    # single lesson directory target
    single = validate_content(root / "lessons" / "synth_alpha")
    assert single.ok and single.checked_scenarios == 1 and single.checked_lessons == 1

    # single scenario file target (valid even without sibling lesson)
    only_dir = tmp_path / "standalone"
    only_dir.mkdir()
    (only_dir / "scenario.json").write_text(
        json.dumps(_scenario_data(scenario_id="standalone")), encoding="utf-8"
    )
    file_result = validate_content(only_dir / "scenario.json")
    assert file_result.ok and file_result.checked_scenarios == 1 and file_result.checked_lessons == 0

    # unknown observable warning (does not fail validation)
    warn_root = tmp_path / "warn_content"
    warn_data = _scenario_data(
        scenario_id="warn_scenario",
        observables=[
            {"key": "energy.total", "label": "E", "unit": "kJ/mol", "group": "energy", "color": "#334155"},
            {"key": "structure.missing_key", "label": "missing", "unit": "", "group": "structure", "color": "#7c3aed"},
        ],
    )
    _write_lesson(warn_root, "warn_scenario", warn_data, _lesson_data("warn_scenario"))
    warn_result = validate_content(warn_root)
    assert warn_result.ok and not warn_result.errors
    assert any("structure.missing_key" in warning for warning in warn_result.warnings)

    # unknown observable referenced by a check is an error
    check_root = tmp_path / "check_content"
    check_data = _scenario_data(
        scenario_id="bad_check",
        checks=[
            {
                "label": "bad key",
                "kind": "observable_mean",
                "key": "temperature_missing",
                "min": 0.0,
                "max": 1.0,
            }
        ],
    )
    _write_lesson(check_root, "bad_check", check_data, _lesson_data("bad_check"))
    check_result = validate_content(check_root)
    assert not check_result.ok
    assert any("temperature_missing" in error for error in check_result.errors)

    # bad topology index in scenario.json
    idx_root = tmp_path / "index_content"
    bad_scenario = _scenario_data(
        scenario_id="bad_index",
        atoms=[_atom("C"), _atom("O", position=(0.12, 0, 0))],
        bonds=[{"i": 0, "j": 9, "k": 1000.0, "r0": 0.12}],
    )
    _write_lesson(idx_root, "bad_index", bad_scenario, _lesson_data("bad_index"))
    idx_result = validate_content(idx_root)
    assert not idx_result.ok
    assert any("out of range" in error for error in idx_result.errors)

    # missing lesson.json
    miss_lesson_root = tmp_path / "missing_lesson"
    _write_lesson(
        miss_lesson_root,
        "no_lesson",
        _scenario_data(scenario_id="no_lesson"),
        write_lesson=False,
    )
    miss_result = validate_content(miss_lesson_root)
    assert not miss_result.ok
    assert any("missing lesson.json" in error for error in miss_result.errors)

    # missing scenario.json
    miss_scen_root = tmp_path / "missing_scenario"
    _write_lesson(
        miss_scen_root,
        "no_scenario",
        scenario_data=None,
        lesson_data=_lesson_data("no_scenario"),
        write_scenario=False,
    )
    miss_s_result = validate_content(miss_scen_root)
    assert not miss_s_result.ok
    assert any("missing scenario.json" in error for error in miss_s_result.errors)

    # missing required lesson field + id mismatch
    bad_lesson_root = tmp_path / "bad_lesson"
    lesson_data = _lesson_data("bad_lesson")
    lesson_data.pop("questions")
    lesson_data["id"] = "wrong_id"
    _write_lesson(
        bad_lesson_root,
        "bad_lesson",
        _scenario_data(scenario_id="bad_lesson"),
        lesson_data,
    )
    bad_lesson_result = validate_content(bad_lesson_root)
    assert not bad_lesson_result.ok
    assert any("questions" in error for error in bad_lesson_result.errors)
    assert any("does not match directory name" in error for error in bad_lesson_result.errors)

    # invalid scenario id vs directory and bad JSON
    mismatch_root = tmp_path / "mismatch"
    _write_lesson(
        mismatch_root,
        "dir_name",
        _scenario_data(scenario_id="other_id"),
        _lesson_data("other_id"),
    )
    mismatch_result = validate_content(mismatch_root)
    assert not mismatch_result.ok
    assert any("does not match directory name" in error for error in mismatch_result.errors)

    bad_json_root = tmp_path / "bad_json"
    bad_dir = bad_json_root / "lessons" / "bad_json"
    bad_dir.mkdir(parents=True)
    (bad_dir / "scenario.json").write_text("{broken", encoding="utf-8")
    (bad_dir / "lesson.json").write_text(json.dumps(_lesson_data("bad_json")), encoding="utf-8")
    bad_json_result = validate_content(bad_json_root)
    assert not bad_json_result.ok
    assert any("invalid JSON" in error for error in bad_json_result.errors)

    # nonexistent target / empty dir / nonexistent extra root
    missing_target = validate_content(tmp_path / "nope")
    assert not missing_target.ok and missing_target.errors
    empty_target = validate_content(tmp_path)
    assert not empty_target.ok and empty_target.errors
    extra_missing = validate_content(root, extra_content_dirs=[tmp_path / "extra_missing"])
    assert not extra_missing.ok
    assert any("extra content directory not found" in error for error in extra_missing.errors)

    # extra content dirs combine with target validation
    root2 = tmp_path / "content_extra"
    _write_lesson(
        root2,
        "synth_gamma",
        _scenario_data(scenario_id="synth_gamma"),
        _lesson_data("synth_gamma"),
    )
    combined = validate_content(root, extra_content_dirs=[root2])
    assert combined.ok and combined.checked_scenarios == 3 and combined.checked_lessons == 3


# ---------------------------------------------------------------------------
# Performance: 125 Ar LJ fluid, 1000 steps
# ---------------------------------------------------------------------------


def _ar_lj_scenario() -> Scenario:
    rng = np.random.default_rng(42)
    n_grid = 5
    box = 2.5
    spacing = box / n_grid
    atoms = []
    for ix in range(n_grid):
        for iy in range(n_grid):
            for iz in range(n_grid):
                base = np.array([(ix + 0.5) * spacing, (iy + 0.5) * spacing, (iz + 0.5) * spacing])
                jitter = rng.uniform(-0.02, 0.02, size=3)
                pos = base + jitter
                atoms.append(
                    _atom("Ar", mass=39.948, charge=0.0, position=pos, sigma=0.34, epsilon=0.98)
                )
    rc = 0.85 * box / 2.0
    return Scenario.from_dict(
        _scenario_data(
            scenario_id="ar_lj_perf",
            atoms=atoms,
            box=box,
            nonbonded=_nonbonded(
                lj=True,
                coulomb=False,
                cutoff=rc,
                rlist=rc + 0.05,
                neighbor_rebuild=20,
                use_neighbor_list=True,
            ),
            run=_run(
                dt=0.002,
                steps=1000,
                seed=42,
                initial_temperature=300.0,
                sample_stride=10,
                frame_stride=50,
            ),
            observables=[
                {"key": "energy.total", "label": "E", "unit": "kJ/mol", "group": "energy", "color": "#334155"},
                {"key": "temperature", "label": "T", "unit": "K", "group": "thermo", "color": "#d97706"},
                {"key": "pressure", "label": "P", "unit": "bar", "group": "thermo", "color": "#0f766e"},
                {"key": "structure.box_length", "label": "L", "unit": "nm", "group": "structure", "color": "#7c3aed"},
            ],
            checks=[{"label": "NVE energy drift < 2%", "kind": "energy_drift_percent", "max": 2.0}],
            order=70,
        )
    )


def test_performance_125_ar_lj_nve_1000_steps():
    scenario = _ar_lj_scenario()
    assert len(scenario.config["system"]["atoms"]) == 125
    runner = ScenarioRunner(scenario)
    assert runner.samples[0]["step"] == 0
    started = time.perf_counter()
    while not runner.finished:
        runner.step_once()
    elapsed = time.perf_counter() - started
    summary = runner.summary()
    print(f"125 Ar LJ NVE 1000 steps: {elapsed:.3f} s")
    assert runner.finished and runner.step == 1000
    assert len(runner.samples) == 101
    assert len(runner.frames) == 21
    assert len(runner.simulation.system.pairs) > 0
    assert summary["energy_drift_percent"] < 2.0
    assert all(check["passed"] for check in summary["checks"])
    assert summary["box_initial"] == pytest.approx(2.5)
    assert summary["box_final"] == pytest.approx(2.5)
    # Performance target: 125 Ar x 1000 steps should finish in a few seconds.
    assert elapsed < 10.0, f"125 Ar 1000-step run too slow: {elapsed:.2f} s"


# ---------------------------------------------------------------------------
# Audit rework regression tests (H1-H3, M1-M7, L1-L4, adaptive checks)
# ---------------------------------------------------------------------------


def _synthetic_npt_scenario(
    *,
    steps: int = 30,
    barostat: dict | None = None,
    thermostat: dict | None = None,
) -> Scenario:
    """125 Ar LJ system in the strong-shrink NPT configuration used by the audit."""
    data = _ar_lj_scenario().to_dict()
    data["id"] = "synthetic_npt"
    data["run"] = dict(data["run"])
    data["run"].update(
        {
            "steps": steps,
            "sample_stride": 1,
            "frame_stride": 5,
            "ensemble": "NPT",
            "initial_temperature": 300.0,
            "thermostat": thermostat
            or {"target_temperature": 300.0, "tau": 0.2},
            "barostat": barostat
            or {"target_pressure": 500.0, "tau": 0.2, "beta": 0.002},
        }
    )
    data["parameters"] = []
    data["checks"] = []
    data["observables"] = []
    return Scenario.from_dict(data)


def test_h1_npt_barostat_reevaluates_instantaneous_forces_energy_virial():
    scenario = _synthetic_npt_scenario(steps=30)
    sim = Simulation(scenario)
    floor = sim.safe_min_box
    assert floor == pytest.approx(2.0 * (1.1125 + 0.01) + 1e-6, rel=1e-12)
    min_box = sim.system.box
    floor_events = 0
    already_floor_events = 0
    box_change_events = 0
    for _ in range(30):
        events = sim.step()
        min_box = min(min_box, sim.system.box)
        baro = next(event for event in events if event["stage"] == "barostat")
        assert (
            abs(baro["mu"] - 1.0) > 1e-5
            or baro["floor_applied"]
            or baro["already_at_floor"]
        )
        assert baro["box_after"] == pytest.approx(sim.system.box)
        assert baro["box_after"] == pytest.approx(
            baro["box_before"] * baro["mu"], rel=1e-12
        )
        assert "energy_after" in baro and "virial_after" in baro
        assert "term_energies_after" in baro and "pressure_after" in baro

        # Stored evaluation/forces must equal a fresh evaluation at the
        # post-barostat positions and box.
        stored_eval = sim._last_evaluation
        stored_forces = np.array([p.force.copy() for p in sim.system.particles])
        sys_copy = copy.deepcopy(sim.system)
        fresh_eval = sim.force_field.evaluate(sys_copy)
        fresh_forces = np.array([p.force.copy() for p in sys_copy.particles])
        assert stored_eval.total_energy == pytest.approx(
            fresh_eval.total_energy, rel=1e-12, abs=1e-12
        )
        assert stored_eval.virial == pytest.approx(
            fresh_eval.virial, rel=1e-12, abs=1e-12
        )
        assert set(stored_eval.term_energies) == set(fresh_eval.term_energies)
        for name, value in fresh_eval.term_energies.items():
            assert stored_eval.term_energies[name] == pytest.approx(
                value, rel=1e-12, abs=1e-12
            )
        assert np.allclose(stored_forces, fresh_forces, rtol=1e-12, atol=1e-12)

        snap = sim.sample()
        fresh_snap = snapshot(sys_copy, fresh_eval)
        assert snap["energy"]["potential"] == pytest.approx(fresh_eval.total_energy)
        assert snap["virial"] == pytest.approx(fresh_eval.virial)
        assert snap["pressure"] == pytest.approx(
            fresh_snap["pressure"], rel=1e-12, abs=1e-12
        )
        assert snap["structure"]["box_length"] == pytest.approx(sim.system.box)
        if "pressure_after" in baro:
            assert baro["pressure_after"] == pytest.approx(
                fresh_snap["pressure"], rel=1e-12, abs=1e-12
            )
        if baro["floor_applied"]:
            floor_events += 1
            assert baro.get("note")
            assert "clamped" in baro["note"]
            assert baro["min_box"] == pytest.approx(floor)
            assert not baro["already_at_floor"]
        if baro["already_at_floor"]:
            already_floor_events += 1
            assert not baro["floor_applied"]
            assert baro["mu"] == 1.0
            assert baro["box_after"] == pytest.approx(baro["box_before"])
            assert "already at safe minimum-image floor" in baro.get("note", "")
        box_change_events += sum(
            1
            for event in events
            if event["stage"] == "neighbor_list" and event.get("reason") == "box_change"
        )
    assert min_box >= floor - 1e-9
    assert sim.system.box >= floor - 1e-9
    assert floor_events > 0
    assert already_floor_events > 0
    assert box_change_events > 0
    for particle in sim.system.particles:
        assert np.all(particle.position >= -1e-12)
        assert np.all(particle.position < sim.system.box + 1e-12)


def test_h2_neighbor_list_displacement_rebuild_catches_entering_pair():
    data = _scenario_data(
        scenario_id="skin_probe",
        atoms=[
            _atom("Ar", 39.95, 0.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.34, 0.98),
            _atom("Ar", 39.95, 0.0, (0.6, 0.0, 0.0), (-1.0, 0.0, 0.0), 0.34, 0.98),
        ],
        nonbonded=_nonbonded(
            lj=True,
            cutoff=0.5,
            rlist=0.55,
            neighbor_rebuild=1000,
            use_neighbor_list=True,
        ),
        run=_run(
            dt=0.002,
            steps=60,
            seed=42,
            initial_temperature=None,
            sample_stride=1,
            frame_stride=10,
        ),
    )
    data_all = copy.deepcopy(data)
    data_all["nonbonded"] = _nonbonded(
        lj=True,
        cutoff=0.5,
        rlist=None,
        neighbor_rebuild=1,
        use_neighbor_list=False,
    )
    sim_nl = Simulation(Scenario.from_dict(data))
    sim_ref = Simulation(Scenario.from_dict(data_all))

    rebuild_events = []
    step_checks = {15, 25, 30, 60}
    for step in range(1, 61):
        events = sim_nl.step()
        sim_ref.step()
        rebuild_events.extend(
            event for event in events if event["stage"] == "neighbor_list"
        )
        if step in step_checks:
            f_nl = np.array([p.force for p in sim_nl.system.particles])
            f_ref = np.array([p.force for p in sim_ref.system.particles])
            assert np.allclose(f_nl, f_ref, rtol=1e-12, atol=1e-12)
            assert sim_nl._last_evaluation.total_energy == pytest.approx(
                sim_ref._last_evaluation.total_energy, rel=1e-12, abs=1e-12
            )
            if step == 15:
                assert sim_nl.system.pairs == [(0, 1)]
                assert np.linalg.norm(f_ref) == pytest.approx(0.0, abs=1e-12)
            if step in (25, 60):
                assert np.linalg.norm(f_ref) > 1.0
                assert sim_nl._last_evaluation.total_energy < 0.0
    displacement_events = [
        event
        for event in rebuild_events
        if event.get("phase") == "post_drift" and event.get("reason") == "displacement"
    ]
    assert displacement_events, "post-drift displacement rebuild was not triggered"
    assert min(event["step"] for event in displacement_events) <= 15
    assert sim_nl.system.step == 60
    assert sim_nl.system.pairs == [(0, 1)]

    # PBC-aware displacement check: an atom crossing the periodic boundary by
    # a tiny amount must not look like a huge raw-coordinate displacement.
    pbc_data = _scenario_data(
        scenario_id="pbc_disp",
        atoms=[
            _atom("Ar", 39.95, 0.0, (2.495, 1.0, 1.0), (1.0, 0.0, 0.0), 0.0, 0.0),
            _atom("Ar", 39.95, 0.0, (1.0, 1.0, 1.0), (1.0, 0.0, 0.0), 0.0, 0.0),
        ],
        box=2.5,
        nonbonded=_nonbonded(
            lj=True,
            cutoff=0.5,
            rlist=0.55,
            neighbor_rebuild=1000,
            use_neighbor_list=True,
        ),
        run=_run(
            dt=0.01,
            steps=1,
            seed=42,
            initial_temperature=None,
            sample_stride=1,
            frame_stride=1,
        ),
    )
    sim_pbc = Simulation(Scenario.from_dict(pbc_data))
    pbc_events = sim_pbc.step()
    neighbor_events = [e for e in pbc_events if e["stage"] == "neighbor_list"]
    assert len(neighbor_events) == 1  # only the step-1 schedule rebuild
    assert neighbor_events[0]["phase"] == "start"
    assert neighbor_events[0]["reason"] == "schedule"
    assert sim_pbc.system.particles[0].position[0] == pytest.approx(0.005, abs=1e-12)


def test_h3_box_floor_and_build_pair_list_safety():
    base = System(
        [_particle("A", 12.0, 0.0, (1.0, 1.0, 1.0), (0.1, 0.0, 0.0))], box=2.5
    )
    base.virial = -5000.0
    barostat = BerendsenBarostat(10000.0, 1.0, 0.5)
    report = barostat.apply(base, 1.0, min_box=2.48)
    assert report.floor_applied
    assert report.min_box == pytest.approx(2.48)
    assert report.mu == pytest.approx(2.48 / 2.5, rel=1e-12)
    assert base.box == pytest.approx(2.48, rel=1e-12)
    assert barostat.last_floor_applied and barostat.last_min_box == pytest.approx(2.48)
    with pytest.raises(ValueError):
        barostat.apply(base, 1.0, min_box=2.6)
    with pytest.raises(ValueError):
        barostat.apply(base, 1.0, min_box=-1.0)

    template = System(
        [
            _particle("A", position=(0.02, 0.0, 0.0)),
            _particle("B", position=(0.28, 0.0, 0.0)),
        ],
        box=0.5,
    )
    with pytest.raises(ValueError):
        build_pair_list(template, rlist=0.4)  # > box/2 - 0.01 = 0.24
    single = System([_particle("A")], box=0.5)
    with pytest.raises(ValueError):
        build_pair_list(single, rlist=0.4)  # validated before n < 2 fast path
    with pytest.raises(ValueError):
        build_pair_list(template, rlist=0.0)
    with pytest.raises(ValueError):
        build_pair_list(template, rlist=float("nan"))

    # Scenario-level box/rlist safety is enforced for both pair-builder paths.
    for use_nl, rlist_value, cutoff_value in (
        (False, None, 0.3),  # cutoff > box/2-0.01 for box=0.5
        (False, 0.3, None),
        (True, 0.3, 0.2),
        (True, None, 0.3),
    ):
        bad = _scenario_data(
            scenario_id="bad_radii",
            atoms=[_atom("Ar", position=(0.1, 0.1, 0.1), sigma=0.34, epsilon=0.5)],
            box=0.5,
            nonbonded=_nonbonded(
                lj=True,
                cutoff=cutoff_value,
                rlist=rlist_value,
                neighbor_rebuild=1,
                use_neighbor_list=use_nl,
            ),
        )
        with pytest.raises(ScenarioError):
            Scenario.from_dict(bad)


def test_m1_unshifted_cutoff_convention_is_preserved_and_documented():
    doc = LennardJonesTerm.__doc__ or ""
    assert "shifted" in doc.lower() and "discontinuity" in doc.lower()
    sigma, epsilon, rc = 0.34, 0.98, 1.0625
    u_rc = lj_pair(rc, sigma, epsilon)
    assert u_rc < 0.0  # nonzero potential at the cutoff
    inside = System(
        [
            _particle("A", 39.95, 0.0, (0.0, 0.0, 0.0), sigma=sigma, epsilon=epsilon),
            _particle("B", 39.95, 0.0, (rc, 0.0, 0.0), sigma=sigma, epsilon=epsilon),
        ],
        pairs=[(0, 1)],
    )
    outside = System(
        [
            _particle("A", 39.95, 0.0, (0.0, 0.0, 0.0), sigma=sigma, epsilon=epsilon),
            _particle("B", 39.95, 0.0, (rc + 1e-9, 0.0, 0.0), sigma=sigma, epsilon=epsilon),
        ],
        pairs=[(0, 1)],
    )
    inside_eval = LennardJonesTerm().evaluate(inside, cutoff=rc)
    outside_eval = LennardJonesTerm().evaluate(outside, cutoff=rc)
    assert inside_eval.energy == pytest.approx(u_rc, rel=1e-12)
    assert int(np.sum(inside_eval.forces != 0.0)) > 0
    assert outside_eval.energy == 0.0
    assert np.allclose(outside_eval.forces, 0.0)
    # The discontinuity at rc is therefore exactly -U(rc).
    assert inside_eval.energy - outside_eval.energy == pytest.approx(u_rc)
    assert "CoulombTerm" in globals()
    assert "discontinuity" in (CoulombTerm.__doc__ or "").lower()


def test_m2_ensemble_consistency_is_enforced_in_scenario_and_registry(tmp_path):
    base_run = _run(
        ensemble="NVE",
        initial_temperature=None,
    )
    base_atoms = [
        _atom("A", 12.0, 0.0, (0.0, 0.0, 0.0), (0.2, 0.0, 0.0)),
        _atom("B", 12.0, 0.0, (0.5, 0.0, 0.0), (-0.2, 0.0, 0.0)),
    ]
    base = _scenario_data(
        scenario_id="ens",
        atoms=base_atoms,
        box=2.0,
        run=base_run,
    )
    therm = {"target_temperature": 300.0, "tau": 0.1}
    baro = {"target_pressure": 1.0, "tau": 1.0, "beta": 5e-4}
    cases = [
        {"thermostat": therm},  # NVE + thermostat
        {"barostat": baro},  # NVE + barostat
        {"ensemble": "NVT"},  # NVT without thermostat
        {"ensemble": "NVT", "thermostat": therm, "barostat": baro},
        {"ensemble": "NPT", "barostat": baro},  # NPT missing thermostat
        {"ensemble": "NPT", "thermostat": therm},  # NPT missing barostat
        {"ensemble": None, "barostat": baro},  # inferred NPT without thermostat
    ]
    for updates in cases:
        data = copy.deepcopy(base)
        for key, value in updates.items():
            if key == "ensemble" and value is None:
                data["run"].pop("ensemble", None)
            else:
                data["run"][key] = value
        with pytest.raises(ScenarioError):
            Scenario.from_dict(data)

    # valid NVE / NVT / NPT configurations parse and apply only their couplings
    valid_nvt = copy.deepcopy(base)
    valid_nvt["run"].update(ensemble="NVT", thermostat=therm)
    nvt_runner = ScenarioRunner(Scenario.from_dict(valid_nvt), steps=2)
    nvt_events = nvt_runner.simulation.step()
    assert "thermostat" in [e["stage"] for e in nvt_events]
    assert "barostat" not in [e["stage"] for e in nvt_events]

    valid_npt = copy.deepcopy(base)
    valid_npt["run"].update(ensemble="NPT", thermostat=therm, barostat=baro)
    npt_sim = Simulation(Scenario.from_dict(valid_npt), steps=1)
    npt_events = npt_sim.step()
    assert "thermostat" in [e["stage"] for e in npt_events]
    assert "barostat" in [e["stage"] for e in npt_events]

    nve_sim = Simulation(Scenario.from_dict(base), steps=1)
    nve_events = nve_sim.step()
    assert "thermostat" not in [e["stage"] for e in nve_events]
    assert "barostat" not in [e["stage"] for e in nve_events]

    # Registry validation reports the inconsistency as an error, not a warning.
    root = tmp_path / "ens_content"
    bad_scenario = copy.deepcopy(base)
    bad_scenario["id"] = "nvt_no_thermo"
    bad_scenario["run"]["ensemble"] = "NVT"
    bad_scenario["run"]["initial_temperature"] = 300.0
    _write_lesson(
        root,
        "nvt_no_thermo",
        bad_scenario,
        _lesson_data("nvt_no_thermo"),
    )
    result = validate_content(root)
    assert not result.ok
    assert any("requires run.thermostat" in error for error in result.errors)


def test_m3_m4_initial_temperature_and_thermostat_safety():
    base = _scenario_data(
        scenario_id="thermo_safety",
        atoms=[
            _atom("A", 12.0, 0.0, (0.0, 0.0, 0.0), (0.2, 0.0, 0.0)),
            _atom("B", 12.0, 0.0, (0.5, 0.0, 0.0), (-0.2, 0.0, 0.0)),
        ],
        box=2.0,
        run=_run(
            ensemble="NVT",
            initial_temperature=0.0,
            thermostat={"target_temperature": 300.0, "tau": 0.1},
        ),
    )
    with pytest.raises(ScenarioError):
        Scenario.from_dict(base)  # initial_temperature must be > 0

    zero_vel = copy.deepcopy(base)
    zero_vel["run"]["initial_temperature"] = None
    zero_vel["system"]["atoms"][0]["velocity"] = [0.0, 0.0, 0.0]
    zero_vel["system"]["atoms"][1]["velocity"] = [0.0, 0.0, 0.0]
    with pytest.raises(ScenarioError):
        Scenario.from_dict(zero_vel)  # thermostat cannot start from T=0

    unsafe_ratio = copy.deepcopy(base)
    unsafe_ratio["run"]["initial_temperature"] = 300.0
    unsafe_ratio["run"]["dt"] = 0.2
    unsafe_ratio["run"]["thermostat"] = {"target_temperature": 300.0, "tau": 0.05}
    with pytest.raises(ScenarioError):
        Scenario.from_dict(unsafe_ratio)  # dt/tau = 4 >= 1

    safe = copy.deepcopy(base)
    safe["run"]["initial_temperature"] = 300.0
    safe["run"]["dt"] = 0.001
    safe["run"]["thermostat"] = {"target_temperature": 300.0, "tau": 0.1}
    scenario = Scenario.from_dict(safe)
    with pytest.raises(ScenarioError):
        scenario.resolve_config(dt=0.2)  # runtime dt override re-validated
    with pytest.raises(ScenarioError):
        Simulation(scenario, dt=0.2)

    # NVT with one particle has T=0 by definition (N<=1) and is rejected at setup
    single = _scenario_data(
        scenario_id="single_nvt",
        atoms=[_atom("A", 12.0, 0.0, (0.0, 0.0, 0.0), (0.2, 0.0, 0.0))],
        box=2.0,
        run=_run(
            ensemble="NVT",
            initial_temperature=None,
            thermostat={"target_temperature": 300.0, "tau": 0.1},
        ),
    )
    single_scenario = Scenario.from_dict(single)
    with pytest.raises(ScenarioError):
        Simulation(single_scenario)

    # Direct thermostat class: zero T and non-positive sqrt argument raise
    # clearly and never wipe velocities.
    cold = System([_particle("A", 12.0, 0.0, (0, 0, 0), (0.0, 0.0, 0.0))])
    with pytest.raises(ValueError):
        BerendsenThermostat(300.0, 0.2).apply(cold, 0.001)
    hot = System(
        [
            _particle("A", 12.0, 0.0, (0, 0, 0), (1.0, 0.0, 0.0)),
            _particle("B", 12.0, 0.0, (0.2, 0, 0), (-1.0, 0.0, 0.0)),
        ]
    )
    v_before = np.array([p.velocity.copy() for p in hot.particles])
    with pytest.raises(ValueError):
        BerendsenThermostat(300.0, 0.2).apply(hot, 2.0)
    assert np.allclose([p.velocity for p in hot.particles], v_before)


def test_m5_degenerate_geometries_raise_clear_errors():
    # Coincident / near-coincident bond
    for offset in (0.0, 5e-11):
        system = System(
            [
                _particle("A", 12.0, 0.0, (0.0, 0.0, 0.0)),
                _particle("B", 12.0, 0.0, (offset, 0.0, 0.0)),
            ],
            bonds=[Bond(0, 1, 1000.0, 0.15)],
        )
        with pytest.raises(ValueError):
            BondTerm().evaluate(system)

    # Zero-arm angle
    zero_arm = System(
        [
            _particle("A", 12.0, 0.0, (0.0, 0.0, 0.0)),
            _particle("B", 12.0, 0.0, (0.0, 0.0, 0.0)),
            _particle("C", 12.0, 0.0, (0.1, 0.0, 0.0)),
        ],
        angles=[Angle(0, 1, 2, 460.0, 1.9)],
    )
    with pytest.raises(ValueError):
        AngleTerm().evaluate(zero_arm)

    # Collinear / near-collinear angles raise; 179.99 deg still has a consistent FD gradient
    for degrees in (180.0, 179.999999, 0.001):
        theta = math.radians(degrees)
        points = np.array(
            [[1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [math.cos(theta), math.sin(theta), 0.0]]
        )
        template = System(
            [
                _particle(f"A{i}", 12.0, 0.0, points[i])
                for i in range(3)
            ],
            angles=[Angle(0, 1, 2, 460.0, 1.9)],
        )
        with pytest.raises(ValueError):
            AngleTerm().evaluate(template)
    theta = math.radians(179.99)
    points = np.array(
        [[1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [math.cos(theta), math.sin(theta), 0.0]]
    )
    valid_near = System(
        [_particle(f"A{i}", 12.0, 0.0, points[i]) for i in range(3)],
        angles=[Angle(0, 1, 2, 460.0, 1.9)],
    )
    ev_near = _assert_term_fd(AngleTerm(), valid_near, points, tol=1e-5)
    assert math.isfinite(ev_near.energy) and np.all(np.isfinite(ev_near.forces))

    # LJ / Coulomb overlap raises (unless the pair is inactive for that term)
    overlap = System(
        [
            _particle("A", 39.95, 0.5, (0.0, 0.0, 0.0), sigma=0.34, epsilon=0.98),
            _particle("B", 39.95, -0.5, (5e-11, 0.0, 0.0), sigma=0.34, epsilon=0.98),
        ],
        pairs=[(0, 1)],
    )
    with pytest.raises(ValueError):
        LennardJonesTerm().evaluate(overlap)
    with pytest.raises(ValueError):
        CoulombTerm().evaluate(overlap)
    inactive_lj = System(
        [
            _particle("A", 39.95, 0.5, (0.0, 0.0, 0.0), sigma=0.0, epsilon=0.98),
            _particle("B", 39.95, -0.5, (5e-11, 0.0, 0.0), sigma=0.34, epsilon=0.98),
        ],
        pairs=[(0, 1)],
    )
    assert LennardJonesTerm().evaluate(inactive_lj).energy == 0.0

    # Collinear dihedral and zero-length bond vectors in dihedral/improper
    collinear = np.array([[0, 0, 0], [0.1, 0, 0], [0.2, 0, 0], [0.3, 1.0, 0]], dtype=float)
    collinear_system = System(
        [_particle(f"A{i}", 12.0, 0.0, collinear[i]) for i in range(4)],
        dihedrals=[Dihedral(0, 1, 2, 3, 5.0, 1, 0.0)],
    )
    with pytest.raises(ValueError):
        DihedralTerm().evaluate(collinear_system)
    zero_terminal = np.array([[0, 0, 0], [0, 0, 0], [0.1, 0, 0], [0.1, 0.1, 0]], dtype=float)
    zero_terminal_system = System(
        [_particle(f"A{i}", 12.0, 0.0, zero_terminal[i]) for i in range(4)],
        dihedrals=[Dihedral(0, 1, 2, 3, 5.0, 2, 0.0)],
    )
    with pytest.raises(ValueError):
        DihedralTerm().evaluate(zero_terminal_system)
    improper_collinear = System(
        [_particle(f"A{i}", 12.0, 0.0, collinear[i]) for i in range(4)],
        impropers=[Improper(0, 1, 2, 3, 100.0, 0.2)],
    )
    with pytest.raises(ValueError):
        ImproperTerm().evaluate(improper_collinear)
    zero_terminal_improper = System(
        [_particle(f"A{i}", 12.0, 0.0, zero_terminal[i]) for i in range(4)],
        impropers=[Improper(0, 1, 2, 3, 100.0, 0.2)],
    )
    with pytest.raises(ValueError):
        ImproperTerm().evaluate(zero_terminal_improper)


def test_m6_duplicate_topology_core_validation_and_forcefield_finiteness():
    # Duplicate topology entries are rejected by Scenario validation
    two = [_atom("C", position=(0, 0, 0)), _atom("O", position=(0.12, 0, 0))]
    three = _dst_atoms(3)
    four = _dst_atoms(4)
    duplicate_cases = [
        (
            two,
            {"bonds": [
                {"i": 0, "j": 1, "k": 1000.0, "r0": 0.12},
                {"i": 1, "j": 0, "k": 2000.0, "r0": 0.12},
            ]},
        ),
        (
            three,
            {"angles": [
                {"i": 0, "j": 1, "k": 2, "k_theta": 100.0, "theta0": 1.9},
                {"i": 2, "j": 1, "k": 0, "k_theta": 200.0, "theta0": 1.9},
            ]},
        ),
        (
            four,
            {"dihedrals": [
                {"i": 0, "j": 1, "k": 2, "l": 3, "k_phi": 5.0, "n": 2, "delta": 0.0},
                {"i": 3, "j": 2, "k": 1, "l": 0, "k_phi": 5.0, "n": 2, "delta": 0.0},
            ]},
        ),
        (
            four,
            {"impropers": [
                {"i": 0, "j": 1, "k": 2, "l": 3, "k_improper": 5.0, "chi0": 0.0},
                {"i": 0, "j": 1, "k": 2, "l": 3, "k_improper": 5.0, "chi0": 0.0},
            ]},
        ),
    ]
    for atoms, topology in duplicate_cases:
        data = _scenario_data(scenario_id="dup_topo", atoms=atoms, **topology)
        with pytest.raises(ScenarioError):
            Scenario.from_dict(data)

    # Core topology dataclasses and System reject invalid indices/parameters
    with pytest.raises(ValueError):
        Bond(-1, 0, 100.0, 0.15)
    with pytest.raises(ValueError):
        Bond(0, 1, float("nan"), 0.15)
    with pytest.raises(ValueError):
        Bond(0, 1, -1.0, 0.15)
    with pytest.raises(ValueError):
        Bond(0, 1, 100.0, 0.0)
    with pytest.raises(ValueError):
        Angle(0, 1, 0, 100.0, 1.5)
    with pytest.raises(ValueError):
        Angle(0, 1, 2, float("nan"), 1.5)
    with pytest.raises(ValueError):
        Dihedral(0, 1, 2, 3, 1.0, 0, 0.0)
    with pytest.raises(ValueError):
        Dihedral(0, 1, 2, 3, 1.0, 2, float("nan"))
    with pytest.raises(ValueError):
        Improper(0, 1, 2, 3, 1.0, float("nan"))
    p0 = _particle("A", 12.0, 0.0, (0.0, 0.0, 0.0))
    p1 = _particle("B", 12.0, 0.0, (1.0, 0.0, 0.0))
    with pytest.raises(ValueError):
        System([p0, p1], bonds=[Bond(0, 5, 100.0, 0.5)])
    with pytest.raises(ValueError):
        System([p0, p1], bonds=[Bond(0, 1, 100.0, 0.5), Bond(1, 0, 100.0, 0.5)])
    with pytest.raises(ValueError):
        System([p0, p1], pairs=[(0, 2)])
    with pytest.raises(ValueError):
        System([p0, p1], pairs=[(0, 0)])
    with pytest.raises(ValueError):
        System([p0, p1], step=-1)
    with pytest.raises(ValueError):
        System([p0, p1], time=float("nan"))
    with pytest.raises(ValueError):
        System([p0, p1], virial=float("inf"))

    # ForceField rejects non-finite term energy/virial/forces
    class _BadTerm:
        def __init__(self, name, energy=0.0, virial=0.0, forces=None):
            self.name = name
            self._energy = energy
            self._virial = virial
            self._forces = forces

        def evaluate(self, system, cutoff=None):
            n = len(system.particles)
            forces = (
                np.zeros((n, 3))
                if self._forces is None
                else np.full((n, 3), self._forces)
            )
            return TermEvaluation(float(self._energy), forces, float(self._virial))

    tiny = System([p0])
    for term in (
        _BadTerm("bad_energy", energy=float("nan")),
        _BadTerm("bad_energy2", energy=float("inf")),
        _BadTerm("bad_virial", virial=float("inf")),
        _BadTerm("bad_forces", forces=float("nan")),
    ):
        with pytest.raises(ValueError):
            ForceField([term]).evaluate(tiny)
    with pytest.raises(ValueError):
        ExternalPotentialTerm(
            lambda system: {"energy": float("nan"), "forces": np.zeros((1, 3))}
        ).evaluate(tiny)
    with pytest.raises(ValueError):
        ExternalPotentialTerm(
            lambda system: {
                "energy": 1.0,
                "forces": np.zeros((1, 3)),
                "virial": float("inf"),
            }
        ).evaluate(tiny)

    # System.restore validates step/time/virial/pairs/positions
    good = System([p0], box=2.0).snapshot()
    invalid_snapshots = [
        {**good, "step": -5},
        {**good, "step": 1.5},
        {**good, "time": float("nan")},
        {**good, "time": -0.1},
        {**good, "virial": float("inf")},
        {key: value for key, value in good.items() if key != "pairs"},
        {**good, "pairs": [(0, 5)]},
        {**good, "pairs": [(0, 0)]},
        {**good, "positions": [[float("nan"), 0.0, 0.0]]},
    ]
    for snap in invalid_snapshots:
        with pytest.raises(ValueError):
            System([_particle("A")], box=2.0).restore(snap)


def _pure_kinetic_nvt_scenario(*, checks=None, parameters=None, steps=300) -> Scenario:
    data = _scenario_data(
        scenario_id="adaptive_checks",
        atoms=[
            _atom("A", 12.0, 0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            _atom("B", 12.0, 0.0, (1.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        ],
        box=None,
        nonbonded=_nonbonded(),
        run=_run(
            dt=0.001,
            steps=steps,
            seed=42,
            ensemble="NVT",
            initial_temperature=500.0,
            sample_stride=1,
            frame_stride=50,
            thermostat={"target_temperature": 300.0, "tau": 0.05},
        ),
        parameters=parameters
        or [
            {
                "key": "target_temperature",
                "path": "run.thermostat.target_temperature",
                "label": "target T",
                "unit": "K",
                "value": 300.0,
                "min": 150.0,
                "max": 600.0,
            }
        ],
        observables=[
            {
                "key": "temperature",
                "label": "T",
                "unit": "K",
                "group": "thermo",
                "color": "#d97706",
            }
        ],
        checks=checks or [],
    )
    return Scenario.from_dict(data)


def test_m7_checks_support_tail_fraction_reference_path_and_energy_scale():
    checks = [
        {
            "label": "temperature near target",
            "kind": "observable_mean",
            "key": "temperature",
            "reference_path": "run.thermostat.target_temperature",
            "tolerance": 0.25,
            "tail_fraction": 0.5,
        }
    ]
    scenario = _pure_kinetic_nvt_scenario(checks=checks)
    runner = ScenarioRunner(scenario)
    summary = runner.run()
    check = summary["checks"][0]
    assert check["passed"] is True
    assert check["value"] == pytest.approx(300.0, abs=25.0)
    assert "run.thermostat.target_temperature=300" in check["description"]
    assert summary["ensemble"] == "NVT"
    assert summary["energy_scale"] == pytest.approx(
        max(
            abs(summary["energy_initial"]),
            runner.samples[0]["energy"]["kinetic"],
            sum(abs(v) for v in runner.samples[0]["energy"]["terms"].values()),
            1.0,
        )
    )

    # Changing the target temperature updates the reference path; the adaptive
    # check still passes when the controlled temperature follows the new target.
    runner_override = ScenarioRunner(
        scenario, overrides={"target_temperature": 450.0}
    )
    summary_override = runner_override.run()
    check_override = summary_override["checks"][0]
    assert check_override["passed"] is True
    assert check_override["value"] == pytest.approx(450.0, abs=30.0)
    assert "target_temperature=450" in check_override["description"]

    # tail_fraction averages only the tail: inject a low initial half into a
    # finished runner's samples and verify the tail check ignores it.
    runner_tail = ScenarioRunner(
        _pure_kinetic_nvt_scenario(
            checks=[
                {
                    "label": "tail only",
                    "kind": "observable_mean",
                    "key": "temperature",
                    "min": 290.0,
                    "max": 310.0,
                    "tail_fraction": 0.5,
                }
            ]
        )
    )
    runner_tail.run()
    n = len(runner_tail.samples)
    for sample in runner_tail.samples[: n // 2]:
        sample["temperature"] = 0.0
    tail_result = runner_tail.summary()["checks"][0]
    assert tail_result["passed"] is True
    assert tail_result["value"] == pytest.approx(300.0, abs=15.0)
    assert "last" in tail_result["description"]

    # energy_scale uses kinetic / term-energy magnitudes when E_initial is small
    runner_scale = ScenarioRunner(_pure_kinetic_nvt_scenario())
    for _ in range(5):
        runner_scale.step_once()
    runner_scale.samples[0]["energy"] = {
        "potential": -190.0,
        "kinetic": 200.0,
        "total": 10.0,
        "terms": {"lj": -190.0},
    }
    runner_scale.samples[-1]["energy"] = {
        "potential": -189.0,
        "kinetic": 200.0,
        "total": 11.0,
        "terms": {"lj": -189.0},
    }
    scale_summary = runner_scale.summary()
    assert scale_summary["energy_scale"] == pytest.approx(200.0)
    assert scale_summary["energy_drift_percent"] == pytest.approx(0.5)

    # Validation rejects malformed adaptive check definitions
    bad_checks = [
        [
            {
                "label": "both",
                "kind": "observable_mean",
                "key": "temperature",
                "min": 0.0,
                "max": 1.0,
                "reference_path": "run.thermostat.target_temperature",
                "tolerance": 0.1,
            }
        ],
        [
            {
                "label": "no tolerance",
                "kind": "observable_mean",
                "key": "temperature",
                "reference_path": "run.thermostat.target_temperature",
            }
        ],
        [
            {
                "label": "no ref",
                "kind": "observable_mean",
                "key": "temperature",
                "tolerance": 0.1,
            }
        ],
        [
            {
                "label": "nonnumeric ref",
                "kind": "observable_mean",
                "key": "temperature",
                "reference_path": "run.ensemble",
                "tolerance": 0.1,
            }
        ],
        [
            {
                "label": "bad tail",
                "kind": "observable_mean",
                "key": "temperature",
                "min": 0.0,
                "max": 1.0,
                "tail_fraction": 0.0,
            }
        ],
    ]
    for checks_bad in bad_checks:
        data = _scenario_data(
            scenario_id="bad_check_def",
            atoms=[_atom("A", velocity=(0.2, 0, 0)), _atom("B", position=(0.5, 0, 0), velocity=(-0.2, 0, 0))],
            run=_run(
                ensemble="NVT",
                initial_temperature=300.0,
                thermostat={"target_temperature": 300.0, "tau": 0.1},
            ),
            checks=checks_bad,
        )
        with pytest.raises(ScenarioError):
            Scenario.from_dict(data)


def test_m7_nan_inf_null_missing_and_incomplete_checks_fail():
    # NaN / Inf observable values must fail, even if bounds would otherwise pass
    for bad_value in (float("nan"), float("inf"), float("-inf")):
        runner = ScenarioRunner(
            _pure_kinetic_nvt_scenario(
                checks=[
                    {
                        "label": "T range",
                        "kind": "observable_mean",
                        "key": "temperature",
                        "min": -1e12,
                        "max": 1e12,
                    }
                ],
                steps=20,
            )
        )
        runner.run()
        runner.samples[-1]["temperature"] = bad_value
        check = runner.summary()["checks"][0]
        assert check["passed"] is False
        assert check["value"] is None
        assert "non-finite" in check["description"]

    # Null pressure (no periodic box) is distinguished from a missing key
    null_runner = ScenarioRunner(
        Scenario.from_dict(
            _scenario_data(
                scenario_id="null_pressure",
                atoms=[_atom("A", velocity=(0.2, 0, 0)), _atom("B", position=(1.0, 0, 0), velocity=(-0.2, 0, 0))],
                run=_run(steps=5, sample_stride=1, frame_stride=5),
                checks=[
                    {
                        "label": "pressure",
                        "kind": "observable_mean",
                        "key": "pressure",
                        "min": 0.0,
                        "max": 10.0,
                    }
                ],
            )
        )
    )
    null_check = null_runner.run()["checks"][0]
    assert null_check["passed"] is False and null_check["value"] is None
    assert "is null for this scenario" in null_check["description"]
    assert "not found" not in null_check["description"]

    missing_runner = ScenarioRunner(
        Scenario.from_dict(
            _scenario_data(
                scenario_id="missing_obs",
                atoms=[_atom("A", velocity=(0.2, 0, 0)), _atom("B", position=(1.0, 0, 0), velocity=(-0.2, 0, 0))],
                run=_run(steps=5, sample_stride=1, frame_stride=5),
                checks=[
                    {
                        "label": "missing",
                        "kind": "observable_mean",
                        "key": "structure.nope",
                        "min": 0.0,
                        "max": 10.0,
                    }
                ],
            )
        )
    )
    missing_check = missing_runner.run()["checks"][0]
    assert missing_check["passed"] is False and missing_check["value"] is None
    assert "not found" in missing_check["description"]

    # Non-finite energy drift fails
    energy_runner = ScenarioRunner(
        _pure_kinetic_nvt_scenario(
            checks=[
                {
                    "label": "drift",
                    "kind": "energy_drift_percent",
                    "max": 1e9,
                }
            ],
            steps=20,
        )
    )
    energy_runner.run()
    energy_runner.samples[-1]["energy"]["total"] = float("nan")
    energy_check = energy_runner.summary()["checks"][0]
    assert energy_check["passed"] is False
    assert energy_check["value"] is None
    assert "non-finite" in energy_check["description"]

    # Incomplete/cancelled runs must not report passing checks
    cancel_runner = ScenarioRunner(
        _pure_kinetic_nvt_scenario(
            checks=[{"label": "drift", "kind": "energy_drift_percent", "max": 100.0}],
            steps=20,
        )
    )
    cancelled_summary = cancel_runner.run(cancel=lambda: cancel_runner.step >= 3)
    assert cancel_runner.step == 3 and not cancel_runner.finished
    assert cancelled_summary["checks"][0]["passed"] is False
    assert "run incomplete" in cancelled_summary["checks"][0]["description"]


def test_m7_final_sample_and_frame_for_nondivisible_strides():
    data = _scenario_data(
        scenario_id="stride_test",
        atoms=[
            _atom("C", position=(0, 0, 0)),
            _atom("O", position=(0.15, 0, 0), velocity=(0.0, 0.0, 0.15)),
        ],
        bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
        run=_run(dt=0.0002, steps=10, sample_stride=4, frame_stride=3),
        checks=[{"label": "energy", "kind": "energy_drift_percent", "max": 5.0}],
    )
    runner = ScenarioRunner(Scenario.from_dict(data))
    runner.run()
    assert runner.finished
    assert [sample["step"] for sample in runner.samples] == [0, 4, 8, 10]
    frame_steps = [int(frame.splitlines()[0].split()[-1]) for frame in runner.frames]
    assert frame_steps == [0, 3, 6, 9, 10]
    assert runner.samples[-1]["step"] == runner.step == 10
    summary = runner.summary()
    assert summary["energy_final"] == pytest.approx(
        runner.samples[-1]["energy"]["total"]
    )
    assert summary["checks"][0]["passed"] is True

    # No duplicate append when the final step is already on both strides
    data_div = copy.deepcopy(data)
    data_div["run"]["steps"] = 12
    data_div["run"]["sample_stride"] = 4
    data_div["run"]["frame_stride"] = 3
    runner_div = ScenarioRunner(Scenario.from_dict(data_div))
    runner_div.run()
    assert [sample["step"] for sample in runner_div.samples] == [0, 4, 8, 12]
    frame_steps_div = [
        int(frame.splitlines()[0].split()[-1]) for frame in runner_div.frames
    ]
    assert frame_steps_div == [0, 3, 6, 9, 12]


def test_l1_initial_positions_wrapped_before_frame0_and_observables():
    data = _scenario_data(
        scenario_id="wrap_initial",
        atoms=[
            _atom("Ar", 39.95, 0.0, (-0.2, 0.1, 0.1), (0.0, 0.0, 0.0), 0.34, 0.98),
            _atom("Ar", 39.95, 0.0, (2.8, 0.1, 0.1), (0.0, 0.0, 0.0), 0.34, 0.98),
        ],
        box=2.5,
        nonbonded=_nonbonded(
            lj=True,
            cutoff=0.5,
            rlist=None,
            neighbor_rebuild=1,
            use_neighbor_list=False,
        ),
        run=_run(dt=0.001, steps=1, sample_stride=1, frame_stride=1),
    )
    sim = Simulation(Scenario.from_dict(data))
    positions = [p.position for p in sim.system.particles]
    assert np.allclose(positions[0], [2.3, 0.1, 0.1], atol=1e-12)
    assert np.allclose(positions[1], [0.3, 0.1, 0.1], atol=1e-12)
    for particle in sim.system.particles:
        assert np.all(particle.position >= 0.0)
        assert np.all(particle.position < 2.5)
    frame0 = sim.frame_pdb()
    for line in frame0.splitlines():
        if line.startswith("ATOM"):
            x = float(line[30:38])
            y = float(line[38:46])
            z = float(line[46:54])
            assert 0.0 <= x <= 25.0
            assert 0.0 <= y <= 25.0 and 0.0 <= z <= 25.0
    sample0 = sim.sample()
    assert sample0["structure"]["box_length"] == pytest.approx(2.5)
    fresh = ForceField([LennardJonesTerm()]).evaluate(copy.deepcopy(sim.system))
    assert sample0["energy"]["potential"] == pytest.approx(fresh.total_energy)


def test_l2_pdb_element_inference_case_insensitive():
    system = System(
        [
            _particle("CL", 35.45, 0.0, (0.1, 0.1, 0.1)),
            _particle("AR", 39.95, 0.0, (0.2, 0.1, 0.1)),
            _particle("Cl", 35.45, 0.0, (0.3, 0.1, 0.1)),
            _particle("Ar", 39.95, 0.0, (0.4, 0.1, 0.1)),
            _particle("OW", 16.0, 0.0, (0.5, 0.1, 0.1)),
            _particle("HW1", 1.008, 0.0, (0.6, 0.1, 0.1)),
            _particle("C", 12.0, 0.0, (0.7, 0.1, 0.1)),
        ]
    )
    pdb = frame_pdb(system, 0)
    elements = [
        line[76:78].strip()
        for line in pdb.splitlines()
        if line.startswith("ATOM")
    ]
    assert elements == ["Cl", "Ar", "Cl", "Ar", "O", "H", "C"]


def test_l4_restore_missing_pairs_recomputes_and_npt_exact_continuation():
    # Missing pairs in a snapshot trigger pair-list and evaluation recomputation
    scenario = _ar_lj_scenario()
    sim = Simulation(scenario, steps=30)
    for _ in range(5):
        sim.step()
    state = sim.snapshot_state()
    del state["system"]["pairs"]
    sim.restore_state(copy.deepcopy(state))
    assert len(sim.system.pairs) > 0
    fresh_copy = copy.deepcopy(sim.system)
    fresh_eval = sim.force_field.evaluate(fresh_copy)
    assert sim._last_evaluation.total_energy == pytest.approx(
        fresh_eval.total_energy, rel=1e-12, abs=1e-12
    )
    assert sim._last_evaluation.virial == pytest.approx(
        fresh_eval.virial, rel=1e-12, abs=1e-12
    )
    assert sim.sample()["energy"]["potential"] == pytest.approx(fresh_eval.total_energy)

    # Missing evaluation but present pairs also recomputes cleanly
    state2 = sim.snapshot_state()
    del state2["evaluation"]
    sim.restore_state(copy.deepcopy(state2))
    fresh2 = copy.deepcopy(sim.system)
    fe2 = sim.force_field.evaluate(fresh2)
    assert sim._last_evaluation.total_energy == pytest.approx(fe2.total_energy)

    # Invalid evaluation payload is rejected
    bad_state = sim.snapshot_state()
    bad_state["evaluation"]["total_energy"] = float("nan")
    with pytest.raises(ValueError):
        sim.restore_state(bad_state)

    # NPT exact continuation including neighbor reference state and box
    npt = Simulation(_synthetic_npt_scenario(steps=30), steps=30)
    for _ in range(5):
        npt.step()
    checkpoint = npt.snapshot_state()
    checkpoint_sample = npt.sample()
    first_cont = []
    for _ in range(5):
        npt.step()
        first_cont.append(npt.sample())
    npt.restore_state(copy.deepcopy(checkpoint))
    assert npt.sample() == checkpoint_sample
    second_cont = []
    for _ in range(5):
        npt.step()
        second_cont.append(npt.sample())
    assert second_cont == first_cont


# ---------------------------------------------------------------------------
# Round-2 adversarial audit regression tests
# ---------------------------------------------------------------------------


def _two_ar_restore_scenario(
    *,
    separation: float = 0.58,
    use_neighbor_list: bool = True,
    cutoff: float | None = 0.5,
    rlist: float | None = 0.55,
    neighbor_rebuild: int = 1000,
    steps: int = 60,
) -> Scenario:
    return Scenario.from_dict(
        _scenario_data(
            scenario_id="round2_restore",
            atoms=[
                _atom("Ar", 39.95, 0.0, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.34, 0.98),
                _atom(
                    "Ar",
                    39.95,
                    0.0,
                    (separation, 0.0, 0.0),
                    (-1.0, 0.0, 0.0),
                    0.34,
                    0.98,
                ),
            ],
            nonbonded=_nonbonded(
                lj=True,
                cutoff=cutoff,
                rlist=rlist,
                neighbor_rebuild=neighbor_rebuild,
                use_neighbor_list=use_neighbor_list,
            ),
            run=_run(
                dt=0.002,
                steps=steps,
                seed=42,
                initial_temperature=None,
                sample_stride=1,
                frame_stride=10,
            ),
        )
    )


def test_round2_restore_missing_neighbor_reference_rebuilds_stale_pairs():
    scenario = _two_ar_restore_scenario()
    original = Simulation(scenario)
    for _ in range(10):
        original.step()
    assert original.system.pairs == []  # not yet inside rlist at the real build
    snapshot = original.snapshot_state()
    assert "neighbor_reference" in snapshot

    restored = Simulation(scenario)
    partial = copy.deepcopy(snapshot)
    del partial["neighbor_reference"]
    restored.restore_state(partial)
    # Missing reference forces an immediate pair-list rebuild at current coords
    # (separation is 0.54 < rlist 0.55), so the pair cannot be silently dropped.
    assert restored.system.pairs == [(0, 1)]
    fresh_copy = copy.deepcopy(restored.system)
    fresh_eval = restored.force_field.evaluate(fresh_copy)
    assert restored._last_evaluation.total_energy == pytest.approx(
        fresh_eval.total_energy, rel=1e-12, abs=1e-12
    )

    for _ in range(15):
        original.step()
        restored.step()
        f_orig = np.array([p.force for p in original.system.particles])
        f_rest = np.array([p.force for p in restored.system.particles])
        assert np.allclose(f_orig, f_rest, rtol=0.0, atol=1e-12)
        assert original._last_evaluation.total_energy == pytest.approx(
            restored._last_evaluation.total_energy, rel=1e-12, abs=1e-12
        )
    # The pair became active around step 20; the restored run must have
    # captured the same strong interaction.
    assert np.linalg.norm(f_rest) > 1.0
    assert restored._last_evaluation.total_energy < -0.3

    # Explicit empty pairs with an active pair is repaired incrementally even
    # when a neighbor reference is present.
    active = Simulation(scenario)
    for _ in range(25):
        active.step()
    active_state = active.snapshot_state()
    assert active_state["system"]["pairs"] == [(0, 1)]
    broken = copy.deepcopy(active_state)
    broken["system"]["pairs"] = []
    repaired_active = Simulation(scenario)
    repaired_active.restore_state(broken)
    assert repaired_active.system.pairs == [(0, 1)]
    assert repaired_active._last_evaluation.total_energy == pytest.approx(
        active._last_evaluation.total_energy, rel=1e-12, abs=1e-12
    )
    assert repaired_active.sample()["energy"]["potential"] < -0.3


def test_round2_restore_repairs_explicit_empty_pairs_and_ignores_stale_evaluation():
    scenario = _two_ar_restore_scenario(
        separation=0.6,
        use_neighbor_list=False,
        cutoff=None,
        rlist=None,
        neighbor_rebuild=1,
        steps=20,
    )
    original = Simulation(scenario)
    for _ in range(5):
        original.step()
    snapshot = original.snapshot_state()
    assert snapshot["system"]["pairs"] == [(0, 1)]
    expected_energy = original.sample()["energy"]["potential"]
    expected_virial = original.sample()["virial"]

    empty_pairs_state = copy.deepcopy(snapshot)
    empty_pairs_state["system"]["pairs"] = []
    repaired = Simulation(scenario)
    repaired.restore_state(empty_pairs_state)
    assert repaired.system.pairs == [(0, 1)]
    fresh_eval = repaired.force_field.evaluate(copy.deepcopy(repaired.system))
    assert repaired.sample()["energy"]["potential"] == pytest.approx(
        fresh_eval.total_energy, rel=1e-12, abs=1e-12
    )
    assert repaired.sample()["energy"]["potential"] == pytest.approx(
        expected_energy, rel=1e-12, abs=1e-12
    )
    assert repaired.sample()["virial"] == pytest.approx(
        expected_virial, rel=1e-12, abs=1e-12
    )
    for _ in range(5):
        original.step()
        repaired.step()
        orig_sample = original.sample()
        rep_sample = repaired.sample()
        assert orig_sample["energy"]["total"] == pytest.approx(
            rep_sample["energy"]["total"], rel=1e-12, abs=1e-12
        )
        assert orig_sample["energy"]["potential"] == pytest.approx(
            rep_sample["energy"]["potential"], rel=1e-12, abs=1e-12
        )
        assert orig_sample["temperature"] == pytest.approx(
            rep_sample["temperature"], rel=1e-12, abs=1e-12
        )
        assert orig_sample["virial"] == pytest.approx(
            rep_sample["virial"], rel=1e-12, abs=1e-12
        )
        assert original._last_evaluation.total_energy == pytest.approx(
            repaired._last_evaluation.total_energy, rel=1e-12, abs=1e-12
        )
        assert np.allclose(
            [p.force for p in original.system.particles],
            [p.force for p in repaired.system.particles],
            rtol=0.0,
            atol=1e-12,
        )

    stale_state = copy.deepcopy(snapshot)
    stale_state["evaluation"] = {
        "total_energy": 123.0,
        "term_energies": {"lj": 123.0},
        "virial": 456.0,
    }
    recomputed = Simulation(scenario)
    recomputed.restore_state(stale_state)
    sample = recomputed.sample()
    fresh_eval = recomputed.force_field.evaluate(copy.deepcopy(recomputed.system))
    assert sample["energy"]["potential"] == pytest.approx(
        fresh_eval.total_energy, rel=1e-12, abs=1e-12
    )
    assert sample["virial"] == pytest.approx(fresh_eval.virial, rel=1e-12, abs=1e-12)
    assert abs(sample["energy"]["potential"] - 123.0) > 1e-6
    assert abs(sample["virial"] - 456.0) > 1e-6


def test_round2_restore_rejects_malformed_snapshots_and_npt_continuation_events_exact():
    scenario = _two_ar_restore_scenario()
    sim = Simulation(scenario)
    for _ in range(3):
        sim.step()
    good = sim.snapshot_state()
    base_system = good["system"]
    good_ref = good["neighbor_reference"]
    bad_positions = np.array(good_ref["positions"], dtype=float)
    bad_positions[0, 0] = float("nan")
    malformed_states: list[Any] = [
        None,
        {},
        {"system": "not-a-mapping"},
        {"system": {key: value for key, value in base_system.items() if key != "positions"}},
        {"system": {key: value for key, value in base_system.items() if key != "box"}},
        {"system": {key: value for key, value in base_system.items() if key != "virial"}},
        {"system": {**base_system, "pairs": "not-a-list"}},
        {"system": {**base_system, "pairs": [(0, 9)]}},
        {"system": base_system, "evaluation": {"total_energy": 1.0}},
        {"system": base_system, "evaluation": {"total_energy": 1.0, "term_energies": {}, "virial": float("nan")}},
        {"system": base_system, "evaluation": [1.0, 2.0]},
        {
            "system": base_system,
            "neighbor_reference": {
                "positions": [[0.0, 0.0, 0.0]],
                "box": None,
            },
        },
        {
            "system": base_system,
            "neighbor_reference": {"positions": bad_positions, "box": None},
        },
        {
            "system": base_system,
            "neighbor_reference": {
                "positions": good_ref["positions"],
                "box": -1.0,
            },
        },
        {
            "system": base_system,
            "neighbor_reference": {
                "positions": good_ref["positions"],
                "box": 2.0,
            },
        },
    ]
    for bad_state in malformed_states:
        with pytest.raises(ValueError):
            Simulation(scenario).restore_state(bad_state)

    # Normal NPT snapshot: continuation samples AND events remain exact.
    npt = Simulation(_synthetic_npt_scenario(steps=30), steps=30)
    for _ in range(5):
        npt.step()
    checkpoint = npt.snapshot_state()
    checkpoint_sample = npt.sample()
    expected_samples = []
    expected_events = []
    for _ in range(5):
        events = npt.step()
        expected_samples.append(npt.sample())
        expected_events.append(copy.deepcopy(events))
    npt.restore_state(copy.deepcopy(checkpoint))
    assert npt.sample() == checkpoint_sample
    for index in range(5):
        events = npt.step()
        assert npt.sample() == expected_samples[index]
        assert events == expected_events[index]


def test_round2_bonded_npt_box_floor_protects_topology():
    data = _scenario_data(
        scenario_id="bond_npt",
        atoms=[
            _atom("A", 12.0, 0.0, (0.5, 1.0, 1.0)),
            _atom("B", 12.0, 0.0, (0.65, 1.0, 1.0)),
        ],
        box=2.0,
        bonds=[{"i": 0, "j": 1, "k": 5000.0, "r0": 0.15}],
        nonbonded=_nonbonded(
            lj=False,
            coulomb=False,
            cutoff=None,
            rlist=None,
            neighbor_rebuild=1,
            use_neighbor_list=False,
        ),
        run=_run(
            dt=0.001,
            steps=1000,
            seed=42,
            ensemble="NPT",
            initial_temperature=300.0,
            thermostat={"target_temperature": 300.0, "tau": 0.2},
            barostat={"target_pressure": 1e9, "tau": 0.1, "beta": 0.01},
            sample_stride=10,
            frame_stride=50,
        ),
        checks=[],
        observables=[],
    )
    scenario = Scenario.from_dict(data)
    sim = Simulation(scenario)
    # 2 * max(initial bond span 0.15, r0 0.15) + 0.2 safety margin.
    assert sim.safe_min_box == pytest.approx(0.5, rel=1e-12)
    min_box = 2.0
    min_bond = float("inf")
    max_bond = 0.0
    max_bond_energy = 0.0
    floor_applied_count = 0
    already_at_floor_count = 0
    for _ in range(1000):
        events = sim.step()
        min_box = min(min_box, sim.system.box)
        sample = sim.sample()
        bond_len = float(sample["structure"]["bond_0_1"])
        bond_energy = float(sim._last_evaluation.term_energies["bond"])
        min_bond = min(min_bond, bond_len)
        max_bond = max(max_bond, bond_len)
        max_bond_energy = max(max_bond_energy, bond_energy)
        assert bond_energy == pytest.approx(
            0.5 * 5000.0 * (bond_len - 0.15) ** 2, rel=1e-9, abs=1e-9
        )
        assert sim.system.box >= sim.safe_min_box - 1e-9
        baro = next(event for event in events if event["stage"] == "barostat")
        floor_applied_count += int(baro["floor_applied"])
        already_at_floor_count += int(baro["already_at_floor"])
        assert baro["box_after"] == pytest.approx(sim.system.box)
        assert "energy_after" in baro and "virial_after" in baro
        assert "term_energies_after" in baro and "pressure_after" in baro
    assert min_box >= sim.safe_min_box - 1e-9
    assert sim.system.box == pytest.approx(sim.safe_min_box, rel=1e-6)
    assert floor_applied_count == 1
    assert already_at_floor_count > 0
    # No minimum-image bond collapse: bond stays near r0 with modest energy.
    assert min_bond > 0.08
    assert max_bond < 0.25
    assert max_bond_energy < 12.0

    # A longer connected topology component uses its span in the floor.
    chain = _scenario_data(
        scenario_id="bond_chain",
        atoms=[
            _atom("A", 12.0, 0.0, (0.5, 1.0, 1.0)),
            _atom("B", 12.0, 0.0, (0.65, 1.0, 1.0)),
            _atom("C", 12.0, 0.0, (0.8, 1.0, 1.0)),
        ],
        box=2.0,
        bonds=[
            {"i": 0, "j": 1, "k": 5000.0, "r0": 0.15},
            {"i": 1, "j": 2, "k": 5000.0, "r0": 0.15},
        ],
        nonbonded=_nonbonded(
            lj=False,
            coulomb=False,
            cutoff=None,
            rlist=None,
            neighbor_rebuild=1,
            use_neighbor_list=False,
        ),
    )
    chain_sim = Simulation(Scenario.from_dict(chain))
    assert chain_sim.safe_min_box == pytest.approx(2.0 * 0.3 + 0.2, rel=1e-12)


def test_round2_floor_event_semantics_direct_barostat():
    base = System(
        [_particle("A", 12.0, 0.0, (1.0, 1.0, 1.0), (0.1, 0.0, 0.0))], box=2.5
    )
    base.virial = -5000.0
    barostat = BerendsenBarostat(10000.0, 1.0, 0.5)
    first = barostat.apply(base, 1.0, min_box=2.48)
    assert first.floor_applied and not first.already_at_floor
    assert first.mu == pytest.approx(2.48 / 2.5, rel=1e-12)
    assert first.note == "box scaling clamped by safe minimum-image floor"
    assert barostat.last_floor_applied and barostat.last_already_at_floor is False
    base.virial = -5000.0
    second = barostat.apply(base, 1.0, min_box=2.48)
    assert second.already_at_floor and not second.floor_applied
    assert second.mu == 1.0
    assert second.box_before == pytest.approx(2.48)
    assert second.box_after == pytest.approx(2.48)
    assert second.note == "box already at safe minimum-image floor; shrink skipped"
    assert barostat.last_floor_applied is False
    assert barostat.last_already_at_floor is True


def test_round2_check_custom_description_reason_and_zero_reference():
    # NaN / invalid failures append the reason to a custom description.
    runner = ScenarioRunner(
        _pure_kinetic_nvt_scenario(
            checks=[
                {
                    "label": "custom temperature",
                    "kind": "observable_mean",
                    "key": "temperature",
                    "min": -1e12,
                    "max": 1e12,
                    "description": "My custom description",
                }
            ],
            steps=20,
        )
    )
    runner.run()
    runner.samples[-1]["temperature"] = float("nan")
    check = runner.summary()["checks"][0]
    assert check["passed"] is False and check["value"] is None
    assert "My custom description" in check["description"]
    assert "non-finite" in check["description"]

    # Null pressure failure with custom description
    null_runner = ScenarioRunner(
        Scenario.from_dict(
            _scenario_data(
                scenario_id="custom_null",
                atoms=[
                    _atom("A", velocity=(0.2, 0, 0)),
                    _atom("B", position=(1.0, 0, 0), velocity=(-0.2, 0, 0)),
                ],
                run=_run(steps=5, sample_stride=1, frame_stride=5),
                checks=[
                    {
                        "label": "pressure",
                        "kind": "observable_mean",
                        "key": "pressure",
                        "min": 0.0,
                        "max": 10.0,
                        "description": "Custom pressure check",
                    }
                ],
            )
        )
    )
    null_check = null_runner.run()["checks"][0]
    assert "Custom pressure check" in null_check["description"]
    assert "is null for this scenario" in null_check["description"]

    # Missing observable failure with custom description
    missing_runner = ScenarioRunner(
        Scenario.from_dict(
            _scenario_data(
                scenario_id="custom_missing",
                atoms=[
                    _atom("A", velocity=(0.2, 0, 0)),
                    _atom("B", position=(1.0, 0, 0), velocity=(-0.2, 0, 0)),
                ],
                run=_run(steps=5, sample_stride=1, frame_stride=5),
                checks=[
                    {
                        "label": "missing",
                        "kind": "observable_mean",
                        "key": "structure.nope",
                        "min": 0.0,
                        "max": 10.0,
                        "description": "Custom missing check",
                    }
                ],
            )
        )
    )
    missing_check = missing_runner.run()["checks"][0]
    assert "Custom missing check" in missing_check["description"]
    assert "not found" in missing_check["description"]

    # Custom description with ordinary bounds failure also keeps the reason.
    bound_runner = ScenarioRunner(
        _pure_kinetic_nvt_scenario(
            checks=[
                {
                    "label": "bounds",
                    "kind": "observable_mean",
                    "key": "temperature",
                    "min": 1e9,
                    "max": 1e10,
                    "description": "Custom bounds check",
                }
            ],
            steps=20,
        )
    )
    bound_check = bound_runner.run()["checks"][0]
    assert bound_check["passed"] is False
    assert "Custom bounds check" in bound_check["description"]
    assert "mean(temperature)" in bound_check["description"]

    # Static validation rejects a reference_path whose resolved target is zero.
    zero_static = _scenario_data(
        scenario_id="zero_ref_static",
        atoms=[
            _atom("A", 12.0, 0.0, (0, 0, 0), (0.2, 0, 0)),
            _atom("B", 12.0, 0.0, (0.5, 0, 0), (-0.2, 0, 0)),
        ],
        observables=[
            {
                "key": "temperature",
                "label": "T",
                "unit": "K",
                "group": "thermo",
                "color": "#000000",
            }
        ],
        checks=[
            {
                "label": "zero reference",
                "kind": "observable_mean",
                "key": "temperature",
                "reference_path": "system.atoms.0.charge",
                "tolerance": 0.1,
            }
        ],
    )
    with pytest.raises(ScenarioError, match="resolves to 0"):
        Scenario.from_dict(zero_static)

    # Runtime override changing the reference target to zero fails cleanly.
    runtime_data = _scenario_data(
        scenario_id="zero_ref_runtime",
        atoms=[
            _atom("A", 12.0, 0.1, (0, 0, 0), (0.2, 0, 0)),
            _atom("B", 12.0, 0.0, (0.5, 0, 0), (-0.2, 0, 0)),
        ],
        parameters=[
            {
                "key": "charge_a",
                "path": "system.atoms.0.charge",
                "label": "charge",
                "unit": "e",
                "value": 0.1,
                "min": -1.0,
                "max": 1.0,
            }
        ],
        observables=[
            {
                "key": "temperature",
                "label": "T",
                "unit": "K",
                "group": "thermo",
                "color": "#000000",
            }
        ],
        checks=[
            {
                "label": "charge reference",
                "kind": "observable_mean",
                "key": "temperature",
                "reference_path": "system.atoms.0.charge",
                "tolerance": 0.5,
                "description": "Custom reference check",
            }
        ],
    )
    runtime_scenario = Scenario.from_dict(runtime_data)
    runtime_runner = ScenarioRunner(
        runtime_scenario, overrides={"charge_a": 0.0}
    )
    runtime_check = runtime_runner.run()["checks"][0]
    assert runtime_check["passed"] is False
    assert runtime_check["value"] is None
    assert "Custom reference check" in runtime_check["description"]
    assert "resolves to 0" in runtime_check["description"]


def test_round2_validate_content_lesson_schema_and_observable_groups(tmp_path):
    scenario = _scenario_data(
        scenario_id="lesson_rules",
        atoms=[
            _atom("A", 12.0, 0.0, (0.0, 0.0, 0.0), (0.2, 0.0, 0.0)),
            _atom("B", 12.0, 0.0, (0.5, 0.0, 0.0), (-0.2, 0.0, 0.0)),
        ],
        run=_run(steps=5, sample_stride=1, frame_stride=5),
    )
    assert not hasattr(Scenario.from_dict(scenario), "warnings")

    # Invalid observable group is rejected by the engine and validate_content.
    bad_group = copy.deepcopy(scenario)
    bad_group["id"] = "bad_group"
    bad_group["observables"] = [
        {
            "key": "temperature",
            "label": "T",
            "unit": "K",
            "group": "weird",
            "color": "#000000",
        }
    ]
    with pytest.raises(ScenarioError):
        Scenario.from_dict(bad_group)
    root = tmp_path / "round2_content"
    _write_lesson(root, "lesson_rules", scenario, _lesson_data("lesson_rules"))
    _write_lesson(root, "bad_group", bad_group, _lesson_data("bad_group"))
    result = validate_content(root)
    assert not result.ok
    assert any("group" in error and "weird" in error for error in result.errors)

    # Sections must be 3-5 items; questions 2-4 items (schema-aligned).
    bad_lesson_cases = [
        ("sections_low", lambda data: data.__setitem__("sections", data["sections"][:1]), "between 3 and 5"),
        ("sections_high", lambda data: data.__setitem__("sections", data["sections"] * 2), "between 3 and 5"),
        ("questions_low", lambda data: data.__setitem__("questions", data["questions"][:1]), "between 2 and 4"),
        ("questions_high", lambda data: data.__setitem__("questions", data["questions"] * 3), "between 2 and 4"),
        ("concepts_empty", lambda data: data.__setitem__("concepts", []), "concepts"),
        ("tags_dupe", lambda data: data.__setitem__("tags", ["NVE", "NVE"]), "duplicates"),
    ]
    for scenario_id, mutate, needle in bad_lesson_cases:
        case_root = tmp_path / f"lesson_rule_{scenario_id}"
        lesson = _lesson_data(scenario_id)
        mutate(lesson)
        _write_lesson(case_root, scenario_id, scenario, lesson)
        case_result = validate_content(case_root)
        assert not case_result.ok
        assert any(needle in error for error in case_result.errors), (
            scenario_id,
            case_result.errors,
        )

    # Public scenario metadata now exposes nonbonded flags (backward-compatible).
    public = _ar_lj_scenario().to_public_dict()
    assert public["nonbonded"]["lj"] is True
    assert public["nonbonded"]["cutoff"] == pytest.approx(1.0625)
    assert public["nonbonded"]["use_neighbor_list"] is True


# ---------------------------------------------------------------------------
# Unified timeline / stride alignment / demo FPS regression tests
# ---------------------------------------------------------------------------


def _timeline_scenario(
    *,
    steps: int = 12,
    sample_stride: int = 10,
    frame_stride: int = 4,
) -> Scenario:
    return Scenario.from_dict(
        _scenario_data(
            scenario_id="timeline",
            atoms=[
                _atom("C", 12.0, 0.0, (0.0, 0.0, 0.0)),
                _atom("O", 16.0, 0.0, (0.15, 0.0, 0.0), (0.0, 0.0, 0.15)),
            ],
            bonds=[{"i": 0, "j": 1, "k": 300000.0, "r0": 0.12}],
            run=_run(
                dt=0.0002,
                steps=steps,
                sample_stride=sample_stride,
                frame_stride=frame_stride,
            ),
        )
    )


def test_sample_stride_override_aligns_samples_frames_and_preserves_science():
    scenario = _timeline_scenario(steps=12, sample_stride=10, frame_stride=4)

    # Omitted override keeps existing scenario config behavior.
    default_runner = ScenarioRunner(scenario)
    assert default_runner.sample_stride == 10
    assert default_runner.frame_stride == 4
    assert default_runner.simulation.sample_stride == 10
    default_summary = default_runner.run()
    assert [sample["step"] for sample in default_runner.samples] == [0, 10, 12]
    assert len(default_runner.frames) == 4

    # Override aligns samples with frames at every step and on the full run.
    runner = ScenarioRunner(scenario, sample_stride=4)
    assert runner.sample_stride == runner.frame_stride == 4
    assert runner.simulation.sample_stride == 4
    assert runner.simulation.config["run"]["sample_stride"] == 4
    per_step_samples: list[int] = []
    while not runner.finished:
        outcome = runner.step_once()
        assert outcome.sampled == outcome.framed
        assert len(runner.samples) == len(runner.frames)
        if outcome.sampled:
            per_step_samples.append(runner.step)
    assert per_step_samples == [4, 8, 12]
    assert [sample["step"] for sample in runner.samples] == [0, 4, 8, 12]
    assert [
        int(frame.splitlines()[0].split()[-1]) for frame in runner.frames
    ] == [0, 4, 8, 12]
    assert len(runner.samples) == len(runner.frames) == runner.total_frames == 4

    # Sample scientific values match a directly stepped Simulation at each step.
    reference_sim = Simulation(scenario, steps=12)
    for sample in runner.samples:
        target_step = int(sample["step"])
        while reference_sim.system.step < target_step:
            reference_sim.step()
        assert reference_sim.sample() == sample
    summary = runner.summary()
    assert summary["energy_initial"] == pytest.approx(default_summary["energy_initial"])
    assert summary["energy_final"] == pytest.approx(default_summary["energy_final"])
    assert summary["energy_drift_percent"] == pytest.approx(
        default_summary["energy_drift_percent"]
    )

    # Nondivisible final step always appends the final sample/frame exactly once.
    nondiv = ScenarioRunner(
        _timeline_scenario(steps=10, sample_stride=10, frame_stride=4),
        sample_stride=4,
    )
    nondiv.run()
    assert [sample["step"] for sample in nondiv.samples] == [0, 4, 8, 10]
    assert [
        int(frame.splitlines()[0].split()[-1]) for frame in nondiv.frames
    ] == [0, 4, 8, 10]
    assert len(nondiv.samples) == len(nondiv.frames) == nondiv.total_frames == 4

    # Direct Simulation accepts and exposes the override too.
    direct = Simulation(scenario, steps=10, sample_stride=4)
    assert direct.sample_stride == 4
    assert direct.config["run"]["sample_stride"] == 4
    assert direct.total_steps == 10

    # Invalid overrides are rejected by both constructors.
    for bad_stride in (0, -1, 1.5, 2.0, "3", True):
        with pytest.raises(ValueError):
            Simulation(scenario, sample_stride=bad_stride)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ScenarioRunner(scenario, sample_stride=bad_stride)  # type: ignore[arg-type]


def test_total_frames_matches_actual_frames_for_all_schedules():
    cases = [
        (12, 4, [0, 4, 8, 12]),
        (10, 4, [0, 4, 8, 10]),
        (10, 3, [0, 3, 6, 9, 10]),
        (5, 10, [0, 5]),
        (8, 1, [0, 1, 2, 3, 4, 5, 6, 7, 8]),
    ]
    for steps, frame_stride, expected_frame_steps in cases:
        scenario = _timeline_scenario(
            steps=steps, sample_stride=1, frame_stride=frame_stride
        )
        runner = ScenarioRunner(scenario)
        expected_total = 1 + math.ceil(steps / frame_stride)
        assert runner.total_frames == expected_total
        runner.run()
        assert len(runner.frames) == expected_total == runner.total_frames
        assert [
            int(frame.splitlines()[0].split()[-1]) for frame in runner.frames
        ] == expected_frame_steps

    # S == 0 formula branch: only the initial frame at step 0 exists.
    runner_zero = ScenarioRunner(
        _timeline_scenario(steps=5, sample_stride=1, frame_stride=2)
    )
    assert runner_zero.total_frames == 4
    assert len(runner_zero.frames) == 1
    runner_zero.total_steps = 0
    assert runner_zero.total_frames == 1
    assert len(runner_zero.frames) == 1


def test_frame_stride_override_controls_output_interval_and_archive(tmp_path: Path):
    scenario = _timeline_scenario(steps=10, sample_stride=10, frame_stride=4)

    runner = ScenarioRunner(scenario, sample_stride=6, frame_stride=6)
    assert runner.frame_stride == runner.sample_stride == 6
    assert runner.simulation.frame_stride == 6
    assert runner.simulation.config["run"]["frame_stride"] == 6
    assert runner.simulation.config["run"]["sample_stride"] == 6
    assert runner.total_frames == 1 + math.ceil(10 / 6) == 3
    while not runner.finished:
        outcome = runner.step_once()
        assert outcome.sampled == outcome.framed
        assert len(runner.samples) == len(runner.frames)
    assert [sample["step"] for sample in runner.samples] == [0, 6, 10]
    assert [
        int(frame.splitlines()[0].split()[-1]) for frame in runner.frames
    ] == [0, 6, 10]
    archived = json.loads(
        (runner.write_run_dir(tmp_path / "custom") / "run.json").read_text(encoding="utf-8")
    )
    assert archived["frame_stride"] == 6 and archived["sample_stride"] == 6
    assert archived["n_frames"] == archived["n_samples"] == 3

    direct = Simulation(scenario, steps=10, sample_stride=6, frame_stride=6)
    assert direct.frame_stride == direct.sample_stride == 6
    assert direct.config["run"]["frame_stride"] == 6

    dense = ScenarioRunner(
        _timeline_scenario(steps=4, sample_stride=10, frame_stride=4),
        sample_stride=1,
        frame_stride=1,
    )
    dense.run()
    assert dense.total_frames == 5
    assert [sample["step"] for sample in dense.samples] == [0, 1, 2, 3, 4]
    assert len(dense.frames) == 5

    for bad_stride in (0, -1, 1.5, 2.0, "3", True):
        with pytest.raises(ValueError):
            Simulation(scenario, frame_stride=bad_stride)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ScenarioRunner(scenario, frame_stride=bad_stride)  # type: ignore[arg-type]


def test_demo_fps_validation_and_public_metadata():
    base = _timeline_scenario(steps=5, sample_stride=2, frame_stride=2)
    assert "demo_fps" not in base.run
    assert "demo_fps" not in base.to_public_dict()["run"]
    assert "demo_fps" not in base.to_dict()["run"]

    for fps, expected in ((1, 1), (24, 24), (30, 30), (60, 60), (24.0, 24)):
        data = _scenario_data(
            scenario_id=f"fps_{expected}",
            run=_run(steps=5, demo_fps=fps),
        )
        scenario = Scenario.from_dict(data)
        assert scenario.run["demo_fps"] == expected
        assert isinstance(scenario.run["demo_fps"], int)
        public = scenario.to_public_dict()
        assert public["run"]["demo_fps"] == expected
        assert scenario.to_dict()["run"]["demo_fps"] == expected
        json.dumps(public, ensure_ascii=False)
        assert Simulation(scenario).config["run"]["demo_fps"] == expected

    for bad_fps in (0, -1, 61, 1.5, True, "30", None, float("nan"), float("inf")):
        data = _scenario_data(scenario_id="bad_fps", run=_run(steps=5))
        data["run"]["demo_fps"] = bad_fps
        with pytest.raises(ScenarioError, match="demo_fps"):
            Scenario.from_dict(data)
