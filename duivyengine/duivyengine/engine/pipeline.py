"""White-box simulation pipeline: explicit stages, events, hooks, snapshot/restore.

One Velocity Verlet step executes in this fixed order:

1. neighbor-list check / rebuild at step start (fixed stride plus conservative
   displacement/box-change criterion for Verlet-list scenarios)
2. half kick (``half_kick_1``)
3. drift (``drift``)
4. coordinate wrap into the periodic box (when a box is defined)
5. post-drift neighbor-list check (displacement / box safety)
6. force / energy / virial evaluation (``force_eval``)
7. second half kick (``half_kick_2``)
8. optional Berendsen thermostat (``thermostat``)
9. optional Berendsen barostat (``barostat``), followed immediately by a
   neighbor-list safety check and a fresh force/energy/virial evaluation at
   the scaled coordinates/box so that stored forces, virial, pressure and
   samples are instantaneous and consistent with the new box
10. advance ``step`` and ``time``

The initial forces are evaluated during construction so step 1 starts from the
exact force at ``r(0)`` without an extra kick.  Initial positions are wrapped
into the periodic box before the initial pair list, forces, frame 0 and
observables are produced.
"""

from __future__ import annotations

import copy
import math
import numbers
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .core import Angle, Bond, Dihedral, Improper, Particle, System
from .ensembles import (
    BerendsenBarostat,
    BerendsenThermostat,
    drift,
    half_kick,
    maxwell_boltzmann_velocities,
    pressure_from_virial,
    temperature,
    wrap_positions,
)
from .geometry import (
    BOX_MARGIN,
    build_pair_list,
    build_verlet_list,
    distance_pbc,
    excluded_pairs,
    minimum_image,
    resolve_verlet_rlist,
)
from .observables import frame_pdb as render_frame_pdb
from .observables import snapshot
from .potentials import (
    AngleTerm,
    BondTerm,
    CoulombTerm,
    DihedralTerm,
    ForceEvaluation,
    ForceField,
    ImproperTerm,
    LennardJonesTerm,
)

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids circular import at runtime
    from .scenario import Scenario


@dataclass
class StepOutcome:
    """Outcome of one runner step: stage events plus sample/frame flags."""

    events: list[dict[str, Any]] = field(default_factory=list)
    sampled: bool = False
    framed: bool = False


def _build_system(system_config: Mapping[str, Any]) -> System:
    particles = [
        Particle(
            name=str(atom["name"]),
            mass=float(atom["mass"]),
            charge=float(atom["charge"]),
            position=np.array(atom["position"], dtype=float),
            velocity=np.array(atom["velocity"], dtype=float),
            sigma=float(atom["sigma"]),
            epsilon=float(atom["epsilon"]),
        )
        for atom in system_config["atoms"]
    ]
    bonds = [
        Bond(int(b["i"]), int(b["j"]), float(b["k"]), float(b["r0"]))
        for b in system_config["bonds"]
    ]
    angles = [
        Angle(
            int(a["i"]),
            int(a["j"]),
            int(a["k"]),
            float(a["k_theta"]),
            float(a["theta0"]),
        )
        for a in system_config["angles"]
    ]
    dihedrals = [
        Dihedral(
            int(d["i"]),
            int(d["j"]),
            int(d["k"]),
            int(d["l"]),
            float(d["k_phi"]),
            int(d["n"]),
            float(d["delta"]),
        )
        for d in system_config["dihedrals"]
    ]
    impropers = [
        Improper(
            int(imp["i"]),
            int(imp["j"]),
            int(imp["k"]),
            int(imp["l"]),
            float(imp["k_improper"]),
            float(imp["chi0"]),
        )
        for imp in system_config["impropers"]
    ]
    box_raw = system_config["box"]
    box = None if box_raw is None else float(box_raw)
    return System(
        particles=particles,
        box=box,
        bonds=bonds,
        angles=angles,
        dihedrals=dihedrals,
        impropers=impropers,
    )


