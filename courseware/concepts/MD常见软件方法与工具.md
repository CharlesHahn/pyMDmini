# MD 常见软件、方法、工具全景

> 整理时间：2026-07-23
> 用途：Lesson 1 C1 — MD 常见方法、软件及配套工具
>
> **说明**：本文档按"模拟引擎 — 建模方法 — 分析工具 — 辅助工具"四层架构，系统梳理 MD 生态中的主流软件和方法。每个工具配有核心特点、适用场景和文献引用。

---

## 一、总览：MD 工具四层架构

```
  ┌─────────────────────────────────────────────────────────────┐
  │                    第四层：分析工具                          │
  │  VMD · PyMOL · ChimeraX · MDAnalysis · MDTraj · PLIP ·     │
  │  gmx_MMPBSA · PyReweighting · MSMBuilder · HTMD            │
  ├─────────────────────────────────────────────────────────────┤
  │                    第三层：增强采样与特殊方法                  │
  │  PLUMED · Colvars · SSAGES · PyEMMA · OPES ·               │
  │  MetaD · REMD · aMD · Hamiltonian Replica Exchange          │
  ├─────────────────────────────────────────────────────────────┤
  │                    第二层：建模与系统准备                      │
  │  CHARMM-GUI · AmberTools · pdb2gmx · CGenFF · GAFF ·       │
  │  ACPYPE · LigParGen · SwissParam · ATB · PDBFixer ·        │
  │  PROPKA · H++ · PDB2PQR · Solvate · genion                  │
  ├─────────────────────────────────────────────────────────────┤
  │                    第一层：模拟引擎                           │
  │  GROMACS · AMBER · NAMD · CHARMM · OpenMM · Desmond ·      │
  │  LAMMPS · GROMOS · CP2K · Tinker · GENESIS                  │
  └─────────────────────────────────────────────────────────────┘
```

---

## 二、第一层：模拟引擎（Simulation Engines）

### 2.1 GROMACS

