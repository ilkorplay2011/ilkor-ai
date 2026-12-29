/* Ilkor AI — Split-Screen Canvas Drawer, бейджи моделей, источники, фидбек и карточки сообщений. */
"use strict";


// ==========================================================================
// 6.1 ЖИВОЙ ПРЕДПРОСМОТР (SPLIT-SCREEN CANVAS DRAWER)
// ==========================================================================
function renderCanvasIframe(html) {
  if (!el.canvasIframe) return;
  const seq = ++state.canvasRenderSeq;
  el.canvasIframe.removeAttribute("srcdoc");
  window.requestAnimationFrame(() => {
    if (state.canvasOpen && state.canvasRenderSeq === seq && el.canvasIframe) {
      el.canvasIframe.srcdoc = html;
    }
  });
}

function renderCanvasCode(html) {
  if (!el.canvasCodeBlock) return;
  el.canvasCodeBlock.textContent = html || "";
  delete el.canvasCodeBlock.dataset.highlighted;
  el.canvasCodeBlock.className = "language-html";
  if (window.hljs) {
    window.hljs.highlightElement(el.canvasCodeBlock);
  }
}

function syncCanvasUI() {
  if (el.workspaceSplit) {
    el.workspaceSplit.classList.toggle("canvas-open", state.canvasOpen);
  }
  if (el.canvasDrawer) {
    el.canvasDrawer.setAttribute("aria-hidden", String(!state.canvasOpen));
  }

  el.canvasTabButtons.forEach((btn) => {
    const active = btn.dataset.canvasTab === state.canvasTab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });

  if (el.canvasPreviewPane) {
    el.canvasPreviewPane.classList.toggle("hidden", state.canvasTab !== "preview");
  }
  if (el.canvasCodePane) {
    el.canvasCodePane.classList.toggle("hidden", state.canvasTab !== "code");
  }

  el.canvasViewportButtons.forEach((btn) => {
    const active = btn.dataset.canvasViewport === state.canvasViewport;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });

  if (el.canvasStage) {
    el.canvasStage.classList.toggle("is-mobile", state.canvasViewport === "mobile");
  }

  if (el.canvasMetaBadge) {
    const label = state.canvasMetaLabel || "";
    el.canvasMetaBadge.textContent = label;
    el.canvasMetaBadge.classList.toggle("hidden", !label);
  }
}

function openCanvasDrawer(bundle) {
  if (!bundle || !bundle.html) return;
  state.canvasOpen = true;
  state.canvasTab = "preview";
  state.canvasHtml = bundle.html;
  state.canvasFilename = bundle.filename || "ilkor-preview.html";
  state.canvasMetaLabel = bundle.metaLabel || "HTML";

  syncCanvasUI();
  renderCanvasCode(state.canvasHtml);
  renderCanvasIframe(state.canvasHtml);

  if (bundle.stitched) {
    showToast(tr("canvas.merged_toast", { label: bundle.metaLabel }));
  }
}

function closeCanvasDrawer() {
  state.canvasOpen = false;
  state.canvasRenderSeq += 1;
  if (el.canvasIframe) {
    el.canvasIframe.removeAttribute("srcdoc");
  }
  syncCanvasUI();
}

function setCanvasTab(tabName) {
  state.canvasTab = tabName === "code" ? "code" : "preview";
  syncCanvasUI();
}

function setCanvasViewport(viewport) {
  state.canvasViewport = viewport === "mobile" ? "mobile" : "desktop";
  if (state.canvasTab !== "preview") {
    state.canvasTab = "preview";
  }
  syncCanvasUI();
}

function reloadCanvasPreview() {
  if (!state.canvasHtml) return;
  if (state.canvasTab !== "preview") {
    state.canvasTab = "preview";
    syncCanvasUI();
  }
  renderCanvasIframe(state.canvasHtml);
}

