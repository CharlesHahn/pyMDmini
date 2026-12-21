"""Core data model: particles, systems, topology, units, constants, and state snapshots.

Units used throughout DuIvyEngine:

- length: nm
- energy: kJ/mol
- mass: g/mol
- time: ps
- charge: e
- temperature: K
- pressure: bar

Derived unit relations (used by the integrator and diagnostics):

- velocity ``v`` in nm/ps, so ``0.5 * m * v**2`` is directly in kJ/mol.
- acceleration ``a = F / m`` is directly in nm/ps**2 when ``F`` is kJ/(mol·nm)
  and ``m`` is g/mol.
"""

from __future__ import annotations

import math
import numbers
from dataclasses import dataclass, field
from typing import Any

import numpy as np

#: Boltzmann constant [kJ/(mol·K)]
K_B = 0.008314462618
#: Coulomb constant 1/(4 π ε₀) [kJ·nm/(mol·e²)]
KE_COUL = 138.935458
#: Conversion factor: 1 kJ/(mol·nm³) = 16.6054 bar
BAR_CONV = 16.6054


def _vector3(value: Any, label: str) -> np.ndarray:
    """Return a copied float64 array of shape (3,)."""
    arr = np.asarray(value, dtype=float)
    if arr.shape != (3,):
        raise ValueError(f"{label} must be a 3-component vector, got shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{label} must contain finite numbers")
    return arr.copy()


def _topology_int(value: Any, label: str, *, minimum: int = 0) -> int:
    """Validate and normalize an integer topology field."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    fval = float(value)
    if not math.isfinite(fval) or not fval.is_integer():
        raise ValueError(f"{label} must be an integer, got {value!r}")
    ival = int(fval)
    if ival < minimum:
        raise ValueError(f"{label} must be >= {minimum}, got {value!r}")
    return ival


def _topology_float(
    value: Any,
    label: str,
    *,
    minimum: float | None = None,
    exclusive_minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    """Validate and normalize a finite real topology field."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{label} must be a number, got {value!r}")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"{label} must be finite, got {value!r}")
    if minimum is not None and fval < minimum:
        raise ValueError(f"{label} must be >= {minimum}, got {value!r}")
    if exclusive_minimum is not None and fval <= exclusive_minimum:
        raise ValueError(f"{label} must be > {exclusive_minimum}, got {value!r}")
    if maximum is not None and fval > maximum:
        raise ValueError(f"{label} must be <= {maximum}, got {value!r}")
    return fval


@dataclass
class Particle:
    """A single atom with force-field and integration state."""

    name: str
    mass: float
    charge: float
    position: np.ndarray
    velocity: np.ndarray
    sigma: float = 0.0
    epsilon: float = 0.0
    force: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=float))

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Particle.name must be a non-empty string")
        self.mass = float(self.mass)
        self.charge = float(self.charge)
        self.sigma = float(self.sigma)
        self.epsilon = float(self.epsilon)
        if not np.isfinite(self.mass) or self.mass <= 0.0:
            raise ValueError(f"Particle.mass must be finite and > 0, got {self.mass}")
        if not np.isfinite(self.charge):
            raise ValueError(f"Particle.charge must be finite, got {self.charge}")
        if not np.isfinite(self.sigma) or self.sigma < 0.0:
            raise ValueError(f"Particle.sigma must be finite and >= 0, got {self.sigma}")
        if not np.isfinite(self.epsilon) or self.epsilon < 0.0:
            raise ValueError(f"Particle.epsilon must be finite and >= 0, got {self.epsilon}")
        self.position = _vector3(self.position, "Particle.position")
        self.velocity = _vector3(self.velocity, "Particle.velocity")
        self.force = _vector3(self.force, "Particle.force")


@dataclass(frozen=True)
class Bond:
    """Harmonic bond stretch: U = 0.5 * k * (r - r0)² (r0 in nm)."""

    i: int
    j: int
    k: float
    r0: float

    def __post_init__(self) -> None:
        i = _topology_int(self.i, "Bond.i")
        j = _topology_int(self.j, "Bond.j")
        if i == j:
            raise ValueError(f"Bond atom indices must be distinct, got ({i}, {j})")
        k = _topology_float(self.k, "Bond.k", minimum=0.0)
        r0 = _topology_float(self.r0, "Bond.r0", exclusive_minimum=0.0)
        object.__setattr__(self, "i", i)
        object.__setattr__(self, "j", j)
        object.__setattr__(self, "k", k)
        object.__setattr__(self, "r0", r0)


