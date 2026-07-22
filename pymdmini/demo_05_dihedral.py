"""Demo 5: 丁烷二面角 —— 构象翻转。

教学目的:
  1. 四原子链: 3键+2角+1二面角
  2. 二面角扭转势垒 U=k[1+cos(nφ-δ)]
  3. 反式(trans) vs 邻位交叉(gauche) 构象

初始: C-C-C-C 骨架, 反式起使
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    # 丁烷参数
    C_C_BOND = 0.153                     # nm
    C_CC_ANGLE = 112.0 * np.pi / 180    # rad
    K_B_CC = 200000.0
    K_THETA_CCC = 500.0
    K_PHI_CCCC = 6.0    # kJ/mol, n=3
    N_PHI = 3
    DELTA_PHI = 0.0

    # 构建 z 字形骨架（反式起始）
    c0 = np.array([0.0, 0.0, 0.0])
    c1 = np.array([C_C_BOND, 0.0, 0.0])
    c2 = c1 + np.array([C_C_BOND * np.cos(np.pi - C_CC_ANGLE),
                        C_C_BOND * np.sin(np.pi - C_CC_ANGLE), 0.0])
    c3 = c2 + np.array([C_C_BOND * np.cos(np.pi - C_CC_ANGLE),
                        -C_C_BOND * np.sin(np.pi - C_CC_ANGLE), 0.0])

    sys = System()
    for i, pos in enumerate([c0, c1, c2, c3]):
        sys.add_atom(f"C{i}", mass=12.0, charge=0.0,
                     r=list(pos), v=[0.0, 0.0, 0.0])

    # 拓扑: 3键 + 2角 + 1二面角
    sys.bonds = [(0, 1, K_B_CC, C_C_BOND),
                 (1, 2, K_B_CC, C_C_BOND),
                 (2, 3, K_B_CC, C_C_BOND)]
    sys.angles = [(0, 1, 2, K_THETA_CCC, C_CC_ANGLE),
                  (1, 2, 3, K_THETA_CCC, C_CC_ANGLE)]
    sys.dihedrals = [(0, 1, 2, 3, K_PHI_CCCC, N_PHI, DELTA_PHI)]
    sys.pairs = []  # 非键排除

    # 给 C3 一个初速度，激发二面角转动
    sys.particles[3].v = np.array([0.0, 0.0, 2.0])

    DT = 0.0005     # 0.5 fs
    N_STEPS = 5000
    OUTPUT_EVERY = 25

    fout = open_traj("demo_05.pdb")
    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 250 == 0:
            print(f"{step:5d}  {epot:8.3f}  {ekin:8.3f}  {etot:8.3f}")
        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(sys, fout, step)

    close_traj(fout)
    print(f"\n✅ Demo 5: 丁烷二面角完成！运行: vmd demo_05.pdb")


if __name__ == "__main__":
    main()
