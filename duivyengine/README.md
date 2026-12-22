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
- **实时实验台**：Mol* 3D 结构/周期盒子/逐帧轨迹、实时 Canvas 曲线（能量分项、温度、压力、盒长、结构量）、白盒阶段透视、参数滑块、可点击图例、浅/深双主题、结果回放与下载。
- **原生 Mol***：使用 `molstar.Viewer.create` 原生初始化（与 DII 相同方式），先于 Canvas2D 图表创建 WebGL 画布；页面不使用 `backdrop-filter`/大模糊滤镜等重度 GPU 合成效果，降低核心显卡驱动压力；提供 `/static/webgl-check.html` 与 `/static/webgl-check-styled.html` 两个自检页用于对比纯原生 Mol* 与带样式页面的 WebGL 状态。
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
| `--set key=value` | 按场景参数 key 覆盖（可多次；数值/布尔/字符串自动解析） |
| `--content DIR` | 额外内容目录（可重复） |
| `--quiet` | 不打印进度 |

`die run` 结束打印能量账本、平均/末态温度、盒长变化、自检（PASS/FAIL）与归档目录；失败时不会留下空输出目录或非法 JSON。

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

- **课程总览 `/`**：课程卡片（分类、难度、标签、步数、时间步、系综、参数数）、最近运行、加载已有结果（输入运行目录路径）。
- **课程实验页 `/lesson/<id>`**：课程叙事与思考题 + 交互实验台：
  - 参数表单由 `scenario.parameters` 自动生成（滑块与数值联动）；可调总步数、种子、时间步；
  - 控制：开始 / 暂停 / 继续 / 单步 / 重置 / 停止；状态 pill、进度条、实时统计卡；
  - Mol* 3D：原子/键/周期盒子（有 `box` 的场景显示晶胞框），逐帧更新并保持相机视角，可一键重置视角；
  - 实时曲线：按观测量分组（能量分解、热力学状态、结构观测量）多序列绘制，点击图例开关曲线，悬停读数；
  - 白盒阶段透视：展示最近一步的完整阶段事件（邻表、半踢、漂移、势能/力、半踢、恒温、恒压）；
  - 完成后展示汇总、自检、结果页链接与下载。
- **结果页 `/results/<run_id>`**：轨迹回放（播放/暂停/逐帧/滑块）、全部观测曲线、汇总与自检、下载 `run.json` / `observables.json` / `trajectory.pdb` / `run.log`。

> 运行中刷新/关闭页面会释放会话；单用户默认最多保留 64 个活跃会话，空闲 15 分钟 / 最长 1 小时自动回收。

### Web API（摘要）

| 端点 | 说明 |
|---|---|
| `GET /api/health` | `{"status":"ok","version":...}` |
| `POST /api/sessions` | 创建会话（`scenario_id`、`parameters`、`steps`、`seed`、`dt`；要求 JSON + 同源） |
| `GET /api/sessions/{id}/state?since_sample=&since_log=` | 增量拉取 samples/logs、状态、进度、`stage_trace`、`epoch`、结果链接 |
| `POST /api/sessions/{id}/control` | `start / pause / resume / step / reset / stop` |
| `GET /api/sessions/{id}/frame/{index}` | 获取单帧 PDB |
| `POST /api/sessions/{id}/close`（或 `DELETE /api/sessions/{id}`） | 立即释放会话 |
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

测试覆盖：势能力有限差分/维里/二面角梯度、NVE/NVT/NPT 动力学与安全护栏（盒长下限、邻表位移检查、恒压后即时力/能量）、自适应检查/有限性、10 个课程完整运行与科学数值断言、CLI/API/会话生命周期/CSRF/token/Host/root 符号链接/下载白名单/畸形归档容错。

详细设计见 [`docs/DESIGN.md`](docs/DESIGN.md) 与 [`docs/IMPLEMENTATION.md`](docs/IMPLEMENTATION.md)；中文使用文档见 [`docs_zh/README.md`](docs_zh/README.md)，English docs see [`docs_en/README.md`](docs_en/README.md)。

## 许可与致谢

- 本项目代码采用 MIT License（见 `LICENSE`）。
- 3D 结构渲染使用 [Mol*](https://molstar.org/)（MIT，vendored 于 `web/frontend/static/vendor/`，随附 `MOLSTAR_LICENSE.txt`）。
- 曲线绘制为项目自研 Canvas 模块，不依赖第三方图表库或 CDN。
