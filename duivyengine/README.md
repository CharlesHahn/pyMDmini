# DuIvyEngine

**教学原生（teaching-native）分子动力学引擎 + 命令行 `die` + 内容驱动的交互式 Web 实验台。**

DuIvyEngine 从第一性原理出发，把"势能项 → 力/维里 → 积分半步 → 控温/控压 → 观测/采样"的每一步都显式暴露出来；同一个引擎同时驱动 CLI 与 Web，10 个内置实验覆盖从自由粒子、化学键、键角、二面角到 LJ 流体 NVE/NVT/NPT 与真空水体系的完整教学链路。

![DuIvyEngine home](docs/screenshots/home-dark.png)

## 特性

- **纯 Python + NumPy 引擎**：`PotentialTerm` 统一接口（LJ、Coulomb、bond、angle、proper/improper dihedral、外部/ML 势能适配器）、Velocity Verlet、Berendsen 恒温/恒压、PBC/截断/Verlet 邻居表、能量分项/维里/温度/压力/结构观测量。
- **白盒执行管线**：每一步产生结构化阶段事件（邻表、半踢、漂移、势能/力、恒温、恒压），支持确定性 seed、断点状态快照/恢复、单步、暂停与归零。
- **内容与代码解耦**：场景/课程完全由 `content/lessons/<id>/{scenario,lesson}.json` 声明；`schema/` 给出契约；新增课程无需修改引擎或 Web 代码。
- **命令行 `die`**：`list / info / run / validate / web`；`die run` 输出可复现归档（`run.json`、`trajectory.pdb`、`observables.json`、`run.log`）。
- **默认安装即带 Web**：`pip install duivyengine` 后一条 `die web` 启动；FastAPI + Jinja2 服务器 + 原生 ES Modules 静态前端，**无 Node 构建链**；Mol* 与全部资源随包离线分发。
- **实时实验台**：Mol* 3D 结构/周期盒子/逐帧轨迹（原生控件已恢复）、实时 Canvas 曲线（能量分项、温度、压力、盒长、结构量）、白盒阶段透视、参数滑块与演示帧率控制、可点击图例、浅/深双主题、结果回放与下载。
- **原生 Mol* 与原生控件**：使用 `molstar.Viewer.create` 原生初始化（与 DII 相同方式），先于 Canvas2D 图表创建 WebGL 画布；恢复 DII 风格原生控件（`layoutShowControls: false` 初始收起，`layoutShowLeftPanel/Sequence: true`、`collapseLeftPanel: true`、`collapseRightPanel: false`；viewport 的 controls/settings/reset/screenshot/expand/fullscreen 按钮启用）。初始仅显示 3D 画布与视口按钮列，点击 **Toggle Controls Panel** 原生按钮即可展开右侧 Controls/Structure Tools 面板、左侧条与顶部 Sequence；原生 Settings/Controls Info 浮层可随时打开；原生 animation/trajectory 开关禁用，因为帧由统一时间轴以单帧 PDB 更新推送。Mol* 舞台固定使用白色背景（`#ffffff`，深浅主题一致），便于课堂投影。页面不使用 `backdrop-filter`/大模糊滤镜等重度 GPU 合成效果，降低核心显卡驱动压力；保留 `/static/webgl-check.html` 与 `/static/webgl-check-styled.html` 两个自检页用于对比纯原生 Mol* 与带样式页面的 WebGL 状态。
- **统一演示时间轴与可调输出间隔**：内置内容统一令 `run.frame_stride == run.sample_stride`（采样步长值不变，科学数值与自检不变）；每帧 = `frame_stride` 个引擎步，并同时追加 1 个观测采样与 1 帧 PDB（帧数 = 采样数，`1 + ceil(steps / frame_stride)`）。`Simulation`/`ScenarioRunner` 同时支持 `sample_stride` 与 `frame_stride` override；Web 后端与 CLI 覆盖输出间隔时自动对齐 `sample_stride = frame_stride`（保持统一时间轴）。进度、3D 角标、图表副标题与 Mol* 模型标签都显示同一 1-based 帧号 `k/N`；`step` 精确推进 1 帧（`frame_stride` 步或剩余步数）并保持暂停。**输出间隔可调**：课页运行设置提供「输出间隔（步/帧）」数字输入（默认取场景 `run.frame_stride`，支持 1/5/10/20/50 快捷档与「恢复默认」），实时预览每帧物理时间 `N×dt`、总帧数、总时长与演示约时；与总步数/种子/dt 一样修改后标脏，开始/重置时重建会话生效；总帧数超过 `MAX_FRAMES = 10000` 时内联报错并禁用开始/单步/重置。**内置默认步长/步数与采样**：`01_inertia`/`02_nonbonded`/`03_bond`/`04_angle`/`05a_h2o2_dihedral`/`05b_nh3_improper`/`09_water_vacuum` 取 `dt = 0.0002 ps`（0.2 fs；09 为软化柔性水仍保持小步长），`06_lj_nve`/`07_lj_nvt`/`08_lj_npt` 取 `dt = 0.002 ps`（2 fs）；小体系总步数按主模式约 6 个周期选取（01=1000/0.2 ps、02=10000/2 ps≈2.2 次来回、03=900/0.18 ps、04=600/0.12 ps、05a=3000/0.6 ps、05b=800/0.16 ps），LJ 流体为 06=1000/2 ps、07=1500/3 ps、08=3000/6 ps（NPT 以真实气体压缩率 β=1/P=1 bar⁻¹ 完整收敛到 1 bar 平衡盒长 ~17.3 nm），09=1000/0.2 ps。默认输出间隔：`03_bond`/`05a_h2o2_dihedral` 为 10 步/帧，`04_angle`/`05b_nh3_improper` 为 5 步/帧，`01`/`02` 为 50 步/帧，`06` 为 10 步/帧、`08` 为 30 步/帧、`07` 为 15 步/帧、`09` 为 25 步/帧；内置总帧数：`01→21`、`02→201`、`03→91`、`04→121`、`05a→301`、`05b→161`、`06/07/08→101`、`09→41`。
- **演示帧率与节奏**：场景 `run.demo_fps` 为可选整数（1–60），内置默认 `01=3`、`02=20`、`03=15`、`04=15`、`05a=30`、`05b=20`、`06/07/08=10`、`09=4`（默认演示约 6–10.3 s）。课页右侧「模拟控制」提供紧凑演示帧率数字输入（UI 1–30 fps，默认取场景值），运行中修改即时生效且不会弄脏参数；后台 worker 通过 Condition 等待按每帧 `1/demo_fps` 秒推进（`0` 为不限速快速路径，默认取场景值、缺省回退 8 fps），`resume` 先立即发出下一帧再继续按帧率节奏推进。
- **安全默认**：非回环绑定自动生成 token；Host/Origin/Content-Type 校验；`--root` 目录约束与符号链接防护；会话上限/TTL；输入与 JSON 有限性校验。

