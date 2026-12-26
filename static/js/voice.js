/* Ilkor AI — Нейросетевая озвучка (edge-tts / Audio / Web Speech) и голосовой ввод (микрофон). */
"use strict";


// ==========================================================================
// 4. НЕЙРОСЕТЕВАЯ ОЗВУЧКА ОТВЕТОВ (POST /api/tts + Audio())
// ==========================================================================
function populateVoices() {
  const voices = getEdgeTtsVoices();
  [el.ttsVoiceSelect, el.ttsQuickVoice].forEach((selectEl) => {
    if (!selectEl) return;
    selectEl.innerHTML = "";
    voices.forEach((voice) => {
      const opt = document.createElement("option");
      opt.value = voice.id;
      opt.textContent = voice.label;
      if (voice.id === state.ttsVoice) opt.selected = true;
      selectEl.appendChild(opt);
    });
  });
}

function clearTtsAudioCache() {
  state.ttsAudioCache.forEach((url) => {
    try {
      URL.revokeObjectURL(url);
    } catch {
      // Ignore blob URL revoke error
    }
  });
  state.ttsAudioCache.clear();
}

function createWaveBarsEl(paused = false) {
  const wrap = document.createElement("span");
  wrap.className = `tts-wave-bars${paused ? " paused" : ""}`;
  wrap.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 3; i += 1) {
    wrap.appendChild(document.createElement("span"));
  }
  return wrap;
}

function syncSpeechButtonsUI() {
  const activeKey = state.ttsLoadingMsgKey || state.activeSpeechMsgKey;
  if (el.ttsPlayerBar) {
    el.ttsPlayerBar.classList.toggle("hidden", !activeKey);
    const barWaves = el.ttsPlayerBar.querySelector(".tts-wave-bars");
    if (barWaves) {
      barWaves.classList.toggle("paused", Boolean(state.ttsPaused || state.ttsLoadingMsgKey));
    }
  }
  if (el.ttsPlayerStatus) {
    if (state.ttsLoadingMsgKey) {
      el.ttsPlayerStatus.textContent = tr("tts.synthesizing");
    } else if (state.ttsPaused) {
      el.ttsPlayerStatus.textContent = tr("tts.paused");
    } else if (state.ttsUtterance) {
      el.ttsPlayerStatus.textContent = tr("tts.speaking_browser");
    } else {
      el.ttsPlayerStatus.textContent = tr("tts.speaking");
    }
  }
  if (el.ttsPauseBtn) {
    el.ttsPauseBtn.textContent = state.ttsPaused ? tr("tts.resume") : tr("tts.pause");
    el.ttsPauseBtn.disabled = Boolean(
      state.ttsLoadingMsgKey || (!state.ttsAudio && !state.ttsUtterance)
    );
  }

  if (el.ttsTestBtn) {
    const testLoading = state.ttsLoadingMsgKey === "__test__";
    el.ttsTestBtn.disabled = testLoading;
    el.ttsTestBtn.setAttribute("aria-busy", testLoading ? "true" : "false");
    if (testLoading) {
      setButtonIconText(el.ttsTestBtn, "loader-2", tr("tts.synthesizing_short"), "ui-icon-xs ui-icon-spin");
    } else {
      setButtonIconText(el.ttsTestBtn, "volume-2", tr("tts.test_voice"), "ui-icon-xs");
    }
  }

  document.querySelectorAll(".tts-btn").forEach((btn) => {
    const key = btn.dataset.speechKey;
    const isLoading = Boolean(state.ttsLoadingMsgKey && key === state.ttsLoadingMsgKey);
    const isPlaying = Boolean(state.activeSpeechMsgKey && key === state.activeSpeechMsgKey);
    btn.classList.toggle("speaking", isLoading || isPlaying);
    btn.classList.toggle("loading", isLoading);
    btn.setAttribute("aria-busy", isLoading ? "true" : "false");
    btn.textContent = "";

    if (isLoading) {
      btn.appendChild(createSvgIcon("loader-2", "ui-icon-xs ui-icon-spin"));
      const s = document.createElement("span");
      s.textContent = tr("tts.loading");
      btn.appendChild(s);
      btn.title = tr("tts.synthesizing");
    } else if (isPlaying) {
      btn.appendChild(createWaveBarsEl(state.ttsPaused));
      btn.appendChild(createSvgIcon(state.ttsPaused ? "play" : "pause", "ui-icon-xs"));
      const s = document.createElement("span");
      s.textContent = state.ttsPaused ? tr("tts.resume") : tr("tts.pause");
      btn.appendChild(s);
      btn.title = state.ttsPaused ? tr("tts.resume_title") : tr("tts.pause_title");
    } else {
      btn.appendChild(createSvgIcon("volume-2", "ui-icon-xs"));
      btn.title = tr("tts.speak_title");
    }
  });
}

