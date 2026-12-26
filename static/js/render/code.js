/* Ilkor AI — Подсветка кода, скачивание, live-превью и запуск Python (Pyodide). */
"use strict";

function extractLanguage(codeEl) {
  for (const cls of codeEl.classList) {
    if (cls.startsWith("language-")) {
      return cls.slice("language-".length) || "code";
    }
  }
  return "code";
}

function resolveCodeExtension(lang) {
  const key = String(lang || "").trim().toLowerCase();
  return CODE_LANGUAGE_EXTENSIONS[key] || "txt";
}

function sanitizeDownloadFilename(rawCandidate) {
  const cleaned = String(rawCandidate || "")
    .trim()
    .replace(/^["'`(\[{<\s]+|["'`)\]}>:,.;\s]+$/g, "");
  if (!cleaned || /^https?:\/\//i.test(cleaned)) {
    return "";
  }
  const segments = cleaned.split(/[\\/]/).filter(Boolean);
  let base = segments.length ? segments[segments.length - 1] : "";
  base = base
    .replace(/[<>:"/\\|?*\x00-\x1f]/g, "_")
    .replace(/\s+/g, "_")
    .replace(/^[._-]+/, "")
    .slice(0, 80);
  if (!base || base.includes("..")) {
    return "";
  }
  if (!/^(?:Dockerfile|Makefile|[A-Za-z0-9\u0400-\u04FF._-]+\.[A-Za-z0-9]{1,12})$/i.test(base)) {
    return "";
  }
  return base;
}

function extractFilenameFromFirstComment(codeText) {
  const lines = String(codeText || "").split(/\r?\n/);
  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed || trimmed.startsWith("#!")) {
      continue;
    }
    const match = trimmed.match(
      /^(?:\/\/|#|\/\*|<!--|--|;)\s*(?:(?:file|filename|path|файл)\s*[:=]\s*)?([^\s*<>"]+?)(?:\s*(?:\*\/|-->))?$/i
    );
    if (match) {
      return sanitizeDownloadFilename(match[1]);
    }
    break;
  }
  return "";
}

function extractFilenameFromPrecedingSibling(anchorEl) {
  const prev = anchorEl && anchorEl.previousElementSibling;
  if (!prev || prev.classList.contains("code-block-wrapper") || prev.tagName === "PRE") {
    return "";
  }
  const prevText = (prev.textContent || "").trim();
  if (!prevText || prevText.length > 160) {
    return "";
  }
  const inlineCodes = prev.querySelectorAll("code");
  for (const codeNode of inlineCodes) {
    const fromCode = sanitizeDownloadFilename(codeNode.textContent || "");
    if (fromCode) {
      return fromCode;
    }
  }
  const scrubbed = prevText.replace(/https?:\/\/\S+/gi, " ");
  const tokenMatch = scrubbed.match(
    /(?:^|[\s(`"'\[])((?:[A-Za-z0-9_.-]+[\\/])*[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,12})(?=$|[\s)`"',.:;!?\]])/
  );
  return tokenMatch ? sanitizeDownloadFilename(tokenMatch[1]) : "";
}

function resolveCodeDownloadFilename(preEl, codeEl, lang, blockIndex, totalBlocks) {
  const anchorEl =
    preEl.parentElement && preEl.parentElement.classList.contains("code-block-wrapper")
      ? preEl.parentElement
      : preEl;
  const fromComment = extractFilenameFromFirstComment(codeEl.textContent || "");
  if (fromComment) {
    return fromComment;
  }
  const fromPrev = extractFilenameFromPrecedingSibling(anchorEl);
  if (fromPrev) {
    return fromPrev;
  }
  const ext = resolveCodeExtension(lang);
  return totalBlocks > 1 ? `code_${blockIndex + 1}.${ext}` : `snippet.${ext}`;
}

function downloadCodeTextAsFile(text, filename) {
  const blob = new Blob([String(text ?? "")], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function createDownloadCodeButton(preEl, codeEl, lang, blockIndex, totalBlocks) {
  const downloadBtn = document.createElement("button");
  downloadBtn.type = "button";
  downloadBtn.className = "download-code-btn";
  downloadBtn.title = tr("chat.download_code_title");
  downloadBtn.setAttribute("aria-label", tr("chat.download_code_title"));
  setButtonIconText(downloadBtn, "download", tr("chat.download_code"), "ui-icon-xs");

  let resetTimer = null;
  downloadBtn.addEventListener("click", () => {
    const codeText = codeEl.textContent || "";
    const filename = resolveCodeDownloadFilename(preEl, codeEl, lang, blockIndex, totalBlocks);
    downloadCodeTextAsFile(codeText, filename);
    setButtonIconText(downloadBtn, "check", tr("chat.downloaded"), "ui-icon-xs");
    downloadBtn.classList.add("downloaded");
    if (resetTimer) {
      clearTimeout(resetTimer);
    }
    resetTimer = setTimeout(() => {
      setButtonIconText(downloadBtn, "download", tr("chat.download_code"), "ui-icon-xs");
      downloadBtn.classList.remove("downloaded");
    }, 1400);
  });
  return downloadBtn;
}

function isPreviewableCodeBlock(lang, codeText) {
  const trimmed = (codeText || "").trim();
  if (!trimmed) return false;
  const normalizedLang = (lang || "").trim().toLowerCase();
  return PREVIEWABLE_LANGUAGES.has(normalizedLang) || PREVIEWABLE_TAG_RE.test(trimmed);
}

function extractTitleFilename(htmlText) {
  const match = (htmlText || "").match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  if (!match) return "ilkor-preview.html";
  const cleaned = match[1]
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase()
    .replace(/[^a-z\u0400-\u04FF0-9_-]+/gi, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return cleaned ? `${cleaned}.html` : "ilkor-preview.html";
}

function collectCompanionBlocks(messageContainer, targetCodeEl, langSet, baseHtml) {
  if (!messageContainer) return [];
  const seen = new Set();
  const collected = [];
  const allCodes = messageContainer.querySelectorAll("pre > code");
  allCodes.forEach((blk) => {
    if (blk === targetCodeEl) return;
    const blkLang = extractLanguage(blk).toLowerCase();
    if (!langSet.has(blkLang)) return;
    const text = (blk.textContent || "").trim();
    if (!text || seen.has(text) || baseHtml.includes(text)) return;
    seen.add(text);
    collected.push(text);
  });
  return collected;
}

function buildPreviewBundle(targetCodeEl, messageContainer) {
  const rawHtml = (targetCodeEl.textContent || "").trim();
  const lang = extractLanguage(targetCodeEl).toLowerCase();

  const cssBlocks = collectCompanionBlocks(messageContainer, targetCodeEl, CSS_LANGUAGES, rawHtml);
  const jsBlocks = collectCompanionBlocks(messageContainer, targetCodeEl, JS_LANGUAGES, rawHtml);
  const combinedCss = cssBlocks.join("\n\n");
  const combinedJs = jsBlocks.join("\n\n").replace(/<\/script/gi, "<\\/script");

  const styleTag = combinedCss ? `<style>\n${combinedCss}\n</style>` : "";
  const scriptTag = combinedJs ? `<script>\n${combinedJs}\n</script>` : "";

  const isFullDoc = /<!doctype\b|<html\b|<head\b|<body\b/i.test(rawHtml);
  const isStandaloneSvg =
    !isFullDoc && (lang === "svg" || /^\s*<svg\b/i.test(rawHtml));

  let finalHtml = "";
  if (isStandaloneSvg) {
    finalHtml = [
      "<!DOCTYPE html>",
      `<html lang="${currentLang()}">`,
      "<head>",
      '  <meta charset="UTF-8" />',
      '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
      "  <title>Ilkor AI SVG Preview</title>",
      "  <style>",
      "    html, body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center; background: #0d121c; }",
      "    svg { max-width: 100%; max-height: 100vh; height: auto; }",
      "  </style>",
      styleTag ? `  ${styleTag}` : "",
      "</head>",
      "<body>",
      rawHtml,
      scriptTag || "",
      "</body>",
      "</html>",
    ]
      .filter(Boolean)
      .join("\n");
  } else if (isFullDoc) {
    let doc = rawHtml;
    if (styleTag) {
      if (/<\/head>/i.test(doc)) {
        doc = doc.replace(/<\/head>/i, () => `${styleTag}\n</head>`);
      } else if (/<head\b[^>]*>/i.test(doc)) {
        doc = doc.replace(/<head\b[^>]*>/i, (m) => `${m}\n${styleTag}`);
      } else if (/<html\b[^>]*>/i.test(doc)) {
        doc = doc.replace(/<html\b[^>]*>/i, (m) => `${m}\n<head>\n${styleTag}\n</head>`);
      } else {
        doc = `${styleTag}\n${doc}`;
      }
    }
    if (scriptTag) {
      if (/<\/body>/i.test(doc)) {
        doc = doc.replace(/<\/body>/i, () => `${scriptTag}\n</body>`);
      } else if (/<\/html>/i.test(doc)) {
        doc = doc.replace(/<\/html>/i, () => `${scriptTag}\n</html>`);
      } else {
        doc = `${doc}\n${scriptTag}`;
      }
    }
    if (!/<!doctype\b/i.test(doc) && /<html\b/i.test(doc)) {
      doc = `<!DOCTYPE html>\n${doc}`;
    }
    finalHtml = doc;
  } else {
    finalHtml = [
      "<!DOCTYPE html>",
      `<html lang="${currentLang()}">`,
      "<head>",
      '  <meta charset="UTF-8" />',
      '  <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
      "  <title>Ilkor AI Preview</title>",
      styleTag,
      "</head>",
      "<body>",
      rawHtml,
      scriptTag,
      "</body>",
      "</html>",
    ]
      .filter(Boolean)
      .join("\n");
  }

  const baseLabel = isStandaloneSvg ? "SVG" : "HTML";
  const metaParts = [baseLabel];
  if (cssBlocks.length > 0) metaParts.push("CSS");
  if (jsBlocks.length > 0) metaParts.push("JS");

  return {
    html: finalHtml,
    metaLabel: metaParts.join(" + "),
    filename: extractTitleFilename(finalHtml),
    stitched: cssBlocks.length > 0 || jsBlocks.length > 0,
  };
}

function createPreviewButton(codeEl, container) {
  const previewBtn = document.createElement("button");
  previewBtn.type = "button";
  previewBtn.className = "preview-code-btn";
  previewBtn.title = tr("canvas.preview_btn_title");
  setButtonIconText(previewBtn, "eye", tr("canvas.preview_btn"), "ui-icon-xs");
  previewBtn.addEventListener("click", () => {
    const bundle = buildPreviewBundle(codeEl, container);
    openCanvasDrawer(bundle);
  });
  return previewBtn;
}

let pyodideWorker = null;
let pyodideRunSeq = 0;
let activePythonRun = null;

function isPythonCodeBlock(lang) {
  return PYTHON_RUNNABLE_LANGUAGES.has(String(lang || "").trim().toLowerCase());
}

function resetRunButtonUI(runBtn) {
  if (!runBtn) return;
  runBtn.classList.remove("is-running");
  runBtn.title = tr("code_runner.run_title");
  runBtn.setAttribute("aria-label", tr("code_runner.run_title"));
  setButtonIconText(runBtn, "play", tr("code_runner.run"), "ui-icon-xs");
}

function setStopButtonUI(runBtn) {
  if (!runBtn) return;
  runBtn.classList.add("is-running");
  runBtn.title = tr("code_runner.stop_title");
  runBtn.setAttribute("aria-label", tr("code_runner.stop_title"));
  setButtonIconText(runBtn, "square", tr("code_runner.stop"), "ui-icon-xs");
}

function ensureCodeOutputPanel(wrapperEl) {
  let panel = wrapperEl.querySelector(":scope > .code-output-panel");
  if (!panel) {
    panel = document.createElement("div");
    panel.className = "code-output-panel hidden";

    const header = document.createElement("div");
    header.className = "code-output-header";

    const titleGroup = document.createElement("div");
    titleGroup.className = "code-output-title-group";

    const titleEl = document.createElement("span");
    titleEl.className = "code-output-title";
    titleEl.textContent = tr("code_runner.output_title");

    const metaEl = document.createElement("span");
    metaEl.className = "code-output-meta hidden";

    titleGroup.appendChild(titleEl);
    titleGroup.appendChild(metaEl);

    const clearBtn = document.createElement("button");
    clearBtn.type = "button";
    clearBtn.className = "code-output-clear-btn";
    setButtonIconText(clearBtn, "x", tr("code_runner.clear"), "ui-icon-xs");

    header.appendChild(titleGroup);
    header.appendChild(clearBtn);

    const bodyEl = document.createElement("div");
    bodyEl.className = "code-output-body";

    clearBtn.addEventListener("click", () => {
      if (activePythonRun && activePythonRun.wrapperEl === wrapperEl) {
        stopActivePythonRun(false);
      }
      bodyEl.innerHTML = "";
      bodyEl.classList.remove("has-charts");
      metaEl.textContent = "";
      metaEl.className = "code-output-meta hidden";
      panel.classList.add("hidden");
    });

    panel.appendChild(header);
    panel.appendChild(bodyEl);
    wrapperEl.appendChild(panel);
  }

  return {
    panel,
    titleEl: panel.querySelector(".code-output-title"),
    metaEl: panel.querySelector(".code-output-meta"),
    clearBtn: panel.querySelector(".code-output-clear-btn"),
    bodyEl: panel.querySelector(".code-output-body"),
  };
}

function triggerChartPngDownload(dataUrl, filename = "chart.png") {
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function openChartCodeInEditor(sourceCode) {
  try {
    const draftKey = getScopedStorageKey("ilkor_chart_draft_code");
    sessionStorage.setItem(draftKey, String(sourceCode || ""));
    sessionStorage.removeItem("ilkor_chart_draft_code");
  } catch {
    // Ignore storage errors (private mode / quota)
  }
  window.open("/charts", "_blank");
}

const PYODIDE_ENV_LIMIT_RE =
  /\b(ModuleNotFoundError|ImportError|NotImplementedError|OSError)\b|No module named\b/i;

function isLikelyPyodideEnvError(errorText) {
  return PYODIDE_ENV_LIMIT_RE.test(String(errorText || ""));
}

function buildFixPythonPrompt(sourceCode, errorText, isEnvError) {
  const cleanCode = String(sourceCode || "").trim().slice(0, 6000);
  const cleanError = String(errorText || "").trim().slice(0, 2500);
  const key = isEnvError ? "code_runner.fix_prompt_env" : "code_runner.fix_prompt_standard";
  return tr(key, { code: cleanCode, error: cleanError });
}

function handleFixPythonErrorWithAI(sourceCode, errorText, isEnvError) {
  const prompt = buildFixPythonPrompt(sourceCode, errorText, isEnvError);
  if (!prompt) return;

  if (state.isStreaming || state.isPreparingSend) {
    if (el.chatInput) {
      el.chatInput.value = prompt;
      if (typeof autoResizeTextarea === "function") {
        autoResizeTextarea();
      }
      el.chatInput.focus();
    }
    showToast(tr("code_runner.fix_queued_streaming"));
    return;
  }

  if (typeof sendMessage === "function") {
    sendMessage(prompt);
  }
}

function renderPythonOutputResult(
  refs,
  {
    stdout = "",
    stderr = "",
    images = [],
    sourceCode = "",
    isError = false,
    allowAiFix = true,
    statusText = "",
  } = {}
) {
  if (!refs || !refs.panel || !refs.bodyEl || !refs.metaEl) return;
  refs.panel.classList.remove("hidden");
  refs.titleEl.textContent = tr("code_runner.output_title");
  refs.metaEl.textContent = statusText;
  refs.metaEl.className = `code-output-meta${statusText ? "" : " hidden"}${isError ? " is-error" : ""}`;
  refs.bodyEl.innerHTML = "";

  const cleanStdout = String(stdout || "");
  const cleanStderr = String(stderr || "");
  const cleanCode = String(sourceCode || "").trim();
  const validImages = (Array.isArray(images) ? images : []).filter(
    (src) => typeof src === "string" && src.startsWith("data:image/png;base64,")
  );
  refs.bodyEl.classList.toggle("has-charts", validImages.length > 0);

  if (cleanStdout) {
    const outPre = document.createElement("pre");
    outPre.className = "code-output-stdout";
    outPre.textContent = cleanStdout;
    refs.bodyEl.appendChild(outPre);
  }
  if (cleanStderr) {
    const errPre = document.createElement("pre");
    errPre.className = "code-output-stderr";
    errPre.textContent = cleanStderr;
    refs.bodyEl.appendChild(errPre);
  }

  const hasRuntimeError = Boolean(
    allowAiFix &&
      cleanCode &&
      (isError || cleanStderr.trim().length > 0 || /Traceback \(most recent call last\)/i.test(cleanStderr))
  );
  if (hasRuntimeError) {
    const isEnvError = isLikelyPyodideEnvError(cleanStderr);
    const footer = document.createElement("div");
    footer.className = "code-output-error-footer";

    if (isEnvError) {
      const hint = document.createElement("div");
      hint.className = "code-output-env-hint";
      hint.appendChild(createSvgIcon("alert-triangle", "ui-icon-xs"));
      const hintText = document.createElement("span");
      hintText.textContent = tr("code_runner.pyodide_env_hint");
      hint.appendChild(hintText);
      footer.appendChild(hint);
    }

    const fixBtn = document.createElement("button");
    fixBtn.type = "button";
    fixBtn.className = "code-output-fix-btn";
    fixBtn.title = tr("code_runner.fix_with_ai_title");
    fixBtn.setAttribute("aria-label", tr("code_runner.fix_with_ai_title"));
    setButtonIconText(fixBtn, "sparkles", tr("code_runner.fix_with_ai"), "ui-icon-xs");
    fixBtn.addEventListener("click", () => {
      handleFixPythonErrorWithAI(cleanCode, cleanStderr || statusText, isEnvError);
    });
    footer.appendChild(fixBtn);
    refs.bodyEl.appendChild(footer);
  }
  if (validImages.length > 0) {
    const chartsWrap = document.createElement("div");
    chartsWrap.className = "code-output-charts";

    validImages.forEach((imgSrc, idx) => {
      const card = document.createElement("div");
      card.className = "code-output-chart-card";

      const actionsBar = document.createElement("div");
      actionsBar.className = "code-output-chart-actions";

      const downloadBtn = document.createElement("button");
      downloadBtn.type = "button";
      downloadBtn.className = "code-output-chart-btn";
      downloadBtn.title = tr("code_runner.chart_download_title");
      setButtonIconText(downloadBtn, "download", tr("code_runner.chart_download"), "ui-icon-xs");
      const downloadName = validImages.length > 1 ? `chart-${idx + 1}.png` : "chart.png";
      downloadBtn.addEventListener("click", () => {
        triggerChartPngDownload(imgSrc, downloadName);
      });

      const editorBtn = document.createElement("button");
      editorBtn.type = "button";
      editorBtn.className = "code-output-chart-btn pyodide-open-charts-btn";
      editorBtn.title = tr("code_runner.chart_open_editor_title");
      setButtonIconText(editorBtn, "external-link", tr("code_runner.chart_open_editor"), "ui-icon-xs");
      editorBtn.addEventListener("click", () => {
        openChartCodeInEditor(sourceCode);
      });

      actionsBar.appendChild(downloadBtn);
      actionsBar.appendChild(editorBtn);

      const frame = document.createElement("div");
      frame.className = "code-output-chart-frame";

      const img = document.createElement("img");
      img.className = "code-output-chart-img";
      img.src = imgSrc;
      img.alt = tr("code_runner.chart_alt");
      img.loading = "lazy";
      frame.appendChild(img);

      card.appendChild(actionsBar);
      card.appendChild(frame);
      chartsWrap.appendChild(card);
    });

    refs.bodyEl.appendChild(chartsWrap);

    const parentBubble = refs.panel && refs.panel.closest ? refs.panel.closest(".message-bubble") : null;
    if (parentBubble) {
      const dupChartBtn = parentBubble.querySelector('.message-actions-bar [data-chat-transfer="charts"]');
      if (dupChartBtn) {
        dupChartBtn.remove();
      }
    }
  }
  if (!cleanStdout && !cleanStderr && validImages.length === 0) {
    const emptyEl = document.createElement("div");
    emptyEl.className = "code-output-empty";
    emptyEl.textContent = statusText || tr("code_runner.no_output", { duration: "0 ms" });
    refs.bodyEl.appendChild(emptyEl);
  }
}

function stopActivePythonRun(markStopped = true) {
  if (pyodideWorker) {
    try {
      pyodideWorker.terminate();
    } catch {
      // Ignore termination errors
    }
    pyodideWorker = null;
  }
  if (!activePythonRun) return;
  const prevRun = activePythonRun;
  activePythonRun = null;
  resetRunButtonUI(prevRun.runBtn);
  if (markStopped && prevRun.wrapperEl && prevRun.wrapperEl.isConnected) {
    renderPythonOutputResult(prevRun.outputRefs, {
      stderr: tr("code_runner.stopped"),
      isError: true,
      allowAiFix: false,
      statusText: tr("code_runner.stopped"),
    });
  }
}

function getOrCreatePyodideWorker() {
  if (pyodideWorker) return pyodideWorker;
  const worker = new Worker("/static/js/pyodide-worker.js");
  worker.onmessage = (event) => {
    if (worker !== pyodideWorker || !activePythonRun) return;
    const data = event && event.data ? event.data : {};
    if (data.runId !== activePythonRun.runId) return;

    const { runBtn, outputRefs, wrapperEl, code: currentCode = "" } = activePythonRun;
    if (!wrapperEl || !wrapperEl.isConnected) {
      activePythonRun = null;
      return;
    }

    if (data.type === "status") {
      outputRefs.panel.classList.remove("hidden");
      outputRefs.metaEl.className = "code-output-meta is-loading";
      outputRefs.metaEl.textContent =
        data.status === "loading"
          ? tr("code_runner.loading")
          : data.status === "loading_matplotlib"
            ? tr("code_runner.loading_matplotlib")
            : tr("code_runner.running");
      return;
    }

    if (data.type === "done") {
      activePythonRun = null;
      resetRunButtonUI(runBtn);
      const durText = tr("code_runner.duration", { ms: Number(data.durationMs || 0) });
      const images = Array.isArray(data.images) ? data.images : [];
      const hasOut = Boolean(data.stdout || data.stderr || images.length > 0);
      renderPythonOutputResult(outputRefs, {
        stdout: data.stdout || "",
        stderr: data.stderr || "",
        images,
        sourceCode: currentCode,
        isError: false,
        statusText: hasOut ? durText : tr("code_runner.no_output", { duration: durText }),
      });
      return;
    }

    if (data.type === "error") {
      activePythonRun = null;
      resetRunButtonUI(runBtn);
      const durText = tr("code_runner.duration", { ms: Number(data.durationMs || 0) });
      const images = Array.isArray(data.images) ? data.images : [];
      renderPythonOutputResult(outputRefs, {
        stdout: data.stdout || "",
        stderr: data.stderr || data.error || tr("code_runner.worker_error"),
        images,
        sourceCode: currentCode,
        isError: true,
        allowAiFix: !data.loadError,
        statusText: tr("code_runner.error_status", { duration: durText }),
      });
      if (data.loadError && pyodideWorker === worker) {
        try {
          worker.terminate();
        } catch {
          // Ignore cleanup errors
        }
        pyodideWorker = null;
      }
    }
  };

  worker.onerror = () => {
    if (worker !== pyodideWorker) return;
    const failedRun = activePythonRun;
    stopActivePythonRun(false);
    if (failedRun && failedRun.wrapperEl && failedRun.wrapperEl.isConnected) {
      renderPythonOutputResult(failedRun.outputRefs, {
        stderr: tr("code_runner.worker_error"),
        isError: true,
        allowAiFix: false,
        statusText: tr("code_runner.worker_error"),
      });
    }
  };

  pyodideWorker = worker;
  return worker;
}

function runPythonCodeBlock(wrapperEl, codeEl, runBtn) {
  if (activePythonRun && activePythonRun.runBtn === runBtn) {
    stopActivePythonRun(true);
    return;
  }

  const outputRefs = ensureCodeOutputPanel(wrapperEl);
  outputRefs.panel.classList.remove("hidden");
  outputRefs.bodyEl.innerHTML = "";

  if (typeof Worker === "undefined") {
    renderPythonOutputResult(outputRefs, {
      stderr: tr("code_runner.worker_unsupported"),
      isError: true,
      allowAiFix: false,
      statusText: tr("code_runner.worker_unsupported"),
    });
    return;
  }

  if (activePythonRun) {
    stopActivePythonRun(true);
  }

  let worker = null;
  try {
    worker = getOrCreatePyodideWorker();
  } catch {
    renderPythonOutputResult(outputRefs, {
      stderr: tr("code_runner.worker_error"),
      isError: true,
      statusText: tr("code_runner.worker_error"),
    });
    return;
  }

  const runId = ++pyodideRunSeq;
  outputRefs.titleEl.textContent = tr("code_runner.output_title");
  outputRefs.metaEl.className = "code-output-meta is-loading";
  outputRefs.metaEl.textContent = tr("code_runner.running");
  setStopButtonUI(runBtn);

  const sourceCode = codeEl.textContent || "";
  activePythonRun = {
    runId,
    wrapperEl,
    runBtn,
    outputRefs,
    code: sourceCode,
  };

  worker.postMessage({
    type: "run",
    runId,
    code: sourceCode,
  });
}

function createRunPythonButton(wrapperEl, codeEl) {
  const runBtn = document.createElement("button");
  runBtn.type = "button";
  runBtn.className = "code-run-btn";
  resetRunButtonUI(runBtn);
  runBtn.addEventListener("click", () => {
    runPythonCodeBlock(wrapperEl, codeEl, runBtn);
  });
  return runBtn;
}

function enhanceCodeBlocks(container, applyHighlight) {
  const preBlocks = container.querySelectorAll("pre");
  const totalBlocks = preBlocks.length;
  preBlocks.forEach((preEl, blockIndex) => {
    const existingCode = preEl.querySelector("code");
    if (!existingCode) return;

    const lang = extractLanguage(existingCode);
    const canPreview = isPreviewableCodeBlock(lang, existingCode.textContent || "");
    const canRunPython = isPythonCodeBlock(lang);

    if (preEl.parentElement && preEl.parentElement.classList.contains("code-block-wrapper")) {
      const existingWrapper = preEl.parentElement;
      const actionsEl = existingWrapper.querySelector(".code-block-actions");
      if (canRunPython && actionsEl && !actionsEl.querySelector(".code-run-btn")) {
        actionsEl.insertBefore(createRunPythonButton(existingWrapper, existingCode), actionsEl.firstChild);
      }
      if (canPreview && actionsEl && !actionsEl.querySelector(".preview-code-btn")) {
        actionsEl.insertBefore(createPreviewButton(existingCode, container), actionsEl.firstChild);
      }
      if (actionsEl && !actionsEl.querySelector(".download-code-btn")) {
        const copyExisting = actionsEl.querySelector(".copy-code-btn");
        const downloadBtn = createDownloadCodeButton(preEl, existingCode, lang, blockIndex, totalBlocks);
        actionsEl.insertBefore(downloadBtn, copyExisting || null);
      }
      if (applyHighlight && window.hljs && !existingCode.dataset.highlighted) {
        window.hljs.highlightElement(existingCode);
      }
      return;
    }

    const wrapper = document.createElement("div");
    wrapper.className = "code-block-wrapper";

    const header = document.createElement("div");
    header.className = "code-block-header";

    const langLabel = document.createElement("span");
    langLabel.className = "code-lang-label";
    langLabel.textContent = lang;

    const actionsWrap = document.createElement("div");
    actionsWrap.className = "code-block-actions";

    if (canRunPython) {
      actionsWrap.appendChild(createRunPythonButton(wrapper, existingCode));
    }

    if (canPreview) {
      actionsWrap.appendChild(createPreviewButton(existingCode, container));
    }

    const downloadBtn = createDownloadCodeButton(preEl, existingCode, lang, blockIndex, totalBlocks);
    actionsWrap.appendChild(downloadBtn);

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "copy-code-btn";
    setButtonIconText(copyBtn, "copy", tr("chat.copy"), "ui-icon-xs");
    copyBtn.addEventListener("click", async () => {
      const copied = await copyToClipboard(existingCode.textContent || "");
      if (copied) {
        setButtonIconText(copyBtn, "check", tr("chat.copied"), "ui-icon-xs");
        copyBtn.classList.add("copied");
        setTimeout(() => {
          setButtonIconText(copyBtn, "copy", tr("chat.copy"), "ui-icon-xs");
          copyBtn.classList.remove("copied");
        }, 1600);
      } else {
        showToast(tr("chat.copy_code_err"));
      }
    });

    actionsWrap.appendChild(copyBtn);
    header.appendChild(langLabel);
    header.appendChild(actionsWrap);

    preEl.parentNode.insertBefore(wrapper, preEl);
    wrapper.appendChild(header);
    wrapper.appendChild(preEl);

    if (applyHighlight && window.hljs) {
      window.hljs.highlightElement(existingCode);
    }
  });
}
