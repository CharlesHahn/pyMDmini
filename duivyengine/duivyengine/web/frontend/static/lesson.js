/* DuIvyEngine — lesson page: session control, live polling, charts, Mol* frames, stage trace. */

import {
  apiFetchJson,
  apiFetchText,
  apiPostJson,
  clamp,
  createSvgIcon,
  formatNumber,
  sanitizeText,
  toFiniteNumber,
  showToast,
} from "./app.js?v=6";
import { createChartBoard } from "./charts.js?v=6";
import { StructureViewer, countPdbAtoms } from "./viewer.js?v=6";

const POLL_PAUSED_MS = 120;
const POLL_ERROR_MS = 900;
const POLL_HIDDEN_MS = 550;
const MIN_DEMO_FPS = 1;
const MAX_DEMO_FPS = 30;
const FPS_SYNC_DEBOUNCE_MS = 180;
const MAX_STEPS = 100000;
const MAX_SEED = 4294967295;
const MAX_DT = 1.0;
const MAX_FRAMES = 10000;

const STATUS_LABELS = Object.assign(Object.create(null), {
  ready: "就绪",
  running: "运行中",
  paused: "已暂停",
  finished: "已完成",
  error: "出错",
  cancelled: "已停止",
});

const ACTION_LABELS = Object.assign(Object.create(null), {
  start: "开始",
  pause: "暂停",
  resume: "继续",
  step: "单步",
  reset: "重置",
  stop: "停止",
});

const TERM_SHORT = Object.assign(Object.create(null), {
  lj: "LJ",
  coulomb: "静电",
  bond: "键",
  angle: "键角",
  dihedral: "二面角",
  improper: "非平面",
});

const STAGE_LABELS = Object.assign(Object.create(null), {
  neighbor_list: "邻居列表",
  neighbor_check: "邻居检查",
  force_eval: "势能 / 力",
  half_kick_1: "半步加速",
  drift: "位置漂移",
  wrap: "周期性折回",
  half_kick_2: "半步校正",
  thermostat: "恒温缩放",
  barostat: "恒压缩放",
});

const SUMMARY_FIELDS = [
  ["energy_initial", "初始总能量", "kJ/mol", 2],
  ["energy_final", "末态总能量", "kJ/mol", 2],
  ["energy_drift_percent", "能量漂移", "%", 3],
  ["temperature_mean", "平均温度", "K", 2],
  ["temperature_final", "末态温度", "K", 2],
  ["box_initial", "初始盒长", "nm", 4],
  ["box_final", "末态盒长", "nm", 4],
];

function ensembleName() {
  const runCfg = state.runCfg && typeof state.runCfg === "object" ? state.runCfg : {};
  return String(runCfg.ensemble || "").trim().toUpperCase();
}

function isOpenEnsemble() {
  const ens = ensembleName();
  return !!ens && !ens.startsWith("NVE");
}

function driftMetricLabel() {
  return isOpenEnsemble() ? "能量变化（开放系综）" : "能量漂移";
}

const state = {
  scenarioId: "",
  observables: [],
  runCfg: {},
  paramControls: new Map(),
  paramDefaults: new Map(),
  runDefaults: { steps: 1000, seed: 42, dt: 0.001, demoFps: 10, frameStride: 1 },
  frameStride: 1,
  totalFrames: 0,
  demoFps: 10,
  fpsTouched: false,
  fpsLastAccepted: 10,
  fpsSynced: 10,
  fpsTimer: 0,
  fpsSyncing: false,
  fpsNeedsSync: false,
  baseline: null,
  dirty: false,
  sessionId: null,
  status: "",
  step: 0,
  totalSteps: 0,
  samplesCount: 0,
  logsCount: 0,
  logs: [],
  stageTrace: [],
  stageTraceKey: "",
  frameIndex: -1,
  frameCount: 0,
  frameKey: "",
  frameReqSeq: 0,
  summary: null,
  runId: null,
  error: null,
  lastSample: null,
  polling: false,
  pollTimer: 0,
  pollAgain: false,
  busy: false,
  creating: false,
  terminalHandled: "",
  viewerError: "",
  pollErrorShown: false,
  createFailed: false,
  serverEpoch: null,
  recovering: false,
  recoveryPromise: null,
  epoch: 0,
  destroyed: false,
};

let chartBoard = null;
let viewer = null;
let els = {};
let defaultSubs = new Map();

function byId(id) {
  return document.getElementById(id);
}

function collectEls() {
  els = {
    workspace: byId("workspace"),
    viewerCard: byId("viewerCard"),
    configPanel: byId("configPanel"),
    configToggle: byId("configToggle"),
    configHandle: byId("configHandle"),
    configClose: byId("configClose"),
    configBackdrop: byId("configBackdrop"),
    statusPill: byId("statusPill"),
    statusText: byId("statusText"),
    sessionNote: byId("sessionNote"),
    controlTip: byId("controlTip"),
    frameProgressLabel: byId("frameProgressLabel"),
    stepLabel: byId("stepLabel"),
    errorBanner: byId("errorBanner"),
    errorBannerText: byId("errorBannerText"),
    errorBannerClose: byId("errorBannerClose"),
    statTiles: byId("statTiles"),
    btnPrimary: byId("btnPrimary"),
    btnStep: byId("btnStep"),
    btnReset: byId("btnReset"),
    btnParamReset: byId("btnParamReset"),
    paramForm: byId("paramForm"),
    optSteps: byId("optSteps"),
    optSeed: byId("optSeed"),
    optDt: byId("optDt"),
    optFrameStride: byId("optFrameStride"),
    btnFrameStrideReset: byId("btnFrameStrideReset"),
    optDemoFpsNum: byId("optDemoFpsNum"),
    fpsHint: byId("fpsHint"),
    stepsFrameHint: byId("stepsFrameHint"),
    frameStrideHint: byId("frameStrideHint"),
    runSettingsError: byId("runSettingsError"),
    runSettingsSummary: byId("runSettingsSummary"),
    quickFrameStride: byId("quickFrameStride"),
    quickFrameInterval: byId("quickFrameInterval"),
    quickTotalFrames: byId("quickTotalFrames"),
    quickDemoFps: byId("quickDemoFps"),
    logDetails: byId("logDetails"),
    logCount: byId("logCount"),
    logList: byId("logList"),
    viewerBadge: byId("viewerBadge"),
    viewerEmpty: byId("viewerEmpty"),
    viewerEmptyText: byId("viewerEmptyText"),
    viewerRetry: byId("viewerRetry"),
    viewerLoading: byId("viewerLoading"),
    frameInfo: byId("frameInfo"),
    btnResetView: byId("btnResetView"),
    stageStep: byId("stageStep"),
    stageTrace: byId("stageTrace"),
    stageNote: byId("stageNote"),
    chartsArea: byId("chartsArea"),
    resultPanel: byId("resultPanel"),
    resultSub: byId("resultSub"),
    summaryMetrics: byId("summaryMetrics"),
    checksList: byId("checksList"),
    resultLink: byId("resultLink"),
    downloadLinks: byId("downloadLinks"),
    resultNote: byId("resultNote"),
  };
}

/* ---------------- Formatting helpers ---------------- */

function formatDefaultValue(value) {
  const num = toFiniteNumber(value);
  if (num === null) return "";
  return String(num);
}

function computeSliderStep(min, max, step) {
  const num = toFiniteNumber(step);
  if (num !== null && num > 0) return num;
  const span = max - min;
  if (!(span > 0)) return 0.01;
  return Math.pow(10, Math.floor(Math.log10(span / 200)));
}

function paramValueForInput(num) {
  if (Number.isInteger(num)) return String(num);
  return String(Number(num.toPrecision(10)));
}

/* ---------------- Unified timeline / demo fps helpers ---------------- */

function normalizeDemoFps(value, fallback = 10) {
  const num = toFiniteNumber(value);
  if (num === null) return fallback;
  return clamp(Math.round(num), MIN_DEMO_FPS, MAX_DEMO_FPS);
}

function computeTotalFrames(steps, stride) {
  const stepCount = Math.max(0, Math.round(toFiniteNumber(steps) || 0));
  const frameStride = Math.max(1, Math.round(toFiniteNumber(stride) || 1));
  if (!(stepCount > 0)) return 1;
  return 1 + Math.ceil(stepCount / frameStride);
}

function formatCompactNumber(value, digits = 6) {
  const num = toFiniteNumber(value);
  if (num === null) return "—";
  if (num === 0) return "0";
  return String(Number(num.toPrecision(digits)));
}

function formatDemoSeconds(value) {
  const num = toFiniteNumber(value);
  if (num === null || !(num > 0)) return "—";
  return String(Math.round(num * 10) / 10);
}

function parseRunSettingInputs() {
  const rawSteps = els.optSteps ? els.optSteps.value.trim() : "";
  const rawSeed = els.optSeed ? els.optSeed.value.trim() : "";
  const rawDt = els.optDt ? els.optDt.value.trim() : "";
  const rawStride = els.optFrameStride ? els.optFrameStride.value.trim() : "";
  return {
    rawSteps,
    rawSeed,
    rawDt,
    rawStride,
    steps: Number(rawSteps),
    seed: Number(rawSeed),
    dt: Number(rawDt),
    frameStride: Number(rawStride),
  };
}

function runSettingsIssue(parsed) {
  if (
    !parsed.rawSteps ||
    !Number.isFinite(parsed.steps) ||
    !Number.isInteger(parsed.steps) ||
    parsed.steps < 1 ||
    parsed.steps > MAX_STEPS
  ) {
    return { field: "steps", message: `总步数需为 1–${MAX_STEPS} 的整数。` };
  }
  if (
    !parsed.rawSeed ||
    !Number.isFinite(parsed.seed) ||
    !Number.isInteger(parsed.seed) ||
    parsed.seed < 0 ||
    parsed.seed > MAX_SEED
  ) {
    return { field: "seed", message: `随机种子需为 0–${MAX_SEED} 的整数。` };
  }
  if (!parsed.rawDt || !Number.isFinite(parsed.dt) || parsed.dt <= 0 || parsed.dt > MAX_DT) {
    return { field: "dt", message: "时间步长 dt 需满足 0 < dt ≤ 1 ps。" };
  }
  if (
    !parsed.rawStride ||
    !Number.isFinite(parsed.frameStride) ||
    !Number.isInteger(parsed.frameStride) ||
    parsed.frameStride < 1 ||
    parsed.frameStride > MAX_STEPS
  ) {
    return {
      field: "frameStride",
      message: `输出间隔需为 1–${MAX_STEPS} 的整数（步/帧）。`,
    };
  }
  const totalFrames = computeTotalFrames(parsed.steps, parsed.frameStride);
  if (totalFrames > MAX_FRAMES) {
    return {
      field: "frameStride",
      message: `总帧数 ${totalFrames} 超过上限 ${MAX_FRAMES}，请增大输出间隔或减少总步数。`,
    };
  }
  return null;
}

function updateStrideChipState(stride) {
  for (const chip of document.querySelectorAll(".stride-chip")) {
    const active = Number(chip.dataset.stride) === stride;
    chip.classList.toggle("is-active", active);
    chip.setAttribute("aria-pressed", String(active));
  }
}

function setFrameStrideValue(value) {
  if (!els.optFrameStride) return;
  els.optFrameStride.value = String(value);
  updateDirtyState();
}

function currentTotalFrames() {
  if (state.totalFrames > 0) return state.totalFrames;
  const total = state.totalSteps > 0 ? state.totalSteps : state.runDefaults.steps;
  return computeTotalFrames(total, state.frameStride);
}

