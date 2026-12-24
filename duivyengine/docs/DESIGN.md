# DuIvyEngine 设计文档：教学原生 MD 引擎与内容驱动的演示平台

> 版本：v0.1（已实现，2026-12-21）
> 状态：v0.1 已交付；实际落地与设计草案的差异见 §13
> 来源：合并原 `TODO.md`、项目 [issue #1](https://github.com/CharlesHahn/pyMDmini/issues/1) 的构想，以及 2026-12 后续架构讨论。`TODO.md` 内容已并入本文。

---

## 0. 一句话定位

**做一个教学原生（teaching-native）的分子动力学引擎，加上通用的交互式 Web 运行时，再由完全独立的教学内容包来组织每一堂课。**

引擎与 Web 只提供"可能性"并开放每个阶段的信息；教学内容用简单的模板/声明式文件自由组织，引擎和 Web 负责呈现。

---

## 1. 核心判断：为什么要做"教学原生"引擎

### 1.1 从第一性原理拆解教学需求

一个有效的 MD 教学演示必须依次满足五个条件：

1. **物理是真的**：公式、力的方向、能量守恒、单位与常数不能错；错误会被可视化放大。
2. **过程是可见的**：每一步、每个力项、每个算法阶段都能被观察和解释，而不是黑箱输出。
3. **实验是可控的**：每个概念都能抽成独立可调的场景；改一个量，立刻看到因果变化。
4. **对比是可能的**：换系综、换参数、换力场、换势能模型，可以横向比较。
5. **内容是连贯的**：公式 → 代码 → 可视化 → 课件 → 练习共享同一份事实来源。

### 1.2 为什么通用引擎不能作为核心

OpenMM / GROMACS / AMBER / NAMD 等通用引擎是为 **production（算得准、算得快、算得大）** 设计的，与教学演示的目标不兼容：

- **计算过程是黑箱**：势能求值、力分解、邻居列表、积分器、恒温恒压、约束与能量累加被封装在编译内核/优化实现中，难以展示"先算什么、每项贡献多少、半步踢在哪里"。
- **抽象错位**：通用引擎要求 System / Topology / ForceField / Context / 文件格式等 production 抽象；教学需要的是"2 个原子、1 根键、1 个谐振子"这类可隔离的最小实验。
- **缺少教学级可观测与可控性**：需要逐阶段事件、能量/力/维里分项、暂停、单步、快照/恢复、可替换算法组件；通用引擎不原生提供，强行实现往往依赖后处理、monkey-patch 或 fork。
- **势能扩展门槛高**：临时写 toy 势能或接入 ML 势能对比，在通用引擎中通常涉及 C++/CUDA 插件或复杂配置，与"直观、透明、可改"冲突。
- **隐藏的工程妥协污染教学**：生产引擎的默认优化（截断、邻居表、PME、约束、混合精度、不同控温实现等）不利于对应教科书公式；教学反而要把这些妥协摊开讲。
- **部署与可复现性**：体量大、依赖多、版本差异大；教学引擎需要轻量、纯 Python + NumPy 可读、确定性、任何课堂电脑可运行。

因此，**教学引擎是一个领域专用引擎**：不是"缩小版 GROMACS"，而是围绕"概念可解释、过程可见、实验可控、势能可插拔"重新设计。

### 1.3 对引擎架构的硬性要求

| 教学诉求 | 引擎架构要求 |
|---|---|
| 每个概念都能单独讲、单独跑 | **概念即一级模块**：势能项、积分器、恒温/恒压、PBC/截断/邻居列表、约束、观测器等均为显式可插拔组件 |
| 过程看得见 | **白盒执行管线**：每个阶段产生结构化事件/状态，支持钩子、暂停、单步、快照/恢复、确定性重放 |
| 结果能解释 | **可观测量内生化**：能量分项、各原子力（可选）、维里、温度/压力、结构量统一产出，带单位与公式来源，可核对能量账本 |
| 实验可控 | **Scenario 化**：自由构造最小体系、参数范围、初值与种子、期望现象、自检条件，无需学习大型引擎文件格式 |
| 横向对比力场/ML | **统一 Potential/Term 接口**：经典力场、教学 toy 势能、ML 势能适配器共用契约，均可给出能量分项（尽量）、力与维里 |
| 内容不漂移 | **元数据同源**：概念/场景自描述，文档、图示、课件、Web 从同一份元数据与观测数据渲染 |

核心设计试金石：**"公式 → 代码/模块 → 执行阶段 → 可观测量 → 场景配置 → 教学内容" 必须由引擎原生打通。** 若讲清一个概念需要读编译内核、靠后处理凑数据或 UI 硬编码物理，则架构不合格。

---

## 2. 总体架构：引擎 / Web / 教学内容 三层解耦

### 2.1 架构总图

```text
                ┌────────────────────────────────────────────┐
                │            教学内容层 Content               │
                │  课程包 / 模板文件 / 叙事 / 布局 / 主题       │
                │  只依赖下方契约，不修改引擎和 Web 代码         │
                └───────────────┬────────────────────────────┘
                                │ 声明式绑定
                ┌───────────────▼────────────────────────────┐
                │           Web 运行时 Web Runtime            │
                │  通用 Blocks：叙事、控件、Mol*、图表、对比、   │
                │  测验、导出；无任何具体课程/物理公式硬编码     │
                └───────────────┬────────────────────────────┘
                                │ 能力/事件契约
                ┌───────────────▼────────────────────────────┐
                │            教学原生引擎 Engine               │
                │  模块化势能项 / 白盒管线 / 阶段事件 /         │
                │  观测数据 / Scenario / 可选势能插件           │
                └────────────────────────────────────────────┘
```

依赖方向严格单向：  
`Content → Web Block Schema / Engine Capability Schema`；  
`Web → Engine Capability / Event API`；  
**引擎不知道具体课程，Web 不知道具体课程，内容不需要改动引擎或 Web。**

### 2.2 三层职责

| 层 | 负责 | 不负责 |
|---|---|---|
| **Engine** | 物理正确性、可组合势能项、分阶段执行、观测/事件数据、场景执行、确定性、诊断 | 页面、布局、教学叙事、具体某一堂课 |
| **Web Runtime** | 通用交互组件（Mol*、图表、参数控件、模拟控制、文本/Math、对比、导出）、加载内容包、订阅引擎事件、主题渲染 | 物理公式、势能实现、具体课程内容硬编码 |
| **Content** | 选择与组织知识点、叙事、实验参数、图示/问题/自检、课堂流程 | 修改核心代码、绕过契约直接访问引擎内部对象 |

### 2.3 三份核心契约（必须版本化）

1. **Engine Capability & Event Schema**
   - 能力描述：模块/势能项/积分器/恒温器/观测量的 id、类型、参数（名称、单位、范围、默认值、步长、说明）、公式、文献、源码定位、依赖/约束、预设。
   - 阶段事件/状态流：每阶段事件名、字段、单位、采样策略、可订阅过滤规则。
   - 场景配置：体系、拓扑、力场/势能组合、参数、系综、输出、随机种子。
2. **Web Block Schema**
   - 通用块列表与配置 schema（每个块消费哪些能力/事件/数据字段）。
   - 主题、布局、样式变量与交互约定。
3. **Content Package Schema**
   - 课程包目录结构、front matter、声明式块、场景引用/内联覆盖、变量插值、资源（图片/数据/插件）引用、版本要求、校验规则。

契约必须有 semantic version、校验器与兼容策略，保证课程包独立演进。

---

## 3. 引擎设计（Engine）

### 3.1 设计支柱

1. **概念即模块**：势能项、积分器、热力学/恒温恒压、邻居列表/截断策略、PBC、约束、观测量均为显式组件，带教学元数据。
2. **白盒管线**：显式阶段（邻居表构建 → 各势能项力/能/维里 → 积分半步 → 位移 → 新力 → 校正 → 控温/控压 → 采样），每阶段可观测、可挂钩、可替换；支持暂停、单步、快照/恢复。
3. **观测内生化**：总能量/动能/各势能项能量/力/维里/温压/结构量统一输出；能量账本自洽（分项和 = 总势能）；所有量带单位与公式出处。
4. **教学元数据自带**：每个能力自带概念标签、参数约束、公式、文献、代码定位、常见误区/诊断提示；供 Web 自动生成控件、供内容引用、供文档生成。
5. **势能统一接口**：经典力场组件、toy 势能、ML 势能 adapter 共用 `Potential/Term` 契约；支持能量分项、力、维里与元数据；ML 作为可选外围依赖。
6. **诊断与护栏**：步长稳定性、能量漂移、截断/邻居列表效应、控温控压近似、维里分解等自动提示，把工程妥协显性化。
7. **核心轻量**：纯 Python + NumPy、零第三方依赖、可读可改；Web/绘图/ML/分析全部外围可选。

### 3.2 阶段事件与观测数据

引擎对外暴露的不仅是总能量/坐标，还包括（按需订阅/采样）：

- 阶段事件：邻居列表重建、各势能项计算、半步加速、位置更新、新力计算、半步校正、恒温缩放（λ、前后温度）、恒压缩放（μ、前后盒子）、约束等；
- 观测数据：能量分项、总能、动能、温度、压力/维里、结构量（键长、键角、二面角、RDF、RMSD 等可扩展）；
- 控制原语：start/step/pause/resume/reset/snapshot/restore/set_params；
- 确定性：显式随机种子、单/双精度约定、可重放。

### 3.3 统一势能接口与多力场 / ML 势能

```text
PotentialTerm / ForceField
  ├─ metadata: id, formula, parameters(units/ranges/defaults), citation, source_ref
  ├─ evaluate(state) -> {total_energy, term_energies, forces, virial, ...}
  ├─ presets: classical (Ar LJ, SPC/E, generic valence ...), toy, ML adapters
  └─ diagnostics / validation hooks
```

- 经典力场预设通过注册表组合；教学 toy 势能可用极短代码定义并接入。
- ML 势能（MACE / NequIP / ANI / ONNX 等）作为可选适配器接入，不在核心依赖中；需声明 PBC、单位、精度、支持原子类型等契约。
- 同一 Scene/Scenario 可替换势能实现并对比，支撑"多力场横向讲清楚"与"对接 ML 势能前沿"。

### 3.4 Scenario 与教学元数据

- Scenario 描述一个可运行实验：体系构建、力场/势能、参数（含范围/预设）、系综/时间步、观测量、期望现象、自检条件、概念标签。
- 场景与教学元数据是内容层、Web、文档与测试的共同引用对象。
- 旧版 `pymdmini`（已归档为 `courseware/legacy_pymdmini/`）保留优点（纯 Python、一公式一函数、显式单位、递进 Demo），新内核逐步重建为上述教学原生架构。

---

## 4. Web 设计（Web Runtime）

### 4.1 通用组件（Blocks）

- 文本/Markdown/LaTeX 叙事、旁白/提示、术语卡；
- 参数面板（从引擎能力元数据自动生成滑块/输入/预设）；
- 模拟控制（运行/暂停/单步/重置/快照/恢复）；
- **Mol\* 3D 视图**（结构/多帧轨迹、盒子、选择、高亮、力/能量着色等）；
- 实时图表（能量分项、温度/压力、维里、结构量；环形缓冲/下采样/同步游标）；
- 对比面板（系综/参数/力场/经典 vs ML 势能）、阶段时间线/检视器；
- 测验/自检、表格、导出（图片、CSV、轨迹、配置/回放）。

### 4.2 服务与数据流

- 后端负责场景/内容加载、能力校验、模拟会话管理（进程/任务隔离）、指令通道与事件/帧流（WebSocket/SSE 或等价协议）。
- 前端通用组件根据 Block Schema 与 Content 描述自动装配，订阅引擎事件；**不在前端实现物理计算或补算观测数据**。
- 内容包可通过声明的 capability/requires 做兼容性校验。

### 4.3 边界

- Web 核心不包含具体课程页面、不硬编码物理公式、不依赖特定力场实现细节。
- 特殊呈现可通过内容包携带的轻量 Widget 插件扩展，核心组件保持通用。

---

## 5. 教学内容层（Content）

### 5.1 内容包形态

推荐用 **Markdown + YAML front matter + 声明式块指令** 的课程包（具体语法在 P0/P1 定稿），强调：

- 声明式、可 diff、可版本管理；
- 教师只需写内容与简单绑定，不改引擎/Web 代码；
- 一个内容包可包含：课程元数据、章节/块序列、场景引用/内联参数覆盖、图表/3D 绑定、问题/自检、资源文件、可选局部插件。

示意（非最终语法）：

```markdown
---
id: dihedral-torsion
title: 二面角与扭转势垒
requires:
  engine: ">=1.0"
  blocks: [narrative, simulation, molstar, chart, callout]
---

# 为什么需要二面角

（Markdown/LaTeX 讲解……）

::: simulation
scenario: h2o2-dihedral
controls: [k_phi, n, delta]
:::

::: molstar
bind: frame
:::

::: chart
series: [energy.terms.dihedral, energy.kinetic]
x: time
:::
```

### 5.2 模板与主题分离

- **内容模板**（Content Template）：决定"讲什么、按什么顺序、用哪些块、引用哪些场景"。
- **视觉主题**（Theme）：决定配色、字体、布局样式；不改变教学逻辑。
- **场景资源**（Scenario）：可被多个内容模板复用，也可在内容内联覆盖参数。

### 5.3 应对"每次教学内容差异极大"

- 绝大多数差异通过**块组合 + 参数预设 + 主题模板**解决，零代码。
- 少数特殊交互需求通过内容包级插件（自定义 Widget / 轻量势能模块）扩展，核心引擎与 Web 核心不变。
- 内容可多端渲染：交互式 Web 为主，同一内容 AST 支持静态文档/幻灯片/离线回放导出。

### 5.4 内容工具链

- schema 校验器（检查 capability、block 参数、字段、单位、版本要求，定位到文件/行）；
- 本地预览/热重载；
- 静态构建/导出；
- 课程包模板与示例库；
- CI 检查文档/场景/代码之间的一致性。

---

## 6. 技术架构与技术栈

### 6.1 选型总览

| 层 | 推荐技术 | 说明 |
|---|---|---|
| 引擎核心 | Python 3.10+、NumPy | 纯 Python + NumPy，核心零其他科学计算依赖；单一发行包 `duivyengine`（DuIvyEngine）同时包含 engine、web（backend + frontend）、content、schema，重依赖放可选 extras |
| 共享契约 | JSON Schema + 运行时校验 | 实际交付 `scenario.schema.json` / `lesson.schema.json` + Python 手工校验（无额外 schema 依赖）；内容与接口契约见 `docs/IMPLEMENTATION.md` |
| Web 后端 | FastAPI + Uvicorn + Jinja2 + REST 动态轮询 | 会话在后台线程中运行（Condition 控制暂停/单帧步进/归零/演示节奏），避免进程序列化与平台复杂度；阻塞端点放入线程池 |
| Web 前端 | Jinja2 模板 + 原生 HTML / CSS / ES Modules | 无 Node 构建步骤、无 `src/`/`dist/`；模板与静态资源直接随 Python 包分发、由后端静态服务 |
| 3D 引擎 | Mol*（静态资源随包） | 单实例加载单帧 PDB，帧更新保持相机，周期盒子通过取消隐藏 `model-unitcell-3d` 显示；白色舞台（`#ffffff`）；**原生控件已恢复**（DII 风格：`layoutShowControls: false` 初始收起，`layoutShowLeftPanel/Sequence: true`、`collapseLeftPanel: true`、`collapseRightPanel: false`；viewport 的 controls/settings/reset/screenshot/expand/fullscreen 按钮启用；初始仅显示画布与视口按钮列，点击 Toggle Controls Panel 展开右侧 Controls/Structure Tools、左侧条与顶部 Sequence；Settings/Controls Info 浮层可用；native animation/trajectory 开关禁用，因帧以单帧 PDB 更新） |
| 实时图表 | 自研 Canvas2D 图表 | 无第三方图表库/CDN；高 DPI、多序列、悬停读数、图例开关、实时追加与回放光标 |
| 内容渲染 | JSON 课程/场景 + HTML 叙事片段 | `content/lessons/<id>/{scenario,lesson}.json`；lesson 的 sections 为受信 HTML 片段（外部内容需自行保证可信） |
| 内容工具链 | Python 包内 registry + `die validate` | 内置/外部内容校验、场景发现与元数据输出由包内提供 |
| 测试 | pytest + Edge 无头实机验收 | 引擎数值/安全/内容/API/CLI/目录浏览/可调输出间隔测试 189 项（engine 98 + content 24 + web_cli 67）；Mol*/交互/主题/响应式用 Windows Edge 实机验证 |
| 工程工具 | `ruff`、GitHub Actions | 纯 Python 打包/环境（uv 或 pip）；无 Node 构建链；离线课堂需全部静态资源本地打包 |

### 6.2 Engine 技术架构

```text
engine/
  core.py        Particle, System, Topology, 单位/常数, RNG(Generator), 状态快照
  potentials.py  PotentialTerm 协议、力场组合、toy 势能、ML adapter 协议
  ensembles.py   Integrator, Thermostat, Barostat, Constraints（可插拔）
  geometry.py    PBC、最小镜像、邻居列表/截断策略、距离/角度/二面角
  observables.py 能量分项、力、维里、温度/压力、结构量、诊断
  pipeline.py    白盒阶段管线、阶段事件、钩子、暂停/单步/快照
  scenario.py    Scenario 执行、参数校验、随机种子、输出策略
  registry.py    能力元数据（参数/公式/单位/文献/源码定位）
```

关键设计：

1. **两层数值实现**：每个概念保留标量、逐公式、可读的"教学参考实现"作为事实基准；运行时用 NumPy 向量化/组合内核，通过有限差分与随机对拍保证一致。兼顾可读性与实时演示性能。
2. **统一 `PotentialTerm` 协议**：
   - 输入简化状态视图（位置、盒子、拓扑/参数等）；
   - 输出 `term_energy`（含分项）、`forces`（可含逐原子）、`virial`、`metadata`；
   - 参数、单位、范围、公式、文献、源码定位随组件注册；
   - 经典力场项、toy 势能、ML adapter 遵循同一协议；ML adapter 声明 PBC/原子类型/精度与设备要求。
3. **白盒管线事件**：纯 Python 同步回调/generator/轻量观察者（不把 asyncio 放进引擎）；阶段事件与字段版本化（`neighbor_built`、`term_evaluated`、`half_kick`、`position_updated`、`thermostat_applied`、`barostat_applied`、`observable_snapshot` 等）；`SimulationSession` 提供 `step/run/pause/snapshot/restore`；随机性通过显式 `np.random.Generator` / 种子注入。
4. **教学元数据内建**：组件/参数/观测量元数据供 Web 自动生成控件、内容模板引用、文档生成器消费。
5. **性能策略**：初期纯 Python + NumPy 支撑 125 粒子级课堂实时演示；未来在相同协议下可加可选加速后端（Numba/C/Cython），不改变教学语义。

### 6.3 契约层（duivyengine/schema）

- `scenario.schema.json`：体系/拓扑/势能/系综/参数/观测量/检查项；
- `lesson.schema.json`：课程叙事、思考题、分类与顺序。

落地方式：v0.1 采用"JSON Schema 文档 + 引擎运行时校验"双保险（`scenario.py` 校验类型/索引/参数/系综一致性/盒长与邻居安全等；schema 供外部工具与阅读）；后续迭代可再扩展能力/事件/Block 级 schema。

### 6.4 Web 技术架构

- **目录**：`web/backend/` 放 Python 后端（`duivyengine.web.backend`），`web/frontend/` 直接放浏览器可执行的静态前端源码与本地资源（HTML/CSS/ES Modules/vendor）；无 `src/`/`dist/`、无构建步骤，两者都位于包内并随 wheel 分发。
- **后端**：FastAPI + Uvicorn + Jinja2 服务端页面；REST 提供场景目录、会话生命周期、增量观测/日志拉取（`since_sample`/`since_log` 游标 + `epoch`）、帧与归档下载；安全层含 token/Host/Origin/CSRF/root 符号链接防护。
- **Worker 线程**：v0.1 采用后台线程 + Condition 控制（暂停/单帧步进/归零/停止/演示节奏），避免跨进程传递大对象与平台 spawn 差异；按 `demo_fps` 用 Condition 等待实现每帧 `1/demo_fps` 秒节奏（`0` 为不限速快速路径），`resume` 立即发出下一帧后再继续节奏，运行中可用 `set_fps` 实时调速，`step` 推进 1 帧（`frame_stride` 步或剩余）并保持 paused；Web 创建会话支持可选 `frame_stride` override（1–100000，总帧数 ≤ 10000）并强制 `sample_stride = frame_stride`，归档 `run.json` 记录实际生效的 `frame_stride`/`sample_stride`。线程安全与泄漏通过会话上限、TTL、关闭端点与并发压测保障。状态机 `ready → running ↔ paused → finished/error/cancelled`。
- **帧/数据序列化**：用文本帧（单帧 PDB 更新）满足 125 原子级实时演示；统一时间轴令每帧 = `frame_stride` 步并同时追加 1 个观测采样与 1 帧 PDB（帧数 = 采样数，1-based 帧号 `k/N` 贯穿进度/3D/图表/结果）；后续按需切换 MessagePack/二进制数组，不改变上层接口。
- **存储**：本地课堂单用户为主，无需数据库；内存会话 + 文件系统内容包即可（需要持久化时再加 SQLite）。
- **前端**：Jinja2 模板 + 原生 HTML/CSS/JavaScript ES Modules（无构建步骤）；Mol* 做 3D 视图（原生控件恢复，DII 风格；动画/轨迹开关禁用，帧以单帧 PDB 更新）；自研 Canvas2D 做实时图表（随演示帧更新，副标题显示帧 x/N）；CSS Custom Properties 做浅/深主题；外部 run.json 数据一律白名单/DOM textContent 渲染；支持结果回放、bfcache 恢复与内存上限控制。
- **内容扩展**：内容包可携带轻量前端 ES module 注册自定义 Block；核心 Block 保持通用。

### 6.5 内容工具链

- 内容：`content/lessons/<id>/scenario.json + lesson.json`，以及 `content/{templates,themes,assets}/` 预留目录；
- 校验入口为 `die validate`（`engine.registry.validate_content`），检查字段、索引、参数路径/范围、观测量/检查项引用与 HTML 安全；
- 前端消费结构化 JSON 渲染课程叙事、参数控件、实时曲线与 3D 视图；无独立内容 AST 层。

### 6.6 工程、测试与部署

- Python 环境/依赖：`pyproject.toml`（uv 或 pip/venv 兼容）；核心锁定 NumPy 版本范围；
- 质量：Python `ruff` + 类型注解（可逐步 mypy）；前端原生 ES Modules 保持简洁，无额外构建工具链；
- 测试：pytest（有限差分梯度、能量账本、维里标度、确定性/快照恢复、契约）、可选 Playwright（端到端）；
- CI：GitHub Actions 跑 pytest + schema 校验 + `git diff --check`；
- 本地启动：一条命令构建/提供前端静态包并启动后端与 Worker，教师只需打开浏览器；
- 离线课堂：Mol*/KaTeX/字体/资源全部本地打包，不依赖 CDN；
- 部署：本地启动为主，可选 Docker 或静态回放演示；在线演示需考虑内容插件隔离与资源限制。

### 6.7 关键验证点（Phase 1 前）

1. **Mol* 实时帧更新方式**：追加多帧轨迹 vs 通过 Plugin API 更新模型/坐标；实测刷新成本、内存与 10–30 fps 可行性，定下帧协议。
2. **Worker 进程隔离**：验证暂停/单步/取消/异常恢复与 UI 响应。
3. **契约单一来源**：JSON Schema → Python/TS 校验与类型生成流程打通，避免双份漂移。
4. **内容解析器单实现**：前端渲染与校验/静态导出一致。
5. **纯 Python + NumPy 实时性能**：在目标粒子规模下确认采样/帧降频/批处理策略；必要时保留可选加速后端的接口位置。

---

## 7. 可行性与风险控制

| 风险 | 对策 |
|---|---|
| 契约设计不足，阶段信息只是杂乱日志/内部对象，内容无法组合 | 先定义三份版本化 Schema；把事件/观测/块/内容当作公开 API 设计 |
| 模板系统膨胀成 DSL/框架 | 模板保持声明式；核心块覆盖常见需求；复杂需求走显式插件 |
| 版本升级导致旧课程失效 | 语义化版本 + `requires` 声明 + 兼容层 + 迁移校验 |
| 全量阶段数据量/性能问题 | 按需订阅与采样；全量/per-atom 可选；高层观测默认 |
| 物理/教学设计混入 Web 或内容模板 | 架构红线：引擎未开放的物理/观测不允许在前端或模板补算 |
| 内容质量与一致性 | 校验器 + 预览 + 示例库 + CI 检查 |
| 插件/ML 依赖污染核心 | 核心零外部科学依赖；插件与 ML 适配器可选外围、隔离加载 |

结论：**三层解耦架构可行，且比"引擎 + 固定教学页面"更具长期价值。** 前提是把引擎做成教学原生、把三份契约设计好、把内容层保持声明式。

---

## 8. 路线图（引擎优先，三层契约尽早固化）

### Phase 0｜教学需求 → 架构纲领与契约

- 建立"课程知识点 → 引擎原语/阶段/观测/参数/交互"追溯矩阵；
- 审计旧版 `pymdmini`（现 `courseware/legacy_pymdmini/`）的优缺点，在新 `duivyengine` 中保留纯 Python、一公式一函数、显式单位等优点，避免单块 `compute_forces`、无能量分项/阶段钩子、拓扑力场隐含、元数据缺失、产物耦合等缺口；
- 定义并评审三份契约（Engine Capability & Event、Web Block、Content Package）及版本策略；
- 明确目录布局、产物策略、测试/CI 基线与"核心不做什么"。

- **退出标准**：架构纲领 + 契约文档；现有测试全绿；关键决策记录（ADR）。

### Phase 1｜三层贯通的垂直切片（Tracer Bullet）

- 用**一个最小课程模板文件**驱动：引擎跑一个代表性切片（建议 LJ 流体 NVE 或简单键/角概念）→ 阶段/观测事件流 → Web 通用 Mol\* 块 + 实时图表块 + 参数控件；
- 同步验证：引擎零 Web 依赖、内容模板零代码改动即可编排页面、Web 数值与 CLI/CSV 完全一致、帧更新延迟与前端技术选型。

- **退出标准**：不改引擎/前端代码即可切换/调整一个课程模板；三层贯通演示通过。

### Phase 2｜教学原生内核 v2 与势能可插拔

- 落地显式管线阶段、钩子、暂停/单步/快照/恢复、能量/力/维里分项与诊断；
- 实现 `PotentialTerm`/`ForceField` 组件化与注册表、toy 势能接入、经典力场预设；
- 定义并验证统一 ML 势能适配器协议（可选轻量参考 adapter/toy 验证）；
- 将现有 9 个教学 Demo + 真空团簇迁移为 Scenario；产物生成工具链与测试（有限差分梯度、能量守恒、维里、确定性等）。

- **退出标准**：全概念可场景化复现；新增概念主要由组件/配置/元数据完成；核心保持零第三方依赖。

### Phase 3｜内容工具链与课程体系

- 完成内容 schema 工具：校验器、预览/热重载、静态导出、主题模板；
- 建立知识地图/学习路径，统一叙事模板（为什么 → 公式 → 代码 → 实验 → 现象 → 边界）；
- 场景元数据驱动文档/表格/图示/幻灯片产物；整理现有 `courseware` 并清理历史漂移；建立一致性 CI。

### Phase 4｜交互式 Web 教学工作台

- 概念导航 + 参数控制 + 暂停/单步/重置/快照；
- Mol\* 高级展示（轨迹、盒子、能量/力着色、选择/高亮、阶段检视）；
- 实时曲线与诊断；对比模式（系综、参数、多力场、经典 vs ML 势能）；
- 课堂模式引导、公式/源码联动、自检、导出与回放；
- UI 全程由通用块与内容模板驱动，不出现硬编码课程/物理。

### Phase 5｜前沿势能与生态整合

- 正式接入可选 ML 势能插件（MACE/NequIP/ANI/ONNX 等按需选择，独立依赖）；
- 集成 DuIvyTools 分析、DIP 案例、B 站/公众号教学内容与课件产物；
- 本地一键启动/静态回放/在线演示与部署文档、性能与贡献指南。

> 并行关系：P0/P1 是关键路径；P2 与 P3 在契约稳定后可并行；P4 的通用组件可较早启动，但最终打磨依赖 P2/P3 稳定；P5 依赖核心接口与输出契约稳定。

---

## 9. 目标目录结构（建议）与迁移策略

```text
my_MD_engine/                      # 仓库根
├── courseware/                    # 成品教学资料（保持不动）
│   ├── DR经典MD入门.pdf / .pptx
│   ├── concepts/ diagrams/ generators/ syllabus/
│   └── legacy_pymdmini/           # 旧版 pymdmini 教学引擎/演示归档（原 pymdmini/ 整体移入）
├── README.md
├── LICENSE
└── duivyengine/                   # Python 包项目根（与 courseware 同级）
    ├── pyproject.toml
    ├── README.md
    ├── LICENSE
    ├── duivyengine/               # Python 包（import duivyengine），与 docs 同级
    │   ├── __init__.py
    │   ├── __main__.py
    │   ├── engine/                # core.py / potentials.py / ensembles.py / geometry.py
    │   │                          # observables.py / pipeline.py / scenario.py / registry.py
    │   ├── web/
    │   │   ├── __init__.py
    │   │   ├── backend/           # server.py / session.py / worker.py / content_loader.py
    │   │   └── frontend/          # templates/ + static/（ES Modules、自研图表、vendor Mol*；无 src/dist）
    │   ├── content/               # 唯一 content 目录：lessons/ templates/ themes/ assets/
    │   └── schema/                # scenario.schema.json / lesson.schema.json
    ├── tests/
    ├── docs/                      # 设计与过程文档（DESIGN.md、ADR、路线图、历史归档）
    ├── docs_zh/                   # 中文用户文档
    └── docs_en/                   # English user docs
```

- 旧 `pymdmini/` 已整体归档到 `courseware/legacy_pymdmini/`，不进入新包；
- 新 `duivyengine/` 按本节目录建立，作为唯一 Python 包项目根与发布单元；
- `courseware/` 仅保存成品教学资料，不放代码；新包内 `content/` 保存随包发布的结构化教学内容；
- 不再设 `tools/`、`shared/`、`content_packs/` 等模糊目录，辅助能力归属到对应领域模块。

---

## 10. 明确不做（非目标）

- 不做 production 级 MD 引擎（高性能 GPU/大规模、完整 GROMACS/AMBER 拓扑与力场文件解析、PME/长程静电生产实现、复杂约束/虚拟位点生产体系）。
- 不把 Web 做成固定课程网站：Web 是通用运行时。
- 不在内容模板中嵌入任意业务逻辑或物理计算。
- 不让 ML 势能/绘图/分析依赖进入核心引擎。
- 不维护多套手工同步的公式/数据/图表来源。

---

## 11. 待决事项（v0.1 落地结论）

1. 目录布局已确认并实现（见 §9）；旧 `pymdmini/` 已归档为 `courseware/legacy_pymdmini/`，新包不保留旧路径兼容层。
2. Web 选型已落地：FastAPI + Uvicorn + Jinja2 模板 + 原生 HTML/CSS/ES Modules + 本地 Mol* + 自研 Canvas 图表 + REST 游标轮询；无 Node 构建链。CLI 主命令 `die`（品牌范式，默认安装含 Web 依赖）。
3. 内容格式：JSON 课程/场景 + HTML 叙事片段（见 §6.5）；`die validate` 校验。
4. 经典势能覆盖最小教学集合（LJ、Coulomb、bond、angle、proper/improper dihedral、External potential 适配器）；非键对默认排除 1-2/1-3/1-4。
5. ML 势能：保留 `ExternalPotentialTerm` 统一接口；首个参考 adapter 与重依赖隔离留在后续版本。
6. 产物策略：运行归档（run.json/trajectory.pdb/observables.json/run.log）由 `die run`/Web 生成，不提交生成物；教学材料保持 courseware。
7. 多语言与无障碍：界面中文为主，代码/技术标识英文；提供 docs_zh/docs_en；无障碍基础（对比度、焦点管理、aria-live 控制、键盘可用）已实现，后续可扩展英文界面。

---

## 12. 需求与来源映射

| 来源 | 内容 | 落点 |
|---|---|---|
| 原 TODO-1 | 引擎与教学内容解耦 | §2、Phase 0/2、§9 |
| 原 TODO-2 | Web + Mol\* + 实时绘图监控 | §4、Phase 1/4 |
| 原 TODO-3 | 教学逻辑、层次与优雅呈现 | §5、Phase 3 |
| Issue #1 | 教学演示专用引擎、直观为核心 | §1、§2、Phase 0/1 |
| Issue #1 | 多力场兼容 | §3.3、Phase 2、Phase 4 对比模式 |
| Issue #1 | 兼容机器学习势能 | §3.3、Phase 2 接口、Phase 5 |
| Issue #1 | 与 DuIvy 生态 / DuIvyTools / DIP / 内容平台同向 | Phase 5、§12 |
| 后续讨论 | 教学内容与引擎/Web 完全解耦、仅用模板组织 | §2、§5 |

---

## 13. v0.1 实现落地与设计差异说明（2026-12-21）

### 13.1 已交付范围

- **引擎**：`core / geometry / potentials / ensembles / observables / pipeline / scenario / registry` 完整实现；Velocity Verlet、NVE/NVT/NPT（Berendsen）、PBC/非键全对或 Verlet 邻居表、能量分项/维里/温度/压力/结构观测量、白盒阶段事件、快照/恢复、自适应自检与运行归档；`ScenarioRunner`/`Simulation` 支持 `sample_stride` 与 `frame_stride` override 并暴露 `sample_stride/frame_stride/total_frames`；归档 `run.json` 记录实际 `frame_stride`/`sample_stride`；`run.demo_fps` 为可选整数 1–60（缺省回退由 Web 处理）。
- **CLI `die`**：`--version / list / info / run / validate / web`；成功/失败路径、进度、summary/checks、默认输出目录与 `--set/--steps/--seed/--dt/--frame-stride（别名 --nstxout）/--content` 覆盖（`--frame-stride` 同时对齐 `sample_stride`）；`die web` 端口顺延、非回环 token、浏览器就绪后打开。
- **Web**：课程总览、课程实验台、结果回放、错误页；Mol* 3D（白色舞台 `#ffffff`；原生 `Viewer.create` 控件恢复：`layoutShowControls: false` 初始收起，仅显示画布与 viewport controls/settings/reset/screenshot/expand/fullscreen 按钮列；点击 Toggle Controls Panel 展开 DII 风格右侧 Controls/Structure Tools、左侧条与顶部 Sequence；Settings/Info 浮层可用；native animation/trajectory 开关禁用；原子/键/周期盒子、帧更新保持相机、重置视角、WebGL 失败重试）；自研 Canvas 实时曲线（能量/热力学/结构多组、图例开关、悬停读数、回放光标、随演示帧更新副标题）；参数滑块、运行控制、白盒阶段透视、日志、下载；浅/深主题与响应式。**实验台布局**：课页所有板块统一 1320px 对齐轴；实验台主区为「3D + 白盒阶段透视 | 实时观测量图表」并排；「模拟控制」为页面级右侧侧边栏（`--control-w: 288px`，与左侧课程目录对称、sticky 通栏、自身滚动），桌面 ≥1500px 可像左侧目录一样展开/收起（1920 宽屏展开/收起均保持内容 1320px 与 3D/曲线宽度不变），<1500px 为右侧滑出抽屉；控制区只显示 `帧 x/N` + 状态 pill、单主按钮（开始/暂停/继续/重新开始/再次运行）+ 单步 + 重置、纯数字演示帧率输入。**统一演示时间轴与可调输出间隔**：快速配置显示输出间隔/帧间隔 ps/总帧数/演示帧率；运行设置提供「输出间隔（步/帧）」数字输入（默认取 `run.frame_stride`，含 1/5/10/20/50 快捷档与恢复默认；实时预览每帧物理时间、总帧数、总时长与演示约时；总帧数超过 10000 时内联报错并禁用开始/单步/重置；与步数/dt 一样标脏，重建会话生效），`step` 推进 1 帧并保持暂停；帧计数/3D 角标/图表副标题/Mol* 模型标签统一 1-based 帧号 `k/N`；课页先初始化 Mol* 再建图表，结果页先等待原生 Mol* 初始化再建图表，结果 `n_frames` = 观测点数。**演示帧率**：课页模拟控制侧边栏含演示帧率数字输入（1–30 fps，默认取 `scenario.demo_fps`），实时修改不弄脏参数；后台 worker 用 Condition 按每帧 `1/demo_fps` 秒节奏推进（0 不限速快速路径，默认取场景，回退 8 fps）；`POST /api/sessions` 可选 `frame_stride`（1–100000，总帧数 ≤ 10000）与 `demo_fps`（0–60）并返回 `total_frames/frame_stride/demo_fps`，`state` 同字段，`control` 支持 `set_fps`，`resume` 先立即发出下一帧再按节奏推进；归档 observables/trajectory/`run.json` 计数均等于 `total_frames`。
- **内容**：10 个内置课程覆盖旧 pymdmini 的 1–8 与真空水场景，并配套 20 份 JSON、schema 与完整中文叙事/思考题；`09_water_vacuum` 按早期团聚与表面效应如实命名与说明。内置内容统一令 `frame_stride = sample_stride`。时间步长与总步数：`01`/`02`/`03`/`04`/`05a`/`05b`/`09` 取 `dt = 0.0002 ps`（0.2 fs；09 为软化柔性水保持小步长），`06/07/08` 取 `dt = 0.002 ps`（2 fs）；小体系按主模式约 6 个周期采样（01=1000/0.2 ps、02=10000/2 ps≈2.2 次来回、03=900/0.18 ps、04=600/0.12 ps、05a=3000/0.6 ps、05b=800/0.16 ps），LJ 流体为 06=1000/2 ps、07=1500/3 ps、08=3000/6 ps（NPT 以真实气体压缩率 β=1/P=1 bar⁻¹ 完整收敛到 1 bar 平衡盒长 ~17.3 nm），09=1000/0.2 ps。默认输出间隔：`03`/`05a` 10 步/帧、`04`/`05b` 5 步/帧、`01`/`02` 50 步/帧、`06` 10 步/帧、`08` 30 步/帧、`07` 15 步/帧、`09` 25 步/帧；帧数：01→21、02→201、03→91、04→121、05a→301、05b→161、06/07/08→101、09→41。`run.demo_fps` 分别为 3/20/15/15/30/20/10/10/10/4（默认演示约 6–10.3 s）。
- **安全与健壮性**：token/cookie 鉴权、Host 严格解析、Origin/Sec-Fetch-Site + JSON Content-Type CSRF 防护、`--root` 目录约束与符号链接拒绝、run_id/下载白名单、畸形外部归档清洗、会话上限/TTL/关闭端点、步数/时间步/帧数上限、严格 JSON 与有限性检查、外部数据 XSS 防护。
- **测试**：`pytest` 189 项（engine 98 / content 24 / web_cli 67）；Windows Edge 实机验收首页/10 课程页/结果页/主题/回放/手机窄屏/Mol* 3D 与周期盒子/服务器目录浏览与加载结果。

### 13.2 与设计草案的有意差异

| 设计草案 | 实际实现 | 原因 |
|---|---|---|
| WebSocket/SSE 双向流 | REST 控制 + 动态轮询 + 帧懒加载 | 低复杂度、可断线恢复、易测试；教学规模下延迟足够（实机运行中 125 原子 1000 步约 1 s，界面可捕获中段进度与实时图表） |
| 独立 Worker 进程 | 后台线程 + Condition 控制（含演示帧率节奏） | 避免跨进程序列化/平台 spawn 差异；按 `demo_fps` 用 Condition 等待实现单帧节奏，配合会话上限/TTL/close 与并发压力测试保证安全与释放 |
| ECharts/Plotly + KaTeX + Markdown AST | 自研 Canvas2D 图表 + JSON 课程与 HTML 叙事 | 零额外前端依赖/CDN，离线可靠，样式与品牌统一；课程文案完全可控 |
| 三份能力/事件/Block JSON Schema | `scenario.schema.json` + `lesson.schema.json` + 运行时校验 | v0.1 聚焦引擎/内容契约；白盒事件结构与 API 字段在 `docs/IMPLEMENTATION.md` 固化 |
| LJ 截断能量平移/切换 | 保留旧课件的未平移/未切换截断，显式文档化 | 保持与历史演示的能量账本与教学数值一致；通过 `energy_scale` 归一化与课程说明避免漂移误判 |

### 13.3 已知边界与后续可扩展点

- 力场仅覆盖最小教学集合；未实现约束（SHAKE/LINCS）、PME/长程静电、多原子类型力场文件解析；`ExternalPotentialTerm` 已预留 ML 势能接入接口。
- 邻居表/非键对为 O(N²) 级；125 原子课堂演示约 1–2 s/千步（NPT 每次恒压后重算约 2× 力评估），更大体系需向量化/加速后端。
- 内容扩展目录（`content/{templates,themes,assets}`）为后续主题/模板扩展预留；外部内容 HTML 片段视为可信输入。
- 多语言 UI 目前中文；`docs_zh`/`docs_en` 与代码内英文标识便于后续 i18n。