## 安装

要求 Python ≥ 3.10。

```bash
cd duivyengine
pip install -e .            # Web 依赖（FastAPI/Uvicorn/Jinja2）默认安装
# 或：pip install -e ".[dev]"
```

## 快速开始：`die`

```bash
die --version
die list
die info 03_bond
die run 03_bond --steps 2000 -o runs/bond
die run 06_lj_nve --steps 1000 -o runs/lj_nve
die validate
```

`die run` 常用选项：

| 选项 | 说明 |
|---|---|
| `-o, --output DIR` | 输出目录；默认 `./die_runs/<scenario>-<timestamp>` |
| `--steps N` | 覆盖总步数（上限 100000） |
| `--seed N` | 覆盖随机种子（Maxwell–Boltzmann 初速度可复现） |
| `--dt X` | 覆盖时间步长 ps（上限 1.0） |
| `--frame-stride N`（别名 `--nstxout N`） | 覆盖输出间隔：每 N 步输出 1 帧 PDB 与 1 个观测采样（上限 100000，总帧数 ≤ 10000；同时对齐 `sample_stride`） |
| `--set key=value` | 按场景参数 key 覆盖（可多次；数值/布尔/字符串自动解析） |
| `--content DIR` | 额外内容目录（可重复） |
| `--quiet` | 不打印进度 |

`die run` 结束打印能量账本、平均/末态温度、盒长变化、自检（PASS/FAIL）与归档目录；`run.json` 记录实际生效的 `frame_stride`/`sample_stride`。失败时不会留下空输出目录或非法 JSON。

