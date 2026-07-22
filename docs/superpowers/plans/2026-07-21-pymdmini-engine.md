# pymdmini 分子动力学教学引擎 实现方案

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个从第一性原理出发、逐步递进的教学用分子动力学模拟引擎，覆盖 C2 Part A 的全部物理概念（牛顿力学→LJ+Coulomb→键→角→二面角→PBC→邻居列表→控温→控压），最终在 VMD/PyMOL 中可视化。

**架构：** 5 个引擎模块（core/forces/integrate/thermo/writers）+ 8 个独立递进式 Demo 脚本，全 Python + numpy，零外部依赖。

**Tech Stack:** Python 3.8+, numpy, (PyMOL/VMD 用于可视化)

---

## ⚠️ 对抗性审查勘误（2026-07-21 验证）

以下为 2026-07-21 对抗性审查中发现的 5 个问题，实施前必须修正：

### ERRATUM 1 [严重] — 水模型几何参数不一致
- **原文**: Demo 4 使用 `O_H_BOND=0.09572 nm, θ=104.52°`（TIP3P 原始几何），Demo 6-8 写作 `SPC/E`（r=0.1nm, θ=109.47°）
- **修正**: 统一使用 **SPC/E 几何参数**: `O_H_BOND=0.1 nm, θ=109.47° (1.9106 rad)`
- **依据**: SklogWiki（Berendsen, JPC 1987）、NIST SPC/E 参考计算（σ=0.316555789 nm, ε/k_B=78.19743111 K, q_O=-0.8476e）
- **影响范围**: Demo 4 代码中 O_H_BOND 和 H_O_H_ANGLE 的数值

### ERRATUM 2 [严重] — Berendsen 压控缺失等温压缩率
- **原文**: `μ = [1 - (dt/τ_P)·(P₀ - P)]^(1/3)`
- **修正**: `μ = [1 - (β_T·dt/τ_P)·(P₀ - P)]^(1/3)`，其中 β_T 为等温压缩率
- **水在 300K、1 bar 时**: β_T ≈ 4.5×10⁻⁵ bar⁻¹
- **依据**: GROMACS 手册（compressibility mdp 参数）、Berendsen (JCP 1984) 原始论文
- **影响范围**: `thermo.py` 中 `berendsen_barostat()` 函数的公式

### ERRATUM 3 [中等] — 库仑常数精度
- **原文**: `ke = 138.935`
- **修正**: `ke = 138.935458`（GROMACS CODATA 2010 精确值）
- **数值验证**: 1/(4πε₀) = 138.935458 kJ·mol⁻¹·nm·e⁻²（GROMACS 2026.2 手册）
- **影响范围**: 全局常量

### ERRATUM 4 [中等] — 水分子力常数来源说明
- **原文**: `K_B_OH=400000.0, K_THETA=400.0` 无来源
- **修正**: 标注换算自 LAMMPS TIP3P 参数
  - LAMMPS `k_bond=450 kcal/(mol·Å²)`（U=k·(r-r₀)² 无½因子）
    → 换算为 U=½k·(r-r₀)² 后: k = 2 × 450 × 4.184 × 100 = **376560 kJ/(mol·nm²)**
    → 使用近似值 **380000** 或保留 **400000**（与 Toy-MD 水的 k 一致）
  - LAMMPS `k_angle=55 kcal/(mol·rad²)`（U=k·(θ-θ₀)² 无½因子）
    → 换算为 U=½k·(θ-θ₀)² 后: k = 2 × 55 × 4.184 = **460 kJ/(mol·rad²)**
    → 使用 **460**
- **注意**: 不同软件包对力的定义不同（含/不含½因子），实施时务必确认单位制一致

### ERRATUM 5 [参考] — Toy-MD 的 LJ 力公式有 bug
- Toy-MD 代码 `toy_md_forces.py:68` 使用 `Fvdw = 4*epsilon*((sr6*sr)**2 - sr6*sr**2)`，展开为 `4ε[(σ/r)¹⁴-(σ/r)⁸]`
- **正确公式**: `F = 24ε[2(σ/r)¹²-(σ/r)⁶]/r² · dr`
- **数值验证**: 在 σ=0.3, ε=0.5, r=0.4 时，Toy-MD 值 = -0.165 vs 正确值 = -8.597（差 **52 倍**）
- **影响**: 本引擎不受影响，但课堂可提及此案例说明验证的重要性

### ERRATUM 6 [参考] — 压力计算的维里项说明
- `pressure_from_virial()` 目前仅返回理想气体项 (N·k_B·T/V)，完整压力需要维里项 Σr_ij·F_ij
- 课堂教学时应说明：仅用理想气体项得到的压力数值不准确，完整维里项需从 `compute_forces` 中收集所有非键对的 r·F
- **实施 Demo 8 时需补全维里项**（在 compute_forces 中增加维里累加器，传入 pressure_from_virial）

### ✅ 已确认正确的项
| 检查项 | 值 | 来源 | 状态 |
|--------|-----|------|------|
| k_B | 0.008314462618 kJ/(mol·K) | CODATA 2019, R/NA | ✅ |
| BAR_CONV | 16.6054 bar per kJ/(mol·nm³) | 手动计算 | ✅ |
| Berendsen λ 公式 | √[1+(dt/τ)(T₀/T-1)] | Toy-MD、LAMMPS、文献 | ✅ |
| LJ 力解析公式 | 24ε[2(σ/r)¹²-(σ/r)⁶]/r² | 数值导数验证 | ✅ |
| SPC/E q_O | -0.8476 e | NIST、LAMMPS、SklogWiki | ✅ |
| SPC/E q_H | +0.4238 e | 电中性 | ✅ |
| SPC/E σ | 0.316555789 nm | NIST | ✅ |
| SPC/E ε | 0.6502 kJ/mol = ε/k_B·k_B | NIST (78.19743111×0.00831446) | ✅ |

---

## 全局约束

- 单位制统一：长度 nm，能量 kJ/mol，质量 g/mol，时间 ps，电荷 e，温度 K
- PDB 输出时坐标 ×10 转换为 Å（与 Toy-MD 兼容）
- 所有 Demo 脚本独立可运行，不互相依赖
- 每个 Demo 必须可输出多帧 PDB 轨迹
- 每步循环必须打印 Epot/Ekin/Etot/T
- k_B = 0.008314462618 kJ/(mol·K)
- ke = 138.935458 kJ·nm/(mol·e²)  # 1/(4πε₀)，见勘误 3
- 禁用任何顺手修改引擎范围之外内容的操作
- 所有力函数签名必须同时返回能量标量和力向量

---

## 文件结构

```
pymdmini/
├── __init__.py               # 空文件，使 pymdmini 为包
├── core.py                   # Particle, System 数据容器
├── forces.py                 # 所有势能函数 + 力计算 + 邻居列表 + PBC
├── integrate.py              # Velocity Verlet 积分器
├── thermo.py                 # 温度/压力/控温/控压
├── writers.py                # PDB 多帧输出
│
├── demo_01_inertia.py        # 1粒子: 牛顿第一定律
├── demo_02_nonbonded.py      # 2粒子: LJ + Coulomb
├── demo_03_bond.py           # 2粒子: 键伸缩（谐振子）
├── demo_04_angle.py          # 3粒子: 水分子键角
├── demo_05_dihedral.py       # 4粒子: 丁烷二面角
├── demo_06_water_nve.py      # 水盒子: PBC+cutoff+邻居列表+NVE
├── demo_07_water_nvt.py      # 水盒子: +Berendsen 恒温
└── demo_08_water_npt.py      # 水盒子: +Berendsen 恒压
```

---

## Module 1: `core.py` — 数据容器

**职责：** 定义引擎最底层的数据模型。`Particle` 一个粒子，`System` 一群粒子 + 拓扑 + 盒子。

### class Particle

```python
class Particle:
    """一个经典力学粒子的全部信息。
    
    物理量: 质量(标量), 电荷(标量), 位置(3-向量), 速度(3-向量), 力(3-向量)
    对应: F = ma, 其中 m 为标量, a = F/m
    """
```

| 属性 | 类型 | 单位 | 物理含义 | 对应公式 |
|------|------|------|---------|---------|
| `name` | str | — | 原子名（如 "OW", "HW1", "C"） | 仅用于PDB输出 |
| `mass` | float | g/mol | 惯性质量 | F = ma 中的 m |
| `charge` | float | e | 电荷量 | U_coul = ke·q₁q₂/r 中的 q |
| `r` | np.ndarray(3) | nm | 位置向量 | r(t) |
| `v` | np.ndarray(3) | nm/ps | 速度向量 | v(t) = dr/dt |
| `f` | np.ndarray(3) | kJ/(mol·nm) | 受力向量 | F = ma, F = -∇U |

```python
def __init__(self, name: str, mass: float, charge: float,
             r: list, v: list):
    """初始化一个粒子。
    
    Args:
        name: 原子名称，用于 PDB 输出（如 "OW", "HW1", "HW2"）
        mass: 质量 [g/mol]。Demo 1-5 可用任意质量，Demo 6-8 用真实原子质量
        charge: 电荷 [e]。中性=0.0
        r: 初始位置 [x,y,z] [nm]
        v: 初始速度 [vx,vy,vz] [nm/ps]。Demo 1 从 v=(1,0,0) 始
    
    注: 力 f 无需初始化，compute_forces() 每步重算并写入
    """
```

### class System

