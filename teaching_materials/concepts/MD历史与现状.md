# 从仿真到 MD：分子动力学模拟的历史与现状

> 整理时间：2026-07-22
> 用途：Lesson 1 C1 — MD 的历史和现状
>
> **说明**：本文档按时间线梳理 MD 发展中的关键转折点，每个转折点都有对应的原始文献或综述支撑。时间线的划分是为了便于讲授，并非来自某篇特定文献的分类框架。

---

## 一、什么是 MD？—— 一句话定义

**分子动力学模拟（Molecular Dynamics, MD）** 是一种通过数值求解牛顿运动方程，在原子尺度上追踪体系随时间演化的计算机模拟方法。它相当于为分子世界拍摄一部"原子级别的电影"——不仅告诉你分子长什么样，更告诉你它**怎么动**。

---

## 二、MD 发展时间线：关键转折点

### 1957 — 首次 MD 模拟：硬球流体的固-液转变

**Berni Alder 和 Thomas Wainwright** 在 J. Chem. Phys. 上发表论文，首次使用"分子动力学方法"模拟了 32~96 个硬球粒子的固-液转变。在 IBM 704 计算机上，每秒只能处理约 500 次碰撞。

> 原文：Alder & Wainwright, *J. Chem. Phys.* 27: 1208-1209, 1957
>
> Wikipedia MD 词条以 1957 年作为 MD 方法的起源。
>
> 同年，Wood & Parker 用 Monte Carlo 方法研究了同一体系，两种方法的结果差异正是推动 MD 发展的动力之一。

### 1964 — 首次使用真实势能：Rahman 的液态氩模拟

**Anesur Rahman** 在 Phys. Rev. 上发表了对液态氩的 MD 模拟，首次使用合理的 **Lennard-Jones 势能函数**，而非硬球碰撞模型。这标志着 MD 从"玩具模型"迈向真实物理体系。

> 原文：Rahman, *Phys. Rev.* 136: A405-A411, 1964
>
> 几乎所有 MD 综述都将这一工作列为关键转折点。Rahman 因此被称为"分子动力学之父"之一。

### 1977 — 首次蛋白质 MD 模拟：BPTI

**J. Andrew McCammon、Bruce Gelin 和 Martin Karplus** 在 Nature 上发表了牛胰蛋白酶抑制剂（BPTI）的首次 MD 模拟。模拟在真空条件下进行，时长仅 8.8 ps，但揭示了蛋白质内部的原子运动，彻底改变了人们对蛋白质"静态结构"的认知。

> 原文：McCammon, Gelin & Karplus, *Nature* 267: 585-590, 1977
>
> 历史回顾：*Eur. Phys. J. H* 47: 13, 2022 (DOI: 10.1140/epjh/s13129-022-00043-y) 详细追溯了 Karplus 从 1969 年涉足生物学到 1977 年里程碑的工作历程。
>
> 综述定位：Hollingsworth & Dror, *Neuron* 99: 1129-1143, 2018 — 将 BPTI 模拟列为"生物 MD 的起点"。

### 1981~2009 — 软件生态的成熟

从学术代码逐步发展为工业级工具：

| 软件 | 首发年份 | 创始团队 | 核心特点 |
|------|---------|---------|---------|
| **AMBER** | 1981 | Kollman 组 (UCSF) | 生物分子力场标准 |
| **CHARMM** | 1983 | Karplus 组 (Harvard) | 全面的生物分子模拟平台 |
| **GROMOS** | 1980s | van Gunsteren (ETH/Groningen) | 紧凑高效 |
| **GROMACS** | 1995 | Berendsen 组 (Groningen) | 开源、极高性能、GPU 加速 |
| **NAMD** | 1990s | Schulten 组 (UIUC) | 大规模并行 |
| **LAMMPS** | 1995 | Plimpton (Sandia) | 材料科学，高度可扩展 |
| **Desmond** | 2006 | D. E. Shaw Research | 专用硬件加速 |
| **OpenMM** | 2009 | Pande 组 (Stanford) | GPU 原生，可编程性强 |

> 综述：Abraham et al., *SoftwareX* 1-2: 19-25, 2015（GROMACS 架构）；Eastman et al., *PLoS Comput. Biol.* 13: e1005659, 2017（OpenMM）