function stopSpeech(options = {}) {
  const silent = Boolean(options && options.silent);
  if (state.ttsAudioAbort) {
    state.ttsAudioAbort.abort();
    state.ttsAudioAbort = null;
  }
  if (state.ttsUtterance) {
    try {
      state.ttsUtterance.onend = null;
      state.ttsUtterance.onerror = null;
    } catch {
      // Игнорируем ошибку сброса обработчиков синтеза
    }
    state.ttsUtterance = null;
  }
  if ("speechSynthesis" in window && window.speechSynthesis) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // Игнорируем ошибку остановки Web Speech API
    }
  }
  if (state.ttsAudio) {
    try {
      state.ttsAudio.pause();
      state.ttsAudio.onended = null;
      state.ttsAudio.onerror = null;
      state.ttsAudio.removeAttribute("src");
    } catch {
      // Игнорируем ошибку остановки аудио
    }
    state.ttsAudio = null;
  }
  state.ttsLoadingMsgKey = null;
  state.activeSpeechMsgKey = null;
  state.activeSpeechText = "";
  state.activeSpeechOptions = null;
  state.ttsPaused = false;
  if (!silent) {
    syncSpeechButtonsUI();
  }
}

function isSpeechActive() {
  const browserSpeaking = Boolean(
    "speechSynthesis" in window &&
    window.speechSynthesis &&
    (window.speechSynthesis.speaking || window.speechSynthesis.pending)
  );
  return Boolean(
    state.ttsLoadingMsgKey ||
    state.activeSpeechMsgKey ||
    state.ttsAudio ||
    state.ttsUtterance ||
    browserSpeaking
  );
}

function restartActiveSpeechIfRunning() {
  const activeKey = state.ttsLoadingMsgKey || state.activeSpeechMsgKey;
  if (!isSpeechActive() || !activeKey) {
    return;
  }
  const activeText = state.activeSpeechText;
  const activeOptions = state.activeSpeechOptions
    ? { ...state.activeSpeechOptions, forceRestart: true }
    : { forceRestart: true };
  speakText(activeText, activeKey, activeOptions);
}

function togglePauseSpeech() {
  if (state.ttsUtterance && "speechSynthesis" in window && window.speechSynthesis) {
    if (state.ttsPaused) {
      state.ttsPaused = false;
      window.speechSynthesis.resume();
    } else {
      window.speechSynthesis.pause();
      state.ttsPaused = true;
    }
    syncSpeechButtonsUI();
    return;
  }
  if (!state.ttsAudio) return;
  if (state.ttsPaused) {
    state.ttsPaused = false;
    state.ttsAudio.play().catch(() => {
      showToast(tr("tts.err_resume"));
      stopSpeech();
    });
  } else {
    state.ttsAudio.pause();
    state.ttsPaused = true;
  }
  syncSpeechButtonsUI();
}

async function playAudioBlobUrl(blobUrl, speechKey) {
  const audio = new Audio(blobUrl);
  state.ttsAudio = audio;
  state.ttsLoadingMsgKey = null;
  state.activeSpeechMsgKey = speechKey;
  state.ttsPaused = false;
  syncSpeechButtonsUI();

  audio.onended = () => {
    if (state.ttsAudio === audio) {
      state.ttsAudio = null;
      state.activeSpeechMsgKey = null;
      state.ttsPaused = false;
      syncSpeechButtonsUI();
    }
  };
  audio.onerror = () => {
    if (state.ttsAudio === audio) {
      showToast(tr("tts.err_playback"));
      stopSpeech();
    }
  };

  try {
    await audio.play();
  } catch (err) {
    if (state.ttsAudio === audio) {
      showToast((err && err.message) || tr("tts.err_autoplay"));
      stopSpeech();
    }
  }
}

