/* Ilkor AI — Рендер Markdown/кода, блоков <think>, Canvas-превью, сообщений, панели действий и карусели вариантов. */
"use strict";


// ==========================================================================
// 6. MARKDOWN, ПОДСВЕТКА КОДА И КНОПКИ «ПРЕВЬЮ» / «КОПИРОВАТЬ»
// ==========================================================================
function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function splitThinkingAndContent(rawText) {
  const source = String(rawText || "");
  const thinkingParts = [];
  const mainParts = [];
  let cursor = 0;
  let isThinkingOpen = false;

  while (cursor < source.length) {
    const tail = source.slice(cursor);
    const openMatch = /<(?:think|thinking|thought)>/i.exec(tail);
    const closeMatch = /<\/(?:think|thinking|thought)>/i.exec(tail);
    const hasMainAlready = mainParts.some((p) => p.trim().length > 0);
    if (
      closeMatch &&
      (!openMatch || closeMatch.index < openMatch.index) &&
      !hasMainAlready
    ) {
      const leadingThought = tail.slice(0, closeMatch.index);
      if (leadingThought) {
        thinkingParts.push(leadingThought);
      }
      cursor += closeMatch.index + closeMatch[0].length;
      continue;
    }
    if (!openMatch) {
      mainParts.push(tail);
      break;
    }
    if (openMatch.index > 0) {
      mainParts.push(tail.slice(0, openMatch.index));
    }
    const afterOpenIdx = cursor + openMatch.index + openMatch[0].length;
    const afterOpenTail = source.slice(afterOpenIdx);
    const innerCloseMatch = /<\/(?:think|thinking|thought)>/i.exec(afterOpenTail);
    if (!innerCloseMatch) {
      thinkingParts.push(afterOpenTail);
      isThinkingOpen = true;
      break;
    }
    thinkingParts.push(afterOpenTail.slice(0, innerCloseMatch.index));
    cursor = afterOpenIdx + innerCloseMatch.index + innerCloseMatch[0].length;
  }

  const thinkingText = thinkingParts.join("\n\n").trim();
  const mainText = mainParts.join("").replace(/^\s+/, "");
  return {
    thinkingText,
    mainText,
    hasThinking: isThinkingOpen || thinkingText.length > 0,
    isThinkingOpen,
  };
}

function bindThinkingSmoothToggle(detailsEl, summaryEl, wrapEl) {
  let animTimer = null;
  summaryEl.addEventListener("click", (event) => {
    event.preventDefault();
    if (animTimer) {
      clearTimeout(animTimer);
      animTimer = null;
    }

    if (detailsEl.open) {
      const startHeight = wrapEl.scrollHeight;
      wrapEl.style.height = `${startHeight}px`;
      wrapEl.style.opacity = "1";
      void wrapEl.offsetHeight;
      detailsEl.classList.add("is-collapsing");
      wrapEl.style.height = "0px";
      wrapEl.style.opacity = "0";
      animTimer = setTimeout(() => {
        detailsEl.open = false;
        detailsEl.classList.remove("is-collapsing");
        wrapEl.style.height = "";
        wrapEl.style.opacity = "";
        animTimer = null;
      }, 230);
    } else {
      detailsEl.open = true;
      detailsEl.classList.remove("is-collapsing");
      wrapEl.style.height = "0px";
      wrapEl.style.opacity = "0";
      void wrapEl.offsetHeight;
      const targetHeight = wrapEl.scrollHeight;
      wrapEl.style.height = `${targetHeight}px`;
      wrapEl.style.opacity = "1";
      animTimer = setTimeout(() => {
        wrapEl.style.height = "";
        wrapEl.style.opacity = "";
        animTimer = null;
      }, 230);
    }
  });
}

