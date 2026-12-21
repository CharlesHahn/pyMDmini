"""Demo 5b: NH3 improper dihedral —— 伞式振动。

教学目的:
  1. 一个中心原子连三个端原子的 improper 二面角
  2. 谐振势 U=½k(χ-χ₀)², N 在 H 平面外振动
  3. NH3 的金字塔结构

物理:
  初始为平衡金字塔构型: N 在 H 平面之上 +z ≈ +0.036 nm
  微小扰动 → N 在平衡位置附近振动, 不穿越平面

注意:
  improper 序: (H1, H2, H3, N)
  真实 NH3 的伞式翻转需穿越 ~24 kJ/mol 能垒,
  此处仅演示平面一侧的小振动。
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    # 参数
    R_NH = 0.101        # nm
    HNH_ANG = 107.8 * np.pi / 180  # rad
    K_B = 300000.0
    K_TH = 350.0
    # improper: N 在 H 平面外振动 (单侧)
    K_IM = 120.0        # kJ/(mol·rad²)

    # 初始: 平衡金字塔构型, N 在 H 平面之上 (+z ≈ +0.036 nm)
    # 由 N-H=R_NH 与 H-N-H=HNH_ANG 反推 H 环半径和 N 高度
    ring_radius = 2 * R_NH * np.sin(HNH_ANG / 2) / np.sqrt(3)  # ≈0.094232 nm
    z_height = np.sqrt(R_NH**2 - ring_radius**2)                # ≈0.036351 nm
    # H1, H2, H3 在 z=0 平面, 120° 间隔
    h1 = np.array([0.0, ring_radius, 0.0])
    h2 = np.array([ring_radius * np.sin(np.radians(120)),
                   ring_radius * np.cos(np.radians(120)), 0.0])
    h3 = np.array([ring_radius * np.sin(np.radians(240)),
                   ring_radius * np.cos(np.radians(240)), 0.0])
    n_pos = np.array([0.0, 0.0, z_height])  # N 在 H 平面之上 (+z)

    sys = System()
    sys.add_atom("H1", mass=1.008, charge=0.0, r=list(h1), v=[0,0,0])
    sys.add_atom("H2", mass=1.008, charge=0.0, r=list(h2), v=[0,0,0])
    sys.add_atom("H3", mass=1.008, charge=0.0, r=list(h3), v=[0,0,0])
    sys.add_atom("N",  mass=14.0,  charge=0.0, r=list(n_pos), v=[0,0,0])

    # 构造初始 χ, 以此为平衡位置 (r_ij = p_j - p_i)
    r_ij = sys.particles[1].r - sys.particles[0].r  # H1->H2
    r_jk = sys.particles[2].r - sys.particles[1].r  # H2->H3
    r_kl = sys.particles[3].r - sys.particles[2].r  # H3->N
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)
    d_jk = np.linalg.norm(r_jk)
    y = np.dot(np.cross(n1, n2), r_jk/d_jk) if d_jk > 1e-10 else 0
    x = np.dot(n1, n2)
    chi0 = np.arctan2(y, x)
    print(f"Improper 平衡角 chi0 = {np.degrees(chi0):.2f} deg")

    # 拓扑: 3键 + 3角 + 1 improper (H1, H2, H3, N)
    sys.bonds = [(3, 0, K_B, R_NH), (3, 1, K_B, R_NH), (3, 2, K_B, R_NH)]
    sys.angles = [(0, 3, 1, K_TH, HNH_ANG),
                  (1, 3, 2, K_TH, HNH_ANG),
                  (0, 3, 2, K_TH, HNH_ANG)]
    sys.impropers = [(0, 1, 2, 3, K_IM, chi0)]  # H1-H2-H3-N
    sys.pairs = []

    # 微小扰动, 让 N 在平衡位置附近振动, 不穿越平面
    sys.particles[3].v = np.array([0.0, 0.0, 0.3])

    DT = 0.0003   # 0.3 fs
    N_STEPS = 4000
    OUTPUT_EVERY = 20

    # 计算 N 出平面距离 (衡量伞式程度)
    def get_out_of_plane():
        h1, h2, h3 = [sys.particles[i].r for i in range(3)]
        n_pos = sys.particles[3].r
        normal = np.cross(h2 - h1, h3 - h1)
        normal = normal / np.linalg.norm(normal)
        return np.dot(n_pos - h1, normal)

    fout = open_traj("demo_05b.pdb")
    csvfile = open("demo_05b_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,out_of_plane\n")

    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 200 == 0:
            print(f"{step:5d}  {epot:8.3f}  {ekin:8.3f}  {etot:8.3f}")
        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(sys, fout, step)
            dz = get_out_of_plane()
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{abs(dz):.6f}\n")

    close_traj(fout)
    csvfile.close()
    print(f"\n✅ Demo 5b: NH3 improper 完成！运行: vmd demo_05b.pdb")


if __name__ == "__main__":
    main()
