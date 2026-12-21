# GROMACS 中蛋白质力场与小分子力场的配对关系

> 整理时间：2026-07-23
> 用途：Lesson 2 — 建模部分，小分子拓扑选择
>
> **说明**：在 GROMACS 中模拟蛋白-配体体系时，蛋白质力场和小分子力场必须**属于同一个力场家族**，否则参数不兼容会导致模拟结果不可信。本文档整理配对关系及对应工具。

---

## 一、核心原则：配对必须同属一个力场家族

```
蛋白质力场家族 ───── 小分子力场 ───── 参数化工具
    │                    │                │
AMBER ────────────── GAFF/GAFF2 ─── antechamber + ACPYPE
                                       ORCA + Multiwfn + Sobtop
CHARMM ───────────── CGenFF ─────── CGenFF 服务器 + charmm2gmx
OPLS-AA ──────────── OPLS-AA ────── LigParGen 服务器
GROMOS ───────────── GROMOS ─────── ATB 服务器
```

---

## 二、完整配对表

| 蛋白质力场 | 小分子力场 | 参数化工具 | 说明 |
|:----------:|:----------:|:----------|:-----|
| AMBER 族 | GAFF / GAFF2 | **antechamber + ACPYPE** | 最常用的组合，覆盖绝大多数有机小分子 |
| | | **ORCA + Multiwfn + Sobtop** | 开源方案，RESP 电荷拟合更灵活 |
| CHARMM 族 | CGenFF | **CGenFF 服务器** | CHARMM 官方的小分子力场 |
| OPLS-AA | OPLS-AA | **LigParGen 服务器** | Jorgensen 组开发的 OPLS 小分子参数 |
| OPLS-AA | CGenFF | 需谨慎 | 非官方组合，可能不兼容 |
| CHARMM 族 | GAFF | ❌ 不推荐 | 参数化哲学不同，不兼容 |
| AMBER 族 | CGenFF | ❌ 不推荐 | 同上 |
| GROMOS | GROMOS (ATB) | **ATB 服务器** | GROMOS 联合原子小分子参数 |
| 任意 | OpenFF (Sage) | **openff-toolkit** | 新兴的通用小分子力场，需验证兼容性 |

---

## 三、各配对详述

### 3.1 AMBER 蛋白质 + GAFF 小分子（最常用）

| 项目 | 内容 |
|:----|:-----|
| **蛋白质力场** | AMBER ff14SB / ff19SB / ff99SB-ILDN / AMBER03 等 |
| **小分子力场** | GAFF（General AMBER Force Field）或 GAFF2 |
| **电荷模型** | RESP（两阶段拟合）或 AM1-BCC |
| **工具链** | `antechamber` → `parmchk2` → `ACPYPE` → `.itp` |
| **GROMACS 命令示例** | `acpype -i ligand.mol2 -n 0 -o gmx` |
| **特点** | 覆盖最广的有机化学空间，**生物分子模拟的首选** |
| **文献** | Wang et al., *J. Comput. Chem.* 25: 1157-1174, 2004 |

### 3.2 CHARMM 蛋白质 + CGenFF 小分子