function displayFrameShown(index) {
  const total = currentTotalFrames();
  if (!(total > 0)) return 0;
  let idx = toFiniteNumber(index);
  if (idx === null || idx < 0) idx = 0;
  let shown = clamp(Math.round(idx) + 1, 1, total);
  if (state.status === "finished") shown = total;
  return shown;
}

function refreshQuickFrameInfo() {
  const parsed = parseRunSettingInputs();
  const issue = runSettingsIssue(parsed);
  const activeClean = !!(state.sessionId && !state.dirty && state.totalFrames > 0);
  const previewSteps =
    Number.isFinite(parsed.steps) && Number.isInteger(parsed.steps) && parsed.steps >= 1
      ? parsed.steps
      : state.runDefaults.steps;
  const previewStride =
    Number.isFinite(parsed.frameStride) &&
    Number.isInteger(parsed.frameStride) &&
    parsed.frameStride >= 1
      ? parsed.frameStride
      : state.runDefaults.frameStride || 1;
  const previewDt =
    Number.isFinite(parsed.dt) && parsed.dt > 0 ? parsed.dt : state.runDefaults.dt;
  const total = activeClean ? state.totalFrames : computeTotalFrames(previewSteps, previewStride);
  const shownStride = activeClean ? state.frameStride : previewStride;
  const shownInterval = shownStride * previewDt;
  const shownTime = activeClean
    ? (state.totalSteps || previewSteps) * previewDt
    : previewSteps * previewDt;
  const demoSeconds = total / Math.max(1, state.demoFps);
  if (els.quickFrameStride) els.quickFrameStride.textContent = String(shownStride);
  if (els.quickFrameInterval) {
    els.quickFrameInterval.textContent = formatCompactNumber(shownInterval);
  }
  if (els.quickTotalFrames) els.quickTotalFrames.textContent = String(total);
  if (els.quickDemoFps) els.quickDemoFps.textContent = String(state.demoFps);
  if (els.stepsFrameHint) {
    els.stepsFrameHint.textContent = `每 ${shownStride} 步一帧 · 共 ${total} 帧`;
  }
  if (els.frameStrideHint) {
    els.frameStrideHint.textContent = `每 ${shownStride} 步输出 1 帧（≈ ${formatCompactNumber(shownInterval)} ps · 类似 GROMACS nstxout）`;
  }
  if (els.runSettingsSummary) {
    els.runSettingsSummary.textContent = `共 ${total} 帧（含初始帧）· 总时长 ${formatCompactNumber(shownTime)} ps · 演示约 ${formatDemoSeconds(demoSeconds)} s（${state.demoFps} fps）`;
  }
  if (els.runSettingsError) {
    if (issue) {
      els.runSettingsError.textContent = issue.message;
      els.runSettingsError.hidden = false;
    } else {
      els.runSettingsError.textContent = "";
      els.runSettingsError.hidden = true;
    }
  }
  if (els.fpsHint) {
    els.fpsHint.textContent = `每秒播放/推进的帧数；每帧 = ${shownStride} 步（3D 与曲线同步更新）。`;
  }
  updateStrideChipState(shownStride);
}

function chartsFrameSummary() {
  const total = currentTotalFrames();
  const shown = displayFrameShown(state.frameIndex);
  return total > 0 ? `随演示帧更新 · 每帧 1 点 · 帧 ${shown} / ${total}` : "随演示帧更新 · 每帧 1 点";
}

function updateChartsFrameSummary() {
  if (!chartBoard || typeof chartBoard.setFrameSummary !== "function") return;
  chartBoard.setFrameSummary(chartsFrameSummary());
}

function applyDemoFpsUi(value, options = {}) {
  const fps = normalizeDemoFps(value, state.demoFps);
  const prev = state.demoFps;
  state.demoFps = fps;
  if (els.optDemoFpsNum) els.optDemoFpsNum.value = String(fps);
  if (els.quickDemoFps) els.quickDemoFps.textContent = String(fps);
  if (els.fpsHint) {
    els.fpsHint.textContent = `每秒播放/推进的帧数；每帧 = ${state.frameStride} 步（3D 与曲线同步更新）。`;
  }
  refreshQuickFrameInfo();
  if (options.userInitiated && fps !== prev) {
    state.fpsTouched = true;
    if (state.sessionId && ["ready", "running", "paused"].includes(state.status)) {
      state.fpsNeedsSync = true;
      scheduleFpsSync();
      if (["running", "paused"].includes(state.status)) requestPoll(0);
    } else {
      // No active session (or terminal): remember for next Start / recreate.
      state.fpsNeedsSync = false;
    }
  }
  updateSessionNote();
  refreshControls();
}

function scheduleFpsSync() {
  if (state.fpsTimer) {
    clearTimeout(state.fpsTimer);
    state.fpsTimer = 0;
  }
  if (!state.sessionId || !["ready", "running", "paused"].includes(state.status)) return;
  state.fpsTimer = setTimeout(() => {
    state.fpsTimer = 0;
    syncFpsToServer();
  }, FPS_SYNC_DEBOUNCE_MS);
}

async function syncFpsToServer() {
  if (state.fpsSyncing) {
    state.fpsNeedsSync = true;
    return;
  }
  if (!state.sessionId || !["ready", "running", "paused"].includes(state.status)) return;
  const sid = state.sessionId;
  const fps = state.demoFps;
  state.fpsSyncing = true;
  state.fpsNeedsSync = false;
  try {
    await apiPostJson(`/api/sessions/${encodeURIComponent(sid)}/control`, { action: "set_fps", fps });
    if (sid === state.sessionId && state.demoFps === fps) {
      state.fpsLastAccepted = fps;
      state.fpsSynced = fps;
    }
  } catch (err) {
    if (!isSessionNotFound(err) && sid === state.sessionId && state.demoFps === fps) {
      const fallback = normalizeDemoFps(state.fpsLastAccepted, state.runDefaults.demoFps);
      if (fallback !== state.demoFps) {
        state.demoFps = fallback;
        applyDemoFpsUi(fallback, { userInitiated: false });
        if (["running", "paused"].includes(state.status)) requestPoll(0);
      }
      const message = err && err.message ? err.message : String(err);
      showToast(`设置演示帧率失败：${message}`, { type: "warning", duration: 4200 });
    }
  } finally {
    state.fpsSyncing = false;
    if (state.fpsNeedsSync && state.sessionId && ["ready", "running", "paused"].includes(state.status)) {
      scheduleFpsSync();
    }
  }
}

function maybeReassertFpsAfterReset() {
  if (!state.sessionId) return;
  if (!["ready", "running", "paused"].includes(state.status)) return;
  if (!state.fpsTouched && state.demoFps === state.runDefaults.demoFps) return;
  state.fpsNeedsSync = true;
  scheduleFpsSync();
}

function handleFpsNumberInput() {
  if (!els.optDemoFpsNum) return;
  const raw = els.optDemoFpsNum.value.trim();
  const num = Number(raw);
  if (!raw || !Number.isFinite(num) || !Number.isInteger(num) || num < MIN_DEMO_FPS || num > MAX_DEMO_FPS) return;
  if (num !== state.demoFps) applyDemoFpsUi(num, { userInitiated: true });
}

function finalizeFpsNumber() {
  if (!els.optDemoFpsNum) return;
  const parsed = toFiniteNumber(els.optDemoFpsNum.value);
  const next = normalizeDemoFps(parsed === null ? state.demoFps : parsed, state.demoFps);
  if (els.optDemoFpsNum.value !== String(next)) els.optDemoFpsNum.value = String(next);
  if (next !== state.demoFps) applyDemoFpsUi(next, { userInitiated: true });
}

/* ---------------- Parameter form ---------------- */

function initParamForm() {
  const form = els.paramForm;
  if (!form) return;
  const parameters = Array.isArray(scenario.parameters) ? scenario.parameters : [];
  if (!parameters.length) {
    form.innerHTML = '<p class="param-empty">此场景没有可调参数，可直接运行观察默认行为。</p>';
    return;
  }
  form.innerHTML = "";
  parameters.forEach((param, index) => {
    if (!param || typeof param !== "object" || param.key === undefined || param.key === null) return;
    const key = sanitizeText(param.key, 80);
    if (!key) return;
    const label = sanitizeText(param.label || key, 80);
    const unit = param.unit ? sanitizeText(param.unit, 24) : "";
    const desc = param.description ? sanitizeText(param.description, 500) : "";
    const rawValue = toFiniteNumber(param.value);
    const defaultValue = rawValue !== null ? rawValue : 0;
    const min = toFiniteNumber(param.min);
    const max = toFiniteNumber(param.max);
    const hasRange = min !== null && max !== null && max > min;
    const step = hasRange ? computeSliderStep(min, max, param.step) : 0.01;

    state.paramDefaults.set(key, defaultValue);

    const field = document.createElement("div");
    field.className = "param-field";
    field.dataset.paramKey = key;

    const head = document.createElement("div");
    head.className = "param-head";
    const labelWrap = document.createElement("label");
    labelWrap.className = "param-label";
    const inputId = `param-num-${index}`;
    labelWrap.setAttribute("for", inputId);
    labelWrap.textContent = label;
    head.appendChild(labelWrap);
    if (unit) {
      const unitEl = document.createElement("span");
      unitEl.className = "param-unit";
      unitEl.textContent = unit;
      head.appendChild(unitEl);
    }
    field.appendChild(head);

    if (desc) {
      const descEl = document.createElement("p");
      descEl.className = "param-desc";
      descEl.textContent = desc;
      field.appendChild(descEl);
    }

    const controls = document.createElement("div");
    controls.className = "param-controls";
    let range = null;
    let number = null;

    if (hasRange) {
      range = document.createElement("input");
      range.type = "range";
      range.className = "param-slider";
      range.min = String(min);
      range.max = String(max);
      range.step = String(step);
      range.value = String(clamp(defaultValue, min, max));
      range.setAttribute("aria-label", `${label}${unit ? " (" + unit + ")" : ""}`);
      range.id = `param-range-${index}`;
    }

    number = document.createElement("input");
    number.type = "number";
    number.className = "param-number";
    number.id = inputId;
    number.step = hasRange ? String(step) : "any";
    number.value = paramValueForInput(defaultValue);
    number.setAttribute("inputmode", "decimal");
    if (hasRange) {
      number.min = String(min);
      number.max = String(max);
    }

    if (range) controls.appendChild(range);
    controls.appendChild(number);
    field.appendChild(controls);

    if (hasRange) {
      const hint = document.createElement("div");
      hint.className = "param-range-hint";
      const minEl = document.createElement("span");
      minEl.textContent = `最小 ${formatNumber(min)}`;
      const maxEl = document.createElement("span");
      maxEl.textContent = `最大 ${formatNumber(max)}`;
      hint.append(minEl, maxEl);
      field.appendChild(hint);
    }

    const updateFill = () => {
      if (!range) return;
      const value = toFiniteNumber(range.value);
      if (value === null) return;
      const pct = ((clamp(value, min, max) - min) / (max - min)) * 100;
      range.style.setProperty("--fill", `${pct.toFixed(2)}%`);
    };

    const syncFromRange = () => {
      if (!range) return;
      const value = toFiniteNumber(range.value);
      if (value === null) return;
      number.value = paramValueForInput(value);
      updateFill();
      handleParamEdited();
    };
    const syncFromNumber = () => {
      const value = toFiniteNumber(number.value);
      if (value === null) return;
      if (hasRange) {
        range.value = String(clamp(value, min, max));
        updateFill();
      }
      handleParamEdited();
    };
    const finalizeNumber = () => {
      let value = toFiniteNumber(number.value);
      if (value === null) value = defaultValue;
      if (hasRange) value = clamp(value, min, max);
      number.value = paramValueForInput(value);
      if (range) {
        range.value = String(clamp(value, min, max));
        updateFill();
      }
      handleParamEdited();
    };

    if (range) range.addEventListener("input", syncFromRange);
    number.addEventListener("input", syncFromNumber);
    number.addEventListener("change", finalizeNumber);
    number.addEventListener("blur", finalizeNumber);

    form.appendChild(field);
    state.paramControls.set(key, { range, number, min, max, step, defaultValue, updateFill });
    updateFill();
  });
}

