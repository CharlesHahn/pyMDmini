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

- `die run` writes a reproducible archive: `run.json`, `trajectory.pdb`, `observables.json`, `run.log`.
- Safety limits: `steps <= 100000`, `dt <= 1.0 ps`; non-finite results fail cleanly without leaving an empty output directory or invalid JSON.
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
- **Unified demo timeline**: built-in content sets `run.frame_stride == run.sample_stride` (sample-stride values unchanged, so scientific numbers and checks stay the same). Each frame equals `frame_stride` engine steps and simultaneously appends one observable sample and one PDB frame, so frame count = sample count (built-ins: 01→21, 02→101, 03→201, 04→151, 05a→161, 05b→201, 06/07/08→101, 09→41). Progress, viewer badge, chart subtitle, and Mol* model label all show the same 1-based frame index `k/N`; `step` advances exactly one frame (`frame_stride` steps or remaining) and stays paused. The web backend forces `sample_stride = frame_stride` via the `ScenarioRunner`/`Simulation` `sample_stride` override; `ScenarioRunner` exposes `sample_stride`, `frame_stride`, and `total_frames = 1 + ceil(steps/frame_stride)` (1 when steps = 0).
- **Demo FPS and pacing**: `run.demo_fps` is an optional integer 1–60 (built-ins: 01=3, 02=12, 03=20, 04=15, 05a=16, 05b=20, 06/07/08=10, 09=4; default demo ~7–11 s). The lesson run settings include a demo-FPS slider + number input (UI 1–30 fps, default from `scenario.demo_fps`); live FPS changes do not dirty parameters. The worker paces one display frame per `1/demo_fps` seconds via Condition waits (`0` = unthrottled fast path for tests/advanced; default from scenario, fallback 8 fps); `resume` emits the next frame immediately and then resumes pacing. `POST /api/sessions` accepts optional `demo_fps` (0–60) and returns `total_frames`, `frame_stride`, `demo_fps`; `state` exposes the same fields; `control` supports `{"action":"set_fps","fps": number}`; persisted observables, trajectory, and `run.json` counts all equal `total_frames`.
- **Safety rails**: NPT barostat clamps box shrinkage at a minimum safe box length derived from `rlist` (e.g. 2.245 nm for lesson 08); neighbor lists rebuild on a fixed stride plus displacement > skin/2 and box changes; forces/energy/virial are recomputed immediately after barostat scaling.
- **Pedagogical trade-offs**: LJ/Coulomb keep the legacy unshifted/unswitched cutoff to preserve energy bookkeeping consistent with the earlier courseware; cutoff discontinuity and its drift impact are documented explicitly. The vacuum-water lesson uses softened force constants and low temperature for early-clustering illustration only, not as a quantitative water model.

## Web frontend