function getParsedThinkingForRender(rawContent, extraThinking = null) {
  const parsed = splitThinkingAndContent(rawContent);
  const liveThinking =
    extraThinking && typeof extraThinking.thinkingText === "string"
      ? extraThinking.thinkingText.trim()
      : "";
  const combinedThinking = liveThinking
    ? parsed.thinkingText
      ? `${liveThinking}\n\n${parsed.thinkingText}`
      : liveThinking
    : parsed.thinkingText;
  const isThinkingOpen =
    Boolean(extraThinking && extraThinking.isThinkingStreamOpen) || parsed.isThinkingOpen;
  const isThinkingInterrupted =
    Boolean(extraThinking && extraThinking.thinkingInterrupted) ||
    parsed.isThinkingOpen;
  const isThinkingTruncated =
    Boolean(extraThinking && extraThinking.thinkingTruncated) ||
    combinedThinking.includes("достигнут предел глубины");
  const thinkingInterruptedReason =
    (extraThinking && extraThinking.thinkingInterruptedReason) || "limit";
  const thinkingDurationSec =
    extraThinking && Number.isFinite(extraThinking.thinkingDurationSec)
      ? extraThinking.thinkingDurationSec
      : null;
  return {
    thinkingText: combinedThinking,
    mainText: parsed.mainText,
    hasThinking: isThinkingOpen || combinedThinking.length > 0,
    isThinkingOpen,
    isThinkingInterrupted,
    isThinkingTruncated,
    thinkingInterruptedReason,
    thinkingDurationSec,
  };
}

