# DuIvyEngine 中文文档

> 教学原生分子动力学引擎 · CLI `die` · 内容驱动 Web 实验台

完整包说明、安装与 API 表见 [`../README.md`](../README.md)；设计文档见 [`../docs/DESIGN.md`](../docs/DESIGN.md)；实现契约见 [`../docs/IMPLEMENTATION.md`](../docs/IMPLEMENTATION.md)。

## 1. 安装

```bash
cd duivyengine
pip install -e .
# 可选开发依赖：pip install -e ".[dev]"
```

要求 Python ≥ 3.10；默认安装已包含 NumPy、FastAPI、Uvicorn、Jinja2，安装后即可使用 CLI 与 Web，无需 Node.js 或前端构建步骤。Mol* 与前端资源随包离线分发。

## 2. 命令行 `die`

```bash
die --version
die list                         # 列出全部内置课程场景
die info 06_lj_nve               # 查看场景参数、观测量、运行默认值与自检
die run 06_lj_nve -o runs/nve    # 运行并输出可复现归档
die run 03_bond --steps 500 --set bond_k=120000
die validate                     # 校验内置/外部内容
die web                          # 启动 Web 实验台（默认 127.0.0.1:8888）
```

- `die run` 归档目录包含 `run.json`、`trajectory.pdb`、`observables.json`、`run.log`；`run.json` 记录场景、参数、seed、`energy_scale`、`ensemble`、自检结果与实际生效的 `frame_stride`/`sample_stride`。
- `die run --frame-stride N`（别名 `--nstxout N`）覆盖输出间隔：每 N 步输出 1 帧 PDB 与 1 个观测采样（同时对齐 `sample_stride`，帧数 = 采样数）；不加该选项时沿用场景 `run.frame_stride`/`sample_stride`。
- 上限保护：步数 ≤ 100000，`dt` ≤ 1.0 ps，`frame_stride` 1–100000 且总帧数 ≤ 10000；出现数值非有限或校验失败时不会落盘非法 JSON，也不会留下空输出目录。
- 额外内容通过 `--content DIR` 传入（可重复）。

### `die web` 选项

| 选项 | 默认 | 说明 |
|---|---|---|
| `--host` | `127.0.0.1` | 绑定地址；非回环且未给 `--token` 时自动生成 token 并打印带 token 的 URL |
| `--port` | `8888` | 被占用时自动顺延最多 10 个端口 |
| `--token` | 自动（仅非回环） | 访问令牌；`?token=...` 首次访问后写入 HttpOnly cookie |
| `--root` | 本机回环为空；非回环为当前目录 | 限制“加载已有结果”的目录范围；拒绝符号链接逃逸 |
| `--runs-dir` | `./die_runs` | Web 运行归档目录 |
| `--content` | 无 | 额外教学内容目录 |
| `--no-browser` | — | 不自动打开浏览器 |

## 3. 教学与实验设计

