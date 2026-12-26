/* Ilkor AI — Presentation Studio: AI-генерация колоды и улучшение слайдов, выбор модели и глубины размышлений. */
"use strict";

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
    shortKey: "slides.ai_model_flash_short",
    fullName: "Ilkor AI 1.5 Flash",
    tierKey: "slides.ai_model_tier_fast",
    tierClass: "tier-fast",
    descKey: "model.desc_flash",
  },
  {
    id: "ilkor-pro",
    shortKey: "slides.ai_model_pro_short",
    fullName: "Ilkor AI 1.0 Pro",
    tierKey: "slides.ai_model_tier_pro",
    tierClass: "tier-pro",
    descKey: "model.desc_pro",
  },
];
const SLIDE_COUNT_OPTIONS = [4, 6, 8, 10, 12];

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

function isFlashLiteModel(modelId) {
  return /flash-lite/i.test(String(modelId || ""));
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

function positionStudioPopover(triggerEl, popoverEl) {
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

function syncModelPickerTrigger(selectEl, labelEl, tierEl) {
  if (!selectEl) return;
  const entry = getCatalogModelEntry(selectEl.value);
  if (labelEl) {
    labelEl.textContent = tr(entry.shortKey);
  }
  if (tierEl) {
    tierEl.textContent = tr(entry.tierKey);
    tierEl.className = `studio-model-tier-badge ${entry.tierClass}`;
  }
}

function renderModelPopover(popoverEl, selectEl, triggerEl, labelEl, tierEl) {
  if (!popoverEl || !selectEl) return;
  popoverEl.innerHTML = "";
  const header = document.createElement("div");
  header.className = "studio-popover-header";
  header.textContent = tr("slides.ai_model_popover_title");
  popoverEl.appendChild(header);

  const activeId = selectEl.value || "ilkor-flash";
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
      selectEl.value = entry.id;
      syncModelPickerTrigger(selectEl, labelEl, tierEl);
      syncAiTogglesUI();
      closeAllStudioPopovers();
    });

    popoverEl.appendChild(btn);
  });
}

function syncSlideCountTrigger() {
  if (!el.aiCountSelect || !el.aiCountLabel) return;
  const count = Number(el.aiCountSelect.value) || 6;
  el.aiCountLabel.textContent = tr("slides.ai_count_option", { count });
}

function renderSlideCountPopover() {
  if (!el.aiCountPopover || !el.aiCountSelect) return;
  el.aiCountPopover.innerHTML = "";
  const header = document.createElement("div");
  header.className = "studio-popover-header";
  header.textContent = tr("slides.ai_count_popover_title");
  el.aiCountPopover.appendChild(header);

  const activeCount = Number(el.aiCountSelect.value) || 6;
  SLIDE_COUNT_OPTIONS.forEach((n) => {
    const isActive = n === activeCount;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `studio-count-option${isActive ? " is-active" : ""}`;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(isActive));

    const span = document.createElement("span");
    span.textContent = tr("slides.ai_count_option", { count: n });
    btn.appendChild(span);

    if (isActive) {
      btn.appendChild(createCheckIconSvg("studio-count-check"));
    }

    btn.addEventListener("click", () => {
      el.aiCountSelect.value = String(n);
      syncSlideCountTrigger();
      closeAllStudioPopovers();
    });

    el.aiCountPopover.appendChild(btn);
  });
}

function closeAllStudioPopovers() {
  const pairs = [
    [el.aiModelTrigger, el.aiModelPopover],
    [el.improveModelTrigger, el.improveModelPopover],
    [el.aiCountTrigger, el.aiCountPopover],
    [el.aiThinkingDepthBtn, el.aiThinkingDepthPopover],
    [el.improveThinkingDepthBtn, el.improveThinkingDepthPopover],
  ];
  pairs.forEach(([trigger, popover]) => {
    if (popover) popover.classList.add("hidden");
    if (trigger) {
      trigger.classList.remove("is-open");
      trigger.setAttribute("aria-expanded", "false");
    }
  });
}