- Pages: course home `/`, lesson lab `/lesson/<id>`, results playback `/results/<run_id>`, branded error page.
- Visuals: DuIvy ivy-green/ivory/ink palette, persistent light/dark theme toggle, responsive layout, soft cards, micro-interactions.
- **Unified-width lab with a page-level right sidebar**: every lesson block (hero, narrative, questions, workspace, result panel, footer) shares the site `--content-max: 1320px` alignment axis. There is no top transport bar; the lab itself is 3D viewer (white Mol* stage; on narrow columns the native tools panel overlays the canvas while keeping the viewport toolbar clickable) + compact white-box stage trace on the left and compact stacked real-time charts on the right (equal-height column, internal scrolling). The **模拟控制** control center is a page-level right sidebar rendered after `<main>` inside `.app-shell` (`--control-w: 288px`, sticky full viewport height, self-scrolling, left border + gradient), mirroring the left course navigation — it is not a column inside the lab grid. It contains `帧 x / N` + status pill only (no progress bar/percent); just three equal-height 38px controls — **one stateful primary button** (ready=开始, running=暂停, paused=继续, paused+dirty=重新开始, finished=再次运行, terminal=重新开始 with state-driven icon/label), **单步**, **重置**; compact numeric FPS input only (no slider); then parameters/run settings/log. At ≥1500px the sidebar can collapse/expand like the left nav (circular right-edge handle `#configHandle` mirroring the left one, sidebar close chevron, workspace-head 模拟控制 toggle; persisted `die-config-collapsed`). While expanded it participates in layout as a page column: on 1920-wide screens the content still gets the full 1320px, so 3D/chart widths do not change with sidebar open/closed; on narrower 1500–1919px desktops expanding narrows content as a whole like the left nav does; collapsing gives 3D/charts the full width. Below 1500px it becomes a right slide-over drawer (closed by default; opened by the workspace-head toggle or right-edge handle; backdrop/Escape/close/focus managed); ≤999px stacks 3D above charts; ≤760px hides the right-edge handle and the workspace 模拟控制 button opens the drawer.
- Collapsible sidebar: on desktop a small circular handle on the sidebar's right boundary collapses the course navigation leftward; the main content expands to full width and the handle docks at the left edge (right chevron) to expand again. The preference persists in `localStorage` across reloads/pages; the collapsed sidebar is `inert`/`aria-hidden`; mobile keeps the existing drawer menu.
- 3D: single Mol* viewer loading PDB frames, showing atoms/bonds and the periodic unit-cell box when present, preserving camera across frames, reset-view button, friendly fallback/retry when WebGL is unavailable. **Native controls are restored** (DII-like): `Viewer.create` uses `layoutShowControls: false` (closed initially), `layoutShowLeftPanel/Sequence: true`, `collapseLeftPanel: true`, `collapseRightPanel: false`; initially only the 3D canvas and viewport button column (controls/settings/reset/screenshot/expand/fullscreen) are shown, and clicking the native **Toggle Controls Panel** button expands the right Controls/Structure Tools panel, left strip, and top Sequence; the native Settings/Controls Info overlay is available at any time; native animation/trajectory toggles are disabled because frames stream as single-frame PDB updates. The Mol* stage uses a white background (`#ffffff`) in both themes. The Mol* model label uses the actual timeline frame index `frame-k`.
- Lesson UI and timeline: quick config shows per-frame steps / total frames / demo FPS (replacing separate sample and trajectory-frame intervals); the main progress shows frame `x/N` plus engine step `s/S · N steps/frame`; chart subtitles indicate synchronized-frame updates with one point per frame and frame index `x/N` (results show N frames total); `step` advances one frame and stays paused. Lesson boot initializes Mol* before charts; the results page awaits native viewer initialization before creating charts. Results `n_frames` matches the observable length, with aligned frame slider/label.
- Charts: custom Canvas2D multi-series charts grouped by `group+unit`, clickable legends, hover tooltip, live appends, results playback cursor.
- Controls: auto-generated parameter sliders/number inputs; run settings include steps/seed/dt and demo FPS (1–30 fps, default from `scenario.demo_fps`, live changes do not dirty parameters); start/pause/resume/step (one frame, stays paused)/reset/stop; safe reset while running; changing parameters while paused disables resume and prompts a rebuild; completed runs link to the results page and downloadable archive.
- Load existing results: the path input has a folder button on its right that opens an in-modal **server directory browser** (DII-style server browse): Up, editable path + Go, subdirectory list with `含 run.json` badges, current-directory status, and a "选择此目录" button enabled only when the current directory contains `run.json` (it fills the path without auto-submitting). **Both local loopback and `--host 0.0.0.0` use this same server browser** (no native OS file dialog); long path inputs default to showing the tail of the path (the selected run folder name); HTML/static responses send `Cache-Control: no-cache`, `/api/` sends `no-store`, and static URLs carry `?v=5` to avoid stale JS caching. Browsing respects `--root` (only loopback can browse freely when root is empty), skips hidden dirs/symlinks, and is served by `GET /api/runs/browse?path=` returning `path/parent/root/restricted/has_run/dirs/truncated`.
- Security/robustness: Origin/Sec-Fetch-Site + JSON Content-Type CSRF guards; token/Host/`--root` confinement; external `run.json` colors/labels validated and rendered with DOM `textContent`; malformed archives never cause 500; sessions are released on close/navigation, with max-session limits and TTL cleanup.

## Tests

```bash
cd duivyengine
pytest -q
```

The suite contains 186 tests (engine 97 + content 24 + web_cli 65) covering finite-difference forces, virial, dihedral gradients, degenerate-geometry and parameter validation, NVE/NVT/NPT dynamics, instantaneous NPT force/energy consistency, neighbor displacement safety, box floor, adaptive/finite checks, full runs and numerical claims for all ten lessons, unified frame/sample timeline and `demo_fps` pacing, plus directory browsing/root confinement and CLI/API security/session-lifecycle/archive-robustness tests.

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
