/* DuIvyEngine — results page: run data, charts, Mol* frame playback. */

import {
  apiFetchJson,
  apiFetchText,
  clamp,
  createSvgIcon,
  formatNumber,
  sanitizeText,
  showToast,
  toFiniteNumber,
  xLabelForSamples,
  xValueOfSample,
} from "./app.js?v=3";
import { createChartBoard } from "./charts.js?v=3";
import { StructureViewer, countPdbAtoms } from "./viewer.js?v=3";

const PLAY_INTERVAL_MS = 160;
const FRAME_DEBOUNCE_MS = 35;
const FRAME_CACHE_LIMIT = 16;
const MAX_FRAMES = 100000;

const SUMMARY_FIELDS = [
  ["energy_initial", "初始总能量", "kJ/mol", 2],
  ["energy_final", "末态总能量", "kJ/mol", 2],
  ["energy_drift_percent", "能量漂移", "%", 3],
  ["temperature_mean", "平均温度", "K", 2],
  ["temperature_final", "末态温度", "K", 2],
  ["box_initial", "初始盒长", "nm", 4],
  ["box_final", "末态盒长", "nm", 4],
];

const state = {
  runId: "",
  ensemble: "",
  samples: [],
  nFrames: 0,
  viewerFrame: -1,
  viewerKey: "",
  viewerError: "",
  viewerInitPromise: null,
  frameSeq: 0,
  frameCache: new Map(),
  current: 0,
  playing: false,
  playToken: 0,
  playTimer: 0,
  loadTimer: 0,
  chartBoard: null,
};

let viewer = null;
let els = {};

function byId(id) {
  return document.getElementById(id);
}

function collectEls() {
  els = {
    root: byId("resultsRoot"),
    loading: byId("resultsLoading"),
    error: byId("resultsError"),
    errorText: byId("resultsErrorText"),
    retry: byId("btnResultsRetry"),
    layout: byId("resultsLayout"),
    summaryMetrics: byId("summaryMetrics"),
    checksList: byId("checksList"),
    heroChecksChip: byId("heroChecksChip"),
    heroChecksText: byId("heroChecksText"),
    chartsArea: byId("chartsArea"),
    viewerBadge: byId("viewerRunBadge"),
    viewerEmpty: byId("viewerEmpty"),
    viewerEmptyText: byId("viewerEmptyText"),
    viewerRetry: byId("viewerRetry"),
    viewerLoading: byId("viewerLoading"),
    btnResetView: byId("btnResetView"),
    btnPlay: byId("btnPlay"),
    btnPrev: byId("btnPrevFrame"),
    btnNext: byId("btnNextFrame"),
    frameSlider: byId("frameSlider"),
    frameLabel: byId("frameLabel"),
  };
}

/* ---------------- Data extraction ---------------- */

function looksLikeSample(obj) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return false;
  return "energy" in obj || "structure" in obj || "step" in obj || "time" in obj || "temperature" in obj;
}

function looksLikeMeta(obj) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) return false;
  return ("key" in obj || "label" in obj) && !looksLikeSample(obj);
}

