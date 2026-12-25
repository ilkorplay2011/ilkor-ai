/* Ilkor AI — Экспорт активного диалога (Markdown, TXT, JSON, HTML, DOCX). */
"use strict";


function sanitizeTextForMarkdownExport(rawText) {
  const cleaned = extractCleanCopyText(rawText);
  const segments = cleaned.split(/(```[\s\S]*?```)/g);
  const result = segments
    .map((part, idx) => {
      if (idx % 2 === 1) return part;
      return part.replace(/<\/?[a-zA-Z][a-zA-Z0-9-]*(?:\s+[^<>]*)?>/g, "");
    })
    .join("");
  return result.replace(/\n{3,}/g, "\n\n").trim();
}

function openExportMenu() {
  closeModelPicker();
  if (!el.exportMenu) return;
  state.exportMenuOpen = true;
  el.exportMenu.classList.add("open");
  if (el.exportMenuTrigger) {
    el.exportMenuTrigger.setAttribute("aria-expanded", "true");
  }
  if (el.exportMenuPopover) {
    el.exportMenuPopover.setAttribute("aria-hidden", "false");
  }
}

function closeExportMenu() {
  if (!el.exportMenu) return;
  state.exportMenuOpen = false;
  el.exportMenu.classList.remove("open");
  if (el.exportMenuTrigger) {
    el.exportMenuTrigger.setAttribute("aria-expanded", "false");
  }
  if (el.exportMenuPopover) {
    el.exportMenuPopover.setAttribute("aria-hidden", "true");
  }
}

function toggleExportMenu(event) {
  if (event) event.stopPropagation();
  if (state.exportMenuOpen) {
    closeExportMenu();
  } else {
    openExportMenu();
  }
}

function resolveExportModelInfo(msg) {
  const meta = (msg && (msg.modelMeta || msg.model_meta)) || {};
  const modelId = normalizeModelId(meta.model);
  const modelLabel =
    stripLeadingEmojis(meta.name) ||
    (modelId === "ilkor-pro"
      ? "Ilkor AI 1.0 Pro"
      : modelId === "ilkor-1.5-flash-lite"
        ? "Ilkor AI 1.5 Flash-Lite"
        : modelId === "ilkor-flash-lite"
          ? "Ilkor AI 1.0 Flash-Lite"
          : modelId === "ilkor-vision"
            ? "Ilkor Vision"
            : "Ilkor AI 1.5 Flash");
  return { modelId, modelLabel };
}

function extractExportAttachmentNames(msg) {
  if (!msg || !Array.isArray(msg.attachments)) return [];
  return msg.attachments
    .map((a) => (a && a.filename ? String(a.filename).trim() : ""))
    .filter(Boolean);
}

function collectActiveChatExportData() {
  const isIncognito = Boolean(state.isIncognito);
  const rawMessages = isIncognito
    ? state.incognitoMessages
    : state.activeChat && Array.isArray(state.activeChat.messages)
      ? state.activeChat.messages
      : [];
  const exportMessages = rawMessages.filter(
    (m) => m && (m.role === "user" || m.role === "assistant") && String(m.content || "").trim()
  );
  if (exportMessages.length === 0) {
    showToast(tr("export.empty_toast"));
    return null;
  }

  const rawTitle = isIncognito
    ? tr("incognito.title")
    : formatChatTitle((state.activeChat && state.activeChat.title) || "");
  const safeTitle = String(rawTitle || tr("export.default_title")).trim();
  const now = new Date();
  const dateStamp = now.toISOString().slice(0, 10);
  const humanDate = formatShortDateTime(now.toISOString());
  const slug =
    safeTitle
      .toLowerCase()
      .replace(/[^a-z\u0400-\u04FF\u10A0-\u10FF0-9]+/gi, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 48) || "ilkor-chat";

  return {
    isIncognito,
    exportMessages,
    safeTitle,
    now,
    dateStamp,
    humanDate,
    slug,
  };
}