function initRunSettings() {
  const run = scenario.run && typeof scenario.run === "object" ? scenario.run : {};
  const stepsVal = toFiniteNumber(run.steps);
  const seedVal = toFiniteNumber(run.seed);
  const dtVal = toFiniteNumber(run.dt);
  const strideRaw = run.frame_stride !== undefined && run.frame_stride !== null ? run.frame_stride : run.sample_stride;
  const strideVal = toFiniteNumber(strideRaw);
  const frameStride = strideVal !== null && strideVal >= 1 ? Math.round(strideVal) : 1;
  const demoFps = normalizeDemoFps(run.demo_fps, 10);
  state.frameStride = frameStride;
  state.demoFps = demoFps;
  state.fpsLastAccepted = demoFps;
  state.fpsSynced = demoFps;
  state.runDefaults = {
    steps: stepsVal !== null ? stepsVal : 1000,
    seed: seedVal !== null ? seedVal : 42,
    dt: dtVal !== null ? dtVal : 0.001,
    demoFps,
    frameStride,
  };
  state.totalFrames = computeTotalFrames(state.runDefaults.steps, frameStride);
  if (els.optSteps) els.optSteps.value = String(state.runDefaults.steps);
  if (els.optSeed) els.optSeed.value = String(state.runDefaults.seed);
  if (els.optDt) els.optDt.value = String(state.runDefaults.dt);
  if (els.optFrameStride) els.optFrameStride.value = String(state.runDefaults.frameStride);
  if (els.btnFrameStrideReset) {
    els.btnFrameStrideReset.textContent = `恢复默认（${state.runDefaults.frameStride}）`;
    els.btnFrameStrideReset.title = `恢复课程默认输出间隔（${state.runDefaults.frameStride} 步/帧）`;
  }
  if (els.optDemoFpsNum) els.optDemoFpsNum.value = String(demoFps);
  for (const input of [els.optSteps, els.optSeed, els.optDt, els.optFrameStride]) {
    if (!input) continue;
    input.addEventListener("input", handleRunSettingEdited);
    input.addEventListener("change", handleRunSettingEdited);
  }
  for (const chip of document.querySelectorAll(".stride-chip")) {
    chip.addEventListener("click", () => {
      const value = Number(chip.dataset.stride);
      if (Number.isInteger(value) && value >= 1) setFrameStrideValue(value);
    });
  }
  if (els.btnFrameStrideReset) {
    els.btnFrameStrideReset.addEventListener("click", () => {
      setFrameStrideValue(state.runDefaults.frameStride);
    });
  }
  if (els.optDemoFpsNum) {
    els.optDemoFpsNum.addEventListener("input", handleFpsNumberInput);
    els.optDemoFpsNum.addEventListener("change", finalizeFpsNumber);
    els.optDemoFpsNum.addEventListener("blur", finalizeFpsNumber);
  }
  refreshQuickFrameInfo();
}

function handleParamEdited() {
  updateDirtyState();
}

function handleRunSettingEdited() {
  updateDirtyState();
}

function resetParamsToDefaults() {
  for (const [key, item] of state.paramControls.entries()) {
    const value = state.paramDefaults.get(key) !== undefined ? state.paramDefaults.get(key) : item.defaultValue;
    item.number.value = paramValueForInput(value);
    if (item.range && item.min !== null && item.max !== null) {
      item.range.value = String(clamp(value, item.min, item.max));
    }
    if (item.updateFill) item.updateFill();
  }
  updateDirtyState();
  showToast("已恢复课程默认参数。", { type: "info", duration: 2600 });
}

function collectParameters() {
  const out = {};
  for (const [key, item] of state.paramControls.entries()) {
    let value = toFiniteNumber(item.number.value);
    if (value === null) value = item.defaultValue;
    if (item.min !== null && item.max !== null) value = clamp(value, item.min, item.max);
    out[key] = value;
  }
  return out;
}

function collectRunSettings(showErrors = false) {
  const parsed = parseRunSettingInputs();
  const issue = runSettingsIssue(parsed);
  if (issue) {
    if (showErrors) showToast(issue.message, { type: "error" });
    return null;
  }
  return { steps: parsed.steps, seed: parsed.seed, dt: parsed.dt, frameStride: parsed.frameStride };
}

function configSignature(config) {
  const params = Object.keys(config.parameters)
    .sort()
    .map((key) => [key, Number(config.parameters[key])]);
  return JSON.stringify({
    parameters: params,
    steps: config.steps,
    seed: config.seed,
    dt: Number(config.dt),
    frameStride: config.frameStride,
  });
}

function isDirty() {
  if (!state.baseline) return false;
  const settings = collectRunSettings(false);
  if (!settings) return true;
  const config = {
    parameters: collectParameters(),
    steps: settings.steps,
    seed: settings.seed,
    dt: settings.dt,
    frameStride: settings.frameStride,
  };
  return configSignature(config) !== configSignature(state.baseline);
}

function updateDirtyState() {
  state.dirty = isDirty();
  refreshQuickFrameInfo();
  updateSessionNote();
  refreshControls();
}

/* ---------------- Status / UI ---------------- */

function updateSessionNote() {
  if (els.sessionNote) {
    if (!state.sessionId) {
      els.sessionNote.textContent = state.creating
        ? "正在创建实验会话…"
        : state.createFailed
          ? "会话创建失败：点击「开始」可重试"
          : "尚未创建实验会话";
    } else if (state.dirty) {
      els.sessionNote.textContent =
        state.status === "paused"
          ? "参数已修改：点击「重新开始」按新配置重建会话；「重置」按当前配置回到初始状态"
          : "参数或运行设置已修改：运行主按钮将按新配置重建会话；「重置」按当前配置回到初始状态";
    } else {
      const shortId = state.sessionId.length > 14 ? `${state.sessionId.slice(0, 12)}…` : state.sessionId;
      els.sessionNote.textContent = `会话 ${shortId} · 帧 ${displayFrameShown(state.frameIndex)} / ${currentTotalFrames()} · 第 ${state.step} / ${state.totalSteps} 步`;
    }
  }
  if (els.controlTip) {
    let tip = "";
    const fps = state.demoFps;
    const stride = state.frameStride;
    if (!state.sessionId && state.createFailed && !state.creating) {
      tip = "会话创建失败：请检查页面错误提示与参数设置，然后点击「开始」重试。";
    } else if (state.dirty && state.status === "paused") {
      tip = "参数已修改：点击「重新开始」按新配置重建会话并运行；「重置」按当前配置回到初始状态。";
    } else if (state.dirty && state.status === "running") {
      tip = "参数已修改：可先点击「暂停」，再点击「重新开始」按新配置重建；「重置」按当前配置重置。";
    } else if (state.dirty) {
      tip = "参数已修改：运行主按钮将按新配置重建会话；「重置」按当前配置回到初始状态。";
    } else {
      const tips = {
        "": "正在创建初始会话…",
        ready: `会话就绪：点击「开始」按每秒 ${fps} 帧播放（每帧 ${stride} 步），或用「单步」前进 1 帧。`,
        running: `正在按每秒 ${fps} 帧播放：可暂停或重置，运行中可随时调整演示帧率。`,
        paused: `已暂停：可按每秒 ${fps} 帧继续，或用「单步」前进 1 帧（${stride} 步）、「重置」回到初始状态。`,
        finished: state.runId ? `已完成并归档：${state.runId}` : "已完成：可查看汇总与自检结果。",
        error: "运行出错：查看日志或重置会话后重试。",
        cancelled: "已停止：重置会话即可回到初始状态，或点击「重新开始」重新运行。",
      };
      tip = tips[state.status] || "";
    }
    els.controlTip.textContent = tip;
    els.controlTip.classList.toggle("is-warn", state.dirty || state.status === "error");
  }
}

function updateStatusUi(status) {
  const pill = els.statusPill;
  if (!pill) return;
  const normalized = status || "ready";
  pill.className = `status-pill status-${normalized}`;
  if (els.statusText) {
    const label = STATUS_LABELS[normalized] || normalized;
    if (els.statusText.textContent !== label) els.statusText.textContent = label;
  }
}

function updateProgress(step, total, frameIndexOverride) {
  const totalSteps = total > 0 ? total : 0;
  const current = Math.max(0, toFiniteNumber(step) || 0);
  const totalFrames = currentTotalFrames();
  const frameIdx = typeof frameIndexOverride !== "undefined" ? frameIndexOverride : state.frameIndex;
  let frameShown = displayFrameShown(frameIdx);
  if (state.status === "finished" && totalFrames > 0) frameShown = totalFrames;
  const stepText = `引擎第 ${formatStepNumber(current)} / ${formatStepNumber(totalSteps)} 步 · 每帧 ${state.frameStride} 步`;
  if (els.frameProgressLabel) {
    els.frameProgressLabel.textContent = totalFrames > 0 ? `帧 ${frameShown} / ${totalFrames}` : "帧 — / —";
    els.frameProgressLabel.title = stepText;
  }
  if (els.stepLabel) {
    els.stepLabel.textContent = stepText;
  }
  updateChartsFrameSummary();
}

function formatStepNumber(value) {
  return String(Math.max(0, Math.round(value || 0)));
}

function refreshControls() {
  const status = state.status || "";
  const busy = state.busy || state.creating || state.recovering;
  const hasSession = !!state.sessionId;
  const running = status === "running";
  const paused = status === "paused";
  const ready = status === "ready";
  const terminal = ["finished", "error", "cancelled"].includes(status);
  const dirty = state.dirty;
  const settingsIssue = runSettingsIssue(parseRunSettingInputs());
  const invalidSettings = !!settingsIssue;

  if (els.btnPrimary) {
    let label = "开始";
    let icon = "#i-play";
    let disabled = false;
    let action = "start";
    let title = "开始运行当前会话";
    if (busy || !status) {
      disabled = true;
      action = "";
      label = "准备中…";
      title = state.creating
        ? "正在创建实验会话…"
        : state.recovering
          ? "正在恢复会话…"
          : "正在准备运行…";
    } else if (running) {
      label = "暂停";
      icon = "#i-pause";
      action = "pause";
      title = dirty ? "暂停模拟（当前参数已修改，暂停后可重新开始）" : "暂停模拟";
    } else if (paused && !dirty) {
      label = "继续";
      action = "resume";
      title = "沿用当前参数继续运行";
    } else if (paused && dirty) {
      label = "重新开始";
      action = "start";
      title = "参数已修改：按当前参数重建会话并运行";
    } else if (ready) {
      label = "开始";
      action = "start";
      title = dirty ? "参数已修改：按新配置重建会话并运行" : "开始运行当前会话";
    } else if (terminal) {
      label = status === "finished" ? "再次运行" : "重新开始";
      action = "start";
      title = status === "finished" ? "按当前配置重新运行" : "按当前配置重新开始运行";
    }
    if (invalidSettings && !running && !busy && status) {
      disabled = true;
      title = settingsIssue.message;
    }
    els.btnPrimary.disabled = disabled;
    els.btnPrimary.classList.toggle("is-busy", disabled);
    els.btnPrimary.dataset.action = action;
    const labelEl = els.btnPrimary.querySelector(".btn-label");
    if (labelEl && labelEl.textContent !== label) labelEl.textContent = label;
    const useEl = els.btnPrimary.querySelector("use");
    if (useEl && useEl.getAttribute("href") !== icon) useEl.setAttribute("href", icon);
    els.btnPrimary.title = title;
    const ariaLabel = title.includes(label) ? title : `${label}，${title}`;
    els.btnPrimary.setAttribute("aria-label", ariaLabel);
  }
  if (els.btnStep) {
    els.btnStep.disabled = busy || !(ready || paused) || dirty || invalidSettings;
    els.btnStep.title = invalidSettings
      ? settingsIssue.message
      : dirty
        ? "参数已修改：请先开始或重置以应用新参数"
        : ready || paused
          ? `单步：前进 1 帧（${state.frameStride} 步），同步刷新 3D 与曲线`
          : `单步：仅在就绪或暂停时可前进 1 帧（${state.frameStride} 步）`;
  }
  if (els.btnReset) {
    els.btnReset.disabled = busy || !hasSession || invalidSettings;
    els.btnReset.title = invalidSettings
      ? settingsIssue.message
      : dirty
        ? "按当前配置重建会话并回到初始状态"
        : running
          ? "停止当前运行并重置到初始状态"
          : "重置会话到初始状态";
  }
}