- **白盒执行管线**：每步按「邻居列表 → 半踢 1 → 位置漂移 → 势能/力/维里 → 半踢 2 → 恒温 → 恒压」执行，并输出结构化阶段事件；Web「白盒阶段透视」实时展示这些阶段及关键数值（邻表对数、各势能项、维里、恒温 λ、恒压 μ/盒长）。
- **10 个内置课程**：`01_inertia`、`02_nonbonded`、`03_bond`、`04_angle`、`05a_h2o2_dihedral`、`05b_nh3_improper`、`06_lj_nve`、`07_lj_nvt`、`08_lj_npt`、`09_water_vacuum`；每个课程含叙事、公式、参数、应观察现象、常见误区与思考题。
- **自适应自检**：NVE 能量漂移按 `energy_scale = max(|E₀|, E_kin₀, Σ|势能项₀|, 1)` 归一化，避免总能量近零时百分比失真；NVT/NPT 温度检查支持 `reference_path`（目标温度）、`tolerance` 与 `tail_fraction`（尾段采样），修改目标温度后仍能正确判断。
- **统一演示时间轴、可调输出间隔与演示帧率**：内置内容统一令 `run.frame_stride == run.sample_stride`（采样步长不变，科学数值与自检不变）；每帧 = `frame_stride` 个引擎步，并同时追加 1 个观测采样与 1 帧 PDB，因此帧数 = 采样数（`1 + ceil(steps/frame_stride)`）。`ScenarioRunner`/`Simulation` 支持 `sample_stride` 与 `frame_stride` override；Web 后端与 CLI 覆盖输出间隔时自动对齐 `sample_stride = frame_stride`。**输出间隔可调**：课页运行设置提供「输出间隔（步/帧）」数字输入（默认取场景 `run.frame_stride`，含 1/5/10/20/50 快捷档与「恢复默认」按钮），实时预览每帧物理时间 `N×dt`、总帧数、总时长与演示约时；修改后与步数/dt 一样标脏，按新配置重建会话；总帧数超过 10000 时内联报错并禁用开始/单步/重置。**内置默认步长/步数与采样**：`01`/`02`/`03`/`04`/`05a`/`05b`/`09` 取 `dt = 0.0002 ps`（0.2 fs；09 为软化柔性水保持小步长），`06/07/08` 取 `dt = 0.002 ps`（2 fs）；小体系总步数按主模式约 6 个周期选取（01=1000/0.2 ps、02=10000/2 ps≈2.2 次来回、03=900/0.18 ps、04=600/0.12 ps、05a=3000/0.6 ps、05b=800/0.16 ps），LJ 流体为 06=1000/2 ps、07=1500/3 ps、08=3000/6 ps（NPT 以真实气体压缩率 β=1/P=1 bar⁻¹ 完整收敛到 1 bar 平衡盒长 ~17.3 nm），09=1000/0.2 ps。默认输出间隔：`03_bond`/`05a` 10 步/帧，`04_angle`/`05b` 5 步/帧，`01`/`02` 50 步/帧，`06` 10 步/帧、`08` 30 步/帧、`07` 15 步/帧、`09` 25 步/帧；内置帧数：01→21、02→201、03→91、04→121、05a→301、05b→161、06/07/08→101、09→41。帧计数、3D 角标、图表副标题与 Mol* 模型标签统一显示 1-based 帧号 `k/N`；`step` 精确推进 1 帧（`frame_stride` 步或剩余步数）并保持暂停。`run.demo_fps` 为可选整数 1–60（内置 01=3、02=20、03=15、04=15、05a=30、05b=20、06/07/08=10、09=4，默认演示约 6–10.3 s）；课页右侧「模拟控制」侧边栏提供紧凑演示帧率数字输入（UI 1–30 fps，默认取场景值），运行中调整即时生效且不会弄脏参数。后台 worker 用 Condition 按每帧 `1/demo_fps` 秒节奏推进（`0` 为不限速快速路径，默认取场景值、缺省回退 8 fps）；`resume` 立即发出下一帧后再按节奏推进；`POST /api/sessions` 接受可选 `frame_stride`（1–100000，总帧数 ≤ 10000）与 `demo_fps`（0–60）并返回 `total_frames/frame_stride/demo_fps`，`state` 同字段，`control` 支持 `set_fps`；完成后的 observables / trajectory / `run.json` 帧计数均等于 `total_frames`，`run.json` 记录实际生效的 `frame_stride`/`sample_stride`。
- **安全护栏**：NPT 盒长存在基于 `rlist` 的安全下限（例如 08 场景为 2.245 nm），触底时限制恒压缩放并记录事件；邻居列表按固定步数 + 原子位移（skin/2）+ 盒缩放检查重建；恒压缩放后立即重算力/能量/维里，保证观测与控制一致。
- **教学取舍**：LJ/Coulomb 沿用未平移/未切换截断以保留旧课件一致的能量账本；截断不连续性对 NVE 漂移的影响在课程与代码文档中明确说明。真空水场景使用软化力常数与较小初温，仅用于演示早期团聚，不代表真实水模型。

## 4. Web 前端

