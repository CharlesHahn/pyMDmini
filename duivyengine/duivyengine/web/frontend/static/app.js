/* DuIvyEngine — shared frontend utilities (theme, sidebar, modal, toast, API, formatting). */

export const SERIES_PALETTE = [
  "#0f766e", "#c97a1a", "#3d6a9e", "#b34858", "#6b5ca8",
  "#2f855a", "#8a5a2b", "#0e7490", "#9333ea", "#64748b",
  "#d97706", "#1f8a63",
];

const GROUP_TITLES = {
  energy: "能量分解",
  thermo: "热力学状态",
  thermodynamic: "热力学状态",
  structure: "结构观测量",
  kinetic: "动能",
  dynamics: "动力学演化",
  trajectory: "轨迹演化",
  other: "其他观测量",
};

const ENERGY_TERM_LABELS = {
  lj: "LJ 势能",
  coulomb: "静电势能",
  bond: "键势能",
  angle: "键角势能",
  dihedral: "二面角势能",
  improper: "非平面势能",
};

export function groupTitle(group) {
  const key = String(group || "").trim();
  if (!key) return "观测量";
  const lookup = key.toLowerCase();
  const mapped = Object.prototype.hasOwnProperty.call(GROUP_TITLES, lookup) ? GROUP_TITLES[lookup] : key;
  return sanitizeText(mapped, 48);
}

export function clamp(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

export function qsa(selector, root = document) {
  return root ? Array.from(root.querySelectorAll(selector)) : [];
}

export function pathGet(obj, path) {
  if (obj === null || obj === undefined) return undefined;
  if (Array.isArray(path)) {
    let cur = obj;
    for (const key of path) {
      if (cur === null || cur === undefined) return undefined;
      cur = cur[key];
    }
    return cur;
  }
  if (typeof path !== "string" || !path) return undefined;
  let cur = obj;
  for (const part of path.split(".")) {
    if (cur === null || cur === undefined) return undefined;
    cur = cur[part];
  }
  return cur;
}

export function toFiniteNumber(value) {
  if (value === null || value === undefined || value === "") return null;
  const type = typeof value;
  if (type === "boolean" || type === "object" || type === "bigint" || type === "symbol" || type === "function") {
    return null;
  }
  const num = type === "string" ? Number(value.trim()) : Number(value);
  return Number.isFinite(num) ? num : null;
}

const CONTROL_CHARS = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g;

export function sanitizeText(value, maxLength = 120) {
  if (value === null || value === undefined) return "";
  let text = String(value).replace(CONTROL_CHARS, "").replace(/\s+/g, " ").trim();
  const limit = Number.isFinite(maxLength) && maxLength > 0 ? maxLength : 120;
  if (text.length > limit) text = `${text.slice(0, Math.max(1, limit - 1))}…`;
  return text;
}

/**
 * Strict hex colour validation: only #rgb / #rrggbb are accepted, normalized to
 * lowercase #rrggbb. Anything else returns fallback (or null when none given).
 */
export function safeColor(value, fallback = null) {
  let out = null;
  if (typeof value === "string") {
    const text = value.trim();
    if (/^#[0-9a-fA-F]{6}$/.test(text)) {
      out = text.toLowerCase();
    } else if (/^#[0-9a-fA-F]{3}$/.test(text)) {
      const h = text.slice(1).toLowerCase();
      out = `#${h[0]}${h[0]}${h[1]}${h[1]}${h[2]}${h[2]}`;
    }
  }
  if (out) return out;
  if (fallback !== null && fallback !== undefined) return safeColor(fallback, null);
  return null;
}

export function safeObservableKey(value) {
  if (typeof value !== "string") return "";
  const key = value.trim();
  if (!key || key.length > 120) return "";
  if (!/^[A-Za-z0-9_.\-]+$/.test(key)) return "";
  return key;
}

function groupThousands(text) {
  const parts = text.split(".");
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return parts.join(".");
}

function trimZeros(text) {
  if (!text.includes(".")) return text;
  return text.replace(/\.?0+$/, "");
}

export function formatNumber(value, options = {}) {
  const num = toFiniteNumber(value);
  if (num === null) return "—";
  const opts = options || {};
  if (Math.abs(num) < 1e-12) return "0";
  const abs = Math.abs(num);
  if (abs >= 1e7 || abs < 1e-4) {
    const digits = opts.digits !== undefined ? opts.digits : 2;
    return num.toExponential(digits).replace("e+", "e");
  }
  let digits;
  if (opts.digits !== undefined) {
    digits = opts.digits;
  } else if (abs >= 10000) {
    digits = 0;
  } else if (abs >= 100) {
    digits = 1;
  } else if (abs >= 1) {
    digits = 2;
  } else if (abs >= 0.01) {
    digits = 4;
  } else {
    digits = 5;
  }
  let out = abs.toFixed(digits);
  if (opts.trim !== false) out = trimZeros(out);
  out = groupThousands(out);
  return (num < 0 ? "-" : opts.sign ? "+" : "") + out;
}

const SVG_NS = "http://www.w3.org/2000/svg";

export function createSvgIcon(symbolId) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `#${symbolId}`);
  svg.appendChild(use);
  return svg;
}

