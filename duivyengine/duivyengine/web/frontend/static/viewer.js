/* DuIvyEngine — Mol* wrapper: single viewer instance, PDB frame loading, camera preservation. */

const VIEWER_OPTIONS = {
  layoutIsExpanded: false,
  layoutShowControls: false,
  layoutShowRemoteState: false,
  layoutShowSequence: false,
  layoutShowLog: false,
  layoutShowLeftPanel: false,
  collapseLeftPanel: true,
  collapseRightPanel: true,
  viewportShowControls: false,
  viewportShowReset: false,
  viewportShowScreenshotControls: false,
  viewportShowExpand: false,
  viewportShowToggleFullscreen: false,
  viewportShowSettings: false,
  viewportShowSelectionMode: false,
  viewportShowAnimation: false,
  viewportShowTrajectoryControls: false,
};

const ROOT_REF = "-=root=-";
const STAGE_BACKGROUND = "#0b1d19";
const MOUNT_VERIFY_TIMEOUT_MS = 1200;
const MOUNT_VERIFY_INTERVAL_MS = 40;

// Ordered compatibility profiles. Permissive defaults come first so integrated
// GPUs / software renderers / blocklisted drivers can still create a context.
const WEBGL_PROFILES = [
  {
    id: "standard-compatible",
    allowMajorPerformanceCaveat: true,
    powerPreference: "default",
    disableAntialiasing: false,
    preferWebgl1: false,
  },
  {
    id: "compat",
    allowMajorPerformanceCaveat: true,
    powerPreference: "low-power",
    disableAntialiasing: true,
    preferWebgl1: false,
  },
  {
    id: "webgl1",
    allowMajorPerformanceCaveat: true,
    powerPreference: "default",
    disableAntialiasing: true,
    preferWebgl1: true,
  },
  {
    id: "minimal",
    allowMajorPerformanceCaveat: true,
    powerPreference: "low-power",
    disableAntialiasing: true,
    preferWebgl1: true,
  },
];

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function sanitizeDiagnostic(value, maxLength = 160) {
  const text = String(value === null || value === undefined ? "" : value)
    .replace(/\s+/g, " ")
    .trim();
  if (text.length <= maxLength) return text;
  return `${text.slice(0, Math.max(1, maxLength - 1))}…`;
}

function formatConsoleError(args) {
  const parts = [];
  for (const arg of args) {
    if (arg instanceof Error) {
      parts.push(arg.message || arg.name || "Error");
    } else if (arg && typeof arg === "object") {
      if (typeof arg.message === "string") parts.push(arg.message);
      else {
        try {
          parts.push(JSON.stringify(arg));
        } catch (err) {
          parts.push(String(arg));
        }
      }
    } else {
      parts.push(String(arg));
    }
  }
  return sanitizeDiagnostic(parts.join(" "), 200);
}

function probeAttributesForProfile(profile) {
  return {
    antialias: !profile.disableAntialiasing,
    preserveDrawingBuffer: true,
    failIfMajorPerformanceCaveat: !profile.allowMajorPerformanceCaveat,
    powerPreference: profile.powerPreference,
    alpha: true,
    depth: true,
    stencil: true,
    premultipliedAlpha: true,
  };
}

function probeContextTypes(profile) {
  return profile.preferWebgl1 ? ["webgl", "experimental-webgl"] : ["webgl2", "webgl", "experimental-webgl"];
}

function createProbeCanvas() {
  try {
    if (typeof document === "undefined" || typeof document.createElement !== "function") return null;
    return document.createElement("canvas");
  } catch (err) {
    return null;
  }
}

