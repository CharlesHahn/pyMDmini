# MD 的用途与常见生物学模拟体系

> 整理时间：2026-07-23
> 用途：Lesson 1 C1 — MD 的用途、体系（案例）
>
> **说明**：本文档按 MD 的主要应用方向整理，每个方向配有代表性案例和文献来源。内容来源于 2023-2026 年最新综述和原始文献，旨在为授课提供案例素材。

---

## 一、MD 在生物学中的总体定位

分子动力学模拟（MD）已成为生物分子研究中的核心工具。根据 Gapsys, Kopec & de Groot 在 *Current Opinion in Structural Biology* (2024) 的综述：

> **"经典全原子 MD 模拟的现状是：一端可达毫秒级（小蛋白），另一端可达数亿原子的纳秒级模拟（病毒、细胞器）。"**

从应用广度来看，MD 覆盖了从**单个蛋白质**到**完整细胞**的多尺度体系：

```
原子/分子尺度 ──→ 亚细胞尺度 ──→ 细胞尺度
    ↓                    ↓               ↓
  酶催化              病毒衣壳         全细胞模拟
  蛋白质折叠          核糖体           最小支原体细胞
  配体结合            膜蛋白复合物
```

> **关键综述**：
> - Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — [DOI: 10.1016/j.sbi.2024.102887](https://doi.org/10.1016/j.sbi.2024.102887) — 生物分子模拟在 Exascale 时代的现状
> - Hollingsworth & Dror, *Neuron* 99: 1129-1143, 2018 — [DOI: 10.1016/j.neuron.2018.08.011](https://doi.org/10.1016/j.neuron.2018.08.011) — "MD 如今是制药、化学等行业的**标准工具**"
> - Dror et al., *Annu. Rev. Biophys.* 41: 429-452, 2012 — [DOI: 10.1146/annurev-biophys-042910-155245](https://doi.org/10.1146/annurev-biophys-042910-155245) — "计算显微镜"概念
> - Bonollo et al., *J. Phys. Chem. Lett.* 16: 3606-3615, 2025 — [DOI: 10.1021/acs.jpclett.5c00538](https://doi.org/10.1021/acs.jpclett.5c00538) — MD+AI 多尺度方法综述

---

## 二、蛋白质折叠

### 2.1 经典折叠问题

蛋白质如何从一条无序的多肽链折叠成特定的三维结构，是分子生物学最大的挑战之一。MD 模拟为回答这一问题提供了原子级别的视角。

### 2.2 D. E. Shaw 团队：12 种快折叠蛋白的系统性研究 (2011)

**里程碑工作**：Lindorff-Larsen, Piana, Dror & Shaw 在 *Science* 上报道了 12 种结构多样蛋白质的折叠模拟，使用 Anton 专用机，总模拟时间约 8 ms。

**关键发现**：
- 所有 12 种蛋白均自发反复折叠至实验确定的天然结构
- 折叠过程中，蛋白质主链**早期即形成近天然拓扑结构**，然后二级结构元素和少量非局部接触形成
- 大多数蛋白遵循**单一主导折叠路径**，天然结构元素出现的顺序与它们在未折叠状态中形成的倾向高度相关
- 蛋白大小范围：10~80 个残基，涵盖所有三种主要结构类（α-螺旋、β-折叠、α/β 混合）

> 原文：Lindorff-Larsen et al., *Science* 334: 517-520, 2011 — [DOI: 10.1126/science.1208351](https://doi.org/10.1126/science.1208351)

### 2.3 Villin 头片（HP-35）—— 最快的折叠蛋白

Villin 头片（35 个残基）是自然界中最快的折叠蛋白之一，被视为 MD 折叠模拟的"标准基准"。

**代表性工作**：
- **Folding@home 分布式计算**：Ensign et al. 使用数百条显式溶剂 MD 轨迹研究了 HP-35 NleNle 突变体（折叠时间 < 1 μs），揭示了折叠动力学中实验无法分辨的复杂性
  - Ensign et al., *J. Mol. Biol.* 374: 806-816, 2007 — [PMID: 17950314](https://pubmed.ncbi.nlm.nih.gov/17950314/)
- **Anton 专用机**：Freddolino & Schulten 对野生型 villin 头片进行了 >50 μs 的显式溶剂 MD 模拟，折叠时间与实验一致
  - Freddolino & Schulten, *Biophys. J.* 97: 2338-2347, 2009 — [DOI: 10.1016/j.bpj.2009.08.007](https://doi.org/10.1016/j.bpj.2009.08.007)

### 2.4 WW 结构域

**10 μs MD 模拟**：Freddolino et al. 对快折叠 WW 结构域进行了 10 μs 的模拟，揭示了 β-折叠结构的折叠路径
  - Freddolino et al., *Biophys. J.* 94: L75-L77, 2008 — [DOI: 10.1529/biophysj.108.131565](https://doi.org/10.1529/biophysj.108.131565)

### 2.5 加速 MD 方法

传统 MD 难以在常规计算资源上模拟蛋白质折叠全过程。**加速 MD (aMD)** 和 **REMD** 等方法通过提升势能谷底的能量来加速构象采样：
  - Miao et al., *J. Comput. Chem.* 36: 1536-1549, 2015 — [DOI: 10.1002/jcc.23964](https://doi.org/10.1002/jcc.23964)

---

## 三、药物设计与配体结合

### 3.1 MD 在药物发现中的四大作用

Yan et al. 在 *Phys. Chem. Chem. Phys.* (2025) 的综述中系统总结了 MD 在药物发现中的四个关键应用：

| 应用方向 | 内容 | 典型方法 |
|---------|------|---------|
| **靶点建模** | 补充/优化实验结构，处理柔性区域 | 同源建模 + MD 松弛 |
| **结合姿势预测** | 预测小分子-蛋白结合构象 | 对接 + MD 验证 |
| **虚拟筛选** | 富集活性化合物 | MD 轨迹 -> 对接构象集合 |
| **先导优化** | 结合自由能计算 | MM/PBSA, TI, FEP |

> Yan et al., *Phys. Chem. Chem. Phys.* 27: 12633-12651, 2025 — [DOI: 10.1039/D5CP00380F](https://doi.org/10.1039/D5CP00380F)

### 3.2 经典案例：药物结合过程的原子级观察

#### 达沙替尼结合 Src 激酶 (2011)

D. E. Shaw Research 在 Anton 机上进行了**无偏MD模拟**，将药物达沙替尼（dasatinib）初始随机放置在包含 Src 激酶的模拟盒子中，药物**自发地**找到了其靶标结合位点。

> 原文：Shan et al., *J. Am. Chem. Soc.* 133: 9181-9183, 2011 — [DOI: 10.1021/ja202726y](https://doi.org/10.1021/ja202726y)

#### 伊马替尼结合 Abl 激酶 (2023)

更复杂的案例：伊马替尼（imatinib，格列卫）结合 Abl 激酶时涉及**蛋白质的大规模构象变化**（20 个残基位移 >15 Å）。无偏 MD 模拟首次揭示了结合全过程，并发现了一个意料之外的 C 端叶结构不稳定性区域，解释了某些耐药突变的作用机制。

> 原文：Ayaz et al., *Nat. Commun.* 14: 1710, 2023 — [DOI: 10.1038/s41467-023-36956-5](https://doi.org/10.1038/s41467-023-36956-5)

### 3.3 MD 在药物发现中的全面综述

Ahmed, Maldonado & Durrant 在 *BMC Biology* (2023) 的综述中系统介绍了 MD 在药物发现中的应用，涵盖：
- 增强采样技术（metadynamics, REMD, SWISH）
- 机器学习力场（ANI, MACE）
- 炼金术自由能方法（FEP+, TI）

> Ahmed et al., *BMC Biol.* 21: 274, 2023 — [DOI: 10.1186/s12915-023-01791-z](https://doi.org/10.1186/s12915-023-01791-z)

---

## 四、膜蛋白与 GPCR

### 4.1 GPCR：最重要的药物靶标家族

G 蛋白偶联受体（GPCR）是最大的人类膜蛋白家族，约 **34% FDA 批准的药物以 GPCR 为靶标**。GPCR 的功能高度依赖于其构象动态，而 MD 是研究 GPCR 动态的最有力工具。

### 4.2 GPCRmd 大规模 MD 数据集

**2025 年里程碑**：Conflitti et al. 在 *Nature Reviews Drug Discovery* 发表综述，报道了对 190 个 GPCR 结构的 MD 模拟大规模数据集，覆盖了当时 GPCR 结构的 60%。

**关键发现**：
- 受体在纳秒到微秒时间尺度上表现出广泛的局部"呼吸"运动
- 变构药物结合位点频繁呈现**部分或完全关闭**状态，在无调制器时不可见
- 膜脂质与 GPCR 的相互作用是揭示隐藏变构位点和侧向配体入口的有效途径

> Conflitti et al., *Nat. Rev. Drug Discov.* 24: 251-275, 2025 — [DOI: 10.1038/s41573-024-01083-3](https://doi.org/10.1038/s41573-024-01083-3)
> 
> 数据平台：GPCRmd — [https://www.gpcrmd.org/](https://www.gpcrmd.org/)

### 4.3 GPCR 动态与药物发现

**GPCR 信号传导的分子机制**：
- MD 模拟揭示了 GPCR 激活、偏向性信号传导和变构调控的构象基础
- 时间分辨 X 射线晶体学和 cryo-EM 与 MD 的结合正在提升对 GPCR 动态的理解

> Lopez-Balastegui et al., *Br. J. Pharmacol.* 181: 4290-4311, 2024 — [DOI: 10.1111/bph.16495](https://doi.org/10.1111/bph.16495)

**GPCR 结构与药物发现全面综述**：
> Zhang et al., *Signal Transduct. Target. Ther.* 9: 88, 2024 — [DOI: 10.1038/s41392-024-01803-6](https://doi.org/10.1038/s41392-024-01803-6)

### 4.4 膜蛋白折叠

膜蛋白折叠研究已从细菌视紫红质等简单系统发展到 ABC 转运蛋白和电压门控离子通道等复杂结构。单分子力谱和 MD 结合可达到氨基酸分辨率。

> Kim et al., *Annu. Rev. Biophys.* 54: 141-162, 2025 — [DOI: 10.1146/annurev-biophys-070524-100658](https://doi.org/10.1146/annurev-biophys-070524-100658)

### 4.5 膜 MD 的行业趋势

Watkins 在 *Membranes* (2023) 的综述指出：膜 MD 模拟的发表量呈**指数级增长**，其中神经科学相关膜系统是研究热点，应用从基础研究扩展到制药行业。

> Watkins, *Membranes* 13: 148, 2023 — [DOI: 10.3390/membranes13020148](https://doi.org/10.3390/membranes13020148)

---

## 五、酶催化与酶工程

### 5.1 MD 在酶学研究中的角色

MD 模拟已成为理解酶催化机制的不可或缺的工具，从反应路径表征到过渡态结构分析，再到底物选择性和产物分布预测。

**综述定位**：
> Nam et al., *ACS Omega* 9: 7393-7412, 2024 — [DOI: 10.1021/acsomega.3c09084](https://doi.org/10.1021/acsomega.3c09084)
> — "计算机模拟已成为酶机制研究中不可或缺的工具，实验与计算探索的整合已成为获得深入洞察的常规方法"

### 5.2 从分子模拟到机器学习

**2024 年里程碑综述**：Zhou & Huang 在 *Chemical Society Reviews* 上系统综述了从传统分子模拟到机器学习的酶设计方法学：

> Zhou & Huang, *Chem. Soc. Rev.* 53: 8202-8239, 2024 — [DOI: 10.1039/D4CS00196F](https://doi.org/10.1039/D4CS00196F)

**核心观点**：
- AlphaFold2 等深度学习方法极大地扩展了结构数据库
- 基于结构的方法适用于位点特异性酶工程，但不适合大规模筛选
- ML 方法的有效利用开创了加速预测的新时代
- 整合传统分子模拟和 ML 是实现酶设计的关键路径

### 5.3 理性酶工程的计算工具

Vega et al. 在 *Int. J. Mol. Sci.* (2025) 提供了计算酶工程工具的实用指南，按目标性质分类：

| 目标性质 | 计算工具与方法 |
|---------|--------------|
| 蛋白-配体亲和力/选择性 | 对接、MD、MM/PBSA |
| 催化效率 | QM/MM、MD+过渡态分析 |
| 热稳定性 | MD 折叠自由能、Rosetta |
| 可溶性 | 聚集倾向预测、MD 聚集模拟 |

> Vega et al., *Int. J. Mol. Sci.* 26: 980, 2025 — [DOI: 10.3390/ijms26030980](https://doi.org/10.3390/ijms26030980)

### 5.4 AI 时代的酶反应模拟

Świderek et al. 在 *WIREs Comput. Mol. Sci.* (2025) 的综述指出：AI 方法正在从三个层面改变酶模拟：
1. 加速 QM/MM 计算
2. 改进力场精度
3. 自动识别反应路径

> Świderek et al., *WIREs Comput. Mol. Sci.* 15: e70003, 2025 — [DOI: 10.1002/wcms.70003](https://doi.org/10.1002/wcms.70003)

### 5.5 MD 指导的蛋白质设计

Childers & Daggett 在 *Mol. Syst. Des. Eng.* (2017) 综述中总结了 MD 在蛋白质设计中的应用：
- 提供超越静态 PDB 结构的信息
- 作为虚拟筛选工具评估设计
- 蛋白质折叠/去折叠模拟中的构象可被利用于设计

> Childers & Daggett, *Mol. Syst. Des. Eng.* 2: 9-33, 2017 — [DOI: 10.1039/C6ME00083E](https://doi.org/10.1039/C6ME00083E)

---

## 六、病毒与衣壳模拟

### 6.1 病毒 MD 模拟的独特性

病毒是 MD 模拟的理想对象，因为它们是**自包含的生物单元**，仅与溶液相互作用，无需复杂的细胞环境建模。

**综述定位**：
- Tarasova & Nerukh, *J. Phys. Chem. Lett.* 2018 — 全面综述了全原子病毒 MD 模拟的现状
- Perilla et al., *Curr. Opin. Struct. Biol.* 93: 103082, 2025 — [DOI: 10.1016/j.sbi.2025.103082](https://doi.org/10.1016/j.sbi.2025.103082) — 全原子病毒衣壳模拟的最新进展

### 6.2 代表性病毒 MD 模拟案例

| 病毒 | 体系规模 | 模拟时间 | 关键发现 | 文献 |
|------|---------|---------|---------|------|
| **HIV-1 衣壳** | ~6400 万原子 | 多 μs | 揭示衣壳结构与药物结合机制 | Zhao et al., *Nature* 497: 643-646, 2013 — [DOI: 10.1038/nature12162](https://doi.org/10.1038/nature12162) |
| **HBV 衣壳** | ~600 万原子 | 1 μs | 全原子模拟揭示衣壳动力学和 cryo-EM 分辨率极限 | Hadden et al., *eLife* 7: e32478, 2018 — [DOI: 10.7554/eLife.32478](https://doi.org/10.7554/eLife.32478) |
| **MS2 噬菌体** | 完整病毒粒子 | 0.25 μs | 首个包含天然基因组的全原子病毒模型 | Farafonov et al. 2023 — 见下文 |
| **HK97 噬菌体** | 2600 万原子 | 多 μs | 完整基因组包装，环挤出机制 | 见下文 |
| **PCV2** | ~2000 万原子 | 10 ns | 空衣壳稳定性与离子分布 | Tarasova et al., *PCCP* 2021 |

### 6.3 MS2 噬菌体：全原子病毒模型的典范

**MS2 噬菌体** 是一种感染大肠杆菌的 (+)ssRNA 病毒，衣壳直径约 23-28 nm，由 178 个衣壳蛋白和 1 个成熟蛋白组成。

**关键工作**：
1. **完整病毒粒子模型**（含天然基因组 RNA）：首次构建了完整 MS2 噬菌体的全原子模型，包括蛋白质外壳、天然基因组 RNA、二价离子和周围溶液
   - Farafonov, Stich & Nerukh, 2023 — 发表于 *Interface Focus* 系列
   
2. **成熟蛋白动力学**（2025）：0.5 μs 全原子 MD 模拟揭示了 MS2 成熟蛋白的柔性及其在宿主受体结合中的作用
   - Marzinek et al., *Sci. Rep.* 15: 35133, 2025 — [DOI: 10.1038/s41598-025-19036-0](https://doi.org/10.1038/s41598-025-19036-0)

### 6.4 HK97 噬菌体：26M 原子完整病毒粒子（2024）

**里程碑工作**：Aksimentiev 团队在 *Nature* 上报道了完整 HK97 病毒粒子的全原子结构模型，包含全部 39,732 bp 基因组，通过多分辨率模拟构建。

**关键发现**：
- DNA 包装通过**环挤出机制**发生，产生全球不同的基因组构型——每个病毒粒子具有"个体特征"
- 多微秒全原子模拟表征了基因组对衣壳结构、内部压力、静电学和水/离子扩散的影响
- 基因组在衣壳内留下了"结构印记"

> Curry et al., *Nature* 627: 905-914, 2024 — [DOI: 10.1038/s41586-024-07150-4](https://doi.org/10.1038/s41586-024-07150-4)

### 6.5 计算病毒学综述

**"从内到外的计算病毒学"**：Perilla et al. 综述了 MD 在病毒研究中的应用，从衣壳结构稳定性到包膜病毒（HIV-1、流感、登革热）的模拟。

> Perilla et al., *Curr. Opin. Virol.* 31: 64-74, 2015 — [DOI: 10.1016/j.coviro.2016.08.016](https://doi.org/10.1016/j.coviro.2016.08.016)

---

## 七、全细胞模拟

### 7.1 最小细胞 JCVI-syn3A

**JCVI-syn3A** 是一种人工合成的细菌，基因组仅 543 kbp，编码 493 个基因，是已知最小的可自主复制生物体。它来源于 *Mycoplasma mycoides*，是 J. Craig Venter 研究所的成果。

### 7.2 全细胞 MD 蓝图 (2023)

**里程碑工作**：Marrink 组（Groningen）与 Luthey-Schulten 组（UIUC）合作，在 *Frontiers in Chemistry* 上提出了用粗粒化 MD 模拟整个 JCVI-syn3A 细胞的蓝图。

> **"The ultimate microscope, directed at a cell, would reveal the dynamics of all the cell's components with atomic resolution. Computational microscopes are currently on the brink of meeting this challenge."**

> Stevens et al., *Front. Chem.* 11: 1106495, 2023 — [DOI: 10.3389/fchem.2023.1106495](https://doi.org/10.3389/fchem.2023.1106495)

### 7.3 全细胞动力学模型 (2022)

**基本行为涌现**：Luthey-Schulten 团队在 *Cell* 上发表了 JCVI-syn3A 的全细胞全动态动力学模型（WCM）：

**模型特点**：
- 整合了 cryo-ET 细胞几何和核糖体分布
- 混合随机-确定性模拟（遗传信息处理用 CME，代谢用 ODE）
- 准确预测了细胞周期中的能量经济、mRNA 半衰期分布、DNA 复制事件

> Thornburg et al., *Cell* 185: 270-285, 2022 — [PMID: 35063075](https://pubmed.ncbi.nlm.nih.gov/35063075/)

### 7.4 染色体动力学 (2023)

**10 bp 分辨率染色体复制**：Stone et al. 使用 Brownian 动力学模拟了 JCVI-syn3A 染色体在复制过程中的组织变化，发现 SMC 复合物（loop-extruding）和拓扑异构酶**足以实现染色体分离**。

> Stone et al., *Front. Cell Dev. Biol.* 11: 1214962, 2023 — [DOI: 10.3389/fcell.2023.1214962](https://doi.org/10.3389/fcell.2023.1214962)

### 7.5 核质体整合建模 (2024)

Goodsell et al. 开发了基于晶格的细菌核质体建模方法，整合 cryo-ET、基因组和蛋白质组数据，生成 JCVI-syn3A 核质体的 3D 模型和全细胞原子模型。

> Goodsell et al., *Curr. Res. Struct. Biol.* 7: 100121, 2024 — [DOI: 10.1016/j.crstbi.2023.100121](https://doi.org/10.1016/j.crstbi.2023.100121)

### 7.6 Bentopy：自动化全细胞建模 (2026)

Westendorp et al. 开发了 **Bentopy** 工具，实现了从 Cryo-ET 数据到仿真模型的**自动化构建**，Compartment-guided assembly 方法可构建大规模分子模型。

> Westendorp et al., *Protein Sci.* 2026 — [DOI: 10.1002/pro.70480](https://doi.org/10.1002/pro.70480)

### 7.7 全细胞模拟中的带电蛋白质作用 (2026)

Roure et al. 在 *PLoS Comput. Biol.* 上揭示了 JCVI-syn3A 中**高丰度正电荷蛋白**是染色体扩展分布的关键因素。这些蛋白通过电荷屏蔽使核糖体能够穿透核质网。

> Roure et al., *PLoS Comput. Biol.* 22: e1013898, 2026 — [DOI: 10.1371/journal.pcbi.1013898](https://doi.org/10.1371/journal.pcbi.1013898)

---

## 八、长时间尺度与 Anton 专用机

### 8.1 Anton 的发展历程

D. E. Shaw Research 开发的 **Anton** 系列专用超级计算机，是 MD 模拟时间尺度突破的核心驱动力。

| 里程碑 | 年份 | 技术特点 | 文献 |
|--------|------|---------|------|
| Anton 设计 | 2007 | 512 个专用 ASIC，90 nm 工艺 | Shaw et al., *ISCA* 2007 |
| 毫秒级模拟 | 2009 | 首次实现毫秒级全原子 MD，Gordon Bell Prize | Shaw et al., *SC* 2009 — [DOI: 10.1145/1654059.1654099](https://doi.org/10.1145/1654059.1654099) |
| Anton 2 | 2014 | 提升编程灵活性，Gordon Bell Prize | Shaw et al., *SC* 2014 |

### 8.2 Anton 的代表性科学贡献

**（1）蛋白质折叠**（2010）：
- 在 Anton 上首次实现了 BPTI 的毫秒级模拟
- 数百微秒的 WW 结构域和 villin 头片折叠模拟
- 从完全伸展状态开始的自发折叠

> Shaw et al., *Science* 330: 341-346, 2010 — [DOI: 10.1126/science.1187409](https://doi.org/10.1126/science.1187409)

**（2）12 蛋白折叠系统研究**（2011）：
- 见上文 2.2 节

**（3）药物结合过程**（2011, 2023）：
- 见上文 3.2 节

### 8.3 Anton 架构的核心创新

- **专用硬件**：32 个高度专门化的流水线，每周期产生一个 pair-interaction 结果
- **协同设计**：算法与硬件紧密耦合
- **高速通信网络**：162 ns 端到端延迟

> 综述：Dror et al., *Annu. Rev. Biophys.* 41: 429-452, 2012 — [DOI: 10.1146/annurev-biophys-042910-155245](https://doi.org/10.1146/annurev-biophys-042910-155245)

---

## 九、AI 与 MD 的融合应用

### 9.1 机器学习力场

| 方法 | 年份 | 特点 | 文献 |
|------|------|------|------|
| **ANI** | 2017 | 神经网络，覆盖小分子有机化学空间 | Smith et al., *Chem. Sci.* 8: 3192-3203, 2017 |
| **NequIP** | 2022 | E(3)等变神经网络，高精度 | Batzner et al., *Nat. Commun.* 13: 2453, 2022 |
| **MACE** | 2022 | 多体消息传递，效率与精度兼优 | Batatia et al., 2022 |
| **AI2BMD** | 2024 | 蛋白质专用，ab initio 精度 | *Nature* 2024 [DOI: 10.1038/s41586-024-08127-z](https://doi.org/10.1038/s41586-024-08127-z) |

### 9.2 AI 增强采样与自由能计算

- **OPES-ML**：基于在线学习势能的增强采样
- **DeepBAR**：深度学习自由能计算方法
- **Diffusion-based 分子生成 + MD 验证**：AI 提出候选分子，MD 验证结合稳定性

### 9.3 Exascale 时代的 MD

2025-2026 年，三台美国 E 级超算（Frontier、Aurora、El Capitan）均已上线，MD 进入 Exascale 时代：

- **GROMACS 2024**：在 65,536 CPU 核上实现近完美强扩展，2 亿原子体系达 35 ns/天
  - Kutzner et al., *J. Comput. Chem.* 46: e70059, 2025
- **LAMMPS-KOKKOS**：在三大 E 级超算上展示 ML 力场的性能可移植性
  - Johansson et al., arXiv: 2508.13523, 2025

> 综述：Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — [DOI: 10.1016/j.sbi.2024.102887](https://doi.org/10.1016/j.sbi.2024.102887)
> 
> Rossetti & Mandelli, *Curr. Opin. Struct. Biol.* 86: 102814, 2024 — [DOI: 10.1016/j.sbi.2024.102814](https://doi.org/10.1016/j.sbi.2024.102814) — Exascale QM/MM 与 ML 增强采样

---

## 十、总结：MD 应用全景图

### 按体系规模分类

| 规模 | 体系 | 典型原子数 | 可达时间尺度 | 代表案例 |
|------|------|-----------|------------|---------|
| 小分子/肽 | 小分子配体、短肽 | ~10³ | μs~ms | 配体结合路径 |
| 蛋白质 | 单个蛋白（~300 残基） | ~10⁵ | μs~ms | BPTI, Villin 折叠 |
| 蛋白复合物 | 蛋白-蛋白、蛋白-核酸 | ~10⁶ | μs | 核糖体、RNA 聚合酶 |
| 膜蛋白复合物 | GPCR、离子通道 | ~10⁶ | μs | GPCR 变构位点 |
| 病毒衣壳 | HIV-1, HBV, MS2, HK97 | 10⁶~10⁷ | μs | HK97 完整病毒粒子 |
| 全细胞 | JCVI-syn3A | 10⁸~10⁹ | ns~μs (CG) | 最小细胞模拟 |

### 按应用方向分类

| 方向 | 核心问题 | 主要方法 | 参考文献 |
|------|---------|---------|---------|
| 蛋白质折叠 | 折叠路径与机制 | 长时间 MD, REMD, aMD | Lindorff-Larsen 2011 |
| 药物设计 | 结合模式、自由能、筛选 | 对接+MD, FEP, MM/PBSA | Yan 2025, Ahmed 2023 |
| 膜蛋白/GPCR | 构象动态、变构调控 | 增强采样 MD, mwSuMD | Conflitti 2025 |
| 酶催化 | 催化机制、理性设计 | QM/MM, MD+ML | Zhou 2024, Nam 2024 |
| 病毒模拟 | 衣壳稳定性、基因组包装 | 全原子 MD, CG-MD | Curry 2024, Perilla 2025 |
| 全细胞模拟 | 细胞尺度涌现行为 | CG-MD, 整合建模 | Stevens 2023, Thornburg 2022 |

---

## 参考文献

### 综合性综述
1. Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — Exascale 时代生物分子模拟全景
2. Hollingsworth & Dror, *Neuron* 99: 1129-1143, 2018 — MD 的全面介绍
3. Dror et al., *Annu. Rev. Biophys.* 41: 429-452, 2012 — "计算显微镜"概念

### 蛋白质折叠
4. Lindorff-Larsen et al., *Science* 334: 517-520, 2011 — 12 蛋白折叠系统研究
5. Shaw et al., *Science* 330: 341-346, 2010 — BPTI 毫秒级模拟
6. Ensign et al., *J. Mol. Biol.* 374: 806-816, 2007 — Villin 折叠（Folding@home）

### 药物设计
7. Yan et al., *Phys. Chem. Chem. Phys.* 27: 12633-12651, 2025 — MD 驱动药物发现
8. Ahmed et al., *BMC Biol.* 21: 274, 2023 — MD 与药物发现全面综述
9. Ayaz et al., *Nat. Commun.* 14: 1710, 2023 — 伊马替尼结合 Abl 激酶
10. Shan et al., *J. Am. Chem. Soc.* 133: 9181-9183, 2011 — 达沙替尼结合 Src 激酶

### GPCR 与膜蛋白
11. Conflitti et al., *Nat. Rev. Drug Discov.* 24: 251-275, 2025 — GPCR 功能动态与药物发现
12. Lopez-Balastegui et al., *Br. J. Pharmacol.* 181: 4290-4311, 2024 — GPCR 动态综述
13. Watkins, *Membranes* 13: 148, 2023 — 膜 MD 行业趋势
14. Kim et al., *Annu. Rev. Biophys.* 54: 141-162, 2025 — 膜蛋白折叠

### 酶催化与酶工程
15. Zhou & Huang, *Chem. Soc. Rev.* 53: 8202-8239, 2024 — 从分子模拟到 ML 的酶设计
16. Nam et al., *ACS Omega* 9: 7393-7412, 2024 — 计算酶建模综述
17. Świderek et al., *WIREs Comput. Mol. Sci.* 15: e70003, 2025 — AI 时代酶反应模拟
18. Vega et al., *Int. J. Mol. Sci.* 26: 980, 2025 — 计算酶工程工具指南

### 病毒模拟
19. Curry et al., *Nature* 627: 905-914, 2024 — HK97 完整病毒粒子
20. Hadden et al., *eLife* 7: e32478, 2018 — HBV 衣壳全原子 MD
21. Zhao et al., *Nature* 497: 643-646, 2013 — HIV-1 衣壳结构
22. Marzinek et al., *Sci. Rep.* 15: 35133, 2025 — MS2 成熟蛋白动力学
23. Perilla et al., *Curr. Opin. Struct. Biol.* 93: 103082, 2025 — 病毒衣壳模拟综述

### 全细胞模拟
24. Stevens et al., *Front. Chem.* 11: 1106495, 2023 — 全细胞 MD 蓝图
25. Thornburg et al., *Cell* 185: 270-285, 2022 — JCVI-syn3A 全细胞动力学模型
26. Stone et al., *Front. Cell Dev. Biol.* 11: 1214962, 2023 — 染色体动力学
27. Goodsell et al., *Curr. Res. Struct. Biol.* 7: 100121, 2024 — 核质体整合建模
28. Westendorp et al., *Protein Sci.* 2026 — Bentopy 全细胞建模工具

### AI 与 MD 融合
29. Bonollo et al., *J. Phys. Chem. Lett.* 16: 3606-3615, 2025 — MD+AI 多尺度方法
30. Rossetti & Mandelli, *Curr. Opin. Struct. Biol.* 86: 102814, 2024 — Exascale QM/MM+ML