function extractSpeakableTextFromContainer(contentContainer, fallbackRawText = "") {
  if (contentContainer && contentContainer instanceof HTMLElement) {
    const clone = contentContainer.cloneNode(true);
    clone
      .querySelectorAll(
        "pre, .thinking-box, .code-block-wrapper, .code-block-header, button, svg, .message-actions-bar, .message-sources, .message-error-box, .shimmer-status-pill, script, style"
      )
      .forEach((node) => node.remove());
    clone
      .querySelectorAll("p, div, li, h1, h2, h3, h4, h5, h6, br, tr, blockquote")
      .forEach((node) => {
        node.after(document.createTextNode(" "));
      });
    return (clone.textContent || "").replace(/\s+/g, " ").trim();
  }
  return String(fallbackRawText || "").trim();
}

function speakWithBrowserSpeechSynthesis(rawText, speechKey) {
  if (
    !("speechSynthesis" in window) ||
    !window.speechSynthesis ||
    typeof window.SpeechSynthesisUtterance !== "function"
  ) {
    return false;
  }

  const normalized = String(rawText || "")
    .replace(/[\r\n]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 1500);
  const spokenText = normalized || tr("tts.err_no_text");

  try {
    window.speechSynthesis.cancel();
  } catch {
    // Ignore cancel error
  }

  const utterance = new window.SpeechSynthesisUtterance(spokenText);
  const hasCyrillic = /[\u0400-\u04FF]/.test(spokenText);
  const targetLang = hasCyrillic ? "ru-RU" : "en-US";
  utterance.lang = targetLang;
  utterance.rate = Math.max(0.7, Math.min(1.6, Number(state.ttsRate) || 1.0));

  try {
    const voices = window.speechSynthesis.getVoices() || [];
    const langPrefix = hasCyrillic ? "ru" : "en";
    const matchedVoice =
      voices.find((v) => v.lang && v.lang.toLowerCase() === targetLang.toLowerCase()) ||
      voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(langPrefix));
    if (matchedVoice) {
      utterance.voice = matchedVoice;
    }
  } catch {
    // Используем системный голос по умолчанию
  }

  state.ttsAudioAbort = null;
  state.ttsLoadingMsgKey = null;
  state.ttsUtterance = utterance;
  state.activeSpeechMsgKey = speechKey;
  state.ttsPaused = false;
  syncSpeechButtonsUI();

  utterance.onend = () => {
    if (state.ttsUtterance === utterance) {
      state.ttsUtterance = null;
      state.activeSpeechMsgKey = null;
      state.ttsPaused = false;
      syncSpeechButtonsUI();
    }
  };
  utterance.onerror = () => {
    if (state.ttsUtterance === utterance) {
      state.ttsUtterance = null;
      state.activeSpeechMsgKey = null;
      state.ttsPaused = false;
      syncSpeechButtonsUI();
    }
  };

  window.speechSynthesis.speak(utterance);
  return true;
}