| 项目 | 内容 |
|:----|:-----|
| **蛋白质力场** | CHARMM36m / CHARMM27 / CHARMM22 |
| **小分子力场** | CGenFF（CHARMM General Force Field） |
| **电荷模型** | 类似 RESP 的两阶段拟合 |
| **工具链** | CGenFF 服务器（[cgenff.com](https://cgenff.com)）→ `charmm2gmx` |
| **特点** | 与 CHARMM 力场完美兼容，膜蛋白模拟常用 |
| **文献** | Vanommeslaeghe et al., *J. Comput. Chem.* 31: 671-690, 2010 |

### 3.3 OPLS-AA 蛋白质 + OPLS-AA 小分子

| 项目 | 内容 |
|:----|:-----|
| **蛋白质力场** | OPLS-AA/L |
| **小分子力场** | OPLS-AA（同一套参数体系） |
| **电荷模型** | OPLS 自定义电荷 |
| **工具链** | LigParGen 服务器（[ligpargen.com](http://ligpargen.com)） |
| **特点** | 小分子和蛋白质使用同一套参数化方案，自洽性好 |
| **文献** | Dodda et al., *Nucleic Acids Res.* 45: W331-W336, 2017 |

---

## 四、GROMACS 中如何实现配对

### 4.1 AMBER + GAFF 配对的典型流程

```
protein.pdb                              ligand.mol2
    │                                         │
    ▼                                         ▼
gmx pdb2gmx -ff amber14sb              antechamber -i ligand.mol2 -fi mol2
    │                                         -o ligand_bcc.mol2 -c bcc
    ▼                                         │
conf.gro + topol.top                          ▼
    │                                    parmchk2 -i ligand_bcc.mol2 -f mol2
    │                                         -o ligand.frcmod
    │                                         │
    │                                         ▼
    │                                    acpype -i ligand_bcc.mol2 -n 0 -o gmx
    │                                         │
    │                                         ▼
    │                                    ligand.itp + ligand.gro
    │                                         │
    └──────────────────┬──────────────────────┘
                       ▼
          在 topol.top 中添加：
          #include "ligand.itp"
          [ molecules ]
          Protein        1
          LIG            1
```

### 4.2 关键：`topol.top` 文件中的 include 顺序

```
; 1. 首先包含蛋白质力场参数
#include "amber14sb.ff/forcefield.itp"

; 2. 然后包含小分子力场参数（GAFF）
#include "amber14sb.ff/ffbonded.itp"

; 3. 最后包含小分子拓扑
#include "ligand.itp"

[ system ]
Protein-Ligand Complex

[ molecules ]
Protein    1
LIG        1
```

> **注意**：GAFF（`gaff.dat`）和 AMBER 蛋白质力场共享底层的非键参数组合规则（几何平均），因此可以混用。

---

## 五、错误配对案例分析

| ❌ 错误配对 | 问题 |
|:----------|:-----|
| AMBER 蛋白质 + CGenFF 小分子 | 组合规则不同（AMBER 用几何平均，CHARMM 用算术平均），LJ 参数不匹配 |
| CHARMM 蛋白质 + GAFF 小分子 | 同上，反向不兼容 |
| 任意 + 不指定力场 | 系统能量不自洽，模拟结果不可靠 |

### 为什么不能混用？

```
       AMBER 族：σ_ij = (σ_i × σ_ij)^(1/2)  （几何平均组合规则）
     CHARMM 族：σ_ij = (σ_i + σ_ij)/2        （算术平均组合规则）
     
     如果混用，同一个 σ_i 在不同组合规则下产生不同的 σ_ij，
     导致 LJ 势能计算不一致，体系能量错误。
```

---

## 六、补充：GROMACS 原生支持的力场列表

```
GROMACS 内置的力场目录（位于 share/gromacs/top/）：
├── amber03.ff/
├── amber94.ff/
├── amber96.ff/
├── amber99.ff/
├── amber99sb.ff/
├── amber99sb-ildn.ff/
├── amber14sb.ff/
├── amber19sb.ff/
├── charmm27.ff/
├── charmm36.ff/
├── gromos43a1.ff/
├── gromos43a2.ff/
├── gromos45a3.ff/
├── gromos53a5.ff/
├── gromos53a6.ff/
├── gromos54a7.ff/
└── opls-aa.ff/
```

---

## 七、总结

| 你要模拟的体系 | 蛋白质力场 | 小分子力场 | 工具 |
|:-------------|:---------:|:---------:|:----|
| 蛋白-药物 | AMBER ff14SB | GAFF/GAFF2 | ACPYPE |
| | | | ORCA + Multiwfn + Sobtop |
| 膜蛋白-小分子 | CHARMM36m | CGenFF | CGenFF 服务器 |
| 通用有机体系 | OPLS-AA | OPLS-AA | LigParGen |
| 联合原子体系 | GROMOS 54A7 | GROMOS | ATB 服务器 |

**一条黄金法则**：**力场选型一旦确定，所有组分必须使用同一力场家族**。