# 药物研发流程：CADD vs AIDD 对应全景图

> 整理时间：2026-07-22
> 用途：Lesson 1 引言 — CADD/AIDD 中的 MD

---

## 一、药物研发总体流程（文献共识）

根据 **Pharmaceutics 2023** (Chang et al., DOI: 10.3390/pharmaceutics15010049) 和 **Annu Rev Pharmacol Toxicol 2024** (Hasselgren & Oprea, DOI: 10.1146/annurev-pharmtox-040323-040828)，标准流程为：

```
Target ID → Target Validation → Hit Discovery → Lead Optimization → Preclinical → Clinical Trials → Approval
```

## 二、核心对照表：CADD vs AIDD（分阶段、一一对应）

### Stage 1 — 靶点发现与结构获取 (Target ID & Structure Acquisition)

| 子任务 | CADD | AIDD |
|--------|------|------|
| 靶点结构获取 | X-ray / Cryo-EM / NMR 实验结构；无结构时用同源建模 (Modeller, SWISS-MODEL) | **AlphaFold2/3** (Jumper et al., Nature 2021)、**ESMFold** (Lin et al., Science 2023) 直接预测结构 |
| 靶点发现 | 序列比对、进化分析、文献挖掘 | **知识图谱+图神经网络** 挖掘新靶点 (Hasselgren & Oprea, 2024)；NLP挖掘文献中的靶点关系 |

> 文献支撑：npj Drug Discovery 2024 (DOI: 10.1038/s44386-024-00001-2) 指出 AlphaFold 使得 "access to many more high-resolution 3D structures of novel drug-receptor complexes"

### Stage 2 — 结合位点识别与可药性分析 (Binding Site & Druggability)

| 子任务 | CADD | AIDD |
|--------|------|------|
| 活性位点检测 | 基于几何 (FPocket, POCASA) 或能量扫描 | **P2Rank** (Radosavljevic et al., J Cheminform 2017)、**DeepSite** (Jiménez et al., Bioinformatics 2017) — 3D CNN 直接从结构预测 |
| 药效团模型 | 手工构建基于配体共同特征的药效团 | 自动药效团学习、**注意力机制**自动提取关键特征 (Wang et al., RSC Med Chem 2024) |

### Stage 3 — 虚拟筛选 / Hit 发现 (Virtual Screening / Hit Discovery)

| 子任务 | CADD | AIDD |
|--------|------|------|
| 基于结构的筛选 | 分子对接 (AutoDock Vina, Glide, GOLD) + 经典打分函数 | **深度学习打分函数** — GNINA, OnionNet, RTMScore；**DiffDock** (Corso et al., ICLR 2023) |
| 基于配体的筛选 | 2D 指纹相似性搜索、经典 QSAR、药效团搜索 | **图神经网络** (GNN) 分子表征 + 对比学习；**Transformer** 分子编码器 (如 MolFormer) |
| 分子生成 / De novo | —（需大量人力和经验） | **生成式 AI**: 强化学习分子生成 REINVENT (Olivecrona et al., J Cheminform 2017)、**Diffusion-based** 分子生成 |

> 文献支撑：RSC Med Chem 2024 (Wang et al., DOI: 10.1039/D4MD00522H) — "From CADD to AIDD" 详细论述 AI 在化学库筛选、连接子生成、de novo 分子生成三个层次上的演化

### Stage 4 — 候选评估 ← MD 核心位置

| 子任务 | CADD | AIDD (AI增强) |
|--------|------|--------------|
| 结合模式稳定性 | 经典 MD 模拟 + RMSD/聚类分析 | **ML增强采样** (OPES-ML) 加速构象采样；**ML力场** (ANI, MACE, NequIP) 提高精度 |
| 结合自由能计算 | MM/PBSA, MM/GBSA, 热力学积分 | **DeepBAR** (Ding et al., 2022)、**AIFE**、混合自由能方法 |
| 蛋白柔性纳入对接 | 柔性对接、ensemble docking | **MD + 对接** 迭代混合：MD 生成构象集合 → AI打分 → 选择最优 |
| 隐式结合位点发现 | 长时间 MD 扫描 | AI 识别 "cryptic pockets" — 从 MD 轨迹中自动检测瞬时可药化口袋 |

