"""Demo 8: LJ 流体 NPT —— 恒温恒压。

在 Demo 7 基础上加入 Berendsen 压控。
新概念:
  1. 压力控制与盒子涨落
  2. 密度收敛
  3. 完整 MD 流程: 初始→平衡→生产

注: 压力由维里计算，维里贡献在 compute_forces 中累加。
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.thermo import (temperature, berendsen_thermostat,
                              berendsen_barostat, pressure_from_virial,
                              maxwell_boltzmann_velocities, K_B)
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    print("=== Demo 8: LJ 流体 NPT ===")
    print("构建 LJ 流体盒子...")

    np.random.seed(42)

    N_PARTICLES = 125
    L = 2.5
    MASS = 39.95
    SIGMA = 0.34
    EPSILON = 0.98

    system = System(box_length=L)

    n_grid = int(round(N_PARTICLES ** (1/3)))
    spacing = L / n_grid
    placed = 0
    for ix in range(n_grid):
        for iy in range(n_grid):
            for iz in range(n_grid):
                if placed >= N_PARTICLES:
                    break
                pos = [
                    (ix + 0.5 + np.random.uniform(-0.15, 0.15)) * spacing,
                    (iy + 0.5 + np.random.uniform(-0.15, 0.15)) * spacing,
                    (iz + 0.5 + np.random.uniform(-0.15, 0.15)) * spacing,
                ]
                pos = [max(0.01, min(p, L - 0.01)) for p in pos]
                system.add_atom("Ar", MASS, 0.0, pos, [0, 0, 0],
                                SIGMA, EPSILON)
                placed += 1

    # 初速度
    maxwell_boltzmann_velocities(system, T=300.0)

    RCUT = 0.85 * L / 2.0
    DT = 0.002
    N_STEPS = 1000
    OUTPUT_EVERY = 10
    NEIGHBOR_EVERY = 20

    # 温压参数
    T_TARGET = 300.0
    TAU_T = 0.2
    P_TARGET = 1.0   # bar
    TAU_P = 1.0      # ps

    build_verlet_list(system, RCUT)
    print(f"  粒子: {system.natoms}")
    print(f"  NPT: T={T_TARGET}K, P={P_TARGET}bar\n")

    fout = open_traj("demo_08.pdb")
    print(f"{'Step':>5}  {'Epot':>10}  {'Ekin':>10}  {'L(nm)':>8}  {'T(K)':>7}")
    print("-" * 48)

    for step in range(N_STEPS):
        if step % NEIGHBOR_EVERY == 0:
            build_verlet_list(system, RCUT)

        epot, ekin = velocity_verlet(system, DT, RCUT)
        wrap_coordinates(system)

        # 恒温
        berendsen_thermostat(system, T_TARGET, TAU_T, DT)
        # 恒压: LJ Ar 的等温压缩率 ~5e-4 bar⁻¹（非水的 4.5e-5）
        berendsen_barostat(system, P_TARGET, TAU_P, DT, beta=5e-4)

        if step % 100 == 0:
            T = temperature(system)
            print(f"{step:5d}  {epot:10.2f}  {ekin:10.2f}  {system.box:8.4f}  {T:7.1f}")

        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(system, fout, step)

    close_traj(fout)

    density = (N_PARTICLES * MASS / 6.022e23) / ((system.box * 1e-7) ** 3)
    print(f"\n✅ Demo 8 完成！")
    print(f"   最终盒长: {system.box:.4f} nm")
    print(f"   密度: {density:.2f} g/cm³")
    print(f"   运行: vmd demo_08.pdb")


if __name__ == "__main__":
    main()