function syncThinkingBox(
  bubbleEl,
  contentEl,
  parsedThinking,
  isStreamingMessage,
  thinkingSteps = [],
  thinkingLevel = "auto",
  requestedThinkingLevel = null
) {
  if (!bubbleEl || !contentEl) return;
  const steps = Array.isArray(thinkingSteps) ? thinkingSteps : [];
  const hasSteps = steps.length > 0;
  const hasThoughtText = Boolean(parsedThinking && parsedThinking.hasThinking);
  const normalizedEffLevel = normalizeThinkingLevel(thinkingLevel);
  const normalizedReqLevel = requestedThinkingLevel
    ? normalizeThinkingLevel(requestedThinkingLevel)
    : normalizedEffLevel;
  let thinkingBox = bubbleEl.querySelector(":scope > details.thinking-box");

  if (!hasThoughtText && !hasSteps) {
    if (thinkingBox) thinkingBox.remove();
    return;
  }

  if (!thinkingBox) {
    thinkingBox = document.createElement("details");
    thinkingBox.className = "thinking-box";
    thinkingBox.open = true;

    const summary = document.createElement("summary");
    summary.className = "thinking-summary";

    const left = document.createElement("span");
    left.className = "thinking-summary-left";
    left.appendChild(createSvgIcon("sparkles", "ui-icon-xs thinking-sparkles-icon"));

    const title = document.createElement("span");
    title.className = "thinking-title";
    title.textContent = tr("think.heading");
    left.appendChild(title);

    const depthBadge = document.createElement("span");
    depthBadge.className = "thinking-depth-badge hidden";
    left.appendChild(depthBadge);

    const liveDot = document.createElement("span");
    liveDot.className = "thinking-live-dot";
    liveDot.setAttribute("aria-hidden", "true");
    left.appendChild(liveDot);

    const chevron = createSvgIcon("chevron-down", "ui-icon-xs thinking-chevron");

    summary.appendChild(left);
    summary.appendChild(chevron);

    const wrap = document.createElement("div");
    wrap.className = "thinking-body-wrap";

    const stepsList = document.createElement("ul");
    stepsList.className = "thinking-steps hidden";
    wrap.appendChild(stepsList);

    const inner = document.createElement("div");
    inner.className = "thinking-content hidden";
    wrap.appendChild(inner);

    thinkingBox.appendChild(summary);
    thinkingBox.appendChild(wrap);
    bindThinkingSmoothToggle(thinkingBox, summary, wrap);
    bubbleEl.insertBefore(thinkingBox, contentEl);
  }

  const depthBadgeEl = thinkingBox.querySelector(".thinking-depth-badge");
  if (depthBadgeEl) {
    if (hasThoughtText) {
      if (normalizedReqLevel === "auto") {
        if (
          normalizedEffLevel === "low" ||
          normalizedEffLevel === "medium" ||
          normalizedEffLevel === "high"
        ) {
          depthBadgeEl.dataset.level = normalizedEffLevel;
          depthBadgeEl.textContent = tr("thinking_depth.badge_auto_detail", {
            level: tr(`thinking_depth.level_${normalizedEffLevel}`),
          });
        } else {
          depthBadgeEl.dataset.level = "auto";
          depthBadgeEl.textContent = tr("thinking_depth.auto");
        }
      } else {
        depthBadgeEl.dataset.level = normalizedEffLevel;
        depthBadgeEl.textContent = tr(`thinking_depth.level_${normalizedEffLevel}`);
      }
      depthBadgeEl.classList.remove("hidden");
    } else {
      delete depthBadgeEl.dataset.level;
      depthBadgeEl.textContent = "";
      depthBadgeEl.classList.add("hidden");
    }
  }

  const stepsEl = thinkingBox.querySelector(".thinking-steps");
  if (stepsEl) {
    stepsEl.classList.toggle("hidden", !hasSteps);
    const stepsSig = steps
      .map(
        (step) =>
          `${step.stage || ""}|${step.icon || ""}|${step.text || ""}|${
            step.done || !isStreamingMessage ? 1 : 0
          }|${step.interrupted ? 1 : 0}`
      )
      .join("\n");
    if (thinkingBox.dataset.lastStepsSig !== stepsSig) {
      thinkingBox.dataset.lastStepsSig = stepsSig;
      stepsEl.innerHTML = "";
      steps.forEach((step) => {
        const item = document.createElement("li");
        const isStepDone = Boolean(step.done || !isStreamingMessage);
        const isStepInterrupted = Boolean(step.interrupted && isStepDone);
        item.className = `thinking-step${
          isStepDone
            ? isStepInterrupted
              ? " is-done is-interrupted"
              : " is-done"
            : " is-active"
        }`;
        item.appendChild(
          createSvgIcon(
            isStepDone ? (isStepInterrupted ? "alert-triangle" : "check") : step.icon || "sparkles",
            "ui-icon-xs thinking-step-icon"
          )
        );
        const label = document.createElement("span");
        label.textContent = step.text || "";
        item.appendChild(label);
        stepsEl.appendChild(item);
      });
    }
  }

  const innerEl = thinkingBox.querySelector(".thinking-content");
  const isThinkingLive = Boolean(
    isStreamingMessage &&
      ((parsedThinking && parsedThinking.isThinkingOpen) ||
        !(parsedThinking && parsedThinking.mainText))
  );
  const isTruncated = Boolean(
    !isStreamingMessage && parsedThinking && parsedThinking.isThinkingTruncated
  );
  const isInterrupted = Boolean(
    !isStreamingMessage && parsedThinking && parsedThinking.isThinkingInterrupted
  );
  thinkingBox.classList.toggle("is-streaming", isThinkingLive);
  thinkingBox.classList.toggle("is-interrupted", isInterrupted || isTruncated);

  const titleEl = thinkingBox.querySelector(".thinking-title");
  if (titleEl) {
    if (isStreamingMessage && parsedThinking && parsedThinking.isThinkingOpen) {
      titleEl.textContent = tr("think.thinking_live");
    } else if (isTruncated) {
      titleEl.textContent = tr("think.shortened_heading");
    } else if (isInterrupted) {
      titleEl.textContent =
        parsedThinking.thinkingInterruptedReason === "stopped"
          ? tr("think.stopped_heading")
          : parsedThinking.thinkingInterruptedReason === "stream"
            ? tr("think.interrupted_stream")
            : tr("think.interrupted_limit");
    } else if (
      !isStreamingMessage &&
      parsedThinking &&
      Number.isFinite(parsedThinking.thinkingDurationSec) &&
      parsedThinking.thinkingDurationSec >= 1
    ) {
      titleEl.textContent = tr("think.heading_timed", {
        heading: tr("think.heading"),
        seconds: parsedThinking.thinkingDurationSec,
      });
    } else {
      titleEl.textContent = tr("think.heading");
    }
  }

  const thoughtText = parsedThinking ? parsedThinking.thinkingText : "";
  const displayThinking =
    thoughtText ||
    (isStreamingMessage && parsedThinking && parsedThinking.isThinkingOpen
      ? tr("think.analyzing_live")
      : "");
  if (innerEl) {
    innerEl.classList.toggle("hidden", !displayThinking);
    if (thinkingBox.dataset.lastThinkingText !== displayThinking) {
      thinkingBox.dataset.lastThinkingText = displayThinking;
      innerEl.innerHTML = displayThinking ? renderMarkdown(displayThinking) : "";
    }
  }
}