function showErrorBanner(message) {
  if (!els.errorBanner || !els.errorBannerText) return;
  els.errorBannerText.textContent = message || "发生未知错误";
  els.errorBanner.hidden = false;
}

function hideErrorBanner() {
  if (els.errorBanner) els.errorBanner.hidden = true;
}

function handleError(prefix, err) {
  const message = err && err.message ? err.message : String(err || "未知错误");
  const full = prefix ? `${prefix}：${message}` : message;
  showErrorBanner(full);
  showToast(full, { type: "error", duration: 5200 });
}

/* ---------------- Stats ---------------- */

function initStats() {
  if (!els.statTiles) return;
  defaultSubs = new Map();
  els.statTiles.querySelectorAll("[data-stat]").forEach((tile) => {
    const key = tile.dataset.stat;
    const sub = tile.querySelector("[data-stat-sub]");
    if (key && sub) defaultSubs.set(key, sub.textContent || "");
  });
}

function setStat(key, value, options = {}) {
  if (!els.statTiles) return;
  const tile = els.statTiles.querySelector(`[data-stat="${key}"]`);
  if (!tile) return;
  const valueEl = tile.querySelector("[data-stat-value]");
  const subEl = tile.querySelector("[data-stat-sub]");
  const num = toFiniteNumber(value);
  if (valueEl) valueEl.textContent = num === null ? "—" : formatNumber(num, options.numberOptions || {});
  if (subEl) {
    if (options.sub !== undefined) subEl.textContent = options.sub;
    else if (defaultSubs.has(key)) subEl.textContent = defaultSubs.get(key);
  }
}

function setStatsEmpty() {
  if (!els.statTiles) return;
  els.statTiles.querySelectorAll("[data-stat]").forEach((tile) => {
    const key = tile.dataset.stat;
    const valueEl = tile.querySelector("[data-stat-value]");
    const subEl = tile.querySelector("[data-stat-sub]");
    if (valueEl) valueEl.textContent = "—";
    if (subEl) subEl.textContent = defaultSubs.get(key) || "等待采样";
  });
}

function updateStats(sample) {
  if (!sample || typeof sample !== "object") return;
  const energy = sample.energy && typeof sample.energy === "object" ? sample.energy : {};
  setStat("total", energy.total, { sub: "势能 + 动能" });
  setStat("potential", energy.potential, { sub: "势能项之和" });
  setStat("kinetic", energy.kinetic, { sub: "½ Σ m v²" });
  setStat("temperature", sample.temperature, { sub: "动能温度" });
  const pressure = toFiniteNumber(sample.pressure);
  if (pressure === null) {
    setStat("pressure", null, { sub: "该系综无盒子 / 压力" });
  } else {
    setStat("pressure", pressure, { sub: "由维里计算" });
  }
  const time = toFiniteNumber(sample.time);
  const step = toFiniteNumber(sample.step);
  setStat("time", time, { sub: step !== null ? `第 ${formatStepNumber(step)} 步` : "模拟时间" });
}

/* ---------------- Charts ---------------- */

function ensureChartBoard(samples) {
  if (chartBoard) return chartBoard;
  const meta = Array.isArray(state.observables) ? state.observables : [];
  if (!meta.length && !(samples && samples.length)) return null;
  const area = els.chartsArea;
  if (!area) return null;
  try {
    chartBoard = createChartBoard(area, meta, {
      samples: samples || [],
      xLabel: "时间 (ps)",
      formatValue: (value) => formatNumber(value),
      emptyText: "等待采样数据…",
      noDataText: "此场景未定义可观测量。",
      frameSuffix: chartsFrameSummary(),
    });
    updateChartsFrameSummary();
  } catch (err) {
    console.error("[lesson] chart init failed", err);
    area.innerHTML = '<div class="charts-empty">图表初始化失败。</div>';
  }
  return chartBoard;
}

function initCharts() {
  const meta = Array.isArray(state.observables) ? state.observables : [];
  if (meta.length) ensureChartBoard([]);
}

/* ---------------- Lab layout: config panel + narrow viewer ---------------- */

const CONFIG_STORAGE_KEY = "die-config-collapsed";
const VIEWER_NARROW_WIDTH = 620;

function focusLessonElement(node) {
  if (!node || typeof node.focus !== "function") return;
  try {
    node.focus({ preventScroll: true });
  } catch (err) {
    try {
      node.focus();
    } catch (e) {
      /* ignore focus failures */
    }
  }
}

function isFocusInside(node, target) {
  if (!node || !target) return false;
  if (typeof node.contains === "function") {
    try {
      return node.contains(target);
    } catch (err) {
      return false;
    }
  }
  return target === node;
}

function refreshViewerLayout() {
  const apply = () => {
    if (viewer) viewer.handleResize();
  };
  if (typeof requestAnimationFrame === "function") requestAnimationFrame(apply);
  setTimeout(apply, 150);
  setTimeout(apply, 340);
}

function initConfigPanel() {
  const panel = els.configPanel || byId("configPanel");
  const toggle = els.configToggle || byId("configToggle");
  const handle = els.configHandle || byId("configHandle");
  const closeBtn = els.configClose || byId("configClose");
  const backdrop = els.configBackdrop || byId("configBackdrop");
  if (!panel || !toggle) return;
  const root = document.documentElement;
  const desktopQuery =
    typeof window.matchMedia === "function" ? window.matchMedia("(min-width: 1500px)") : null;
  let isDesktop = desktopQuery ? desktopQuery.matches : true;
  let drawerLastFocus = null;

  const readCollapsed = () => {
    try {
      const stored = window.localStorage.getItem(CONFIG_STORAGE_KEY);
      if (stored === "1") return true;
      if (stored === "0") return false;
    } catch (err) {
      /* fall through to html class */
    }
    return root.classList.contains("config-collapsed");
  };
  const writeCollapsed = (collapsed) => {
    try {
      window.localStorage.setItem(CONFIG_STORAGE_KEY, collapsed ? "1" : "0");
    } catch (err) {
      /* storage unavailable: state still applies for this page */
    }
  };
  const setToggleState = (expanded) => {
    toggle.setAttribute("aria-expanded", String(expanded));
    const label = expanded ? "收起模拟控制" : "展开模拟控制";
    toggle.setAttribute("aria-label", label);
    toggle.title = label;
    if (handle) {
      handle.setAttribute("aria-expanded", String(expanded));
      handle.setAttribute("aria-label", label);
      handle.title = label;
    }
    if (closeBtn) {
      const closeLabel = isDesktop ? "收起模拟控制" : "关闭模拟控制";
      closeBtn.setAttribute("aria-label", closeLabel);
      closeBtn.title = closeLabel;
    }
  };
  const applyDesktop = (collapsed) => {
    root.classList.remove("config-open");
    root.classList.toggle("config-collapsed", collapsed);
    panel.inert = collapsed;
    panel.setAttribute("aria-hidden", collapsed ? "true" : "false");
    if (backdrop) backdrop.setAttribute("aria-hidden", "true");
    setToggleState(!collapsed);
    refreshViewerLayout();
  };
  const applyDrawer = (open, options = {}) => {
    root.classList.remove("config-collapsed");
    root.classList.toggle("config-open", open);
    panel.inert = !open;
    panel.setAttribute("aria-hidden", open ? "false" : "true");
    if (backdrop) backdrop.setAttribute("aria-hidden", open ? "false" : "true");
    setToggleState(open);
    if (open) {
      const active = document.activeElement;
      drawerLastFocus =
        active && active !== document.body && typeof active.focus === "function"
          ? active
          : toggle;
      focusLessonElement(closeBtn || panel);
    } else if (options.returnFocus) {
      const target =
        drawerLastFocus && drawerLastFocus.isConnected !== false ? drawerLastFocus : toggle;
      drawerLastFocus = null;
      focusLessonElement(target);
    }
  };
  const syncMode = (options = {}) => {
    const nextDesktop = desktopQuery ? desktopQuery.matches : true;
    if (!options.force && nextDesktop === isDesktop) return;
    const wasDrawerOpen = root.classList.contains("config-open");
    const activeInside = isFocusInside(panel, document.activeElement);
    isDesktop = nextDesktop;
    if (isDesktop) {
      drawerLastFocus = null;
      applyDesktop(readCollapsed());
      if (wasDrawerOpen && activeInside) focusLessonElement(toggle);
    } else {
      applyDrawer(false);
      if (wasDrawerOpen && activeInside) focusLessonElement(toggle);
    }
  };

  isDesktop = desktopQuery ? desktopQuery.matches : true;
  if (isDesktop) applyDesktop(readCollapsed());
  else applyDrawer(false);

  toggle.addEventListener("click", () => {
    if (isDesktop) {
      const nextCollapsed = !root.classList.contains("config-collapsed");
      applyDesktop(nextCollapsed);
      writeCollapsed(nextCollapsed);
      if (nextCollapsed) focusLessonElement(toggle);
    } else {
      const open = !root.classList.contains("config-open");
      applyDrawer(open, { returnFocus: !open });
    }
  });
  if (handle) {
    handle.addEventListener("click", () => {
      if (isDesktop) {
        const nextCollapsed = !root.classList.contains("config-collapsed");
        applyDesktop(nextCollapsed);
        writeCollapsed(nextCollapsed);
        if (nextCollapsed) focusLessonElement(handle);
        else focusLessonElement(closeBtn || panel);
      } else if (!root.classList.contains("config-open")) {
        applyDrawer(true);
      }
    });
  }
  if (closeBtn) {
    closeBtn.addEventListener("click", () => {
      if (isDesktop) {
        applyDesktop(true);
        writeCollapsed(true);
        focusLessonElement(handle || toggle);
      } else {
        applyDrawer(false, { returnFocus: true });
      }
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", () => {
      if (!isDesktop && root.classList.contains("config-open")) {
        applyDrawer(false, { returnFocus: true });
      }
    });
  }
  const FOCUSABLE_SELECTOR =
    'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  document.addEventListener("keydown", (event) => {
    if (isDesktop || !root.classList.contains("config-open")) return;
    if (event.key === "Escape") {
      const loadModal = document.getElementById("loadModal");
      if (loadModal && !loadModal.hidden) return;
      applyDrawer(false, { returnFocus: true });
      return;
    }
    if (event.key !== "Tab") return;
    if (typeof panel.querySelectorAll !== "function") return;
    const items = Array.from(panel.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
      (item) => !item.hidden && (typeof item.getClientRects !== "function" || item.getClientRects().length > 0)
    );
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey) {
      if (active === first || !isFocusInside(panel, active)) {
        event.preventDefault();
        focusLessonElement(last);
      }
    } else if (active === last || !isFocusInside(panel, active)) {
      event.preventDefault();
      focusLessonElement(first);
    }
  });
  if (desktopQuery) {
    if (typeof desktopQuery.addEventListener === "function") {
      desktopQuery.addEventListener("change", () => syncMode());
    } else if (typeof desktopQuery.addListener === "function") {
      desktopQuery.addListener(() => syncMode());
    }
  }
  window.addEventListener("resize", () => {
    const nextDesktop = desktopQuery ? desktopQuery.matches : true;
    if (nextDesktop !== isDesktop) syncMode();
  });
}

