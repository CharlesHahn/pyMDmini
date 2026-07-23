"""Demo 4: 水分子键角弯曲。

教学目的:
  1. 三原子分子: 2个键 + 1个角
  2. 角度自由度与弯曲振动
  3. SPC/E 水分子几何

初始: O 在原点, H 在两侧, 平衡角 109.47° (SPC/E), 键长 0.1 nm
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces
from pymdmini.writers import open_traj, write_pdb_frame, close_traj


def main():
    # 水分子参数: SPC/E 几何（见勘误 1/4）
    O_H_BOND = 0.1           # nm (1.0 Å)
    H_O_H_ANGLE = 109.47 * np.pi / 180  # rad (1.911 rad)
    K_B_OH = 380000.0        # kJ/(mol·nm²), 见勘误4
    K_THETA = 460.0          # kJ/(mol·rad²), 见勘误4

    # O 在原点, 在 xy 平面计算 H 位置
    half_angle = H_O_H_ANGLE / 2
    h1_pos = [O_H_BOND * np.sin(half_angle),
              O_H_BOND * np.cos(half_angle), 0.0]
    h2_pos = [-O_H_BOND * np.sin(half_angle),
              O_H_BOND * np.cos(half_angle), 0.0]

    sys = System()
    o_idx = sys.add_atom("OW", mass=16.0, charge=0.0,
                         r=[0.0, 0.0, 0.0], v=[0.0, 0.0, 0.0])
    h1_idx = sys.add_atom("HW1", mass=1.0, charge=0.0,
                          r=h1_pos, v=[0.0, 0.0, 0.0])
    h2_idx = sys.add_atom("HW2", mass=1.0, charge=0.0,
                          r=h2_pos, v=[0.0, 0.0, 0.0])

    # 拓扑: 2 键 + 1 角
    sys.bonds = [(o_idx, h1_idx, K_B_OH, O_H_BOND),
                 (o_idx, h2_idx, K_B_OH, O_H_BOND)]
    sys.angles = [(h1_idx, o_idx, h2_idx, K_THETA, H_O_H_ANGLE)]
    sys.pairs = []

    # 初始微扰: 给 H 原子初速度
    sys.particles[h1_idx].v = np.array([0.5, 0.0, 0.0])
    sys.particles[h2_idx].v = np.array([-0.5, 0.0, 0.0])

    DT = 0.0002   # 0.2 fs (高频振动需要小步长)
    N_STEPS = 3000
    OUTPUT_EVERY = 20

    # 计算键角的函数
    def get_angle():
        v1 = sys.particles[h1_idx].r - sys.particles[o_idx].r
        v2 = sys.particles[h2_idx].r - sys.particles[o_idx].r
        cos_a = np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2))
        return np.degrees(np.arccos(np.clip(cos_a, -1, 1)))

    fout = open_traj("demo_04.pdb")
    csvfile = open("demo_04_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,angle_deg,r_oh1,r_oh2\n")

    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 200 == 0:
            print(f"{step:5d}  {epot:8.3f}  {ekin:8.3f}  {etot:8.3f}")
        if step % OUTPUT_EVERY == 0:
            write_pdb_frame(sys, fout, step)
            # CSV
            angle = get_angle()
            r1 = np.linalg.norm(sys.particles[h1_idx].r - sys.particles[o_idx].r)
            r2 = np.linalg.norm(sys.particles[h2_idx].r - sys.particles[o_idx].r)
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{angle:.4f},{r1:.6f},{r2:.6f}\n")

    close_traj(fout)
    csvfile.close()
    print(f"\n✅ Demo 4: 水分子键角完成！运行: vmd demo_04.pdb")


if __name__ == "__main__":
    main()
