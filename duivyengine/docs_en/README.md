# DuIvyEngine — English Documentation

> Teaching-native molecular dynamics engine · CLI `die` · content-driven web lab

See [`../README.md`](../README.md) for the full package guide and API table, [`../docs/DESIGN.md`](../docs/DESIGN.md) for the design document, and [`../docs/IMPLEMENTATION.md`](../docs/IMPLEMENTATION.md) for the implementation contract.

## Install

```bash
cd duivyengine
pip install -e .
# optional dev extras: pip install -e ".[dev]"
```

Requires Python ≥ 3.10. Web dependencies (NumPy, FastAPI, Uvicorn, Jinja2) are installed by default, so `die web` works right after install. The frontend is plain static HTML/CSS/ES Modules with vendored Mol* and custom Canvas charts; there is no Node.js or build step.

## CLI: `die`

```bash
die --version
die list
die info 06_lj_nve
die run 06_lj_nve -o runs/nve
die run 03_bond --steps 500 --set bond_k=120000
die validate
die web                       # defaults to 127.0.0.1:8888
die web --port 9000 --runs-dir ./class_runs --no-browser
```

- `die run` writes a reproducible archive: `run.json`, `trajectory.pdb`, `observables.json`, `run.log`; `run.json` records the effective `frame_stride`/`sample_stride`.
- `die run --frame-stride N` (alias `--nstxout N`) overrides the output interval: write one PDB frame and one observable sample every N steps (aligns `sample_stride` so frames = samples); when omitted, the scenario's `run.frame_stride`/`sample_stride` are kept.
- Safety limits: `steps <= 100000`, `dt <= 1.0 ps`, `frame_stride` 1–100000 with total frames ≤ 10000; non-finite results fail cleanly without leaving an empty output directory or invalid JSON.
- Extra content directories can be passed via `--content DIR` (repeatable).

### `die web` options

| Option | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Bind address; non-loopback bind generates an access token automatically unless `--token` is given |
| `--port` | `8888` | Automatically advances up to 10 ports if occupied |
| `--token` | auto (non-loopback only) | Access token; `?token=...` sets an HttpOnly cookie on first visit |
| `--root` | empty on loopback; cwd on non-loopback | Directory confinement for loading existing runs (symlink escapes rejected) |
| `--runs-dir` | `./die_runs` | Where web sessions archive completed runs |
| `--content` | none | Additional teaching content directory |
| `--no-browser` | — | Do not open a browser automatically |

## Engine and teaching design