function initViewerLayoutObserver() {
  const card = els.viewerCard || byId("viewerCard");
  if (!card) return;
  const update = () => {
    if (typeof card.getBoundingClientRect !== "function") return;
    const width = card.getBoundingClientRect().width;
    if (!(width > 0)) return;
    const narrow = width < VIEWER_NARROW_WIDTH;
    if (card.classList.contains("is-narrow-viewer") === narrow) return;
    card.classList.toggle("is-narrow-viewer", narrow);
    refreshViewerLayout();
  };
  if (typeof ResizeObserver !== "undefined") {
    try {
      const observer = new ResizeObserver(update);
      observer.observe(card);
    } catch (err) {
      /* resize listener remains as fallback */
    }
  }
  window.addEventListener("resize", update);
  update();
}

/* ---------------- Viewer ---------------- */

function showViewerEmpty(text, isError) {
  const overlay = els.viewerEmpty;
  if (!overlay) return;
  overlay.hidden = false;
  overlay.setAttribute("aria-hidden", "false");
  overlay.classList.remove("is-hidden");
  overlay.classList.toggle("is-error", !!isError);
  if (els.viewerEmptyText) els.viewerEmptyText.textContent = text || "";
  const sub = overlay.querySelector(".viewer-empty-sub");
  if (sub) {
    sub.textContent = isError ? "请检查浏览器 WebGL 与硬件加速设置（edge://gpu）后重试" : "Mol* 引擎与初始帧正在准备";
  }
  if (els.viewerRetry) els.viewerRetry.hidden = !isError;
}

function hideViewerEmpty() {
  const overlay = els.viewerEmpty;
  if (!overlay) return;
  overlay.classList.add("is-hidden");
  overlay.classList.remove("is-error");
  overlay.setAttribute("aria-hidden", "true");
  overlay.hidden = true;
  if (els.viewerRetry) els.viewerRetry.hidden = true;
}

function showViewerLoading(loading) {
  if (els.viewerLoading) els.viewerLoading.hidden = !loading;
}

function updateFrameLabel(index) {
  if (!els.frameInfo) return;
  const total = currentTotalFrames();
  if (state.sessionId && total > 0) {
    els.frameInfo.textContent = `帧 ${displayFrameShown(index)} / ${total}`;
  } else {
    els.frameInfo.textContent = "帧 — / —";
  }
}

function createViewerInstance() {
  const host = byId("molstarHost");
  if (!host) return null;
  if (viewer) {
    try {
      viewer.dispose();
    } catch (err) {
      /* ignore dispose errors */
    }
    viewer = null;
  }
  viewer = new StructureViewer(host, {
    onLoadingChange(loading) {
      showViewerLoading(!!loading);
    },
    onFrameLoaded() {
      state.viewerError = "";
      hideViewerEmpty();
    },
  });
  return viewer;
}

function startViewerInit() {
  const inst = createViewerInstance();
  if (!inst) return Promise.resolve(false);
  return inst
    .init()
    .then(() => {
      state.viewerError = "";
      return true;
    })
    .catch((err) => {
      const message = err && err.message ? err.message : String(err);
      state.viewerError = message || "3D 视图初始化失败";
      showViewerEmpty(state.viewerError, true);
      return false;
    });
}

function retryViewer() {
  if (state.viewerError) {
    state.viewerError = "";
    showViewerEmpty("正在重试加载 3D 视图…", false);
    startViewerInit().then((ok) => {
      if (!ok) return;
      if (state.sessionId && state.frameIndex >= 0) {
        state.frameKey = "";
        state.frameReqSeq += 1;
        requestFrame(state.frameIndex, state.frameCount);
      }
      if (state.sessionId) requestPoll(0);
    });
    return;
  }
  if (viewer && viewer.hasContent) {
    viewer.resetView();
    return;
  }
  if (state.sessionId && state.frameIndex >= 0) {
    state.frameKey = "";
    state.frameReqSeq += 1;
    requestFrame(state.frameIndex, state.frameCount);
  }
}

function initViewer() {
  startViewerInit();
  if (els.viewerRetry) {
    els.viewerRetry.addEventListener("click", retryViewer);
  }
  if (els.btnResetView) {
    els.btnResetView.addEventListener("click", () => {
      if (!viewer || !viewer.hasContent) {
        if (state.viewerError) {
          retryViewer();
          return;
        }
        showToast("尚未加载分子结构，正在重试…", { type: "info", duration: 2200 });
        retryViewer();
        return;
      }
      viewer.resetView();
    });
  }
}

function requestFrame(index, availableCount) {
  if (!state.sessionId || state.viewerError || !viewer) return;
  const safeIndex = Math.max(0, Math.trunc(index));
  const key = `${state.sessionId}:${safeIndex}`;
  const available = Math.max(0, Math.trunc(availableCount || state.frameCount || 0));
  state.frameCount = Math.max(available, safeIndex + 1);
  state.frameIndex = safeIndex;
  updateFrameLabel(safeIndex);
  updateChartsFrameSummary();
  if (state.frameKey === key) return;
  state.frameKey = key;
  const seq = ++state.frameReqSeq;
  const sid = state.sessionId;
  if (!viewer.hasContent) {
    showViewerEmpty("正在加载分子结构…", false);
  }
  const url = `/api/sessions/${encodeURIComponent(sid)}/frame/${safeIndex}`;
  apiFetchText(url)
    .then(async (pdb) => {
      if (state.destroyed || seq !== state.frameReqSeq || sid !== state.sessionId) return;
      await viewer.loadPdb(pdb, { frameIndex: safeIndex });
      if (state.destroyed || seq !== state.frameReqSeq || sid !== state.sessionId) return;
      hideViewerEmpty();
      updateFrameLabel(safeIndex);
      const totalFrames = currentTotalFrames();
      const shown = displayFrameShown(safeIndex);
      const atoms = countPdbAtoms(pdb);
      if (els.viewerBadge) {
        els.viewerBadge.textContent = atoms > 0
          ? `${atoms} 原子 · 帧 ${shown} / ${totalFrames}`
          : `帧 ${shown} / ${totalFrames}`;
      }
    })
    .catch((err) => {
      if (seq !== state.frameReqSeq || sid !== state.sessionId) return;
      state.frameKey = "";
      const message = err && err.message ? err.message : String(err);
      if (!viewer.hasContent) {
        showViewerEmpty(`帧加载失败：${message}`, true);
      } else {
        showToast(`帧 ${safeIndex + 1} 加载失败：${message}`, { type: "error" });
      }
    });
}

/* ---------------- Stage trace ---------------- */

function expectedStagePlaceholders() {
  const ensemble = String((state.runCfg && state.runCfg.ensemble) || "NVE").toUpperCase();
  const hasThermo = ensemble.includes("T") || !!(state.runCfg && state.runCfg.thermostat);
  const hasBaro = ensemble.includes("P") || !!(state.runCfg && state.runCfg.barostat);
  const nonbonded = scenario && scenario.nonbonded && typeof scenario.nonbonded === "object" ? scenario.nonbonded : null;
  let nonbondedDisabled = false;
  if (nonbonded) {
    nonbondedDisabled = nonbonded.lj === false && nonbonded.coulomb === false;
  } else {
    // Public scenario metadata may omit the nonbonded block; infer from the
    // declared observables whether any nonbonded term is actually present.
    const observables = Array.isArray(state.observables) ? state.observables : [];
    const hasNonbondedObservable = observables.some(
      (item) =>
        item &&
        typeof item.key === "string" &&
        (item.key === "energy.terms.lj" || item.key === "energy.terms.coulomb")
    );
    nonbondedDisabled = !hasNonbondedObservable;
  }
  const allPairsOnly = !!nonbonded && nonbonded.use_neighbor_list === false && !nonbondedDisabled;
  const items = [];
  if (!nonbondedDisabled) {
    items.push(
      allPairsOnly
        ? { stage: "neighbor_list", name: "非键全对", detail: "无邻居表 · 全对枚举" }
        : { stage: "neighbor_list", name: "邻居列表", detail: "Verlet 邻表 / 全对 · pairs = —" }
    );
  }
  items.push(
    { stage: "half_kick_1", name: "半步加速", detail: "v ← v + (F/m)·Δt/2" },
    { stage: "drift", name: "位置漂移", detail: "r ← r + v·Δt" },
    { stage: "force_eval", name: "势能 / 力", detail: "各势能项与维里" },
    { stage: "half_kick_2", name: "半步校正", detail: "v ← v + (F_new/m)·Δt/2" }
  );
  if (hasThermo) items.push({ stage: "thermostat", name: "恒温缩放", detail: "λ = — · T → 目标温度" });
  if (hasBaro) items.push({ stage: "barostat", name: "恒压缩放", detail: "μ = — · L → 目标压力" });
  return items;
}

function compactEventText(event) {
  const parts = [];
  for (const [key, value] of Object.entries(event || {})) {
    if (["event", "stage", "step"].includes(key)) continue;
    if (value === null || value === undefined) continue;
    const safeKey = sanitizeText(key, 32) || "field";
    if (typeof value === "number") parts.push(`${safeKey}=${formatNumber(value, { digits: 3 })}`);
    else if (typeof value === "string") parts.push(`${safeKey}=${sanitizeText(value, 36)}`);
    else if (typeof value === "boolean") parts.push(`${safeKey}=${value}`);
    else if (typeof value === "object") {
      const keys = Object.keys(value);
      if (keys.length) parts.push(`${safeKey}: ${keys.length} 项`);
    }
  }
  return parts.slice(0, 3).join(" · ") || "—";
}

