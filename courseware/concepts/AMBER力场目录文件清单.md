# AMBER 力场目录文件清单（以 `amber99sb.ff` 为例）

> 用途：说明 GROMACS 中一个力场目录包含哪些文件，各自的作用

---

## 一、`.itp` 文件 —— 力场参数与拓扑

| 文件名 | 内容 | 用途 |
|:------|:-----|:-----|
| `forcefield.itp` | 力场入口文件，`#include` 其他所有 itp 文件 | 拓扑文件通过 `#include` 引用它 |
| `ffnonbonded.itp` | **非键参数**：原子类型、LJ 参数、电荷、组合规则 | 定义原子间非键怎么算 |
| `ffbonded.itp` | **成键参数**：键、角、二面角、improper 的类型-参数映射表 | 定义键伸缩、角弯曲、二面角的力常数和平衡值 |
| `ions.itp` | 常见离子的拓扑和参数（Na⁺, K⁺, Cl⁻, Ca²⁺ 等） | 加离子时用到 |
| `spc.itp` | SPC 水模型拓扑 | 水模型选择 |
| `spce.itp` | SPC/E 水模型拓扑 | 水模型选择 |
| `tip3p.itp` | TIP3P 水模型拓扑 | 水模型选择 |
| `tip4p.itp` | TIP4P 水模型拓扑 | 水模型选择 |
| `tip4pew.itp` | TIP4P-Ew 水模型拓扑 | 水模型选择 |
| `tip5p.itp` | TIP5P 水模型拓扑 | 水模型选择 |
| `urea.itp` | 尿素分子拓扑 | 模拟尿素变性时使用 |

---

## 二、`.rtp` 文件 —— 残基拓扑数据库

| 文件名 | 内容 | 用途 |
|:------|:-----|:-----|
| `aminoacids.rtp` | **氨基酸残基拓扑数据库**：标准氨基酸的原子名、键连、电荷、charge groups | `pdb2gmx` 读取此文件构建蛋白质拓扑 |
| `dna.rtp` | DNA 残基拓扑数据库 | `pdb2gmx` 构建 DNA 拓扑 |
| `rna.rtp` | RNA 残基拓扑数据库 | `pdb2gmx` 构建 RNA 拓扑 |

---

## 三、`.hdb` 文件 —— 加氢规则

| 文件名 | 内容 | 用途 |
|:------|:-----|:-----|
| `aminoacids.hdb` | **加氢规则**：各残基添加氢原子的位置和方向 | `pdb2gmx` 加氢时参考 |
| `dna.hdb` | DNA 加氢规则 | `pdb2gmx` 加氢时参考 |
| `rna.hdb` | RNA 加氢规则 | `pdb2gmx` 加氢时参考 |

---

## 四、`.tdb` 文件 —— 末端修饰规则

| 文件名 | 内容 | 用途 |
|:------|:-----|:-----|
| `aminoacids.n.tdb` | **N 端修饰规则**（如 NH₃⁺, ACE 封端） | `pdb2gmx` 处理 N 末端时使用 |
| `aminoacids.c.tdb` | **C 端修饰规则**（如 COO⁻, NME 封端） | `pdb2gmx` 处理 C 末端时使用 |

---

## 五、`.atp .arn .r2b .vsd .doc` 文件 —— 辅助数据库

| 后缀 | 文件名 | 内容 | 用途 |
|:----:|:------|:-----|:-----|
| `.atp` | `atomtypes.atp` | **原子类型列表**：原子名称、质量、元素 | `pdb2gmx` 读取，用于识别原子类型 |
| `.arn` | `aminoacids.arn` | 氨基酸的**原子重命名规则**（PDB 命名 → GROMACS 命名） | `pdb2gmx` 转换 PDB 原子名时使用 |
| `.arn` | `dna.arn` | DNA 原子重命名规则 | `pdb2gmx` 转换 PDB 原子名时使用 |
| `.arn` | `rna.arn` | RNA 原子重命名规则 | `pdb2gmx` 转换 PDB 原子名时使用 |
| `.r2b` | `aminoacids.r2b` | 残基到 building block 的映射 | `pdb2gmx` 内部使用 |
| `.r2b` | `dna.r2b` | DNA 映射 | `pdb2gmx` 内部使用 |
| `.r2b` | `rna.r2b` | RNA 映射 | `pdb2gmx` 内部使用 |
| `.vsd` | `aminoacids.vsd` | **虚拟位点定义**（如 H 的质量重新分配） | 使用虚拟位点加速时用到 |
| `.doc` | `forcefield.doc` | 力场说明文档（第一行是 `pdb2gmx` 交互选择时显示的描述） | 用户选择力场时看到的那段文字 |
| — | `watermodels.dat` | 水模型兼容性说明 | 记录该力场支持哪些水模型 |

---

## 六、核心文件关系图

```
pdb2gmx 读取以下文件来构建蛋白质拓扑：
    ↓
├── forcefield.itp ──── #include → ffnonbonded.itp + ffbonded.itp（力场参数）
├── aminoacids.rtp ──── 残基模板（原子、键连、电荷）
├── aminoacids.hdb ──── 加氢规则
├── aminoacids.n.tdb ── N 端处理
├── aminoacids.c.tdb ── C 端处理
├── atomtypes.atp ───── 原子类型质量
├── aminoacids.arn ──── 原子名映射
├── aminoacids.r2b ──── 残基映射
└── aminoacids.vsd ──── 虚拟位点
```

### 生成的拓扑文件如何引用它们

```
topol.top（由 pdb2gmx 生成）：
  #include "amber99sb.ff/forcefield.itp"     ← 引用力场参数
  #include "amber99sb.ff/tip3p.itp"          ← 引用水模型
  #include "amber99sb.ff/ions.itp"           ← 引用离子参数

  [ moleculetype ]
  ; 这里面的原子列表和键连来自 aminoacids.rtp
  ; 加氢来自 aminoacids.hdb
  ; 末端处理来自 *.n.tdb / *.c.tdb
```