@dataclass(frozen=True)
class Angle:
    """Harmonic angle bend: U = 0.5 * k_theta * (theta - theta0)² (radians)."""

    i: int
    j: int
    k: int
    k_theta: float
    theta0: float

    def __post_init__(self) -> None:
        i = _topology_int(self.i, "Angle.i")
        j = _topology_int(self.j, "Angle.j")
        k = _topology_int(self.k, "Angle.k")
        if len({i, j, k}) != 3:
            raise ValueError(
                f"Angle atom indices must be distinct, got ({i}, {j}, {k})"
            )
        k_theta = _topology_float(self.k_theta, "Angle.k_theta", minimum=0.0)
        theta0 = _topology_float(self.theta0, "Angle.theta0")
        if theta0 < -1e-12 or theta0 > math.pi + 1e-12:
            raise ValueError(
                f"Angle.theta0 must be in radians within [0, pi], got {self.theta0!r}"
            )
        theta0 = max(0.0, min(math.pi, theta0))
        object.__setattr__(self, "i", i)
        object.__setattr__(self, "j", j)
        object.__setattr__(self, "k", k)
        object.__setattr__(self, "k_theta", k_theta)
        object.__setattr__(self, "theta0", theta0)


@dataclass(frozen=True)
class Dihedral:
    """Proper torsion: U = k_phi * (1 + cos(n * phi - delta)) (radians)."""

    i: int
    j: int
    k: int
    l: int
    k_phi: float
    n: int
    delta: float

    def __post_init__(self) -> None:
        i = _topology_int(self.i, "Dihedral.i")
        j = _topology_int(self.j, "Dihedral.j")
        k = _topology_int(self.k, "Dihedral.k")
        l = _topology_int(self.l, "Dihedral.l")
        if len({i, j, k, l}) != 4:
            raise ValueError(
                f"Dihedral atom indices must be distinct, got ({i}, {j}, {k}, {l})"
            )
        k_phi = _topology_float(self.k_phi, "Dihedral.k_phi", minimum=0.0)
        n = _topology_int(self.n, "Dihedral.n", minimum=1)
        delta = _topology_float(self.delta, "Dihedral.delta")
        object.__setattr__(self, "i", i)
        object.__setattr__(self, "j", j)
        object.__setattr__(self, "k", k)
        object.__setattr__(self, "l", l)
        object.__setattr__(self, "k_phi", k_phi)
        object.__setattr__(self, "n", n)
        object.__setattr__(self, "delta", delta)


@dataclass(frozen=True)
class Improper:
    """Harmonic improper torsion: U = 0.5 * k_improper * (chi - chi0)² (radians)."""

    i: int
    j: int
    k: int
    l: int
    k_improper: float
    chi0: float

    def __post_init__(self) -> None:
        i = _topology_int(self.i, "Improper.i")
        j = _topology_int(self.j, "Improper.j")
        k = _topology_int(self.k, "Improper.k")
        l = _topology_int(self.l, "Improper.l")
        if len({i, j, k, l}) != 4:
            raise ValueError(
                f"Improper atom indices must be distinct, got ({i}, {j}, {k}, {l})"
            )
        k_improper = _topology_float(
            self.k_improper, "Improper.k_improper", minimum=0.0
        )
        chi0 = _topology_float(self.chi0, "Improper.chi0")
        object.__setattr__(self, "i", i)
        object.__setattr__(self, "j", j)
        object.__setattr__(self, "k", k)
        object.__setattr__(self, "l", l)
        object.__setattr__(self, "k_improper", k_improper)
        object.__setattr__(self, "chi0", chi0)


def _bond_key(i: int, j: int) -> tuple[int, int]:
    return (i, j) if i < j else (j, i)


def _angle_key(i: int, j: int, k: int) -> tuple[int, int, int]:
    a, b = (i, k) if i < k else (k, i)
    return (j, a, b)


def _dihedral_key(i: int, j: int, k: int, l: int) -> tuple[int, int, int, int]:
    forward = (i, j, k, l)
    reverse = (l, k, j, i)
    return forward if forward <= reverse else reverse