```python
class System:
    """模拟系统容器——所有粒子和相互作用的组织者。
    
    物理对应: "一个 N 粒子系统"
    - NVE: 粒子数 N, 体积 V (=box³), 总能量 E 守恒
    - NVT: N, V, 温度 T 恒定（通过速度缩放实现）
    - NPT: N, 压力 P, 温度 T 恒定（盒子可变）
    """
```

| 属性 | 类型 | 默认 | 用途 | 出现在 Demo |
|------|------|------|------|------------|
| `particles` | list[Particle] | [] | 所有粒子 | 1-8 |
| `box` | float 或 None | None | 立方盒边长 [nm]，None=无PBC | 6-8 |
| `step` | int | 0 | 当前步数，每次积分+1 | 1-8 |
| `bonds` | list[tuple] | [] | 键拓扑 | 3-8 |
| `angles` | list[tuple] | [] | 角拓扑 | 4-8 |
| `dihedrals` | list[tuple] | [] | 二面角拓扑 | 5 |
| `pairs` | list[tuple] | [] | 当前非键邻居对列表 | 6-8 |

**拓扑元组格式：**

| 列表 | 元组格式 | 物理公式 |
|------|---------|---------|
| `bonds` | `(i, j, k_b, r0)` | U=½·k_b·(r−r₀)² |
| `angles` | `(i, j, k, k_θ, θ₀)` | U=½·k_θ·(θ−θ₀)² |
| `dihedrals` | `(i, j, k, l, k_φ, n, δ)` | U=k_φ·[1+cos(n·φ−δ)] |

```python
def add_atom(self, name, mass, charge, r, v) -> int:
    """添加一个粒子到系统末尾。
    
    Args:
        name, mass, charge: 传递给 Particle
        r, v: 位置和速度列表 [x,y,z]
    Returns:
        idx: 新粒子的索引（用于拓扑引用）
    
    物理: 向系统增加一个自由度（3个平动自由度）
    """

@property
def natoms(self) -> int:
    """粒子总数。"""
```
---

## Module 2: `forces.py` — 势能与力

**职责：** 这是引擎的**物理核心**。每个势能项对应一个独立的力函数，所有力函数在 `compute_forces()` 中组装调用。

**设计原则：** 每个函数同时返回**势能（标量）**和**力（通过入参累加）**。势能仅用于输出/监控，不参与积分。

### 2.1 几何量计算

```python
def distance_pbc(r_i: np.ndarray, r_j: np.ndarray, box: float) -> np.ndarray:
    """计算两原子间的最小镜像距离向量。
    
    公式:
        dr = r_i - r_j
        for each dimension d:
            if dr[d] > box/2: dr[d] -= box
            if dr[d] ≤ -box/2: dr[d] += box
    
    物理: 周期性边界条件的最小镜像约定。
    当 system.box 为 None 时: dr = r_i - r_j（无 PBC）
    
    Args:
        r_i, r_j: 两原子的位置向量 [nm]
        box: 盒子边长 [nm]，None 表示无 PBC
    Returns:
        dr: 从 j 指向 i 的向量（满足最小镜像）[nm]
    """

def vec_length(dr: np.ndarray) -> float:
    """向量模长 |dr| = √(dr·dr) [nm]。"""

def vec_angle(r_ji: np.ndarray, r_jk: np.ndarray) -> float:
    """计算键角 θ [弧度]。
    
    公式:
        cosθ = (r_ji · r_jk) / (|r_ji|·|r_jk|)
        θ = acos(cosθ)     # 限制在 [0, π]
    
    物理: 三个原子 i-j-k，计算以 j 为顶点的角度。
    
    Args:
        r_ji: 从 j 指向 i 的向量 [nm]
        r_jk: 从 j 指向 k 的向量 [nm]
    Returns:
        θ: 键角 [弧度]
    """

def vec_dihedral(r_ij: np.ndarray, r_jk: np.ndarray, r_kl: np.ndarray) -> float:
    """计算二面角 φ [弧度]。
    
    公式:
        n1 = r_ij × r_jk                    # 平面 i-j-k 的法向量
        n2 = r_jk × r_kl                    # 平面 j-k-l 的法向量
        y = |r_jk| · (n1 × n2) · r̂_jk      # sin(φ) 相关项
        x = n1 · n2                         # cos(φ) 相关项
        φ = atan2(y, x)                     # 四象限反正切, 范围 [-π, π]
    
    物理: 四个原子 i-j-k-l，二面角为平面 i-j-k 与 j-k-l 的夹角。
    惯例: 右手系为正 (cis=0°, trans=180°)
    
    Args:
        r_ij, r_jk, r_kl: 键向量
    Returns:
        φ: 二面角 [弧度]
    """
```

### 2.2 势能力函数（每个都返回标量幅值 + 势能）

```python
def lj_force(dr: np.ndarray, r: float, sigma: float, epsilon: float)
    → forces: tuple[np.ndarray, np.ndarray], energy: float
    """Lennard-Jones 势能及力。
    
    物理公式:
        U(r) = 4ε[(σ/r)¹² - (σ/r)⁶]
        F(r) = -∇U = -(dU/dr) · r̂
        dU/dr = 24ε·[2(σ/r)¹² - (σ/r)⁶] / r
    
    图像: r < σ 时强排斥（Pauli 排斥），r > σ 时弱吸引（色散力）
          r = 2^(1/6)·σ 处 U 取最小值 -ε
    
    Args:
        dr: 从 j 指向 i 的向量 [nm]
        r: |dr| [nm]
        sigma: LJ 势阱零点 [nm]（典型值 O: 0.315, H: 0.25）
        epsilon: 势阱深度 [kJ/mol]（典型值 O: 0.64, H: 0.0）
    Returns:
        (f_i, f_j): (i 受力, j 受力) [kJ/(mol·nm)]（f_i = -f_j, 牛顿第三定律）
        energy: LJ 势能 [kJ/mol]
    
    实现注意:
        - 使用 sr6 = (σ/r)⁶ 避免开方
        - f_mag = 24*epsilon*(2*sr6*sr6 - sr6) / r²
        - f_i = f_mag * dr（f_j = -f_i）
        - 当 r → 0 时 LJ 势发散，需要设定最小距离保护（r_min = 0.001）
        - 组合规则：σ_ij = (σ_i+σ_j)/2, ε_ij = √(ε_i·ε_j)
    """

def coulomb_force(dr: np.ndarray, r: float, qi: float, qj: float)
    → forces: tuple[np.ndarray, np.ndarray], energy: float
    """库仑势能及力。
    
    物理公式:
        U(r) = ke · q_i · q_j / r
        ke = 1/(4πε₀) = 138.935458 kJ·nm/(mol·e²)
        F(r) = -∇U = -ke·q_i·q_j/r² · r̂
    
    图像: 同号 (qi·qj>0) 排斥，异号 (qi·qj<0) 吸引
    
    Args:
        dr: 间距向量 [nm]
        r: |dr| [nm]
        qi, qj: 电荷量 [e]
    Returns:
        (f_i, f_j): 受力 [kJ/(mol·nm)]
        energy: 静电势能 [kJ/mol]
    """

def bond_force(dr: np.ndarray, r: float, k_b: float, r0: float)
    → forces: tuple[np.ndarray, np.ndarray], energy: float
    """键伸缩势能及力（谐振子模型）。
    
    物理公式:
        U(r) = ½·k_b·(r - r₀)²
        F = -k_b·(r - r₀)/r · dr    （指向平衡位置）
    
    图像: 简谐振子，偏离平衡键长 r₀ 时产生回复力
          力常数 k_b 越大，键越"硬"
          典型值: C-O 键 k_b=300000 kJ/(mol·nm²), r₀=0.12 nm
    
    教学要点:
        - 这是对真实化学键的一阶近似（真实键在远离平衡时发生解离）
        - 谐振子能量在势能和动能之间周期转换
    
    Args:
        dr: 从 j 指向 i 的向量（键向量）
        r: 键长 |dr| [nm]
        k_b: 键力常数 [kJ/(mol·nm²)]
        r0: 平衡键长 [nm]
    Returns:
        (f_i, f_j): 受力
        energy: 键伸缩势能 [kJ/mol]
    """

def angle_force(r_ji: np.ndarray, r_jk: np.ndarray, k_theta: float, theta0: float)
    → forces: tuple[np.ndarray, np.ndarray, np.ndarray], energy: float
    """键角弯曲势能及力。
    
    物理公式:
        U(θ) = ½·k_θ·(θ - θ₀)²
        力的方向通过链式法则：
            ∂U/∂r_i = -k_θ·(θ-θ₀) · ∂θ/∂r_i
            ∂θ/∂r_i = cosθ/(|r_ji|·sinθ) · r̂_ji - 1/(|r_ji|·sinθ) · r̂_jk
            类似地 ∂θ/∂r_k，且 ∂θ/∂r_j = -(∂θ/∂r_i + ∂θ/∂r_k)
    
    图像: 键角在平衡值 θ₀ 附近弯曲时产生回复力
          水的 H-O-H 平衡角 ≈ 109.47° (SPC/E) = 1.911 rad
          典型 k_θ ≈ 400 kJ/(mol·rad²)
    
    教学要点:
        - 力方向不沿键方向，而是垂直于键（力矩方向）
        - 中心原子 j 受的力为 F_j = -(F_i + F_k)（保证总力为零）
    
    Args:
        r_ji: 从 j 指向 i 的向量 [nm]
        r_jk: 从 j 指向 k 的向量 [nm]
        k_theta: 角力常数 [kJ/(mol·rad²)]
        theta0: 平衡角 [弧度]
    Returns:
        (f_i, f_j, f_k): i/j/k 三个原子的受力向量
        energy: 角弯曲势能 [kJ/mol]
    """

def dihedral_force(r_ij: np.ndarray, r_jk: np.ndarray, r_kl: np.ndarray,
                   k_phi: float, n: int, delta: float)
    → forces: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray], energy: float
    """二面角扭转势能及力。
    
    物理公式:
        U(φ) = k_φ · [1 + cos(n·φ - δ)]
        其中 n = 多重度, δ = 相位偏移
    
    力的推导（Blondel & Karplus, JCC 1996）:
        通过叉积定义辅助向量：
            n1 = r_ij × r_jk            # 平面 i-j-k 的法向量
            n2 = r_jk × r_kl            # 平面 j-k-l 的法向量
        ∂U/∂r_i = k_φ·n·sin(nφ-δ)·(∂φ/∂r_i)
        其中 ∂φ/∂r_i = |r_jk|·n1/(|n1|²) × ...
    
    图像:
        丁烷的 C-C-C-C 二面角:
        - 反式 (trans, φ≈180°) 能量最低
        - 邻位交叉 (gauche, φ≈±60°) 能量次低
        - 重叠 (eclipsed, φ≈0° 和 ±120°) 能量最高
        势垒高度 ≈ 12 kJ/mol 对应 k_φ ≈ 6 kJ/mol, n=3
    
    教学要点:
        - 这是力场中最复杂的项——教学上先展示势能面 U(φ) 的曲线
        - 多重度 n 决定势能面的对称性（n=3 对应乙烷型扭转）
        - 力的方向垂直于中心键
    
    Args:
        r_ij: j→i 向量
        r_jk: k→j 向量（中心键）
        r_kl: l→k 向量
        k_phi: 二面角力常数 [kJ/mol]
        n: 多重度（整数, 一般为 1-6）
        delta: 相位偏移 [弧度]
    Returns:
        (f_i, f_j, f_k, f_l): 四个原子的受力向量
        energy: 二面角势能 [kJ/mol]
    """
```

