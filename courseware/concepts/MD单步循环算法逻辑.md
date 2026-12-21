# MD 单步循环逻辑：算法流程

> 整理时间：2026-07-23
> 用途：Lesson 1 C2 — cMD 的物理宇宙，演示单步循环
>
> **说明**：本文档整理 MD 模拟引擎中"单步循环"（one MD time step）的算法逻辑，即**先做什么、后做什么**。每个步骤对应一个物理操作。同时标注了哪些文献/资源中有可直接用于 PPT 的流程图。

---

## 一、MD 单步循环的核心逻辑（3 步）

MD 模拟中**每一步（time step）**的核心操作只有 3 步：

```
Step 1: 计算力（Compute Forces）
  ↓
Step 2: 更新位置与速度（Update Configuration）
  ↓
Step 3: 采样与输出（Sample & Output）
```

这三步反复执行，直到达到目标模拟步数。

---

## 二、GROMACS 手册中的官方算法（最权威）

GROMACS 2025.2 手册对全局 MD 算法的描述如下：

```
THE GLOBAL MD ALGORITHM
─────────────────────────────────────────────────────
1. 输入初始条件
    • 势能函数 V（作为原子位置的函数）
    • 所有原子的位置 r
    • 所有原子的速度 v
    ⬇

重复 2,3,4 直到达到所需步数：

2. 计算力
    F_i = -∂V/∂r_i
    = 非键对力 (LJ + Coulomb) + 键合力 (键/角/二面角) + 约束力/外力
    （可同时计算势能、动能、压力张量）
    ⬇

3. 更新构象
    通过数值求解牛顿运动方程模拟原子运动：
    d²r_i/dt² = F_i / m_i
    或等价形式：
    dr_i/dt = v_i ; dv_i/dt = F_i / m_i
    ⬇

4. （可选）输出
    写入位置、速度、能量、温度、压力等
```