function toggleStudioPopover(triggerEl, popoverEl, renderFn) {
  if (!triggerEl || !popoverEl) return;
  const isHidden = popoverEl.classList.contains("hidden");
  closeAllStudioPopovers();
  if (!isHidden) return;
  if (typeof renderFn === "function") renderFn();
  triggerEl.classList.add("is-open");
  triggerEl.setAttribute("aria-expanded", "true");
  positionStudioPopover(triggerEl, popoverEl);
}

function syncAllStudioPickers() {
  syncModelPickerTrigger(el.aiModelSelect, el.aiModelLabel, el.aiModelTier);
  syncModelPickerTrigger(el.improveModelSelect, el.improveModelLabel, el.improveModelTier);
  syncSlideCountTrigger();
  syncSlidesThinkingDepthControls();
}

async function fetchStudioModels() {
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
    syncAllStudioPickers();
  } catch {
    // Ignore network errors for guest/offline state
  }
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

function resolveEffectiveSlidesThinkFlag(selectedModel) {
  if (isFlashLiteModel(selectedModel)) return false;
  const depthActive = normalizeThinkingLevel(state.aiThinkingLevel) !== "auto";
  if (state.aiThinkExplicit === false) return false;
  if (state.aiThinkExplicit === true) return true;
  if (selectedModel === "ilkor-pro") return true;
  return depthActive;
}

function abortSlidesDeckAi() {
  if (state.aiDeckAbortController) {
    try {
      state.aiDeckAbortController.abort();
    } catch {
      // Ignore abort error
    }
    state.aiDeckAbortController = null;
  }
}

function abortSlidesImproveAi() {
  if (state.aiImproveAbortController) {
    try {
      state.aiImproveAbortController.abort();
    } catch {
      // Ignore abort error
    }
    state.aiImproveAbortController = null;
  }
}

function syncThinkButtonUI(btnEl, selectedModel) {
  if (!btnEl) return;
  const locked = isFlashLiteModel(selectedModel);
  const activeThink = resolveEffectiveSlidesThinkFlag(selectedModel);
  if (locked) {
    btnEl.disabled = true;
    btnEl.classList.add("is-disabled");
    btnEl.classList.remove("active");
    btnEl.setAttribute("aria-pressed", "false");
    btnEl.title = tr("think.flash_lite_disabled");
  } else {
    btnEl.disabled = false;
    btnEl.classList.remove("is-disabled");
    btnEl.classList.toggle("active", Boolean(activeThink));
    btnEl.setAttribute("aria-pressed", String(Boolean(activeThink)));
    btnEl.title = tr("slides.ai_think_title");
  }
}

function syncThinkingDepthBtnUI(btnEl, labelEl, selectedModel) {
  if (!btnEl) return;
  const level = normalizeThinkingLevel(state.aiThinkingLevel);
  const locked = isFlashLiteModel(selectedModel);
  const isDepthActive = !locked && level !== "auto";
  const labelText = tr(`thinking_depth.label_${level}`);
  if (labelEl) {
    labelEl.textContent = labelText;
  }
  btnEl.disabled = locked;
  btnEl.classList.toggle("is-disabled", locked);
  btnEl.classList.toggle("active", isDepthActive);
  btnEl.setAttribute("aria-pressed", String(isDepthActive));
  btnEl.title = locked
    ? tr("think.flash_lite_disabled")
    : isDepthActive
      ? labelText
      : tr("thinking_depth.btn_title_auto");
}

function syncSlidesThinkingDepthControls() {
  const level = normalizeThinkingLevel(state.aiThinkingLevel);
  state.aiThinkingLevel = level;
  const modalModel = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
  const improveModel = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
  syncThinkingDepthBtnUI(el.aiThinkingDepthBtn, el.aiThinkingDepthLabel, modalModel);
  syncThinkingDepthBtnUI(el.improveThinkingDepthBtn, el.improveThinkingDepthLabel, improveModel);
}