function linkifyCitations(contentEl, sources) {
  if (!contentEl) return;
  const validSources = Array.isArray(sources) ? sources : [];
  if (!validSources.some((item) => item && typeof item.url === "string" && /^https?:\/\//i.test(item.url))) return;

  const walker = document.createTreeWalker(contentEl, NodeFilter.SHOW_TEXT);
  const textNodes = [];
  let current;
  while ((current = walker.nextNode())) {
    const parent = current.parentElement;
    if (!parent) continue;
    if (parent.closest("code, pre, a, script, style, .code-block-wrapper, .citation-badge")) {
      continue;
    }
    if (/\[\d{1,2}(?:\s*,\s*\d{1,2})*\]/.test(current.nodeValue || "")) {
      textNodes.push(current);
    }
  }

  textNodes.forEach((textNode) => {
    const text = textNode.nodeValue || "";
    const re = /\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g;
    let lastIndex = 0;
    let match;
    let replacedAny = false;
    const frag = document.createDocumentFragment();

    while ((match = re.exec(text)) !== null) {
      const rawNums = match[1].split(",").map((part) => parseInt(part.trim(), 10));
      const validNums = rawNums.filter((n) => {
        const s = Number.isInteger(n) ? validSources[n - 1] : null;
        return Boolean(
          s && n >= 1 && typeof s.url === "string" && /^https?:\/\//i.test(s.url)
        );
      });
      if (validNums.length !== rawNums.length) {
        continue;
      }
      replacedAny = true;
      if (match.index > lastIndex) {
        frag.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      validNums.forEach((n, idx) => {
        if (idx > 0) {
          frag.appendChild(document.createTextNode(" "));
        }
        const src = validSources[n - 1];
        const anchor = document.createElement("a");
        anchor.className = "citation-badge";
        anchor.href = src.url;
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.dataset.sourceIndex = String(n);
        const srcTitle = String(src.title || src.domain || src.url);
        anchor.title = tr("chat.citation_open_title", { index: n, title: srcTitle });
        anchor.textContent = String(n);
        frag.appendChild(anchor);
      });
      lastIndex = re.lastIndex;
    }

    if (replacedAny) {
      if (lastIndex < text.length) {
        frag.appendChild(document.createTextNode(text.slice(lastIndex)));
      }
      textNode.parentNode.replaceChild(frag, textNode);
    }
  });
}

function renderAssistantBubbleContent(
  bubbleEl,
  contentEl,
  rawContent,
  isStreamingMessage,
  thinkingSteps = [],
  extraThinking = null,
  sources = [],
  thinkingLevel = "auto",
  requestedThinkingLevel = null
) {
  const parsed = getParsedThinkingForRender(rawContent, extraThinking);
  syncThinkingBox(
    bubbleEl,
    contentEl,
    parsed,
    isStreamingMessage,
    thinkingSteps,
    thinkingLevel,
    requestedThinkingLevel
  );
  if (parsed.mainText) {
    contentEl.innerHTML = renderMarkdown(parsed.mainText);
    enhanceCodeBlocks(contentEl, !isStreamingMessage);
    linkifyCitations(contentEl, sources);
  } else {
    contentEl.innerHTML = "";
  }
  return parsed;
}

function renderMarkdown(markdownText) {
  const source = markdownText || "";
  if (window.marked && typeof window.marked.parse === "function") {
    const rawHtml = window.marked.parse(source, {
      gfm: true,
      breaks: true,
    });
    if (window.DOMPurify && typeof window.DOMPurify.sanitize === "function") {
      return window.DOMPurify.sanitize(rawHtml);
    }
    // Без DOMPurify сырой HTML небезопасен — показываем текст экранированным.
  }
  return `<p>${escapeHtml(source).replace(/\n/g, "<br>")}</p>`;
}

async function copyToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Откат к textarea
    }
  }
  const helper = document.createElement("textarea");
  helper.value = text;
  helper.setAttribute("readonly", "");
  helper.style.position = "fixed";
  helper.style.opacity = "0";
  document.body.appendChild(helper);
  helper.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(helper);
  return ok;
}

