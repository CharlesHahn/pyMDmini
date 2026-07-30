# Molecular Dynamics Lecture Series 🧬⚛️

> 从第一性原理出发的生物体系经典分子动力学模拟授课材料。

本仓库是一套完整的分子动力学（MD）授课方案，包含一份 **纯 Python MD 教学引擎**（从牛顿力学逐步构建到完整 NPT 模拟），以及配套的 **授课辅助资料**（概念图解、系综对比、力场说明等幻灯片素材）。

## 📦 仓库内容

| 目录 | 说明 |
|------|------|
| `pymdmini/` | 纯 Python + NumPy MD 教学引擎（8 个递进式 Demo） |
| `teaching_materials/` | 授课辅助资料：概念文档、图示、流程图生成脚本 |

### 🧪 pymdmini — MD 教学引擎

从一个自由粒子到完整 MD 系综模拟，**每一步只引入一个新概念**。

```
分子结构链   1 → 2 → 3 → 4 → 5   单粒子 → 二面角
系综模拟链   6 → 7 → 8           NVE → NVT → NPT
```

| Demo | 物理概念 |
|------|---------|
| 1 | 惯性运动 (F=0 → v=const) |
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
cd pymdmini
python3 pymdmini/demo_01_inertia.py

# 可视化轨迹（多帧 PDB）
vmd pymdmini/demo_01.pdb
# 或
pymol pymdmini/demo_01.pdb
```

详见 [`pymdmini/README.md`](pymdmini/README.md)。

### 📖 授课辅助资料

`teaching_materials/` 包含与课程大纲（C1–C4）配套的图文资料：

- **syllabus/** — 授课大纲
- **concepts/** — MD 核心概念文档（力场、系综、哈密顿量、PBC、算法逻辑……）
- **diagrams/** — SVG / PNG 教学图示（MD 历史时间线、流程序列、力场参数化、系综对比……）
- **generators/** — 生成上述图示的 Python 脚本（可自行修改重新生成）

## 📜 课程大纲覆盖范围

| 模块 | 内容 |
|------|------|
| C1 引言 | MD 历史、用途、局限、常见软件与资源 |
| C2 Part A 牛顿力学视角 | 力→运动→空间拓扑（**pymdmini 引擎覆盖此部分**） |
| C2 Part B 哈密顿量与统计力学 | 相空间、维里定理、刘维尔定理、各态遍历假说 |
| C3 工程妥协 | 积分器、截断、邻居列表、恒温恒压、虚拟位点 |
| C4 Part A 生物体系建模 | 蛋白质/核酸/小分子力场参数化 |
| C4 Part B 生物体系分析 | RMSD/RMSF/相互作用/DCCM/MSM |

## ⚙️ 依赖

- **引擎**: Python 3 + NumPy（零外部科学计算依赖）
- **可视化**: VMD 或 PyMOL（读取 PDB 轨迹）
- **图示生成**: `teaching_materials/generators/` 中的脚本需要额外安装 Matplotlib / Pillow / cairosvg 等

## 📄 许可

MIT License