function extractPayload(data) {
  const payload = data && typeof data === "object" ? data : {};
  const run = payload.run && typeof payload.run === "object" ? payload.run : {};
  let samples = [];
  let metaInput = [];

  const raw = payload.observables;
  if (Array.isArray(raw)) {
    if (raw.length && looksLikeSample(raw[0])) samples = raw;
    else if (raw.length && looksLikeMeta(raw[0])) metaInput = raw;
  } else if (raw && typeof raw === "object") {
    for (const key of ["samples", "observables", "data", "records"]) {
      const nested = raw[key];
      if (Array.isArray(nested) && nested.length) {
        if (looksLikeSample(nested[0])) {
          samples = nested;
          break;
        }
        if (!metaInput.length && looksLikeMeta(nested[0])) metaInput = nested;
      }
    }
  }
  if (!samples.length && Array.isArray(payload.samples)) samples = payload.samples;
  if (!samples.length && Array.isArray(run.samples)) samples = run.samples;
  samples = samples.filter((s) => s && typeof s === "object" && !Array.isArray(s));

  const metaCandidates = [
    payload.observables_meta,
    run.observables_meta,
    run.observables,
    run.scenario && typeof run.scenario === "object" && !Array.isArray(run.scenario)
      ? run.scenario.observables
      : null,
  ];
  if (!metaInput.length) {
    for (const candidate of metaCandidates) {
      if (Array.isArray(candidate) && candidate.length && looksLikeMeta(candidate[0])) {
        metaInput = candidate;
        break;
      }
    }
  }

  const rawFrames = toFiniteNumber(payload.n_frames);
  const runFrames = toFiniteNumber(run.n_frames);
  let nFrames = rawFrames !== null ? Math.round(rawFrames) : runFrames !== null ? Math.round(runFrames) : 0;
  let framesClamped = false;
  if (!Number.isFinite(nFrames) || nFrames < 0) nFrames = 0;
  if (nFrames === 0 && samples.length > 0) nFrames = Math.min(samples.length, MAX_FRAMES);
  if (nFrames > MAX_FRAMES) {
    nFrames = MAX_FRAMES;
    framesClamped = true;
  }
  return { run, samples, metaInput, nFrames, framesClamped };
}

function ensembleOf(run, data) {
  let ens = "";
  if (run && typeof run.ensemble === "string") ens = run.ensemble;
  if (!ens && run && typeof run.scenario === "object" && run.scenario) {
    if (typeof run.scenario.ensemble === "string") ens = run.scenario.ensemble;
    else if (run.scenario.run && typeof run.scenario.run.ensemble === "string") ens = run.scenario.run.ensemble;
  }
  if (!ens && data && typeof data === "object" && typeof data.ensemble === "string") ens = data.ensemble;
  return sanitizeText(ens, 24).toUpperCase();
}

function driftLabel(ensemble) {
  const ens = String(ensemble || "").toUpperCase();
  return ens && !ens.startsWith("NVE") ? "能量变化（开放系综）" : "能量漂移";
}

/* ---------------- Summary / checks ---------------- */

function extractChecks(run, summary) {
  if (summary && Array.isArray(summary.checks)) return summary.checks;
  if (run && Array.isArray(run.checks)) return run.checks;
  return [];
}

function renderSummaryMetrics(summary, ensemble) {
  const container = els.summaryMetrics;
  if (!container) return;
  container.innerHTML = "";
  const data = summary && typeof summary === "object" && !Array.isArray(summary) ? summary : {};
  // Curated allow-list only; raw internal summary keys (energy_scale,
  // total_steps, completed_steps, ensemble, …) must never reach the UI.
  const ignoredInternalKeys = new Set(["checks", "total_steps", "completed_steps", "energy_scale", "ensemble"]);
  let count = 0;

  const appendMetric = (label, valueText, unit) => {
    const item = document.createElement("div");
    item.className = "summary-metric";
    const labelEl = document.createElement("span");
    labelEl.className = "summary-metric-label";
    labelEl.textContent = sanitizeText(label, 40);
    const valueEl = document.createElement("span");
    valueEl.className = "summary-metric-value";
    valueEl.textContent = valueText;
    if (unit) {
      const small = document.createElement("small");
      small.textContent = unit;
      valueEl.appendChild(small);
    }
    item.append(labelEl, valueEl);
    container.appendChild(item);
  };

  for (const [key, label, unit, digits] of SUMMARY_FIELDS) {
    if (ignoredInternalKeys.has(key)) continue;
    const value = toFiniteNumber(data[key]);
    if (value === null) continue;
    appendMetric(key === "energy_drift_percent" ? driftLabel(ensemble) : label, formatNumber(value, { digits }), unit);
    count += 1;
  }
  if (!count) {
    const note = document.createElement("p");
    note.className = "muted-note";
    note.textContent = "该运行未包含汇总指标。";
    container.appendChild(note);
  }
}