function downloadCanvasHtml() {
  if (!state.canvasHtml) return;
  const blob = new Blob([state.canvasHtml], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = state.canvasFilename || "ilkor-preview.html";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}


function createModelBadgeRow(modelMeta) {
  const row = document.createElement("div");
  row.className = "model-badge-row";

  const badge = document.createElement("span");
  if (!modelMeta) {
    badge.className = "model-badge badge-routing";
    setButtonIconText(badge, "sparkles", tr("model.selecting"), "ui-icon-xs");
    row.appendChild(badge);
    return row;
  }

  const canonicalModel = normalizeModelId(modelMeta.model);
  const isPro = canonicalModel === "ilkor-pro" || modelMeta.color === "pro";
  const isLite15 = canonicalModel === "ilkor-1.5-flash-lite";
  const isLite10 = canonicalModel === "ilkor-flash-lite" || modelMeta.color === "flash-lite-legacy";
  const isVision = canonicalModel === "ilkor-vision" || modelMeta.color === "vision";
  const colorClass = isPro
    ? "badge-pro"
    : isLite15
      ? "badge-flash-lite"
      : isLite10
        ? "badge-flash-lite-legacy"
        : isVision
          ? "badge-vision"
          : "badge-flash";
  const iconName = isPro ? "brain" : isVision ? "eye" : isLite15 || isLite10 ? "feather" : "zap";
  const displayLabel = isPro
    ? "Ilkor AI 1.0 Pro"
    : isLite15
      ? "Ilkor AI 1.5 Flash-Lite"
      : isLite10
        ? "Ilkor AI 1.0 Flash-Lite"
        : isVision
          ? "Ilkor Vision"
          : "Ilkor AI 1.5 Flash";

  badge.className = `model-badge ${colorClass}`;
  setButtonIconText(badge, iconName, displayLabel, "ui-icon-xs");
  row.appendChild(badge);

  if (modelMeta.mode === "auto") {
    const autoTag = document.createElement("span");
    autoTag.className = "route-mode-tag";
    autoTag.textContent = tr("model.auto_tag");
    row.appendChild(autoTag);
  }

  return row;
}

function buildSourcesBlock(sources) {
  // Индексы остаются позициями в исходном массиве, чтобы [N] в тексте совпадали с карточками.
  const validSources = (sources || [])
    .map((item, origIdx) => ({ item, origIdx }))
    .filter(
      ({ item }) => item && typeof item.url === "string" && /^https?:\/\//i.test(item.url)
    );
  if (validSources.length === 0) return null;

  const block = document.createElement("details");
  block.className = "sources-block";
  block.open = true;

  const header = document.createElement("summary");
  header.className = "sources-header";
  header.title = tr("chat.sources_toggle_title");

  const headerLeft = document.createElement("span");
  headerLeft.className = "sources-header-left";
  headerLeft.appendChild(createSvgIcon("globe", "ui-icon-xs sources-header-icon"));

  const headerLabel = document.createElement("span");
  headerLabel.className = "sources-header-label";
  headerLabel.textContent = tr("chat.sources_header", { count: validSources.length });
  headerLeft.appendChild(headerLabel);

  header.appendChild(headerLeft);
  header.appendChild(createSvgIcon("chevron-down", "ui-icon-xs sources-header-chevron"));
  block.appendChild(header);

  const list = document.createElement("div");
  list.className = "sources-list";

  validSources.forEach(({ item, origIdx }) => {
    const link = document.createElement("a");
    link.className = "source-chip";
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.title = item.snippet ? `${item.title}\n${item.snippet}` : item.url;

    const indexSpan = document.createElement("span");
    indexSpan.className = "source-index";
    indexSpan.textContent = `${origIdx + 1}`;
    link.appendChild(indexSpan);

    const domainText = String(item.domain || "").replace(/^www\./i, "");
    if (domainText) {
      const domainBadge = document.createElement("span");
      domainBadge.className = "source-domain-badge";
      domainBadge.setAttribute("aria-hidden", "true");
      domainBadge.textContent = domainText.charAt(0).toUpperCase();
      link.appendChild(domainBadge);
    }

    const bodySpan = document.createElement("span");
    bodySpan.className = "source-card-body";

    const titleSpan = document.createElement("span");
    titleSpan.className = "source-title";
    titleSpan.textContent = item.title || domainText || item.url;
    bodySpan.appendChild(titleSpan);

    if (domainText) {
      const domainSpan = document.createElement("span");
      domainSpan.className = "source-domain";
      domainSpan.textContent = domainText;
      bodySpan.appendChild(domainSpan);
    }

    link.appendChild(bodySpan);
    link.appendChild(createSvgIcon("external-link", "ui-icon-xs source-ext-icon"));
    list.appendChild(link);
  });

  block.appendChild(list);
  return block;
}

async function submitFeedback(msg, rating, upBtn, downBtn) {
  if (!msg.id) {
    showToast(tr("chat.rate_saved_only"));
    return;
  }
  try {
    await apiJson("/api/feedback", {
      method: "POST",
      body: JSON.stringify({ message_id: msg.id, rating, lang: currentLang() }),
    });
    msg.feedback = rating;
    upBtn.classList.toggle("active-up", rating === "up");
    downBtn.classList.toggle("active-down", rating === "down");
    showToast(tr("chat.rate_saved_toast"));
  } catch (err) {
    showToast(err.message || tr("chat.rate_err"));
  }
}

function extractCleanCopyText(rawText) {
  const withoutTags = String(rawText || "")
    .replace(/<image_analysis>[\s\S]*?<\/image_analysis>/gi, "")
    .replace(/<search_results>[\s\S]*?<\/search_results>/gi, "");
  return splitThinkingAndContent(withoutTags).mainText.trim();
}

function createMessageCopyButton(getRawText) {
  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "msg-action-btn msg-copy-btn";
  copyBtn.title = tr("chat.copy");
  copyBtn.setAttribute("aria-label", tr("chat.copy"));
  copyBtn.appendChild(createSvgIcon("copy", "ui-icon-xs"));

  let resetTimer = null;
  copyBtn.addEventListener("click", async () => {
    const textToCopy = extractCleanCopyText(
      typeof getRawText === "function" ? getRawText() : getRawText
    );
    if (!textToCopy) {
      showToast(tr("chat.copy_no_text"));
      return;
    }
    const ok = await copyToClipboard(textToCopy);
    if (!ok) {
      showToast(tr("chat.copy_err"));
      return;
    }
    if (resetTimer) clearTimeout(resetTimer);
    copyBtn.textContent = "";
    copyBtn.appendChild(createSvgIcon("check", "ui-icon-xs"));
    copyBtn.classList.add("copied");
    copyBtn.title = tr("chat.copied");
    copyBtn.setAttribute("aria-label", tr("chat.copied"));
    resetTimer = window.setTimeout(() => {
      copyBtn.textContent = "";
      copyBtn.appendChild(createSvgIcon("copy", "ui-icon-xs"));
      copyBtn.classList.remove("copied");
      copyBtn.title = tr("chat.copy");
      copyBtn.setAttribute("aria-label", tr("chat.copy"));
      resetTimer = null;
    }, 1800);
  });
  return copyBtn;
}

function getScopedStorageKey(baseKey) {
  const u = state && state.user;
  const rawKey = u
    ? u.id !== undefined && u.id !== null
      ? String(u.id)
      : u.username || u.email || ""
    : "";
  const scope =
    String(rawKey || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9._@-]+/g, "_") || "guest";
  return `${baseKey}:${scope}`;
}

