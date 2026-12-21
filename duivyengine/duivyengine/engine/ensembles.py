"""Integrator primitives, Maxwell-Boltzmann velocities, thermostats and barostats.

Velocity Verlet is decomposed into explicit half-kick and drift primitives so
the white-box pipeline can emit a stage event around every sub-step:

1. ``half_kick(system, dt)``:  v <- v + 0.5 dt F / m
2. ``drift(system, dt)``:      r <- r + dt v
3. (force evaluation at the new positions)
4. ``half_kick(system, dt)``:  v <- v + 0.5 dt F_new / m

Thermostat/barostat implementations follow the Berendsen weak-coupling
formulas quoted in docs/IMPLEMENTATION.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .core import BAR_CONV, K_B, System


def _validate_dt(dt: float) -> float:
    if isinstance(dt, bool):
        raise ValueError("dt must be a finite float > 0")
    dt_f = float(dt)
    if not np.isfinite(dt_f) or dt_f <= 0.0:
        raise ValueError(f"dt must be finite and > 0, got {dt}")
    return dt_f


def kinetic_energy(system: System) -> float:
    """Total kinetic energy ``0.5 Σ m_i |v_i|²`` [kJ/mol]."""
    particles = system.particles
    if not particles:
        return 0.0
    velocities = np.array([p.velocity for p in particles], dtype=float)
    masses = np.array([p.mass for p in particles], dtype=float)
    return float(0.5 * np.sum(masses * np.einsum("ij,ij->i", velocities, velocities)))


def temperature(system: System) -> float:
    """Instantaneous temperature [K] using ``3N - 3`` degrees of freedom.

    Returns 0.0 for systems with one or zero particles (no thermal motion).
    """
    n = len(system.particles)
    if n <= 1:
        return 0.0
    e_kin = kinetic_energy(system)
    return float(2.0 * e_kin / ((3 * n - 3) * K_B))


def pressure_from_virial(
    system: System,
    T: float,
    box: float,
    *,
    virial: float | None = None,
) -> float:
    """Pressure [bar] from the virial theorem.

    ``P = (N k_B T + W / 3) / V * BAR_CONV`` with ``W`` the virial [kJ/mol].
    ``virial`` defaults to ``system.virial``; the optional keyword lets
    diagnostics evaluate a pressure consistent with a supplied
    ``ForceEvaluation`` without mutating the system.
    """
    if box is None:
        raise ValueError("pressure_from_virial requires a periodic box (box is None)")
    box_f = float(box)
    if not np.isfinite(box_f) or box_f <= 0.0:
        raise ValueError(f"box must be finite and > 0, got {box}")
    n = len(system.particles)
    w = float(system.virial) if virial is None else float(virial)
    volume = box_f ** 3
    return float((n * K_B * float(T) + w / 3.0) / volume * BAR_CONV)


def _resolve_rng(rng: np.random.Generator | int | None) -> np.random.Generator:
    if isinstance(rng, np.random.Generator):
        return rng
    if rng is None:
        return np.random.default_rng()
    if isinstance(rng, (int, np.integer)) and not isinstance(rng, bool):
        return np.random.default_rng(int(rng))
    raise TypeError("rng must be a numpy.random.Generator, an integer seed, or None")


def maxwell_boltzmann_velocities(
    system: System,
    T: float,
    rng: np.random.Generator | int | None = None,
) -> None:
    """Assign Maxwell-Boltzmann velocities and remove center-of-mass motion.

    Each Cartesian component is drawn from ``N(0, sqrt(k_B T / m_i))`` using
    the supplied Generator (or a Generator created from an integer seed), then
    the mass-weighted mean velocity is subtracted so total momentum is zero.
    """
    T_f = float(T)
    if not np.isfinite(T_f) or T_f < 0.0:
        raise ValueError(f"temperature must be finite and >= 0, got {T}")
    n = len(system.particles)
    if n == 0:
        return
    gen = _resolve_rng(rng)
    masses = np.array([p.mass for p in system.particles], dtype=float)
    if np.any(masses <= 0.0) or not np.all(np.isfinite(masses)):
        raise ValueError("all particle masses must be finite and > 0")
    if T_f == 0.0:
        velocities = np.zeros((n, 3), dtype=float)
    else:
        sigmas = np.sqrt(K_B * T_f / masses)
        velocities = gen.normal(0.0, 1.0, size=(n, 3)) * sigmas[:, None]
    total_mass = float(np.sum(masses))
    v_cm = np.sum(masses[:, None] * velocities, axis=0) / total_mass
    velocities = velocities - v_cm
    for particle, vel in zip(system.particles, velocities):
        particle.velocity[:] = vel


def half_kick(system: System, dt: float) -> None:
    """Velocity Verlet half kick: ``v <- v + 0.5 * dt * F / m``."""
    dt_f = _validate_dt(dt)
    half = 0.5 * dt_f
    for particle in system.particles:
        particle.velocity[:] = particle.velocity + (half / particle.mass) * particle.force


def drift(system: System, dt: float) -> None:
    """Velocity Verlet drift: ``r <- r + dt * v``."""
    dt_f = _validate_dt(dt)
    for particle in system.particles:
        particle.position[:] = particle.position + dt_f * particle.velocity


def wrap_positions(system: System) -> None:
    """Wrap positions into ``[0, box)`` when a periodic box is defined."""
    if system.box is None:
        return
    box_f = float(system.box)
    if not np.isfinite(box_f) or box_f <= 0.0:
        raise ValueError(f"box must be finite and > 0, got {system.box}")
    for particle in system.particles:
        particle.position[:] = particle.position - box_f * np.floor(
            particle.position / box_f
        )


@dataclass(frozen=True)
class ThermostatReport:
    """Result of one thermostat application."""

    lam: float
    temperature_before: float
    temperature_after: float


class BerendsenThermostat:
    """Berendsen weak-coupling thermostat.

    ``lambda = sqrt(1 + (dt / tau) * (T_target / T - 1))`` scales all
    velocities.  A zero-temperature state or a non-positive square-root
    argument raises a clear ``ValueError`` instead of silently zeroing the
    velocity field (Berendsen scaling cannot create motion).
    """

    def __init__(self, target_temperature: float, tau: float) -> None:
        if isinstance(target_temperature, bool) or isinstance(tau, bool):
            raise ValueError("thermostat parameters must be numeric")
        target = float(target_temperature)
        tau_f = float(tau)
        if not np.isfinite(target) or target <= 0.0:
            raise ValueError(
                f"target_temperature must be finite and > 0, got {target_temperature}"
            )
        if not np.isfinite(tau_f) or tau_f <= 0.0:
            raise ValueError(f"tau must be finite and > 0, got {tau}")
        self.target_temperature = target
        self.tau = tau_f
        self.last_report: ThermostatReport | None = None
        self.temperature_before: float | None = None
        self.temperature_after: float | None = None
        self.last_lambda: float | None = None

    def apply(self, system: System, dt: float) -> ThermostatReport:
        """Scale velocities toward ``target_temperature`` by one Berendsen step."""
        dt_f = _validate_dt(dt)
        t_before = temperature(system)
        if t_before < 1e-12:
            raise ValueError(
                "Berendsen thermostat cannot be applied at zero temperature "
                f"(T={t_before:.3e} K, target={self.target_temperature} K); "
                "assign non-zero velocities or initial_temperature > 0"
            )
        arg = 1.0 + (dt_f / self.tau) * (self.target_temperature / t_before - 1.0)
        if not np.isfinite(arg) or arg <= 0.0:
            raise ValueError(
                "Berendsen thermostat has non-positive sqrt argument "
                f"(arg={arg:.6g}, dt={dt_f:.6g}, tau={self.tau:.6g}, "
                f"T={t_before:.6g} K, target={self.target_temperature} K); "
                "reduce dt/tau"
            )
        lam = float(np.sqrt(arg))
        if lam != 1.0:
            for particle in system.particles:
                particle.velocity[:] = particle.velocity * lam
        t_after = temperature(system)
        report = ThermostatReport(
            lam=lam,
            temperature_before=t_before,
            temperature_after=t_after,
        )
        self.last_report = report
        self.temperature_before = t_before
        self.temperature_after = t_after
        self.last_lambda = lam
        return report


@dataclass(frozen=True)
class BarostatReport:
    """Result of one barostat application."""

    mu: float
    pressure_before: float
    box_before: float
    box_after: float
    floor_applied: bool = False
    min_box: float | None = None
    already_at_floor: bool = False
    note: str | None = None


class BerendsenBarostat:
    """Isotropic Berendsen barostat with a ±1% per-step scaling limit.

    ``mu = [1 - beta * (dt / tau) * (P_target - P)] ** (1/3)`` clipped to
    ``[0.99, 1.01]``.  Positions are scaled about the box center, the cubic box
    length is multiplied by ``mu``, and coordinates are wrapped into the new
    box.  If ``min_box`` is given (the pipeline's minimum-image box floor from
    cutoff/rlist), ``mu`` is further clamped so the box never shrinks below
    ``min_box``.  ``floor_applied`` is true only when the floor actually
    changed ``mu``; when the box is already at the floor a shrink request is
    skipped with ``mu = 1`` and ``already_at_floor = True``.
    """

    def __init__(self, target_pressure: float, tau: float, beta: float) -> None:
        if isinstance(target_pressure, bool) or isinstance(tau, bool) or isinstance(beta, bool):
            raise ValueError("barostat parameters must be numeric")
        p_target = float(target_pressure)
        tau_f = float(tau)
        beta_f = float(beta)
        if not np.isfinite(p_target):
            raise ValueError(f"target_pressure must be finite, got {target_pressure}")
        if not np.isfinite(tau_f) or tau_f <= 0.0:
            raise ValueError(f"tau must be finite and > 0, got {tau}")
        if not np.isfinite(beta_f) or beta_f <= 0.0:
            raise ValueError(f"beta must be finite and > 0, got {beta}")
        self.target_pressure = p_target
        self.tau = tau_f
        self.beta = beta_f
        self.last_report: BarostatReport | None = None
        self.last_mu: float | None = None
        self.pressure_before: float | None = None
        self.box_before: float | None = None
        self.box_after: float | None = None
        self.last_floor_applied: bool = False
        self.last_min_box: float | None = None
        self.last_already_at_floor: bool = False

    def apply(
        self,
        system: System,
        dt: float,
        *,
        min_box: float | None = None,
    ) -> BarostatReport:
        """Apply one isotropic Berendsen pressure-coupling step."""
        dt_f = _validate_dt(dt)
        if system.box is None:
            raise ValueError("BerendsenBarostat requires a periodic box (system.box is None)")
        box_before = float(system.box)
        floor = None if min_box is None else float(min_box)
        if floor is not None and (not np.isfinite(floor) or floor <= 0.0):
            raise ValueError(f"min_box must be finite and > 0, got {min_box}")
        if floor is not None and floor > box_before + 1e-12:
            raise ValueError(
                f"min_box ({floor:.4f}) exceeds current box ({box_before:.4f})"
            )
        t_now = temperature(system)
        p_before = pressure_from_virial(system, t_now, box_before)
        arg = 1.0 - self.beta * (dt_f / self.tau) * (self.target_pressure - p_before)
        mu = float(np.cbrt(arg))
        mu = float(np.clip(mu, 0.99, 1.01))
        floor_applied = False
        already_at_floor = False
        if (
            floor is not None
            and mu < 1.0
            and box_before * mu < floor - 1e-12
        ):
            if box_before <= floor + 1e-9:
                # Already at the floor: skip the shrink without rescaling.
                mu = 1.0
                already_at_floor = True
            else:
                mu_clamped = float(np.clip(floor / box_before, 0.99, 1.01))
                floor_applied = mu_clamped != mu
                mu = mu_clamped
        center = box_before / 2.0
        for particle in system.particles:
            particle.position[:] = center + (particle.position - center) * mu
        system.box = box_before * mu
        wrap_positions(system)
        box_after = float(system.box)
        note: str | None = None
        if floor_applied:
            note = "box scaling clamped by safe minimum-image floor"
        elif already_at_floor:
            note = "box already at safe minimum-image floor; shrink skipped"
        report = BarostatReport(
            mu=mu,
            pressure_before=p_before,
            box_before=box_before,
            box_after=box_after,
            floor_applied=floor_applied,
            min_box=floor,
            already_at_floor=already_at_floor,
            note=note,
        )
        self.last_report = report
        self.last_mu = mu
        self.pressure_before = p_before
        self.box_before = box_before
        self.box_after = box_after
        self.last_floor_applied = floor_applied
        self.last_min_box = floor
        self.last_already_at_floor = already_at_floor
        return report
