/* Ilkor AI — Отправка сообщений, SSE-стриминг, остановка, перегенерация, переключение вариантов и редактирование. */
"use strict";


async function switchAssistantVariant(msg, targetIndex, rowEl) {
  if (state.isStreaming || !Array.isArray(msg.variants)) return;
  if (targetIndex < 0 || targetIndex >= msg.variants.length) return;
  const isIncognito = Boolean(state.isIncognito);

  if (
    state.activeSpeechMsgKey &&
    msg.id &&
    state.activeSpeechMsgKey.startsWith(`msg_${msg.id}`)
  ) {
    stopSpeech();
  }

  try {
    if (!isIncognito && msg.id) {
      const data = await apiJson(`/api/messages/${msg.id}/variant`, {
        method: "PATCH",
        body: JSON.stringify({ index: targetIndex }),
      });
      const updated = data && data.message ? data.message : null;
      if (updated) {
        msg.content = updated.content;
        msg.modelMeta = updated.model_meta || null;
        msg.model_meta = updated.model_meta || null;
        msg.sources = Array.isArray(updated.sources) ? updated.sources : [];
        msg.error = updated.error || null;
        msg.variants = Array.isArray(updated.variants) ? updated.variants : msg.variants;
        msg.active_variant_index = Number(updated.active_variant_index ?? targetIndex);
      }
    } else {
      const chosen = msg.variants[targetIndex];
      if (!chosen) return;
      msg.content = String(chosen.content || "");
      msg.modelMeta = chosen.model_meta || null;
      msg.model_meta = chosen.model_meta || null;
      msg.sources = Array.isArray(chosen.sources) ? chosen.sources : [];
      msg.error = chosen.error || null;
      msg.active_variant_index = targetIndex;
    }

    if (rowEl && rowEl.parentNode) {
      const replacement = buildMessageRow(msg, false, 0);
      rowEl.parentNode.replaceChild(replacement, rowEl);
    } else {
      renderActiveChat();
    }
  } catch (err) {
    showToast((err && err.message) || tr("chat.variant_switch_err"));
  }
}

async function editUserMessageAndRegenerate(targetMsg, newContent) {
  if (!state.user || state.isStreaming) return;
  const isIncognito = Boolean(state.isIncognito);
  const targetMessagesList = isIncognito
    ? state.incognitoMessages
    : (state.activeChat && Array.isArray(state.activeChat.messages)
        ? state.activeChat.messages
        : null);
  if (!targetMessagesList) return;

  const msgIdx = targetMessagesList.findIndex(
    (m) => m === targetMsg || (targetMsg && targetMsg.id && m && m.id === targetMsg.id)
  );
  if (msgIdx < 0) return;

  stopSpeech();

  try {
    if (!isIncognito) {
      if (!targetMsg.id) return;
      await apiJson(`/api/messages/${targetMsg.id}`, {
        method: "PATCH",
        body: JSON.stringify({ content: newContent }),
      });
    }
  } catch (err) {
    showToast((err && err.message) || tr("chat.edit_err"));
    renderActiveChat();
    return;
  }

  targetMessagesList[msgIdx].content = newContent;
  targetMessagesList.splice(msgIdx + 1);
  renderActiveChat();

  const priorIncognitoMessages = isIncognito
    ? targetMessagesList
        .filter((m) => m && (m.role === "user" || m.role === "assistant") && String(m.content || "").trim())
        .map((m) => ({ role: m.role, content: m.content }))
    : null;

  const assistantMsg = {
    id: null,
    role: "assistant",
    content: "",
    thinkingText: "",
    isThinkingStreamOpen: false,
    requestedThinkingLevel: state.thinkingLevel,
    modelMeta: null,
    sources: [],
    thinkingSteps: [],
    variants: [],
    active_variant_index: 0,
    feedback: null,
    error: null,
  };
  targetMessagesList.push(assistantMsg);
  el.welcomeScreen.classList.add("hidden");

  const assistantRow = buildMessageRow(assistantMsg, true, targetMessagesList.length);
  el.messagesList.appendChild(assistantRow);
  scrollToBottom(true);

  const currentDomainsRaw = el.customDomainsInput
    ? el.customDomainsInput.value
    : state.customDomains;
  state.customDomains = currentDomainsRaw;

  const requestMode = state.mode === "manual" ? "manual" : "auto";
  const thinkingValue =
    requestMode === "manual" && state.manualModel === "ilkor-pro"
      ? true
      : Boolean(state.thinkingEnabled);

  const requestBody = {
    chat_id: isIncognito ? null : state.activeChatId,
    message: null,
    messages: priorIncognitoMessages,
    incognito: isIncognito,
    regenerate: true,
    regenerate_message_id: null,
    think: thinkingValue,
    enable_thinking: thinkingValue,
    thinking_level: state.thinkingLevel,
    mode: requestMode,
    model: requestMode === "manual" ? state.manualModel : null,
    search_mode: state.searchMode,
    search_presets:
      state.searchMode === "targeted" ? [...state.selectedPresets] : [],
    search_domains:
      state.searchMode === "targeted" ? parseCustomDomains(currentDomainsRaw) : [],
  };

  await streamAssistantResponse({
    requestBody,
    assistantMsg,
    assistantRow,
    targetMessagesList,
    isIncognito,
    hasAttachedImages: false,
    initialAllowThinkingBox: Boolean(thinkingValue) || state.searchMode !== "off",
    requestMode,
  });
}


// ==========================================================================
// 9. ОТПРАВКА СООБЩЕНИЯ, SHIMMER-СТАТУСЫ И SSE-СТРИМИНГ
// ==========================================================================
function setStreamingUI(isStreaming) {
  state.isStreaming = isStreaming;
  el.sendBtn.classList.toggle("hidden", isStreaming);
  el.stopBtn.classList.toggle("hidden", !isStreaming);
  el.sendBtn.disabled = isStreaming;
  document.querySelectorAll(".msg-regen-btn, .msg-pro-retry-btn, .msg-edit-btn").forEach((btn) => {
    btn.disabled = Boolean(isStreaming);
  });
}