> 文献支撑：
> - BMC Biology 2023 (Ahmed et al., DOI: 10.1186/s12915-023-01791-z) — "MD simulations have emerged as valuable tools for investigating the conformational diversity of ligand binding pockets"
> - Phys Chem Chem Phys 2025 (Yan et al., DOI: 10.1039/D5CP00380F) — MD 在靶点建模、结合pose预测、虚拟筛选、先导优化四大方面的作用
> - Processes 2021 (Salo-Ahen et al., DOI: 10.3390/pr9010071) — 详细综述 MD 在药物发现和制药开发中的应用

### Stage 5 — ADMET 预测 (Preclinical Safety)

| 子任务 | CADD | AIDD |
|--------|------|------|
| 吸收/分布/代谢/排泄/毒性 | 经典 QSAR、规则过滤 (Lipinski, Veber)、SwissADME、pkCSM | **图神经网络 ADMET** — ADMET-AI、DeepADMET (Shen et al., 2024)；**多任务学习** 同时预测多个ADMET性质 |

> 文献支撑：ACS Omega 2025 (Ferreira & Carneiro, DOI: 10.1021/acsomega.5c00549)

### Stage 6 — 先导化合物优化 (Lead Optimization Cycle)

| 子任务 | CADD | AIDD |
|--------|------|------|
| 设计-合成-测试循环 | 对接指导合成 + 药化专家经验 | **强化学习分子优化** — REINVENT, MolDQN；**主动学习** 迭代指导实验筛选 |
| 多参数优化 | 单次只优化一个性质 | **多目标优化** — 同时优化活性+选择性+ADMET |
| 合成路线预测 | 依赖专家经验 | **AI逆合成分析** — Molecular Transformer, Chemformer |

> 文献支撑：Ann Rev Pharm Tox 2024 (Hasselgren & Oprea) — "AI technologies... have enabled several compounds to enter clinical trials"

## 三、MD 在 CADD/AIDD 中的定位总结

| 维度 | 传统 MD | AI 增强 MD |
|------|---------|-----------|
| 时间尺度 | ~μs 级别（全原子） | ~ms 级别（结合增强采样） |
| 力场精度 | 经典力场 (AMBER, CHARMM, OPLS) | ML力场 — 精度逼近 QM（NequIP, MACE, ANI） |
| 自由能计算 | MM/PBSA (~h) | DeepBAR/AIFE (更快且精度相当或更好) |
| 筛选通量 | 只能处理几个分子 | AI 预筛选 → MD 验证 → AI 再训练的闭环 |

## 四、文献清单

| # | 文献 | 来源 |
|---|------|------|
| 1 | Wang et al., "Recent advances from CADD to AIDD", *RSC Med Chem*, 2024 | DOI: 10.1039/D4MD00522H |
| 2 | Hasselgren & Oprea, "AI for Drug Discovery: Are We There Yet?", *Annu Rev Pharmacol Toxicol*, 2024 | DOI: 10.1146/annurev-pharmtox-040323-040828 |
| 3 | Chang et al., "A Guide to In Silico Drug Design", *Pharmaceutics*, 2023 | DOI: 10.3390/pharmaceutics15010049 |
| 4 | Ahmed et al., "From byte to bench to bedside: MD simulations and drug discovery", *BMC Biology*, 2023 | DOI: 10.1186/s12915-023-01791-z |
| 5 | Yan et al., "Molecular dynamics-driven drug discovery", *Phys Chem Chem Phys*, 2025 | DOI: 10.1039/D5CP00380F |
| 6 | Yu et al., "Computer-Aided Drug Design Methods – An update", *Methods Mol Biol*, 2023 | PMC9838881 |
| 7 | "Structure and dynamics in drug discovery", *npj Drug Discovery*, 2024 | DOI: 10.1038/s44386-024-00001-2 |
| 8 | Ferreira & Carneiro, "AI-Driven Drug Discovery: A Comprehensive Review", *ACS Omega*, 2025 | DOI: 10.1021/acsomega.5c00549 |
| 9 | Salo-Ahen et al., "MD Simulations in Drug Discovery", *Processes*, 2021 | DOI: 10.3390/pr9010071 |
| 10 | Rossetti & Mandelli, "How exascale computing can shape drug design", *Curr Opin Struct Biol*, 2024 | DOI: 10.1016/j.sbi.2024.102814 |
| 11 | "Computer-aided drug discovery: From traditional simulation methods to language models and quantum computing", *Cell Rep Phys Sci*, 2024 | DOI: 10.1016/j.xcrp.2024.102334 |