/* ---------------- Observables ---------------- */

function structureObservableMeta(key) {
  const match = /^(bond|angle|dihedral|improper)_([0-9_]+)$/.exec(key);
  if (match) {
    const kind = match[1];
    const idx = sanitizeText(match[2].split("_").join("–"), 32);
    if (kind === "bond") return { label: sanitizeText(`键长 ${idx}`, 60), unit: "nm" };
    if (kind === "angle") return { label: sanitizeText(`键角 ${idx}`, 60), unit: "deg" };
    if (kind === "dihedral") return { label: sanitizeText(`二面角 ${idx}`, 60), unit: "deg" };
    return { label: sanitizeText(`非平面 ${idx}`, 60), unit: "deg" };
  }
  return { label: sanitizeText(key, 60) || "观测量", unit: "" };
}

export function deriveObservablesMeta(samples) {
  const list = Array.isArray(samples) ? samples.filter((s) => s && typeof s === "object") : [];
  if (!list.length) return [];
  const probe = list.slice(0, 400);
  const first = probe[0];
  const meta = [];
  const seen = new Set();
  const add = (key, label, unit, group, color) => {
    const safeKey = safeObservableKey(key);
    if (!safeKey || seen.has(safeKey)) return;
    seen.add(safeKey);
    meta.push({
      key: safeKey,
      label: sanitizeText(label || safeKey, 80),
      unit: sanitizeText(unit || "", 24),
      group: sanitizeText(group || "other", 40) || "other",
      color,
    });
  };
  const stats = (key) => {
    let has = false;
    let nonZero = false;
    for (const sample of probe) {
      const value = toFiniteNumber(pathGet(sample, key));
      if (value !== null) {
        has = true;
        if (Math.abs(value) > 1e-12) nonZero = true;
      }
    }
    return { has, nonZero };
  };

  const energy0 = first.energy && typeof first.energy === "object" ? first.energy : null;
  if (energy0) {
    const termNames = [];
    const termSeen = new Set();
    for (const sample of probe) {
      const terms = sample.energy && typeof sample.energy === "object" && sample.energy.terms && typeof sample.energy.terms === "object"
        ? sample.energy.terms
        : null;
      if (!terms) continue;
      for (const name of Object.keys(terms)) {
        const safeTerm = String(name).trim();
        if (!safeTerm || safeTerm.length > 60 || !/^[A-Za-z0-9_\-]+$/.test(safeTerm)) continue;
        if (termSeen.has(safeTerm)) continue;
        termSeen.add(safeTerm);
        termNames.push(safeTerm);
      }
    }
    if (stats("energy.total").has) add("energy.total", "总能量", "kJ/mol", "energy");
    if (stats("energy.kinetic").has) add("energy.kinetic", "动能", "kJ/mol", "energy");
    if (termNames.length) {
      for (const term of termNames) {
        const key = `energy.terms.${term}`;
        const termLabel = Object.prototype.hasOwnProperty.call(ENERGY_TERM_LABELS, term)
          ? ENERGY_TERM_LABELS[term]
          : `势能项 ${sanitizeText(term, 40)}`;
        if (stats(key).has) add(key, termLabel, "kJ/mol", "energy");
      }
    } else {
      const potential = stats("energy.potential");
      if (potential.has && potential.nonZero) add("energy.potential", "势能", "kJ/mol", "energy");
    }
  }

  const temperature = stats("temperature");
  if (temperature.has && temperature.nonZero) add("temperature", "温度", "K", "thermo");
  if (stats("pressure").has) add("pressure", "压力", "bar", "thermo");
  const virial = stats("virial");
  if (virial.has && virial.nonZero) add("virial", "维里", "kJ/mol", "thermo");

  const structureKeys = [];
  const structureSeen = new Set();
  for (const sample of probe) {
    if (!sample.structure || typeof sample.structure !== "object") continue;
    for (const key of Object.keys(sample.structure)) {
      if (structureSeen.has(key)) continue;
      structureSeen.add(key);
      structureKeys.push(key);
    }
  }
  for (const key of structureKeys) {
    if (!stats(`structure.${key}`).has) continue;
    const sm = structureObservableMeta(key);
    add(`structure.${key}`, sm.label, sm.unit, "structure");
  }

  // Unknown top-level sample keys are intentionally ignored so internal
  // engine fields can never surface as raw developer labels in charts.
  return meta.map((item, index) => ({
    ...item,
    color: safeColor(item.color) || SERIES_PALETTE[index % SERIES_PALETTE.length],
  }));
}