function stopGeneration() {
  // Контроллер сбрасывается в finally стрима, иначе UI остаётся в режиме «идёт генерация».
  if (state.abortController) {
    state.abortController.abort();
  }
}

function parseSseBlock(rawBlock) {
  const lines = rawBlock.split(/\r?\n/);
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

async function streamAssistantResponse({
  requestBody,
  assistantMsg,
  assistantRow,
  targetMessagesList,
  isIncognito,
  hasAttachedImages = false,
  initialAllowThinkingBox = false,
  requestMode = "auto",
}) {
  let badgeContainer = assistantRow.querySelector(".model-badge-row");
  const bubbleEl = assistantRow.querySelector(".message-bubble");
  const contentEl = assistantRow.querySelector(".message-content");
  let warningBannerEl = null;
  let allowThinkingBox = Boolean(initialAllowThinkingBox);

  function currentExtraThinking() {
    return assistantMsg.thinkingText ||
      assistantMsg.isThinkingStreamOpen ||
      assistantMsg.thinkingInterrupted ||
      assistantMsg.thinkingTruncated ||
      Number.isFinite(assistantMsg.thinkingDurationSec)
      ? {
          thinkingText: assistantMsg.thinkingText,
          isThinkingStreamOpen: assistantMsg.isThinkingStreamOpen,
          thinkingInterrupted: Boolean(assistantMsg.thinkingInterrupted),
          thinkingTruncated: Boolean(assistantMsg.thinkingTruncated),
          thinkingInterruptedReason: assistantMsg.thinkingInterruptedReason || "",
          thinkingDurationSec: Number.isFinite(assistantMsg.thinkingDurationSec)
            ? assistantMsg.thinkingDurationSec
            : null,
        }
      : null;
  }

  function currentThinkingLevel() {
    return (
      (assistantMsg.modelMeta &&
        (assistantMsg.modelMeta.effective_thinking_level ||
          assistantMsg.modelMeta.thinking_level)) ||
      assistantMsg.effectiveThinkingLevel ||
      assistantMsg.requestedThinkingLevel ||
      "auto"
    );
  }

  function currentRequestedThinkingLevel() {
    return (
      (assistantMsg.modelMeta && assistantMsg.modelMeta.requested_thinking_level) ||
      assistantMsg.requestedThinkingLevel ||
      "auto"
    );
  }

  function pushThinkingStep(stage, iconName, text, markPrevDone = true) {
    const cleanText = stripLeadingEmojis(text || "").trim();
    if (!cleanText) return;

    if (markPrevDone) {
      assistantMsg.thinkingSteps.forEach((step) => {
        step.done = true;
      });
    }

    const lastStep = assistantMsg.thinkingSteps[assistantMsg.thinkingSteps.length - 1];
    if (lastStep && lastStep.stage === stage && lastStep.text === cleanText) {
      lastStep.icon = iconName || lastStep.icon;
      lastStep.done = false;
    } else {
      assistantMsg.thinkingSteps.push({
        stage,
        icon: iconName || "sparkles",
        text: cleanText,
        done: false,
      });
    }

    syncThinkingBox(
      bubbleEl,
      contentEl,
      getParsedThinkingForRender(assistantMsg.content, currentExtraThinking()),
      true,
      assistantMsg.thinkingSteps,
      currentThinkingLevel(),
      currentRequestedThinkingLevel()
    );
    scrollToBottom(false);
  }

  function resolveStatusText(statusCode, params) {
    const cleanCode = String(statusCode || "").trim();
    if (!cleanCode) return "";
    const dictMap = typeof window !== "undefined" ? window.TRANSLATIONS : null;
    if (!dictMap) return "";
    const lang = currentLang();
    const key = `status.${cleanCode}`;
    if (
      (dictMap[lang] && Object.prototype.hasOwnProperty.call(dictMap[lang], key)) ||
      (dictMap.en && Object.prototype.hasOwnProperty.call(dictMap.en, key))
    ) {
      return tr(key, params && typeof params === "object" ? params : {});
    }
    return "";
  }

  function applyStatusEvent(statusData) {
    if (!statusData) return;
    const shouldLocalize = currentLang() !== "ru";
    const hasCyr = (s) => /[\u0400-\u04FF]/.test(String(s || ""));
    if (statusData.stage === "warning" || statusData.level === "warning") {
      if (!warningBannerEl) {
        warningBannerEl = document.createElement("div");
        warningBannerEl.className = "search-warning-line";
        bubbleEl.insertBefore(warningBannerEl, contentEl);
      }
      const codedWarn = resolveStatusText(statusData.status_code, statusData.params);
      const rawWarn = stripLeadingEmojis(statusData.message || "");
      const warnText =
        codedWarn ||
        (!rawWarn || (shouldLocalize && hasCyr(rawWarn))
          ? tr("status.search_empty_warning")
          : rawWarn);
      setButtonIconText(warningBannerEl, "alert-triangle", warnText, "ui-icon-xs");
      showToast(warnText);
      scrollToBottom(false);
      return;
    }

    const isTargetedSearch =
      statusData.stage === "searching" &&
      Array.isArray(statusData.domains) &&
      statusData.domains.length > 0;
    const stageKeyMap = {
      vision: "status.vision",
      routing: "status.routing",
      rewriting: "status.rewriting",
      searching: isTargetedSearch ? "status.searching_targeted" : "status.searching",
      reading: "status.reading",
      generating: "status.generating",
    };
    const codedMsg = resolveStatusText(statusData.status_code, statusData.params);
    const rawMsg = stripLeadingEmojis(statusData.message || "");
    const localizedStageText = stageKeyMap[statusData.stage]
      ? tr(stageKeyMap[statusData.stage])
      : tr("status.generating");
    let cleanMsg =
      codedMsg ||
      (!rawMsg || (shouldLocalize && hasCyr(rawMsg)) ? localizedStageText : rawMsg);
    if (statusData.stage === "searching" && !isTargetedSearch && statusData.query) {
      const shortQ = String(statusData.query).trim().slice(0, 56);
      if (shortQ) {
        cleanMsg = tr("status.searching_query", { query: shortQ });
      }
    }

    const isSpecialStage =
      statusData.stage === "vision" ||
      statusData.stage === "rewriting" ||
      statusData.stage === "searching" ||
      statusData.stage === "reading";
    if (!allowThinkingBox && !isSpecialStage && assistantMsg.thinkingSteps.length === 0) {
      return;
    }
    let iconName = "sparkles";
    if (statusData.stage === "vision") {
      iconName = "image";
    } else if (statusData.stage === "rewriting") {
      iconName = "search";
    } else if (statusData.stage === "searching") {
      iconName = "globe";
    } else if (statusData.stage === "reading") {
      iconName = "file-text";
    } else if (statusData.stage === "generating") {
      const modelKey = assistantMsg.modelMeta
        ? normalizeModelId(assistantMsg.modelMeta.model)
        : "";
      iconName =
        modelKey === "ilkor-pro"
          ? "brain"
          : modelKey === "ilkor-vision"
            ? "eye"
            : modelKey === "ilkor-1.5-flash-lite" || modelKey === "ilkor-flash-lite"
              ? "feather"
              : "zap";
    }
    pushThinkingStep(statusData.stage || "status", iconName, cleanMsg, true);
  }

  if (allowThinkingBox) {
    if (hasAttachedImages) {
      pushThinkingStep("vision", "image", tr("status.vision"), false);
    } else if (requestMode === "auto") {
      pushThinkingStep("routing", "sparkles", tr("status.routing"), false);
    } else if (state.searchMode !== "off") {
      pushThinkingStep("rewriting", "search", tr("status.rewriting"), false);
    } else {
      pushThinkingStep("generating", "sparkles", tr("status.generating"), false);
    }
  }

  const controller = new AbortController();
  if (state.abortController) {
    try {
      state.abortController.abort();
    } catch {
      // Ignore prior abort error
    }
  }
  state.abortController = controller;
  setStreamingUI(true);

  let rafId = null;
  let isStreamFinished = false;
  let receivedDoneEvent = false;
  let streamDoneReason = null;
  let wasStoppedByUser = false;
  let streamReader = null;
  let hadAnswerTokens = false;
  function scheduleMarkdownRender() {
    if (isStreamFinished || rafId !== null) return;
    rafId = window.requestAnimationFrame(() => {
      rafId = null;
      if (isStreamFinished) return;
      renderAssistantBubbleContent(
        bubbleEl,
        contentEl,
        assistantMsg.content,
        true,
        assistantMsg.thinkingSteps,
        currentExtraThinking(),
        assistantMsg.sources || [],
        currentThinkingLevel(),
        currentRequestedThinkingLevel()
      );
      scrollToBottom(false);
    });
  }

  function applyMetaEvent(metaData) {
    assistantMsg.modelMeta = metaData;
    if (metaData && typeof metaData.effective_thinking_level === "string") {
      assistantMsg.effectiveThinkingLevel = normalizeThinkingLevel(
        metaData.effective_thinking_level
      );
    } else if (metaData && typeof metaData.thinking_level === "string") {
      assistantMsg.effectiveThinkingLevel = normalizeThinkingLevel(metaData.thinking_level);
    }
    if (metaData && typeof metaData.requested_thinking_level === "string") {
      assistantMsg.requestedThinkingLevel = normalizeThinkingLevel(
        metaData.requested_thinking_level
      );
    }
    if (metaData && metaData.thinking_enabled) {
      allowThinkingBox = true;
    }
    const freshBadgeRow = createModelBadgeRow(assistantMsg.modelMeta);
    badgeContainer.replaceWith(freshBadgeRow);
    badgeContainer = freshBadgeRow;

    if (!isIncognito && metaData.chat_id && metaData.chat_title && state.activeChat) {
      state.activeChat.title = metaData.chat_title;
      el.activeChatTitle.textContent = metaData.chat_title;
      const summary = state.chats.find((c) => c.id === metaData.chat_id);
      if (summary) {
        summary.title = metaData.chat_title;
        summary.updated_at = new Date().toISOString();
        sortChatsInState();
        renderSidebar();
      }
    }
  }

  function applySourcesEvent(sourcesPayload) {
    const items = Array.isArray(sourcesPayload.items) ? sourcesPayload.items : [];
    assistantMsg.sources = items;
    const foundCount = Number.isFinite(sourcesPayload && sourcesPayload.count)
      ? Number(sourcesPayload.count)
      : items.length;
    const hasSearchActivity =
      requestBody.search_mode !== "off" ||
      foundCount > 0 ||
      (assistantMsg.thinkingSteps || []).some(
        (s) => s && (s.stage === "rewriting" || s.stage === "searching" || s.stage === "reading")
      );
    if (hasSearchActivity) {
      assistantMsg.thinkingSteps.forEach((step) => {
        step.done = true;
      });
      assistantMsg.thinkingSteps.push({
        stage: "sources",
        icon: "globe",
        text:
          foundCount > 0
            ? tr("status.sources_found", { count: foundCount })
            : tr("status.sources_empty"),
        done: true,
      });
      syncThinkingBox(
        bubbleEl,
        contentEl,
        getParsedThinkingForRender(assistantMsg.content, currentExtraThinking()),
        true,
        assistantMsg.thinkingSteps,
        currentThinkingLevel(),
        currentRequestedThinkingLevel()
      );
    }

    const existingSources = bubbleEl.querySelector(".sources-block");
    if (existingSources) existingSources.remove();

    if (assistantMsg.content) {
      linkifyCitations(contentEl, items);
    }

    const sourcesBlock = buildSourcesBlock(items);
    if (sourcesBlock) {
      const actionsBar = bubbleEl.querySelector(":scope > .message-actions-bar");
      if (actionsBar) {
        bubbleEl.insertBefore(sourcesBlock, actionsBar);
      } else {
        bubbleEl.appendChild(sourcesBlock);
      }
    }
    scrollToBottom(false);
  }

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
      signal: controller.signal,
    });

    if (response.status === 401) {
      handleSessionExpired();
      throw new Error(tr("auth.err_session_expired"));
    }

    if (!response.ok || !response.body) {
      let detail = tr("error.http_server", { status: response.status });
      if (response.status === 413) detail = tr("error.payload_too_large");
      let errorCode = "";
      try {
        const errJson = await response.json();
        if (errJson && typeof errJson.error_code === "string") {
          errorCode = errJson.error_code.trim();
        }
        if (errJson.detail) detail = normalizeErrorDetail(errJson.detail);
      } catch {
        // Keep fallback error message
      }
      if (errorCode) {
        const translated = resolveApiErrorMessage(errorCode, detail);
        if (translated) detail = translated;
      }
      if (!errorCode && response.status === 429 && currentLang() !== "ru" && /[\u0400-\u04FF]/.test(String(detail))) {
        detail = tr("error.quota_exhausted");
      }
      if (response.status === 403) {
        if (!errorCode && currentLang() !== "ru" && /[\u0400-\u04FF]/.test(String(detail)) && String(detail).includes("Pro")) {
          detail = tr("model.pro_restricted_toast");
        }
        showToast(detail);
        if (!errorCode || errorCode === "pro_access_required") {
          openSettingsModal("subscription");
        }
      } else if (response.status === 429) {
        showToast(detail);
      }
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    streamReader = reader;
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const applyDoneData = (doneData) => {
      if (!doneData) return;
      receivedDoneEvent = true;
      streamDoneReason = doneData.done_reason || null;
      assistantMsg.streamInterrupted = Boolean(
        doneData.interrupted || streamDoneReason === "interrupted"
      );
      assistantMsg.isThinkingStreamOpen = false;
      assistantMsg.thinkingTruncated = Boolean(doneData.thinking_truncated);
      if (Number.isFinite(doneData.total_duration_ms) && doneData.total_duration_ms >= 500) {
        assistantMsg.thinkingDurationSec = Math.max(
          1,
          Math.round(doneData.total_duration_ms / 1000)
        );
      }
      if (doneData.thinking_interrupted || doneData.thinking_truncated) {
        assistantMsg.thinkingInterrupted = Boolean(doneData.thinking_interrupted);
        assistantMsg.thinkingInterruptedReason =
          streamDoneReason === "interrupted" ? "stream" : "limit";
      }
      if (
        assistantMsg.streamInterrupted &&
        !assistantMsg.error &&
        !String(assistantMsg.content || "").trim() &&
        !String(assistantMsg.thinkingText || "").trim()
      ) {
        assistantMsg.error = tr("error.server_no_response");
      }
      if (doneData.message_id) {
        assistantMsg.id = doneData.message_id;
      }
      if (Array.isArray(doneData.variants) && doneData.variants.length > 0) {
        assistantMsg.variants = doneData.variants;
        assistantMsg.active_variant_index = Number(
          doneData.active_variant_index ?? doneData.variants.length - 1
        );
        delete assistantMsg._priorVariants;
        delete assistantMsg._priorActiveIndex;
      } else if (
        Array.isArray(assistantMsg._priorVariants) &&
        assistantMsg._priorVariants.length > 0
      ) {
        const hasTextNow = Boolean(String(assistantMsg.content || "").trim());
        if (hasTextNow) {
          const nextVariants = [
            ...assistantMsg._priorVariants,
            {
              content: String(assistantMsg.content || ""),
              model_meta: assistantMsg.modelMeta || null,
              sources: Array.isArray(assistantMsg.sources) ? assistantMsg.sources : [],
              error: assistantMsg.error || null,
              created_at: new Date().toISOString(),
            },
          ];
          assistantMsg.variants = nextVariants;
          assistantMsg.active_variant_index = nextVariants.length - 1;
        } else {
          const fbIdx = Math.max(
            0,
            Math.min(
              assistantMsg._priorVariants.length - 1,
              Number(assistantMsg._priorActiveIndex ?? assistantMsg._priorVariants.length - 1)
            )
          );
          assistantMsg.variants = assistantMsg._priorVariants;
          assistantMsg.active_variant_index = fbIdx;
        }
        delete assistantMsg._priorVariants;
        delete assistantMsg._priorActiveIndex;
      }
      if (doneData.quota && state.user) {
        state.user.quota = doneData.quota;
        renderAccountCard();
      }
      assistantMsg.thinkingSteps = (assistantMsg.thinkingSteps || [])
        .filter((step) => step && step.stage !== "generating")
        .map((step) => ({ ...step, done: true }));
      syncThinkingBox(
        bubbleEl,
        contentEl,
        getParsedThinkingForRender(assistantMsg.content, currentExtraThinking()),
        false,
        assistantMsg.thinkingSteps,
        currentThinkingLevel(),
        currentRequestedThinkingLevel()
      );
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() || "";

      for (const rawBlock of parts) {
        if (!rawBlock.trim()) continue;
        const parsed = parseSseBlock(rawBlock);
        if (!parsed) continue;

        if (parsed.event === "meta") {
          applyMetaEvent(parsed.data);
        } else if (parsed.event === "status") {
          applyStatusEvent(parsed.data);
        } else if (parsed.event === "sources") {
          applySourcesEvent(parsed.data);
        } else if (parsed.event === "thinking") {
          const thinkDelta = parsed.data.content ?? parsed.data.text ?? "";
          if (thinkDelta) {
            assistantMsg.thinkingText += thinkDelta;
            assistantMsg.isThinkingStreamOpen = true;
            scheduleMarkdownRender();
          }
        } else if (parsed.event === "token") {
          const tokenStr = parsed.data.content ?? parsed.data.text ?? "";
          if (tokenStr) hadAnswerTokens = true;
          assistantMsg.isThinkingStreamOpen = false;
          assistantMsg.content += tokenStr;
          scheduleMarkdownRender();
        } else if (parsed.event === "done") {
          applyDoneData(parsed.data);
        } else if (parsed.event === "error") {
          assistantMsg.error = parsed.data.message || tr("error.ollama_unknown");
        }
      }
    }

    if (buffer.trim()) {
      const trailing = parseSseBlock(buffer);
      if (trailing && trailing.event === "thinking") {
        assistantMsg.thinkingText += trailing.data.content ?? trailing.data.text ?? "";
      } else if (trailing && trailing.event === "token") {
        const trailingToken = trailing.data.content ?? trailing.data.text ?? "";
        if (trailingToken) hadAnswerTokens = true;
        assistantMsg.isThinkingStreamOpen = false;
        assistantMsg.content += trailingToken;
      } else if (trailing && trailing.event === "status") {
        applyStatusEvent(trailing.data);
      } else if (trailing && trailing.event === "done") {
        applyDoneData(trailing.data);
      } else if (trailing && trailing.event === "sources") {
        applySourcesEvent(trailing.data);
      } else if (trailing && trailing.event === "error") {
        assistantMsg.error = trailing.data.message || tr("error.ollama_unknown");
      }
    }
  } catch (err) {
    if (err && err.name === "AbortError") {
      wasStoppedByUser = true;
      const hasPriorVariants =
        Array.isArray(assistantMsg._priorVariants) && assistantMsg._priorVariants.length > 0;
      if (!assistantMsg.content.trim() && !hasPriorVariants) {
        assistantMsg.content = tr("chat.stopped_by_user");
      }
    } else {
      const rawErrMsg = String((err && err.message) || "").trim();
      const isRawNetErr =
        !rawErrMsg ||
        /^(?:network\s*error|failed\s+to\s+fetch|load\s+failed|networkerror|error\s+in\s+input\s+stream|body\s+stream\s+buffer|the\s+network\s+connection)/i.test(
          rawErrMsg
        ) ||
        (err && err.name === "TypeError" && /network|fetch|stream/i.test(rawErrMsg));
      const hasPartialAnswer = Boolean(String(assistantMsg.content || "").trim());
      if (hasPartialAnswer) {
        streamDoneReason = streamDoneReason || "interrupted";
        assistantMsg.streamInterrupted = true;
        showToast(tr("error.stream_connection_lost"));
      } else {
        assistantMsg.error = isRawNetErr
          ? tr("error.stream_connection_lost")
          : rawErrMsg || tr("error.server_no_response");
      }
    }
  } finally {
    isStreamFinished = true;
    if (rafId !== null) {
      window.cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (wasStoppedByUser && streamReader) {
      try {
        streamReader.cancel().catch(() => {});
      } catch {
        // Ignore cancel error
      }
    }
    if (state.abortController === controller) {
      state.abortController = null;
      setStreamingUI(false);
    }

    const wasThinkingOpenAtEnd = Boolean(assistantMsg.isThinkingStreamOpen);
    assistantMsg.isThinkingStreamOpen = false;
    if (splitThinkingAndContent(assistantMsg.content).isThinkingOpen) {
      assistantMsg.content = `${assistantMsg.content}\n</think>`;
    }

    const parsedAtEnd = getParsedThinkingForRender(
      assistantMsg.content,
      currentExtraThinking()
    );
    const endedInsideThink =
      !wasStoppedByUser &&
      (Boolean(assistantMsg.thinkingInterrupted) ||
        wasThinkingOpenAtEnd ||
        parsedAtEnd.isThinkingOpen ||
        (Boolean(parsedAtEnd.thinkingText) && !parsedAtEnd.mainText));

    if (wasStoppedByUser) {
      const hasRealThought = Boolean(parsedAtEnd.thinkingText && parsedAtEnd.thinkingText.trim());
      const keepStages = new Set(["vision", "rewriting", "searching", "reading", "sources"]);
      assistantMsg.thinkingSteps = (assistantMsg.thinkingSteps || [])
        .filter((step) => step && (hasRealThought ? step.stage !== "generating" : keepStages.has(step.stage)))
        .map((step) => ({ ...step, done: true }));
      if (hasRealThought && !hadAnswerTokens) {
        assistantMsg.thinkingInterrupted = true;
        assistantMsg.thinkingInterruptedReason = "stopped";
      }
    } else if (endedInsideThink && !parsedAtEnd.mainText) {
      const interruptedReason =
        assistantMsg.error ||
        streamDoneReason === "interrupted" ||
        (!receivedDoneEvent && streamDoneReason !== "length")
          ? "stream"
          : "limit";
      assistantMsg.thinkingInterrupted = true;
      assistantMsg.thinkingInterruptedReason = interruptedReason;
      const interruptedText =
        interruptedReason === "stream"
          ? tr("think.interrupted_stream")
          : tr("think.interrupted_limit");
      assistantMsg.thinkingSteps.forEach((step) => {
        step.done = true;
      });
      let generatingStep = null;
      for (let i = assistantMsg.thinkingSteps.length - 1; i >= 0; i -= 1) {
        if (assistantMsg.thinkingSteps[i].stage === "generating") {
          generatingStep = assistantMsg.thinkingSteps[i];
          break;
        }
      }
      if (generatingStep) {
        generatingStep.text = interruptedText;
        generatingStep.icon = "alert-triangle";
        generatingStep.interrupted = true;
      } else {
        assistantMsg.thinkingSteps.push({
          stage: "interrupted",
          icon: "alert-triangle",
          text: interruptedText,
          done: true,
          interrupted: true,
        });
      }
    } else if (assistantMsg.error) {
      assistantMsg.thinkingSteps.forEach((step) => {
        step.done = true;
      });
      const lastStep = assistantMsg.thinkingSteps[assistantMsg.thinkingSteps.length - 1];
      if (lastStep && lastStep.stage === "generating" && !parsedAtEnd.mainText) {
        lastStep.interrupted = true;
        lastStep.icon = "alert-triangle";
      }
    } else {
      assistantMsg.thinkingSteps = (assistantMsg.thinkingSteps || [])
        .filter((step) => step && step.stage !== "generating")
        .map((step) => ({ ...step, done: true }));
    }

    const priorVariantsOnEnd =
      Array.isArray(assistantMsg._priorVariants) && assistantMsg._priorVariants.length > 0
        ? assistantMsg._priorVariants
        : null;
    let restoredPriorVariant = false;
    if (priorVariantsOnEnd && !receivedDoneEvent) {
      const hasPartialText = Boolean(String(assistantMsg.content || "").trim());
      if (!hasPartialText) {
        const fallbackIdx = Math.max(
          0,
          Math.min(
            priorVariantsOnEnd.length - 1,
            Number(assistantMsg._priorActiveIndex ?? priorVariantsOnEnd.length - 1)
          )
        );
        const restored = priorVariantsOnEnd[fallbackIdx];
        assistantMsg.content = String((restored && restored.content) || "");
        assistantMsg.modelMeta = (restored && restored.model_meta) || null;
        assistantMsg.model_meta = assistantMsg.modelMeta;
        assistantMsg.sources = Array.isArray(restored && restored.sources)
          ? restored.sources
          : [];
        assistantMsg.error = (restored && restored.error) || null;
        assistantMsg.thinkingText = "";
        assistantMsg.thinkingInterrupted = false;
        assistantMsg.streamInterrupted = false;
        assistantMsg.variants = priorVariantsOnEnd;
        assistantMsg.active_variant_index = fallbackIdx;
        restoredPriorVariant = true;
        const freshBadgeRow = createModelBadgeRow(assistantMsg.modelMeta);
        badgeContainer.replaceWith(freshBadgeRow);
        badgeContainer = freshBadgeRow;
      } else {
        const combined = [
          ...priorVariantsOnEnd,
          {
            content: String(assistantMsg.content || ""),
            model_meta: assistantMsg.modelMeta || null,
            sources: Array.isArray(assistantMsg.sources) ? assistantMsg.sources : [],
            error: assistantMsg.error || null,
            created_at: new Date().toISOString(),
          },
        ];
        assistantMsg.variants = combined;
        assistantMsg.active_variant_index = combined.length - 1;
      }
      delete assistantMsg._priorVariants;
      delete assistantMsg._priorActiveIndex;

      if (!isIncognito && state.activeChatId) {
        const syncChatId = state.activeChatId;
        window.setTimeout(async () => {
          if (state.isStreaming || state.activeChatId !== syncChatId) return;
          try {
            const latestChat = await apiJson(`/api/chats/${encodeURIComponent(syncChatId)}`);
            const latestMsgs = Array.isArray(latestChat && latestChat.messages)
              ? latestChat.messages
              : [];
            const lastDbMsg = latestMsgs[latestMsgs.length - 1];
            if (lastDbMsg && lastDbMsg.role === "assistant") {
              assistantMsg.id = lastDbMsg.id;
              if (Array.isArray(lastDbMsg.variants) && lastDbMsg.variants.length > 0) {
                assistantMsg.variants = lastDbMsg.variants;
                assistantMsg.active_variant_index = Number(
                  lastDbMsg.active_variant_index ?? lastDbMsg.variants.length - 1
                );
              }
              if (assistantMsg.content && assistantMsg.content.trim() && bubbleEl.isConnected) {
                const oldBar = bubbleEl.querySelector(".message-actions-bar");
                if (oldBar) oldBar.remove();
                const syncedIdx = Number(assistantMsg.active_variant_index ?? 0);
                const syncedKey = `msg_${assistantMsg.id}_v${Number.isFinite(syncedIdx) ? syncedIdx : 0}`;
                bubbleEl.appendChild(buildAssistantActionsBar(assistantMsg, syncedKey, contentEl));
              }
            }
          } catch {
            // Игнорируем фоновую синхронизацию ID после отмены
          }
        }, 180);
      }
    }

    contentEl.classList.remove("streaming-cursor");
    renderAssistantBubbleContent(
      bubbleEl,
      contentEl,
      assistantMsg.content,
      false,
      restoredPriorVariant ? [] : assistantMsg.thinkingSteps,
      restoredPriorVariant ? null : currentExtraThinking(),
      assistantMsg.sources || [],
      currentThinkingLevel(),
      currentRequestedThinkingLevel()
    );

    if (assistantMsg.error) {
      bubbleEl.classList.add("has-error");
      const existingErr = bubbleEl.querySelector(".message-error-box");
      if (!existingErr) {
        const errBox = document.createElement("div");
        errBox.className = "message-error-box";
        errBox.textContent = assistantMsg.error;
        bubbleEl.appendChild(errBox);
      }
    }

    if (assistantMsg.content && assistantMsg.content.trim()) {
      const existingBar = bubbleEl.querySelector(".message-actions-bar");
      if (existingBar) existingBar.remove();
      const vIdx = Number(assistantMsg.active_variant_index ?? 0);
      const speechKey = `msg_${assistantMsg.id || `${Date.now()}_${targetMessagesList.length}`}_v${Number.isFinite(vIdx) ? vIdx : 0}`;
      bubbleEl.appendChild(buildAssistantActionsBar(assistantMsg, speechKey, contentEl));

      if (state.lastInputWasVoice) {
        state.lastInputWasVoice = false;
        if (!assistantMsg.streamInterrupted && !assistantMsg.error) {
          const cleanSpeakText = extractCleanCopyText(assistantMsg.content);
          if (cleanSpeakText && cleanSpeakText.trim()) {
            speakText(cleanSpeakText, speechKey, { allowEmptyFallback: false });
          }
        }
      }
    } else if (state.lastInputWasVoice) {
      state.lastInputWasVoice = false;
    }

    scrollToBottom(false);
  }
}