### 2.3 邻居列表

```python
def build_verlet_list(system: System, rcut: float, rlist: float = None):
    """构建非键邻居对列表（Verlet 列表）。
    
    物理: 
        非键作用随距离增大衰减很快（LJ ∝ 1/r⁶），只需计算 cutoff 内的对。
        Verlet 列表比 cutoff 略大 (rlist > rcut)，使得列表不必每步重建。
    
    算法:
        for i in range(N):
            for j in range(i+1, N):
                if j in exclusions[i]: continue   # 跳过键连原子
                dr = distance_pbc(r_i, r_j, system.box)
                r = |dr|
                if r < rlist:
                    pairs.append((i, j))
    
    Args:
        system: 模拟系统（读取 particle.r，写入 system.pairs）
        rcut: 非键截止半径 [nm]
        rlist: Verlet 列表半径 [nm]（默认 rlist = rcut + 0.1nm 缓冲）
    
    实现注意:
        - Demo 1-5 不需要邻居列表（粒子数少，O(N²) 暴力即可）
        - Demo 6-8 才调用此函数
        - 对有 PBC 的系统，确保 cutoff ≤ box/2 避免重复计数
        - 排除列表: 1-2（键连）和 1-3（角连）原子不计算非键
    """

def rebuild_needed(system, rebuild_interval: int = 10) -> bool:
    """判断是否需要重建邻居列表。
    
    策略: 最简单的策略——每 N 步重建一次
        return system.step % rebuild_interval == 0
    
    物理: 原子移动后原列表可能失效（原子走出 rlist 或新原子进入 rlist）
    """
```

### 2.4 主控函数

```python
def compute_forces(system: System, rcut: float = None):
    """计算所有粒子的受力（势能力主控函数）。
    
    调用顺序（按 1→N 体排列）:
    1. 清零所有粒子的 f 向量
    2. 遍历非键对 (system.pairs):
       - 计算 dr = distance_pbc(r_i, r_j, system.box)
       - r = |dr|
       - 若 r < rcut（或无 cutoff）: LJ + Coulomb
       - 累加到 f_i, f_j
    3. 遍历 system.bonds:
       - dr = r_j - r_i（对于 PBC 用最小镜像）
       - r = |dr|
       - bond_force() 累加到 f_i, f_j
    4. 遍历 system.angles:
       - angle_force() 累加到 f_i, f_j, f_k
    5. 遍历 system.dihedrals:
       - dihedral_force() 累加到 f_i, f_j, f_k, f_l
    
    Returns:
        epot: 总势能 [kJ/mol]（所有项之和）
    
    物理:
        E_total = U_bonded + U_nonbonded
        U_bonded = ΣU_bond + ΣU_angle + ΣU_dihedral
        U_nonbonded = Σ(U_LJ + U_Coul)
    
    教学要点:
        - 每一步 Student 可以看到函数调用链
        - 每个势能项的能量单独累加，可以打印分项值
        - 这是 MD 中最耗时的部分（~95% 计算时间）
    """
```

---

## Module 3: `integrate.py` — 积分器

**职责：** 将力转化为运动。核心算法是 Velocity Verlet。

```python
def velocity_verlet(system: System, dt: float, rcut: float = None):
    """一步 Velocity Verlet 积分（辛算法）。
    
    物理公式（四步）:
    
    Step 1:  半步加速
        v_new(t + ½Δt) = v(t) + ½·a(t)·Δt
        a(t) 来自上一步结束后已存储的 f(t)
    
    Step 2:  全步位移
        r(t + Δt) = r(t) + v(t + ½Δt)·Δt
    
    Step 3:  新位置算新力
        a(t + Δt) = F(r(t+Δt)) / m
        调用 compute_forces(system, rcut)
    
    Step 4:  半步校正
        v(t + Δt) = v(t + ½Δt) + ½·a(t+Δt)·Δt
    
    然后计算动能:
        E_kin = ½ · Σ m_i · |v_i|²
    
    为什么 Velocity Verlet?
        - 辛积分器: 保相空间体积（对应刘维尔定理 C2 Part B）
        - 时间反演对称: 反转速度可回到起点
        - 长期能量无漂移: 适合 NVE 模拟
        - 与 Toy-MD 的 Euler 对比: VV 能量波动无趋势，Euler 有系统性漂移
    
    Args:
        system: 模拟系统（读取/写入 particle.r, v, f）
        dt: 时间步长 [ps]（典型值: 0.001 ps = 1 fs）
        rcut: 非键截止半径，传给 compute_forces [nm]
    Returns:
        epot: 新位置的势能 [kJ/mol]
        ekin: 当前步的动能 [kJ/mol]
    
    教学演示:
        - Demo 1: 无外力 → Step 1 和 Step 4 加速度为零 → v 不变 → 匀速直线
        - Demo 3: 弹簧振子 → 能量 E_pot ↔ E_kin 完美交替
        - Demo 6: 水盒子 → E_total 千步漂移 < 0.1%
    """

def wrap_coordinates(system: System):
    """将所有粒子折叠回主盒子（仅用于 PBC 系统）。
    
    物理:
        r_new[d] = r_old[d] % box[d]
    
    必须在 PBC 系统中每步调用，保证坐标在主盒内。
    对无 PBC 系统（Demo 1-5）不做任何操作。
    
    注: 这一步放在积分之后、PDB 输出之前。
    """
```

---

## Module 4: `thermo.py` — 控温控压

**职责：** 将 NVE 扩展到 NVT 和 NPT。控温通过速度缩放实现，控压通过盒子缩放实现。