function readRendererInfo(gl) {
  let renderer = "";
  let vendor = "";
  if (!gl) return { renderer: "", vendor: "" };
  try {
    const ext = typeof gl.getExtension === "function" ? gl.getExtension("WEBGL_debug_renderer_info") : null;
    if (ext) {
      renderer = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) || "";
      vendor = gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) || "";
    }
  } catch (err) {
    /* ignore privacy-restricted renderer info */
  }
  if (!renderer) {
    try {
      renderer = gl.getParameter(gl.RENDERER) || "";
    } catch (err) {
      renderer = "";
    }
  }
  if (!vendor) {
    try {
      vendor = gl.getParameter(gl.VENDOR) || "";
    } catch (err) {
      vendor = "";
    }
  }
  return {
    renderer: sanitizeDiagnostic(renderer, 120),
    vendor: sanitizeDiagnostic(vendor, 80),
  };
}

function releaseProbeContext(gl) {
  if (!gl) return;
  try {
    const ext = typeof gl.getExtension === "function" ? gl.getExtension("WEBGL_lose_context") : null;
    if (ext && typeof ext.loseContext === "function") ext.loseContext();
  } catch (err) {
    /* ignore context release errors */
  }
}

function probeWebGLProfiles() {
  const results = WEBGL_PROFILES.map((profile) => ({
    profile,
    ok: false,
    kind: null,
    renderer: "",
    vendor: "",
    error: "",
  }));
  let supported = typeof document !== "undefined" && typeof document.createElement === "function";
  let webgl2 = false;
  let webgl = false;
  let renderer = "";
  let vendor = "";
  let probesRun = 0;

  if (supported) {
    for (const entry of results) {
      const attrs = probeAttributesForProfile(entry.profile);
      let lastError = "";
      for (const kind of probeContextTypes(entry.profile)) {
        const canvas = createProbeCanvas();
        if (!canvas || typeof canvas.getContext !== "function") {
          supported = false;
          break;
        }
        probesRun += 1;
        let gl = null;
        try {
          gl = canvas.getContext(kind, attrs);
        } catch (err) {
          lastError = sanitizeDiagnostic(err && err.message ? err.message : err, 120);
          gl = null;
        }
        if (!gl) continue;
        const info = readRendererInfo(gl);
        const actualKind = kind === "experimental-webgl" ? "webgl" : kind;
        if (actualKind === "webgl2") webgl2 = true;
        else webgl = true;
        if (!renderer && info.renderer) renderer = info.renderer;
        if (!vendor && info.vendor) vendor = info.vendor;
        entry.ok = true;
        entry.kind = actualKind;
        entry.renderer = info.renderer;
        entry.vendor = info.vendor;
        releaseProbeContext(gl);
        break;
      }
      if (!supported) break;
      if (!entry.ok && lastError) entry.error = lastError;
    }
  }
  if (probesRun === 0) supported = false;
  return { supported, results, webgl2, webgl, renderer, vendor };
}

function hostHasNoWebgl(host) {
  if (!host) return false;
  try {
    if (typeof host.querySelector === "function" && host.querySelector(".msp-no-webgl")) return true;
    if (host.classList && typeof host.classList.contains === "function" && host.classList.contains("msp-no-webgl")) {
      return true;
    }
  } catch (err) {
    /* ignore */
  }
  return false;
}

function hostHasCanvas(host) {
  if (!host) return false;
  if (typeof host.querySelector === "function") {
    try {
      return !!host.querySelector("canvas");
    } catch (err) {
      return false;
    }
  }
  // Lightweight test/DOM stubs without querySelector: rely on plugin.canvas3d.
  return true;
}

async function waitForMountedViewer(instance, host) {
  const started = Date.now();
  for (;;) {
    if (hostHasNoWebgl(host)) return { ok: false, reason: "molstar-no-webgl" };
    const canvas3d = instance && instance.plugin && instance.plugin.canvas3d;
    if (canvas3d && hostHasCanvas(host)) return { ok: true, reason: "" };
    const elapsed = Date.now() - started;
    if (elapsed >= MOUNT_VERIFY_TIMEOUT_MS) {
      return { ok: false, reason: canvas3d ? "missing-canvas" : "mount-timeout" };
    }
    await delay(Math.min(MOUNT_VERIFY_INTERVAL_MS, Math.max(10, MOUNT_VERIFY_TIMEOUT_MS - elapsed)));
  }
}

