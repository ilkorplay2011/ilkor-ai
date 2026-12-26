/* Ilkor AI — Markdown, размышления (<think>), цитаты и буфер обмена. */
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

