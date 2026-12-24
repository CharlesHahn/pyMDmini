# DuIvyEngine 开发实现契约（v0.1）

> 本文件定义 engine / content / web backend / frontend 四个并行工作域的接口与数据格式，作为实现与评审的唯一契约。

## 1. 开发约定

- 纯 Python >=3.10；核心引擎只依赖 NumPy；Web 依赖（fastapi / uvicorn / jinja2）为默认安装依赖。
- 不引入任何 Node 构建步骤；前端是随包分发的原生 HTML/CSS/ES Modules + vendored 静态库（Mol*）。
- 单位：长度 nm、能量 kJ/mol、质量 g/mol、时间 ps、电荷 e、温度 K、压力 bar；二面角/improper 内部弧度，结构观测量 `structure` 用 nm / 度（deg）。
- 所有随机性通过显式 seed → `np.random.default_rng(seed)`，保证可复现。
- 内容文件为 UTF-8 JSON；默认中文教学文案（技术标识符与代码全英文）。
- 每个工作域只修改自己拥有的文件；接口如有必要变更，先在完成报告中说明。

## 2. 目录与写入范围

```text
duivyengine/
├── pyproject.toml
├── README.md
├── duivyengine/
│   ├── __init__.py                # root: __version__ = "0.1.0"
│   ├── __main__.py                # backend-agent: CLI `die`
│   ├── engine/                    # engine-agent
│   │   ├── core.py
│   │   ├── geometry.py
│   │   ├── potentials.py
│   │   ├── ensembles.py
│   │   ├── observables.py
│   │   ├── pipeline.py
│   │   ├── scenario.py
│   │   └── registry.py
│   ├── web/
│   │   ├── backend/               # backend-agent
│   │   │   ├── server.py
│   │   │   ├── session.py
│   │   │   ├── worker.py
│   │   │   └── content_loader.py
│   │   └── frontend/              # frontend-agent
│   │       ├── templates/*.html
│   │       └── static/{app.css, *.js, vendor/molstar.js, vendor/molstar.css, vendor/MOLSTAR_LICENSE.txt}
│   ├── content/lessons/<id>/{scenario.json, lesson.json}   # content-agent
│   ├── content/{templates,themes,assets}/                  # content-agent
│   └── schema/{scenario.schema.json, lesson.schema.json}   # content-agent
└── tests/
    ├── test_engine.py             # engine-agent
    ├── test_content.py            # content-agent
    └── test_web_cli.py            # backend-agent
```

## 3. Engine 契约

### 3.1 core.py

```python
K_B = 0.008314462618      # kJ/(mol·K)
KE_COUL = 138.935458      # kJ·nm/(mol·e²)
BAR_CONV = 16.6054        # bar per kJ/(mol·nm³)

@dataclass
class Particle:
    name: str; mass: float; charge: float
    position: np.ndarray; velocity: np.ndarray
    sigma: float = 0.0; epsilon: float = 0.0
    force: np.ndarray = zeros(3)

@dataclass(frozen=True) Bond: i, j, k, r0
@dataclass(frozen=True) Angle: i, j, k, k_theta, theta0
@dataclass(frozen=True) Dihedral: i, j, k, l, k_phi, n, delta
@dataclass(frozen=True) Improper: i, j, k, l, k_improper, chi0

@dataclass
class System:
    particles: list[Particle]
    box: float | None = None
    bonds/angles/dihedrals/impropers: list[...]
    step: int = 0; time: float = 0.0; virial: float = 0.0
    pairs: list[tuple[int, int]] = []
    # snapshot()/restore(snapshot) 保存位置/速度/力/step/time/virial/pairs
```

### 3.2 geometry.py

- `distance_pbc(r_i, r_j, box)`：最小镜像向量（从 j 指向 i）。
- `vec_length`、`vec_angle`、`vec_dihedral`：二面角用标准公式
  `phi = atan2((n1×n2)·(r_jk/|r_jk|), n1·n2)`；`n1=r_ij×r_jk, n2=r_jk×r_kl`，约定 cis=0、trans=±180。
- `build_verlet_list(system, rcut, rlist=None) -> list[tuple[int,int]]`：构建邻居对（i<j），排除 1-2、1-3、1-4；校验参数（rcut>0、rlist>rcut、有盒子时 rcut<=box/2-0.01 等）。
- 二面角梯度必须精确：
  `g_i = d/|n1|²·n1`，`g_l = -d/|n2|²·n2`，
  `alpha=(r_ij·r_jk)/d²`，`beta=(r_kl·r_jk)/d²`，
  `g_j = -g_i - d·alpha/|n1|²·n1 - d·beta/|n2|²·n2`，
  `g_k = -g_l + d·alpha/|n1|²·n1 + d·beta/|n2|²·n2`；
  力 `F_m = dU/dφ · g_m`（proper 用 `dU/dφ = -k·n·sin(nφ-δ)`，improper 用 `dU/dχ = k·(χ-χ0)`）。

### 3.3 potentials.py

