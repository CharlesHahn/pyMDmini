# pymdmini 实现方案

> **历史文档说明（2026-07 初始实现计划）：** 本文档记录 pymdmini 最初的设计方案，部分内容已与当前实现不一致（Demo 5 拆分为 5a H₂O₂ proper 与 5b NH₃ improper、Demo 6–8 已改为 125 Ar LJ 流体、并新增真空水团簇实验 Demo）。当前行为与文档请以 `pymdmini/README.md` 和源码为准。

## 零、对 Toy-MD 的评估（作为参考）

优势：
- 代码极简（~300行），单文件可读
- PDB 多帧输出干净，PyMOL/VMD 直接看
- Berendsen 控温正确
- 主循环结构清晰：力 → 积分 → T → wrap

缺失/问题：
- **角度和二面角"只有列表，没有力计算"**——make_angles() 生成角列表后被当成键处理（2体），角度势能完全没实现
- **积分器不是 Velocity Verlet**——实际是 v_new = λ(v + F·Δt/m), r += v_new·Δt，能量守恒差
- **无 neighbor list**——暴力 O(N²)
- **cutoff 固定为 0.9×half_box_min**，不可调
- **无静电独立处理**——LJ+Coulomb 混在一起

借鉴的：
- PDB 写入方式（TITLE→CRYST1→MODEL→ATOM→ENDMDL）
- 主循环的"力→积分→T→wrap"四步结构
- 参数读取的简单 key-value 方式

---

## 一、物理第一性原理 → 代码映射

### 1.1 核心物理链（不可压缩的最小集合）

```
牛顿第二定律（向量形式）:
  F = ma

势能力推导:
  F = -∇U(r)
  
Velocity Verlet 积分（辛算法，保相空间体积）:
  Step 1: v(t + ½Δt) = v(t) + ½·a(t)·Δt          ← 半步加速
  Step 2: r(t + Δt)  = r(t) + v(t + ½Δt)·Δt        ← 全步位移
  Step 3: a(t + Δt)  = F(r(t+Δt)) / m              ← 新位置算新力
  Step 4: v(t + Δt)  = v(t + ½Δt) + ½·a(t+Δt)·Δt   ← 半步校正
```

为什么 Velocity Verlet 而非 Toy-MD 的 Euler：
- 辛积分器保证长时间能量无漂移（与 C2 Part B 刘维尔定理对应）
- 时间反演对称
- 标准代码：Swope et al., JCP 1982

### 1.2 势能函数链（按体数排列）

| 体数 | 类型 | 公式 | 出现在 Demo |
|------|------|------|------------|
| 2 | Lennard-Jones | U=4ε[(σ/r)¹²−(σ/r)⁶] | 2, 6, 7, 8 |
| 2 | Coulomb | U=ke·qᵢqⱼ/r | 2, 6, 7, 8 |
| 2 | 键伸缩 | U=½·k_b·(r−r₀)² | 3, 4, 5, 6, 7, 8 |
| 3 | 键角弯曲 | U=½·k_θ·(θ−θ₀)² | 4, 5, 6, 7, 8 |
| 4 | 二面角扭转 | U=k_φ·[1+cos(n·φ−δ)] | 5 |

### 1.3 最小数据模型

```python
# 一个粒子的全部信息（7个标量 → 3个向量 + 2个标量）
粒子 {
    质量 m: float          # 标量
    电荷 q: float          # 标量
    位置 r: [x, y, z]      # 3-向量
    速度 v: [vx, vy, vz]   # 3-向量
    力   f: [fx, fy, fz]   # 3-向量（每步重算）
}

# 拓扑（只有有键的 Demo 3-8 才需要）
拓扑 {
    键:      [(i, j, k_b, r₀), ...]
    角:      [(i, j, k, k_θ, θ₀), ...]
    二面角:  [(i, j, k, l, k_φ, n, δ), ...]
    排除列表: [{i: [j, k, ...]}, ...]  # 1-2, 1-3 排除
}

# 模拟盒子（Demo 6-8 才需要）
盒子 {
    边长 L: float          # 立方盒
    体积 V = L³
}
```

### 1.4 单位制（与 GROMACS 兼容，方便取真实参数）

```
长度:   nm        (PDB输出时 ×10 → Å)
能量:   kJ/mol
质量:   g/mol (Dalton)
时间:   ps
电荷:   e (元电荷)
温度:   K
k_B = 0.008314462618 kJ/(mol·K)
ke  = 138.935458 kJ·nm/(mol·e²)   # 1/(4πε₀)
```

---