function buildWebGLInitError(diagnostics) {
  const lines = [];
  lines.push("3D 视图初始化失败：浏览器无法创建 WebGL 上下文（已自动尝试兼容模式）");
  const availability = [`WebGL2 ${diagnostics.webgl2 ? "可用" : "不可用"}`, `WebGL ${diagnostics.webgl ? "可用" : "不可用"}`];
  if (diagnostics.renderer) availability.push(`渲染器 ${diagnostics.renderer}`);
  else if (diagnostics.vendor) availability.push(`厂商 ${diagnostics.vendor}`);
  lines.push(availability.join(" · "));
  const captured = Array.isArray(diagnostics.captured) ? diagnostics.captured.filter(Boolean) : [];
  const attemptError = (diagnostics.attempts || []).map((item) => item.error).find(Boolean) || "";
  const probeError = (diagnostics.profiles || []).map((item) => item.error).find(Boolean) || "";
  const detail = captured[0] || attemptError || probeError;
  if (detail) lines.push(`Mol* 诊断：${sanitizeDiagnostic(detail, 150)}`);
  else lines.push("Mol* 未能挂载 3D 画布（无可用 WebGL 上下文或画布创建超时）。");
  lines.push(
    "请打开 edge://gpu（或 chrome://gpu）查看 Graphics Feature Status，确认已启用硬件加速并更新浏览器/显卡驱动；远程桌面或虚拟机请启用 GPU 加速，然后点击「重试 3D 视图」。"
  );
  return new Error(lines.join("\n"));
}

export function countPdbAtoms(pdbText) {
  if (!pdbText) return 0;
  let count = 0;
  for (const line of String(pdbText).split("\n")) {
    if (line.startsWith("ATOM  ") || line.startsWith("HETATM")) count += 1;
  }
  return count;
}

export class StructureViewer {
  constructor(host, options = {}) {
    this.host = typeof host === "string" ? document.getElementById(host) : host;
    this.options = options || {};
    this.viewer = null;
    this._initPromise = null;
    this._queue = Promise.resolve();
    this._requestSeq = 0;
    this._hasLoaded = false;
    this._lastPdb = "";
    this._loadSeq = 0;
    this._resetSeq = 0;
    this._disposed = false;
    this._interacting = false;
    this._interactTimer = 0;
    this._resizeObserver = null;
    this._resizeTimer = 0;
    this._hostBound = false;
    this.activeProfile = null;
    this.webglDiagnostics = null;
    this._onInteractStart = () => {
      this._interacting = true;
      if (this._interactTimer) clearTimeout(this._interactTimer);
      this._interactTimer = setTimeout(() => {
        this._interacting = false;
      }, 340);
    };
  }

  get isReady() {
    return !!this.viewer;
  }

  get hasContent() {
    return this._hasLoaded;
  }

  async init() {
    if (this.viewer) return this.viewer;
    if (this._disposed) throw new Error("viewer disposed");
    if (this._initPromise) return this._initPromise;
    if (!this.host) throw new Error("缺少 3D 视图容器");
    const lib = window.molstar;
    if (!lib || !lib.Viewer || typeof lib.Viewer.create !== "function") {
      throw new Error("Mol* 3D 引擎未加载，请检查静态资源 vendor/molstar.js");
    }
    this._initPromise = this._initializeWithFallback(lib);
    try {
      return await this._initPromise;
    } catch (err) {
      this._initPromise = null;
      this.viewer = null;
      this._hasLoaded = false;
      this._lastPdb = "";
      this._clearHost();
      throw err;
    }
  }

  _clearHost() {
    if (!this.host) return;
    try {
      while (this.host.firstChild) this.host.removeChild(this.host.firstChild);
    } catch (err) {
      /* ignore DOM cleanup errors */
    }
    try {
      if (typeof this.host.innerHTML === "string" && this.host.innerHTML) this.host.innerHTML = "";
    } catch (err) {
      /* ignore */
    }
    try {
      if (typeof this.host.querySelector === "function") {
        const noWebgl = this.host.querySelector(".msp-no-webgl");
        if (noWebgl && noWebgl.parentNode && typeof noWebgl.parentNode.removeChild === "function") {
          noWebgl.parentNode.removeChild(noWebgl);
        }
      }
    } catch (err) {
      /* ignore */
    }
  }