- 提供独立可测试的势能项（势能+力+维里）：
  `LennardJonesTerm`（Lorentz-Berthelot）、`CoulombTerm`、`BondTerm`、`AngleTerm`、`DihedralTerm`、`ImproperTerm`；
  另提供 `ExternalPotentialTerm`（包装 callable/ML adapter → 能量/力，展示统一势能接口）。
- 每个 term 有稳定 `name`（写入 `energy.terms`）：`"lj"`, `"coulomb"`, `"bond"`, `"angle"`, `"dihedral"`, `"improper"`；自定义 term 用自定义 name。
- `ForceField(terms, cutoff=None)`，方法 `evaluate(system) -> ForceEvaluation(total_energy, term_energies: dict, virial)`：
  - 累加力到 `particle.force`（先清零），同时计算 `system.virial`（平移不变 Σr·F 约定）；
  - 非键项只对 `system.pairs` 中且 `r<=cutoff`（若设置）的对计算；LJ 仅当双方 sigma/epsilon>0；Coulomb 仅当双方 |q|>1e-12。
- 同时暴露标量参考函数（如 `lj_pair`, `coulomb_pair`）方便教学与有限差分测试。
- 性能目标：125 Ar 粒子 1000 步 `die run` 运行在数秒内；实现时优先向量化或高效 NumPy 运算。

### 3.4 ensembles.py

- Velocity Verlet 积分原语（半踢/漂移/半踢）由 pipeline 显式调用；
- `temperature(system)`：`N<=1` 返回 0，否则 `T = 2·E_kin/((3N-3)·K_B)`；
- `kinetic_energy(system)`；
- `pressure_from_virial(system, T, box)`：`P = (N·K_B·T + W/3)/V · BAR_CONV`；
- `maxwell_boltzmann_velocities(system, T, rng)`：重设速度并去质心；
- `BerendsenThermostat(target_temperature, tau)`：`λ=sqrt(1+(dt/τ)(T0/T-1))`；记录 T_before/after；
- `BerendsenBarostat(target_pressure, tau, beta)`：`μ=[1-β(dt/τ)(P0-P)]^(1/3)`，绕盒中心缩放坐标与 `system.box`，限幅 ±1%/步；
- 接口风格便于 pipeline 产生白盒事件与观测。

### 3.5 observables.py

- `snapshot(system, force_evaluation, temperature?) -> dict`，结构严格为：

```json
{
  "step": 0, "time": 0.0,
  "energy": {
    "potential": 12.0, "kinetic": 2.0, "total": 14.0,
    "terms": {"bond": 12.0}
  },
  "temperature": 300.0,
  "virial": 0.0,
  "pressure": null,
  "structure": {"bond_0_1": 0.15, "angle_0_1_2": 109.5,
                "dihedral_0_1_2_3": 60.0, "improper_0_1_2_3": -37.6}
}
```

  - `pressure` 仅在 `box` 非空时计算（bar），否则 `null`。
  - `structure` 对每个 bond/angle/dihedral/improper 自动生成键 `bond_i_j`（nm）、`angle_i_j_k`（deg）、`dihedral_i_j_k_l`（deg）、`improper_i_j_k_l`（deg）。
- `frame_pdb(system, step) -> str`：单帧 PDB 文本（TITLE、CRYST1、MODEL、ATOM 坐标 Å、CONECT 键、ENDMDL）。
- `format_observables_csv(samples) -> str`（可选帮助函数）。

### 3.6 pipeline.py

```python
@dataclass
class StepOutcome:
    events: list[dict]      # 白盒阶段事件，JSON 可序列化
    sampled: bool           # 本步是否产生新 sample
    framed: bool            # 本步是否产生新 frame

class Simulation:
    def __init__(self, scenario, *, overrides=None, steps=None, dt=None, seed=None, sample_stride=None)
    # 初始化：构建 system/ForceField，处理 initial_temperature（用 seed 生成 MB 速度），
    # 构建初始邻居/非键对，计算初始力/能量；step=0, time=0。
    # sample_stride 非空时覆盖有效采样步长（Web 用它强制 sample_stride = frame_stride）；
    # frame_stride 仍来自 scenario.run（内置内容令两者相等）。
    system: System
    force_field: ForceField
    total_steps: int
    sample_stride: int
    frame_stride: int
    def sample(self) -> dict
    def frame_pdb(self) -> str
    def step(self) -> list[dict]      # 推进 1 步，返回本步白盒事件列表
    def snapshot_state(self) / restore_state(state)
```

- 事件示例（字段可适当增补但须含 `event` 与 `stage`/`step`）：
  - `{"event":"stage","stage":"neighbor_list","step":1,"pairs":2708}`
  - `{"event":"stage","stage":"force_eval","step":1,"term_energies":{...},"virial":...}`
  - `{"event":"stage","stage":"half_kick_1","step":1}`
  - `{"event":"stage","stage":"drift","step":1}`
  - `{"event":"stage","stage":"half_kick_2","step":1}`
  - `{"event":"stage","stage":"thermostat","step":1,"lambda":...,"temperature_before":...,"temperature_after":...}`
  - `{"event":"stage","stage":"barostat","step":1,"mu":...,"box_before":...,"box_after":...}`
