/* Ilkor AI — Chart Studio: AI-ассистент, выбор модели/размышлений, SSE-поток и применение сгенерированных графиков. */
"use strict";

function parseSseBlock(rawBlock) {
  const lines = String(rawBlock || "").split(/\r?\n/);
  let eventName = "message";
  const dataLines = [];
  lines.forEach((line) => {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  });
  if (dataLines.length === 0) return null;
  try {
    return { event: eventName, data: JSON.parse(dataLines.join("\n")) };
  } catch {
    return null;
  }
}

function extractPythonFromAiReply(rawReply) {
  const cleaned = String(rawReply || "")
    .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
    .trim();
  if (!cleaned) return "";

  const taggedBlock = /```(?:python|py)\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
  if (taggedBlock && taggedBlock[1] && taggedBlock[1].trim()) {
    return taggedBlock[1].trim();
  }

  const plainBlock = /```\s*\r?\n([\s\S]*?)```/.exec(cleaned);
  if (plainBlock && plainBlock[1] && plainBlock[1].trim()) {
    return plainBlock[1].trim();
  }

  if (/^\s*(?:import\s+(?:matplotlib|numpy|pylab)|from\s+matplotlib|plt\.|fig\s*,)/m.test(cleaned)) {
    return cleaned.replace(/^```[a-zA-Z]*\s*/i, "").replace(/```$/i, "").trim();
  }
  return "";
}

function extractChartJsonFromAiReply(rawReply) {
  const cleaned = String(rawReply || "")
    .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
    .replace(/<(?:think|thinking|thought)>[\s\S]*$/gi, "")
    .trim();
  if (!cleaned) return null;

  const candidates = [];
  const fencedJson = /```(?:json)?\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
  if (fencedJson && fencedJson[1]) {
    candidates.push(fencedJson[1].trim());
  }
  candidates.push(cleaned);

  const firstBrace = cleaned.indexOf("{");
  const lastBrace = cleaned.lastIndexOf("}");
  if (firstBrace !== -1 && lastBrace > firstBrace) {
    candidates.push(cleaned.slice(firstBrace, lastBrace + 1));
  }

  for (const candidate of candidates) {
    try {
      const parsed = JSON.parse(candidate);
      if (
        parsed &&
        typeof parsed === "object" &&
        !Array.isArray(parsed) &&
        (Array.isArray(parsed.categories) || Array.isArray(parsed.series_data))
      ) {
        return parsed;
      }
    } catch {
      // Try next candidate
    }
  }
  return null;
}

function normalizeAiChartType(rawType) {
  const t = String(rawType || "bar").trim().toLowerCase();
  const aliasMap = {
    column: "bar",
    columns: "bar",
    vertical_bar: "bar",
    horizontal: "barh",
    horizontal_bar: "barh",
    doughnut: "donut",
    stacked: "stacked_bar",
    stacked_column: "stacked_bar",
    histogram: "hist",
    box: "boxplot",
    bar_line: "combo",
    combined: "combo",
  };
  const resolved = aliasMap[t] || t;
  const supported = new Set([
    "line",
    "bar",
    "barh",
    "area",
    "stacked_bar",
    "pie",
    "donut",
    "scatter",
    "hist",
    "radar",
    "boxplot",
    "heatmap",
    "combo",
  ]);
  return supported.has(resolved) ? resolved : "bar";
}