## Web 实验台：`die web`

```bash
die web
# 默认：127.0.0.1:8888，自动打开浏览器；运行结果归档到 ./die_runs
die web --port 9000 --runs-dir ./class_runs --root . --no-browser
die web --host 0.0.0.0 --port 8888 --root ./class_runs
```

- `--host` 默认 `127.0.0.1`；绑定非回环地址且未指定 `--token` 时自动生成 token，并打印带 token 的访问 URL（首次访问后写入 HttpOnly cookie）。
- `--port` 被占用时自动顺延（最多 10 次）。
- `--root` 限制"加载已有结果"可读取的目录；非回环绑定默认限制为当前目录。
- `--content DIR` 可加载额外课程内容。

### 页面与交互

- **课程总览 `/`**：课程卡片（分类、难度、标签、步数、时间步、系综、参数数）、最近运行、加载已有结果（输入运行目录路径，或点击输入框右侧文件夹按钮打开服务器目录浏览器：上下级导航、路径输入跳转、`含 run.json` 徽标、仅含 `run.json` 的目录可选中回填路径；本地回环与 `--host 0.0.0.0` 统一使用同一套服务器目录浏览器，不启用原生文件选择框；路径输入框默认滚动显示路径末尾段；页面/静态资源带 `Cache-Control: no-cache` 与 `?v=6` 版本参数防止旧 JS 缓存）。
- **可收起侧边栏**：桌面端左侧课程导航右边界提供圆形小按钮，可向左收起导航（收起后主内容区全宽、按钮停靠左缘显示右箭头可重新展开）；收起偏好写入 `localStorage`（`die-sidebar-collapsed`）并在刷新/换页后保持；收起时导航设为 `inert`/`aria-hidden`，移动端仍使用原抽屉菜单。
- **课程实验页 `/lesson/<id>`**：课程叙事与思考题 + 交互实验台：
  - **实验台布局（统一宽度 + 页面级右侧侧边栏）**：课页所有板块（英雄区/叙事/思考题/实验台/结果区/页脚）与站点其他页面共享 `--content-max: 1320px` 对齐轴。交互实验台主区只有「左 3D 分子结构 + 紧凑白盒阶段透视 | 右实时观测量图表（单列紧凑卡片、与左列等高、列内滚动）」；**模拟控制**是位于主内容之后的页面级右侧侧边栏（`--control-w: 288px`，sticky 通栏高度、自身滚动、左侧细边框与渐变背景），与左侧课程目录对称，不属于实验台内部网格。控制区只显示 `帧 x / N` 与状态 pill（无进度条/百分比）；按钮仅 3 个等高 38px 控件：**单主按钮**（就绪=开始、运行中=暂停、暂停=继续、暂停且改参=重新开始、完成=再次运行、终止=重新开始；按状态切换图标/文案）、**单步**、**重置**；演示帧率为纯数字输入（无滑块）；其下为可调参数/运行设置/运行日志。≥1500px：侧边栏默认可折叠/展开（右缘圆形把手 `#configHandle` 与左侧导航把手对称、侧栏右上角收起按钮、工作区头部「模拟控制」按钮均可切换），偏好记忆 `die-config-collapsed`；展开时像左侧课程目录一样作为页面列参与布局——1920 宽屏下内容仍保持完整 1320px，3D/曲线宽度不随侧栏开合变化；较窄桌面（1500–1919px）展开会像左侧目录一样整体收窄内容；折叠后 3D/曲线获得全宽。＜1500px：自动改为右侧滑出抽屉（默认关闭，工作区头部按钮或右缘把手打开，遮罩/Esc/关闭按钮与焦点管理）；≤999px 3D 与图表上下排布；≤760px 隐藏右缘把手，由工作区「模拟控制」按钮打开抽屉。
  - 参数表单由 `scenario.parameters` 自动生成（滑块与数值联动）；可调总步数、种子、时间步长、**输出间隔（步/帧，默认取场景 `run.frame_stride`，提供 1/5/10/20/50 快捷档与「恢复默认」按钮）**；修改输出间隔/步数/dt 会标脏，主按钮/重置按新配置重建会话；输入下方实时显示每帧物理时间（`N×dt`）、总帧数（含初始帧）、总时长与演示约时；总帧数超过 `MAX_FRAMES`（10000）时内联报错并禁用开始/单步/重置。快速配置显示“输出间隔 / 帧间隔 ps / 总帧数 / 演示帧率”（取代分离的采样间隔与轨迹帧间隔）；右侧「模拟控制」侧边栏提供演示帧率数字输入（1–30 fps，默认来自 `scenario.demo_fps`），实时调整不触发参数变更或重建；
  - 控制：单主按钮（开始/暂停/继续/重新开始/再次运行按状态合并）+ 单步（推进 1 帧并保持暂停）+ 重置；状态 pill、`帧 x/N` 帧计数、实时统计卡；
  - Mol* 3D：原生控件已恢复（初始收起右侧/左侧/顶部面板，仅显示 3D 画布与视口按钮列；点击 Toggle Controls Panel 展开右侧 Controls/Structure Tools、左侧条与顶部 Sequence；视口按钮与 Settings/Controls Info 浮层可用；native animation/trajectory 开关禁用）；舞台白色背景（`#ffffff`）；原子/键/周期盒子（有 `box` 的场景显示晶胞框），逐帧更新并保持相机视角，可一键重置视角；模型标签使用实际时间轴帧号 `frame-k`；
  - 实时曲线：按观测量分组（能量分解、热力学状态、结构观测量）多序列绘制，点击图例开关曲线，悬停读数；副标题显示“随演示帧更新 · 每帧 1 点 · 帧 x/N”；
  - 白盒阶段透视：展示最近一步的完整阶段事件（邻表、半踢、漂移、势能/力、半踢、恒温、恒压）；
  - 课页启动先初始化 Mol* 再创建图表；完成后展示汇总、自检、结果页链接与下载；归档的 observables / trajectory / `run.json` 帧计数与 `total_frames` 一致。
