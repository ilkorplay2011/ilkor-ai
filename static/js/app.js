(() => {
  "use strict";

  const STORAGE_SETTINGS_KEY = "ilkor_ai_settings_v1";
  const STORAGE_CHAT_SORT_KEY = "ilkor_chat_sort_v1";
  const STORAGE_COLLAPSED_SECTIONS_KEY = "ilkor_sidebar_collapsed_v1";
  const STORAGE_THEME_KEY = "ilkor_theme";
  const LEGACY_THEME_KEY = "ilkor_ai_theme_v1";
  const STORAGE_THINKING_KEY = "ilkor_thinking_enabled";
  const CHAT_TO_SLIDES_KEY = "ilkor_pending_chat_to_slides";
  const CHAT_TO_CHARTS_KEY = "ilkor_pending_chat_to_charts";
  const DEFAULT_THEME = "cream";
  const VALID_THEMES = ["cream", "light", "dark", "midnight", "emerald", "nordic", "amethyst"];
  const FOLDER_COLORS = ["indigo", "sky", "emerald", "amber", "rose", "violet", "slate"];

  function tr(key, params) {
    if (typeof window.t === "function") {
      return window.t(key, params);
    }
    return key;
  }

  function currentLang() {
    if (typeof window.getLang === "function") {
      return window.getLang();
    }
    return "en";
  }

  function formatChatTitle(rawTitle) {
    const trimmed = String(rawTitle || "").trim();
    if (!trimmed || trimmed === "\u041d\u043e\u0432\u044b\u0439 \u0447\u0430\u0442" || trimmed === "New Chat") {
      return tr("chat.new");
    }
    return trimmed;
  }

  // ==========================================================================
  // 0. РЕЕСТР ВЕКТОРНЫХ SVG-ИКОНОК (LUCIDE-STYLE) И ОЧИСТКА ЭМОДЗИ
  // ==========================================================================
  const SVG_ICON_PATHS = {
    sparkles:
      '<path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"></path>',
    zap: '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>',
    "code-2":
      '<path d="m18 16 4-4-4-4"></path><path d="m6 8-4 4 4 4"></path><path d="m14.5 4-5 16"></path>',
    brain:
      '<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"></path><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"></path>',
    cpu:
      '<rect x="4" y="4" width="16" height="16" rx="2"></rect><rect x="9" y="9" width="6" height="6"></rect><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"></path>',
    sun:
      '<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2m-7.07-15.07 1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2m-15.66 6.34 1.41-1.41m11.32-11.32 1.41-1.41"></path>',
    moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"></path>',
    paperclip:
      '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"></path>',
    globe:
      '<circle cx="12" cy="12" r="10"></circle><line x1="2" y1="12" x2="22" y2="12"></line><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path>',
    target:
      '<circle cx="12" cy="12" r="10"></circle><circle cx="12" cy="12" r="6"></circle><circle cx="12" cy="12" r="2"></circle>',
    mic:
      '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="22"></line>',
    "arrow-up": '<path d="M12 19V5M5 12l7-7 7 7"></path>',
    square: '<rect x="6" y="6" width="12" height="12" rx="1"></rect>',
    "volume-2":
      '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon><path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path><path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path>',
    pause: '<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>',
    play: '<polygon points="6 4 20 12 6 20 6 4"></polygon>',
    "loader-2": '<path d="M21 12a9 9 0 1 1-6.219-8.56"></path>',
    "thumbs-up":
      '<path d="M7 10v12"></path><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z"></path>',
    "thumbs-down":
      '<path d="M17 14V2"></path><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z"></path>',
    eye:
      '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"></path><circle cx="12" cy="12" r="3"></circle>',
    copy:
      '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>',
    check: '<polyline points="20 6 9 17 4 12"></polyline>',
    "refresh-cw":
      '<polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path>',
    "chevron-down": '<path d="m6 9 6 6 6-6"></path>',
    "chevron-left": '<path d="m15 18-6-6 6-6"></path>',
    "chevron-right": '<path d="m9 18 6-6-6-6"></path>',
    inbox:
      '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"></polyline><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"></path>',
    folder:
      '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"></path>',
    "folder-plus":
      '<path d="M12 10v6M9 13h6"></path><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"></path>',
    "more-horizontal":
      '<circle cx="12" cy="12" r="1"></circle><circle cx="19" cy="12" r="1"></circle><circle cx="5" cy="12" r="1"></circle>',
    trash:
      '<path d="M3 6h18"></path><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"></path><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"></path>',
    monitor:
      '<rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line>',
    smartphone:
      '<rect x="5" y="2" width="14" height="20" rx="2" ry="2"></rect><line x1="12" y1="18" x2="12.01" y2="18"></line>',
    download:
      '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line>',
    x: '<path d="M18 6 6 18M6 6l12 12"></path>',
    pin:
      '<path d="M12 17v5"></path><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"></path>',
    ghost:
      '<path d="M9 10h.01M15 10h.01M12 2a8 8 0 0 0-8 8v12l3-3 2.5 2.5L12 19l2.5 2.5L17 19l3 3V10a8 8 0 0 0-8-8z"></path>',
    plus: '<path d="M12 5v14M5 12h14"></path>',
    pencil:
      '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"></path>',
    settings:
      '<circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"></path>',
    users:
      '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"></path>',
    user:
      '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle>',
    "alert-triangle":
      '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line>',
    lock:
      '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path>',
    feather:
      '<path d="M20.24 12.24a6 6 0 0 0-8.49-8.49L5 10.5V19h8.5z"></path><line x1="16" y1="8" x2="2" y2="22"></line><line x1="17.5" y1="15" x2="9" y2="15"></line>',
    image:
      '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><circle cx="9" cy="9" r="2"></circle><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"></path>',
    search:
      '<circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line>',
    "file-text":
      '<path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><line x1="10" y1="9" x2="8" y2="9"></line>',
    "external-link":
      '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line>',
    presentation:
      '<path d="M2 3h20"></path><path d="M21 3v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V3"></path><path d="m7 21 5-5 5 5"></path>',
    "bar-chart":
      '<path d="M3 3v18h18"></path><path d="M18 17V9"></path><path d="M13 17V5"></path><path d="M8 17v-3"></path>',
  };

  function createSvgIcon(name, extraClass = "") {
    const paths = SVG_ICON_PATHS[name] || SVG_ICON_PATHS.sparkles;
    const tpl = document.createElement("template");
    const cls = extraClass ? `ui-icon ${extraClass}` : "ui-icon";
    tpl.innerHTML = `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
    return tpl.content.firstElementChild.cloneNode(true);
  }

  function setButtonIconText(btn, iconName, label, iconClass = "ui-icon-xs") {
    if (!btn) return;
    btn.textContent = "";
    btn.appendChild(createSvgIcon(iconName, iconClass));
    if (label) {
      const span = document.createElement("span");
      span.textContent = label;
      btn.appendChild(span);
    }
  }

  function stripLeadingEmojis(text) {
    return String(text || "")
      .replace(/^[\u{1F300}-\u{1FAFF}\u2600-\u27BF\uFE0F]+\s*/gu, "")
      .trim();
  }

  function normalizeModelId(rawId) {
    const key = String(rawId || "").trim().toLowerCase();
    if (
      key === "ilkor-1.5-flash-lite" ||
      key === "ilkor-flash-lite-1.5" ||
      key === "ilkor-flash-lite-15" ||
      key === "flash-lite-1.5" ||
      key === "1.5-flash-lite" ||
      key === "ilkor-ai-1.5-flash-lite" ||
      key === "flash-lite" ||
      key === "fast"
    ) {
      return "ilkor-1.5-flash-lite";
    }
    if (
      key === "ilkor-flash-lite" ||
      key === "ilkor-ai-flash-lite" ||
      key === "ilkor-1.0-flash-lite"
    ) {
      return "ilkor-flash-lite";
    }
    if (key === "ilkor-vision" || key === "vision" || key === "ilkor-ai-vision") {
      return "ilkor-vision";
    }
    if (key === "ilkor-pro" || key === "pro" || key === "ilkor-ai-pro" || key === "deep") {
      return "ilkor-pro";
    }
    if (key === "flash" || key === "balanced") {
      return "ilkor-flash";
    }
    return "ilkor-flash";
  }

  function getEscalationTargetModel(rawModelId) {
    const id = normalizeModelId(rawModelId);
    if (id === "ilkor-1.5-flash-lite" || id === "ilkor-flash-lite") {
      return "ilkor-flash";
    }
    if (id === "ilkor-flash" || id === "ilkor-vision") {
      return "ilkor-pro";
    }
    return null;
  }

  function isSecondaryModelId(modelId) {
    const id = normalizeModelId(modelId);
    return id === "ilkor-flash-lite" || id === "ilkor-vision";
  }

  function getModelDescription(modelId) {
    const id = normalizeModelId(modelId);
    if (id === "ilkor-1.5-flash-lite") return tr("model.desc_flash_lite_15");
    if (id === "ilkor-flash-lite") return tr("model.desc_flash_lite");
    if (id === "ilkor-vision") return tr("model.desc_vision");
    if (id === "ilkor-pro") return tr("model.desc_pro");
    if (id === "ilkor-flash") return tr("model.desc_flash");
    return tr("model.local_fallback");
  }

  function getModelHint(hintKey) {
    if (hintKey === "auto") return tr("model.hint_auto");
    if (isFlashLiteModel(hintKey)) {
      const modelName =
        hintKey === "ilkor-flash-lite" ? "Ilkor AI 1.0 Flash-Lite" : "Ilkor AI 1.5 Flash-Lite";
      return tr("model.hint_flash_lite_fast", { model: modelName });
    }
    if (hintKey === "ilkor-vision") return tr("model.hint_vision");
    if (hintKey === "ilkor-flash") return tr("model.hint_flash");
    if (hintKey === "ilkor-pro") return tr("model.hint_pro");
    return tr("model.hint_mode_fallback", { model: hintKey });
  }

  function getCategoryLabel(category) {
    const map = {
      name: "memory.cat_name",
      stack: "memory.cat_stack",
      project: "memory.cat_project",
      preference: "memory.cat_preference",
      general: "memory.cat_general",
    };
    const key = map[category];
    return key ? tr(key) : category || tr("memory.cat_general");
  }

  const DEFAULT_MODELS = [
    {
      id: "ilkor-1.5-flash-lite",
      name: "Ilkor AI 1.5 Flash-Lite",
      short_name: "Ilkor 1.5 Flash-Lite",
      short_badge: "1.5 Lite",
      icon: "feather",
      color: "flash-lite",
      category: "main",
      tier: "flash-lite",
      description: "",
      supports_thinking: false,
      default_thinking: false,
      requires_pro: false,
      available: true,
    },
    {
      id: "ilkor-flash",
      name: "Ilkor AI 1.5 Flash",
      short_name: "Ilkor 1.5 Flash",
      short_badge: "1.5 Flash",
      icon: "zap",
      color: "flash",
      category: "main",
      tier: "flash",
      description: "",
      supports_thinking: true,
      default_thinking: false,
      requires_pro: false,
      available: true,
    },
    {
      id: "ilkor-pro",
      name: "Ilkor AI 1.0 Pro",
      short_name: "Ilkor 1.0 Pro",
      short_badge: "1.0 Pro",
      icon: "brain",
      color: "pro",
      category: "main",
      tier: "pro",
      description: "",
      supports_thinking: true,
      default_thinking: true,
      requires_pro: true,
      available: true,
    },
    {
      id: "ilkor-flash-lite",
      name: "Ilkor AI 1.0 Flash-Lite",
      short_name: "Ilkor 1.0 Flash-Lite",
      short_badge: "v1.0",
      icon: "feather",
      color: "flash-lite-legacy",
      category: "secondary",
      tier: "flash-lite-legacy",
      description: "",
      supports_thinking: false,
      default_thinking: false,
      requires_pro: false,
      available: true,
    },
    {
      id: "ilkor-vision",
      name: "Ilkor Vision",
      short_name: "Ilkor Vision",
      short_badge: "Vision",
      icon: "eye",
      color: "vision",
      category: "secondary",
      tier: "vision",
      description: "",
      supports_thinking: false,
      default_thinking: false,
      requires_pro: false,
      available: true,
    },
  ];

  const ROLE_META = {
    admin: { label: "Admin", icon: "shield" },
    user: { label: "User", icon: "user" },
  };

  const EDGE_TTS_VOICE_KEYS = [
    { id: "auto", key: "tts.voice_auto" },
    { id: "ru-RU-DmitryNeural", key: "tts.voice_ru_dmitry" },
    { id: "ru-RU-SvetlanaNeural", key: "tts.voice_ru_svetlana" },
    { id: "en-US-AndrewNeural", key: "tts.voice_en_andrew" },
    { id: "en-US-JennyNeural", key: "tts.voice_en_jenny" },
  ];

  function getEdgeTtsVoices() {
    return EDGE_TTS_VOICE_KEYS.map((v) => ({ id: v.id, label: tr(v.key) }));
  }

  function getStubMessage(key) {
    if (key === "comfyui") return tr("error.stub_comfyui");
    if (key === "pptx") return tr("error.stub_pptx");
    return tr("error.stub_default");
  }

  // --- Состояние приложения ---
  const state = {
    user: null,
    hasUsers: true,
    authMode: "login", // "login" | "register"
    theme: DEFAULT_THEME, // "cream" | "light" | "dark" | "midnight" | "emerald" | "nordic" | "amethyst"
    availableModels: [...DEFAULT_MODELS],
    teaserModels: [],
    ollamaOnline: false,
    modelPickerOpen: false,
    exportMenuOpen: false,
    isExportingDocx: false,
    chats: [],
    folders: [],
    chatSort: "updated", // "updated" | "created" | "alpha"
    collapsedSections: { general: false, folders: {} },
    openChatMenuId: null,
    editingFolderId: null,
    selectedFolderColor: "indigo",
    chatSearchQuery: "",
    chatSearchResults: null,
    chatSearchTimer: null,
    chatSearchSeq: 0,
    activeChat: null,
    activeChatId: null,
    isIncognito: false,
    incognitoMessages: [],
    mode: "auto", // "auto" | "manual"
    manualModel: "ilkor-flash",
    searchMode: "off", // "off" | "web" | "targeted"
    thinkingPrefs: {
      auto: null,
      "ilkor-1.5-flash-lite": false,
      "ilkor-flash": false,
      "ilkor-pro": true,
    },
    thinkingLevel: "auto", // "auto" | "low" | "medium" | "high"
    thinkingManualOffForDepth: false,
    thinkingDepthPopoverOpen: false,
    selectedPresets: [],
    customDomains: "",
    pendingAttachments: [],
    memoryFacts: [],
    ttsVoice: "auto",
    ttsRate: 1.0,
    ttsAudio: null,
    ttsUtterance: null,
    ttsAudioAbort: null,
    ttsAudioCache: new Map(),
    ttsLoadingMsgKey: null,
    ttsPaused: false,
    activeSpeechMsgKey: null,
    activeSpeechText: "",
    activeSpeechOptions: null,
    isStreaming: false,
    abortController: null,
    activeStreamPromise: null,
    loadChatToken: 0,
    isPreparingSend: false,
    isDictating: false,
    speechRecognition: null,
    pendingVoiceInput: false,
    lastInputWasVoice: false,
    bgPollTimer: null,
    isPollingWorkspace: false,
    lastBgStatusKey: "",
    ollamaStatusState: { kind: "checking", availableCount: 0, totalCount: 0, missing: [], url: "" },
    activeBgStatus: { activeGenerations: 0, bgTasksCount: 0 },
    canvasOpen: false,
    canvasTab: "preview", // "preview" | "code"
    canvasViewport: "desktop", // "desktop" | "mobile"
    canvasHtml: "",
    canvasFilename: "ilkor-preview.html",
    canvasMetaLabel: "",
    canvasRenderSeq: 0,
    adminSubtab: "users",
    adminUsers: [],
    adminPromos: [],
    adminSelectedUser: null,
    adminOverview: null,
    adminSearchTimer: null,
  };

  // --- DOM-элементы ---
  const el = {
    sidebar: document.getElementById("sidebar"),
    sidebarBackdrop: document.getElementById("sidebar-backdrop"),
    mobileMenuBtn: document.getElementById("mobile-menu-btn"),
    closeSidebarBtn: document.getElementById("close-sidebar-btn"),
    newChatBtn: document.getElementById("new-chat-btn"),
    incognitoChatBtn: document.getElementById("incognito-chat-btn"),
    chatSearchInput: document.getElementById("chat-search-input"),
    chatSearchClear: document.getElementById("chat-search-clear"),
    newFolderBtn: document.getElementById("new-folder-btn"),
    chatSortSelect: document.getElementById("chat-sort-select"),
    chatContextMenu: document.getElementById("chat-context-menu"),
    folderModal: document.getElementById("folder-modal"),
    folderModalTitle: document.getElementById("folder-modal-title"),
    closeFolderModalBtn: document.getElementById("close-folder-modal-btn"),
    folderModalForm: document.getElementById("folder-modal-form"),
    folderNameInput: document.getElementById("folder-name-input"),
    folderColorPicker: document.getElementById("folder-color-picker"),
    folderColorButtons: Array.from(document.querySelectorAll(".folder-color-swatch[data-folder-color]")),
    folderPromptInput: document.getElementById("folder-prompt-input"),
    folderDeleteBtn: document.getElementById("folder-delete-btn"),
    folderCancelBtn: document.getElementById("folder-cancel-btn"),
    folderSaveBtn: document.getElementById("folder-save-btn"),
    incognitoBanner: document.getElementById("incognito-banner"),
    exitIncognitoBtn: document.getElementById("exit-incognito-btn"),
    chatList: document.getElementById("chat-list"),
    activeChatTitle: document.getElementById("active-chat-title"),
    shareChatBtn: document.getElementById("share-chat-btn"),
    unshareChatBtn: document.getElementById("unshare-chat-btn"),
    exportMenu: document.getElementById("export-menu"),
    exportMenuTrigger: document.getElementById("export-menu-trigger"),
    exportMenuPopover: document.getElementById("export-menu-popover"),
    exportMenuItems: Array.from(document.querySelectorAll(".export-menu-item[data-export-format]")),
    exportChatMdBtn: document.getElementById("export-chat-md-btn"),
    modelPicker: document.getElementById("model-picker"),
    modelPickerTrigger: document.getElementById("model-picker-trigger"),
    modelPickerTriggerIcon: document.getElementById("model-picker-trigger-icon"),
    modelPickerTriggerName: document.getElementById("model-picker-trigger-name"),
    modelPickerTriggerBadge: document.getElementById("model-picker-trigger-badge"),
    modelPickerTriggerQuota: document.getElementById("model-picker-trigger-quota"),
    modelPickerPopover: document.getElementById("model-picker-popover"),
    modelPickerList: document.getElementById("model-picker-list"),
    modelPickerSecondary: document.getElementById("model-picker-secondary"),
    modelPickerStatusHint: document.getElementById("model-picker-status-hint"),
    modeHint: document.getElementById("mode-hint"),
    messagesContainer: document.getElementById("messages-container"),
    welcomeScreen: document.getElementById("welcome-screen"),
    welcomeTitle: document.getElementById("welcome-title"),
    messagesList: document.getElementById("messages-list"),
    attachmentsBar: document.getElementById("attachments-bar"),
    fileUploadInput: document.getElementById("file-upload-input"),
    attachFileBtn: document.getElementById("attach-file-btn"),
    targetedPanel: document.getElementById("targeted-panel"),
    presetChips: Array.from(document.querySelectorAll(".preset-chip")),
    customDomainsInput: document.getElementById("custom-domains-input"),
    webSearchBtn: document.getElementById("web-search-btn"),
    targetedSearchBtn: document.getElementById("targeted-search-btn"),
    thinkingToggleBtn:
      document.getElementById("think-toggle-btn") ||
      document.getElementById("thinking-toggle-btn"),
    thinkingDepthPicker: document.getElementById("thinking-depth-picker"),
    thinkingDepthBtn: document.getElementById("thinking-depth-btn"),
    thinkingDepthBtnLabel: document.getElementById("thinking-depth-btn-label"),
    thinkingDepthPopover: document.getElementById("thinking-depth-popover"),
    chatForm: document.getElementById("chat-form"),
    chatInput: document.getElementById("chat-input"),
    micBtn: document.getElementById("mic-btn"),
    sendBtn: document.getElementById("send-btn"),
    stopBtn: document.getElementById("stop-btn"),
    ollamaStatus: document.getElementById("ollama-status"),
    refreshStatusBtn: document.getElementById("refresh-status-btn"),
    starterCards: Array.from(document.querySelectorAll(".starter-card")),
    toolStubButtons: Array.from(document.querySelectorAll(".tool-stub-btn")),
    toastContainer: document.getElementById("toast-container"),

    // Аккаунт и модальное окно входа
    accountCard: document.getElementById("account-card"),
    accountUsername: document.getElementById("account-username"),
    accountRoleBadge: document.getElementById("account-role-badge"),
    accountProBadge: document.getElementById("account-pro-badge"),
    quotaBadge: document.getElementById("quota-badge"),
    openSettingsBtn: document.getElementById("open-settings-btn"),
    logoutBtn: document.getElementById("logout-btn"),
    authOverlay: document.getElementById("auth-overlay"),
    authLangSelect: document.getElementById("auth-lang-select"),
    firstAdminNotice: document.getElementById("first-admin-notice"),
    authTabButtons: Array.from(document.querySelectorAll(".auth-tab-btn")),
    authForm: document.getElementById("auth-form"),
    authUsername: document.getElementById("auth-username"),
    authPassword: document.getElementById("auth-password"),
    authError: document.getElementById("auth-error"),
    authSubmitBtn: document.getElementById("auth-submit-btn"),

    // Настройки
    settingsModal: document.getElementById("settings-modal"),
    settingsModalCard: document.querySelector("#settings-modal .modal-card"),
    closeSettingsBtn: document.getElementById("close-settings-btn"),
    modalTabButtons: Array.from(document.querySelectorAll(".modal-tab-btn")),
    adminTabBtn: document.getElementById("admin-tab-btn"),
    tabInterface: document.getElementById("tab-interface"),
    interfaceLangSelect: document.getElementById("interface-lang-select"),
    themeCards: Array.from(document.querySelectorAll("[data-theme-option]")),
    tabMemory: document.getElementById("tab-memory"),
    tabSubscription: document.getElementById("tab-subscription"),
    tabTts: document.getElementById("tab-tts"),
    tabAdmin: document.getElementById("tab-admin"),
    memoryAddForm: document.getElementById("memory-add-form"),
    memoryFactInput: document.getElementById("memory-fact-input"),
    memoryClearBtn: document.getElementById("memory-clear-btn"),
    memoryList: document.getElementById("memory-list"),
    subscriptionStatusBanner: document.getElementById("subscription-status-banner"),
    planCardFree: document.getElementById("plan-card-free"),
    planCardPro: document.getElementById("plan-card-pro"),
    freePlanStatus: document.getElementById("free-plan-status"),
    proPlanStatus: document.getElementById("pro-plan-status"),
    proPromoNotice: document.getElementById("pro-promo-notice"),
    promoRedeemTitle: document.getElementById("promo-redeem-title"),
    promoRedeemSubtitle: document.getElementById("promo-redeem-subtitle"),
    promoRedeemForm: document.getElementById("promo-redeem-form"),
    promoCodeInput: document.getElementById("promo-code-input"),
    promoRedeemBtn: document.getElementById("promo-redeem-btn"),
    promoRedeemMsg: document.getElementById("promo-redeem-msg"),

    // Админ-панель и модалка деталей пользователя
    adminRefreshBtn: document.getElementById("admin-refresh-btn"),
    adminOllamaFlashLite15: document.getElementById("admin-ollama-flash-lite-15"),
    adminOllamaFlashLite: document.getElementById("admin-ollama-flash-lite"),
    adminOllamaFlash: document.getElementById("admin-ollama-flash"),
    adminOllamaPro: document.getElementById("admin-ollama-pro"),
    adminOllamaVision: document.getElementById("admin-ollama-vision"),
    adminStatUsers: document.getElementById("admin-stat-users"),
    adminStatSubs: document.getElementById("admin-stat-subs"),
    adminStatMsgs: document.getElementById("admin-stat-msgs"),
    adminLimitsForm: document.getElementById("admin-limits-form"),
    adminLimitFreeLite: document.getElementById("admin-limit-free-lite"),
    adminLimitFreeFlash: document.getElementById("admin-limit-free-flash"),
    adminLimitFreePro: document.getElementById("admin-limit-free-pro"),
    adminLimitFreeLite10: document.getElementById("admin-limit-free-lite-10"),
    adminLimitFreeVision: document.getElementById("admin-limit-free-vision"),
    adminLimitProLite: document.getElementById("admin-limit-pro-lite"),
    adminLimitProFlash: document.getElementById("admin-limit-pro-flash"),
    adminLimitProPro: document.getElementById("admin-limit-pro-pro"),
    adminLimitProLite10: document.getElementById("admin-limit-pro-lite-10"),
    adminLimitProVision: document.getElementById("admin-limit-pro-vision"),
    adminSubtabButtons: Array.from(document.querySelectorAll("[data-admin-subtab]")),
    adminSubtabUsers: document.getElementById("admin-subtab-users"),
    adminSubtabPromos: document.getElementById("admin-subtab-promos"),
    adminUserSearch: document.getElementById("admin-user-search"),
    adminFilterPlan: document.getElementById("admin-filter-plan"),
    adminFilterStatus: document.getElementById("admin-filter-status"),
    adminUsersList: document.getElementById("admin-users-list"),
    adminPromoForm: document.getElementById("admin-promo-form"),
    adminPromoCode: document.getElementById("admin-promo-code"),
    adminPromoGenBtn: document.getElementById("admin-promo-gen-btn"),
    adminPromoPlan: document.getElementById("admin-promo-plan"),
    adminPromoDays: document.getElementById("admin-promo-days"),
    adminPromoMaxUses: document.getElementById("admin-promo-max-uses"),
    adminPromoExpires: document.getElementById("admin-promo-expires"),
    adminPromosList: document.getElementById("admin-promos-list"),
    adminUserModal: document.getElementById("admin-user-modal"),
    adminModalUsername: document.getElementById("admin-modal-username"),
    adminModalBadges: document.getElementById("admin-modal-badges"),
    adminUserModalClose: document.getElementById("admin-user-modal-close"),
    adminDetailCreated: document.getElementById("admin-detail-created"),
    adminDetailActive: document.getElementById("admin-detail-active"),
    adminDetailMsgs: document.getElementById("admin-detail-msgs"),
    adminDetailChats: document.getElementById("admin-detail-chats"),
    adminDetailSub: document.getElementById("admin-detail-sub"),
    adminDetailDevice: document.getElementById("admin-detail-device"),
    adminDetailModelUsage: document.getElementById("admin-detail-model-usage"),
    adminEditPlan: document.getElementById("admin-edit-plan"),
    adminEditExpires: document.getElementById("admin-edit-expires"),
    adminQuickSubButtons: Array.from(document.querySelectorAll("[data-quick-sub]")),
    adminEditRole: document.getElementById("admin-edit-role"),
    adminEditEmail: document.getElementById("admin-edit-email"),
    adminEditCustomLite: document.getElementById("admin-edit-custom-lite"),
    adminEditCustomFlash: document.getElementById("admin-edit-custom-flash"),
    adminEditCustomPro: document.getElementById("admin-edit-custom-pro"),
    adminEditCustomLite10: document.getElementById("admin-edit-custom-lite-10"),
    adminEditCustomVision: document.getElementById("admin-edit-custom-vision"),
    adminResetQuotaBtn: document.getElementById("admin-reset-quota-btn"),
    adminEditAllowPro: document.getElementById("admin-edit-allow-pro"),
    adminEditAllowWeb: document.getElementById("admin-edit-allow-web"),
    adminEditAllowFiles: document.getElementById("admin-edit-allow-files"),
    adminToggleBlockBtn: document.getElementById("admin-toggle-block-btn"),
    adminSaveUserBtn: document.getElementById("admin-save-user-btn"),

    // Нейросетевая озвучка (edge-tts)
    ttsPlayerBar: document.getElementById("tts-player-bar"),
    ttsPlayerStatus: document.getElementById("tts-player-status"),
    ttsQuickVoice: document.getElementById("tts-quick-voice"),
    ttsPauseBtn: document.getElementById("tts-pause-btn"),
    ttsStopBtn: document.getElementById("tts-stop-btn"),
    ttsVoiceSelect: document.getElementById("tts-voice-select"),
    ttsRateInput: document.getElementById("tts-rate-input"),
    ttsRateValue: document.getElementById("tts-rate-value"),
    ttsTestBtn: document.getElementById("tts-test-btn"),
    ttsStopTestBtn: document.getElementById("tts-stop-test-btn"),

    // Живой предпросмотр (Canvas / Artifacts)
    workspaceSplit: document.getElementById("workspace-split"),
    canvasDrawer: document.getElementById("canvas-drawer"),
    canvasTitle: document.getElementById("canvas-title"),
    canvasMetaBadge: document.getElementById("canvas-meta-badge"),
    canvasCloseBtn: document.getElementById("canvas-close-btn"),
    canvasTabButtons: Array.from(document.querySelectorAll("[data-canvas-tab]")),
    canvasViewportButtons: Array.from(document.querySelectorAll("[data-canvas-viewport]")),
    canvasReloadBtn: document.getElementById("canvas-reload-btn"),
    canvasDownloadBtn: document.getElementById("canvas-download-btn"),
    canvasPreviewPane: document.getElementById("canvas-preview-pane"),
    canvasStage: document.getElementById("canvas-stage"),
    canvasFrameShell: document.getElementById("canvas-frame-shell"),
    canvasIframe: document.getElementById("canvas-iframe"),
    canvasCodePane: document.getElementById("canvas-code-pane"),
    canvasCodeBlock: document.getElementById("canvas-code-block"),
    canvasCopyCodeBtn: document.getElementById("canvas-copy-code-btn"),
  };

  function userHasProAccess(user = state.user) {
    if (!user || user.is_blocked) return false;
    if (typeof user.has_pro_access === "boolean") return user.has_pro_access;
    return Boolean(user.role === "admin" || user.plan === "pro");
  }

  function userCanUseWebSearch(user = state.user) {
    if (!user) return true;
    if (user.is_blocked) return false;
    return user.allow_web_search !== false;
  }

  function userCanUploadFiles(user = state.user) {
    if (!user) return true;
    if (user.is_blocked) return false;
    return user.allow_file_upload !== false;
  }

  function getModelQuota(modelId) {
    const id = normalizeModelId(modelId);
    const fromUser = state.user && state.user.quota && state.user.quota.models && state.user.quota.models[id];
    if (fromUser) return fromUser;
    const found = (state.availableModels || []).find((m) => normalizeModelId(m.id) === id);
    return found && found.quota ? found.quota : null;
  }

  function formatModelQuotaText(q) {
    if (!q) return "";
    if (q.unlimited) return tr("model.unlimited");
    const remaining = typeof q.remaining === "number" ? q.remaining : 0;
    const limit = typeof q.limit === "number" ? q.limit : 0;
    return `${remaining} / ${limit}`;
  }

  function getEffectiveQuotaDisplay(selectedModelId, quotas) {
    const qObj =
      quotas && typeof quotas === "object"
        ? quotas
        : (state.user && state.user.quota) || {};
    const qModels =
      qObj.models && typeof qObj.models === "object" ? qObj.models : qObj;

    if (qObj.unlimited) {
      return {
        isAuto: !selectedModelId || String(selectedModelId).toLowerCase() === "auto",
        remaining: Infinity,
        limit: Infinity,
        unlimited: true,
        showTriggerBadge: true,
        label: tr("model.unlimited"),
        sidebarLabel: tr("model.unlimited"),
        tooltip: tr("sub.quota_today_unlimited"),
      };
    }

    const pickQuota = (id) => {
      if (qModels && qModels[id]) return qModels[id];
      if (id === "ilkor-1.5-flash-lite" && qModels && qModels["ilkor-flash-lite"]) {
        return qModels["ilkor-flash-lite"];
      }
      return !quotas ? getModelQuota(id) : null;
    };

    const formatCompact = (mq) => {
      if (!mq) return "";
      if (mq.unlimited) return tr("model.unlimited");
      const r = Math.max(0, Number(mq.remaining ?? 0));
      const l = Math.max(0, Number(mq.limit ?? 0));
      return `${r}/${l}`;
    };

    const liteQ = pickQuota("ilkor-1.5-flash-lite");
    const flashQ = pickQuota("ilkor-flash");
    const proQ = pickQuota("ilkor-pro");
    const summaryBreakdown = [
      liteQ ? `Flash-Lite: ${formatCompact(liteQ)}` : "",
      flashQ ? `Flash: ${formatCompact(flashQ)}` : "",
      proQ ? `Pro: ${formatCompact(proQ)}` : "",
    ]
      .filter(Boolean)
      .join(" \u00b7 ");

    const modeKey = String(selectedModelId || "auto").trim().toLowerCase();
    if (!modeKey || modeKey === "auto") {
      return {
        isAuto: true,
        remaining: null,
        limit: null,
        unlimited: false,
        showTriggerBadge: false,
        label: "",
        sidebarLabel: tr("topbar.auto"),
        tooltip: summaryBreakdown || tr("model.auto_name"),
      };
    }

    const normId = normalizeModelId(modeKey);
    const mq = pickQuota(normId);
    if (!mq) return null;
    if (mq.unlimited) {
      return {
        isAuto: false,
        remaining: Infinity,
        limit: Infinity,
        unlimited: true,
        showTriggerBadge: true,
        label: tr("model.unlimited"),
        sidebarLabel: tr("model.unlimited"),
        tooltip: tr("sub.quota_today_unlimited"),
      };
    }
    const remaining = typeof mq.remaining === "number" ? mq.remaining : Number(mq.remaining ?? 0);
    const limit = typeof mq.limit === "number" ? mq.limit : Number(mq.limit ?? 0);
    const lbl = `${remaining} / ${limit}`;
    return {
      isAuto: false,
      remaining,
      limit,
      unlimited: false,
      showTriggerBadge: true,
      label: lbl,
      sidebarLabel: lbl,
      tooltip: tr("model.quota_remaining_title", { quota: lbl }),
    };
  }

  function updateSidebarQuotaBadge() {
    if (!state.user || !el.quotaBadge) return;
    const u = state.user;
    const q = u.quota || {};
    const qModels = q.models || {};
    const liteQ = qModels["ilkor-1.5-flash-lite"] || qModels["ilkor-flash-lite"];
    const flashQ = qModels["ilkor-flash"] || q;
    const proQ = qModels["ilkor-pro"];
    if (q.unlimited) {
      el.quotaBadge.textContent = tr("model.unlimited");
      el.quotaBadge.title =
        u.role === "admin" ? tr("sub.quota_admin_unlimited") : tr("sub.quota_today_unlimited");
      return;
    }
    const activeKey = state.mode === "manual" ? normalizeModelId(state.manualModel) : "auto";
    const effectiveDisp = getEffectiveQuotaDisplay(activeKey, q);
    el.quotaBadge.textContent =
      (effectiveDisp && (effectiveDisp.sidebarLabel || effectiveDisp.label)) || tr("topbar.auto");
    const breakdown = [
      liteQ ? `Flash-Lite: ${formatModelQuotaText(liteQ)}` : "",
      flashQ ? `Flash: ${formatModelQuotaText(flashQ)}` : "",
      proQ ? `Pro: ${formatModelQuotaText(proQ)}` : "",
    ]
      .filter(Boolean)
      .join(" \u00b7 ");
    el.quotaBadge.title = breakdown
      ? tr("sub.quota_today_breakdown", { breakdown })
      : (effectiveDisp && effectiveDisp.tooltip) || tr("sub.quota_daily");
  }

  function isProAccessBlockedForUser(user = state.user) {
    if (!user || user.is_blocked) return true;
    if (user.allow_pro_override === false) return true;
    const found = (state.availableModels || []).find((m) => m.id === "ilkor-pro");
    if (found && typeof found.locked === "boolean") return found.locked;
    const proQ = user.quota && user.quota.models && user.quota.models["ilkor-pro"];
    if (proQ) {
      return !proQ.unlimited && Number(proQ.limit || 0) <= 0;
    }
    return !userHasProAccess(user);
  }

  const THINKING_DEPTH_OPTIONS = ["auto", "low", "medium", "high"];

  function normalizeThinkingLevel(rawLevel) {
    const val = String(rawLevel || "").trim().toLowerCase();
    return THINKING_DEPTH_OPTIONS.includes(val) ? val : "auto";
  }

  function isFlashLiteModel(modelId) {
    return String(modelId || "").toLowerCase().includes("flash-lite");
  }

  function getThinkingStateForCurrentMode() {
    if (state.mode === "manual") {
      const id = normalizeModelId(state.manualModel);
      if (isFlashLiteModel(id)) {
        state.thinkingPrefs["ilkor-1.5-flash-lite"] = false;
        return {
          modeKey: id,
          supported: false,
          enabled: false,
          payloadValue: false,
          title: tr("think.flash_lite_disabled"),
        };
      }
      if (id === "ilkor-vision") {
        return {
          modeKey: id,
          supported: false,
          enabled: false,
          payloadValue: false,
          title: tr("think.unavailable_vision"),
        };
      }
      if (id === "ilkor-pro") {
        const blocked = isProAccessBlockedForUser(state.user);
        const canThink = !blocked;
        const enabled = canThink && state.thinkingPrefs["ilkor-pro"] !== false;
        return {
          modeKey: id,
          supported: canThink,
          enabled,
          payloadValue: enabled,
          title: canThink
            ? enabled
              ? tr("think.pro_on")
              : tr("think.pro_off")
            : tr("think.pro_unavailable"),
        };
      }
      const depthActive = normalizeThinkingLevel(state.thinkingLevel) !== "auto";
      const enabled =
        Boolean(state.thinkingPrefs["ilkor-flash"]) ||
        (depthActive && !state.thinkingManualOffForDepth);
      return {
        modeKey: "ilkor-flash",
        supported: true,
        enabled,
        payloadValue: enabled,
        title: enabled ? tr("think.flash_on") : tr("think.flash_off"),
      };
    }

    const depthActive = normalizeThinkingLevel(state.thinkingLevel) !== "auto";
    const pref = state.thinkingPrefs.auto;
    const enabled =
      pref === true ||
      (depthActive && pref !== false && !state.thinkingManualOffForDepth);
    let title = tr("think.auto_default");
    if (enabled) {
      title = tr("think.auto_forced");
    } else if (pref === false) {
      title = tr("think.auto_off");
    }
    return {
      modeKey: "auto",
      supported: true,
      enabled,
      payloadValue: pref === false ? false : enabled ? true : null,
      title,
    };
  }

  function isThinkingAvailableInCurrentMode() {
    return getThinkingStateForCurrentMode().supported;
  }

  function enforceAllowedModeForCurrentUser() {
    state.manualModel = normalizeModelId(state.manualModel);
    let changed = false;
    if (
      state.user &&
      state.mode === "manual" &&
      state.manualModel === "ilkor-pro" &&
      isProAccessBlockedForUser(state.user)
    ) {
      state.mode = "auto";
      state.manualModel = "ilkor-flash";
      changed = true;
    }
    if (state.user && !userCanUseWebSearch(state.user) && state.searchMode !== "off") {
      state.searchMode = "off";
      changed = true;
    }
    if (changed) {
      saveSettings();
    }
  }

  // ==========================================================================
  // 1. НАСТРОЙКИ UI, ТЕМА И HTTP-КЛИЕНТ
  // ==========================================================================
  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_SETTINGS_KEY) || "{}");
      if (saved.mode === "auto" || saved.mode === "manual") {
        state.mode = saved.mode;
      }
      if (typeof saved.manualModel === "string") {
        state.manualModel = normalizeModelId(saved.manualModel);
      }
      if (saved.searchMode === "off" || saved.searchMode === "web" || saved.searchMode === "targeted") {
        state.searchMode = saved.searchMode;
      }
      state.thinkingLevel = normalizeThinkingLevel(saved.thinkingLevel);
      if (Array.isArray(saved.selectedPresets)) {
        state.selectedPresets = saved.selectedPresets.filter((p) => typeof p === "string");
      }
      if (typeof saved.customDomains === "string") {
        state.customDomains = saved.customDomains;
      }
      if (typeof saved.activeChatId === "string") {
        state.activeChatId = saved.activeChatId;
      }
      if (
        typeof saved.ttsVoice === "string" &&
        EDGE_TTS_VOICE_KEYS.some((v) => v.id === saved.ttsVoice)
      ) {
        state.ttsVoice = saved.ttsVoice;
      }
      if (typeof saved.ttsRate === "number" && saved.ttsRate >= 0.7 && saved.ttsRate <= 1.6) {
        state.ttsRate = saved.ttsRate;
      }
      const rawThinkingPref = localStorage.getItem(STORAGE_THINKING_KEY);
      if (rawThinkingPref && rawThinkingPref.startsWith("{")) {
        const parsedThinking = JSON.parse(rawThinkingPref);
        if (parsedThinking && typeof parsedThinking === "object") {
          state.thinkingPrefs["ilkor-1.5-flash-lite"] = false;
          if (typeof parsedThinking["ilkor-flash"] === "boolean") {
            state.thinkingPrefs["ilkor-flash"] = parsedThinking["ilkor-flash"];
          }
          if (typeof parsedThinking["ilkor-pro"] === "boolean") {
            state.thinkingPrefs["ilkor-pro"] = parsedThinking["ilkor-pro"];
          }
          if (parsedThinking.auto === true || parsedThinking.auto === false || parsedThinking.auto === null) {
            state.thinkingPrefs.auto = parsedThinking.auto;
          }
        }
      } else if (rawThinkingPref === "false") {
        state.thinkingPrefs["ilkor-pro"] = false;
      }
    } catch {
      // Значения по умолчанию
    }
    loadSidebarPrefs();
  }

  function loadSidebarPrefs() {
    try {
      const savedSort = localStorage.getItem(STORAGE_CHAT_SORT_KEY);
      if (savedSort === "updated" || savedSort === "created" || savedSort === "alpha") {
        state.chatSort = savedSort;
      }
      if (el.chatSortSelect) {
        el.chatSortSelect.value = state.chatSort;
      }
      const rawCollapsed = localStorage.getItem(STORAGE_COLLAPSED_SECTIONS_KEY);
      if (rawCollapsed) {
        const parsed = JSON.parse(rawCollapsed);
        if (parsed && typeof parsed === "object") {
          state.collapsedSections = {
            general: Boolean(parsed.general),
            folders:
              parsed.folders && typeof parsed.folders === "object"
                ? { ...parsed.folders }
                : {},
          };
        }
      }
    } catch {
      // Значения по умолчанию
    }
  }

  function saveSidebarPrefs() {
    try {
      localStorage.setItem(STORAGE_CHAT_SORT_KEY, state.chatSort);
      localStorage.setItem(
        STORAGE_COLLAPSED_SECTIONS_KEY,
        JSON.stringify(state.collapsedSections)
      );
    } catch {
      // Игнорируем ошибку квоты
    }
  }

  function saveSettings() {
    try {
      localStorage.setItem(
        STORAGE_SETTINGS_KEY,
        JSON.stringify({
          mode: state.mode,
          manualModel: state.manualModel,
          searchMode: state.searchMode,
          thinkingLevel: normalizeThinkingLevel(state.thinkingLevel),
          selectedPresets: state.selectedPresets,
          customDomains: state.customDomains,
          activeChatId: state.activeChatId,
          ttsVoice: state.ttsVoice,
          ttsRate: state.ttsRate,
        })
      );
      localStorage.setItem(STORAGE_THINKING_KEY, JSON.stringify(state.thinkingPrefs));
    } catch {
      // Игнорируем ошибку квоты
    }
  }

  let themeAnimTimer = null;

  function applyTheme(theme, animate = false) {
    const nextTheme = VALID_THEMES.includes(theme) ? theme : DEFAULT_THEME;
    state.theme = nextTheme;

    if (animate) {
      document.documentElement.classList.add("theme-animating");
      if (themeAnimTimer) clearTimeout(themeAnimTimer);
      themeAnimTimer = setTimeout(() => {
        document.documentElement.classList.remove("theme-animating");
        themeAnimTimer = null;
      }, 260);
    }

    document.documentElement.setAttribute("data-theme", nextTheme);

    if (Array.isArray(el.themeCards)) {
      el.themeCards.forEach((card) => {
        const isActive = card.dataset.themeOption === nextTheme;
        card.classList.toggle("active", isActive);
        card.setAttribute("aria-pressed", String(isActive));
      });
    }

    try {
      localStorage.setItem(STORAGE_THEME_KEY, nextTheme);
    } catch {
      // Ignore storage quota errors
    }
  }

  function initTheme() {
    let saved = DEFAULT_THEME;
    try {
      saved =
        localStorage.getItem(STORAGE_THEME_KEY) ||
        localStorage.getItem(LEGACY_THEME_KEY) ||
        DEFAULT_THEME;
    } catch {
      saved = DEFAULT_THEME;
    }
    applyTheme(VALID_THEMES.includes(saved) ? saved : DEFAULT_THEME, false);
  }

  function renderWelcomeGreeting() {
    if (!el.welcomeTitle) return;
    let span = el.welcomeTitle.querySelector(".gradient-text");
    if (!span) {
      span = document.createElement("span");
      span.className = "gradient-text";
      el.welcomeTitle.textContent = "";
      el.welcomeTitle.appendChild(span);
    }
    if (state.user && state.user.username) {
      const raw = String(state.user.username).trim();
      const displayName = raw ? raw.charAt(0).toUpperCase() + raw.slice(1) : raw;
      span.textContent = tr("welcome.greeting", { name: displayName });
    } else {
      span.textContent = "Ilkor AI";
    }
  }

  function normalizeErrorDetail(raw) {
    if (Array.isArray(raw)) {
      return raw
        .map((item) => (item && typeof item === "object" ? item.msg || JSON.stringify(item) : String(item)))
        .join("; ");
    }
    if (raw && typeof raw === "object") return raw.message || raw.msg || JSON.stringify(raw);
    return String(raw);
  }

  async function apiJson(url, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = isFormData
      ? { ...(options.headers || {}) }
      : { "Content-Type": "application/json", ...(options.headers || {}) };

    const response = await fetch(url, {
      ...options,
      headers,
    });

    if (response.status === 401 && !url.startsWith("/api/auth/")) {
      handleSessionExpired();
      throw new Error(tr("auth.err_relogin"));
    }

    if (!response.ok) {
      let detail = tr("error.http_server", { status: response.status });
      if (response.status === 413) detail = tr("error.payload_too_large");
      let errorCode = "";
      let rawError = "";
      try {
        const err = await response.json();
        if (err && typeof err.error_code === "string") {
          errorCode = err.error_code.trim();
        }
        if (err && (err.error || err.detail)) {
          rawError = normalizeErrorDetail(err.error || err.detail);
          detail = rawError;
        }
      } catch {
        // Ignore JSON parse errors
      }
      if (
        response.status === 403 &&
        !url.startsWith("/api/auth/") &&
        (errorCode === "account_blocked" ||
          /blocked|\u0437\u0430\u0431\u043b\u043e\u043a\u0438\u0440\u043e\u0432\u0430\u043d/i.test(
            String(detail)
          ))
      ) {
        handleSessionExpired();
      }
      const apiErr = new Error(detail);
      apiErr.status = response.status;
      apiErr.errorCode = errorCode;
      apiErr.rawError = rawError;
      throw apiErr;
    }
    return response.json();
  }

  // ==========================================================================
  // 2. АВТОРИЗАЦИЯ, АККАУНТ, ПОДПИСКА И АДМИН-ПАНЕЛЬ
  // ==========================================================================
  function handleSessionExpired() {
    if (state.abortController) stopGeneration();
    state.loadChatToken += 1;
    state.pendingAttachments = [];
    renderAttachmentsBar();
    if (el.chatInput) {
      el.chatInput.value = "";
      autoResizeTextarea();
    }
    state.memoryFacts = [];
    if (el.memoryList) renderMemoryList();
    stopSpeech();
    clearTtsAudioCache();
    closeCanvasDrawer();
    closeModelPicker();
    closeExportMenu();
    closeChatContextMenu();
    closeFolderModal();
    stopActivePythonRun(false);
    state.isIncognito = false;
    state.incognitoMessages = [];
    renderIncognitoUI();
    state.user = null;
    state.chats = [];
    state.folders = [];
    clearChatSearch();
    state.activeChat = null;
    state.activeChatId = null;
    saveSettings();
    renderAccountCard();
    renderSidebar();
    renderActiveChat();
    openAuthModal(state.hasUsers ? "login" : "register");
  }

  const AUTH_USERNAME_RE = /^[A-Za-z0-9_.\-\u0430-\u044F\u0410-\u042F\u0451\u0401]{3,32}$/;

  function hasTranslationKey(key) {
    const dictMap = typeof window !== "undefined" ? window.TRANSLATIONS : null;
    if (!dictMap || !key) return false;
    const lang = currentLang();
    return Boolean(
      (dictMap[lang] && Object.prototype.hasOwnProperty.call(dictMap[lang], key)) ||
        (dictMap.en && Object.prototype.hasOwnProperty.call(dictMap.en, key))
    );
  }

  function resolveAuthErrorMessage(errorCode, fallbackMessage = "", i18nErrorKey = "") {
    if (i18nErrorKey && hasTranslationKey(i18nErrorKey)) {
      return tr(i18nErrorKey);
    }
    const cleanCode = String(errorCode || "").trim();
    if (cleanCode) {
      const i18nKey = `auth.errors.${cleanCode}`;
      if (hasTranslationKey(i18nKey)) {
        return tr(i18nKey);
      }
    }
    const fallback = String(fallbackMessage || "").trim();
    return fallback || tr("auth.errors.unknown");
  }

  function showAuthError(errorCode, fallbackMessage = "", i18nErrorKey = "") {
    if (!el.authError) return;
    const cleanCode = String(errorCode || "").trim();
    const cleanFallback = String(fallbackMessage || "").trim();
    const cleanI18nKey = String(i18nErrorKey || "").trim();

    if (cleanCode) {
      el.authError.dataset.errorCode = cleanCode;
    } else {
      delete el.authError.dataset.errorCode;
    }
    if (cleanFallback) {
      el.authError.dataset.errorFallback = cleanFallback;
    } else {
      delete el.authError.dataset.errorFallback;
    }
    if (cleanI18nKey) {
      el.authError.dataset.i18nErrorKey = cleanI18nKey;
    } else {
      delete el.authError.dataset.i18nErrorKey;
    }

    el.authError.textContent = resolveAuthErrorMessage(cleanCode, cleanFallback, cleanI18nKey);
    el.authError.classList.remove("hidden");
  }

  function clearAuthError() {
    if (!el.authError) return;
    delete el.authError.dataset.errorCode;
    delete el.authError.dataset.errorFallback;
    delete el.authError.dataset.i18nErrorKey;
    el.authError.textContent = "";
    el.authError.classList.add("hidden");
  }

  function refreshAuthErrorText() {
    if (!el.authError || el.authError.classList.contains("hidden")) return;
    el.authError.textContent = resolveAuthErrorMessage(
      el.authError.dataset.errorCode || "",
      el.authError.dataset.errorFallback || "",
      el.authError.dataset.i18nErrorKey || ""
    );
  }

  function openAuthModal(tab) {
    state.authMode = tab === "register" ? "register" : "login";
    el.authTabButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.authTab === state.authMode);
    });
    el.authSubmitBtn.textContent =
      state.authMode === "register" ? tr("auth.submit_register") : tr("auth.submit_login");
    el.authPassword.setAttribute(
      "autocomplete",
      state.authMode === "register" ? "new-password" : "current-password"
    );
    if (state.authMode === "register") {
      el.authPassword.setAttribute("minlength", "8");
    } else {
      el.authPassword.removeAttribute("minlength");
    }
    if (el.authLangSelect) {
      el.authLangSelect.value = currentLang();
    }
    el.firstAdminNotice.classList.toggle(
      "hidden",
      !(state.authMode === "register" && !state.hasUsers)
    );
    clearAuthError();
    el.authOverlay.classList.remove("hidden");
    el.authUsername.focus();
  }

  function closeAuthModal() {
    el.authOverlay.classList.add("hidden");
    el.authPassword.value = "";
    clearAuthError();
  }

  function renderAccountCard() {
    if (!state.user) {
      el.accountCard.classList.add("hidden");
      el.adminTabBtn.classList.add("hidden");
      renderWelcomeGreeting();
      renderModelPicker();
      renderThinkingToggle();
      return;
    }

    const u = state.user;
    el.accountCard.classList.remove("hidden");
    el.accountUsername.textContent = u.username;
    renderWelcomeGreeting();

    const roleMeta = ROLE_META[u.role] || { label: u.role, icon: "user" };
    el.accountRoleBadge.className = `role-pill role-${u.role}`;
    setButtonIconText(el.accountRoleBadge, roleMeta.icon, roleMeta.label, "ui-icon-xs");

    el.accountProBadge.classList.toggle("hidden", u.plan !== "pro");
    el.adminTabBtn.classList.toggle("hidden", u.role !== "admin");

    updateSidebarQuotaBadge();

    enforceAllowedModeForCurrentUser();
    renderSubscriptionPanel();
    renderSearchControls();
    renderModelPicker();
    renderThinkingToggle();
  }

  function formatShortDateTime(isoStr) {
    if (!isoStr) return "—";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr);
    const lang = currentLang();
    const locale = lang === "ru" ? "ru-RU" : lang === "ka" ? "ka-GE" : "en-US";
    return d.toLocaleString(locale, {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function toDatetimeLocalValue(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function fromDatetimeLocalValue(localVal) {
    const clean = String(localVal || "").trim();
    if (!clean) return null;
    const d = new Date(clean);
    if (Number.isNaN(d.getTime())) return null;
    return d.toISOString();
  }

  function formatSubscriptionLabel(userObj) {
    if (!userObj || userObj.plan !== "pro") return "Free";
    if (!userObj.subscription_expires_at) return tr("sub.label_pro_forever");
    return tr("sub.label_pro_until", { date: formatShortDateTime(userObj.subscription_expires_at) });
  }

  function renderSubscriptionPanel() {
    if (!state.user) return;
    const u = state.user;
    const isPro = u.plan === "pro";
    el.planCardFree.classList.toggle("is-current", !isPro);
    el.planCardPro.classList.toggle("is-current", isPro);
    el.freePlanStatus.textContent = isPro ? tr("sub.free_base") : tr("sub.free_current");

    if (el.proPlanStatus) {
      if (isPro) {
        el.proPlanStatus.textContent = u.subscription_expires_at
          ? tr("sub.pro_active_until", { date: formatShortDateTime(u.subscription_expires_at) })
          : tr("sub.pro_active_forever");
      } else {
        el.proPlanStatus.textContent = tr("sub.pro_by_promo");
      }
    }

    if (el.proPromoNotice) {
      el.proPromoNotice.classList.toggle("hidden", isPro);
      el.proPromoNotice.textContent = tr("sub.pro_notice");
    }

    if (el.promoRedeemTitle) {
      el.promoRedeemTitle.textContent = isPro
        ? tr("sub.promo_extend_title")
        : tr("sub.promo_activate_title");
    }
    if (el.promoRedeemSubtitle) {
      el.promoRedeemSubtitle.textContent = isPro
        ? u.subscription_expires_at
          ? tr("sub.promo_extend_sub")
          : tr("sub.promo_forever_sub")
        : tr("sub.promo_activate_sub");
    }

    if (el.subscriptionStatusBanner) {
      const q = u.quota || {};
      const m = q.models || {};
      const quotaDesc = q.unlimited
        ? tr("sub.status_unlimited_all")
        : [
            (m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"])
              ? `1.5 Lite: ${formatModelQuotaText(m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"])}`
              : "",
            m["ilkor-flash"] ? `1.5 Flash: ${formatModelQuotaText(m["ilkor-flash"])}` : "",
            m["ilkor-pro"] ? `1.0 Pro: ${formatModelQuotaText(m["ilkor-pro"])}` : "",
          ]
            .filter(Boolean)
            .join(" \u2022 ") || `${q.used || 0}/${q.limit || 20}`;
      el.subscriptionStatusBanner.textContent = tr("sub.status_banner", {
        plan: formatSubscriptionLabel(u),
        quota: quotaDesc,
      });
    }
  }

  async function submitAuthForm(event) {
    event.preventDefault();
    const username = el.authUsername.value.trim();
    const password = el.authPassword.value;
    clearAuthError();

    if (!username || !password) {
      showAuthError("missing_fields");
      return;
    }
    if (state.authMode === "register") {
      if (!AUTH_USERNAME_RE.test(username)) {
        showAuthError("invalid_username");
        return;
      }
      if (password.length < 8) {
        showAuthError("password_too_short");
        return;
      }
    }

    const endpoint =
      state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    try {
      const data = await apiJson(endpoint, {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      state.user = data.user;
      state.hasUsers = true;
      closeAuthModal();
      renderAccountCard();
      await Promise.all([initializeChats(), loadMemoryFacts()]);
      showToast(tr("auth.welcome_toast", { username: state.user.username }));
    } catch (err) {
      let code = (err && err.errorCode) || "";
      if (!code && err && err.status === 429) code = "rate_limited";
      if (!code && err && err.status >= 500) code = "server_error";
      showAuthError(code, (err && (err.rawError || err.message)) || "");
    }
  }

  async function logout() {
    stopSpeech();
    if (state.isStreaming) stopGeneration();
    try {
      await apiJson("/api/auth/logout", { method: "POST" });
    } catch {
      // Игнорируем ошибку при выходе
    }
    handleSessionExpired();
  }

  async function redeemPromoCode(event) {
    event.preventDefault();
    if (!el.promoCodeInput || !el.promoRedeemMsg) return;
    const code = el.promoCodeInput.value.trim();
    if (!code) return;

    el.promoRedeemMsg.classList.add("hidden");
    el.promoRedeemMsg.classList.remove("is-error");
    if (el.promoRedeemBtn) el.promoRedeemBtn.disabled = true;

    try {
      const data = await apiJson("/api/subscription/promo", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      state.user = data.user;
      el.promoCodeInput.value = "";
      renderAccountCard();
      const successText =
        data.message && !(currentLang() !== "ru" && /[\u0400-\u04FF]/.test(data.message))
          ? data.message
          : tr("sub.promo_success");
      el.promoRedeemMsg.textContent = successText;
      el.promoRedeemMsg.classList.remove("hidden");
      showToast(successText);
    } catch (err) {
      el.promoRedeemMsg.textContent = err.message || tr("sub.promo_err");
      el.promoRedeemMsg.classList.add("is-error");
      el.promoRedeemMsg.classList.remove("hidden");
    } finally {
      if (el.promoRedeemBtn) el.promoRedeemBtn.disabled = false;
    }
  }

  function switchAdminSubtab(subtab) {
    state.adminSubtab = subtab === "promos" ? "promos" : "users";
    el.adminSubtabButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.adminSubtab === state.adminSubtab);
    });
    if (el.adminSubtabUsers) {
      el.adminSubtabUsers.classList.toggle("hidden", state.adminSubtab !== "users");
    }
    if (el.adminSubtabPromos) {
      el.adminSubtabPromos.classList.toggle("hidden", state.adminSubtab !== "promos");
    }
    if (state.adminSubtab === "promos") {
      loadAdminPromos();
    }
  }

  function renderAdminOverview(overview) {
    if (!overview) return;
    state.adminOverview = overview;
    const models = (overview.ollama && overview.ollama.models) || {};
    const flashLite15Info = models["ilkor-1.5-flash-lite"];
    const flashLiteInfo = models["ilkor-ai-flash-lite"];
    const flashInfo = models["ilkor-ai-flash"];
    const proInfo = models["ilkor-ai-pro"];
    const visionInfo = models["ilkor-vision"];

    const pillUpdates = [
      [el.adminOllamaFlashLite15, flashLite15Info, "ilkor-1.5-flash-lite"],
      [el.adminOllamaFlashLite, flashLiteInfo, "ilkor-ai-flash-lite"],
      [el.adminOllamaFlash, flashInfo, "ilkor-ai-flash"],
      [el.adminOllamaPro, proInfo, "ilkor-ai-pro"],
      [el.adminOllamaVision, visionInfo, "ilkor-vision"],
    ];
    pillUpdates.forEach(([pillEl, info, label]) => {
      if (!pillEl) return;
      const ok = Boolean(info && info.online);
      pillEl.className = `engine-pill ${ok ? "online" : "offline"}`;
      const span = pillEl.querySelector("span:last-child");
      if (span) span.textContent = `${label}: ${ok ? "online" : "offline"}`;
    });

    const summary = overview.summary || {};
    if (el.adminStatUsers) el.adminStatUsers.textContent = String(summary.total_users ?? "—");
    if (el.adminStatSubs) el.adminStatSubs.textContent = String(summary.active_subscriptions ?? "—");
    if (el.adminStatMsgs) el.adminStatMsgs.textContent = String(summary.messages_today ?? "—");

    const gl = overview.global_limits || {};
    const glModels = gl.models || {};
    const freeModels = glModels.free || {};
    const proModels = glModels.pro || {};
    if (el.adminLimitFreeLite) {
      el.adminLimitFreeLite.value = String(freeModels["ilkor-1.5-flash-lite"] ?? 100);
    }
    if (el.adminLimitFreeFlash) {
      el.adminLimitFreeFlash.value = String(freeModels["ilkor-flash"] ?? gl.free ?? 20);
    }
    if (el.adminLimitFreePro) {
      el.adminLimitFreePro.value = String(freeModels["ilkor-pro"] ?? 2);
    }
    if (el.adminLimitFreeLite10) {
      el.adminLimitFreeLite10.value = String(freeModels["ilkor-flash-lite"] ?? 60);
    }
    if (el.adminLimitFreeVision) {
      el.adminLimitFreeVision.value = String(freeModels["ilkor-vision"] ?? 20);
    }
    if (el.adminLimitProLite) {
      el.adminLimitProLite.value = String(proModels["ilkor-1.5-flash-lite"] ?? -1);
    }
    if (el.adminLimitProFlash) {
      el.adminLimitProFlash.value = String(proModels["ilkor-flash"] ?? 120);
    }
    if (el.adminLimitProPro) {
      el.adminLimitProPro.value = String(proModels["ilkor-pro"] ?? 40);
    }
    if (el.adminLimitProLite10) {
      el.adminLimitProLite10.value = String(proModels["ilkor-flash-lite"] ?? 300);
    }
    if (el.adminLimitProVision) {
      el.adminLimitProVision.value = String(proModels["ilkor-vision"] ?? 120);
    }
  }

  async function loadAdminOverview() {
    if (!state.user || state.user.role !== "admin") return;
    try {
      const overview = await apiJson("/api/admin/overview");
      renderAdminOverview(overview);
    } catch (err) {
      showToast(err.message || tr("admin.err_load_overview"));
    }
  }

  async function loadAdminDashboard() {
    if (!state.user || state.user.role !== "admin") return;
    await Promise.all([loadAdminOverview(), loadAdminUsers(), loadAdminPromos()]);
  }

  async function loadAdminUsers() {
    if (!state.user || state.user.role !== "admin") return;
    try {
      const params = new URLSearchParams();
      const q = el.adminUserSearch ? el.adminUserSearch.value.trim() : "";
      const plan = el.adminFilterPlan ? el.adminFilterPlan.value : "all";
      const status = el.adminFilterStatus ? el.adminFilterStatus.value : "all";
      if (q) params.set("search", q);
      if (plan && plan !== "all") params.set("plan", plan);
      if (status && status !== "all") params.set("status", status);
      const qs = params.toString();
      const data = await apiJson(`/api/admin/users${qs ? `?${qs}` : ""}`);
      state.adminUsers = data.users || [];
      if (data.summary || data.global_limits) {
        renderAdminOverview({
          ...(state.adminOverview || {}),
          summary: data.summary || (state.adminOverview && state.adminOverview.summary),
          global_limits:
            data.global_limits || (state.adminOverview && state.adminOverview.global_limits),
        });
      }
      renderAdminUsers(state.adminUsers);
    } catch (err) {
      showToast(err.message || tr("admin.err_load_users"));
    }
  }

  async function quickUpdateUserFromRow(u, bodyPayload, successMsg) {
    try {
      const data = await apiJson(`/api/admin/users/${u.id}`, {
        method: "PATCH",
        body: JSON.stringify(bodyPayload),
      });
      if (data.user && data.user.id === state.user.id) {
        state.user = data.user;
        renderAccountCard();
      }
      showToast(successMsg);
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_update_user"));
    }
  }

  function renderAdminUsers(users) {
    el.adminUsersList.innerHTML = "";
    if (!users.length) {
      el.adminUsersList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("admin.users_empty"))}</p>`;
      return;
    }

    users.forEach((u) => {
      const row = document.createElement("div");
      row.className = "admin-user-row admin-user-row-clickable";

      const meta = document.createElement("div");
      meta.className = "admin-user-meta";

      const titleLine = document.createElement("div");
      titleLine.className = "admin-user-title-line";

      const nameEl = document.createElement("strong");
      nameEl.textContent = `${u.username}${u.id === state.user.id ? tr("admin.you_tag") : ""}`;
      titleLine.appendChild(nameEl);

      const rolePill = document.createElement("span");
      rolePill.className = "admin-badge-pill";
      rolePill.textContent = u.role;
      titleLine.appendChild(rolePill);

      const planPill = document.createElement("span");
      planPill.className = `admin-badge-pill ${u.plan === "pro" ? "admin-badge-pro" : ""}`;
      planPill.textContent = formatSubscriptionLabel(u);
      titleLine.appendChild(planPill);

      if (u.is_blocked) {
        const blkPill = document.createElement("span");
        blkPill.className = "admin-badge-pill admin-badge-blocked";
        blkPill.textContent = tr("admin.blocked_badge");
        titleLine.appendChild(blkPill);
      }

      const subLine = document.createElement("span");
      subLine.className = "admin-user-sub";
      const q = u.quota || {};
      const m = q.models || {};
      const fmtUsage = (item, shortName) => {
        if (!item) return "";
        const limTxt = item.unlimited ? "\u221e" : String(item.limit ?? 0);
        return `${shortName}: ${item.used || 0}/${limTxt}`;
      };
      const quotaText = q.unlimited
        ? tr("admin.unlimited_lower")
        : [
            fmtUsage(m["ilkor-1.5-flash-lite"] || m["ilkor-flash-lite"], "Lite"),
            fmtUsage(m["ilkor-flash"], "Flash"),
            fmtUsage(m["ilkor-pro"], "Pro"),
          ]
            .filter(Boolean)
            .join(", ") + (q.is_custom_limit ? tr("admin.custom_suffix") : "");
      const stats = u.stats || {};
      const emailPart = u.email ? `${u.email} \u2022 ` : "";
      const deviceText = u.last_device || tr("admin.device_unknown");
      subLine.textContent = tr("admin.user_row_subline", {
        email: emailPart,
        quota: quotaText,
        chats: stats.chats_count || 0,
        device: deviceText,
      });

      meta.appendChild(titleLine);
      meta.appendChild(subLine);

      const actions = document.createElement("div");
      actions.className = "admin-row-actions";

      const btn30 = document.createElement("button");
      btn30.className = "admin-mini-btn";
      btn30.type = "button";
      btn30.textContent = tr("admin.btn_plus30");
      btn30.title = tr("admin.btn_plus30_title");
      btn30.addEventListener("click", (e) => {
        e.stopPropagation();
        quickUpdateUserFromRow(
          u,
          { extend_days: 30 },
          tr("admin.toast_plus30", { username: u.username })
        );
      });

      const btnResetRow = document.createElement("button");
      btnResetRow.className = "admin-mini-btn";
      btnResetRow.type = "button";
      btnResetRow.textContent = tr("admin.btn_reset_row");
      btnResetRow.title = tr("admin.btn_reset_row_title");
      btnResetRow.addEventListener("click", async (e) => {
        e.stopPropagation();
        try {
          const res = await apiJson(`/api/admin/users/${u.id}/reset-quota`, { method: "POST" });
          if (res.user && res.user.id === state.user.id) {
            state.user = res.user;
            renderAccountCard();
          }
          showToast(tr("admin.toast_reset_row", { username: u.username }));
          loadAdminDashboard();
        } catch (err) {
          showToast(err.message || tr("admin.err_reset_quota"));
        }
      });

      const btnDetails = document.createElement("button");
      btnDetails.className = "admin-mini-btn";
      btnDetails.type = "button";
      btnDetails.textContent = tr("admin.btn_manage");
      btnDetails.addEventListener("click", (e) => {
        e.stopPropagation();
        openAdminUserModal(u.id);
      });

      const select = document.createElement("select");
      select.className = "admin-role-select";
      select.setAttribute("aria-label", tr("admin.role_aria", { username: u.username }));
      [
        { value: "user", label: tr("admin.role_user_opt") },
        { value: "admin", label: tr("admin.role_admin_opt") },
      ].forEach((opt) => {
        const o = document.createElement("option");
        o.value = opt.value;
        o.textContent = opt.label;
        if (opt.value === u.role) o.selected = true;
        select.appendChild(o);
      });

      select.addEventListener("click", (e) => e.stopPropagation());
      select.addEventListener("change", async (e) => {
        e.stopPropagation();
        const nextRole = select.value;
        try {
          const updated = await apiJson(`/api/admin/users/${u.id}/role`, {
            method: "PATCH",
            body: JSON.stringify({ role: nextRole }),
          });
          if (u.id === state.user.id) {
            state.user = updated.user;
            renderAccountCard();
          }
          showToast(tr("admin.toast_role_changed", { username: u.username, role: nextRole }));
          loadAdminDashboard();
        } catch (err) {
          showToast(err.message || tr("admin.err_change_role"));
          select.value = u.role;
        }
      });

      actions.appendChild(btn30);
      actions.appendChild(select);
      actions.appendChild(btnResetRow);
      actions.appendChild(btnDetails);

      row.addEventListener("click", () => openAdminUserModal(u.id));
      row.appendChild(meta);
      row.appendChild(actions);
      el.adminUsersList.appendChild(row);
    });
  }

  function populateAdminUserModal(u) {
    if (!u) return;
    state.adminSelectedUser = u;
    if (el.adminModalUsername) {
      el.adminModalUsername.textContent = `${u.username}${u.id === state.user.id ? tr("admin.you_tag") : ""}`;
    }
    if (el.adminModalBadges) {
      el.adminModalBadges.innerHTML = "";
      const roleB = document.createElement("span");
      roleB.className = "admin-badge-pill";
      roleB.textContent = u.role;
      const planB = document.createElement("span");
      planB.className = `admin-badge-pill ${u.plan === "pro" ? "admin-badge-pro" : ""}`;
      planB.textContent = formatSubscriptionLabel(u);
      el.adminModalBadges.appendChild(roleB);
      el.adminModalBadges.appendChild(planB);
      if (u.is_blocked) {
        const blkB = document.createElement("span");
        blkB.className = "admin-badge-pill admin-badge-blocked";
        blkB.textContent = tr("admin.blocked_badge");
        el.adminModalBadges.appendChild(blkB);
      }
    }

    const stats = u.stats || {};
    const q = u.quota || {};
    if (el.adminDetailCreated) el.adminDetailCreated.textContent = formatShortDateTime(u.created_at);
    if (el.adminDetailActive) {
      el.adminDetailActive.textContent = formatShortDateTime(
        stats.last_active_at || u.last_active_at || u.created_at
      );
    }
    if (el.adminDetailMsgs) {
      const todayUsed = stats.messages_today ?? q.used ?? 0;
      const totalMsgs = stats.total_messages ?? todayUsed;
      el.adminDetailMsgs.textContent = `${todayUsed} / ${totalMsgs}`;
    }
    if (el.adminDetailChats) el.adminDetailChats.textContent = String(stats.chats_count || 0);
    if (el.adminDetailSub) el.adminDetailSub.textContent = formatSubscriptionLabel(u);
    if (el.adminDetailDevice) {
      el.adminDetailDevice.textContent = u.last_device || tr("admin.device_unknown");
    }
    if (el.adminDetailModelUsage) {
      el.adminDetailModelUsage.innerHTML = "";
      const qModels = q.models || {};
      const order = [
        ["ilkor-1.5-flash-lite", "1.5 Flash-Lite"],
        ["ilkor-flash", "1.5 Flash"],
        ["ilkor-pro", "1.0 Pro"],
        ["ilkor-flash-lite", "1.0 Flash-Lite"],
        ["ilkor-vision", "Ilkor Vision"],
      ];
      order.forEach(([mid, label]) => {
        const mq = qModels[mid] || { used: 0, limit: null, unlimited: false };
        const chip = document.createElement("div");
        chip.className = "admin-model-usage-chip";
        const nameEl = document.createElement("span");
        nameEl.textContent = label;
        const valEl = document.createElement("strong");
        valEl.textContent = mq.unlimited
          ? `${mq.used || 0} / ${tr("model.unlimited")}`
          : `${mq.used || 0} / ${mq.limit ?? 0}`;
        chip.appendChild(nameEl);
        chip.appendChild(valEl);
        el.adminDetailModelUsage.appendChild(chip);
      });
    }

    if (el.adminEditPlan) el.adminEditPlan.value = u.plan || "free";
    if (el.adminEditExpires) el.adminEditExpires.value = toDatetimeLocalValue(u.subscription_expires_at);
    if (el.adminEditRole) el.adminEditRole.value = u.role || "user";
    if (el.adminEditEmail) el.adminEditEmail.value = u.email || "";
    const customModels = u.custom_model_limits || {};
    const customInputs = [
      [el.adminEditCustomLite, "ilkor-1.5-flash-lite"],
      [el.adminEditCustomFlash, "ilkor-flash"],
      [el.adminEditCustomPro, "ilkor-pro"],
      [el.adminEditCustomLite10, "ilkor-flash-lite"],
      [el.adminEditCustomVision, "ilkor-vision"],
    ];
    customInputs.forEach(([inputEl, mid]) => {
      if (!inputEl) return;
      if (customModels[mid] !== undefined && customModels[mid] !== null) {
        inputEl.value = String(customModels[mid]);
      } else if (u.custom_daily_limit !== null && u.custom_daily_limit !== undefined) {
        inputEl.value = String(u.custom_daily_limit);
      } else {
        inputEl.value = "";
      }
    });
    if (el.adminEditAllowPro) el.adminEditAllowPro.checked = Boolean(u.has_pro_access);
    if (el.adminEditAllowWeb) el.adminEditAllowWeb.checked = u.allow_web_search !== false;
    if (el.adminEditAllowFiles) el.adminEditAllowFiles.checked = u.allow_file_upload !== false;
    if (el.adminToggleBlockBtn) {
      el.adminToggleBlockBtn.textContent = u.is_blocked
        ? tr("admin.unblock_account")
        : tr("admin.block_account");
    }
  }

  async function openAdminUserModal(userId) {
    if (!el.adminUserModal) return;
    try {
      const data = await apiJson(`/api/admin/users/${userId}`);
      if (!data.user) return;
      populateAdminUserModal(data.user);
      el.adminUserModal.classList.remove("hidden");
    } catch (err) {
      showToast(err.message || tr("admin.err_load_user"));
    }
  }

  function closeAdminUserModal() {
    if (!el.adminUserModal) return;
    el.adminUserModal.classList.add("hidden");
    state.adminSelectedUser = null;
  }

  async function applyQuickSubscription(action) {
    const target = state.adminSelectedUser;
    if (!target) return;
    let body = {};
    let msg = tr("admin.toast_sub_updated");
    if (action === "plus7") {
      body = { extend_days: 7 };
      msg = tr("admin.toast_sub_plus7", { username: target.username });
    } else if (action === "plus30") {
      body = { extend_days: 30 };
      msg = tr("admin.toast_sub_plus30", { username: target.username });
    } else if (action === "plus365") {
      body = { extend_days: 365 };
      msg = tr("admin.toast_sub_plus365", { username: target.username });
    } else if (action === "permanent") {
      body = { permanent: true };
      msg = tr("admin.toast_sub_permanent", { username: target.username });
    } else if (action === "free") {
      body = { reset_to_free: true };
      msg = tr("admin.toast_sub_free", { username: target.username });
    }

    try {
      const data = await apiJson(`/api/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      populateAdminUserModal(data.user);
      if (data.user.id === state.user.id) {
        state.user = data.user;
        renderAccountCard();
      }
      showToast(msg);
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_update_sub"));
    }
  }

  async function saveAdminUserDetails() {
    const target = state.adminSelectedUser;
    if (!target) return;

    const parseOptionalLimit = (inputEl) => {
      if (!inputEl) return undefined;
      const raw = inputEl.value.trim();
      if (raw === "") return null;
      const val = parseInt(raw, 10);
      if (!Number.isFinite(val) || val < -1 || val > 100000) {
        throw new Error("invalid_custom_limit");
      }
      return val;
    };

    let customModelLimitsPayload = {};
    try {
      const liteVal = parseOptionalLimit(el.adminEditCustomLite);
      const flashVal = parseOptionalLimit(el.adminEditCustomFlash);
      const proVal = parseOptionalLimit(el.adminEditCustomPro);
      const lite10Val = parseOptionalLimit(el.adminEditCustomLite10);
      const visionVal = parseOptionalLimit(el.adminEditCustomVision);
      if (liteVal !== undefined && liteVal !== null) customModelLimitsPayload["ilkor-1.5-flash-lite"] = liteVal;
      if (flashVal !== undefined && flashVal !== null) customModelLimitsPayload["ilkor-flash"] = flashVal;
      if (proVal !== undefined && proVal !== null) customModelLimitsPayload["ilkor-pro"] = proVal;
      if (lite10Val !== undefined && lite10Val !== null) customModelLimitsPayload["ilkor-flash-lite"] = lite10Val;
      if (visionVal !== undefined && visionVal !== null) customModelLimitsPayload["ilkor-vision"] = visionVal;
    } catch {
      showToast(tr("admin.err_custom_limits_int"));
      return;
    }

    const chosenPlan = el.adminEditPlan ? el.adminEditPlan.value : target.plan;
    const chosenExpires =
      chosenPlan === "pro" && el.adminEditExpires
        ? fromDatetimeLocalValue(el.adminEditExpires.value)
        : null;

    const payload = {
      plan: chosenPlan,
      subscription_expires_at: chosenExpires,
      role: el.adminEditRole ? el.adminEditRole.value : target.role,
      email: el.adminEditEmail ? el.adminEditEmail.value.trim() || null : target.email,
      custom_daily_limit: null,
      custom_model_limits: customModelLimitsPayload,
      allow_pro: el.adminEditAllowPro ? el.adminEditAllowPro.checked : true,
      allow_web_search: el.adminEditAllowWeb ? el.adminEditAllowWeb.checked : true,
      allow_file_upload: el.adminEditAllowFiles ? el.adminEditAllowFiles.checked : true,
    };

    try {
      const data = await apiJson(`/api/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      populateAdminUserModal(data.user);
      if (data.user.id === state.user.id) {
        state.user = data.user;
        renderAccountCard();
      }
      showToast(tr("admin.toast_user_saved", { username: data.user.username }));
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_save_user"));
    }
  }

  async function resetSelectedUserQuota() {
    const target = state.adminSelectedUser;
    if (!target) return;
    try {
      const data = await apiJson(`/api/admin/users/${target.id}/reset-quota`, {
        method: "POST",
      });
      populateAdminUserModal(data.user);
      if (data.user.id === state.user.id) {
        state.user = data.user;
        renderAccountCard();
      }
      showToast(tr("admin.toast_user_reset", { username: data.user.username }));
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_reset_user"));
    }
  }

  async function toggleSelectedUserBlock() {
    const target = state.adminSelectedUser;
    if (!target) return;
    const nextBlocked = !target.is_blocked;
    try {
      const data = await apiJson(`/api/admin/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_blocked: nextBlocked }),
      });
      populateAdminUserModal(data.user);
      showToast(
        nextBlocked
          ? tr("admin.toast_user_blocked", { username: data.user.username })
          : tr("admin.toast_user_unblocked", { username: data.user.username })
      );
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_toggle_block"));
    }
  }

  async function saveGlobalLimits(event) {
    event.preventDefault();
    const fields = [
      [el.adminLimitFreeLite, "free", "ilkor-1.5-flash-lite"],
      [el.adminLimitFreeFlash, "free", "ilkor-flash"],
      [el.adminLimitFreePro, "free", "ilkor-pro"],
      [el.adminLimitFreeLite10, "free", "ilkor-flash-lite"],
      [el.adminLimitFreeVision, "free", "ilkor-vision"],
      [el.adminLimitProLite, "pro", "ilkor-1.5-flash-lite"],
      [el.adminLimitProFlash, "pro", "ilkor-flash"],
      [el.adminLimitProPro, "pro", "ilkor-pro"],
      [el.adminLimitProLite10, "pro", "ilkor-flash-lite"],
      [el.adminLimitProVision, "pro", "ilkor-vision"],
    ];
    const modelLimits = { free: {}, pro: {} };
    for (const [inputEl, tier, mid] of fields) {
      if (!inputEl) continue;
      const val = parseInt(inputEl.value.trim(), 10);
      if (!Number.isFinite(val) || val < -1 || val > 100000) {
        showToast(tr("admin.err_limits_int"));
        return;
      }
      modelLimits[tier][mid] = val;
    }
    try {
      await apiJson("/api/admin/settings/limits", {
        method: "PATCH",
        body: JSON.stringify({ model_limits: modelLimits }),
      });
      showToast(tr("admin.toast_limits_updated"));
      const me = await apiJson("/api/auth/me");
      if (me && me.user) {
        state.user = me.user;
        renderAccountCard();
      }
      loadAdminDashboard();
    } catch (err) {
      showToast(err.message || tr("admin.err_save_limits"));
    }
  }

  async function loadAdminPromos() {
    if (!state.user || state.user.role !== "admin") return;
    try {
      const data = await apiJson("/api/admin/promos");
      state.adminPromos = data.promos || [];
      renderAdminPromos(state.adminPromos);
    } catch (err) {
      showToast(err.message || tr("admin.err_load_promos"));
    }
  }

  function renderAdminPromos(promos) {
    if (!el.adminPromosList) return;
    el.adminPromosList.innerHTML = "";
    if (!promos.length) {
      el.adminPromosList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("admin.promos_empty"))}</p>`;
      return;
    }

    promos.forEach((p) => {
      const row = document.createElement("div");
      row.className = "admin-promo-row";

      const meta = document.createElement("div");
      meta.className = "admin-user-meta";

      const top = document.createElement("div");
      top.className = "admin-user-title-line";

      const codeSpan = document.createElement("span");
      codeSpan.className = "promo-code-chip";
      codeSpan.textContent = p.code;
      top.appendChild(codeSpan);

      const planBadge = document.createElement("span");
      planBadge.className = `admin-badge-pill ${p.plan === "pro" ? "admin-badge-pro" : ""}`;
      planBadge.textContent =
        p.plan === "pro"
          ? p.duration_days
            ? tr("admin.promo_badge_days", { days: p.duration_days })
            : tr("admin.promo_badge_forever")
          : "FREE";
      top.appendChild(planBadge);

      const statusBadge = document.createElement("span");
      statusBadge.className = `admin-badge-pill ${p.is_active ? "" : "admin-badge-blocked"}`;
      statusBadge.textContent = p.is_active
        ? tr("admin.promo_status_active")
        : p.is_expired
        ? tr("admin.promo_status_expired")
        : tr("admin.promo_status_exhausted");
      top.appendChild(statusBadge);

      const sub = document.createElement("span");
      sub.className = "admin-user-sub";
      const expText = p.expires_at
        ? tr("admin.promo_exp_part", { date: formatShortDateTime(p.expires_at) })
        : "";
      sub.textContent = tr("admin.promo_uses", {
        used: p.used_count,
        max: p.max_uses,
        exp: expText,
      });

      meta.appendChild(top);
      meta.appendChild(sub);

      const actions = document.createElement("div");
      actions.className = "admin-row-actions";

      const copyBtn = document.createElement("button");
      copyBtn.className = "admin-mini-btn";
      copyBtn.type = "button";
      copyBtn.textContent = tr("admin.copy");
      copyBtn.addEventListener("click", async () => {
        const ok = await copyToClipboard(p.code);
        showToast(ok ? tr("admin.toast_promo_copied", { code: p.code }) : tr("admin.toast_promo_copy_err"));
      });

      const delBtn = document.createElement("button");
      delBtn.className = "danger-outline-btn";
      delBtn.type = "button";
      delBtn.textContent = tr("admin.delete");
      delBtn.addEventListener("click", async () => {
        try {
          await apiJson(`/api/admin/promos/${p.id}`, { method: "DELETE" });
          showToast(tr("admin.toast_promo_deleted", { code: p.code }));
          loadAdminPromos();
          loadAdminOverview();
        } catch (err) {
          showToast(err.message || tr("admin.err_del_promo"));
        }
      });

      actions.appendChild(copyBtn);
      actions.appendChild(delBtn);

      row.appendChild(meta);
      row.appendChild(actions);
      el.adminPromosList.appendChild(row);
    });
  }

  function generateRandomPromoIntoInput() {
    if (!el.adminPromoCode) return;
    const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    const seg = () =>
      Array.from({ length: 4 }, () => chars[Math.floor(Math.random() * chars.length)]).join("");
    el.adminPromoCode.value = `ILKOR-${seg()}-${seg()}`;
  }

  async function submitCreatePromo(event) {
    event.preventDefault();
    if (!el.adminPromoForm) return;
    const code = el.adminPromoCode ? el.adminPromoCode.value.trim() : "";
    const plan = el.adminPromoPlan ? el.adminPromoPlan.value : "pro";
    const daysRaw = el.adminPromoDays ? el.adminPromoDays.value.trim() : "";
    const maxUses = parseInt((el.adminPromoMaxUses && el.adminPromoMaxUses.value) || "1", 10);
    const expiresIso = el.adminPromoExpires ? fromDatetimeLocalValue(el.adminPromoExpires.value) : null;

    const payload = {
      code: code || null,
      plan,
      duration_days: daysRaw === "" ? null : parseInt(daysRaw, 10),
      max_uses: Number.isFinite(maxUses) ? maxUses : 1,
      expires_at: expiresIso,
    };

    try {
      const data = await apiJson("/api/admin/promos", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (el.adminPromoCode) el.adminPromoCode.value = "";
      if (el.adminPromoExpires) el.adminPromoExpires.value = "";
      showToast(tr("admin.toast_promo_created", { code: data.promo.code }));
      loadAdminPromos();
      loadAdminOverview();
    } catch (err) {
      showToast(err.message || tr("admin.err_create_promo"));
    }
  }

  // ==========================================================================
  // 3. МОДАЛЬНОЕ ОКНО НАСТРОЕК И ГЛОБАЛЬНАЯ ПАМЯТЬ
  // ==========================================================================
  function openSettingsModal(tabName = "interface") {
    el.settingsModal.classList.remove("hidden");
    switchSettingsTab(tabName);
  }

  function closeSettingsModal() {
    closeAdminUserModal();
    el.settingsModal.classList.add("hidden");
  }

  function switchSettingsTab(tabName) {
    el.modalTabButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.settingsTab === tabName);
    });
    if (el.settingsModalCard) {
      el.settingsModalCard.classList.toggle("modal-card-wide", tabName === "admin");
    }
    if (el.tabInterface) el.tabInterface.classList.toggle("hidden", tabName !== "interface");
    if (el.tabMemory) el.tabMemory.classList.toggle("hidden", tabName !== "memory");
    if (el.tabSubscription) el.tabSubscription.classList.toggle("hidden", tabName !== "subscription");
    if (el.tabTts) el.tabTts.classList.toggle("hidden", tabName !== "tts");
    if (el.tabAdmin) el.tabAdmin.classList.toggle("hidden", tabName !== "admin");

    if (tabName === "interface") {
      if (el.interfaceLangSelect) el.interfaceLangSelect.value = currentLang();
      applyTheme(state.theme, false);
    }
    if (tabName === "memory") loadMemoryFacts();
    if (tabName === "subscription") renderSubscriptionPanel();
    if (tabName === "admin") loadAdminDashboard();
  }

  async function loadMemoryFacts() {
    if (!state.user) return;
    try {
      const data = await apiJson("/api/memory");
      state.memoryFacts = Array.isArray(data.facts) ? data.facts : [];
      renderMemoryList();
    } catch {
      // Ignore background memory load errors
    }
  }

  function renderMemoryList() {
    el.memoryList.innerHTML = "";
    if (!state.memoryFacts.length) {
      el.memoryList.innerHTML = `<p class="empty-hint">${escapeHtml(tr("memory.empty"))}</p>`;
      return;
    }

    state.memoryFacts.forEach((item) => {
      const row = document.createElement("div");
      row.className = "memory-item";

      const body = document.createElement("div");
      body.className = "memory-item-body";

      const catTag = document.createElement("span");
      catTag.className = "memory-cat-tag";
      catTag.textContent = getCategoryLabel(item.category);

      const textSpan = document.createElement("span");
      textSpan.className = "memory-fact-text";
      textSpan.textContent = item.fact;

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "icon-btn";
      delBtn.title = tr("memory.delete_title");
      delBtn.setAttribute("aria-label", tr("memory.delete_title"));
      delBtn.appendChild(createSvgIcon("x", "ui-icon-xs"));
      delBtn.addEventListener("click", () => deleteMemoryFact(item.id));

      body.appendChild(catTag);
      body.appendChild(textSpan);
      row.appendChild(body);
      row.appendChild(delBtn);
      el.memoryList.appendChild(row);
    });
  }

  async function addMemoryFactManually(event) {
    event.preventDefault();
    const fact = el.memoryFactInput.value.trim();
    if (!fact) return;
    try {
      const res = await apiJson("/api/memory", {
        method: "POST",
        body: JSON.stringify({ fact, category: "general" }),
      });
      el.memoryFactInput.value = "";
      if (res.duplicate) {
        showToast(tr("memory.toast_duplicate"));
      } else {
        showToast(tr("memory.toast_saved"));
      }
      await loadMemoryFacts();
    } catch (err) {
      showToast(err.message || tr("memory.toast_add_err"));
    }
  }

  async function deleteMemoryFact(factId) {
    try {
      await apiJson(`/api/memory/${factId}`, { method: "DELETE" });
      state.memoryFacts = state.memoryFacts.filter((f) => f.id !== factId);
      renderMemoryList();
    } catch (err) {
      showToast(err.message || tr("memory.toast_del_err"));
    }
  }

  async function clearAllMemory() {
    try {
      const res = await apiJson("/api/memory", { method: "DELETE" });
      state.memoryFacts = [];
      renderMemoryList();
      showToast(tr("memory.toast_cleared", { count: res.cleared || 0 }));
    } catch (err) {
      showToast(err.message || tr("memory.toast_clear_err"));
    }
  }

  async function rememberMessage(msg, btnEl) {
    if (state.isIncognito) {
      showToast(tr("memory.toast_incognito"));
      return;
    }
    try {
      btnEl.disabled = true;
      const res = await apiJson("/api/memory/extract", {
        method: "POST",
        body: JSON.stringify({
          chat_id: state.activeChatId,
          message_id: msg.id || null,
          assistant_text: msg.content || "",
        }),
      });
      state.memoryFacts = Array.isArray(res.facts) ? res.facts : state.memoryFacts;
      const addedCount = (res.added || []).length;
      if (addedCount > 0) {
        showToast(tr("memory.toast_extracted", { count: addedCount, fact: res.added[0].fact }));
      } else {
        showToast(tr("memory.toast_no_new"));
      }
    } catch (err) {
      showToast(err.message || tr("memory.toast_extract_err"));
    } finally {
      btnEl.disabled = false;
    }
  }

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
        const bodyText = await response.text();
        try {
          const errJson = JSON.parse(bodyText);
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

  // ==========================================================================
  // 8. СТАТУС OLLAMA, ТИХИЙ ФОНОВЫЙ POLLING И УВЕДОМЛЕНИЯ
  // ==========================================================================
  function getBaseOllamaPresentation() {
    const s = state.ollamaStatusState || { kind: "checking" };
    if (s.kind === "checking") {
      return {
        dotClass: "status-dot status-checking",
        text: tr("ollama.checking"),
        title: tr("ollama.checking_title"),
        hint: "Ollama",
      };
    }
    if (s.kind === "online") {
      const missingList = Array.isArray(s.missing) ? s.missing : [];
      return {
        dotClass: "status-dot status-online",
        text: tr("ollama.online_count", { available: s.availableCount, total: s.totalCount }),
        title:
          missingList.length > 0
            ? tr("ollama.missing_models", { url: s.url, missing: missingList.join(", ") })
            : tr("ollama.all_ready", { url: s.url }),
        hint: tr("ollama.online"),
      };
    }
    if (s.kind === "offline") {
      return {
        dotClass: "status-dot status-offline",
        text: tr("ollama.no_response"),
        title: tr("ollama.connect_err", { url: s.url }),
        hint: tr("ollama.offline"),
      };
    }
    return {
      dotClass: "status-dot status-offline",
      text: tr("ollama.backend_down"),
      title: tr("ollama.models_err"),
      hint: tr("ollama.offline_short"),
    };
  }

  function renderOllamaStatus() {
    const base = getBaseOllamaPresentation();
    if (el.modelPickerStatusHint) {
      el.modelPickerStatusHint.textContent = base.hint;
    }
    if (!el.ollamaStatus) return;

    const dot = el.ollamaStatus.querySelector(".status-dot");
    const text = el.ollamaStatus.querySelector(".status-text");
    if (!dot || !text) return;

    const bg = state.activeBgStatus || { activeGenerations: 0, bgTasksCount: 0 };
    if (bg.activeGenerations > 0) {
      dot.className = "status-dot status-busy";
      text.textContent =
        bg.activeGenerations > 1
          ? tr("ollama.generating_count", { count: bg.activeGenerations })
          : tr("ollama.generating_single");
      el.ollamaStatus.title = tr("ollama.active_gens_title", {
        base: base.title,
        count: bg.activeGenerations,
      });
    } else if (bg.bgTasksCount > 0) {
      dot.className = "status-dot status-busy";
      text.textContent = tr("ollama.bg_processing");
      el.ollamaStatus.title = tr("ollama.bg_tasks_title", {
        base: base.title,
        count: bg.bgTasksCount,
      });
    } else {
      dot.className = base.dotClass;
      text.textContent = base.text;
      el.ollamaStatus.title = base.title;
    }
  }

  async function checkOllamaStatus() {
    state.ollamaStatusState = { kind: "checking", availableCount: 0, totalCount: 0, missing: [], url: "" };
    renderOllamaStatus();

    try {
      const res = await fetch("/api/models");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      state.ollamaOnline = Boolean(data.ollama_online);
      if (Array.isArray(data.models) && data.models.length > 0) {
        state.availableModels = data.models;
      }
      state.teaserModels = Array.isArray(data.teaser_models) ? data.teaser_models : [];
      if (data.user_quota && state.user) {
        state.user.quota = data.user_quota;
      }

      if (data.ollama_online) {
        const availableCount = (data.models || []).filter((m) => m.available).length;
        const totalCount = (data.models || []).length;
        const missing = (data.models || [])
          .filter((m) => !m.available)
          .map((m) => m.name || m.id);
        state.ollamaStatusState = {
          kind: "online",
          availableCount,
          totalCount,
          missing,
          url: data.ollama_url || "",
        };
      } else {
        state.ollamaStatusState = {
          kind: "offline",
          availableCount: 0,
          totalCount: 0,
          missing: [],
          url: data.ollama_url || "",
        };
      }
    } catch {
      state.ollamaOnline = false;
      state.ollamaStatusState = { kind: "error", availableCount: 0, totalCount: 0, missing: [], url: "" };
    }

    state.lastBgStatusKey = "";
    renderOllamaStatus();
    renderModelPicker();
  }

  function applyBackgroundHealthStatus(healthData) {
    if (!healthData) return;
    const activeGenerations = Number(healthData.active_generations) || 0;
    const bgTasksCount = Number(healthData.bg_tasks_count) || 0;
    const langKey = currentLang();
    const statusKey = `${activeGenerations}|${bgTasksCount}|${state.ollamaStatusState.kind}|${langKey}`;
    if (statusKey === state.lastBgStatusKey) {
      return;
    }
    state.lastBgStatusKey = statusKey;
    state.activeBgStatus = { activeGenerations, bgTasksCount };
    renderOllamaStatus();
  }

  async function pollSidebarChatsQuietly() {
    if (!state.user) return;
    if (state.openChatMenuId) return;
    if (el.chatList && el.chatList.querySelector("input")) return;

    const [chatsRes, foldersRes] = await Promise.all([
      fetch("/api/chats", { credentials: "same-origin" }),
      fetch("/api/folders", { credentials: "same-origin" }),
    ]);
    if (chatsRes.status === 401 || foldersRes.status === 401) {
      handleSessionExpired();
      return;
    }
    if (!chatsRes.ok) return;

    const data = await chatsRes.json();
    const incoming = Array.isArray(data.chats) ? [...data.chats] : [];
    sortChatsList(incoming);

    let incomingFolders = state.folders;
    if (foldersRes.ok) {
      const fData = await foldersRes.json();
      incomingFolders = Array.isArray(fData.folders) ? [...fData.folders] : [];
    }

    const chatsChanged = buildChatsFingerprint(incoming) !== buildChatsFingerprint(state.chats);
    const foldersChanged =
      buildFoldersFingerprint(incomingFolders) !== buildFoldersFingerprint(state.folders);

    if (!chatsChanged && !foldersChanged) {
      return;
    }
    if (state.openChatMenuId || (el.chatList && el.chatList.querySelector("input"))) {
      return;
    }

    if (foldersChanged) {
      state.folders = incomingFolders;
    }
    if (chatsChanged) {
      state.chats = incoming;
      if (state.activeChat && state.activeChatId) {
        const updatedSummary = incoming.find((c) => c.id === state.activeChatId);
        if (updatedSummary) {
          state.activeChat.title = updatedSummary.title;
          state.activeChat.is_pinned = Boolean(updatedSummary.is_pinned);
          state.activeChat.folder_id = updatedSummary.folder_id || null;
          if (!state.isIncognito && el.activeChatTitle) {
            el.activeChatTitle.textContent = formatChatTitle(updatedSummary.title);
          }
        }
      }
    }
    renderSidebar();
  }

  async function pollBackgroundHealthQuietly() {
    const res = await fetch("/api/health", { credentials: "same-origin" });
    if (!res.ok) return;
    const healthData = await res.json();
    applyBackgroundHealthStatus(healthData);
    if (!state.ollamaOnline) {
      checkOllamaStatus();
    }
  }

  async function pollWorkspaceUpdates() {
    if (document.hidden || state.isPollingWorkspace) return;
    state.isPollingWorkspace = true;
    try {
      await Promise.allSettled([
        pollSidebarChatsQuietly(),
        pollBackgroundHealthQuietly(),
      ]);
    } finally {
      state.isPollingWorkspace = false;
    }
  }

  function startBackgroundPolling() {
    if (state.bgPollTimer) {
      clearInterval(state.bgPollTimer);
      state.bgPollTimer = null;
    }
    state.bgPollTimer = setInterval(() => {
      if (!document.hidden) {
        pollWorkspaceUpdates();
      }
    }, 7000);
  }

  function showToast(message) {
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = stripLeadingEmojis(message);
    el.toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3800);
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
        const rawWarn = stripLeadingEmojis(statusData.message || "");
        const warnText =
          !rawWarn || (shouldLocalize && hasCyr(rawWarn))
            ? tr("status.search_empty_warning")
            : rawWarn;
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
      const rawMsg = stripLeadingEmojis(statusData.message || "");
      const localizedStageText = stageKeyMap[statusData.stage]
        ? tr(stageKeyMap[statusData.stage])
        : tr("status.generating");
      const preferLocalizedStage =
        statusData.stage === "rewriting" ||
        statusData.stage === "searching" ||
        statusData.stage === "reading" ||
        statusData.stage === "generating";
      let cleanMsg =
        !rawMsg || preferLocalizedStage || (shouldLocalize && hasCyr(rawMsg))
          ? localizedStageText
          : rawMsg;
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
        try {
          const errJson = await response.json();
          if (errJson.detail) detail = normalizeErrorDetail(errJson.detail);
        } catch {
          // Keep fallback error message
        }
        if (response.status === 429 && currentLang() !== "ru" && /[\u0400-\u04FF]/.test(String(detail))) {
          detail = tr("error.quota_exhausted");
        }
        if (response.status === 403) {
          if (currentLang() !== "ru" && /[\u0400-\u04FF]/.test(String(detail)) && String(detail).includes("Pro")) {
            detail = tr("model.pro_restricted_toast");
          }
          showToast(detail);
          openSettingsModal("subscription");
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

  // ==========================================================================
  // 10. ОБРАБОТЧИКИ СОБЫТИЙ И СТАРТ ПРИЛОЖЕНИЯ
  // ==========================================================================
  function autoResizeTextarea() {
    el.chatInput.style.height = "auto";
    const maxHeight = 200;
    const nextHeight = Math.min(el.chatInput.scrollHeight, maxHeight);
    el.chatInput.style.height = `${nextHeight}px`;
    el.chatInput.style.overflowY = el.chatInput.scrollHeight > maxHeight ? "auto" : "hidden";
  }

  function openMobileSidebar() {
    el.sidebar.classList.add("open");
    el.sidebarBackdrop.classList.add("visible");
  }

  function closeMobileSidebar() {
    el.sidebar.classList.remove("open");
    el.sidebarBackdrop.classList.remove("visible");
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

  function bindEvents() {
    el.newChatBtn.addEventListener("click", () => createNewChat(true));
    if (el.shareChatBtn) {
      el.shareChatBtn.addEventListener("click", shareActiveConversation);
    }
    if (el.unshareChatBtn) {
      el.unshareChatBtn.addEventListener("click", unshareActiveConversation);
    }
    if (el.exportMenuTrigger) {
      el.exportMenuTrigger.addEventListener("click", toggleExportMenu);
    }
    if (Array.isArray(el.exportMenuItems)) {
      el.exportMenuItems.forEach((item) => {
        item.addEventListener("click", () => {
          const format = item.dataset.exportFormat;
          closeExportMenu();
          if (format) handleExportFormat(format);
        });
      });
    }
    if (el.incognitoChatBtn) {
      el.incognitoChatBtn.addEventListener("click", enterIncognitoMode);
    }
    if (el.newFolderBtn) {
      el.newFolderBtn.addEventListener("click", () => openFolderModal(null));
    }
    if (el.chatSortSelect) {
      el.chatSortSelect.value = state.chatSort;
      el.chatSortSelect.addEventListener("change", () => {
        const nextSort = el.chatSortSelect.value;
        state.chatSort =
          nextSort === "created" || nextSort === "alpha" ? nextSort : "updated";
        saveSidebarPrefs();
        sortChatsInState();
        closeChatContextMenu();
        renderSidebar();
      });
    }
    if (Array.isArray(el.folderColorButtons)) {
      el.folderColorButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
          setSelectedFolderColor(btn.dataset.folderColor);
        });
      });
    }
    if (el.closeFolderModalBtn) {
      el.closeFolderModalBtn.addEventListener("click", closeFolderModal);
    }
    if (el.folderCancelBtn) {
      el.folderCancelBtn.addEventListener("click", closeFolderModal);
    }
    if (el.folderModal) {
      el.folderModal.addEventListener("click", (event) => {
        if (event.target === el.folderModal) closeFolderModal();
      });
    }
    if (el.folderModalForm) {
      el.folderModalForm.addEventListener("submit", handleFolderModalSubmit);
    }
    if (el.folderDeleteBtn) {
      el.folderDeleteBtn.addEventListener("click", handleFolderDelete);
    }
    if (el.chatList) {
      el.chatList.addEventListener("scroll", () => {
        if (state.openChatMenuId) closeChatContextMenu();
      });
    }
    window.addEventListener("resize", () => {
      if (state.openChatMenuId) closeChatContextMenu();
    });
    if (el.chatSearchInput) {
      el.chatSearchInput.addEventListener("input", handleChatSearchInput);
      el.chatSearchInput.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && el.chatSearchInput.value) {
          event.preventDefault();
          event.stopPropagation();
          clearChatSearch({ focus: true });
        }
      });
    }
    if (el.chatSearchClear) {
      el.chatSearchClear.addEventListener("click", () => clearChatSearch({ focus: true }));
    }
    if (el.exitIncognitoBtn) {
      el.exitIncognitoBtn.addEventListener("click", exitIncognitoMode);
    }
    if (el.refreshStatusBtn) {
      el.refreshStatusBtn.addEventListener("click", checkOllamaStatus);
    }
    el.mobileMenuBtn.addEventListener("click", openMobileSidebar);
    el.closeSidebarBtn.addEventListener("click", closeMobileSidebar);
    el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);
    el.stopBtn.addEventListener("click", stopGeneration);

    if (el.interfaceLangSelect) {
      el.interfaceLangSelect.value = currentLang();
      el.interfaceLangSelect.addEventListener("change", () => {
        if (typeof window.setLang === "function") {
          window.setLang(el.interfaceLangSelect.value);
        }
      });
    }
    if (el.authLangSelect) {
      el.authLangSelect.value = currentLang();
      el.authLangSelect.addEventListener("change", () => {
        if (typeof window.setLang === "function") {
          window.setLang(el.authLangSelect.value);
        }
      });
    }

    if (Array.isArray(el.themeCards)) {
      el.themeCards.forEach((card) => {
        card.addEventListener("click", () => {
          applyTheme(card.dataset.themeOption, true);
        });
      });
    }

    if (el.modelPickerTrigger) {
      el.modelPickerTrigger.addEventListener("click", toggleModelPicker);
    }

    document.addEventListener("click", (event) => {
      if (state.openChatMenuId && el.chatContextMenu && !el.chatContextMenu.contains(event.target)) {
        const clickedMore =
          event.target && event.target.closest && event.target.closest(".chat-more-btn");
        if (!clickedMore) {
          closeChatContextMenu();
        }
      }
      if (state.exportMenuOpen && el.exportMenu && !el.exportMenu.contains(event.target)) {
        closeExportMenu();
      }
      if (
        state.thinkingDepthPopoverOpen &&
        el.thinkingDepthPicker &&
        !el.thinkingDepthPicker.contains(event.target)
      ) {
        closeThinkingDepthPopover();
      }
      if (!state.modelPickerOpen || !el.modelPicker) return;
      if (!el.modelPicker.contains(event.target)) {
        closeModelPicker();
      } else if (el.modelPickerSecondary && !el.modelPickerSecondary.contains(event.target)) {
        closeSecondarySubmenu();
      }
    });

    if (el.micBtn) {
      el.micBtn.addEventListener("click", toggleVoiceDictation);
    }

    el.webSearchBtn.addEventListener("click", () => {
      if (!userCanUseWebSearch()) {
        showToast(tr("chat.web_disabled"));
        return;
      }
      state.searchMode = state.searchMode === "web" ? "off" : "web";
      saveSettings();
      renderSearchControls();
    });

    el.targetedSearchBtn.addEventListener("click", () => {
      if (!userCanUseWebSearch()) {
        showToast(tr("chat.web_disabled"));
        return;
      }
      state.searchMode = state.searchMode === "targeted" ? "off" : "targeted";
      saveSettings();
      renderSearchControls();
    });

    if (el.thinkingToggleBtn) {
      el.thinkingToggleBtn.addEventListener("click", () => {
        const info = getThinkingStateForCurrentMode();
        if (!info.supported) {
          showToast(info.title);
          return;
        }
        const depthActive = normalizeThinkingLevel(state.thinkingLevel) !== "auto";
        if (depthActive) {
          if (info.enabled) {
            state.thinkingManualOffForDepth = true;
            state.thinkingPrefs[info.modeKey] = false;
          } else {
            state.thinkingManualOffForDepth = false;
            state.thinkingPrefs[info.modeKey] = true;
          }
        } else if (info.modeKey === "auto") {
          const cur = state.thinkingPrefs.auto;
          state.thinkingPrefs.auto = cur === null ? true : cur === true ? false : null;
        } else {
          state.thinkingPrefs[info.modeKey] = !info.enabled;
        }
        saveSettings();
        renderThinkingToggle();
      });
    }

    if (el.thinkingDepthBtn) {
      el.thinkingDepthBtn.addEventListener("click", (event) => {
        const info = getThinkingStateForCurrentMode();
        if (!info.supported) {
          if (event) event.stopPropagation();
          showToast(info.title);
          return;
        }
        toggleThinkingDepthPopover(event);
      });
    }

    el.presetChips.forEach((chip) => {
      chip.addEventListener("click", () => {
        const presetId = chip.dataset.preset;
        if (!presetId) return;
        if (state.selectedPresets.includes(presetId)) {
          state.selectedPresets = state.selectedPresets.filter((p) => p !== presetId);
        } else {
          state.selectedPresets = [...state.selectedPresets, presetId];
        }
        saveSettings();
        renderSearchControls();
      });
    });

    el.customDomainsInput.addEventListener("input", () => {
      state.customDomains = el.customDomainsInput.value;
      saveSettings();
    });

    el.attachFileBtn.addEventListener("click", () => {
      if (!userCanUploadFiles()) {
        showToast(tr("chat.files_disabled"));
        return;
      }
      el.fileUploadInput.click();
    });
    el.fileUploadInput.addEventListener("change", () => {
      handleFilesSelected(el.fileUploadInput.files);
    });

    el.starterCards.forEach((card) => {
      card.addEventListener("click", () => {
        const prompt = card.dataset.prompt || "";
        if (prompt) sendMessage(prompt);
      });
    });

    el.toolStubButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.stub;
        showToast(getStubMessage(key));
      });
    });

    el.chatInput.addEventListener("input", autoResizeTextarea);

    el.chatInput.addEventListener("paste", (event) => {
      const clipboardData = event.clipboardData;
      if (!clipboardData || !clipboardData.items) return;
      const pastedImages = [];
      for (let i = 0; i < clipboardData.items.length; i += 1) {
        const item = clipboardData.items[i];
        if (item.kind === "file" && item.type && item.type.startsWith("image/")) {
          const blob = item.getAsFile();
          if (blob) {
            const ext = item.type === "image/png" ? "png" : item.type === "image/webp" ? "webp" : "jpg";
            const namedFile =
              blob.name && blob.name !== "image.png"
                ? blob
                : new File([blob], `pasted-image-${Date.now()}-${i + 1}.${ext}`, {
                    type: item.type,
                  });
            pastedImages.push(namedFile);
          }
        }
      }
      if (pastedImages.length > 0) {
        event.preventDefault();
        if (!userCanUploadFiles()) {
          showToast(tr("chat.files_disabled"));
          return;
        }
        handleFilesSelected(pastedImages);
      }
    });

    el.chatInput.addEventListener("input", () => {
      state.pendingVoiceInput = false;
      autoResizeTextarea();
    });

    el.chatInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        sendMessage(el.chatInput.value);
      }
    });

    el.chatForm.addEventListener("submit", (event) => {
      event.preventDefault();
      sendMessage(el.chatInput.value);
    });

    // Авторизация
    el.authTabButtons.forEach((btn) => {
      btn.addEventListener("click", () => openAuthModal(btn.dataset.authTab));
    });
    el.authForm.addEventListener("submit", submitAuthForm);
    el.logoutBtn.addEventListener("click", logout);

    // Настройки
    el.openSettingsBtn.addEventListener("click", () => openSettingsModal("interface"));
    el.closeSettingsBtn.addEventListener("click", closeSettingsModal);
    el.settingsModal.addEventListener("click", (e) => {
      if (e.target === el.settingsModal) closeSettingsModal();
    });
    el.modalTabButtons.forEach((btn) => {
      btn.addEventListener("click", () => switchSettingsTab(btn.dataset.settingsTab));
    });
    el.memoryAddForm.addEventListener("submit", addMemoryFactManually);
    el.memoryClearBtn.addEventListener("click", clearAllMemory);
    if (el.promoRedeemForm) {
      el.promoRedeemForm.addEventListener("submit", redeemPromoCode);
    }
    el.adminRefreshBtn.addEventListener("click", loadAdminDashboard);
    if (el.adminLimitsForm) {
      el.adminLimitsForm.addEventListener("submit", saveGlobalLimits);
    }
    el.adminSubtabButtons.forEach((btn) => {
      btn.addEventListener("click", () => switchAdminSubtab(btn.dataset.adminSubtab));
    });
    if (el.adminUserSearch) {
      el.adminUserSearch.addEventListener("input", () => {
        clearTimeout(state.adminSearchTimer);
        state.adminSearchTimer = setTimeout(loadAdminUsers, 220);
      });
    }
    if (el.adminFilterPlan) {
      el.adminFilterPlan.addEventListener("change", loadAdminUsers);
    }
    if (el.adminFilterStatus) {
      el.adminFilterStatus.addEventListener("change", loadAdminUsers);
    }
    if (el.adminPromoGenBtn) {
      el.adminPromoGenBtn.addEventListener("click", generateRandomPromoIntoInput);
    }
    if (el.adminPromoForm) {
      el.adminPromoForm.addEventListener("submit", submitCreatePromo);
    }
    if (el.adminUserModalClose) {
      el.adminUserModalClose.addEventListener("click", closeAdminUserModal);
    }
    if (el.adminUserModal) {
      el.adminUserModal.addEventListener("click", (e) => {
        if (e.target === el.adminUserModal) closeAdminUserModal();
      });
    }
    el.adminQuickSubButtons.forEach((btn) => {
      btn.addEventListener("click", () => applyQuickSubscription(btn.dataset.quickSub));
    });
    if (el.adminSaveUserBtn) {
      el.adminSaveUserBtn.addEventListener("click", saveAdminUserDetails);
    }
    if (el.adminResetQuotaBtn) {
      el.adminResetQuotaBtn.addEventListener("click", resetSelectedUserQuota);
    }
    if (el.adminToggleBlockBtn) {
      el.adminToggleBlockBtn.addEventListener("click", toggleSelectedUserBlock);
    }

    // Озвучка (edge-tts)
    populateVoices();
    el.ttsRateInput.value = String(state.ttsRate);
    el.ttsRateValue.textContent = `${state.ttsRate.toFixed(2).replace(/\.00$/, ".0")}x`;
    el.ttsRateInput.addEventListener("input", () => {
      state.ttsRate = parseFloat(el.ttsRateInput.value) || 1.0;
      el.ttsRateValue.textContent = `${state.ttsRate.toFixed(2).replace(/\.00$/, ".0")}x`;
      saveSettings();
    });
    el.ttsRateInput.addEventListener("change", () => {
      state.ttsRate = parseFloat(el.ttsRateInput.value) || 1.0;
      el.ttsRateValue.textContent = `${state.ttsRate.toFixed(2).replace(/\.00$/, ".0")}x`;
      saveSettings();
      restartActiveSpeechIfRunning();
    });

    const handleVoiceChange = (selectEl) => {
      state.ttsVoice = selectEl.value || "auto";
      if (el.ttsVoiceSelect) el.ttsVoiceSelect.value = state.ttsVoice;
      if (el.ttsQuickVoice) el.ttsQuickVoice.value = state.ttsVoice;
      saveSettings();
      restartActiveSpeechIfRunning();
    };
    el.ttsVoiceSelect.addEventListener("change", () => handleVoiceChange(el.ttsVoiceSelect));
    el.ttsQuickVoice.addEventListener("change", () => handleVoiceChange(el.ttsQuickVoice));

    el.ttsTestBtn.addEventListener("click", () =>
      speakText(tr("tts.test_phrase"), "__test__")
    );
    el.ttsStopTestBtn.addEventListener("click", stopSpeech);
    if (el.ttsPauseBtn) {
      el.ttsPauseBtn.addEventListener("click", togglePauseSpeech);
    }
    el.ttsStopBtn.addEventListener("click", stopSpeech);

    // Живой предпросмотр (Canvas Drawer)
    if (el.canvasCloseBtn) {
      el.canvasCloseBtn.addEventListener("click", closeCanvasDrawer);
    }
    el.canvasTabButtons.forEach((btn) => {
      btn.addEventListener("click", () => setCanvasTab(btn.dataset.canvasTab));
    });
    el.canvasViewportButtons.forEach((btn) => {
      btn.addEventListener("click", () => setCanvasViewport(btn.dataset.canvasViewport));
    });
    if (el.canvasReloadBtn) {
      el.canvasReloadBtn.addEventListener("click", reloadCanvasPreview);
    }
    if (el.canvasDownloadBtn) {
      el.canvasDownloadBtn.addEventListener("click", downloadCanvasHtml);
    }
    if (el.canvasCopyCodeBtn) {
      el.canvasCopyCodeBtn.addEventListener("click", async () => {
        if (!state.canvasHtml) return;
        const copied = await copyToClipboard(state.canvasHtml);
        if (copied) {
          setButtonIconText(el.canvasCopyCodeBtn, "check", tr("canvas.copied"), "ui-icon-xs");
          el.canvasCopyCodeBtn.classList.add("copied");
          setTimeout(() => {
            el.canvasCopyCodeBtn.textContent = tr("canvas.copy_code");
            el.canvasCopyCodeBtn.classList.remove("copied");
          }, 1600);
        } else {
          showToast(tr("chat.copy_code_err"));
        }
      });
    }

    document.addEventListener("keydown", (event) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        !event.altKey &&
        (event.code === "KeyK" || String(event.key || "").toLowerCase() === "k")
      ) {
        if (!state.user || !el.chatSearchInput) return;
        const blockingModalOpen =
          (el.settingsModal && !el.settingsModal.classList.contains("hidden")) ||
          (el.authOverlay && !el.authOverlay.classList.contains("hidden")) ||
          (el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) ||
          (el.folderModal && !el.folderModal.classList.contains("hidden"));
        if (blockingModalOpen) return;
        event.preventDefault();
        openMobileSidebar();
        el.chatSearchInput.focus();
        el.chatSearchInput.select();
        return;
      }
      if (event.key !== "Escape") return;
      if (el.folderModal && !el.folderModal.classList.contains("hidden")) {
        closeFolderModal();
        return;
      }
      if (el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) {
        closeAdminUserModal();
        return;
      }
      if (state.openChatMenuId) {
        closeChatContextMenu();
        return;
      }
      if (state.exportMenuOpen) {
        closeExportMenu();
        return;
      }
      if (state.modelPickerOpen) {
        closeModelPicker();
        return;
      }
      if (state.thinkingDepthPopoverOpen) {
        closeThinkingDepthPopover();
        return;
      }
      const modalOpen =
        (el.settingsModal && !el.settingsModal.classList.contains("hidden")) ||
        (el.authOverlay && !el.authOverlay.classList.contains("hidden"));
      if (!modalOpen && state.canvasOpen) {
        closeCanvasDrawer();
      }
    });

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && state.user) {
        pollWorkspaceUpdates();
      }
    });

    window.addEventListener("ilkor:langchange", refreshLocalizedUI);
  }

  function refreshLocalizedUI() {
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }
    if (el.chatInput) {
      el.chatInput.placeholder = tr("composer.placeholder");
    }
    if (el.interfaceLangSelect) {
      el.interfaceLangSelect.value = currentLang();
    }
    if (el.authLangSelect) {
      el.authLangSelect.value = currentLang();
    }
    applyTheme(state.theme, false);
    renderWelcomeGreeting();
    renderIncognitoUI();
    state.lastBgStatusKey = "";
    renderOllamaStatus();
    populateVoices();
    syncSpeechButtonsUI();
    syncMicButtonUI();
    renderAttachmentsBar();
    renderSearchControls();
    renderSidebar();

    if (state.user) {
      renderAccountCard();
      renderMemoryList();
      if (state.adminOverview) renderAdminOverview(state.adminOverview);
      if (Array.isArray(state.adminUsers) && state.adminUsers.length > 0) {
        renderAdminUsers(state.adminUsers);
      } else if (el.adminUsersList && state.user.role === "admin") {
        renderAdminUsers(state.adminUsers || []);
      }
      if (Array.isArray(state.adminPromos) && state.user.role === "admin") {
        renderAdminPromos(state.adminPromos);
      }
      if (state.adminSelectedUser && el.adminUserModal && !el.adminUserModal.classList.contains("hidden")) {
        populateAdminUserModal(state.adminSelectedUser);
      }
    }

    if (el.authOverlay && !el.authOverlay.classList.contains("hidden")) {
      el.authSubmitBtn.textContent =
        state.authMode === "register" ? tr("auth.submit_register") : tr("auth.submit_login");
      refreshAuthErrorText();
    }

    if (!state.isStreaming) {
      renderActiveChat();
    }
  }

  async function bootstrap() {
    initTheme();
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }
    if (el.chatInput) {
      el.chatInput.placeholder = tr("composer.placeholder");
    }
    loadSettings();
    bindEvents();
    renderIncognitoUI();
    renderOllamaStatus();
    renderSearchControls();
    renderWelcomeGreeting();
    autoResizeTextarea();
    checkOllamaStatus();
    startBackgroundPolling();

    try {
      const auth = await apiJson("/api/auth/status");
      state.hasUsers = Boolean(auth.has_users);
      if (auth.authenticated && auth.user) {
        state.user = auth.user;
        renderAccountCard();
        await Promise.all([initializeChats(), loadMemoryFacts()]);
      } else {
        openAuthModal(state.hasUsers ? "login" : "register");
        if (auth.blocked) {
          showAuthError("account_blocked");
        }
      }
    } catch (err) {
      openAuthModal("login");
      if (err && err.status === 404) {
        showAuthError("", "", "auth.err_old_server");
        showToast(tr("auth.err_old_server"));
      } else {
        const msg = (err && err.message) || tr("auth.err_status_check");
        showAuthError(
          (err && err.errorCode) || "",
          err && err.message ? err.message : "",
          err && err.message ? "" : "auth.err_status_check"
        );
        showToast(msg);
      }
    }
  }

  bootstrap();
})();