export function normalizeObservablesMeta(metaList, samples) {
  const list = Array.isArray(metaList) ? metaList : [];
  if (!list.length) return deriveObservablesMeta(samples || []);
  const fallback = new Map(
    deriveObservablesMeta(samples || []).map((item) => [item.key, item])
  );
  const out = [];
  const seen = new Set();
  for (const raw of list) {
    if (!raw || typeof raw !== "object") continue;
    const key = safeObservableKey(raw.key || raw.path || raw.field);
    if (!key || seen.has(key)) continue;
    seen.add(key);
    const fb = fallback.get(key) || {};
    const group = sanitizeText(raw.group || fb.group || inferGroupFromKey(key), 40) || "other";
    const index = out.length;
    out.push({
      key,
      label: sanitizeText(raw.label || fb.label || key, 80),
      unit: sanitizeText(raw.unit !== undefined && raw.unit !== null ? raw.unit : fb.unit || "", 24),
      group,
      color: safeColor(raw.color) || safeColor(fb.color) || SERIES_PALETTE[index % SERIES_PALETTE.length],
    });
  }
  return out;
}

function inferGroupFromKey(key) {
  if (key.startsWith("energy.")) return "energy";
  if (key === "temperature" || key === "pressure" || key === "virial") return "thermo";
  if (key.startsWith("structure.")) return "structure";
  return "other";
}

export function observableValue(sample, key) {
  return toFiniteNumber(pathGet(sample, key));
}

export function xValueOfSample(sample) {
  const time = toFiniteNumber(sample && sample.time);
  if (time !== null) return time;
  const step = toFiniteNumber(sample && sample.step);
  return step !== null ? step : 0;
}

export function xLabelForSamples(samples) {
  if (Array.isArray(samples) && samples.length && samples[0] && samples[0].time !== undefined) {
    return "时间 (ps)";
  }
  return "步数 (step)";
}

/* ---------------- Theme ---------------- */

export function getTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  const btn = document.getElementById("themeToggle");
  if (btn) {
    btn.setAttribute("aria-label", next === "dark" ? "切换到浅色主题" : "切换到深色主题");
    btn.setAttribute("title", next === "dark" ? "切换到浅色主题" : "切换到深色主题");
  }
  try {
    localStorage.setItem("die-theme", next);
  } catch (err) {
    /* storage may be unavailable; theme still applies for this page */
  }
  window.dispatchEvent(new CustomEvent("die:themechange", { detail: { theme: next } }));
}

function initThemeToggle() {
  const btn = document.getElementById("themeToggle");
  applyTheme(getTheme());
  if (!btn || btn.dataset.bound === "1") return;
  btn.dataset.bound = "1";
  btn.addEventListener("click", () => {
    applyTheme(getTheme() === "dark" ? "light" : "dark");
  });
}

/* ---------------- Toast ---------------- */

const TOAST_ICONS = Object.assign(Object.create(null), {
  info: "i-info",
  success: "i-check-circle",
  warning: "i-alert",
  error: "i-alert",
});

export function showToast(message, options = {}) {
  const region = document.getElementById("toastRegion");
  if (!region) return;
  const opts = typeof options === "string" ? { type: options } : options || {};
  const type = opts.type || "info";
  const duration = opts.duration !== undefined ? opts.duration : 4200;
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.setAttribute("role", type === "error" ? "alert" : "status");
  const iconWrap = document.createElement("span");
  iconWrap.className = "toast-icon";
  iconWrap.appendChild(createSvgIcon(TOAST_ICONS[type] || TOAST_ICONS.info));
  const text = document.createElement("span");
  text.className = "toast-message";
  text.textContent = message || "";
  const close = document.createElement("button");
  close.className = "toast-close";
  close.type = "button";
  close.setAttribute("aria-label", "关闭通知");
  close.appendChild(createSvgIcon("i-x"));
  el.append(iconWrap, text, close);
  region.appendChild(el);
  while (region.children.length > 4) region.removeChild(region.firstChild);
  let timer = null;
  const dismiss = () => {
    if (timer) clearTimeout(timer);
    timer = null;
    if (!el.isConnected || el.classList.contains("is-leaving")) return;
    el.classList.add("is-leaving");
    setTimeout(() => el.remove(), 260);
  };
  close.addEventListener("click", dismiss);
  if (duration > 0) timer = setTimeout(dismiss, duration);
}

