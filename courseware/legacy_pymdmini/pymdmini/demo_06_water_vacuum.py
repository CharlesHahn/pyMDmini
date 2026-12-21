"""Demo 6: 真空水团簇 NVE —— 分子在真空中的自发聚集。

教学目的:
  1. 20 个水分子在真空无 PBC 环境下的运动
  2. 分子间 LJ + Coulomb + H 键 → 自发形成团簇
  3. NVE 能量守恒验证
  4. 对比: 为什么这个体系不能代表"体相水"？
     → 引出 PBC (Demo 7)

物理:
  真空, 无 PBC, 无 cutoff, 全连接 O(N²) 非键计算
  混合水模型: SPC/E 氧参数 + CHARMM TIP3P 氢 LJ 参数
  + 软化谐振键/角 (非标准刚性 SPC/E), Maxwell-Boltzmann 初速度
  总能量守恒, 分子聚成团簇并缓慢蒸发
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet
from pymdmini.forces import compute_forces
from pymdmini.thermo import temperature, kinetic_energy, K_B
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def build_water_molecule(center):
    """在给定中心位置构建一个水分子，返回原子参数列表。"""
    r_oh = 0.1
    half_angle = np.radians(109.47) / 2

    h1_local = np.array([r_oh * np.sin(half_angle),
                         r_oh * np.cos(half_angle), 0.0])
    h2_local = np.array([-r_oh * np.sin(half_angle),
                         r_oh * np.cos(half_angle), 0.0])

    # 随机旋转矩阵
    theta = np.random.uniform(0, 2 * np.pi)
    phi = np.random.uniform(0, np.pi)
    psi = np.random.uniform(0, 2 * np.pi)
    cz, sz = np.cos(theta), np.sin(theta)
    cp, sp = np.cos(phi), np.sin(phi)
    cy, sy = np.cos(psi), np.sin(psi)
    R = np.array([
        [cz*cp*cy - sz*sy, -cz*cp*sy - sz*cy, cz*sp],
        [sz*cp*cy + cz*sy, -sz*cp*sy + cz*cy, sz*sp],
        [-sp*cy, sp*sy, cp]
    ])

    o_pos = np.array(center)
    h1_pos = o_pos + R @ h1_local
    h2_pos = o_pos + R @ h2_local

    return [
        ('OW', 16.0, -0.8476, o_pos, [0,0,0], 0.316555789, 0.6502),
        # H 初速度分配时按need重新计算
        # H: CHARMM TIP3P 柔性水 LJ (MacKerell JPCB 1998)
        # σ=0.04nm, ε=0.046 kcal/mol=0.1925 kJ/mol
        # 来源: LAMMPS docs https://docs.lammps.org/Howto_tip3p.html
        ('HW1', 1.008, +0.4238, h1_pos, [0,0,0], 0.04, 0.1925),
        ('HW2', 1.008, +0.4238, h2_pos, [0,0,0], 0.04, 0.1925),
    ]


def build_vacuum_cluster(n_molecules=20, spacing=0.8):
    """构建真空水团簇系统。

    Args:
        n_molecules: 水分子数
        spacing: 分子间间距 [nm]
    Returns:
        system, n_actual: 系统对象和实际分子数
    """
    system = System()  # box=None → 无 PBC!
    np.random.seed(42)

    n_grid = int(np.ceil(n_molecules ** (1/3)))
    placed = 0
    for ix in range(n_grid):
        for iy in range(n_grid):
            for iz in range(n_grid):
                if placed >= n_molecules:
                    break
                # 网格中心 + 随机微扰
                center = [
                    (ix - (n_grid-1)/2 + np.random.uniform(-0.1, 0.1)) * spacing,
                    (iy - (n_grid-1)/2 + np.random.uniform(-0.1, 0.1)) * spacing,
                    (iz - (n_grid-1)/2 + np.random.uniform(-0.1, 0.1)) * spacing,
                ]
                atoms = build_water_molecule(center)
                for name, mass, charge, r, v, sigma, epsilon in atoms:
                    system.add_atom(name, mass, charge, r, v, sigma, epsilon)
                placed += 1

    # 拓扑: 键+角 (软化常数, 1fs步长兼容)
    K_SOFT = 38000.0
    K_THETA_SOFT = 46.0
    for i in range(0, system.natoms, 3):
        o_idx, h1_idx, h2_idx = i, i+1, i+2
        system.bonds.append((o_idx, h1_idx, K_SOFT, 0.1))
        system.bonds.append((o_idx, h2_idx, K_SOFT, 0.1))
        system.angles.append((h1_idx, o_idx, h2_idx, K_THETA_SOFT,
                              np.radians(109.47)))

    # 全连接非键对 (无 PBC, 无 cutoff, 全部 N² 对)
    system.pairs = []
    natoms = system.natoms
    for i in range(natoms):
        for j in range(i+1, natoms):
            # 跳过 1-2 排
            is_excluded = False
            for b in system.bonds:
                if (b[0]==i and b[1]==j) or (b[0]==j and b[1]==i):
                    is_excluded = True
                    break
            if is_excluded:
                continue
            # 跳过 1-3 排
            for a in system.angles:
                if (a[0]==i and a[2]==j) or (a[0]==j and a[2]==i):
                    is_excluded = True
                    break
            if is_excluded:
                continue
            system.pairs.append((i, j))

    return system, placed


def maxwell_boltzmann_velocities(system, T):
    """Maxwell-Boltzmann 速度分配。"""
    for p in system.particles:
        sigma = np.sqrt(K_B * T / p.mass)
        p.v = np.random.normal(0, sigma, 3)
    total_mass = sum(p.mass for p in system.particles)
    v_cm = np.zeros(3)
    for p in system.particles:
        v_cm += p.mass * p.v / total_mass
    for p in system.particles:
        p.v -= v_cm


def main():
    print("=== Demo 6: 真空水团簇 NVE ===")
    print("构建水团簇...")

    n_mol = 20
    system, n_placed = build_vacuum_cluster(n_molecules=n_mol, spacing=1.8)

    print(f"  分子: {n_placed}, 原子: {system.natoms}")
    print(f"  非键对: {len(system.pairs)} (全连接 O(N²))")
    print(f"  无 PBC, 无 cutoff")
    print()

    # 初速度 (150K, 稍高温度加速聚集)
    maxwell_boltzmann_velocities(system, T=150.0)

    # 注: H 的 LJ 参数来自 CHARMM TIP3P (MacKerell JPCB 1998)
    # 标准 SPC/E 中 H 无 LJ, 但那是为刚性水设计的妥协;
    # 柔性水必须有 H 的硬核排斥才能避免 Coulomb 发散。
    # 来源: LAMMPS docs / CHARMM27 力场。
    DT = 0.0002     # ps (0.2 fs)
    N_STEPS = 50000
    OUTPUT_EVERY = 2000

    fout = open_traj("demo_06_vacuum.pdb")
    print(f"{'Step':>5}  {'Epot':>10}  {'Ekin':>10}  {'Etot':>10}  {'T(K)':>7}")
    print("-" * 52)

    etot_init = None
    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(system, DT)
        etot = epot + ekin
        if etot_init is None:
            etot_init = etot

        if step % 5000 == 0:
            T = temperature(system)
            print(f"{step:5d}  {epot:10.2f}  {ekin:10.2f}  {etot:10.2f}  {T:7.1f}")

        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(system, fout, step)

    close_traj(fout)

    etot_final = epot + ekin
    drift = abs(etot_final - etot_init) / abs(etot_init) * 100
    print(f"\n✅ Demo 6 完成！")
    print(f"   初始能量: {etot_init:.2f} kJ/mol")
    print(f"   最终能量: {etot_final:.2f} kJ/mol")
    print(f"   相对漂移: {drift:.4f}%")
    print(f"   运行: vmd demo_06_vacuum.pdb")
    print(f"\n物理观察: 真空中的水分子聚集形成团簇。")
    print(f"这说明: 无 PBC 的模拟 → 表面效应占主导,")
    print(f"而我们需要周期性边界条件来模拟体相（Demo 7）。")


if __name__ == "__main__":
    main()
