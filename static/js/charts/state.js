/* Ilkor AI — Chart Studio: константы, палитры, шаблоны, state, DOM-ссылки и базовые UI-хелперы. */
"use strict";

const STORAGE_THEME_KEY = "ilkor_theme";
const LEGACY_THEME_KEY = "ilkor_ai_theme_v1";
const STORAGE_LANG_KEY = "ilkor_lang";
const SESSION_DRAFT_KEY = "ilkor_chart_draft_code";
const STORAGE_PROJECTS_KEY = "ilkor_chart_projects_v1";
const STORAGE_ACTIVE_PROJECT_KEY = "ilkor_chart_active_project_v1";
const STORAGE_AI_WEB_KEY = "ilkor_charts_ai_web_v1";
const STORAGE_AI_THINK_KEY = "ilkor_charts_ai_think_v1";
const STORAGE_AI_THINKING_LEVEL_KEY = "ilkor_charts_ai_thinking_level_v1";
const STORAGE_SETTINGS_KEY = "ilkor_ai_settings_v1";
const THINKING_DEPTH_OPTIONS = ["auto", "low", "medium", "high"];
const TRANSFER_SLIDE_KEY = "ilkor_pending_slide_transfer";
const CHAT_TO_CHARTS_KEY = "ilkor_pending_chat_to_charts";
const AUTOSAVE_MS = 400;
const VALID_THEMES = new Set([
  "cream",
  "light",
  "dark",
  "midnight",
  "emerald",
  "nordic",
  "amethyst",
]);
const DEBOUNCE_MS = 350;

const PALETTES = {
  indigo: ["#4f46e5", "#0ea5e9", "#8b5cf6", "#14b8a6", "#f59e0b"],
  emerald: ["#10b981", "#06b6d4", "#84cc16", "#0ea5e9", "#f59e0b"],
  sunset: ["#f97316", "#e11d48", "#a855f7", "#eab308", "#06b6d4"],
  mono: ["#1e293b", "#475569", "#64748b", "#94a3b8", "#334155"],
  ocean: ["#0284c7", "#06b6d4", "#2563eb", "#0d9488", "#38bdf8"],
  neon: ["#d946ef", "#22d3ee", "#a3e635", "#f43f5e", "#818cf8"],
  pastel: ["#93c5fd", "#fda4af", "#a7f3d0", "#fcd34d", "#c4b5fd"],
  autumn: ["#c2410c", "#ea580c", "#d97706", "#b45309", "#9f1239"],
};

const HEATMAP_CMAPS = {
  indigo: "YlGnBu",
  emerald: "YlGn",
  sunset: "OrRd",
  mono: "Greys",
  ocean: "PuBu",
  neon: "plasma",
  pastel: "Pastel1",
  autumn: "YlOrBr",
};

const ASPECT_FIGSIZE = {
  "16:9": [9.6, 5.4],
  "4:3": [8.0, 6.0],
  "1:1": [6.4, 6.4],
};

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

