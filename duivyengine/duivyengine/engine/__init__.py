"""Teaching-native molecular dynamics engine.

Public API is re-exported here for convenient ``from duivyengine.engine import ...``
usage.  The engine core depends only on NumPy.
"""

from .core import (
    BAR_CONV,
    K_B,
    KE_COUL,
    Angle,
    Bond,
    Dihedral,
    Improper,
    Particle,
    System,
)
from .ensembles import (
    BarostatReport,
    BerendsenBarostat,
    BerendsenThermostat,
    ThermostatReport,
    drift,
    half_kick,
    kinetic_energy,
    maxwell_boltzmann_velocities,
    pressure_from_virial,
    temperature,
    wrap_positions,
)
from .geometry import (
    build_pair_list,
    build_verlet_list,
    distance_pbc,
    minimum_image,
    vec_angle,
    vec_dihedral,
    vec_length,
)
from .observables import (
    flatten_sample,
    format_observables_csv,
    frame_pdb,
    observable_value,
    snapshot,
    structure_observables,
)
from .pipeline import Simulation, StepOutcome
from .potentials import (
    AngleTerm,
    BondTerm,
    CoulombTerm,
    DihedralTerm,
    ExternalPotentialTerm,
    ForceEvaluation,
    ForceField,
    ImproperTerm,
    LennardJonesTerm,
    PotentialTerm,
    TermEvaluation,
    angle_energy,
    bond_energy,
    coulomb_pair,
    coulomb_pair_dudr,
    dihedral_energy,
    improper_energy,
    lj_pair,
    lj_pair_dudr,
    lorentz_berthelot,
)
from .registry import (
    ValidationResult,
    builtin_content_dir,
    content_dirs,
    list_lessons,
    list_scenarios,
    load_lesson,
    load_scenario,
    validate_content,
)
from .scenario import Scenario, ScenarioError, ScenarioRunner

__all__ = [
    # constants
    "K_B",
    "KE_COUL",
    "BAR_CONV",
    # core data model
    "Particle",
    "System",
    "Bond",
    "Angle",
    "Dihedral",
    "Improper",
    # geometry
    "minimum_image",
    "distance_pbc",
    "vec_length",
    "vec_angle",
    "vec_dihedral",
    "build_pair_list",
    "build_verlet_list",
    # potentials
    "TermEvaluation",
    "ForceEvaluation",
    "PotentialTerm",
    "LennardJonesTerm",
    "CoulombTerm",
    "BondTerm",
    "AngleTerm",
    "DihedralTerm",
    "ImproperTerm",
    "ExternalPotentialTerm",
    "ForceField",
    "lorentz_berthelot",
    "lj_pair",
    "lj_pair_dudr",
    "coulomb_pair",
    "coulomb_pair_dudr",
    "bond_energy",
    "angle_energy",
    "dihedral_energy",
    "improper_energy",
    # ensembles / integrator
    "kinetic_energy",
    "temperature",
    "pressure_from_virial",
    "maxwell_boltzmann_velocities",
    "half_kick",
    "drift",
    "wrap_positions",
    "ThermostatReport",
    "BarostatReport",
    "BerendsenThermostat",
    "BerendsenBarostat",
    # observables
    "snapshot",
    "structure_observables",
    "observable_value",
    "flatten_sample",
    "format_observables_csv",
    "frame_pdb",
    # pipeline
    "StepOutcome",
    "Simulation",
    # scenario / runner
    "Scenario",
    "ScenarioError",
    "ScenarioRunner",
    # registry
    "ValidationResult",
    "builtin_content_dir",
    "content_dirs",
    "list_scenarios",
    "load_scenario",
    "list_lessons",
    "load_lesson",
    "validate_content",
]
