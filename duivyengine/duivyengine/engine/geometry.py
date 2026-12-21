"""Periodic boundary conditions, minimum image, internal coordinates, neighbor lists.

All vectors follow the conventional chain orientation used by the topology:
``r_ij = r_j - r_i``, ``r_jk = r_k - r_j``, ``r_kl = r_l - r_k`` for a bonded
sequence i-j-k-l.  The dihedral angle uses the standard convention
``phi = atan2((n1 × n2) · r_jk_hat, n1 · n2)`` with ``n1 = r_ij × r_jk`` and
``n2 = r_jk × r_kl`` so that cis is 0 and trans is ±180 degrees.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .core import System

#: Default neighbor-list skin [nm].
DEFAULT_SKIN = 0.05
#: Safety margin from the minimum-image limit box/2 [nm].
BOX_MARGIN = 0.01
#: Tolerance below which a vector is treated as zero-length.
_EPS = 1e-12


def _as_vector(value: Any, label: str) -> np.ndarray:
    arr = np.asarray(value, dtype=float)
    if arr.shape != (3,):
        raise ValueError(f"{label} must be a 3-component vector, got shape {arr.shape}")
    return arr


def minimum_image(dr: np.ndarray, box: float | None) -> np.ndarray:
    """Apply the minimum-image convention to displacement vector(s).

    ``dr`` may have shape ``(3,)`` or ``(M, 3)``.  When ``box`` is ``None`` the
    input is returned unchanged (copied if it is already a float array).
    """
    arr = np.asarray(dr, dtype=float)
    if box is None:
        return arr.copy()
    box_f = float(box)
    if not np.isfinite(box_f) or box_f <= 0.0:
        raise ValueError(f"box must be finite and > 0, got {box}")
    return arr - box_f * np.round(arr / box_f)


def distance_pbc(r_i: Any, r_j: Any, box: float | None) -> np.ndarray:
    """Minimum-image displacement vector from ``r_j`` to ``r_i`` [nm].

    ``dr = r_i - r_j`` with each Cartesian component wrapped into
    ``[-box/2, box/2]`` when a periodic cubic box is present.
    """
    ri = _as_vector(r_i, "r_i")
    rj = _as_vector(r_j, "r_j")
    return minimum_image(ri - rj, box)


def vec_length(vec: Any) -> float:
    """Euclidean norm ``|vec|``."""
    arr = _as_vector(vec, "vec")
    return float(np.sqrt(np.dot(arr, arr)))


def vec_angle(r_ji: Any, r_jk: Any) -> float:
    """Bond angle at the central atom [radians].

    ``r_ji = r_i - r_j`` and ``r_jk = r_k - r_j`` point away from the central
    atom j.  Returns 0.0 for degenerate zero-length vectors.
    """
    a = _as_vector(r_ji, "r_ji")
    b = _as_vector(r_jk, "r_jk")
    la = float(np.sqrt(np.dot(a, a)))
    lb = float(np.sqrt(np.dot(b, b)))
    if la < _EPS or lb < _EPS:
        return 0.0
    cos_theta = float(np.dot(a, b) / (la * lb))
    cos_theta = min(1.0, max(-1.0, cos_theta))
    return float(np.arccos(cos_theta))


def vec_dihedral(r_ij: Any, r_jk: Any, r_kl: Any) -> float:
    """Dihedral angle [radians] in ``[-pi, pi]`` from three chain vectors.

    ``r_ij = r_j - r_i``, ``r_jk = r_k - r_j``, ``r_kl = r_l - r_k``.
    The formula is scale-invariant in all three bond vectors (only directions
    enter, through the normalized middle bond axis and the cross products).
    Returns 0.0 if the middle bond is zero-length.
    """
    v1 = _as_vector(r_ij, "r_ij")
    v2 = _as_vector(r_jk, "r_jk")
    v3 = _as_vector(r_kl, "r_kl")
    d_jk = float(np.sqrt(np.dot(v2, v2)))
    if d_jk < _EPS:
        return 0.0
    n1 = np.cross(v1, v2)
    n2 = np.cross(v2, v3)
    y = float(np.dot(np.cross(n1, n2), v2 / d_jk))
    x = float(np.dot(n1, n2))
    return float(np.arctan2(y, x))


def _excluded_pairs(system: System) -> set[tuple[int, int]]:
    """Return nonbonded exclusion pairs (1-2, 1-3, 1-4), canonicalized i < j.

    1-2 and 1-3/1-4 relations follow the bond graph up to graph distance three
    (the physical definition of 1-2/1-3/1-4 exclusions), and also honor explicit
    angle endpoints (1-3) and dihedral endpoints (1-4) from the topology lists.
    """
    n = len(system.particles)
    excluded: set[tuple[int, int]] = set()
    adjacency: dict[int, set[int]] = {}

    def add_pair(a: int, b: int) -> None:
        if a == b:
            return
        if 0 <= a < n and 0 <= b < n:
            excluded.add((a, b) if a < b else (b, a))

    for bond in system.bonds:
        i, j = int(bond.i), int(bond.j)
        add_pair(i, j)
        adjacency.setdefault(i, set()).add(j)
        adjacency.setdefault(j, set()).add(i)

    for angle in system.angles:
        add_pair(int(angle.i), int(angle.k))

    for dihedral in system.dihedrals:
        add_pair(int(dihedral.i), int(dihedral.l))

    # Bond-graph BFS up to distance 3 catches all 1-2/1-3/1-4 pairs even when
    # the topology lists only a subset of angles/dihedrals.
    for start in range(n):
        visited = {start}
        frontier = [start]
        for _depth in range(3):
            next_frontier: list[int] = []
            for node in frontier:
                for nb in adjacency.get(node, ()):
                    if nb not in visited:
                        visited.add(nb)
                        next_frontier.append(nb)
            if not next_frontier:
                break
            frontier = next_frontier
        for other in visited:
            if other != start:
                add_pair(start, other)
    return excluded


def excluded_pairs(system: System) -> set[tuple[int, int]]:
    """Public accessor for 1-2/1-3/1-4 nonbonded exclusion pairs.

    Pairs are canonicalized as ``(min(i, j), max(i, j))``.  This is useful for
    validating externally supplied pair lists during snapshot restore.
    """
    return _excluded_pairs(system)


def build_pair_list(system: System, rlist: float | None = None) -> list[tuple[int, int]]:
    """Build all non-excluded particle pairs ``(i, j)`` with ``i < j``.

    When ``rlist`` is ``None`` every non-excluded pair is returned (used when a
    scenario does not use a Verlet neighbor list and computes all pairs).
    Otherwise only pairs with minimum-image distance strictly less than
    ``rlist`` are returned.  The result is also stored in ``system.pairs`` and
    returned in lexicographic order.
    """
    n = len(system.particles)
    pairs: list[tuple[int, int]] = []

    rlist_f: float | None = None
    if rlist is not None:
        if isinstance(rlist, bool):
            raise ValueError("build_pair_list: rlist must be a float > 0")
        rlist_f = float(rlist)
        if not np.isfinite(rlist_f) or rlist_f <= 0.0:
            raise ValueError(
                f"build_pair_list: rlist must be finite and > 0, got {rlist}"
            )
        if system.box is not None:
            max_r = float(system.box) / 2.0 - BOX_MARGIN
            if rlist_f > max_r:
                raise ValueError(
                    f"build_pair_list: rlist={rlist_f:.4f} exceeds safe minimum-image "
                    f"range box/2-{BOX_MARGIN}={max_r:.4f}"
                )

    if n < 2:
        system.pairs = []
        return []
    excluded = _excluded_pairs(system)

    if rlist_f is None:
        for i in range(n):
            for j in range(i + 1, n):
                if (i, j) not in excluded:
                    pairs.append((i, j))
        system.pairs = pairs
        return pairs

    positions = np.array([p.position for p in system.particles], dtype=float)
    box = system.box
    # Bound the temporary (block, N, 3) array to a few MB for large N.
    block = max(1, min(256, 1_000_000 // max(n, 1)))
    for start in range(0, n, block):
        stop = min(start + block, n)
        dr = positions[start:stop, None, :] - positions[None, :, :]
        if box is not None:
            dr = dr - box * np.round(dr / box)
        dist2 = np.einsum("ijk,ijk->ij", dr, dr)
        rows, cols = np.where(dist2 < rlist_f * rlist_f)
        for row, col in zip(rows.tolist(), cols.tolist()):
            i = start + row
            if col <= i:
                continue
            if (i, col) in excluded:
                continue
            pairs.append((i, col))
    pairs.sort()
    system.pairs = pairs
    return pairs


def resolve_verlet_rlist(
    rcut: float,
    rlist: float | None,
    box: float | None,
) -> tuple[float, float]:
    """Validate ``rcut``/``rlist``/``box`` and return ``(rcut, rlist)``.

    Shared by the pipeline and :func:`build_verlet_list` so that initial
    validation and runtime neighbor-list rebuilds use identical safety rules:
    ``rcut > 0``, ``rlist > rcut`` and, when a periodic cubic box is present,
    ``rcut`` and ``rlist`` must not exceed ``box / 2 - BOX_MARGIN``.
    """
    if rcut is None or isinstance(rcut, bool):
        raise ValueError("rcut must be a float > 0")
    rcut_f = float(rcut)
    if not np.isfinite(rcut_f) or rcut_f <= 0.0:
        raise ValueError(f"rcut must be finite and > 0, got {rcut}")
    max_r: float | None = None
    if box is not None:
        max_r = float(box) / 2.0 - BOX_MARGIN
        if rcut_f > max_r:
            raise ValueError(
                f"rcut={rcut_f:.4f} exceeds safe minimum-image range "
                f"box/2-{BOX_MARGIN}={max_r:.4f}"
            )
    if rlist is None:
        rlist_f = rcut_f + DEFAULT_SKIN
        if max_r is not None:
            rlist_f = min(rlist_f, max_r)
        if rlist_f <= rcut_f:
            raise ValueError(
                f"no room for neighbor skin (rcut={rcut_f:.4f}, "
                f"box/2-{BOX_MARGIN}={max_r:.4f})"
            )
    else:
        if isinstance(rlist, bool):
            raise ValueError("rlist must be a float > rcut")
        rlist_f = float(rlist)
        if not np.isfinite(rlist_f) or rlist_f <= 0.0:
            raise ValueError(f"rlist must be finite and > 0, got {rlist}")
        if rlist_f <= rcut_f:
            raise ValueError(f"rlist ({rlist_f:.4f}) must be > rcut ({rcut_f:.4f})")
        if max_r is not None and rlist_f > max_r:
            raise ValueError(
                f"rlist={rlist_f:.4f} exceeds safe minimum-image range "
                f"box/2-{BOX_MARGIN}={max_r:.4f}"
            )
    return rcut_f, rlist_f


def build_verlet_list(
    system: System,
    rcut: float,
    rlist: float | None = None,
) -> list[tuple[int, int]]:
    """Build a Verlet neighbor list ``[(i, j), ...]`` with ``i < j``.

    Parameters
    ----------
    system:
        System whose particle positions, box and topology are inspected.
    rcut:
        Force cutoff radius [nm], must be > 0.  For a periodic box it must not
        exceed the safe minimum-image radius ``box / 2 - 0.01``.
    rlist:
        Neighbor-list radius [nm], must be strictly greater than ``rcut``.
        Defaults to ``rcut + 0.05`` (clipped to the periodic-box safety limit).
        For a periodic box ``rlist`` also may not exceed ``box / 2 - 0.01``.

    The returned pairs exclude 1-2, 1-3 and 1-4 topological neighbors.  The
    list is stored into ``system.pairs`` and returned in lexicographic order.
    """
    try:
        rcut_f, rlist_f = resolve_verlet_rlist(rcut, rlist, system.box)
    except ValueError as exc:
        raise ValueError(f"build_verlet_list: {exc}") from None
    return build_pair_list(system, rlist_f)
