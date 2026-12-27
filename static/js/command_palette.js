/* Ilkor AI — Палитра быстрых команд (Command Palette, Ctrl+K / Cmd+K). */
"use strict";

const COMMAND_PALETTE_MAX_RECENT_CHATS = 8;

const DIRECT_SHORTCUTS = {
  "new-chat": { code: "KeyN", alt: true, win: "Alt+N", mac: "⌥N" },
  "toggle-incognito": { code: "KeyI", alt: true, win: "Alt+I", mac: "⌥I" },
  "search-chats": { code: "KeyF", alt: true, win: "Alt+F", mac: "⌥F" },
  "open-settings": { code: "Comma", alt: true, win: "Alt+,", mac: "⌥," },
  "attach-file": { code: "KeyU", alt: true, win: "Alt+U", mac: "⌥U" },
  "open-slides": { code: "KeyS", alt: true, win: "Alt+S", mac: "⌥S" },
  "open-charts": { code: "KeyC", alt: true, win: "Alt+C", mac: "⌥C" },
  "open-model-picker": { code: "KeyM", alt: true, win: "Alt+M", mac: "⌥M" },
};

const _cmdPaletteState = {
  open: false,
  query: "",
  activeIndex: 0,
  filteredItems: [],
  previousFocusEl: null,
};

function isMacPlatform() {
  return (
    typeof navigator !== "undefined" &&
    /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || "")
  );
}

function getCommandShortcutLabel() {
  return isMacPlatform() ? "⌘K" : "Ctrl+K";
}

function formatDirectShortcut(shortcutSpec) {
  if (!shortcutSpec) return "";
  if (typeof shortcutSpec === "string") return shortcutSpec;
  return isMacPlatform() ? shortcutSpec.mac || shortcutSpec.win || "" : shortcutSpec.win || "";
}

