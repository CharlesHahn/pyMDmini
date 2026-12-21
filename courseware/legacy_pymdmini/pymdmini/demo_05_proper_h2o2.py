"""Demo 5a: H2O2 proper dihedral —— O-O 中心键扭转。

教学目的:
  1. A-B-C-D 链式 proper dihedral 演示
  2. H2O2 的 H-O-O-H 二面角扭转
  3. U=k[1+cos(nφ-δ)] 与构象变化

物理:
  H1-O1-O2-H2 骨架, 初始 φ≈60deg, 绕 O-O 键旋转
  U=k[1+cos(nφ-δ)], n=2, δ=π → U=k[1-cos(2φ)]
  极小值在 φ=0°/180° (顺式/反式), 极大值在 φ=90° (扭转势垒)
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    # 参数
    R_OO = 0.148        # nm
    R_OH = 0.095        # nm
    HOO_ANG = 100.0 * np.pi / 180  # rad
    K_B = 200000.0
    K_TH = 400.0
    K_PH = 8.0          # kJ/mol, n=2
    N_PH = 2
    DEL_PH = np.pi      # cos(2φ+π) = -cos(2φ)

    # 构建 H1-O1-O2-H2: 键长 R_OH/R_OO, 两角 HOO_ANG, 初始二面角 φ0=60deg
    o1 = np.array([0.0, 0.0, 0.0])
    o2 = np.array([R_OO, 0.0, 0.0])
    h1 = np.array([R_OH * np.cos(HOO_ANG),
                   R_OH * np.sin(HOO_ANG), 0.0])

    # H2: 先放 cis (φ=0) 于 xy 平面, 再绕 O1-O2 (x 轴) 旋转 60deg
    phi0 = np.radians(60)
    h2_cis_rel = np.array([-R_OH * np.cos(HOO_ANG),
                           R_OH * np.sin(HOO_ANG), 0.0])
    Rx = np.array([[1, 0, 0],
                   [0, np.cos(phi0), -np.sin(phi0)],
                   [0, np.sin(phi0),  np.cos(phi0)]])
    h2 = o2 + Rx @ h2_cis_rel

    sys = System()
    sys.add_atom("H1", mass=1.008, charge=0.0, r=list(h1), v=[0,0,0])
    sys.add_atom("O1", mass=16.0, charge=0.0,  r=list(o1), v=[0,0,0])
    sys.add_atom("O2", mass=16.0, charge=0.0,  r=list(o2), v=[0,0,0])
    sys.add_atom("H2", mass=1.008, charge=0.0, r=list(h2), v=[0,0,0])

    # 拓扑: 3键 + 2角 + 1二面 (H1-O1-O2-H2)
    sys.bonds = [(0, 1, K_B, R_OH), (1, 2, K_B, R_OO), (2, 3, K_B, R_OH)]
    sys.angles = [(0, 1, 2, K_TH, HOO_ANG), (1, 2, 3, K_TH, HOO_ANG)]
    sys.dihedrals = [(0, 1, 2, 3, K_PH, N_PH, DEL_PH)]
    sys.pairs = []

    sys.particles[3].v = np.array([0.0, 0.0, 2.0])  # 激发扭转

    DT = 0.0005
    N_STEPS = 5000
    OUTPUT_EVERY = 25

    # 计算二面角
    def get_dihedral():
        # r_ij = p_j - p_i 链式向量: H1->O1, O1->O2, O2->H2
        r_ij = sys.particles[1].r - sys.particles[0].r  # H1->O1
        r_jk = sys.particles[2].r - sys.particles[1].r  # O1->O2
        r_kl = sys.particles[3].r - sys.particles[2].r  # O2->H2
        n1 = np.cross(r_ij, r_jk)
        n2 = np.cross(r_jk, r_kl)
        d_jk = np.linalg.norm(r_jk)
        y = np.dot(np.cross(n1, n2), r_jk / d_jk) if d_jk > 1e-10 else 0
        x = np.dot(n1, n2)
        return np.degrees(np.arctan2(y, x))

    fout = open_traj("demo_05a.pdb")
    csvfile = open("demo_05a_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,phi_deg\n")

    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 250 == 0:
            print(f"{step:5d}  {epot:8.3f}  {ekin:8.3f}  {etot:8.3f}")
        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(sys, fout, step)
            phi = get_dihedral()
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{phi:.4f}\n")

    close_traj(fout)
    csvfile.close()
    print(f"\n✅ Demo 5a: H2O2 二面角完成！运行: vmd demo_05a.pdb")


if __name__ == "__main__":
    main()