function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function exportActiveChatToMarkdown() {
  const data = collectActiveChatExportData();
  if (!data) return;

  const lines = [
    `# ${data.safeTitle}`,
    "",
    `- **${tr("export.portal_label")}** Ilkor AI`,
    `- **${tr("export.date_label")}** ${data.humanDate}`,
    "",
    "---",
    "",
  ];

  data.exportMessages.forEach((msg) => {
    if (msg.role === "user") {
      lines.push(`## ${tr("export.user_heading")}`, "");
      const attNames = extractExportAttachmentNames(msg).map((n) => `\`${n}\``).join(", ");
      if (attNames) lines.push(`*${tr("export.attachments_label")}* ${attNames}`, "");
      lines.push(sanitizeTextForMarkdownExport(msg.content), "", "---", "");
    } else {
      const { modelLabel } = resolveExportModelInfo(msg);
      lines.push(`## ${tr("export.assistant_heading")} (${modelLabel})`, "");
      lines.push(sanitizeTextForMarkdownExport(msg.content), "", "---", "");
    }
  });

  const mdContent = lines.join("\n").trim() + "\n";
  const filename = `${data.slug}-${data.dateStamp}.md`;
  const blob = new Blob([mdContent], { type: "text/markdown;charset=utf-8" });
  triggerBlobDownload(blob, filename);
  showToast(tr("export.done_toast", { filename }));
}

