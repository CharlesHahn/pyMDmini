"""Observables and diagnostics: energies, T/P, structure, snapshot, PDB, CSV.

The snapshot schema is the contract consumed by the web runtime and content
observables:

``{step, time, energy: {potential, kinetic, total, terms}, temperature,
virial, pressure, structure}``.

``structure`` contains minimum-image bond lengths (nm), angles/dihedrals/
impropers (degrees) with keys ``bond_i_j``, ``angle_i_j_k``,
``dihedral_i_j_k_l``, ``improper_i_j_k_l``; when a periodic box is defined it
also contains ``box_length`` (nm).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np

from .core import System
from .ensembles import kinetic_energy, pressure_from_virial
from .ensembles import temperature as calc_temperature
from .geometry import distance_pbc, vec_angle, vec_dihedral, vec_length
from .potentials import ForceEvaluation

# Periodic-table symbols for two-letter element inference (title case).
_TWO_LETTER_ELEMENTS = frozenset(
    {
        "He", "Li", "Be", "Ne", "Na", "Mg", "Al", "Si", "Cl", "Ar", "Ca", "Sc",
        "Ti", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se",
        "Br", "Kr", "Rb", "Sr", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag",
        "Cd", "In", "Sn", "Sb", "Te", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd",
        "Pm", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Hf",
        "Ta", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi", "Po", "At",
        "Rn", "Fr", "Ra", "Ac", "Th", "Pa", "Np", "Pu", "Am", "Cm", "Bk", "Cf",
        "Es", "Fm", "Md", "No", "Lr", "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds",
        "Rg", "Cn", "Nh", "Fl", "Mc", "Lv", "Ts", "Og",
    }
)


def structure_observables(system: System) -> dict[str, float]:
    """Compute bond/angle/dihedral/improper structure observables.

    Bond lengths are in nm; angles, dihedrals and impropers are in degrees.
    When ``system.box`` is not ``None`` the dict also contains
    ``"box_length"`` in nm.
    """
    box = system.box
    particles = system.particles
    structure: dict[str, float] = {}

    for bond in system.bonds:
        i, j = int(bond.i), int(bond.j)
        r = distance_pbc(particles[i].position, particles[j].position, box)
        structure[f"bond_{i}_{j}"] = float(vec_length(r))

    for angle in system.angles:
        i, j, k = int(angle.i), int(angle.j), int(angle.k)
        r_ji = distance_pbc(particles[i].position, particles[j].position, box)
        r_jk = distance_pbc(particles[k].position, particles[j].position, box)
        structure[f"angle_{i}_{j}_{k}"] = float(np.degrees(vec_angle(r_ji, r_jk)))

    for dihedral in system.dihedrals:
        i, j, k, l = (
            int(dihedral.i),
            int(dihedral.j),
            int(dihedral.k),
            int(dihedral.l),
        )
        r_ij = distance_pbc(particles[j].position, particles[i].position, box)
        r_jk = distance_pbc(particles[k].position, particles[j].position, box)
        r_kl = distance_pbc(particles[l].position, particles[k].position, box)
        phi = vec_dihedral(r_ij, r_jk, r_kl)
        structure[f"dihedral_{i}_{j}_{k}_{l}"] = float(np.degrees(phi))

    for improper in system.impropers:
        i, j, k, l = (
            int(improper.i),
            int(improper.j),
            int(improper.k),
            int(improper.l),
        )
        r_ij = distance_pbc(particles[j].position, particles[i].position, box)
        r_jk = distance_pbc(particles[k].position, particles[j].position, box)
        r_kl = distance_pbc(particles[l].position, particles[k].position, box)
        chi = vec_dihedral(r_ij, r_jk, r_kl)
        structure[f"improper_{i}_{j}_{k}_{l}"] = float(np.degrees(chi))

    if box is not None:
        structure["box_length"] = float(box)
    return structure


def snapshot(
    system: System,
    force_evaluation: ForceEvaluation,
    temperature: float | None = None,
) -> dict[str, Any]:
    """Return the JSON-serializable observable snapshot of ``system``.

    Parameters
    ----------
    system:
        Current simulation state (positions/velocities/box/topology).
    force_evaluation:
        Latest force-field evaluation supplying potential energy, term
        energies and virial.
    temperature:
        Optional precomputed temperature [K]; computed from velocities when
        omitted.
    """
    if temperature is None:
        temp = calc_temperature(system)
    else:
        temp = float(temperature)
    e_pot = float(force_evaluation.total_energy)
    e_kin = kinetic_energy(system)
    terms = {str(name): float(value) for name, value in force_evaluation.term_energies.items()}
    virial = float(force_evaluation.virial)
    pressure: float | None = None
    if system.box is not None:
        pressure = pressure_from_virial(system, temp, system.box, virial=virial)
    return {
        "step": int(system.step),
        "time": float(system.time),
        "energy": {
            "potential": e_pot,
            "kinetic": e_kin,
            "total": e_pot + e_kin,
            "terms": terms,
        },
        "temperature": temp,
        "virial": virial,
        "pressure": pressure,
        "structure": structure_observables(system),
    }


def observable_value(sample: Mapping[str, Any], key: str) -> Any:
    """Resolve a dotted observable key (e.g. ``energy.terms.bond``) in a sample."""
    if not isinstance(key, str) or not key:
        raise KeyError("observable key must be a non-empty string")
    current: Any = sample
    for part in key.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        else:
            raise KeyError(f"observable key not found: {key!r}")
    return current


def flatten_sample(sample: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested snapshot dictionaries using dot-separated keys."""
    flat: dict[str, Any] = {}
    for key, value in sample.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, Mapping):
            flat.update(flatten_sample(value, path))
        else:
            flat[path] = value
    return flat