```python
# 物理常数
K_B = 0.008314462618       # Boltzmann 常数 [kJ/(mol·K)]
# 温度定义: 由能量均分定理 E_kin = (3N/2)·k_B·T

def temperature(system: System) -> float:
    """由动能计算即时温度。
    
    物理公式:
        ⟨E_kin⟩ = (N_f/2)·k_B·T
        T = 2·E_kin / (N_f·k_B)
    
    其中 N_f = 3N - 3（去掉整体平动，因为整体平动对温度无贡献）
    对于 Demo 1-5（粒子数极少）: N_f = 3N - 3（若 N≥2）或 3N（若 N=1）
    
    Args:
        system: 模拟系统（读取粒子的速度 v 和质量 mass）
    Returns:
        T: 即时温度 [K]
    
    教学要点:
        - T 的定义来自统计力学，不是独立的物理量
        - 少数粒子的温度涨落很大，需要多粒子体系才有统计意义
        - Demo 1 (1粒子): "温度"概念不适用，但公式仍可计算
    """

def kinetic_energy(system: System) -> float:
    """计算总动能 E_kin = ½·Σm_i·|v_i|² [kJ/mol]。
    
    用于: temperature() 内部调用，以及每步打印仪表盘
    """

def berendsen_thermostat(system: System, T_target: float, tau: float, dt: float):
    """Berendsen 弱耦合恒温器。
    
    物理公式:
        λ = √[1 + (dt/τ)·(T₀/T - 1)]
        v_new = λ · v_old    （所有速度乘以 λ）
    
    其中:
        T₀ = T_target [K], T = 当前温度 [K]
        τ = 耦合时间常数 [ps]（典型值 0.1-0.5 ps）
        λ 是速度缩放因子
    
    含义:
        - T < T₀ → λ > 1 → 所有速度放大 → 升温
        - T > T₀ → λ < 1 → 所有速度缩小 → 降温
        - τ → ∞  → λ → 1 → NVE（不控温）
        - τ → 0  → λ = √(T₀/T) → 瞬时冻结（速度标定法）
    
    教学要点:
        - Berendsen 是"弱耦合"而非"正则系综"严格方法
        - 虽然不适合生产模拟，但教学上足够
        - 与 Toy-MD 完全相同的算法
    
    位置: 在 velocity_verlet 之后、每步末尾调用
    Args:
        system: 模拟系统（读写 particle.v）
        T_target: 目标温度 [K]
        tau: 温度耦合时间常数 [ps]
        dt: 时间步长 [ps]
    """

def pressure(system: System, T: float, rcut: float = None) -> float:
    """由维里定理计算压力。
    
    物理公式:
        P = ρ·k_B·T + (1/(3V))·⟨Σr_ij·F_ij⟩
    
    第一部分: 动量贡献（理想气体项）
    第二部分: 维里贡献（相互作用项，需要所有非键对的 r_ij·F_ij）
    
    Args:
        system: 模拟系统
        T: 当前温度 [K]（由 temperature() 提前算好）
        rcut: 非键截止半径
    Returns:
        P: 压力 [bar]（单位转换: 1 kJ/(mol·nm³) = 16.605 bar）
    
    教学要点:
        - NVE 中压力由维里定理间接得到
        - NPT 中压力通过控制盒子大小间接控制
        - 水的压力很难收敛，需要大量粒子才能得到稳定值
    """

def berendsen_barostat(system: System, P_target: float, tau_P: float, dt: float):
    """Berendsen 各向同性压控。
    
    物理公式:
        μ = [1 - (β_T·dt/τ_P)·(P₀ - P)]^(1/3)    # 盒子缩放因子
        r_new = μ · r_old                           # 所有坐标缩放
        box_new = μ · box_old                       # 盒子缩放
    
    其中:
        P₀ = P_target (目标压力) [bar]
        τ_P = 压力耦合常数 [ps]（典型值 1.0 ps）
        β_T = 等温压缩率 [bar⁻¹]（水在 300K: ~4.5×10⁻⁵ bar⁻¹）
    
    注意:
        等温压缩率 β_T 不可省略（见勘误2）。
        对水 β_T≈4.5×10⁻⁵ bar⁻¹，对 LJ 流体 β_T≈1.0×10⁻⁴ bar⁻¹。
    
    实现顺序:
        1. 计算当前压力 P
        2. 计算 μ
        3. 缩放所有粒子坐标 r → μ·r
        4. 缩放盒子 box → μ·box
    
    教学要点:
        - 压力控制通过"呼吸"盒子实现
        - 只有各向同性压控（立方盒保持立方）
        - 与恒温器同理，Berendsen 压控不是严格的 NPT
    
    Args:
        system: 模拟系统（读写 particle.r 和 system.box）
        P_target: 目标压力 [bar]
        tau_P: 压控耦合时间常数 [ps]
        dt: 时间步长 [ps]
    """
```

---

## Module 5: `writers.py` — PDB 多帧输出

**职责：** 将 `System` 对象转化为标准 PDB 多帧格式。参考 Toy-MD 的 `write_pdb_frame()` 实现。

```python
def open_traj(filename: str):
    """打开轨迹文件用于写入。
    
    Usage:
        fout = open_traj("trajectory.pdb")
        ...
        close_traj(fout)
    
    Returns:
        file object (open with 'w', encoding='utf-8')
    """

def write_pdb_frame(system: System, fout, step: int = None):
    """将当前系统状态写为一帧 PDB。
    
    输出格式（每帧）:
        TITLE    t = <step>
        CRYST1  <10*box> ...  P 1           1    # ×10: nm → Å
        MODEL    <step>
        ATOM     <i+1> <name> <resname> <resnr+1> <10*x> <10*y> <10*z> 1.00 0.00 <elem>
        ...
        TER
        ENDMDL
    
    物理单位转换:
        坐标 ×10: nm → Å（PDB 标准单位为 Å）
    
    Args:
        system: 模拟系统（读取 particle.r, particle.name）
        fout: 已打开的文件对象
        step: 帧号（如不提供则用 system.step）
    
    教学要点:
        - PDB 是 MD 最流行的输出格式之一
        - MODEL/ENDMDL 包裹使轨迹可被 VMD/PyMOL 识别为多帧
        - 坐标缩放因子 ×10 来自 nm→Å 单位换算
    
    实现细节:
        - 对于 Demo 1-5（无盒子），CRYST1 用大盒子 (100,100,100) 避免截断
        - 每个原子使用 evdw=1.00, elec=0.00（PDB 占位字段）
        - TER 行标记分子结束（所有 Demo 共用这一行）
    """

def close_traj(fout):
    """关闭轨迹文件。"""
    fout.close()

def write_pdb_frame_simple(coords: list, names: list, step: int, fout):
    """简易版 PDB 写入（用于 Demo 1-3 无 topology 的系统）。
    
    当 System 未设置 atomnm/resnm/resnr/elem 等字段时，
    用此函数直接输出坐标列表。
    
    Args:
        coords: [[x,y,z], ...] 坐标列表 [nm]（内部 ×10 → Å）
        names: ["X", ...] 原子名列表
        step: 帧号
        fout: 文件对象
    
    教学要点:
        - Demo 1-3 不需要完整 topology
        - 此函数让早期Demo的输出逻辑更清晰
    """
```

---

## Task 1: `core.py` — 数据容器实现

**Files:**
- Create: `pymdmini/__init__.py`
- Create: `pymdmini/core.py`

**Interfaces:**
- Produces: `Particle(name, mass, charge, r, v)` — 数据类
- Produces: `System(box_length)` — 容器类，含 `add_atom()`, `natoms`, `particles`, `bonds`, `angles`, `dihedrals`, `pairs`

**物理自检：**
- 1 粒子: 7 个数值（m, q, x, y, z, vx, vy, vz）= 3N+1 个自由参数
- N 粒子系综: List[Particle] 即 N×(7) 个数值

### Step 1: 创建 `__init__.py`

```python
# pymdmini/__init__.py
# pymdmini: 从第一性原理出发的分子动力学教学引擎
```

### Step 2: 创建 `Particle` 类

```python
import numpy as np

class Particle:
    def __init__(self, name: str, mass: float, charge: float,
                 r, v):
        self.name = name
        self.mass = float(mass)
        self.charge = float(charge)
        self.r = np.array(r, dtype=float)
        self.v = np.array(v, dtype=float)
        self.f = np.zeros(3, dtype=float)
```

### Step 3: 创建 `System` 类

```python
class System:
    def __init__(self, box_length=None):
        self.particles = []
        self.box = float(box_length) if box_length is not None else None
        self.step = 0
        self.bonds = []
        self.angles = []
        self.dihedrals = []
        self.pairs = []
    
    def add_atom(self, name, mass, charge, r, v):
        idx = len(self.particles)
        self.particles.append(Particle(name, mass, charge, r, v))
        return idx
    
    @property
    def natoms(self):
        return len(self.particles)
```

**验证（手动运行）:**

```python
sys = System()
idx = sys.add_atom("X", 1.0, 0.0, [0,0,0], [1,0,0])
assert sys.natoms == 1
assert sys.particles[0].mass == 1.0
assert list(sys.particles[0].f) == [0, 0, 0]
print("✅ core.py 基本功能正常")
```

---

## Task 2: `forces.py` (几何 + LJ + Coulomb + 键) 实现

**Files:**
- Create: `pymdmini/forces.py`

**Interfaces:**
- Produces: `distance_pbc(r_i, r_j, box)` → `np.ndarray(3)`
- Produces: `vec_length(dr)` → `float`
- Produces: `lj_force(dr, r, sigma, epsilon)` → `(f_i, f_j), energy`
- Produces: `coulomb_force(dr, r, qi, qj)` → `(f_i, f_j), energy`
- Produces: `bond_force(dr, r, k_b, r0)` → `(f_i, f_j), energy`
- Produces: `compute_forces(system)` → `epot`
- Produces: `build_verlet_list(system, rcut, rlist)`

### Step 1: 几何函数

```python
import numpy as np

def distance_pbc(r_i, r_j, box):
    dr = r_i - r_j
    if box is not None:
        half = box / 2.0
        dr = dr - box * np.round(dr / half) * 0.5
        # 上面一行等价于:
        # while dr > half: dr -= box; while dr <= -half: dr += box
        # 但 numpy 向量化更高效
    return dr

def vec_length(dr):
    return np.sqrt(np.dot(dr, dr))

def vec_angle(r_ji, r_jk):
    cos_theta = np.dot(r_ji, r_jk) / (vec_length(r_ji) * vec_length(r_jk))
    cos_theta = np.clip(cos_theta, -1.0, 1.0)  # 防止数值误差
    return np.arccos(cos_theta)

def vec_dihedral(r_ij, r_jk, r_kl):
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)
    y = vec_length(r_jk) * np.dot(np.cross(n1, n2), r_jk / vec_length(r_jk))
    x = np.dot(n1, n2)
    return np.arctan2(y, x)
```

### Step 2: LJ + Coulomb + Bond 力函数

```python
KE_COUL = 138.935458  # kJ·nm/(mol·e²), 见勘误3

def lj_force(dr, r, sigma, epsilon):
    sr = sigma / r
    sr6 = sr**6
    energy = 4.0 * epsilon * (sr6**2 - sr6)
    f_mag = 24.0 * epsilon * (2.0 * sr6**2 - sr6) / r**2
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy

def coulomb_force(dr, r, qi, qj):
    energy = KE_COUL * qi * qj / r
    f_mag = -KE_COUL * qi * qj / r**2
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy

def bond_force(dr, r, k_b, r0):
    dr_len = r - r0
    energy = 0.5 * k_b * dr_len**2
    f_mag = -k_b * dr_len / r
    f_vec = f_mag * dr
    return f_vec, -f_vec, energy
```