function getLocalizedTemplates(lang) {
  if (lang === "ru") {
    return {
      sales: {
        chartType: "line",
        title: "Динамика продаж и прибыли",
        xlabel: "Месяц",
        ylabel: "Тыс. $",
        headers: ["Месяц", "Выручка", "Прибыль"],
        rows: [
          ["Янв", "120", "38"],
          ["Фев", "145", "46"],
          ["Мар", "162", "54"],
          ["Апр", "158", "51"],
          ["Май", "194", "67"],
          ["Июн", "225", "82"],
        ],
      },
      models: {
        chartType: "bar",
        title: "Сравнение производительности моделей",
        xlabel: "Модель",
        ylabel: "Баллы",
        headers: ["Модель", "Качество", "Скорость"],
        rows: [
          ["Flash-Lite", "78", "96"],
          ["1.5 Flash", "88", "84"],
          ["1.0 Pro", "95", "62"],
          ["Baseline", "72", "70"],
        ],
      },
      shares: {
        chartType: "pie",
        palette: "indigo",
        grid: false,
        legend: true,
        values: false,
        trendLine: false,
        fillAlpha: 90,
        title: "Распределение долей каналов",
        xlabel: "Канал",
        ylabel: "Доля (%)",
        headers: ["Канал", "Доля"],
        rows: [
          ["Органика", "42"],
          ["Прямые заходы", "26"],
          ["Партнёры", "18"],
          ["Соцсети", "14"],
        ],
      },
      devices: {
        chartType: "radar",
        palette: "neon",
        grid: true,
        legend: true,
        values: false,
        trendLine: false,
        fillAlpha: 35,
        title: "Сравнение смартфонов / GPU",
        xlabel: "Характеристика",
        ylabel: "Баллы",
        headers: ["Характеристика", "Pro Max 16", "Galaxy Ultra", "Pixel Pro"],
        rows: [
          ["Производительность", "94", "92", "85"],
          ["Автономность", "88", "90", "82"],
          ["Камера/Охлаждение", "95", "93", "91"],
          ["Экран", "92", "96", "89"],
          ["Цена/Качество", "76", "82", "90"],
        ],
      },
      activity: {
        chartType: "heatmap",
        palette: "ocean",
        grid: false,
        legend: false,
        values: true,
        trendLine: false,
        fillAlpha: 95,
        title: "Активность по дням и часам",
        xlabel: "Время суток",
        ylabel: "День недели",
        headers: ["День", "Утро", "День", "Вечер", "Ночь"],
        rows: [
          ["Пн", "42", "85", "74", "18"],
          ["Вт", "48", "91", "79", "21"],
          ["Ср", "52", "88", "84", "24"],
          ["Чт", "49", "94", "86", "22"],
          ["Пт", "44", "82", "92", "35"],
          ["Сб", "28", "54", "88", "46"],
          ["Вс", "22", "49", "76", "29"],
        ],
      },
      expenses: {
        chartType: "stacked_bar",
        palette: "autumn",
        grid: true,
        legend: true,
        values: true,
        trendLine: false,
        fillAlpha: 90,
        title: "Структура расходов по кварталам",
        xlabel: "Квартал",
        ylabel: "Тыс. $",
        headers: ["Квартал", "Разработка", "Маркетинг", "Инфраструктура", "Дизайн"],
        rows: [
          ["Q1", "110", "45", "32", "24"],
          ["Q2", "128", "58", "38", "28"],
          ["Q3", "142", "72", "44", "31"],
          ["Q4", "160", "85", "52", "36"],
        ],
      },
      traffic: {
        chartType: "area",
        palette: "emerald",
        grid: true,
        legend: true,
        values: false,
        trendLine: true,
        fillAlpha: 35,
        title: "Рост трафика платформы",
        xlabel: "Неделя",
        ylabel: "Тыс. событий",
        headers: ["Неделя", "Пользователи (тыс.)", "API-запросы (тыс.)"],
        rows: [
          ["Нед 1", "18", "42"],
          ["Нед 2", "24", "55"],
          ["Нед 3", "31", "68"],
          ["Нед 4", "39", "84"],
          ["Нед 5", "47", "106"],
          ["Нед 6", "58", "128"],
          ["Нед 7", "69", "152"],
          ["Нед 8", "84", "186"],
        ],
      },
    };
  }
  if (lang === "ka") {
    return {
      sales: {
        chartType: "line",
        title: "გაყიდვებისა და მოგების დინამიკა",
        xlabel: "თვე",
        ylabel: "ათასი $",
        headers: ["თვე", "შემოსავალი", "მოგება"],
        rows: [
          ["იან", "120", "38"],
          ["თებ", "145", "46"],
          ["მარ", "162", "54"],
          ["აპრ", "158", "51"],
          ["მაი", "194", "67"],
          ["ივნ", "225", "82"],
        ],
      },
      models: {
        chartType: "bar",
        title: "მოდელების შედარება",
        xlabel: "მოდელი",
        ylabel: "ქულა",
        headers: ["მოდელი", "ხარისხი", "სისწრაფე"],
        rows: [
          ["Flash-Lite", "78", "96"],
          ["1.5 Flash", "88", "84"],
          ["1.0 Pro", "95", "62"],
          ["Baseline", "72", "70"],
        ],
      },
      shares: {
        chartType: "pie",
        title: "არხების წილის განაწილება",
        xlabel: "არხი",
        ylabel: "წილი (%)",
        headers: ["არხი", "წილი"],
        rows: [
          ["ორგანული", "42"],
          ["პირდაპირი", "26"],
          ["პარტნიორები", "18"],
          ["სოც. ქსელები", "14"],
        ],
      },
      devices: {
        chartType: "radar",
        palette: "neon",
        grid: true,
        legend: true,
        values: false,
        trendLine: false,
        fillAlpha: 35,
        title: "სმარტფონების / GPU შედარება",
        xlabel: "პარამეტრი",
        ylabel: "ქულა",
        headers: ["პარამეტრი", "Pro Max 16", "Galaxy Ultra", "Pixel Pro"],
        rows: [
          ["წარმადობა", "94", "92", "85"],
          ["ავტონომია", "88", "90", "82"],
          ["კამერა/გაგრილება", "95", "93", "91"],
          ["ეკრანი", "92", "96", "89"],
          ["ფასი/ხარისხი", "76", "82", "90"],
        ],
      },
      activity: {
        chartType: "heatmap",
        palette: "ocean",
        grid: false,
        legend: false,
        values: true,
        trendLine: false,
        fillAlpha: 95,
        title: "აქტივობა დღეებისა და საათების მიხედვით",
        xlabel: "დღის მონაკვეთი",
        ylabel: "კვირის დღე",
        headers: ["დღე", "დილა", "შუადღე", "საღამო", "ღამე"],
        rows: [
          ["ორშ", "42", "85", "74", "18"],
          ["სამ", "48", "91", "79", "21"],
          ["ოთხ", "52", "88", "84", "24"],
          ["ხუთ", "49", "94", "86", "22"],
          ["პარ", "44", "82", "92", "35"],
          ["შაბ", "28", "54", "88", "46"],
          ["კვი", "22", "49", "76", "29"],
        ],
      },
      expenses: {
        chartType: "stacked_bar",
        palette: "autumn",
        grid: true,
        legend: true,
        values: true,
        trendLine: false,
        fillAlpha: 90,
        title: "კვარტალური ხარჯების სტრუქტურა",
        xlabel: "კვარტალი",
        ylabel: "ათასი $",
        headers: ["კვარტალი", "დეველოპმენტი", "მარკეტინგი", "ინფრასტრუქტურა", "დიზაინი"],
        rows: [
          ["Q1", "110", "45", "32", "24"],
          ["Q2", "128", "58", "38", "28"],
          ["Q3", "142", "72", "44", "31"],
          ["Q4", "160", "85", "52", "36"],
        ],
      },
      traffic: {
        chartType: "area",
        palette: "emerald",
        grid: true,
        legend: true,
        values: false,
        trendLine: true,
        fillAlpha: 35,
        title: "პლატფორმის ტრაფიკის ზრდა",
        xlabel: "კვირა",
        ylabel: "ათასი მოვლენა",
        headers: ["კვირა", "მომხმარებლები (ათასი)", "API მოთხოვნები (ათასი)"],
        rows: [
          ["კვ 1", "18", "42"],
          ["კვ 2", "24", "55"],
          ["კვ 3", "31", "68"],
          ["კვ 4", "39", "84"],
          ["კვ 5", "47", "106"],
          ["კვ 6", "58", "128"],
          ["კვ 7", "69", "152"],
          ["კვ 8", "84", "186"],
        ],
      },
    };
  }
  return {
    sales: {
      chartType: "line",
      title: "Revenue & Profit Dynamics",
      xlabel: "Month",
      ylabel: "USD (k)",
      headers: ["Month", "Revenue", "Profit"],
      rows: [
        ["Jan", "120", "38"],
        ["Feb", "145", "46"],
        ["Mar", "162", "54"],
        ["Apr", "158", "51"],
        ["May", "194", "67"],
        ["Jun", "225", "82"],
      ],
    },
    models: {
      chartType: "bar",
      title: "Model Benchmark Comparison",
      xlabel: "Model",
      ylabel: "Score",
      headers: ["Model", "Quality", "Speed"],
      rows: [
        ["Flash-Lite", "78", "96"],
        ["1.5 Flash", "88", "84"],
        ["1.0 Pro", "95", "62"],
        ["Baseline", "72", "70"],
      ],
    },
    shares: {
      chartType: "pie",
      title: "Traffic Channel Share",
      xlabel: "Channel",
      ylabel: "Share (%)",
      headers: ["Channel", "Share"],
      rows: [
        ["Organic", "42"],
        ["Direct", "26"],
        ["Partners", "18"],
        ["Social", "14"],
      ],
    },
    devices: {
      chartType: "radar",
      palette: "neon",
      grid: true,
      legend: true,
      values: false,
      trendLine: false,
      fillAlpha: 35,
      title: "Smartphones / GPUs Comparison",
      xlabel: "Metric",
      ylabel: "Score",
      headers: ["Metric", "Pro Max 16", "Galaxy Ultra", "Pixel Pro"],
      rows: [
        ["Performance", "94", "92", "85"],
        ["Battery", "88", "90", "82"],
        ["Camera / Cooling", "95", "93", "91"],
        ["Display", "92", "96", "89"],
        ["Value", "76", "82", "90"],
      ],
    },
    activity: {
      chartType: "heatmap",
      palette: "ocean",
      grid: false,
      legend: false,
      values: true,
      trendLine: false,
      fillAlpha: 95,
      title: "Activity by Day & Time",
      xlabel: "Time of day",
      ylabel: "Weekday",
      headers: ["Day", "Morning", "Afternoon", "Evening", "Night"],
      rows: [
        ["Mon", "42", "85", "74", "18"],
        ["Tue", "48", "91", "79", "21"],
        ["Wed", "52", "88", "84", "24"],
        ["Thu", "49", "94", "86", "22"],
        ["Fri", "44", "82", "92", "35"],
        ["Sat", "28", "54", "88", "46"],
        ["Sun", "22", "49", "76", "29"],
      ],
    },
    expenses: {
      chartType: "stacked_bar",
      palette: "autumn",
      grid: true,
      legend: true,
      values: true,
      trendLine: false,
      fillAlpha: 90,
      title: "Quarterly Expense Breakdown",
      xlabel: "Quarter",
      ylabel: "USD (k)",
      headers: ["Quarter", "Engineering", "Marketing", "Infrastructure", "Design"],
      rows: [
        ["Q1", "110", "45", "32", "24"],
        ["Q2", "128", "58", "38", "28"],
        ["Q3", "142", "72", "44", "31"],
        ["Q4", "160", "85", "52", "36"],
      ],
    },
    traffic: {
      chartType: "area",
      palette: "emerald",
      grid: true,
      legend: true,
      values: false,
      trendLine: true,
      fillAlpha: 35,
      title: "Platform Traffic Growth",
      xlabel: "Week",
      ylabel: "Events (k)",
      headers: ["Week", "Users (k)", "API Requests (k)"],
      rows: [
        ["W1", "18", "42"],
        ["W2", "24", "55"],
        ["W3", "31", "68"],
        ["W4", "39", "84"],
        ["W5", "47", "106"],
        ["W6", "58", "128"],
        ["W7", "69", "152"],
        ["W8", "84", "186"],
      ],
    },
  };
}