function renderChecks(checks) {
  const container = els.checksList;
  if (!container) return;
  container.innerHTML = "";
  const list = Array.isArray(checks) ? checks : [];
  const valid = list.filter((check) => check && typeof check === "object" && !Array.isArray(check));
  if (!valid.length) {
    const note = document.createElement("p");
    note.className = "muted-note";
    note.textContent = "该运行未定义自检项。";
    container.appendChild(note);
    return;
  }
  for (const check of valid.slice(0, 50)) {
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
    container.appendChild(item);
  }
}

function updateHeroChecks(checks) {
  const chip = els.heroChecksChip;
  if (!chip) return;
  const valid = (Array.isArray(checks) ? checks : []).filter(
    (check) => check && typeof check === "object" && !Array.isArray(check)
  );
  if (!valid.length) {
    chip.hidden = true;
    return;
  }
  const passed = valid.filter((check) => !!check.passed).length;
  chip.hidden = false;
  chip.classList.toggle("ok", passed === valid.length);
  chip.classList.toggle("warn", passed !== valid.length);
  if (els.heroChecksText) els.heroChecksText.textContent = `自检 ${passed}/${valid.length}`;
}

/* ---------------- Viewer ---------------- */

function showViewerEmpty(text, isError, showRetry = true) {
  const overlay = els.viewerEmpty;
  if (!overlay) return;
  overlay.hidden = false;
  overlay.setAttribute("aria-hidden", "false");
  overlay.classList.remove("is-hidden");
  overlay.classList.toggle("is-error", !!isError);
  if (els.viewerEmptyText) els.viewerEmptyText.textContent = text || "";
  const sub = overlay.querySelector(".viewer-empty-sub");
  if (sub) {
    sub.textContent = isError ? "请检查浏览器 WebGL 与硬件加速设置（edge://gpu）后重试" : "首次加载 Mol* 引擎可能需要一点时间";
  }
  if (els.viewerRetry) els.viewerRetry.hidden = !(isError && showRetry);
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
  if (!els.viewerLoading) return;
  els.viewerLoading.hidden = !loading;
  els.viewerLoading.setAttribute("aria-hidden", loading ? "false" : "true");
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
  if (state.viewerInitPromise) return state.viewerInitPromise;
  const inst = createViewerInstance();
  if (!inst) return Promise.resolve(false);
  state.viewerInitPromise = inst
    .init()
    .then(() => {
      state.viewerError = "";
      return true;
    })
    .catch((err) => {
      const message = err && err.message ? err.message : String(err);
      state.viewerError = message || "3D 视图初始化失败";
      showViewerEmpty(state.viewerError, true, true);
      return false;
    })
    .finally(() => {
      state.viewerInitPromise = null;
    });
  return state.viewerInitPromise;
}

function retryViewer() {
  if (!state.nFrames) return;
  state.viewerError = "";
  showViewerEmpty("正在重试加载 3D 视图…", false, false);
  startViewerInit().then((ok) => {
    if (!ok) return;
    state.viewerKey = "";
    state.frameSeq += 1;
    loadFrame(state.current);
  });
}

function initViewerControls() {
  if (els.viewerRetry) {
    els.viewerRetry.addEventListener("click", retryViewer);
  }
  if (els.btnResetView) {
    els.btnResetView.addEventListener("click", () => {
      if (state.viewerError) {
        retryViewer();
        return;
      }
      if (!viewer || !viewer.hasContent) {
        if (state.nFrames > 0) {
          state.viewerKey = "";
          loadFrame(state.current);
        } else {
          showToast("该运行没有可回放的轨迹帧。", { type: "info", duration: 2400 });
        }
        return;
      }
      viewer.resetView();
    });
  }
}

/* ---------------- Playback ---------------- */

function updateFrameUi(index) {
  const total = state.nFrames;
  const safeIndex = total > 0 ? clamp(index, 0, total - 1) : 0;
  if (els.frameSlider) {
    if (els.frameSlider.max !== String(Math.max(0, total - 1))) {
      els.frameSlider.max = String(Math.max(0, total - 1));
    }
    els.frameSlider.value = String(safeIndex);
    els.frameSlider.disabled = total <= 1;
    const pct = total > 1 ? (safeIndex / (total - 1)) * 100 : 0;
    els.frameSlider.style.setProperty("--fill", `${pct.toFixed(2)}%`);
  }
  if (els.frameLabel) {
    els.frameLabel.textContent = total > 0 ? `帧 ${safeIndex + 1} / ${total}` : "帧 — / —";
  }
  if (els.btnPrev) els.btnPrev.disabled = total <= 1;
  if (els.btnNext) els.btnNext.disabled = total <= 1;
  if (els.btnPlay) els.btnPlay.disabled = total <= 1;
}

