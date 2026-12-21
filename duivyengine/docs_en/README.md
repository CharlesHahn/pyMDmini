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
- **Safety rails**: NPT barostat clamps box shrinkage at a minimum safe box length derived from `rlist` (e.g. 2.245 nm for lesson 08); neighbor lists rebuild on a fixed stride plus displacement > skin/2 and box changes; forces/energy/virial are recomputed immediately after barostat scaling.
- **Pedagogical trade-offs**: LJ/Coulomb keep the legacy unshifted/unswitched cutoff to preserve energy bookkeeping consistent with the earlier courseware; cutoff discontinuity and its drift impact are documented explicitly. The vacuum-water lesson uses softened force constants and low temperature for early-clustering illustration only, not as a quantitative water model.

## Web frontend

- Pages: course home `/`, lesson lab `/lesson/<id>`, results playback `/results/<run_id>`, branded error page.
- Visuals: DuIvy ivy-green/ivory/ink palette, persistent light/dark theme toggle, responsive layout, soft cards, micro-interactions.
- 3D: single Mol* viewer loading PDB frames, showing atoms/bonds and the periodic unit-cell box when present, preserving camera across frames, reset-view button, friendly fallback/retry when WebGL is unavailable.
- Charts: custom Canvas2D multi-series charts grouped by `group+unit`, clickable legends, hover tooltip, live appends, results playback cursor.
- Controls: auto-generated parameter sliders/number inputs; start/pause/resume/step/reset/stop; safe reset while running; changing parameters while paused disables resume and prompts a rebuild; completed runs link to the results page and downloadable archive.
- Security/robustness: Origin/Sec-Fetch-Site + JSON Content-Type CSRF guards; token/Host/`--root` confinement; external `run.json` colors/labels validated and rendered with DOM `textContent`; malformed archives never cause 500; sessions are released on close/navigation, with max-session limits and TTL cleanup.

## Tests

```bash
cd duivyengine
pytest -q
```

The suite covers finite-difference forces, virial, dihedral gradients, degenerate-geometry and parameter validation, NVE/NVT/NPT dynamics, instantaneous NPT force/energy consistency, neighbor displacement safety, box floor, adaptive/finite checks, full runs and numerical claims for all ten lessons, plus CLI/API security/session-lifecycle/archive-robustness tests.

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