function selectSlidesThinkingLevel(level, modelSelectEl) {
  const nextLevel = normalizeThinkingLevel(level);
  state.aiThinkingLevel = nextLevel;
  const selectedModel = modelSelectEl ? modelSelectEl.value : "ilkor-flash";
  if (!isFlashLiteModel(selectedModel) && (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high")) {
    if (state.aiThinkExplicit === false) {
      state.aiThinkExplicit = null;
    }
  }
  saveAiTogglePrefs();
  syncAiTogglesUI();
  closeAllStudioPopovers();
}

function renderThinkingDepthPopover(popoverEl, modelSelectEl) {
  if (!popoverEl) return;
  const activeLevel = normalizeThinkingLevel(state.aiThinkingLevel);
  popoverEl.innerHTML = "";

  const header = document.createElement("div");
  header.className = "thinking-depth-popover-header";
  header.textContent = tr("thinking_depth.popover_header");
  popoverEl.appendChild(header);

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
      selectSlidesThinkingLevel(opt, modelSelectEl);
    });
    popoverEl.appendChild(btn);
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

function syncAiTogglesUI() {
  [el.aiWebBtn, el.improveWebBtn].forEach((btn) => {
    if (!btn) return;
    btn.classList.toggle("active", Boolean(state.aiWebSearch));
    btn.setAttribute("aria-pressed", String(Boolean(state.aiWebSearch)));
  });
  const modalModel = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
  const improveModel = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
  const activeFocusModel =
    el.aiModal && !el.aiModal.classList.contains("hidden") ? modalModel : improveModel;
  state.aiThink = resolveEffectiveSlidesThinkFlag(activeFocusModel);
  syncThinkButtonUI(el.aiThinkBtn, modalModel);
  syncThinkButtonUI(el.improveThinkBtn, improveModel);
  syncSlidesThinkingDepthControls();
}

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