  async _initializeWithFallback(lib) {
    this._clearHost();
    this._hasLoaded = false;
    this._lastPdb = "";
    const probe = probeWebGLProfiles();
    let candidates = probe.results.filter((item) => item.ok).map((item) => item.profile);
    if (!candidates.length) {
      // If the preflight could not run, try every profile; if it ran and all
      // probes failed, still attempt the most permissive profile once because
      // a few browsers report false negatives for detached probe canvases.
      candidates = probe.supported ? [WEBGL_PROFILES[WEBGL_PROFILES.length - 1]] : WEBGL_PROFILES.slice();
    }

    const attempts = [];
    const capturedAll = [];
    for (const profile of candidates) {
      if (this._disposed) {
        this._clearHost();
        return null;
      }
      this._clearHost();
      const captured = [];
      const originalError = typeof console !== "undefined" && typeof console.error === "function" ? console.error : null;
      let instance = null;
      let createError = null;
      let mountResult = { ok: false, reason: "not-run" };
      try {
        if (typeof console !== "undefined") {
          console.error = (...args) => {
            const message = formatConsoleError(args);
            if (message) captured.push(message);
            try {
              if (originalError) originalError.apply(console, args);
            } catch (err) {
              /* ignore console forwarding errors */
            }
          };
        }
        const options = {
          ...VIEWER_OPTIONS,
          allowMajorPerformanceCaveat: !!profile.allowMajorPerformanceCaveat,
          powerPreference: profile.powerPreference,
          disableAntialiasing: !!profile.disableAntialiasing,
          preferWebgl1: !!profile.preferWebgl1,
          viewportBackgroundColor: this.options.background || STAGE_BACKGROUND,
        };
        instance = await lib.Viewer.create(this.host, options);
        mountResult = await waitForMountedViewer(instance, this.host);
      } catch (err) {
        createError = err;
        const message = formatConsoleError([err]);
        if (message) captured.push(message);
        mountResult = { ok: false, reason: "create-threw" };
      } finally {
        if (typeof console !== "undefined" && originalError) console.error = originalError;
      }

      if (this._disposed) {
        if (instance) {
          try {
            instance.dispose();
          } catch (err) {
            /* ignore */
          }
        }
        this._clearHost();
        return null;
      }

      if (mountResult.ok && instance && instance.plugin && instance.plugin.canvas3d) {
        const probeEntry = probe.results.find((item) => item.profile.id === profile.id);
        this.viewer = instance;
        this.activeProfile = profile.id;
        this.webglDiagnostics = {
          profile: profile.id,
          kind: (probeEntry && probeEntry.kind) || (profile.preferWebgl1 ? "webgl" : "webgl2"),
          renderer: (probeEntry && probeEntry.renderer) || probe.renderer || "",
          webgl2: probe.webgl2,
          webgl: probe.webgl,
        };
        if (profile.id !== WEBGL_PROFILES[0].id) {
          try {
            console.warn("[DuIvyEngine] WebGL 已启用兼容模式", this.webglDiagnostics);
          } catch (err) {
            /* ignore */
          }
        }
        this._bindHost();
        try {
          instance.handleResize();
        } catch (err) {
          /* resize will be retried */
        }
        if (this.options.onReady) {
          try {
            this.options.onReady(instance);
          } catch (err) {
            /* ignore callback errors */
          }
        }
        return instance;
      }

      if (instance) {
        try {
          instance.dispose();
        } catch (err) {
          /* ignore */
        }
      }
      for (const msg of captured) {
        if (msg) capturedAll.push(msg);
      }
      attempts.push({
        profile: profile.id,
        reason: mountResult.reason,
        error: createError ? formatConsoleError([createError]) : "",
        consoleErrors: captured.slice(0, 2),
      });
      this._clearHost();
    }

    const diagnostics = {
      webgl2: probe.webgl2,
      webgl: probe.webgl,
      renderer: probe.renderer,
      vendor: probe.vendor,
      probeSupported: probe.supported,
      profiles: probe.results.map((item) => ({
        id: item.profile.id,
        ok: item.ok,
        kind: item.kind,
        renderer: item.renderer,
        error: item.error,
      })),
      attempts,
      captured: capturedAll,
    };
    this.webglDiagnostics = diagnostics;
    this.activeProfile = null;
    try {
      console.warn("[DuIvyEngine] WebGL 初始化失败诊断", diagnostics);
    } catch (err) {
      /* ignore */
    }
    throw buildWebGLInitError(diagnostics);
  }