function cursorForFrame(index) {
  if (!state.samples.length) return null;
  if (state.nFrames <= 1) return xValueOfSample(state.samples[0]);
  if (state.samples.length === state.nFrames) {
    const safeIndex = clamp(Math.trunc(index), 0, state.samples.length - 1);
    const exact = xValueOfSample(state.samples[safeIndex]);
    if (Number.isFinite(exact)) return exact;
  }
  const firstX = xValueOfSample(state.samples[0]);
  const lastX = xValueOfSample(state.samples[state.samples.length - 1]);
  if (!(Number.isFinite(firstX) && Number.isFinite(lastX))) return null;
  if (Math.abs(lastX - firstX) < 1e-12) return firstX;
  const frac = clamp(index / (state.nFrames - 1), 0, 1);
  return firstX + (lastX - firstX) * frac;
}

function cacheGetFrame(index) {
  if (!state.frameCache.has(index)) return undefined;
  const text = state.frameCache.get(index);
  state.frameCache.delete(index);
  state.frameCache.set(index, text);
  return text;
}

function cacheSetFrame(index, text) {
  if (state.frameCache.has(index)) state.frameCache.delete(index);
  state.frameCache.set(index, text);
  while (state.frameCache.size > FRAME_CACHE_LIMIT) {
    const oldest = state.frameCache.keys().next().value;
    state.frameCache.delete(oldest);
  }
}

async function fetchFrameText(index) {
  const cached = cacheGetFrame(index);
  if (cached !== undefined) return cached;
  const text = await apiFetchText(`/api/runs/${encodeURIComponent(state.runId)}/frame/${index}`);
  cacheSetFrame(index, text);
  return text;
}

function loadFrame(index) {
  if (!state.nFrames || !viewer || state.viewerError) return Promise.resolve(false);
  const safeIndex = clamp(Math.trunc(index), 0, state.nFrames - 1);
  const key = `${state.runId}:${safeIndex}`;
  if (state.viewerFrame === safeIndex && state.viewerKey === key) return Promise.resolve(true);
  state.viewerKey = key;
  const seq = ++state.frameSeq;
  if (!viewer.hasContent) showViewerEmpty("正在加载轨迹帧…", false, false);
  const sid = state.runId;
  return fetchFrameText(safeIndex)
    .then(async (pdb) => {
      if (seq !== state.frameSeq || sid !== state.runId) return false;
      await viewer.loadPdb(pdb, { frameIndex: safeIndex });
      if (seq !== state.frameSeq || sid !== state.runId) return false;
      state.viewerFrame = safeIndex;
      hideViewerEmpty();
      const atoms = countPdbAtoms(pdb);
      if (els.viewerBadge) {
        els.viewerBadge.textContent =
          atoms > 0
            ? `${atoms} 原子 · 帧 ${safeIndex + 1} / ${state.nFrames}`
            : `帧 ${safeIndex + 1} / ${state.nFrames}`;
      }
      return true;
    })
    .catch((err) => {
      if (seq !== state.frameSeq || sid !== state.runId) return false;
      state.viewerKey = "";
      const message = err && err.message ? err.message : String(err);
      if (!viewer.hasContent) showViewerEmpty(`轨迹帧加载失败：${message}`, true, true);
      else showToast(`帧 ${safeIndex + 1} 加载失败：${message}`, { type: "error", duration: 3800 });
      return false;
    });
}