### 1998 — 首次 μs 级模拟：蛋白质折叠

**Duan & Kollman** 在 Science 上发表了首次达到微秒（μs）级别的蛋白质折叠模拟，标志着 MD 时间尺度从皮秒级跨越到纳秒-微秒级。

> 原文：Duan & Kollman, *Science* 282: 740-744, 1998
>
> 这一工作被广泛引用为 MD 时间尺度突破的标志性事件。

### 2008~2010s — 性能飞跃：GPU 加速与专用机

两个平行的技术路线推动了 MD 性能的指数级增长：

- **GPU 加速**（2008 年起）：GROMACS、AMBER、NAMD、OpenMM 相继支持 GPU，模拟速度提升 10~100 倍，使 MD 从超算中心走向普通实验室
- **Anton 专用机**（D. E. Shaw Research）：定制 ASIC 芯片，实现毫秒级模拟，在小蛋白体系中达到前所未有的时间尺度

> 综述：Hollingsworth & Dror, *Neuron* 2018 — 对 GPU 加速和 Anton 的历史作用有详细综述

### 2013 — 诺贝尔化学奖

**Martin Karplus、Michael Levitt 和 Arieh Warshel** 因"为复杂化学体系开发多尺度模型"共同获得诺贝尔化学奖。他们的工作建立了从量子力学到经典力学的跨尺度计算框架。

> 诺奖官方：Karplus, Nobel Lecture, 2013 — "Development of Multiscale Models for Complex Chemical Systems"
>
> 学术传承：三人均与 **Shneior Lifson**（魏茨曼科学研究所）有关联，Lifson 的"一致力场"（CFF）概念为后世力场奠定了理论基础（Levy & Skolnick, *Isr. J. Chem.* 2014）

### 2020~2024 — 机器学习力场（MLFF）时代

经典力场（AMBER, CHARMM, OPLS）的精度受限于经验势能函数形式。ML 力场从根本上改变了这一格局：

| 方法 | 年份 | 特点 | 文献 |
|------|------|------|------|
| **ANI** | 2017 | 神经网络，覆盖小分子有机化学空间 | Smith et al., *Chem. Sci.* 2017 |
| **NequIP** | 2022 | 等变神经网络，高精度 | Batzner et al., *Nat. Commun.* 2022 |
| **MACE** | 2022 | 多体消息传递，效率与精度兼优 | Batatia et al., 2022 |
| **AI2BMD** | 2024 | 蛋白质专用，ab initio 精度 | *Nature* 2024 (DOI: 10.1038/s41586-024-08127-z) |

> **关于 AI2BMD**：2024 年 Nature 论文的亮点——首次实现用 ML 力场对全原子蛋白质进行 ab initio 精度的 MD 模拟，在 10,000+ 原子体系上将计算时间比 DFT 降低数个数量级，成功模拟了蛋白质折叠/去折叠过程，并准确预测了 3J 耦合常数（与 NMR 实验一致）。
>
> 综述：Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — 将 ML 力场列为当前 biomolecular simulation 的三大趋势之一。

### 2023~2026 — 全细胞模拟与 Exascale 时代

**全细胞模拟：从蓝图到工具**

2023 年，Marrink 组（Groningen）与 Luthey-Schulten 组（UIUC）合作，提出了用粗粒化 MD 模拟整个 **JCVI-syn3A 最小细胞**（一种人工合成的支原体，基因组仅 473 个基因）的蓝图。2026 年，Bentopy 工具实现了从 Cryo-ET 数据到仿真模型的自动化构建。

| 工作 | 年份 | 来源 | 贡献 |
|------|------|------|------|
| 全细胞 MD 蓝图 | 2023 | Stevens et al., *Front. Chem.* 11: 1106495 | 提出 JCVI-syn3A 全细胞模拟框架 |
| 染色体动力学 | 2023 | Stone et al., *Front. Cell Dev. Biol.* 11: 1214962 | 10 bp 分辨率染色体复制 + 粗粒化全细胞 |
| 核质体建模 | 2024 | Goodsell et al., *Curr. Res. Struct. Biol.* 7: 100121 | 整合 Cryo-ET 数据构建全细胞原子模型 |
| Bentopy 工具 | 2026 | Westendorp et al., *Protein Sci.* (DOI: 10.1002/pro.70480) | 自动化全细胞建模工作流 |