## 二、引擎模块设计

### 2.1 文件树

```
pymdmini/
│
├── __init__.py          # 空
├── core.py              # Particle, System 类（数据容器）
├── forces.py            # 💎 核心：所有势能函数 + 力计算
├── integrate.py         # Velocity Verlet 积分器
├── thermo.py            # 温度/压力/控温控压
├── writers.py           # PDB 多帧输出
│
├── demo_01_inertia.py        # 1粒子: 惯性运动
├── demo_02_nonbonded.py      # 2粒子: LJ+Coulomb
├── demo_03_bond.py           # 2粒子: 键伸缩
├── demo_04_angle.py          # 3粒子: 键角
├── demo_05_proper_h2o2.py    # 4原子: proper 二面角 (H₂O₂)
├── demo_05_improper_nh3.py   # 4原子: improper 二面角 (NH₃)
├── demo_06_water_nve.py      # 125 Ar LJ 流体: NVE (PBC+cutoff+邻居列表)
├── demo_06_water_vacuum.py   # (实验) 真空水团簇: 无 PBC 对照
├── demo_07_water_nvt.py      # 125 Ar LJ 流体: NVT (+Berendsen)
└── demo_08_water_npt.py      # 125 Ar LJ 流体: NPT (+Berendsen barostat)
```

### 2.2 各模块接口设计

#### `core.py` — 数据容器

```python
class Particle:
    """一个粒子的全部信息"""
    def __init__(self, name: str, mass: float, charge: float,
                 r: list, v: list):
        self.name = name     # 如 "OW", "HW1", "C"
        self.mass = mass     # g/mol
        self.charge = charge # e
        self.r = np.array(r, dtype=float)  # 位置 [nm]
        self.v = np.array(v, dtype=float)  # 速度 [nm/ps]
        self.f = np.zeros(3, dtype=float)  # 力 [kJ/(mol·nm)]

class System:
    """模拟系统容器"""
    def __init__(self, box_length: float = None):
        self.particles: list[Particle] = []
        self.box = box_length  # 立方盒边长 [nm], None = 无PBC
        self.step = 0
        
        # 拓扑（可选）
        self.bonds = []      # [(i, j, k_b, r0), ...]
        self.angles = []     # [(i, j, k, k_theta, theta0), ...]
        self.dihedrals = []  # [(i, j, k, l, k_phi, n, delta), ...]
        self.exclusions = {} # {i: {j, k, ...}} 排除的原子索引 (未实现; Demo 中构造 pairs 时手动跳过 1-2/1-3)
        
        # 邻居列表（可选）
        self.pairs = []      # [(i, j), ...] 当前非键对
    
    def add_atom(self, name, mass, charge, r, v):
        idx = len(self.particles)
        self.particles.append(Particle(name, mass, charge, r, v))
        return idx
    
    @property
    def natoms(self): return len(self.particles)
    
    @property
    def masses(self): return np.array([p.mass for p in self.particles])
```

设计理由：**不用 dict/class 包装粒子属性数组，而是粒子列表**。虽然 numpy 向量化效率稍低，但教学上每个粒子独立、对 `particles[i]` 索引比 `positions[i]` 更直观，且 Demo 1-5 粒子数 ≤4，根本不需要向量化优化。

#### `forces.py` — 势能与力

每个函数同时返回**势能（标量）**和**力（向量累加到入参 force 数组）**。