- 页面：课程总览 `/`、课程实验台 `/lesson/<id>`、结果回放 `/results/<run_id>`、错误页。
- 视觉：DuIvy 品牌（常春藤绿/暖象牙/墨蓝），浅/深主题切换并持久化，响应式布局，细腻卡片/过渡/微交互。
- **实验台布局（统一宽度 + 页面级右侧侧边栏）**：课页所有板块（英雄区/叙事/思考题/实验台/结果区/页脚）与站点其他页面统一使用 `--content-max: 1320px` 对齐轴。移除顶部控制条；实验台主区只有左列 3D 分子结构（白色 Mol* 舞台；窄列时原生工具栏面板以覆盖方式展开且不遮挡视口按钮列）+ 紧凑白盒阶段透视，与右列实时观测量图表（单列紧凑卡片、与左列等高、列内滚动）；**模拟控制**是主内容之后的页面级右侧侧边栏（`--control-w: 288px`，sticky 通栏高度、自身滚动、左侧细边框与渐变背景），与左侧课程目录对称，不占实验台内部网格。控制区只显示 `帧 x / N` + 状态 pill（无进度条/百分比）；按钮仅 3 个等高 38px 控件——**单一主按钮**（就绪=开始、运行中=暂停、暂停=继续、暂停改参=重新开始、完成=再次运行、终止=重新开始，图标/文案随状态切换）、**单步**、**重置**；演示帧率仅为紧凑数字输入（无滑块）；其下为可调参数/运行设置/运行日志，其中运行设置可调总步数、种子、时间步长与**输出间隔（步/帧，默认取场景 `run.frame_stride`，含快捷档与恢复默认；实时显示帧间隔/总帧数/总时长/演示约时，总帧数超限内联报错并禁用开始/单步/重置）**。≥1500px：侧边栏默认可折叠/展开（右缘圆形把手 `#configHandle` 与左侧导航把手对称、侧栏右上角收起按钮、工作区头部「模拟控制」按钮），偏好记忆 `die-config-collapsed`；展开时像左侧课程目录一样作为页面列参与布局——1920 宽屏下内容仍保持完整 1320px，3D/曲线宽度不随侧栏开合变化；1500–1919px 展开会像左侧目录一样整体收窄内容；折叠后 3D/曲线获得全宽。＜1500px 自动变右侧滑出抽屉（默认关闭，工作区头部按钮或右缘把手打开，遮罩/Esc/焦点管理）；≤999px 3D 与图表上下排布；≤760px 隐藏右缘把手，由工作区「模拟控制」按钮打开抽屉。
- 侧边栏：桌面端左侧课程导航右侧边界有圆形收起按钮，点击向左收拢导航，主内容区扩展为全宽；收起后按钮停靠左缘（右箭头）可重新展开；偏好持久化到 `localStorage`，切换页面/刷新保持；收起时导航不可聚焦（`inert` + `aria-hidden`），移动端继续使用顶部菜单抽屉。
- 3D：Mol* 单实例加载 PDB，显示原子/键与周期盒子（有 `CRYSTAL1`/box 时），帧更新保持相机，支持重置视角；无 WebGL 或加载失败有友好提示与重试。**原生控件已恢复**（DII 风格）：`Viewer.create` 使用 `layoutShowControls: false`（初始收起）、`layoutShowLeftPanel/Sequence: true`、`collapseLeftPanel: true`、`collapseRightPanel: false`；初始仅显示 3D 画布与视口按钮列（controls/settings/reset/screenshot/expand/fullscreen），点击 **Toggle Controls Panel** 即展开右侧 Controls/Structure Tools 面板、左侧条与顶部 Sequence；原生 Settings/Controls Info 浮层可随时打开；原生 animation/trajectory 开关禁用，因为帧由统一时间轴以单帧 PDB 更新。Mol* 舞台使用白色背景（`#ffffff`，深浅主题一致）。模型标签使用实际时间轴帧号 `frame-k`。
- **WebGL/核心显卡**：Mol* 使用原生 `Viewer.create` 初始化，且课页先初始化 Mol* 再创建 Canvas2D 图表（结果页也先等待原生 Mol* 初始化完成再创建图表）；页面已移除 `backdrop-filter`、大模糊滤镜和循环漂移动画等重度 GPU 合成效果，避免旧核显驱动被拖垮导致 WebGL 上下文创建失败。若仍失败，会显示简明中文错误并保留「重试 3D 视图」。保留 `http://<地址>/static/webgl-check.html`（纯原生、无 app.css）和 `/static/webgl-check-styled.html`（带页面样式）诊断页；并查看 `edge://gpu` 的 Graphics Feature Status。
- 图表：自研 Canvas2D 多序列图，按 `group+unit` 分卡，支持图例开关、悬停读数、实时追加、结果页回放光标；副标题显示“随演示帧更新 · 每帧 1 点 · 帧 x/N”，结果页显示“共 N 帧”，帧滑块/标签与数据对齐（`n_frames` = 观测点数）。
- 交互：快速配置显示“每帧步数 / 总帧数 / 演示帧率”（取代分离的采样间隔/轨迹帧间隔）；参数滑块/数值联动，运行设置含演示帧率（1–30 fps，默认取场景值），运行中调整即时生效且不弄脏参数；开始/暂停/继续/单步/重置/停止，其中 `step` 推进 1 帧并保持暂停；主进度显示“帧 x/N + 引擎第 s/S 步 · 每帧 N 步”；运行中重置安全；暂停后改参数禁用“继续”并提示重新开始；完成后可查看结果页、下载归档。
- 加载已有结果：路径输入框右侧有文件夹按钮，点击在弹窗内打开**服务器目录浏览器**（参考 DII server browse）：上一级、可编辑路径与「转到」、子目录列表、`含 run.json` 徽标与当前目录状态；仅当当前目录含 `run.json` 时可点「选择此目录」回填路径（不自动提交）。**本地回环与 `--host 0.0.0.0` 统一使用这套服务器目录浏览器**（不启用本地原生文件选择框）；长路径输入框默认显示路径末尾段（选中运行目录名清晰可见）；页面与静态资源响应带 `Cache-Control: no-cache`、`/api/` 带 `no-store`，静态资源 URL 带 `?v=6` 强制刷新旧缓存。浏览受 `--root` 限制（root 为空仅本机回环可浏览）；跳过隐藏目录与符号链接；接口 `GET /api/runs/browse?path=` 返回 `path/parent/root/restricted/has_run/dirs/truncated`。
- 安全与健壮性：JSON + 同源校验降低 CSRF 风险；token/Host/root 约束；外部 `run.json` 颜色/文本严格校验并使用 DOM `textContent` 渲染；畸形归档不会导致 500；关闭/刷新页面释放会话；会话上限 64、TTL 回收。