- 积分器 Velocity Verlet；每步顺序：邻居检查/重建 → 半踢1 → 漂移 →（可选 wrap）→ 邻表检查 → 力/能量/维里 → 半踢2 → 恒温 → 恒压 → step/time++。首步使用初始力，不重复跳步。
- NVE/NVT/NPT 由 `scenario.run` 决定；`initial_temperature` 非空时用初始当前位置 + MB 速度覆盖 JSON 初速度。

### 3.7 scenario.py

- `Scenario`：解析/校验 `scenario.json`，属性：
  `id, title, summary, category, concepts, tags, difficulty, order, parameters, observables, checks, config, run`；
  `to_public_dict()` 返回 JSON 可序列化元数据（含 `parameters`, `observables`, `run` 默认值）。
- 参数覆盖：`parameters` 每项含 `key, path, label, unit, value` 及可选 `min/max/step/description`；
  `path` 为点分 JSON 路径（列表索引用整数，如 `system.bonds.0.k`），`value` = 配置中该路径当前值；
  覆盖值按类型写入深拷贝后的配置；校验范围/类型。
- `ScenarioRunner(scenario, *, overrides=None, steps=None, dt=None, seed=None, sample_stride=None)`：
  - `simulation: Simulation`，`total_steps`，`sample_stride`，`frame_stride`，`samples: list[dict]`（初始含 step=0 sample），`frames: list[str]`（初始含 step=0 frame），`step: int`，`finished: bool`；
  - `total_frames` 属性：`1 + ceil(total_steps / frame_stride)`（`total_steps == 0` 时为 1；初始帧 + 每个 stride 倍数及末尾追加帧）；
  - `step_once() -> StepOutcome`：执行一步；按 `sample_stride`/`frame_stride` 追加（最终步即使不整除也会追加 sample/frame）；
  - `run(on_event=None, on_sample=None, on_frame=None, cancel=None) -> dict`；
  - `summary() -> dict`：`energy_initial/energy_final/energy_drift_percent/temperature_mean/temperature_final/box_initial/box_final/checks`；
  - `write_run_dir(directory, *, status="finished", started_at=None, log_lines=None) -> Path`：写 `run.json`, `trajectory.pdb`, `observables.json`, `run.log`；
  - checks 支持 `kind="energy_drift_percent"`（max）与 `kind="observable_mean"`（key + min/max，或 `reference_path` + 相对 `tolerance` + 可选 `tail_fraction`），每项 `{"label","passed","value","description"?}`。
- 校验参数默认值、索引合法性、box/cutoff 安全范围等。

### 3.8 registry.py

```python
builtin_content_dir() -> Path
content_dirs(extra=None) -> list[Path]
list_scenarios(extra_content_dirs=None) -> list[Scenario]        # 按 order,id 排序
load_scenario(scenario_id, extra_content_dirs=None) -> Scenario
list_lessons(extra_content_dirs=None) -> list[dict]              # lesson.json + scenario meta 合并
load_lesson(lesson_id, extra_content_dirs=None) -> dict
validate_content(target=None, extra_content_dirs=None) -> ValidationResult(ok, errors, warnings, checked_scenarios, checked_lessons)
```

## 4. Content 契约

- `content/lessons/<id>/scenario.json` 例：

```json
{
  "id": "bond_vibration", "title": "键伸缩：谐振子", "summary": "…",
  "category": "分子结构", "concepts": ["bond"], "tags": ["NVE", "bond"], "difficulty": 1, "order": 30,
  "system": {
    "box": null,
    "atoms": [{"name":"C","mass":12.0,"charge":0.0,"position":[0,0,0],"velocity":[0,0,0],"sigma":0.0,"epsilon":0.0}],
    "bonds": [{"i":0,"j":1,"k":300000.0,"r0":0.12}], "angles": [], "dihedrals": [], "impropers": []
  },
  "nonbonded": {"lj": false, "coulomb": false, "cutoff": null, "rlist": null, "neighbor_rebuild": 1, "use_neighbor_list": false},
  "run": {"dt": 0.0002, "steps": 900, "seed": 42, "ensemble": "NVE", "initial_temperature": null,
          "sample_stride": 10, "frame_stride": 10, "demo_fps": 15},
  "parameters": [{"key":"bond_k","path":"system.bonds.0.k","label":"键力常数 k","unit":"kJ/(mol·nm²)","value":300000.0,"min":50000.0,"max":600000.0,"step":10000.0,"description":"…"}],
  "observables": [
    {"key":"energy.terms.bond","label":"键势能","unit":"kJ/mol","group":"energy","color":"#0f766e"},
    {"key":"energy.kinetic","label":"动能","unit":"kJ/mol","group":"energy","color":"#d97706"},
    {"key":"energy.total","label":"总能量","unit":"kJ/mol","group":"energy","color":"#334155"},
    {"key":"structure.bond_0_1","label":"键长 r","unit":"nm","group":"structure","color":"#7c3aed"}
  ],
  "checks": [{"label":"能量守恒","kind":"energy_drift_percent","max":1.0}]
}
```