> 展望：Stevens et al. 原文："The ultimate microscope, directed at a cell, would reveal the dynamics of all the cell's components with atomic resolution. Computational microscopes are currently on the brink of meeting this challenge."

**Exascale 超算时代**

2025-2026 年，三台美国 E 级超算（Frontier、Aurora、El Capitan）均已上线：

- **LAMMPS-KOKKOS**：在三大 E 级超算上展示 ML 力场的性能可移植性（Johansson et al., arXiv 2025）
- **GROMACS 2024**：在 65,536 CPU 核上实现近完美强扩展，2 亿原子体系达 35 ns/天（Kutzner et al., *J. Comput. Chem.* 2025）
- **NNMD 长程静电优化**：在 Fugaku 超算上实现 51 ns/天（Li et al., arXiv 2025）

---

## 三、MD 的现状：2025-2026 年的前沿

### 3.1 时间尺度和体系规模的现状

根据 Gapsys, Kopec & de Groot 在 *Curr. Opin. Struct. Biol.* (2024) 的综述：

> "经典全原子 MD 模拟的现状是：**一端可达毫秒级（小蛋白），另一端可达数亿原子的纳秒级模拟**（病毒、细胞器）。"

代表性案例：
- **小蛋白毫秒级模拟**：D. E. Shaw Research 的 Anton 系列专用机
- **2 亿原子体系**：GROMACS 2024 在 MPI 并行下的 benchmark
- **全病毒模拟**：SARS-CoV-2 病毒粒子、HIV-1 包膜蛋白、登革热病毒样颗粒
- **全细胞粗粒化模拟**：JCVI-syn3A 最小细胞模型

### 3.2 AI 与 MD 的深度融合

**（1）机器学习力场** — 已进入实用阶段，速度逼近经典力场，精度逼近 QM

**（2）MD 与 AlphaFold 的融合**
- AlphaFold 提供高质量结构起点 → MD 松弛局部张力、探索构象空间
- 形成"AI 预测结构 → MD 验证动态稳定性"的闭环

**（3）AI 增强采样**
- **OPES-ML**：基于在线学习势能的增强采样
- **DeepBAR / AIFE**：深度学习自由能计算方法
- **Diffusion-based 分子生成 + MD 验证**：AI 提出候选分子，MD 验证结合稳定性

### 3.3 从学术研究到工业标准

Hollingsworth & Dror 在 *Neuron* (2018) 的综述中指出：

> MD 如今是制药、化学、石油、航空航天、电子、塑料等行业的**标准工具**，类似于 1990 年代 CFD（计算流体动力学）走向成熟的过程。

**Scopus 数据**：标题/摘要/关键词中包含 "molecular dynamics" 的论文年发表量已从 1980 年不足 100 篇增长到**超过 15,000 篇/年**。

---

## 四、关键时间线总览

```
1957  ── Alder & Wainwright: 首次 MD 模拟（硬球流体，32 粒子，IBM 704）
1964  ── Rahman: 首次使用真实势能（液态 Ar，LJ 势能）
1977  ── McCammon, Gelin & Karplus: 首次蛋白质 MD（BPTI，8.8 ps）★
1981  ── AMBER 软件发布
1995  ── GROMACS、LAMMPS 发布
1998  ── Duan & Kollman: 首次 μs 级蛋白质折叠模拟
2008  ── GPU 加速 MD 开始普及
2010s ── Anton 专用机（毫秒级）/ 增强采样 / MSM 兴起
2013  ── 诺贝尔化学奖（Karplus, Levitt, Warshel）★
2017  ── ANI 神经网络力场
2022  ── NequIP / MACE 等变 ML 力场
2023  ── JCVI-syn3A 全细胞 MD 模拟蓝图 ★
2024  ── AI2BMD (Nature) / Exascale 超算上线 ★
2025  ── GROMACS 2 亿原子 / LAMMPS 三大 E 级超算
2026  ── Bentopy 全细胞建模 / Cryo-EM+MD 整合
```