/* ---------------- API ---------------- */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status || 0;
  }
}

async function parseErrorDetail(response) {
  let detail = "";
  try {
    const text = await response.text();
    if (text) {
      try {
        const data = JSON.parse(text);
        if (data && typeof data.detail === "string") detail = data.detail;
        else if (data && data.detail !== undefined) detail = JSON.stringify(data.detail);
        else if (data && typeof data.message === "string") detail = data.message;
        else detail = text.slice(0, 300);
      } catch (err) {
        detail = text.slice(0, 300);
      }
    }
  } catch (err) {
    detail = "";
  }
  return detail || `HTTP ${response.status}`;
}

export async function apiFetchJson(url, options = {}) {
  const init = { ...options };
  init.headers = { Accept: "application/json", ...(options.headers || {}) };
  let response;
  try {
    response = await fetch(url, init);
  } catch (err) {
    throw new ApiError("网络请求失败，请确认本地服务仍在运行。", 0);
  }
  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(detail, response.status);
  }
  try {
    return await response.json();
  } catch (err) {
    throw new ApiError("服务器返回的数据不是有效的 JSON。", response.status);
  }
}

export async function apiFetchText(url, options = {}) {
  let response;
  try {
    response = await fetch(url, { ...options, headers: { Accept: "text/plain", ...(options.headers || {}) } });
  } catch (err) {
    throw new ApiError("网络请求失败，请确认本地服务仍在运行。", 0);
  }
  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(detail, response.status);
  }
  return response.text();
}

export async function apiPostJson(url, body) {
  return apiFetchJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
}

/* ---------------- Modal ---------------- */

let modalLastFocus = null;
let modalKeyHandler = null;
let modalInertEls = [];
const modalCloseHandlers = new WeakMap();