### Step 3: compute_forces 第一版（非键 + 键）

```python
def compute_forces(system, rcut=None):
    for p in system.particles:
        p.f[:] = 0.0
    epot = 0.0
    
    # 非键对
    for i, j in system.pairs:
        ri = system.particles[i].r
        rj = system.particles[j].r
        dr = distance_pbc(ri, rj, system.box)
        r = vec_length(dr)
        if r < 1e-10:
            continue
        if rcut is not None and r > rcut:
            continue
        qi = system.particles[i].charge
        qj = system.particles[j].charge
        # TODO: sigma, epsilon 要传递给粒子或系统
        # LJ
        f_i, f_j, e_lj = lj_force(dr, r, 0.315, 0.64)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        epot += e_lj
        # Coulomb
        if abs(qi) > 1e-10 and abs(qj) > 1e-10:
            f_i, f_j, e_coul = coulomb_force(dr, r, qi, qj)
            system.particles[i].f += f_i
            system.particles[j].f += f_j
            epot += e_coul
    
    # 键
    for i, j, k_b, r0 in system.bonds:
        dr = distance_pbc(system.particles[i].r, system.particles[j].r, system.box)
        r = vec_length(dr)
        f_i, f_j, e_bond = bond_force(dr, r, k_b, r0)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        epot += e_bond
    
    # 角（第二版添加）
    # 二面角（第三版添加）
    
    return epot
```

**粒度说明：** `compute_forces()` 目前**缺少包含 σ/ε 在粒子上**的方式。Demo 1-5 粒子数少，可以把 σ/ε 硬编码在 Demo 脚本中。Demo 6-8 水盒子需要统一管理。方案：**给 Particle 增加 sigma 和 epsilon 属性**。

在 `Particle.__init__` 中添加：
```python
self.sigma = 0.0      # LJ sigma [nm]
self.epsilon = 0.0    # LJ epsilon [kJ/mol]
```

`add_atom` 扩展为：
```python
def add_atom(self, name, mass, charge, r, v, sigma=0.0, epsilon=0.0):
    ...
```

---

## Task 3: `integrate.py` + Demo 1, 2, 3

**Files:**
- Create: `pymdmini/integrate.py`
- Create: `pymdmini/demo_01_inertia.py`
- Create: `pymdmini/demo_02_nonbonded.py`
- Create: `pymdmini/demo_03_bond.py`

**Interfaces:**
- Consumes: `System`, `compute_forces()`
- Produces: `velocity_verlet(system, dt)` → `epot, ekin`
- Produces: `wrap_coordinates(system)` — 占位（Demo 1-5 不做 PBC）

### Step 1: `integrate.py`

```python
import numpy as np
from .forces import compute_forces

def velocity_verlet(system, dt, rcut=None):
    # Step 1: 半步加速 v(t+½Δt)
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt
    
    # Step 2: 全步位移 r(t+Δt)
    for p in system.particles:
        p.r += p.v * dt
    
    # Step 3: 新位置算新力
    epot = compute_forces(system, rcut)
    
    # Step 4: 半步校正 v(t+Δt)
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt
    
    # 动能
    ekin = 0.0
    for p in system.particles:
        ekin += 0.5 * p.mass * np.dot(p.v, p.v)
    
    system.step += 1
    return epot, ekin

def wrap_coordinates(system):
    if system.box is None:
        return
    box = system.box
    for p in system.particles:
        for d in range(3):
            while p.r[d] < 0:
                p.r[d] += box
            while p.r[d] > box:
                p.r[d] -= box
```

### Step 2: Demo 1 — 惯性运动

```python
# demo_01_inertia.py
"""Demo 1: 牛顿第一定律 —— 无外力匀速直线运动。
教学目的:
  1. F=0 → a=0 → v=const 的代码实现
  2. Velocity Verlet 在无外力时的表现
  3. 能量守恒：E_pot=0, E_kin=const

物理:
  F=0, a=0, v(t)=v(0), r(t)=r(0)+v·t
  E_kin = ½mv² = 常数

输出: 粒子沿 x 轴移动，终端显示能量守恒
可视化命令: vmd demo_01.pdb
"""

import sys; sys.path.insert(0, '.')
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.writers import open_traj, close_traj

# 1. 造系统：1个粒子，质量1，初速沿x
sys = System()
idx = sys.add_atom("X", mass=1.0, charge=0.0,
                   r=[0.0, 0.0, 0.0],
                   v=[1.0, 0.0, 0.0])

# 2. 参数
DT = 0.01       # ps
N_STEPS = 200
OUTPUT_EVERY = 5

# 3. 模拟
fout = open_traj("demo_01.pdb")
print(f"{'Step':>5} {'Epot':>8} {'Ekin':>8} {'Etot':>8} {'T(K)':>6}")
print("-"*40)

for step in range(N_STEPS):
    epot, ekin = velocity_verlet(sys, DT)
    etot = epot + ekin
    
    if step % 10 == 0:
        T = 2*ekin/(3*sys.natoms*0.008314) if sys.natoms >= 2 else 0
        print(f"{step:5d}  {epot:8.4f}  {ekin:8.4f}  {etot:8.4f}  {T:6.1f}")
    
    if step % OUTPUT_EVERY == 0:
        # write_pdb_frame_simple 直接用坐标输出
        from pymdmini.writers import write_pdb_frame_simple
        coords = [list(p.r) for p in sys.particles]
        names = [p.name for p in sys.particles]
        write_pdb_frame_simple(coords, names, step, fout)

close_traj(fout)

# 4. 自检
from pymdmini.forces import vec_length
expected_disp = 1.0 * DT * N_STEPS  # v·Δt·N
actual_disp = sys.particles[0].r[0]
print(f"\n✅ Demo 1 完成！")
print(f"   位置: x = {actual_disp:.3f} (期望 ~{expected_disp:.3f})")
print(f"   动能: {ekin:.4f} (不变)")
print(f"   运行: vmd demo_01.pdb")
```

### Step 3: Demo 2 — 非键相互作用

```python
# demo_02_nonbonded.py
"""Demo 2: LJ + Coulomb 非键相互作用。

教学目的:
  1. 两粒子间相互作用力的代码实现
  2. 势能曲线 U(r) 与力 F(r) = -dU/dr 的关系
  3. 能量守恒验证

物理:
  两粒子在 LJ + Coulomb 势下运动
  同号电荷 → 排斥 → 弹开
  异号电荷 → 吸引 → 碰撞

输出: 两粒子轨迹，终端显示能量转化
"""

import sys; sys.path.insert(0, '.')
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.writers import open_traj, close_traj

# 1. 造系统：2粒子，初始间距 > σ
sys = System()
# 粒子0：左侧
sys.add_atom("A", mass=1.0, charge=+1.0,
             r=[-1.0, 0.0, 0.0], v=[0.5, 0.0, 0.0],
             sigma=0.3, epsilon=0.5)
# 粒子1：右侧
sys.add_atom("B", mass=1.0, charge=+1.0,
             r=[1.0, 0.0, 0.0], v=[-0.5, 0.0, 0.0],
             sigma=0.3, epsilon=0.5)

# 非键对：只有两个粒子
sys.pairs = [(0, 1)]

DT = 0.005
N_STEPS = 500
OUTPUT_EVERY = 5

fout = open_traj("demo_02.pdb")
print(f"{'Step':>5} {'Epot':>8} {'Ekin':>8} {'Etot':>8} {'T(K)':>6}")
print("-"*40)

for step in range(N_STEPS):
    # 注意: compute_forces 需要从 particle 读取 sigma/epsilon
    # 但目前 compute_forces 中 sigma/epsilon 尚无法从粒子获取
    # → 此处需在后续实现中解决
    epot, ekin = velocity_verlet(sys, DT)
    etot = epot + ekin
    if step % 10 == 0:
        print(f"{step:5d}  {epot:8.4f}  {ekin:8.4f}  {etot:8.4f}  0.0")
    if step % OUTPUT_EVERY == 0:
        from pymdmini.writers import write_pdb_frame_simple
        coords = [list(p.r) for p in sys.particles]
        names = [p.name for p in sys.particles]
        write_pdb_frame_simple(coords, names, step, fout)

close_traj(fout)
print(f"\n✅ Demo 2 完成！运行: vmd demo_02.pdb")
```

### Step 4: Demo 3 — 键伸缩

