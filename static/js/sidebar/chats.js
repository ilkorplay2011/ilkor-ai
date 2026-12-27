/* Ilkor AI — Вложения, режим инкогнито и CRUD чатов/папок. */
/* Ilkor AI — Вложения, чаты, папки, поиск, сайдбар, выбор моделей, шаринг (/s/<share_id>) и отрисовка активного чата. */
"use strict";


// ==========================================================================
// 5. ПРИКРЕПЛЕНИЕ ФАЙЛОВ, ЧАТЫ, ЗАКРЕПЛЕНИЕ И РЕЖИМ ИНКОГНИТО
// ==========================================================================
const DOCX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const XLSX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const PPTX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.presentationml.presentation";
const ALLOWED_UPLOAD_EXTENSIONS = new Set([
  ".py",
  ".txt",
  ".md",
  ".json",
  ".csv",
  ".pdf",
  ".docx",
  ".xlsx",
  ".pptx",
  ".zip",
  ".png",
  ".jpg",
  ".jpeg",
  ".webp",
]);

function getFileExtension(filename) {
  const match = String(filename || "")
    .toLowerCase()
    .match(/(\.[a-z0-9]+)$/);
  return match ? match[1] : "";
}

function isSupportedUploadFile(file) {
  const ext = getFileExtension(file && file.name);
  const mime = String((file && file.type) || "")
    .split(";")[0]
    .trim()
    .toLowerCase();
  return (
    ALLOWED_UPLOAD_EXTENSIONS.has(ext) ||
    mime === DOCX_MIME_TYPE ||
    mime === XLSX_MIME_TYPE ||
    mime === PPTX_MIME_TYPE ||
    mime.startsWith("image/")
  );
}

function getAttachmentMetaBadge(att) {
  const ext = String((att && att.extension) || getFileExtension(att && att.filename)).toLowerCase();
  const mime = String((att && att.mime_type) || "").toLowerCase();
  if (ext === ".docx" || mime === DOCX_MIME_TYPE) {
    return { icon: "file-text", badge: "DOCX" };
  }
  if (ext === ".xlsx" || mime === XLSX_MIME_TYPE) {
    return { icon: "file-text", badge: "XLSX" };
  }
  if (ext === ".pptx" || mime === PPTX_MIME_TYPE) {
    return { icon: "presentation", badge: "PPTX" };
  }
  if (ext === ".csv") {
    return { icon: "file-text", badge: "CSV" };
  }
  if (ext === ".pdf") {
    return { icon: "file-text", badge: "PDF" };
  }
  if (ext === ".txt" || ext === ".md") {
    return { icon: "file-text", badge: "" };
  }
  return { icon: att && att.is_image ? "image" : "paperclip", badge: "" };
}

function appendNonImageAttachmentContent(container, att) {
  const meta = getAttachmentMetaBadge(att);
  container.appendChild(createSvgIcon(meta.icon, "ui-icon-xs"));
  if (meta.badge) {
    const badgeEl = document.createElement("span");
    badgeEl.className = "attachment-type-badge";
    badgeEl.textContent = meta.badge;
    container.appendChild(badgeEl);
  }
  const nameSpan = document.createElement("span");
  nameSpan.className = "attachment-filename";
  nameSpan.textContent = att.filename;
  container.appendChild(nameSpan);
}

function renderAttachmentsBar() {
  el.attachmentsBar.innerHTML = "";
  el.attachmentsBar.classList.toggle("hidden", state.pendingAttachments.length === 0);

  state.pendingAttachments.forEach((att, idx) => {
    const chip = document.createElement("div");
    chip.className = "attachment-chip";

    if (att.is_image && att.image_base64) {
      const thumb = document.createElement("img");
      thumb.className = "attachment-thumb";
      thumb.src = `data:${att.mime_type || "image/png"};base64,${att.image_base64}`;
      thumb.alt = att.filename || tr("chat.image_alt");
      chip.appendChild(thumb);
      const nameSpan = document.createElement("span");
      nameSpan.className = "attachment-filename";
      nameSpan.textContent = att.filename;
      chip.appendChild(nameSpan);
    } else {
      appendNonImageAttachmentContent(chip, att);
    }

    const metaSpan = document.createElement("span");
    metaSpan.className = "attachment-meta";
    if (att.is_image) {
      const kb = Math.max(1, Math.round((Number(att.size_bytes) || 0) / 1024));
      metaSpan.textContent = `(${kb} ${tr("chat.kb_unit")})`;
    } else {
      const zipInfo =
        att.files_inside && att.files_inside.length > 0
          ? tr("chat.files_count", { count: att.files_inside.length })
          : "";
      const charK = Math.max(1, Math.round((Number(att.char_count) || 0) / 1000));
      metaSpan.textContent = `(${charK}k ${tr("chat.chars_unit")}${zipInfo})`;
    }

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "attachment-remove-btn";
    removeBtn.title = tr("chat.remove_file");
    removeBtn.setAttribute("aria-label", tr("chat.remove_file"));
    removeBtn.appendChild(createSvgIcon("x", "ui-icon-xs"));
    removeBtn.addEventListener("click", () => {
      state.pendingAttachments.splice(idx, 1);
      renderAttachmentsBar();
    });

    chip.appendChild(metaSpan);
    chip.appendChild(removeBtn);
    el.attachmentsBar.appendChild(chip);
  });
}