  _bindHost() {
    if (!this.host || this._hostBound) return;
    this._hostBound = true;
    this.host.addEventListener("pointerdown", this._onInteractStart, { passive: true });
    this.host.addEventListener("wheel", this._onInteractStart, { passive: true });
    this.host.addEventListener("touchstart", this._onInteractStart, { passive: true });
    if (typeof ResizeObserver !== "undefined") {
      this._resizeObserver = new ResizeObserver(() => {
        if (this._resizeTimer) clearTimeout(this._resizeTimer);
        this._resizeTimer = setTimeout(() => this.handleResize(), 90);
      });
      this._resizeObserver.observe(this.host);
    }
  }

  handleResize() {
    if (!this.viewer) return;
    try {
      this.viewer.handleResize();
    } catch (err) {
      /* ignore transient resize errors */
    }
  }

  /**
   * Queue a PDB frame load. Camera orientation is preserved after the first frame.
   */
  loadPdb(pdbText, options = {}) {
    const text = String(pdbText || "");
    const id = ++this._requestSeq;
    const task = () => {
      // Coalesce rapid frame updates: only the most recent request is rendered.
      if (this._disposed || id !== this._requestSeq) return Promise.resolve(false);
      return this._loadPdb(text, options);
    };
    const run = this._queue.then(task, task);
    this._queue = run.then(
      () => undefined,
      () => undefined
    );
    return run;
  }

  async _loadPdb(text, options) {
    if (this._disposed) return false;
    if (!text.trim()) throw new Error("空的 PDB 帧数据");
    const viewer = await this.init();
    if (!viewer || this._disposed) return false;
    const plugin = viewer.plugin;
    if (!plugin) throw new Error("Mol* 插件未就绪");
    const opts = options || {};
    const force = !!opts.force;
    const preserve = opts.preserveCamera !== false && this._hasLoaded;
    if (!force && preserve && text === this._lastPdb) return false;

    let snapshot = null;
    if (preserve && plugin.canvas3d && plugin.canvas3d.camera) {
      try {
        snapshot = plugin.canvas3d.camera.getSnapshot();
      } catch (err) {
        snapshot = null;
      }
    }

    if (this.options.onLoadingChange) {
      try {
        this.options.onLoadingChange(true);
      } catch (err) {
        /* ignore */
      }
    }

    try {
      await this._clearStructure(plugin);
      // The previous structure has been removed; until the new one commits the
      // viewport is empty, so callers must treat this instance as unloaded.
      this._hasLoaded = false;
      this._lastPdb = "";
      const raw = await plugin.builders.data.rawData({
        data: text,
        label: `frame-${this._loadSeq + 1}`,
      });
      const trajectory = await plugin.builders.structure.parseTrajectory(raw, "pdb");
      await plugin.builders.structure.hierarchy.applyPreset(trajectory, "default", {
        showUnitcell: true,
        representationPreset: "atomic-detail",
        representationPresetParams: { ignoreHydrogens: false, ignoreLight: false },
      });
      this._showUnitcell(plugin);
      this._loadSeq += 1;
      this._hasLoaded = true;
      this._lastPdb = text;
      if (snapshot) this._restoreCamera(snapshot, this._loadSeq);
      this.handleResize();
      if (this.options.onLoadingChange) {
        try {
          this.options.onLoadingChange(false);
        } catch (err) {
          /* ignore */
        }
      }
      if (this.options.onFrameLoaded) {
        try {
          this.options.onFrameLoaded(text);
        } catch (err) {
          /* ignore */
        }
      }
      return true;
    } catch (err) {
      this._hasLoaded = false;
      this._lastPdb = "";
      if (this.options.onLoadingChange) {
        try {
          this.options.onLoadingChange(false);
        } catch (e) {
          /* ignore */
        }
      }
      throw err;
    }
  }