def _validate_topology_against_particles(system: "System") -> None:
    """Check topology indices against particles and reject duplicate entries."""
    n = len(system.particles)
    for idx, bond in enumerate(system.bonds):
        for atom_idx in (bond.i, bond.j):
            if atom_idx >= n:
                raise ValueError(
                    f"System.bonds[{idx}] references atom index {atom_idx} "
                    f"outside 0..{n - 1}"
                )
    for idx, angle in enumerate(system.angles):
        for atom_idx in (angle.i, angle.j, angle.k):
            if atom_idx >= n:
                raise ValueError(
                    f"System.angles[{idx}] references atom index {atom_idx} "
                    f"outside 0..{n - 1}"
                )
    for idx, dihedral in enumerate(system.dihedrals):
        for atom_idx in (dihedral.i, dihedral.j, dihedral.k, dihedral.l):
            if atom_idx >= n:
                raise ValueError(
                    f"System.dihedrals[{idx}] references atom index {atom_idx} "
                    f"outside 0..{n - 1}"
                )
    for idx, improper in enumerate(system.impropers):
        for atom_idx in (improper.i, improper.j, improper.k, improper.l):
            if atom_idx >= n:
                raise ValueError(
                    f"System.impropers[{idx}] references atom index {atom_idx} "
                    f"outside 0..{n - 1}"
                )

    seen_bonds: set[tuple[int, int]] = set()
    for idx, bond in enumerate(system.bonds):
        key = _bond_key(bond.i, bond.j)
        if key in seen_bonds:
            raise ValueError(
                f"System.bonds[{idx}]: duplicate bond between atoms ({key[0]}, {key[1]})"
            )
        seen_bonds.add(key)
    seen_angles: set[tuple[int, int, int]] = set()
    for idx, angle in enumerate(system.angles):
        key = _angle_key(angle.i, angle.j, angle.k)
        if key in seen_angles:
            raise ValueError(
                f"System.angles[{idx}]: duplicate angle on atoms "
                f"({angle.i}, {angle.j}, {angle.k})"
            )
        seen_angles.add(key)
    seen_dihedrals: set[tuple[int, int, int, int]] = set()
    for idx, dihedral in enumerate(system.dihedrals):
        key = _dihedral_key(dihedral.i, dihedral.j, dihedral.k, dihedral.l)
        if key in seen_dihedrals:
            raise ValueError(
                f"System.dihedrals[{idx}]: duplicate dihedral on atoms "
                f"({dihedral.i}, {dihedral.j}, {dihedral.k}, {dihedral.l})"
            )
        seen_dihedrals.add(key)
    seen_impropers: set[tuple[int, int, int, int]] = set()
    for idx, improper in enumerate(system.impropers):
        key = (improper.i, improper.j, improper.k, improper.l)
        if key in seen_impropers:
            raise ValueError(
                f"System.impropers[{idx}]: duplicate improper on atoms "
                f"({improper.i}, {improper.j}, {improper.k}, {improper.l})"
            )
        seen_impropers.add(key)
    seen_pairs: set[tuple[int, int]] = set()
    for idx, (i, j) in enumerate(system.pairs):
        if not (0 <= i < n and 0 <= j < n):
            raise ValueError(
                f"System.pairs[{idx}] = ({i}, {j}) is out of range for N={n}"
            )
        if i == j:
            raise ValueError(f"System.pairs[{idx}] must connect two distinct atoms")
        key = _bond_key(i, j)
        if key in seen_pairs:
            raise ValueError(f"System.pairs[{idx}]: duplicate nonbonded pair ({i}, {j})")
        seen_pairs.add(key)