async function handleFilesSelected(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  if (!userCanUploadFiles()) {
    el.fileUploadInput.value = "";
    showToast(tr("chat.files_disabled"));
    return;
  }

  const unsupported = files.find((file) => !isSupportedUploadFile(file));
  if (unsupported) {
    el.fileUploadInput.value = "";
    showToast(tr("chat.files_unsupported_format", { name: unsupported.name }));
    return;
  }

  el.attachFileBtn.disabled = true;
  setButtonIconText(
    el.attachFileBtn,
    "loader-2",
    tr("composer.attach_uploading"),
    "ui-icon-xs ui-icon-spin"
  );
  try {
    for (const file of files) {
      const formData = new FormData();
      formData.append("file", file);
      const extracted = await apiJson("/api/files/extract", {
        method: "POST",
        body: formData,
      });
      state.pendingAttachments.push(extracted);
    }
    renderAttachmentsBar();
    showToast(tr("chat.files_ready", { files: files.map((f) => f.name).join(", ") }));
  } catch (err) {
    showToast(err.message || tr("chat.files_read_err"));
  } finally {
    renderAttachmentsBar();
    el.attachFileBtn.disabled = false;
    setButtonIconText(el.attachFileBtn, "paperclip", tr("composer.attach_btn"), "ui-icon-xs");
    el.fileUploadInput.value = "";
  }
}

function sortChatsList(chatsList) {
  const mode = state.chatSort || "updated";
  return chatsList.sort((a, b) => {
    const pinDiff = (b.is_pinned ? 1 : 0) - (a.is_pinned ? 1 : 0);
    if (pinDiff !== 0) return pinDiff;
    if (mode === "alpha") {
      const cmp = formatChatTitle(a.title).localeCompare(
        formatChatTitle(b.title),
        undefined,
        { sensitivity: "base" }
      );
      if (cmp !== 0) return cmp;
    } else if (mode === "created") {
      const cmp = String(b.created_at || "").localeCompare(String(a.created_at || ""));
      if (cmp !== 0) return cmp;
    }
    return String(b.updated_at || "").localeCompare(String(a.updated_at || ""));
  });
}

function sortChatsInState() {
  sortChatsList(state.chats);
}

function buildChatsFingerprint(chatsList) {
  return (Array.isArray(chatsList) ? chatsList : [])
    .map(
      (c) =>
        `${c.id}|${c.title || ""}|${c.is_pinned ? 1 : 0}|${c.folder_id || ""}|${c.created_at || ""}|${c.updated_at || ""}|${c.message_count || 0}`
    )
    .join("\n");
}

function buildFoldersFingerprint(foldersList) {
  return (Array.isArray(foldersList) ? foldersList : [])
    .map(
      (f) =>
        `${f.id}|${f.name || ""}|${f.color || ""}|${f.system_prompt || ""}|${f.sort_order || 0}|${f.updated_at || ""}`
    )
    .join("\n");
}

function renderIncognitoUI() {
  if (el.incognitoBanner) {
    el.incognitoBanner.classList.toggle("hidden", !state.isIncognito);
  }
  if (el.incognitoChatBtn) {
    el.incognitoChatBtn.classList.toggle("active", state.isIncognito);
    el.incognitoChatBtn.setAttribute("aria-pressed", String(state.isIncognito));
  }
}

function enterIncognitoMode() {
  state.loadChatToken += 1;
  if (state.isStreaming) stopGeneration();
  stopSpeech();
  clearTtsAudioCache();
  state.isIncognito = true;
  state.incognitoMessages = [];
  renderIncognitoUI();
  renderSidebar();
  renderActiveChat();
  closeMobileSidebar();
  if (el.chatInput) el.chatInput.focus();
}