function formatStageEvent(event) {
  const ev = event && typeof event === "object" ? event : {};
  const rawStage = String(ev.stage || ev.event || "stage");
  const stage = rawStage.length <= 40 && /^[A-Za-z0-9_\-]+$/.test(rawStage) ? rawStage : "stage";
  const name = STAGE_LABELS[stage] || sanitizeText(stage, 40);
  let detail = "";
  let sub = "";
  const num = toFiniteNumber;

  switch (stage) {
    case "neighbor_list": {
      const pairs = num(ev.pairs);
      const parts = [];
      const mode = typeof ev.mode === "string" ? ev.mode : "";
      if (mode === "all_pairs") parts.push("非键全对");
      else if (mode === "verlet") parts.push("Verlet 邻表");
      else if (ev.rebuilt === false) parts.push("复用邻表");
      else if (ev.rebuilt === true) parts.push("重建邻表");
      if (pairs !== null) parts.push(`${pairs} 对`);
      detail = parts.length ? parts.join(" · ") : compactEventText(ev);
      if (num(ev.rcut) !== null) sub = `rcut = ${formatNumber(ev.rcut, { digits: 3 })} nm`;
      if (num(ev.rlist) !== null) sub = sub ? `${sub} · rlist = ${formatNumber(ev.rlist, { digits: 3 })} nm` : `rlist = ${formatNumber(ev.rlist, { digits: 3 })} nm`;
      break;
    }
    case "force_eval": {
      const terms = ev.term_energies && typeof ev.term_energies === "object" ? ev.term_energies : null;
      if (terms) {
        const entries = Object.entries(terms).filter(([, value]) => num(value) !== null);
        if (entries.length) {
          detail = entries
            .slice(0, 3)
            .map(([key, value]) => `${TERM_SHORT[key] || sanitizeText(key, 24)} ${formatNumber(value, { digits: 2 })}`)
            .join(" · ");
          if (entries.length > 3) detail += ` · +${entries.length - 3} 项`;
          detail += " kJ/mol";
        } else {
          detail = "无势能项贡献";
        }
      } else if (num(ev.total_energy) !== null) {
        detail = `U = ${formatNumber(ev.total_energy)} kJ/mol`;
      } else {
        detail = compactEventText(ev);
      }
      const virial = num(ev.virial);
      if (virial !== null) sub = `维里 W = ${formatNumber(virial, { digits: 2 })} kJ/mol`;
      break;
    }
    case "half_kick_1":
      detail = "v ← v + (F / m)·Δt / 2";
      break;
    case "half_kick_2":
      detail = "v ← v + (F_new / m)·Δt / 2";
      break;
    case "drift":
      detail = "r ← r + v·Δt";
      break;
    case "wrap":
      detail = "坐标折回周期盒子";
      break;
    case "thermostat": {
      const parts = [];
      const lam = num(ev.lambda);
      const before = num(ev.temperature_before);
      const after = num(ev.temperature_after);
      if (lam !== null) parts.push(`λ = ${formatNumber(lam, { digits: 4 })}`);
      if (before !== null && after !== null) {
        parts.push(`T ${formatNumber(before, { digits: 1 })} → ${formatNumber(after, { digits: 1 })} K`);
      } else if (before !== null) {
        parts.push(`T_before = ${formatNumber(before, { digits: 1 })} K`);
      } else if (after !== null) {
        parts.push(`T_after = ${formatNumber(after, { digits: 1 })} K`);
      }
      detail = parts.join(" · ") || compactEventText(ev);
      break;
    }
    case "barostat": {
      const parts = [];
      const mu = num(ev.mu);
      const before = num(ev.box_before);
      const after = num(ev.box_after);
      if (mu !== null) parts.push(`μ = ${formatNumber(mu, { digits: 5 })}`);
      if (before !== null && after !== null) {
        parts.push(`L ${formatNumber(before, { digits: 4 })} → ${formatNumber(after, { digits: 4 })} nm`);
      }
      detail = parts.join(" · ") || compactEventText(ev);
      break;
    }
    default:
      detail = compactEventText(ev);
  }
  return { stage, name, detail, sub };
}

function renderStagePlaceholders() {
  if (!els.stageTrace) return;
  els.stageTrace.innerHTML = "";
  for (const item of expectedStagePlaceholders()) {
    const el = document.createElement("div");
    el.className = "stage-item is-placeholder";
    el.dataset.stage = item.stage;
    const head = document.createElement("div");
    head.className = "stage-head";
    const dot = document.createElement("span");
    dot.className = "stage-dot";
    const name = document.createElement("span");
    name.className = "stage-name";
    name.textContent = item.name;
    head.append(dot, name);
    const detail = document.createElement("div");
    detail.className = "stage-detail";
    detail.textContent = item.detail;
    el.append(head, detail);
    els.stageTrace.appendChild(el);
  }
  if (els.stageStep) els.stageStep.textContent = state.status === "finished" ? "已完成" : "尚未运行";
  if (els.stageNote) els.stageNote.textContent = "运行开始后，这里会展示当前步骤的完整白盒事件。";
}

function renderStageTrace() {
  if (!els.stageTrace) return;
  const events = Array.isArray(state.stageTrace) ? state.stageTrace : [];
  if (!events.length) {
    renderStagePlaceholders();
    return;
  }
  els.stageTrace.innerHTML = "";
  const active = state.status === "running";
  events.forEach((event, index) => {
    const info = formatStageEvent(event);
    const el = document.createElement("div");
    el.className = "stage-item" + (active && index === events.length - 1 ? " is-active" : "");
    el.dataset.stage = info.stage;
    const head = document.createElement("div");
    head.className = "stage-head";
    const dot = document.createElement("span");
    dot.className = "stage-dot";
    const name = document.createElement("span");
    name.className = "stage-name";
    name.textContent = info.name;
    head.append(dot, name);
    const detail = document.createElement("div");
    detail.className = "stage-detail";
    detail.textContent = info.detail;
    el.append(head, detail);
    if (info.sub) {
      const sub = document.createElement("div");
      sub.className = "stage-sub";
      sub.textContent = info.sub;
      el.appendChild(sub);
    }
    els.stageTrace.appendChild(el);
  });
  const stepValue = toFiniteNumber(events[0] && events[0].step);
  if (els.stageStep) {
    if (stepValue !== null) els.stageStep.textContent = `第 ${formatStepNumber(stepValue)} 步`;
    else if (state.step) els.stageStep.textContent = `第 ${formatStepNumber(state.step)} 步`;
    else els.stageStep.textContent = active ? "运行中" : "最近一步";
  }
  if (els.stageNote) {
    els.stageNote.textContent = active
      ? `正在展示第 ${formatStepNumber(stepValue !== null ? stepValue : state.step)} 步的 ${events.length} 个白盒阶段，持续随每一步刷新。`
      : `展示最近一步的 ${events.length} 个白盒阶段事件。`;
  }
}

/* ---------------- Logs ---------------- */

function createLogLine(entry) {
  const line = document.createElement("div");
  const rawLevel = String((entry && entry.level) || "info").toLowerCase();
  const level = ["info", "warning", "error"].includes(rawLevel) ? rawLevel : "info";
  line.className = `log-line level-${level}`;
  const seq = document.createElement("span");
  seq.className = "log-seq";
  const seqValue = entry ? toFiniteNumber(entry.seq) : null;
  seq.textContent = seqValue !== null ? `#${Math.round(seqValue)}` : "·";
  const msg = document.createElement("span");
  msg.className = "log-msg";
  msg.textContent = sanitizeText(entry && entry.message !== undefined ? entry.message : "", 500);
  line.append(seq, msg);
  return line;
}

function appendLogEntries(entries) {
  if (!els.logList || !Array.isArray(entries) || !entries.length) return;
  const list = els.logList;
  const empty = list.querySelector(".log-empty");
  if (empty) empty.remove();
  const wasNearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 36;
  const frag = document.createDocumentFragment();
  for (const entry of entries) {
    if (entry && typeof entry === "object") frag.appendChild(createLogLine(entry));
  }
  list.appendChild(frag);
  while (list.children.length > 140) list.removeChild(list.firstChild);
  if (els.logCount) els.logCount.textContent = String(state.logs.length);
  if (els.logDetails && els.logDetails.open && wasNearBottom) {
    list.scrollTop = list.scrollHeight;
  }
}

function renderLogs() {
  if (!els.logList) return;
  if (els.logCount) els.logCount.textContent = String(state.logs.length);
  const list = els.logList;
  const wasNearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 36;
  list.innerHTML = "";
  if (!state.logs.length) {
    const empty = document.createElement("div");
    empty.className = "log-empty";
    empty.textContent = "暂无日志。开始运行后这里会显示服务端日志。";
    list.appendChild(empty);
    return;
  }
  const recent = state.logs.slice(-140);
  const frag = document.createDocumentFragment();
  for (const entry of recent) {
    frag.appendChild(createLogLine(entry));
  }
  list.appendChild(frag);
  if (els.logDetails && els.logDetails.open && wasNearBottom) {
    list.scrollTop = list.scrollHeight;
  }
}

/* ---------------- Result panel ---------------- */

function hideResultPanel() {
  if (els.resultPanel) els.resultPanel.hidden = true;
  if (els.resultLink) {
    els.resultLink.hidden = true;
    els.resultLink.href = "#";
  }
  if (els.downloadLinks) {
    els.downloadLinks.hidden = true;
  }
}

function renderSummaryMetrics(summary) {
  if (!els.summaryMetrics) return;
  els.summaryMetrics.innerHTML = "";
  const data = summary && typeof summary === "object" ? summary : {};
  // Only curated, user-facing fields are displayed; internal metrics such as
  // energy_scale, total_steps, completed_steps or ensemble stay hidden.
  const ignoredInternalKeys = new Set(["checks", "total_steps", "completed_steps", "energy_scale", "ensemble"]);
  let count = 0;
  for (const [key, label, unit, digits] of SUMMARY_FIELDS) {
    if (ignoredInternalKeys.has(key)) continue;
    const value = toFiniteNumber(data[key]);
    if (value === null) continue;
    appendMetric(key === "energy_drift_percent" ? driftMetricLabel() : label, formatNumber(value, { digits }), unit);
    count += 1;
  }
  if (!count) {
    const note = document.createElement("p");
    note.className = "muted-note";
    note.textContent = "本次运行没有返回汇总指标。";
    els.summaryMetrics.appendChild(note);
  }

  function appendMetric(label, valueText, unit) {
    const item = document.createElement("div");
    item.className = "summary-metric";
    const labelEl = document.createElement("span");
    labelEl.className = "summary-metric-label";
    labelEl.textContent = label;
    const valueEl = document.createElement("span");
    valueEl.className = "summary-metric-value";
    valueEl.textContent = valueText;
    if (unit) {
      const small = document.createElement("small");
      small.textContent = unit;
      valueEl.appendChild(small);
    }
    item.append(labelEl, valueEl);
    els.summaryMetrics.appendChild(item);
  }
}

function renderChecks(summary) {
  if (!els.checksList) return;
  els.checksList.innerHTML = "";
  const data = summary && typeof summary === "object" ? summary : {};
  const checks = Array.isArray(data.checks) ? data.checks : [];
  if (!checks.length) {
    const note = document.createElement("p");
    note.className = "muted-note";
    note.textContent = "本次运行没有定义自检项。";
    els.checksList.appendChild(note);
    return;
  }
  let rendered = 0;
  for (const check of checks) {
    if (!check || typeof check !== "object") continue;
    if (rendered >= 50) break;
    rendered += 1;
    const passed = !!check.passed;
    const item = document.createElement("div");
    item.className = `check-item ${passed ? "is-pass" : "is-fail"}`;
    const iconWrap = document.createElement("span");
    iconWrap.className = "check-icon";
    iconWrap.appendChild(createSvgIcon(passed ? "check" : "x"));
    const body = document.createElement("div");
    body.className = "check-body";
    const label = document.createElement("span");
    label.className = "check-label";
    label.textContent = sanitizeText(check.label || "自检项", 80);
    body.appendChild(label);
    if (check.value !== undefined && check.value !== null) {
      const valueEl = document.createElement("span");
      valueEl.className = "check-value";
      valueEl.textContent =
        typeof check.value === "number" && Number.isFinite(check.value)
          ? formatNumber(check.value, { digits: 3 })
          : sanitizeText(check.value, 80);
      body.appendChild(valueEl);
    }
    if (check.description) {
      const desc = document.createElement("span");
      desc.className = "check-desc";
      desc.textContent = sanitizeText(check.description, 400);
      body.appendChild(desc);
    }
    item.append(iconWrap, body);
    els.checksList.appendChild(item);
  }
}

