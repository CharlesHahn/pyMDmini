/* DuIvyEngine — Mol* wrapper: native Viewer.create, PDB frame loading, camera preservation. */

const VIEWER_OPTIONS = {
  layoutIsExpanded: false,
  // Start with the native Controls panel closed (same as clicking Toggle Controls Panel once);
  // the viewport button still expands the full native panels (Structure Tools, Sequence, left strip).
  layoutShowControls: false,
  layoutShowLeftPanel: true,
  collapseLeftPanel: true,
  collapseRightPanel: false,
  layoutShowSequence: true,
  layoutShowLog: false,
  layoutShowRemoteState: false,
  viewportShowControls: true,
  viewportShowReset: true,
  viewportShowScreenshotControls: true,
  viewportShowExpand: true,
  viewportShowToggleFullscreen: true,
  viewportShowSettings: true,
  viewportShowSelectionMode: false,
  // Frames are pushed as single-frame PDB updates from our unified timeline;
  // Mol*'s internal animation/trajectory controls would show 1/1 and conflict.
  viewportShowAnimation: false,
  viewportShowTrajectoryControls: false,
};

const ROOT_REF = "-=root=-";
const STAGE_BACKGROUND = "#ffffff";
const VIEWER_INIT_ERROR =
  "3D 视图初始化失败：Mol* 无法初始化 WebGL 画布；请检查浏览器 WebGL/硬件加速（edge://gpu）";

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
    this._lastFrameIndex = null;
    this._disposed = false;
    this._interacting = false;
    this._interactTimer = 0;
    this._resizeObserver = null;
    this._resizeTimer = 0;
    this._hostBound = false;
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
    // Initialize Mol* exactly like DII: native Viewer.create with defaults, no
    // custom WebGL attributes or probing. Page-level GPU pressure is kept low
    // in CSS, and any mount failure is surfaced with our own retry overlay.
    this._initPromise = (async () => {
      this._clearHost();
      let instance = null;
      try {
        instance = await lib.Viewer.create(this.host, {
          ...VIEWER_OPTIONS,
          viewportBackgroundColor: this.options.background || STAGE_BACKGROUND,
        });
      } catch (err) {
        this._clearHost();
        throw new Error(VIEWER_INIT_ERROR);
      }
      if (this._disposed) {
        try {
          instance.dispose();
        } catch (err) {
          /* ignore */
        }
        this._clearHost();
        return null;
      }
      if (!instance || !instance.plugin || !instance.plugin.canvas3d) {
        try {
          if (instance && typeof instance.dispose === "function") instance.dispose();
        } catch (err) {
          /* ignore */
        }
        this._clearHost();
        throw new Error(VIEWER_INIT_ERROR);
      }
      this.viewer = instance;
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
    })();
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
    const frameIndex = Number.isInteger(opts.frameIndex) && opts.frameIndex >= 0 ? opts.frameIndex : null;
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
        label: `frame-${frameIndex !== null ? frameIndex + 1 : this._loadSeq + 1}`,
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
      if (frameIndex !== null) this._lastFrameIndex = frameIndex;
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
      this._lastFrameIndex = null;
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
    const options = { preserveCamera: false, force: true };
    if (this._lastFrameIndex !== null) options.frameIndex = this._lastFrameIndex;
    return this.loadPdb(this._lastPdb, options).catch(() => false);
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
    this._lastFrameIndex = null;
    this._initPromise = null;
  }
}