async function sendMessage(rawText, options = {}) {
  if (!state.user) {
    openAuthModal(state.hasUsers ? "login" : "register");
    return;
  }

  const typedText = rawText.trim();
  const attachmentsSnapshot = [...state.pendingAttachments];
  if (!typedText && attachmentsSnapshot.length === 0) return;

  if (state.isPreparingSend) return;
  const isVoiceSubmission = Boolean(
    (options && options.fromVoice) || state.pendingVoiceInput
  );
  state.lastInputWasVoice = isVoiceSubmission;
  state.pendingVoiceInput = false;
  state.isPreparingSend = true;
  if (state.isStreaming || state.abortController) {
    stopGeneration();
    if (state.activeStreamPromise) {
      try {
        await state.activeStreamPromise;
      } catch {
        // Ignore prior stream cleanup errors
      }
    }
  }
  if (!state.user) {
    state.isPreparingSend = false;
    return;
  }

  const hasOnlyImages =
    attachmentsSnapshot.length > 0 && attachmentsSnapshot.every((a) => Boolean(a.is_image));
  const displayUserText =
    typedText ||
    (hasOnlyImages
      ? tr("composer.default_image_prompt")
      : tr("composer.default_files_prompt"));
  const isIncognito = Boolean(state.isIncognito);

  let targetMessagesList = state.incognitoMessages;
  let priorIncognitoMessages = [];

  if (isIncognito) {
    priorIncognitoMessages = state.incognitoMessages
      .filter((m) => m && (m.role === "user" || m.role === "assistant") && String(m.content || "").trim())
      .map((m) => ({ role: m.role, content: m.content }));
  } else {
    if (!state.activeChatId || !state.activeChat) {
      const created = await createNewChat(false);
      if (!created) {
        state.isPreparingSend = false;
        return;
      }
    }
    targetMessagesList = state.activeChat.messages;
  }

  const userMsg = {
    role: "user",
    content: displayUserText,
    attachments: attachmentsSnapshot.map((a) => ({
      filename: a.filename,
      extension: a.extension,
      size_bytes: a.size_bytes,
      is_image: Boolean(a.is_image),
      mime_type: a.mime_type || "",
      image_base64: a.is_image ? a.image_base64 || "" : "",
    })),
  };
  targetMessagesList.push(userMsg);

  const assistantMsg = {
    id: null,
    role: "assistant",
    content: "",
    thinkingText: "",
    isThinkingStreamOpen: false,
    requestedThinkingLevel: state.thinkingLevel,
    modelMeta: null,
    sources: [],
    thinkingSteps: [],
    variants: [],
    active_variant_index: 0,
    feedback: null,
    error: null,
  };
  targetMessagesList.push(assistantMsg);

  el.chatInput.value = "";
  autoResizeTextarea();
  state.pendingAttachments = [];
  renderAttachmentsBar();
  el.welcomeScreen.classList.add("hidden");

  const userRowEl = buildMessageRow(userMsg, false);
  el.messagesList.appendChild(userRowEl);
  const assistantRow = buildMessageRow(assistantMsg, true, targetMessagesList.length);
  el.messagesList.appendChild(assistantRow);
  scrollToBottom(true);

  const thinkingInfo = getThinkingStateForCurrentMode();
  const hasAttachedImages = attachmentsSnapshot.some((a) => Boolean(a.is_image));
  const initialAllowThinkingBox =
    Boolean(thinkingInfo.enabled) ||
    (state.mode === "auto" && thinkingInfo.payloadValue !== false) ||
    hasAttachedImages ||
    state.searchMode !== "off";

  const currentDomainsRaw = el.customDomainsInput
    ? el.customDomainsInput.value
    : state.customDomains;
  state.customDomains = currentDomainsRaw;

  const requestBody = {
    chat_id: isIncognito ? null : state.activeChatId,
    message: typedText,
    messages: isIncognito ? priorIncognitoMessages : null,
    incognito: isIncognito,
    think: thinkingInfo.payloadValue,
    enable_thinking: thinkingInfo.payloadValue,
    thinking_level: state.thinkingLevel,
    mode: state.mode,
    model: state.mode === "manual" ? normalizeModelId(state.manualModel) : null,
    search_mode: state.searchMode,
    search_presets:
      state.searchMode === "targeted" ? [...state.selectedPresets] : [],
    search_domains:
      state.searchMode === "targeted" ? parseCustomDomains(currentDomainsRaw) : [],
    attachments: attachmentsSnapshot
      .filter((a) => !a.is_image)
      .map((a) => ({
        filename: a.filename,
        extension: a.extension,
        size_bytes: a.size_bytes,
        char_count: a.char_count || 0,
        extracted_text: a.extracted_text || "",
        truncated: Boolean(a.truncated),
        files_inside: a.files_inside || [],
      })),
    images: attachmentsSnapshot
      .filter((a) => Boolean(a.is_image) && Boolean(a.image_base64))
      .map((a) => ({
        filename: a.filename,
        mime_type: a.mime_type || "image/png",
        image_base64: a.image_base64,
      })),
  };

  const streamPromise = streamAssistantResponse({
    requestBody,
    assistantMsg,
    assistantRow,
    targetMessagesList,
    isIncognito,
    hasAttachedImages,
    initialAllowThinkingBox,
    requestMode: state.mode,
  });
  state.activeStreamPromise = streamPromise;
  state.isPreparingSend = false;
  try {
    await streamPromise;
  } finally {
    if (state.activeStreamPromise === streamPromise) {
      state.activeStreamPromise = null;
    }
  }
}

