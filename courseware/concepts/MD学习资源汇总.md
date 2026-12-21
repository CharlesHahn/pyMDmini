# MD 常见资源、论坛、教程、书籍、视频、课件

> 整理时间：2026-07-23
> 用途：Lesson 1 C1 — MD 常见资源、论坛、教程、书籍、视频、课件
>
> **说明**：本文档按资源类型分类，汇总分子动力学模拟领域的学习资源，从入门到高级，方便学员按需查阅。

---

## 一、经典教材与书籍

### 1.1 必读经典（入门到进阶）

| # | 书名 | 作者 | 年份 | 出版社 | 定位 | 难度 |
|---|------|------|------|--------|------|------|
| 1 | **Understanding Molecular Simulation** (第3版) | Daan Frenkel, Berend Smit | 2023 | Elsevier | 理论基石，统计力学视角 | ★★★★ |
| 2 | **Molecular Modelling: Principles and Applications** (第2版) | Andrew R. Leach | 2001 | Pearson | 分子建模全面入门 | ★★★ |
| 3 | **Molecular Modeling and Simulation** (第2版) | Tamar Schlick | 2010 | Springer | 跨学科指南，含数学基础 | ★★★★ |
| 4 | **The Art of Molecular Dynamics Simulation** (第2版) | Dennis C. Rapaport | 2004 | Cambridge | 从零写 MD 代码 | ★★★★★ |
| 5 | **Computer Simulation of Liquids** (第2版) | M. P. Allen, D. J. Tildesley | 2017 | Oxford | 液体模拟经典 | ★★★★ |

### 1.2 专项教材

| # | 书名 | 作者 | 年份 | 定位 |
|---|------|------|------|------|
| 6 | **Biomolecular Simulations: Methods and Protocols** | Monticelli & Salonen (Eds.) | 2013 | Springer Methods in Molecular Biology 系列，实操协议 |
| 7 | **Molecular Dynamics Simulation: Fundamentals and Applications** | Kun Zhou, Bo Liu | 2022 | Elsevier，材料科学 MD 应用 |
| 8 | **Molecular Dynamics** | Peter Coveney, Shunzhou Wan | 2025 | Oxford，概率论视角 + AI |
| 9 | **Chemical Theory and Multiscale Simulation in Biomolecules** | Guohui Li | 2024 | Elsevier，从原理到案例 |
| 10 | **Guide to Biomolecular Simulations** | Oren M. Becker, Martin Karplus | 2006 | Springer，含 CHARMM 实操 |
| 11 | **Structure and Dynamics of Biological Molecules** | Sahoo & Jana (Eds.) | 2027 | CRC Press，力场发展到前沿 |
| 12 | **Fundamentals of Molecular Bioengineering** | Luisa Di Paola | 2024 | Springer，分子热力学 + MD 基础 |

### 1.3 力场与自由能专项

| # | 书名 | 作者 | 年份 | 定位 |
|---|------|------|------|------|
| 13 | **Free Energy Calculations: Theory and Applications in Chemistry and Biology** | Chipot & Pohorille (Eds.) | 2007 | Springer，自由能计算标准参考 |
| 14 | **Force Fields for Molecular Dynamics** | 多作者 | 2023 | Springer 系列，力场参数化方法 |

---

## 二、官方在线教程

### 2.1 GROMACS 教程