```python
def lj_force(r_ij: float, sigma: float, epsilon: float)
    → f_mag: float, energy: float
    """LJ 力幅值和势能。f_mag 为正=排斥，负=吸引。
    公式: U=4ε[(σ/r)¹²-(σ/r)⁶]
         f = 24ε·[2(σ/r)¹²-(σ/r)⁶] / r²   (标量)
    """

def coulomb_force(r_ij: float, qi: float, qj: float)
    → f_mag: float, energy: float
    """库仑力幅值和势能。
    公式: U=ke·qi·qj/r
         f = -ke·qi·qj/r²
    """

def bond_force(r_ij: float, k_b: float, r0: float)
    → f_mag: float, energy: float
    """键伸缩力的幅值。
    公式: U=½·k_b·(r-r₀)²
         f = -k_b·(r-r₀)/r
    """

def angle_force(r_ij, r_kj, k_theta, theta0)
    → f_i: np.array, f_k: np.array, energy: float
    """键角力（返回中心原子 j 两侧的原子 i, k 的力向量）。
    公式: U=½·k_θ·(θ-θ₀)²
         力方向从 θ 对原子坐标求导得到。
    
    关键实现：通过角向量计算
      cosθ = (r_ji·r_jk) / (|r_ji|·|r_jk|)
      dU/dr_i = -k_θ·(θ-θ₀) · dθ/dr_i
    """

def dihedral_force(r_ij, r_jk, r_kl, k_phi, n, delta)
    → f_i, f_j, f_k, f_l: np.array, energy: float
    """二面角力（四个原子的力向量）。
    公式: U=k_φ·[1+cos(n·φ-δ)]
    
    关键实现：通过叉积计算 φ
      n1 = r_ij × r_jk
      n2 = r_jk × r_kl
      φ = atan2(|r_jk|·n1·n2, (n1×n2)·r_jk)
      力的方向通过链式法则求导，参考:
      Blondel & Karplus, JCC 1996
    """

def compute_forces(system: System):
    """遍历所有相互作用，累加各原子上的力。
    执行顺序：
      1. 清零所有粒子的 force
      2. 非键对: LJ + Coulomb（若 PBC 则最小镜像）
      3. 键: 所有 bond 项
      4. 角: 所有 angle 项
      5. 二面角: 所有 dihedral 项
      6. （可选）1-4 非键缩放
    → epot: float    # 总势能
    """
    # 清零
    for p in system.particles:
        p.f[:] = 0.0
    epot = 0.0
    
    # 非键
    for i, j in system.pairs: ...
    
    # 键
    for i, j, k_b, r0 in system.bonds: ...
    
    # 角
    for i, j, k, k_th, th0 in system.angles: ...
    
    # 二面角
    for i, j, k, l, k_ph, n, delta in system.dihedrals: ...
    
    return epot
```

教学要点（注释会在源码中体现）：

```
# 力的方向通过叉积判断
# LJ力: 两粒子连线方向
# 键力: 沿键方向，指向平衡位置
# 角力: 垂直于键向量方向，使角趋向θ₀
# 二面角力: 围绕中心键的扭转方向
```

#### `integrate.py` — Velocity Verlet

```python
def velocity_verlet(system: System, dt: float):
    """一步 Velocity Verlet 积分。
    
    公式（四步）:
    (1)  v ← v + ½·a·Δt               [半步加速]
    (2)  r ← r + v·Δt                  [全步位移]
    (3)  重新计算力 F(r_new)           [新位置新力]
    (4)  v ← v + ½·a_new·Δt           [半步校正]
    
    物理量:
      a = F/m
      E_kin = ½Σmᵢ·vᵢ²
    """
    # (1) 半步加速: v(t+½Δt) = v(t) + ½a(t)Δt
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt
    
    # (2) 全步位移: r(t+Δt) = r(t) + v(t+½Δt)·Δt
    for p in system.particles:
        p.r += p.v * dt
    
    # (3) 新位置算新力: a(t+Δt)
    epot = compute_forces(system)
    
    # (4) 半步校正: v(t+Δt) = v(t+½Δt) + ½a(t+Δt)·Δt
    for p in system.particles:
        p.v += 0.5 * p.f / p.mass * dt
    
    # 计算动能
    ekin = 0.0
    for p in system.particles:
        ekin += 0.5 * p.mass * (p.v @ p.v)
    
    system.step += 1
    return epot, ekin
```

#### `thermo.py` — 控温控压

```python
K_B = 0.008314462618  # kJ/(mol·K)

def temperature(system):
    """T = 2·Ekin / (N_f·kB)，N_f = 3N-3 (去除整体平动)"""
    ...

def berendsen_thermostat(system, T_target, tau, dt):
    """λ = √[1 + (dt/τ)·(T₀/T - 1)]
    所有速度乘以 λ
    """
    ...

def berendsen_barostat(system, P_target, tau_P, dt):
    """各向同性压控，缩放盒子边长和粒子坐标"""
    ...
```

#### `writers.py` — PDB 多帧输出

```python
def write_pdb_frame(system, fout):
    """写入一帧 PDB（MODEL/ENDMDL 包裹）。
    
    CRYST1 从 box_length 换算（×10 → Å）
    ATOM 记录从 particles 读取（坐标 ×10 → Å）
    """
    ...

def open_traj(filename):
    """打开多帧 PDB 文件"""
    return open(filename, 'w')

def close_traj(fout):
    fout.close()
```

---

## 三、Demo 脚本的物理叙事（9 个教学演示 + 真空水团簇实验）

### Demo 1: 惯性运动（1粒子，初始静止）

