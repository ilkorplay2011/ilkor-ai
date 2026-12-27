/* Ilkor AI — Общие константы, SVG-иконки, state, DOM-ссылки, настройки, API и статус Ollama. */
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
  activeSettingsTab: "interface",
  settingsNavOpen: false,
  adminSubtab: "users",
  adminLogs: [],
  adminLogsTotal: 0,
  adminLogsLoading: false,
  adminLogsSearchTimer: null,
  adminUsers: [],
  adminPromos: [],
  adminSelectedUser: null,
  adminOverview: null,
  adminSearchTimer: null,
  adminHealthTimer: null,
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
  accountProBadge: document.getElementById("account-pro-badge"),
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
  settingsNavDropdown: document.getElementById("settings-nav-dropdown"),
  settingsNavTrigger: document.getElementById("settings-nav-trigger"),
  settingsNavTriggerIcon: document.getElementById("settings-nav-trigger-icon"),
  settingsNavTriggerLabel: document.getElementById("settings-nav-trigger-label"),
  settingsNavMenu: document.getElementById("settings-nav-menu"),
  settingsNavItems: Array.from(document.querySelectorAll(".settings-nav-item[data-settings-tab]")),
  adminTabBtn: document.getElementById("admin-tab-btn"),
  tabInterface: document.getElementById("tab-interface"),
  interfaceLangSelect: document.getElementById("interface-lang-select"),
  themeCards: Array.from(document.querySelectorAll("[data-theme-option]")),
  tabMemory: document.getElementById("tab-memory"),
  tabSubscription: document.getElementById("tab-subscription"),
  tabSecurity: document.getElementById("tab-security"),
  tabAdmin: document.getElementById("tab-admin"),
  passwordToggleButtons: Array.from(document.querySelectorAll(".password-toggle-btn[data-password-toggle]")),
  securityPwToggleBtn: document.getElementById("security-pw-toggle-btn"),
  securityPwPanel: document.getElementById("security-pw-panel"),
  securityPwCancelBtn: document.getElementById("security-pw-cancel-btn"),
  securityPasswordForm: document.getElementById("security-password-form"),
  securityCurrentPw: document.getElementById("security-current-pw"),
  securityNewPw: document.getElementById("security-new-pw"),
  securityConfirmPw: document.getElementById("security-confirm-pw"),
  securityLogoutOthers: document.getElementById("security-logout-others"),
  securityPwStrength: document.getElementById("security-pw-strength"),
  securityPwStrengthLabel: document.getElementById("security-pw-strength-label"),
  securityPwMsg: document.getElementById("security-pw-msg"),
  securityPwSubmitBtn: document.getElementById("security-pw-submit-btn"),
  securityRefreshBtn: document.getElementById("security-refresh-btn"),
  securityRevokeAllBtn: document.getElementById("security-revoke-all-btn"),
  securitySessionsList: document.getElementById("security-sessions-list"),
  securityEventsList: document.getElementById("security-events-list"),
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
  adminLiveGenDot: document.getElementById("admin-live-gen-dot"),
  adminLiveGenerations: document.getElementById("admin-live-generations"),
  adminLiveBgDot: document.getElementById("admin-live-bg-dot"),
  adminLiveBgTasks: document.getElementById("admin-live-bg-tasks"),
  adminFeedbackMeta: document.getElementById("admin-feedback-meta"),
  adminExportFeedbackBtn: document.getElementById("admin-export-feedback-btn"),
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
  adminSubtabLogs: document.getElementById("admin-subtab-logs"),
  adminLogsActionFilter: document.getElementById("admin-logs-action-filter"),
  adminLogsSearch: document.getElementById("admin-logs-search"),
  adminLogsRefreshBtn: document.getElementById("admin-logs-refresh-btn"),
  adminLogsList: document.getElementById("admin-logs-list"),
  adminLogsEmpty: document.getElementById("admin-logs-empty"),
  adminLogsCount: document.getElementById("admin-logs-count"),
  adminLogsLoadMoreBtn: document.getElementById("admin-logs-load-more"),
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

  // Палитра быстрых команд (Ctrl+K / Cmd+K)
  commandPaletteTrigger: document.getElementById("command-palette-trigger"),
  commandPaletteKbd: document.getElementById("command-palette-kbd"),
  commandPaletteModal: document.getElementById("command-palette-modal"),
  commandPaletteInput: document.getElementById("command-palette-input"),
  commandPaletteList: document.getElementById("command-palette-list"),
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

function resolveApiErrorMessage(errorCode, fallbackMessage = "") {
  const cleanCode = String(errorCode || "").trim();
  const dictMap = typeof window !== "undefined" ? window.TRANSLATIONS : null;
  if (cleanCode && dictMap) {
    const lang = currentLang();
    for (const prefix of ["api.errors.", "auth.errors."]) {
      const key = `${prefix}${cleanCode}`;
      if (
        (dictMap[lang] && Object.prototype.hasOwnProperty.call(dictMap[lang], key)) ||
        (dictMap.en && Object.prototype.hasOwnProperty.call(dictMap.en, key))
      ) {
        return tr(key);
      }
    }
  }
  return String(fallbackMessage || "").trim();
}

async function apiJson(url, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { "Content-Type": "application/json", ...(options.headers || {}) };

  const response = await fetch(url, {
    credentials: "same-origin",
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
    if (errorCode) {
      const translated = resolveApiErrorMessage(errorCode, detail);
      if (translated) detail = translated;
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