- `content/lessons/<id>/lesson.json`：

```json
{
  "id": "bond_vibration", "title": "键伸缩：谐振子", "subtitle": "…",
  "category": "分子结构", "order": 30,
  "summary": "…", "concepts": ["bond", "harmonic oscillator"], "tags": ["NVE", "bond"],
  "sections": [{"heading": "为什么需要它", "html": "<p>…</p>"}],
  "questions": ["…"]
}
```

- 必须覆盖旧 pymdmini 教学场景（目录 id）：
  - `01_inertia`（惯性/静止自由粒子）
  - `02_nonbonded`（LJ+Coulomb 双粒子）
  - `03_bond`（谐振键）
  - `04_angle`（SPC/E 水分子键角）
  - `05a_h2o2_dihedral`（proper dihedral：修正几何，两 HOO 角 100°，初始 φ=60°，k=8,n=2,δ=π）
  - `05b_nh3_improper`（平衡 NH3 几何：N-H=0.101，HNH=107.8°，N 高度≈0.036351，k=120）
  - `06_lj_nve`（125 Ar，L=2.5, σ=.34, ε=.98, rc=.85*L/2, rlist=rc+.05, neighbor_rebuild=20, dt=.002, steps=1000，seed=42，初温 300K）
  - `07_lj_nvt`（同体系 + Berendsen T=300, tau=0.2，初温 500K，steps=1500）
  - `08_lj_npt`（同体系 + thermostat + Berendsen P=1, tau=1.0, beta=1.0——真实气体压缩率 1/P，steps=3000，初温 300K）
  - `09_water_vacuum`（20 个混合柔性水，可选，steps 可较短如 1000 以适合演示）
  LJ 125 原子的初始位置用脚本网格+微扰生成后写入 scenario.json；原子名 `Ar`。
- **统一演示时间轴与帧率**：内置内容统一令 `run.frame_stride = run.sample_stride`（采样步长保持原值，科学数值与 checks 不变），每帧 = `frame_stride` 个引擎步并同时追加 1 个 sample 与 1 帧 PDB（帧数 = 采样数，`1 + ceil(steps/frame_stride)`）。默认时间步长/步数：`01`/`02`/`03`/`04`/`05a`/`05b`/`09` 取 `dt = 0.0002 ps`（0.2 fs；09 软化柔性水保持小步长），`06/07/08` 取 `dt = 0.002 ps`（2 fs）；小体系按主模式约 6 个周期采样（01=1000/0.2 ps、02=10000/2 ps≈2.2 次来回、03=900/0.18 ps、04=600/0.12 ps、05a=3000/0.6 ps、05b=800/0.16 ps），LJ 流体为 06=1000/2 ps、07=1500/3 ps、08=3000/6 ps（NPT 以真实气体压缩率 β=1/P=1 bar⁻¹ 完整收敛到 1 bar 平衡盒长 ~17.3 nm），09=1000/0.2 ps。默认输出间隔：`03_bond`/`05a` 10 步/帧、`04_angle`/`05b` 5 步/帧、`01`/`02` 50 步/帧、`06` 10 步/帧、`08` 30 步/帧、`07` 15 步/帧、`09` 25 步/帧；内置帧数为 01→21、02→201、03→91、04→121、05a→301、05b→161、06/07/08→101、09→41。`run.demo_fps` 为可选整数 1–60，内置为 01=3、02=20、03=15、04=15、05a=30、05b=20、06/07/08=10、09=4（默认演示约 6–10.3 s）。
- 每个 lesson 文案（中文）要有教学深度：核心思想/公式、参数意义、应观察到的现象、常见误区/边界；页面美观展示。

## 5. CLI 契约（`duivyengine/__main__.py`）

- 入口 `main()`，`argparse`，`prog="die"`；`die --version` 打印 `die 0.1.0`。
- 子命令：
  - `die list [--content DIR]`：按 order 列出 id/标题/类别/步数/dt/系综，文本对齐。
  - `die info <scenario_id> [--content DIR]`：标题、摘要、概念、参数（key/label/unit/default/range）、观测量、运行设置、checks。
  - `die run <scenario_id> [-o DIR] [--steps N] [--seed N] [--dt X] [--set key=value ...] [--content DIR] [--quiet]`：
    默认输出目录 `./die_runs/<scenario_id>-<timestamp>`（或 `-o` 指定）；运行并定期打印简洁进度；结束打印 summary、checks、输出目录；错误 `SystemExit` 非零。
  - `die validate [PATH] [--content DIR]`：调用 `validate_content`，打印错误/告警；失败非零退出码。
  - `die web [--host 127.0.0.1] [--port 8888] [--token TOKEN] [--root DIR] [--content DIR] [--runs-dir DIR] [--no-browser]`：
    - 端口占用自动顺延（最多 10 次）；
    - 本地回环自动打开浏览器（除非 `--no-browser`）；
    - 非回环绑定无 token 时自动生成 token（`secrets.token_urlsafe(16)`），URL 打印 `?token=...`；打印访问地址、root、runs dir、token、Ctrl+C 提示；
    - 调用 `uvicorn.run(create_app(...), host=..., port=..., log_level="warning")`。
