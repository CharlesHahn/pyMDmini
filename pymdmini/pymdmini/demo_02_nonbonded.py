"""Demo 2: LJ + Coulomb 非键相互作用。

教学目的:
  1. 两粒子间相互作用力的代码实现
  2. 势能曲线 U(r) 与力 F(r) = -dU/dr 的关系
  3. 能量守恒验证

物理:
  两粒子在 LJ + Coulomb 势下运动
  同号电荷 → 排斥 → 弹开
  异号电荷 → 吸引 → 碰撞

输出: 两粒子轨迹
"""

import sys
sys.path.insert(0, '.')
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces
from pymdmini.writers import open_traj, close_traj, write_pdb_frame_simple


def main():
    # 1. 造系统: 2 粒子, 异号电荷, 初始静止
    #    异号吸引 → 两粒子相向加速 → LJ 排斥平衡 → 振荡
    sys = System()
    sys.add_atom("A", mass=12.0, charge=+0.5,
                 r=[-0.5, 0.0, 0.0], v=[0.0, 0.0, 0.0],
                 sigma=0.3, epsilon=0.5)
    sys.add_atom("B", mass=12.0, charge=-0.5,
                 r=[0.5, 0.0, 0.0], v=[0.0, 0.0, 0.0],
                 sigma=0.3, epsilon=0.5)

    # 非键对: 只有两个粒子
    sys.pairs = [(0, 1)]

    # 2. 参数: 小步长保证数值稳定
    DT = 0.001
    N_STEPS = 1000
    OUTPUT_EVERY = 10

    # 3. 模拟
    fout = open_traj("demo_02.pdb")
    csvfile = open("demo_02_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,xA,xB,vA,vB\n")

    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 10 == 0:
            print(f"{step:5d}  {epot:8.4f}  {ekin:8.4f}  {etot:8.4f}")
        if step % OUTPUT_EVERY == 0:
            coords = [list(p.r) for p in sys.particles]
            names = [p.name for p in sys.particles]
            write_pdb_frame_simple(coords, names, step, fout)
            # 写 CSV (仅输出帧对应的步数)
            xA = coords[0][0]
            xB = coords[1][0]
            vA = sys.particles[0].v[0]
            vB = sys.particles[1].v[0]
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{xA:.6f},{xB:.6f},{vA:.6f},{vB:.6f}\n")

    close_traj(fout)
    csvfile.close()
    print(f"\n✅ Demo 2 完成！运行: vmd demo_02.pdb")


if __name__ == "__main__":
    main()