function setFrame(index, options = {}) {
  if (!state.nFrames) return Promise.resolve(false);
  const safeIndex = clamp(Math.trunc(index), 0, state.nFrames - 1);
  state.current = safeIndex;
  updateFrameUi(safeIndex);
  if (state.chartBoard) state.chartBoard.setCursor(cursorForFrame(safeIndex));
  if (options.load === false) return Promise.resolve(false);
  if (options.debounce) {
    if (state.loadTimer) clearTimeout(state.loadTimer);
    state.loadTimer = setTimeout(() => {
      state.loadTimer = 0;
      loadFrame(state.current);
    }, FRAME_DEBOUNCE_MS);
    return Promise.resolve(false);
  }
  if (state.loadTimer) {
    clearTimeout(state.loadTimer);
    state.loadTimer = 0;
  }
  return loadFrame(safeIndex);
}

function stopPlayback() {
  state.playing = false;
  state.playToken += 1;
  if (state.playTimer) {
    clearTimeout(state.playTimer);
    state.playTimer = 0;
  }
  if (els.btnPlay) {
    els.btnPlay.classList.remove("is-playing");
    els.btnPlay.setAttribute("aria-label", "播放轨迹");
    els.btnPlay.title = "播放轨迹";
  }
}

function playbackStep(token) {
  if (!state.playing || token !== state.playToken) return;
  if (state.nFrames <= 1) {
    stopPlayback();
    return;
  }
  const started = typeof performance !== "undefined" ? performance.now() : Date.now();
  const next = state.current + 1 >= state.nFrames ? 0 : state.current + 1;
  Promise.resolve(setFrame(next)).then(() => {
    if (!state.playing || token !== state.playToken) return;
    const now = typeof performance !== "undefined" ? performance.now() : Date.now();
    const delay = Math.max(30, PLAY_INTERVAL_MS - (now - started));
    state.playTimer = setTimeout(() => playbackStep(token), delay);
  });
}

function startPlayback() {
  if (state.nFrames <= 1) return;
  state.playing = true;
  const token = ++state.playToken;
  if (els.btnPlay) {
    els.btnPlay.classList.add("is-playing");
    els.btnPlay.setAttribute("aria-label", "暂停轨迹");
    els.btnPlay.title = "暂停轨迹";
  }
  if (state.playTimer) clearTimeout(state.playTimer);
  state.playTimer = setTimeout(() => playbackStep(token), PLAY_INTERVAL_MS);
}

function togglePlayback() {
  if (state.nFrames <= 1) return;
  if (state.playing) stopPlayback();
  else startPlayback();
}

/* ---------------- Load & render ---------------- */

function showError(message) {
  if (els.error && els.errorText) {
    els.errorText.textContent = message;
    els.error.hidden = false;
  }
  if (els.loading) els.loading.classList.add("is-done");
  showToast(message, { type: "error", duration: 5000 });
}

function hideError() {
  if (els.error) els.error.hidden = true;
}

async function activateViewerForFrames() {
  const ok = await startViewerInit();
  if (!ok) return;
  if (!state.nFrames) return;
  const target = state.current;
  state.viewerKey = "";
  state.frameSeq += 1;
  loadFrame(target);
}

async function renderAll(data) {
  const parsed = extractPayload(data);
  state.samples = parsed.samples;
  state.nFrames = parsed.nFrames;
  state.ensemble = ensembleOf(parsed.run, data);

  const summary =
    parsed.run.summary && typeof parsed.run.summary === "object" && !Array.isArray(parsed.run.summary)
      ? { ...parsed.run.summary }
      : {};
  const checks = extractChecks(parsed.run, summary);
  renderSummaryMetrics(summary, state.ensemble);
  renderChecks(checks);
  updateHeroChecks(checks);

  state.current = 0;
  updateFrameUi(0);
  // Match DII's order: create the native Mol* WebGL context before creating
  // and sizing Canvas2D chart contexts.
  if (state.nFrames > 0) {
    if (parsed.framesClamped) {
      showToast(`轨迹帧数超过上限，仅加载前 ${MAX_FRAMES} 帧。`, { type: "info", duration: 4200 });
    }
    await activateViewerForFrames();
  }

  const metaInput = parsed.metaInput && parsed.metaInput.length ? parsed.metaInput : [];
  const xLabel = state.samples.length ? xLabelForSamples(state.samples) : "时间 (ps)";
  const area = els.chartsArea;
  if (area) {
    if (state.chartBoard) state.chartBoard.destroy();
    state.chartBoard = createChartBoard(area, metaInput, {
      samples: state.samples,
      xLabel,
      formatValue: (value) => formatNumber(value),
      emptyText: "该运行没有观测采样数据。",
      noDataText: "该运行没有可用的观测数据。",
      frameSuffix: state.nFrames > 0 ? `共 ${state.nFrames} 帧` : "",
    });
    if (state.samples.length) state.chartBoard.appendSamples(state.samples);
  }

  if (state.chartBoard) state.chartBoard.setCursor(cursorForFrame(0));

  if (state.nFrames <= 0) {
    if (els.viewerBadge) els.viewerBadge.textContent = "无轨迹帧";
    showViewerEmpty("该运行没有可回放的轨迹帧（n_frames = 0）。", true, false);
  }
}

