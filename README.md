# Molecular Dynamics Lecture Series 🧬⚛️

> 从第一性原理出发的生物体系经典分子动力学模拟授课材料。

本仓库是一套完整的分子动力学（MD）授课方案，**理论 + 实践**双主线：

- **Lesson 1 理论** —— 从牛顿力学逐步构建到完整 MD 模拟（含纯 Python 教学引擎，旧版归档于 `courseware/legacy_pymdmini/`；新引擎/Web/内容平台见 `duivyengine/`，设计见 `duivyengine/docs/DESIGN.md`）
- **Lesson 2 实践** —— 以蛋白-肽体系为例的 **GROMACS 建模与分析** 实战流程（拓扑/力场配对/EM/NVT/NPT/RMSD/RMSF…）

同时配套丰富的 **授课辅助资料**（概念图解、系综对比、力场说明、工作流图示等幻灯片素材）以及最终的 **授课 PPT/PDF**。

## 🚀 DuIvyEngine v0.1（新：教学原生 MD 引擎 + CLI + Web 实验台）

`duivyengine/` 是本仓库的主线 Python 包：**纯 Python + NumPy 教学原生分子动力学引擎**、命令行 **`die`** 与内容驱动的 **Web 实验台**（FastAPI + Jinja2 + 原生 ES Modules + 本地 Mol* + 实时 Canvas 曲线）。已内置 10 个课程场景（自由粒子 → 非键相互作用 → 键/角/二面角/improper → LJ 流体 NVE/NVT/NPT → 真空水初探）。

```bash
cd duivyengine
pip install -e .           # Web 依赖默认安装，无需 Node 构建

die list                   # 查看内置课程
die run 06_lj_nve          # 命令行运行并归档 run.json / trajectory.pdb / observables.json / run.log
die validate               # 校验内容
die web                    # 启动 Web 实验台（默认 127.0.0.1:8888，自动打开浏览器）
```

Web 实验台包含：Mol* 3D 结构与周期盒子、逐帧轨迹回放、能量分解/温度/压力/盒长/结构量实时曲线、白盒阶段透视（邻表→半踢→漂移→势能/力→恒温/恒压）、参数滑块、暂停/单步/重置/停止、结果归档下载、浅/深主题与响应式布局。

完整使用说明见 [`duivyengine/README.md`](duivyengine/README.md)；设计文档见 [`duivyengine/docs/DESIGN.md`](duivyengine/docs/DESIGN.md)；中文/英文文档见 [`duivyengine/docs_zh/README.md`](duivyengine/docs_zh/README.md) 与 [`duivyengine/docs_en/README.md`](duivyengine/docs_en/README.md)。旧版纯 Python 教学引擎已归档于 `courseware/legacy_pymdmini/`。

## 📦 仓库内容

| 目录 / 文件 | 说明 |
|------|------|
| `duivyengine/` | 新 Python 包项目（DuIvyEngine：教学原生 MD 引擎 + Web 运行时 + 内容框架） |
| `courseware/` | 成品教学资料：概念文档、图示、流程图生成脚本、最终 PPT/PDF、旧版 pymdmini 归档 |
| `courseware/DR经典MD入门.pdf` / `.pptx` | 最终授课幻灯片（发布版） |

## 🧪 旧版 pymdmini — 从第一性原理构建 MD 引擎（已归档）

从一个自由粒子到完整 MD 系综模拟，**每一步只引入一个新概念**。每一个物理公式对应一个独立的函数，学生打开 `.py` 文件就能在源码中找到对应的代码行。

```
分子结构链   1 → 2 → 3 → 4 → 5   单粒子 → 二面角
系综模拟链   6 → 7 → 8           NVE → NVT → NPT
```

| Demo | 物理概念 |
|------|---------|
| 1 | 静止粒子 (F=0 → a=0, v=0) |
| 2 | LJ + Coulomb 非键相互作用 |
| 3 | 键伸缩谐振子 |
| 4 | 水分子键角 (SPC/E) |
| 5a | H₂O₂ 二面角扭转 (proper dihedral) |
| 5b | NH₃ 伞形振动 (improper dihedral) |
| 6 | LJ 流体的 NVE 系综 (PBC + 邻居列表) |
| 7 | LJ 流体的 NVT 系综 (Berendsen 恒温) |
| 8 | LJ 流体的 NPT 系综 (Berendsen 恒压) |

