/* Ilkor AI — Вложения, чаты, папки, поиск, сайдбар, выбор моделей, шаринг (/s/<share_id>) и отрисовка активного чата. */
"use strict";


// ==========================================================================
// 5. ПРИКРЕПЛЕНИЕ ФАЙЛОВ, ЧАТЫ, ЗАКРЕПЛЕНИЕ И РЕЖИМ ИНКОГНИТО
// ==========================================================================
const DOCX_MIME_TYPE =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const ALLOWED_UPLOAD_EXTENSIONS = new Set([
  ".py",
  ".txt",
  ".md",
  ".json",
  ".pdf",
  ".docx",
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
    mime.startsWith("image/")
  );
}

function getAttachmentMetaBadge(att) {
  const ext = String((att && att.extension) || getFileExtension(att && att.filename)).toLowerCase();
  const mime = String((att && att.mime_type) || "").toLowerCase();
  if (ext === ".docx" || mime === DOCX_MIME_TYPE) {
    return { icon: "file-text", badge: "DOCX" };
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


// ==========================================================================
// 7. ОТРИСОВКА САЙДБАРА (PIN/ГРУППЫ), МОДЕЛЬ-ПИКЕР И СООБЩЕНИЯ
// ==========================================================================
function startInlineRename(itemEl, titleSpan, chat) {
  const input = document.createElement("input");
  input.type = "text";
  input.className = "chat-rename-input";
  input.value = formatChatTitle(chat.title);
  input.maxLength = 100;

  let finished = false;
  function finish(save) {
    if (finished) return;
    finished = true;
    const nextTitle = input.value.trim();
    if (save && nextTitle && nextTitle !== chat.title) {
      renameChat(chat.id, nextTitle);
    } else {
      renderSidebar();
    }
  }

  input.addEventListener("click", (e) => e.stopPropagation());
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      finish(true);
    } else if (e.key === "Escape") {
      e.preventDefault();
      finish(false);
    }
  });
  input.addEventListener("blur", () => finish(true));

  titleSpan.replaceWith(input);
  input.focus();
  input.select();
}

function appendHighlightedText(container, text, query) {
  container.textContent = "";
  const str = String(text || "");
  const q = String(query || "").trim();
  if (!q || !str) {
    container.textContent = str;
    return;
  }

  const lowerStr = str.toLowerCase();
  const lowerQ = q.toLowerCase();
  const qLen = lowerQ.length;
  let cursor = 0;
  let idx = lowerStr.indexOf(lowerQ, cursor);
  if (idx === -1) {
    container.textContent = str;
    return;
  }

  while (idx !== -1) {
    if (idx > cursor) {
      container.appendChild(document.createTextNode(str.slice(cursor, idx)));
    }
    const mark = document.createElement("mark");
    mark.className = "chat-search-mark";
    mark.textContent = str.slice(idx, idx + qLen);
    container.appendChild(mark);
    cursor = idx + qLen;
    idx = lowerStr.indexOf(lowerQ, cursor);
  }
  if (cursor < str.length) {
    container.appendChild(document.createTextNode(str.slice(cursor)));
  }
}

function clearChatSearch({ focus = false } = {}) {
  clearTimeout(state.chatSearchTimer);
  state.chatSearchTimer = null;
  state.chatSearchSeq += 1;
  state.chatSearchQuery = "";
  state.chatSearchResults = null;
  if (el.chatSearchInput) {
    el.chatSearchInput.value = "";
    if (focus) {
      el.chatSearchInput.focus();
    }
  }
  if (el.chatSearchClear) {
    el.chatSearchClear.classList.add("hidden");
  }
  renderSidebar();
}

async function runChatSearch(rawQuery) {
  const cleanQ = String(rawQuery || "").trim();
  if (!cleanQ) {
    clearChatSearch();
    return;
  }
  const seq = ++state.chatSearchSeq;
  state.chatSearchQuery = cleanQ;
  try {
    const data = await apiJson(`/api/chats/search?q=${encodeURIComponent(cleanQ)}`);
    if (seq !== state.chatSearchSeq || state.chatSearchQuery !== cleanQ) return;
    state.chatSearchResults = Array.isArray(data.chats) ? data.chats : [];
    renderSidebar();
  } catch {
    if (seq !== state.chatSearchSeq) return;
  }
}

function handleChatSearchInput() {
  if (!el.chatSearchInput) return;
  const raw = el.chatSearchInput.value;
  const trimmed = raw.trim();
  if (el.chatSearchClear) {
    el.chatSearchClear.classList.toggle("hidden", raw.length === 0);
  }
  clearTimeout(state.chatSearchTimer);
  state.chatSearchTimer = null;
  if (!trimmed) {
    state.chatSearchSeq += 1;
    state.chatSearchQuery = "";
    state.chatSearchResults = null;
    renderSidebar();
    return;
  }
  state.chatSearchQuery = trimmed;
  state.chatSearchTimer = setTimeout(() => {
    runChatSearch(trimmed);
  }, 250);
}

function closeChatContextMenu() {
  state.openChatMenuId = null;
  if (el.chatContextMenu) {
    el.chatContextMenu.classList.add("hidden");
    el.chatContextMenu.setAttribute("aria-hidden", "true");
    el.chatContextMenu.innerHTML = "";
  }
  if (el.chatList) {
    el.chatList.querySelectorAll(".chat-item.menu-open").forEach((node) => {
      node.classList.remove("menu-open");
    });
  }
}

function createContextMenuItem(label, iconName, onClick, { danger = false, checked = false, dotColor = "" } = {}) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.role = "menuitem";
  btn.className = `chat-context-item${danger ? " danger" : ""}`;

  if (dotColor) {
    const dot = document.createElement("span");
    dot.className = `folder-color-dot folder-color-${dotColor}`;
    dot.setAttribute("aria-hidden", "true");
    btn.appendChild(dot);
  } else if (iconName) {
    btn.appendChild(createSvgIcon(iconName, "ui-icon-xs"));
  }

  const span = document.createElement("span");
  span.className = "chat-context-item-label";
  span.textContent = label;
  btn.appendChild(span);

  if (checked) {
    const checkSpan = document.createElement("span");
    checkSpan.className = "chat-context-check";
    checkSpan.appendChild(createSvgIcon("check", "ui-icon-xs"));
    btn.appendChild(checkSpan);
  }

  btn.addEventListener("click", (event) => {
    event.stopPropagation();
    closeChatContextMenu();
    onClick();
  });
  return btn;
}

