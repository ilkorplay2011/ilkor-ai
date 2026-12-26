/* Ilkor AI — Список чатов в сайдбаре, поиск, контекстное меню и модалка папок. */
"use strict";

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