def format_observables_csv(samples: Iterable[Mapping[str, Any]]) -> str:
    """Format snapshots as a wide CSV with one row per sample."""
    sample_list = list(samples)
    if not sample_list:
        return ""
    rows = [flatten_sample(sample) for sample in sample_list]
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(fieldnames)
    for row in rows:
        writer.writerow(["" if row.get(key) is None else row.get(key) for key in fieldnames])
    return buffer.getvalue()


def _element_symbol(name: str) -> str:
    """Infer a PDB element symbol from an atom name (case-insensitive).

    Two-letter element names such as ``Ar``/``AR``, ``Cl``/``CL`` or ``Na``
    are recognized regardless of the case used in the atom name; otherwise
    the first letter is used (e.g. ``OW`` -> ``O``, ``HW1`` -> ``H``).
    """
    letters = "".join(ch for ch in name if ch.isalpha())
    if not letters:
        return "X"
    if len(letters) >= 2:
        candidate = letters[:2].capitalize()
        if candidate in _TWO_LETTER_ELEMENTS:
            return candidate
    return letters[0].upper()


def _atom_name_field(name: str, element: str) -> str:
    raw = name.strip() or element
    if len(element) == 2:
        return f"{raw:<4s}"[:4]
    return f" {raw:<3s}"[:4]


def _cryst1_line(box_nm: float) -> str:
    box_angstrom = float(box_nm) * 10.0
    a = b = c = box_angstrom
    return (
        f"CRYST1{a:9.3f}{b:9.3f}{c:9.3f}"
        f"{90.0:7.2f}{90.0:7.2f}{90.0:7.2f} {'P 1':<11s}{1:4d}"
    )


def frame_pdb(system: System, step: int) -> str:
    """Return a single-frame PDB text (coordinates in Å, box in Å).

    Records: ``TITLE``, optional ``CRYST1`` (when ``system.box`` is set),
    ``MODEL``, ``ATOM``, ``CONECT`` for bonds, and ``ENDMDL``.  No trailing
    ``END`` is emitted so that concatenating frames yields a valid multi-model
    trajectory PDB.
    """
    lines: list[str] = []
    lines.append(f"TITLE     DuIvyEngine frame step {int(step)}")
    if system.box is not None:
        lines.append(_cryst1_line(system.box))
    lines.append(f"MODEL     {int(step) + 1:4d}")

    n = len(system.particles)
    for index, particle in enumerate(system.particles):
        serial = index + 1
        element = _element_symbol(particle.name)
        name_field = _atom_name_field(particle.name, element)
        x, y, z = (float(v) * 10.0 for v in particle.position)
        line = (
            f"ATOM  {serial:5d} {name_field} {'MOL':>3s} A{1:4d}    "
            f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{0.00:6.2f}"
            f"          {element:>2s}"
        )
        lines.append(line)

    adjacency: dict[int, set[int]] = {}
    for bond in system.bonds:
        i, j = int(bond.i), int(bond.j)
        if 0 <= i < n and 0 <= j < n and i != j:
            a, b = i + 1, j + 1
            adjacency.setdefault(a, set()).add(b)
            adjacency.setdefault(b, set()).add(a)
    for serial in sorted(adjacency):
        partners = sorted(adjacency[serial])
        for start in range(0, len(partners), 4):
            chunk = partners[start : start + 4]
            lines.append("CONECT" + f"{serial:5d}" + "".join(f"{p:5d}" for p in chunk))

    lines.append("ENDMDL")
    return "\n".join(lines) + "\n"