注：★ 标记为讲授时可重点展开的转折点

---

## 五、参考文献清单

| # | 文献 | 来源 | 类型 |
|---|------|------|------|
| 1 | Alder & Wainwright, "Phase Transition for a Hard Sphere System", 1957 | *J. Chem. Phys.* 27: 1208 | 原始文献 |
| 2 | Rahman, "Correlations in the Motion of Atoms in Liquid Argon", 1964 | *Phys. Rev.* 136: A405 | 原始文献 |
| 3 | McCammon, Gelin & Karplus, "Dynamics of folded proteins", 1977 | *Nature* 267: 585-590 | 原始文献 |
| 4 | Duan & Kollman, "Pathways to a Protein Folding Intermediate Observed in a 1-Microsecond Simulation", 1998 | *Science* 282: 740-744 | 原始文献 |
| 5 | Karplus, "Molecular dynamics of biological macromolecules: A brief history and perspective", 2003 | *Biopolymers* 68: 350-358 | 综述/历史 |
| 6 | Kapral & Ciccotti, "Molecular dynamics: An account of its evolution", 2005 | *Theory and Applications of Computational Chemistry* (Elsevier) | 综述/历史 |
| 7 | Karplus, Nobel Lecture, 2013 | Nobelprize.org | 原始文献 |
| 8 | Levy & Skolnick, "Computational Molecular Biophysics: 40 Years of Achievements", 2014 | *Isr. J. Chem.* (DOI: 10.1002/ijch.201410011) | 综述/历史 |
| 9 | Abraham et al., "GROMACS: High performance molecular simulations", 2015 | *SoftwareX* 1-2: 19-25 | 综述 |
| 10 | Hollingsworth & Dror, "Molecular Dynamics Simulation for All", 2018 | *Neuron* 99: 1129-1143 | 综述 |
| 11 | 历史专题: "The emergence of protein dynamics simulations", 2022 | *Eur. Phys. J. H* 47: 13 | 综述/历史 |
| 12 | Smith et al., "ANI-1: an extensible neural network potential", 2017 | *Chem. Sci.* 8: 3192-3203 | 原始文献 |
| 13 | Batzner et al., "NequIP: E(3)-equivariant neural network interatomic potentials", 2022 | *Nat. Commun.* 13: 2453 | 原始文献 |
| 14 | AI2BMD: "Ab initio characterization of protein molecular dynamics", 2024 | *Nature* (DOI: 10.1038/s41586-024-08127-z) | 原始文献 |
| 15 | Gapsys, Kopec & de Groot, "Biomolecular simulations at the exascale", 2024 | *Curr. Opin. Struct. Biol.* 88: 102887 | 综述 |
| 16 | Stevens et al., "Molecular dynamics simulation of an entire cell", 2023 | *Front. Chem.* 11: 1106495 | 展望 |
| 17 | Stone et al., "Dynamics of chromosome organization in a minimal bacterial cell", 2023 | *Front. Cell Dev. Biol.* 11: 1214962 | 原始文献 |
| 18 | Goodsell et al., "Integrative modeling of JCVI-Syn3A nucleoids", 2024 | *Curr. Res. Struct. Biol.* 7: 100121 | 原始文献 |
| 19 | Westendorp et al., "Compartment-guided assembly of large-scale molecular models with Bentopy", 2026 | *Protein Sci.* (DOI: 10.1002/pro.70480) | 原始文献 |
| 20 | Kutzner et al., "Scaling of GROMACS to 65k CPU cores", 2025 | *J. Comput. Chem.* 46: e70059 | 原始文献 |
| 21 | Johansson et al., "LAMMPS-KOKKOS: Performance Portable MD Across Exascale Architectures", 2025 | arXiv: 2508.13523 | 原始文献 |
| 22 | Eastman et al., "OpenMM 7: Rapid Development of High Performance Algorithms for MD", 2017 | *PLoS Comput. Biol.* 13: e1005659 | 原始文献 |
| 23 | Wikipedia: Molecular Dynamics (历史部分) | wikipedia.org | 参考 |
| 24 | Schneider et al., "Introduction to Molecular Dynamics", 2008 | *Lect. Notes Phys.* 739: 3-40 | 教材 |