- 与 DII 一致的清晰 `error: ...` 输出。

## 6. Web 后端契约

### 6.1 create_app / server.py

```python
def create_app(*, content_dirs=None, runs_dir=None, token="", root="", allowed_hosts=None) -> FastAPI
```

- Jinja2Templates：`web/frontend/templates`；StaticFiles：`/static` → `web/frontend/static`。
- 模板 base 需要 `brand="DuIvyEngine"`, `version`, `lessons`（nav 列表，含 id,title,category,order），`recent_runs`（list[dict]），`active_lesson_id`。
- 页面：
  - `GET /` → `index.html`：课程卡片 + 最近运行 + load results 模态框输入路径加载。
  - `GET /lesson/{lesson_id}` → `lesson.html`：上下文 `lesson`（dict）、`scenario`（`Scenario.to_public_dict()`）、`recent_runs`；模板内嵌 `page_data` JSON（`{"lesson": ..., "scenario": ...}`）供前端 JS 使用。
  - `GET /results/{run_id}` → `results.html`：服务端加载 run 元数据（manager registry 或 `runs_dir`）；上下文 `run`、`run_id`；前端通过 API 加载数据/帧。
- API：
  - `GET /api/health` → `{"status":"ok","version":"0.1.0"}`
  - `GET /api/scenarios` → `{"scenarios":[scenario.to_public_dict(), ...]}`
  - `POST /api/sessions` body `{"scenario_id": str, "parameters": {key: value,...}?, "steps": int?, "seed": int?, "dt": float?, "frame_stride": int?, "demo_fps": number?}`（`frame_stride` 可选 1–100000 且总帧数 ≤ 10000；`demo_fps` 可选 0–60）→ `{"session_id": str, "total_steps": int, "total_frames": int, "frame_stride": int, "demo_fps": number}`；Web 后端强制 `sample_stride = frame_stride` 并把相同覆盖传给 `ScenarioRunner`/`Simulation`；非法参数 HTTP 400 `{"detail": "..."}`。
  - `GET /api/sessions/{id}/state?since_sample=N&since_log=M` →
    ```json
    {"session_id":"…","status":"ready|running|paused|finished|error|cancelled",
     "step":0,"total_steps":1000,
     "samples":[...new samples from index N...],
     "frame_index":0,"frame_count":1,
     "frame_stride":10,"total_frames":101,"demo_fps":10,
     "logs":[{"seq":0,"level":"info","message":"..."}],
     "stage_trace":[{"stage":"neighbor_list",...}],
     "summary":null|{...},"run_id":null|"…","error":null|"…"}
    ```
    `since_sample`/`since_log` 为已收到数量游标（默认 0 返回全部）。
  - `POST /api/sessions/{id}/control` body `{"action":"start|pause|resume|step|reset|stop"}` 或 `{"action":"set_fps","fps": number}` → `{"ok":true}` 或 400；`reset` 重置到初始状态（samples/frames 重置初始一项、logs 清空、step=0、status=ready）；`step` 在 paused/ready 下推进 1 帧（`frame_stride` 个引擎步或剩余步数）后保持 paused；`resume` 立即发出下一帧后再按帧率节奏推进；`set_fps` 运行中实时调速且不改变已保存归档；`stop` → cancelled。
  - `GET /api/sessions/{id}/frame/{index}` → `text/plain; charset=utf-8` PDB；越界 404。
  - `POST /api/runs/load` body `{"path":"..."}` → `{"run_id": "..."}`；验证 run.json 存在；路径在 `root` 约束外则 403（loopback 且 root 为空时允许任意可读路径）。
  - `GET /api/runs/browse?path=` → 服务器目录浏览：`{"path","parent","root","restricted","has_run","dirs":[{"name","path","has_run"}],"truncated"}`；默认起点为允许的 `runs_dir`（否则 root/cwd/home）；`path` 为 `run.json` 时取父目录；其他文件/不存在 400；受 `root` 约束（越界/符号链接逃逸 403，parent 到 root 截止），root 为空仅 loopback 可浏览；仅列直接子目录，跳过隐藏项与符号链接，最多 500 项，按名称 casefold 排序；`has_run` 要求非符号链接的 `run.json` 普通文件。
  - `GET /api/runs/{run_id}/data` → `{"run": {...}, "observables": [...], "n_frames": N}`。
  - `GET /api/runs/{run_id}/frame/{index}` → PDB text。
  - `GET /api/runs/{run_id}/download/{name}`：仅允许 `run.json|observables.json|trajectory.pdb|run.log`，返回文件下载。
- 安全：token 非空时支持 query `?token=` 设置 cookie 与 cookie 校验；`allowed_hosts` 校验 Host（若提供）；安全响应头（`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`）；异常处理器返回 404/500 页面或 JSON。

### 6.2 session / worker 语义

