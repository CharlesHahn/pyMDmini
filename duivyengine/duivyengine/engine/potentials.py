"""Potentials and forces: potential terms, vectorized kernels, ForceField.

Each term is independent and returns ``TermEvaluation(energy, forces, virial)``
without mutating the particles.  ``ForceField.evaluate`` clears and accumulates
all term forces into ``particle.force`` and updates ``system.virial`` using the
translation-invariant virial convention ``W = Σ r_ij · F_ij`` for internal
terms (equivalently ``-dU/dλ`` under uniform coordinate scaling).

Scalar reference functions (``lj_pair``, ``coulomb_pair`` and friends) sit next
to the vectorized kernels so the formulas can be read and finite-difference
checked one by one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence, runtime_checkable

import numpy as np

from .core import KE_COUL, System
from .geometry import distance_pbc, minimum_image, vec_dihedral, vec_length

#: Distances below this threshold [nm] are treated as overlapping / singular.
_R_MIN = 1e-10
#: Threshold for active LJ parameters / charges.
_PARAM_EPS = 1e-12
#: Near-collinear angle tolerance: gradient is singular at sin(theta) = 0.
_ANGLE_SIN_TOL = 1e-4
#: Relative cross-product tolerance for collinear dihedral geometries.
_DIHEDRAL_SIN_TOL = 1e-8


@dataclass
class TermEvaluation:
    """Result of evaluating a single potential term."""

    energy: float
    forces: np.ndarray
    virial: float


@dataclass
class ForceEvaluation:
    """Aggregate result of a force-field evaluation."""

    total_energy: float
    term_energies: dict[str, float]
    virial: float


# ---------------------------------------------------------------------------
# Scalar reference formulas (teaching / finite-difference checks)
# ---------------------------------------------------------------------------


def lorentz_berthelot(
    sigma_i: float,
    sigma_j: float,
    epsilon_i: float,
    epsilon_j: float,
) -> tuple[float, float]:
    """Lorentz-Berthelot combining rules: arithmetic σ, geometric ε."""
    return 0.5 * (sigma_i + sigma_j), float(np.sqrt(epsilon_i * epsilon_j))


def lj_pair(r: float, sigma: float, epsilon: float) -> float:
    """12-6 Lennard-Jones pair energy ``4 ε [(σ/r)^12 - (σ/r)^6]`` [kJ/mol]."""
    if r <= 0.0:
        raise ValueError("lj_pair requires r > 0")
    sr6 = (sigma / r) ** 6
    return float(4.0 * epsilon * (sr6 * sr6 - sr6))


def lj_pair_dudr(r: float, sigma: float, epsilon: float) -> float:
    """Radial derivative ``dU/dr`` of the LJ pair potential [kJ/(mol·nm)]."""
    if r <= 0.0:
        raise ValueError("lj_pair_dudr requires r > 0")
    sr6 = (sigma / r) ** 6
    return float(24.0 * epsilon * (sr6 - 2.0 * sr6 * sr6) / r)


def coulomb_pair(r: float, qi: float, qj: float) -> float:
    """Coulomb pair energy ``k_e q_i q_j / r`` [kJ/mol]."""
    if r <= 0.0:
        raise ValueError("coulomb_pair requires r > 0")
    return float(KE_COUL * qi * qj / r)


def coulomb_pair_dudr(r: float, qi: float, qj: float) -> float:
    """Radial derivative ``dU/dr`` of the Coulomb pair potential."""
    if r <= 0.0:
        raise ValueError("coulomb_pair_dudr requires r > 0")
    return float(-KE_COUL * qi * qj / (r * r))


def bond_energy(r: float, k: float, r0: float) -> float:
    """Harmonic bond energy ``0.5 k (r - r0)^2`` [kJ/mol]."""
    return float(0.5 * k * (r - r0) ** 2)


def angle_energy(theta: float, k_theta: float, theta0: float) -> float:
    """Harmonic angle energy ``0.5 k_theta (theta - theta0)^2`` [kJ/mol]."""
    return float(0.5 * k_theta * (theta - theta0) ** 2)


def dihedral_energy(phi: float, k_phi: float, n: int | float, delta: float) -> float:
    """Proper dihedral energy ``k_phi [1 + cos(n phi - delta)]`` [kJ/mol]."""
    return float(k_phi * (1.0 + np.cos(n * phi - delta)))


def improper_energy(chi: float, k_improper: float, chi0: float) -> float:
    """Harmonic improper energy ``0.5 k_improper (chi - chi0)^2`` [kJ/mol]."""
    return float(0.5 * k_improper * (chi - chi0) ** 2)


# ---------------------------------------------------------------------------
# Shared vectorized pair geometry
# ---------------------------------------------------------------------------


@dataclass
class _PairGeometry:
    idx_i: np.ndarray
    idx_j: np.ndarray
    dr: np.ndarray  # minimum-image vector from j to i, shape (M, 3)
    r: np.ndarray  # pair distances, shape (M,)
    active: np.ndarray  # boolean mask for non-overlapping / within cutoff pairs
    overlap: np.ndarray  # boolean mask for overlapping pairs (r <= _R_MIN)


def _raise_overlap(term_name: str, geom: _PairGeometry, mask: np.ndarray) -> None:
    """Raise a descriptive error for an overlapping active nonbonded pair."""
    if np.any(mask):
        pos = int(np.flatnonzero(mask)[0])
        i = int(geom.idx_i[pos])
        j = int(geom.idx_j[pos])
        raise ValueError(
            f"{term_name}: atoms {i} and {j} overlap at r={geom.r[pos]:.3e} nm; "
            "nonbonded potential is singular"
        )


def _pair_geometry(system: System, cutoff: float | None) -> _PairGeometry | None:
    """Gather pair displacements for ``system.pairs`` with minimum image."""
    pairs = system.pairs
    if not pairs:
        return None
    n = len(system.particles)
    idx_i = np.fromiter((int(pair[0]) for pair in pairs), dtype=np.int64, count=len(pairs))
    idx_j = np.fromiter((int(pair[1]) for pair in pairs), dtype=np.int64, count=len(pairs))
    if idx_i.min() < 0 or idx_i.max() >= n or idx_j.min() < 0 or idx_j.max() >= n:
        raise IndexError(f"system.pairs contains an index outside 0..{n - 1}")
    positions = np.array([p.position for p in system.particles], dtype=float)
    dr = positions[idx_i] - positions[idx_j]
    if system.box is not None:
        dr = minimum_image(dr, system.box)
    r = np.sqrt(np.einsum("ij,ij->i", dr, dr))
    overlap = r <= _R_MIN
    active = ~overlap
    if cutoff is not None:
        active &= r <= float(cutoff)
    return _PairGeometry(
        idx_i=idx_i,
        idx_j=idx_j,
        dr=dr,
        r=r,
        active=active,
        overlap=overlap,
    )


def _validate_cutoff(cutoff: float | None) -> float | None:
    if cutoff is None:
        return None
    if isinstance(cutoff, bool):
        raise ValueError("cutoff must be a float > 0")
    cutoff_f = float(cutoff)
    if not np.isfinite(cutoff_f) or cutoff_f <= 0.0:
        raise ValueError(f"cutoff must be finite and > 0, got {cutoff}")
    return cutoff_f


# ---------------------------------------------------------------------------
# Potential terms
# ---------------------------------------------------------------------------


@runtime_checkable
class PotentialTerm(Protocol):
    """Protocol implemented by every potential term."""

    name: str

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        """Return energy, forces per particle and virial for ``system``."""
        ...


@dataclass
class LennardJonesTerm:
    """Short-range 12-6 Lennard-Jones nonbonded term with Lorentz-Berthelot.

    Cutoff convention (legacy teaching convention, intentionally preserved)
    ----------------------------------------------------------------------
    Pairs with ``r > cutoff`` contribute zero energy and force, but the
    potential is **not shifted** by ``U(rc)`` and **not switched** to zero at
    ``r = cutoff``.  The pair potential therefore has a discontinuity
    ``ΔU = U(rc)`` when a pair crosses the cutoff.  In NVE simulations this
    produces a small cumulative energy drift (approximately independent of
    ``dt``; it is a cutoff artefact, not an integrator error), largest at low
    temperature / small energy scale and in dense fluids with many cutoff
    crossings.  The
    unshifted convention is kept so lesson initial energies and narratives
    match the legacy ``pymdmini`` content; shifting/switching would require
    updating the content expectations together with the physics.
    """

    name: str = "lj"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        cutoff_f = _validate_cutoff(cutoff)
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        geom = _pair_geometry(system, cutoff_f)
        if geom is None:
            return TermEvaluation(0.0, forces, 0.0)

        sigma = np.array([p.sigma for p in system.particles], dtype=float)
        epsilon = np.array([p.epsilon for p in system.particles], dtype=float)
        params_active = (
            (sigma[geom.idx_i] > _PARAM_EPS)
            & (sigma[geom.idx_j] > _PARAM_EPS)
            & (epsilon[geom.idx_i] > _PARAM_EPS)
            & (epsilon[geom.idx_j] > _PARAM_EPS)
        )
        _raise_overlap("LennardJonesTerm", geom, geom.overlap & params_active)
        active = geom.active & params_active
        if not np.any(active):
            return TermEvaluation(0.0, forces, 0.0)

        i_act = geom.idx_i[active]
        j_act = geom.idx_j[active]
        dr = geom.dr[active]
        r = geom.r[active]
        sigma_ij = 0.5 * (sigma[i_act] + sigma[j_act])
        epsilon_ij = np.sqrt(epsilon[i_act] * epsilon[j_act])

        sr6 = (sigma_ij / r) ** 6
        sr6_sq = sr6 * sr6
        pair_energies = 4.0 * epsilon_ij * (sr6_sq - sr6)
        # F_i = coeff * dr, with coeff = 24 ε (2 sr6² - sr6) / r²
        coeff = 24.0 * epsilon_ij * (2.0 * sr6_sq - sr6) / (r * r)
        fvec = coeff[:, None] * dr
        np.add.at(forces, i_act, fvec)
        np.add.at(forces, j_act, -fvec)
        virial = float(np.sum(np.einsum("ij,ij->i", dr, fvec)))
        return TermEvaluation(float(np.sum(pair_energies)), forces, virial)


@dataclass
class CoulombTerm:
    """Electrostatic pair term with Coulomb's law and a short-range cutoff.

    Like :class:`LennardJonesTerm`, the cutoff is a hard, unshifted truncation:
    pairs above cutoff are omitted while pairs at/below cutoff carry the full
    ``k_e q_i q_j / r`` interaction; see the LJ term docstring for the
    discontinuity at ``rc`` and its effect on NVE energy-drift diagnostics.
    """

    name: str = "coulomb"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        cutoff_f = _validate_cutoff(cutoff)
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        geom = _pair_geometry(system, cutoff_f)
        if geom is None:
            return TermEvaluation(0.0, forces, 0.0)

        charge = np.array([p.charge for p in system.particles], dtype=float)
        params_active = (
            (np.abs(charge[geom.idx_i]) > _PARAM_EPS)
            & (np.abs(charge[geom.idx_j]) > _PARAM_EPS)
        )
        _raise_overlap("CoulombTerm", geom, geom.overlap & params_active)
        active = geom.active & params_active
        if not np.any(active):
            return TermEvaluation(0.0, forces, 0.0)

        i_act = geom.idx_i[active]
        j_act = geom.idx_j[active]
        dr = geom.dr[active]
        r = geom.r[active]
        qiqj = charge[i_act] * charge[j_act]
        pair_energies = KE_COUL * qiqj / r
        # F_i = k_e q_i q_j / r³ * dr
        coeff = KE_COUL * qiqj / (r * r * r)
        fvec = coeff[:, None] * dr
        np.add.at(forces, i_act, fvec)
        np.add.at(forces, j_act, -fvec)
        virial = float(np.sum(np.einsum("ij,ij->i", dr, fvec)))
        return TermEvaluation(float(np.sum(pair_energies)), forces, virial)


@dataclass
class BondTerm:
    """Harmonic bond-stretch term over ``system.bonds``."""

    name: str = "bond"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        if not system.bonds:
            return TermEvaluation(0.0, forces, 0.0)
        box = system.box
        energy = 0.0
        virial = 0.0
        for bond in system.bonds:
            i, j = int(bond.i), int(bond.j)
            dr = distance_pbc(system.particles[i].position, system.particles[j].position, box)
            r = vec_length(dr)
            if r < _R_MIN:
                raise ValueError(
                    f"BondTerm: atoms {i} and {j} coincide (r={r:.3e} nm); "
                    "bond force direction is undefined"
                )
            energy += bond_energy(r, bond.k, bond.r0)
            f_i = (-bond.k * (r - bond.r0) / r) * dr
            forces[i] += f_i
            forces[j] -= f_i
            virial += float(np.dot(dr, f_i))
        return TermEvaluation(float(energy), forces, float(virial))


@dataclass
class AngleTerm:
    """Harmonic angle-bending term over ``system.angles``."""

    name: str = "angle"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        if not system.angles:
            return TermEvaluation(0.0, forces, 0.0)
        box = system.box
        energy = 0.0
        virial = 0.0
        for angle in system.angles:
            i, j, k = int(angle.i), int(angle.j), int(angle.k)
            ri, rj, rk = (
                system.particles[i].position,
                system.particles[j].position,
                system.particles[k].position,
            )
            r_ji = distance_pbc(ri, rj, box)
            r_jk = distance_pbc(rk, rj, box)
            d_ji = vec_length(r_ji)
            d_jk = vec_length(r_jk)
            if d_ji < _R_MIN or d_jk < _R_MIN:
                raise ValueError(
                    f"AngleTerm: atoms ({i}, {j}, {k}) have a zero-length arm "
                    f"(|r_ji|={d_ji:.3e}, |r_jk|={d_jk:.3e} nm); angle is undefined"
                )
            cos_theta = float(np.dot(r_ji, r_jk) / (d_ji * d_jk))
            cos_theta = min(1.0, max(-1.0, cos_theta))
            theta = float(np.arccos(cos_theta))
            sin_theta = float(np.sin(theta))
            if sin_theta < _ANGLE_SIN_TOL:
                raise ValueError(
                    f"AngleTerm: atoms ({i}, {j}, {k}) are nearly collinear "
                    f"(theta={np.degrees(theta):.6f} deg); angle gradient is singular"
                )
            energy += angle_energy(theta, angle.k_theta, angle.theta0)
            dU_dtheta = angle.k_theta * (theta - angle.theta0)
            r_ji_hat = r_ji / d_ji
            r_jk_hat = r_jk / d_jk
            dtheta_dri = (cos_theta * r_ji_hat - r_jk_hat) / (d_ji * sin_theta)
            dtheta_drk = (cos_theta * r_jk_hat - r_ji_hat) / (d_jk * sin_theta)
            f_i = -dU_dtheta * dtheta_dri
            f_k = -dU_dtheta * dtheta_drk
            f_j = -(f_i + f_k)
            forces[i] += f_i
            forces[j] += f_j
            forces[k] += f_k
            virial += float(np.dot(r_ji, f_i) + np.dot(r_jk, f_k))
        return TermEvaluation(float(energy), forces, float(virial))


def _dihedral_geometry_checked(
    r_ij: np.ndarray,
    r_jk: np.ndarray,
    r_kl: np.ndarray,
    label: str,
) -> tuple[float, float, np.ndarray, np.ndarray, float, float, float, float]:
    """Validate dihedral geometry and return ``(phi, d, n1, n2, n1², n2², α, β)``."""
    l_ij = vec_length(r_ij)
    d = vec_length(r_jk)
    l_kl = vec_length(r_kl)
    if min(l_ij, d, l_kl) < _R_MIN:
        raise ValueError(
            f"{label}: zero-length bond vector (|r_ij|={l_ij:.3e}, "
            f"|r_jk|={d:.3e}, |r_kl|={l_kl:.3e} nm); dihedral is undefined"
        )
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)
    n1_sq = float(np.dot(n1, n1))
    n2_sq = float(np.dot(n2, n2))
    if n1_sq <= (_DIHEDRAL_SIN_TOL * l_ij * d) ** 2 or n2_sq <= (
        _DIHEDRAL_SIN_TOL * d * l_kl
    ) ** 2:
        raise ValueError(
            f"{label}: atoms are collinear or nearly collinear; "
            "dihedral angle and gradient are undefined"
        )
    alpha = float(np.dot(r_ij, r_jk)) / (d * d)
    beta = float(np.dot(r_kl, r_jk)) / (d * d)
    phi = vec_dihedral(r_ij, r_jk, r_kl)
    return phi, d, n1, n2, n1_sq, n2_sq, alpha, beta


def _dihedral_forces(
    n1: np.ndarray,
    n2: np.ndarray,
    n1_sq: float,
    n2_sq: float,
    d: float,
    alpha: float,
    beta: float,
    dU_dphi: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact four-atom Cartesian forces ``F_m = dU/dφ · g_m``.

    The analytic gradient ``g_m = -∂φ/∂r_m`` follows the standard Blondel &
    Karplus expression quoted in docs/IMPLEMENTATION.md.  Geometry has
    already been validated by :func:`_dihedral_geometry_checked`.
    """
    g_i = (d / n1_sq) * n1
    g_l = -(d / n2_sq) * n2
    g_j = -g_i - (d * alpha / n1_sq) * n1 - (d * beta / n2_sq) * n2
    g_k = -g_l + (d * alpha / n1_sq) * n1 + (d * beta / n2_sq) * n2

    return dU_dphi * g_i, dU_dphi * g_j, dU_dphi * g_k, dU_dphi * g_l


