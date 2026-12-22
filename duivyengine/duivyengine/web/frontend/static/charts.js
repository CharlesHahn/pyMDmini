/* DuIvyEngine — custom Canvas2D real-time line charts (no chart library). */

import {
  SERIES_PALETTE,
  formatNumber,
  groupTitle,
  normalizeObservablesMeta,
  observableValue,
  pathGet,
  safeColor,
  sanitizeText,
  toFiniteNumber,
  xValueOfSample,
} from "./app.js?v=2";

function niceNum(range, round) {
  if (!(range > 0) || !Number.isFinite(range)) return 1;
  const exp = Math.floor(Math.log10(range));
  const frac = range / Math.pow(10, exp);
  let nice;
  if (round) {
    if (frac < 1.5) nice = 1;
    else if (frac < 3) nice = 2;
    else if (frac < 7) nice = 5;
    else nice = 10;
  } else if (frac <= 1) nice = 1;
  else if (frac <= 2) nice = 2;
  else if (frac <= 5) nice = 5;
  else nice = 10;
  return nice * Math.pow(10, exp);
}

function tickDecimals(step) {
  if (!(step > 0)) return 0;
  const exp = Math.floor(Math.log10(step));
  const mantissa = step / Math.pow(10, exp);
  const extra = Math.abs(mantissa - 2.5) < 1e-6 ? 1 : 0;
  return Math.max(0, Math.min(6, Math.ceil(-exp - 1e-9) + extra));
}

function formatTickValue(value, step) {
  if (Math.abs(value) < Math.abs(step) * 1e-9) value = 0;
  const abs = Math.abs(value);
  if (abs !== 0 && (abs >= 1e7 || abs < 1e-4)) {
    return value.toExponential(1).replace("e+", "e");
  }
  const decimals = tickDecimals(step);
  const text = value.toFixed(decimals);
  if (decimals > 0) return text.replace(/\.?0+$/, "");
  return text;
}

function safeHex(color, fallbackIndex = 0) {
  return safeColor(color) || SERIES_PALETTE[fallbackIndex % SERIES_PALETTE.length];
}

function hexToRgb(hex) {
  const value = safeColor(hex);
  if (!value) return null;
  const match = /^#([0-9a-fA-F]{6})$/.exec(value);
  if (!match) return null;
  const num = parseInt(match[1], 16);
  return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
}

function adjustSeriesColor(color, dark) {
  const rgb = hexToRgb(color);
  if (!rgb) return SERIES_PALETTE[0];
  const hex = safeColor(color);
  if (!dark) return hex;
  const lum = (0.2126 * rgb.r + 0.7152 * rgb.g + 0.0722 * rgb.b) / 255;
  if (lum >= 0.45) return hex;
  const mix = 0.42;
  const r = Math.round(rgb.r + (255 - rgb.r) * mix);
  const g = Math.round(rgb.g + (255 - rgb.g) * mix);
  const b = Math.round(rgb.b + (255 - rgb.b) * mix);
  return `rgb(${r}, ${g}, ${b})`;
}

function withAlpha(color, alpha) {
  const rgb = hexToRgb(color);
  if (rgb) return `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${alpha})`;
  const match = /^rgb\((\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\)$/.exec(String(color));
  if (match) return `rgba(${Number(match[1])}, ${Number(match[2])}, ${Number(match[3])}, ${alpha})`;
  return `rgba(15, 118, 110, ${alpha})`;
}

function nearestIndex(xs, target) {
  if (!xs.length) return -1;
  if (xs.length === 1) return 0;
  if (xs[0] <= xs[xs.length - 1]) {
    if (target <= xs[0]) return 0;
    if (target >= xs[xs.length - 1]) return xs.length - 1;
    let lo = 0;
    let hi = xs.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xs[mid] <= target) lo = mid;
      else hi = mid;
    }
    return target - xs[lo] <= xs[hi] - target ? lo : hi;
  }
  let best = 0;
  let bestDist = Infinity;
  for (let i = 0; i < xs.length; i += 1) {
    const dist = Math.abs(xs[i] - target);
    if (dist < bestDist) {
      bestDist = dist;
      best = i;
    }
  }
  return best;
}