function isEditableKeyboardTarget(target) {
  if (!target || !(target instanceof Element)) return false;
  const tag = (target.tagName || "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  if (target.isContentEditable) return true;
  return Boolean(target.closest && target.closest('[contenteditable="true"]'));
}

function isCommandPaletteOpen() {
  return Boolean(_cmdPaletteState.open);
}

function buildCommandPaletteItems() {
  const items = [];

  // 1. Навигация и чаты
  items.push({
    id: "new-chat",
    category: "navigation",
    categoryLabel: tr("cmd.cat_navigation"),
    icon: "plus",
    title: tr("cmd.new_chat"),
    subtitle: tr("cmd.new_chat_desc"),
    keywords: "new chat create conversation новый чат создать ახალი ჩატი",
    shortcut: DIRECT_SHORTCUTS["new-chat"],
    run: () => {
      createNewChat(true);
      closeMobileSidebar();
    },
  });

  items.push({
    id: "search-chats",
    category: "navigation",
    categoryLabel: tr("cmd.cat_navigation"),
    icon: "search",
    title: tr("cmd.search_chats"),
    subtitle: tr("cmd.search_chats_desc"),
    keywords: "search find chats filter поиск найти чаты ძებნა ჩატები",
    shortcut: DIRECT_SHORTCUTS["search-chats"],
    run: () => {
      openMobileSidebar();
      if (el.chatSearchInput) {
        el.chatSearchInput.focus();
        el.chatSearchInput.select();
      }
    },
  });

  const recentChats = Array.isArray(state.chats)
    ? state.chats.slice(0, COMMAND_PALETTE_MAX_RECENT_CHATS)
    : [];
  recentChats.forEach((chat) => {
    const title = formatChatTitle(chat.title);
    const isCurrent = !state.isIncognito && state.activeChatId === chat.id;
    items.push({
      id: `chat-${chat.id}`,
      category: "navigation",
      categoryLabel: tr("cmd.cat_navigation"),
      icon: chat.is_pinned ? "pin" : "file-text",
      title,
      subtitle: isCurrent ? tr("cmd.recent_chat_current") : tr("cmd.recent_chat_open"),
      keywords: `chat recent dialog история чат диалог ჩატი ${title}`,
      badge: isCurrent ? tr("cmd.active_badge") : "",
      run: () => {
        if (state.isIncognito) {
          exitIncognitoMode();
        }
        selectChat(chat.id);
        closeMobileSidebar();
      },
    });
  });

  // 2. Режимы и настройки
  items.push({
    id: "toggle-incognito",
    category: "modes",
    categoryLabel: tr("cmd.cat_modes"),
    icon: "ghost",
    title: state.isIncognito ? tr("cmd.exit_incognito") : tr("cmd.enter_incognito"),
    subtitle: tr("cmd.incognito_desc"),
    keywords: "incognito temporary private ghost инкогнито временный приватный ინკოგნიტო დროებითი",
    badge: state.isIncognito ? tr("cmd.active_badge") : "",
    shortcut: DIRECT_SHORTCUTS["toggle-incognito"],
    run: () => {
      if (state.isIncognito) {
        exitIncognitoMode();
      } else {
        enterIncognitoMode();
      }
    },
  });

  items.push({
    id: "open-settings",
    category: "modes",
    categoryLabel: tr("cmd.cat_modes"),
    icon: "settings",
    title: tr("cmd.open_settings"),
    subtitle: tr("cmd.open_settings_desc"),
    keywords: "settings preferences language interface настройки параметры язык პარამეტრები ენა",
    shortcut: DIRECT_SHORTCUTS["open-settings"],
    run: () => openSettingsModal("interface"),
  });

  items.push({
    id: "open-security",
    category: "modes",
    categoryLabel: tr("cmd.cat_modes"),
    icon: "lock",
    title: tr("cmd.open_security"),
    subtitle: tr("cmd.open_security_desc"),
    keywords: "security password sessions devices logout безопасность пароль сессии выход უსაფრთხოება პაროლი",
    run: () => openSettingsModal("security"),
  });

  items.push({
    id: "open-model-picker",
    category: "modes",
    categoryLabel: tr("cmd.cat_modes"),
    icon: "sparkles",
    title: tr("cmd.open_model_picker"),
    subtitle: tr("cmd.open_model_picker_desc"),
    keywords: "model picker select switch модель выбор переключить მოდელის არჩევა",
    shortcut: DIRECT_SHORTCUTS["open-model-picker"],
    run: () => {
      if (typeof toggleModelPicker === "function") {
        toggleModelPicker();
      }
    },
  });

  // Модели (Auto + доступные модели)
  const isAutoActive = state.mode === "auto";
  items.push({
    id: "model-auto",
    category: "modes",
    categoryLabel: tr("cmd.cat_modes"),
    icon: "sparkles",
    title: tr("cmd.switch_model_item", { model: tr("model.auto_name") }),
    subtitle: tr("cmd.switch_model_desc"),
    keywords: "model auto router smart switch модель авто роутер მოდელი ავტო",
    badge: isAutoActive ? tr("cmd.active_badge") : "",
    run: () => selectModelOption("auto"),
  });

  const models =
    Array.isArray(state.availableModels) && state.availableModels.length > 0
      ? state.availableModels
      : DEFAULT_MODELS;
  models.forEach((m) => {
    const pres = parseModelPresentation(m);
    const isActive =
      state.mode === "manual" && normalizeModelId(state.manualModel) === pres.id;
    items.push({
      id: `model-${pres.id}`,
      category: "modes",
      categoryLabel: tr("cmd.cat_modes"),
      icon: pres.iconName || "zap",
      title: tr("cmd.switch_model_item", { model: pres.name }),
      subtitle: pres.subtitle,
      keywords: `model switch llm модель переключить მოდელი ${pres.id} ${pres.name}`,
      badge: isActive ? tr("cmd.active_badge") : "",
      run: () => selectModelOption("manual", pres.id),
    });
  });

  // Темы (все 7 тем)
  VALID_THEMES.forEach((themeId) => {
    const themeName = tr(`theme.${themeId}`);
    const isActive = state.theme === themeId;
    items.push({
      id: `theme-${themeId}`,
      category: "modes",
      categoryLabel: tr("cmd.cat_modes"),
      icon: themeId === "light" || themeId === "cream" ? "sun" : "moon",
      title: tr("cmd.switch_theme_item", { theme: themeName }),
      subtitle: tr(`theme.${themeId}_desc`),
      keywords: `theme color appearance dark light тема оформление цвет თემა ფერი ${themeId} ${themeName}`,
      badge: isActive ? tr("cmd.active_badge") : "",
      run: () => applyTheme(themeId, true),
    });
  });

  // 3. Студии и инструменты
  items.push({
    id: "open-slides",
    category: "tools",
    categoryLabel: tr("cmd.cat_tools"),
    icon: "presentation",
    title: tr("cmd.open_slides"),
    subtitle: tr("cmd.open_slides_desc"),
    keywords: "slides studio pptx presentation deck слайды презентации студия სლაიდები პრეზენტაცია",
    shortcut: DIRECT_SHORTCUTS["open-slides"],
    run: () => {
      window.location.href = "/slides";
    },
  });

  items.push({
    id: "open-charts",
    category: "tools",
    categoryLabel: tr("cmd.cat_tools"),
    icon: "bar-chart",
    title: tr("cmd.open_charts"),
    subtitle: tr("cmd.open_charts_desc"),
    keywords: "charts studio graph plot table matplotlib диаграммы графики таблицы დიაგრამები გრაფიკები",
    shortcut: DIRECT_SHORTCUTS["open-charts"],
    run: () => {
      window.location.href = "/charts";
    },
  });

  items.push({
    id: "attach-file",
    category: "tools",
    categoryLabel: tr("cmd.cat_tools"),
    icon: "paperclip",
    title: tr("cmd.attach_file"),
    subtitle: tr("cmd.attach_file_desc"),
    keywords: "attach file upload document image csv xlsx pptx pdf прикрепить файл загрузить ფაილის მიმაგრება",
    shortcut: DIRECT_SHORTCUTS["attach-file"],
    run: () => {
      if (el.attachFileBtn) {
        el.attachFileBtn.click();
      }
    },
  });

  items.push({
    id: "export-chat",
    category: "tools",
    categoryLabel: tr("cmd.cat_tools"),
    icon: "download",
    title: tr("cmd.export_chat"),
    subtitle: tr("cmd.export_chat_desc"),
    keywords: "export download markdown docx html json txt экспорт скачать ექსპორტი",
    run: () => {
      openExportMenu();
    },
  });

  if (!state.isIncognito && state.activeChat && state.activeChatId) {
    items.push({
      id: "share-chat",
      category: "tools",
      categoryLabel: tr("cmd.cat_tools"),
      icon: "external-link",
      title: tr("cmd.share_chat"),
      subtitle: tr("cmd.share_chat_desc"),
      keywords: "share link public поделиться ссылка გაზიარება",
      run: () => {
        shareActiveConversation();
      },
    });
  }

  return items;
}

function filterCommandPaletteItems(allItems, rawQuery) {
  const clean = String(rawQuery || "").trim().toLowerCase();
  if (!clean) return allItems;
  const tokens = clean.split(/\s+/).filter(Boolean);
  return allItems.filter((item) => {
    const haystack = `${item.title} ${item.subtitle || ""} ${item.categoryLabel || ""} ${item.keywords || ""}`.toLowerCase();
    return tokens.every((tok) => haystack.includes(tok));
  });
}

function updateCommandPaletteSelection(nextIndex, { scroll = true } = {}) {
  const listEl = el.commandPaletteList;
  const count = _cmdPaletteState.filteredItems.length;
  if (!listEl || count === 0) {
    _cmdPaletteState.activeIndex = 0;
    return;
  }
  const normalized = ((nextIndex % count) + count) % count;
  _cmdPaletteState.activeIndex = normalized;

  const optionEls = listEl.querySelectorAll(".cmd-palette-item");
  optionEls.forEach((node, idx) => {
    const active = idx === normalized;
    node.classList.toggle("is-active", active);
    node.setAttribute("aria-selected", active ? "true" : "false");
    if (active && scroll) {
      node.scrollIntoView({ block: "nearest" });
    }
  });
}

function executeCommandPaletteItem(index) {
  const item = _cmdPaletteState.filteredItems[index];
  if (!item || typeof item.run !== "function") return;
  closeCommandPalette({ restoreFocus: false });
  item.run();
}

function renderCommandPaletteList() {
  const listEl = el.commandPaletteList;
  if (!listEl) return;

  const allItems = buildCommandPaletteItems();
  const filtered = filterCommandPaletteItems(allItems, _cmdPaletteState.query);
  _cmdPaletteState.filteredItems = filtered;
  _cmdPaletteState.activeIndex = 0;

  listEl.innerHTML = "";
  if (filtered.length === 0) {
    const empty = document.createElement("div");
    empty.className = "cmd-palette-empty";
    empty.textContent = tr("cmd.empty");
    listEl.appendChild(empty);
    return;
  }

  let lastCategory = "";
  filtered.forEach((item, idx) => {
    if (item.category !== lastCategory) {
      lastCategory = item.category;
      const groupHeader = document.createElement("div");
      groupHeader.className = "cmd-palette-group-label";
      groupHeader.textContent = item.categoryLabel;
      listEl.appendChild(groupHeader);
    }

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `cmd-palette-item${idx === 0 ? " is-active" : ""}`;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", idx === 0 ? "true" : "false");

    const iconWrap = document.createElement("span");
    iconWrap.className = "cmd-palette-item-icon";
    iconWrap.setAttribute("aria-hidden", "true");
    iconWrap.appendChild(createSvgIcon(item.icon || "sparkles", "ui-icon-xs"));

    const body = document.createElement("span");
    body.className = "cmd-palette-item-body";

    const titleEl = document.createElement("span");
    titleEl.className = "cmd-palette-item-title";
    titleEl.textContent = item.title;
    body.appendChild(titleEl);

    if (item.subtitle) {
      const subEl = document.createElement("span");
      subEl.className = "cmd-palette-item-sub";
      subEl.textContent = item.subtitle;
      body.appendChild(subEl);
    }

    btn.appendChild(iconWrap);
    btn.appendChild(body);

    if (item.badge) {
      const badgeEl = document.createElement("span");
      badgeEl.className = "cmd-palette-item-badge";
      badgeEl.textContent = item.badge;
      btn.appendChild(badgeEl);
    }

    const shortcutText = formatDirectShortcut(item.shortcut);
    if (shortcutText) {
      const kbd = document.createElement("kbd");
      kbd.className = "cmd-palette-item-kbd";
      kbd.textContent = shortcutText;
      btn.appendChild(kbd);
    }

    btn.addEventListener("mouseenter", () => {
      updateCommandPaletteSelection(idx, { scroll: false });
    });
    btn.addEventListener("click", () => {
      executeCommandPaletteItem(idx);
    });

    listEl.appendChild(btn);
  });
}

function openCommandPalette() {
  if (!el.commandPaletteModal || !state.user) return;
  if (el.authOverlay && !el.authOverlay.classList.contains("hidden")) return;
  closeModelPicker();
  closeExportMenu();
  closeChatContextMenu();
  closeThinkingDepthPopover();

  _cmdPaletteState.previousFocusEl = document.activeElement;
  _cmdPaletteState.open = true;
  _cmdPaletteState.query = "";
  _cmdPaletteState.activeIndex = 0;

  if (el.commandPaletteInput) {
    el.commandPaletteInput.value = "";
  }
  el.commandPaletteModal.classList.remove("hidden");
  renderCommandPaletteList();
  if (el.commandPaletteInput) {
    el.commandPaletteInput.focus();
  }
}

function closeCommandPalette({ restoreFocus = true } = {}) {
  if (!_cmdPaletteState.open) return;
  _cmdPaletteState.open = false;
  if (el.commandPaletteModal) {
    el.commandPaletteModal.classList.add("hidden");
  }
  if (
    restoreFocus &&
    _cmdPaletteState.previousFocusEl &&
    typeof _cmdPaletteState.previousFocusEl.focus === "function" &&
    document.contains(_cmdPaletteState.previousFocusEl)
  ) {
    _cmdPaletteState.previousFocusEl.focus();
  }
  _cmdPaletteState.previousFocusEl = null;
}

function toggleCommandPalette() {
  if (_cmdPaletteState.open) {
    closeCommandPalette();
  } else {
    openCommandPalette();
  }
}

function refreshShortcutTooltipsForPlatform() {
  if (!isMacPlatform()) return;
  document.querySelectorAll("[data-i18n-title]").forEach((node) => {
    const cur = node.getAttribute("title");
    if (!cur) return;
    const adapted = cur.replace(/\bAlt\+/g, "⌥").replace(/\bCtrl\+K\b/g, "⌘K");
    if (adapted !== cur) {
      node.setAttribute("title", adapted);
    }
  });
}

function handleDirectShortcutKeydown(event) {
  if (!state.user) return;
  if (event.defaultPrevented || event.isComposing) return;
  if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (isEditableKeyboardTarget(event.target)) return;
  if (_cmdPaletteState.open) return;

  const blockingModalOpen =
    (el.authOverlay && !el.authOverlay.classList.contains("hidden")) ||
    (el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) ||
    (el.folderModal && !el.folderModal.classList.contains("hidden"));
  if (blockingModalOpen) return;

  const matchedEntry = Object.entries(DIRECT_SHORTCUTS).find(
    ([, spec]) => spec.alt && spec.code === event.code
  );
  if (!matchedEntry) return;

  const commandId = matchedEntry[0];
  const item = buildCommandPaletteItems().find((it) => it.id === commandId);
  if (!item || typeof item.run !== "function") return;

  event.preventDefault();
  item.run();
}

function refreshCommandPaletteUI() {
  if (el.commandPaletteKbd) {
    el.commandPaletteKbd.textContent = getCommandShortcutLabel();
  }
  refreshShortcutTooltipsForPlatform();
  if (_cmdPaletteState.open) {
    renderCommandPaletteList();
  }
}

function initCommandPalette() {
  if (el.commandPaletteKbd) {
    el.commandPaletteKbd.textContent = getCommandShortcutLabel();
  }
  refreshShortcutTooltipsForPlatform();
  document.addEventListener("keydown", handleDirectShortcutKeydown);
  if (el.commandPaletteTrigger) {
    el.commandPaletteTrigger.addEventListener("click", () => openCommandPalette());
  }
  if (el.commandPaletteModal) {
    el.commandPaletteModal.addEventListener("click", (event) => {
      if (event.target === el.commandPaletteModal) {
        closeCommandPalette();
      }
    });
  }
  if (el.commandPaletteInput) {
    el.commandPaletteInput.addEventListener("input", () => {
      _cmdPaletteState.query = el.commandPaletteInput.value || "";
      renderCommandPaletteList();
    });
    el.commandPaletteInput.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        updateCommandPaletteSelection(_cmdPaletteState.activeIndex + 1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        updateCommandPaletteSelection(_cmdPaletteState.activeIndex - 1);
      } else if (event.key === "Enter") {
        event.preventDefault();
        executeCommandPaletteItem(_cmdPaletteState.activeIndex);
      } else if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeCommandPalette();
      }
    });
  }
}
