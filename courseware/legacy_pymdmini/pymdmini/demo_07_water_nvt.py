"""Demo 7: LJ 流体 NVT —— 控温模拟。

在 Demo 6 基础上加入 Berendsen 恒温器。
新概念:
  1. 温度控制 — 速度缩放
  2. 系综对比 (NVE → NVT)
  3. 热浴耦合时间常数 τ 的物理意义
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.thermo import (temperature, berendsen_thermostat,
                              maxwell_boltzmann_velocities, K_B)
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    print("=== Demo 7: LJ 流体 NVT ===")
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

    # 初速度 (从较高温度开始, 观察降温过程)
    maxwell_boltzmann_velocities(system, T=500.0)

    RCUT = 0.85 * L / 2.0
    DT = 0.002
    N_STEPS = 1500
    OUTPUT_EVERY = 15
    NEIGHBOR_EVERY = 20

    # NVT 参数
    T_TARGET = 300.0   # K
    TAU_T = 0.2        # ps (耦合时间常数)

    build_verlet_list(system, RCUT)
    print(f"  粒子: {system.natoms}")
    print(f"  NVT: T_target={T_TARGET}K, τ={TAU_T}ps\n")

    fout = open_traj("demo_07.pdb")
    print(f"{'Step':>5}  {'Epot':>10}  {'Ekin':>10}  {'Etot':>10}  {'T(K)':>7}")
    print("-" * 52)

    for step in range(N_STEPS):
        if step % NEIGHBOR_EVERY == 0:
            build_verlet_list(system, RCUT)

        epot, ekin = velocity_verlet(system, DT, RCUT)
        wrap_coordinates(system)

        # 温度控制 (Berendsen)
        berendsen_thermostat(system, T_TARGET, TAU_T, DT)

        if step % 100 == 0:
            T = temperature(system)
            etot = epot + ekin
            print(f"{step:5d}  {epot:10.2f}  {ekin:10.2f}  {etot:10.2f}  {T:7.1f}")

        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(system, fout, step)

    close_traj(fout)

    T_final = temperature(system)
    print(f"\n✅ Demo 7 完成！")
    print(f"   目标温度: {T_TARGET} K")
    print(f"   最终温度: {T_final:.1f} K")
    print(f"   运行: vmd demo_07.pdb")


if __name__ == "__main__":
    main()