const state = {
  activeTemplate: "sales",
  isCustomCodeMode: false,
  table: {
    headers: [],
    rows: [],
  },
  settings: {
    chartType: "line",
    title: "",
    xlabel: "",
    ylabel: "",
    palette: "indigo",
    seriesColors: [],
    grid: true,
    legend: true,
    values: false,
    logX: false,
    logY: false,
    trendLine: false,
    canvasBgMode: "auto",
    canvasCustomBg: "#f8fafc",
    gridColor: "",
    fillAlpha: 85,
    aspectRatio: "16:9",
  },
  activeTab: "chart",
  worker: null,
  pyodideReady: false,
  matplotlibReady: false,
  runSeq: 0,
  activeRunId: null,
  isRendering: false,
  queuedRun: null,
  debounceTimer: null,
  toastTimer: null,
  lastPngs: [],
  lastSvgs: [],
  lastRenderedCode: "",
  cachedHdPng: "",
  cachedHdCode: "",
  activeRunHd: false,
  aiBusy: false,
  aiAbortController: null,
  aiWebSearch: false,
  aiThink: false,
  aiThinkExplicit: null,
  aiThinkingLevel: "auto",
  modelsMeta: {},
  isAdmin: false,
  userScopeKey: "guest",
  projects: [],
  activeProjectId: "",
  saveTimer: null,
  renamingProjectId: "",
};