function renderResultPanel() {
  if (!els.resultPanel) return;
  els.resultPanel.hidden = false;
  const summary = state.summary && typeof state.summary === "object" ? state.summary : {};
  renderSummaryMetrics(summary);
  renderChecks(summary);

  const runId = state.runId;
  if (runId) {
    if (els.resultSub) els.resultSub.textContent = `运行已归档：${runId}`;
    if (els.resultLink) {
      els.resultLink.href = `/results/${encodeURIComponent(runId)}`;
      els.resultLink.hidden = false;
    }
    if (els.downloadLinks) {
      els.downloadLinks.hidden = false;
      els.downloadLinks.querySelectorAll("[data-download]").forEach((link) => {
        const name = link.dataset.download;
        if (!name) return;
        link.href = `/api/runs/${encodeURIComponent(runId)}/download/${encodeURIComponent(name)}`;
      });
    }
    if (els.resultNote) els.resultNote.textContent = "归档文件可复现本次运行";
  } else {
    if (els.resultSub) els.resultSub.textContent = "模拟已结束，等待结果归档完成。";
    if (els.resultLink) els.resultLink.hidden = true;
    if (els.downloadLinks) els.downloadLinks.hidden = true;
    if (els.resultNote) els.resultNote.textContent = "未生成 run_id";
  }
}

function handleTerminal(status) {
  const key = `${state.sessionId}:${status}:${state.runId || ""}:${state.step}`;
  if (state.terminalHandled === key) return;
  state.terminalHandled = key;
  if (status === "finished") {
    hideErrorBanner();
    renderResultPanel();
    updateProgress(state.step, state.totalSteps);
    showToast("模拟运行完成，结果已归档。", { type: "success", duration: 3600 });
  } else if (status === "error") {
    hideResultPanel();
    const message = state.error ? `模拟运行出错：${state.error}` : "模拟运行出错";
    showErrorBanner(message);
    showToast(message, { type: "error", duration: 5200 });
  } else if (status === "cancelled") {
    hideResultPanel();
    showToast("已停止当前运行。", { type: "info", duration: 2800 });
  }
}

/* ---------------- Polling ---------------- */

function pollRunningDelay() {
  const fps = clamp(normalizeDemoFps(state.demoFps, 10), MIN_DEMO_FPS, MAX_DEMO_FPS);
  return clamp(Math.round(1000 / (fps * 1.8)), 35, 140);
}

function computeNextDelay() {
  if (state.destroyed) return null;
  if (state.status === "running") {
    return document.hidden ? POLL_HIDDEN_MS : pollRunningDelay();
  }
  if (state.status === "paused") {
    return document.hidden ? 700 : POLL_PAUSED_MS;
  }
  return null;
}

function requestPoll(delay = 0) {
  if (state.destroyed || !state.sessionId) return;
  if (state.polling) {
    state.pollAgain = true;
    return;
  }
  if (state.pollTimer) clearTimeout(state.pollTimer);
  state.pollTimer = setTimeout(() => {
    state.pollTimer = 0;
    pollOnce();
  }, Math.max(0, delay));
}

async function pollOnce() {
  if (state.destroyed || state.polling || !state.sessionId) return;
  state.polling = true;
  const sid = state.sessionId;
  const epoch = state.epoch;
  let nextDelay = null;
  let stale = false;
  let sessionLost = false;
  try {
    const url = `/api/sessions/${encodeURIComponent(sid)}/state?since_sample=${state.samplesCount}&since_log=${state.logsCount}`;
    const payload = await apiFetchJson(url);
    if (state.destroyed) {
      nextDelay = null;
    } else if (sid !== state.sessionId || epoch !== state.epoch) {
      stale = true;
    } else {
      if (state.pollErrorShown && !state.error) {
        state.pollErrorShown = false;
        hideErrorBanner();
      }
      applyState(payload);
      nextDelay = computeNextDelay();
    }
  } catch (err) {
    if (!state.destroyed) {
      if (sid !== state.sessionId || epoch !== state.epoch) {
        stale = true;
      } else if (isSessionNotFound(err)) {
        sessionLost = true;
      } else {
        state.pollErrorShown = true;
        const message = err && err.message ? err.message : String(err);
        showErrorBanner(`状态轮询失败：${message}`);
        nextDelay = POLL_ERROR_MS;
      }
    }
  } finally {
    state.polling = false;
  }
  if (state.destroyed) return;
  if (stale) {
    // The in-flight poll belonged to an older session/client epoch. Process a
    // deferred poll request that arrived while this request was pending.
    if (state.pollAgain) {
      state.pollAgain = false;
      if (state.sessionId) requestPoll(0);
    }
    return;
  }
  if (sessionLost) {
    state.pollAgain = false;
    await recoverLostSession("");
    return;
  }
  const again = state.pollAgain;
  state.pollAgain = false;
  if (again) requestPoll(0);
  else if (nextDelay !== null) requestPoll(nextDelay);
}

function isSessionNotFound(err) {
  return !!(err && err.status === 404);
}

function syncAfterServerEpochChange(incomingEpoch) {
  const baseline = state.baseline;
  const totalSteps = state.totalSteps;
  resetSessionState();
  state.serverEpoch = incomingEpoch;
  state.totalSteps = totalSteps;
  state.baseline = baseline;
  state.dirty = false;
  state.status = "ready";
  resetClientView();
  renderStagePlaceholders();
  updateStatusUi("ready");
  updateProgress(0, state.totalSteps);
  updateSessionNote();
  refreshControls();
  refreshQuickFrameInfo();
  showToast("会话已在服务端重置，正在同步最新状态…", { type: "info", duration: 2800 });
  requestPoll(0);
  maybeReassertFpsAfterReset();
}

function recoverLostSession(action = "") {
  if (state.recoveryPromise) return state.recoveryPromise;
  state.recoveryPromise = doRecoverLostSession(action).finally(() => {
    state.recoveryPromise = null;
    state.recovering = false;
    updateSessionNote();
    refreshControls();
  });
  return state.recoveryPromise;
}

async function doRecoverLostSession(action) {
  state.recovering = true;
  const hadSession = !!state.sessionId;
  if (state.pollTimer) {
    clearTimeout(state.pollTimer);
    state.pollTimer = 0;
  }
  state.pollAgain = false;
  state.sessionId = null;
  state.busy = false;
  state.creating = false;
  state.pollErrorShown = false;
  const baseline = state.baseline;
  resetSessionState();
  state.baseline = baseline;
  state.dirty = false;
  hideErrorBanner();
  updateStatusUi("ready");
  updateProgress(0, state.totalSteps || state.runDefaults.steps);
  resetClientView();
  renderStagePlaceholders();
  updateSessionNote();
  refreshControls();
  if (hadSession) {
    showToast(
      action === "reset"
        ? "旧会话已失效，正在重建会话…"
        : "实验会话已过期或失效，正在自动重建…",
      { type: "info", duration: 3200 }
    );
  }
  const created = await createSession();
  if (!created) return false;
  if (action === "start" || action === "step") {
    return controlAction(action, { _retry: true });
  }
  if (action && action !== "reset") {
    showToast("会话已重建为就绪状态。", { type: "info", duration: 2600 });
  }
  return true;
}

function applyState(payload) {
  if (!payload || typeof payload !== "object") return;
  const incomingEpoch = toFiniteNumber(payload.epoch);
  if (incomingEpoch !== null) {
    if (state.serverEpoch !== null && incomingEpoch !== state.serverEpoch) {
      state.serverEpoch = incomingEpoch;
      syncAfterServerEpochChange(incomingEpoch);
      return;
    }
    state.serverEpoch = incomingEpoch;
  }
  const prevStatus = state.status;
  state.status = String(payload.status || state.status || "ready");
  const step = toFiniteNumber(payload.step);
  if (step !== null) state.step = Math.max(0, Math.round(step));
  const totalSteps = toFiniteNumber(payload.total_steps);
  if (totalSteps !== null) state.totalSteps = Math.max(0, Math.round(totalSteps));
  const frameCount = toFiniteNumber(payload.frame_count);
  if (frameCount !== null) state.frameCount = Math.max(0, Math.round(frameCount));
  const payloadStride = toFiniteNumber(payload.frame_stride);
  if (payloadStride !== null && payloadStride >= 1) state.frameStride = Math.round(payloadStride);
  const payloadTotalFrames = toFiniteNumber(payload.total_frames);
  if (payloadTotalFrames !== null && payloadTotalFrames >= 1) {
    state.totalFrames = Math.round(payloadTotalFrames);
  } else if (state.totalSteps > 0) {
    state.totalFrames = computeTotalFrames(state.totalSteps, state.frameStride);
  }
  let adoptedFps = null;
  const payloadFps = toFiniteNumber(payload.demo_fps);
  if (
    payloadFps !== null &&
    payloadFps >= MIN_DEMO_FPS &&
    payloadFps <= MAX_DEMO_FPS &&
    !state.fpsTouched &&
    !state.fpsSyncing &&
    !state.fpsTimer &&
    !state.fpsNeedsSync
  ) {
    const roundedFps = Math.round(payloadFps);
    if (roundedFps !== state.demoFps || roundedFps !== state.fpsLastAccepted) {
      state.demoFps = roundedFps;
      state.fpsLastAccepted = roundedFps;
      state.fpsSynced = roundedFps;
      adoptedFps = roundedFps;
    }
  }

  if (payload.error) state.error = String(payload.error);

  if (Array.isArray(payload.logs) && payload.logs.length) {
    for (const entry of payload.logs) {
      if (entry && typeof entry === "object") state.logs.push(entry);
    }
    if (state.logs.length > 140) state.logs.splice(0, state.logs.length - 140);
    state.logsCount += payload.logs.length;
    appendLogEntries(payload.logs);
  }

  if (Array.isArray(payload.samples) && payload.samples.length) {
    const samples = payload.samples.filter((s) => s && typeof s === "object");
    if (samples.length) {
      state.samplesCount += payload.samples.length;
      const board = ensureChartBoard(samples);
      if (board) board.appendSamples(samples);
      const last = samples[samples.length - 1];
      state.lastSample = last;
      updateStats(last);
      const stepNum = toFiniteNumber(last.step);
      if (stepNum !== null && state.step < stepNum) state.step = Math.round(stepNum);
    }
  }

  if (Array.isArray(payload.stage_trace)) {
    if (payload.stage_trace.length) {
      const key = JSON.stringify(payload.stage_trace);
      if (key !== state.stageTraceKey) {
        state.stageTraceKey = key;
        state.stageTrace = payload.stage_trace;
        renderStageTrace();
      }
    } else if (state.stageTrace.length) {
      state.stageTrace = [];
      state.stageTraceKey = "";
      renderStageTrace();
    }
  }

  if (payload.summary && typeof payload.summary === "object") state.summary = payload.summary;
  if (payload.run_id) state.runId = String(payload.run_id);

  if (adoptedFps !== null) applyDemoFpsUi(adoptedFps, { userInitiated: false });

  const fiRaw = toFiniteNumber(payload.frame_index);
  const fi = fiRaw !== null && fiRaw >= 0 ? Math.round(fiRaw) : null;

  updateStatusUi(state.status);
  updateProgress(state.step, state.totalSteps, fi !== null ? fi : state.frameIndex);
  refreshQuickFrameInfo();
  updateSessionNote();
  refreshControls();

  if (prevStatus !== state.status && state.status === "running") {
    hideErrorBanner();
    state.terminalHandled = "";
    if (els.resultPanel) els.resultPanel.hidden = true;
  }

  if (frameCount !== null && frameCount > 0 && fi !== null) {
    if (fi !== state.frameIndex || state.frameKey === "") {
      requestFrame(fi, frameCount);
    }
  }
  updateFrameLabel(fi !== null ? fi : state.frameIndex);
  updateChartsFrameSummary();
  updateSessionNote();

  if (["finished", "error", "cancelled"].includes(state.status)) {
    handleTerminal(state.status);
  }
}