function extractJsonFromAiReply(rawReply) {
  const cleaned = String(rawReply || "")
    .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
    .replace(/<(?:think|thinking|thought)>[\s\S]*$/gi, "")
    .trim();
  if (!cleaned) return null;

  const fenced = /```(?:json)?\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
  const candidate = fenced && fenced[1] ? fenced[1].trim() : cleaned;
  try {
    return JSON.parse(candidate);
  } catch {
    const start = candidate.indexOf("{");
    const end = candidate.lastIndexOf("}");
    if (start !== -1 && end > start) {
      try {
        return JSON.parse(candidate.slice(start, end + 1));
      } catch {
        return null;
      }
    }
    return null;
  }
}

function setStatusText(elNode, text, kind = "") {
  if (!elNode) return;
  if (!text) {
    elNode.className = "slides-ai-status hidden";
    elNode.textContent = "";
    return;
  }
  elNode.className = `slides-ai-status${kind ? ` is-${kind}` : ""}`;
  elNode.textContent = text;
}

async function runChatJsonPrompt(model, promptText, options = {}) {
  const webSearch = Boolean(options.webSearch);
  const thinking = Boolean(options.enableThinking);
  const thinkingLevel = normalizeThinkingLevel(options.thinkingLevel || state.aiThinkingLevel);
  const searchQuery = options.searchQuery ? String(options.searchQuery) : undefined;
  const statusEl = options.statusEl || null;
  const thinkingBox = options.thinkingBox || null;
  const signal = options.signal || undefined;
  const isAutoMode = model === "auto";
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
  updateStudioThinkingBox(thinkingBox, thinkUiState);

  let streamReader = null;
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        mode: isAutoMode ? "auto" : "manual",
        model: isAutoMode ? null : model,
        incognito: true,
        think: thinking,
        enable_thinking: thinking,
        thinking_level: thinkingLevel,
        web_search: webSearch,
        search_mode: webSearch ? "web" : "off",
        search_query: webSearch ? searchQuery : undefined,
        message: promptText,
      }),
    });

    if (response.status === 401) {
      throw new Error(tr("slides.ai_auth_required"));
    }
    if (!response.ok || !response.body) {
      let detail = "";
      try {
        const errBody = await response.json();
        detail = String((errBody && (errBody.detail || errBody.error)) || "");
      } catch {
        // Ignore parse error
      }
      if (response.status === 429) {
        throw new Error(detail && currentLang() === "ru" ? detail : tr("slides.ai_err_rate_limit"));
      }
      if (response.status === 403) {
        throw new Error(detail && currentLang() === "ru" ? detail : tr("slides.ai_err_forbidden"));
      }
      throw new Error(tr("slides.ai_error", { message: detail || response.status }));
    }

    const reader = response.body.getReader();
    streamReader = reader;
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullText = "";
    let streamErr = "";
    let sourcesCount = 0;

    const handleParsed = (parsed) => {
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
          updateStudioThinkingBox(thinkingBox, thinkUiState);
        }
      } else if (parsed.event === "token" && parsed.data) {
        const tokenStr = parsed.data.content ?? parsed.data.text ?? "";
        if (thinkUiState.isStreaming) {
          thinkUiState.isStreaming = false;
          updateStudioThinkingBox(thinkingBox, thinkUiState);
        }
        fullText += String(tokenStr);
      } else if (parsed.event === "done" && parsed.data) {
        thinkUiState.isStreaming = false;
        thinkUiState.completed = true;
        thinkUiState.truncated = Boolean(parsed.data.thinking_truncated);
        thinkUiState.interrupted = Boolean(parsed.data.thinking_interrupted);
        thinkUiState.doneReason = String(parsed.data.done_reason || "");
        if (Number.isFinite(parsed.data.total_duration_ms) && parsed.data.total_duration_ms >= 500) {
          thinkUiState.durationSec = Math.max(1, Math.round(parsed.data.total_duration_ms / 1000));
        }
        updateStudioThinkingBox(thinkingBox, thinkUiState);
      } else if (parsed.event === "sources") {
        const items = parsed.data && Array.isArray(parsed.data.items) ? parsed.data.items : [];
        sourcesCount = items.length;
        if (statusEl && webSearch) {
          setStatusText(
            statusEl,
            sourcesCount > 0
              ? tr("status.sources_found_generating", { count: sourcesCount })
              : tr("status.sources_empty")
          );
        }
      } else if (parsed.event === "status" && statusEl) {
        const stage = String((parsed.data && parsed.data.stage) || "").toLowerCase();
        if (stage === "rewriting") {
          setStatusText(statusEl, tr("status.rewriting"));
        } else if (stage === "searching") {
          const q = parsed.data && parsed.data.query ? String(parsed.data.query).trim().slice(0, 52) : "";
          setStatusText(statusEl, q ? tr("status.searching_query", { query: q }) : tr("status.searching"));
        } else if (stage === "reading") {
          setStatusText(statusEl, tr("status.reading"));
        } else if (stage === "generating" && thinking) {
          setStatusText(statusEl, tr("slides.ai_thinking"));
        }
      } else if (parsed.event === "error") {
        streamErr = String(parsed.data.message || "");
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || "";
      for (const blk of blocks) {
        if (!blk.trim()) continue;
        handleParsed(parseSseBlock(blk));
      }
    }
    if (buffer.trim()) {
      handleParsed(parseSseBlock(buffer));
    }
    if (streamErr) {
      throw new Error(tr("slides.ai_error", { message: streamErr }));
    }
    const data = extractJsonFromAiReply(fullText);
    if (!data || typeof data !== "object") {
      throw new Error(tr("slides.ai_parse_error"));
    }
    return { data, sourcesCount };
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
      updateStudioThinkingBox(thinkingBox, thinkUiState);
    }
    throw err;
  }
}

function buildDeckGenerationPrompt(topic, slideCount, webSearch) {
  const themeKeys = Object.keys(SLIDE_THEMES).join(", ");
  const lines = [
    "Generate a structured presentation deck strictly as valid JSON (no markdown commentary outside JSON).",
    `Target slide count: ${slideCount} slides.`,
    "Respond in the same language as the user's topic.",
    `Available theme IDs for deck.theme and optional per-slide slide.theme: ${themeKeys}.`,
    "Use strong design variety across slides: combine title, section_header, bullets, two_columns, kpi, timeline, quote, table, and chart.",
    "Optionally assign a contrasting per-slide \"theme\" on title or section_header slides (e.g. bold/dark divider slides with light/pastel content slides).",
    "Schema:",
    "{",
    '  "title": "Presentation Title",',
    '  "theme": "dark_pro",',
    '  "slides": [',
    '    {"type": "title", "theme": "royal_cobalt", "title": "...", "subtitle": "...", "speaker_notes": "..."},',
    '    {"type": "section_header", "theme": "obsidian_gold", "section_number": "01", "title": "...", "subtitle": "...", "speaker_notes": "..."},',
    '    {"type": "bullets", "title": "...", "bullets": ["...", "..."], "speaker_notes": "..."},',
    '    {"type": "two_columns", "title": "...", "left_title": "...", "left_items": ["..."], "right_title": "...", "right_items": ["..."], "speaker_notes": "..."},',
    '    {"type": "kpi", "title": "...", "items": [{"value": "+45%", "label": "...", "note": "..."}], "speaker_notes": "..."},',
    '    {"type": "timeline", "title": "...", "steps": [{"date": "Q1", "title": "...", "note": "..."}, {"date": "Q2", "title": "...", "note": "..."}, {"date": "Q3", "title": "...", "note": "..."}], "speaker_notes": "..."},',
    '    {"type": "quote", "title": "...", "quote": "...", "author": "...", "role": "...", "speaker_notes": "..."},',
    '    {"type": "table", "title": "...", "headers": ["Col1", "Col2", "Col3"], "rows": [["A", "10", "20"]], "speaker_notes": "..."},',
    '    {"type": "chart", "title": "...", "chart_type": "column|bar|line|pie|doughnut|area", "categories": ["C1", "C2"], "series": [{"name": "S1", "values": [10, 20]}], "speaker_notes": "..."}',
    "  ]",
    "}",
    "Include at least one chart or table slide when quantitative metrics apply.",
  ];
  if (webSearch) {
    lines.push(
      "WEB SEARCH ENABLED: Use verified current statistics, figures, and facts from <search_results> inside KPI cards, tables, timeline, and charts."
    );
  }
  lines.push(`Topic / Brief: ${topic}`);
  return lines.join("\n");
}

async function handleGenerateDeckSubmit(ev) {
  ev.preventDefault();
  if (state.aiBusy) return;
  const topic = el.aiTopicInput ? el.aiTopicInput.value.trim() : "";
  if (!topic) {
    setStatusText(el.aiStatusEl, tr("slides.ai_empty_topic"), "error");
    return;
  }
  const count = Number(el.aiCountSelect ? el.aiCountSelect.value : 6) || 6;
  const model = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
  const useWebSearch = Boolean(state.aiWebSearch);
  const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
  const useThinking = resolveEffectiveSlidesThinkFlag(model);

  const targetProjectId = state.activeProjectId;
  state.aiBusy = true;
  abortSlidesDeckAi();
  const deckController = new AbortController();
  state.aiDeckAbortController = deckController;
  if (el.aiGenBtn) el.aiGenBtn.disabled = true;
  setStatusText(
    el.aiStatusEl,
    useWebSearch
      ? tr("slides.ai_searching")
      : useThinking
        ? tr("slides.ai_thinking")
        : tr("slides.ai_generating")
  );

  try {
    const result = await runChatJsonPrompt(
      model,
      buildDeckGenerationPrompt(topic, count, useWebSearch),
      {
        webSearch: useWebSearch,
        enableThinking: useThinking,
        thinkingLevel,
        searchQuery: topic.slice(0, 400),
        statusEl: el.aiStatusEl,
        thinkingBox: el.aiThinkingBox,
        signal: deckController.signal,
      }
    );
    const jsonDeck = result.data;
    const slidesRaw = Array.isArray(jsonDeck.slides) ? jsonDeck.slides : [];
    if (slidesRaw.length === 0) {
      throw new Error(tr("slides.ai_parse_error"));
    }
    const deck = getActiveProject();
    if (!deck) return;
    if (state.activeProjectId !== targetProjectId) {
      // User switched projects while the AI was generating: don't overwrite another deck.
      setStatusText(el.aiStatusEl, "");
      return;
    }
    pushHistory();
    if (jsonDeck.title) deck.title = String(jsonDeck.title).trim();
    if (jsonDeck.theme && SLIDE_THEMES[String(jsonDeck.theme).trim()]) {
      deck.theme = String(jsonDeck.theme).trim();
    }
    deck.slides = slidesRaw.map(normalizeSlideSpec);
    state.activeSlideIndex = 0;
    setSelectedBoxKeys([]);
    scheduleAutosave();
    syncDeckUI();
    const doneMsg =
      useWebSearch && result.sourcesCount > 0
        ? tr("slides.ai_generated_web", {
            count: deck.slides.length,
            sources: result.sourcesCount,
          })
        : tr("slides.ai_generated", { count: deck.slides.length });
    setStatusText(el.aiStatusEl, doneMsg, "success");
    showToast(doneMsg);
    closeAiModal();
  } catch (err) {
    if (err && err.name === "AbortError") {
      setStatusText(el.aiStatusEl, "");
    } else {
      setStatusText(el.aiStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
    }
  } finally {
    if (state.aiDeckAbortController === deckController) {
      state.aiDeckAbortController = null;
    }
    state.aiBusy = false;
    if (el.aiGenBtn) el.aiGenBtn.disabled = false;
  }
}

async function runQuickAiAction(actionKey) {
  if (state.improveBusy) return;
  const slide = getActiveSlide();
  const deck = getActiveProject();
  if (!slide || !deck) return;
  const model = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
  const cleanAction = String(actionKey || "").trim();
  let instruction = "";
  if (cleanAction === "condense") {
    instruction =
      "Condense and sharpen the text of this slide into crisp, high-impact executive phrasing with at most 5 concise bullets (if bullets apply), preserving key facts and schema.";
  } else if (cleanAction === "kpi") {
    instruction =
      'Transform the slide facts and metrics into a KPI layout ("type": "kpi") with 3 or 4 concise KPI cards in "items": [{"value": "...", "label": "...", "note": "..."}], keeping a strong title.';
  } else if (cleanAction === "translate") {
    const langCode = el.aiQuickLang ? el.aiQuickLang.value : "en";
    const langLabel = langCode === "ru" ? "Russian" : langCode === "ka" ? "Georgian" : "English";
    instruction = `Translate ALL visible text fields on this slide (title, subtitle, bullets, left_title, right_title, left_items, right_items, headers, rows, quote, author, role, items, steps, speaker_notes, and elements[].text) accurately into ${langLabel}, preserving layout, numbers, and JSON structure.`;
  } else if (cleanAction === "notes") {
    instruction =
      'Generate rich, natural presenter speaker notes (3-5 crisp sentences with key talking points and smooth transitions) in BOTH "notes" and "speaker_notes" fields for this slide while keeping its visual layout and content intact.';
  } else {
    return;
  }

  const prompt = [
    "Apply this quick action to the single presentation slide and return ONLY valid JSON matching the exact slide schema.",
    `Current slide JSON: ${JSON.stringify(slide)}`,
    `Task: ${instruction}`,
  ].join("\n");

  const targetProjectId = state.activeProjectId;
  const targetSlideIndex = state.activeSlideIndex;
  state.improveBusy = true;
  abortSlidesImproveAi();
  const quickController = new AbortController();
  state.aiImproveAbortController = quickController;
  if (el.improveBtn) el.improveBtn.disabled = true;
  el.aiQuickBtns.forEach((b) => {
    b.disabled = true;
  });
  setStatusText(el.improveStatusEl, tr("slides.improving"));

  try {
    const result = await runChatJsonPrompt(model, prompt, {
      enableThinking: resolveEffectiveSlidesThinkFlag(model),
      thinkingLevel: normalizeThinkingLevel(state.aiThinkingLevel),
      statusEl: el.improveStatusEl,
      thinkingBox: el.improveThinkingBox,
      signal: quickController.signal,
    });
    const latestDeck = getActiveProject();
    if (!latestDeck) return;
    if (
      state.activeProjectId !== targetProjectId ||
      state.activeSlideIndex !== targetSlideIndex ||
      latestDeck.slides[targetSlideIndex] !== slide
    ) {
      setStatusText(el.improveStatusEl, "");
      return;
    }
    pushHistory();
    const preservedElements = Array.isArray(slide.elements) ? slide.elements : [];
    const improved = normalizeSlideSpec(result.data);
    if ((!improved.elements || improved.elements.length === 0) && preservedElements.length > 0) {
      improved.elements = preservedElements;
    }
    if (!improved.theme && slide.theme) improved.theme = slide.theme;
    if ((!improved.transition || improved.transition === "none") && slide.transition) {
      improved.transition = slide.transition;
    }
    latestDeck.slides[state.activeSlideIndex] = improved;
    scheduleAutosave();
    syncSlideViewUI();
    setStatusText(el.improveStatusEl, tr("slides.improved"), "success");
  } catch (err) {
    if (err && err.name === "AbortError") {
      setStatusText(el.improveStatusEl, "");
    } else {
      setStatusText(el.improveStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
    }
  } finally {
    if (state.aiImproveAbortController === quickController) {
      state.aiImproveAbortController = null;
    }
    state.improveBusy = false;
    if (el.improveBtn) el.improveBtn.disabled = false;
    el.aiQuickBtns.forEach((b) => {
      b.disabled = false;
    });
  }
}

async function handleImproveSlideSubmit(ev) {
  ev.preventDefault();
  if (state.improveBusy) return;
  const slide = getActiveSlide();
  if (!slide) return;
  const instruction = el.improvePromptInput ? el.improvePromptInput.value.trim() : "";
  if (!instruction) {
    setStatusText(el.improveStatusEl, tr("slides.improve_empty"), "error");
    return;
  }
  const model = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
  const useWebSearch = Boolean(state.aiWebSearch);
  const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
  const useThinking = resolveEffectiveSlidesThinkFlag(model);
  const prompt = [
    "Improve this single presentation slide and return ONLY valid JSON matching the same schema.",
    `Current slide JSON: ${JSON.stringify(slide)}`,
    `Instruction: ${instruction}`,
  ].join("\n");

  const targetProjectId = state.activeProjectId;
  const targetSlideIndex = state.activeSlideIndex;
  state.improveBusy = true;
  abortSlidesImproveAi();
  const improveController = new AbortController();
  state.aiImproveAbortController = improveController;
  if (el.improveBtn) el.improveBtn.disabled = true;
  setStatusText(
    el.improveStatusEl,
    useWebSearch
      ? tr("slides.ai_searching")
      : useThinking
        ? tr("slides.ai_thinking")
        : tr("slides.improving")
  );

  try {
    const result = await runChatJsonPrompt(model, prompt, {
      webSearch: useWebSearch,
      enableThinking: useThinking,
      thinkingLevel,
      searchQuery: instruction,
      statusEl: el.improveStatusEl,
      thinkingBox: el.improveThinkingBox,
      signal: improveController.signal,
    });
    const deck = getActiveProject();
    if (!deck) return;
    if (
      state.activeProjectId !== targetProjectId ||
      state.activeSlideIndex !== targetSlideIndex ||
      deck.slides[targetSlideIndex] !== slide
    ) {
      setStatusText(el.improveStatusEl, "");
      return;
    }
    pushHistory();
    const preservedElements = Array.isArray(slide.elements) ? slide.elements : [];
    const improved = normalizeSlideSpec(result.data);
    if ((!improved.elements || improved.elements.length === 0) && preservedElements.length > 0) {
      improved.elements = preservedElements;
    }
    if (!improved.theme && slide.theme) improved.theme = slide.theme;
    if ((!improved.transition || improved.transition === "none") && slide.transition) {
      improved.transition = slide.transition;
    }
    deck.slides[targetSlideIndex] = improved;
    scheduleAutosave();
    syncSlideViewUI();
    setStatusText(el.improveStatusEl, tr("slides.improved"), "success");
  } catch (err) {
    if (err && err.name === "AbortError") {
      setStatusText(el.improveStatusEl, "");
    } else {
      setStatusText(el.improveStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
    }
  } finally {
    if (state.aiImproveAbortController === improveController) {
      state.aiImproveAbortController = null;
    }
    state.improveBusy = false;
    if (el.improveBtn) el.improveBtn.disabled = false;
  }
}