  async _clearStructure(plugin) {
    try {
      const data = plugin.state.data;
      const builder = data.build();
      const refs = [];
      data.cells.forEach((cell) => {
        const transform = cell && cell.transform;
        if (transform && transform.parent === ROOT_REF && transform.ref) {
          refs.push(transform.ref);
        }
      });
      if (!refs.length) return;
      for (const ref of refs) {
        try {
          builder.delete(ref);
        } catch (err) {
          /* keep clearing remaining cells */
        }
      }
      await builder.commit({ canUndo: false });
    } catch (err) {
      /* clearing is best effort; loading continues and replaces visuals */
    }
  }

  _showUnitcell(plugin) {
    try {
      const data = plugin && plugin.state && plugin.state.data;
      if (!data || typeof data.updateCellState !== "function") return;
      let targetRef = null;
      let targetState = null;
      data.cells.forEach((cell) => {
        const transform = cell && cell.transform;
        const transformer = transform && transform.transformer;
        const name =
          (transformer && (transformer.name || (transformer.definition && transformer.definition.name))) || "";
        if (name === "model-unitcell-3d" && transform && transform.ref) {
          targetRef = transform.ref;
          targetState = cell.state || {};
        }
      });
      if (targetRef && targetState && targetState.isHidden) {
        data.updateCellState(targetRef, { ...targetState, isHidden: false });
      }
    } catch (err) {
      /* unit cell is a teaching bonus; never block frame loading */
    }
  }

  _restoreCamera(snapshot, seq) {
    const apply = () => {
      if (this._disposed || seq !== this._loadSeq || this._interacting) return;
      try {
        const canvas3d = this.viewer && this.viewer.plugin && this.viewer.plugin.canvas3d;
        if (!canvas3d) return;
        canvas3d.requestCameraReset({ snapshot, durationMs: 0 });
      } catch (err) {
        /* ignore camera restore failure */
      }
    };
    apply();
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(apply);
    setTimeout(apply, 90);
  }

  resetView() {
    if (!this._lastPdb) return Promise.resolve(false);
    return this.loadPdb(this._lastPdb, { preserveCamera: false, force: true }).catch(() => false);
  }

  dispose() {
    this._disposed = true;
    if (this._interactTimer) clearTimeout(this._interactTimer);
    if (this._resizeTimer) clearTimeout(this._resizeTimer);
    if (this._resizeObserver) this._resizeObserver.disconnect();
    this._resizeObserver = null;
    if (this.host && this._hostBound) {
      try {
        this.host.removeEventListener("pointerdown", this._onInteractStart);
        this.host.removeEventListener("wheel", this._onInteractStart);
        this.host.removeEventListener("touchstart", this._onInteractStart);
      } catch (err) {
        /* ignore listener cleanup errors */
      }
    }
    this._hostBound = false;
    if (this.host && this.host.dataset) {
      try {
        delete this.host.dataset.viewerBound;
      } catch (err) {
        /* ignore */
      }
    }
    if (this.viewer) {
      try {
        this.viewer.dispose();
      } catch (err) {
        /* ignore */
      }
      this.viewer = null;
    }
    this._clearHost();
    this._hasLoaded = false;
    this._lastPdb = "";
    this._initPromise = null;
  }
}