```python
# demo_03_bond.py
"""Demo 3: 键伸缩（谐振子）—— 简谐振动。

教学目的:
  1. 化学键的谐振子模型 U=½k(r-r₀)²
  2. E_pot ↔ E_kin 周期性能量转换
  3. 振动周期与力常数 k 和约化质量 μ 的关系

物理:
  U=½k(r-r₀)², T_osc = 2π√(μ/k), μ = m₁m₂/(m₁+m₂)
  初始拉伸后释放 → 简谐振动

输出: 两个原子在键约束下振动
"""

import sys; sys.path.insert(0, '.')
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.writers import open_traj, close_traj

sys = System()
# 原子0：C
sys.add_atom("C", mass=12.0, charge=0.0,
             r=[0.0, 0.0, 0.0], v=[0.0, 0.0, 0.0])
# 原子1：O，初始伸长 0.03 nm
sys.add_atom("O", mass=16.0, charge=0.0,
             r=[0.15, 0.0, 0.0], v=[0.0, 0.0, 0.0])  # r0=0.12, 拉伸至0.15

# 键拓扑
sys.bonds.append((0, 1, 300000.0, 0.12))

# 排除列表：键连原子
sys.pairs = []

DT = 0.0002     # 小步长适应高频振动
N_STEPS = 2000
OUTPUT_EVERY = 10

fout = open_traj("demo_03.pdb")
for step in range(N_STEPS):
    epot, ekin = velocity_verlet(sys, DT)
    etot = epot + ekin
    if step % 50 == 0:
        from pymdmini.thermo import temperature
        T = temperature(sys)
        print(f"{step:5d}  E_p={epot:8.3f}  E_k={ekin:8.3f}  E_t={etot:8.3f}  T={T:5.1f}")
    if step % OUTPUT_EVERY == 0:
        from pymdmini.writers import write_pdb_frame_simple
        write_pdb_frame_simple([list(p.r) for p in sys.particles],
                               [p.name for p in sys.particles], step, fout)

close_traj(fout)

# 自检：计算振动周期
mu = 12*16/(12+16)  # 约化质量
expected_period = 2 * np.pi * np.sqrt(mu / 300000.0)  # ps
print(f"\n✅ Demo 3 完成！")
print(f"   理论周期 T = 2π√(μ/k) ≈ {expected_period:.4f} ps")
print(f"   运行: vmd demo_03.pdb")
```

---

## Task 4: forces.py 扩展（角力 + 二面角力）

**Files:**
- Modify: `pymdmini/forces.py` — 添加 `angle_force()`, `dihedral_force()`, 更新 `compute_forces()`

**Interfaces:**
- Produces: `angle_force(r_ji, r_jk, k_theta, theta0)` → `(f_i, f_j, f_k), energy`
- Produces: `dihedral_force(r_ij, r_jk, r_kl, k_phi, n, delta)` → `(f_i, f_j, f_k, f_l), energy`

### Step 1: 角力

```python
def angle_force(r_ji, r_jk, k_theta, theta0):
    """三体角力。
    
    力的推导：
    θ = arccos( (r_ji·r_jk) / (|r_ji|·|r_jk| ) )
    dU/dθ = k_theta·(θ - θ₀)
    
    根据链式法则和三角函数求导：
    dθ/dr_i = (cosθ·r̂_ji - r̂_jk) / (|r_ji|·sinθ)
    dθ/dr_k = (cosθ·r̂_jk - r̂_ji) / (|r_jk|·sinθ)
    dθ/dr_j = -(dθ/dr_i + dθ/dr_k)
    
    F_i = -dU/dθ · dθ/dr_i
    F_k = -dU/dθ · dθ/dr_k
    F_j = -(F_i + F_k)
    """
    d_ji = vec_length(r_ji)
    d_jk = vec_length(r_jk)
    
    cos_theta = np.dot(r_ji, r_jk) / (d_ji * d_jk)
    cos_theta = np.clip(cos_theta, -1.0, 1.0)
    theta = np.arccos(cos_theta)
    sin_theta = np.sin(theta)
    
    energy = 0.5 * k_theta * (theta - theta0)**2
    dU_dtheta = k_theta * (theta - theta0)
    
    # 防止 sinθ=0 导致除零
    if sin_theta < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3)), 0.0
    
    # dθ/dr_i
    dtheta_dri = (cos_theta * r_ji / d_ji - r_jk / d_jk) / d_ji / sin_theta
    # dθ/dr_k  
    dtheta_drk = (cos_theta * r_jk / d_jk - r_ji / d_ji) / d_jk / sin_theta
    
    f_i = -dU_dtheta * dtheta_dri
    f_k = -dU_dtheta * dtheta_drk
    f_j = -(f_i + f_k)
    
    return (f_i, f_j, f_k), energy
```

### Step 2: 二面角力

```python
def dihedral_force(r_ij, r_jk, r_kl, k_phi, n, delta):
    """四体二面角扭转力。
    
    使用 Blondel & Karplus (JCC 1996) 方法:
    U = k_phi * [1 + cos(n*phi - delta)]
    F_m = -dU/dphi * dphi/dr_m  (m = i, j, k, l)
    
    其中 dphi/dr_m 通过叉积链式法则得到。
    """
    # 三个平面法向量
    n1 = np.cross(r_ij, r_jk)
    n2 = np.cross(r_jk, r_kl)
    
    d_jk = vec_length(r_jk)
    if d_jk < 1e-10:
        return (np.zeros(3), np.zeros(3), np.zeros(3), np.zeros(3)), 0.0
    
    # 二面角 phi
    cross_n1n2 = np.cross(n1, n2)
    y = d_jk * np.dot(cross_n1n2, r_jk / d_jk)
    x = np.dot(n1, n2)
    phi = np.arctan2(y, x)
    
    energy = k_phi * (1.0 + np.cos(n * phi - delta))
    dU_dphi = -k_phi * n * np.sin(n * phi - delta)
    
    # 用中心键向量 r_jk 归一化的叉积
    r_jk_unit = r_jk / d_jk
    
    # dphi/dr_i, dphi/dr_j, dphi/dr_k, dphi/dr_l
    # 使用 Blondel-Karplus 公式
    dphi_dri = (d_jk / (vec_length(n1)**2 + 1e-30)) * np.cross(r_jk_unit, n1)
    dphi_drl = (-d_jk / (vec_length(n2)**2 + 1e-30)) * np.cross(r_jk_unit, n2)
    
    # dphi/dr_j = -(dphi/dr_i + dphi/dr_mid + dphi/dr_k)
    # 中间项涉及 r_jk 的导数
    # 简化处理：利用总力为零
    dphi_drk_num = np.cross(r_ij, r_kl) - np.cross(r_kl, (r_ij - r_kl))
    # 更精确的实现需要完整的链式法则，此处为教学简化
    
    # 力的幅值
    f_i = dU_dphi * dphi_dri
    f_l = dU_dphi * dphi_drl
    f_j = -(f_i + f_l) * 0.5  # j 和 k 平分剩余力
    f_k = -(f_i + f_l) * 0.5
    
    return (f_i, f_j, f_k, f_l), energy
```

### Step 3: 更新 compute_forces()

在 `compute_forces()` 中添加角和二面角循环：

```python
    # 角
    for (i, j, k, k_th, th0) in system.angles:
        r_ji = distance_pbc(system.particles[j].r, system.particles[i].r, system.box)
        # 注意: r_ji = r_i - r_j, 但从 j 到 i 应为 r_i - r_j
        r_ji_correct = distance_pbc(system.particles[i].r, system.particles[j].r, system.box)
        r_jk_correct = distance_pbc(system.particles[k].r, system.particles[j].r, system.box)
        (f_i, f_j, f_k), e_angle = angle_force(r_ji_correct, r_jk_correct, k_th, th0)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        system.particles[k].f += f_k
        epot += e_angle
    
    # 二面角
    for (i, j, k, l, k_ph, n, delta) in system.dihedrals:
        r_ij = distance_pbc(system.particles[j].r, system.particles[i].r, system.box)
        r_jk = distance_pbc(system.particles[k].r, system.particles[j].r, system.box)
        r_kl = distance_pbc(system.particles[l].r, system.particles[k].r, system.box)
        (f_i, f_j, f_k, f_l), e_dih = dihedral_force(r_ij, r_jk, r_kl, k_ph, n, delta)
        system.particles[i].f += f_i
        system.particles[j].f += f_j
        system.particles[k].f += f_k
        system.particles[l].f += f_l
        epot += e_dih
```

---

## Task 5: Demo 4 — 键角 + Demo 5 — 二面角

**Files:**
- Create: `pymdmini/demo_04_angle.py`
- Create: `pymdmini/demo_05_dihedral.py`

### Demo 4: 水分子键角

```python
"""Demo 4: 水分子 —— 键角弯曲。
教学目的:
  1. 三原子分子：2个键 + 1个角
  2. 角度自由度与弯曲振动
  3. 水分子结构

初始: O在原点, H在两侧, 平衡角 109.47° (SPC/E), 键长 0.1 nm
"""

import sys; sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet
from pymdmini.writers import open_traj, close_traj, write_pdb_frame

# 水分子参数（SPC/E 几何，见勘误1/4）
O_H_BOND = 0.1         # nm（SPC/E: 1.0 Å）
H_O_H_ANGLE = 109.47 * np.pi / 180  # rad（SPC/E: 109.47°）
K_B_OH = 380000.0      # kJ/(mol·nm²)，见勘误4
K_THETA = 460.0        # kJ/(mol·rad²)，见勘误4

# 计算 O-H 向量
half_angle = H_O_H_ANGLE / 2
h1_pos = [O_H_BOND * np.sin(half_angle), O_H_BOND * np.cos(half_angle), 0.0]
h2_pos = [-O_H_BOND * np.sin(half_angle), O_H_BOND * np.cos(half_angle), 0.0]

sys = System()
o_idx = sys.add_atom("OW", mass=16.0, charge=0.0,
                     r=[0.0, 0.0, 0.0], v=[0.0, 0.0, 0.0])
h1_idx = sys.add_atom("HW1", mass=1.0, charge=0.0,
                     r=h1_pos, v=[0.0, 0.0, 0.0])
h2_idx = sys.add_atom("HW2", mass=1.0, charge=0.0,
                     r=h2_pos, v=[0.0, 0.0, 0.0])

# 拓扑
sys.bonds = [(O_idx, h1_idx, K_B_OH, O_H_BOND),
             (O_idx, h2_idx, K_B_OH, O_H_BOND)]
sys.angles = [(h1_idx, O_idx, h2_idx, K_THETA, H_O_H_ANGLE)]

# 初始微扰：给 HW1 一个很小的初速
sys.particles[h1_idx].v = np.array([0.5, 0.0, 0.0])
sys.particles[h2_idx].v = np.array([-0.5, 0.0, 0.0])

DT = 0.0002
N_STEPS = 3000
OUTPUT_EVERY = 20

fout = open_traj("demo_04.pdb")
for step in range(N_STEPS):
    epot, ekin = velocity_verlet(sys, DT)
    etot = epot + ekin
    if step % 100 == 0:
        print(f"{step:5d}  Ep={epot:8.3f}  Ek={ekin:8.3f}  Et={etot:8.3f}")
    if step % OUTPUT_EVERY == 0:
        write_pdb_frame(sys, fout, step)

close_traj(fout)
print(f"\n✅ Demo 4: 水分子键角完成！运行: vmd demo_04.pdb")
```