- **White-box pipeline**: every step emits structured stage events — neighbor list → half kick 1 → drift → force/energy/virial → half kick 2 → thermostat → barostat. The web UI shows the latest step's stage trace with key values (`pairs`, term energies, virial, λ, μ, box length).
- **Ten built-in lessons**: `01_inertia`, `02_nonbonded`, `03_bond`, `04_angle`, `05a_h2o2_dihedral`, `05b_nh3_improper`, `06_lj_nve`, `07_lj_nvt`, `08_lj_npt`, `09_water_vacuum`, each with narrative, formulas, tunable parameters, expected observations, pitfalls, and discussion questions.
- **Adaptive checks**: NVE energy drift is normalized by `energy_scale = max(|E0|, E_kin0, Σ|potential terms0|, 1.0)`; NVT/NPT temperature checks support `reference_path` (target temperature), relative `tolerance`, and `tail_fraction`.
- **Unified demo timeline with adjustable output interval**: built-in content sets `run.frame_stride == run.sample_stride` (sample-stride values unchanged, so scientific numbers and checks stay the same). Each frame equals `frame_stride` engine steps and simultaneously appends one observable sample and one PDB frame, so frame count = sample count (`1 + ceil(steps/frame_stride)`). `Simulation`/`ScenarioRunner` accept both `sample_stride` and `frame_stride` overrides; the web backend and CLI align `sample_stride = frame_stride` whenever the output interval is overridden. Progress, viewer badge, chart subtitle, and Mol* model label all show the same 1-based frame index `k/N`; `step` advances exactly one frame (`frame_stride` steps or remaining) and stays paused. **Adjustable output interval**: lesson run settings expose an "输出间隔（步/帧）" number input (default `run.frame_stride`, with quick presets 1/5/10/20/50 and a reset-to-default action) plus a live preview of per-frame physical time `N×dt`, total frames, total duration, and estimated demo length; editing it dirties the run settings like steps/seed/dt and takes effect when the primary button or Reset rebuilds the session; when total frames exceed `MAX_FRAMES = 10000` an inline error is shown and Start/Step/Reset are disabled. **Built-in default dt/steps and sampling**: `01`/`02`/`03`/`04`/`05a`/`05b`/`09` use `dt = 0.0002 ps` (0.2 fs; 09 stays small because it has flexible softened bonds), while `06/07/08` use `dt = 0.002 ps` (2 fs, standard for LJ fluids). Small systems sample about six periods of their main mode (01=1000/0.2 ps, 02=10000/2 ps≈2.2 collision round-trips, 03=900/0.18 ps, 04=600/0.12 ps, 05a=3000/0.6 ps, 05b=800/0.16 ps); LJ fluids use 06=1000/2 ps, 07=1500/3 ps, and 08=3000/6 ps (the NPT lesson converges to the 1 bar equilibrium box of ~17.3 nm with the real gas compressibility β=1/P=1 bar⁻¹), and 09=1000/0.2 ps. Default output intervals: 10 steps/frame for `03_bond`/`05a_h2o2_dihedral`, 5 steps/frame for `04_angle`/`05b_nh3_improper`, 50 steps/frame for `01`/`02`, 10 steps/frame for `06`, 30 for `08`, 15 for `07`, and 25 for `09`; built-in frame counts: 01→21, 02→201, 03→91, 04→121, 05a→301, 05b→161, 06/07/08→101, 09→41.
- **Demo FPS and pacing**: `run.demo_fps` is an optional integer 1–60 (built-ins: 01=3, 02=20, 03=15, 04=15, 05a=30, 05b=20, 06/07/08=10, 09=4; default demo ~6–10.3 s). The lesson run settings include a compact demo-FPS number input (UI 1–30 fps, default from `scenario.demo_fps`); live FPS changes do not dirty parameters. The worker paces one display frame per `1/demo_fps` seconds via Condition waits (`0` = unthrottled fast path for tests/advanced; default from scenario, fallback 8 fps); `resume` emits the next frame immediately and then resumes pacing. `POST /api/sessions` accepts optional `frame_stride` (1–100000, total frames ≤ 10000) and `demo_fps` (0–60) and returns `total_frames`, `frame_stride`, `demo_fps`; `state` exposes the same fields; `control` supports `{"action":"set_fps","fps": number}`; persisted observables, trajectory, and `run.json` counts all equal `total_frames`, and `run.json` records the effective `frame_stride`/`sample_stride`.
- **Safety rails**: NPT barostat clamps box shrinkage at a minimum safe box length derived from `rlist` (e.g. 2.245 nm for lesson 08); neighbor lists rebuild on a fixed stride plus displacement > skin/2 and box changes; forces/energy/virial are recomputed immediately after barostat scaling.
- **Pedagogical trade-offs**: LJ/Coulomb keep the legacy unshifted/unswitched cutoff to preserve energy bookkeeping consistent with the earlier courseware; cutoff discontinuity and its drift impact are documented explicitly. The vacuum-water lesson uses softened force constants and low temperature for early-clustering illustration only, not as a quantitative water model.

## Web frontend