@dataclass
class System:
    """Simulation system: particles, periodic box, topology, and dynamic state."""

    particles: list[Particle]
    box: float | None = None
    bonds: list[Bond] = field(default_factory=list)
    angles: list[Angle] = field(default_factory=list)
    dihedrals: list[Dihedral] = field(default_factory=list)
    impropers: list[Improper] = field(default_factory=list)
    step: int = 0
    time: float = 0.0
    virial: float = 0.0
    pairs: list[tuple[int, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.particles = list(self.particles)
        self.bonds = list(self.bonds)
        self.angles = list(self.angles)
        self.dihedrals = list(self.dihedrals)
        self.impropers = list(self.impropers)
        pairs: list[tuple[int, int]] = []
        for pair in self.pairs:
            if isinstance(pair, (str, bytes)) or len(pair) != 2:
                raise ValueError("System.pairs entries must be (i, j) integer pairs")
            pairs.append(
                (
                    _topology_int(pair[0], "System.pairs[i]"),
                    _topology_int(pair[1], "System.pairs[j]"),
                )
            )
        self.pairs = pairs
        if self.box is not None:
            self.box = float(self.box)
            if not np.isfinite(self.box) or self.box <= 0.0:
                raise ValueError(f"System.box must be finite and > 0, got {self.box}")
        self.step = _topology_int(self.step, "System.step")
        self.time = _topology_float(self.time, "System.time", minimum=0.0)
        self.virial = _topology_float(self.virial, "System.virial")
        _validate_topology_against_particles(self)

    @property
    def natoms(self) -> int:
        """Number of particles (legacy-friendly alias)."""
        return len(self.particles)

    @property
    def n_atoms(self) -> int:
        """Number of particles."""
        return len(self.particles)

    def snapshot(self) -> dict[str, Any]:
        """Return a deep, detached copy of the dynamic state.

        The snapshot stores positions, velocities, forces (all as float64 arrays
        of shape ``(N, 3)``), ``step``, ``time``, ``virial``, ``pairs`` and
        ``box`` so that NVE/NVT/NPT simulations can be restored exactly,
        including barostat changes of the periodic box.
        """
        return {
            "positions": np.array([p.position for p in self.particles], dtype=float).reshape(-1, 3),
            "velocities": np.array([p.velocity for p in self.particles], dtype=float).reshape(-1, 3),
            "forces": np.array([p.force for p in self.particles], dtype=float).reshape(-1, 3),
            "step": int(self.step),
            "time": float(self.time),
            "virial": float(self.virial),
            "pairs": [(int(i), int(j)) for i, j in self.pairs],
            "box": None if self.box is None else float(self.box),
        }

    def restore(self, snapshot: dict[str, Any]) -> None:
        """Restore the dynamic state previously produced by :meth:`snapshot`."""
        if not isinstance(snapshot, dict):
            raise ValueError("System.restore expects a snapshot dictionary")
        n = len(self.particles)
        missing = [
            key
            for key in ("positions", "velocities", "forces", "pairs")
            if key not in snapshot
        ]
        if missing:
            raise ValueError(
                "System.restore snapshot is missing required keys: " + ", ".join(missing)
            )
        positions = np.asarray(snapshot["positions"], dtype=float)
        velocities = np.asarray(snapshot["velocities"], dtype=float)
        forces = np.asarray(snapshot["forces"], dtype=float)
        for label, arr in (("positions", positions), ("velocities", velocities), ("forces", forces)):
            if arr.shape != (n, 3):
                raise ValueError(
                    f"Snapshot '{label}' has shape {arr.shape}, expected ({n}, 3)"
                )
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"Snapshot '{label}' contains non-finite values")
        pairs = []
        raw_pairs = snapshot["pairs"]
        if isinstance(raw_pairs, (str, bytes)) or not isinstance(raw_pairs, (list, tuple)):
            raise ValueError("Snapshot 'pairs' must be a list of (i, j) tuples")
        seen_pairs: set[tuple[int, int]] = set()
        for pair in raw_pairs:
            if isinstance(pair, (str, bytes)) or len(pair) != 2:
                raise ValueError("Snapshot 'pairs' entries must be (i, j) tuples")
            i = _topology_int(pair[0], "Snapshot pair i")
            j = _topology_int(pair[1], "Snapshot pair j")
            if not (0 <= i < n and 0 <= j < n):
                raise ValueError(f"Snapshot pair ({i}, {j}) is out of range for N={n}")
            if i == j:
                raise ValueError(f"Snapshot pair ({i}, {j}) must connect distinct atoms")
            key = _bond_key(i, j)
            if key in seen_pairs:
                raise ValueError(f"Snapshot contains duplicate pair ({i}, {j})")
            seen_pairs.add(key)
            pairs.append((i, j))
        box = snapshot.get("box", self.box)
        if box is not None:
            box = float(box)
            if not np.isfinite(box) or box <= 0.0:
                raise ValueError(f"Snapshot 'box' must be finite and > 0, got {box}")
        step = _topology_int(snapshot.get("step", 0), "Snapshot 'step'")
        time = _topology_float(snapshot.get("time", 0.0), "Snapshot 'time'", minimum=0.0)
        virial = _topology_float(snapshot.get("virial", 0.0), "Snapshot 'virial'")

        for p, pos, vel, frc in zip(self.particles, positions, velocities, forces):
            p.position[:] = pos
            p.velocity[:] = vel
            p.force[:] = frc
        self.box = box
        self.step = step
        self.time = time
        self.virial = virial
        self.pairs = pairs
