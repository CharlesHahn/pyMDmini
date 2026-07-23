"""Demo 6: LJ 流体 NVE —— 完整 MD 单步循环。

物理概念（教学高潮点）:
  1. 周期性边界条件 — 模拟无限大体系
  2. 最小镜像约定 — 最近镜像相互作用
  3. 截断半径 (cutoff) — 有限范围算非键
  4. 邻居列表 — 避免 O(N²) 计算
  5. 能量守恒验证 — NVE 系综
  6. Maxwell-Boltzmann 速度初始化

注: 真实水模拟需用 SHAKE 约束或柔性水 + 小步长(≤0.5fs)，
    此处使用 LJ 流体代表示范核心概念。
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.thermo import temperature, kinetic_energy, K_B, maxwell_boltzmann_velocities
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    print("=== Demo 6: LJ 流体 NVE ===")
    print("构建 LJ 流体盒子...")

    np.random.seed(42)

    # 参数
    N_PARTICLES = 125          # 5×5×5 网格
    L = 2.5                    # 盒子边长 [nm]
    MASS = 39.95               # Ar 原子质量 [g/mol]
    SIGMA = 0.34               # Ar LJ sigma [nm]
    EPSILON = 0.98             # Ar LJ epsilon [kJ/mol]

    system = System(box_length=L)

    # 在简单立方网格上放置粒子，随机微扰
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
                # 确保坐标在盒内
                pos = [max(0.01, min(p, L - 0.01)) for p in pos]
                system.add_atom("Ar", MASS, 0.0, pos, [0, 0, 0],
                                SIGMA, EPSILON)
                placed += 1

    # 速度初始化
    maxwell_boltzmann_velocities(system, T=300.0)

    # 参数
    RCUT = 0.85 * L / 2.0  # nm
    DT = 0.002  # ps (2 fs, LJ 流体无高频振动)
    N_STEPS = 1000
    OUTPUT_EVERY = 10
    NEIGHBOR_EVERY = 20

    print(f"  粒子: {system.natoms}")
    print(f"  盒子边长: {L:.2f} nm")
    print(f"  cutoff: {RCUT:.3f} nm, box/2: {L/2:.3f}")
    print()

    build_verlet_list(system, RCUT)
    print(f"  非键对: {len(system.pairs)}\n")

    fout = open_traj("demo_06.pdb")
    csvfile = open("demo_06_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,temp\n")

    print(f"{'Step':>5}  {'Epot':>10}  {'Ekin':>10}  {'Etot':>10}  {'T(K)':>7}")
    print("-" * 52)

    etot_init = None
    for step in range(N_STEPS):
        if step % NEIGHBOR_EVERY == 0:
            build_verlet_list(system, RCUT)

        epot, ekin = velocity_verlet(system, DT, RCUT)
        wrap_coordinates(system)

        etot = epot + ekin
        if etot_init is None:
            etot_init = etot

        if step % 100 == 0:
            T = temperature(system)
            print(f"{step:5d}  {epot:10.2f}  {ekin:10.2f}  {etot:10.2f}  {T:7.1f}")

        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(system, fout, step)
            T = temperature(system)
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{T:.2f}\n")

    close_traj(fout)
    csvfile.close()

    etot_final = epot + ekin
    drift = abs(etot_final - etot_init) / abs(max(etot_init, 1)) * 100
    print(f"\n✅ Demo 6 完成！")
    print(f"   初始能量: {etot_init:.2f} kJ/mol")
    print(f"   最终能量: {etot_final:.2f} kJ/mol")
    print(f"   相对漂移: {drift:.4f}%")
    print(f"   运行: vmd demo_06.pdb")


if __name__ == "__main__":
    main()