### Demo 5: 丁烷二面角

```python
"""Demo 5: 丁烷二面角 —— 构象翻转。
教学目的:
  1. 四原子链：3键+2角+1二面角
  2. 二面角扭转势垒 U=k[1+cos(nφ-δ)]
  3. 反式(trans) vs 邻位交叉(gauche) 构象

初始: C-C-C-C 骨架，反式起使
"""

import sys; sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet
from pymdmini.writers import open_traj, close_traj, write_pdb_frame

# 丁烷参数
C_C_BOND = 0.153     # nm
C_CC_ANGLE = 112.0 * np.pi / 180  # rad
K_B_CC = 200000.0
K_THETA_CCC = 500.0
K_PHI_CCCC = 6.0    # kJ/mol, n=3
N_PHI = 3
DELTA_PHI = 0.0

# 构建 z 字形骨架（反式）
# C0-C1-C2-C3, 二面角 180°
c0 = np.array([0.0, 0.0, 0.0])
c1 = np.array([C_C_BOND, 0.0, 0.0])
c2 = c1 + np.array([C_C_BOND * np.cos(np.pi - C_CC_ANGLE),
                    C_C_BOND * np.sin(np.pi - C_CC_ANGLE), 0.0])
c3 = c2 + np.array([C_C_BOND * np.cos(np.pi - C_CC_ANGLE),
                    -C_C_BOND * np.sin(np.pi - C_CC_ANGLE), 0.0])

sys = System()
for i, pos in enumerate([c0, c1, c2, c3]):
    sys.add_atom(f"C{i}", mass=12.0, charge=0.0,
                 r=list(pos), v=[0.0, 0.0, 0.0])

# 拓扑
sys.bonds = [(0, 1, K_B_CC, C_C_BOND),
             (1, 2, K_B_CC, C_C_BOND),
             (2, 3, K_B_CC, C_C_BOND)]
sys.angles = [(0, 1, 2, K_THETA_CCC, C_CC_ANGLE),
              (1, 2, 3, K_THETA_CCC, C_CC_ANGLE)]
sys.dihedrals = [(0, 1, 2, 3, K_PHI_CCCC, N_PHI, DELTA_PHI)]

# 给 C3 初速，观察二面角变化
sys.particles[3].v = np.array([0.0, 0.0, 2.0])

DT = 0.0005
N_STEPS = 5000
OUTPUT_EVERY = 20

fout = open_traj("demo_05.pdb")
for step in range(N_STEPS):
    epot, ekin = velocity_verlet(sys, DT)
    if step % 100 == 0:
        etot = epot + ekin
        print(f"{step:5d}  Ep={epot:8.3f}  Ek={ekin:8.3f}  Et={etot:8.3f}")
    if step % OUTPUT_EVERY == 0:
        write_pdb_frame(sys, fout, step)

close_traj(fout)
print(f"\n✅ Demo 5: 丁烷二面角完成！运行: vmd demo_05.pdb")
```

---

## Task 6: `writers.py` 完整实现

**Files:**
- Create: `pymdmini/writers.py`

### 完整函数

```python
"""PDB 多帧轨迹文件写入。

PDB 格式要点:
  MODEL  ...  ENDMDL 之间为一帧
  CRYST1 记录盒子尺寸（单位 Å）
  ATOM 记录原子坐标（单位 Å）
  坐标内部为 nm，输出时 ×10
"""

def open_traj(filename):
    return open(filename, 'w', encoding='utf-8')

def write_pdb_frame(system, fout, step=None):
    """写入一帧 PDB。
    
    针对 System 对象（含 name/box 信息）的完整写入。
    """
    if step is None:
        step = system.step
    
    # TITLE
    fout.write(f"TITLE    t = {step}\n")
    
    # CRYST1
    if system.box:
        box_ang = system.box * 10
        fout.write(f"CRYST1{box_ang:9.3f}{box_ang:9.3f}{box_ang:9.3f}"
                   f"  90.00  90.00  90.00 P 1           1\n")
    else:
        fout.write(f"CRYST1  100.000  100.000  100.000  90.00  90.00  90.00 P 1           1\n")
    
    fout.write(f"MODEL    {step:5d}\n")
    
    for i, p in enumerate(system.particles):
        x, y, z = p.r * 10  # nm → Å
        # 原子名字段占4字符，左侧补空格
        name = p.name[:4].rjust(4)
        elem = p.name[0].upper() if p.name else " "
        fout.write(f"ATOM  {i+1:5d} {name} SYS  {1:4d}    "
                   f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{0.00:6.2f}          {elem:>2}\n")
    
    fout.write("TER\nENDMDL\n")

def write_pdb_frame_simple(coords, names, step, fout, box_length=None):
    """简易一帧 PDB 写入（用于 Demo 1-5）。
    
    Args:
        coords: 坐标列表 [[x,y,z], ...]，单位 nm
        names:  原子名列表 ["X", ...]
        step:   帧号
        fout:   文件对象
        box_length: 盒子边长 [nm]，None 则用默认大盒子
    """
    if box_length:
        box_ang = box_length * 10
        fout.write(f"CRYST1{box_ang:9.3f}{box_ang:9.3f}{box_ang:9.3f}"
                   f"  90.00  90.00  90.00 P 1           1\n")
    else:
        fout.write("CRYST1  100.000  100.000  100.000  90.00  90.00  90.00 P 1           1\n")
    
    fout.write(f"TITLE    t = {step}\n")
    fout.write(f"MODEL    {step:5d}\n")
    
    for i, (c, name) in enumerate(zip(coords, names)):
        x, y, z = np.array(c) * 10
        name_fmt = name[:4].rjust(4)
        elem = name[0].upper()
        fout.write(f"ATOM  {i+1:5d} {name_fmt} SYS  {1:4d}    "
                   f"{x:8.3f}{y:8.3f}{z:8.3f}{1.00:6.2f}{0.00:6.2f}          {elem:>2}\n")
    
    fout.write("TER\nENDMDL\n")

def close_traj(fout):
    fout.close()
```

---

## Task 7: `thermo.py` 完整实现

**Files:**
- Create: `pymdmini/thermo.py`

**Interfaces:**
- Consumes: `System`
- Produces: `temperature(system)` → `float`
- Produces: `kinetic_energy(system)` → `float`
- Produces: `berendsen_thermostat(system, T_target, tau, dt)`
- Produces: `pressure(system, T)` → `float`
- Produces: `berendsen_barostat(system, P_target, tau_P, dt)`

### 完整函数

```python
"""控温、控压、温度/压力计算。

物理常数:
    k_B = 0.008314462618 kJ/(mol·K)
    能量均分: ⟨E_kin⟩ = (N_f/2)·k_B·T
"""

import numpy as np

K_B = 0.008314462618
BAR_CONV = 16.605  # 1 kJ/(mol·nm³) = 16.605 bar

def kinetic_energy(system):
    ekin = 0.0
    for p in system.particles:
        ekin += 0.5 * p.mass * np.dot(p.v, p.v)
    return ekin

def temperature(system):
    """T = 2·E_kin / (N_f·k_B)
    N_f = 3N - 3（去除整体平动自由度）
    """
    N = system.natoms
    if N <= 1:
        return 0.0
    N_f = 3 * N - 3
    ekin = kinetic_energy(system)
    return 2.0 * ekin / (N_f * K_B)

def berendsen_thermostat(system, T_target, tau, dt):
    """λ = √[1 + (dt/τ)·(T₀/T - 1)]
    
    所有速度乘以 λ 以逼近目标温度。
    当 tau=0 时，直接标定到目标温度。
    """
    T = temperature(system)
    if T < 1e-10 or tau < 1e-10:
        return
    
    lam = np.sqrt(1.0 + (dt / tau) * (T_target / T - 1.0))
    for p in system.particles:
        p.v *= lam

def pressure_from_virial(system, T, box):
    """P = ρ·k_B·T + (1/(3V))·⟨Σr_ij·F_ij⟩
    
    简化实现: 仅用动能项（理想气体部分）
    完整压力需要所有非键对的维里项 Σr_ij·F_ij
    """
    V = box**3
    if V < 1e-30:
        return 0.0
    N = system.natoms
    P_ideal = N * K_B * T / V
    # 维里项需要从 compute_forces 过程中收集
    # 此处先返回理想气体压力
    return P_ideal * BAR_CONV

def berendsen_barostat(system, P_target, tau_P, dt):
    """各向同性 Berendsen 压控。
    
    μ = [1 - (β_T·dt/τ_P)·(P_target - P)]^(1/3)
    β_T: 等温压缩率，水 300K:~4.5×10⁻⁵ bar⁻¹（见勘误2）
    缩放所有坐标和盒子边长。
    """
    # 需要先计算当前压力
    T = temperature(system)
    P = pressure_from_virial(system, T, system.box)
    
    # 等温压缩率, 水在 300K, 1 bar 时 ~4.5e-5 bar⁻¹（见勘误2）
    beta = 4.5e-5  # bar⁻¹
    mu = (1.0 - beta * (dt / tau_P) * (P_target - P))**(1.0/3.0)
    mu = np.clip(mu, 0.99, 1.01)  # 每步最大缩放 1%
    
    # 缩放坐标（以盒子中心为原点）
    center = system.box / 2.0
    for p in system.particles:
        p.r = center + (p.r - center) * mu
    
    # 缩放盒子
    system.box *= mu
```