export class LineChart {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.wrap = canvas.parentElement;
    this.ctx = canvas.getContext("2d");
    this.options = options;
    this.series = (options.series || []).map((s, index) => ({
      key: s.key,
      label: sanitizeText(s.label || s.key, 80),
      unit: sanitizeText(s.unit || "", 24),
      color: safeHex(s.color, index),
      visible: s.visible !== false,
    }));
    this.emptyText = options.emptyText || "等待采样数据…";
    this.formatValue = options.formatValue || ((v) => formatNumber(v));
    this.xLabel = options.xLabel || "时间 (ps)";
    this.xUnit = options.xUnit !== undefined ? options.xUnit : "";

    this.xs = [];
    this.values = new Map(this.series.map((s) => [s.key, []]));
    this.cursor = null;
    this.hoverIndex = -1;
    this._pointer = { x: 0, y: 0 };
    this._plot = null;
    this._w = 0;
    this._h = 0;
    this._raf = 0;
    this._destroyed = false;

    this._initTooltip();
    this._bind();
    this.resize();
  }

  _initTooltip() {
    if (!this.wrap) return;
    const tip = document.createElement("div");
    tip.className = "chart-tooltip";
    tip.setAttribute("aria-hidden", "true");
    this.wrap.appendChild(tip);
    this._tooltip = tip;
  }

  _bind() {
    this._onMove = (event) => this._handlePointerMove(event);
    this._onLeave = () => {
      this.hoverIndex = -1;
      this._hideTooltip();
      this._schedule();
    };
    this._onTheme = () => this._schedule();
    this._onWindowResize = () => this.resize();
    this.canvas.addEventListener("pointermove", this._onMove);
    this.canvas.addEventListener("pointerleave", this._onLeave);
    window.addEventListener("die:themechange", this._onTheme);
    window.addEventListener("resize", this._onWindowResize);
    if (typeof ResizeObserver !== "undefined" && this.wrap) {
      this._observer = new ResizeObserver(() => this.resize());
      this._observer.observe(this.wrap);
    }
  }

  _seriesByKey(key) {
    return this.series.find((s) => s.key === key) || null;
  }

  _readColors() {
    const style = getComputedStyle(this.canvas);
    const read = (name, fallback) => {
      const value = style.getPropertyValue(name);
      return value && value.trim() ? value.trim() : fallback;
    };
    return {
      grid: read("--chart-grid", "rgba(18,56,44,0.09)"),
      axis: read("--chart-axis", "rgba(18,56,44,0.26)"),
      text: read("--chart-text", "#6f7f77"),
      guide: read("--chart-guide", "rgba(18,56,44,0.4)"),
      surface: read("--surface-solid", "#ffffff"),
      dark: document.documentElement.getAttribute("data-theme") === "dark",
    };
  }

  pushPoint(x, values) {
    this.pushPoints([{ x, values }]);
  }

  pushPoints(points) {
    if (!Array.isArray(points) || !points.length) return;
    for (const point of points) {
      const rawX = toFiniteNumber(point.x);
      const x = rawX !== null ? rawX : (this.xs.length ? this.xs[this.xs.length - 1] + 1 : 0);
      this.xs.push(x);
      const values = point.values || {};
      for (const series of this.series) {
        const value = toFiniteNumber(values[series.key]);
        this.values.get(series.key).push(value);
      }
    }
    this._schedule();
  }

  reset() {
    this.xs = [];
    for (const key of this.values.keys()) this.values.set(key, []);
    this.cursor = null;
    this.hoverIndex = -1;
    this._plot = null;
    this._hideTooltip();
    this._schedule();
  }

  setVisible(key, visible) {
    const series = this._seriesByKey(key);
    if (!series) return;
    series.visible = !!visible;
    this.hoverIndex = -1;
    this._hideTooltip();
    this._schedule();
  }

  setCursor(x) {
    const value = toFiniteNumber(x);
    this.cursor = value;
    this._schedule();
  }

  resize() {
    if (this._destroyed || !this.canvas) return;
    const wrapRect = this.wrap ? this.wrap.getBoundingClientRect() : this.canvas.getBoundingClientRect();
    const width = Math.max(80, Math.round(wrapRect.width));
    const height = Math.max(80, Math.round(wrapRect.height));
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    this._w = width;
    this._h = height;
    this._dpr = dpr;
    this.canvas.width = Math.max(1, Math.round(width * dpr));
    this.canvas.height = Math.max(1, Math.round(height * dpr));
    this.canvas.style.width = "100%";
    this.canvas.style.height = "100%";
    this._schedule();
  }

  _schedule() {
    if (this._raf || this._destroyed) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      if (!this._destroyed) this.draw();
    });
  }

  _computeDomain(colors) {
    const w = this._w;
    const h = this._h;
    const narrow = w < 340;
    const pad = {
      top: 16,
      right: 14,
      bottom: 30,
      left: narrow ? 44 : 56,
    };
    const plot = {
      left: pad.left,
      right: Math.max(pad.left + 20, w - pad.right),
      top: pad.top,
      bottom: Math.max(pad.top + 20, h - pad.bottom),
    };

    const visibleSeries = this.series.filter((s) => s.visible);
    const values = [];
    if (visibleSeries.length) {
      for (const series of visibleSeries) {
        const arr = this.values.get(series.key) || [];
        for (let i = 0; i < arr.length; i += 1) {
          if (arr[i] !== null) values.push(arr[i]);
        }
      }
    }
    if (!this.xs.length) return { plot, empty: this.emptyText, colors };
    if (!visibleSeries.length) return { plot, empty: "已隐藏全部曲线，点击图例重新显示", colors };
    if (!values.length) return { plot, empty: this.emptyText, colors };

    let xMin = Infinity;
    let xMax = -Infinity;
    for (let i = 0; i < this.xs.length; i += 1) {
      if (this.xs[i] < xMin) xMin = this.xs[i];
      if (this.xs[i] > xMax) xMax = this.xs[i];
    }
    if (xMax - xMin < 1e-12) {
      const padX = Math.max(Math.abs(xMin) * 0.1, 0.5);
      xMin -= padX;
      xMax += padX;
    } else {
      const span = xMax - xMin;
      xMin -= span * 0.015;
      xMax += span * 0.015;
    }

    let yMin = Infinity;
    let yMax = -Infinity;
    for (let i = 0; i < values.length; i += 1) {
      if (values[i] < yMin) yMin = values[i];
      if (values[i] > yMax) yMax = values[i];
    }
    if (yMax - yMin < 1e-12) {
      const padY = Math.abs(yMin) > 1e-9 ? Math.abs(yMin) * 0.12 : 0.5;
      yMin -= padY;
      yMax += padY;
    } else {
      const span = yMax - yMin;
      yMin -= span * 0.1;
      yMax += span * 0.1;
    }
    const targetYTicks = Math.max(3, Math.min(6, Math.floor((plot.bottom - plot.top) / 38)));
    const yStep = niceNum((yMax - yMin) / (targetYTicks - 1), true);
    const yLo = Math.floor(yMin / yStep) * yStep;
    const yHi = Math.ceil(yMax / yStep) * yStep;
    const yTicks = [];
    const count = Math.max(2, Math.round((yHi - yLo) / yStep));
    for (let i = 0; i <= count; i += 1) {
      yTicks.push(yLo + i * yStep);
    }

    const targetXTicks = Math.max(2, Math.min(6, Math.floor((plot.right - plot.left) / 86)));
    const xStep = niceNum((xMax - xMin) / Math.max(1, targetXTicks - 1), true);
    const xTicks = [];
    const startX = Math.ceil(xMin / xStep) * xStep;
    for (let v = startX, guard = 0; v <= xMax + xStep * 0.001 && guard < 20; v += xStep, guard += 1) {
      xTicks.push(v);
    }
    if (!xTicks.length) xTicks.push((xMin + xMax) / 2);

    return {
      plot,
      empty: null,
      colors,
      xMin,
      xMax,
      yMin: yLo,
      yMax: yHi,
      yTicks,
      xTicks,
      xStep,
      yStep,
    };
  }

  draw() {
    if (this._destroyed || !this.ctx) return;
    const ctx = this.ctx;
    const w = this._w;
    const h = this._h;
    if (!w || !h) return;
    const dpr = this._dpr || 1;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const colors = this._readColors();
    const domain = this._computeDomain(colors);
    this._plot = domain.plot;

    if (domain.empty) {
      this._domain = null;
      this._drawEmpty(ctx, w, h, domain, colors);
      return;
    }

    const { plot, xMin, xMax, yMin, yMax, yTicks, xTicks, xStep, yStep } = domain;
    const xToPx = (x) => plot.left + ((x - xMin) / (xMax - xMin)) * (plot.right - plot.left);
    const yToPx = (y) => plot.bottom - ((y - yMin) / (yMax - yMin)) * (plot.bottom - plot.top);
    this._xToPx = xToPx;
    this._yToPx = yToPx;
    this._domain = domain;

    ctx.save();
    ctx.lineWidth = 1;
    ctx.font = '11px "SF Mono", "JetBrains Mono", Consolas, monospace';
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";

    for (const tick of yTicks) {
      const y = Math.round(yToPx(tick)) + 0.5;
      ctx.strokeStyle = colors.grid;
      ctx.beginPath();
      ctx.moveTo(plot.left, y);
      ctx.lineTo(plot.right, y);
      ctx.stroke();
      ctx.fillStyle = colors.text;
      ctx.fillText(formatTickValue(tick, yStep), plot.left - 8, y);
    }

    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const tick of xTicks) {
      const x = Math.round(xToPx(tick)) + 0.5;
      ctx.strokeStyle = colors.grid;
      ctx.beginPath();
      ctx.moveTo(x, plot.top);
      ctx.lineTo(x, plot.bottom);
      ctx.stroke();
      ctx.fillStyle = colors.text;
      ctx.fillText(formatTickValue(tick, xStep), x, plot.bottom + 8);
    }

    ctx.strokeStyle = colors.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(plot.left + 0.5, plot.top);
    ctx.lineTo(plot.left + 0.5, plot.bottom + 0.5);
    ctx.lineTo(plot.right, plot.bottom + 0.5);
    ctx.stroke();

    const visibleSeries = this.series.filter((s) => s.visible);
    const drawColors = new Map();
    visibleSeries.forEach((series, index) => {
      const color = adjustSeriesColor(series.color, colors.dark);
      drawColors.set(series.key, color);
      const arr = this.values.get(series.key) || [];
      const points = [];
      for (let i = 0; i < arr.length; i += 1) {
        if (arr[i] === null) {
          points.push(null);
        } else {
          points.push({ x: xToPx(this.xs[i]), y: yToPx(arr[i]) });
        }
      }
      let segment = [];
      const flush = () => {
        if (segment.length >= 2) this._strokeSegment(ctx, segment, color);
        segment = [];
      };
      let firstSegment = null;
      const segments = [];
      for (const point of points) {
        if (point === null) {
          if (segment.length) {
            segments.push(segment);
            flush();
          }
        } else {
          segment.push(point);
        }
      }
      if (segment.length) {
        segments.push(segment);
        flush();
      }
      firstSegment = segments[0] || null;

      if (visibleSeries.length === 1 && firstSegment && firstSegment.length >= 2) {
        const grad = ctx.createLinearGradient(0, plot.top, 0, plot.bottom);
        grad.addColorStop(0, withAlpha(color, colors.dark ? 0.28 : 0.2));
        grad.addColorStop(1, withAlpha(color, 0));
        for (const seg of segments) {
          if (seg.length < 2) continue;
          ctx.beginPath();
          ctx.moveTo(seg[0].x, plot.bottom);
          for (const pt of seg) ctx.lineTo(pt.x, pt.y);
          ctx.lineTo(seg[seg.length - 1].x, plot.bottom);
          ctx.closePath();
          ctx.fillStyle = grad;
          ctx.fill();
        }
      }

      if (firstSegment) {
        for (const seg of segments) {
          if (seg.length >= 2) this._strokeSegment(ctx, seg, color);
        }
        const totalPoints = arr.filter((v) => v !== null).length;
        if (totalPoints <= 28) {
          ctx.fillStyle = color;
          for (const seg of segments) {
            for (const pt of seg) {
              ctx.beginPath();
              ctx.arc(pt.x, pt.y, 2.3, 0, Math.PI * 2);
              ctx.fill();
            }
          }
        }
      }

      const lastIndex = this._lastValidIndex(arr);
      if (lastIndex >= 0) {
        const lx = xToPx(this.xs[lastIndex]);
        const ly = yToPx(arr[lastIndex]);
        ctx.beginPath();
        ctx.arc(lx, ly, 6.5, 0, Math.PI * 2);
        ctx.fillStyle = withAlpha(color, 0.18);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(lx, ly, 3.2, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.strokeStyle = colors.surface;
        ctx.stroke();
      }
    });

    if (this.cursor !== null && Number.isFinite(this.cursor)) {
      if (this.cursor >= xMin && this.cursor <= xMax) {
        const cx = Math.round(xToPx(this.cursor)) + 0.5;
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = colors.guide;
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(cx, plot.top);
        ctx.lineTo(cx, plot.bottom);
        ctx.stroke();
        ctx.restore();
        const idx = nearestIndex(this.xs, this.cursor);
        if (idx >= 0) {
          for (const series of visibleSeries) {
            const value = (this.values.get(series.key) || [])[idx];
            if (value === null || value === undefined) continue;
            const color = drawColors.get(series.key);
            const py = yToPx(value);
            ctx.beginPath();
            ctx.arc(cx, py, 4, 0, Math.PI * 2);
            ctx.fillStyle = colors.surface;
            ctx.fill();
            ctx.lineWidth = 2;
            ctx.strokeStyle = color;
            ctx.stroke();
          }
        }
      }
    }

    if (this.hoverIndex >= 0 && this.hoverIndex < this.xs.length) {
      const hx = Math.round(xToPx(this.xs[this.hoverIndex])) + 0.5;
      ctx.save();
      ctx.strokeStyle = colors.guide;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(hx, plot.top);
      ctx.lineTo(hx, plot.bottom);
      ctx.stroke();
      ctx.restore();
      for (const series of visibleSeries) {
        const value = (this.values.get(series.key) || [])[this.hoverIndex];
        if (value === null || value === undefined) continue;
        const color = drawColors.get(series.key);
        const py = yToPx(value);
        ctx.beginPath();
        ctx.arc(hx, py, 3.6, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = colors.surface;
        ctx.stroke();
      }
    }
    ctx.restore();
    this._updateTooltipContent(this.hoverIndex);
  }

  _strokeSegment(ctx, segment, color) {
    ctx.beginPath();
    ctx.moveTo(segment[0].x, segment[0].y);
    for (let i = 1; i < segment.length; i += 1) {
      ctx.lineTo(segment[i].x, segment[i].y);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.stroke();
  }

  _lastValidIndex(arr) {
    for (let i = arr.length - 1; i >= 0; i -= 1) {
      if (arr[i] !== null && arr[i] !== undefined) return i;
    }
    return -1;
  }

  _drawEmpty(ctx, w, h, domain, colors) {
    const { plot } = domain;
    ctx.save();
    ctx.strokeStyle = colors.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(plot.left + 0.5, plot.top);
    ctx.lineTo(plot.left + 0.5, plot.bottom + 0.5);
    ctx.lineTo(plot.right, plot.bottom + 0.5);
    ctx.stroke();
    ctx.fillStyle = colors.text;
    ctx.font = '12.5px "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(domain.empty || this.emptyText, (plot.left + plot.right) / 2, (plot.top + plot.bottom) / 2);
    ctx.restore();
    this._hideTooltip();
  }

  _handlePointerMove(event) {
    if (!this._domain || !this._plot || !this.xs.length) {
      this._hideTooltip();
      return;
    }
    const rect = this.canvas.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const py = event.clientY - rect.top;
    const plot = this._plot;
    if (px < plot.left - 4 || px > plot.right + 4 || py < plot.top - 4 || py > plot.bottom + 4) {
      if (this.hoverIndex !== -1) {
        this.hoverIndex = -1;
        this._hideTooltip();
        this._schedule();
      }
      return;
    }
    const { xMin, xMax } = this._domain;
    const ratio = (px - plot.left) / Math.max(1, plot.right - plot.left);
    const targetX = xMin + ratio * (xMax - xMin);
    const idx = nearestIndex(this.xs, targetX);
    this._pointer = { x: px, y: py };
    if (idx !== this.hoverIndex) {
      this.hoverIndex = idx;
      this._schedule();
    } else {
      this._updateTooltipContent(idx);
      this._positionTooltip(px, py);
    }
  }

  _updateTooltipContent(index) {
    if (!this._tooltip) return;
    if (index < 0 || index >= this.xs.length || !this._domain) {
      this._hideTooltip();
      return;
    }
    const x = this.xs[index];
    const isStep = this.xLabel.includes("步");
    const xText = `${isStep ? "第" : "时间"} ${formatNumber(x, { digits: isStep ? 0 : undefined })}${isStep ? " 步" : " ps"}`;
    const tooltip = this._tooltip;
    while (tooltip.firstChild) tooltip.removeChild(tooltip.firstChild);
    const xRow = document.createElement("div");
    xRow.className = "chart-tooltip-x";
    xRow.textContent = xText;
    tooltip.appendChild(xRow);
    let rowCount = 0;
    for (const series of this.series) {
      if (!series.visible) continue;
      const value = (this.values.get(series.key) || [])[index];
      if (value === null || value === undefined) continue;
      const color = adjustSeriesColor(series.color, this._domain.colors.dark);
      const unit = series.unit ? ` ${series.unit}` : "";
      const row = document.createElement("div");
      row.className = "chart-tooltip-row";
      const dot = document.createElement("span");
      dot.className = "chart-tooltip-dot";
      dot.style.setProperty("background", color);
      const label = document.createElement("span");
      label.className = "chart-tooltip-label";
      label.textContent = series.label;
      const val = document.createElement("span");
      val.className = "chart-tooltip-val";
      val.textContent = `${this.formatValue(value)}${unit}`;
      row.append(dot, label, val);
      tooltip.appendChild(row);
      rowCount += 1;
    }
    if (!rowCount) {
      this._hideTooltip();
      return;
    }
    this._tooltip.classList.add("is-visible");
    this._tooltip.setAttribute("aria-hidden", "false");
    this._positionTooltip(this._pointer.x, this._pointer.y);
  }

  _positionTooltip(px, py) {
    if (!this._tooltip || !this.wrap) return;
    const wrapW = this.wrap.clientWidth;
    const wrapH = this.wrap.clientHeight;
    const tipW = this._tooltip.offsetWidth || 160;
    const tipH = this._tooltip.offsetHeight || 80;
    let left = px + 14;
    if (left + tipW > wrapW - 4) left = px - tipW - 14;
    left = Math.max(4, Math.min(left, wrapW - tipW - 4));
    let top = py - tipH / 2;
    top = Math.max(4, Math.min(top, wrapH - tipH - 4));
    this._tooltip.style.transform = `translate(${Math.round(left)}px, ${Math.round(top)}px)`;
  }

  _hideTooltip() {
    if (!this._tooltip) return;
    this._tooltip.classList.remove("is-visible");
    this._tooltip.setAttribute("aria-hidden", "true");
  }

  destroy() {
    this._destroyed = true;
    if (this._raf) cancelAnimationFrame(this._raf);
    if (this._observer) this._observer.disconnect();
    this.canvas.removeEventListener("pointermove", this._onMove);
    this.canvas.removeEventListener("pointerleave", this._onLeave);
    window.removeEventListener("die:themechange", this._onTheme);
    window.removeEventListener("resize", this._onWindowResize);
    if (this._tooltip) this._tooltip.remove();
  }
}

/**
 * Build a grid of chart cards grouped by observable group + unit.
 * Returns a small controller consumed by lesson.js and results.js.
 */
export function createChartBoard(container, metaList, options = {}) {
  const meta = normalizeObservablesMeta(metaList, options.samples);
  const formatValue = options.formatValue || ((v) => formatNumber(v));
  const xLabel = options.xLabel || "时间 (ps)";
  const emptyText = options.emptyText || "等待采样数据…";
  let frameSuffix = typeof options.frameSuffix === "string" ? sanitizeText(options.frameSuffix, 80) : "";
  const records = [];

  while (container.firstChild) container.removeChild(container.firstChild);

  if (!meta.length) {
    const empty = document.createElement("div");
    empty.className = "charts-empty";
    empty.textContent = options.noDataText || "此场景未定义可观测量。";
    container.appendChild(empty);
    return {
      charts: [],
      appendSample() {},
      appendSamples() {},
      clear() {},
      setCursor() {},
      setFrameSummary() {},
      resize() {},
      destroy() {},
      meta: [],
    };
  }

  const groups = new Map();
  for (const item of meta) {
    const key = `${item.group}||${item.unit || ""}`;
    if (!groups.has(key)) groups.set(key, { group: item.group, unit: item.unit || "", items: [] });
    groups.get(key).items.push(item);
  }
  const unitCountByGroup = new Map();
  for (const group of groups.values()) {
    unitCountByGroup.set(group.group, (unitCountByGroup.get(group.group) || 0) + 1);
  }

  for (const group of groups.values()) {
    const card = document.createElement("section");
    card.className = "card chart-card";

    const head = document.createElement("header");
    head.className = "chart-head";
    const headText = document.createElement("div");
    const title = document.createElement("h3");
    title.className = "chart-title";
    const splitGroup = (unitCountByGroup.get(group.group) || 0) > 1;
    if (splitGroup) {
      title.textContent = sanitizeText(
        group.items.length === 1
          ? group.items[0].label
          : `${groupTitle(group.group)} · ${group.unit || "无量纲"}`,
        64
      );
    } else {
      title.textContent = sanitizeText(groupTitle(group.group), 64);
    }
    const sub = document.createElement("p");
    sub.className = "chart-sub";
    const baseSub = `横轴 ${xLabel}${group.items.length > 1 ? ` · ${group.items.length} 条曲线` : ""}`;
    sub.textContent = frameSuffix ? `${baseSub} · ${frameSuffix}` : baseSub;
    headText.append(title, sub);
    const unitPill = document.createElement("span");
    unitPill.className = "unit-pill";
    unitPill.textContent = sanitizeText(group.unit || "无量纲", 24);
    head.append(headText, unitPill);

    const legend = document.createElement("div");
    legend.className = "chart-legend";
    const chipMap = new Map();
    for (const item of group.items) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "legend-chip";
      chip.dataset.key = item.key;
      chip.title = `点击显示 / 隐藏：${item.label}`;
      chip.setAttribute("aria-pressed", "true");
      chip.style.setProperty("--dot-color", safeHex(item.color));
      const dot = document.createElement("span");
      dot.className = "legend-dot";
      const label = document.createElement("span");
      label.className = "legend-label";
      label.textContent = item.label;
      const value = document.createElement("span");
      value.className = "legend-value";
      value.textContent = "—";
      chip.append(dot, label, value);
      legend.appendChild(chip);
      chipMap.set(item.key, { chip, valueEl: value, item });
    }

    const wrap = document.createElement("div");
    wrap.className = "chart-canvas-wrap";
    const canvas = document.createElement("canvas");
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", `${sanitizeText(groupTitle(group.group), 48)} 实时曲线`);
    wrap.appendChild(canvas);

    card.append(head, legend, wrap);
    container.appendChild(card);

    const chart = new LineChart(canvas, {
      series: group.items,
      xLabel,
      formatValue,
      emptyText,
    });
    for (const [key, entry] of chipMap.entries()) {
      entry.chip.addEventListener("click", () => {
        const series = chart.series.find((s) => s.key === key);
        if (!series) return;
        const next = !series.visible;
        chart.setVisible(key, next);
        entry.chip.classList.toggle("is-off", !next);
        entry.chip.setAttribute("aria-pressed", next ? "true" : "false");
      });
    }
    records.push({ chart, chipMap, items: group.items, card, subEl: sub, baseSub });
  }

  function appendPointsToRecords(samples) {
    if (!samples.length) return;
    for (const record of records) {
      const points = samples.map((sample) => {
        const values = {};
        for (const item of record.items) values[item.key] = observableValue(sample, item.key);
        return { x: xValueOfSample(sample), values };
      });
      record.chart.pushPoints(points);
    }
    const last = samples[samples.length - 1];
    for (const record of records) {
      for (const [key, entry] of record.chipMap.entries()) {
        const value = observableValue(last, key);
        entry.valueEl.textContent = value === null ? "—" : formatValue(value);
      }
    }
  }

  return {
    meta,
    charts: records.map((r) => r.chart),
    appendSample(sample) {
      appendPointsToRecords([sample]);
    },
    appendSamples(samples) {
      if (Array.isArray(samples) && samples.length) appendPointsToRecords(samples);
    },
    clear() {
      for (const record of records) {
        record.chart.reset();
        for (const entry of record.chipMap.values()) entry.valueEl.textContent = "—";
      }
    },
    setCursor(x) {
      for (const record of records) record.chart.setCursor(x);
    },
    setFrameSummary(text) {
      const next = sanitizeText(text || "", 80);
      if (next === frameSuffix) return;
      frameSuffix = next;
      for (const record of records) {
        if (record.subEl) {
          record.subEl.textContent = frameSuffix ? `${record.baseSub} · ${frameSuffix}` : record.baseSub;
        }
      }
    },
    resize() {
      for (const record of records) record.chart.resize();
    },
    destroy() {
      for (const record of records) record.chart.destroy();
    },
  };
}