## 5. 测试与结构

```bash
cd duivyengine
pytest -q
```

测试套件共 189 项（engine 98 + content 24 + web_cli 67）覆盖：势能有限差分/维里/二面角梯度、退化几何与参数校验、NVE/NVT/NPT 动力学与 NPT 即时评估、邻居位移安全、盒长下限、自适应检查与有限性、10 课程完整运行与科学数值断言、统一帧/采样时间轴、可调输出间隔（引擎/API/CLI/归档与非整除末帧）与 `demo_fps` 节奏、目录浏览与 root 约束、CLI/API/安全/会话生命周期/归档容错。

```text
duivyengine/
├── duivyengine/engine/       # 教学原生引擎（core/geometry/potentials/ensembles/observables/pipeline/scenario/registry）
├── duivyengine/web/backend/  # FastAPI + Jinja2 + 会话/Worker/内容加载/安全
├── duivyengine/web/frontend/ # templates/ + static/（ES Modules、自研 Canvas 图表、vendor Mol*）
├── duivyengine/content/      # lessons/<id>/{scenario.json, lesson.json}
├── duivyengine/schema/       # scenario.schema.json, lesson.schema.json
├── tests/                    # engine / content / web_cli
└── docs/ docs_zh/ docs_en/   # 设计、实现契约与文档
```

## 6. 扩展内容/势能

- 新增课程：在 `content/lessons/<id>/` 放置 `scenario.json` 与 `lesson.json`，用 `die validate --content DIR` 校验；`scenario.parameters` 中的 `path` 指向配置内可覆盖位置；`observables` 的 key 对应引擎快照路径（`energy.terms.*`、`temperature`、`pressure`、`structure.*` 等）。
- 新增势能项：实现 `PotentialTerm` 接口并接入 `ForceField`；`ExternalPotentialTerm` 可包装外部/ML 势能（返回能量、力、维里）以参与统一白盒管线与观测。
