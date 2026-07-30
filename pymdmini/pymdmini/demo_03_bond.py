"""Demo 3: 键伸缩（谐振子）—— 简谐振动。

教学目的:
  1. 化学键的谐振子模型 U=½k(r-r₀)²
  2. E_pot ↔ E_kin 周期性能量转换
  3. 振动周期与力常数 k、约化质量 μ 的关系

物理:
  U=½k(r-r₀)², T_osc = 2π√(μ/k), μ = m₁m₂/(m₁+m₂)
  初始拉伸后释放 → 简谐振动

输出: 两个原子在键约束下振动
"""

import sys
sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces
from pymdmini.writers import open_traj, close_traj, write_pdb_frame_simple


def main():
    # 1. 造系统: C-O 键, 初始拉伸 0.03 nm
    sys = System()
    sys.add_atom("C", mass=12.0, charge=0.0,
                 r=[0.0, 0.0, 0.0], v=[0.0, 0.0, 0.0])
    sys.add_atom("O", mass=16.0, charge=0.0,
                 r=[0.15, 0.0, 0.0], v=[0.0, 0.0, 0.0])  # r₀=0.12, 拉伸至 0.15

    # 键拓扑: (i, j, k_b, r0)
    sys.bonds.append((0, 1, 300000.0, 0.12))

    # 排除键连原子: pairs 为空, 不计算非键
    sys.pairs = []

    # 2. 参数: 小步长适应高频振动
    DT = 0.0002    # 0.2 fs
    N_STEPS = 2000
    OUTPUT_EVERY = 10

    # 3. 模拟
    fout = open_traj("demo_03.pdb")
    csvfile = open("demo_03_data.csv", "w", encoding="utf-8")
    csvfile.write("step,time,epot,ekin,etot,r,vC,vO\n")

    print(f"{'Step':>5}  {'Epot':>8}  {'Ekin':>8}  {'Etot':>8}")
    print("-" * 40)

    for step in range(N_STEPS):
        epot, ekin = velocity_verlet(sys, DT)
        etot = epot + ekin
        if step % 100 == 0:
            print(f"{step:5d}  {epot:8.3f}  {ekin:8.3f}  {etot:8.3f}")
        if step % OUTPUT_EVERY == 0:
            coords = [list(p.r) for p in sys.particles]
            names = [p.name for p in sys.particles]
            write_pdb_frame_simple(coords, names, step, fout)
            # 写 CSV
            r = np.linalg.norm(sys.particles[0].r - sys.particles[1].r)
            vC = sys.particles[0].v[0]
            vO = sys.particles[1].v[0]
            csvfile.write(f"{step},{step*DT:.4f},{epot:.4f},{ekin:.4f},{etot:.4f},{r:.6f},{vC:.6f},{vO:.6f}\n")

    close_traj(fout)
    csvfile.close()

    # 4. 自检
    mu = 12 * 16 / (12 + 16)  # 约化质量 [g/mol]
    T_osc = 2 * np.pi * np.sqrt(mu / 300000.0)  # ps
    print(f"\n✅ Demo 3 完成！")
    print(f"   理论周期 T = 2π√(μ/k) ≈ {T_osc:.4f} ps")
    print(f"   运行: vmd demo_03.pdb")


if __name__ == "__main__":
    main()