function stripMarkdownForPlainText(rawText) {
  const cleaned = sanitizeTextForMarkdownExport(rawText);
  const segments = cleaned.split(/(```[\s\S]*?```)/g);
  return segments
    .map((part, idx) => {
      if (idx % 2 === 1) {
        const inner = part.slice(3, -3).replace(/^\r?\n/, "");
        const nlIdx = inner.indexOf("\n");
        const codeBody =
          nlIdx !== -1 && /^[a-zA-Z0-9_+-]{1,24}$/.test(inner.slice(0, nlIdx).trim())
            ? inner.slice(nlIdx + 1)
            : inner;
        return codeBody.trimEnd();
      }
      return part
        .replace(/^#{1,6}\s+/gm, "")
        .replace(/!\[([^\]]*)\]\(([^)]+)\)/g, "$1 ($2)")
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1 ($2)")
        .replace(/`([^`\n]+)`/g, "$1")
        .replace(/\*\*([^*\n]+)\*\*/g, "$1")
        .replace(/__([^_\n]+)__/g, "$1")
        .replace(/(^|\s)\*([^*\n]+)\*(?=\s|[.,!?;:]|$)/g, "$1$2")
        .replace(/^\s*[-*_]{3,}\s*$/gm, "");
    })
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function exportActiveChatToText() {
  const data = collectActiveChatExportData();
  if (!data) return;

  const lines = [
    data.safeTitle,
    "=".repeat(Math.min(Math.max(data.safeTitle.length, 16), 72)),
    `${tr("export.portal_label")} Ilkor AI`,
    `${tr("export.date_label")} ${data.humanDate}`,
    "",
  ];

  data.exportMessages.forEach((msg) => {
    if (msg.role === "user") {
      lines.push(`[ ${tr("export.user_heading")} ]`, "");
      const attNames = extractExportAttachmentNames(msg).join(", ");
      if (attNames) lines.push(`${tr("export.attachments_label")} ${attNames}`, "");
      lines.push(stripMarkdownForPlainText(msg.content), "", "-".repeat(48), "");
    } else {
      const { modelLabel } = resolveExportModelInfo(msg);
      lines.push(`[ ${tr("export.assistant_heading")} — ${modelLabel} ]`, "");
      lines.push(stripMarkdownForPlainText(msg.content), "", "-".repeat(48), "");
    }
  });

  const txtContent = lines.join("\n").trim() + "\n";
  const filename = `${data.slug}-${data.dateStamp}.txt`;
  const blob = new Blob([txtContent], { type: "text/plain;charset=utf-8" });
  triggerBlobDownload(blob, filename);
  showToast(tr("export.done_toast", { filename }));
}

function exportActiveChatToJson() {
  const data = collectActiveChatExportData();
  if (!data) return;

  const payload = {
    portal: "Ilkor AI",
    title: data.safeTitle,
    exported_at: data.now.toISOString(),
    is_incognito: data.isIncognito,
    messages: data.exportMessages.map((msg) => {
      const attNames = extractExportAttachmentNames(msg);
      const item = {
        role: msg.role,
        content: sanitizeTextForMarkdownExport(msg.content),
        created_at: msg.createdAt || msg.created_at || null,
      };
      if (attNames.length > 0) {
        item.attachments = attNames;
      }
      if (msg.role === "assistant") {
        const { modelId, modelLabel } = resolveExportModelInfo(msg);
        item.model = modelId;
        item.model_name = modelLabel;
      }
      return item;
    }),
  };

  const jsonContent = JSON.stringify(payload, null, 2) + "\n";
  const filename = `${data.slug}-${data.dateStamp}.json`;
  const blob = new Blob([jsonContent], { type: "application/json;charset=utf-8" });
  triggerBlobDownload(blob, filename);
  showToast(tr("export.done_toast", { filename }));
}

function exportActiveChatToHtml() {
  const data = collectActiveChatExportData();
  if (!data) return;

  const langAttr = escapeHtml(currentLang() || "en");
  const docTitle = escapeHtml(data.safeTitle);
  const metaPortal = escapeHtml(`${tr("export.portal_label")} Ilkor AI`);
  const metaDate = escapeHtml(`${tr("export.date_label")} ${data.humanDate}`);

  const sectionsHtml = data.exportMessages
    .map((msg) => {
      const isUser = msg.role === "user";
      const headingText = isUser
        ? tr("export.user_heading")
        : `${tr("export.assistant_heading")} (${resolveExportModelInfo(msg).modelLabel})`;
      const attNames = extractExportAttachmentNames(msg);
      const attHtml =
        attNames.length > 0
          ? `<div class="msg-attachments">${escapeHtml(tr("export.attachments_label"))} ${attNames
              .map((n) => `<code>${escapeHtml(n)}</code>`)
              .join(", ")}</div>`
          : "";
      const cleanBody = sanitizeTextForMarkdownExport(msg.content);
      const bodyHtml = isUser
        ? `<div class="msg-body user-text">${escapeHtml(cleanBody).replace(/\n/g, "<br>")}</div>`
        : `<div class="msg-body markdown-body">${renderMarkdown(cleanBody)}</div>`;
      const roleClass = isUser ? "role-user" : "role-assistant";
      return `
      <article class="msg ${roleClass}">
        <header class="msg-header">${escapeHtml(headingText)}</header>
        ${attHtml}
        ${bodyHtml}
      </article>`;
    })
    .join("\n");

  const htmlDoc = `<!DOCTYPE html>
<html lang="${langAttr}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>${docTitle} — Ilkor AI</title>
<style>
  :root {
    color-scheme: light;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 40px 20px 64px;
    background: #faf9f6;
    color: #1a1917;
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    line-height: 1.68;
    font-size: 15.5px;
  }
  .doc {
    max-width: 780px;
    margin: 0 auto;
  }
  .doc-header {
    padding-bottom: 20px;
    margin-bottom: 28px;
    border-bottom: 1px solid #e5e2da;
  }
  .doc-title {
    margin: 0 0 10px;
    font-size: 1.75rem;
    line-height: 1.25;
    letter-spacing: -0.02em;
    color: #141311;
  }
  .doc-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    font-size: 0.85rem;
    color: #6b675f;
  }
  .msg {
    padding: 18px 20px;
    margin-bottom: 18px;
    border-radius: 14px;
    background: #ffffff;
    border: 1px solid #eae7df;
  }
  .msg.role-user {
    background: #f3f1ec;
  }
  .msg-header {
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #4f46e5;
    margin-bottom: 8px;
  }
  .msg.role-user .msg-header {
    color: #57544e;
  }
  .msg-attachments {
    font-size: 0.84rem;
    color: #57544e;
    margin-bottom: 10px;
  }
  .msg-body > :first-child { margin-top: 0; }
  .msg-body > :last-child { margin-bottom: 0; }
  h1, h2, h3, h4 {
    line-height: 1.3;
    margin: 1.2em 0 0.5em;
    color: #141311;
  }
  p, ul, ol { margin: 0.6em 0; }
  ul, ol { padding-left: 1.45em; }
  code {
    font-family: "JetBrains Mono", Consolas, "Courier New", monospace;
    font-size: 0.88em;
    background: #f1efe9;
    padding: 2px 6px;
    border-radius: 5px;
    color: #3730a3;
  }
  pre {
    background: #f4f3ee;
    border: 1px solid #e5e2da;
    border-radius: 10px;
    padding: 14px 16px;
    overflow-x: auto;
    line-height: 1.52;
    margin: 1em 0;
  }
  pre code {
    background: transparent;
    padding: 0;
    color: #1e293b;
    font-size: 0.86rem;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 1em 0;
    font-size: 0.92rem;
  }
  th, td {
    border: 1px solid #e5e2da;
    padding: 8px 11px;
    text-align: left;
  }
  th {
    background: #f3f1ec;
    font-weight: 600;
  }
  blockquote {
    margin: 1em 0;
    padding: 4px 14px;
    border-left: 3px solid #4f46e5;
    color: #57544e;
    background: #faf9f6;
  }
  a { color: #4f46e5; }
  @media print {
    body { background: #ffffff; padding: 0; }
    .msg { break-inside: avoid; border-color: #d4d4d8; }
  }
</style>
</head>
<body>
<main class="doc">
  <header class="doc-header">
    <h1 class="doc-title">${docTitle}</h1>
    <div class="doc-meta">
      <span>${metaPortal}</span>
      <span>${metaDate}</span>
    </div>
  </header>
  ${sectionsHtml}
</main>
</body>
</html>
`;

  const filename = `${data.slug}-${data.dateStamp}.html`;
  const blob = new Blob([htmlDoc], { type: "text/html;charset=utf-8" });
  triggerBlobDownload(blob, filename);
  showToast(tr("export.done_toast", { filename }));
}

async function exportActiveChatToDocx() {
  if (state.isExportingDocx) return;
  const data = collectActiveChatExportData();
  if (!data) return;

  const docxBtn = el.exportMenuItems.find((item) => item.dataset.exportFormat === "docx");
  state.isExportingDocx = true;
  if (docxBtn) docxBtn.disabled = true;

  try {
    const messagesPayload = data.exportMessages.map((msg) => {
      const isAssistant = msg.role === "assistant";
      return {
        role: msg.role,
        content: sanitizeTextForMarkdownExport(msg.content),
        model: isAssistant ? resolveExportModelInfo(msg).modelLabel : null,
        created_at: msg.createdAt || msg.created_at || null,
        attachments: extractExportAttachmentNames(msg),
      };
    });

    const response = await fetch("/api/export/docx", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: data.safeTitle,
        lang: currentLang(),
        messages: messagesPayload,
      }),
    });

    if (response.status === 401) {
      handleSessionExpired();
      showToast(tr("auth.err_relogin"));
      return;
    }

    if (!response.ok) {
      let msgText = tr("export.docx_error");
      try {
        const err = await response.json();
        if (err && err.error_code === "export_empty") {
          msgText = tr("export.empty_toast");
        } else if (err && (err.error || err.detail)) {
          msgText = String(err.error || err.detail);
        }
      } catch {
        // Ignore non-JSON error responses
      }
      showToast(msgText);
      return;
    }

    const blob = await response.blob();
    const filename = `${data.slug}-${data.dateStamp}.docx`;
    triggerBlobDownload(blob, filename);
    showToast(tr("export.done_toast", { filename }));
  } catch {
    showToast(tr("export.docx_error"));
  } finally {
    state.isExportingDocx = false;
    if (docxBtn) docxBtn.disabled = false;
  }
}

function handleExportFormat(format) {
  if (format === "md") {
    exportActiveChatToMarkdown();
  } else if (format === "docx") {
    exportActiveChatToDocx();
  } else if (format === "html") {
    exportActiveChatToHtml();
  } else if (format === "txt") {
    exportActiveChatToText();
  } else if (format === "json") {
    exportActiveChatToJson();
  }
}