async function regenerateAssistantMessage(targetMsg, { upgradeToPro = false, targetModelOverride = null } = {}) {
  if (!state.user) {
    openAuthModal(state.hasUsers ? "login" : "register");
    return;
  }
  if (state.isStreaming) {
    showToast(tr("chat.regen_busy"));
    return;
  }

  const isIncognito = Boolean(state.isIncognito);
  const targetMessagesList = isIncognito
    ? state.incognitoMessages
    : state.activeChat
      ? state.activeChat.messages
      : null;
  if (!Array.isArray(targetMessagesList) || targetMessagesList.length === 0) return;

  let targetIdx = targetMessagesList.indexOf(targetMsg);
  if (targetIdx < 0 && targetMsg && targetMsg.id != null) {
    targetIdx = targetMessagesList.findIndex(
      (m) => m && m.role === "assistant" && m.id === targetMsg.id
    );
  }
  if (targetIdx < 0) return;

  const priorTurns = targetMessagesList.slice(0, targetIdx);
  const hasPriorUser = priorTurns.some((m) => m && m.role === "user");
  if (!hasPriorUser) {
    showToast(tr("chat.regen_no_user_msg"));
    return;
  }

  const rawMeta = (targetMsg && (targetMsg.modelMeta || targetMsg.model_meta)) || {};
  const prevModelId = normalizeModelId(rawMeta.model || state.manualModel || "ilkor-flash");
  let targetModel = prevModelId;
  let thinkingValue = false;

  const requestedUpgrade = targetModelOverride
    ? normalizeModelId(targetModelOverride)
    : upgradeToPro
      ? "ilkor-pro"
      : null;

  if (requestedUpgrade === "ilkor-flash") {
    targetModel = "ilkor-flash";
    thinkingValue = Boolean(state.thinkingEnabled);
  } else if (requestedUpgrade === "ilkor-pro") {
    const proQ = getModelQuota("ilkor-pro");
    const proBlocked = isProAccessBlockedForUser(state.user);
    const proExhausted = Boolean(proQ && !proQ.unlimited && Number(proQ.remaining ?? 0) <= 0);
    if (!proBlocked && !proExhausted) {
      targetModel = "ilkor-pro";
      thinkingValue = true;
    } else {
      showToast(
        proExhausted
          ? tr("chat.regen_pro_limit_fallback")
          : tr("chat.regen_pro_plan_fallback")
      );
      targetModel = "ilkor-flash";
      thinkingValue = true;
    }
  } else {
    if (targetModel === "ilkor-pro" && isProAccessBlockedForUser(state.user)) {
      targetModel = "ilkor-flash";
      thinkingValue = true;
    } else if (targetModel === "ilkor-flash-lite" || targetModel === "ilkor-vision") {
      thinkingValue = false;
    } else if (targetModel === "ilkor-1.5-flash-lite") {
      thinkingValue = typeof rawMeta.thinking_enabled === "boolean" ? rawMeta.thinking_enabled : false;
    } else if (typeof rawMeta.thinking_enabled === "boolean") {
      thinkingValue = rawMeta.thinking_enabled;
    } else {
      thinkingValue = targetModel === "ilkor-pro";
    }
  }

  const priorIncognitoMessages = isIncognito
    ? priorTurns
        .filter((m) => m && (m.role === "user" || m.role === "assistant") && String(m.content || "").trim())
        .map((m) => ({ role: m.role, content: m.content }))
    : null;

  const targetMessageId = !isIncognito && targetMsg && targetMsg.id ? targetMsg.id : null;
  const savedPriorVariants =
    Array.isArray(targetMsg.variants) && targetMsg.variants.length > 0
      ? targetMsg.variants.map((v) => ({ ...v }))
      : [
          {
            content: String(targetMsg.content || ""),
            model_meta: targetMsg.modelMeta || targetMsg.model_meta || null,
            sources: Array.isArray(targetMsg.sources) ? [...targetMsg.sources] : [],
            error: targetMsg.error || null,
            created_at: targetMsg.created_at || new Date().toISOString(),
          },
        ];
  const savedPriorActiveIndex = Math.max(
    0,
    Math.min(
      savedPriorVariants.length - 1,
      Number(targetMsg.active_variant_index ?? targetMsg.activeVariantIndex ?? savedPriorVariants.length - 1)
    )
  );
  targetMessagesList.splice(targetIdx);
  renderActiveChat();

  const assistantMsg = {
    id: null,
    role: "assistant",
    content: "",
    thinkingText: "",
    isThinkingStreamOpen: false,
    requestedThinkingLevel: state.thinkingLevel,
    modelMeta: null,
    sources: [],
    thinkingSteps: [],
    variants: [],
    active_variant_index: 0,
    _priorVariants: savedPriorVariants,
    _priorActiveIndex: savedPriorActiveIndex,
    feedback: null,
    error: null,
  };
  targetMessagesList.push(assistantMsg);
  el.welcomeScreen.classList.add("hidden");

  const assistantRow = buildMessageRow(assistantMsg, true, targetMessagesList.length);
  el.messagesList.appendChild(assistantRow);
  scrollToBottom(true);

  const currentDomainsRaw = el.customDomainsInput
    ? el.customDomainsInput.value
    : state.customDomains;
  state.customDomains = currentDomainsRaw;

  const requestBody = {
    chat_id: isIncognito ? null : state.activeChatId,
    message: null,
    messages: priorIncognitoMessages,
    incognito: isIncognito,
    regenerate: true,
    regenerate_message_id: targetMessageId,
    think: thinkingValue,
    enable_thinking: thinkingValue,
    thinking_level: state.thinkingLevel,
    mode: "manual",
    model: targetModel,
    search_mode: state.searchMode,
    search_presets:
      state.searchMode === "targeted" ? [...state.selectedPresets] : [],
    search_domains:
      state.searchMode === "targeted" ? parseCustomDomains(currentDomainsRaw) : [],
  };

  await streamAssistantResponse({
    requestBody,
    assistantMsg,
    assistantRow,
    targetMessagesList,
    isIncognito,
    hasAttachedImages: false,
    initialAllowThinkingBox: Boolean(thinkingValue) || state.searchMode !== "off",
    requestMode: "manual",
  });
}