```
物理: 无外力 → F=0 → a=0 → v=0 → 静止不动
概念: 牛顿第一定律、时间步长对轨迹的影响
初始条件: r=(0,0,0), v=(0,0,0)
输出: 粒子静止在原点
终端: E_pot=0, E_kin=0, E_total=0 (守恒!)
```

### Demo 2: LJ+Coulomb（2粒子）

```
物理: 两粒子间相互作用力 → 吸引或排斥
概念: 势能曲线、力的方向、碰撞
参数: 同种电荷(排斥) vs 异种电荷(吸引)
关键演示: 修改 σ/ε/q 看轨迹变化
终端: E_pot+E_kin=E_total 守恒
```

### Demo 3: 键伸缩（2粒子）

```
物理: 谐振子 U=½k(r-r₀)²
概念: E_pot ↔ E_kin 周期性转换、振动频率与 k/m 关系
关键演示: 初始拉伸后释放 → 简谐振动
终端: 两大一小三种能量交替
```

### Demo 4: 键角（3粒子，水分子）

```
物理: 三个原子：2键+1角
概念: 角度自由度、弯曲振动
体系: 水分子 O-H 键 + H-O-H 角
终端: 键长在小范围波动，角在平衡值附近振动
```

### Demo 5: 二面角（4原子，H₂O₂ / NH₃）

```
5a H₂O₂ proper dihedral (H1-O1-O2-H2):
  物理: 4个原子：3键+2角+1 proper 二面角
  势能: U=k[1+cos(nφ-δ)], n=2, δ=π (极小 0°/180°, 极大 90°)
  初始: φ≈60°, 给 H2 初速度激发扭转
  关键演示: φ 随时间变化，观察扭转振动

5b NH₃ improper dihedral (H1-H2-H3-N):
  物理: 4个原子：3键+3角+1 improper 二面角
  势能: U=½k(χ-χ₀)², 谐振子
  初始: 平衡金字塔构型 (N 在 H 平面之上 +z≈+0.036 nm)
  关键演示: N 在平衡位置附近振动 (不穿越平面)
```

### Demo 6: LJ 流体 NVE（125 Ar）

```
物理概念爆发:
  1. PBC + 最小镜像 — 模拟无限体系
  2. cutoff — 有限范围算非键
  3. 邻居列表 — Verlet 列表优化
  4. LJ 流体拓扑 — 125 个 Ar 粒子（无键/角），LJ 非键相互作用
  5. 整体能量守恒 — 验证积分器正确性

初始条件: 125 Ar 立方盒 (L=2.5 nm, 网格 + 随机微扰, 300K Maxwell-Boltzmann)
输出: 多帧 PDB 轨迹 + CSV，终端定期打印 E_pot, E_kin, E_total, T
关键演示:
  - 打开轨迹 → 看到 LJ 粒子运动
  - E_total 守恒验证 → "我们的积分器是正确的"
  - 对比 O(N²) vs 邻居列表耗时 → 理解优化
```

### Demo 7: LJ 流体 NVT（125 Ar）

```
在前一步基础上: 加入 Berendsen 恒温器
新概念: 温度控制、系综、热浴耦合
参数: T_target=300K, τ_T=0.2ps
终端: T 稳定在 300K 附近
关键演示: 温度从初始分配的 Maxwell-Boltzmann 松弛到目标温度
```

### Demo 8: LJ 流体 NPT

```
在前一步基础上: 加入 Berendsen 压控
新概念: 压力控制、盒子涨落
参数: P_target=1bar, τ_P=1.0ps
终端: 盒边长在平衡值附近波动
关键演示: 盒长与密度在 NPT 下达到平衡（LJ Ar 模型，非水）
```

---

## 四、Demo 间的关系图

```
                      ┌─────────────────────┐
                      │   Demo 1: 1粒子     │
                      │  "牛顿第一定律"      │
                      └─────────┬───────────┘
                                │ 加第二个粒子
                      ┌─────────▼───────────┐
                  ┌───┤   Demo 2: 2非键粒子 ├───┐
                  │   │  "LJ + Coulomb"     │   │
                  │   └─────────┬───────────┘   │
                  │             │               │
        加共价键    │     加harmonic约束        │
          ┌────────▼──┐   ┌─────▼──────┐       │
          │ Demo 3:   │   │ 后3个Demo   │       │
          │ 键伸缩    │   │ 用同一引擎  │       │
          │ "谐振子"  │   │ 逐步加功能  │       │
          └────┬───────┘   └────────────┘       │
               │ 加第三个原子                    │
          ┌────▼───────┐                        │
          │ Demo 4:    │                        │
          │ 键角 (H₂O) │                        │
          └────┬───────┘                        │
               │ 加第四个原子                    │
          ┌────▼───────┐                        │
          │ Demo 5:    │                        │
          │ 二面角     │                        │
          └────────────┘                        │
                                                │
               ┌────────────────────────────────┘
               ▼
     ┌─────────────────────────────────────────────┐
     │  Demo 6: LJ 流体 NVE (125 Ar)               │
     │  "PBC + cutoff + 邻居列表 + 全部力"          │
     ├─────────────────────────────────────────────┤
     │  Demo 7: LJ 流体 NVT (+ Berendsen)          │
     ├─────────────────────────────────────────────┤
     │  Demo 8: LJ 流体 NPT (+ Berendsen barostat)  │
     └─────────────────────────────────────────────┘
```

