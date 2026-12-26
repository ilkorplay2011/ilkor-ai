/* Ilkor AI — Chart Studio: генератор кода Matplotlib, Pyodide Worker, превью и экспорт (PNG/SVG/PY). */
"use strict";

function generateMatplotlibCode() {
  const headers = state.table.headers.map((h, idx) => String(h || "").trim() || `Col ${idx + 1}`);
  const xHeader = headers[0];
  const yHeaders = headers.slice(1);
  const categories = state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${idx + 1}`);
  const seriesArrays = yHeaders.map((_, sIdx) =>
    state.table.rows.map((row) => {
      const parsed = parseNumericValue(row[sIdx + 1]);
      return parsed === null ? 0 : parsed;
    })
  );

  syncSeriesColors(false);
  const fallbackPalette = getActivePaletteColors();
  const effectiveColors = state.settings.seriesColors.length
    ? [...state.settings.seriesColors]
    : [...fallbackPalette];
  const cmapName = HEATMAP_CMAPS[state.settings.palette] || "YlGnBu";
  const [figW, figH] = ASPECT_FIGSIZE[state.settings.aspectRatio] || ASPECT_FIGSIZE["16:9"];
  const appearance = resolveCanvasAppearance();
  const fillAlphaPy = (Math.max(20, Math.min(100, Number(state.settings.fillAlpha) || 85)) / 100).toFixed(2);
  const chartType = state.settings.chartType;
  const showGrid = Boolean(state.settings.grid);
  const showLegend = Boolean(state.settings.legend);
  const showValues = Boolean(state.settings.values);
  const useLogX = Boolean(state.settings.logX);
  const useLogY = Boolean(state.settings.logY);
  const useTrend = Boolean(state.settings.trendLine);
  const isPolar = chartType === "radar";
  const isPieLike = chartType === "pie" || chartType === "donut";
  const isHeatmap = chartType === "heatmap";

  const lines = [
    "import matplotlib.pyplot as plt",
    "import numpy as np",
    "",
    `categories = ${JSON.stringify(categories)}`,
    `series_names = ${JSON.stringify(yHeaders)}`,
    `series_data = ${JSON.stringify(seriesArrays)}`,
    `colors = ${JSON.stringify(effectiveColors)}`,
    `fill_alpha = ${fillAlphaPy}`,
    "",
    `fig_bg = ${pyStr(appearance.figBg)}`,
    `ax_bg = ${pyStr(appearance.axBg)}`,
    `text_color = ${pyStr(appearance.textColor)}`,
    `grid_color = ${pyStr(appearance.gridColor)}`,
    `spine_color = ${pyStr(appearance.spineColor)}`,
    "",
    'plt.rcParams["figure.facecolor"] = fig_bg',
    'plt.rcParams["axes.facecolor"] = ax_bg',
    'plt.rcParams["savefig.facecolor"] = fig_bg',
    "",
    isPolar
      ? `fig, ax = plt.subplots(figsize=(${figW}, ${figH}), subplot_kw={"polar": True})`
      : `fig, ax = plt.subplots(figsize=(${figW}, ${figH}))`,
    "fig.patch.set_facecolor(fig_bg)",
    "ax.set_facecolor(ax_bg)",
    useLogX && (chartType === "line" || chartType === "area" || chartType === "bar" || chartType === "stacked_bar")
      ? "x_idx = np.arange(1, len(categories) + 1)"
      : "x_idx = np.arange(len(categories))",
    "",
  ];

  if (chartType === "line" || chartType === "area") {
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push('    ax.plot(x_idx, vals, marker="o", linewidth=2.3, markersize=6, color=c, label=name, zorder=3)');
    if (chartType === "area") {
      lines.push("    ax.fill_between(x_idx, vals, 0, color=c, alpha=fill_alpha, zorder=2)");
    }
    if (useTrend) {
      lines.push("    if len(x_idx) >= 2:");
      lines.push("        coef = np.polyfit(x_idx, np.array(vals, dtype=float), 1)");
      lines.push("        trend_y = np.polyval(coef, x_idx)");
      lines.push('        ax.plot(x_idx, trend_y, linestyle="--", linewidth=1.6, alpha=0.85, color=c, label=f"{name} (trend)", zorder=4)');
    }
    if (showValues) {
      lines.push("    for xi, yi in zip(x_idx, vals):");
      lines.push('        ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=text_color)');
    }
    lines.push("ax.set_xticks(x_idx)");
    lines.push("ax.set_xticklabels(categories)");
  } else if (chartType === "bar") {
    lines.push("n_series = max(1, len(series_data))");
    lines.push("bar_w = 0.78 / n_series");
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push("    offsets = x_idx + (i - (n_series - 1) / 2.0) * bar_w");
    lines.push('    bars = ax.bar(offsets, vals, width=bar_w * 0.92, color=c, alpha=fill_alpha, label=name, zorder=3)');
    if (showValues) {
      lines.push("    for b in bars:");
      lines.push("        h = b.get_height()");
      lines.push('        ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 4), ha="center", va="bottom", fontsize=8.5, color=text_color)');
    }
    lines.push("ax.set_xticks(x_idx)");
    lines.push("ax.set_xticklabels(categories)");
  } else if (chartType === "combo") {
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push("    if i == 0:");
    lines.push('        bars = ax.bar(x_idx, vals, width=0.58, color=c, alpha=fill_alpha, label=name, zorder=2)');
    if (showValues) {
      lines.push("        for b in bars:");
      lines.push("            h = b.get_height()");
      lines.push('            ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 4), ha="center", va="bottom", fontsize=8.5, color=text_color)');
    }
    lines.push("    else:");
    lines.push('        ax.plot(x_idx, vals, marker="o", linewidth=2.4, markersize=6, color=c, label=name, zorder=4)');
    if (showValues) {
      lines.push("        for xi, yi in zip(x_idx, vals):");
      lines.push('            ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=text_color)');
    }
    lines.push("ax.set_xticks(x_idx)");
    lines.push("ax.set_xticklabels(categories)");
  } else if (chartType === "stacked_bar") {
    lines.push("bottom_acc = np.zeros(len(categories), dtype=float)");
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push("    vals_arr = np.array(vals, dtype=float)");
    lines.push('    bars = ax.bar(x_idx, vals_arr, width=0.62, bottom=bottom_acc, color=c, alpha=fill_alpha, label=name, zorder=3)');
    if (showValues) {
      lines.push("    for b, base_v in zip(bars, bottom_acc):");
      lines.push("        h = b.get_height()");
      lines.push("        if h != 0:");
      lines.push('            ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, base_v + h / 2.0), ha="center", va="center", fontsize=8.0, color="#ffffff")');
    }
    lines.push("    bottom_acc = bottom_acc + np.maximum(0.0, vals_arr)");
    lines.push("ax.set_xticks(x_idx)");
    lines.push("ax.set_xticklabels(categories)");
  } else if (chartType === "barh") {
    lines.push("n_series = max(1, len(series_data))");
    lines.push("bar_h = 0.78 / n_series");
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push("    offsets = x_idx + (i - (n_series - 1) / 2.0) * bar_h");
    lines.push('    bars = ax.barh(offsets, vals, height=bar_h * 0.92, color=c, alpha=fill_alpha, label=name, zorder=3)');
    if (showValues) {
      lines.push("    for b in bars:");
      lines.push("        w = b.get_width()");
      lines.push('        ax.annotate(f"{w:g}", (w, b.get_y() + b.get_height() / 2.0), textcoords="offset points", xytext=(5, 0), ha="left", va="center", fontsize=8.5, color=text_color)');
    }
    lines.push("ax.set_yticks(x_idx)");
    lines.push("ax.set_yticklabels(categories)");
    lines.push("ax.invert_yaxis()");
  } else if (isPieLike) {
    const wedgeWidth = chartType === "donut" ? '"width": 0.42, ' : "";
    const pctDist = chartType === "donut" ? ", pctdistance=0.78" : "";
    lines.push("raw_vals = series_data[0] if series_data else [1]");
    lines.push("safe_pairs = [(lbl, max(0.0, float(v)), colors[idx % len(colors)]) for idx, (lbl, v) in enumerate(zip(categories, raw_vals)) if float(v) > 0]");
    lines.push("if not safe_pairs:");
    lines.push('    safe_pairs = [("Data", 1.0, colors[0])]');
    lines.push("pie_labels = [p[0] for p in safe_pairs]");
    lines.push("pie_vals = [p[1] for p in safe_pairs]");
    lines.push("pie_colors = [p[2] for p in safe_pairs]");
    lines.push(
      `wedges, texts, autotexts = ax.pie(pie_vals, labels=pie_labels, colors=pie_colors, autopct=${
        showValues ? '"%1.1f%%"' : '"%1.0f%%"'
      }${pctDist}, startangle=90, wedgeprops={${wedgeWidth}"linewidth": 1.4, "edgecolor": fig_bg, "alpha": fill_alpha})`
    );
    lines.push("for t in texts:");
    lines.push("    t.set_color(text_color)");
    lines.push('for at in autotexts:\n    at.set_color("#ffffff")\n    at.set_fontsize(8.5)');
    lines.push('ax.axis("equal")');
  } else if (chartType === "scatter") {
    const numericXs = categories.map(parseNumericValue);
    const allNumericX = numericXs.length > 0 && numericXs.every((n) => n !== null);
    if (allNumericX) {
      lines.push(`x_vals = np.array(${JSON.stringify(numericXs)}, dtype=float)`);
    } else {
      lines.push(useLogX ? "x_vals = np.arange(1, len(categories) + 1, dtype=float)" : "x_vals = x_idx.astype(float)");
    }
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push('    ax.scatter(x_vals, vals, s=78, alpha=fill_alpha, color=c, label=name, zorder=3)');
    if (useTrend) {
      lines.push("    if len(x_vals) >= 2:");
      lines.push("        coef = np.polyfit(x_vals, np.array(vals, dtype=float), 1)");
      lines.push("        x_line = np.linspace(np.min(x_vals), np.max(x_vals), 50)");
      lines.push("        y_line = np.polyval(coef, x_line)");
      lines.push('        ax.plot(x_line, y_line, linestyle="--", linewidth=1.6, alpha=0.85, color=c, label=f"{name} (trend)", zorder=4)');
    }
    if (showValues) {
      lines.push("    for xi, yi in zip(x_vals, vals):");
      lines.push('        ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8, color=text_color)');
    }
    if (!allNumericX) {
      lines.push("ax.set_xticks(x_vals)");
      lines.push("ax.set_xticklabels(categories)");
    }
  } else if (chartType === "hist") {
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push('    counts, bins, patches = ax.hist(vals, bins="auto", alpha=fill_alpha, color=c, edgecolor=fig_bg, label=name, zorder=3)');
    if (showValues) {
      lines.push("    for p in patches:");
      lines.push("        h = p.get_height()");
      lines.push("        if h > 0:");
      lines.push('            ax.annotate(f"{int(h)}", (p.get_x() + p.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 3), ha="center", fontsize=8, color=text_color)');
    }
  } else if (chartType === "radar") {
    lines.push("n_vars = max(1, len(categories))");
    lines.push("angles = np.linspace(0, 2 * np.pi, n_vars, endpoint=False).tolist()");
    lines.push("angles_closed = angles + angles[:1]");
    lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
    lines.push("    c = colors[i % len(colors)]");
    lines.push("    vals_closed = list(vals) + list(vals[:1])");
    lines.push('    ax.plot(angles_closed, vals_closed, marker="o", linewidth=2.0, color=c, label=name)');
    lines.push("    ax.fill(angles_closed, vals_closed, color=c, alpha=fill_alpha)");
    lines.push("ax.set_xticks(angles)");
    lines.push("ax.set_xticklabels(categories, color=text_color, fontsize=9)");
    lines.push("ax.tick_params(axis=\"y\", colors=text_color, labelsize=8)");
    lines.push('ax.spines["polar"].set_color(spine_color)');
    if (showGrid) {
      lines.push('ax.grid(True, linestyle="--", alpha=0.5, color=grid_color)');
    } else {
      lines.push("ax.grid(False)");
    }
  } else if (chartType === "boxplot") {
    lines.push('bp = ax.boxplot(series_data, patch_artist=True, widths=0.52)');
    lines.push('for i, box in enumerate(bp["boxes"]):');
    lines.push("    box.set_facecolor(colors[i % len(colors)])");
    lines.push("    box.set_alpha(fill_alpha)");
    lines.push("    box.set_edgecolor(spine_color)");
    lines.push('for key in ("whiskers", "caps"):');
    lines.push("    for elem in bp[key]:");
    lines.push("        elem.set_color(text_color)");
    lines.push('for med in bp["medians"]:');
    lines.push("    med.set_color(text_color)");
    lines.push("    med.set_linewidth(2.0)");
    lines.push("ax.set_xticks(np.arange(1, len(series_names) + 1))");
    lines.push("ax.set_xticklabels(series_names)");
    if (showValues) {
      lines.push("for i, vals in enumerate(series_data, start=1):");
      lines.push("    if vals:");
      lines.push("        med_v = float(np.median(vals))");
      lines.push('        ax.annotate(f"{med_v:g}", (i, med_v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5, color=text_color)');
    }
  } else if (chartType === "heatmap") {
    lines.push("mat = np.array(series_data, dtype=float).T");
    lines.push(`im = ax.imshow(mat, aspect="auto", cmap=${pyStr(cmapName)})`);
    lines.push("cbar = fig.colorbar(im, ax=ax)");
    lines.push("cbar.ax.yaxis.set_tick_params(color=text_color)");
    lines.push("plt.setp(cbar.ax.get_yticklabels(), color=text_color)");
    lines.push("ax.set_xticks(np.arange(len(series_names)))");
    lines.push("ax.set_xticklabels(series_names)");
    lines.push("ax.set_yticks(np.arange(len(categories)))");
    lines.push("ax.set_yticklabels(categories)");
    if (showValues) {
      lines.push("v_mid = (float(np.min(mat)) + float(np.max(mat))) / 2.0 if mat.size else 0.0");
      lines.push("for r_i in range(mat.shape[0]):");
      lines.push("    for c_i in range(mat.shape[1]):");
      lines.push("        cell_v = float(mat[r_i, c_i])");
      lines.push('        txt_c = "#ffffff" if cell_v >= v_mid else "#0f172a"');
      lines.push('        ax.text(c_i, r_i, f"{cell_v:g}", ha="center", va="center", fontsize=9, fontweight="600", color=txt_c)');
    }
  }

  const titleText = String(state.settings.title || "").trim();
  const xLabelText = String(state.settings.xlabel || "").trim() || xHeader;
  const yLabelText = String(state.settings.ylabel || "").trim() || (yHeaders[0] || "");

  if (titleText) {
    lines.push(`ax.set_title(${pyStr(titleText)}, fontsize=13, fontweight="bold", pad=12, color=text_color)`);
  }

  if (!isPieLike && !isPolar && !isHeatmap) {
    if (chartType === "barh") {
      lines.push(`ax.set_xlabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
      lines.push(`ax.set_ylabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
    } else if (chartType === "boxplot") {
      lines.push(`ax.set_xlabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
      lines.push(`ax.set_ylabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
    } else {
      lines.push(`ax.set_xlabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
      lines.push(`ax.set_ylabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
    }
    if (useLogX) {
      if (chartType === "scatter") {
        lines.push('ax.set_xscale("log" if np.min(x_vals) > 0 else "symlog")');
      } else if (chartType === "barh" || chartType === "hist") {
        lines.push("_all_x = [float(v) for s in series_data for v in s]");
        lines.push('ax.set_xscale("log" if (_all_x and min(_all_x) > 0) else "symlog")');
      } else {
        lines.push('ax.set_xscale("log" if np.min(x_idx) > 0 else "symlog")');
      }
    }
    if (useLogY && chartType !== "barh") {
      lines.push("_all_y = [float(v) for s in series_data for v in s]");
      lines.push('ax.set_yscale("log" if (_all_y and min(_all_y) > 0) else "symlog")');
    }
    if (showGrid) {
      lines.push('ax.grid(True, linestyle="--", alpha=0.55, color=grid_color, zorder=0)');
    }
    lines.push("ax.tick_params(colors=text_color)");
    lines.push('ax.spines["top"].set_visible(False)');
    lines.push('ax.spines["right"].set_visible(False)');
    lines.push('ax.spines["left"].set_color(spine_color)');
    lines.push('ax.spines["bottom"].set_color(spine_color)');
  } else if (isHeatmap) {
    lines.push("ax.tick_params(colors=text_color)");
    lines.push('for sp in ax.spines.values():\n    sp.set_color(spine_color)');
  }

  if (showLegend && !isHeatmap && chartType !== "boxplot" && (isPieLike || yHeaders.length > 0)) {
    if (isPieLike) {
      lines.push('leg = ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)');
    } else {
      lines.push("leg = ax.legend(frameon=False)");
    }
    lines.push("for txt in leg.get_texts():");
    lines.push("    txt.set_color(text_color)");
  }

  lines.push("plt.tight_layout()");
  lines.push("plt.show()");
  return lines.join("\n");
}

function setStatus(statusClass, text) {
  if (!el.renderStatus) return;
  el.renderStatus.className = `charts-status-badge${statusClass ? ` ${statusClass}` : ""}`;
  el.renderStatus.textContent = text;
}

function updateWarmupUI(show, titleText = "") {
  if (!el.warmupBox) return;
  el.warmupBox.classList.toggle("hidden", !show);
  if (show && titleText && el.warmupTitle) {
    el.warmupTitle.textContent = titleText;
  }
}

const RUN_TIMEOUT_MS = 60000;
const LOAD_TIMEOUT_MS = 180000;
let runWatchdog = null;

function clearRunWatchdog() {
  if (runWatchdog) {
    clearTimeout(runWatchdog);
    runWatchdog = null;
  }
}

function armRunWatchdog(ms, runId) {
  clearRunWatchdog();
  runWatchdog = setTimeout(() => {
    runWatchdog = null;
    if (state.activeRunId !== runId) return;
    // The worker is stuck (e.g. infinite loop or stalled CDN): kill it and recover.
    const stuck = state.worker;
    state.worker = null;
    state.pyodideReady = false;
    state.matplotlibReady = false;
    if (stuck) {
      try {
        stuck.terminate();
      } catch {
        // Ignore cleanup errors
      }
    }
    const wasHdRun = state.activeRunHd;
    state.isRendering = false;
    state.activeRunId = null;
    state.activeRunHd = false;
    if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
    updateWarmupUI(false);
    setStatus("is-error", tr("charts.status_error"));
    showConsole(tr("charts.run_timeout"), true);
    if (wasHdRun) state.cachedHdPng = "";
    flushQueuedRun();
  }, ms);
}

function ensureWorker() {
  if (state.worker) return state.worker;
  const worker = new Worker("/static/js/pyodide-worker.js");
  worker.onmessage = (event) => {
    if (state.worker !== worker) return;
    const data = event && event.data ? event.data : {};
    if (data.runId !== state.activeRunId) return;

    if (data.type === "status") {
      armRunWatchdog(data.status === "running" ? RUN_TIMEOUT_MS : LOAD_TIMEOUT_MS, data.runId);
      if (data.status === "loading") {
        setStatus("is-loading", tr("charts.status_loading_py"));
        updateWarmupUI(state.lastPngs.length === 0, tr("charts.warmup_title"));
      } else if (data.status === "loading_matplotlib") {
        state.pyodideReady = true;
        setStatus("is-loading", tr("charts.status_loading_mpl"));
        updateWarmupUI(state.lastPngs.length === 0, tr("charts.status_loading_mpl"));
      } else {
        state.pyodideReady = true;
        state.matplotlibReady = true;
        setStatus("is-loading", tr("charts.status_rendering"));
        updateWarmupUI(false);
      }
      return;
    }

    if (data.type === "done" || data.type === "error") {
      clearRunWatchdog();
      const wasHdRun = state.activeRunHd;
      state.isRendering = false;
      state.activeRunId = null;
      state.activeRunHd = false;
      updateWarmupUI(false);

      const images = Array.isArray(data.images) ? data.images : [];
      const svgs = Array.isArray(data.svgs) ? data.svgs : [];
      const stdout = String(data.stdout || "").trim();
      const stderr = String(data.stderr || data.error || "").trim();
      const isErr = data.type === "error";

      if (wasHdRun) {
        if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
        if (!isErr && images.length > 0) {
          state.cachedHdPng = images[0];
          state.cachedHdCode = state.lastRenderedCode;
          triggerDataUrlDownload(images[0], "chart-hd.png");
          setStatus("is-ready", tr("charts.status_ready", { ms: Number(data.durationMs || 0) }));
        } else {
          setStatus("is-error", tr("charts.status_error"));
          showConsole(stderr || stdout, true);
        }
        flushQueuedRun();
        return;
      }

      if (images.length > 0) {
        state.lastPngs = images;
        state.lastSvgs = svgs;
        renderPreviewImages(images);
      } else if (isErr) {
        // Keep the last good PNG visible, but never export a stale SVG for it.
        state.lastSvgs = [];
      } else {
        // Successful run that produced no figure: drop the previous chart.
        state.lastPngs = [];
        state.lastSvgs = [];
        renderPreviewImages([]);
      }

      if (isErr) {
        setStatus("is-error", tr("charts.status_error"));
        showConsole(stderr || stdout, true);
      } else {
        setStatus("is-ready", tr("charts.status_ready", { ms: Number(data.durationMs || 0) }));
        showConsole(stderr ? `${stdout}\n${stderr}`.trim() : stdout, false);
      }

      if (data.loadError && state.worker === worker) {
        try {
          worker.terminate();
        } catch {
          // Ignore cleanup errors
        }
        state.worker = null;
      }

      flushQueuedRun();
    }
  };

  worker.onerror = () => {
    clearRunWatchdog();
    if (state.worker === worker) {
      state.worker = null;
      state.pyodideReady = false;
      state.matplotlibReady = false;
    }
    try {
      worker.terminate();
    } catch {
      // Ignore cleanup errors
    }
    state.isRendering = false;
    state.activeRunId = null;
    state.activeRunHd = false;
    if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
    updateWarmupUI(false);
    setStatus("is-error", tr("charts.status_error"));
    showConsole(tr("code_runner.worker_error"), true);
    flushQueuedRun();
  };

  state.worker = worker;
  return worker;
}

function flushQueuedRun() {
  if (!state.queuedRun || state.isRendering) return;
  const nextRun = state.queuedRun;
  state.queuedRun = null;
  executeCodeInWorker(nextRun.code, nextRun.options);
}

function renderPreviewImages(images) {
  if (!el.imagesWrap || !el.emptyState) return;
  el.imagesWrap.innerHTML = "";
  if (!images || images.length === 0) {
    el.imagesWrap.classList.add("hidden");
    el.emptyState.classList.remove("hidden");
    return;
  }
  el.emptyState.classList.add("hidden");
  el.imagesWrap.classList.remove("hidden");
  images.forEach((src) => {
    const img = document.createElement("img");
    img.className = "charts-preview-img";
    img.src = src;
    img.alt = tr("code_runner.chart_alt");
    el.imagesWrap.appendChild(img);
  });
}

function showConsole(text, isError) {
  if (!el.consoleBox || !el.consoleOutput) return;
  const clean = String(text || "").trim();
  if (!clean) {
    el.consoleBox.classList.add("hidden");
    el.consoleOutput.textContent = "";
    return;
  }
  el.consoleBox.classList.remove("hidden");
  el.consoleOutput.className = `charts-console-pre${isError ? " is-error" : ""}`;
  el.consoleOutput.textContent = clean;
}

function executeCodeInWorker(code, options = {}) {
  const cleanCode = String(code || "");
  if (!cleanCode.trim()) return;
  const dpi = Number(options.dpi || 150);
  const includeSvg = options.includeSvg !== undefined ? Boolean(options.includeSvg) : true;
  const hdDownload = Boolean(options.hdDownload);

  if (state.isRendering) {
    state.queuedRun = { code: cleanCode, options: { dpi, includeSvg, hdDownload } };
    return;
  }

  const worker = ensureWorker();
  const runId = ++state.runSeq;
  state.activeRunId = runId;
  state.activeRunHd = hdDownload;
  state.isRendering = true;
  state.lastRenderedCode = cleanCode;

  if (!state.pyodideReady) {
    setStatus("is-loading", tr("charts.status_loading_py"));
    updateWarmupUI(state.lastPngs.length === 0, tr("charts.warmup_title"));
  } else {
    setStatus("is-loading", tr("charts.status_rendering"));
  }

  armRunWatchdog(state.pyodideReady ? RUN_TIMEOUT_MS : LOAD_TIMEOUT_MS, runId);
  worker.postMessage({
    type: "run",
    runId,
    code: cleanCode,
    dpi,
    include_svg: includeSvg,
  });
}

function syncCodeFromBuilder(immediate = false) {
  if (state.isCustomCodeMode) return;
  const generated = generateMatplotlibCode();
  if (el.codeEditor) {
    el.codeEditor.value = generated;
  }
  state.cachedHdPng = "";
  state.cachedHdCode = "";
  scheduleProjectAutosave();
  if (immediate) {
    executeCodeInWorker(generated, { dpi: 150, includeSvg: true });
  }
}

function onBuilderMutated() {
  scheduleProjectAutosave();
  if (state.isCustomCodeMode) return;
  if (state.debounceTimer) {
    clearTimeout(state.debounceTimer);
  }
  state.debounceTimer = setTimeout(() => {
    state.debounceTimer = null;
    syncCodeFromBuilder(true);
  }, DEBOUNCE_MS);
}

function resetToBuilderAndRender() {
  if (state.debounceTimer) {
    clearTimeout(state.debounceTimer);
    state.debounceTimer = null;
  }
  setCustomCodeMode(false);
  syncCodeFromBuilder(true);
  scheduleProjectAutosave();
}

function triggerDataUrlDownload(dataUrl, filename) {
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  triggerDataUrlDownload(url, filename);
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function handleDownloadHdPng() {
  const code = el.codeEditor ? el.codeEditor.value : "";
  if (!code.trim()) {
    showToast(tr("charts.png_unavailable"));
    return;
  }
  if (state.cachedHdPng && state.cachedHdCode === code) {
    triggerDataUrlDownload(state.cachedHdPng, "chart-hd.png");
    return;
  }
  if (el.downloadPngBtn) el.downloadPngBtn.disabled = true;
  setStatus("is-loading", tr("charts.rendering_hd"));
  executeCodeInWorker(code, { dpi: 300, includeSvg: false, hdDownload: true });
}

function handleDownloadSvg() {
  if (!state.lastSvgs || state.lastSvgs.length === 0 || !state.lastSvgs[0]) {
    showToast(tr("charts.svg_unavailable"));
    return;
  }
  const blob = new Blob([state.lastSvgs[0]], { type: "image/svg+xml;charset=utf-8" });
  triggerBlobDownload(blob, "chart.svg");
}

function handleDownloadPy() {
  const code = el.codeEditor ? el.codeEditor.value : "";
  const blob = new Blob([code], { type: "text/x-python;charset=utf-8" });
  triggerBlobDownload(blob, "chart.py");
}

function switchTab(tabName) {
  state.activeTab = tabName === "code" ? "code" : "chart";
  el.tabButtons.forEach((btn) => {
    const active = btn.dataset.tab === state.activeTab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  if (el.tabPanelChart) el.tabPanelChart.classList.toggle("hidden", state.activeTab !== "chart");
  if (el.tabPanelCode) el.tabPanelCode.classList.toggle("hidden", state.activeTab !== "code");
}