function openChatContextMenu(chat, anchorBtn, itemEl, titleSpan) {
  if (!el.chatContextMenu || !anchorBtn) return;
  if (state.openChatMenuId === chat.id) {
    closeChatContextMenu();
    return;
  }

  closeModelPicker();
  closeExportMenu();
  closeChatContextMenu();

  state.openChatMenuId = chat.id;
  itemEl.classList.add("menu-open");

  const menu = el.chatContextMenu;
  menu.innerHTML = "";

  menu.appendChild(
    createContextMenuItem(
      chat.is_pinned ? tr("chat.unpin") : tr("chat.pin"),
      "pin",
      () => togglePinChat(chat.id)
    )
  );
  menu.appendChild(
    createContextMenuItem(tr("chat.rename"), "pencil", () => {
      startInlineRename(itemEl, titleSpan, chat);
    })
  );

  const div1 = document.createElement("div");
  div1.className = "chat-context-divider";
  menu.appendChild(div1);

  const moveLabel = document.createElement("div");
  moveLabel.className = "chat-context-section-label";
  moveLabel.textContent = tr("chat.move_to_folder");
  menu.appendChild(moveLabel);

  menu.appendChild(
    createContextMenuItem(
      tr("sidebar.no_folder"),
      "inbox",
      () => {
        if (chat.folder_id) {
          moveChatToFolder(chat.id, null);
        }
      },
      { checked: !chat.folder_id }
    )
  );

  state.folders.forEach((folder) => {
    const safeColor = FOLDER_COLORS.includes(folder.color) ? folder.color : "indigo";
    menu.appendChild(
      createContextMenuItem(
        folder.name,
        null,
        () => {
          if (chat.folder_id !== folder.id) {
            moveChatToFolder(chat.id, folder.id);
          }
        },
        { dotColor: safeColor, checked: chat.folder_id === folder.id }
      )
    );
  });

  const div2 = document.createElement("div");
  div2.className = "chat-context-divider";
  menu.appendChild(div2);

  menu.appendChild(
    createContextMenuItem(
      tr("chat.delete"),
      "trash",
      () => deleteChat(chat.id),
      { danger: true }
    )
  );

  menu.classList.remove("hidden");
  menu.setAttribute("aria-hidden", "false");

  const rect = anchorBtn.getBoundingClientRect();
  const menuWidth = menu.offsetWidth || 224;
  const menuHeight = menu.offsetHeight || 220;
  let left = Math.min(rect.right + 6, window.innerWidth - menuWidth - 10);
  if (left + menuWidth > window.innerWidth - 10) {
    left = Math.max(10, rect.left - menuWidth - 6);
  }
  let top = rect.bottom + 4;
  if (top + menuHeight > window.innerHeight - 10) {
    top = Math.max(10, window.innerHeight - menuHeight - 10);
  }
  menu.style.left = `${Math.round(Math.max(10, left))}px`;
  menu.style.top = `${Math.round(top)}px`;
}

