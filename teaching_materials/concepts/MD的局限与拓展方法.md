# 经典分子动力学模拟的局限与拓展方法

> 整理时间：2026-07-23
> 用途：Lesson 1 C1 — MD 的局限（其他拓展方法概述）
>
> **说明**：本文档系统地梳理了经典 MD（cMD）的固有局限，并为每个局限列出对应的拓展方法。每个方法均附有代表性文献和 DOI。格式为"局限 → 拓展方法 → 原理简述 → 文献支撑"。

---

## 一、总览：经典 MD 的局限矩阵

| # | 局限 | 本质原因 | 对应的拓展方法 | 本章节 |
|---|------|---------|--------------|--------|
| 1 | **不能模拟化学键的断裂与生成** | 力场的谐振子模型限制 | QM/MM、AIMD、ReaxFF | 二 |
| 2 | **力场精度不足** | 固定点电荷、无极化 | 极化力场（Drude, AMOEBA）、ML力场 | 三 |
| 3 | **时间尺度受限** | 飞秒级积分步长 | 增强采样（MetaD, REMD, aMD）、CG-MD | 四 |
| 4 | **体系规模受限** | 原子数过多时计算量剧增 | 粗粒化（CG-MD）、多尺度方法 | 五 |
| 5 | **无法模拟电子激发态** | 基于 Born-Oppenheimer 基态近似 | QM/MM、TD-DFT | 六 |
| 6 | **忽视核量子效应** | 经典牛顿力学处理原子核 | 路径积分 MD（PIMD, RPMD, CMD） | 七 |
| 7 | **固定质子化状态** | 预设 pH 条件不可变 | 恒 pH MD（CpHMD） | 八 |
| 8 | **采样不充分（罕遇事件）** | 势能面局部极小值陷阱 | MSM、增强采样、并行回火 | 九 |
| 9 | **溶剂模型局限** | 隐式/显式溶剂各有缺陷 | 混合溶剂模型、3D-RISM | 十 |
| 10 | **力场参数化误差** | 参数来源于有限训练数据 | 机器学习力场（ANI, MACE, NequIP） | 三 |

---

## 二、局限一：不能模拟化学键的断裂与生成

### 2.1 问题描述

经典 MD 的力场（MM）将化学键近似为谐振子（$U = \frac{1}{2}k(r-r_0)^2$），**无法描述键的断裂与形成**。这从根本上排除了模拟化学反应的可能性。

### 2.2 拓展方法：QM/MM（混合量子力学/分子力学）

**原理**：将体系分为两个区域：
- **QM 区**：反应活性位点（如酶的催化中心），用量子力学方法（DFT, ab initio）处理
- **MM 区**：大部分环境（蛋白质基质、溶剂），用经典力场处理
- 两区之间通过边界方案（如链接原子法）耦合

**分类**：

| 方法 | QM 级别 | 特点 | 适用场景 |
|------|---------|------|---------|
| 单构象 QM/MM | 高精度 ab initio | 只优化几个关键构象 | 反应路径搜索 |
| QM/MM-MD | 半经验/DFT | 同时进行 MD 采样 | 自由能计算 |
| QM/MM-FEP | 半经验+微扰修正 | 结合自由能微扰 | 高精度自由能 |
| 多 PES QM/MM | 多个 QM 方法 | 对比不同方法精度 | 方法验证 |

