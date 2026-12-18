# pymdmini — 从第一性原理出发的分子动力学教学引擎

一个纯 Python + numpy 的分子动力学教学引擎，专为课堂演示设计。

**核心理念：** 每一个物理公式都对应一个独立的函数。学生打开 `.py` 文件就能在源码中找到对应的代码行。

从 1 个粒子的惯性运动开始，逐步添加力、键、角、二面角、周期性边界条件、邻居列表、控温控压，**每一步只引入一个新概念**。

---

## 教学链条

```
分子结构链   1→2→3→4→5    单粒子 → 二面角
系综模拟链   6→7→8         NVE → NVT → NPT
```

| Demo | 文件 | 粒子 | 物理概念 | 运行 |
|------|------|------|---------|------|
| 1. 惯性运动 | `demo_01_inertia.py` | 1 粒子 | F=0→a=0, v=0, E_pot=0, E_kin=0 | `python3 pymdmini/demo_01_inertia.py` |
| 2. 非键相互作用 | `demo_02_nonbonded.py` | 2 粒子 | LJ+Coulomb, 异号吸引/同号排斥 | `python3 pymdmini/demo_02_nonbonded.py` |
| 3. 键伸缩 | `demo_03_bond.py` | 2 原子(C-O) | 谐振子 U=½k(r-r₀)², E_pot↔E_kin 交替 | `python3 pymdmini/demo_03_bond.py` |
| 4. 水分子键角 | `demo_04_angle.py` | 3 原子(O+2H) | SPC/E 几何, 2键+1角 | `python3 pymdmini/demo_04_angle.py` |
| 5a. H₂O₂ 二面角 | `demo_05_proper_h2o2.py` | 4 原子(H1-O1-O2-H2) | proper dihedral, n=2, φ 扭转 | `python3 pymdmini/demo_05_proper_h2o2.py` |
| 5b. NH₃ 伞形振动 | `demo_05_improper_nh3.py` | 4 原子(N+3H) | improper dihedral, k=120 kJ/rad² | `python3 pymdmini/demo_05_improper_nh3.py` |
| 6. LJ 流体 NVE | `demo_06_water_nve.py` | 125 Ar | PBC+cutoff+邻居列表, 能量漂移<0.4% | `python3 pymdmini/demo_06_water_nve.py` |
| 7. LJ 流体 NVT | `demo_07_water_nvt.py` | 125 Ar | Berendsen 恒温, 500K→300K 收敛 | `python3 pymdmini/demo_07_water_nvt.py` |
| 8. LJ 流体 NPT | `demo_08_water_npt.py` | 125 Ar | Berendsen 恒压, 盒长涨落 | `python3 pymdmini/demo_08_water_npt.py` |

```bash
# 运行模拟
python3 pymdmini/demo_01_inertia.py

# 可视化轨迹
vmd demo_01.pdb
# 或
pymol demo_01.pdb
```

---

## 引擎架构

```
pymdmini/
├── core.py           # Particle + System 数据容器
├── forces.py         # 💎 势能力引擎 (LJ/Coulomb/键/角/二面角/PBC/邻居列表)
├── integrate.py      # Velocity Verlet 积分器
├── thermo.py         # Berendsen 恒温/恒压 + Maxwell-Boltzmann 速度分配
├── writers.py        # PDB 多帧轨迹输出
│
├── demo_01_inertia.py      ~ demo_08_water_npt.py    # 9 个教学演示
└── demo_06_water_vacuum.py  # (实验) 真空水团簇
```

### 核心: `forces.py`

一个函数对应一种势能项：

| 函数 | 作用 | 物理公式 |
|------|------|---------|
| `lj_force()` | LJ 色散+排斥 | U=4ε[(σ/r)¹²-(σ/r)⁶] |
| `coulomb_force()` | 静电作用 | U=ke·q₁q₂/r |
| `bond_force()` | 键伸缩 | U=½·k·(r-r₀)² |
| `angle_force()` | 键角弯曲 | U=½·k_θ·(θ-θ₀)² |
| `dihedral_force()` | 二面角扭转 | U=k·[1+cos(nφ-δ)] |
| `compute_forces()` | 主控函数 | 遍历全部相互作用计算 F=-∇U |
| `build_verlet_list()` | 邻居列表 | Verlet 列表优化非键对搜索 |
| `distance_pbc()` | 最小镜像 | 周期性边界条件 |

---

## 引擎特色

| 特性 | 说明 |
|------|------|
| **纯 Python + numpy** | 零外部依赖，任何机器可跑 |
| **单位制** | nm, kJ/mol, ps, e, K (与 GROMACS 兼容) |
| **积分器** | Velocity Verlet (辛算法, 保相空间体积) |
| **输出格式** | 多帧 PDB, VMD/PyMOL 直接打开 |
| **抗数值发散** | Coulomb 力用 r³ 向量形式避免符号错误 |
| **定期仪表盘** | 定期打印 Epot/Ekin/Etot（部分含 T） |

### 物理常数

| 常数 | 值 | 来源 |
|------|-----|------|
| k_B | 0.008314462618 kJ/(mol·K) | CODATA 2019 |
| ke | 138.935458 kJ·nm/(mol·e²) | GROMACS, CODATA 2010 |
| bar 换算 | 16.6054 bar per kJ/(mol·nm³) | 手动推导 |

---

## 参数来源

| 模型/参数 | 来源文献 |
|-----------|---------|
| SPC/E 水模型 (O) | Berendsen et al., JPC 91, 6269 (1987) |
| SPC/E σ, ε | NIST 标准参考计算 |
| CHARMM TIP3P H LJ | MacKerell et al., JPCB 102, 3586 (1998) |
| Berendsen 恒温/恒压 | Berendsen et al., JCP 81, 3684 (1984) |
| 二面角力 | Blondel & Karplus, JCC 17, 1132 (1996) |

---

## 参考

- Toy-MD (dspoel): https://github.com/dspoel/Toy-MD — PDB 输出和主循环结构参考
- GROMACS 手册: https://manual.gromacs.org/ — 单位制和常数验证
- LAMMPS: https://docs.lammps.org/Howto_tip3p.html — 水模型参数验证

---

## 许可

MIT