| 资源 | 链接 | 内容 | 级别 |
|------|------|------|------|
| **GROMACS 官方教程平台** | [tutorials.gromacs.org](https://tutorials.gromacs.org) | Jupyter Notebook 交互式教程，含蛋白质模拟完整流程 | 入门→中级 |
| **Justin Lemkul 的 MD Tutorials** | [mdtutorials.com/gmx](http://www.mdtutorials.com/gmx) | 8 个经典教程：溶菌酶、膜蛋白、蛋白-配体、伞形采样、自由能等 | 入门→高级 |
| **GROMACS 官方手册** | [manual.gromacs.org](https://manual.gromacs.org) | 最完整的 MD 参考手册，含所有命令详解 | 所有级别 |
| **GROMACS 网络研讨会** | [gromacs.org/tutorial_webinar](https://www.gromacs.org/tutorial_webinar.html) | 每年新版本特性 + 专题（AWH, cryo-EM + MD, 性能优化等） | 中级→高级 |
| **GROMACS 2024 小蛋白教程** | [tutorials.gromacs.org](https://tutorials.gromacs.org/docs/md-intro-tutorial.html) | 90 分钟，含 Jupyter Notebook + NGLView 可视化 | 入门 |

### 2.2 AMBER 教程

| 资源 | 链接 | 内容 |
|------|------|------|
| **AMBER 官方教程** | [ambermd.org/tutorials](https://ambermd.org/tutorials) | 30+ 教程，从基础到高级（自由能、QM/MM、增强采样） |
| **Amber 年度研讨会** | [ambermd.org/workshops](https://ambermd.org/workshops) | 每年多场线下/线上培训 |
| **BIG-MD Colab 教程** | [GitHub: yingling-group/BIG-MD](https://github.com/yingling-group/BIG-MD) | 2025 年，云端 Google Colab 运行 AmberTools，无需安装 |

### 2.3 CHARMM-GUI 教程

| 资源 | 链接 | 内容 |
|------|------|------|
| **CHARMM-GUI 官网** | [charmm-gui.org](https://charmm-gui.org) | 交互式网页体系构建，含 Membrane Builder 等 |
| **CHARMM-GUI 教程** | [charmm-gui.org/?doc=tutorial](https://charmm-gui.org/?doc=tutorial) | 逐步讲解各模块使用 |

### 2.4 PLUMED 教程

| 资源 | 链接 | 内容 |
|------|------|------|
| **PLUMED 官方教程** | [plumed-tutorials.org](https://plumed-tutorials.org) | 24 个教程，从元动力学入门到高级分析 |
| **PLUMED 大师班** | [plumed.org/masterclass](https://www.plumed.org/masterclass) | 年度线上课程，含视频和练习 |

### 2.5 VMD 教程

| 资源 | 链接 | 内容 |
|------|------|------|
| **VMD 官方教程** | [ks.uiuc.edu/Training/Tutorials](https://www.ks.uiuc.edu/Training/Tutorials) | 分子可视化、轨迹分析、动画制作 |
| **VMD 脚本编程** | [ks.uiuc.edu/Research/vmd](https://www.ks.uiuc.edu/Research/vmd) | Tcl/Python 脚本自动化 |

---

## 三、视频课程与讲座

### 3.1 YouTube 频道

| 频道/创作者 | 链接 | 内容特色 | 推荐指数 |
|------------|------|---------|---------|
| **Dr. H. Ismail** | [YouTube](https://www.youtube.com/@DrHIsmail) | GROMACS 完整实操系列，配体拓扑生成、力场参数化 | ⭐⭐⭐⭐⭐ |
| **Justin Lemkul** | [YouTube](https://www.youtube.com/@justinlemkul) | GROMACS 教程视频，分析工具讲解 | ⭐⭐⭐⭐⭐ |
| **BioExcel** | [YouTube](https://www.youtube.com/@BioExcelCoE) | 欧洲 MD 卓越中心，HPC MD 优化，网络研讨会 | ⭐⭐⭐⭐ |
| **D. E. Shaw Research** | [YouTube](https://www.youtube.com/@DEShawResearch) | 前沿成果展示，毫秒级模拟视频 | ⭐⭐⭐⭐ |
| **Molecular Dynamics Simulations** | [YouTube](https://www.youtube.com/) | 搜索走查各类 MD 教程 | ⭐⭐⭐ |

### 3.2 MOOC 课程

| 课程 | 平台 | 机构 | 内容 | 年份 |
|------|------|------|------|------|
| **Molecular Dynamics Simulation** | Coursera | 多机构 | MD 基础理论和实践 | 全年 |
| **Statistical Thermodynamics** | Coursera | 多机构 | 统计力学基础，MD 的理论前提 | 全年 |
| **Computational Chemistry** | edX | 多机构 | 计算化学从量子到经典 | 全年 |
| **BioExcel Summer School** | BioExcel | 欧洲 | 每年暑期学校，HPC MD 实操 | 年度 |

### 3.3 学术讲座与研讨会

| 资源 | 链接 | 内容 |
|------|------|------|
| **CECAM 研讨会** | [cecam.org](https://www.cecam.org) | 欧洲计算原子分子科学，年度 MD 专题研讨会 |
| **EMBO 实用课程** | [embo.org](https://www.embo.org) | 分子模拟在生物学的应用 |
| **Gordon Research Conference** | [grc.org](https://www.grc.org) | 计算化学/生物分子模拟 GRC |
| **ACS 年会** | [acs.org](https://www.acs.org) | 每年 COMP 分会场，MD 最新进展 |
| **GROMACS 研讨会** | [gromacs.org](https://www.gromacs.org) | 2023/2024 年 Learn to Code in GROMACS 工作坊 |

---

## 四、社区论坛与交流平台

### 4.1 官方邮件列表与论坛

| 资源 | 链接 | 活跃度 | 特点 |
|------|------|--------|------|
| **GROMACS 邮件列表** | [gromacs.org](https://www.gromacs.org) | 极高 | 最活跃的 MD 社区，问题响应快 |
| **AMBER 邮件列表** | [ambermd.org](https://ambermd.org) | 高 | 专业性强，力场开发讨论 |
| **NAMD/VMD 邮件列表** | [ks.uiuc.edu](https://www.ks.uiuc.edu) | 高 | UIUC 团队直接维护 |
| **PLUMED 论坛** | [plumed.org](https://www.plumed.org) | 中 | 增强采样专项，作者亲自回复 |
| **CHARMM 论坛** | [charmm.org](https://charmm.org) | 中 | 高级用户讨论 |

### 4.2 综合问答平台

| 平台 | 链接 | 特点 |
|------|------|------|
| **Stack Exchange (Matter Modeling)** | [mattermodeling.stackexchange.com](https://mattermodeling.stackexchange.com) | 专门的计算化学/材料建模 Q&A，学术规范 |
| **Stack Exchange (Chemistry)** | [chemistry.stackexchange.com](https://chemistry.stackexchange.com) | 化学相关模拟问题 |
| **BioStars** | [biostars.org](https://www.biostars.org) | 生物信息学综合问答，也有 MD 标签 |
| **ResearchGate** | [researchgate.net](https://www.researchgate.net) | 直接向作者提问 |

### 4.3 即时通讯社区

| 平台 | 群组/频道 | 特点 |
|------|----------|------|
| **Slack** | GROMACS Slack（需邀请） | 开发者和核心用户讨论 |
| **Discord** | 计算化学 Discord 服务器 | 实时交流，新手友好 |
| **Reddit** | r/comp_chem, r/bioinformatics | 入门问题和讨论 |
| **微信** | 国内 MD 交流群 | 中文交流，快速响应（需要邀请） |

### 4.4 国内中文社区

| 平台 | 链接/说明 | 特点 |
|------|----------|------|
| **计算化学公社** | [bbs.keinsci.com](http://bbs.keinsci.com) | 国内最活跃的计算化学论坛，含 MD 专区 |
| **分子模拟论坛** | 多种 QQ 群/微信群 | 中文 MD 交流 |
| **科学网博客** | [blog.sciencenet.cn](https://blog.sciencenet.cn) | 多位数 MD 学者博客 |
| **知乎** | [zhihu.com](https://www.zhihu.com) | 搜索"分子动力学模拟"，大量经验分享 |

---

## 五、暑期学校与培训项目

### 5.1 国际

| 项目 | 主办方 | 频率 | 内容 | 链接 |
|------|--------|------|------|------|
| **BioExcel Summer School** | BioExcel CoE | 每年 | HPC 分子模拟，GROMACS/NAMD 实操 | [bioexcel.eu](https://bioexcel.eu) |
| **CECAM School** | CECAM | 每年多次 | 专题 MD 方法培训 | [cecam.org](https://www.cecam.org) |
| **EMBO Practical Course** | EMBO | 每 1-2 年 | 生物分子模拟实验 | [embo.org](https://www.embo.org) |
| **PLUMED Masterclass** | PLUMED 团队 | 每年 | 增强采样在线教学 | [plumed.org](https://www.plumed.org) |
| **GROMACS Workshop** | GROMACS 团队 | 每年 | 新版本发布 + 性能优化 | [gromacs.org](https://www.gromacs.org) |
| **AMBER Workshop** | AMBER 团队 | 每年 | AMBER 使用培训 | [ambermd.org](https://ambermd.org) |

### 5.2 国内

| 项目 | 主办方 | 频率 | 内容 |
|------|--------|------|------|
| **全国计算化学暑期学校** | 多所高校 | 每年 | 计算化学与 MD 基础培训 |
| **分子模拟与药物设计培训班** | 中科院/北大 | 每年 | 药物设计中的 MD 应用 |
| **GROMACS 中文培训班** | 多机构 | 不定期 | 中文 GROMACS 实操培训 |

---

## 六、科研论文与综述文献

### 6.1 必读综述

| # | 文献 | 来源 | 2026 年引用 | 推荐理由 |
|---|------|------|-----------|---------|
| 1 | Hollingsworth & Dror, "Molecular Dynamics Simulation for All", 2018 | *Neuron* 99: 1129 | 顶级引用 | **最佳入门综述**，全面介绍 MD |
| 2 | Dror et al., "Biomolecular Simulation: A Computational Microscope", 2012 | *Annu. Rev. Biophys.* 41: 429 | 2000+ | "计算显微镜"概念 |
| 3 | Gapsys, Kopec & de Groot, "Biomolecular simulations at the exascale", 2024 | *Curr. Opin. Struct. Biol.* 88: 102887 | 最新 | Exascale 时代全景 |
| 4 | Karplus, "Molecular dynamics of biological macromolecules", 2003 | *Biopolymers* 68: 350 | 经典 | 诺奖得主历史回顾 |
| 5 | Shaw et al., "Atomic-Level Characterization of the Structural Dynamics", 2010 | *Science* 330: 341 | 开创性 | Anton 专用机首篇 Science |

### 6.2 方法学必读

| # | 文献 | 主题 |
|---|------|------|
| 6 | Lindorff-Larsen et al., *Science* 334: 517, 2011 | 12 蛋白折叠系统研究 |
| 7 | Abraham et al., *SoftwareX* 1-2: 19, 2015 | GROMACS 架构 |
| 8 | Eastman et al., *PLoS Comput. Biol.* 13: e1005659, 2017 | OpenMM 框架 |
| 9 | Phillips et al., *J. Comput. Chem.* 26: 1781, 2005 | NAMD |
| 10 | Case et al., *J. Comput. Chem.* 26: 1668, 2005 | AMBER |

---

## 七、开源工具与代码仓库

### 7.1 GitHub 上的热门 MD 项目

| 项目 | 链接 | 说明 |
|------|------|------|
| **GROMACS** | [github.com/gromacs/gromacs](https://github.com/gromacs/gromacs) | 核心模拟引擎 |
| **OpenMM** | [github.com/openmm/openmm](https://github.com/openmm/openmm) | GPU 原生 MD |
| **PLUMED** | [github.com/plumed/plumed2](https://github.com/plumed/plumed2) | 增强采样库 |
| **MDAnalysis** | [github.com/MDAnalysis/mdanalysis](https://github.com/MDAnalysis/mdanalysis) | Python 分析 |
| **MDTraj** | [github.com/mdtraj/mdtraj](https://github.com/mdtraj/mdtraj) | 轻量轨迹分析 |
| **HTMD** | [github.com/Acellera/htmd](https://github.com/Acellera/htmd) | 自适应采样+MSM |
| **ParmEd** | [github.com/ParmEd/ParmEd](https://github.com/ParmEd/ParmEd) | 拓扑互转 |
| **gmx_MMPBSA** | [github.com/Valdes-Tresanco-MS/gmx_MMPBSA](https://github.com/Valdes-Tresanco-MS/gmx_MMPBSA) | 自由能计算 |
| **DuIvyTools** | [github.com/han-yL/DuIvyTools](https://github.com/han-yL/DuIvyTools) | GROMACS 结果分析与可视化 |
| **DuIvyProcedures** | [github.com/han-yL/DuIvyProcedures](https://github.com/han-yL/DuIvyProcedures) | MD 一站式自动化分析 |
| **PRISM** | [github.com/AIB001/PRISM](https://github.com/AIB001/PRISM) | AI-Agent 辅助体系构建 |
| **BIG-MD** | [github.com/yingling-group/BIG-MD](https://github.com/yingling-group/BIG-MD) | Colab 云端 MD 入门 |

### 7.2 数据与基准

| 资源 | 链接 | 内容 |
|------|------|------|
| **GPCRmd** | [gpcrmd.org](https://www.gpcrmd.org) | GPCR MD 大规模数据集 |
| **MDbench** | [mdbench.ace-net.ca](https://mdbench.ace-net.ca) | MD 引擎性能基准 |
| **PLUMED Nest** | [plumed-nest.org](https://www.plumed-nest.org) | PLUMED 输入文件和数据仓库 |
| **Zenodo** | [zenodo.org](https://zenodo.org) | GROMACS 教程数据 |
| **PDB (Protein Data Bank)** | [rcsb.org](https://www.rcsb.org) | 所有 MD 的起点——蛋白质结构库 |

---

## 八、学习路径推荐

### 8.1 本科生入门路径（0→3 个月）

```
第1-2周：理论基础
├─ 阅读：Hollingsworth & Dror (2018) Neuron 综述
├─ 阅读：Frenkel & Smit 第 1-4 章（统计力学基础 + MD 原理）
└─ 视频：YouTube 搜索 "Molecular Dynamics Introduction"

第3-4周：工具入门
├─ 安装 GROMACS（或使用 Colab）
├─ 完成：GROMACS 官方小蛋白教程（90 分钟）
├─ 完成：mdtutorials.com 的 Lysozyme in Water
└─ 学习 VMD 基础操作

第5-6周：第一个项目
├─ 选择一个蛋白（PDB 下载）
├─ 运行完整流程：EM → NVT → NPT → Production
├─ 分析：RMSD, RMSF, Rg, SASA
└─ 用 PyMOL 绘制结构图

第7-12周：深入学习
├─ 蛋白-配体模拟（mdtutorials.com 教程 3）
├─ PLUMED 基础教程（plumed-tutorials.org）
├─ MDAnalysis/MDTraj Python 分析
└─ 阅读：Gapsys et al. (2024) 综述
```

### 8.2 研究生进阶路径（3→12 个月）

```
├─ 自由能计算
│   ├─ gmx_MMPBSA / MMPBSA.py
│   ├─ GROMACS alchemical FEP
│   └─ 阅读：Chipot & Pohorille 自由能专著
│
├─ 增强采样
│   ├─ PLUMED Masterclass（全部 24 个教程）
│   ├─ Metadynamics → Well-tempered → OPES
│   └─ MSM + PyEMMA
│
├─ 膜蛋白模拟
│   ├─ CHARMM-GUI Membrane Builder
│   └─ NAMD + VMD 膜蛋白工作流
│
├─ 力场与参数化
│   ├─ GAFF/CGenFF 小分子参数化
│   ├─ 极化力场（AMOEBA / Drude）
│   └─ ML 力场（ANI, MACE, NequIP）
│
└─ HPC 与 GPU 优化
    ├─ GROMACS GPU 加速配置
    └─ BioExcel 网络研讨会
```

### 8.3 自学资源优先级排序

| 优先级 | 资源 | 理由 |
|--------|------|------|
| ⭐⭐⭐⭐⭐ | **Hollingsworth & Dror (2018) Neuron 综述** | 最佳入门，应首先阅读 |
| ⭐⭐⭐⭐⭐ | **mdtutorials.com (Justin Lemkul)** | 最规范的 GROMACS 实操教程 |
| ⭐⭐⭐⭐⭐ | **GROMACS 官方手册** | 随时查阅的参考书 |
| ⭐⭐⭐⭐ | **Frenkel & Smit 第3版** | 最好的理论教材 |
| ⭐⭐⭐⭐ | **PLUMED Masterclass** | 增强采样入门最佳 |
| ⭐⭐⭐⭐ | **CHARMM-GUI 教程** | 膜蛋白必备 |
| ⭐⭐⭐ | **Gapsys et al. (2024) 综述** | 了解最新前沿 |
| ⭐⭐⭐ | **VMD 官方教程** | 可视化与轨迹分析 |

---

## 九、软件安装快速指南

### 9.1 GROMACS 安装

```bash
# Ubuntu/Debian (最简单)
sudo apt install gromacs

# Conda (推荐，跨平台)
conda install -c conda-forge gromacs

# 源码编译 (GPU 加速，最佳性能)
wget https://ftp.gromacs.org/gromacs/gromacs-2024.4.tar.gz
tar xfz gromacs-2024.4.tar.gz
cd gromacs-2024.4 && mkdir build && cd build
cmake .. -DGMX_GPU=CUDA -DGMX_MPI=ON
make -j$(nproc)
sudo make install
```

### 9.2 AmberTools 安装

```bash
# Conda 安装（免费开源）
conda install -c conda-forge ambertools

# 或从官网下载
# https://ambermd.org/GetAmber.php
```

### 9.3 Python 分析环境

```bash
conda create -n md-analysis python=3.10
conda activate md-analysis
conda install -c conda-forge numpy matplotlib scipy pandas
pip install MDAnalysis MDTraj nglview py3Dmol
pip install plumed  # PLUMED Python 接口
pip install gmx_MMPBSA  # MM/PBSA 计算
```

---

## 十、简明日历：2026 年值得关注的 MD 会议与活动

| 时间 | 活动 | 地点 | 内容 |
|------|------|------|------|
| 3月 | BioSim Course (Strodel Group) | 德国杜塞尔多夫 | GROMACS 实操培训 |
| 4月 | ACS Spring | 美国 | COMP 分会 MD 前沿 |
| 6月 | BioExcel Summer School | 欧洲 | HPC MD 培训 |
| 7月 | PLUMED Masterclass | 在线 | 增强采样系列 |
| 8月 | ACS Fall | 美国 | COMP 分会 |
| 9月 | CECAM School | 欧洲 | 专题 MD 方法 |
| 12月 | GROMACS Workshop | 在线/线下 | 新版本发布 |

---

## 附录：快速参考卡片

### 遇到问题时去哪里问？

| 问题类型 | 最佳去处 |
|---------|---------|
| GROMACS 报错 | GROMACS 邮件列表（最快） |
| AMBER 安装/使用 | AMBER 邮件列表 |
| 增强采样方法 | PLUMED 论坛 |
| 膜蛋白体系构建 | CHARMM-GUI 教程 |
| 一般 MD 理论 | Matter Modeling Stack Exchange |
| PyMOL/VMD 可视化 | 各自的邮件列表 |
| 中文化学问题 | 计算化学公社 |
| 分析方法 | MDAnalysis/MDTraj GitHub Issues |

### 快速获取文献

| 工具 | 用途 |
|------|------|
| [Google Scholar](https://scholar.google.com) | 通用文献搜索 |
| [PubMed](https://pubmed.ncbi.nlm.nih.gov) | 生物医学文献 |
| [DOI.org](https://doi.org) | 解析 DOI 链接 |
| [arXiv](https://arxiv.org) | 预印本（最新进展） |
| [bioRxiv](https://www.biorxiv.org) | 生物学预印本 |

---

## 参考文献

1. Frenkel & Smit, *Understanding Molecular Simulation*, 3rd ed., Elsevier, 2023
2. Hollingsworth & Dror, *Neuron* 99: 1129-1143, 2018
3. Gapsys, Kopec & de Groot, *Curr. Opin. Struct. Biol.* 88: 102887, 2024
4. Abraham et al., *SoftwareX* 1-2: 19-25, 2015
5. Lemkul, *Living J. Comp. Mol. Sci.* 1: 5068, 2018 — GROMACS 教程协议
6. GROMACS 官方教程平台, [tutorials.gromacs.org](https://tutorials.gromacs.org)
7. PLUMED 教程, [plumed-tutorials.org](https://plumed-tutorials.org)
8. MD Tutorials (Justin Lemkul), [mdtutorials.com](http://www.mdtutorials.com)
9. CHARMM-GUI, [charmm-gui.org](https://charmm-gui.org)
10. BioExcel Centre of Excellence, [bioexcel.eu](https://bioexcel.eu)