const el = {
  projectsList: document.getElementById("charts-projects-list"),
  newProjectBtn: document.getElementById("btn-new-chart-project"),
  saveStatusEl: document.getElementById("charts-save-status"),
  customModeBar: document.getElementById("charts-custom-mode-bar"),
  resetBuilderHeaderBtn: document.getElementById("btn-reset-builder-header"),
  templateButtons: Array.from(document.querySelectorAll("[data-template]")),
  tableEl: document.getElementById("charts-data-table"),
  tableHead: document.getElementById("charts-table-head"),
  tableBody: document.getElementById("charts-table-body"),
  addRowBtn: document.getElementById("btn-add-row"),
  addColBtn: document.getElementById("btn-add-col"),
  transposeBtn: document.getElementById("btn-transpose-table"),
  importCsvBtn: document.getElementById("btn-import-csv"),
  csvFileInput: document.getElementById("charts-csv-file-input"),
  exportCsvBtn: document.getElementById("btn-export-csv"),
  typeButtons: Array.from(document.querySelectorAll("[data-chart-type]")),
  titleInput: document.getElementById("chart-title-input"),
  xlabelInput: document.getElementById("chart-xlabel-input"),
  ylabelInput: document.getElementById("chart-ylabel-input"),
  paletteButtons: Array.from(document.querySelectorAll("[data-palette]")),
  seriesColorsList: document.getElementById("charts-series-colors-list"),
  gridCheck: document.getElementById("chart-grid-check"),
  legendCheck: document.getElementById("chart-legend-check"),
  valuesCheck: document.getElementById("chart-values-check"),
  logXCheck: document.getElementById("chart-logx-check"),
  logYCheck: document.getElementById("chart-logy-check"),
  trendCheck: document.getElementById("chart-trend-check"),
  canvasBgButtons: Array.from(document.querySelectorAll("[data-canvas-bg]")),
  canvasBgColorInput: document.getElementById("chart-canvas-bg-color"),
  gridColorInput: document.getElementById("chart-grid-color"),
  resetGridColorBtn: document.getElementById("btn-reset-grid-color"),
  alphaRangeInput: document.getElementById("chart-alpha-range"),
  alphaValueEl: document.getElementById("chart-alpha-value"),
  aspectButtons: Array.from(document.querySelectorAll("[data-aspect]")),
  tabButtons: Array.from(document.querySelectorAll("[data-tab]")),
  tabPanelChart: document.getElementById("tab-panel-chart"),
  tabPanelCode: document.getElementById("tab-panel-code"),
  renderStatus: document.getElementById("charts-render-status"),
  downloadPngBtn: document.getElementById("btn-download-png"),
  downloadSvgBtn: document.getElementById("btn-download-svg"),
  downloadPyBtn: document.getElementById("btn-download-py"),
  sendToSlidesBtn: document.getElementById("btn-send-to-slides"),
  sendModal: document.getElementById("charts-send-modal"),
  closeSendModalBtn: document.getElementById("btn-close-send-modal"),
  sendModeChartBtn: document.getElementById("btn-send-mode-chart"),
  sendModeImageBtn: document.getElementById("btn-send-mode-image"),
  warmupBox: document.getElementById("charts-warmup"),
  warmupTitle: document.getElementById("charts-warmup-title"),
  emptyState: document.getElementById("charts-empty-state"),
  imagesWrap: document.getElementById("charts-images-wrap"),
  consoleBox: document.getElementById("charts-console-box"),
  consoleOutput: document.getElementById("charts-console-output"),
  codeEditor: document.getElementById("charts-code-editor"),
  runCodeBtn: document.getElementById("btn-run-code"),
  syncFromTableBtn: document.getElementById("btn-sync-from-table"),
  aiForm: document.getElementById("charts-ai-form"),
  aiPrompt: document.getElementById("charts-ai-prompt"),
  aiModel: document.getElementById("charts-ai-model"),
  aiModelTrigger: document.getElementById("btn-charts-ai-model-trigger"),
  aiModelLabel: document.getElementById("charts-ai-model-label"),
  aiModelTier: document.getElementById("charts-ai-model-tier"),
  aiModelPopover: document.getElementById("charts-ai-model-popover"),
  aiWebBtn: document.getElementById("btn-charts-ai-web"),
  aiThinkBtn: document.getElementById("btn-charts-ai-think"),
  aiThinkingDepthBtn: document.getElementById("btn-charts-thinking-depth"),
  aiThinkingDepthLabel: document.getElementById("charts-thinking-depth-label"),
  aiThinkingDepthPopover: document.getElementById("charts-thinking-depth-popover"),
  aiThinkingBox: document.getElementById("charts-ai-thinking-box"),
  aiApplyBtn: document.getElementById("btn-ai-apply"),
  aiStatus: document.getElementById("charts-ai-status"),
  toastEl: document.getElementById("charts-toast"),
};

