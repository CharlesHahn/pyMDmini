"""Regression tests for pymdmini physics, demos, and neighbor list."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pymdmini import forces, thermo  # noqa: E402
from pymdmini.core import System  # noqa: E402
from pymdmini.integrate import velocity_verlet  # noqa: E402


def fd_gradient(func, x, h=1e-6):
    x = np.asarray(x, dtype=float)
    grad = np.zeros_like(x)
    for idx in np.ndindex(x.shape):
        xp = x.copy()
        xm = x.copy()
        xp[idx] += h
        xm[idx] -= h
        grad[idx] = (func(xp) - func(xm)) / (2.0 * h)
    return grad


def rel_error(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return np.linalg.norm(a - b) / max(np.linalg.norm(b), 1e-30)


def standard_dihedral(x):
    b1 = x[1] - x[0]
    b2 = x[2] - x[1]
    b3 = x[3] - x[2]
    n1 = np.cross(b1, b2)
    n2 = np.cross(b2, b3)
    x_comp = np.dot(n1, n2)
    y_comp = np.dot(np.cross(n1, n2), b2 / np.linalg.norm(b2))
    return np.arctan2(y_comp, x_comp)


def make_demo5a_system():
    r_oo, r_oh = 0.148, 0.095
    hoo = np.radians(100.0)
    o1 = np.array([0.0, 0.0, 0.0])
    o2 = np.array([r_oo, 0.0, 0.0])
    h1 = np.array([r_oh * np.cos(hoo), r_oh * np.sin(hoo), 0.0])
    phi0 = np.radians(60.0)
    h2_cis_rel = np.array([-r_oh * np.cos(hoo), r_oh * np.sin(hoo), 0.0])
    rx = np.array([
        [1.0, 0.0, 0.0],
        [0.0, np.cos(phi0), -np.sin(phi0)],
        [0.0, np.sin(phi0), np.cos(phi0)],
    ])
    h2 = o2 + rx @ h2_cis_rel
    system = System()
    for name, mass, pos in [
        ("H1", 1.008, h1),
        ("O1", 16.0, o1),
        ("O2", 16.0, o2),
        ("H2", 1.008, h2),
    ]:
        system.add_atom(name, mass, 0.0, pos, [0.0, 0.0, 0.0])
    system.bonds = [
        (0, 1, 200000.0, r_oh),
        (1, 2, 200000.0, r_oo),
        (2, 3, 200000.0, r_oh),
    ]
    system.angles = [
        (0, 1, 2, 400.0, hoo),
        (1, 2, 3, 400.0, hoo),
    ]
    system.dihedrals = [(0, 1, 2, 3, 8.0, 2.0, np.pi)]
    system.pairs = []
    return system


def make_demo5b_system():
    r_nh = 0.101
    hnh = np.radians(107.8)
    ring_radius = 2.0 * r_nh * np.sin(hnh / 2.0) / np.sqrt(3.0)
    z_height = np.sqrt(r_nh ** 2 - ring_radius ** 2)
    hs = [
        np.array([ring_radius * np.sin(np.radians(a)),
                  ring_radius * np.cos(np.radians(a)), 0.0])
        for a in (0.0, 120.0, 240.0)
    ]
    n_pos = np.array([0.0, 0.0, z_height])
    system = System()
    for name, mass, pos in [
        ("H1", 1.008, hs[0]),
        ("H2", 1.008, hs[1]),
        ("H3", 1.008, hs[2]),
        ("N", 14.0, n_pos),
    ]:
        system.add_atom(name, mass, 0.0, pos, [0.0, 0.0, 0.0])
    chi0 = forces.vec_dihedral(hs[1] - hs[0], hs[2] - hs[1], n_pos - hs[2])
    system.bonds = [
        (3, 0, 300000.0, r_nh),
        (3, 1, 300000.0, r_nh),
        (3, 2, 300000.0, r_nh),
    ]
    system.angles = [
        (0, 3, 1, 350.0, hnh),
        (1, 3, 2, 350.0, hnh),
        (0, 3, 2, 350.0, hnh),
    ]
    system.impropers = [(0, 1, 2, 3, 120.0, chi0)]
    system.pairs = []
    return system


def test_two_body_and_angle_forces_match_gradient():
    rng = np.random.default_rng(7)
    x2 = rng.uniform(-1.0, 1.0, size=(2, 3))

    def check_pair(fn, **kwargs):
        def energy(xx):
            dr = xx[0] - xx[1]
            return fn(dr, np.linalg.norm(dr), **kwargs)[2]

        fi, fj, _ = fn(x2[0] - x2[1], np.linalg.norm(x2[0] - x2[1]), **kwargs)
        grad = fd_gradient(energy, x2)
        assert rel_error(fi, -grad[0]) < 1e-6
        assert rel_error(fj, -grad[1]) < 1e-6

    check_pair(forces.lj_force, sigma=0.34, epsilon=0.98)
    check_pair(forces.coulomb_force, qi=0.5, qj=-0.3)
    check_pair(forces.bond_force, k_b=1234.0, r0=0.12)

    x3 = rng.uniform(-1.0, 1.0, size=(3, 3))

    def angle_energy(xx):
        r_ji = xx[0] - xx[1]
        r_jk = xx[2] - xx[1]
        return forces.angle_force(r_ji, r_jk, 460.0, 1.91)[1]

    (fi, fj, fk), _ = forces.angle_force(x3[0] - x3[1], x3[2] - x3[1], 460.0, 1.91)
    grad = fd_gradient(angle_energy, x3)
    for force, grad_m in zip((fi, fj, fk), grad):
        assert rel_error(force, -grad_m) < 1e-6


def test_torsion_and_improper_forces_match_gradient():
    rng = np.random.default_rng(11)
    x = rng.uniform(-1.0, 1.0, size=(4, 3))

    k, n, delta = 1.7, 3, 0.37

    def dihedral_energy(xx):
        return forces.dihedral_force(
            xx[1] - xx[0], xx[2] - xx[1], xx[3] - xx[2], k, n, delta
        )[1]

    f_dih, e_dih = forces.dihedral_force(
        x[1] - x[0], x[2] - x[1], x[3] - x[2], k, n, delta
    )
    grad = fd_gradient(dihedral_energy, x)
    for force, grad_m in zip(f_dih, grad):
        assert rel_error(force, -grad_m) < 1e-6
    assert np.linalg.norm(sum(f_dih)) < 1e-10
    assert e_dih > 0

    kim, chi0 = 2.3, 0.6

    def improper_energy(xx):
        return forces.improper_force(
            xx[1] - xx[0], xx[2] - xx[1], xx[3] - xx[2], kim, chi0
        )[1]

    f_imp, _ = forces.improper_force(
        x[1] - x[0], x[2] - x[1], x[3] - x[2], kim, chi0
    )
    grad = fd_gradient(improper_energy, x)
    for force, grad_m in zip(f_imp, grad):
        assert rel_error(force, -grad_m) < 1e-6
    assert np.linalg.norm(sum(f_imp)) < 1e-10


def test_dihedral_angle_is_scale_invariant():
    b1 = np.array([0.02, 0.05, -0.01])
    direction = np.array([1.0, 0.0, 0.0])
    b3 = np.array([0.03, -0.02, 0.04])
    angles = []
    for length in (0.15, 1.0, 2.0):
        points = np.array([
            np.zeros(3),
            b1,
            b1 + length * direction,
            b1 + length * direction + b3,
        ])
        phi = forces.vec_dihedral(
            points[1] - points[0],
            points[2] - points[1],
            points[3] - points[2],
        )
        assert abs(phi - standard_dihedral(points)) < 1e-12
        angles.append(phi)
    assert max(angles) - min(angles) < 1e-12


def test_demo5_geometry_and_initial_energies():
    system_a = make_demo5a_system()
    particles = system_a.particles
    o1, o2, h1, h2 = (particles[i].r for i in (1, 2, 0, 3))
    assert np.isclose(np.linalg.norm(h1 - o1), 0.095, atol=1e-12)
    assert np.isclose(np.linalg.norm(o2 - o1), 0.148, atol=1e-12)
    assert np.isclose(np.degrees(forces.vec_angle(h1 - o1, o2 - o1)), 100.0, atol=1e-9)
    assert np.isclose(np.degrees(forces.vec_angle(o1 - o2, h2 - o2)), 100.0, atol=1e-9)
    phi = forces.vec_dihedral(o1 - h1, o2 - o1, h2 - o2)
    assert np.isclose(np.degrees(phi), 60.0, atol=1e-9)
    epot = forces.compute_forces(system_a)
    assert np.isclose(epot, 12.0, atol=1e-9)

    system_b = make_demo5b_system()
    particles_b = system_b.particles
    n_pos = particles_b[3].r
    hs = [particles_b[i].r for i in range(3)]
    for h in hs:
        assert np.isclose(np.linalg.norm(h - n_pos), 0.101, atol=1e-12)
    for i, j in ((0, 1), (1, 2), (0, 2)):
        angle = forces.vec_angle(hs[i] - n_pos, hs[j] - n_pos)
        assert np.isclose(np.degrees(angle), 107.8, atol=1e-9)
    epot_b = forces.compute_forces(system_b)
    assert abs(epot_b) < 1e-12


def test_demo5_dynamics_conserve_energy():
    for builder, n_steps, dt in (
        (make_demo5a_system, 500, 0.0005),
        (make_demo5b_system, 500, 0.0003),
    ):
        system = builder()
        system.particles[3].v = np.array([0.0, 0.0, 0.2])
        energies = []
        for _ in range(n_steps):
            epot, ekin = velocity_verlet(system, dt)
            energies.append(epot + ekin)
        energies = np.array(energies)
        assert system.step == n_steps
        relative_range = (energies.max() - energies.min()) / max(abs(energies[0]), 1.0)
        assert relative_range < 0.02


def test_velocity_verlet_computes_initial_forces():
    system = System()
    system.add_atom("C", 12.0, 0.0, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0])
    system.add_atom("O", 16.0, 0.0, [0.15, 0.0, 0.0], [0.0, 0.0, 0.0])
    system.bonds = [(0, 1, 300000.0, 0.12)]
    system.pairs = []
    initial_epot = forces.compute_forces(system)
    for p in system.particles:
        p.f[:] = 0.0  # simulate fresh System with uninitialized force
    epot, ekin = velocity_verlet(system, 0.0002)
    assert epot < initial_epot
    assert abs((epot + ekin) - initial_epot) < 1e-2


def test_virial_and_pressure():
    system = System(box_length=10.0)
    system.add_atom("A", 39.95, 0.0, [2.0, 0.0, 0.0], [0.0, 0.0, 0.0],
                    0.34, 0.98)
    system.add_atom("B", 39.95, 0.0, [2.36, 0.0, 0.0], [0.0, 0.0, 0.0],
                    0.34, 0.98)
    system.pairs = [(0, 1)]
    forces.compute_forces(system)
    dr = system.particles[0].r - system.particles[1].r
    expected_virial = np.dot(dr, system.particles[0].f)
    assert np.isclose(system.virial, expected_virial, atol=1e-12)
    assert system.virial > 0.0
    T = 300.0
    volume = system.box ** 3
    expected_p = (2 * thermo.K_B * T + system.virial / 3.0) / volume * thermo.BAR_CONV
    assert np.isclose(thermo.pressure_from_virial(system, T, system.box), expected_p, atol=1e-12)


def test_virial_matches_uniform_scaling_derivative():
    rng = np.random.default_rng(21)
    system = System()
    for k in range(5):
        system.add_atom(
            f"A{k}",
            12.0,
            0.2 if k % 2 == 0 else -0.1,
            rng.uniform(-1.0, 1.0, 3),
            [0.0, 0.0, 0.0],
            sigma=0.3,
            epsilon=0.5,
        )
    system.bonds = [(0, 1, 500.0, 0.2), (1, 2, 700.0, 0.3)]
    system.angles = [(0, 1, 2, 200.0, 1.9), (1, 2, 3, 300.0, 1.8)]
    system.dihedrals = [(0, 1, 2, 3, 5.0, 2.0, 0.3)]
    system.impropers = [(1, 2, 3, 4, 100.0, 0.5)]
    system.pairs = [(0, 3), (0, 4), (2, 4), (3, 4)]
    base = [p.r.copy() for p in system.particles]

    def energy_at_scale(scale):
        for p, r0 in zip(system.particles, base):
            p.r = r0 * scale
        return forces.compute_forces(system)

    energy_at_scale(1.0)
    virial = system.virial
    h = 1e-6
    numerical = -(energy_at_scale(1.0 + h) - energy_at_scale(1.0 - h)) / (2.0 * h)
    assert rel_error(virial, numerical) < 1e-6


def test_build_verlet_list_validation_and_14_exclusion():
    system = System(box_length=2.5)
    positions = [[0.05 * i + 0.5, 0.5, 0.5] for i in range(4)]
    for pos in positions:
        system.add_atom("C", 12.0, 0.0, pos, [0.0, 0.0, 0.0])
    system.bonds = [(0, 1, 1.0, 0.1), (1, 2, 1.0, 0.1), (2, 3, 1.0, 0.1)]
    system.angles = [(0, 1, 2, 1.0, 1.9), (1, 2, 3, 1.0, 1.9)]
    system.dihedrals = [(0, 1, 2, 3, 1.0, 2.0, np.pi)]
    forces.build_verlet_list(system, 0.5)
    assert (0, 3) not in system.pairs
    assert (0, 2) not in system.pairs
    assert (1, 3) not in system.pairs
    with pytest.raises(ValueError):
        forces.build_verlet_list(system, 0.0)
    with pytest.raises(ValueError):
        forces.build_verlet_list(system, 1.3)
    with pytest.raises(ValueError):
        forces.build_verlet_list(system, 0.5, rlist=0.4)