function findPrecedingUserPrompt(targetMsg) {
  const list = state.isIncognito
    ? state.incognitoMessages
    : state.activeChat && Array.isArray(state.activeChat.messages)
      ? state.activeChat.messages
      : [];
  if (!Array.isArray(list) || list.length === 0) return "";
  let idx = list.indexOf(targetMsg);
  if (idx < 0 && targetMsg && targetMsg.id != null) {
    idx = list.findIndex((m) => m && m.id === targetMsg.id);
  }
  if (idx < 0) idx = list.length;
  for (let i = idx - 1; i >= 0; i -= 1) {
    const m = list[i];
    if (m && m.role === "user" && String(m.content || "").trim()) {
      return String(m.content || "").trim();
    }
  }
  return "";
}

function transferAssistantMessageToStudio(studioKind, msg) {
  if (!msg) return;
  const cleanContent = extractCleanCopyText(msg.content || "") || String(msg.content || "").trim();
  const prompt = findPrecedingUserPrompt(msg);
  if (!cleanContent && !prompt) return;
  const rawTitle = (prompt || cleanContent).split(/\r?\n/)[0].trim().slice(0, 90);
  const payload = {
    prompt: prompt.slice(0, 1500),
    content: cleanContent.slice(0, 12000),
    title: rawTitle,
    createdAt: Date.now(),
  };
  const isSlides = studioKind === "slides";
  const key = getScopedStorageKey(isSlides ? CHAT_TO_SLIDES_KEY : CHAT_TO_CHARTS_KEY);
  try {
    localStorage.setItem(key, JSON.stringify(payload));
  } catch {
    // Ignore quota errors
  }
  window.location.href = isSlides ? "/slides" : "/charts";
}