const PREVIEWABLE_LANGUAGES = new Set(["html", "htm", "xml", "svg", "xhtml"]);
const CSS_LANGUAGES = new Set(["css"]);
const JS_LANGUAGES = new Set(["js", "javascript", "mjs"]);
const PYTHON_RUNNABLE_LANGUAGES = new Set(["python", "py", "python3"]);
const PREVIEWABLE_TAG_RE = /<!doctype\b|<html\b|<body\b|<div\b|<canvas\b|<svg\b/i;
const CODE_LANGUAGE_EXTENSIONS = {
  python: "py",
  py: "py",
  python3: "py",
  javascript: "js",
  js: "js",
  mjs: "js",
  cjs: "js",
  jsx: "jsx",
  typescript: "ts",
  ts: "ts",
  mts: "ts",
  cts: "ts",
  tsx: "tsx",
  html: "html",
  htm: "html",
  xhtml: "html",
  svg: "svg",
  css: "css",
  scss: "scss",
  sass: "sass",
  less: "less",
  json: "json",
  jsonc: "json",
  json5: "json",
  sql: "sql",
  postgresql: "sql",
  postgres: "sql",
  mysql: "sql",
  sqlite: "sql",
  tsql: "sql",
  plsql: "sql",
  bash: "sh",
  sh: "sh",
  shell: "sh",
  zsh: "sh",
  shellsession: "sh",
  console: "sh",
  powershell: "ps1",
  ps1: "ps1",
  pwsh: "ps1",
  bat: "bat",
  cmd: "bat",
  dos: "bat",
  cpp: "cpp",
  "c++": "cpp",
  cxx: "cpp",
  cc: "cpp",
  hpp: "cpp",
  c: "c",
  h: "c",
  csharp: "cs",
  cs: "cs",
  "c#": "cs",
  java: "java",
  kotlin: "kt",
  kt: "kt",
  kts: "kt",
  go: "go",
  golang: "go",
  rust: "rs",
  rs: "rs",
  yaml: "yml",
  yml: "yml",
  xml: "xml",
  plist: "xml",
  toml: "toml",
  ini: "ini",
  cfg: "ini",
  conf: "ini",
  env: "ini",
  dotenv: "ini",
  markdown: "md",
  md: "md",
  php: "php",
  ruby: "rb",
  rb: "rb",
  swift: "swift",
  dart: "dart",
  r: "r",
  lua: "lua",
  perl: "pl",
  pl: "pl",
  dockerfile: "dockerfile",
  docker: "dockerfile",
  makefile: "mk",
  make: "mk",
  graphql: "graphql",
  gql: "graphql",
  csv: "csv",
  diff: "patch",
  patch: "patch",
};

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

function renderPythonOutputResult(
  refs,
  { stdout = "", stderr = "", images = [], sourceCode = "", isError = false, statusText = "" } = {}
) {
  if (!refs || !refs.panel || !refs.bodyEl || !refs.metaEl) return;
  refs.panel.classList.remove("hidden");
  refs.titleEl.textContent = tr("code_runner.output_title");
  refs.metaEl.textContent = statusText;
  refs.metaEl.className = `code-output-meta${statusText ? "" : " hidden"}${isError ? " is-error" : ""}`;
  refs.bodyEl.innerHTML = "";

  const cleanStdout = String(stdout || "");
  const cleanStderr = String(stderr || "");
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
      body: JSON.stringify({ message_id: msg.id, rating }),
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