function registerModalCloseHandler(modal, handler) {
  if (modal && typeof handler === "function") modalCloseHandlers.set(modal, handler);
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function setBackgroundInert(active) {
  if (active) {
    modalInertEls = [".topbar", "#appShell", ".skip-link", ".site-footer"]
      .map((selector) => document.querySelector(selector))
      .filter((el) => el && !el.inert);
    for (const el of modalInertEls) {
      el.inert = true;
      el.setAttribute("aria-hidden", "true");
    }
  } else {
    for (const el of modalInertEls) {
      el.inert = false;
      el.removeAttribute("aria-hidden");
    }
    modalInertEls = [];
  }
}

export function openModal(modal) {
  if (!modal) return;
  modalLastFocus = document.activeElement;
  modal.hidden = false;
  modal.removeAttribute("aria-hidden");
  document.body.classList.add("modal-open");
  setBackgroundInert(true);
  const focusTarget =
    modal.querySelector("[data-autofocus]") ||
    modal.querySelector("input:not([disabled])") ||
    modal.querySelector(FOCUSABLE_SELECTOR);
  if (focusTarget) {
    setTimeout(() => {
      if (modal.hidden) return;
      try {
        focusTarget.focus({ preventScroll: true });
      } catch (err) {
        focusTarget.focus();
      }
      if (focusTarget.tagName === "INPUT") focusTarget.select();
    }, 30);
  }
  if (modalKeyHandler) document.removeEventListener("keydown", modalKeyHandler);
  modalKeyHandler = (event) => {
    if (modal.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeModal(modal);
      return;
    }
    if (event.key !== "Tab") return;
    const items = Array.from(modal.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
      (el) => !el.hidden && el.getClientRects().length > 0
    );
    if (!items.length) {
      event.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey) {
      if (active === first || !modal.contains(active)) {
        event.preventDefault();
        last.focus();
      }
    } else if (active === last) {
      event.preventDefault();
      first.focus();
    }
  };
  document.addEventListener("keydown", modalKeyHandler);
}

export function closeModal(modal) {
  if (!modal || modal.hidden) return;
  modal.hidden = true;
  modal.setAttribute("aria-hidden", "true");
  document.body.classList.remove("modal-open");
  if (modalKeyHandler) {
    document.removeEventListener("keydown", modalKeyHandler);
    modalKeyHandler = null;
  }
  setBackgroundInert(false);
  const closeHandler = modalCloseHandlers.get(modal);
  if (typeof closeHandler === "function") {
    try {
      closeHandler(modal);
    } catch (err) {
      /* ignore cleanup handler failures */
    }
  }
  if (modalLastFocus && typeof modalLastFocus.focus === "function" && modalLastFocus.isConnected) {
    const target = modalLastFocus;
    modalLastFocus = null;
    try {
      target.focus({ preventScroll: true });
    } catch (err) {
      /* ignore focus restoration failures */
    }
  } else {
    modalLastFocus = null;
  }
}

function initModalHelpers() {
  const loadModal = document.getElementById("loadModal");
  if (!loadModal) return;
  const form = document.getElementById("loadModalForm");
  const input = document.getElementById("loadPathInput");
  const submit = document.getElementById("loadModalSubmit");
  const errorBox = document.getElementById("loadModalError");
  const browseBtn = document.getElementById("loadPathBrowse");
  const folderBrowser = document.getElementById("folderBrowser");
  const titleEl = document.getElementById("loadModalTitle");
  const subtitleEl = loadModal.querySelector(".modal-subtitle");
  const originalTitle = titleEl ? titleEl.textContent : "";
  const originalSubtitle = subtitleEl ? subtitleEl.textContent : "";

  const folderUp = document.getElementById("folderUp");
  const folderPathInput = document.getElementById("folderPathInput");
  const folderGo = document.getElementById("folderGo");
  const folderScope = document.getElementById("folderScope");
  const folderTruncated = document.getElementById("folderTruncated");
  const folderError = document.getElementById("folderError");
  const folderNotice = document.getElementById("folderNotice");
  const folderList = document.getElementById("folderList");
  const folderStatus = document.getElementById("folderStatus");
  const folderBack = document.getElementById("folderBack");
  const folderUse = document.getElementById("folderUse");

  let folderSeq = 0;
  let folderData = null;
  let folderLoading = false;

  function clearNode(node) {
    if (!node) return;
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function focusElement(node) {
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

  // Path inputs should default to the tail of long paths (the selected run folder),
  // not the start like "/mnt/...". scrollLeft persists after blur in Chromium.
  function revealPathTail(input) {
    if (!input) return;
    const apply = () => {
      try {
        if (input.value) {
          input.scrollLeft = input.scrollWidth;
          input.title = input.value;
        } else {
          input.scrollLeft = 0;
          input.removeAttribute("title");
        }
      } catch (err) {
        /* ignore scroll failures */
      }
    };
    apply();
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(apply);
  }

  function updateFolderControls() {
    const loading = folderLoading;
    const data = folderData;
    if (folderUp) {
      folderUp.disabled = loading || !data || !data.parent;
      folderUp.title = data && data.parent ? `上一级：${data.parent}` : "已到达可浏览的顶层目录";
    }
    if (folderGo) folderGo.disabled = loading;
    if (folderUse) {
      folderUse.disabled = loading || !data || !data.has_run;
      folderUse.title = data && data.has_run ? "选择当前目录并返回加载表单" : "当前目录没有 run.json，请进入具体运行目录";
    }
    if (folderList) folderList.setAttribute("aria-busy", loading ? "true" : "false");
  }

  function showLoadFormView(options = {}) {
    folderSeq += 1;
    folderLoading = false;
    folderData = null;
    if (form) form.hidden = false;
    if (folderBrowser) folderBrowser.hidden = true;
    if (titleEl) titleEl.textContent = originalTitle;
    if (subtitleEl) subtitleEl.textContent = originalSubtitle;
    if (folderError) {
      folderError.hidden = true;
      folderError.textContent = "";
    }
    if (folderNotice) {
      folderNotice.hidden = true;
      folderNotice.textContent = "";
    }
    if (folderTruncated) {
      folderTruncated.hidden = true;
      folderTruncated.textContent = "";
    }
    if (folderList) {
      folderList.setAttribute("aria-busy", "false");
      clearNode(folderList);
    }
    if (folderPathInput) folderPathInput.value = "";
    if (folderStatus) {
      folderStatus.textContent = "";
      folderStatus.classList.remove("is-ready");
    }
    revealPathTail(input);
    if (options.clearModalError && errorBox) {
      errorBox.hidden = true;
      errorBox.textContent = "";
    }
    updateFolderControls();
    if (options.focusTarget) focusElement(options.focusTarget);
  }

  function browseUrl(path) {
    const params = new URLSearchParams();
    const value = typeof path === "string" ? path.trim() : "";
    if (value) params.set("path", value);
    const query = params.toString();
    return query ? `/api/runs/browse?${query}` : "/api/runs/browse";
  }

  function folderErrorMessage(err) {
    const status = err && typeof err.status === "number" ? err.status : 0;
    if (status === 403) return "无权访问该目录（可能超出允许的根目录）。";
    const detail = err && typeof err.message === "string" ? err.message.trim() : "";
    return detail || "无法读取该目录。";
  }

  function normalizeBrowseData(raw, fallbackPath) {
    const obj = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
    const path = typeof obj.path === "string" && obj.path ? obj.path : (typeof fallbackPath === "string" ? fallbackPath : "");
    const parent = typeof obj.parent === "string" && obj.parent ? obj.parent : null;
    const root = typeof obj.root === "string" ? obj.root : "";
    const restricted = !!obj.restricted;
    const hasRun = !!obj.has_run;
    let truncated = !!obj.truncated;
    const rawDirs = Array.isArray(obj.dirs) ? obj.dirs : [];
    const dirs = [];
    for (const item of rawDirs) {
      if (!item || typeof item !== "object") continue;
      const dirPath = typeof item.path === "string" && item.path ? item.path : "";
      if (!dirPath) continue;
      const name = typeof item.name === "string" && item.name ? item.name : dirPath;
      dirs.push({ name, path: dirPath, has_run: !!item.has_run });
      if (dirs.length >= 500) {
        truncated = true;
        break;
      }
    }
    return { path, parent, root, restricted, has_run: hasRun, dirs, truncated };
  }

  function showFolderLoading(requestedPath) {
    if (folderError) {
      folderError.hidden = true;
      folderError.textContent = "";
    }
    if (folderNotice) {
      folderNotice.hidden = true;
      folderNotice.textContent = "";
    }
    if (folderTruncated) {
      folderTruncated.hidden = true;
      folderTruncated.textContent = "";
    }
    if (folderScope) folderScope.textContent = "正在读取目录…";
    if (folderPathInput) folderPathInput.value = typeof requestedPath === "string" ? requestedPath : "";
    revealPathTail(folderPathInput);
    if (folderStatus) {
      folderStatus.textContent = "";
      folderStatus.classList.remove("is-ready");
    }
    clearNode(folderList);
    const loadingEl = document.createElement("p");
    loadingEl.className = "folder-empty";
    loadingEl.textContent = "正在读取目录…";
    folderList.appendChild(loadingEl);
    folderList.setAttribute("aria-busy", "true");
  }

  function showFolderError(err) {
    folderData = null;
    if (folderError) {
      folderError.textContent = folderErrorMessage(err);
      folderError.hidden = false;
    }
    if (folderNotice) {
      folderNotice.hidden = true;
      folderNotice.textContent = "";
    }
    if (folderTruncated) {
      folderTruncated.hidden = true;
      folderTruncated.textContent = "";
    }
    if (folderScope) folderScope.textContent = "服务器目录浏览";
    clearNode(folderList);
    const failEl = document.createElement("p");
    failEl.className = "folder-empty";
    failEl.textContent = "无法读取该目录。";
    folderList.appendChild(failEl);
    folderList.setAttribute("aria-busy", "false");
    if (folderStatus) {
      folderStatus.textContent = "请修改路径后点击「转到」，或点击「返回」。";
      folderStatus.classList.remove("is-ready");
    }
    updateFolderControls();
  }

  function renderFolderData(raw, noticeText, requestedPath) {
    if (folderError) {
      folderError.hidden = true;
      folderError.textContent = "";
    }
    const data = normalizeBrowseData(raw, requestedPath);
    folderData = data;
    if (folderPathInput) folderPathInput.value = data.path;
    revealPathTail(folderPathInput);
    if (folderScope) {
      folderScope.textContent = data.restricted
        ? `浏览范围：${data.root || "受限根目录"}`
        : "本机回环访问 · 可浏览服务器目录";
    }
    if (folderTruncated) {
      folderTruncated.textContent = data.truncated ? "子目录较多，仅显示部分条目。" : "";
      folderTruncated.hidden = !data.truncated;
    }
    if (folderNotice) {
      folderNotice.textContent = noticeText || "";
      folderNotice.hidden = !noticeText;
    }
    clearNode(folderList);
    if (!data.dirs.length) {
      const emptyEl = document.createElement("p");
      emptyEl.className = "folder-empty";
      emptyEl.textContent = "此目录下没有子文件夹";
      folderList.appendChild(emptyEl);
    } else {
      for (const dir of data.dirs) {
        const row = document.createElement("button");
        row.type = "button";
        row.className = "folder-row";
        row.title = dir.path;
        const iconWrap = document.createElement("span");
        iconWrap.className = "folder-row-icon";
        iconWrap.appendChild(createSvgIcon("i-folder"));
        const nameEl = document.createElement("span");
        nameEl.className = "folder-row-name";
        nameEl.textContent = dir.name;
        row.append(iconWrap, nameEl);
        if (dir.has_run) {
          const badge = document.createElement("span");
          badge.className = "folder-badge";
          badge.textContent = "含 run.json";
          row.appendChild(badge);
        }
        const chevron = document.createElement("span");
        chevron.className = "folder-row-chevron";
        chevron.appendChild(createSvgIcon("i-chevron-right"));
        row.appendChild(chevron);
        row.addEventListener("click", () => {
          if (folderLoading) return;
          loadFolder(dir.path);
        });
        folderList.appendChild(row);
      }
    }
    if (folderStatus) {
      folderStatus.textContent = data.has_run
        ? "当前目录包含 run.json，可选择"
        : "当前目录没有 run.json，请进入具体运行目录";
      folderStatus.classList.toggle("is-ready", data.has_run);
    }
    updateFolderControls();
  }

  async function loadFolder(targetPath, options = {}) {
    if (folderLoading) return;
    const typed = typeof targetPath === "string" ? targetPath.trim() : "";
    const allowFallback = !!options.fallbackDefault;
    const seq = ++folderSeq;
    folderLoading = true;
    folderData = null;
    showFolderLoading(typed);
    updateFolderControls();
    let data = null;
    let noticeText = "";
    let lastError = null;
    try {
      try {
        data = await apiFetchJson(browseUrl(typed));
      } catch (err) {
        if (seq !== folderSeq) return;
        if (allowFallback && typed && err && (err.status === 400 || err.status === 403)) {
          try {
            data = await apiFetchJson("/api/runs/browse");
            noticeText = "输入路径不可用，已从默认位置开始浏览。";
          } catch (fallbackErr) {
            if (seq !== folderSeq) return;
            lastError = fallbackErr;
          }
        } else {
          lastError = err;
        }
      }
      if (seq !== folderSeq) return;
      folderLoading = false;
      if (lastError || !data) {
        showFolderError(lastError || new ApiError("无法读取该目录。", 500));
        return;
      }
      renderFolderData(data, noticeText, typed);
    } catch (unexpected) {
      if (seq !== folderSeq) return;
      folderLoading = false;
      showFolderError(unexpected);
    }
  }

  function goToTypedFolder() {
    if (folderLoading) return;
    const target = folderPathInput ? folderPathInput.value.trim() : "";
    loadFolder(target);
  }

  registerModalCloseHandler(loadModal, () => {
    showLoadFormView();
  });

  const openLoadModal = () => {
    if (document.body.classList.contains("sidebar-open")) closeSidebar();
    showLoadFormView({ clearModalError: true });
    openModal(loadModal);
    revealPathTail(input);
    // openModal focuses/selects the input after 30ms; keep the path tail visible afterwards.
    if (typeof setTimeout === "function") {
      setTimeout(() => revealPathTail(input), 70);
    }
  };
  qsa("[data-open-load]").forEach((btn) => {
    if (btn.dataset.loadBound === "1") return;
    btn.dataset.loadBound = "1";
    btn.addEventListener("click", (event) => {
      event.preventDefault();
      openLoadModal();
    });
  });
  loadModal.addEventListener("click", (event) => {
    if (event.target && event.target.closest("[data-modal-close]")) {
      closeModal(loadModal);
    }
  });

  if (browseBtn && folderBrowser && folderList && folderPathInput && folderUse && folderBack) {
    browseBtn.addEventListener("click", (event) => {
      event.preventDefault();
      if (folderLoading) return;
      if (form) form.hidden = true;
      folderBrowser.hidden = false;
      if (titleEl) titleEl.textContent = "浏览服务器目录";
      if (subtitleEl) subtitleEl.textContent = "在服务器上选择包含 run.json 的运行目录。";
      const typed = input ? input.value.trim() : "";
      loadFolder(typed, { fallbackDefault: true });
      focusElement(folderPathInput);
    });
    if (folderUp) {
      folderUp.addEventListener("click", () => {
        if (folderLoading || !folderData || !folderData.parent) return;
        loadFolder(folderData.parent);
      });
    }
    if (folderGo) folderGo.addEventListener("click", goToTypedFolder);
    folderPathInput.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      goToTypedFolder();
    });
    folderBack.addEventListener("click", () => {
      showLoadFormView({ focusTarget: browseBtn });
    });
    folderUse.addEventListener("click", () => {
      if (folderLoading || !folderData || !folderData.has_run) return;
      if (input) input.value = folderData.path;
      if (errorBox) {
        errorBox.hidden = true;
        errorBox.textContent = "";
      }
      showLoadFormView({ focusTarget: submit });
      revealPathTail(input);
    });
  }

  showLoadFormView();
  if (!form || !input || !submit) return;
  input.addEventListener("input", () => {
    if (errorBox) {
      errorBox.hidden = true;
      errorBox.textContent = "";
    }
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const rawPath = input.value.trim();
    if (!rawPath) {
      if (errorBox) {
        errorBox.textContent = "请输入包含 run.json 的运行目录路径。";
        errorBox.hidden = false;
      }
      input.focus();
      return;
    }
    submit.disabled = true;
    submit.classList.add("is-loading");
    if (errorBox) errorBox.hidden = true;
    try {
      const result = await apiPostJson("/api/runs/load", { path: rawPath });
      const runId = result && result.run_id;
      if (!runId) throw new ApiError("服务器未返回 run_id。", 500);
      window.location.assign(`/results/${encodeURIComponent(runId)}`);
    } catch (err) {
      const message = err && err.message ? err.message : "加载失败";
      if (errorBox) {
        errorBox.textContent = message;
        errorBox.hidden = false;
      }
      showToast(`加载结果失败：${message}`, { type: "error" });
      submit.disabled = false;
      submit.classList.remove("is-loading");
    }
  });
}

/* ---------------- Sidebar ---------------- */

function closeSidebar() {
  document.body.classList.remove("sidebar-open");
  const btn = document.getElementById("menuToggle");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (btn) btn.setAttribute("aria-expanded", "false");
  if (backdrop) backdrop.hidden = true;
}

function initSidebarCollapse() {
  const toggle = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("sidebar");
  if (!toggle || !sidebar) return;
  const root = document.documentElement;
  const desktopQuery = typeof window.matchMedia === "function"
    ? window.matchMedia("(min-width: 961px)")
    : null;

  const sync = () => {
    const collapsed = root.classList.contains("sidebar-collapsed");
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.setAttribute("aria-label", collapsed ? "展开课程导航" : "收起课程导航");
    toggle.title = collapsed ? "展开课程导航" : "收起课程导航";
    const hideSidebar = collapsed && (!desktopQuery || desktopQuery.matches);
    sidebar.inert = hideSidebar;
    if (hideSidebar) {
      sidebar.setAttribute("aria-hidden", "true");
    } else {
      sidebar.removeAttribute("aria-hidden");
    }
  };

  toggle.addEventListener("click", () => {
    const next = !root.classList.contains("sidebar-collapsed");
    root.classList.toggle("sidebar-collapsed", next);
    try {
      localStorage.setItem("die-sidebar-collapsed", next ? "1" : "0");
    } catch (err) {
      /* ignore storage failures */
    }
    sync();
  });

  if (desktopQuery) {
    if (typeof desktopQuery.addEventListener === "function") {
      desktopQuery.addEventListener("change", sync);
    } else if (typeof desktopQuery.addListener === "function") {
      desktopQuery.addListener(sync);
    }
  }
  sync();
}

function initSidebar() {
  const btn = document.getElementById("menuToggle");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (!btn || !sidebar) return;
  if (btn.dataset.bound === "1") return;
  btn.dataset.bound = "1";
  const open = () => {
    document.body.classList.add("sidebar-open");
    btn.setAttribute("aria-expanded", "true");
    if (backdrop) backdrop.hidden = false;
  };
  btn.addEventListener("click", () => {
    if (document.body.classList.contains("sidebar-open")) closeSidebar();
    else open();
  });
  if (backdrop) {
    backdrop.addEventListener("click", (event) => {
      event.preventDefault();
      closeSidebar();
    });
  }
  sidebar.addEventListener("click", (event) => {
    const link = event.target && event.target.closest ? event.target.closest("a") : null;
    if (link && window.matchMedia("(max-width: 960px)").matches) closeSidebar();
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 960 && document.body.classList.contains("sidebar-open")) closeSidebar();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const loadModal = document.getElementById("loadModal");
    if (loadModal && !loadModal.hidden) {
      closeModal(loadModal);
      return;
    }
    if (document.body.classList.contains("sidebar-open")) closeSidebar();
  });
}

/* ---------------- Boot ---------------- */

function boot() {
  initThemeToggle();
  initSidebarCollapse();
  initSidebar();
  initModalHelpers();
  document.documentElement.classList.add("js-ready");
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