function setSelectedFolderColor(color) {
  const clean = FOLDER_COLORS.includes(color) ? color : "indigo";
  state.selectedFolderColor = clean;
  if (Array.isArray(el.folderColorButtons)) {
    el.folderColorButtons.forEach((btn) => {
      const active = btn.dataset.folderColor === clean;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
  }
}

function openFolderModal(folder = null) {
  if (!el.folderModal) return;
  closeChatContextMenu();
  closeModelPicker();
  closeExportMenu();

  state.editingFolderId = folder ? folder.id : null;
  if (el.folderModalTitle) {
    el.folderModalTitle.textContent = folder
      ? tr("folder.modal_edit_title")
      : tr("folder.modal_create_title");
  }
  if (el.folderNameInput) {
    el.folderNameInput.value = folder ? folder.name || "" : "";
  }
  if (el.folderPromptInput) {
    el.folderPromptInput.value = folder ? folder.system_prompt || "" : "";
  }
  setSelectedFolderColor(folder ? folder.color : "indigo");
  if (el.folderDeleteBtn) {
    el.folderDeleteBtn.classList.toggle("hidden", !folder);
  }

  el.folderModal.classList.remove("hidden");
  if (el.folderNameInput) {
    window.setTimeout(() => {
      el.folderNameInput.focus();
      el.folderNameInput.select();
    }, 20);
  }
}

function closeFolderModal() {
  if (!el.folderModal) return;
  el.folderModal.classList.add("hidden");
  state.editingFolderId = null;
}

async function handleFolderModalSubmit(event) {
  event.preventDefault();
  const rawName = el.folderNameInput ? el.folderNameInput.value.trim() : "";
  if (!rawName) {
    showToast(tr("folder.err_name_required"));
    if (el.folderNameInput) el.folderNameInput.focus();
    return;
  }
  const rawPrompt = el.folderPromptInput ? el.folderPromptInput.value.trim() : "";
  const color = FOLDER_COLORS.includes(state.selectedFolderColor)
    ? state.selectedFolderColor
    : "indigo";

  if (el.folderSaveBtn) el.folderSaveBtn.disabled = true;
  try {
    if (state.editingFolderId) {
      const updated = await apiJson(
        `/api/folders/${encodeURIComponent(state.editingFolderId)}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            name: rawName,
            color,
            system_prompt: rawPrompt,
          }),
        }
      );
      const idx = state.folders.findIndex((f) => f.id === updated.id);
      if (idx >= 0) {
        state.folders[idx] = updated;
      } else {
        state.folders.push(updated);
      }
      closeFolderModal();
      renderSidebar();
      showToast(tr("folder.updated_toast", { name: updated.name }));
    } else {
      const created = await apiJson("/api/folders", {
        method: "POST",
        body: JSON.stringify({
          name: rawName,
          color,
          system_prompt: rawPrompt,
        }),
      });
      state.folders.push(created);
      state.collapsedSections.folders[created.id] = false;
      saveSidebarPrefs();
      closeFolderModal();
      renderSidebar();
      showToast(tr("folder.created_toast", { name: created.name }));
    }
  } catch (err) {
    showToast((err && err.message) || tr("folder.err_save"));
  } finally {
    if (el.folderSaveBtn) el.folderSaveBtn.disabled = false;
  }
}

async function handleFolderDelete() {
  const targetId = state.editingFolderId;
  if (!targetId) return;
  const folder = state.folders.find((f) => f.id === targetId);
  const folderName = (folder && folder.name) || "";
  if (!window.confirm(tr("folder.confirm_delete", { name: folderName }))) {
    return;
  }

  if (el.folderDeleteBtn) el.folderDeleteBtn.disabled = true;
  try {
    await apiJson(`/api/folders/${encodeURIComponent(targetId)}`, {
      method: "DELETE",
    });
    state.folders = state.folders.filter((f) => f.id !== targetId);
    delete state.collapsedSections.folders[targetId];
    saveSidebarPrefs();
    state.chats.forEach((c) => {
      if (c.folder_id === targetId) c.folder_id = null;
    });
    if (state.activeChat && state.activeChat.folder_id === targetId) {
      state.activeChat.folder_id = null;
    }
    if (Array.isArray(state.chatSearchResults)) {
      state.chatSearchResults.forEach((c) => {
        if (c.folder_id === targetId) c.folder_id = null;
      });
    }
    closeFolderModal();
    sortChatsInState();
    renderSidebar();
    showToast(tr("folder.deleted_toast"));
  } catch (err) {
    showToast((err && err.message) || tr("folder.err_delete"));
  } finally {
    if (el.folderDeleteBtn) el.folderDeleteBtn.disabled = false;
  }
}

function isSectionCollapsed(kind, id = "") {
  if (kind === "general") {
    return Boolean(state.collapsedSections && state.collapsedSections.general);
  }
  return Boolean(
    state.collapsedSections &&
      state.collapsedSections.folders &&
      state.collapsedSections.folders[id]
  );
}

function toggleSectionCollapsed(kind, id = "") {
  if (kind === "general") {
    state.collapsedSections.general = !isSectionCollapsed("general");
  } else if (id) {
    state.collapsedSections.folders[id] = !isSectionCollapsed("folder", id);
  }
  saveSidebarPrefs();
  closeChatContextMenu();
  renderSidebar();
}

function createChatListItem(chat, { searchQuery = "" } = {}) {
  const isActive = !state.isIncognito && chat.id === state.activeChatId;
  const displayTitle = formatChatTitle(chat.title);
  const snippetText = searchQuery && chat.snippet ? String(chat.snippet).trim() : "";
  const item = document.createElement("div");
  item.className = `chat-item${isActive ? " active" : ""}${snippetText ? " has-snippet" : ""}${state.openChatMenuId === chat.id ? " menu-open" : ""}`;
  item.dataset.chatId = chat.id;
  item.setAttribute("role", "button");
  item.setAttribute("tabindex", "0");

  const mainCol = document.createElement("div");
  mainCol.className = "chat-item-main";

  const titleRow = document.createElement("div");
  titleRow.className = "chat-item-title-row";

  if (chat.is_pinned) {
    const pinIndicator = document.createElement("span");
    pinIndicator.className = "chat-item-pin-indicator";
    pinIndicator.title = tr("chat.pin");
    pinIndicator.appendChild(createSvgIcon("pin", "ui-icon-xs"));
    titleRow.appendChild(pinIndicator);
  }

  const titleSpan = document.createElement("span");
  titleSpan.className = "chat-item-title";
  appendHighlightedText(titleSpan, displayTitle, searchQuery);
  titleSpan.title = displayTitle;
  titleSpan.addEventListener("dblclick", (event) => {
    event.stopPropagation();
    closeChatContextMenu();
    startInlineRename(item, titleSpan, chat);
  });
  titleRow.appendChild(titleSpan);
  mainCol.appendChild(titleRow);

  if (snippetText) {
    const snippetSpan = document.createElement("span");
    snippetSpan.className = "chat-item-snippet";
    appendHighlightedText(snippetSpan, snippetText, searchQuery);
    snippetSpan.title = snippetText;
    mainCol.appendChild(snippetSpan);
  }

  const actionsDiv = document.createElement("div");
  actionsDiv.className = "chat-item-actions";

  const moreBtn = document.createElement("button");
  moreBtn.type = "button";
  moreBtn.className = "chat-action-btn chat-more-btn";
  moreBtn.title = tr("chat.more_actions");
  moreBtn.setAttribute("aria-label", tr("chat.more_actions_aria", { title: displayTitle }));
  moreBtn.setAttribute("aria-haspopup", "menu");
  moreBtn.appendChild(createSvgIcon("more-horizontal", "ui-icon-xs"));
  moreBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    openChatContextMenu(chat, moreBtn, item, titleSpan);
  });

  item.addEventListener("click", () => {
    closeChatContextMenu();
    switchChat(chat.id);
  });
  item.addEventListener("keydown", (event) => {
    if (event.target !== item) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      closeChatContextMenu();
      switchChat(chat.id);
    }
  });

  actionsDiv.appendChild(moreBtn);
  item.appendChild(mainCol);
  item.appendChild(actionsDiv);
  return item;
}

function createCollapsibleSection({
  kind,
  id = "",
  title,
  chats,
  color = "",
  hasPrompt = false,
  onNewChat = null,
  onEdit = null,
}) {
  const collapsed = isSectionCollapsed(kind, id);
  const section = document.createElement("section");
  section.className = `sidebar-section ${kind === "folder" ? "folder-section" : "general-section"}${collapsed ? " collapsed" : ""}`;
  if (id) section.dataset.folderId = id;

  const header = document.createElement("div");
  header.className = "sidebar-section-header";

  const toggleBtn = document.createElement("button");
  toggleBtn.type = "button";
  toggleBtn.className = "sidebar-section-toggle";
  toggleBtn.setAttribute("aria-expanded", String(!collapsed));
  toggleBtn.setAttribute("aria-label", tr("sidebar.section_toggle_aria", { title }));
  toggleBtn.appendChild(createSvgIcon("chevron-down", "section-chevron"));

  if (kind === "folder") {
    const safeColor = FOLDER_COLORS.includes(color) ? color : "indigo";
    const dot = document.createElement("span");
    dot.className = `folder-color-dot folder-color-${safeColor}`;
    dot.setAttribute("aria-hidden", "true");
    toggleBtn.appendChild(dot);
  }

  const titleEl = document.createElement("span");
  titleEl.className = "section-title-text";
  titleEl.textContent = title;
  titleEl.title = title;
  toggleBtn.appendChild(titleEl);

  if (hasPrompt) {
    const promptDot = document.createElement("span");
    promptDot.className = "folder-prompt-dot";
    promptDot.title = tr("folder.has_prompt_title");
    promptDot.setAttribute("aria-label", tr("folder.has_prompt_title"));
    toggleBtn.appendChild(promptDot);
  }

  const countBadge = document.createElement("span");
  countBadge.className = "section-count-badge";
  countBadge.textContent = String(chats.length);
  toggleBtn.appendChild(countBadge);

  toggleBtn.addEventListener("click", () => {
    toggleSectionCollapsed(kind, id);
  });
  header.appendChild(toggleBtn);

  if (onNewChat || onEdit) {
    const actions = document.createElement("div");
    actions.className = "section-header-actions";
    if (onNewChat) {
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "section-icon-btn";
      addBtn.title = tr("sidebar.folder_new_chat_title");
      addBtn.setAttribute("aria-label", tr("sidebar.folder_new_chat_title"));
      addBtn.appendChild(createSvgIcon("plus", "ui-icon-xs"));
      addBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        onNewChat();
      });
      actions.appendChild(addBtn);
    }
    if (onEdit) {
      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "section-icon-btn";
      editBtn.title = tr("sidebar.folder_edit_title");
      editBtn.setAttribute("aria-label", tr("sidebar.folder_edit_title"));
      editBtn.appendChild(createSvgIcon("pencil", "ui-icon-xs"));
      editBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        onEdit();
      });
      actions.appendChild(editBtn);
    }
    header.appendChild(actions);
  }

  const body = document.createElement("div");
  body.className = "sidebar-section-body";
  if (chats.length === 0 && kind === "folder") {
    const emptyEl = document.createElement("p");
    emptyEl.className = "section-empty-hint";
    emptyEl.textContent = tr("sidebar.folder_empty");
    body.appendChild(emptyEl);
  } else {
    sortChatsList([...chats]).forEach((chat) => {
      body.appendChild(createChatListItem(chat));
    });
  }

  section.appendChild(header);
  section.appendChild(body);
  return section;
}

function renderSidebar() {
  el.chatList.innerHTML = "";
  if (state.chatSearchQuery && Array.isArray(state.chatSearchResults)) {
    const searchHeader = document.createElement("div");
    searchHeader.className = "chat-group-label";
    const searchText = document.createElement("span");
    searchText.textContent = tr("sidebar.search_results");
    searchHeader.appendChild(searchText);
    el.chatList.appendChild(searchHeader);

    if (state.chatSearchResults.length === 0) {
      const emptyEl = document.createElement("p");
      emptyEl.className = "empty-hint chat-search-empty";
      emptyEl.textContent = tr("sidebar.search_empty");
      el.chatList.appendChild(emptyEl);
      return;
    }

    state.chatSearchResults.forEach((chat) => {
      el.chatList.appendChild(createChatListItem(chat, { searchQuery: state.chatSearchQuery }));
    });
    return;
  }

  const folderMap = new Map();
  const knownFolderIds = new Set();
  state.folders.forEach((folder) => {
    knownFolderIds.add(folder.id);
    folderMap.set(folder.id, []);
  });

  const generalChats = [];
  state.chats.forEach((chat) => {
    if (chat.folder_id && knownFolderIds.has(chat.folder_id)) {
      folderMap.get(chat.folder_id).push(chat);
    } else {
      generalChats.push(chat);
    }
  });

  state.folders.forEach((folder) => {
    const folderChats = folderMap.get(folder.id) || [];
    el.chatList.appendChild(
      createCollapsibleSection({
        kind: "folder",
        id: folder.id,
        title: folder.name,
        color: folder.color,
        hasPrompt: Boolean(folder.system_prompt && folder.system_prompt.trim()),
        chats: folderChats,
        onNewChat: () => createNewChat(true, folder.id),
        onEdit: () => openFolderModal(folder),
      })
    );
  });

  if (state.chats.length === 0 && state.folders.length === 0) {
    const regHeader = document.createElement("div");
    regHeader.className = "chat-group-label";
    const regText = document.createElement("span");
    regText.textContent = tr("sidebar.dialogs");
    regHeader.appendChild(regText);
    el.chatList.appendChild(regHeader);

    const hint = document.createElement("p");
    hint.className = "empty-hint";
    hint.textContent = tr("sidebar.empty_chats");
    el.chatList.appendChild(hint);
    return;
  }

  el.chatList.appendChild(
    createCollapsibleSection({
      kind: "general",
      title: tr("sidebar.dialogs"),
      chats: generalChats,
    })
  );
}

function parseModelPresentation(modelObj) {
  const id = normalizeModelId((modelObj && modelObj.id) || modelObj || "ilkor-flash");
  const isPro = id === "ilkor-pro";
  const isLite15 = id === "ilkor-1.5-flash-lite";
  const isLite10 = id === "ilkor-flash-lite";
  const isVision = id === "ilkor-vision";
  const fallbackName = isPro
    ? "Ilkor AI 1.0 Pro"
    : isLite15
      ? "Ilkor AI 1.5 Flash-Lite"
      : isLite10
        ? "Ilkor AI 1.0 Flash-Lite"
        : isVision
          ? "Ilkor Vision"
          : "Ilkor AI 1.5 Flash";
  const name = stripLeadingEmojis((modelObj && modelObj.name) || fallbackName) || fallbackName;
  const shortName = isLite10
    ? tr("model.secondary_lite_name")
    : isVision
      ? tr("model.secondary_vision_name")
      : stripLeadingEmojis((modelObj && modelObj.short_name) || name) || name;
  const requiresPro = Boolean((modelObj && modelObj.requires_pro) || isPro);
  const locked = Boolean((modelObj && modelObj.locked) || (requiresPro && !userHasProAccess()));

  const badges = isPro
    ? [{ label: "1.0 Pro", tone: "pro" }]
    : isLite15
      ? [{ label: "1.5 Lite", tone: "flash-lite" }]
      : isLite10
        ? [{ label: tr("model.secondary_lite_badge"), tone: "flash-lite-legacy" }]
        : isVision
          ? [{ label: tr("model.secondary_vision_badge"), tone: "vision" }]
          : [{ label: "1.5 Flash", tone: "flash" }];

  const iconName = isPro ? "brain" : isVision ? "eye" : isLite15 || isLite10 ? "feather" : "zap";
  const iconClass = isPro
    ? "role-pro"
    : isLite15
      ? "role-flash-lite"
      : isLite10
        ? "role-flash-lite-legacy"
        : isVision
          ? "role-vision"
          : "role-flash";
  const subtitle = getModelDescription(id);

  return {
    id,
    name,
    shortName,
    iconName,
    iconClass,
    badges,
    subtitle,
    requiresPro,
    locked,
  };
}

function closeSecondarySubmenu() {
  if (!el.modelPickerSecondary) return;
  el.modelPickerSecondary.classList.remove("open");
  const trigger = el.modelPickerSecondary.querySelector(".model-secondary-trigger");
  if (trigger) {
    trigger.setAttribute("aria-expanded", "false");
  }
}

function positionSecondarySubmenu(wrapper, flyout) {
  if (!wrapper || !flyout) return;
  flyout.classList.remove("side-left", "side-right", "is-inline");
  if (window.innerWidth <= 640) {
    flyout.classList.add("is-inline");
    return;
  }
  const anchorRect = (el.modelPickerPopover || wrapper).getBoundingClientRect();
  const neededWidth = Math.max(flyout.offsetWidth || 0, 224) + 12;
  if (anchorRect.left >= neededWidth) {
    flyout.classList.add("side-left");
  } else if (window.innerWidth - anchorRect.right >= neededWidth) {
    flyout.classList.add("side-right");
  } else {
    flyout.classList.add("is-inline");
  }
}

function openModelPicker() {
  closeExportMenu();
  closeThinkingDepthPopover();
  if (!el.modelPicker) return;
  state.modelPickerOpen = true;
  el.modelPicker.classList.add("open");
  if (el.modelPickerTrigger) {
    el.modelPickerTrigger.setAttribute("aria-expanded", "true");
  }
  if (el.modelPickerPopover) {
    el.modelPickerPopover.setAttribute("aria-hidden", "false");
  }
}

function closeModelPicker() {
  closeSecondarySubmenu();
  if (!el.modelPicker) return;
  state.modelPickerOpen = false;
  el.modelPicker.classList.remove("open");
  if (el.modelPickerTrigger) {
    el.modelPickerTrigger.setAttribute("aria-expanded", "false");
  }
  if (el.modelPickerPopover) {
    el.modelPickerPopover.setAttribute("aria-hidden", "true");
  }
}

function toggleModelPicker(event) {
  if (event) event.stopPropagation();
  if (state.modelPickerOpen) {
    closeModelPicker();
  } else {
    openModelPicker();
  }
}

function selectModelOption(mode, modelId = null) {
  if (mode === "manual") {
    const targetId = normalizeModelId(modelId);
    if (targetId === "ilkor-pro" && isProAccessBlockedForUser(state.user)) {
      closeModelPicker();
      showToast(tr("model.pro_restricted_toast"));
      openSettingsModal("subscription");
      return;
    }
    state.mode = "manual";
    state.manualModel = targetId;
    if (isFlashLiteModel(targetId)) {
      state.thinkingPrefs[targetId] = false;
      state.thinkingPrefs["ilkor-1.5-flash-lite"] = false;
    }
  } else {
    state.mode = "auto";
  }
  saveSettings();
  updateSidebarQuotaBadge();
  renderThinkingToggle();
  renderThinkingDepthControls();
  renderModelPicker();
  closeModelPicker();
}

function buildModelOptionCard(opts) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = `model-option-card${opts.active ? " active" : ""}${
    opts.locked ? " is-locked" : ""
  }${opts.comingSoon ? " is-coming-soon" : ""}`;
  btn.setAttribute("role", "option");
  btn.setAttribute("aria-selected", String(Boolean(opts.active)));
  if (opts.comingSoon) {
    btn.setAttribute("aria-disabled", "true");
  }

  if (opts.cardTitle) {
    btn.title = opts.cardTitle;
  }

  const iconBox = document.createElement("span");
  iconBox.className = `model-option-icon ${opts.iconClass}`;
  iconBox.setAttribute("aria-hidden", "true");
  iconBox.appendChild(createSvgIcon(opts.iconName || "brain", "ui-icon-sm"));

  const body = document.createElement("div");
  body.className = "model-option-body";

  const top = document.createElement("div");
  top.className = "model-option-top";

  const nameSpan = document.createElement("span");
  nameSpan.className = "model-option-name";
  nameSpan.textContent = opts.name;
  top.appendChild(nameSpan);

  (opts.badges || []).forEach((b) => {
    const badge = document.createElement("span");
    badge.className = `model-size-badge badge-tone-${b.tone}`;
    badge.textContent = b.label;
    top.appendChild(badge);
  });

  const sub = document.createElement("span");
  sub.className = "model-option-subtitle";
  sub.textContent = opts.subtitle;

  body.appendChild(top);
  body.appendChild(sub);

  const right = document.createElement("div");
  right.className = "model-option-right";

  if (opts.quotaText) {
    const quotaPill = document.createElement("span");
    quotaPill.className = `model-option-quota${opts.quotaEmpty ? " is-empty" : ""}`;
    quotaPill.textContent = opts.quotaText;
    quotaPill.title = opts.quotaEmpty
      ? tr("model.quota_exhausted_title")
      : opts.quotaTitle || tr("model.quota_remaining_title", { quota: opts.quotaText });
    right.appendChild(quotaPill);
  }

  if (opts.locked && !opts.comingSoon) {
    const lockIcon = document.createElement("span");
    lockIcon.className = "model-lock-icon";
    lockIcon.title = tr("model.lock_title");
    lockIcon.appendChild(createSvgIcon("lock", "ui-icon-xs"));
    right.appendChild(lockIcon);
  } else if (opts.showAvail) {
    const dot = document.createElement("span");
    dot.className = `model-avail-dot${opts.available ? " online" : ""}`;
    dot.title = opts.available ? tr("model.ollama_ready") : tr("model.ollama_missing");
    right.appendChild(dot);
  }

  const check = document.createElement("span");
  check.className = "model-option-check";
  if (opts.active) {
    check.appendChild(createSvgIcon("check", "ui-icon-sm"));
  }
  right.appendChild(check);

  btn.appendChild(iconBox);
  btn.appendChild(body);
  btn.appendChild(right);
  btn.addEventListener("click", opts.onSelect);
  return btn;
}

function renderModelPicker() {
  const models =
    Array.isArray(state.availableModels) && state.availableModels.length > 0
      ? state.availableModels
      : DEFAULT_MODELS;

  if (el.modelPickerTriggerIcon && el.modelPickerTriggerName && el.modelPickerTriggerBadge) {
    el.modelPickerTriggerIcon.textContent = "";
    if (state.mode === "auto") {
      el.modelPickerTriggerIcon.appendChild(createSvgIcon("sparkles", "ui-icon-sm"));
      el.modelPickerTriggerName.textContent = tr("model.auto_name");
      el.modelPickerTriggerBadge.textContent = "Auto";
      el.modelPickerTriggerBadge.className = "model-size-badge badge-tone-auto";
    } else {
      const chosenId = normalizeModelId(state.manualModel);
      const foundModel = models.find((m) => normalizeModelId(m.id) === chosenId) || {
        id: chosenId,
        description: tr("model.local_fallback"),
        available: true,
      };
      const pres = parseModelPresentation(foundModel);
      const primaryBadge = pres.badges[0] || { label: "1.5 Flash", tone: "flash" };
      el.modelPickerTriggerIcon.appendChild(createSvgIcon(pres.iconName, "ui-icon-sm"));
      el.modelPickerTriggerName.textContent = pres.name;
      el.modelPickerTriggerBadge.textContent = primaryBadge.label;
      el.modelPickerTriggerBadge.className = `model-size-badge badge-tone-${primaryBadge.tone}`;
    }
  }

  if (el.modelPickerTriggerQuota) {
    const activeKey = state.mode === "manual" ? normalizeModelId(state.manualModel) : "auto";
    const tDisp = state.user ? getEffectiveQuotaDisplay(activeKey, state.user.quota || {}) : null;
    if (el.modelPickerTrigger && tDisp && tDisp.tooltip) {
      el.modelPickerTrigger.title = tDisp.tooltip;
    }
    if (tDisp && tDisp.showTriggerBadge && tDisp.label) {
      el.modelPickerTriggerQuota.textContent = tDisp.label;
      el.modelPickerTriggerQuota.title = tDisp.tooltip || "";
      el.modelPickerTriggerQuota.classList.toggle(
        "is-empty",
        !tDisp.unlimited && Number(tDisp.remaining ?? 0) <= 0
      );
      el.modelPickerTriggerQuota.classList.remove("hidden");
    } else {
      el.modelPickerTriggerQuota.textContent = "";
      el.modelPickerTriggerQuota.title = "";
      el.modelPickerTriggerQuota.classList.add("hidden");
    }
  }

  const hasPro = userHasProAccess();
  const proBlocked = isProAccessBlockedForUser(state.user);
  const mainModels = models.filter(
    (m) => (m && m.category ? m.category !== "secondary" : !isSecondaryModelId(m && m.id))
  );
  const secondaryModels = models.filter(
    (m) => (m && m.category ? m.category === "secondary" : isSecondaryModelId(m && m.id))
  );

  if (el.modelPickerList) {
    el.modelPickerList.innerHTML = "";
    const autoPoolDisp = state.user ? getEffectiveQuotaDisplay("auto", state.user.quota || {}) : null;
    el.modelPickerList.appendChild(
      buildModelOptionCard({
        name: tr("model.auto_name"),
        iconName: "sparkles",
        iconClass: "role-auto",
        badges: [{ label: "Auto", tone: "auto" }],
        subtitle: hasPro ? tr("model.auto_desc_pro") : tr("model.auto_desc_free"),
        cardTitle: autoPoolDisp ? autoPoolDisp.tooltip : "",
        quotaText: autoPoolDisp && autoPoolDisp.showTriggerBadge ? autoPoolDisp.label : "",
        quotaEmpty: false,
        showAvail: false,
        locked: false,
        active: state.mode === "auto",
        onSelect: () => selectModelOption("auto"),
      })
    );

    mainModels.forEach((model) => {
      const pres = parseModelPresentation(model);
      const mQuota = state.user ? getModelQuota(pres.id) : model.quota || null;
      const quotaText = formatModelQuotaText(mQuota);
      const quotaEmpty = Boolean(
        mQuota && !mQuota.unlimited && Number(mQuota.remaining ?? 0) <= 0
      );
      const isLocked = pres.id === "ilkor-pro" && state.user ? proBlocked : pres.locked;
      el.modelPickerList.appendChild(
        buildModelOptionCard({
          name: pres.name,
          iconName: pres.iconName,
          iconClass: pres.iconClass,
          badges: pres.badges,
          subtitle: isLocked
            ? `${pres.subtitle}${tr("model.restricted_suffix")}`
            : pres.subtitle,
          quotaText,
          quotaEmpty,
          showAvail: true,
          locked: isLocked,
          available: Boolean(state.ollamaOnline && model.available),
          active: state.mode === "manual" && normalizeModelId(state.manualModel) === pres.id,
          onSelect: () => selectModelOption("manual", pres.id),
        })
      );
    });

    const ultraTeaser = (state.teaserModels || [])[0] || {
      name: "Ilkor AI 1.0 Ultra",
    };
    el.modelPickerList.appendChild(
      buildModelOptionCard({
        name: stripLeadingEmojis(ultraTeaser.name || "Ilkor AI 1.0 Ultra"),
        iconName: "cpu",
        iconClass: "role-ultra",
        badges: [{ label: tr("model.ultra_badge"), tone: "ultra" }],
        subtitle: tr("model.ultra_desc"),
        showAvail: false,
        locked: true,
        comingSoon: true,
        active: false,
        onSelect: () => {
          showToast(tr("model.ultra_toast"));
        },
      })
    );
  }

  if (el.modelPickerSecondary) {
    el.modelPickerSecondary.innerHTML = "";
    el.modelPickerSecondary.classList.remove("open");
    if (secondaryModels.length === 0) {
      el.modelPickerSecondary.classList.add("hidden");
    } else {
      el.modelPickerSecondary.classList.remove("hidden");
      const activeManualId = state.mode === "manual" ? normalizeModelId(state.manualModel) : "";
      const secondaryActive = secondaryModels.some((m) => normalizeModelId(m.id) === activeManualId);

      const secTrigger = document.createElement("button");
      secTrigger.type = "button";
      secTrigger.className = `model-secondary-trigger${secondaryActive ? " has-active" : ""}`;
      secTrigger.setAttribute("aria-haspopup", "menu");
      secTrigger.setAttribute("aria-expanded", "false");

      const labelSpan = document.createElement("span");
      labelSpan.className = "model-secondary-trigger-label";
      labelSpan.textContent = tr("model.secondary_trigger");

      const arrowSpan = document.createElement("span");
      arrowSpan.className = "model-secondary-arrow";
      arrowSpan.setAttribute("aria-hidden", "true");
      arrowSpan.textContent = "\u25b8";

      secTrigger.appendChild(labelSpan);
      secTrigger.appendChild(arrowSpan);

      const flyout = document.createElement("div");
      flyout.className = "model-secondary-flyout side-left";
      flyout.setAttribute("role", "menu");
      flyout.setAttribute("aria-label", tr("model.secondary_aria"));

      secondaryModels.forEach((model) => {
        const pres = parseModelPresentation(model);
        const isActive = state.mode === "manual" && activeManualId === pres.id;
        const itemBtn = document.createElement("button");
        itemBtn.type = "button";
        itemBtn.className = `model-secondary-item${isActive ? " active" : ""}`;
        itemBtn.setAttribute("role", "menuitemradio");
        itemBtn.setAttribute("aria-checked", String(isActive));

        const nameSpan = document.createElement("span");
        nameSpan.className = "model-secondary-item-name";
        nameSpan.textContent = pres.shortName;

        const primaryBadge = pres.badges[0] || { label: pres.id, tone: "flash-lite-legacy" };
        const badgeSpan = document.createElement("span");
        badgeSpan.className = `model-size-badge model-secondary-badge badge-tone-${primaryBadge.tone}`;
        badgeSpan.textContent = primaryBadge.label;

        itemBtn.appendChild(nameSpan);
        itemBtn.appendChild(badgeSpan);
        itemBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          selectModelOption("manual", pres.id);
        });
        flyout.appendChild(itemBtn);
      });

      el.modelPickerSecondary.onmouseenter = () => {
        positionSecondarySubmenu(el.modelPickerSecondary, flyout);
      };
      secTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const willOpen = !el.modelPickerSecondary.classList.contains("open");
        el.modelPickerSecondary.classList.toggle("open", willOpen);
        secTrigger.setAttribute("aria-expanded", String(willOpen));
        if (willOpen) {
          positionSecondarySubmenu(el.modelPickerSecondary, flyout);
        }
      });

      el.modelPickerSecondary.appendChild(secTrigger);
      el.modelPickerSecondary.appendChild(flyout);
    }
  }

  const hintKey = state.mode === "auto" ? "auto" : normalizeModelId(state.manualModel);
  const baseHint =
    hintKey === "auto" && !hasPro
      ? tr("model.hint_auto_free")
      : getModelHint(hintKey);
  let searchSuffix = "";
  if (state.searchMode === "web") {
    searchSuffix = tr("model.hint_search_web");
  } else if (state.searchMode === "targeted") {
    searchSuffix = tr("model.hint_search_targeted");
  }
  if (el.modeHint) {
    el.modeHint.textContent = `${baseHint}${searchSuffix}`;
  }
}

function renderThinkingToggle() {
  if (!el.thinkingToggleBtn) return;
  const info = getThinkingStateForCurrentMode();
  el.thinkingToggleBtn.disabled = !info.supported;
  el.thinkingToggleBtn.classList.toggle("active", info.enabled);
  el.thinkingToggleBtn.classList.toggle("is-unavailable", !info.supported);
  el.thinkingToggleBtn.classList.toggle("is-disabled", !info.supported);
  el.thinkingToggleBtn.setAttribute("aria-pressed", String(info.enabled));
  el.thinkingToggleBtn.title = info.title;
}

function openThinkingDepthPopover() {
  closeModelPicker();
  closeExportMenu();
  if (!el.thinkingDepthPopover || !el.thinkingDepthBtn) return;
  renderThinkingDepthControls();
  state.thinkingDepthPopoverOpen = true;
  el.thinkingDepthPopover.classList.remove("hidden");
  el.thinkingDepthBtn.setAttribute("aria-expanded", "true");
}

function closeThinkingDepthPopover() {
  state.thinkingDepthPopoverOpen = false;
  if (el.thinkingDepthPopover) {
    el.thinkingDepthPopover.classList.add("hidden");
  }
  if (el.thinkingDepthBtn) {
    el.thinkingDepthBtn.setAttribute("aria-expanded", "false");
  }
}

function toggleThinkingDepthPopover(event) {
  if (event) event.stopPropagation();
  if (state.thinkingDepthPopoverOpen) {
    closeThinkingDepthPopover();
  } else {
    openThinkingDepthPopover();
  }
}

function selectThinkingLevel(level) {
  const nextLevel = normalizeThinkingLevel(level);
  state.thinkingLevel = nextLevel;
  state.thinkingManualOffForDepth = false;
  if (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high") {
    const info = getThinkingStateForCurrentMode();
    if (info.supported) {
      if (info.modeKey === "auto" && state.thinkingPrefs.auto === false) {
        state.thinkingPrefs.auto = null;
      }
    }
  }
  saveSettings();
  renderThinkingToggle();
  renderThinkingDepthControls();
  closeThinkingDepthPopover();
}

function renderThinkingDepthControls() {
  const level = normalizeThinkingLevel(state.thinkingLevel);
  state.thinkingLevel = level;
  const info = getThinkingStateForCurrentMode();
  const locked = !info.supported;
  const isDepthActive = !locked && level !== "auto";
  const labelText = tr(`thinking_depth.label_${level}`);
  if (el.thinkingDepthBtnLabel) {
    el.thinkingDepthBtnLabel.textContent = labelText;
  }
  if (el.thinkingDepthBtn) {
    el.thinkingDepthBtn.disabled = locked;
    el.thinkingDepthBtn.classList.toggle("is-disabled", locked);
    el.thinkingDepthBtn.classList.toggle("active", isDepthActive);
    el.thinkingDepthBtn.setAttribute("aria-pressed", String(isDepthActive));
    el.thinkingDepthBtn.title = locked
      ? info.title
      : isDepthActive
        ? labelText
        : tr("thinking_depth.btn_title_auto");
  }
  if (locked && state.thinkingDepthPopoverOpen) {
    closeThinkingDepthPopover();
  }
  if (el.thinkingDepthPopover) {
    el.thinkingDepthPopover.innerHTML = "";
    const header = document.createElement("div");
    header.className = "thinking-depth-popover-header";
    header.textContent = tr("thinking_depth.popover_header");
    el.thinkingDepthPopover.appendChild(header);

    THINKING_DEPTH_OPTIONS.forEach((opt) => {
      const isSelected = opt === level;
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
        btn.appendChild(createSvgIcon("check", "ui-icon-xs thinking-depth-option-check"));
      }
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectThinkingLevel(opt);
      });
      el.thinkingDepthPopover.appendChild(btn);
    });
  }
}

function renderSearchControls() {
  const webAllowed = userCanUseWebSearch();
  const filesAllowed = userCanUploadFiles();
  const isWeb = webAllowed && state.searchMode === "web";
  const isTargeted = webAllowed && state.searchMode === "targeted";

  el.webSearchBtn.classList.toggle("active", isWeb);
  el.webSearchBtn.classList.toggle("is-disabled", !webAllowed);
  el.webSearchBtn.setAttribute("aria-pressed", String(isWeb));
  el.webSearchBtn.title = webAllowed
    ? tr("composer.web_search_title")
    : tr("chat.web_disabled");

  el.targetedSearchBtn.classList.toggle("active", isTargeted);
  el.targetedSearchBtn.classList.toggle("is-disabled", !webAllowed);
  el.targetedSearchBtn.setAttribute("aria-pressed", String(isTargeted));
  el.targetedSearchBtn.title = webAllowed
    ? tr("composer.targeted_search_title")
    : tr("chat.web_disabled");

  if (el.attachFileBtn) {
    el.attachFileBtn.classList.toggle("is-disabled", !filesAllowed);
    el.attachFileBtn.title = filesAllowed
      ? tr("composer.attach_title_short")
      : tr("chat.files_disabled");
  }

  el.targetedPanel.classList.toggle("hidden", !isTargeted);

  el.presetChips.forEach((chip) => {
    const presetId = chip.dataset.preset;
    chip.classList.toggle("active", state.selectedPresets.includes(presetId));
  });

  if (el.customDomainsInput.value !== state.customDomains) {
    el.customDomainsInput.value = state.customDomains;
  }

  renderThinkingToggle();
  renderThinkingDepthControls();
  renderModelPicker();
}


function syncShareButtonsUI() {
  if (!el.shareChatBtn) return;
  const canShare = Boolean(!state.isIncognito && state.activeChat && state.activeChatId);
  const isShared = Boolean(canShare && state.activeChat.is_shared && state.activeChat.share_id);
  el.shareChatBtn.classList.toggle("is-shared", isShared);
  el.shareChatBtn.disabled = !canShare;
  if (el.unshareChatBtn) {
    el.unshareChatBtn.classList.toggle("hidden", !isShared);
  }
}

async function shareActiveConversation() {
  if (!state.user) {
    openAuthModal(state.hasUsers ? "login" : "register");
    return;
  }
  if (state.isIncognito) {
    showToast(tr("share.incognito_unsupported"));
    return;
  }
  if (!state.activeChatId || !state.activeChat) {
    showToast(tr("share.no_chat"));
    return;
  }
  try {
    const data = await apiJson(
      `/api/conversations/${encodeURIComponent(state.activeChatId)}/share`,
      { method: "POST" }
    );
    state.activeChat.share_id = data.share_id;
    state.activeChat.is_shared = true;
    state.activeChat.shared_at = data.shared_at || null;
    const listItem = state.chats.find((c) => c.id === state.activeChatId);
    if (listItem) {
      listItem.share_id = data.share_id;
      listItem.is_shared = true;
      listItem.shared_at = data.shared_at || null;
    }
    syncShareButtonsUI();
    const fullUrl = `${window.location.origin}${data.url}`;
    try {
      await navigator.clipboard.writeText(fullUrl);
      showToast(tr("share.link_copied"));
    } catch {
      showToast(tr("share.link_copy_failed"));
    }
  } catch (err) {
    showToast((err && err.message) || tr("share.err_failed"));
  }
}

async function unshareActiveConversation() {
  if (!state.user || state.isIncognito || !state.activeChatId || !state.activeChat) {
    return;
  }
  try {
    await apiJson(
      `/api/conversations/${encodeURIComponent(state.activeChatId)}/share`,
      { method: "DELETE" }
    );
    state.activeChat.share_id = null;
    state.activeChat.is_shared = false;
    state.activeChat.shared_at = null;
    const listItem = state.chats.find((c) => c.id === state.activeChatId);
    if (listItem) {
      listItem.share_id = null;
      listItem.is_shared = false;
      listItem.shared_at = null;
    }
    syncShareButtonsUI();
    showToast(tr("share.link_revoked"));
  } catch (err) {
    showToast((err && err.message) || tr("share.err_failed"));
  }
}

function renderActiveChat() {
  renderIncognitoUI();
  syncShareButtonsUI();

  if (state.isIncognito) {
    el.activeChatTitle.textContent = tr("incognito.title");
    el.messagesList.innerHTML = "";
    const hasIncognitoMsgs = state.incognitoMessages.length > 0;
    el.welcomeScreen.classList.toggle("hidden", hasIncognitoMsgs);
    state.incognitoMessages.forEach((msg, idx) => {
      el.messagesList.appendChild(buildMessageRow(msg, false, idx));
    });
    scrollToBottom(true);
    return;
  }

  const chat = state.activeChat;
  if (!chat) {
    el.activeChatTitle.textContent = tr("chat.new");
    el.messagesList.innerHTML = "";
    el.welcomeScreen.classList.remove("hidden");
    return;
  }

  el.activeChatTitle.textContent = formatChatTitle(chat.title);
  el.messagesList.innerHTML = "";

  const messages = Array.isArray(chat.messages) ? chat.messages : [];
  const hasMessages = messages.length > 0;
  el.welcomeScreen.classList.toggle("hidden", hasMessages);

  messages.forEach((msg, idx) => {
    el.messagesList.appendChild(buildMessageRow(msg, false, idx));
  });

  scrollToBottom(true);
}

function isNearBottom() {
  const c = el.messagesContainer;
  return c.scrollHeight - c.scrollTop - c.clientHeight <= 120;
}

function scrollToBottom(force = false) {
  if (force || isNearBottom()) {
    el.messagesContainer.scrollTop = el.messagesContainer.scrollHeight;
  }
}