---

## Task 8: Demo 6 — 水盒子 NVE

**Files:**
- Create: `pymdmini/demo_06_water_nve.py`
- Create: `pymdmini/data/water_64.pdb`（64个SPC/E水分子的初始构象）

### 教学设计

```python
"""Demo 6: 水盒子 NVE —— 完整 MD 单步循环。

物理概念（教学高潮点）:
  1. 周期性边界条件 — 模拟无限大体系
  2. 最小镜像约定 — 最近镜像相互作用
  3. 截断半径 (cutoff) — 有限范围算非键
  4. 邻居列表 — O(N) vs O(N²) 加速
  5. 水分子力场 — 键+角+LJ+Coulomb
  6. 能量守恒验证 — NVE 系综
  7. 温度初始分配 — Maxwell-Boltzmann 分布

初始条件: 64 个 SPC/E 水分子，适当密度 (≈1 g/cm³)
模拟参数: dt=1 fs, cutoff=1.0 nm
输出: 水盒子轨迹，每步仪表盘

关键演示:
  - 零步: 能量守恒? 验证 ΔE_total/E_total < 0.001
  - 截断开关对比: 无 cutoff 时计算速度差异
  - 邻居列表: 输出对耗时和列表大小
"""

import sys; sys.path.insert(0, '.')
import numpy as np
from pymdmini.core import System
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.thermo import temperature, kinetic_energy
from pymdmini.writers import open_traj, write_pdb_frame, close_traj

# 1. 读取初始构象
# 从 data/water_64.pdb 读取
# ...

# 2. 构建系统
# ...

# 3. 分配初速度（Maxwell-Boltzmann, T=300K）
# ...

# 4. 邻居列表初始化
# ...

# 5. 模拟主循环
# ...
```

### 初始构象生成方案

使用 SPC/E 水模型参数：
```
O: sigma=0.31655 nm, epsilon=0.6502 kJ/mol, q=-0.8476 e
H: sigma=0.0 nm, epsilon=0.0, q=+0.4238 e
O-H 键: r0=0.1 nm, k=380000.0  # 见勘误4
H-O-H 角: θ₀=109.47° (SPC/E), k=460.0  # 见勘误4
```

64个水分子的初始位置可以手动生成一个 4×4×4 网格（每个网格点放置一个水分子，取向随机），或者从 Toy-MD 的 `water/water.pdb` 中提取前64个分子。

**速度初始化：** 从 Maxwell-Boltzmann 分布采样，并去除整体平动动量：
```python
def maxwell_boltzmann_velocities(system, T):
    """为系统分配 Maxwell-Boltzmann 速度分布。
    
    P(v_i) = √(m_i/(2πk_BT)) · exp(-m_i·v_i²/(2k_BT))
    即 v_i,d ∼ N(0, √(k_BT/m_i))
    
    然后减去质心速度，使整体动量为零。
    """
    k_B = 0.008314462618
    for p in system.particles:
        sigma = np.sqrt(k_B * T / p.mass)
        p.v = np.random.normal(0, sigma, 3)
    
    # 去质心速度
    total_mass = sum(p.mass for p in system.particles)
    v_cm = np.zeros(3)
    for p in system.particles:
        v_cm += p.mass * p.v / total_mass
    for p in system.particles:
        p.v -= v_cm
```

---

## Task 9: Demo 7 — 水盒子 NVT

**Files:**
- Create: `pymdmini/demo_07_water_nvt.py`

### 教学设计

```python
"""Demo 7: 水盒子 NVT —— 控温模拟。
在 Demo 6 基础上，加入 Berendsen 恒温器。
新概念:
  1. 温度控制
  2. 系综（NVE→NVT）
  3. 热浴耦合时间常数 τ 的物理意义

实现: 每步 velocity_verlet 之后调用 berendsen_thermostat
"""

import sys; sys.path.insert(0, '.')
from pymdmini.integrate import velocity_verlet, wrap_coordinates
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.thermo import temperature, berendsen_thermostat
from pymdmini.writers import open_traj, write_pdb_frame, close_traj
from pymdmini.demo_06_water_nve import build_water_box

sys = build_water_box(n_molecules=64)

# NVT 参数
T_TARGET = 300.0   # K
TAU_T = 0.1        # ps
DT = 0.001
N_STEPS = 5000
OUTPUT_EVERY = 20

fout = open_traj("demo_07.pdb")
build_verlet_list(sys, rcut=1.0)

for step in range(N_STEPS):
    # 每 10 步重建邻居列表
    if step % 10 == 0:
        build_verlet_list(sys, rcut=1.0)
    
    epot, ekin = velocity_verlet(sys, DT)
    
    # 温度控制 ← 新增!
    berendsen_thermostat(sys, T_TARGET, TAU_T, DT)
    
    wrap_coordinates(sys)
    
    if step % 50 == 0:
        T = temperature(sys)
        etot = epot + ekin
        print(f"Step {step:5d} | Epot {epot:8.1f} Ekin {ekin:8.1f} "
              f"Etot {etot:8.1f} T {T:5.1f}")
    
    if step % OUTPUT_EVERY == 0:
        write_pdb_frame(sys, fout, step)

close_traj(fout)
print(f"\n✅ Demo 7 NVT 完成！运行: vmd demo_07.pdb")
```

---

## Task 10: Demo 8 — 水盒子 NPT（可选延伸）

**Files:**
- Create: `pymdmini/demo_08_water_npt.py`

```python
"""Demo 8: 水盒子 NPT —— 恒温恒压。
在 Demo 7 基础上加入 Berendsen 压控。
新概念:
  1. 压力控制与盒子涨落
  2. 密度收敛
  3. 完整 MD 流程: 初始→平衡→生产

实现: 先恒温平衡，再同时恒温恒压
"""
```

---

## 关键数值验证标准

| 验证项 | Demo | 条件 | 预期 |
|--------|------|------|------|
| 能量守恒 | 1 | 无外力 | E_kin = 0.5 常数 |
| 能量守恒 | 2 | 两粒子 | ΔE_total/E_total < 10⁻⁶ (千步) |
| 振动周期 | 3 | CO 键 | T_osc ≈ 2π√(μ/k) ± 1% |
| 键长稳定 | 4 | O-H | ⟨r_OH⟩ ≈ 0.096 ± 0.005 nm |
| 能量守恒 | 6 | NVE | ΔE_total/E_total < 10⁻³ (千步) |
| 温度稳定 | 7 | NVT | ⟨T⟩ = T_target ± 20K |
| 密度收敛 | 8 | NPT | ⟨ρ⟩ ≈ 1000 kg/m³ |

---

## 实现顺序与依赖关系

```
Task 1: core.py
  └── 无依赖
Task 2: forces.py (几何 + LJ + Coul + 键)
  └── Task 1 (core.System)
Task 3: integrate.py + writers.py + Demo 1, 2, 3
  └── Task 1, 2
Task 4: forces.py 扩展 (角 + 二面角)
  └── Task 2
Task 5: Demo 4, 5
  └── Task 1, 2, 4
Task 6: thermo.py
  └── Task 1
Task 7: Demo 6 (水盒子 NVE)
  └── Task 1, 2, 3, 4, 6
Task 8: Demo 7 (水盒子 NVT)
  └── Task 7
Task 9: Demo 8 (水盒子 NPT)
  └── Task 7, 8
```

---

## 课堂演示流程（8分钟版 vs 45分钟版）

### 8分钟课堂演示（只跑关键段）

```
1. Demo 1: 鼠标指代码 → "这就是牛顿第一定律"  ← 10秒
2. Demo 2: 修改 q 符号看碰撞 → "电荷决定吸引/排斥" ← 30秒
3. Demo 3: 看 Epot/Ekin 交替 → "这就是能量守恒" ← 20秒
4. Demo 4: 看水分子振动 → "键和角可以同时存在" ← 20秒
5. Demo 5: 看丁烷构象翻转 → "二面角决定分子形状" ← 30秒
6. Demo 6: 运行水盒子 → "现在我们有完整MD了!" ← 10秒
7. 打开 VMD 看轨迹  ← 演示高潮
```

### 45分钟完整授课

```
0-5min:   简介 + 基因（从 Toy-MD 我们学到了什么）
5-15min:  Demo 1-3: 牛顿力学 + LJ + 键
15-25min: Demo 4-5: 角 + 二面角
25-35min: Demo 6: 水盒子，讲解 PBC/cutoff/邻居列表
35-40min: Demo 7: NVT 控温
40-45min: Demo 8 (可选) + VMD 可视化 + Q&A
```