---

## 五、每个 Demo 脚本的骨架规范

每个 Demo 脚本结构完全一致，学生只需关注**当前段落的物理**：

```python
# demo_NN_name.py
"""单行物理描述。
三行教学目标。
"""

import numpy as np
import sys; sys.path.insert(0, '../')
from pymdmini.core import System
from pymdmini.forces import compute_forces, build_verlet_list
from pymdmini.integrate import velocity_verlet
from pymdmini.thermo import temperature, berendsen_thermostat
from pymdmini.writers import open_traj, write_pdb_frame, close_traj

# ============ 1. 造系统 ============
sys = System(box_length=None)  # 无PBC

# Demo 1: 一个粒子
idx = sys.add_atom(name="X", mass=1.0, charge=0.0,
                   r=[0.0, 0.0, 0.0], v=[1.0, 0.0, 0.0])

# Demo 3+: 加拓扑
# sys.bonds.append((0, 1, k_b=300000.0, r0=0.1))

# ============ 2. 参数 ============
DT = 0.001  # ps
N_STEPS = 500
OUTPUT_EVERY = 5

# ============ 3. 模拟 ============
fout = open_traj("demo_NN.pdb")

for step in range(N_STEPS):
    # 一步积分（内部调用 compute_forces）
    epot, ekin = velocity_verlet(sys, DT)
    etot = epot + ekin
    
    # 状态报告
    if step % 10 == 0:
        T = temperature(sys)
        print(f"Step {step:4d} | Epot {epot:8.3f} Ekin {ekin:8.3f} "
              f"Etot {etot:8.3f} T {T:5.1f}")
    
    # 输出
    if step % OUTPUT_EVERY == 0:
        write_pdb_frame(sys, fout)

close_traj(fout)
print(f"✅ 完成！运行: vmd demo_NN.pdb")
```

---

## 六、与 Toy-MD 的关键差异

| 项目 | Toy-MD | pymdmini（本引擎） |
|------|--------|-------------------|
| 积分器 | 类 Euler | **Velocity Verlet** (四步) |
| 角势能 | ❌ 未实现 | ✅ U=½k(θ-θ₀)² |
| 二面角 | ❌ 未实现 | ✅ U=k[1+cos(nφ-δ)] |
| 邻居列表 | ❌ O(N²) | ✅ Verlet 列表 |
| Cutoff | 自动 = 0.9×½box | ✅ 用户指定 + 开关 |
| 单位 | nm + kJ/mol（隐含） | nm + kJ/mol（显式常数） |
| Demo 递进 | ❌ 直接给整盒CO₂ | ✅ 9 个教学 Demo (1→2→3→4→5a/5b→6→7→8) + 真空水团簇实验 |
| 结构设计 | 多文件互相导入 | 分层模块，Demo 独立可运行 |

---

## 七、关键数值验证标准

每个 Demo 内置自检指标：

```
Demo 1:  E_kin=0 常数, E_pot=0, 位置不变 (v=0)
Demo 3:  简谐振动周期 T_osc = 2π√(μ/k), μ = m₁m₂/(m₁+m₂)
Demo 6:  ΔE_total / E_total < 10⁻³ (千步), 验证积分器保守性
Demo 7:  ⟨T⟩ = T_target ± 10K (百步滑动平均)
Demo 8:  LJ Ar NPT 盒长/密度趋近平衡 (非水)
```

---

## 八、实现顺序

```
第1层: core.py → forces.py (LJ+Coulomb+键)
第2层: integrate.py → Demo 1, 2, 3
第3层: forces.py (角+二面) → Demo 4, 5
第4层: writers.py → 完善 PDB 输出
第5层: 邻居列表 + PBC → Demo 6
第6层: thermo.py → Demo 7, 8
```