async function exitIncognitoMode() {
  if (state.isStreaming) stopGeneration();
  stopSpeech();
  clearTtsAudioCache();
  state.isIncognito = false;
  state.incognitoMessages = [];
  renderIncognitoUI();
  if (state.activeChatId && state.chats.some((c) => c.id === state.activeChatId)) {
    await loadChat(state.activeChatId);
  } else if (state.chats.length > 0) {
    await loadChat(state.chats[0].id);
  } else {
    await createNewChat(true);
  }
}

async function fetchChatsList() {
  const data = await apiJson("/api/chats");
  state.chats = Array.isArray(data.chats) ? data.chats : [];
  sortChatsInState();
}

async function fetchFoldersList() {
  const data = await apiJson("/api/folders");
  state.folders = Array.isArray(data.folders) ? data.folders : [];
}

function syncModelSelectorFromChat(chat) {
  if (!chat || !Array.isArray(chat.messages) || chat.messages.length === 0) return;
  for (let i = chat.messages.length - 1; i >= 0; i -= 1) {
    const m = chat.messages[i];
    if (!m || m.role !== "assistant") continue;
    const meta = m.modelMeta || m.model_meta;
    if (!meta || !meta.model) continue;
    const canonical = normalizeModelId(meta.model);
    if (isSecondaryModelId(canonical)) {
      state.mode = "manual";
      state.manualModel = canonical;
      saveSettings();
      renderThinkingToggle();
      renderModelPicker();
    }
    break;
  }
}

async function loadChat(chatId) {
  state.isIncognito = false;
  state.incognitoMessages = [];
  renderIncognitoUI();
  state.loadChatToken += 1;
  const loadToken = state.loadChatToken;
  const chat = await apiJson(`/api/chats/${encodeURIComponent(chatId)}`);
  if (loadToken !== state.loadChatToken || state.isIncognito || !state.user) return;
  state.activeChat = chat;
  state.activeChatId = chat.id;
  saveSettings();
  syncModelSelectorFromChat(chat);
  renderSidebar();
  renderActiveChat();
}

async function createNewChat(shouldRender = true, folderId = null) {
  if (state.isStreaming) stopGeneration();
  stopSpeech();
  clearTtsAudioCache();
  state.isIncognito = false;
  state.incognitoMessages = [];
  renderIncognitoUI();
  try {
    const reqBody = { title: tr("chat.new") };
    if (folderId) {
      reqBody.folder_id = folderId;
      if (state.collapsedSections.folders[folderId]) {
        state.collapsedSections.folders[folderId] = false;
        saveSidebarPrefs();
      }
    }
    const created = await apiJson("/api/chats", {
      method: "POST",
      body: JSON.stringify(reqBody),
    });
    state.chats.push({
      id: created.id,
      title: created.title,
      is_pinned: Boolean(created.is_pinned),
      folder_id: created.folder_id || null,
      created_at: created.created_at,
      updated_at: created.updated_at,
      message_count: 0,
    });
    sortChatsInState();
    state.activeChat = created;
    state.activeChatId = created.id;
    saveSettings();

    if (shouldRender) {
      renderSidebar();
      renderActiveChat();
      closeMobileSidebar();
      el.chatInput.focus();
    }
    return created;
  } catch (err) {
    showToast(err.message || tr("chat.err_create"));
    return null;
  }
}

async function switchChat(chatId) {
  if (!state.isIncognito && chatId === state.activeChatId && state.activeChat) {
    closeMobileSidebar();
    return;
  }
  if (state.isStreaming) stopGeneration();
  stopSpeech();
  clearTtsAudioCache();
  try {
    await loadChat(chatId);
    closeMobileSidebar();
  } catch (err) {
    showToast(err.message || tr("chat.err_open"));
  }
}

async function togglePinChat(chatId) {
  try {
    const updated = await apiJson(`/api/chats/${encodeURIComponent(chatId)}/pin`, {
      method: "POST",
    });
    const summary = state.chats.find((c) => c.id === chatId);
    if (summary) {
      summary.is_pinned = Boolean(updated.is_pinned);
    }
    if (state.activeChat && state.activeChat.id === chatId) {
      state.activeChat.is_pinned = Boolean(updated.is_pinned);
    }
    sortChatsInState();
    if (state.chatSearchQuery && Array.isArray(state.chatSearchResults)) {
      const sr = state.chatSearchResults.find((c) => c.id === chatId);
      if (sr) sr.is_pinned = Boolean(updated.is_pinned);
    }
    renderSidebar();
    showToast(updated.is_pinned ? tr("chat.pinned_toast") : tr("chat.unpinned_toast"));
  } catch (err) {
    showToast(err.message || tr("chat.err_pin"));
  }
}

