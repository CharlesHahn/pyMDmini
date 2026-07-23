"""Demo 5b: NH3 improper dihedral —— 伞式翻转。

教学目的:
  1. 一个中心原子连三个端原子的 improper 二面角
  2. 谐振势 U=½k(χ-χ₀)², 测量伞式翻转
  3. NH3 的金字塔形与平面结构转换

物理:
  初始 N 在 H1-H2-H3 平面中 (平面构型, 高能态)
  improper 力将 N 推离平面 → 金字塔形振动 (伞式模式)

注意:
  improper 序: (H1, H2, H3, N)
  χ = φ - π (φ 为 vec_dihedral 返回值)
  χ₀ ≈ 0 (允许微小偏置)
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
    HNH_ANG = 107.8 * np.pi / 180  # rad (平衡角)
    K_B = 300000.0
    K_TH = 350.0
    # improper: N 在 H 平面外弯曲
    K_IM = 100.0        # kJ/(mol·rad²)
    CHI0 = 0.0          # rad, 以平面为参考

    # 初始: 平面构型 (N 在 H1-H2-H3 平面中心)
    # H1, H2, H3 在 xy 平面, 120° 间隔
    h1 = np.array([0.0, R_NH, 0.0])
    h2 = np.array([R_NH * np.sin(np.radians(120)),
                   R_NH * np.cos(np.radians(120)), 0.0])
    h3 = np.array([R_NH * np.sin(np.radians(240)),
                   R_NH * np.cos(np.radians(240)), 0.0])
    n_pos = np.array([0.0, 0.0, 0.0])

    sys = System()
    sys.add_atom("H1", mass=1.008, charge=0.0, r=list(h1), v=[0,0,0])
    sys.add_atom("H2", mass=1.008, charge=0.0, r=list(h2), v=[0,0,0])
    sys.add_atom("H3", mass=1.008, charge=0.0, r=list(h3), v=[0,0,0])
    sys.add_atom("N",  mass=14.0,  charge=0.0, r=list(n_pos), v=[0,0,0])

    # 拓扑: 3键 + 3角 + 1 improper (H1, H2, H3, N)
    sys.bonds = [(3, 0, K_B, R_NH), (3, 1, K_B, R_NH), (3, 2, K_B, R_NH)]
    sys.angles = [(0, 3, 1, K_TH, HNH_ANG),
                  (1, 3, 2, K_TH, HNH_ANG),
                  (0, 3, 2, K_TH, HNH_ANG)]
    sys.impropers = [(0, 1, 2, 3, K_IM, CHI0)]  # H1-H2-H3-N
    sys.pairs = []

    # 给 N 一个初速度出平面 (z 方向) 激发伞式振动
    sys.particles[3].v = np.array([0.0, 0.0, 1.5])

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
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{dz:.6f}\n")

    close_traj(fout)
    csvfile.close()
    print(f"\n✅ Demo 5b: NH3 improper 完成！运行: vmd demo_05b.pdb")


if __name__ == "__main__":
    main()