/* ---------------- Session lifecycle ---------------- */

function resetClientView() {
  if (chartBoard) chartBoard.clear();
  state.logs = [];
  state.logsCount = 0;
  state.samplesCount = 0;
  renderLogs();
  state.stageTrace = [];
  state.stageTraceKey = "";
  renderStageTrace();
  hideResultPanel();
  hideErrorBanner();
  setStatsEmpty();
  updateFrameLabel(-1);
  updateChartsFrameSummary();
  if (els.viewerBadge) els.viewerBadge.textContent = "等待初始帧";
}

function resetSessionState() {
  state.epoch += 1;
  state.serverEpoch = null;
  state.pollErrorShown = false;
  state.samplesCount = 0;
  state.logsCount = 0;
  state.logs = [];
  state.stageTrace = [];
  state.stageTraceKey = "";
  state.summary = null;
  state.runId = null;
  state.error = null;
  state.lastSample = null;
  state.step = 0;
  state.frameIndex = -1;
  state.frameCount = 0;
  state.frameKey = "";
  state.frameReqSeq += 1;
  state.terminalHandled = "";
  state.status = "ready";
}

function releaseSession(sid) {
  if (!sid) return;
  try {
    fetch(`/api/sessions/${encodeURIComponent(sid)}/close`, {
      method: "POST",
      keepalive: true,
    }).catch(() => {
      /* close endpoint is optional; ignore 404/network errors */
    });
  } catch (err) {
    /* ignore */
  }
}

async function createSession() {
  if (state.creating || state.busy) return false;
  const settings = collectRunSettings(true);
  if (!settings) return false;
  if (!state.scenarioId) {
    handleError("初始化失败", new Error("缺少 scenario id"));
    return false;
  }
  const parameters = collectParameters();
  const oldSessionId = state.sessionId;
  const sentFps = state.demoFps;
  if (state.fpsTimer) {
    clearTimeout(state.fpsTimer);
    state.fpsTimer = 0;
  }
  state.creating = true;
  state.createFailed = false;
  updateSessionNote();
  refreshControls();
  try {
    const res = await apiPostJson("/api/sessions", {
      scenario_id: state.scenarioId,
      parameters,
      steps: settings.steps,
      seed: settings.seed,
      dt: settings.dt,
      frame_stride: settings.frameStride,
      demo_fps: sentFps,
    });
    if (!res || !res.session_id) throw new Error("服务器未返回 session_id");
    state.sessionId = String(res.session_id);
    state.createFailed = false;
    if (oldSessionId && oldSessionId !== state.sessionId) releaseSession(oldSessionId);
    const total = toFiniteNumber(res.total_steps);
    state.totalSteps = total !== null ? Math.round(total) : settings.steps;
    const resStride = toFiniteNumber(res.frame_stride);
    if (resStride !== null && resStride >= 1) state.frameStride = Math.round(resStride);
    const resTotalFrames = toFiniteNumber(res.total_frames);
    state.totalFrames = resTotalFrames !== null && resTotalFrames >= 1
      ? Math.round(resTotalFrames)
      : computeTotalFrames(state.totalSteps, state.frameStride);
    const resFpsRaw = toFiniteNumber(res.demo_fps);
    const resFps = resFpsRaw !== null && resFpsRaw >= MIN_DEMO_FPS && resFpsRaw <= MAX_DEMO_FPS ? Math.round(resFpsRaw) : null;
    if (state.demoFps === sentFps) {
      state.fpsTouched = false;
      state.demoFps = resFps !== null ? resFps : sentFps;
      state.fpsLastAccepted = state.demoFps;
      state.fpsSynced = state.demoFps;
    } else {
      state.fpsLastAccepted = resFps !== null ? resFps : sentFps;
      state.fpsSynced = state.fpsLastAccepted;
    }
    state.baseline = {
      parameters: { ...parameters },
      steps: settings.steps,
      seed: settings.seed,
      dt: settings.dt,
      frameStride: settings.frameStride,
    };
    resetSessionState();
    state.dirty = false;
    updateStatusUi("ready");
    updateProgress(0, state.totalSteps);
    resetClientView();
    renderStagePlaceholders();
    refreshQuickFrameInfo();
    applyDemoFpsUi(state.demoFps, { userInitiated: false });
    if (state.demoFps !== state.fpsLastAccepted) {
      state.fpsNeedsSync = true;
      scheduleFpsSync();
    }
    updateSessionNote();
    refreshControls();
    requestPoll(0);
    return true;
  } catch (err) {
    state.createFailed = !state.sessionId;
    handleError("创建会话失败", err);
    return false;
  } finally {
    state.creating = false;
    updateSessionNote();
    refreshControls();
  }
}

async function controlAction(action, options = {}) {
  if (!state.sessionId) {
    showToast("尚未创建会话，请稍候重试。", { type: "error" });
    return false;
  }
  if (state.busy) return false;
  state.busy = true;
  refreshControls();
  try {
    await apiPostJson(`/api/sessions/${encodeURIComponent(state.sessionId)}/control`, { action });
    if (typeof options.onSuccess === "function") options.onSuccess();
    if (action === "start") {
      hideErrorBanner();
      state.status = "running";
      state.terminalHandled = "";
    } else if (action === "pause" || action === "step") {
      state.status = "paused";
    } else if (action === "resume") {
      state.status = "running";
    } else if (action === "stop") {
      state.status = "cancelled";
    } else if (action === "reset") {
      state.status = "ready";
    }
    updateStatusUi(state.status);
    updateProgress(state.step, state.totalSteps);
    updateSessionNote();
    state.busy = false;
    refreshControls();
    requestPoll(0);
    return true;
  } catch (err) {
    state.busy = false;
    if (isSessionNotFound(err) && !options._retry) {
      refreshControls();
      return recoverLostSession(action);
    }
    handleError(`操作「${ACTION_LABELS[action] || action}」失败`, err);
    refreshControls();
    return false;
  }
}

async function handleStart() {
  if (state.busy || state.creating) return;
  if (state.status === "running") return;
  const settings = collectRunSettings(true);
  if (!settings) return;
  const terminal = ["finished", "cancelled", "error"].includes(state.status);
  const needsNew = !state.sessionId || isDirty() || terminal;
  if (needsNew) {
    const ok = await createSession();
    if (!ok) return;
  }
  await controlAction("start");
}

function handlePause() {
  if (state.status !== "running") return;
  controlAction("pause");
}

function handleResume() {
  if (state.status !== "paused") return;
  if (isDirty()) {
    showToast("参数已修改：请点击「重新开始」按新配置重建会话，或「重置」应用当前配置。", {
      type: "info",
      duration: 3600,
    });
    return;
  }
  controlAction("resume");
}

function handlePrimaryAction() {
  if (state.busy || state.creating || state.recovering) return;
  if (state.status === "running") {
    handlePause();
    return;
  }
  if (state.status === "paused" && !state.dirty) {
    handleResume();
    return;
  }
  handleStart();
}

function handleStep() {
  if (!(state.status === "ready" || state.status === "paused")) return;
  if (isDirty()) {
    showToast("参数已修改：请点击运行主按钮或「重置」按新配置重建会话。", { type: "info", duration: 3400 });
    return;
  }
  controlAction("step");
}

async function handleReset() {
  if (state.busy || state.creating) return;
  const cleanSession =
    state.sessionId && !isDirty() && ["ready", "paused", "running"].includes(state.status);
  if (!cleanSession) {
    const ok = await createSession();
    if (ok) showToast("已按当前配置重置会话到初始状态。", { type: "info", duration: 2800 });
    return;
  }
  await controlAction("reset", {
    onSuccess() {
      resetSessionStateKeepBaseline();
      resetClientView();
      renderStagePlaceholders();
      updateStatusUi("ready");
      updateProgress(0, state.totalSteps);
      updateSessionNote();
      refreshQuickFrameInfo();
      maybeReassertFpsAfterReset();
      showToast("会话已重置到初始状态。", { type: "info", duration: 2600 });
    },
  });
}

function resetSessionStateKeepBaseline() {
  const baseline = state.baseline;
  resetSessionState();
  state.baseline = baseline;
  state.dirty = false;
}

function bindEvents() {
  if (els.btnPrimary) els.btnPrimary.addEventListener("click", handlePrimaryAction);
  if (els.btnStep) els.btnStep.addEventListener("click", handleStep);
  if (els.btnReset) els.btnReset.addEventListener("click", handleReset);
  if (els.btnParamReset) els.btnParamReset.addEventListener("click", resetParamsToDefaults);
  if (els.errorBannerClose) {
    els.errorBannerClose.addEventListener("click", () => hideErrorBanner());
  }
  document.addEventListener("visibilitychange", () => {
    if (!state.destroyed && !document.hidden && ["running", "paused"].includes(state.status)) {
      requestPoll(0);
    }
  });
  window.addEventListener("pagehide", (event) => {
    if (event.persisted) return;
    releaseSession(state.sessionId);
    state.destroyed = true;
    if (state.pollTimer) {
      clearTimeout(state.pollTimer);
      state.pollTimer = 0;
    }
    if (state.fpsTimer) {
      clearTimeout(state.fpsTimer);
      state.fpsTimer = 0;
    }
    if (chartBoard) {
      chartBoard.destroy();
      chartBoard = null;
    }
  });
  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    if (chartBoard) chartBoard.resize();
    if (viewer) viewer.handleResize();
    if (state.sessionId && ["running", "paused"].includes(state.status)) requestPoll(0);
  });
}

/* ---------------- Boot ---------------- */

let scenario = {};
let lesson = {};

function initFromPageData() {
  const script = document.getElementById("page-data");
  if (!script) throw new Error("页面缺少 page-data 数据");
  let data;
  try {
    data = JSON.parse(script.textContent || "{}");
  } catch (err) {
    throw new Error("page-data JSON 解析失败");
  }
  lesson = data.lesson && typeof data.lesson === "object" ? data.lesson : {};
  scenario = data.scenario && typeof data.scenario === "object" ? data.scenario : {};
  state.scenarioId = String(scenario.id || lesson.scenario_id || lesson.id || "");
  state.observables = Array.isArray(scenario.observables) ? scenario.observables : [];
  state.runCfg = scenario.run && typeof scenario.run === "object" ? scenario.run : {};
  const run = state.runCfg;
  const strideRaw = run.frame_stride !== undefined && run.frame_stride !== null ? run.frame_stride : run.sample_stride;
  const strideVal = toFiniteNumber(strideRaw);
  if (strideVal !== null && strideVal >= 1) state.frameStride = Math.round(strideVal);
  const demoFps = normalizeDemoFps(run.demo_fps, 10);
  state.demoFps = demoFps;
  state.fpsLastAccepted = demoFps;
  state.fpsSynced = demoFps;
  const stepsVal = toFiniteNumber(run.steps);
  state.totalFrames = computeTotalFrames(stepsVal !== null ? stepsVal : 1000, state.frameStride);
}

async function boot() {
  try {
    collectEls();
    if (!els.paramForm && !els.chartsArea) return;
    initFromPageData();
    initStats();
    initParamForm();
    initRunSettings();
    initConfigPanel();
    initViewer();
    initViewerLayoutObserver();
    initCharts();
    bindEvents();
    renderStagePlaceholders();
    renderLogs();
    updateStatusUi("ready");
    updateProgress(0, state.runDefaults.steps);
    refreshControls();
    updateSessionNote();
    const ok = await createSession();
    if (ok) {
      updateDirtyState();
    }
  } catch (err) {
    console.error("[lesson] boot failed", err);
    handleError("页面初始化失败", err);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