| 项目 | 信息 |
|------|------|
| **开发者** | 格罗宁根大学等国际合作 |
| **首发年份** | 1995 |
| **许可证** | 开源 (LGPL 2.1) |
| **官网** | [gromacs.org](https://www.gromacs.org) |
| **核心语言** | C/C++ |

**核心特点**：
- 生物分子模拟的"事实标准"，**学术用户最广泛**
- 支持所有主流力场：AMBER、CHARMM、OPLS、GROMOS
- **GPU 加速**：CUDA + SYCL（2025+ 支持AMD/Intel GPU）+ AMD HIP
- 内置完整的分析工具链（`gmx rms`, `gmx sasa`, `gmx hbond` 等 100+ 工具）
- 支持 QM/MM（通过 CP2K 接口）
- 2023 引入 GPU decomposition for PME，多节点性能提升高达 21×
- 2024 版在 65,536 CPU 核上实现近完美强扩展，2 亿原子体系达 35 ns/天

**典型应用**：蛋白质-配体模拟、膜蛋白、自由能计算、FEP

**关键文献**：
- Abraham et al., *SoftwareX* 1-2: 19-25, 2015 — [DOI: 10.1016/j.softx.2015.06.001](https://doi.org/10.1016/j.softx.2015.06.001) — GROMACS 架构
- Kutzner et al., *J. Comput. Chem.* 46: e70059, 2025 — GROMACS 65K CPU 核扩展

### 2.2 AMBER

| 项目 | 信息 |
|------|------|
| **开发者** | Kollman/Case (UCSF) |
| **首发年份** | 1981 |
| **许可证** | AmberTools 开源 (GPL)；AMBER 套件付费（学术免费） |
| **官网** | [ambermd.org](https://ambermd.org) |

**核心特点**：
- **GPU 加速 PMEMD**：单 GPU 性能业界领先
- 原生 AMBER 力场（ff14SB, ff19SB, ff15IPQ 等）
- AmberTools 免费开源：包含 antechamber, tleap, parmchk2, MMPBSA.py 等
- 支持 FEP（pmemd.GPU）、TI、BAR
- 核酸模拟的"黄金标准"

**典型应用**：蛋白质/核酸模拟、自由能计算、MM/PBSA

**关键文献**：
- Case et al., *J. Comput. Chem.* 26: 1668-1688, 2005 — [DOI: 10.1002/jcc.20290](https://doi.org/10.1002/jcc.20290)
- Salomon-Ferrer et al., *J. Chem. Theory Comput.* 9: 3878-3888, 2013 — AMBER GPU PMEMD

### 2.3 NAMD

| 项目 | 信息 |
|------|------|
| **开发者** | Schulten 组 (UIUC) |
| **首发年份** | 1990s |
| **许可证** | 学术免费，非开源 |
| **官网** | [ks.uiuc.edu/Research/namd](https://www.ks.uiuc.edu/Research/namd) |

**核心特点**：
- **大规模并行能力**最强，适合超算
- 与 **VMD** 紧密集成（同一团队开发）
- 原生 CHARMM 力场支持
- 通过 VMD 的 Membrane Plugin 提供最友好的膜蛋白模拟流程
- 支持 QM/MM、自由能计算

**典型应用**：膜蛋白、大体系、超算大规模并行

**关键文献**：
- Phillips et al., *J. Comput. Chem.* 26: 1781-1802, 2005 — [DOI: 10.1002/jcc.20289](https://doi.org/10.1002/jcc.20289)
- Phillips et al., *J. Chem. Phys.* 153: 044130, 2020 — NAMD 3.0

### 2.4 CHARMM

| 项目 | 信息 |
|------|------|
| **开发者** | Karplus 组 (Harvard) |
| **首发年份** | 1983 |
| **许可证** | 商业 |
| **官网** | [charmm.org](https://charmm.org) |

**核心特点**：
- **最全面的生物分子模拟平台**，功能极为丰富
- CHARMM 力场的"原生"引擎
- 支持 Drude 极化力场
- 丰富的增强采样方法（REMD, TMD, ABF 等）
- 与 CHARMM-GUI 形成完整生态

**典型应用**：力场开发、高级模拟方法、QM/MM

**关键文献**：
- Brooks et al., *J. Comput. Chem.* 30: 1545-1614, 2009 — [DOI: 10.1002/jcc.21287](https://doi.org/10.1002/jcc.21287)

### 2.5 OpenMM

| 项目 | 信息 |
|------|------|
| **开发者** | Pande 组 (Stanford) → 开源社区 |
| **首发年份** | 2009 |
| **许可证** | 开源 (MIT) |
| **官网** | [openmm.org](https://openmm.org) |

**核心特点**：
- **GPU 原生**设计，纯 Python API
- 最易扩展和编程的 MD 引擎
- 支持自定义力场和自定义积分器
- 支持所有主流力场
- 适合 ML/DL 集成和快速原型开发

**典型应用**：AI+MD 集成、自定义力场、教学

**关键文献**：
- Eastman et al., *PLoS Comput. Biol.* 13: e1005659, 2017 — [DOI: 10.1371/journal.pcbi.1005659](https://doi.org/10.1371/journal.pcbi.1005659)

### 2.6 Desmond

| 项目 | 信息 |
|------|------|
| **开发者** | D. E. Shaw Research |
| **首发年份** | 2006 |
| **许可证** | 商业（学术免费） |
| **官网** | [deshawresearch.com](https://www.deshawresearch.com) |

**核心特点**：
- **专用硬件（Anton）的软件版本**，算法优化出色
- GPU 加速性能极高
- 与 Schrödinger 套件（Maestro）深度集成
- FEP+ 自由能计算精度业界领先
- **适合制药行业标准流程**

**典型应用**：制药公司 FEP 流程、药物设计

**关键文献**：
- Bowers et al., *SC* 2006 — Desmond 首次发布

### 2.7 LAMMPS

| 项目 | 信息 |
|------|------|
| **开发者** | Sandia 国家实验室 |
| **首发年份** | 1995 |
| **许可证** | 开源 (GPL) |
| **官网** | [lammps.org](https://www.lammps.org) |

**核心特点**：
- **最灵活的模块化框架**，支持自定义 pair styles
- 材料科学/聚合物/粗粒化/反应力场（ReaxFF）的**首选**
- 支持 LAMMPS-KOKKOS 跨平台 GPU 加速
- 在三大 E 级超算（Frontier, Aurora, El Capitan）上展示 ML 力场性能可移植性

**典型应用**：材料科学、聚合物、粗粒化、反应模拟

**关键文献**：
- Thompson et al., *Comput. Phys. Commun.* 271: 108171, 2022 — [DOI: 10.1016/j.cpc.2021.108171](https://doi.org/10.1016/j.cpc.2021.108171)
- Johansson et al., arXiv: 2508.13523, 2025 — LAMMPS-KOKKOS E 级超算

### 2.8 其他引擎速览

| 引擎 | 首发 | 许可证 | 核心特点 | 适用场景 |
|------|------|--------|---------|---------|
| **GROMOS** | 1980s | 商业 | 紧凑高效，GROMOS 力场原生 | 生物分子 |
| **CP2K** | 2000s | 开源 (GPL) | AIMD（从头算 MD）为主 | QM/MM, 材料 |
| **Tinker** | 1990s | 开源 | 极化力场（AMOEBA）原生 | 极化力场研究 |
| **GENESIS** | 2011 | 开源 | 日本开发的混合精度 MD | 大体系自由能 |
| **DL_POLY** | 1990s | 开源 | 通用 MD，并行效率高 | 材料、液体 |

### 2.9 引擎性能基准对比

**24 万原子体系，单 GPU H100 性能**（数据来源：Compute Canada MD Benchmarks, 2026）：

| 引擎 | 模块 | 速度 (ns/day) | GPU 效率 |
|------|------|-------------|---------|
| GROMACS 2024 | cuda.mpi | 265 | 41% (4 GPU) |
| AMBER 24 | pmemd.cuda | 169 | 38% (4 GPU) |
| GROMACS 2024 | cuda (单 GPU) | 148 | 100% (1 GPU) |
| AMBER 24 | pmemd.cuda (单 GPU) | 110 | 100% (1 GPU) |
| NAMD 3 | cuda | ~80 | 良好 |

---

## 三、第二层：建模与系统准备工具

### 3.1 蛋白质结构准备

| 工具 | 平台 | 功能 | 文献/来源 |
|------|------|------|----------|
| **pdb2gmx** (GROMACS) | 命令行 | PDB → 拓扑 + 坐标 | GROMACS 内置 |
| **tleap** (AmberTools) | 命令行 | 生成 AMBER 拓扑/坐标 | Case et al., 2005 |
| **CHARMM-GUI** | 网页 | 交互式体系构建 | [charmm-gui.org](https://charmm-gui.org) |
| **PDBFixer** | Python | 修复 PDB 缺失原子等 | openmm 工具包 |
| **PDB2PQR** | 网页/命令行 | 分配质子化状态、电荷 | [DOI: 10.1002/jcc.21968](https://doi.org/10.1002/jcc.21968) |
| **PROPKA** | 命令行/Python | pKa 预测 + 质子化状态 | [DOI: 10.1002/pro.2229](https://doi.org/10.1002/pro.2229) |
| **H++** | 网页 | pKa 计算 + 质子化分配 | [biophysics.cs.vt.edu](https://biophysics.cs.vt.edu) |

### 3.2 CHARMM-GUI —— 最全面的体系构建平台

**特点**：无需安装的网页服务，交互式构建从简单蛋白到复杂膜蛋白体系。

**主要功能模块**：
- **PBF/PDB Reader**：读取 PDB 并生成 CHARMM 输入
- **Membrane Builder**：膜蛋白体系构建（最受欢迎）
- **Nanodisc Builder**：Nanodisc 体系
- **Solvation Builder**：溶剂化
- **Glycan Reader**：糖基化
- **Martini Maker**：粗粒化体系
- **QM/MM Input Generator**：QM/MM 输入
- **Enhanced Sampler**：增强采样

**关键文献**：
- Jo et al., *J. Comput. Chem.* 29: 1859-1865, 2008 — [DOI: 10.1002/jcc.20945](https://doi.org/10.1002/jcc.20945)
- Lee et al., *J. Chem. Theory Comput.* 12: 405-413, 2016 — CHARMM-GUI 10年

### 3.3 小分子拓扑与力场参数化

| 工具 | 对应力场 | 原理 | 输入格式 | 文献 |
|------|---------|------|---------|------|
| **Antechamber** (AmberTools) | GAFF/GAFF2 | QM 计算 → RESP 电荷拟合 | PDB/MOL2/SDF | Wang et al., *J. Comput. Chem.* 25: 1157, 2004 |
| **ACPYPE** | GAFF (GROMACS格式) | antechamber 的 Python 封装 | PDB/MOL2 | Sousa da Silva et al., *BMC Res. Notes* 5: 367, 2012 |
| **CGenFF** | CHARMM | 类比参数化 | MOL2 | Vanommeslaeghe et al., *J. Comput. Chem.* 31: 671, 2010 |
| **LigParGen** | OPLS-AA | QM + 数据库 | SMILES/SDF | Dodda et al., *Nucleic Acids Res.* 45: W331, 2017 |
| **SwissParam** | CHARMM/MMFF | 快速参数化 | MOL2/SDF | Zoete et al., *J. Comput. Chem.* 32: 2359, 2011 |
| **ATB** | GROMOS 54A7 | QM + 数据库 | PDB/MOL2/SMILES | Malde et al., *J. Chem. Theory Comput.* 7: 4026, 2011 |
| **OpenFF Toolkit** | OpenFF (Sage) | 直接基于 QM 数据的参数化 | SMILES/SDF | openforcefield.org |
| **MKTOP** | GROMOS | 自动拓扑生成 | PDB | — |

### 3.4 体系构建完整流程

以一个典型的蛋白质-小分子复合物模拟为例：

```
  PDB 结构
     │
     ▼
  ┌──────────────┐
  │ 蛋白质准备    │  pdb2gmx (GROMACS) 或 tleap (AmberTools)
  │              │  PROPKA 确定质子化状态
  └──────────────┘
     │
  ┌──────────────┐
  │ 小分子准备    │  Antechamber + ACPYPE (GAFF) 或 CGenFF 等
  │              │  几何优化 + 电荷拟合
  └──────────────┘
     │
  ┌──────────────┐
  │ 复合物组装    │  CHARMM-GUI 或手动拼接
  │              │  定义盒子、溶剂化、加离子
  └──────────────┘
     │
  ┌──────────────┐
  │ 能量最小化    │  steepest descent + conjugate gradient
  └──────────────┘
     │
  ┌──────────────┐
  │ 平衡模拟      │  NVT (位置限制) → NPT (无限制)
  └──────────────┘
     │
  ┌──────────────┐
  │ 生产模拟      │  NPT / NVT production run
  └──────────────┘
```

---

## 四、第三层：增强采样与高级方法

### 4.1 PLUMED —— 通用增强采样库

| 项目 | 信息 |
|------|------|
| **官网** | [plumed.org](https://www.plumed.org) |
| **许可证** | 开源 (LGPL) |
| **接口** | GROMACS, AMBER, NAMD, OpenMM, LAMMPS, CP2K |

**核心功能**：
- **元动力学 (Metadynamics)**：经典、well-tempered、multiple walker
- **OPES** (On-the-fly Probability Enhanced Sampling)：2022 年最新方法
- **umbrella sampling**、**Steered MD**
- **路径集体变量** (Path Collective Variables)
- **数据驱动的集体变量** (Deep-TICA, VAMPnet)

**关键文献**：
- Tribello et al., *Comput. Phys. Commun.* 185: 604-613, 2014 — [DOI: 10.1016/j.cpc.2013.09.018](https://doi.org/10.1016/j.cpc.2013.09.018)
- Bussi & Tribello, *Methods Mol. Biol.* 2022 — PLUMED 教程

### 4.2 Colvars 模块

**特点**：内置于 NAMD、LMD 等引擎的集体变量与偏置势模块，类似 PLUMED 但集成度更高。

**支持方法**：ABF (Adaptive Biasing Force)、Metadynamics、Harmonic restraints、Steered MD

### 4.3 其他增强采样工具

| 工具/方法 | 集成引擎 | 特点 |
|----------|---------|------|
| **SSAGES** | LAMMPS, GROMACS, OpenMM | Python 驱动的增强采样框架 |
| **PyEMMA** | 独立 | 马尔可夫状态模型 (MSM) 构建与分析 |
| **HTMD** | GROMACS, AMBER, NAMD, OpenMM | 自适应采样 + MSM 一体化 |
| **MSMBuilder** | 独立 | MSM 构建工具包 |
| **PyReweighting** | 独立 | 加速 MD 重加权分析 |

### 4.4 自由能计算方法与工具

| 方法 | 原理 | 工具 | 精度 | 成本 |
|------|------|------|------|------|
| **MM/PBSA** | 隐式溶剂 + 构象熵 | gmx_MMPBSA, MMPBSA.py | 中等 | 低 |
| **MM/GBSA** | 同上，使用 GB 模型 | gmx_MMPBSA, MMPBSA.py | 中等 | 低 |
| **FEP** | 炼金术自由能微扰 | GROMACS, Desmond FEP+, AMBER pmemd | 高 | 高 |
| **TI** | 热力学积分 | GROMACS, AMBER | 高 | 高 |
| **BAR/MBAR** | 自由能微扰 + 多态 | GROMACS, AMBER, pymbar | 高 | 中 |
| **Metadynamics** | 偏置势 + 重加权 | PLUMED | 中-高 | 中 |
| **DeepBAR** | 深度学习自由能 | 独立 | 高 | 中 |

**关键文献**：
- Wang et al., *J. Comput. Chem.* 40: 2309-2318, 2019 — gmx_MMPBSA
- Homeyer et al., *J. Comput. Chem.* 36: 1931-1939, 2015 — MMPBSA.py

---

## 五、第四层：分析工具

### 5.1 可视化工具

| 工具 | 许可证 | 核心优势 | 适用场景 |
|------|--------|---------|---------|
| **VMD** | 学术免费 | MD 轨迹分析最强，Tcl/Python 脚本 | MD 轨迹、大体系 |
| **PyMOL** | 开源/商业 | 出版级渲染质量 | 结构图、发表论文 |
| **ChimeraX** | 学术免费 | 现代界面，cryo-EM 集成 | 冷冻电镜、结构分析 |
| **UCSF Chimera** | 学术免费 | 成熟稳定 | 通用结构分析 |
| **Mol\* (MolStar)** | 开源 | 网页端 | 在线展示与共享 |

**工具对比**：

| 特性 | VMD | PyMOL | ChimeraX |
|------|-----|-------|---------|
| 渲染质量 | 中 | 高（最高） | 高 |
| 轨迹分析 | 最强 | 弱 | 中 |
| 脚本能力 | Tcl/Python | Python | Python |
| 大体系处理 | 最好 | 中 | 好 |
| 学习曲线 | 陡 | 中 | 平缓 |
| 最佳用途 | **MD 轨迹分析** | **发表论文图** | **cryo-EM 建模** |

**关键文献**：
- Humphrey et al., *J. Mol. Graph.* 14: 33-38, 1996 — VMD
- Schrödinger LLC — PyMOL
- Goddard et al., *Protein Sci.* 27: 14-25, 2018 — ChimeraX

### 5.2 Python 分析库

| 库 | 特点 | 文献 |
|----|------|------|
| **MDAnalysis** | 对象化 API，支持多种格式，活跃社区 | Michaud-Agrawal et al., *J. Comput. Chem.* 32: 2319, 2011 |
| **MDTraj** | 轻量、快速、与 scikit-learn 集成 | McGibbon et al., *Biophys. J.* 109: 1528, 2015 |
| **Bio3D** | R 语言，专为蛋白质构象分析设计 | Grant et al., *Bioinformatics* 22: 2695, 2006 |
| **LOOS** | C++ 底层，快速 | Romo et al., *J. Comput. Chem.* 35: 2305, 2014 |
| **cclib** | 量子化学输出解析 | O'boyle et al., *J. Comput. Chem.* 29: 839, 2008 |

**MDAnalysis vs MDTraj 对比**：

| 特性 | MDAnalysis | MDTraj |
|------|-----------|--------|
| 格式支持 | 最广泛 (50+) | 20+ |
| 速度 | 中等 | 快（Cython 优化） |
| 功能 | 最完整 | 核心功能 |
| 学习曲线 | 平缓 | 平缓 |
| 社区 | 活跃 | 活跃 |
| 推荐场景 | 常规分析 + 复杂工作流 | 快速计算 + 在线分析 |

### 5.3 GROMACS 内置分析工具

GROMACS 提供了 100+ 命令行分析工具，覆盖所有常见分析需求：

| 类别 | 工具 | 功能 |
|------|------|------|
| **结构分析** | `gmx rms` | RMSD 计算 |
| | `gmx rmsf` | 原子均方根涨落 |
| | `gmx gyrate` | 回旋半径 Rg |
| | `gmx sasa` | 溶剂可及表面积 |
| | `gmx dssp` | 二级结构分配 |
| | `gmx distance` | 距离/距离分布 |
| **相互作用** | `gmx hbond` | 氢键分析 |
| | `gmx saltbr` | 盐桥分析 |
| | `gmx energy` | 能量组成 |
| **动力学** | `gmx msd` | 均方位移 |
| | `gmx covar` | 协方差矩阵 |
| | `gmx anaeig` | 本征向量分析 (PCA) |
| | `gmx sham` | 自由能面 |
| **分析处理** | `gmx trjconv` | 轨迹转换/裁剪 |
| | `gmx trjcat` | 轨迹连接 |
| | `gmx cluster` | 聚类分析 |
| **自由能** | `gmx bar` | BAR 自由能计算 |
| | `gmx wham` | WHAM 加权直方图 |
| | `gmx alchemical` | 炼金术自由能 |

### 5.4 专用分析工具

| 工具 | 功能 | 文献 |
|------|------|------|
| **PLIP** | 蛋白-配体相互作用分析 | Salentin et al., *Nucleic Acids Res.* 43: W443, 2015 |
| **ProLIF** | Python 蛋白-配体相互作用指纹 | [GitHub](https://github.com/chemosim-lab/ProLIF) |
| **WaterMap** | 水分子热力学分析 | Schrödinger 套件 |
| **gmx_MMPBSA** | MM/PBSA 自由能计算 | Valdés-Tresanco et al., *J. Chem. Inf. Model.* 61: 4541, 2021 |
| **DuIvyTools** | GROMACS 结果分析与可视化 | 韩银磊开发，70+ 文献正引 |
| **DuIvyProcedures** | MD 一站式自动化分析 | 韩银磊开发 |

---

## 六、工作流与自动化工具

### 6.1 综合工作流平台

| 工具 | 特点 | 文献 |
|------|------|------|
| **CHARMM-GUI** | 网页端交互式体系构建 | 见 3.2 节 |
| **HTMD** | 自适应采样 + MSM 一体化 | Doerr et al., *J. Chem. Theory Comput.* 12: 1845, 2016 |
| **PRISM** | AI-Agent 辅助的蛋白-配体系统构建 | [GitHub: AIB001/PRISM](https://github.com/AIB001/PRISM) |
| **BioExcel** | HPC 模块化 MD 工作流 | bioexcel.eu |
| **Galaxy** | 网页端 MD 工作流 | usegalaxy.eu |
| **Auto3D** | MD 准备自动化 | Auto3D 文档 |

### 6.2 格式转换工具

| 工具 | 功能 | 文献 |
|------|------|------|
| **ParmEd** | 拓扑互转 (AMBER↔GROMACS↔CHARMM↔NAMD) | Swails et al., *J. Comput. Chem.* 39: 1147, 2018 |
| **InterMol** | 文件格式转换 | Shirts et al., *J. Comput. Aided Mol. Des.* 31: 147, 2017 |
| **acpype** | AMBER → GROMACS 拓扑转换 | Sousa da Silva et al., 2012 |
| **charmm2gmx** | CHARMM → GROMACS 拓扑转换 | — |
| **OpenMM** | 读取多种格式，输出统一 | Eastman et al., 2017 |

---

## 七、力场总览

### 7.1 经典力场

| 力场 | 类型 | 开发组 | 适用体系 | 文献 |
|------|------|--------|---------|------|
| **AMBER ff14SB** | 全原子 | UCSF (Kollman/Case) | 蛋白质、核酸 | Maier et al., *J. Chem. Theory Comput.* 11: 3696, 2015 |
| **AMBER ff19SB** | 全原子 | UCSF (Case) | 蛋白质（改进骨架） | Tian et al., *J. Chem. Theory Comput.* 16: 528, 2020 |
| **CHARMM36m** | 全原子 | Harvard (MacKerell) | 蛋白质、膜、核酸 | Huang et al., *Nat. Methods* 14: 71, 2017 |
| **CHARMM36** | 全原子 | Harvard (MacKerell) | 脂质膜 | Klauda et al., *J. Phys. Chem. B* 114: 7830, 2010 |
| **OPLS-AA** | 全原子 | Yale (Jorgensen) | 蛋白质、有机分子 | Robertson et al., *J. Chem. Theory Comput.* 15: 3578, 2019 |
| **OPLS4** | 全原子 | Schrödinger | 蛋白质、小分子 | Lu et al., *J. Chem. Theory Comput.* 17: 4291, 2021 |
| **GROMOS 54A7** | 联合原子 | ETH (van Gunsteren) | 蛋白质 | Schmid et al., *Eur. Biophys. J.* 40: 843, 2011 |

### 7.2 小分子力场

| 力场 | 对应力场族 | 特点 | 文献 |
|------|----------|------|------|
| **GAFF/GAFF2** | AMBER | 通用有机物，覆盖最广 | Wang et al., *J. Comput. Chem.* 25: 1157, 2004 |
| **CGenFF** | CHARMM | CHARMM 兼容 | Vanommeslaeghe et al., *J. Comput. Chem.* 31: 671, 2010 |
| **OPLS-AA (小分子)** | OPLS | 同 OPLS 参数化 | Dodda et al., *Nucleic Acids Res.* 45: W331, 2017 |
| **OpenFF Sage** | 独立 | 直接 QM 数据，开放 | openforcefield.org |

### 7.3 极化力场

| 力场 | 方法 | 特点 | 文献 |
|------|------|------|------|
| **AMOEBA** | 原子多极矩 + 诱导偶极 | 精度最高，计算的物理图像清晰 | Ponder et al., *J. Phys. Chem. B* 114: 2549, 2010 |
| **Drude-2013** | Drude 振子 | 与 CHARMM 兼容 | MacKerell et al., *Chem. Rev.* 116: 4983, 2016 |
| **AMBER ff15IPQ** | 诱导偶极 | AMBER 极化版本 | Debiec et al., *J. Chem. Theory Comput.* 12: 3926, 2016 |

### 7.4 粗粒化力场

| 力场 | 映射比 | 特点 | 文献 |
|------|--------|------|------|
| **Martini 2** | ~4:1 | 最流行的生物 CG 力场 | Marrink et al., *J. Phys. Chem. B* 111: 7812, 2007 |
| **Martini 3** | ~4:1 | 2021 更新，大幅改进 | Souza et al., *Nat. Methods* 18: 382, 2021 |
| **SIRAH** | 可变 | 粗粒化力场，保真度好 | Machado et al., *J. Chem. Theory Comput.* 15: 5921, 2019 |
| **PRIMO** | 可变 | 混合分辨率 | Kar et al., *J. Chem. Theory Comput.* 9: 1449, 2013 |
| **CG with Go-like** | 可变 | 偏置到天然态 | 蛋白质折叠 |

### 7.5 机器学习力场

| 力场 | 架构 | 精度 | 速度 | 文献 |
|------|------|------|------|------|
| **ANI-2x** | 原子中心神经网络 | QM 级别 | 接近经典力场 | Smith et al., *Chem. Sci.* 8: 3192, 2017 |
| **NequIP** | E(3)等变神经网络 | 接近 DFT | ~10⁶ 步/天 | Batzner et al., *Nat. Commun.* 13: 2453, 2022 |
| **MACE** | 多体消息传递 | 接近 DFT | 高效 | Batatia et al., 2022 |
| **AI2BMD** | 蛋白质专用 | ab initio 精度 | 比 DFT 快数个数量级 | *Nature* 2024 |

---

## 八、按典型任务推荐工具链

### 8.1 蛋白-配体模拟（GROMACS 路线）

```
PDB → pdb2gmx (蛋白拓扑) + CGenFF/ACPYPE (配体拓扑)
    → gmx editconf (定义盒子)
    → gmx solvate (溶剂化) + gmx genion (加离子)
    → gmx grompp + gmx mdrun (EM → NVT → NPT → Production)
    → gmx rms/rmsf/sasa/hbond (分析)
    → gmx_MMPBSA (自由能计算)
    → VMD/PyMOL (可视化)
```

### 8.2 膜蛋白模拟（CHARMM-GUI 路线）

```
CHARMM-GUI Membrane Builder (网页)
    → 自动生成 CHARMM/GROMACS/NAMD/AMBER 输入
    → 下载 + 运行 EM → NVT → NPT → Production
    → VMD (膜分析) + MDAnalysis (自定义分析)
```

### 8.3 增强采样 + 自由能计算

```
体系准备 → 选择 CV → PLUMED Metadynamics / OPES
    → 多 walker 并行采样
    → PLUMED sum_hills (重加权构造自由能面)
    → 或 MSM 构建 (PyEMMA)
    → 或 FEP (GROMACS alchemical / Desmond FEP+)
```

### 8.4 大体系 / 全细胞模拟

```
Martini Maker (CHARMM-GUI) / insane.py
    → Martini 3 CG 模拟
    → LAMMPS (大规模并行)
    → 或 GROMACS + CG
    → MDAnalysis / VMD (分析)
```

---

## 九、软件选择决策树

```
你的需求是什么？
│
├─ 常规生物分子 MD（蛋白/核酸/膜）？
│   ├─ 免费、高性能 → GROMACS (最推荐)
│   ├─ 膜蛋白、CHARMM 力场 → NAMD + VMD
│   └─ 制药行业、FEP → Desmond + Schrödinger
│
├─ 需要高精度 / 自定义力场？
│   ├─ 需要极化力场 → AMOEBA (Tinker) / Drude (CHARMM)
│   ├─ 需要 ML 力场 → OpenMM + ANI/MACE
│   └─ 需要 QM/MM → CP2K + GROMACS
│
├─ 材料科学 / 聚合物？
│   └─ LAMMPS (最灵活)
│
├─ 需要增强采样？
│   ├─ 有 CV 先验 → PLUMED + GROMACS
│   └─ 无 CV 先验 → aMD (GROMACS) / OPES (PLUMED)
│
├─ 需要自由能计算？
│   ├─ 快速筛选 → MM/PBSA (gmx_MMPBSA)
│   ├─ 高精度 → FEP (Desmond FEP+ / GROMACS alchemical)
│   └─ 结合自由能面 → MetaD + WHAM
│
├─ 需要粗粒化模拟？
│   └─ Martini 3 (GROMACS/NAMD/LAMMPS)
│
└─ 需要从头算 MD？
    └─ CP2K / Quantum ESPRESSO
```

---

## 十、推荐资源与学习路径

### 10.1 官方教程

| 资源 | 链接 |
|------|------|
| GROMACS 教程 | [manual.gromacs.org](https://manual.gromacs.org) |
| Amber 教程 | [ambermd.org/tutorials](https://ambermd.org/tutorials) |
| CHARMM-GUI 教程 | [charmm-gui.org](https://charmm-gui.org) |
| PLUMED 教程 | [plumed-tutorials.org](https://plumed-tutorials.org) |
| VMD 教程 | [ks.uiuc.edu/Training/Tutorials](https://www.ks.uiuc.edu/Training/Tutorials) |
| MD Tutorials (Justin Lemkul) | [mdtutorials.com](http://www.mdtutorials.com) |

### 10.2 社区论坛

| 资源 | 链接 |
|------|------|
| GROMACS 邮件列表 | [gromacs.org](https://www.gromacs.org) |
| Amber 邮件列表 | [ambermd.org](https://ambermd.org) |
| PLUMED 论坛 | [plumed.org](https://plumed.org) |
| CCL (Computational Chemistry List) | [ccl.net](https://ccl.net) |
| Stack Exchange (Comp. Sci.) | [materials.stackexchange.com](https://materials.stackexchange.com) |
| BioStars | [biostars.org](https://www.biostars.org) |

---

## 参考文献

1. Abraham et al., *SoftwareX* 1-2: 19-25, 2015 — GROMACS
2. Case et al., *J. Comput. Chem.* 26: 1668-1688, 2005 — AMBER
3. Phillips et al., *J. Comput. Chem.* 26: 1781-1802, 2005 — NAMD
4. Brooks et al., *J. Comput. Chem.* 30: 1545-1614, 2009 — CHARMM
5. Eastman et al., *PLoS Comput. Biol.* 13: e1005659, 2017 — OpenMM
6. Thompson et al., *Comput. Phys. Commun.* 271: 108171, 2022 — LAMMPS
7. Jo et al., *J. Comput. Chem.* 29: 1859-1865, 2008 — CHARMM-GUI
8. Tribello et al., *Comput. Phys. Commun.* 185: 604-613, 2014 — PLUMED
9. Humphrey et al., *J. Mol. Graph.* 14: 33-38, 1996 — VMD
10. Michaud-Agrawal et al., *J. Comput. Chem.* 32: 2319, 2011 — MDAnalysis
11. McGibbon et al., *Biophys. J.* 109: 1528, 2015 — MDTraj
12. Wang et al., *J. Comput. Chem.* 25: 1157, 2004 — GAFF
13. Sousa da Silva et al., *BMC Res. Notes* 5: 367, 2012 — ACPYPE
14. Vanommeslaeghe et al., *J. Comput. Chem.* 31: 671, 2010 — CGenFF
15. Marrink et al., *J. Phys. Chem. B* 111: 7812, 2007 — Martini
16. Souza et al., *Nat. Methods* 18: 382, 2021 — Martini 3
17. Ponder et al., *J. Phys. Chem. B* 114: 2549, 2010 — AMOEBA
18. MacKerell et al., *Chem. Rev.* 116: 4983-5013, 2016 — Drude 力场
19. Smith et al., *Chem. Sci.* 8: 3192-3203, 2017 — ANI
20. Batzner et al., *Nat. Commun.* 13: 2453, 2022 — NequIP
21. Valdés-Tresanco et al., *J. Chem. Inf. Model.* 61: 4541, 2021 — gmx_MMPBSA
22. Salentin et al., *Nucleic Acids Res.* 43: W443, 2015 — PLIP
23. Doerr et al., *J. Chem. Theory Comput.* 12: 1845, 2016 — HTMD