**关键文献**：
- Mulholland & van der Kamp, *Biochemistry* 52: 2708-2728, 2013 — [DOI: 10.1021/bi400215w](https://doi.org/10.1021/bi400215w) — QM/MM 在计算酶学中的全面综述
- Ahmadi et al., *Int. J. Quantum Chem.* 118: e25558, 2018 — [DOI: 10.1002/qua.25558](https://doi.org/10.1002/qua.25558) — QM/MM/MD 教程
- Sousa et al., *WIREs Comput. Mol. Sci.* 7: e1281, 2017 — [DOI: 10.1002/wcms.1281](https://doi.org/10.1002/wcms.1281) — QM/MM 在酶反应机制中的应用
- Acevedo & Jorgensen, *Acc. Chem. Res.* 43: 142-151, 2010 — [DOI: 10.1021/ar900171c](https://doi.org/10.1021/ar900171c) — QM/MM 在有机和酶反应中的进展
- Friesner & Guallar, *Annu. Rev. Phys. Chem.* 56: 389-427, 2005 — [DOI: 10.1146/annurev.physchem.55.091602.094410](https://doi.org/10.1146/annurev.physchem.55.091602.094410) — 从头算 QM/MM 方法综述

### 2.3 拓展方法：从头算分子动力学（AIMD）

**原理**：直接用 DFT 等方法在每一步 MD 计算电子结构，用获得的力驱动原子核运动。

**两种主要形式**：
- **Born-Oppenheimer MD**（BOMD）：每一步收敛电子基态
- **Car-Parrinello MD**（CPMD）：电子和离子自由度共同演化，避免每一步的收敛

**局限**：计算成本极高，目前只能处理 ~1000 原子、~100 ps 时间尺度

**关键文献**：
- Töpfer, Upadhyay & Meuwly, *Phys. Chem. Chem. Phys.* 24: 12767-12786, 2022 — [DOI: 10.1039/D2CP01211A](https://doi.org/10.1039/D2CP01211A) — 定量分子模拟面临的挑战
- Markland & Ceriotti, *Nat. Rev. Chem.* 2018 — 核量子效应进入主流

### 2.4 拓展方法：ReaxFF 反应力场

**原理**：基于键级（bond order）的势能函数，通过在经典力场中引入键级依赖的键能项，使键的断裂和形成成为可能——键级连续变化，介于经典 MM 和 QM 之间。

**特点**：比 QM/MM 快 2~3 个数量级，但精度低于 QM/MM。

**应用**：燃烧、热解、冲击波化学、催化等。

---

## 三、局限二：力场精度不足

### 3.1 问题描述

经典力场（AMBER, CHARMM, OPLS, GROMOS）基于以下近似：
- **固定点电荷模型**：忽略电子极化效应
- **成对加和性**：多体效应被平均化到有效成对势中
- **谐振子键模型**：忽略键的 anharmonicity

在以下情况下，这些近似会导致显著误差：
- 高度带电体系（离子、极性溶剂）
- 蛋白质-配体结合自由能计算
- 膜与蛋白质界面
- 金属蛋白/含金属体系

### 3.2 拓展方法：极化力场

**三种主要方法**：

| 方法 | 模型 | 代表力场 | 计算成本 | 特点 |
|------|------|---------|---------|------|
| **诱导偶极** | 原子间诱导偶极相互作用 | AMOEBA,  | 2-3× | 精度最高，物理图像清晰 |
| **Drude 振子** | 电荷粒子+谐振子附着在核上 | CHARMM Drude | 2-3× | 与现有 CHARMM 生态兼容 |
| **波动电荷** | 电荷随环境自由流动 | CHARMM FQ | 1.5-2× | 计算效率较高 |

**关键文献**：
- Baker, *WIREs Comput. Mol. Sci.* 5: 241-254, 2015 — [DOI: 10.1002/wcms.1215](https://doi.org/10.1002/wcms.1215) — 极化力场综述
- MacKerell et al., *Chem. Rev.* 116: 4983-5013, 2016 — [DOI: 10.1021/acs.chemrev.5b00505](https://doi.org/10.1021/acs.chemrev.5b00505) — Drude 振子模型开发历史
- Ponder et al., *J. Phys. Chem. B* 114: 2549-2564, 2010 — [DOI: 10.1021/jp910674d](https://doi.org/10.1021/jp910674d) — AMOEBA 极化力场现状
- Shi et al., *J. Chem. Theory Comput.* 9: 4046-4063, 2013 — [DOI: 10.1021/ct4003702](https://doi.org/10.1021/ct4003702) — AMOEBA 蛋白质力场
- Melcr & Piquemal, *Front. Mol. Biosci.* 6: 143, 2019 — [DOI: 10.3389/fmolb.2019.00143](https://doi.org/10.3389/fmolb.2019.00143) — 电子极化对生物分子模拟的准确性影响
- Huang et al., *J. Phys. Chem. Lett.* 5: 3144-3150, 2014 — [DOI: 10.1021/jz501315h](https://doi.org/10.1021/jz501315h) — Drude 模型微秒级蛋白质模拟
- Brooks, MacKerell et al., *BBA - Gen. Subj.* 1868: 130534, 2024 — [DOI: 10.1016/j.bbagen.2023.130534](https://doi.org/10.1016/j.bbagen.2023.130534) — 21世纪生物分子动力学（力场展望）

### 3.3 拓展方法：机器学习力场（MLFF）

**原理**：用神经网络等 ML 模型直接从 QM 数据中学习势能面，兼具 QM 精度和 MM 速度。

**代表性的 ML 力场**：

| 方法 | 年份 | 核心架构 | 精度 | 速度 |
|------|------|---------|------|------|
| **ANI** | 2017 | 原子中心神经网络 | 有机分子 QM 级别 | 接近经典力场 |
| **NequIP** | 2022 | E(3)等变神经网络 | 接近 DFT | ~10⁶ 步/天 |
| **MACE** | 2022 | 多体消息传递 | 接近 DFT | 高效 |
| **AI2BMD** | 2024 | 蛋白质专用 MLFF | ab initio 精度 | 比 DFT 快数个数量级 |

**关键文献**：
- Smith et al., *Chem. Sci.* 8: 3192-3203, 2017 — ANI 神经网络力场
- Batzner et al., *Nat. Commun.* 13: 2453, 2022 — NequIP 等变神经网络力场
- AI2BMD, *Nature* 2024 — [DOI: 10.1038/s41586-024-08127-z](https://doi.org/10.1038/s41586-024-08127-z)
- Zhou & Huang, *Chem. Soc. Rev.* 53: 8202-8239, 2024 — [DOI: 10.1039/D4CS00196F](https://doi.org/10.1039/D4CS00196F) — 从分子模拟到机器学习的酶设计（综述 ML 力场）

---

## 四、局限三：时间尺度受限

### 4.1 问题描述

经典 MD 的积分步长受限于最高频率振动（~1 fs），导致：
- 全原子 MD 常规可达：~μs（小蛋白）、~ns（大体系）
- 但许多生化过程发生在 μs~ms 甚至更长时间尺度：
  - 蛋白质折叠：μs~ms
  - 蛋白质构象变化：μs~s
  - 配体结合/解离：μs~ms
  - 膜蛋白信号传导：ms~s

### 4.2 拓展方法：增强采样方法

**（1）元动力学（Metadynamics）**

**原理**：在选定的集体变量（CV）上逐步添加高斯偏置势，填充势能面中的极小值，迫使体系探索新的构象空间。

**特点**：可计算自由能面，但需要先验选择 CV。

**变体**：
- Well-tempered metadynamics（WTMeta）—— 收敛性更好
- OPES（On-the-fly Probability Enhanced Sampling）—— 最新、最高效
- OPES-ML —— 结合 ML 的在线学习势能

**（2）副本交换分子动力学（REMD）**

**原理**：同时运行多个不同温度的副本（replica），定期尝试交换相邻副本的构象。高温副本帮助体系跨越能垒，低温副本保持精细采样。

**变体**：
- **T-REMD**：温度副本交换
- **H-REMD**：哈密顿副本交换（如不同缩放因子的 solute tempering）
- **pH-REMD**：pH 副本交换

**（3）加速分子动力学（aMD）**

**原理**：在势能低于某一阈值时添加提升势（boost potential），减少势能壁垒，加速构象转变。

**特点**：无需选择 CV，适用于广泛构象搜索。

**（4）自适应采样方法**

**原理**：根据已采样的轨迹数据分析，自动选择新的启动构象或偏置势，逐步覆盖整个构象空间。

**代表方法**：
- **mwSuMD**（多 walker 监督 MD）—— GPCR 构象转变
- **REAP**（reinforcement learning based adaptive sampling）
- **MSM-guided adaptive sampling**

**关键文献**：
- Lazim, Suh & Choi, *Int. J. Mol. Sci.* 21: 6339, 2020 — [DOI: 10.3390/ijms21176339](https://doi.org/10.3390/ijms21176339) — 增强采样方法综述
- Brooks, MacKerell et al., *BBA* 1868: 130534, 2024 — [DOI: 10.1016/j.bbagen.2023.130534](https://doi.org/10.1016/j.bbagen.2023.130534) — 21世纪生物分子动力学综述
- Dror et al., *Annu. Rev. Biophys.* 41: 429-452, 2012 — [DOI: 10.1146/annurev-biophys-042910-155245](https://doi.org/10.1146/annurev-biophys-042910-155245) — 计算显微镜综述
- Klepeis et al., *Curr. Opin. Struct. Biol.* 19: 120-127, 2009 — [DOI: 10.1016/j.sbi.2009.03.004](https://doi.org/10.1016/j.sbi.2009.03.004) — 长时间尺度 MD 综述
- Conflitti et al., *Nat. Rev. Drug Discov.* 24: 251-275, 2025 — [DOI: 10.1038/s41573-024-01083-3](https://doi.org/10.1038/s41573-024-01083-3) — mwSuMD 在 GPCR 中的应用

### 4.3 拓展方法：专用硬件加速

**D. E. Shaw Research 的 Anton 系列**：
- **Anton**（2007-2009）：512 个专用 MD ASIC，首次实现毫秒级全原子模拟
- **Anton 2**（2014-至今）：可编程性提升，Gordon Bell 奖
- 核心创新：专用硬件协同设计，高速通信网络

**关键文献**：
- Shaw et al., *SC* 2009 — [DOI: 10.1145/1654059.1654099](https://doi.org/10.1145/1654059.1654099) — Anton 毫秒级模拟
- Shaw et al., *Commun. ACM* 2008 — Anton 架构设计

---

## 五、局限四：体系规模受限

### 5.1 问题描述

全原子 MD 的原子数受限于计算资源：
- 典型蛋白质模拟：~10⁵ 原子
- 大体系（病毒衣壳）：~10⁶~10⁷ 原子
- 全细胞：~10⁹ 原子（目前 CG 级别）

### 5.2 拓展方法：粗粒化（CG）MD

**原理**：将多个原子（通常 4~15 个重原子）合并为一个"珠子"（bead），大幅减少粒子数和自由度。

**主要 CG 模型**：

| 方法 | 映射比 | 特点 | 应用 |
|------|--------|------|------|
| **Martini** | ~4:1 | 最流行的生物 CG 力场 | 膜、蛋白-蛋白、全细胞 |
| **MARTINI 3** | ~4:1 | 2021 年更新，改善极性 | 改进的蛋白-核酸 |
| **SIRAH** | 可变 | 粗粒化力场 | DNA/蛋白质 |
| **CG with Go-like** | 可变 | 偏置到天然态 | 蛋白质折叠 |

**全细胞模拟案例**：
- JCVI-syn3A 最小细胞粗粒化模型：~4 亿珠子，Martini 级别
- Stevens et al., *Front. Chem.* 11: 1106495, 2023 — [DOI: 10.3389/fchem.2023.1106495](https://doi.org/10.3389/fchem.2023.1106495)

### 5.3 拓展方法：多尺度方法

**原理**：在同一个模拟中，不同区域使用不同分辨率。例如：
- 反应中心用 QM
- 周围用 AA-MD
- 外围用 CG-MD

**代表方法**：
- **AdResS**（Adaptive Resolution Scheme）：不同区域间粒子可转换分辨率
- **QM/MM/CG**：三层多尺度框架

**关键文献**：
- Bonollo et al., *J. Phys. Chem. Lett.* 16: 3606-3615, 2025 — [DOI: 10.1021/acs.jpclett.5c00538](https://doi.org/10.1021/acs.jpclett.5c00538) — MD+AI 多尺度方法综述
- Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — [DOI: 10.1016/j.sbi.2024.102887](https://doi.org/10.1016/j.sbi.2024.102887) — Exascale 时代生物分子模拟

---

## 六、局限五：无法模拟电子激发态

### 6.1 问题描述

经典 MD 基于 Born-Oppenheimer 近似，假设体系始终处于基态电子态，**无法处理：**
- 光化学反应（光吸收、光发射）
- 电子转移过程
- 激发态动力学

### 6.2 拓展方法

**（1）QM/MM 用于激发态**

- **TD-DFT/MM**：含时密度泛函理论 + MM，处理激发态反应
- **CASSCF/MM**：多组态自洽场 + MM，高精度激发态

**（2）非绝热分子动力学**

- **Surface Hopping**（Fewest Switches Surface Hopping, FSSH）
- **Ehrenfest 动力学**
- 在两个或多个电子态之间跳跃，模拟电子-核耦合动力学

**关键文献**：
- Rossetti & Mandelli, *Curr. Opin. Struct. Biol.* 86: 102814, 2024 — [DOI: 10.1016/j.sbi.2024.102814](https://doi.org/10.1016/j.sbi.2024.102814) — Exascale QM/MM 与增强采样

---

## 七、局限六：忽视核量子效应

### 7.1 问题描述

经典 MD 将原子核视为经典粒子（点粒子），忽略了：
- **零点能**（ZPE）：室温下化学键的 ZPE 通常超过 $k_BT$ 一个数量级
- **量子隧穿效应**：轻核（H⁺, e⁻）可穿越经典不可逾越的能垒
- **核离域化**：原子核位置不是固定的点，而是概率云

### 7.2 拓展方法：路径积分分子动力学（PIMD）

**原理**：基于 Feynman 路径积分形式，将每个量子核映射为 $P$ 个经典珠子（beads），通过珠子间的谐振子弹簧连接，近似量子核的离域化。

**衍生方法**：
- **CMD**（Centroid MD）：质心路径积分动力学
- **RPMD**（Ring-Polymer MD）：环聚合物分子动力学
- **QCMD**（Quasicentroid MD）：准质心 MD，2024 年最新进展
- **Te PIGS**（Temperature-elevated Path Integral Coarse-Graining）：升温路径积分粗粒化

**当前进展**（2024）：
- QCMD 和 Te PIGS 在液态水和冰的振动光谱模拟中取得了与实验高度一致的结果
- 路径积分方法现在已能处理数千原子的体系

**关键文献**：
- Althorpe, *Annu. Rev. Phys. Chem.* 75: 397-420, 2024 — [DOI: 10.1146/annurev-physchem-090722-124705](https://doi.org/10.1146/annurev-physchem-090722-124705) — 路径积分模拟凝聚相振动光谱
- Hammes-Schiffer, Makri & Rossi, arXiv 2023 — 核量子效应模拟综述
- Markland & Ceriotti, *Nat. Rev. Chem.* 2018 — 核量子效应进入主流
- Poltavsky & Tkatchenko, *Chem. Sci.* 7: 1368, 2016 — 微扰路径积分方法
- Althorpe, *Eur. Phys. J. B* 94: 155, 2021 — [DOI: 10.1140/epjb/s10051-021-00155-2](https://doi.org/10.1140/epjb/s10051-021-00155-2) — 路径积分近似量子动力学

---

## 八、局限七：固定质子化状态

### 8.1 问题描述

标准 MD 预设了每个残基的质子化状态（pKa 固定），无法模拟：
- pH 依赖的构象变化
- 质子转移过程
- 酶活性位点的 pH 依赖性
- 盐桥形成的动态调整

### 8.2 拓展方法：恒 pH 分子动力学（CpHMD）

**原理**：在 MD 中引入可滴定残基的质子化状态作为额外自由度，通过扩展哈密顿或 Monte Carlo 采样实现质子化状态随环境动态变化。

**主要方法**：
- **连续 CpHMD**（λ-dynamics）：引入辅助变量 λ 表示质子化状态
- **离散 CpHMD**（MD/MC hybrid）：MD 步之间插入 MC 质子化状态采样
- **pH-REMD**：结合 pH 副本交换

**最新进展（2024）**：
- **AMOEBA 极化力场 CpHMD**：首个在极化力场中实现 CpHMD 的方法，正确预测了 15/16 个可滴定氨基酸的 pKa
  - Thiel et al., *J. Chem. Theory Comput.* 20: 2921-2933, 2024 — [DOI: 10.1021/acs.jctc.3c01180](https://doi.org/10.1021/acs.jctc.3c01180)

**局限性**：
- 力场对 CpHMD 敏感，不同力场给出的 pKa 差异显著
- 溶剂化自由能计算的精度影响 pKa 预测

**关键文献**：
- Peeples, Liu & Shen, bioRxiv 2024 — [DOI: 10.1101/2024.09.03.611076](https://doi.org/10.1101/2024.09.03.611076) — 力场对 CpHMD 的影响
- Wallace & Shen, *J. Chem. Theory Comput.* 7: 2617-2629, 2011 — [DOI: 10.1021/ct200146j](https://doi.org/10.1021/ct200146j) — 显式溶剂 CpHMD 与 pH-REMD

---

## 九、局限八：采样不充分

### 9.1 问题描述

生物分子势能面具有复杂的多极小值特征，经典 MD 可能在有限时间内陷入局部极小值，导致：
- 构象空间采样不完全
- 自由能估计有偏
- 罕遇事件（如蛋白质折叠、配体结合/解离）无法被观察到

### 9.2 拓展方法：马尔可夫状态模型（MSM）

**原理**：将庞大的 MD 轨迹数据离散化为离散状态，构建状态间的转移概率矩阵，从而：
- 从短轨迹中推断长时间尺度动力学
- 识别亚稳态和过渡路径
- 计算自由能面

**优势**：
- 可整合多条独立轨迹
- 可利用分布式计算（如 Folding@home）
- 可预测实验可观测的动力学量

**关键文献**：
- Husic & Pande, *J. Am. Chem. Soc.* 140: 2386-2396, 2018 — MSM 综述

### 9.3 拓展方法：自适应采样

**原理**：基于当前模拟结果，自动选择最有信息量的区域进行下一步采样，与 MSM 结合可显著加速收敛。

**代表性工具**：
- **HTMD**（High-Throughput MD）：自动化的自适应采样工作流
- **GenMSM**：基于遗传算法的自适应采样

---

## 十、局限九：溶剂模型局限

### 10.1 问题描述

**显式溶剂**（如 TIP3P, TIP4P, SPC/E）：
- 计算成本高（~80% 的原子是水分子）
- 需要长时间平衡

**隐式溶剂**（如 GB, PB）：
- 缺乏具体的水分子结构
- 无法描述水桥、水介导的相互作用
- 对动力学描述不准确

### 10.2 拓展方法

**（1）3D-RISM（三维参考相互作用位点模型）**

**原理**：基于统计力学积分方程理论，从分子分布函数计算溶剂化的结构和热力学性质，计算效率介于隐式和显式之间。

**（2）混合溶剂模型（Hybrid Solvent）**

**原理**：在 CpHMD 等方法中，使用显式溶剂进行构象采样，同时使用隐式溶剂计算质子化自由能，兼顾精度和效率。

---

## 十一、方法选择决策树

```
你的体系需要什么？
│
├─ 需要模拟化学反应（键断裂/生成）？
│   ├─ 反应在活性位点 → QM/MM
│   ├─ 反应分散在全体系 → ReaxFF
│   └─ 小体系、高精度 → AIMD (CPMD/BOMD)
│
├─ 需要更精确的力场？
│   ├─ 极化效应重要 → Drude / AMOEBA
│   ├─ 需要 QM 级别精度 → MLFF (ANI, MACE, NequIP)
│   └─ 固定电荷已足够 → 经典力场 (AMBER, CHARMM)
│
├─ 时间尺度不够？
│   ├─ 有 CV 先验知识 → Metadynamics / OPES
│   ├─ 无 CV 先验知识 → aMD / REMD
│   ├─ 需要自由能面 → MetaD + MSM
│   └─ 需要毫秒级 → 专用硬件 (Anton) / 增强采样
│
├─ 体系太大？
│   ├─ >10⁶ 原子 → CG-MD (Martini)
│   └─ 不同区域不同分辨率 → 多尺度 (AdResS)
│
├─ 需要考虑 pH？
│   └─ CpHMD (连续/离散)
│
├─ 需要考虑核量子效应？
│   ├─ 静态性质 → PIMD
│   └─ 动力学性质 → RPMD / CMD / QCMD
│
└─ 需要模拟激发态？
    └─ TD-DFT/MM / Surface Hopping
```

---

## 十二、各方法计算成本对比

| 方法 | 相对成本（vs 经典 MD） | 可处理原子数 | 可达到时间尺度 | 精度提升 |
|------|---------------------|------------|--------------|---------|
| 经典 MD | 1× | 10⁵~10⁶ | μs | 基线 |
| 极化力场 | 2~3× | 10⁵ | μs | 中等 |
| ML 力场 | 5~10× | 10⁵ | μs | 高 |
| QM/MM | 100~10⁶× | 10⁴~10⁵ | ps-ns | 最高 |
| AIMD | 10⁶~10⁹× | 10³ | ps | 最高 |
| CG-MD | 0.01~0.1× | 10⁶~10⁹ | ms | 低（细节损失） |
| MetaD | 2~5× | 10⁵ | μs-ms（有效） | — |
| PIMD | 10~100× | 10³~10⁴ | ps | 核量子效应 |
| CpHMD | 1.5~3× | 10⁵ | μs | pH 精度 |

---

## 十三、总结

经典 MD 的局限源于其**基本近似**：

1. **经典力学近似** → 不能处理核量子效应（PIMD 解决）
2. **Born-Oppenheimer 近似** → 不能处理电子激发态（QM/MM, TD-DFT 解决）
3. **力场近似**（固定电荷、谐振子键）→ 不能处理化学反应 + 极化（QM/MM, MLFF, 极化力场解决）
4. **有限采样** → 时间尺度和构象空间受限（增强采样、MSM 解决）
5. **有限体系规模** → 不能模拟大尺度生物结构（CG-MD、多尺度方法解决）

**关键趋势**：
- ML 力场正在快速缩小与 QM 的精度差距，同时保持接近经典 MD 的速度
- 多尺度方法实现了从 QM 到 CG 的跨分辨率无缝衔接
- Exascale 超算（Frontier, Aurora, El Capitan）使前所未有的规模和精度成为可能
- 2024 年 AI2BMD 实现了蛋白质全原子 ab initio 精度 MD 模拟

---

## 参考文献

### 综合综述
1. Brooks, MacKerell et al., *BBA - Gen. Subj.* 1868: 130534, 2024 — 21世纪生物分子动力学
2. Töpfer, Upadhyay & Meuwly, *Phys. Chem. Chem. Phys.* 24: 12767-12786, 2022 — 定量分子模拟
3. Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024 — Exascale 时代生物分子模拟
4. Bonollo et al., *J. Phys. Chem. Lett.* 16: 3606-3615, 2025 — MD+AI 多尺度方法

### QM/MM
5. Mulholland & van der Kamp, *Biochemistry* 52: 2708-2728, 2013
6. Ahmadi et al., *Int. J. Quantum Chem.* 118: e25558, 2018
7. Sousa et al., *WIREs Comput. Mol. Sci.* 7: e1281, 2017
8. Rossetti & Mandelli, *Curr. Opin. Struct. Biol.* 86: 102814, 2024

### 极化力场
9. Baker, *WIREs Comput. Mol. Sci.* 5: 241-254, 2015
10. MacKerell et al., *Chem. Rev.* 116: 4983-5013, 2016
11. Melcr & Piquemal, *Front. Mol. Biosci.* 6: 143, 2019

### 机器学习力场
12. Smith et al., *Chem. Sci.* 8: 3192-3203, 2017 (ANI)
13. Batzner et al., *Nat. Commun.* 13: 2453, 2022 (NequIP)
14. AI2BMD, *Nature* 2024, DOI: 10.1038/s41586-024-08127-z

### 增强采样
15. Lazim, Suh & Choi, *Int. J. Mol. Sci.* 21: 6339, 2020
16. Dror et al., *Annu. Rev. Biophys.* 41: 429-452, 2012

### 路径积分与核量子效应
17. Althorpe, *Annu. Rev. Phys. Chem.* 75: 397-420, 2024
18. Markland & Ceriotti, *Nat. Rev. Chem.* 2018

### 恒 pH MD
19. Thiel et al., *J. Chem. Theory Comput.* 20: 2921-2933, 2024
20. Wallace & Shen, *J. Chem. Theory Comput.* 7: 2617-2629, 2011

### 全细胞模拟
21. Stevens et al., *Front. Chem.* 11: 1106495, 2023