- `SessionManager(content_dirs, runs_dir, root)`：`create(scenario_id, parameters=None, steps=None, seed=None, dt=None, demo_fps=None, frame_stride=None) -> Session`；`frame_stride` 缺省取 `scenario.run.frame_stride`，`demo_fps` 默认取 `scenario.run.demo_fps`（缺省回退 8）；Web 会话强制 `sample_stride = frame_stride`。
- `WebSession` 维护 `ScenarioRunner`、frames/samples/logs、状态机、worker thread；
  worker 每轮推进 1 个显示帧（`frame_stride` 个引擎步或剩余步数），`runner.step_once()` 记录 sample/frame/log/stage_trace；按 `demo_fps` 用 Condition 等待每帧 `1/demo_fps` 秒（`0` 为不限速快速路径），`resume` 立即发出下一帧后再继续节奏，`set_fps` 实时调速；到 total_steps → finished、写 run 目录 `runs_dir/<run_id>` 并注册 recent runs（observables/trajectory/run.json 计数均等于 `total_frames`，run.json 记录实际生效的 `frame_stride`/`sample_stride`）；异常 → error；`pause` 等待 Condition；`step` 推进 1 帧后 paused；`reset` 重建 runner；`stop` → cancelled。
- run_id 形如 `YYYYmmdd-HHMMSS-<scenario_id>`（重名加后缀）。
- 线程安全；状态查询快速返回。

### 6.3 content_loader.py

- 封装 `engine.registry` 加载供页面与模板上下文：`load_catalog(extra_content_dirs=None)` 提供 lessons nav、scenario public dicts、raw lessons。

## 7. 前端契约（`web/frontend/`）