- Pages: course home `/`, lesson lab `/lesson/<id>`, results playback `/results/<run_id>`, branded error page.
- Visuals: DuIvy ivy-green/ivory/ink palette, persistent light/dark theme toggle, responsive layout, soft cards, micro-interactions.
- **Unified-width lab with a page-level right sidebar**: every lesson block (hero, narrative, questions, workspace, result panel, footer) shares the site `--content-max: 1320px` alignment axis. There is no top transport bar; the lab itself is 3D viewer (white Mol* stage; on narrow columns the native tools panel overlays the canvas while keeping the viewport toolbar clickable) + compact white-box stage trace on the left and compact stacked real-time charts on the right (equal-height column, internal scrolling). The **模拟控制** control center is a page-level right sidebar rendered after `<main>` inside `.app-shell` (`--control-w: 288px`, sticky full viewport height, self-scrolling, left border + gradient), mirroring the left course navigation — it is not a column inside the lab grid. It contains `帧 x / N` + status pill only (no progress bar/percent); just three equal-height 38px controls — **one stateful primary button** (ready=开始, running=暂停, paused=继续, paused+dirty=重新开始, finished=再次运行, terminal=重新开始 with state-driven icon/label), **单步**, **重置**; compact numeric FPS input only (no slider); then parameters/run settings/log (run settings expose steps/seed/dt plus the adjustable output interval in steps/frame with presets, reset-to-default, live preview and inline validation). At ≥1500px the sidebar can collapse/expand like the left nav (circular right-edge handle `#configHandle` mirroring the left one, sidebar close chevron, workspace-head 模拟控制 toggle; persisted `die-config-collapsed`). While expanded it participates in layout as a page column: on 1920-wide screens the content still gets the full 1320px, so 3D/chart widths do not change with sidebar open/closed; on narrower 1500–1919px desktops expanding narrows content as a whole like the left nav does; collapsing gives 3D/charts the full width. Below 1500px it becomes a right slide-over drawer (closed by default; opened by the workspace-head toggle or right-edge handle; backdrop/Escape/close/focus managed); ≤999px stacks 3D above charts; ≤760px hides the right-edge handle and the workspace 模拟控制 button opens the drawer.
- Collapsible sidebar: on desktop a small circular handle on the sidebar's right boundary collapses the course navigation leftward; the main content expands to full width and the handle docks at the left edge (right chevron) to expand again. The preference persists in `localStorage` across reloads/pages; the collapsed sidebar is `inert`/`aria-hidden`; mobile keeps the existing drawer menu.
- 3D: single Mol* viewer loading PDB frames, showing atoms/bonds and the periodic unit-cell box when present, preserving camera across frames, reset-view button, friendly fallback/retry when WebGL is unavailable. **Native controls are restored** (DII-like): `Viewer.create` uses `layoutShowControls: false` (closed initially), `layoutShowLeftPanel/Sequence: true`, `collapseLeftPanel: true`, `collapseRightPanel: false`; initially only the 3D canvas and viewport button column (controls/settings/reset/screenshot/expand/fullscreen) are shown, and clicking the native **Toggle Controls Panel** button expands the right Controls/Structure Tools panel, left strip, and top Sequence; the native Settings/Controls Info overlay is available at any time; native animation/trajectory toggles are disabled because frames stream as single-frame PDB updates. The Mol* stage uses a white background (`#ffffff`) in both themes. The Mol* model label uses the actual timeline frame index `frame-k`.
- Lesson UI and timeline: quick config shows output interval / frame interval (ps) / total frames / demo FPS (replacing separate sample and trajectory-frame intervals); the main progress shows frame `x/N` plus engine step `s/S · N steps/frame`; chart subtitles indicate synchronized-frame updates with one point per frame and frame index `x/N` (results show N frames total); `step` advances one frame and stays paused. Lesson boot initializes Mol* before charts; the results page awaits native viewer initialization before creating charts. Results `n_frames` matches the observable length, with aligned frame slider/label.
- Charts: custom Canvas2D multi-series charts grouped by `group+unit`, clickable legends, hover tooltip, live appends, results playback cursor.
- Controls: auto-generated parameter sliders/number inputs; run settings include steps/seed/dt, adjustable output interval (steps/frame, default from `scenario.run.frame_stride`, quick presets and reset-to-default, live frame-interval/frame-count/duration/demo-time preview, inline error + disabled Start/Step/Reset when frames exceed 10000), and demo FPS (1–30 fps, default from `scenario.demo_fps`, live changes do not dirty parameters); start/pause/resume/step (one frame, stays paused)/reset/stop; safe reset while running; changing parameters/run settings while paused disables resume and prompts a rebuild; completed runs link to the results page and downloadable archive.
- Load existing results: the path input has a folder button on its right that opens an in-modal **server directory browser** (DII-style server browse): Up, editable path + Go, subdirectory list with `含 run.json` badges, current-directory status, and a "选择此目录" button enabled only when the current directory contains `run.json` (it fills the path without auto-submitting). **Both local loopback and `--host 0.0.0.0` use this same server browser** (no native OS file dialog); long path inputs default to showing the tail of the path (the selected run folder name); HTML/static responses send `Cache-Control: no-cache`, `/api/` sends `no-store`, and static URLs carry `?v=6` to avoid stale JS caching. Browsing respects `--root` (only loopback can browse freely when root is empty), skips hidden dirs/symlinks, and is served by `GET /api/runs/browse?path=` returning `path/parent/root/restricted/has_run/dirs/truncated`.
- Security/robustness: Origin/Sec-Fetch-Site + JSON Content-Type CSRF guards; token/Host/`--root` confinement; external `run.json` colors/labels validated and rendered with DOM `textContent`; malformed archives never cause 500; sessions are released on close/navigation, with max-session limits and TTL cleanup.

## Tests

```bash
cd duivyengine
pytest -q
```

The suite contains 189 tests (engine 98 + content 24 + web_cli 67) covering finite-difference forces, virial, dihedral gradients, degenerate-geometry and parameter validation, NVE/NVT/NPT dynamics, instantaneous NPT force/energy consistency, neighbor displacement safety, box floor, adaptive/finite checks, full runs and numerical claims for all ten lessons, unified frame/sample timeline, adjustable output interval (engine/API/CLI/archive and non-divisible final frame), and `demo_fps` pacing, plus directory browsing/root confinement and CLI/API security/session-lifecycle/archive-robustness tests.

## Layout

```text
duivyengine/
├── duivyengine/engine/       # core, geometry, potentials, ensembles, observables, pipeline, scenario, registry
├── duivyengine/web/backend/  # FastAPI app, sessions/worker, content loader, security/limits
├── duivyengine/web/frontend/ # templates/ + static/ (ES modules, custom charts, vendored Mol*)
├── duivyengine/content/      # lessons/<id>/{scenario.json, lesson.json}
├── duivyengine/schema/       # scenario.schema.json, lesson.schema.json
├── tests/
└── docs/ docs_zh/ docs_en/
```
