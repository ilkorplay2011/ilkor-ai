/* Ilkor AI - Chart & Table Studio (/charts) */
(() => {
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

  function createDeleteIconSvg() {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ui-icon ui-icon-xs");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.75");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", "M18 6 6 18M6 6l12 12");
    svg.appendChild(path);
    return svg;
  }

  function renderTable() {
    if (!el.tableHead || !el.tableBody) return;

    el.tableHead.innerHTML = "";
    const headRow = document.createElement("tr");
    const canDelCol = state.table.headers.length > 2;

    state.table.headers.forEach((headerVal, colIdx) => {
      const th = document.createElement("th");
      const wrap = document.createElement("div");
      wrap.className = "charts-th-wrap";

      const input = document.createElement("input");
      input.type = "text";
      input.className = "charts-col-input";
      input.value = String(headerVal ?? "");
      input.placeholder = `${tr("charts.col_placeholder")} ${colIdx + 1}`;
      input.dataset.kind = "header";
      input.dataset.col = String(colIdx);
      input.addEventListener("input", () => {
        state.table.headers[colIdx] = input.value;
        renderSeriesColorPickers();
        onBuilderMutated();
      });

      const delColBtn = document.createElement("button");
      delColBtn.type = "button";
      delColBtn.className = "charts-del-btn";
      delColBtn.disabled = !canDelCol;
      delColBtn.title = tr("charts.remove_col");
      delColBtn.setAttribute("aria-label", tr("charts.remove_col"));
      delColBtn.appendChild(createDeleteIconSvg());
      delColBtn.addEventListener("click", () => {
        if (state.table.headers.length <= 2) return;
        state.table.headers.splice(colIdx, 1);
        state.table.rows.forEach((row) => {
          row.splice(colIdx, 1);
        });
        if (colIdx > 0 && state.settings.chartType !== "pie" && state.settings.chartType !== "donut") {
          state.settings.seriesColors.splice(colIdx - 1, 1);
        }
        syncSeriesColors(false);
        renderSeriesColorPickers();
        renderTable();
        onBuilderMutated();
      });

      wrap.appendChild(input);
      wrap.appendChild(delColBtn);
      th.appendChild(wrap);
      headRow.appendChild(th);
    });

    const actTh = document.createElement("th");
    actTh.className = "charts-row-act-col";
    headRow.appendChild(actTh);
    el.tableHead.appendChild(headRow);

    el.tableBody.innerHTML = "";
    const canDelRow = state.table.rows.length > 1;
    state.table.rows.forEach((row, rowIdx) => {
      const trEl = document.createElement("tr");
      state.table.headers.forEach((_, colIdx) => {
        const td = document.createElement("td");
        const input = document.createElement("input");
        input.type = "text";
        input.className = "charts-cell-input";
        input.value = String(row[colIdx] ?? "");
        input.placeholder =
          colIdx === 0
            ? `${tr("charts.table_row_prefix")} ${rowIdx + 1}`
            : tr("charts.cell_placeholder");
        input.dataset.kind = "cell";
        input.dataset.row = String(rowIdx);
        input.dataset.col = String(colIdx);
        input.addEventListener("input", () => {
          state.table.rows[rowIdx][colIdx] = input.value;
          if (colIdx === 0) {
            renderSeriesColorPickers();
          }
          onBuilderMutated();
        });
        td.appendChild(input);
        trEl.appendChild(td);
      });

      const actTd = document.createElement("td");
      actTd.className = "charts-row-act-cell";
      const delRowBtn = document.createElement("button");
      delRowBtn.type = "button";
      delRowBtn.className = "charts-del-btn";
      delRowBtn.disabled = !canDelRow;
      delRowBtn.title = tr("charts.remove_row");
      delRowBtn.setAttribute("aria-label", tr("charts.remove_row"));
      delRowBtn.appendChild(createDeleteIconSvg());
      delRowBtn.addEventListener("click", () => {
        if (state.table.rows.length <= 1) return;
        state.table.rows.splice(rowIdx, 1);
        if (state.settings.chartType === "pie" || state.settings.chartType === "donut") {
          state.settings.seriesColors.splice(rowIdx, 1);
        }
        syncSeriesColors(false);
        renderSeriesColorPickers();
        renderTable();
        onBuilderMutated();
      });
      actTd.appendChild(delRowBtn);
      trEl.appendChild(actTd);
      el.tableBody.appendChild(trEl);
    });
  }

  function parseDelimitedLine(line, delimiter) {
    const out = [];
    let cur = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i += 1) {
      const ch = line[i];
      if (inQuotes) {
        if (ch === '"') {
          if (i + 1 < line.length && line[i + 1] === '"') {
            cur += '"';
            i += 1;
          } else {
            inQuotes = false;
          }
        } else {
          cur += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === delimiter) {
        out.push(cur.trim());
        cur = "";
      } else {
        cur += ch;
      }
    }
    out.push(cur.trim());
    return out;
  }

  function parseDelimitedGrid(rawText) {
    const normalized = String(rawText || "")
      .replace(/^\uFEFF/, "")
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n")
      .trimEnd();
    if (!normalized) return [];
    const lines = normalized.split("\n").filter((l) => l.trim().length > 0);
    if (lines.length === 0) return [];
    const sample = lines[0];
    let delimiter = "\t";
    if (!sample.includes("\t")) {
      const semiCount = (sample.match(/;/g) || []).length;
      const commaCount = (sample.match(/,/g) || []).length;
      delimiter = semiCount > commaCount ? ";" : ",";
    }
    return lines.map((line) => parseDelimitedLine(line, delimiter));
  }

  function looksLikeHeaderRow(firstRow, secondRow) {
    if (!Array.isArray(firstRow) || !Array.isArray(secondRow)) return false;
    if (firstRow.length < 2 || secondRow.length < 2) return false;
    const secondHasNumbers = secondRow
      .slice(1)
      .some((v) => /^-?\d+(?:[.,]\d+)?$/.test(String(v || "").trim()));
    const firstSeriesAreLabels = firstRow
      .slice(1)
      .every((v) => !/^-?\d+(?:[.,]\d+)?$/.test(String(v || "").trim()));
    return secondHasNumbers && firstSeriesAreLabels;
  }

  function handleTablePaste(event) {
    const target = event.target;
    if (!target || target.tagName !== "INPUT") return;
    const text = event.clipboardData ? event.clipboardData.getData("text/plain") : "";
    if (!text || (!text.includes("\n") && !text.includes("\t") && !text.includes(",") && !text.includes(";"))) {
      return;
    }

    const matrix = parseDelimitedGrid(text);
    if (matrix.length === 0 || (matrix.length === 1 && matrix[0].length <= 1)) {
      return;
    }

    event.preventDefault();
    const isHeaderTarget = target.dataset.kind === "header";
    const startCol = Math.max(0, Number(target.dataset.col || 0));
    const startRow = isHeaderTarget ? 0 : Math.max(0, Number(target.dataset.row || 0));
    const maxPasteWidth = Math.max(...matrix.map((r) => r.length));
    const neededCols = Math.max(2, state.table.headers.length, startCol + maxPasteWidth);

    while (state.table.headers.length < neededCols) {
      state.table.headers.push(`${tr("charts.table_col_prefix")} ${state.table.headers.length}`);
      state.table.rows.forEach((r) => r.push("0"));
    }

    let dataStartIdx = 0;
    if (
      isHeaderTarget ||
      (startRow === 0 && startCol === 0 && matrix.length >= 2 && looksLikeHeaderRow(matrix[0], matrix[1]))
    ) {
      matrix[0].forEach((val, offset) => {
        state.table.headers[startCol + offset] = val;
      });
      dataStartIdx = 1;
    }

    const bodyRows = matrix.slice(dataStartIdx);
    const bodyBaseRow = isHeaderTarget ? 0 : startRow;
    while (state.table.rows.length < bodyBaseRow + bodyRows.length) {
      state.table.rows.push(new Array(state.table.headers.length).fill(""));
    }

    bodyRows.forEach((rowVals, rOffset) => {
      const targetRowIdx = bodyBaseRow + rOffset;
      rowVals.forEach((val, cOffset) => {
        state.table.rows[targetRowIdx][startCol + cOffset] = val;
      });
    });

    syncSeriesColors(false);
    renderSeriesColorPickers();
    renderTable();
    onBuilderMutated();
    showToast(tr("charts.pasted_rows", { rows: bodyRows.length || matrix.length }));
  }

  function handleCsvFileSelected(event) {
    const input = event.target;
    const file = input && input.files && input.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = () => {
      try {
        const matrix = parseDelimitedGrid(String(reader.result || ""));
        if (matrix.length === 0) {
          showToast(tr("charts.csv_import_error"));
          return;
        }
        const width = Math.max(2, ...matrix.map((r) => r.length));
        const padded = matrix.map((r) => {
          const copy = [...r];
          while (copy.length < width) copy.push("");
          return copy;
        });

        let nextHeaders;
        let nextRows;
        if (padded.length >= 2) {
          nextHeaders = padded[0].map((v, idx) => String(v || "").trim() || `${tr("charts.col_placeholder")} ${idx + 1}`);
          nextRows = padded.slice(1);
        } else {
          nextHeaders = padded[0].map((_, idx) => `${tr("charts.col_placeholder")} ${idx + 1}`);
          nextRows = [padded[0]];
        }

        state.table.headers = nextHeaders;
        state.table.rows = nextRows;
        syncSeriesColors(false);
        renderSeriesColorPickers();
        setCustomCodeMode(false);
        renderTable();
        syncCodeFromBuilder(true);
        showToast(tr("charts.csv_imported", { rows: nextRows.length }));
      } catch {
        showToast(tr("charts.csv_import_error"));
      } finally {
        input.value = "";
      }
    };
    reader.onerror = () => {
      input.value = "";
      showToast(tr("charts.csv_import_error"));
    };
    reader.readAsText(file, "utf-8");
  }

  function handleTransposeTable() {
    const fullGrid = [state.table.headers, ...state.table.rows];
    const rowCount = fullGrid.length;
    const colCount = Math.max(2, ...fullGrid.map((r) => r.length));
    const transposed = [];

    for (let c = 0; c < colCount; c += 1) {
      const nextRow = [];
      for (let r = 0; r < rowCount; r += 1) {
        nextRow.push(String((fullGrid[r] && fullGrid[r][c]) ?? ""));
      }
      transposed.push(nextRow);
    }

    let nextHeaders = transposed[0] || [tr("charts.col_placeholder") + " 1", tr("charts.col_placeholder") + " 2"];
    let nextRows = transposed.slice(1);
    while (nextHeaders.length < 2) {
      nextHeaders.push(`${tr("charts.table_col_prefix")} ${nextHeaders.length}`);
      nextRows.forEach((r) => r.push("0"));
    }
    if (nextRows.length === 0) {
      nextRows = [nextHeaders.map(() => "0")];
    }

    state.table.headers = nextHeaders;
    state.table.rows = nextRows;
    syncSeriesColors(false);
    renderSeriesColorPickers();
    renderTable();
    onBuilderMutated();
    showToast(tr("charts.table_transposed"));
  }

  function exportCsv() {
    const escapeCell = (val) => {
      const str = String(val ?? "");
      if (/[",\r\n]/.test(str)) {
        return `"${str.replace(/"/g, '""')}"`;
      }
      return str;
    };
    const allRows = [state.table.headers, ...state.table.rows];
    const csvContent = allRows.map((r) => r.map(escapeCell).join(",")).join("\r\n");
    const blob = new Blob([`\uFEFF${csvContent}`], { type: "text/csv;charset=utf-8;" });
    triggerBlobDownload(blob, "chart-data.csv");
    showToast(tr("charts.csv_exported"));
  }

  function getActivePaletteColors() {
    return PALETTES[state.settings.palette] || PALETTES.indigo;
  }

  function renderPaletteSwatches() {
    el.paletteButtons.forEach((btn) => {
      const colors = PALETTES[btn.dataset.palette] || PALETTES.indigo;
      const dots = btn.querySelectorAll(".charts-palette-dot");
      dots.forEach((dot, idx) => {
        dot.style.backgroundColor = colors[idx % colors.length];
      });
    });
  }

  function getColorItemsMeta() {
    const type = state.settings.chartType;
    if (type === "pie" || type === "donut") {
      return state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`);
    }
    return state.table.headers.slice(1).map((h, idx) => String(h || "").trim() || `${tr("charts.table_col_prefix")} ${idx + 1}`);
  }

  function syncSeriesColors(resetToPalette = false) {
    const items = getColorItemsMeta();
    const palette = getActivePaletteColors();
    const needed = Math.max(1, items.length);
    if (resetToPalette || !Array.isArray(state.settings.seriesColors)) {
      state.settings.seriesColors = Array.from({ length: needed }, (_, i) => palette[i % palette.length]);
      return;
    }
    while (state.settings.seriesColors.length < needed) {
      const idx = state.settings.seriesColors.length;
      state.settings.seriesColors.push(palette[idx % palette.length]);
    }
    if (state.settings.seriesColors.length > needed) {
      state.settings.seriesColors.length = needed;
    }
  }

  function renderSeriesColorPickers() {
    if (!el.seriesColorsList) return;
    syncSeriesColors(false);
    const items = getColorItemsMeta();
    el.seriesColorsList.innerHTML = "";

    items.forEach((labelText, idx) => {
      const chip = document.createElement("label");
      chip.className = "charts-series-color-chip";

      const picker = document.createElement("input");
      picker.type = "color";
      picker.className = "charts-color-input";
      picker.value = state.settings.seriesColors[idx] || getActivePaletteColors()[idx % 5];
      picker.setAttribute("aria-label", tr("charts.series_color_aria", { name: labelText }));
      picker.addEventListener("input", () => {
        state.settings.seriesColors[idx] = picker.value;
        onBuilderMutated();
      });

      const nameSpan = document.createElement("span");
      nameSpan.className = "charts-series-color-name";
      nameSpan.textContent = labelText;
      nameSpan.title = labelText;

      chip.appendChild(picker);
      chip.appendChild(nameSpan);
      el.seriesColorsList.appendChild(chip);
    });
  }

  function isHexColorDark(hexStr) {
    const clean = String(hexStr || "").replace("#", "");
    if (!/^[0-9a-fA-F]{6}$/.test(clean)) return false;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return luminance < 0.5;
  }

  function resolveCanvasAppearance() {
    const mode = state.settings.canvasBgMode || "auto";
    const appTheme = document.documentElement.getAttribute("data-theme") || "cream";
    let figBg = "#ffffff";
    let axBg = "#ffffff";
    let darkMode = false;

    if (mode === "dark") {
      figBg = "#0f172a";
      axBg = "#111827";
      darkMode = true;
    } else if (mode === "custom") {
      figBg = /^#[0-9a-fA-F]{6}$/.test(state.settings.canvasCustomBg)
        ? state.settings.canvasCustomBg
        : "#f8fafc";
      axBg = figBg;
      darkMode = isHexColorDark(figBg);
    } else if (mode === "auto") {
      if (appTheme === "cream") {
        figBg = "#faf9f6";
        axBg = "#faf9f6";
        darkMode = false;
      } else if (appTheme === "light") {
        figBg = "#ffffff";
        axBg = "#ffffff";
        darkMode = false;
      } else {
        figBg = "#0f172a";
        axBg = "#111827";
        darkMode = true;
      }
    }

    const defaultText = darkMode ? "#e2e8f0" : "#111827";
    const defaultGrid = darkMode ? "#334155" : "#e2e8f0";
    const defaultSpine = darkMode ? "#475569" : "#cbd5e1";
    const customGrid = /^#[0-9a-fA-F]{6}$/.test(state.settings.gridColor)
      ? state.settings.gridColor
      : "";

    return {
      figBg,
      axBg,
      textColor: defaultText,
      gridColor: customGrid || defaultGrid,
      spineColor: customGrid || defaultSpine,
      defaultGridPickerVal: customGrid || defaultSpine,
    };
  }

  function syncSettingsUI() {
    el.templateButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.template === state.activeTemplate);
    });
    el.typeButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.chartType === state.settings.chartType);
    });
    el.paletteButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.palette === state.settings.palette);
    });
    el.canvasBgButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.canvasBg === state.settings.canvasBgMode);
    });
    if (el.canvasBgColorInput) {
      el.canvasBgColorInput.classList.toggle("hidden", state.settings.canvasBgMode !== "custom");
      el.canvasBgColorInput.value = state.settings.canvasCustomBg || "#f8fafc";
    }
    const appearance = resolveCanvasAppearance();
    if (el.gridColorInput) {
      el.gridColorInput.value = appearance.defaultGridPickerVal;
    }
    const safeAlpha = Math.max(20, Math.min(100, Number(state.settings.fillAlpha) || 85));
    if (el.alphaRangeInput) {
      el.alphaRangeInput.value = String(safeAlpha);
    }
    if (el.alphaValueEl) {
      el.alphaValueEl.textContent = `${safeAlpha}%`;
    }
    el.aspectButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.aspect === state.settings.aspectRatio);
    });
    if (el.titleInput) el.titleInput.value = state.settings.title;
    if (el.xlabelInput) el.xlabelInput.value = state.settings.xlabel;
    if (el.ylabelInput) el.ylabelInput.value = state.settings.ylabel;
    if (el.gridCheck) el.gridCheck.checked = Boolean(state.settings.grid);
    if (el.legendCheck) el.legendCheck.checked = Boolean(state.settings.legend);
    if (el.valuesCheck) el.valuesCheck.checked = Boolean(state.settings.values);
    if (el.logXCheck) el.logXCheck.checked = Boolean(state.settings.logX);
    if (el.logYCheck) el.logYCheck.checked = Boolean(state.settings.logY);
    if (el.trendCheck) el.trendCheck.checked = Boolean(state.settings.trendLine);
    renderSeriesColorPickers();
  }

  function loadTemplate(templateKey, shouldRender = true) {
    const templates = getLocalizedTemplates(currentLang());
    const tpl = templates[templateKey] || templates.sales;
    state.activeTemplate = templateKey;
    state.table.headers = [...tpl.headers];
    state.table.rows = tpl.rows.map((r) => [...r]);
    state.settings.chartType = tpl.chartType;
    state.settings.title = tpl.title;
    state.settings.xlabel = tpl.xlabel;
    state.settings.ylabel = tpl.ylabel;
    state.settings.palette = tpl.palette || "indigo";
    state.settings.grid = tpl.grid !== undefined ? Boolean(tpl.grid) : true;
    state.settings.legend = tpl.legend !== undefined ? Boolean(tpl.legend) : true;
    state.settings.values = tpl.values !== undefined ? Boolean(tpl.values) : false;
    state.settings.trendLine = tpl.trendLine !== undefined ? Boolean(tpl.trendLine) : false;
    state.settings.fillAlpha = tpl.fillAlpha !== undefined ? Number(tpl.fillAlpha) : 85;
    state.settings.logX = false;
    state.settings.logY = false;
    syncSeriesColors(true);
    setCustomCodeMode(false);
    syncSettingsUI();
    renderTable();
    if (shouldRender) {
      syncCodeFromBuilder(true);
      scheduleProjectAutosave();
    }
  }

  function parseNumericValue(rawVal) {
    const normalized = String(rawVal ?? "")
      .trim()
      .replace(/\s+/g, "")
      .replace(",", ".");
    if (!normalized) return null;
    const num = Number(normalized);
    return Number.isFinite(num) ? num : null;
  }

  function pyStr(text) {
    return JSON.stringify(String(text ?? ""));
  }

  function parsePythonLiteralValue(src, posRef) {
    const skipWs = () => {
      while (posRef.i < src.length) {
        if (/\s/.test(src[posRef.i])) {
          posRef.i += 1;
        } else if (src[posRef.i] === "#") {
          while (posRef.i < src.length && src[posRef.i] !== "\n") {
            posRef.i += 1;
          }
        } else {
          break;
        }
      }
    };
    skipWs();
    if (posRef.i >= src.length) return { ok: false };
    const ch = src[posRef.i];

    if (ch === "[" || ch === "(") {
      const closeCh = ch === "[" ? "]" : ")";
      posRef.i += 1;
      const items = [];
      skipWs();
      while (posRef.i < src.length && src[posRef.i] !== closeCh) {
        const parsed = parsePythonLiteralValue(src, posRef);
        if (!parsed.ok) return { ok: false };
        items.push(parsed.val);
        skipWs();
        if (src[posRef.i] === ",") {
          posRef.i += 1;
          skipWs();
        } else {
          break;
        }
      }
      skipWs();
      if (src[posRef.i] !== closeCh) return { ok: false };
      posRef.i += 1;
      return { ok: true, val: items };
    }

    if (ch === '"' || ch === "'") {
      const quote = ch;
      posRef.i += 1;
      let out = "";
      while (posRef.i < src.length) {
        const c = src[posRef.i];
        if (c === "\\") {
          posRef.i += 1;
          if (posRef.i >= src.length) break;
          const esc = src[posRef.i];
          if (esc === "n") out += "\n";
          else if (esc === "t") out += "\t";
          else out += esc;
          posRef.i += 1;
        } else if (c === quote) {
          posRef.i += 1;
          return { ok: true, val: out };
        } else {
          out += c;
          posRef.i += 1;
        }
      }
      return { ok: false };
    }

    const tail = src.slice(posRef.i);
    const numMatch = /^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/.exec(tail);
    if (numMatch) {
      posRef.i += numMatch[0].length;
      return { ok: true, val: Number(numMatch[0]) };
    }

    const kwMatch = /^(True|False|None)\b/.exec(tail);
    if (kwMatch) {
      posRef.i += kwMatch[0].length;
      return {
        ok: true,
        val: kwMatch[1] === "True" ? true : kwMatch[1] === "False" ? false : null,
      };
    }

    return { ok: false };
  }

  function extractPythonListAssignments(code) {
    const found = {};
    const assignRe = /(?:^|\r?\n)[ \t]*([A-Za-z_]\w*)\s*=\s*[\[(]/g;
    let match;
    while ((match = assignRe.exec(code)) !== null) {
      const varName = match[1];
      const startBracket = code.indexOf(match[0].slice(-1), match.index + match[1].length);
      if (startBracket === -1) continue;
      const parsed = parsePythonLiteralValue(code, { i: startBracket });
      if (parsed.ok && Array.isArray(parsed.val)) {
        found[varName] = parsed.val;
      }
    }
    return found;
  }

  function isScalarVal(v) {
    return typeof v === "string" || typeof v === "number" || typeof v === "boolean";
  }

  function trySyncTableFromPythonCode(code) {
    const vars = extractPythonListAssignments(String(code || ""));
    const xKeys = ["categories", "labels", "x_labels", "x", "months", "names", "items"];
    let xArr = null;
    for (const k of xKeys) {
      if (Array.isArray(vars[k]) && vars[k].length > 0 && vars[k].every(isScalarVal)) {
        xArr = vars[k].map((v) => String(v));
        break;
      }
    }

    let yHeaders = [];
    let yColumns = [];

    if (
      Array.isArray(vars.series_data) &&
      vars.series_data.length > 0 &&
      vars.series_data.every((arr) => Array.isArray(arr) && arr.every(isScalarVal))
    ) {
      yColumns = vars.series_data.map((arr) => arr.map((v) => String(v)));
      if (
        Array.isArray(vars.series_names) &&
        vars.series_names.length === yColumns.length &&
        vars.series_names.every(isScalarVal)
      ) {
        yHeaders = vars.series_names.map((v) => String(v));
      } else {
        yHeaders = yColumns.map((_, idx) => `${tr("charts.table_col_prefix")} ${idx + 1}`);
      }
    } else if (xArr) {
      const preferredY = ["values", "y", "y1", "y2", "data", "scores", "counts", "sales", "revenue", "profit", "sizes"];
      const seenVars = new Set();
      preferredY.forEach((k) => {
        if (
          Array.isArray(vars[k]) &&
          vars[k].length === xArr.length &&
          vars[k].every((v) => typeof v === "number")
        ) {
          seenVars.add(k);
          yHeaders.push(k);
          yColumns.push(vars[k].map((v) => String(v)));
        }
      });
      if (yColumns.length === 0) {
        Object.keys(vars).forEach((k) => {
          if (seenVars.has(k) || xKeys.includes(k) || k === "colors") return;
          if (
            Array.isArray(vars[k]) &&
            vars[k].length === xArr.length &&
            vars[k].every((v) => typeof v === "number")
          ) {
            yHeaders.push(k);
            yColumns.push(vars[k].map((v) => String(v)));
          }
        });
      }
    }

    if (!xArr || yColumns.length === 0) return false;

    const nextHeaders = [state.table.headers[0] || `${tr("charts.col_placeholder")} 1`, ...yHeaders];
    const nextRows = xArr.map((xVal, rIdx) => [
      xVal,
      ...yColumns.map((colArr) => (rIdx < colArr.length ? colArr[rIdx] : "0")),
    ]);

    const sameHeaders = JSON.stringify(nextHeaders) === JSON.stringify(state.table.headers);
    const sameRows = JSON.stringify(nextRows) === JSON.stringify(state.table.rows);
    if (sameHeaders && sameRows) return false;

    state.table.headers = nextHeaders;
    state.table.rows = nextRows;
    syncSeriesColors(false);
    renderSeriesColorPickers();
    renderTable();
    return true;
  }

  function generateMatplotlibCode() {
    const headers = state.table.headers.map((h, idx) => String(h || "").trim() || `Col ${idx + 1}`);
    const xHeader = headers[0];
    const yHeaders = headers.slice(1);
    const categories = state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${idx + 1}`);
    const seriesArrays = yHeaders.map((_, sIdx) =>
      state.table.rows.map((row) => {
        const parsed = parseNumericValue(row[sIdx + 1]);
        return parsed === null ? 0 : parsed;
      })
    );

    syncSeriesColors(false);
    const fallbackPalette = getActivePaletteColors();
    const effectiveColors = state.settings.seriesColors.length
      ? [...state.settings.seriesColors]
      : [...fallbackPalette];
    const cmapName = HEATMAP_CMAPS[state.settings.palette] || "YlGnBu";
    const [figW, figH] = ASPECT_FIGSIZE[state.settings.aspectRatio] || ASPECT_FIGSIZE["16:9"];
    const appearance = resolveCanvasAppearance();
    const fillAlphaPy = (Math.max(20, Math.min(100, Number(state.settings.fillAlpha) || 85)) / 100).toFixed(2);
    const chartType = state.settings.chartType;
    const showGrid = Boolean(state.settings.grid);
    const showLegend = Boolean(state.settings.legend);
    const showValues = Boolean(state.settings.values);
    const useLogX = Boolean(state.settings.logX);
    const useLogY = Boolean(state.settings.logY);
    const useTrend = Boolean(state.settings.trendLine);
    const isPolar = chartType === "radar";
    const isPieLike = chartType === "pie" || chartType === "donut";
    const isHeatmap = chartType === "heatmap";

    const lines = [
      "import matplotlib.pyplot as plt",
      "import numpy as np",
      "",
      `categories = ${JSON.stringify(categories)}`,
      `series_names = ${JSON.stringify(yHeaders)}`,
      `series_data = ${JSON.stringify(seriesArrays)}`,
      `colors = ${JSON.stringify(effectiveColors)}`,
      `fill_alpha = ${fillAlphaPy}`,
      "",
      `fig_bg = ${pyStr(appearance.figBg)}`,
      `ax_bg = ${pyStr(appearance.axBg)}`,
      `text_color = ${pyStr(appearance.textColor)}`,
      `grid_color = ${pyStr(appearance.gridColor)}`,
      `spine_color = ${pyStr(appearance.spineColor)}`,
      "",
      'plt.rcParams["figure.facecolor"] = fig_bg',
      'plt.rcParams["axes.facecolor"] = ax_bg',
      'plt.rcParams["savefig.facecolor"] = fig_bg',
      "",
      isPolar
        ? `fig, ax = plt.subplots(figsize=(${figW}, ${figH}), subplot_kw={"polar": True})`
        : `fig, ax = plt.subplots(figsize=(${figW}, ${figH}))`,
      "fig.patch.set_facecolor(fig_bg)",
      "ax.set_facecolor(ax_bg)",
      useLogX && (chartType === "line" || chartType === "area" || chartType === "bar" || chartType === "stacked_bar")
        ? "x_idx = np.arange(1, len(categories) + 1)"
        : "x_idx = np.arange(len(categories))",
      "",
    ];

    if (chartType === "line" || chartType === "area") {
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push('    ax.plot(x_idx, vals, marker="o", linewidth=2.3, markersize=6, color=c, label=name, zorder=3)');
      if (chartType === "area") {
        lines.push("    ax.fill_between(x_idx, vals, 0, color=c, alpha=fill_alpha, zorder=2)");
      }
      if (useTrend) {
        lines.push("    if len(x_idx) >= 2:");
        lines.push("        coef = np.polyfit(x_idx, np.array(vals, dtype=float), 1)");
        lines.push("        trend_y = np.polyval(coef, x_idx)");
        lines.push('        ax.plot(x_idx, trend_y, linestyle="--", linewidth=1.6, alpha=0.85, color=c, label=f"{name} (trend)", zorder=4)');
      }
      if (showValues) {
        lines.push("    for xi, yi in zip(x_idx, vals):");
        lines.push('        ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=text_color)');
      }
      lines.push("ax.set_xticks(x_idx)");
      lines.push("ax.set_xticklabels(categories)");
    } else if (chartType === "bar") {
      lines.push("n_series = max(1, len(series_data))");
      lines.push("bar_w = 0.78 / n_series");
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push("    offsets = x_idx + (i - (n_series - 1) / 2.0) * bar_w");
      lines.push('    bars = ax.bar(offsets, vals, width=bar_w * 0.92, color=c, alpha=fill_alpha, label=name, zorder=3)');
      if (showValues) {
        lines.push("    for b in bars:");
        lines.push("        h = b.get_height()");
        lines.push('        ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 4), ha="center", va="bottom", fontsize=8.5, color=text_color)');
      }
      lines.push("ax.set_xticks(x_idx)");
      lines.push("ax.set_xticklabels(categories)");
    } else if (chartType === "combo") {
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push("    if i == 0:");
      lines.push('        bars = ax.bar(x_idx, vals, width=0.58, color=c, alpha=fill_alpha, label=name, zorder=2)');
      if (showValues) {
        lines.push("        for b in bars:");
        lines.push("            h = b.get_height()");
        lines.push('            ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 4), ha="center", va="bottom", fontsize=8.5, color=text_color)');
      }
      lines.push("    else:");
      lines.push('        ax.plot(x_idx, vals, marker="o", linewidth=2.4, markersize=6, color=c, label=name, zorder=4)');
      if (showValues) {
        lines.push("        for xi, yi in zip(x_idx, vals):");
        lines.push('            ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=text_color)');
      }
      lines.push("ax.set_xticks(x_idx)");
      lines.push("ax.set_xticklabels(categories)");
    } else if (chartType === "stacked_bar") {
      lines.push("bottom_acc = np.zeros(len(categories), dtype=float)");
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push("    vals_arr = np.array(vals, dtype=float)");
      lines.push('    bars = ax.bar(x_idx, vals_arr, width=0.62, bottom=bottom_acc, color=c, alpha=fill_alpha, label=name, zorder=3)');
      if (showValues) {
        lines.push("    for b, base_v in zip(bars, bottom_acc):");
        lines.push("        h = b.get_height()");
        lines.push("        if h != 0:");
        lines.push('            ax.annotate(f"{h:g}", (b.get_x() + b.get_width() / 2.0, base_v + h / 2.0), ha="center", va="center", fontsize=8.0, color="#ffffff")');
      }
      lines.push("    bottom_acc = bottom_acc + np.maximum(0.0, vals_arr)");
      lines.push("ax.set_xticks(x_idx)");
      lines.push("ax.set_xticklabels(categories)");
    } else if (chartType === "barh") {
      lines.push("n_series = max(1, len(series_data))");
      lines.push("bar_h = 0.78 / n_series");
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push("    offsets = x_idx + (i - (n_series - 1) / 2.0) * bar_h");
      lines.push('    bars = ax.barh(offsets, vals, height=bar_h * 0.92, color=c, alpha=fill_alpha, label=name, zorder=3)');
      if (showValues) {
        lines.push("    for b in bars:");
        lines.push("        w = b.get_width()");
        lines.push('        ax.annotate(f"{w:g}", (w, b.get_y() + b.get_height() / 2.0), textcoords="offset points", xytext=(5, 0), ha="left", va="center", fontsize=8.5, color=text_color)');
      }
      lines.push("ax.set_yticks(x_idx)");
      lines.push("ax.set_yticklabels(categories)");
      lines.push("ax.invert_yaxis()");
    } else if (isPieLike) {
      const wedgeWidth = chartType === "donut" ? '"width": 0.42, ' : "";
      const pctDist = chartType === "donut" ? ", pctdistance=0.78" : "";
      lines.push("raw_vals = series_data[0] if series_data else [1]");
      lines.push("safe_pairs = [(lbl, max(0.0, float(v)), colors[idx % len(colors)]) for idx, (lbl, v) in enumerate(zip(categories, raw_vals)) if float(v) > 0]");
      lines.push("if not safe_pairs:");
      lines.push('    safe_pairs = [("Data", 1.0, colors[0])]');
      lines.push("pie_labels = [p[0] for p in safe_pairs]");
      lines.push("pie_vals = [p[1] for p in safe_pairs]");
      lines.push("pie_colors = [p[2] for p in safe_pairs]");
      lines.push(
        `wedges, texts, autotexts = ax.pie(pie_vals, labels=pie_labels, colors=pie_colors, autopct=${
          showValues ? '"%1.1f%%"' : '"%1.0f%%"'
        }${pctDist}, startangle=90, wedgeprops={${wedgeWidth}"linewidth": 1.4, "edgecolor": fig_bg, "alpha": fill_alpha})`
      );
      lines.push("for t in texts:");
      lines.push("    t.set_color(text_color)");
      lines.push('for at in autotexts:\n    at.set_color("#ffffff")\n    at.set_fontsize(8.5)');
      lines.push('ax.axis("equal")');
    } else if (chartType === "scatter") {
      const numericXs = categories.map(parseNumericValue);
      const allNumericX = numericXs.length > 0 && numericXs.every((n) => n !== null);
      if (allNumericX) {
        lines.push(`x_vals = np.array(${JSON.stringify(numericXs)}, dtype=float)`);
      } else {
        lines.push(useLogX ? "x_vals = np.arange(1, len(categories) + 1, dtype=float)" : "x_vals = x_idx.astype(float)");
      }
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push('    ax.scatter(x_vals, vals, s=78, alpha=fill_alpha, color=c, label=name, zorder=3)');
      if (useTrend) {
        lines.push("    if len(x_vals) >= 2:");
        lines.push("        coef = np.polyfit(x_vals, np.array(vals, dtype=float), 1)");
        lines.push("        x_line = np.linspace(np.min(x_vals), np.max(x_vals), 50)");
        lines.push("        y_line = np.polyval(coef, x_line)");
        lines.push('        ax.plot(x_line, y_line, linestyle="--", linewidth=1.6, alpha=0.85, color=c, label=f"{name} (trend)", zorder=4)');
      }
      if (showValues) {
        lines.push("    for xi, yi in zip(x_vals, vals):");
        lines.push('        ax.annotate(f"{yi:g}", (xi, yi), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8, color=text_color)');
      }
      if (!allNumericX) {
        lines.push("ax.set_xticks(x_vals)");
        lines.push("ax.set_xticklabels(categories)");
      }
    } else if (chartType === "hist") {
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push('    counts, bins, patches = ax.hist(vals, bins="auto", alpha=fill_alpha, color=c, edgecolor=fig_bg, label=name, zorder=3)');
      if (showValues) {
        lines.push("    for p in patches:");
        lines.push("        h = p.get_height()");
        lines.push("        if h > 0:");
        lines.push('            ax.annotate(f"{int(h)}", (p.get_x() + p.get_width() / 2.0, h), textcoords="offset points", xytext=(0, 3), ha="center", fontsize=8, color=text_color)');
      }
    } else if (chartType === "radar") {
      lines.push("n_vars = max(1, len(categories))");
      lines.push("angles = np.linspace(0, 2 * np.pi, n_vars, endpoint=False).tolist()");
      lines.push("angles_closed = angles + angles[:1]");
      lines.push("for i, (name, vals) in enumerate(zip(series_names, series_data)):");
      lines.push("    c = colors[i % len(colors)]");
      lines.push("    vals_closed = list(vals) + list(vals[:1])");
      lines.push('    ax.plot(angles_closed, vals_closed, marker="o", linewidth=2.0, color=c, label=name)');
      lines.push("    ax.fill(angles_closed, vals_closed, color=c, alpha=fill_alpha)");
      lines.push("ax.set_xticks(angles)");
      lines.push("ax.set_xticklabels(categories, color=text_color, fontsize=9)");
      lines.push("ax.tick_params(axis=\"y\", colors=text_color, labelsize=8)");
      lines.push('ax.spines["polar"].set_color(spine_color)');
      if (showGrid) {
        lines.push('ax.grid(True, linestyle="--", alpha=0.5, color=grid_color)');
      } else {
        lines.push("ax.grid(False)");
      }
    } else if (chartType === "boxplot") {
      lines.push('bp = ax.boxplot(series_data, patch_artist=True, widths=0.52)');
      lines.push('for i, box in enumerate(bp["boxes"]):');
      lines.push("    box.set_facecolor(colors[i % len(colors)])");
      lines.push("    box.set_alpha(fill_alpha)");
      lines.push("    box.set_edgecolor(spine_color)");
      lines.push('for key in ("whiskers", "caps"):');
      lines.push("    for elem in bp[key]:");
      lines.push("        elem.set_color(text_color)");
      lines.push('for med in bp["medians"]:');
      lines.push("    med.set_color(text_color)");
      lines.push("    med.set_linewidth(2.0)");
      lines.push("ax.set_xticks(np.arange(1, len(series_names) + 1))");
      lines.push("ax.set_xticklabels(series_names)");
      if (showValues) {
        lines.push("for i, vals in enumerate(series_data, start=1):");
        lines.push("    if vals:");
        lines.push("        med_v = float(np.median(vals))");
        lines.push('        ax.annotate(f"{med_v:g}", (i, med_v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8.5, color=text_color)');
      }
    } else if (chartType === "heatmap") {
      lines.push("mat = np.array(series_data, dtype=float).T");
      lines.push(`im = ax.imshow(mat, aspect="auto", cmap=${pyStr(cmapName)})`);
      lines.push("cbar = fig.colorbar(im, ax=ax)");
      lines.push("cbar.ax.yaxis.set_tick_params(color=text_color)");
      lines.push("plt.setp(cbar.ax.get_yticklabels(), color=text_color)");
      lines.push("ax.set_xticks(np.arange(len(series_names)))");
      lines.push("ax.set_xticklabels(series_names)");
      lines.push("ax.set_yticks(np.arange(len(categories)))");
      lines.push("ax.set_yticklabels(categories)");
      if (showValues) {
        lines.push("v_mid = (float(np.min(mat)) + float(np.max(mat))) / 2.0 if mat.size else 0.0");
        lines.push("for r_i in range(mat.shape[0]):");
        lines.push("    for c_i in range(mat.shape[1]):");
        lines.push("        cell_v = float(mat[r_i, c_i])");
        lines.push('        txt_c = "#ffffff" if cell_v >= v_mid else "#0f172a"');
        lines.push('        ax.text(c_i, r_i, f"{cell_v:g}", ha="center", va="center", fontsize=9, fontweight="600", color=txt_c)');
      }
    }

    const titleText = String(state.settings.title || "").trim();
    const xLabelText = String(state.settings.xlabel || "").trim() || xHeader;
    const yLabelText = String(state.settings.ylabel || "").trim() || (yHeaders[0] || "");

    if (titleText) {
      lines.push(`ax.set_title(${pyStr(titleText)}, fontsize=13, fontweight="bold", pad=12, color=text_color)`);
    }

    if (!isPieLike && !isPolar && !isHeatmap) {
      if (chartType === "barh") {
        lines.push(`ax.set_xlabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
        lines.push(`ax.set_ylabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
      } else if (chartType === "boxplot") {
        lines.push(`ax.set_xlabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
        lines.push(`ax.set_ylabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
      } else {
        lines.push(`ax.set_xlabel(${pyStr(xLabelText)}, fontsize=10, color=text_color)`);
        lines.push(`ax.set_ylabel(${pyStr(yLabelText)}, fontsize=10, color=text_color)`);
      }
      if (useLogX) {
        if (chartType === "scatter") {
          lines.push('ax.set_xscale("log" if np.min(x_vals) > 0 else "symlog")');
        } else if (chartType === "barh" || chartType === "hist") {
          lines.push("_all_x = [float(v) for s in series_data for v in s]");
          lines.push('ax.set_xscale("log" if (_all_x and min(_all_x) > 0) else "symlog")');
        } else {
          lines.push('ax.set_xscale("log" if np.min(x_idx) > 0 else "symlog")');
        }
      }
      if (useLogY && chartType !== "barh") {
        lines.push("_all_y = [float(v) for s in series_data for v in s]");
        lines.push('ax.set_yscale("log" if (_all_y and min(_all_y) > 0) else "symlog")');
      }
      if (showGrid) {
        lines.push('ax.grid(True, linestyle="--", alpha=0.55, color=grid_color, zorder=0)');
      }
      lines.push("ax.tick_params(colors=text_color)");
      lines.push('ax.spines["top"].set_visible(False)');
      lines.push('ax.spines["right"].set_visible(False)');
      lines.push('ax.spines["left"].set_color(spine_color)');
      lines.push('ax.spines["bottom"].set_color(spine_color)');
    } else if (isHeatmap) {
      lines.push("ax.tick_params(colors=text_color)");
      lines.push('for sp in ax.spines.values():\n    sp.set_color(spine_color)');
    }

    if (showLegend && !isHeatmap && chartType !== "boxplot" && (isPieLike || yHeaders.length > 0)) {
      if (isPieLike) {
        lines.push('leg = ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)');
      } else {
        lines.push("leg = ax.legend(frameon=False)");
      }
      lines.push("for txt in leg.get_texts():");
      lines.push("    txt.set_color(text_color)");
    }

    lines.push("plt.tight_layout()");
    lines.push("plt.show()");
    return lines.join("\n");
  }

  function setStatus(statusClass, text) {
    if (!el.renderStatus) return;
    el.renderStatus.className = `charts-status-badge${statusClass ? ` ${statusClass}` : ""}`;
    el.renderStatus.textContent = text;
  }

  function updateWarmupUI(show, titleText = "") {
    if (!el.warmupBox) return;
    el.warmupBox.classList.toggle("hidden", !show);
    if (show && titleText && el.warmupTitle) {
      el.warmupTitle.textContent = titleText;
    }
  }

  const RUN_TIMEOUT_MS = 60000;
  const LOAD_TIMEOUT_MS = 180000;
  let runWatchdog = null;

  function clearRunWatchdog() {
    if (runWatchdog) {
      clearTimeout(runWatchdog);
      runWatchdog = null;
    }
  }

  function armRunWatchdog(ms, runId) {
    clearRunWatchdog();
    runWatchdog = setTimeout(() => {
      runWatchdog = null;
      if (state.activeRunId !== runId) return;
      // The worker is stuck (e.g. infinite loop or stalled CDN): kill it and recover.
      const stuck = state.worker;
      state.worker = null;
      state.pyodideReady = false;
      state.matplotlibReady = false;
      if (stuck) {
        try {
          stuck.terminate();
        } catch {
          // Ignore cleanup errors
        }
      }
      const wasHdRun = state.activeRunHd;
      state.isRendering = false;
      state.activeRunId = null;
      state.activeRunHd = false;
      if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
      updateWarmupUI(false);
      setStatus("is-error", tr("charts.status_error"));
      showConsole(tr("charts.run_timeout"), true);
      if (wasHdRun) state.cachedHdPng = "";
      flushQueuedRun();
    }, ms);
  }

  function ensureWorker() {
    if (state.worker) return state.worker;
    const worker = new Worker("/static/js/pyodide-worker.js");
    worker.onmessage = (event) => {
      if (state.worker !== worker) return;
      const data = event && event.data ? event.data : {};
      if (data.runId !== state.activeRunId) return;

      if (data.type === "status") {
        armRunWatchdog(data.status === "running" ? RUN_TIMEOUT_MS : LOAD_TIMEOUT_MS, data.runId);
        if (data.status === "loading") {
          setStatus("is-loading", tr("charts.status_loading_py"));
          updateWarmupUI(state.lastPngs.length === 0, tr("charts.warmup_title"));
        } else if (data.status === "loading_matplotlib") {
          state.pyodideReady = true;
          setStatus("is-loading", tr("charts.status_loading_mpl"));
          updateWarmupUI(state.lastPngs.length === 0, tr("charts.status_loading_mpl"));
        } else {
          state.pyodideReady = true;
          state.matplotlibReady = true;
          setStatus("is-loading", tr("charts.status_rendering"));
          updateWarmupUI(false);
        }
        return;
      }

      if (data.type === "done" || data.type === "error") {
        clearRunWatchdog();
        const wasHdRun = state.activeRunHd;
        state.isRendering = false;
        state.activeRunId = null;
        state.activeRunHd = false;
        updateWarmupUI(false);

        const images = Array.isArray(data.images) ? data.images : [];
        const svgs = Array.isArray(data.svgs) ? data.svgs : [];
        const stdout = String(data.stdout || "").trim();
        const stderr = String(data.stderr || data.error || "").trim();
        const isErr = data.type === "error";

        if (wasHdRun) {
          if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
          if (!isErr && images.length > 0) {
            state.cachedHdPng = images[0];
            state.cachedHdCode = state.lastRenderedCode;
            triggerDataUrlDownload(images[0], "chart-hd.png");
            setStatus("is-ready", tr("charts.status_ready", { ms: Number(data.durationMs || 0) }));
          } else {
            setStatus("is-error", tr("charts.status_error"));
            showConsole(stderr || stdout, true);
          }
          flushQueuedRun();
          return;
        }

        if (images.length > 0) {
          state.lastPngs = images;
          state.lastSvgs = svgs;
          renderPreviewImages(images);
        } else if (isErr) {
          // Keep the last good PNG visible, but never export a stale SVG for it.
          state.lastSvgs = [];
        } else {
          // Successful run that produced no figure: drop the previous chart.
          state.lastPngs = [];
          state.lastSvgs = [];
          renderPreviewImages([]);
        }

        if (isErr) {
          setStatus("is-error", tr("charts.status_error"));
          showConsole(stderr || stdout, true);
        } else {
          setStatus("is-ready", tr("charts.status_ready", { ms: Number(data.durationMs || 0) }));
          showConsole(stderr ? `${stdout}\n${stderr}`.trim() : stdout, false);
        }

        if (data.loadError && state.worker === worker) {
          try {
            worker.terminate();
          } catch {
            // Ignore cleanup errors
          }
          state.worker = null;
        }

        flushQueuedRun();
      }
    };

    worker.onerror = () => {
      clearRunWatchdog();
      if (state.worker === worker) {
        state.worker = null;
        state.pyodideReady = false;
        state.matplotlibReady = false;
      }
      try {
        worker.terminate();
      } catch {
        // Ignore cleanup errors
      }
      state.isRendering = false;
      state.activeRunId = null;
      state.activeRunHd = false;
      if (el.downloadPngBtn) el.downloadPngBtn.disabled = false;
      updateWarmupUI(false);
      setStatus("is-error", tr("charts.status_error"));
      showConsole(tr("code_runner.worker_error"), true);
      flushQueuedRun();
    };

    state.worker = worker;
    return worker;
  }

  function flushQueuedRun() {
    if (!state.queuedRun || state.isRendering) return;
    const nextRun = state.queuedRun;
    state.queuedRun = null;
    executeCodeInWorker(nextRun.code, nextRun.options);
  }

  function renderPreviewImages(images) {
    if (!el.imagesWrap || !el.emptyState) return;
    el.imagesWrap.innerHTML = "";
    if (!images || images.length === 0) {
      el.imagesWrap.classList.add("hidden");
      el.emptyState.classList.remove("hidden");
      return;
    }
    el.emptyState.classList.add("hidden");
    el.imagesWrap.classList.remove("hidden");
    images.forEach((src) => {
      const img = document.createElement("img");
      img.className = "charts-preview-img";
      img.src = src;
      img.alt = tr("code_runner.chart_alt");
      el.imagesWrap.appendChild(img);
    });
  }

  function showConsole(text, isError) {
    if (!el.consoleBox || !el.consoleOutput) return;
    const clean = String(text || "").trim();
    if (!clean) {
      el.consoleBox.classList.add("hidden");
      el.consoleOutput.textContent = "";
      return;
    }
    el.consoleBox.classList.remove("hidden");
    el.consoleOutput.className = `charts-console-pre${isError ? " is-error" : ""}`;
    el.consoleOutput.textContent = clean;
  }

  function executeCodeInWorker(code, options = {}) {
    const cleanCode = String(code || "");
    if (!cleanCode.trim()) return;
    const dpi = Number(options.dpi || 150);
    const includeSvg = options.includeSvg !== undefined ? Boolean(options.includeSvg) : true;
    const hdDownload = Boolean(options.hdDownload);

    if (state.isRendering) {
      state.queuedRun = { code: cleanCode, options: { dpi, includeSvg, hdDownload } };
      return;
    }

    const worker = ensureWorker();
    const runId = ++state.runSeq;
    state.activeRunId = runId;
    state.activeRunHd = hdDownload;
    state.isRendering = true;
    state.lastRenderedCode = cleanCode;

    if (!state.pyodideReady) {
      setStatus("is-loading", tr("charts.status_loading_py"));
      updateWarmupUI(state.lastPngs.length === 0, tr("charts.warmup_title"));
    } else {
      setStatus("is-loading", tr("charts.status_rendering"));
    }

    armRunWatchdog(state.pyodideReady ? RUN_TIMEOUT_MS : LOAD_TIMEOUT_MS, runId);
    worker.postMessage({
      type: "run",
      runId,
      code: cleanCode,
      dpi,
      include_svg: includeSvg,
    });
  }

  function syncCodeFromBuilder(immediate = false) {
    if (state.isCustomCodeMode) return;
    const generated = generateMatplotlibCode();
    if (el.codeEditor) {
      el.codeEditor.value = generated;
    }
    state.cachedHdPng = "";
    state.cachedHdCode = "";
    scheduleProjectAutosave();
    if (immediate) {
      executeCodeInWorker(generated, { dpi: 150, includeSvg: true });
    }
  }

  function onBuilderMutated() {
    scheduleProjectAutosave();
    if (state.isCustomCodeMode) return;
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
    }
    state.debounceTimer = setTimeout(() => {
      state.debounceTimer = null;
      syncCodeFromBuilder(true);
    }, DEBOUNCE_MS);
  }

  function resetToBuilderAndRender() {
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    setCustomCodeMode(false);
    syncCodeFromBuilder(true);
    scheduleProjectAutosave();
  }

  function triggerDataUrlDownload(dataUrl, filename) {
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function triggerBlobDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    triggerDataUrlDownload(url, filename);
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  function handleDownloadHdPng() {
    const code = el.codeEditor ? el.codeEditor.value : "";
    if (!code.trim()) {
      showToast(tr("charts.png_unavailable"));
      return;
    }
    if (state.cachedHdPng && state.cachedHdCode === code) {
      triggerDataUrlDownload(state.cachedHdPng, "chart-hd.png");
      return;
    }
    if (el.downloadPngBtn) el.downloadPngBtn.disabled = true;
    setStatus("is-loading", tr("charts.rendering_hd"));
    executeCodeInWorker(code, { dpi: 300, includeSvg: false, hdDownload: true });
  }

  function handleDownloadSvg() {
    if (!state.lastSvgs || state.lastSvgs.length === 0 || !state.lastSvgs[0]) {
      showToast(tr("charts.svg_unavailable"));
      return;
    }
    const blob = new Blob([state.lastSvgs[0]], { type: "image/svg+xml;charset=utf-8" });
    triggerBlobDownload(blob, "chart.svg");
  }

  function handleDownloadPy() {
    const code = el.codeEditor ? el.codeEditor.value : "";
    const blob = new Blob([code], { type: "text/x-python;charset=utf-8" });
    triggerBlobDownload(blob, "chart.py");
  }

  function switchTab(tabName) {
    state.activeTab = tabName === "code" ? "code" : "chart";
    el.tabButtons.forEach((btn) => {
      const active = btn.dataset.tab === state.activeTab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    if (el.tabPanelChart) el.tabPanelChart.classList.toggle("hidden", state.activeTab !== "chart");
    if (el.tabPanelCode) el.tabPanelCode.classList.toggle("hidden", state.activeTab !== "code");
  }

  function parseSseBlock(rawBlock) {
    const lines = String(rawBlock || "").split(/\r?\n/);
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

  function extractPythonFromAiReply(rawReply) {
    const cleaned = String(rawReply || "")
      .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
      .trim();
    if (!cleaned) return "";

    const taggedBlock = /```(?:python|py)\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
    if (taggedBlock && taggedBlock[1] && taggedBlock[1].trim()) {
      return taggedBlock[1].trim();
    }

    const plainBlock = /```\s*\r?\n([\s\S]*?)```/.exec(cleaned);
    if (plainBlock && plainBlock[1] && plainBlock[1].trim()) {
      return plainBlock[1].trim();
    }

    if (/^\s*(?:import\s+(?:matplotlib|numpy|pylab)|from\s+matplotlib|plt\.|fig\s*,)/m.test(cleaned)) {
      return cleaned.replace(/^```[a-zA-Z]*\s*/i, "").replace(/```$/i, "").trim();
    }
    return "";
  }

  function extractChartJsonFromAiReply(rawReply) {
    const cleaned = String(rawReply || "")
      .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
      .replace(/<(?:think|thinking|thought)>[\s\S]*$/gi, "")
      .trim();
    if (!cleaned) return null;

    const candidates = [];
    const fencedJson = /```(?:json)?\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
    if (fencedJson && fencedJson[1]) {
      candidates.push(fencedJson[1].trim());
    }
    candidates.push(cleaned);

    const firstBrace = cleaned.indexOf("{");
    const lastBrace = cleaned.lastIndexOf("}");
    if (firstBrace !== -1 && lastBrace > firstBrace) {
      candidates.push(cleaned.slice(firstBrace, lastBrace + 1));
    }

    for (const candidate of candidates) {
      try {
        const parsed = JSON.parse(candidate);
        if (
          parsed &&
          typeof parsed === "object" &&
          !Array.isArray(parsed) &&
          (Array.isArray(parsed.categories) || Array.isArray(parsed.series_data))
        ) {
          return parsed;
        }
      } catch {
        // Try next candidate
      }
    }
    return null;
  }

  function normalizeAiChartType(rawType) {
    const t = String(rawType || "bar").trim().toLowerCase();
    const aliasMap = {
      column: "bar",
      columns: "bar",
      vertical_bar: "bar",
      horizontal: "barh",
      horizontal_bar: "barh",
      doughnut: "donut",
      stacked: "stacked_bar",
      stacked_column: "stacked_bar",
      histogram: "hist",
      box: "boxplot",
      bar_line: "combo",
      combined: "combo",
    };
    const resolved = aliasMap[t] || t;
    const supported = new Set([
      "line",
      "bar",
      "barh",
      "area",
      "stacked_bar",
      "pie",
      "donut",
      "scatter",
      "hist",
      "radar",
      "boxplot",
      "heatmap",
      "combo",
    ]);
    return supported.has(resolved) ? resolved : "bar";
  }

  function applyAiChartJson(spec) {
    if (!spec || typeof spec !== "object") return false;

    const rawCategories = Array.isArray(spec.categories) ? spec.categories : [];
    const categories = rawCategories
      .map((c, idx) => String(c ?? "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`)
      .slice(0, 80);

    let rawSeriesData = Array.isArray(spec.series_data) ? spec.series_data : [];
    if (rawSeriesData.length > 0 && !Array.isArray(rawSeriesData[0])) {
      rawSeriesData = [rawSeriesData];
    }

    const fallbackCategories =
      categories.length > 0
        ? categories
        : state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`);
    const catCount = Math.max(1, fallbackCategories.length);

    if (rawSeriesData.length === 0) {
      rawSeriesData = [new Array(catCount).fill(0)];
    }

    const rawNames = Array.isArray(spec.series_names) ? spec.series_names : [];
    const seriesNames = rawSeriesData.map((_, idx) => {
      const candidate = rawNames[idx] !== undefined ? String(rawNames[idx]).trim() : "";
      return candidate || `${tr("charts.table_col_prefix")} ${idx + 1}`;
    });

    const normalizedSeries = rawSeriesData.map((arr) =>
      Array.from({ length: catCount }, (_, cIdx) => {
        const rawVal = Array.isArray(arr) ? arr[cIdx] : 0;
        if (typeof rawVal === "number" && Number.isFinite(rawVal)) return rawVal;
        const cleanedNum = String(rawVal ?? "0")
          .replace(/\s+/g, "")
          .replace(/[%$€£₽]/g, "")
          .replace(",", ".");
        const parsed = Number(cleanedNum);
        return Number.isFinite(parsed) ? parsed : 0;
      })
    );

    const xLabel = String(spec.x_label ?? spec.xlabel ?? state.settings.xlabel ?? "").trim() || `${tr("charts.col_placeholder")} 1`;
    const yLabel = String(spec.y_label ?? spec.ylabel ?? state.settings.ylabel ?? "").trim() || seriesNames[0];
    const nextTitle = String(spec.title ?? state.settings.title ?? "").trim();

    state.activeTemplate = "";
    state.settings.chartType = normalizeAiChartType(spec.chart_type || spec.chartType || state.settings.chartType);
    if (nextTitle) state.settings.title = nextTitle;
    state.settings.xlabel = xLabel;
    state.settings.ylabel = yLabel;

    state.table.headers = [xLabel, ...seriesNames];
    state.table.rows = fallbackCategories.map((cat, rIdx) => [
      cat,
      ...normalizedSeries.map((serArr) => String(serArr[rIdx] ?? 0)),
    ]);

    syncSeriesColors(false);
    setCustomCodeMode(false);
    syncSettingsUI();
    renderTable();
    syncCodeFromBuilder(true);
    return true;
  }

  function setAiStatus(text, kind = "") {
    if (!el.aiStatus) return;
    if (!text) {
      el.aiStatus.className = "charts-ai-status hidden";
      el.aiStatus.textContent = "";
      return;
    }
    el.aiStatus.className = `charts-ai-status${kind ? ` is-${kind}` : ""}`;
    el.aiStatus.textContent = text;
  }

  const STUDIO_MODEL_CATALOG = [
    {
      id: "auto",
      shortKey: "slides.ai_model_auto_short",
      fullKey: "model.auto_name",
      tierKey: "slides.ai_model_tier_auto",
      tierClass: "tier-auto",
      descProKey: "model.auto_desc_pro",
      descFreeKey: "model.auto_desc_free",
    },
    {
      id: "ilkor-1.5-flash-lite",
      shortKey: "slides.ai_model_flash_lite_short",
      fullName: "Ilkor AI 1.5 Flash-Lite",
      tierKey: "slides.ai_model_tier_lite",
      tierClass: "tier-lite",
      descKey: "model.desc_flash_lite_15",
    },
    {
      id: "ilkor-flash",
      shortKey: "charts.ai_model_flash",
      fullName: "Ilkor AI 1.5 Flash",
      tierKey: "slides.ai_model_tier_fast",
      tierClass: "tier-fast",
      descKey: "model.desc_flash",
    },
    {
      id: "ilkor-pro",
      shortKey: "charts.ai_model_pro",
      fullName: "Ilkor AI 1.0 Pro",
      tierKey: "slides.ai_model_tier_pro",
      tierClass: "tier-pro",
      descKey: "model.desc_pro",
    },
  ];

  function createCheckIconSvg(cls) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", cls);
    svg.setAttribute("width", "14");
    svg.setAttribute("height", "14");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2.25");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    poly.setAttribute("points", "20 6 9 17 4 12");
    svg.appendChild(poly);
    return svg;
  }

  function getCatalogModelEntry(modelId) {
    return STUDIO_MODEL_CATALOG.find((m) => m.id === modelId) || STUDIO_MODEL_CATALOG[2];
  }

  function formatStudioQuotaLabel(modelId) {
    if (modelId === "auto") return "";
    const meta = state.modelsMeta && state.modelsMeta[modelId];
    if (!meta) return "";
    if (meta.locked) return tr("model.lock_title");
    const q = meta.quota;
    if (!q) return "";
    if (q.unlimited || state.isAdmin) return tr("model.unlimited");
    if (Number.isFinite(q.limit) && Number.isFinite(q.remaining)) {
      return `${q.remaining}/${q.limit}`;
    }
    return "";
  }

  function positionChartsPopover(triggerEl, popoverEl) {
    if (!triggerEl || !popoverEl) return;
    popoverEl.style.visibility = "hidden";
    popoverEl.classList.remove("hidden");
    const rect = triggerEl.getBoundingClientRect();
    const popW = popoverEl.offsetWidth || 320;
    const popH = popoverEl.offsetHeight || 220;
    const vw = window.innerWidth || document.documentElement.clientWidth || 1024;
    const vh = window.innerHeight || document.documentElement.clientHeight || 768;
    const left = Math.max(12, Math.min(rect.left, vw - popW - 12));
    let top = rect.bottom + 6;
    if (top + popH + 12 > vh) {
      top = Math.max(12, rect.top - popH - 6);
    }
    popoverEl.style.bottom = "auto";
    popoverEl.style.right = "auto";
    popoverEl.style.left = `${Math.round(left)}px`;
    popoverEl.style.top = `${Math.round(top)}px`;
    popoverEl.style.visibility = "";
  }

  function syncChartsModelPickerTrigger() {
    if (!el.aiModel) return;
    const entry = getCatalogModelEntry(el.aiModel.value);
    if (el.aiModelLabel) {
      el.aiModelLabel.textContent = tr(entry.shortKey);
    }
    if (el.aiModelTier) {
      el.aiModelTier.textContent = tr(entry.tierKey);
      el.aiModelTier.className = `studio-model-tier-badge ${entry.tierClass}`;
    }
  }

  function closeChartsModelPopover() {
    if (el.aiModelPopover) {
      el.aiModelPopover.classList.add("hidden");
    }
    if (el.aiModelTrigger) {
      el.aiModelTrigger.classList.remove("is-open");
      el.aiModelTrigger.setAttribute("aria-expanded", "false");
    }
  }

  function renderChartsModelPopover() {
    if (!el.aiModelPopover || !el.aiModel) return;
    el.aiModelPopover.innerHTML = "";
    const header = document.createElement("div");
    header.className = "studio-popover-header";
    header.textContent = tr("charts.ai_model_popover_title");
    el.aiModelPopover.appendChild(header);

    const activeId = el.aiModel.value || "ilkor-flash";
    const proMeta = state.modelsMeta && state.modelsMeta["ilkor-pro"];
    const proUnlocked = !proMeta || !proMeta.locked;

    STUDIO_MODEL_CATALOG.forEach((entry) => {
      const meta = state.modelsMeta && state.modelsMeta[entry.id];
      const locked = Boolean(meta && meta.locked);
      const isActive = entry.id === activeId;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `studio-model-option${isActive ? " is-active" : ""}${locked ? " is-locked" : ""}`;
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", String(isActive));

      const body = document.createElement("div");
      body.className = "studio-model-option-body";

      const head = document.createElement("div");
      head.className = "studio-model-option-head";

      const nameEl = document.createElement("span");
      nameEl.className = "studio-model-option-name";
      nameEl.textContent = entry.fullName || tr(entry.fullKey);
      head.appendChild(nameEl);

      const tierBadge = document.createElement("span");
      tierBadge.className = `studio-model-tier-badge ${entry.tierClass}`;
      tierBadge.textContent = tr(entry.tierKey);
      head.appendChild(tierBadge);

      const quotaText = formatStudioQuotaLabel(entry.id);
      if (quotaText) {
        const quotaBadge = document.createElement("span");
        quotaBadge.className = "studio-model-quota";
        quotaBadge.textContent = quotaText;
        head.appendChild(quotaBadge);
      }

      body.appendChild(head);

      const descEl = document.createElement("div");
      descEl.className = "studio-model-option-desc";
      const descKey = entry.descKey || (proUnlocked ? entry.descProKey : entry.descFreeKey);
      descEl.textContent = tr(descKey);
      body.appendChild(descEl);

      btn.appendChild(body);
      if (isActive) {
        btn.appendChild(createCheckIconSvg("studio-model-check"));
      }

      btn.addEventListener("click", () => {
        if (locked) {
          showToast(tr("model.pro_restricted_toast"));
          return;
        }
        el.aiModel.value = entry.id;
        syncChartsModelPickerTrigger();
        syncAiTogglesUI();
        closeChartsModelPopover();
      });

      el.aiModelPopover.appendChild(btn);
    });
  }

  async function fetchChartsModels() {
    try {
      const resp = await fetch("/api/models");
      if (!resp.ok) return;
      const data = await resp.json();
      const map = {};
      if (data && Array.isArray(data.models)) {
        data.models.forEach((m) => {
          if (m && m.id) map[m.id] = m;
        });
      }
      state.modelsMeta = map;
      state.isAdmin = Boolean(data && data.user_quota && data.user_quota.is_admin);
      syncChartsModelPickerTrigger();
    } catch {
      // Ignore network errors for guest/offline state
    }
  }

  function isFlashLiteModel(modelId) {
    return /flash-lite/i.test(String(modelId || ""));
  }

  function normalizeThinkingLevel(rawLevel) {
    const val = String(rawLevel || "").trim().toLowerCase();
    return THINKING_DEPTH_OPTIONS.includes(val) ? val : "auto";
  }

  function loadAiTogglePrefs() {
    try {
      state.aiWebSearch = localStorage.getItem(STORAGE_AI_WEB_KEY) === "1";
    } catch {
      state.aiWebSearch = false;
    }
    try {
      const rawThink = localStorage.getItem(STORAGE_AI_THINK_KEY);
      if (rawThink === "1") {
        state.aiThinkExplicit = true;
        state.aiThink = true;
      } else if (rawThink === "0") {
        state.aiThinkExplicit = false;
        state.aiThink = false;
      } else {
        state.aiThinkExplicit = null;
        state.aiThink = false;
      }
    } catch {
      state.aiThinkExplicit = null;
      state.aiThink = false;
    }
    try {
      const rawLevel = localStorage.getItem(STORAGE_AI_THINKING_LEVEL_KEY);
      if (rawLevel) {
        state.aiThinkingLevel = normalizeThinkingLevel(rawLevel);
      } else {
        const mainSettings = JSON.parse(localStorage.getItem(STORAGE_SETTINGS_KEY) || "{}");
        state.aiThinkingLevel = normalizeThinkingLevel(mainSettings && mainSettings.thinkingLevel);
      }
    } catch {
      state.aiThinkingLevel = "auto";
    }
  }

  function saveAiTogglePrefs() {
    try {
      localStorage.setItem(STORAGE_AI_WEB_KEY, state.aiWebSearch ? "1" : "0");
      if (state.aiThinkExplicit === true) {
        localStorage.setItem(STORAGE_AI_THINK_KEY, "1");
      } else if (state.aiThinkExplicit === false) {
        localStorage.setItem(STORAGE_AI_THINK_KEY, "0");
      } else {
        localStorage.removeItem(STORAGE_AI_THINK_KEY);
      }
      localStorage.setItem(STORAGE_AI_THINKING_LEVEL_KEY, normalizeThinkingLevel(state.aiThinkingLevel));
    } catch {
      // Ignore storage errors
    }
  }

  function resolveEffectiveChartsThinkFlag(selectedModel) {
    if (isFlashLiteModel(selectedModel)) return false;
    const depthActive = normalizeThinkingLevel(state.aiThinkingLevel) !== "auto";
    if (state.aiThinkExplicit === false) return false;
    if (state.aiThinkExplicit === true) return true;
    if (selectedModel === "ilkor-pro") return true;
    return depthActive;
  }

  function abortChartsAiRequest() {
    if (state.aiAbortController) {
      try {
        state.aiAbortController.abort();
      } catch {
        // Ignore abort error
      }
      state.aiAbortController = null;
    }
  }

  function syncAiTogglesUI() {
    if (el.aiWebBtn) {
      el.aiWebBtn.classList.toggle("active", Boolean(state.aiWebSearch));
      el.aiWebBtn.setAttribute("aria-pressed", String(Boolean(state.aiWebSearch)));
    }
    const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
    const locked = isFlashLiteModel(selectedModel);
    state.aiThink = resolveEffectiveChartsThinkFlag(selectedModel);

    if (el.aiThinkBtn) {
      if (locked) {
        el.aiThinkBtn.disabled = true;
        el.aiThinkBtn.classList.add("is-disabled");
        el.aiThinkBtn.classList.remove("active");
        el.aiThinkBtn.setAttribute("aria-pressed", "false");
        el.aiThinkBtn.title = tr("think.flash_lite_disabled");
      } else {
        el.aiThinkBtn.disabled = false;
        el.aiThinkBtn.classList.remove("is-disabled");
        el.aiThinkBtn.classList.toggle("active", Boolean(state.aiThink));
        el.aiThinkBtn.setAttribute("aria-pressed", String(Boolean(state.aiThink)));
        el.aiThinkBtn.title = tr("charts.ai_think_title");
      }
    }
    syncChartsThinkingDepthControls();
  }

  function closeChartsThinkingDepthPopover() {
    if (el.aiThinkingDepthPopover) {
      el.aiThinkingDepthPopover.classList.add("hidden");
    }
    if (el.aiThinkingDepthBtn) {
      el.aiThinkingDepthBtn.classList.remove("is-open");
      el.aiThinkingDepthBtn.setAttribute("aria-expanded", "false");
    }
  }

  function syncChartsThinkingDepthControls() {
    const level = normalizeThinkingLevel(state.aiThinkingLevel);
    state.aiThinkingLevel = level;
    const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
    const locked = isFlashLiteModel(selectedModel);
    const isDepthActive = !locked && level !== "auto";
    const labelText = tr(`thinking_depth.label_${level}`);
    if (el.aiThinkingDepthLabel) {
      el.aiThinkingDepthLabel.textContent = labelText;
    }
    if (el.aiThinkingDepthBtn) {
      el.aiThinkingDepthBtn.disabled = locked;
      el.aiThinkingDepthBtn.classList.toggle("is-disabled", locked);
      el.aiThinkingDepthBtn.classList.toggle("active", isDepthActive);
      el.aiThinkingDepthBtn.setAttribute("aria-pressed", String(isDepthActive));
      el.aiThinkingDepthBtn.title = locked
        ? tr("think.flash_lite_disabled")
        : isDepthActive
          ? labelText
          : tr("thinking_depth.btn_title_auto");
    }
    if (el.aiThinkingDepthPopover && !el.aiThinkingDepthPopover.classList.contains("hidden")) {
      renderChartsThinkingDepthPopover();
    }
  }

  function selectChartsThinkingLevel(level) {
    const nextLevel = normalizeThinkingLevel(level);
    state.aiThinkingLevel = nextLevel;
    const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
    if (!isFlashLiteModel(selectedModel) && (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high")) {
      if (state.aiThinkExplicit === false) {
        state.aiThinkExplicit = null;
      }
    }
    saveAiTogglePrefs();
    syncAiTogglesUI();
    closeChartsThinkingDepthPopover();
  }

  function renderChartsThinkingDepthPopover() {
    if (!el.aiThinkingDepthPopover) return;
    const activeLevel = normalizeThinkingLevel(state.aiThinkingLevel);
    el.aiThinkingDepthPopover.innerHTML = "";

    const header = document.createElement("div");
    header.className = "thinking-depth-popover-header";
    header.textContent = tr("thinking_depth.popover_header");
    el.aiThinkingDepthPopover.appendChild(header);

    THINKING_DEPTH_OPTIONS.forEach((opt) => {
      const isSelected = opt === activeLevel;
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
        btn.appendChild(createCheckIconSvg("ui-icon ui-icon-xs thinking-depth-option-check"));
      }
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectChartsThinkingLevel(opt);
      });
      el.aiThinkingDepthPopover.appendChild(btn);
    });
  }

  function updateStudioThinkingBox(boxEl, thinkState) {
    if (!boxEl) return;
    const text = String((thinkState && thinkState.text) || "");
    if (!text.trim()) {
      boxEl.classList.add("hidden");
      boxEl.classList.remove("is-streaming", "is-interrupted");
      boxEl.open = false;
      const contentEl = boxEl.querySelector(".thinking-content");
      if (contentEl) contentEl.textContent = "";
      return;
    }

    boxEl.classList.remove("hidden");
    const isStreaming = Boolean(thinkState && thinkState.isStreaming);
    const isTruncated = Boolean(thinkState && thinkState.truncated);
    const isInterrupted = Boolean(thinkState && thinkState.interrupted);
    const isCompleted = Boolean(thinkState && thinkState.completed);
    const durationSec = Number(thinkState && thinkState.durationSec);

    if (isStreaming && !thinkState.userToggled) {
      boxEl.open = true;
    } else if (isCompleted && !thinkState.userToggled) {
      boxEl.open = false;
    }

    boxEl.classList.toggle("is-streaming", isStreaming);
    boxEl.classList.toggle("is-interrupted", !isStreaming && (isTruncated || isInterrupted));

    const titleEl = boxEl.querySelector(".thinking-title");
    if (titleEl) {
      if (isStreaming) {
        titleEl.textContent = tr("think.thinking_live");
      } else if (isTruncated) {
        titleEl.textContent = tr("think.shortened_heading");
      } else if (isInterrupted) {
        titleEl.textContent =
          thinkState.doneReason === "stopped"
            ? tr("think.stopped_heading")
            : thinkState.doneReason === "interrupted"
              ? tr("think.interrupted_stream")
              : tr("think.interrupted_limit");
      } else if (Number.isFinite(durationSec) && durationSec >= 1) {
        titleEl.textContent = tr("think.heading_timed", {
          heading: tr("think.heading"),
          seconds: durationSec,
        });
      } else {
        titleEl.textContent = tr("think.heading");
      }
    }

    const badgeEl = boxEl.querySelector(".thinking-depth-badge");
    if (badgeEl) {
      const reqLvl = normalizeThinkingLevel(thinkState && thinkState.requestedLevel);
      const effLvl = normalizeThinkingLevel((thinkState && thinkState.effectiveLevel) || reqLvl);
      if (reqLvl === "auto" && (effLvl === "low" || effLvl === "medium" || effLvl === "high")) {
        badgeEl.dataset.level = effLvl;
        badgeEl.textContent = tr("thinking_depth.badge_auto_detail", {
          level: tr(`thinking_depth.level_${effLvl}`),
        });
      } else {
        badgeEl.dataset.level = effLvl;
        badgeEl.textContent =
          effLvl === "auto" ? tr("thinking_depth.auto") : tr(`thinking_depth.level_${effLvl}`);
      }
      badgeEl.classList.remove("hidden");
    }

    const contentEl = boxEl.querySelector(".thinking-content");
    if (contentEl && contentEl.textContent !== text) {
      contentEl.textContent = text;
    }
  }

  function buildAiChartPrompt(instruction, options = {}) {
    const webSearch = Boolean(options.webSearch);
    const csvLines = [state.table.headers, ...state.table.rows]
      .slice(0, 35)
      .map((r) => r.join(", "))
      .join("\n");
    const rules = [
      "You are the data & chart designer for Ilkor Chart Studio.",
      "STRICT OUTPUT FORMAT: Return ONLY one valid JSON object and NO Python code, NO matplotlib snippets, NO markdown prose before or after the JSON.",
      "DO NOT write Python or matplotlib code for data charts (`bar`, `barh`, `line`, `area`, `pie`, `donut`, `scatter`, `radar`, `stacked_bar`, `combo`). Our application compiles the JSON into safe matplotlib code automatically.",
      "Exact required JSON schema:",
      "{",
      '  "title": "Chart Title",',
      '  "chart_type": "bar",',
      '  "x_label": "X Axis",',
      '  "y_label": "Y Axis",',
      '  "categories": ["A", "B", "C"],',
      '  "series_names": ["Value"],',
      '  "series_data": [[10, 20, 30]]',
      "}",
      "Validation rules: `series_data` MUST be a 2D array with `len(series_data) == len(series_names)`, every inner array must have `len == len(categories)`, and every value in `series_data` must be a plain JSON number (never strings with units).",
    ];
    if (webSearch) {
      rules.push(
        "WEB SEARCH ENABLED: When the user asks for statistics, exchange rates, population, prices, rankings, or current figures, rely on the verified numbers from <search_results> and put those exact numeric figures into `categories`, `series_names`, and `series_data`."
      );
    }
    return [
      ...rules,
      "",
      `Current chart settings: type=${state.settings.chartType}, title=${JSON.stringify(state.settings.title)}, x_label=${JSON.stringify(state.settings.xlabel)}, y_label=${JSON.stringify(state.settings.ylabel)}`,
      "Current table (CSV):",
      csvLines,
      "",
      `User instruction: ${instruction}`,
    ].join("\n");
  }

  async function handleAiSubmit(event) {
    event.preventDefault();
    if (state.aiBusy) return;
    const instruction = el.aiPrompt ? el.aiPrompt.value.trim() : "";
    if (!instruction) {
      setAiStatus(tr("charts.ai_err_empty"), "error");
      return;
    }

    const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
    const useWebSearch = Boolean(state.aiWebSearch);
    const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
    const useThinking = resolveEffectiveChartsThinkFlag(selectedModel);
    const thinkUiState = {
      text: "",
      isStreaming: false,
      completed: false,
      truncated: false,
      interrupted: false,
      doneReason: "",
      durationSec: null,
      requestedLevel: thinkingLevel,
      effectiveLevel: thinkingLevel,
      userToggled: false,
    };
    updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);

    state.aiBusy = true;
    abortChartsAiRequest();
    const controller = new AbortController();
    state.aiAbortController = controller;
    if (el.aiApplyBtn) el.aiApplyBtn.disabled = true;
    setAiStatus(
      useWebSearch
        ? tr("charts.ai_searching")
        : useThinking
          ? tr("charts.ai_thinking")
          : tr("charts.ai_working")
    );

    let streamReader = null;
    try {
      const isAutoMode = selectedModel === "auto";
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          mode: isAutoMode ? "auto" : "manual",
          model: isAutoMode ? null : selectedModel,
          incognito: true,
          think: useThinking,
          enable_thinking: useThinking,
          thinking_level: thinkingLevel,
          web_search: useWebSearch,
          search_mode: useWebSearch ? "web" : "off",
          search_query: useWebSearch ? instruction : undefined,
          message: buildAiChartPrompt(instruction, { webSearch: useWebSearch }),
        }),
      });

      if (response.status === 401) {
        throw new Error(tr("charts.ai_err_auth"));
      }
      if (!response.ok || !response.body) {
        let serverDetail = "";
        try {
          const errBody = await response.json();
          if (errBody && (errBody.detail || errBody.error)) {
            serverDetail = String(errBody.detail || errBody.error);
          }
        } catch {
          // Keep status-based error message
        }
        if (response.status === 429) {
          throw new Error(
            serverDetail && currentLang() === "ru"
              ? serverDetail
              : tr("charts.ai_err_rate_limit")
          );
        }
        if (response.status === 403) {
          throw new Error(
            serverDetail && currentLang() === "ru"
              ? serverDetail
              : tr("charts.ai_err_forbidden")
          );
        }
        throw new Error(serverDetail || tr("charts.ai_err_generic"));
      }

      const reader = response.body.getReader();
      streamReader = reader;
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let replyText = "";
      let streamErr = "";
      let sawWebSearch = false;
      let webSourcesCount = 0;

      const handleParsedSse = (parsed) => {
        if (!parsed) return;
        if (parsed.event === "meta" && parsed.data) {
          if (typeof parsed.data.effective_thinking_level === "string") {
            thinkUiState.effectiveLevel = normalizeThinkingLevel(parsed.data.effective_thinking_level);
          } else if (typeof parsed.data.thinking_level === "string") {
            thinkUiState.effectiveLevel = normalizeThinkingLevel(parsed.data.thinking_level);
          }
          if (typeof parsed.data.requested_thinking_level === "string") {
            thinkUiState.requestedLevel = normalizeThinkingLevel(parsed.data.requested_thinking_level);
          }
        } else if (parsed.event === "thinking" && parsed.data) {
          const delta = parsed.data.content ?? parsed.data.text ?? "";
          if (delta) {
            thinkUiState.text += String(delta);
            thinkUiState.isStreaming = true;
            updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
          }
        } else if (parsed.event === "token" && parsed.data) {
          const tokenStr = parsed.data.content ?? parsed.data.text ?? "";
          if (thinkUiState.isStreaming) {
            thinkUiState.isStreaming = false;
            updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
          }
          replyText += String(tokenStr);
        } else if (parsed.event === "done" && parsed.data) {
          thinkUiState.isStreaming = false;
          thinkUiState.completed = true;
          thinkUiState.truncated = Boolean(parsed.data.thinking_truncated);
          thinkUiState.interrupted = Boolean(parsed.data.thinking_interrupted);
          thinkUiState.doneReason = String(parsed.data.done_reason || "");
          if (Number.isFinite(parsed.data.total_duration_ms) && parsed.data.total_duration_ms >= 500) {
            thinkUiState.durationSec = Math.max(1, Math.round(parsed.data.total_duration_ms / 1000));
          }
          updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
        } else if (parsed.event === "sources") {
          sawWebSearch = true;
          const items = parsed.data && Array.isArray(parsed.data.items) ? parsed.data.items : [];
          webSourcesCount = items.length;
          if (useWebSearch) {
            setAiStatus(
              webSourcesCount > 0
                ? tr("status.sources_found_generating", { count: webSourcesCount })
                : tr("status.sources_empty")
            );
          }
        } else if (parsed.event === "status") {
          const stage = String((parsed.data && parsed.data.stage) || "").toLowerCase();
          if (stage === "rewriting") {
            sawWebSearch = true;
            setAiStatus(tr("status.rewriting"));
          } else if (stage === "searching") {
            sawWebSearch = true;
            const q = parsed.data && parsed.data.query ? String(parsed.data.query).trim().slice(0, 52) : "";
            setAiStatus(q ? tr("status.searching_query", { query: q }) : tr("status.searching"));
          } else if (stage === "reading") {
            sawWebSearch = true;
            setAiStatus(tr("status.reading"));
          } else if (stage === "generating" && useThinking) {
            setAiStatus(tr("charts.ai_thinking"));
          }
        } else if (parsed.event === "error") {
          streamErr = String(parsed.data.message || tr("charts.ai_err_generic"));
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split(/\r?\n\r?\n/);
        buffer = blocks.pop() || "";
        for (const block of blocks) {
          if (!block.trim()) continue;
          handleParsedSse(parseSseBlock(block));
        }
      }
      if (buffer.trim()) {
        handleParsedSse(parseSseBlock(buffer));
      }

      if (streamErr) {
        throw new Error(streamErr);
      }

      if (state.debounceTimer) {
        clearTimeout(state.debounceTimer);
        state.debounceTimer = null;
      }

      const parsedChartJson = extractChartJsonFromAiReply(replyText);
      if (parsedChartJson) {
        applyAiChartJson(parsedChartJson);
        switchTab("chart");
      } else {
        const extractedCode = extractPythonFromAiReply(replyText);
        if (!extractedCode) {
          throw new Error(tr("charts.ai_err_no_code"));
        }
        setCustomCodeMode(true);
        if (el.codeEditor) {
          el.codeEditor.value = extractedCode;
        }
        trySyncTableFromPythonCode(extractedCode);
        state.cachedHdPng = "";
        state.cachedHdCode = "";
        switchTab("chart");
        scheduleProjectAutosave();
        executeCodeInWorker(extractedCode, { dpi: 150, includeSvg: true });
      }

      if (useWebSearch && webSourcesCount > 0) {
        setAiStatus(tr("charts.ai_applied_web_sources", { count: webSourcesCount }), "success");
      } else if (useWebSearch && sawWebSearch) {
        setAiStatus(tr("charts.ai_applied_web"), "success");
      } else {
        setAiStatus(tr("charts.ai_applied"), "success");
      }
    } catch (err) {
      const isAbort = Boolean(err && err.name === "AbortError");
      if (isAbort && streamReader) {
        try {
          streamReader.cancel().catch(() => {});
        } catch {
          // Ignore cancel error
        }
      }
      if (thinkUiState.isStreaming || (isAbort && thinkUiState.text.trim())) {
        thinkUiState.isStreaming = false;
        thinkUiState.completed = true;
        thinkUiState.interrupted = Boolean(thinkUiState.text.trim());
        thinkUiState.doneReason = isAbort ? "stopped" : "interrupted";
        updateStudioThinkingBox(el.aiThinkingBox, thinkUiState);
      }
      if (isAbort) {
        setAiStatus("");
      } else {
        setAiStatus((err && err.message) || tr("charts.ai_err_generic"), "error");
      }
    } finally {
      if (state.aiAbortController === controller) {
        state.aiAbortController = null;
      }
      state.aiBusy = false;
      if (el.aiApplyBtn) el.aiApplyBtn.disabled = false;
    }
  }

  function runManualCodeFromEditor() {
    const code = el.codeEditor ? el.codeEditor.value : "";
    if (!code.trim()) return;
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    setCustomCodeMode(true);
    trySyncTableFromPythonCode(code);
    state.cachedHdPng = "";
    state.cachedHdCode = "";
    switchTab("chart");
    scheduleProjectAutosave();
    executeCodeInWorker(code, { dpi: 150, includeSvg: true });
  }

  function bindEvents() {
    window.addEventListener("storage", (ev) => {
      if (ev.key === STORAGE_THEME_KEY || ev.key === LEGACY_THEME_KEY) {
        applyThemeFromStorage();
        syncSettingsUI();
        if (state.settings.canvasBgMode === "auto" && !state.isCustomCodeMode) {
          syncCodeFromBuilder(true);
        }
      } else if (ev.key === STORAGE_LANG_KEY) {
        syncLangUI();
      }
    });

    if (el.resetBuilderHeaderBtn) {
      el.resetBuilderHeaderBtn.addEventListener("click", resetToBuilderAndRender);
    }

    el.templateButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        loadTemplate(btn.dataset.template, true);
      });
    });

    if (el.tableEl) {
      el.tableEl.addEventListener("paste", handleTablePaste);
    }

    if (el.addRowBtn) {
      el.addRowBtn.addEventListener("click", () => {
        const row = state.table.headers.map((_, colIdx) =>
          colIdx === 0 ? `${tr("charts.table_row_prefix")} ${state.table.rows.length + 1}` : "0"
        );
        state.table.rows.push(row);
        syncSeriesColors(false);
        renderSeriesColorPickers();
        renderTable();
        onBuilderMutated();
      });
    }

    if (el.addColBtn) {
      el.addColBtn.addEventListener("click", () => {
        state.table.headers.push(`${tr("charts.table_col_prefix")} ${state.table.headers.length}`);
        state.table.rows.forEach((row) => row.push("0"));
        syncSeriesColors(false);
        renderSeriesColorPickers();
        renderTable();
        onBuilderMutated();
      });
    }

    if (el.transposeBtn) {
      el.transposeBtn.addEventListener("click", handleTransposeTable);
    }

    if (el.importCsvBtn && el.csvFileInput) {
      el.importCsvBtn.addEventListener("click", () => {
        el.csvFileInput.click();
      });
      el.csvFileInput.addEventListener("change", handleCsvFileSelected);
    }

    if (el.exportCsvBtn) {
      el.exportCsvBtn.addEventListener("click", exportCsv);
    }

    el.typeButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.settings.chartType = btn.dataset.chartType || "line";
        syncSeriesColors(false);
        syncSettingsUI();
        onBuilderMutated();
      });
    });

    [
      [el.titleInput, "title"],
      [el.xlabelInput, "xlabel"],
      [el.ylabelInput, "ylabel"],
    ].forEach(([inputEl, prop]) => {
      if (!inputEl) return;
      inputEl.addEventListener("input", () => {
        state.settings[prop] = inputEl.value;
        onBuilderMutated();
      });
    });

    el.paletteButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.settings.palette = btn.dataset.palette || "indigo";
        syncSeriesColors(true);
        syncSettingsUI();
        onBuilderMutated();
      });
    });

    [
      [el.gridCheck, "grid"],
      [el.legendCheck, "legend"],
      [el.valuesCheck, "values"],
      [el.logXCheck, "logX"],
      [el.logYCheck, "logY"],
      [el.trendCheck, "trendLine"],
    ].forEach(([checkEl, prop]) => {
      if (!checkEl) return;
      checkEl.addEventListener("change", () => {
        state.settings[prop] = Boolean(checkEl.checked);
        onBuilderMutated();
      });
    });

    el.canvasBgButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.dataset.canvasBg;
        state.settings.canvasBgMode =
          mode === "light" || mode === "dark" || mode === "custom" ? mode : "auto";
        syncSettingsUI();
        onBuilderMutated();
      });
    });

    if (el.canvasBgColorInput) {
      el.canvasBgColorInput.addEventListener("input", () => {
        state.settings.canvasBgMode = "custom";
        state.settings.canvasCustomBg = el.canvasBgColorInput.value;
        syncSettingsUI();
        onBuilderMutated();
      });
    }

    if (el.gridColorInput) {
      el.gridColorInput.addEventListener("input", () => {
        state.settings.gridColor = el.gridColorInput.value;
        onBuilderMutated();
      });
    }

    if (el.resetGridColorBtn) {
      el.resetGridColorBtn.addEventListener("click", () => {
        state.settings.gridColor = "";
        syncSettingsUI();
        onBuilderMutated();
      });
    }

    if (el.alphaRangeInput) {
      el.alphaRangeInput.addEventListener("input", () => {
        state.settings.fillAlpha = Number(el.alphaRangeInput.value || 85);
        if (el.alphaValueEl) {
          el.alphaValueEl.textContent = `${state.settings.fillAlpha}%`;
        }
        onBuilderMutated();
      });
    }

    el.aspectButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const aspect = btn.dataset.aspect;
        state.settings.aspectRatio = ASPECT_FIGSIZE[aspect] ? aspect : "16:9";
        syncSettingsUI();
        onBuilderMutated();
      });
    });

    el.tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        switchTab(btn.dataset.tab);
      });
    });

    if (el.runCodeBtn) {
      el.runCodeBtn.addEventListener("click", runManualCodeFromEditor);
    }

    if (el.syncFromTableBtn) {
      el.syncFromTableBtn.addEventListener("click", resetToBuilderAndRender);
    }

    if (el.codeEditor) {
      el.codeEditor.addEventListener("input", () => {
        setCustomCodeMode(true);
        state.cachedHdPng = "";
        state.cachedHdCode = "";
        scheduleProjectAutosave();
      });
      el.codeEditor.addEventListener("blur", () => {
        if (state.isCustomCodeMode && trySyncTableFromPythonCode(el.codeEditor.value)) {
          showToast(tr("charts.table_synced_from_code"));
          scheduleProjectAutosave();
        }
      });
      el.codeEditor.addEventListener("keydown", (ev) => {
        if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
          ev.preventDefault();
          runManualCodeFromEditor();
        }
      });
    }

    if (el.downloadPngBtn) {
      el.downloadPngBtn.addEventListener("click", handleDownloadHdPng);
    }
    if (el.downloadSvgBtn) {
      el.downloadSvgBtn.addEventListener("click", handleDownloadSvg);
    }
    if (el.downloadPyBtn) {
      el.downloadPyBtn.addEventListener("click", handleDownloadPy);
    }
    if (el.sendToSlidesBtn) {
      el.sendToSlidesBtn.addEventListener("click", openSendToSlidesModal);
    }
    if (el.closeSendModalBtn) {
      el.closeSendModalBtn.addEventListener("click", closeSendToSlidesModal);
    }
    if (el.sendModal) {
      el.sendModal.addEventListener("click", (ev) => {
        if (ev.target === el.sendModal) {
          closeSendToSlidesModal();
        }
      });
    }
    if (el.sendModeChartBtn) {
      el.sendModeChartBtn.addEventListener("click", () => {
        closeSendToSlidesModal();
        handleSendToSlides("chart_data");
      });
    }
    if (el.sendModeImageBtn) {
      el.sendModeImageBtn.addEventListener("click", () => {
        closeSendToSlidesModal();
        handleSendToSlides("chart_image");
      });
    }
    if (el.newProjectBtn) {
      el.newProjectBtn.addEventListener("click", createNewProjectFromDefault);
    }

    if (el.aiModel) {
      el.aiModel.addEventListener("change", () => {
        syncChartsModelPickerTrigger();
        syncAiTogglesUI();
      });
    }

    if (el.aiModelTrigger) {
      el.aiModelTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const isHidden = el.aiModelPopover && el.aiModelPopover.classList.contains("hidden");
        if (!isHidden) {
          closeChartsModelPopover();
          return;
        }
        renderChartsModelPopover();
        el.aiModelTrigger.classList.add("is-open");
        el.aiModelTrigger.setAttribute("aria-expanded", "true");
        positionChartsPopover(el.aiModelTrigger, el.aiModelPopover);
      });
    }

    if (el.aiThinkingDepthBtn) {
      el.aiThinkingDepthBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
        if (isFlashLiteModel(selectedModel)) return;
        closeChartsModelPopover();
        const isHidden =
          el.aiThinkingDepthPopover && el.aiThinkingDepthPopover.classList.contains("hidden");
        if (!isHidden) {
          closeChartsThinkingDepthPopover();
          return;
        }
        renderChartsThinkingDepthPopover();
        el.aiThinkingDepthBtn.classList.add("is-open");
        el.aiThinkingDepthBtn.setAttribute("aria-expanded", "true");
        positionChartsPopover(el.aiThinkingDepthBtn, el.aiThinkingDepthPopover);
      });
    }

    document.addEventListener("click", (ev) => {
      if (
        el.aiModelPopover &&
        !el.aiModelPopover.classList.contains("hidden") &&
        !el.aiModelPopover.contains(ev.target) &&
        (!el.aiModelTrigger || !el.aiModelTrigger.contains(ev.target))
      ) {
        closeChartsModelPopover();
      }
      if (
        el.aiThinkingDepthPopover &&
        !el.aiThinkingDepthPopover.classList.contains("hidden") &&
        !el.aiThinkingDepthPopover.contains(ev.target) &&
        (!el.aiThinkingDepthBtn || !el.aiThinkingDepthBtn.contains(ev.target))
      ) {
        closeChartsThinkingDepthPopover();
      }
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        closeChartsModelPopover();
        closeChartsThinkingDepthPopover();
      }
    });

    window.addEventListener("resize", () => {
      closeChartsModelPopover();
      closeChartsThinkingDepthPopover();
    });
    window.addEventListener("ilkor:langchange", syncLangUI);

    if (el.aiWebBtn) {
      el.aiWebBtn.addEventListener("click", () => {
        state.aiWebSearch = !state.aiWebSearch;
        saveAiTogglePrefs();
        syncAiTogglesUI();
      });
    }

    if (el.aiThinkBtn) {
      el.aiThinkBtn.addEventListener("click", () => {
        const selectedModel = el.aiModel ? el.aiModel.value : "ilkor-flash";
        if (isFlashLiteModel(selectedModel)) {
          return;
        }
        const nextVal = !resolveEffectiveChartsThinkFlag(selectedModel);
        state.aiThinkExplicit = nextVal;
        state.aiThink = nextVal;
        saveAiTogglePrefs();
        syncAiTogglesUI();
      });
    }

    if (el.aiForm) {
      el.aiForm.addEventListener("submit", handleAiSubmit);
    }

    window.addEventListener("beforeunload", flushProjectSave);
  }

  function generateProjectId() {
    return `chart_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
  }

  function createProjectSvgIcon(kind) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ui-icon ui-icon-xs");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.75");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    if (kind === "rename") {
      const p1 = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p1.setAttribute("d", "M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z");
      svg.appendChild(p1);
    } else if (kind === "duplicate") {
      const r1 = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      r1.setAttribute("x", "9");
      r1.setAttribute("y", "9");
      r1.setAttribute("width", "13");
      r1.setAttribute("height", "13");
      r1.setAttribute("rx", "2");
      const p2 = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p2.setAttribute("d", "M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1");
      svg.appendChild(r1);
      svg.appendChild(p2);
    } else {
      const p1 = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p1.setAttribute("d", "M3 6h18");
      const p2 = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p2.setAttribute("d", "M8 6V4h8v2");
      const p3 = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p3.setAttribute("d", "M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6");
      svg.appendChild(p1);
      svg.appendChild(p2);
      svg.appendChild(p3);
    }
    return svg;
  }

  function setSaveStatus(statusKey) {
    if (!el.saveStatusEl) return;
    if (!statusKey) {
      el.saveStatusEl.textContent = "";
      return;
    }
    el.saveStatusEl.textContent = tr(statusKey);
  }

  function sanitizeUserScopeKey(raw) {
    const cleaned = String(raw || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9._@-]+/g, "_");
    return cleaned || "guest";
  }

  function getScopedStorageKey(baseKey) {
    const scope = sanitizeUserScopeKey(state.userScopeKey);
    return `${baseKey}:${scope}`;
  }

  async function resolveUserScopeKey() {
    try {
      const res = await fetch("/api/auth/status", { credentials: "same-origin" });
      if (res.ok) {
        const data = await res.json();
        if (data && data.authenticated && data.user) {
          const u = data.user;
          const idPart = u.id !== undefined && u.id !== null ? String(u.id) : "";
          const rawKey = idPart || u.username || u.email || "";
          if (rawKey) {
            state.userScopeKey = sanitizeUserScopeKey(rawKey);
            return state.userScopeKey;
          }
        }
        state.userScopeKey = "guest";
        return state.userScopeKey;
      }
    } catch {
      // Fallback below
    }
    try {
      const meRes = await fetch("/api/auth/me", { credentials: "same-origin" });
      if (meRes.ok) {
        const meData = await meRes.json();
        if (meData && meData.user) {
          const u = meData.user;
          const idPart = u.id !== undefined && u.id !== null ? String(u.id) : "";
          state.userScopeKey = sanitizeUserScopeKey(idPart || u.username || u.email || "");
          return state.userScopeKey;
        }
      }
    } catch {
      // Fallback to guest
    }
    state.userScopeKey = "guest";
    return state.userScopeKey;
  }

  function migrateLegacyChartProjectsIfNeeded() {
    if (state.userScopeKey === "guest") return;
    try {
      const scopedProjectsKey = getScopedStorageKey(STORAGE_PROJECTS_KEY);
      const existingScoped = localStorage.getItem(scopedProjectsKey);
      const legacyRaw = localStorage.getItem(STORAGE_PROJECTS_KEY);
      if (!existingScoped && legacyRaw) {
        localStorage.setItem(scopedProjectsKey, legacyRaw);
        const legacyActive = localStorage.getItem(STORAGE_ACTIVE_PROJECT_KEY);
        if (legacyActive) {
          localStorage.setItem(getScopedStorageKey(STORAGE_ACTIVE_PROJECT_KEY), legacyActive);
        }
      }
      if (legacyRaw !== null) {
        localStorage.removeItem(STORAGE_PROJECTS_KEY);
      }
      if (localStorage.getItem(STORAGE_ACTIVE_PROJECT_KEY) !== null) {
        localStorage.removeItem(STORAGE_ACTIVE_PROJECT_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  }

  function readProjectsFromStorage() {
    try {
      const raw = localStorage.getItem(getScopedStorageKey(STORAGE_PROJECTS_KEY));
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed.filter((p) => p && typeof p === "object" && p.id) : [];
    } catch {
      return [];
    }
  }

  function writeProjectsToStorage() {
    try {
      localStorage.setItem(getScopedStorageKey(STORAGE_PROJECTS_KEY), JSON.stringify(state.projects));
      if (state.activeProjectId) {
        localStorage.setItem(getScopedStorageKey(STORAGE_ACTIVE_PROJECT_KEY), state.activeProjectId);
      }
    } catch {
      // Ignore storage quota errors
    }
  }

  function snapshotCurrentState() {
    const editorCode = el.codeEditor ? el.codeEditor.value : "";
    return {
      activeTemplate: state.activeTemplate,
      table: {
        headers: [...state.table.headers],
        rows: state.table.rows.map((r) => [...r]),
      },
      settings: {
        ...state.settings,
        seriesColors: Array.isArray(state.settings.seriesColors) ? [...state.settings.seriesColors] : [],
      },
      isCustomCodeMode: Boolean(state.isCustomCodeMode),
      customCode: state.isCustomCodeMode ? editorCode : "",
      code: editorCode,
    };
  }

  function createBlankDefaultProject(nextNum) {
    const projectName = tr("charts.project_new_name", { n: nextNum });
    const colLabel = `${tr("charts.col_placeholder")} 1`;
    const seriesLabel = `${tr("charts.table_col_prefix")} 1`;
    const rowPrefix = tr("charts.table_row_prefix");
    return {
      id: generateProjectId(),
      name: projectName,
      updatedAt: Date.now(),
      activeTemplate: "",
      table: {
        headers: [colLabel, seriesLabel],
        rows: [
          [`${rowPrefix} 1`, "25"],
          [`${rowPrefix} 2`, "45"],
          [`${rowPrefix} 3`, "35"],
          [`${rowPrefix} 4`, "60"],
        ],
      },
      settings: {
        chartType: "bar",
        title: projectName,
        xlabel: colLabel,
        ylabel: seriesLabel,
        palette: "indigo",
        seriesColors: [PALETTES.indigo[0]],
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
      isCustomCodeMode: false,
      customCode: "",
      code: "",
    };
  }

  function flushProjectSave() {
    if (state.saveTimer) {
      clearTimeout(state.saveTimer);
      state.saveTimer = null;
    }
    if (!state.activeProjectId) return;
    const idx = state.projects.findIndex((p) => p.id === state.activeProjectId);
    if (idx === -1) return;
    const snap = snapshotCurrentState();
    state.projects[idx] = {
      ...state.projects[idx],
      ...snap,
      updatedAt: Date.now(),
    };
    writeProjectsToStorage();
    setSaveStatus("charts.project_saved");
  }

  function scheduleProjectAutosave() {
    if (!state.activeProjectId) return;
    setSaveStatus("charts.project_saving");
    if (state.saveTimer) {
      clearTimeout(state.saveTimer);
    }
    state.saveTimer = setTimeout(() => {
      state.saveTimer = null;
      flushProjectSave();
    }, AUTOSAVE_MS);
  }

  function applyProjectSnapshot(project, shouldRender = true) {
    if (!project) return;
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    state.queuedRun = null;

    const fallbackTpl = getLocalizedTemplates(currentLang()).sales;
    state.activeTemplate =
      project.activeTemplate !== undefined ? String(project.activeTemplate || "") : "sales";
    const tbl = project.table && Array.isArray(project.table.headers) ? project.table : fallbackTpl;
    state.table.headers = tbl.headers.length >= 2 ? [...tbl.headers] : [...fallbackTpl.headers];
    state.table.rows = Array.isArray(tbl.rows) && tbl.rows.length > 0
      ? tbl.rows.map((r) => (Array.isArray(r) ? [...r] : []))
      : fallbackTpl.rows.map((r) => [...r]);

    const s = project.settings && typeof project.settings === "object" ? project.settings : {};
    state.settings = {
      chartType: s.chartType || "bar",
      title: s.title !== undefined ? String(s.title) : fallbackTpl.title,
      xlabel: s.xlabel !== undefined ? String(s.xlabel) : fallbackTpl.xlabel,
      ylabel: s.ylabel !== undefined ? String(s.ylabel) : fallbackTpl.ylabel,
      palette: s.palette && PALETTES[s.palette] ? s.palette : "indigo",
      seriesColors: Array.isArray(s.seriesColors) ? [...s.seriesColors] : [],
      grid: s.grid !== undefined ? Boolean(s.grid) : true,
      legend: s.legend !== undefined ? Boolean(s.legend) : true,
      values: s.values !== undefined ? Boolean(s.values) : false,
      logX: Boolean(s.logX),
      logY: Boolean(s.logY),
      trendLine: Boolean(s.trendLine),
      canvasBgMode: s.canvasBgMode || "auto",
      canvasCustomBg: s.canvasCustomBg || "#f8fafc",
      gridColor: s.gridColor || "",
      fillAlpha: Number.isFinite(Number(s.fillAlpha)) ? Number(s.fillAlpha) : 85,
      aspectRatio: ASPECT_FIGSIZE[s.aspectRatio] ? s.aspectRatio : "16:9",
    };

    syncSeriesColors(false);
    setCustomCodeMode(Boolean(project.isCustomCodeMode));
    syncSettingsUI();
    renderTable();

    state.lastPngs = [];
    state.lastSvgs = [];
    state.cachedHdPng = "";
    state.cachedHdCode = "";
    showConsole("", false);

    const activeCustomCode = String(project.customCode || project.code || "");
    if (project.isCustomCodeMode && activeCustomCode.trim()) {
      if (el.codeEditor) {
        el.codeEditor.value = activeCustomCode;
      }
      if (shouldRender) {
        executeCodeInWorker(activeCustomCode, { dpi: 150, includeSvg: true });
      }
    } else {
      const generated = generateMatplotlibCode();
      project.code = generated;
      if (el.codeEditor) {
        el.codeEditor.value = generated;
      }
      if (shouldRender) {
        executeCodeInWorker(generated, { dpi: 150, includeSvg: true });
      }
    }
  }

  function switchProject(projectId) {
    if (!projectId || projectId === state.activeProjectId) return;
    abortChartsAiRequest();
    flushProjectSave();
    const target = state.projects.find((p) => p.id === projectId);
    if (!target) return;
    state.activeProjectId = target.id;
    state.renamingProjectId = "";
    writeProjectsToStorage();
    renderProjectsList();
    applyProjectSnapshot(target, true);
  }

  function createNewProjectFromDefault() {
    abortChartsAiRequest();
    flushProjectSave();
    if (state.debounceTimer) {
      clearTimeout(state.debounceTimer);
      state.debounceTimer = null;
    }
    state.renamingProjectId = "";
    setAiStatus("");
    if (el.aiPrompt) el.aiPrompt.value = "";

    const nextNum = state.projects.length + 1;
    const project = createBlankDefaultProject(nextNum);
    state.projects.unshift(project);
    state.activeProjectId = project.id;
    applyProjectSnapshot(project, true);
    writeProjectsToStorage();
    renderProjectsList();
    setSaveStatus("charts.project_saved");
    showToast(tr("charts.project_created"));
  }

  function duplicateProject(projectId) {
    flushProjectSave();
    const src = state.projects.find((p) => p.id === projectId);
    if (!src) return;
    const clone = JSON.parse(JSON.stringify(src));
    clone.id = generateProjectId();
    clone.name = `${src.name} (2)`;
    clone.updatedAt = Date.now();
    state.projects.unshift(clone);
    state.activeProjectId = clone.id;
    writeProjectsToStorage();
    renderProjectsList();
    applyProjectSnapshot(clone, true);
    showToast(tr("charts.project_duplicated"));
  }

  function deleteProject(projectId) {
    const idx = state.projects.findIndex((p) => p.id === projectId);
    if (idx === -1) return;
    const wasActive = state.projects[idx].id === state.activeProjectId;
    if (wasActive) {
      abortChartsAiRequest();
    }
    state.projects.splice(idx, 1);

    if (state.projects.length === 0) {
      const fresh = createBlankDefaultProject(1);
      state.projects.push(fresh);
      state.activeProjectId = fresh.id;
      applyProjectSnapshot(fresh, true);
      writeProjectsToStorage();
      renderProjectsList();
      showToast(tr("charts.project_deleted"));
      return;
    }

    if (wasActive) {
      const next = state.projects[Math.min(idx, state.projects.length - 1)];
      state.activeProjectId = next.id;
      writeProjectsToStorage();
      renderProjectsList();
      applyProjectSnapshot(next, true);
    } else {
      writeProjectsToStorage();
      renderProjectsList();
    }
    showToast(tr("charts.project_deleted"));
  }

  function renderProjectsList() {
    if (!el.projectsList) return;
    el.projectsList.innerHTML = "";
    state.projects.forEach((proj) => {
      const row = document.createElement("div");
      row.className = `charts-project-item${proj.id === state.activeProjectId ? " active" : ""}`;
      row.dataset.projectId = proj.id;

      const nameWrap = document.createElement("div");
      nameWrap.className = "charts-project-name-wrap";

      if (state.renamingProjectId === proj.id) {
        const input = document.createElement("input");
        input.type = "text";
        input.className = "charts-project-rename-input";
        input.value = proj.name || tr("charts.project_untitled", { n: 1 });
        const commitRename = () => {
          const val = input.value.trim();
          if (val) {
            proj.name = val;
            proj.updatedAt = Date.now();
            writeProjectsToStorage();
          }
          state.renamingProjectId = "";
          renderProjectsList();
        };
        input.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter") {
            ev.preventDefault();
            commitRename();
          } else if (ev.key === "Escape") {
            state.renamingProjectId = "";
            renderProjectsList();
          }
        });
        input.addEventListener("blur", commitRename);
        input.addEventListener("click", (ev) => ev.stopPropagation());
        nameWrap.appendChild(input);
        setTimeout(() => {
          input.focus();
          input.select();
        }, 0);
      } else {
        const span = document.createElement("span");
        span.className = "charts-project-name";
        span.textContent = proj.name || tr("charts.project_untitled", { n: 1 });
        span.title = span.textContent;
        span.addEventListener("dblclick", (ev) => {
          ev.stopPropagation();
          state.renamingProjectId = proj.id;
          renderProjectsList();
        });
        nameWrap.appendChild(span);
      }

      const actions = document.createElement("div");
      actions.className = "charts-project-actions";

      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "charts-project-icon-btn";
      renameBtn.title = tr("charts.project_rename");
      renameBtn.setAttribute("aria-label", tr("charts.project_rename"));
      renameBtn.appendChild(createProjectSvgIcon("rename"));
      renameBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        state.renamingProjectId = proj.id;
        renderProjectsList();
      });

      const dupBtn = document.createElement("button");
      dupBtn.type = "button";
      dupBtn.className = "charts-project-icon-btn";
      dupBtn.title = tr("charts.project_duplicate");
      dupBtn.setAttribute("aria-label", tr("charts.project_duplicate"));
      dupBtn.appendChild(createProjectSvgIcon("duplicate"));
      dupBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        duplicateProject(proj.id);
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "charts-project-icon-btn is-danger";
      delBtn.title = tr("charts.project_delete");
      delBtn.setAttribute("aria-label", tr("charts.project_delete"));
      delBtn.appendChild(createProjectSvgIcon("delete"));
      delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        deleteProject(proj.id);
      });

      actions.appendChild(renameBtn);
      actions.appendChild(dupBtn);
      actions.appendChild(delBtn);

      row.appendChild(nameWrap);
      row.appendChild(actions);
      row.addEventListener("click", () => switchProject(proj.id));
      el.projectsList.appendChild(row);
    });
  }

  function mapChartTypeForSlides(chartType) {
    const raw = String(chartType || "column").trim().toLowerCase();
    if (raw === "barh") return "bar";
    if (raw === "line") return "line";
    if (raw === "area") return "area";
    if (raw === "pie") return "pie";
    if (raw === "donut") return "doughnut";
    return "column";
  }

  function openSendToSlidesModal() {
    if (!el.sendModal) {
      handleSendToSlides("chart_data");
      return;
    }
    if (el.sendModeImageBtn) {
      const hasPng = Array.isArray(state.lastPngs) && Boolean(state.lastPngs[0]);
      el.sendModeImageBtn.classList.toggle("is-empty-preview", !hasPng);
    }
    el.sendModal.classList.remove("hidden");
  }

  function closeSendToSlidesModal() {
    if (el.sendModal) {
      el.sendModal.classList.add("hidden");
    }
  }

  function handleSendToSlides(mode = "chart_data") {
    const transferMode = mode === "chart_image" ? "chart_image" : "chart_data";
    const latestPng = Array.isArray(state.lastPngs) && state.lastPngs[0] ? String(state.lastPngs[0]) : "";
    if (transferMode === "chart_image" && !latestPng) {
      showToast(tr("charts.send_no_png"));
      return;
    }
    flushProjectSave();
    const palette = getActivePaletteColors();
    const resolvedColors =
      Array.isArray(state.settings.seriesColors) && state.settings.seriesColors.length > 0
        ? [...state.settings.seriesColors]
        : [...palette];
    const transferPayload = {
      source: "charts",
      transferMode,
      createdAt: Date.now(),
      title: String(state.settings.title || "").trim() || tr("charts.studio_title"),
      xlabel: String(state.settings.xlabel || ""),
      ylabel: String(state.settings.ylabel || ""),
      chartType: mapChartTypeForSlides(state.settings.chartType),
      rawChartType: state.settings.chartType,
      headers: [...state.table.headers],
      rows: state.table.rows.map((r) => [...r]),
      seriesColors: resolvedColors,
      imageDataUrl: transferMode === "chart_image" ? latestPng : "",
    };
    const serialized = JSON.stringify(transferPayload);
    const scopedTransferKey = getScopedStorageKey(TRANSFER_SLIDE_KEY);
    let stored = false;
    try {
      localStorage.setItem(scopedTransferKey, serialized);
      stored = true;
    } catch {
      // Quota exceeded: try sessionStorage below
    }
    try {
      sessionStorage.setItem(scopedTransferKey, serialized);
      stored = true;
    } catch {
      // Ignore storage error
    }
    if (!stored) {
      showToast(tr("charts.send_storage_failed"));
      return;
    }
    window.location.href = "/slides";
  }

  function checkPendingChatToChartsTransfer() {
    const scopedKey = getScopedStorageKey(CHAT_TO_CHARTS_KEY);
    let raw = "";
    try {
      raw = localStorage.getItem(scopedKey) || "";
      if (!raw && state.userScopeKey === "guest") {
        raw = localStorage.getItem(CHAT_TO_CHARTS_KEY) || "";
      }
      if (raw) {
        localStorage.removeItem(scopedKey);
        if (state.userScopeKey === "guest") localStorage.removeItem(CHAT_TO_CHARTS_KEY);
      }
    } catch {
      raw = "";
    }
    if (!raw) return;

    let payload = null;
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = null;
    }
    if (!payload || (!payload.content && !payload.prompt)) return;

    createNewProjectFromDefault();
    const parts = [];
    if (payload.prompt) parts.push(`User request: ${String(payload.prompt).trim()}`);
    if (payload.content) {
      parts.push(`Extract structured quantitative data from this response and build the best chart:\n${String(payload.content).trim()}`);
    }
    const instruction = parts.join("\n\n").slice(0, 4000);
    if (el.aiPrompt) {
      el.aiPrompt.value = instruction;
    }
    showToast(tr("charts.chat_transfer_building"));
    handleAiSubmit({ preventDefault() {} });
  }

  async function bootstrap() {
    applyThemeFromStorage();
    loadAiTogglePrefs();
    renderPaletteSwatches();
    syncLangUI();
    syncChartsModelPickerTrigger();
    syncAiTogglesUI();
    bindEvents();
    fetchChartsModels();

    await resolveUserScopeKey();
    migrateLegacyChartProjectsIfNeeded();

    state.projects = readProjectsFromStorage();
    let storedActiveId = "";
    try {
      storedActiveId = localStorage.getItem(getScopedStorageKey(STORAGE_ACTIVE_PROJECT_KEY)) || "";
    } catch {
      storedActiveId = "";
    }

    let draftCode = "";
    try {
      const scopedDraftKey = getScopedStorageKey(SESSION_DRAFT_KEY);
      draftCode =
        sessionStorage.getItem(scopedDraftKey) ||
        (state.userScopeKey === "guest" ? sessionStorage.getItem(SESSION_DRAFT_KEY) : "") ||
        "";
      if (draftCode) {
        sessionStorage.removeItem(scopedDraftKey);
        if (state.userScopeKey === "guest") sessionStorage.removeItem(SESSION_DRAFT_KEY);
      }
    } catch {
      draftCode = "";
    }

    if (draftCode.trim()) {
      loadTemplate("sales", false);
      setCustomCodeMode(true);
      if (el.codeEditor) {
        el.codeEditor.value = draftCode;
      }
      trySyncTableFromPythonCode(draftCode);
      const draftProj = {
        id: generateProjectId(),
        name: tr("charts.project_untitled", { n: state.projects.length + 1 }),
        updatedAt: Date.now(),
        ...snapshotCurrentState(),
      };
      state.projects.unshift(draftProj);
      state.activeProjectId = draftProj.id;
      writeProjectsToStorage();
      renderProjectsList();
      setSaveStatus("charts.project_saved");
      showToast(tr("charts.draft_loaded"));
      executeCodeInWorker(draftCode, { dpi: 150, includeSvg: true });
    } else if (state.projects.length > 0) {
      const target =
        state.projects.find((p) => p.id === storedActiveId) || state.projects[0];
      state.activeProjectId = target.id;
      writeProjectsToStorage();
      renderProjectsList();
      setSaveStatus("charts.project_saved");
      applyProjectSnapshot(target, true);
    } else {
      loadTemplate("sales", false);
      const generated = generateMatplotlibCode();
      if (el.codeEditor) {
        el.codeEditor.value = generated;
      }
      const firstProj = {
        id: generateProjectId(),
        name: state.settings.title || tr("charts.project_untitled", { n: 1 }),
        updatedAt: Date.now(),
        ...snapshotCurrentState(),
      };
      state.projects = [firstProj];
      state.activeProjectId = firstProj.id;
      writeProjectsToStorage();
      renderProjectsList();
      setSaveStatus("charts.project_saved");
      executeCodeInWorker(generated, { dpi: 150, includeSvg: true });
    }

    if (!draftCode.trim()) {
      checkPendingChatToChartsTransfer();
    }
  }

  bootstrap();
})();