- 模板：`templates/base.html`, `index.html`, `lesson.html`, `results.html`, `error.html`；`web/frontend/index.html` 与 `app.js` 旧占位需移除/替换。
- 静态：`static/app.css`、`static/app.js`、`static/lesson.js`、`static/results.js`、`static/viewer.js`（Mol* 封装）、`static/charts.js`（自定义 Canvas 实时图表）、`static/vendor/molstar.js`、`molstar.css`、`MOLSTAR_LICENSE.txt`（从 DII vendor 复制，MIT）。
- 视觉要求：**必须精致漂亮**——DuIvy 品牌气质（常春藤绿/深海蓝/暖米白，清晰层级、优雅排版、细腻阴影/圆角/过渡、响应式、浅/深主题切换）；不能只是默认控件堆砌；课堂大屏 & 笔记本都好看。
- 功能：
  - 首页：课程卡片（分类/难度/步数/dt/系综/标签）、最近运行、Load Results 模态框（输入路径调用 `/api/runs/load` 跳转结果页；路径输入右侧文件夹按钮切换到弹窗内服务器目录浏览器：上一级/路径跳转/子目录列表与 `含 run.json` 徽标/仅含 `run.json` 时可选中回填路径且不自动提交；无效输入路径打开浏览时自动回退默认位置；同时复用原弹窗焦点陷阱与关闭复位）。
  - 课页：`body.lesson-page` 与站点其他页面统一共享 `--content-max: 1320px` 对齐轴（hero/narrative/questions/workspace/result/footer 同宽）；展示 lesson 叙事 sections/questions；实验台移除顶部 transport bar，主区 `.lab-main` 为「3D + 实时观测量」两列：左列 3D 卡（白色舞台、原生控件恢复、frame_index 更新、模型标签 `frame-k`、保持相机、窄列时原生右侧面板覆盖且保留视口工具栏可点）+ 紧凑 `#stageCard` 白盒阶段透视；右列实时观测量图表（`#chartsArea` 单列紧凑图表卡、与左列等高、内部滚动、保留图例/tooltip/副标题“随演示帧更新 · 每帧 1 点 · 帧 x/N”）；**右侧「模拟控制」是页面级侧边栏**：base 在 `</main>` 后提供 `{% block right_sidebar %}`，lesson 渲染 `<button id="configHandle" class="control-toggle">`（与左侧 `#sidebarToggle` 对称的圆形把手）和 `<aside class="control-sidebar" id="configPanel">`（`--control-w: 288px`、sticky 通栏高度、自身滚动、左细边框/渐变背景，非实验台网格列），内容含 `#frameProgressLabel` 仅显示 `帧 x/N` + 状态 pill（无进度条/百分比）、`#btnPrimary` 单主按钮（开始/暂停/继续/重新开始/再次运行/准备中）、`#btnStep`、`#btnReset`、`#optDemoFpsNum` 纯数字 fps 输入、`#controlTip`、可调参数 `#paramForm`、运行设置 steps/seed/dt/**输出间隔 `#optFrameStride`**（含 1/5/10/20/50 快捷档 `.stride-chip` 与 `#btnFrameStrideReset`，实时预览 `#frameStrideHint`/`#runSettingsSummary` 及 `#quickFrameStride`/`#quickFrameInterval`/`#quickTotalFrames`，总帧数超 10000 时 `#runSettingsError` 内联报错并禁用开始/单步/重置；修改后标脏，重建会话生效）、运行日志；≥1500px 桌面侧栏默认可收起（`html.config-collapsed` 宽度归零，偏好 `die-config-collapsed`），`#configHandle`/`#configClose`/`#configToggle` 均可切换，1920 宽屏展开/折叠时内容仍为 1320px、3D/曲线宽度不变，1500–1919px 展开时整体收窄；<1500px 变右侧抽屉（`html.config-open`，默认关闭，`#configToggle`/`#configHandle` 打开，`#configClose`/`#configBackdrop`/Esc 关闭，焦点管理），≤760px 隐藏 `#configHandle` 由工作区按钮打开抽屉；≤999px 3D 与图表上下堆叠。finished 后显示全宽总结/checks/下载/查看结果链接；reset 清空客户端数据；错误友好提示。课页启动先初始化 Mol* 再创建图表。
  - 结果页：先等待原生 Mol* 初始化完成再创建图表；加载 run 数据，Mol* + 帧滑块/播放/暂停，全部观测曲线，checks/summary，下载链接，返回课程链接；`n_frames` 与观测点数一致，帧滑块/标签对齐，显示“共 N 帧”。
  - 动态轮询，避免重叠请求；fetch 错误友好提示。
  - 交互流程约定：课页初始自动创建 session（ready，显示初始 sample/frame，1-based 帧号 `1/N`）；Start 时若参数被修改则重建 session 并 start；Pause/Resume/Step/Reset/Stop 作用于当前 session；Reset 重建/重置到 ready；`set_fps` 通过 control 实时调速。

## 8. 测试与验收

- `tests/test_engine.py`：有限差分核对所有势能力、二面角尺度不变性、PBC/邻居列表/1-4 排除、Velocity Verlet/初始力/能量守恒、维里、恒温恒压、Scenario 覆盖/恢复、run 目录、registry/validate。
- `tests/test_content.py`：所有内置场景可加载/白盒/短步运行、关键几何/初始能量断言、lesson 字段完整、observables 键存在于 snapshot、validate_content 通过。
- `tests/test_web_cli.py`：CLI `--version/list/info/run/validate`、FastAPI TestClient 页面与 API、session 生命周期（创建/start/step/pause/reset/stop/finish/run 持久化）、统一帧/采样时间轴、可调输出间隔（API `frame_stride`、CLI `--frame-stride`/`--nstxout`、非整除末帧与归档字段）、`demo_fps` 解析/节奏/`set_fps`/`step` 1 帧语义、安全 token/host、runs 加载/下载、`die web` 端口辅助函数。
- 最终：`pytest` 全绿；`die` 命令与 Web 实机（Edge 浏览器）视觉验收；干净安装/wheel 包数据完整。

---

## 9. v0.1 实现补充（与初版契约的增量）

- **能量漂移归一化**：`energy_drift_percent = |E_final − E_initial| / energy_scale × 100`，其中
  `energy_scale = max(|E_initial|, E_kinetic_initial, Σ|term energies initial|, 1.0)`；summary 增加 `energy_scale` 与 `ensemble`。
- **自适应检查**：`observable_mean` 支持可选 `tail_fraction`（取末尾采样比例）与 `reference_path`（配置路径，如 `run.thermostat.target_temperature`）+ 相对 `tolerance`；与固定 `min/max` 二选一；非有限值一律失败，`null` 与缺失区分；最终步即使不整除 stride 也会追加 sample/frame。
- **系综一致性**：Scenario 校验强制 NVE 无控温/控压、NVT 必须恒温且无恒压、NPT 两者兼备；不合法抛 `ScenarioError`。
- **NPT 安全**：恒压后立即重算力/能量/维里；盒长设有 `safe_min_box`：非键下限 `2*(max(cutoff, effective_rlist, rlist)+0.01)+1e-6`，有周期性盒子的成键拓扑另有下限 `2*(max(拓扑最小镜像跨度, max bond r0))+0.2`（取最大值且不超过初始盒长）；触底时钳制 `μ` 并记录事件（`min_box/floor_applied/already_at_floor/note` 及能量/维里/压力 after 字段）；初始盒/邻表不满足安全范围直接报错。
- **邻居安全**：重建触发 = 固定 stride + 原子最大位移（最小镜像）> skin/2 + 盒缩放导致的有效邻表距离变化；增加漂移后检查。
- **校验护栏**：重复/非法拓扑、退化几何（零键长/零臂角/近共线角/共线二面角/非键重叠）给出明确错误；ForceField 拒绝非有限能量/维里/力；`System.restore` 校验字段；初始坐标 wrap 再出帧；PDB 两字母元素大小写不敏感。
- **统一演示时间轴与帧率节奏**：内置内容统一 `run.frame_stride == run.sample_stride`，每帧 = `frame_stride` 步并同时追加 1 个 sample 与 1 帧 PDB；`Simulation`/`ScenarioRunner` 支持 `sample_stride` 与 `frame_stride` override（`frame_stride` 1–100000，总帧数 ≤ 10000），Web/CLI 覆盖输出间隔时自动对齐 `sample_stride` 并在 `run.json` 记录实际 `frame_stride`/`sample_stride`。默认 dt/输出间隔/帧数：`01`/`02`/`03`/`04`/`05a`/`05b`/`09` 为 `dt=0.0002 ps`、`06/07/08` 为 `dt=0.002 ps`；`03_bond`/`05a` 10 步/帧、`04_angle`/`05b` 5 步/帧、`01`/`02` 50 步/帧、`06` 10 步/帧、`08` 30 步/帧、`07` 15 步/帧、`09` 25 步/帧；帧数：01 21、02 201、03 91、04 121、05a 301、05b 161、06/07/08 101、09 41。`run.demo_fps` 可选整数 1–60；`POST /api/sessions` 接受可选 `frame_stride`（1–100000）与 `demo_fps`（0–60）并返回 `total_frames/frame_stride/demo_fps`，`state` 含同字段，`control` 支持 `set_fps`；worker 用 Condition 按每帧 `1/demo_fps` 秒节奏推进（`0` 不限速，缺省回退 8），`step` 推进 1 帧并保持 paused，`resume` 先立即发出下一帧；进度/3D 角标/图表副标题/Mol* 模型标签统一 1-based 帧号 `k/N`；完成归档 observables/trajectory/run.json 计数均等于 `total_frames`，结果 `n_frames` = 观测点数。
- **Web/CLI 安全与上限**：`/api/` 不安全方法校验 Origin 与 Sec-Fetch-Site；JSON POST 要求 `Content-Type: application/json`；步数 ≤ 100000、`dt` ≤ 1.0 ps、samples ≤ 50000、frames ≤ 10000、会话 ≤ 64、TTL/空闲回收；新增 `POST /api/sessions/{id}/close`（及 DELETE 别名）；`state` 增加 `epoch`；归档文件/符号链接校验；严格 JSON（`allow_nan=False`）；畸形外部 `run.json` 清洗容错。
- **前端**：Jinja 模板 + 静态 ES Modules；自研 Canvas 图表；Mol* 单实例、白色舞台（`viewportBackgroundColor: #ffffff`）、原生 `Viewer.create` 控件恢复（DII 风格：`layoutShowControls: false` 初始收起，`layoutShowLeftPanel/Sequence: true`、`collapseLeftPanel: true`、`collapseRightPanel: false`；viewport controls/settings/reset/screenshot/expand/fullscreen 启用；初始仅显示画布与视口按钮列，点击 Toggle Controls Panel 展开右 Controls/Structure Tools、左条、顶部 Sequence；Settings/Controls Info 浮层可用；native animation/trajectory 开关禁用，因帧以单帧 PDB 更新）；移除 `backdrop-filter`/大滤镜；保留 `webgl-check.html`/`webgl-check-styled.html` 诊断页；恢复 `model-unitcell-3d` 以显示周期盒子；课页先初始化 Mol* 再建图表、结果页先等待原生 Mol* 初始化再建图表；颜色/文本白名单与 DOM `textContent` 渲染；结果帧缓存 LRU 与最新帧合并队列；bfcache 恢复；模态焦点陷阱；对比度与 aria-live 调整。
- **内容调整**：`05b_nh3_improper` 初速度改为零总动量并更新全部数值；`06/07/08` 使用归一化漂移/自适应温度与盒长检查，`08` 收紧 `beta≤0.001`、`tau_P≥0.5`；`09_water_vacuum` 改名"真空水团簇初探"、网格间距 0.6 nm、软化模型说明与全局结构范围；`05a` 摘要/真实 H₂O₂ 势垒说明修正；其余课程按科学审计修正数值与措辞。演示时间轴统一后，内置内容设置 `frame_stride = sample_stride`；进一步统一小体系时间步长与采样窗口：`01`/`02`/`05a`/`05b` 的 dt 调小至 0.0002 ps（03/04 原本已是 0.0002 ps），`02` 步数 10000（2 ps）、`03` 900（0.18 ps）、`04` 600（0.12 ps）、`05a` 3000（0.6 ps）、`05b` 800（0.16 ps）、`01` 1000（0.2 ps，避免自由粒子跑出 3D 画面）；输出间隔/帧数/演示帧率相应调整（01 与 02 为 50 步/帧，03 与 05a 为 10 步/帧，04 与 05b 为 5 步/帧，帧数依次为 21/201/91/121/301/161；06/07/08 保持 dt=0.002 ps 与 2/3/2 ps，09 因软化柔性键保持 dt=0.0002 ps）。对应课件的实测极值、峰值、周期数、采样间隔与演示约时均按新默认配置重测更新（默认演示约 6–10.3 s）。`08_lj_npt` 进一步把 β 改为真实气体等温压缩率 1/P = 1.0 bar⁻¹（此前液态级 5×10⁻⁴ 会让盒子近乎冻结、永远控不到 1 bar），步数扩为 3000（6 ps）、输出间隔 30 步/帧：默认运行完整展示“初始负压触底 → 膨胀 → 收敛到 1.00±0.01 bar、盒长 ~17.3 nm”的压力平衡过程；β 参数范围调整为 0.01–2.0 bar⁻¹，盒长检查范围调整为 [2.2, 40] nm，课件按新默认全面重写。
- **测试规模**：engine 98 + content 24 + web_cli 67 = 189 项（含目录浏览/root 约束测试与可调输出间隔测试）。