- **结果页 `/results/<run_id>`**：先等待原生 Mol* 初始化完成再创建图表；轨迹回放（播放/暂停/逐帧/滑块）、全部观测曲线、汇总与自检、下载 `run.json` / `observables.json` / `trajectory.pdb` / `run.log`；结果 `n_frames` 与观测点数一致，帧滑块与标签对齐。

> 运行中刷新/关闭页面会释放会话；单用户默认最多保留 64 个活跃会话，空闲 15 分钟 / 最长 1 小时自动回收。

### Web API（摘要）

| 端点 | 说明 |
|---|---|
| `GET /api/health` | `{"status":"ok","version":...}` |
| `POST /api/sessions` | 创建会话（`scenario_id`、`parameters`、`steps`、`seed`、`dt`、可选 `frame_stride` 1–100000 且总帧数 ≤ 10000、可选 `demo_fps` 0–60；要求 JSON + 同源）；返回 `session_id`、`total_steps`、`total_frames`、`frame_stride`、`demo_fps`；后端强制 `sample_stride = frame_stride`，归档 `run.json` 记录实际生效的 `frame_stride`/`sample_stride` |
| `GET /api/sessions/{id}/state?since_sample=&since_log=` | 增量拉取 samples/logs、状态、进度、`frame_stride`、`total_frames`、`demo_fps`、`frame_index`、`frame_count`、`stage_trace`、`epoch`、结果链接 |
| `POST /api/sessions/{id}/control` | `start / pause / resume / step / reset / stop`，以及实时调速 `{"action":"set_fps","fps": number}`；`step` 推进 1 帧（`frame_stride` 步或剩余）并保持暂停，`resume` 立即发出下一帧后再按帧率节奏推进 |
| `GET /api/sessions/{id}/frame/{index}` | 获取单帧 PDB |
| `POST /api/sessions/{id}/close`（或 `DELETE /api/sessions/{id}`） | 立即释放会话 |
| `GET /api/runs/browse?path=` | 列出服务器目录（仅直接子目录、跳过隐藏项与符号链接；返回 `path`、`parent`、`root`、`restricted`、`has_run`、`dirs`、`truncated`）；受 `--root` 限制，`root` 为空时仅本机回环可用 |
| `POST /api/runs/load` | 按目录加载已有 run |
| `GET /api/runs/{run_id}/data`、`/frame/{index}`、`/download/{name}` | 结果数据、帧与白名单文件下载 |
| `GET /api/scenarios` | 场景元数据 |