def _dihedral_vectors(
    system: System,
    i: int,
    j: int,
    k: int,
    l: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Chain vectors for i-j-k-l using minimum-image distances."""
    box = system.box
    positions = system.particles
    r_ij = distance_pbc(positions[j].position, positions[i].position, box)
    r_jk = distance_pbc(positions[k].position, positions[j].position, box)
    r_kl = distance_pbc(positions[l].position, positions[k].position, box)
    return r_ij, r_jk, r_kl


@dataclass
class DihedralTerm:
    """Proper torsion term ``U = k_phi [1 + cos(n phi - delta)]``."""

    name: str = "dihedral"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        if not system.dihedrals:
            return TermEvaluation(0.0, forces, 0.0)
        energy = 0.0
        virial = 0.0
        for dihedral in system.dihedrals:
            i, j, k, l = int(dihedral.i), int(dihedral.j), int(dihedral.k), int(dihedral.l)
            r_ij, r_jk, r_kl = _dihedral_vectors(system, i, j, k, l)
            phi, d, n1, n2, n1_sq, n2_sq, alpha, beta = _dihedral_geometry_checked(
                r_ij,
                r_jk,
                r_kl,
                f"DihedralTerm: atoms ({i}, {j}, {k}, {l})",
            )
            dU_dphi = -dihedral.k_phi * dihedral.n * np.sin(
                dihedral.n * phi - dihedral.delta
            )
            energy += dihedral_energy(phi, dihedral.k_phi, dihedral.n, dihedral.delta)
            f_i, f_j, f_k, f_l = _dihedral_forces(
                n1, n2, n1_sq, n2_sq, d, alpha, beta, float(dU_dphi)
            )
            forces[i] += f_i
            forces[j] += f_j
            forces[k] += f_k
            forces[l] += f_l
            virial += float(
                -np.dot(r_ij, f_i) + np.dot(r_jk, f_k) + np.dot(r_jk + r_kl, f_l)
            )
        return TermEvaluation(float(energy), forces, float(virial))


@dataclass
class ImproperTerm:
    """Harmonic improper torsion ``U = 0.5 k_improper (chi - chi0)^2``."""

    name: str = "improper"

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        if not system.impropers:
            return TermEvaluation(0.0, forces, 0.0)
        energy = 0.0
        virial = 0.0
        for improper in system.impropers:
            i, j, k, l = int(improper.i), int(improper.j), int(improper.k), int(improper.l)
            r_ij, r_jk, r_kl = _dihedral_vectors(system, i, j, k, l)
            chi, d, n1, n2, n1_sq, n2_sq, alpha, beta = _dihedral_geometry_checked(
                r_ij,
                r_jk,
                r_kl,
                f"ImproperTerm: atoms ({i}, {j}, {k}, {l})",
            )
            dU_dchi = improper.k_improper * (chi - improper.chi0)
            energy += improper_energy(chi, improper.k_improper, improper.chi0)
            f_i, f_j, f_k, f_l = _dihedral_forces(
                n1, n2, n1_sq, n2_sq, d, alpha, beta, float(dU_dchi)
            )
            forces[i] += f_i
            forces[j] += f_j
            forces[k] += f_k
            forces[l] += f_l
            virial += float(
                -np.dot(r_ij, f_i) + np.dot(r_jk, f_k) + np.dot(r_jk + r_kl, f_l)
            )
        return TermEvaluation(float(energy), forces, float(virial))


class ExternalPotentialTerm:
    """Adapter wrapping a callable (toy model or ML potential) as a term.

    ``potential(system)`` must return one of:

    - mapping with ``"energy"`` and ``"forces"`` (optional ``"virial"``);
    - tuple ``(energy, forces)`` or ``(energy, forces, virial)``;
    - object with ``energy``, ``forces`` and optional ``virial`` attributes.

    ``forces`` is an ``(N, 3)`` array in kJ/(mol·nm).  If no virial is supplied,
    the virial is computed as ``Σ_i r_i · F_i`` (the uniform-scaling derivative
    ``-dU/dλ``), which keeps the pressure diagnostic consistent for external
    fields.
    """

    def __init__(self, potential: Callable[[System], Any], *, name: str = "external") -> None:
        if not callable(potential):
            raise TypeError("ExternalPotentialTerm requires a callable potential(system)")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("ExternalPotentialTerm name must be a non-empty string")
        self.potential = potential
        self.name = name

    def evaluate(self, system: System, cutoff: float | None = None) -> TermEvaluation:
        result = self.potential(system)
        energy: Any = None
        forces: Any = None
        virial: Any = None
        if isinstance(result, Mapping):
            if "energy" in result:
                energy = result["energy"]
            elif "total_energy" in result:
                energy = result["total_energy"]
            forces = result.get("forces")
            virial = result.get("virial")
        elif hasattr(result, "energy") and hasattr(result, "forces"):
            energy = result.energy
            forces = result.forces
            virial = getattr(result, "virial", None)
        elif isinstance(result, tuple):
            if len(result) == 2:
                energy, forces = result
            elif len(result) >= 3:
                energy, forces, virial = result[0], result[1], result[2]
            else:
                raise ValueError(
                    "ExternalPotentialTerm tuple result must be (energy, forces[, virial])"
                )
        else:
            raise TypeError(
                "ExternalPotentialTerm callable must return a mapping, tuple or object "
                "providing energy and forces"
            )
        if energy is None or forces is None:
            raise ValueError("ExternalPotentialTerm callable must provide both energy and forces")
        n = len(system.particles)
        force_arr = np.asarray(forces, dtype=float)
        if force_arr.shape != (n, 3):
            raise ValueError(
                f"ExternalPotentialTerm forces shape {force_arr.shape}, expected ({n}, 3)"
            )
        if not np.all(np.isfinite(force_arr)):
            raise ValueError("ExternalPotentialTerm forces contain non-finite values")
        if virial is None:
            positions = np.array([p.position for p in system.particles], dtype=float)
            virial_val = float(np.sum(positions * force_arr))
        else:
            virial_val = float(virial)
        energy_val = float(energy)
        if not math.isfinite(energy_val):
            raise ValueError(
                f"ExternalPotentialTerm {self.name!r}: non-finite energy {energy_val!r}"
            )
        if not math.isfinite(virial_val):
            raise ValueError(
                f"ExternalPotentialTerm {self.name!r}: non-finite virial {virial_val!r}"
            )
        return TermEvaluation(energy_val, force_arr.copy(), virial_val)


@dataclass
class ForceField:
    """Ordered collection of potential terms with a shared nonbonded cutoff."""

    terms: Sequence[PotentialTerm]
    cutoff: float | None = None

    def __post_init__(self) -> None:
        self.terms = list(self.terms)
        self.cutoff = _validate_cutoff(self.cutoff)
        names: set[str] = set()
        for term in self.terms:
            name = getattr(term, "name", None)
            if not isinstance(name, str) or not name:
                raise ValueError(f"potential term {term!r} must have a non-empty string name")
            if name in names:
                raise ValueError(f"duplicate potential term name: {name!r}")
            names.add(name)

    def evaluate(self, system: System) -> ForceEvaluation:
        """Evaluate all terms, set ``system.virial`` and every particle force."""
        n = len(system.particles)
        forces = np.zeros((n, 3), dtype=float)
        term_energies: dict[str, float] = {}
        total_energy = 0.0
        virial = 0.0
        for term in self.terms:
            # Explicit finiteness checks below raise descriptive errors; keep
            # NumPy from emitting duplicate overflow/invalid RuntimeWarnings.
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                result = term.evaluate(system, self.cutoff)
            arr = np.asarray(result.forces, dtype=float)
            if arr.shape != (n, 3):
                raise ValueError(
                    f"term {term.name!r} returned forces shape {arr.shape}, expected ({n}, 3)"
                )
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"term {term.name!r} returned non-finite forces")
            forces += arr
            energy = float(result.energy)
            if not math.isfinite(energy):
                raise ValueError(
                    f"term {term.name!r} returned non-finite energy {energy!r}"
                )
            term_virial = float(result.virial)
            if not math.isfinite(term_virial):
                raise ValueError(
                    f"term {term.name!r} returned non-finite virial {term_virial!r}"
                )
            term_energies[term.name] = energy
            total_energy += energy
            virial += term_virial

        if not math.isfinite(total_energy):
            raise ValueError(
                f"ForceField total energy is non-finite: {total_energy!r}"
            )
        if not math.isfinite(virial):
            raise ValueError(f"ForceField total virial is non-finite: {virial!r}")
        if not np.all(np.isfinite(forces)):
            raise ValueError("ForceField accumulated forces are non-finite")
        for particle, force in zip(system.particles, forces):
            particle.force[:] = force
        system.virial = float(virial)
        return ForceEvaluation(
            total_energy=float(total_energy),
            term_energies=term_energies,
            virial=float(virial),
        )