async function speakText(text, speechKey = "__test__", options = {}) {
  const forceRestart = Boolean(options && options.forceRestart);
  if (
    !forceRestart &&
    speechKey &&
    state.activeSpeechMsgKey === speechKey &&
    (state.ttsAudio || state.ttsUtterance)
  ) {
    togglePauseSpeech();
    return;
  }

  if (!forceRestart && speechKey && state.ttsLoadingMsgKey === speechKey) {
    stopSpeech();
    return;
  }

  const allowEmptyFallback = Boolean(options && options.allowEmptyFallback);
  const rawText = String(text == null ? "" : text).trim();
  if (!rawText && !allowEmptyFallback) {
    showToast(tr("tts.err_no_text"));
    return;
  }

  stopSpeech({ silent: forceRestart });
  state.activeSpeechText = rawText;
  state.activeSpeechOptions = { allowEmptyFallback };

  const cacheKey = `${speechKey}|${state.ttsVoice}|${state.ttsRate}`;
  const cachedUrl = state.ttsAudioCache.get(cacheKey);
  if (cachedUrl) {
    await playAudioBlobUrl(cachedUrl, speechKey);
    return;
  }

  const controller = new AbortController();
  state.ttsAudioAbort = controller;
  state.ttsLoadingMsgKey = speechKey;
  syncSpeechButtonsUI();

  try {
    const requestBody = { text: rawText };
    if (state.ttsVoice && state.ttsVoice !== "auto") {
      requestBody.voice = state.ttsVoice;
    }
    if (typeof state.ttsRate === "number" && Math.abs(state.ttsRate - 1.0) >= 0.01) {
      requestBody.rate = state.ttsRate;
    }

    const response = await fetch("/api/tts", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
      signal: controller.signal,
    });

    if (response.status === 401) {
      handleSessionExpired();
      const authErr = new Error(tr("auth.err_relogin"));
      authErr.isAuthError = true;
      throw authErr;
    }

    if (!response.ok) {
      let detail = tr("tts.err_http", { status: response.status });
      let errorCode = "";
      const bodyText = await response.text();
      try {
        const errJson = JSON.parse(bodyText);
        if (errJson && typeof errJson.error_code === "string") {
          errorCode = errJson.error_code.trim();
        }
        if (errJson && typeof errJson.detail === "string" && errJson.detail) {
          detail = errJson.detail;
        } else if (errJson && typeof errJson.error === "string" && errJson.error) {
          detail = errJson.error;
        } else if (errJson && Array.isArray(errJson.detail) && errJson.detail.length) {
          detail = errJson.detail
            .map((item) => (item && item.msg) || JSON.stringify(item))
            .join("; ");
        }
      } catch {
        if (bodyText && bodyText.trim()) {
          detail = bodyText.trim();
        }
      }
      if (errorCode && typeof resolveApiErrorMessage === "function") {
        const translated = resolveApiErrorMessage(errorCode, detail);
        if (translated) detail = translated;
      }
      console.warn("[TTS] /api/tts returned error:", response.status, detail);
      throw new Error(detail);
    }

    const blob = await response.blob();
    if (!blob || blob.size === 0) {
      throw new Error(tr("tts.err_empty_audio"));
    }
    if (state.ttsAudioAbort !== controller) return;

    const blobUrl = URL.createObjectURL(blob);
    state.ttsAudioCache.set(cacheKey, blobUrl);
    state.ttsAudioAbort = null;
    await playAudioBlobUrl(blobUrl, speechKey);
  } catch (err) {
    if (err && err.name === "AbortError") {
      return;
    }
    if (err && err.isAuthError) {
      state.ttsAudioAbort = null;
      state.ttsLoadingMsgKey = null;
      state.activeSpeechMsgKey = null;
      state.ttsPaused = false;
      syncSpeechButtonsUI();
      showToast(err.message || tr("auth.err_relogin"));
      return;
    }
    console.warn(
      "[TTS] Server TTS unavailable, falling back to window.speechSynthesis:",
      err
    );
    state.ttsAudioAbort = null;
    state.ttsLoadingMsgKey = null;
    state.activeSpeechMsgKey = null;
    state.ttsPaused = false;
    const startedBrowserTts = speakWithBrowserSpeechSynthesis(rawText, speechKey);
    if (!startedBrowserTts) {
      syncSpeechButtonsUI();
    }
  }
}


function syncMicButtonUI() {
  if (!el.micBtn) return;
  el.micBtn.classList.toggle("recording", state.isDictating);
  el.micBtn.setAttribute("aria-pressed", String(state.isDictating));
  el.micBtn.title = state.isDictating ? tr("composer.mic_stop") : tr("composer.mic_start");
}

function toggleVoiceDictation() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    showToast(tr("chat.mic_unsupported"));
    return;
  }

  if (state.isDictating && state.speechRecognition) {
    state.speechRecognition.stop();
    return;
  }

  const rec = new SpeechRec();
  const speechLang = currentLang();
  rec.lang = speechLang === "ru" ? "ru-RU" : speechLang === "ka" ? "ka-GE" : "en-US";
  rec.interimResults = false;
  rec.maxAlternatives = 1;

  rec.onstart = () => {
    state.isDictating = true;
    state.speechRecognition = rec;
    syncMicButtonUI();
  };

  rec.onresult = (event) => {
    const transcript = Array.from(event.results || [])
      .map((r) => (r[0] && r[0].transcript ? r[0].transcript : ""))
      .join(" ")
      .trim();
    if (transcript && el.chatInput) {
      const current = el.chatInput.value.trim();
      el.chatInput.value = current ? `${current} ${transcript}` : transcript;
      state.pendingVoiceInput = true;
      autoResizeTextarea();
      el.chatInput.focus();
    }
  };

  rec.onerror = () => {
    state.isDictating = false;
    state.speechRecognition = null;
    syncMicButtonUI();
    showToast(tr("chat.mic_err"));
  };

  rec.onend = () => {
    state.isDictating = false;
    state.speechRecognition = null;
    syncMicButtonUI();
  };

  try {
    rec.start();
  } catch {
    showToast(tr("chat.mic_start_err"));
  }
}