function showToast(message) {
  if (!el.toastEl || !message) return;
  if (state.toastTimer) {
    clearTimeout(state.toastTimer);
    state.toastTimer = null;
  }
  el.toastEl.textContent = message;
  el.toastEl.classList.remove("hidden");
  state.toastTimer = setTimeout(() => {
    el.toastEl.classList.add("hidden");
    state.toastTimer = null;
  }, 3200);
}

function applyThemeFromStorage() {
  let saved = "cream";
  try {
    saved =
      localStorage.getItem(STORAGE_THEME_KEY) ||
      localStorage.getItem(LEGACY_THEME_KEY) ||
      document.documentElement.getAttribute("data-theme") ||
      "cream";
  } catch {
    saved = "cream";
  }
  const nextTheme = VALID_THEMES.has(saved) ? saved : "cream";
  document.documentElement.setAttribute("data-theme", nextTheme);
}

function syncLangUI() {
  if (typeof window.applyTranslations === "function") {
    window.applyTranslations(document);
  }
  document.title = tr("charts.page_title");
  renderTable();
  renderProjectsList();
  syncChartsModelPickerTrigger();
  syncAiTogglesUI();
  syncChartsThinkingDepthControls();
}

function setCustomCodeMode(enabled) {
  state.isCustomCodeMode = Boolean(enabled);
  if (el.customModeBar) {
    el.customModeBar.classList.toggle("hidden", !state.isCustomCodeMode);
  }
}