async function loadData() {
  if (!state.runId) {
    showError("缺少运行标识 run_id，无法加载结果。");
    return;
  }
  hideError();
  if (els.loading) els.loading.classList.remove("is-done");
  if (els.layout) els.layout.classList.add("is-loading");
  stopPlayback();
  if (state.loadTimer) {
    clearTimeout(state.loadTimer);
    state.loadTimer = 0;
  }
  state.viewerKey = "";
  state.viewerFrame = -1;
  state.frameSeq += 1;
  state.frameCache.clear();
  try {
    const data = await apiFetchJson(`/api/runs/${encodeURIComponent(state.runId)}/data`);
    await renderAll(data);
    if (els.loading) els.loading.classList.add("is-done");
    if (els.layout) els.layout.classList.remove("is-loading");
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    if (els.layout) els.layout.classList.remove("is-loading");
    showError(`加载运行数据失败：${message}`);
  }
}

function bindEvents() {
  if (els.retry) els.retry.addEventListener("click", loadData);
  if (els.btnPlay) els.btnPlay.addEventListener("click", togglePlayback);
  if (els.btnPrev) {
    els.btnPrev.addEventListener("click", () => {
      if (state.nFrames <= 1) return;
      setFrame(state.current - 1 >= 0 ? state.current - 1 : state.nFrames - 1);
    });
  }
  if (els.btnNext) {
    els.btnNext.addEventListener("click", () => {
      if (state.nFrames <= 1) return;
      setFrame(state.current + 1 < state.nFrames ? state.current + 1 : 0);
    });
  }
  if (els.frameSlider) {
    els.frameSlider.addEventListener("input", () => {
      const value = toFiniteNumber(els.frameSlider.value);
      if (value === null) return;
      setFrame(value, { debounce: true });
    });
    els.frameSlider.addEventListener("change", () => {
      const value = toFiniteNumber(els.frameSlider.value);
      if (value === null) return;
      setFrame(value, { debounce: false });
    });
  }
  window.addEventListener("pagehide", (event) => {
    if (event.persisted) return;
    stopPlayback();
    if (state.loadTimer) {
      clearTimeout(state.loadTimer);
      state.loadTimer = 0;
    }
    if (state.chartBoard) {
      state.chartBoard.destroy();
      state.chartBoard = null;
    }
  });
  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    if (state.chartBoard) state.chartBoard.resize();
    if (viewer) viewer.handleResize();
  });
}

function readRunId() {
  const script = document.getElementById("results-data");
  if (script) {
    try {
      const parsed = JSON.parse(script.textContent || "{}");
      if (parsed && typeof parsed.run_id === "string" && parsed.run_id) return parsed.run_id;
    } catch (err) {
      /* fall through to data attribute */
    }
  }
  if (els.root && els.root.dataset.runId) return els.root.dataset.runId;
  return "";
}

async function boot() {
  try {
    collectEls();
    if (!els.layout && !els.chartsArea) return;
    state.runId = readRunId();
    initViewerControls();
    bindEvents();
    updateFrameUi(0);
    await loadData();
  } catch (err) {
    console.error("[results] boot failed", err);
    showError(`页面初始化失败：${err && err.message ? err.message : err}`);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