def _build_force_field(system: System, config: Mapping[str, Any]) -> ForceField:
    nonbonded = config["nonbonded"]
    terms = []
    if nonbonded["lj"]:
        terms.append(LennardJonesTerm())
    if nonbonded["coulomb"]:
        terms.append(CoulombTerm())
    if system.bonds:
        terms.append(BondTerm())
    if system.angles:
        terms.append(AngleTerm())
    if system.dihedrals:
        terms.append(DihedralTerm())
    if system.impropers:
        terms.append(ImproperTerm())
    cutoff = nonbonded["cutoff"]
    return ForceField(terms, cutoff=None if cutoff is None else float(cutoff))


def _topology_min_box(system: System) -> float | None:
    """Conservative minimum periodic box protecting bonded-topology geometry.

    All topology entries define connected atom components.  For each component
    the maximum initial minimum-image pair distance (and the largest bond
    equilibrium length ``r0``) gives a topology span; the floor is
    ``2 * span + 0.2 nm`` (0.1 nm safety margin on each half box), so that
    bonds/angles/dihedrals and their minimum-image vectors cannot wrap and
    collapse when an NPT barostat compresses a bonded system.
    """
    if system.box is None or len(system.particles) < 2:
        return None
    adjacency: dict[int, set[int]] = {}
    has_topology = False

    def connect(a: int, b: int) -> None:
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)

    for bond in system.bonds:
        has_topology = True
        connect(int(bond.i), int(bond.j))
    for angle in system.angles:
        has_topology = True
        connect(int(angle.i), int(angle.j))
        connect(int(angle.j), int(angle.k))
    for dihedral in system.dihedrals:
        has_topology = True
        connect(int(dihedral.i), int(dihedral.j))
        connect(int(dihedral.j), int(dihedral.k))
        connect(int(dihedral.k), int(dihedral.l))
    for improper in system.impropers:
        has_topology = True
        connect(int(improper.i), int(improper.j))
        connect(int(improper.j), int(improper.k))
        connect(int(improper.k), int(improper.l))
        connect(int(improper.l), int(improper.i))
    if not has_topology:
        return None

    positions = np.array([p.position for p in system.particles], dtype=float)
    max_span = 0.0
    visited: set[int] = set()
    for start in sorted(adjacency):
        if start in visited:
            continue
        component: list[int] = []
        stack = [start]
        visited.add(start)
        while stack:
            node = stack.pop()
            component.append(node)
            for neighbor in adjacency.get(node, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    stack.append(neighbor)
        for idx_a in range(len(component)):
            for idx_b in range(idx_a + 1, len(component)):
                i = component[idx_a]
                j = component[idx_b]
                dr = distance_pbc(positions[i], positions[j], system.box)
                max_span = max(max_span, float(np.linalg.norm(dr)))
    max_bond_r0 = max((float(bond.r0) for bond in system.bonds), default=0.0)
    max_span = max(max_span, max_bond_r0)
    return 2.0 * max_span + 0.2


def _validate_evaluation_dict(evaluation_data: Any) -> ForceEvaluation:
    if not isinstance(evaluation_data, Mapping):
        raise ValueError("restore_state 'evaluation' must be a mapping")
    for key in ("total_energy", "term_energies", "virial"):
        if key not in evaluation_data:
            raise ValueError(f"restore_state evaluation is missing required key {key!r}")
    total = float(evaluation_data["total_energy"])
    virial = float(evaluation_data["virial"])
    if not math.isfinite(total) or not math.isfinite(virial):
        raise ValueError("restore_state evaluation contains non-finite energy/virial")
    raw_terms = evaluation_data["term_energies"]
    if not isinstance(raw_terms, Mapping):
        raise ValueError("restore_state evaluation 'term_energies' must be a mapping")
    terms: dict[str, float] = {}
    for name, value in raw_terms.items():
        fval = float(value)
        if not math.isfinite(fval):
            raise ValueError(
                f"restore_state evaluation term {name!r} is non-finite: {value!r}"
            )
        terms[str(name)] = fval
    return ForceEvaluation(total_energy=total, term_energies=terms, virial=virial)


class Simulation:
    """White-box MD simulation constructed from a validated scenario."""

    def __init__(
        self,
        scenario: "Scenario | Mapping[str, Any]",
        *,
        overrides: Mapping[str, Any] | None = None,
        steps: int | None = None,
        dt: float | None = None,
        seed: int | None = None,
        sample_stride: int | None = None,
        frame_stride: int | None = None,
    ) -> None:
        from .scenario import Scenario, ScenarioError  # local import avoids cycle

        if isinstance(scenario, Mapping):
            scenario = Scenario.from_dict(scenario)
        if not isinstance(scenario, Scenario):
            raise TypeError("Simulation expects a Scenario or a scenario mapping")
        self.scenario = scenario
        config = scenario.resolve_config(
            overrides=overrides, steps=steps, dt=dt, seed=seed
        )
        self.config: dict[str, Any] = config
        run_config = config["run"]
        nonbonded_config = config["nonbonded"]
        system_config = config["system"]

        self.system = _build_system(system_config)
        # Wrap initial coordinates into the periodic box before building pairs,
        # evaluating forces, or producing frame 0 / sample 0.
        if self.system.box is not None:
            wrap_positions(self.system)

        self.dt = float(run_config["dt"])
        self.seed = int(run_config["seed"])
        self.ensemble = str(run_config["ensemble"])
        self.total_steps = int(run_config["steps"])
        if sample_stride is None:
            effective_sample_stride = int(run_config["sample_stride"])
        else:
            if isinstance(sample_stride, bool) or not isinstance(
                sample_stride, numbers.Integral
            ):
                raise ScenarioError(
                    f"sample_stride must be a positive integer, got {sample_stride!r}"
                )
            effective_sample_stride = int(sample_stride)
            if effective_sample_stride < 1:
                raise ScenarioError(
                    f"sample_stride must be a positive integer, got {sample_stride!r}"
                )
        self.sample_stride = effective_sample_stride
        # Keep the effective runtime config consistent with the override.
        run_config["sample_stride"] = effective_sample_stride
        if frame_stride is None:
            effective_frame_stride = int(run_config["frame_stride"])
        else:
            if isinstance(frame_stride, bool) or not isinstance(
                frame_stride, numbers.Integral
            ):
                raise ScenarioError(
                    f"frame_stride must be a positive integer, got {frame_stride!r}"
                )
            effective_frame_stride = int(frame_stride)
            if effective_frame_stride < 1:
                raise ScenarioError(
                    f"frame_stride must be a positive integer, got {frame_stride!r}"
                )
        self.frame_stride = effective_frame_stride
        run_config["frame_stride"] = effective_frame_stride
        self.use_neighbor_list = bool(nonbonded_config["use_neighbor_list"])
        self.cutoff = (
            None
            if nonbonded_config["cutoff"] is None
            else float(nonbonded_config["cutoff"])
        )
        self.rlist = (
            None if nonbonded_config["rlist"] is None else float(nonbonded_config["rlist"])
        )
        self.neighbor_rebuild = int(nonbonded_config["neighbor_rebuild"])
        self._nonbonded_enabled = bool(
            nonbonded_config["lj"] or nonbonded_config["coulomb"]
        )

        thermostat_config = run_config["thermostat"]
        self.thermostat: BerendsenThermostat | None = (
            None
            if thermostat_config is None
            else BerendsenThermostat(
                thermostat_config["target_temperature"], thermostat_config["tau"]
            )
        )
        barostat_config = run_config["barostat"]
        self.barostat: BerendsenBarostat | None = (
            None
            if barostat_config is None
            else BerendsenBarostat(
                barostat_config["target_pressure"],
                barostat_config["tau"],
                barostat_config["beta"],
            )
        )

        rng = np.random.default_rng(self.seed)
        initial_temperature = run_config["initial_temperature"]
        if initial_temperature is not None:
            maxwell_boltzmann_velocities(self.system, float(initial_temperature), rng)
        if self.thermostat is not None and temperature(self.system) <= 1e-12:
            raise ScenarioError(
                "NVT/NPT thermostat requires a non-zero initial kinetic temperature; "
                "use initial_temperature > 0 or non-zero initial velocities"
            )

        self.force_field = _build_force_field(self.system, config)

        # Resolve the effective neighbor-list radius and the minimum-image box
        # floor once, from the validated initial configuration.
        self._effective_rlist: float | None = None
        self._neighbor_skin: float | None = None
        if self.use_neighbor_list:
            if self.cutoff is None:  # pragma: no cover - rejected by Scenario
                raise ScenarioError("use_neighbor_list requires a positive cutoff")
            _rcut, effective = resolve_verlet_rlist(
                self.cutoff, self.rlist, self.system.box
            )
            self._effective_rlist = effective
            self._neighbor_skin = effective - _rcut
        radii = [
            value
            for value in (self.cutoff, self._effective_rlist, self.rlist)
            if value is not None
        ]
        self.safe_min_box: float | None = None
        if self.system.box is not None:
            floors: list[float] = []
            if radii:
                floors.append(2.0 * (max(radii) + BOX_MARGIN) + 1e-6)
            topology_floor = _topology_min_box(self.system)
            if topology_floor is not None:
                floors.append(topology_floor)
            if floors:
                self.safe_min_box = min(max(floors), float(self.system.box))

        self._neighbor_reference_positions: np.ndarray | None = None
        self._neighbor_reference_box: float | None = None

        self._build_pairs()
        # Initial force/energy at r(0) so step 1 can use it without an extra kick.
        self._last_evaluation: ForceEvaluation = self.force_field.evaluate(self.system)
        self._reset_neighbor_reference()

        self.overrides_applied: dict[str, Any] = {}
        if overrides:
            values = scenario.parameter_values(config)
            for name in overrides:
                param = scenario.parameter_definition(str(name))
                key = param["key"]
                if key in values:
                    self.overrides_applied[key] = copy.deepcopy(values[key])
                else:  # pragma: no cover - defensive
                    self.overrides_applied[key] = copy.deepcopy(overrides[name])

    # -- pair-list / neighbor-list helpers ----------------------------------

    def _build_pairs(self) -> list[tuple[int, int]]:
        if not self._nonbonded_enabled:
            self.system.pairs = []
        elif self.use_neighbor_list:
            self.system.pairs = build_verlet_list(
                self.system, self.cutoff, self._effective_rlist
            )
        else:
            # All non-excluded pairs; cutoff is applied inside nonbonded terms.
            self.system.pairs = build_pair_list(self.system, None)
        return self.system.pairs

    def _reset_neighbor_reference(self) -> None:
        if not self.use_neighbor_list:
            self._neighbor_reference_positions = None
            self._neighbor_reference_box = None
            return
        n = len(self.system.particles)
        if n:
            positions = np.array(
                [p.position.copy() for p in self.system.particles], dtype=float
            ).reshape(n, 3)
        else:
            positions = np.zeros((0, 3), dtype=float)
        self._neighbor_reference_positions = positions
        self._neighbor_reference_box = self.system.box

    def _max_neighbor_displacement(self) -> float:
        if self._neighbor_reference_positions is None:
            return math.inf
        n = len(self.system.particles)
        if n == 0:
            return 0.0
        positions = np.array([p.position for p in self.system.particles], dtype=float)
        delta = positions - self._neighbor_reference_positions
        if self.system.box is not None:
            delta = minimum_image(delta, self.system.box)
        return float(np.max(np.sqrt(np.einsum("ij,ij->i", delta, delta))))

    def _neighbor_box_changed(self) -> bool:
        if (
            not self.use_neighbor_list
            or self._neighbor_reference_box is None
            or self.system.box is None
            or self._effective_rlist is None
            or self._neighbor_skin is None
        ):
            return False
        ratio = abs(float(self.system.box) / float(self._neighbor_reference_box) - 1.0)
        return ratio * self._effective_rlist > 0.5 * self._neighbor_skin

    def _maybe_rebuild_neighbor_list(
        self,
        step: int,
        events: list[dict[str, Any]],
        *,
        phase: str,
        schedule: bool = False,
    ) -> bool:
        if not (self._nonbonded_enabled and self.use_neighbor_list):
            return False
        reason: str | None = None
        if schedule and (step - 1) % self.neighbor_rebuild == 0:
            reason = "schedule"
        if reason is None:
            if self._neighbor_reference_positions is None:
                reason = "initial"
            elif self._neighbor_skin is not None:
                # Conservative Verlet criterion: trigger when the largest
                # single-atom displacement since the last build exceeds half
                # the skin (two atoms can approach by up to twice this amount).
                max_disp = self._max_neighbor_displacement()
                if max_disp > 0.5 * self._neighbor_skin:
                    reason = "displacement"
                elif self._neighbor_box_changed():
                    reason = "box_change"
        if reason is None:
            return False
        pairs = build_verlet_list(self.system, self.cutoff, self._effective_rlist)
        self.system.pairs = pairs
        self._reset_neighbor_reference()
        events.append(
            {
                "event": "stage",
                "stage": "neighbor_list",
                "step": step,
                "pairs": len(pairs),
                "mode": "verlet",
                "phase": phase,
                "reason": reason,
            }
        )
        return True

    def _scale_neighbor_reference(self, mu: float, box_before: float) -> None:
        """Scale the material neighbor reference together with barostat coordinates."""
        if self._neighbor_reference_positions is None or mu == 1.0:
            return
        center = box_before / 2.0
        reference = center + (self._neighbor_reference_positions - center) * mu
        if self.system.box is not None:
            box = float(self.system.box)
            reference = reference - box * np.floor(reference / box)
        self._neighbor_reference_positions = reference

    # -- hooks --------------------------------------------------------------

    def sample(self) -> dict[str, Any]:
        """Return the observable snapshot for the current state."""
        return snapshot(self.system, self._last_evaluation)

    def frame_pdb(self) -> str:
        """Return a single-frame PDB text for the current state."""
        return render_frame_pdb(self.system, int(self.system.step))

    # -- integration --------------------------------------------------------

    def step(self) -> list[dict[str, Any]]:
        """Advance one Velocity Verlet step and return JSON-serializable events."""
        next_step = int(self.system.step) + 1
        events: list[dict[str, Any]] = []

        # 1. Start-of-step neighbor check/rebuild (fixed stride + displacement).
        if self._nonbonded_enabled:
            if self.use_neighbor_list:
                self._maybe_rebuild_neighbor_list(
                    next_step, events, phase="start", schedule=True
                )
            elif next_step == 1:
                events.append(
                    {
                        "event": "stage",
                        "stage": "neighbor_list",
                        "step": next_step,
                        "pairs": len(self.system.pairs),
                        "mode": "all_pairs",
                        "phase": "start",
                        "reason": "initial",
                    }
                )

        # 2. First half kick with the force at the start-of-step positions.
        half_kick(self.system, self.dt)
        events.append({"event": "stage", "stage": "half_kick_1", "step": next_step})

        # 3. Drift.
        drift(self.system, self.dt)
        events.append({"event": "stage", "stage": "drift", "step": next_step})

        # 4. Wrap coordinates into the periodic box when defined.
        if self.system.box is not None:
            wrap_positions(self.system)

        # 5. Post-drift neighbor check (contract requirement): rebuild if the
        #    displacement/skin or box criterion demands it before force eval.
        if self._nonbonded_enabled and self.use_neighbor_list:
            self._maybe_rebuild_neighbor_list(next_step, events, phase="post_drift")

        # 6. Force / energy / virial at the new positions.
        evaluation = self.force_field.evaluate(self.system)
        self._last_evaluation = evaluation
        events.append(
            {
                "event": "stage",
                "stage": "force_eval",
                "step": next_step,
                "total_energy": float(evaluation.total_energy),
                "term_energies": {
                    str(name): float(value)
                    for name, value in evaluation.term_energies.items()
                },
                "virial": float(evaluation.virial),
            }
        )

        # 7. Second half kick with the new force.
        half_kick(self.system, self.dt)
        events.append({"event": "stage", "stage": "half_kick_2", "step": next_step})

        # 8. Berendsen thermostat.
        if self.thermostat is not None:
            report = self.thermostat.apply(self.system, self.dt)
            events.append(
                {
                    "event": "stage",
                    "stage": "thermostat",
                    "step": next_step,
                    "lambda": float(report.lam),
                    "temperature_before": float(report.temperature_before),
                    "temperature_after": float(report.temperature_after),
                    "target_temperature": float(self.thermostat.target_temperature),
                    "tau": float(self.thermostat.tau),
                }
            )

        # 9. Berendsen barostat (+ immediate re-evaluation for instantaneous
        #    forces/energy/virial and consistent next half-kick/sampling).
        if self.barostat is not None:
            report_b = self.barostat.apply(
                self.system, self.dt, min_box=self.safe_min_box
            )
            self._scale_neighbor_reference(report_b.mu, report_b.box_before)
            barostat_event: dict[str, Any] = {
                "event": "stage",
                "stage": "barostat",
                "step": next_step,
                "mu": float(report_b.mu),
                "box_before": float(report_b.box_before),
                "box_after": float(report_b.box_after),
                "pressure_before": float(report_b.pressure_before),
                "target_pressure": float(self.barostat.target_pressure),
                "tau": float(self.barostat.tau),
                "beta": float(self.barostat.beta),
                "min_box": None if report_b.min_box is None else float(report_b.min_box),
                "floor_applied": bool(report_b.floor_applied),
                "already_at_floor": bool(report_b.already_at_floor),
            }
            if report_b.note is not None:
                barostat_event["note"] = report_b.note
            events.append(barostat_event)
            if report_b.mu != 1.0:
                if self._nonbonded_enabled and self.use_neighbor_list:
                    self._maybe_rebuild_neighbor_list(
                        next_step, events, phase="post_barostat"
                    )
                post_evaluation = self.force_field.evaluate(self.system)
                self._last_evaluation = post_evaluation
            else:
                post_evaluation = self._last_evaluation
            barostat_event["energy_after"] = float(post_evaluation.total_energy)
            barostat_event["virial_after"] = float(post_evaluation.virial)
            barostat_event["term_energies_after"] = {
                str(name): float(value)
                for name, value in post_evaluation.term_energies.items()
            }
            barostat_event["pressure_after"] = float(
                pressure_from_virial(
                    self.system, temperature(self.system), self.system.box
                )
            )

        # 10. Advance clock and step counter.
        self.system.step = next_step
        self.system.time = float(self.system.time) + self.dt
        return events

    # -- state persistence --------------------------------------------------

    def snapshot_state(self) -> dict[str, Any]:
        """Capture dynamic state (system, evaluation, neighbor reference).

        Berendsen coupling is stateless (instantaneous T/P only) and the RNG
        is used only during initialization, so no RNG/coupling state is needed
        for exact deterministic continuation.
        """
        evaluation = self._last_evaluation
        state: dict[str, Any] = {
            "system": self.system.snapshot(),
            "evaluation": {
                "total_energy": float(evaluation.total_energy),
                "term_energies": {
                    str(name): float(value)
                    for name, value in evaluation.term_energies.items()
                },
                "virial": float(evaluation.virial),
            },
        }
        if self._neighbor_reference_positions is not None:
            state["neighbor_reference"] = {
                "positions": self._neighbor_reference_positions.copy(),
                "box": self._neighbor_reference_box,
            }
        return state

    def restore_state(self, state: Mapping[str, Any]) -> None:
        """Restore a state produced by :meth:`snapshot_state`.

        Restore is defensive against partial or externally supplied snapshots:

        - ``evaluation`` is validated structurally if present, but the stored
          energy/virial values are never trusted: a fresh force-field
          evaluation is always computed from the restored positions/box/pairs.
        - In neighbor-list mode, a missing ``pairs`` or ``neighbor_reference``
          triggers a fresh pair-list build and reference reset (the old pair
          list cannot be combined with a freshly reset reference).  Explicit
          pair lists are checked for structural/exclusion/active-pair
          consistency and rebuilt if inconsistent; reference displacement and
          box-change invariants are also verified.
        - In all-pairs mode (or when nonbonded interactions are disabled) the
          canonical pair list is reconstructed from the restored topology.
        - Fully consistent neighbor-list snapshots keep their exact reference
          and pair list (so continuation including event scheduling is exact);
          only the evaluation is recomputed deterministically.
        - Malformed snapshot structures raise ``ValueError``.
        """
        if not isinstance(state, Mapping) or "system" not in state:
            raise ValueError("restore_state expects a state dict with a 'system' snapshot")
        system_snapshot = state["system"]
        if not isinstance(system_snapshot, Mapping):
            raise ValueError("restore_state 'system' snapshot must be a mapping")
        evaluation_data = state.get("evaluation")
        if evaluation_data is not None:
            # Reject malformed evaluation payloads; recomputed values below.
            _validate_evaluation_dict(evaluation_data)
        missing_snapshot_keys = [
            key
            for key in ("positions", "velocities", "forces", "box", "step", "time", "virial")
            if key not in system_snapshot
        ]
        if missing_snapshot_keys:
            raise ValueError(
                "restore_state 'system' snapshot is missing required keys: "
                + ", ".join(missing_snapshot_keys)
            )
        reference_raw = state.get("neighbor_reference")
        ref_positions: np.ndarray | None = None
        ref_box: float | None = None
        if reference_raw is not None:
            ref_positions, ref_box = self._validate_neighbor_reference_payload(
                reference_raw
            )

        has_pairs = "pairs" in system_snapshot
        snapshot_for_restore = dict(system_snapshot)
        if not has_pairs:
            snapshot_for_restore["pairs"] = []
        self.system.restore(snapshot_for_restore)

        if not self._nonbonded_enabled:
            self.system.pairs = []
            self._reset_neighbor_reference()
        elif not self.use_neighbor_list:
            # Canonical all-pairs list: ignore/repair any supplied pair list.
            self.system.pairs = build_pair_list(self.system, None)
            self._reset_neighbor_reference()
        else:
            rebuild = not has_pairs or ref_positions is None
            if not rebuild and self.system.box is not None and ref_box is None:
                rebuild = True
            if not rebuild:
                self._neighbor_reference_positions = ref_positions.copy()
                self._neighbor_reference_box = ref_box
                if not self._neighbor_pairs_consistent():
                    rebuild = True
                elif (
                    self._neighbor_skin is not None
                    and self._max_neighbor_displacement() > 0.5 * self._neighbor_skin
                ):
                    rebuild = True
                elif self._neighbor_box_changed():
                    rebuild = True
            if rebuild:
                self._build_pairs()
                self._reset_neighbor_reference()

        # Always refresh forces/energy/virial: stale finite evaluations supplied
        # by external callers are never accepted.
        self._last_evaluation = self.force_field.evaluate(self.system)

    def _validate_neighbor_reference_payload(
        self,
        reference: Mapping[str, Any],
    ) -> tuple[np.ndarray, float | None]:
        if not isinstance(reference, Mapping) or "positions" not in reference:
            raise ValueError("restore_state 'neighbor_reference' must contain positions")
        ref_positions = np.asarray(reference["positions"], dtype=float)
        n = len(self.system.particles)
        if ref_positions.shape != (n, 3):
            raise ValueError(
                "restore_state 'neighbor_reference' positions have shape "
                f"{ref_positions.shape}, expected ({n}, 3)"
            )
        if not np.all(np.isfinite(ref_positions)):
            raise ValueError(
                "restore_state 'neighbor_reference' positions must be finite"
            )
        ref_box = reference.get("box")
        if ref_box is not None:
            ref_box = float(ref_box)
            if not math.isfinite(ref_box) or ref_box <= 0.0:
                raise ValueError(
                    f"restore_state neighbor_reference box must be > 0, got {ref_box}"
                )
        if self.system.box is None and ref_box is not None:
            raise ValueError(
                "restore_state 'neighbor_reference.box' must be null for a "
                "non-periodic system"
            )
        return ref_positions.copy(), ref_box

    def _neighbor_pairs_consistent(self) -> bool:
        """Check restored neighbor-list invariants against current geometry."""
        pairs = list(self.system.pairs)
        n = len(self.system.particles)
        if any(not (0 <= i < j < n) for i, j in pairs):
            return False
        if pairs != sorted(pairs):
            return False
        excluded = excluded_pairs(self.system)
        if any(pair in excluded for pair in pairs):
            return False
        if self.cutoff is None or self._effective_rlist is None:
            return False
        if n >= 2:
            r_check = min(
                self._effective_rlist,
                self.cutoff + max(1e-12, abs(self.cutoff) * 1e-12),
            )
            saved_pairs = list(self.system.pairs)
            try:
                needed = build_pair_list(self.system, r_check)
            finally:
                # build_pair_list mutates system.pairs; keep the restored list.
                self.system.pairs = saved_pairs
            if not set(needed).issubset(set(pairs)):
                return False
        return True