function hasInlinePythonChartBlock(msg, contentContainer = null) {
  if (
    contentContainer &&
    contentContainer.querySelector &&
    contentContainer.querySelector(".pyodide-open-charts-btn, .code-output-charts")
  ) {
    return true;
  }
  const raw = String((msg && msg.content) || "");
  if (!raw) return false;
  const hasPyFence = /```(?:python|py)\b/i.test(raw);
  const hasPlotLib = /(?:import\s+matplotlib|from\s+matplotlib|matplotlib\.pyplot|\bplt\.|\bseaborn\b)/i.test(raw);
  return hasPyFence && hasPlotLib;
}

function buildAssistantActionsBar(msg, speechKey, contentContainer = null) {
  const bar = document.createElement("div");
  bar.className = "message-actions-bar";

  bar.appendChild(createMessageCopyButton(() => msg.content));

  const ttsBtn = document.createElement("button");
  ttsBtn.type = "button";
  ttsBtn.className = "msg-action-btn tts-btn";
  ttsBtn.dataset.speechKey = speechKey;
  ttsBtn.title = tr("tts.speak_edge_title");
  ttsBtn.appendChild(createSvgIcon("volume-2", "ui-icon-xs"));
  ttsBtn.addEventListener("click", () => {
    const bubble = ttsBtn.closest(".message-bubble");
    const targetContent =
      contentContainer || (bubble ? bubble.querySelector(".message-content") : null);
    const fallbackMain = splitThinkingAndContent(msg.content).mainText;
    const cleanText = extractSpeakableTextFromContainer(
      targetContent,
      fallbackMain || msg.content
    );
    speakText(cleanText, speechKey, { allowEmptyFallback: true });
  });
  bar.appendChild(ttsBtn);

  if (!state.isIncognito) {
    const upBtn = document.createElement("button");
    upBtn.type = "button";
    upBtn.className = `msg-action-btn${msg.feedback === "up" ? " active-up" : ""}`;
    upBtn.title = tr("chat.rate_up_title");
    upBtn.setAttribute("aria-label", tr("chat.rate_up_aria"));
    upBtn.appendChild(createSvgIcon("thumbs-up", "ui-icon-xs"));

    const downBtn = document.createElement("button");
    downBtn.type = "button";
    downBtn.className = `msg-action-btn${msg.feedback === "down" ? " active-down" : ""}`;
    downBtn.title = tr("chat.rate_down_title");
    downBtn.setAttribute("aria-label", tr("chat.rate_down_aria"));
    downBtn.appendChild(createSvgIcon("thumbs-down", "ui-icon-xs"));

    upBtn.addEventListener("click", () => submitFeedback(msg, "up", upBtn, downBtn));
    downBtn.addEventListener("click", () => submitFeedback(msg, "down", upBtn, downBtn));

    const rememberBtn = document.createElement("button");
    rememberBtn.type = "button";
    rememberBtn.className = "msg-action-btn";
    rememberBtn.title = tr("chat.remember_title");
    setButtonIconText(rememberBtn, "brain", tr("chat.remember"), "ui-icon-xs");
    rememberBtn.addEventListener("click", () => rememberMessage(msg, rememberBtn));

    bar.appendChild(upBtn);
    bar.appendChild(downBtn);
    bar.appendChild(rememberBtn);
  }

  const regenBtn = document.createElement("button");
  regenBtn.type = "button";
  regenBtn.className = "msg-action-btn msg-regen-btn";
  regenBtn.title = tr("chat.regenerate_title");
  regenBtn.disabled = Boolean(state.isStreaming);
  setButtonIconText(regenBtn, "refresh-cw", tr("chat.regenerate"), "ui-icon-xs");
  regenBtn.addEventListener("click", () => {
    regenerateAssistantMessage(msg, { upgradeToPro: false });
  });
  bar.appendChild(regenBtn);

  if (Array.isArray(msg.variants) && msg.variants.length > 1) {
    const totalVariants = msg.variants.length;
    const rawIdx = Number(msg.active_variant_index ?? msg.activeVariantIndex ?? totalVariants - 1);
    const activeIdx = Math.max(0, Math.min(totalVariants - 1, Number.isFinite(rawIdx) ? rawIdx : 0));

    const carousel = document.createElement("div");
    carousel.className = "variant-carousel";

    const prevBtn = document.createElement("button");
    prevBtn.type = "button";
    prevBtn.className = "msg-action-btn variant-nav-btn";
    prevBtn.title = tr("chat.variant_prev");
    prevBtn.setAttribute("aria-label", tr("chat.variant_prev"));
    prevBtn.disabled = Boolean(state.isStreaming || activeIdx <= 0);
    prevBtn.appendChild(createSvgIcon("chevron-left", "ui-icon-xs"));
    prevBtn.addEventListener("click", () => {
      const rowEl = bar.closest(".message-row");
      switchAssistantVariant(msg, activeIdx - 1, rowEl);
    });

    const counter = document.createElement("span");
    counter.className = "variant-counter";
    counter.textContent = `${activeIdx + 1} / ${totalVariants}`;

    const nextBtn = document.createElement("button");
    nextBtn.type = "button";
    nextBtn.className = "msg-action-btn variant-nav-btn";
    nextBtn.title = tr("chat.variant_next");
    nextBtn.setAttribute("aria-label", tr("chat.variant_next"));
    nextBtn.disabled = Boolean(state.isStreaming || activeIdx >= totalVariants - 1);
    nextBtn.appendChild(createSvgIcon("chevron-right", "ui-icon-xs"));
    nextBtn.addEventListener("click", () => {
      const rowEl = bar.closest(".message-row");
      switchAssistantVariant(msg, activeIdx + 1, rowEl);
    });

    carousel.appendChild(prevBtn);
    carousel.appendChild(counter);
    carousel.appendChild(nextBtn);
    bar.appendChild(carousel);
  }

  const rawMsgModel =
    (msg.modelMeta && msg.modelMeta.model) ||
    (msg.model_meta && msg.model_meta.model) ||
    (state.mode === "manual" ? state.manualModel : "ilkor-flash");
  const msgModelId = normalizeModelId(rawMsgModel);
  const escalateModelId = getEscalationTargetModel(msgModelId);
  if (escalateModelId) {
    const escalateBtn = document.createElement("button");
    escalateBtn.type = "button";
    escalateBtn.className = "msg-action-btn msg-pro-retry-btn";
    escalateBtn.dataset.retryModel = escalateModelId;
    escalateBtn.disabled = Boolean(state.isStreaming);
    if (escalateModelId === "ilkor-flash") {
      escalateBtn.title = tr("chat.retry_flash_title");
      setButtonIconText(escalateBtn, "zap", tr("chat.retry_flash"), "ui-icon-xs");
      escalateBtn.addEventListener("click", () => {
        regenerateAssistantMessage(msg, { targetModelOverride: "ilkor-flash" });
      });
    } else {
      escalateBtn.title = tr("chat.retry_pro_title");
      setButtonIconText(escalateBtn, "sparkles", tr("chat.retry_pro"), "ui-icon-xs");
      escalateBtn.addEventListener("click", () => {
        regenerateAssistantMessage(msg, { upgradeToPro: true, targetModelOverride: "ilkor-pro" });
      });
    }
    bar.appendChild(escalateBtn);
  }

  if (!msg.error) {
    const slidesBtn = document.createElement("button");
    slidesBtn.type = "button";
    slidesBtn.className = "msg-action-btn msg-studio-btn";
    slidesBtn.dataset.chatTransfer = "slides";
    slidesBtn.title = tr("chat.open_in_slides_title");
    slidesBtn.disabled = Boolean(state.isStreaming);
    setButtonIconText(slidesBtn, "presentation", tr("chat.open_in_slides"), "ui-icon-xs");
    slidesBtn.addEventListener("click", () => transferAssistantMessageToStudio("slides", msg));
    bar.appendChild(slidesBtn);

    if (!hasInlinePythonChartBlock(msg, contentContainer)) {
      const chartsBtn = document.createElement("button");
      chartsBtn.type = "button";
      chartsBtn.className = "msg-action-btn msg-studio-btn";
      chartsBtn.dataset.chatTransfer = "charts";
      chartsBtn.title = tr("chat.open_in_charts_title");
      chartsBtn.disabled = Boolean(state.isStreaming);
      setButtonIconText(chartsBtn, "bar-chart", tr("chat.open_in_charts"), "ui-icon-xs");
      chartsBtn.addEventListener("click", () => transferAssistantMessageToStudio("charts", msg));
      bar.appendChild(chartsBtn);
    }
  }

  window.requestAnimationFrame(() => syncSpeechButtonsUI());
  return bar;
}

function buildMessageRow(msg, isStreamingThis = false, indexFallback = 0) {
  const row = document.createElement("div");
  row.className = `message-row role-${msg.role}`;

  const modelMeta = msg.modelMeta || msg.model_meta || null;
  if (msg.role === "assistant") {
    row.appendChild(createModelBadgeRow(modelMeta));
  }

  const bubble = document.createElement("div");
  bubble.className = `message-bubble${msg.error ? " has-error" : ""}`;

  if (msg.role === "user") {
    if (Array.isArray(msg.attachments) && msg.attachments.length > 0) {
      const attWrap = document.createElement("div");
      attWrap.className = "message-attachments";
      msg.attachments.forEach((att) => {
        const badge = document.createElement("span");
        badge.className = "user-attachment-chip";
        if (att.is_image && att.image_base64) {
          const thumb = document.createElement("img");
          thumb.className = "attachment-thumb";
          thumb.src = `data:${att.mime_type || "image/png"};base64,${att.image_base64}`;
          thumb.alt = att.filename || tr("chat.image_alt");
          badge.appendChild(thumb);
          const lbl = document.createElement("span");
          lbl.textContent = att.filename || tr("chat.image_alt");
          badge.appendChild(lbl);
        } else {
          appendNonImageAttachmentContent(badge, att);
        }
        attWrap.appendChild(badge);
      });
      bubble.appendChild(attWrap);
    }
    const textNode = document.createElement("div");
    textNode.textContent = msg.content;
    bubble.appendChild(textNode);
  } else {
    const contentDiv = document.createElement("div");
    contentDiv.className = `message-content${isStreamingThis ? " streaming-cursor" : ""}`;
    bubble.appendChild(contentDiv);
    const msgMeta = msg.modelMeta || msg.model_meta;
    const msgEffThinkingLevel = normalizeThinkingLevel(
      (msgMeta && (msgMeta.effective_thinking_level || msgMeta.thinking_level)) ||
        msg.effectiveThinkingLevel ||
        msg.requestedThinkingLevel ||
        "auto"
    );
    const msgReqThinkingLevel = normalizeThinkingLevel(
      (msgMeta && msgMeta.requested_thinking_level) ||
        msg.requestedThinkingLevel ||
        msgEffThinkingLevel
    );
    if (
      msg.content ||
      msg.thinkingText ||
      msg.thinkingInterrupted ||
      (Array.isArray(msg.thinkingSteps) && msg.thinkingSteps.length > 0)
    ) {
      renderAssistantBubbleContent(
        bubble,
        contentDiv,
        msg.content,
        isStreamingThis,
        msg.thinkingSteps || [],
        msg.thinkingText || msg.thinkingInterrupted
          ? {
              thinkingText: msg.thinkingText,
              isThinkingStreamOpen: Boolean(msg.isThinkingStreamOpen),
              thinkingInterrupted: Boolean(msg.thinkingInterrupted),
              thinkingInterruptedReason: msg.thinkingInterruptedReason || "",
            }
          : null,
        msg.sources || [],
        msgEffThinkingLevel,
        msgReqThinkingLevel
      );
    }

    const sourcesBlock = buildSourcesBlock(msg.sources);
    if (sourcesBlock) {
      bubble.appendChild(sourcesBlock);
    }

    if (msg.error) {
      const errorBox = document.createElement("div");
      errorBox.className = "message-error-box";
      errorBox.textContent = msg.error;
      bubble.appendChild(errorBox);
    }

    if (!isStreamingThis && msg.content && msg.content.trim()) {
      const vIdx = Number(msg.active_variant_index ?? msg.activeVariantIndex ?? 0);
      const speechKey = `msg_${msg.id || indexFallback}_v${Number.isFinite(vIdx) ? vIdx : 0}`;
      bubble.appendChild(buildAssistantActionsBar(msg, speechKey, contentDiv));
    }
  }

  row.appendChild(bubble);
  if (msg.role === "user" && extractCleanCopyText(msg.content)) {
    const userActions = document.createElement("div");
    userActions.className = "user-message-actions";
    userActions.appendChild(createMessageCopyButton(() => msg.content));

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "msg-action-btn msg-edit-btn";
    editBtn.title = tr("chat.edit_title");
    editBtn.setAttribute("aria-label", tr("chat.edit_aria"));
    editBtn.disabled = Boolean(state.isStreaming);
    editBtn.appendChild(createSvgIcon("pencil", "ui-icon-xs"));
    editBtn.addEventListener("click", () => {
      openInlineUserMessageEditor(msg, bubble, userActions);
    });
    userActions.appendChild(editBtn);

    row.appendChild(userActions);
  }
  return row;
}

function openInlineUserMessageEditor(msg, bubble, userActions) {
  if (state.isStreaming || !bubble || bubble.querySelector(".user-edit-form")) return;
  const originalText = String(msg.content || "");
  const existingChildren = Array.from(bubble.children);
  const textChildren = existingChildren.filter(
    (node) => !node.classList.contains("message-attachments")
  );
  textChildren.forEach((node) => node.classList.add("hidden"));
  if (userActions) userActions.classList.add("hidden");

  const form = document.createElement("div");
  form.className = "user-edit-form";

  const textarea = document.createElement("textarea");
  textarea.className = "user-edit-textarea";
  textarea.value = originalText;

  const actions = document.createElement("div");
  actions.className = "user-edit-actions";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "user-edit-btn";
  cancelBtn.textContent = tr("chat.edit_cancel");

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "user-edit-btn user-edit-btn-primary";
  saveBtn.textContent = tr("chat.edit_save_send");

  const closeEditor = () => {
    form.remove();
    textChildren.forEach((node) => node.classList.remove("hidden"));
    if (userActions) userActions.classList.remove("hidden");
  };

  const submitEdit = async () => {
    const nextText = textarea.value.trim();
    if (!nextText) {
      showToast(tr("chat.edit_empty"));
      textarea.focus();
      return;
    }
    saveBtn.disabled = true;
    cancelBtn.disabled = true;
    await editUserMessageAndRegenerate(msg, nextText);
  };

  cancelBtn.addEventListener("click", closeEditor);
  saveBtn.addEventListener("click", submitEdit);
  textarea.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeEditor();
    } else if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      submitEdit();
    }
  });

  actions.appendChild(cancelBtn);
  actions.appendChild(saveBtn);
  form.appendChild(textarea);
  form.appendChild(actions);
  bubble.appendChild(form);
  textarea.focus();
  textarea.setSelectionRange(textarea.value.length, textarea.value.length);
}


