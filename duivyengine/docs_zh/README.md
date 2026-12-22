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

- `die run` 归档目录包含 `run.json`、`trajectory.pdb`、`observables.json`、`run.log`；`run.json` 记录场景、参数、seed、`energy_scale`、`ensemble`、自检结果。
- 上限保护：步数 ≤ 100000，`dt` ≤ 1.0 ps；出现数值非有限或校验失败时不会落盘非法 JSON，也不会留下空输出目录。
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
- **安全护栏**：NPT 盒长存在基于 `rlist` 的安全下限（例如 08 场景为 2.245 nm），触底时限制恒压缩放并记录事件；邻居列表按固定步数 + 原子位移（skin/2）+ 盒缩放检查重建；恒压缩放后立即重算力/能量/维里，保证观测与控制一致。
- **教学取舍**：LJ/Coulomb 沿用未平移/未切换截断以保留旧课件一致的能量账本；截断不连续性对 NVE 漂移的影响在课程与代码文档中明确说明。真空水场景使用软化力常数与较小初温，仅用于演示早期团聚，不代表真实水模型。

## 4. Web 前端

- 页面：课程总览 `/`、课程实验台 `/lesson/<id>`、结果回放 `/results/<run_id>`、错误页。
- 视觉：DuIvy 品牌（常春藤绿/暖象牙/墨蓝），浅/深主题切换并持久化，响应式布局，细腻卡片/过渡/微交互。
- 3D：Mol* 单实例加载 PDB，显示原子/键与周期盒子（有 `CRYSTAL1`/box 时），帧更新保持相机，支持重置视角；无 WebGL 或加载失败有友好提示与重试。
- **WebGL/核心显卡**：Mol* 使用原生 `Viewer.create` 初始化，且先于 Canvas2D 图表创建 WebGL 画布；页面已移除 `backdrop-filter`、大模糊滤镜和循环漂移动画等重度 GPU 合成效果，避免旧核显驱动被拖垮导致 WebGL 上下文创建失败。若仍失败，会显示简明中文错误并保留「重试 3D 视图」。可用 `http://<地址>/static/webgl-check.html`（纯原生、无 app.css）和 `/static/webgl-check-styled.html`（带页面样式）对比诊断；并查看 `edge://gpu` 的 Graphics Feature Status。
- 图表：自研 Canvas2D 多序列图，按 `group+unit` 分卡，支持图例开关、悬停读数、实时追加、结果页回放光标。
- 交互：参数滑块/数值联动；开始/暂停/继续/单步/重置/停止；运行中重置安全；暂停后改参数禁用“继续”并提示重新开始；完成后可查看结果页、下载归档。
- 安全与健壮性：JSON + 同源校验降低 CSRF 风险；token/Host/root 约束；外部 `run.json` 颜色/文本严格校验并使用 DOM `textContent` 渲染；畸形归档不会导致 500；关闭/刷新页面释放会话；会话上限 64、TTL 回收。

## 5. 测试与结构

```bash
cd duivyengine
pytest -q
```

测试套件（157+ 项）覆盖：势能有限差分/维里/二面角梯度、退化几何与参数校验、NVE/NVT/NPT 动力学与 NPT 即时评估、邻居位移安全、盒长下限、自适应检查与有限性、10 课程完整运行与科学数值断言、CLI/API/安全/会话生命周期/归档容错。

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