```bash
# 运行模拟
cd courseware/legacy_pymdmini
python3 pymdmini/demo_01_inertia.py

# 可视化轨迹（多帧 PDB）
vmd demo_01.pdb
# 或
pymol demo_01.pdb
```

Demo 1–6 附有 **PyMOL 渲染脚本**（`scripts/render_demoXX.pml`）和 **HUD 叠加脚本**（`overlay_demoXX.py`）（含 5a/5b；Demo 7–8 及真空团簇暂无），Demo 2–6 额外输出 **性质 CSV**，可直接生成授课用 MP4 视频。

详见 [`courseware/legacy_pymdmini/README.md`](courseware/legacy_pymdmini/README.md)。

## 🧬 GROMACS 建模与分析（Lesson 2 实践）

以蛋白-肽（小分子）体系为例的完整 GROMACS 工作流，配套资料见 `courseware/`：

### 建模部分
- **力场与拓扑**：GROMACS 中蛋白质力场与小分子力场（AMBER/CHARMM/OPLS-AA/GROMOS + GAFF/CGenFF…）的配对关系 —— `concepts/GROMACS力场配对关系_蛋白质与小分子.md`
- **蛋白质建模**：从 PDB 文件到 GROMACS 拓扑与坐标 —— `concepts/从化学结构到计算机表示_生物体系建模理论.md`
- **小分子参数化**：量化计算、RESP 电荷拟合、工具链（antechamber/ACPYPE/ORCA/Multiwfn…）
- **AMBER 力场目录清单**：`concepts/AMBER力场目录文件清单.md`
- **能量最小化**：不同 EM 算法对比 —— `concepts/能量最小化算法对比.md`
- **模拟流程**：定义盒子 → 溶剂化 → 加电荷 → EM → NVT → NPT → Production（配 `diagrams/protein_md_workflow.png`）

### 分析部分
- **动态系综分析方法**：RMSD、RMSF、Rg、SASA、氢键/盐桥/PiPi、DCCM/MSM —— `concepts/生物体系分析理论_动态系综分析方法.md`
- **周期性校正 / 收敛性评估 / 相互作用分析 (PLIP)**

## 📖 授课辅助资料

`courseware/` 包含与课程大纲（Lesson 1 + Lesson 2）配套的图文资料：

- **syllabus/** — 授课大纲
- **concepts/** — MD 核心概念文档（力场、系综、哈密顿量、PBC、算法逻辑、GROMACS 建模与分析……）
- **diagrams/** — SVG / PNG 教学图示（MD 历史时间线、流程序列、力场参数化、蛋白质 MD 工作流、系综对比……）
- **generators/** — 生成上述图示的 Python 脚本（可自行修改重新生成）

## 📜 课程大纲覆盖范围

### Lesson 1 — 理论：生物体系经典分子动力学模拟入门

| 模块 | 内容 |
|------|------|
| C1 引言 | MD 历史、用途、局限、常见软件与资源 |
| C2 Part A 牛顿力学视角 | 力→运动→空间拓扑（**DuIvyEngine / 旧版 pymdmini 覆盖此部分**） |
| C2 Part B 哈密顿量与统计力学 | 相空间、维里定理、刘维尔定理、各态遍历假说 |
| C3 工程妥协 | 积分器、截断、邻居列表、恒温恒压、虚拟位点 |
| C4 Part A 生物体系建模 | 蛋白质/核酸/小分子力场参数化 |
| C4 Part B 生物体系分析 | RMSD/RMSF/相互作用/DCCM/MSM |

### Lesson 2 — 实践：GROMACS 建模与基础分析

| 模块 | 内容 |
|------|------|
| C1 建模 | 蛋白-肽体系：PDB → 拓扑/坐标 → 小分子参数化 → 构建复合物 → 盒子/溶剂化 → EM/NVT/NPT → Production |
| C2 分析 | 周期性校正、收敛性评估、RMSD/RMSF/Rg/SASA、相互作用 (PLIP)、DCCM/MSM |

## ⚙️ 依赖

- **引擎**: Python 3 + NumPy（零外部科学计算依赖）
- **可视化**: VMD 或 PyMOL（读取 PDB 轨迹）
- **图示生成**: `courseware/generators/` 中的脚本需要额外安装 Matplotlib / Pillow / cairosvg 等
- **Lesson 2 实践**: 需要 GROMACS（gmx）及对应参数化工具链

## 📄 许可

MIT License