**文献来源**：GROMACS 2025.2 手册，第 "Molecular Dynamics" 节
**链接**：[https://gromacs-manual.biophysics.kth.se/2025.2/reference-manual/algorithms/molecular-dynamics.html](https://gromacs-manual.biophysics.kth.se/2025.2/reference-manual/algorithms/molecular-dynamics.html)

---

## 三、Frenkel & Smit 教科书中的伪代码（经典）

出自 *Understanding Molecular Simulation*（第3版，2023）的 Algorithm 3：

```
Algorithm 3: A Simple Molecular Dynamics Program
─────────────────────────────────────────────────────
program md_simple
  call init              ← 初始化：位置、速度
  t = 0
  do while (t < tmax)    ← MD 主循环
    call force(f, en)    ← ① 计算力
    call integrate(f, en) ← ② 积分运动方程（更新位置/速度）
    t = t + delt
    call sample          ← ③ 采样（计算温度、压力等）
  enddo
  stop
end
```

**文献来源**：Frenkel & Smit, *Understanding Molecular Simulation*, 3rd ed., 2023, Algorithm 3, Section 3.2

---

## 四、更详细的单步循环（含内部子步骤）

如果把 Velocity Verlet 积分器展开，单步循环的完整逻辑如下：

```
┌──────────────────────────────────────────────────┐
│              MD 单步循环（完整流程）                │
├──────────────────────────────────────────────────┤
│                                                    │
│  ① 构建邻居列表（每 N 步重建一次，Verlet list）      │
│  ② 计算非键力（LJ + Coulomb，用邻居列表优化）       │
│  ③ 计算键合力（键伸缩 + 键角弯曲 + 二面角扭转）     │
│  ④ 计算约束力（SHAKE/LINCS，冻结键长）              │
│  ⑤ 计算温度/压力耦合（恒温器/恒压器）                │
│  ⑥ Velocity Verlet 积分：                            │
│     a. v(t+½Δt) = v(t) + ½·a(t)·Δt                │
│     b. r(t+Δt) = r(t) + v(t+½Δt)·Δt               │
│     c. 重新计算力 a(t+Δt) = F(t+Δt)/m              │
│     d. v(t+Δt) = v(t+½Δt) + ½·a(t+Δt)·Δt         │
│  ⑦ 采样与输出（能量、温度、压力、轨迹）              │
│                                                    │
└──────────────────────────────────────────────────┘
```

---

## 五、可直接用于 PPT 的图件资源

### 5.1 已下载的流程图

我已经将一个 MD 算法流程图 SVG 下载到授课辅助资料目录：

| 文件 | 路径 |
|------|------|
| `MD_single_step_loop_flowchart.svg` | `授课辅助资料/MD_single_step_loop_flowchart.svg` |

该 SVG 来自 [mejk.github.io/moldy](https://mejk.github.io/moldy/chapters/Numerical/md_algorithm.html) 的 Figure 8，包含完整的初始化→力计算→积分→输出的流程图。

### 5.2 推荐从以下文献中直接获取的图

| 优先级 | 文献 | 图号 | 内容 | 如何获取 |
|--------|------|------|------|---------|
| ⭐⭐⭐ | **GROMACS 2025.2 手册** | 全文 | "THE GLOBAL MD ALGORITHM" 文本流程图，可直接复制粘贴到 PPT 中排版 | [在线链接](https://gromacs-manual.biophysics.kth.se/2025.2/reference-manual/algorithms/molecular-dynamics.html) |
| ⭐⭐⭐ | **Frenkel & Smit *Understanding Molecular Simulation* 第3版** | Algorithm 3 | 经典伪代码，展示了 MD 主循环的 init→force→integrate→sample 结构 | 第 3 章第 3.2 节 |
| ⭐⭐ | **Frenkel & Smit 第3版** | Algorithm 5 | 力的计算子程序（详细到 LJ 和邻居列表） | 第 3 章 |
| ⭐⭐ | **Frenkel & Smit 第3版** | Algorithm 6 | Velocity Verlet 积分器实现 | 第 3 章 |
| ⭐⭐ | **Yesudasan, *Preprints* 2020** | Figure 2 | Python MD 代码的完整流程图，包含从初始化到输出的所有步骤 | [DOI: 10.20944/preprints202012.0179.v1](https://doi.org/10.20944/preprints202012.0179.v1) |

### 5.3 建议 PPT 呈现方式

**Slide 1: MD 单步循环核心逻辑（3 步）**

```
                  ┌───────────────┐
                  │  初始条件输入   │
                  │  r, v, V(r)   │
                  └───────┬───────┘
                          │
                          ▼
                  ┌───────────────┐
                  │  ① 计算力      │  ← 最耗时（>90% 时间）
                  │  F = -∇V(r)   │
                  └───────┬───────┘
                          │
                          ▼
                  ┌───────────────┐
                  │  ② 更新构象    │  ← Velocity Verlet
                  │  r(t+Δt), v(t+Δt) │
                  └───────┬───────┘
                          │
                          ▼
                  ┌───────────────┐
                  │  ③ 采样/输出   │  ← 每 N 步
                  │  E, T, P, 轨迹  │
                  └───────┬───────┘
                          │
                          └──────→ 回到 ①，直到完成 N 步
```

**Slide 2: 力计算的内部展开（展示给学员看最耗时的部分）**

```
          力计算 F = -∇V(r)
               │
      ┌────────┴────────┐
      │                 │
  非键力              键合力
      │                 │
  ┌───┴───┐         ┌──┴──┐
  │       │         │     │
  LJ    Coulomb    键    角    二面角
  势能    势能     伸缩   弯曲    扭转
```

---

## 六、关键文献

1. **GROMACS 2025.2 Manual**, "Molecular Dynamics" — [在线链接](https://gromacs-manual.biophysics.kth.se/2025.2/reference-manual/algorithms/molecular-dynamics.html)
2. **Frenkel & Smit**, *Understanding Molecular Simulation*, 3rd ed., 2023, Chapter 3 — 经典 MD 伪代码
3. **Yesudasan**, "Practical Implementation of Molecular Dynamics code for beginners using Python", *Preprints* 2020 — [DOI: 10.20944/preprints202012.0179.v1](https://doi.org/10.20944/preprints202012.0179.v1) — 含完整流程图
4. **Allen & Tildesley**, *Computer Simulation of Liquids*, 2nd ed., 2017, Chapter 2 — 标准参考
5. **Joseph**, "Molecular Dynamics Simulations Demystified: Principles and Algorithms", Duke QLS Center, 2025 — [PDF 讲义](https://qlscenter.duke.edu/files/2025/04/MD_I_shared.pdf)