function applyAiChartJson(spec) {
  if (!spec || typeof spec !== "object") return false;

  const rawCategories = Array.isArray(spec.categories) ? spec.categories : [];
  const categories = rawCategories
    .map((c, idx) => String(c ?? "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`)
    .slice(0, 80);

  let rawSeriesData = Array.isArray(spec.series_data) ? spec.series_data : [];
  if (rawSeriesData.length > 0 && !Array.isArray(rawSeriesData[0])) {
    rawSeriesData = [rawSeriesData];
  }

  const fallbackCategories =
    categories.length > 0
      ? categories
      : state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`);
  const catCount = Math.max(1, fallbackCategories.length);

  if (rawSeriesData.length === 0) {
    rawSeriesData = [new Array(catCount).fill(0)];
  }

  const rawNames = Array.isArray(spec.series_names) ? spec.series_names : [];
  const seriesNames = rawSeriesData.map((_, idx) => {
    const candidate = rawNames[idx] !== undefined ? String(rawNames[idx]).trim() : "";
    return candidate || `${tr("charts.table_col_prefix")} ${idx + 1}`;
  });

  const normalizedSeries = rawSeriesData.map((arr) =>
    Array.from({ length: catCount }, (_, cIdx) => {
      const rawVal = Array.isArray(arr) ? arr[cIdx] : 0;
      if (typeof rawVal === "number" && Number.isFinite(rawVal)) return rawVal;
      const cleanedNum = String(rawVal ?? "0")
        .replace(/\s+/g, "")
        .replace(/[%$€£₽]/g, "")
        .replace(",", ".");
      const parsed = Number(cleanedNum);
      return Number.isFinite(parsed) ? parsed : 0;
    })
  );

  const xLabel = String(spec.x_label ?? spec.xlabel ?? state.settings.xlabel ?? "").trim() || `${tr("charts.col_placeholder")} 1`;
  const yLabel = String(spec.y_label ?? spec.ylabel ?? state.settings.ylabel ?? "").trim() || seriesNames[0];
  const nextTitle = String(spec.title ?? state.settings.title ?? "").trim();

  state.activeTemplate = "";
  state.settings.chartType = normalizeAiChartType(spec.chart_type || spec.chartType || state.settings.chartType);
  if (nextTitle) state.settings.title = nextTitle;
  state.settings.xlabel = xLabel;
  state.settings.ylabel = yLabel;

  state.table.headers = [xLabel, ...seriesNames];
  state.table.rows = fallbackCategories.map((cat, rIdx) => [
    cat,
    ...normalizedSeries.map((serArr) => String(serArr[rIdx] ?? 0)),
  ]);

  syncSeriesColors(false);
  setCustomCodeMode(false);
  syncSettingsUI();
  renderTable();
  syncCodeFromBuilder(true);
  return true;
}

function setAiStatus(text, kind = "") {
  if (!el.aiStatus) return;
  if (!text) {
    el.aiStatus.className = "charts-ai-status hidden";
    el.aiStatus.textContent = "";
    return;
  }
  el.aiStatus.className = `charts-ai-status${kind ? ` is-${kind}` : ""}`;
  el.aiStatus.textContent = text;
}

const STUDIO_MODEL_CATALOG = [
  {
    id: "auto",
    shortKey: "slides.ai_model_auto_short",
    fullKey: "model.auto_name",
    tierKey: "slides.ai_model_tier_auto",
    tierClass: "tier-auto",
    descProKey: "model.auto_desc_pro",
    descFreeKey: "model.auto_desc_free",
  },
  {
    id: "ilkor-1.5-flash-lite",
    shortKey: "slides.ai_model_flash_lite_short",
    fullName: "Ilkor AI 1.5 Flash-Lite",
    tierKey: "slides.ai_model_tier_lite",
    tierClass: "tier-lite",
    descKey: "model.desc_flash_lite_15",
  },
  {
    id: "ilkor-flash",
    shortKey: "charts.ai_model_flash",
    fullName: "Ilkor AI 1.5 Flash",
    tierKey: "slides.ai_model_tier_fast",
    tierClass: "tier-fast",
    descKey: "model.desc_flash",
  },
  {
    id: "ilkor-pro",
    shortKey: "charts.ai_model_pro",
    fullName: "Ilkor AI 1.0 Pro",
    tierKey: "slides.ai_model_tier_pro",
    tierClass: "tier-pro",
    descKey: "model.desc_pro",
  },
];

function createCheckIconSvg(cls) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", cls);
  svg.setAttribute("width", "14");
  svg.setAttribute("height", "14");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2.25");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  poly.setAttribute("points", "20 6 9 17 4 12");
  svg.appendChild(poly);
  return svg;
}

function getCatalogModelEntry(modelId) {
  return STUDIO_MODEL_CATALOG.find((m) => m.id === modelId) || STUDIO_MODEL_CATALOG[2];
}

function formatStudioQuotaLabel(modelId) {
  if (modelId === "auto") return "";
  const meta = state.modelsMeta && state.modelsMeta[modelId];
  if (!meta) return "";
  if (meta.locked) return tr("model.lock_title");
  const q = meta.quota;
  if (!q) return "";
  if (q.unlimited || state.isAdmin) return tr("model.unlimited");
  if (Number.isFinite(q.limit) && Number.isFinite(q.remaining)) {
    return `${q.remaining}/${q.limit}`;
  }
  return "";
}

function positionChartsPopover(triggerEl, popoverEl) {
  if (!triggerEl || !popoverEl) return;
  popoverEl.style.visibility = "hidden";
  popoverEl.classList.remove("hidden");
  const rect = triggerEl.getBoundingClientRect();
  const popW = popoverEl.offsetWidth || 320;
  const popH = popoverEl.offsetHeight || 220;
  const vw = window.innerWidth || document.documentElement.clientWidth || 1024;
  const vh = window.innerHeight || document.documentElement.clientHeight || 768;
  const left = Math.max(12, Math.min(rect.left, vw - popW - 12));
  let top = rect.bottom + 6;
  if (top + popH + 12 > vh) {
    top = Math.max(12, rect.top - popH - 6);
  }
  popoverEl.style.bottom = "auto";
  popoverEl.style.right = "auto";
  popoverEl.style.left = `${Math.round(left)}px`;
  popoverEl.style.top = `${Math.round(top)}px`;
  popoverEl.style.visibility = "";
}

function syncChartsModelPickerTrigger() {
  if (!el.aiModel) return;
  const entry = getCatalogModelEntry(el.aiModel.value);
  if (el.aiModelLabel) {
    el.aiModelLabel.textContent = tr(entry.shortKey);
  }
  if (el.aiModelTier) {
    el.aiModelTier.textContent = tr(entry.tierKey);
    el.aiModelTier.className = `studio-model-tier-badge ${entry.tierClass}`;
  }
}

function closeChartsModelPopover() {
  if (el.aiModelPopover) {
    el.aiModelPopover.classList.add("hidden");
  }
  if (el.aiModelTrigger) {
    el.aiModelTrigger.classList.remove("is-open");
    el.aiModelTrigger.setAttribute("aria-expanded", "false");
  }
}

function renderChartsModelPopover() {
  if (!el.aiModelPopover || !el.aiModel) return;
  el.aiModelPopover.innerHTML = "";
  const header = document.createElement("div");
  header.className = "studio-popover-header";
  header.textContent = tr("charts.ai_model_popover_title");
  el.aiModelPopover.appendChild(header);

  const activeId = el.aiModel.value || "ilkor-flash";
  const proMeta = state.modelsMeta && state.modelsMeta["ilkor-pro"];
  const proUnlocked = !proMeta || !proMeta.locked;

  STUDIO_MODEL_CATALOG.forEach((entry) => {
    const meta = state.modelsMeta && state.modelsMeta[entry.id];
    const locked = Boolean(meta && meta.locked);
    const isActive = entry.id === activeId;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `studio-model-option${isActive ? " is-active" : ""}${locked ? " is-locked" : ""}`;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(isActive));

    const body = document.createElement("div");
    body.className = "studio-model-option-body";

    const head = document.createElement("div");
    head.className = "studio-model-option-head";

    const nameEl = document.createElement("span");
    nameEl.className = "studio-model-option-name";
    nameEl.textContent = entry.fullName || tr(entry.fullKey);
    head.appendChild(nameEl);

    const tierBadge = document.createElement("span");
    tierBadge.className = `studio-model-tier-badge ${entry.tierClass}`;
    tierBadge.textContent = tr(entry.tierKey);
    head.appendChild(tierBadge);

    const quotaText = formatStudioQuotaLabel(entry.id);
    if (quotaText) {
      const quotaBadge = document.createElement("span");
      quotaBadge.className = "studio-model-quota";
      quotaBadge.textContent = quotaText;
      head.appendChild(quotaBadge);
    }

    body.appendChild(head);

    const descEl = document.createElement("div");
    descEl.className = "studio-model-option-desc";
    const descKey = entry.descKey || (proUnlocked ? entry.descProKey : entry.descFreeKey);
    descEl.textContent = tr(descKey);
    body.appendChild(descEl);

    btn.appendChild(body);
    if (isActive) {
      btn.appendChild(createCheckIconSvg("studio-model-check"));
    }

    btn.addEventListener("click", () => {
      if (locked) {
        showToast(tr("model.pro_restricted_toast"));
        return;
      }
      el.aiModel.value = entry.id;
      syncChartsModelPickerTrigger();
      syncAiTogglesUI();
      closeChartsModelPopover();
    });

    el.aiModelPopover.appendChild(btn);
  });
}

async function fetchChartsModels() {
  try {
    const resp = await fetch("/api/models");
    if (!resp.ok) return;
    const data = await resp.json();
    const map = {};
    if (data && Array.isArray(data.models)) {
      data.models.forEach((m) => {
        if (m && m.id) map[m.id] = m;
      });
    }
    state.modelsMeta = map;
    state.isAdmin = Boolean(data && data.user_quota && data.user_quota.is_admin);
    syncChartsModelPickerTrigger();
  } catch {
    // Ignore network errors for guest/offline state
  }
}

function isFlashLiteModel(modelId) {
  return /flash-lite/i.test(String(modelId || ""));
}

function normalizeThinkingLevel(rawLevel) {
  const val = String(rawLevel || "").trim().toLowerCase();
  return THINKING_DEPTH_OPTIONS.includes(val) ? val : "auto";
}

function loadAiTogglePrefs() {
  try {
    state.aiWebSearch = localStorage.getItem(STORAGE_AI_WEB_KEY) === "1";
  } catch {
    state.aiWebSearch = false;
  }
  try {
    const rawThink = localStorage.getItem(STORAGE_AI_THINK_KEY);
    if (rawThink === "1") {
      state.aiThinkExplicit = true;
      state.aiThink = true;
    } else if (rawThink === "0") {
      state.aiThinkExplicit = false;
      state.aiThink = false;
    } else {
      state.aiThinkExplicit = null;
      state.aiThink = false;
    }
  } catch {
    state.aiThinkExplicit = null;
    state.aiThink = false;
  }
  try {
    const rawLevel = localStorage.getItem(STORAGE_AI_THINKING_LEVEL_KEY);
    if (rawLevel) {
      state.aiThinkingLevel = normalizeThinkingLevel(rawLevel);
    } else {
      const mainSettings = JSON.parse(localStorage.getItem(STORAGE_SETTINGS_KEY) || "{}");
      state.aiThinkingLevel = normalizeThinkingLevel(mainSettings && mainSettings.thinkingLevel);
    }
  } catch {
    state.aiThinkingLevel = "auto";
  }
}

function saveAiTogglePrefs() {
  try {
    localStorage.setItem(STORAGE_AI_WEB_KEY, state.aiWebSearch ? "1" : "0");
    if (state.aiThinkExplicit === true) {
      localStorage.setItem(STORAGE_AI_THINK_KEY, "1");
    } else if (state.aiThinkExplicit === false) {
      localStorage.setItem(STORAGE_AI_THINK_KEY, "0");
    } else {
      localStorage.removeItem(STORAGE_AI_THINK_KEY);
    }
    localStorage.setItem(STORAGE_AI_THINKING_LEVEL_KEY, normalizeThinkingLevel(state.aiThinkingLevel));
  } catch {
    // Ignore storage errors
  }
}

function resolveEffectiveChartsThinkFlag(selectedModel) {
  if (isFlashLiteModel(selectedModel)) return false;
  const depthActive = normalizeThinkingLevel(state.aiThinkingLevel) !== "auto";
  if (state.aiThinkExplicit === false) return false;
  if (state.aiThinkExplicit === true) return true;
  if (selectedModel === "ilkor-pro") return true;
  return depthActive;
}

function abortChartsAiRequest() {
  if (state.aiAbortController) {
    try {
      state.aiAbortController.abort();
    } catch {
      // Ignore abort error
    }
    state.aiAbortController = null;
  }
}

function syncAiTogglesUI() {
  if (el.aiWebBtn) {
    el.aiWebBtn.classList.toggle("active", Boolean(state.aiWebSearch));
    el.aiWebBtn.setAttribute("aria-pressed", String(Boolean(state.aiWebSearch)));
  }
  const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
  const locked = isFlashLiteModel(selectedModel);
  state.aiThink = resolveEffectiveChartsThinkFlag(selectedModel);

  if (el.aiThinkBtn) {
    if (locked) {
      el.aiThinkBtn.disabled = true;
      el.aiThinkBtn.classList.add("is-disabled");
      el.aiThinkBtn.classList.remove("active");
      el.aiThinkBtn.setAttribute("aria-pressed", "false");
      el.aiThinkBtn.title = tr("think.flash_lite_disabled");
    } else {
      el.aiThinkBtn.disabled = false;
      el.aiThinkBtn.classList.remove("is-disabled");
      el.aiThinkBtn.classList.toggle("active", Boolean(state.aiThink));
      el.aiThinkBtn.setAttribute("aria-pressed", String(Boolean(state.aiThink)));
      el.aiThinkBtn.title = tr("charts.ai_think_title");
    }
  }
  syncChartsThinkingDepthControls();
}

function closeChartsThinkingDepthPopover() {
  if (el.aiThinkingDepthPopover) {
    el.aiThinkingDepthPopover.classList.add("hidden");
  }
  if (el.aiThinkingDepthBtn) {
    el.aiThinkingDepthBtn.classList.remove("is-open");
    el.aiThinkingDepthBtn.setAttribute("aria-expanded", "false");
  }
}

function syncChartsThinkingDepthControls() {
  const level = normalizeThinkingLevel(state.aiThinkingLevel);
  state.aiThinkingLevel = level;
  const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
  const locked = isFlashLiteModel(selectedModel);
  const isDepthActive = !locked && level !== "auto";
  const labelText = tr(`thinking_depth.label_${level}`);
  if (el.aiThinkingDepthLabel) {
    el.aiThinkingDepthLabel.textContent = labelText;
  }
  if (el.aiThinkingDepthBtn) {
    el.aiThinkingDepthBtn.disabled = locked;
    el.aiThinkingDepthBtn.classList.toggle("is-disabled", locked);
    el.aiThinkingDepthBtn.classList.toggle("active", isDepthActive);
    el.aiThinkingDepthBtn.setAttribute("aria-pressed", String(isDepthActive));
    el.aiThinkingDepthBtn.title = locked
      ? tr("think.flash_lite_disabled")
      : isDepthActive
        ? labelText
        : tr("thinking_depth.btn_title_auto");
  }
  if (el.aiThinkingDepthPopover && !el.aiThinkingDepthPopover.classList.contains("hidden")) {
    renderChartsThinkingDepthPopover();
  }
}

function selectChartsThinkingLevel(level) {
  const nextLevel = normalizeThinkingLevel(level);
  state.aiThinkingLevel = nextLevel;
  const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
  if (!isFlashLiteModel(selectedModel) && (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high")) {
    if (state.aiThinkExplicit === false) {
      state.aiThinkExplicit = null;
    }
  }
  saveAiTogglePrefs();
  syncAiTogglesUI();
  closeChartsThinkingDepthPopover();
}

function renderChartsThinkingDepthPopover() {
  if (!el.aiThinkingDepthPopover) return;
  const activeLevel = normalizeThinkingLevel(state.aiThinkingLevel);
  el.aiThinkingDepthPopover.innerHTML = "";

  const header = document.createElement("div");
  header.className = "thinking-depth-popover-header";
  header.textContent = tr("thinking_depth.popover_header");
  el.aiThinkingDepthPopover.appendChild(header);

  THINKING_DEPTH_OPTIONS.forEach((opt) => {
    const isSelected = opt === activeLevel;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `thinking-depth-option${isSelected ? " active" : ""}`;
    btn.dataset.thinkingLevel = opt;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(isSelected));

    const body = document.createElement("div");
    body.className = "thinking-depth-option-body";

    const title = document.createElement("span");
    title.className = "thinking-depth-option-title";
    title.textContent = tr(`thinking_depth.level_${opt}`);
    body.appendChild(title);

    const desc = document.createElement("span");
    desc.className = "thinking-depth-option-desc";
    desc.textContent = tr(`thinking_depth.desc_${opt}`);
    body.appendChild(desc);

    btn.appendChild(body);
    if (isSelected) {
      btn.appendChild(createCheckIconSvg("ui-icon ui-icon-xs thinking-depth-option-check"));
    }
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      selectChartsThinkingLevel(opt);
    });
    el.aiThinkingDepthPopover.appendChild(btn);
  });
}

function updateStudioThinkingBox(boxEl, thinkState) {
  if (!boxEl) return;
  const text = String((thinkState && thinkState.text) || "");
  if (!text.trim()) {
    boxEl.classList.add("hidden");
    boxEl.classList.remove("is-streaming", "is-interrupted");
    boxEl.open = false;
    const contentEl = boxEl.querySelector(".thinking-content");
    if (contentEl) contentEl.textContent = "";
    return;
  }

  boxEl.classList.remove("hidden");
  const isStreaming = Boolean(thinkState && thinkState.isStreaming);
  const isTruncated = Boolean(thinkState && thinkState.truncated);
  const isInterrupted = Boolean(thinkState && thinkState.interrupted);
  const isCompleted = Boolean(thinkState && thinkState.completed);
  const durationSec = Number(thinkState && thinkState.durationSec);

  if (isStreaming && !thinkState.userToggled) {
    boxEl.open = true;
  } else if (isCompleted && !thinkState.userToggled) {
    boxEl.open = false;
  }

  boxEl.classList.toggle("is-streaming", isStreaming);
  boxEl.classList.toggle("is-interrupted", !isStreaming && (isTruncated || isInterrupted));

  const titleEl = boxEl.querySelector(".thinking-title");
  if (titleEl) {
    if (isStreaming) {
      titleEl.textContent = tr("think.thinking_live");
    } else if (isTruncated) {
      titleEl.textContent = tr("think.shortened_heading");
    } else if (isInterrupted) {
      titleEl.textContent =
        thinkState.doneReason === "stopped"
          ? tr("think.stopped_heading")
          : thinkState.doneReason === "interrupted"
            ? tr("think.interrupted_stream")
            : tr("think.interrupted_limit");
    } else if (Number.isFinite(durationSec) && durationSec >= 1) {
      titleEl.textContent = tr("think.heading_timed", {
        heading: tr("think.heading"),
        seconds: durationSec,
      });
    } else {
      titleEl.textContent = tr("think.heading");
    }
  }

  const badgeEl = boxEl.querySelector(".thinking-depth-badge");
  if (badgeEl) {
    const reqLvl = normalizeThinkingLevel(thinkState && thinkState.requestedLevel);
    const effLvl = normalizeThinkingLevel((thinkState && thinkState.effectiveLevel) || reqLvl);
    if (reqLvl === "auto" && (effLvl === "low" || effLvl === "medium" || effLvl === "high")) {
      badgeEl.dataset.level = effLvl;
      badgeEl.textContent = tr("thinking_depth.badge_auto_detail", {
        level: tr(`thinking_depth.level_${effLvl}`),
      });
    } else {
      badgeEl.dataset.level = effLvl;
      badgeEl.textContent =
        effLvl === "auto" ? tr("thinking_depth.auto") : tr(`thinking_depth.level_${effLvl}`);
    }
    badgeEl.classList.remove("hidden");
  }

  const contentEl = boxEl.querySelector(".thinking-content");
  if (contentEl && contentEl.textContent !== text) {
    contentEl.textContent = text;
  }
}

function buildAiChartPrompt(instruction, options = {}) {
  const webSearch = Boolean(options.webSearch);
  const csvLines = [state.table.headers, ...state.table.rows]
    .slice(0, 35)
    .map((r) => r.join(", "))
    .join("\n");
  const rules = [
    "You are the data & chart designer for Ilkor Chart Studio.",
    "STRICT OUTPUT FORMAT: Return ONLY one valid JSON object and NO Python code, NO matplotlib snippets, NO markdown prose before or after the JSON.",
    "DO NOT write Python or matplotlib code for data charts (`bar`, `barh`, `line`, `area`, `pie`, `donut`, `scatter`, `radar`, `stacked_bar`, `combo`). Our application compiles the JSON into safe matplotlib code automatically.",
    "Exact required JSON schema:",
    "{",
    '  "title": "Chart Title",',
    '  "chart_type": "bar",',
    '  "x_label": "X Axis",',
    '  "y_label": "Y Axis",',
    '  "categories": ["A", "B", "C"],',
    '  "series_names": ["Value"],',
    '  "series_data": [[10, 20, 30]]',
    "}",
    "Validation rules: `series_data` MUST be a 2D array with `len(series_data) == len(series_names)`, every inner array must have `len == len(categories)`, and every value in `series_data` must be a plain JSON number (never strings with units).",
  ];
  if (webSearch) {
    rules.push(
      "WEB SEARCH ENABLED: When the user asks for statistics, exchange rates, population, prices, rankings, or current figures, rely on the verified numbers from <search_results> and put those exact numeric figures into `categories`, `series_names`, and `series_data`."
    );
  }
  return [
    ...rules,
    "",
    `Current chart settings: type=${state.settings.chartType}, title=${JSON.stringify(state.settings.title)}, x_label=${JSON.stringify(state.settings.xlabel)}, y_label=${JSON.stringify(state.settings.ylabel)}`,
    "Current table (CSV):",
    csvLines,
    "",
    `User instruction: ${instruction}`,
  ].join("\n");
}

async function handleAiSubmit(event) {
  event.preventDefault();
  if (state.aiBusy) return;
  const instruction = el.aiPrompt ? el.aiPrompt.value.trim() : "";
  if (!instruction) {
    setAiStatus(tr("charts.ai_err_empty"), "error");
    return;
  }

  const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
  const useWebSearch = Boolean(state.aiWebSearch);
  const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
  const useThinking = resolveEffectiveChartsThinkFlag(selectedModel);
  const thinkUiState = {
    text: "",
    isStreaming: false,
    completed: false,
    truncated: false,
    interrupted: false,
    doneReason: "",
    durationSec: null,
    requestedLevel: thinkingLevel,
    effectiveLevel: thinkingLevel,
    userToggled: false,
  };
  updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);

  state.aiBusy = true;
  abortChartsAiRequest();
  const controller = new AbortController();
  state.aiAbortController = controller;
  if (el.aiApplyBtn) el.aiApplyBtn.disabled = true;
  setAiStatus(
    useWebSearch
      ? tr("charts.ai_searching")
      : useThinking
        ? tr("charts.ai_thinking")
        : tr("charts.ai_working")
  );

  let streamReader = null;
  try {
    const isAutoMode = selectedModel === "auto";
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({
        mode: isAutoMode ? "auto" : "manual",
        model: isAutoMode ? null : selectedModel,
        incognito: true,
        think: useThinking,
        enable_thinking: useThinking,
        thinking_level: thinkingLevel,
        web_search: useWebSearch,
        search_mode: useWebSearch ? "web" : "off",
        search_query: useWebSearch ? instruction : undefined,
        message: buildAiChartPrompt(instruction, { webSearch: useWebSearch }),
      }),
    });

    if (response.status === 401) {
      throw new Error(tr("charts.ai_err_auth"));
    }
    if (!response.ok || !response.body) {
      let serverDetail = "";
      try {
        const errBody = await response.json();
        if (errBody && (errBody.detail || errBody.error)) {
          serverDetail = String(errBody.detail || errBody.error);
        }
      } catch {
        // Keep status-based error message
      }
      if (response.status === 429) {
        throw new Error(
          serverDetail && currentLang() === "ru"
            ? serverDetail
            : tr("charts.ai_err_rate_limit")
        );
      }
      if (response.status === 403) {
        throw new Error(
          serverDetail && currentLang() === "ru"
            ? serverDetail
            : tr("charts.ai_err_forbidden")
        );
      }
      throw new Error(serverDetail || tr("charts.ai_err_generic"));
    }

    const reader = response.body.getReader();
    streamReader = reader;
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let replyText = "";
    let streamErr = "";
    let sawWebSearch = false;
    let webSourcesCount = 0;

    const handleParsedSse = (parsed) => {
      if (!parsed) return;
      if (parsed.event === "meta" && parsed.data) {
        if (typeof parsed.data.effective_thinking_level === "string") {
          thinkUiState.effectiveLevel = normalizeThinkingLevel(parsed.data.effective_thinking_level);
        } else if (typeof parsed.data.thinking_level === "string") {
          thinkUiState.effectiveLevel = normalizeThinkingLevel(parsed.data.thinking_level);
        }
        if (typeof parsed.data.requested_thinking_level === "string") {
          thinkUiState.requestedLevel = normalizeThinkingLevel(parsed.data.requested_thinking_level);
        }
      } else if (parsed.event === "thinking" && parsed.data) {
        const delta = parsed.data.content ?? parsed.data.text ?? "";
        if (delta) {
          thinkUiState.text += String(delta);
          thinkUiState.isStreaming = true;
          updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
        }
      } else if (parsed.event === "token" && parsed.data) {
        const tokenStr = parsed.data.content ?? parsed.data.text ?? "";
        if (thinkUiState.isStreaming) {
          thinkUiState.isStreaming = false;
          updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
        }
        replyText += String(tokenStr);
      } else if (parsed.event === "done" && parsed.data) {
        thinkUiState.isStreaming = false;
        thinkUiState.completed = true;
        thinkUiState.truncated = Boolean(parsed.data.thinking_truncated);
        thinkUiState.interrupted = Boolean(parsed.data.thinking_interrupted);
        thinkUiState.doneReason = String(parsed.data.done_reason || "");
        if (Number.isFinite(parsed.data.total_duration_ms) && parsed.data.total_duration_ms >= 500) {
          thinkUiState.durationSec = Math.max(1, Math.round(parsed.data.total_duration_ms / 1000));
        }
        updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
      } else if (parsed.event === "sources") {
        sawWebSearch = true;
        const items = parsed.data && Array.isArray(parsed.data.items) ? parsed.data.items : [];
        webSourcesCount = items.length;
        if (useWebSearch) {
          setAiStatus(
            webSourcesCount > 0
              ? tr("status.sources_found_generating", { count: webSourcesCount })
              : tr("status.sources_empty")
          );
        }
      } else if (parsed.event === "status") {
        const stage = String((parsed.data && parsed.data.stage) || "").toLowerCase();
        if (stage === "rewriting") {
          sawWebSearch = true;
          setAiStatus(tr("status.rewriting"));
        } else if (stage === "searching") {
          sawWebSearch = true;
          const q = parsed.data && parsed.data.query ? String(parsed.data.query).trim().slice(0, 52) : "";
          setAiStatus(q ? tr("status.searching_query", { query: q }) : tr("status.searching"));
        } else if (stage === "reading") {
          sawWebSearch = true;
          setAiStatus(tr("status.reading"));
        } else if (stage === "generating" && useThinking) {
          setAiStatus(tr("charts.ai_thinking"));
        }
      } else if (parsed.event === "error") {
        streamErr = String(parsed.data.message || tr("charts.ai_err_generic"));
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        if (!block.trim()) continue;
        handleParsedSse(parseSseBlock(block));
      }
    }
    if (buffer.trim()) {
      handleParsedSse(parseSseBlock(buffer));
    }

    if (streamErr) {
      throw new Error(streamErr);
    }

    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }

    const parsedChartJson = extractChartJsonFromAiReply(replyText);
    if (parsedChartJson) {
      applyAiChartJson(parsedChartJson);
      switchTab("chart");
    } else {
      const extractedCode = extractPythonFromAiReply(replyText);
      if (!extractedCode) {
        throw new Error(tr("charts.ai_err_no_code"));
      }
      setCustomCodeMode(true);
      if (el.codeEditor) {
        el.codeEditor.value = extractedCode;
      }
      trySyncTableFromPythonCode(extractedCode);
      state.cachedHdPng = "";
      state.cachedHdCode = "";
      switchTab("chart");
      scheduleProjectAutosave();
      executeCodeInWorker(extractedCode, { dpi: 150, includeSvg: true });
    }

    if (useWebSearch && webSourcesCount > 0) {
      setAiStatus(tr("charts.ai_applied_web_sources", { count: webSourcesCount }), "success");
    } else if (useWebSearch && sawWebSearch) {
      setAiStatus(tr("charts.ai_applied_web"), "success");
    } else {
      setAiStatus(tr("charts.ai_applied"), "success");
    }
  } catch (err) {
    const isAbort = Boolean(err && err.name === "AbortError");
    if (isAbort && streamReader) {
      try {
        streamReader.cancel().catch(() => {});
      } catch {
        // Ignore cancel error
      }
    }
    if (thinkUiState.isStreaming || (isAbort && thinkUiState.text.trim())) {
      thinkUiState.isStreaming = false;
      thinkUiState.completed = true;
      thinkUiState.interrupted = Boolean(thinkUiState.text.trim());
      thinkUiState.doneReason = isAbort ? "stopped" : "interrupted";
      updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
    }
    if (isAbort) {
      setAiStatus("");
    } else {
      setAiStatus((err && err.message) || tr("charts.ai_err_generic"), "error");
    }
  } finally {
    if (state.aiAbortController === controller) {
      state.aiAbortController = null;
    }
    state.aiBusy = false;
    if (el.aiApplyBtn) el.aiApplyBtn.disabled = false;
  }
}

function runManualCodeFromEditor() {
  const code = el.codeEditor ? el.codeEditor.value : "";
  if (!code.trim()) return;
  if (state.debounceTimer) {
    clearTimeout(state.debounceTimer);
    state.debounceTimer = null;
  }
  setCustomCodeMode(true);
  trySyncTableFromPythonCode(code);
  state.cachedHdPng = "";
  state.cachedHdCode = "";
  switchTab("chart");
  scheduleProjectAutosave();
  executeCodeInWorker(code, { dpi: 150, includeSvg: true });
}
