"""Demo 1: 牛顿第一定律 —— 无外力匀速直线运动。

教学目的:
  1. F=0 → a=0 → v=const 的代码实现
  2. Velocity Verlet 在无外力时的表现
  3. 能量守恒: E_pot=0, E_kin=const

物理:
  F=0, a=0, v(t)=v(0), r(t)=r(0)+v·t
  E_kin = ½mv² = 常数

输出: 粒子沿 x 轴移动
可视化: vmd demo_01.pdb
"""

import sys
sys.path.insert(0, '.')
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.writers import open_traj, close_traj, write_pdb_frame_simple


def main():
    # 1. 造系统: 1 粒子, m=1, 沿 x 初速 1
    sys = System()
    sys.add_atom("X", mass=1.0, charge=0.0,
                 r=[0.0, 0.0, 0.0],
                 v=[1.0, 0.0, 0.0])

    # 2. 参数
    DT = 0.01       # ps
    N_STEPS = 200
    OUTPUT_EVERY = 5

    # 3. 模拟
    fout = open_traj("demo_01.pdb")
    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    ekin_prev = None
    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin

        if step % 10 == 0:
            print(f"{step:5d}  {epot:8.4f}  {ekin:8.4f}  {etot:8.4f}")
        if step % OUTPUT_EVERY == 0:
            coords = [list(p.r) for p in sys.particles]
            names = [p.name for p in sys.particles]
            write_pdb_frame_simple(coords, names, step, fout)
        ekin_prev = ekin

    close_traj(fout)

    # 4. 自检
    expected_disp = 1.0 * DT * N_STEPS  # v·Δt·N
    actual_disp = sys.particles[0].r[0]
    print(f"\n✅ Demo 1 完成！")
    print(f"   位置: x = {actual_disp:.4f} (期望 ~{expected_disp:.4f})")
    print(f"   动能: {ekin:.4f} (不变, 应为 0.5)")
    print(f"   运行: vmd demo_01.pdb  (或 pymol demo_01.pdb)")


if __name__ == "__main__":
    main()