## 内置课程（`duivyengine/content/lessons/`）

| ID | 主题 | 系综/要点 |
|---|---|---|
| `01_inertia` | 惯性：不受力的自由粒子 | NVE、牛顿第一定律、动能恒定（`vx=0` 回到静止特例） |
| `02_nonbonded` | 非键相互作用：LJ + Coulomb 双粒子 | 势阱、转向点、同号/异号电荷 |
| `03_bond` | 键伸缩：谐振子与能量转换 | 约化质量、振动周期、步长与能量振荡 |
| `04_angle` | 键角弯曲：SPC/E 水分子的键与角 | 伸缩/弯曲周期约 2:1、力常数影响 |
| `05a_h2o2_dihedral` | 二面角扭转：H₂O₂ proper dihedral | 顺式势阱、势垒、不跨垒条件、真实 H₂O₂ 对比 |
| `05b_nh3_improper` | 平面外弯曲：NH₃ improper dihedral | 零总动量、伞形振动、improper 力常数 |
| `06_lj_nve` | LJ 流体 NVE：PBC、截断与邻居列表 | 125 Ar、能量守恒、截断漂移归一化 |
| `07_lj_nvt` | LJ 流体 NVT：Berendsen 恒温器 | 温度弛豫、τ 的影响、自适应自检 |
| `08_lj_npt` | LJ 流体 NPT：Berendsen 恒压器与盒子涨落 | 盒长响应、压力涨落、安全盒长下限 |
| `09_water_vacuum` | 真空水团簇初探：无 PBC 下的早期团聚与表面效应 | 20 个柔性水、无 PBC、短时早期行为 |

LJ 流体截断沿用教学引擎的未平移/未切换截断约定以保留与旧课件一致的能量账本；其截断不连续性对 NVE 漂移的影响在课程与代码文档中显式说明。

## 项目结构

```text
duivyengine/
├── pyproject.toml
├── README.md
├── docs/                       # 设计/实现文档、截图
├── docs_zh/                    # 中文使用与开发文档
├── docs_en/                    # English docs
├── duivyengine/
│   ├── __main__.py             # `die` CLI
│   ├── engine/                 # 教学原生引擎
│   │   ├── core.py geometry.py potentials.py ensembles.py
│   │   ├── observables.py pipeline.py scenario.py registry.py
│   ├── web/
│   │   ├── backend/            # FastAPI + Jinja2 + 会话/Worker + 内容加载
│   │   └── frontend/           # templates/ + static/（ES Modules + 自研 Canvas 图表 + vendor Mol*）
│   ├── content/                # lessons/、schema 配套内容资源目录
│   └── schema/                 # scenario/lesson JSON Schema
└── tests/                      # engine + content + web/cli 测试
```

## 开发与测试

```bash
cd duivyengine
pytest -q
```

测试套件共 189 项（engine 98 + content 24 + web_cli 67）。覆盖：势能力有限差分/维里/二面角梯度、NVE/NVT/NPT 动力学与安全护栏（盒长下限、邻表位移检查、恒压后即时力/能量）、自适应检查/有限性、10 个课程完整运行与科学数值断言、统一帧/采样时间轴、可调输出间隔（引擎/API/CLI/归档与非整除末帧）与 `demo_fps` 节奏、CLI/API/会话生命周期/目录浏览与 root 约束/CSRF/token/Host/符号链接/下载白名单/畸形归档容错。

详细设计见 [`docs/DESIGN.md`](docs/DESIGN.md) 与 [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md)；中文使用文档见 [`docs_zh/README.md`](docs_zh/README.md)，English docs see [`docs_en/README.md`](docs_en/README.md)。

## 许可与致谢

- 本项目代码采用 MIT License（见 `LICENSE`）。
- 3D 结构渲染使用 [Mol*](https://molstar.org/)（MIT，vendored 于 `web/frontend/static/vendor/`，随附 `MOLSTAR_LICENSE.txt`）。
- 曲线绘制为项目自研 Canvas 模块，不依赖第三方图表库或 CDN。