async function moveChatToFolder(chatId, targetFolderId) {
  const cleanTarget = targetFolderId ? String(targetFolderId) : null;
  try {
    const updated = await apiJson(`/api/chats/${encodeURIComponent(chatId)}`, {
      method: "PATCH",
      body: JSON.stringify({ folder_id: cleanTarget }),
    });
    const summary = state.chats.find((c) => c.id === chatId);
    if (summary) {
      summary.folder_id = updated.folder_id || null;
    }
    if (state.activeChat && state.activeChat.id === chatId) {
      state.activeChat.folder_id = updated.folder_id || null;
    }
    if (state.chatSearchQuery && Array.isArray(state.chatSearchResults)) {
      const sr = state.chatSearchResults.find((c) => c.id === chatId);
      if (sr) sr.folder_id = updated.folder_id || null;
    }
    if (cleanTarget && state.collapsedSections.folders[cleanTarget]) {
      state.collapsedSections.folders[cleanTarget] = false;
      saveSidebarPrefs();
    }
    sortChatsInState();
    renderSidebar();
    if (cleanTarget) {
      const folderObj = state.folders.find((f) => f.id === cleanTarget);
      showToast(
        tr("chat.moved_folder_toast", { folder: (folderObj && folderObj.name) || "" })
      );
    } else {
      showToast(tr("chat.removed_folder_toast"));
    }
  } catch (err) {
    showToast(err.message || tr("chat.err_move"));
  }
}

async function renameChat(chatId, newTitle) {
  const clean = (newTitle || "").trim();
  if (!clean) return;
  try {
    const updated = await apiJson(`/api/chats/${encodeURIComponent(chatId)}`, {
      method: "PATCH",
      body: JSON.stringify({ title: clean }),
    });
    const summary = state.chats.find((c) => c.id === chatId);
    if (summary) {
      summary.title = updated.title;
      summary.updated_at = updated.updated_at;
    }
    if (state.activeChat && state.activeChat.id === chatId) {
      state.activeChat.title = updated.title;
      if (!state.isIncognito) {
        el.activeChatTitle.textContent = formatChatTitle(updated.title);
      }
    }
    sortChatsInState();
    if (state.chatSearchQuery) {
      runChatSearch(state.chatSearchQuery);
    } else {
      renderSidebar();
    }
  } catch (err) {
    showToast(err.message || tr("chat.err_rename"));
    renderSidebar();
  }
}

async function deleteChat(chatId) {
  if (state.isStreaming && chatId === state.activeChatId && !state.isIncognito) {
    stopGeneration();
  }
  stopSpeech();
  clearTtsAudioCache();
  try {
    await apiJson(`/api/chats/${encodeURIComponent(chatId)}`, {
      method: "DELETE",
    });
    state.chats = state.chats.filter((c) => c.id !== chatId);
    if (Array.isArray(state.chatSearchResults)) {
      state.chatSearchResults = state.chatSearchResults.filter((c) => c.id !== chatId);
    }
    if (state.isIncognito) {
      renderSidebar();
      return;
    }
    if (state.chats.length === 0) {
      await createNewChat(true);
    } else if (state.activeChatId === chatId) {
      await loadChat(state.chats[0].id);
    } else {
      renderSidebar();
    }
  } catch (err) {
    showToast(err.message || tr("chat.err_delete"));
  }
}

async function initializeChats() {
  try {
    await Promise.all([fetchFoldersList(), fetchChatsList()]);
    if (state.chats.length === 0) {
      await createNewChat(true);
      return;
    }
    const preferred =
      state.activeChatId && state.chats.some((c) => c.id === state.activeChatId)
        ? state.activeChatId
        : state.chats[0].id;
    await loadChat(preferred);
  } catch {
    showToast(tr("chat.err_load"));
  }
}

function parseCustomDomains(raw) {
  return (raw || "")
    .split(/[,;\s]+/)
    .map((s) => s.trim().replace(/^site:\s*/i, "").trim())
    .filter(Boolean);
}


