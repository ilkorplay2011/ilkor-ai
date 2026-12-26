/* Ilkor AI — Presentation Studio: константы, темы слайдов, нормализаторы, state и DOM-ссылки. */
"use strict";

const STORAGE_THEME_KEY = "ilkor_theme";
const LEGACY_THEME_KEY = "ilkor_ai_theme_v1";
const STORAGE_LANG_KEY = "ilkor_lang";
const STORAGE_PROJECTS_KEY = "ilkor_slide_projects_v1";
const STORAGE_ACTIVE_PROJECT_KEY = "ilkor_slide_active_project_v1";
const CHARTS_PROJECTS_KEY = "ilkor_chart_projects_v1";
const TRANSFER_SLIDE_KEY = "ilkor_pending_slide_transfer";
const CHAT_TO_SLIDES_KEY = "ilkor_pending_chat_to_slides";
const STORAGE_AI_WEB_KEY = "ilkor_slides_ai_web_v1";
const STORAGE_AI_THINK_KEY = "ilkor_slides_ai_think_v1";
const STORAGE_AI_THINKING_LEVEL_KEY = "ilkor_slides_ai_thinking_level_v1";
const STORAGE_SETTINGS_KEY = "ilkor_ai_settings_v1";
const THINKING_DEPTH_OPTIONS = ["auto", "low", "medium", "high"];
const VALID_THEMES = new Set([
  "cream",
  "light",
  "dark",
  "midnight",
  "emerald",
  "nordic",
  "amethyst",
]);
const AUTOSAVE_MS = 400;

function computeHexLuminance(hex) {
  const cleaned = String(hex || "").replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(cleaned)) return 0.5;
  const r = parseInt(cleaned.slice(0, 2), 16) / 255;
  const g = parseInt(cleaned.slice(2, 4), 16) / 255;
  const b = parseInt(cleaned.slice(4, 6), 16) / 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function makeSlideTheme(category, spec) {
  const bg = spec.bg;
  const surface = spec.card_bg;
  const accent = spec.accent;
  const tblHeadText = computeHexLuminance(accent) > 0.56 ? "#0F172A" : "#FFFFFF";
  const accentText = tblHeadText;
  return {
    category,
    bg,
    surface,
    card_bg: surface,
    border: spec.border,
    title: spec.text,
    text: spec.text,
    muted: spec.muted,
    accent,
    accent2: spec.accent_secondary,
    accent_secondary: spec.accent_secondary,
    accentText,
    tblHeadBg: accent,
    tblHeadText,
    tblEven: surface,
    tblOdd: bg,
    series: spec.chart_palette,
  };
}

const SLIDE_THEMES = {
  // --- DARK (6) ---
  dark_pro: makeSlideTheme("dark", {
    bg: "#121521",
    card_bg: "#1C2133",
    text: "#F8FAFC",
    muted: "#94A3B8",
    accent: "#6366F1",
    accent_secondary: "#38BDF8",
    border: "#313A56",
    chart_palette: ["#6366F1", "#38BDF8", "#10B981", "#F59E0B", "#EC4899", "#A855F7"],
  }),
  obsidian_gold: makeSlideTheme("dark", {
    bg: "#0E0F13",
    card_bg: "#181A20",
    text: "#FAF6ED",
    muted: "#A89F8D",
    accent: "#D4AF37",
    accent_secondary: "#F59E0B",
    border: "#322D22",
    chart_palette: ["#D4AF37", "#F59E0B", "#EAB308", "#A8A29E", "#FBBF24", "#78716C"],
  }),
  midnight_cyber: makeSlideTheme("dark", {
    bg: "#070B19",
    card_bg: "#0F172A",
    text: "#E2E8F0",
    muted: "#7DD3FC",
    accent: "#06B6D4",
    accent_secondary: "#D946EF",
    border: "#1E3A5F",
    chart_palette: ["#06B6D4", "#D946EF", "#3B82F6", "#22D3EE", "#A855F7", "#14B8A6"],
  }),
  deep_emerald: makeSlideTheme("dark", {
    bg: "#081412",
    card_bg: "#102420",
    text: "#ECFDF5",
    muted: "#6EE7B7",
    accent: "#10B981",
    accent_secondary: "#34D399",
    border: "#1D423A",
    chart_palette: ["#10B981", "#34D399", "#06B6D4", "#84CC16", "#F59E0B", "#2DD4BF"],
  }),
  crimson_night: makeSlideTheme("dark", {
    bg: "#160C11",
    card_bg: "#24141C",
    text: "#FFF1F2",
    muted: "#FDA4AF",
    accent: "#F43F5E",
    accent_secondary: "#FB7185",
    border: "#4C1D2E",
    chart_palette: ["#F43F5E", "#FB7185", "#F59E0B", "#EC4899", "#38BDF8", "#A855F7"],
  }),
  cosmic_violet: makeSlideTheme("dark", {
    bg: "#130D24",
    card_bg: "#1E1538",
    text: "#F5F3FF",
    muted: "#C4B5FD",
    accent: "#8B5CF6",
    accent_secondary: "#EC4899",
    border: "#3B2B66",
    chart_palette: ["#8B5CF6", "#EC4899", "#38BDF8", "#A78BFA", "#F472B6", "#2DD4BF"],
  }),

  // --- LIGHT (6) ---
  light_clean: makeSlideTheme("light", {
    bg: "#F8FAFC",
    card_bg: "#FFFFFF",
    text: "#0F172A",
    muted: "#64748B",
    accent: "#2563EB",
    accent_secondary: "#0EA5E9",
    border: "#CBD5E1",
    chart_palette: ["#2563EB", "#0EA5E9", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6"],
  }),
  swiss_grid: makeSlideTheme("light", {
    bg: "#F4F4F5",
    card_bg: "#FFFFFF",
    text: "#18181B",
    muted: "#71717A",
    accent: "#DC2626",
    accent_secondary: "#27272A",
    border: "#D4D4D8",
    chart_palette: ["#DC2626", "#27272A", "#52525B", "#EA580C", "#0284C7", "#16A34A"],
  }),
  corporate_navy: makeSlideTheme("light", {
    bg: "#F1F5F9",
    card_bg: "#FFFFFF",
    text: "#0F172A",
    muted: "#475569",
    accent: "#1E3A8A",
    accent_secondary: "#0284C7",
    border: "#CBD5E1",
    chart_palette: ["#1E3A8A", "#0284C7", "#0F766E", "#D97706", "#4F46E5", "#64748B"],
  }),
  slate_frost: makeSlideTheme("light", {
    bg: "#EFF4F9",
    card_bg: "#FFFFFF",
    text: "#1E293B",
    muted: "#64748B",
    accent: "#0284C7",
    accent_secondary: "#6366F1",
    border: "#CBD5E1",
    chart_palette: ["#0284C7", "#6366F1", "#14B8A6", "#F59E0B", "#EC4899", "#0EA5E9"],
  }),
  emerald_paper: makeSlideTheme("light", {
    bg: "#F2FBF7",
    card_bg: "#FFFFFF",
    text: "#064E3B",
    muted: "#4B7F6E",
    accent: "#059669",
    accent_secondary: "#0D9488",
    border: "#BAE6D5",
    chart_palette: ["#059669", "#0D9488", "#2563EB", "#D97706", "#65A30D", "#6366F1"],
  }),
  editorial_ink: makeSlideTheme("light", {
    bg: "#FAF8F5",
    card_bg: "#FFFFFF",
    text: "#1C1917",
    muted: "#78716C",
    accent: "#B45309",
    accent_secondary: "#44403C",
    border: "#E7E5E4",
    chart_palette: ["#B45309", "#44403C", "#0F766E", "#BE123C", "#1D4ED8", "#78716C"],
  }),

  // --- PASTEL (6) ---
  warm_cream: makeSlideTheme("pastel", {
    bg: "#FAF7F0",
    card_bg: "#FFFFFF",
    text: "#2C221A",
    muted: "#7D6B5B",
    accent: "#B46930",
    accent_secondary: "#2F6F6A",
    border: "#DFD5C5",
    chart_palette: ["#B46930", "#2F6F6A", "#D97706", "#6366F1", "#BE123C", "#0284C7"],
  }),
  terracotta_sand: makeSlideTheme("pastel", {
    bg: "#FDF6F0",
    card_bg: "#FFFFFF",
    text: "#3E2723",
    muted: "#8D6E63",
    accent: "#C2410C",
    accent_secondary: "#D97706",
    border: "#EED8C9",
    chart_palette: ["#C2410C", "#D97706", "#0F766E", "#7C2D12", "#B45309", "#0284C7"],
  }),
  sage_mist: makeSlideTheme("pastel", {
    bg: "#F2F6F3",
    card_bg: "#FFFFFF",
    text: "#1F3328",
    muted: "#5C7868",
    accent: "#4D7C5F",
    accent_secondary: "#0D9488",
    border: "#CFE0D5",
    chart_palette: ["#4D7C5F", "#0D9488", "#84A98C", "#D97706", "#3B82F6", "#6B7280"],
  }),
  lavender_soft: makeSlideTheme("pastel", {
    bg: "#F6F4FC",
    card_bg: "#FFFFFF",
    text: "#2E2252",
    muted: "#6D5E96",
    accent: "#7C3AED",
    accent_secondary: "#EC4899",
    border: "#DDD6FE",
    chart_palette: ["#7C3AED", "#EC4899", "#06B6D4", "#8B5CF6", "#F59E0B", "#10B981"],
  }),
  peach_blossom: makeSlideTheme("pastel", {
    bg: "#FFF5F2",
    card_bg: "#FFFFFF",
    text: "#431C16",
    muted: "#9A5D52",
    accent: "#EA580C",
    accent_secondary: "#E11D48",
    border: "#FED7CC",
    chart_palette: ["#EA580C", "#E11D48", "#F59E0B", "#0D9488", "#6366F1", "#DB2777"],
  }),
  sky_breeze: makeSlideTheme("pastel", {
    bg: "#F0F7FF",
    card_bg: "#FFFFFF",
    text: "#0C2D48",
    muted: "#527999",
    accent: "#0284C7",
    accent_secondary: "#38BDF8",
    border: "#CBE3F8",
    chart_palette: ["#0284C7", "#38BDF8", "#10B981", "#6366F1", "#F59E0B", "#0D9488"],
  }),

  // --- BOLD (6) ---
  indigo: makeSlideTheme("bold", {
    bg: "#161333",
    card_bg: "#211C4A",
    text: "#F5F3FF",
    muted: "#A5B4FC",
    accent: "#818CF8",
    accent_secondary: "#22D3EE",
    border: "#3B3478",
    chart_palette: ["#818CF8", "#22D3EE", "#C084FC", "#34D399", "#FBBF24", "#F472B6"],
  }),
  emerald: makeSlideTheme("bold", {
    bg: "#0B1916",
    card_bg: "#122622",
    text: "#ECFDF5",
    muted: "#6EE7B7",
    accent: "#10B981",
    accent_secondary: "#06B6D4",
    border: "#23473E",
    chart_palette: ["#10B981", "#06B6D4", "#84CC16", "#F59E0B", "#38BDF8", "#A78BFA"],
  }),
  royal_cobalt: makeSlideTheme("bold", {
    bg: "#0D1B4C",
    card_bg: "#15286B",
    text: "#EFF6FF",
    muted: "#93C5FD",
    accent: "#38BDF8",
    accent_secondary: "#FBBF24",
    border: "#284299",
    chart_palette: ["#38BDF8", "#FBBF24", "#34D399", "#F472B6", "#A78BFA", "#FB7185"],
  }),
  sunset_amber: makeSlideTheme("bold", {
    bg: "#23110B",
    card_bg: "#361B12",
    text: "#FFFBEB",
    muted: "#FCD34D",
    accent: "#F59E0B",
    accent_secondary: "#F43F5E",
    border: "#5C2E1E",
    chart_palette: ["#F59E0B", "#F43F5E", "#FB923C", "#FBBF24", "#38BDF8", "#34D399"],
  }),
  burgundy_luxe: makeSlideTheme("bold", {
    bg: "#260B15",
    card_bg: "#3B1221",
    text: "#FFF1F2",
    muted: "#FECDD3",
    accent: "#FB7185",
    accent_secondary: "#F59E0B",
    border: "#631E38",
    chart_palette: ["#FB7185", "#F59E0B", "#E879F9", "#38BDF8", "#34D399", "#FDA4AF"],
  }),
  teal_ocean: makeSlideTheme("bold", {
    bg: "#092228",
    card_bg: "#0F333B",
    text: "#ECFEFF",
    muted: "#67E8F9",
    accent: "#14B8A6",
    accent_secondary: "#38BDF8",
    border: "#1B525E",
    chart_palette: ["#14B8A6", "#38BDF8", "#FBBF24", "#A78BFA", "#34D399", "#FB7185"],
  }),
};

const PPTX_THEME_DEFS = SLIDE_THEMES;

function getEffectiveSlideThemeKey(slide, deck) {
  const sKey = slide && slide.theme ? String(slide.theme).trim() : "";
  if (sKey && SLIDE_THEMES[sKey]) return sKey;
  const dKey = deck && deck.theme ? String(deck.theme).trim() : "dark_pro";
  return SLIDE_THEMES[dKey] ? dKey : "dark_pro";
}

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

function sanitizeUserScopeKey(raw) {
  const cleaned = String(raw || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9._@-]+/g, "_");
  return cleaned || "guest";
}

function createStarterDeck(lang) {
  if (lang === "ru") {
    return {
      title: "Обзор развития платформы Ilkor AI",
      theme: "dark_pro",
      slides: [
        {
          type: "title",
          title: "Обзор развития платформы Ilkor AI",
          subtitle: "Ключевые показатели роста, аналитика и план масштабирования на квартал",
          speaker_notes: "Приветствие аудитории и краткий обзор повестки встречи.",
        },
        {
          type: "kpi",
          title: "Ключевые метрики за квартал",
          items: [
            { value: "+48%", label: "Активные пользователи", note: "Органический рост" },
            { value: "99.94%", label: "Доступность API", note: "Локальный инференс" },
            { value: "1.4 сек", label: "Средний отклик", note: "Режим 1.5 Flash" },
          ],
          speaker_notes: "Подчеркнуть рост пользовательской базы без потери стабильности.",
        },
        {
          type: "chart",
          title: "Динамика выручки и прибыли",
          chart_type: "column",
          categories: ["Янв", "Фев", "Мар", "Апр"],
          series: [
            { name: "Выручка", values: [120, 145, 162, 194] },
            { name: "Прибыль", values: [38, 46, 54, 67] },
          ],
          speaker_notes: "Нативный график редактируется прямо в PowerPoint.",
        },
        {
          type: "table",
          title: "Сравнение AI-режимов",
          headers: ["Модель", "Назначение", "Латентность", "Думать"],
          rows: [
            ["Flash-Lite", "Сверхбыстрые ответы", "Низкая", "Нет"],
            ["1.5 Flash", "Универсальный баланс", "Средняя", "Да"],
            ["1.0 Pro", "Сложный анализ и код", "Высокая", "Да"],
          ],
          speaker_notes: "Сравнение моделей позволяет выбрать оптимальный баланс скорости и глубины.",
        },
      ],
    };
  }
  if (lang === "ka") {
    return {
      title: "Ilkor AI პლატფორმის მიმოხილვა",
      theme: "dark_pro",
      slides: [
        {
          type: "title",
          title: "Ilkor AI პლატფორმის განვითარება",
          subtitle: "ზრდის ძირითადი მაჩვენებლები, ანალიტიკა და მასშტაბირების გეგმა",
          speaker_notes: "აუდიტორიის მისალმება და დღის წესრიგის გაცნობა.",
        },
        {
          type: "kpi",
          title: "კვარტლის ძირითადი მეტრიკები",
          items: [
            { value: "+48%", label: "აქტიური მომხმარებლები", note: "ორგანული ზრდა" },
            { value: "99.94%", label: "API სტაბილურობა", note: "ლოკალური ინფერენსი" },
            { value: "1.4 წმ", label: "საშუალო პასუხი", note: "1.5 Flash რეჟიმი" },
          ],
          speaker_notes: "მომხმარებელთა ზრდა მაღალი სტაბილურობის ფონზე.",
        },
        {
          type: "chart",
          title: "შემოსავლისა და მოგების დინამიკა",
          chart_type: "column",
          categories: ["იან", "თებ", "მარ", "აპრ"],
          series: [
            { name: "შემოსავალი", values: [120, 145, 162, 194] },
            { name: "მოგება", values: [38, 46, 54, 67] },
          ],
          speaker_notes: "ნატიური დიაგრამა რედაქტირდება PowerPoint-ში.",
        },
        {
          type: "table",
          title: "AI მოდელების შედარება",
          headers: ["მოდელი", "დანიშნულება", "სიჩქარე", "ფიქრი"],
          rows: [
            ["Flash-Lite", "სწრაფი პასუხები", "მაღალი", "არა"],
            ["1.5 Flash", "ბალანსირებული", "საშუალო", "დიახ"],
            ["1.0 Pro", "რთული ანალიზი", "საფუძვლიანი", "დიახ"],
          ],
          speaker_notes: "მოდელების შედარება ოპტიმალური არჩევანისთვის.",
        },
      ],
    };
  }
  return {
    title: "Ilkor AI Platform Growth Review",
    theme: "dark_pro",
    slides: [
      {
        type: "title",
        title: "Ilkor AI Platform Growth Review",
        subtitle: "Quarterly traction, benchmark analytics, and architecture roadmap",
        speaker_notes: "Welcome stakeholders and walk through key Q1–Q2 highlights.",
      },
      {
        type: "kpi",
        title: "Quarterly Key Metrics",
        items: [
          { value: "+48%", label: "Active Users", note: "Organic adoption" },
          { value: "99.94%", label: "API Uptime", note: "Local inference" },
          { value: "1.4s", label: "Median Latency", note: "1.5 Flash mode" },
        ],
        speaker_notes: "Highlight consistent reliability while scaling active workloads.",
      },
      {
        type: "chart",
        title: "Revenue & Profit Trend",
        chart_type: "column",
        categories: ["Jan", "Feb", "Mar", "Apr"],
        series: [
          { name: "Revenue", values: [120, 145, 162, 194] },
          { name: "Profit", values: [38, 46, 54, 67] },
        ],
        speaker_notes: "Native PowerPoint chart ready for direct inline editing.",
      },
      {
        type: "table",
        title: "Model Tier Comparison",
        headers: ["Model", "Best For", "Speed", "Think Mode"],
        rows: [
          ["Flash-Lite", "Instant summaries & chat", "Fastest", "Off"],
          ["1.5 Flash", "Everyday coding & research", "Fast", "On"],
          ["1.0 Pro", "Deep analysis & architecture", "Deep", "On"],
        ],
        speaker_notes: "Summary matrix helping teams pick the optimal model tier.",
      },
    ],
  };
}

function generateElementId() {
  return `el_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

function clampNum(v, min, max, fallback) {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

function normalizeElementSpec(raw, idx = 0) {
  const src = raw && typeof raw === "object" ? raw : {};
  const type = ["textbox", "shape", "image", "table"].includes(String(src.type || "").toLowerCase())
    ? String(src.type).toLowerCase()
    : "textbox";
  const allowedSubtypes = ["rect", "round_rect", "rounded_card", "ellipse", "arrow_right", "badge", "line"];
  const subtype = allowedSubtypes.includes(String(src.subtype || "").toLowerCase())
    ? String(src.subtype).toLowerCase()
    : "round_rect";
  const base = {
    id: String(src.id || generateElementId()),
    type,
    subtype,
    x: clampNum(src.x, 0, 96, 15),
    y: clampNum(src.y, 0, 96, 24),
    w: clampNum(src.w, 3, 100, type === "image" || type === "table" ? 46 : subtype === "line" ? 45 : 32),
    h: clampNum(src.h, 2, 100, type === "image" || type === "table" ? 34 : subtype === "line" ? 4 : 14),
    z: clampNum(src.z, 0, 999, idx + 1),
    text: src.text !== undefined ? String(src.text) : "",
    fontFamily: ["Inter", "Georgia", "JetBrains Mono", "Montserrat"].includes(src.fontFamily)
      ? src.fontFamily
      : "Inter",
    fontSize: clampNum(src.fontSize, 8, 72, subtype === "badge" ? 13 : 16),
    bold: Boolean(src.bold),
    italic: Boolean(src.italic),
    underline: Boolean(src.underline),
    strikethrough: Boolean(src.strikethrough),
    align: ["left", "center", "right"].includes(src.align)
      ? src.align
      : subtype === "badge" || subtype === "ellipse" || subtype === "arrow_right"
        ? "center"
        : "left",
    color: src.color ? String(src.color) : "",
    bgColor: src.bgColor ? String(src.bgColor) : "",
    borderColor: src.borderColor ? String(src.borderColor) : "",
    borderWidth: clampNum(src.borderWidth, 0, 12, type === "shape" && subtype !== "line" && subtype !== "badge" ? 1 : 0),
    borderRadius: clampNum(src.borderRadius, 0, 48, subtype === "badge" ? 20 : subtype === "rect" ? 2 : 10),
    opacity: clampNum(src.opacity, 10, 100, 100),
    shadow: Boolean(src.shadow),
    src: type === "image" ? String(src.src || "") : "",
  };
  if (type === "table") {
    const headers = Array.isArray(src.headers) && src.headers.length > 0
      ? src.headers.map((h) => String(h ?? ""))
      : ["Col 1", "Col 2", "Col 3"];
    const rows = Array.isArray(src.rows) && src.rows.length > 0
      ? src.rows.map((r) => {
          const arr = Array.isArray(r) ? r.map((c) => String(c ?? "")) : [];
          while (arr.length < headers.length) arr.push("");
          return arr.slice(0, headers.length);
        })
      : [["A", "10", "20"], ["B", "30", "40"]];
    base.headers = headers;
    base.rows = rows;
  }
  return base;
}

function normalizeSlotOverrides(rawOverrides) {
  if (!rawOverrides || typeof rawOverrides !== "object" || Array.isArray(rawOverrides)) {
    return {};
  }
  const clean = {};
  Object.keys(rawOverrides).forEach((slotId) => {
    const ov = rawOverrides[slotId];
    if (!ov || typeof ov !== "object" || Array.isArray(ov)) return;
    const entry = {};
    if (ov.x !== undefined && ov.x !== null) entry.x = clampNum(ov.x, 0, 96, 10);
    if (ov.y !== undefined && ov.y !== null) entry.y = clampNum(ov.y, 0, 96, 10);
    if (ov.w !== undefined && ov.w !== null) entry.w = clampNum(ov.w, 3, 100, 30);
    if (ov.h !== undefined && ov.h !== null) entry.h = clampNum(ov.h, 2, 100, 15);
    if (["Inter", "Georgia", "JetBrains Mono", "Montserrat"].includes(ov.fontFamily)) entry.fontFamily = ov.fontFamily;
    if (ov.fontSize !== undefined && ov.fontSize !== null) entry.fontSize = clampNum(ov.fontSize, 8, 72, 16);
    if (typeof ov.bold === "boolean") entry.bold = ov.bold;
    if (typeof ov.italic === "boolean") entry.italic = ov.italic;
    if (typeof ov.underline === "boolean") entry.underline = ov.underline;
    if (typeof ov.strikethrough === "boolean") entry.strikethrough = ov.strikethrough;
    if (["left", "center", "right"].includes(ov.align)) entry.align = ov.align;
    if (ov.color) entry.color = String(ov.color);
    if (ov.bgColor) entry.bgColor = String(ov.bgColor);
    if (ov.borderColor) entry.borderColor = String(ov.borderColor);
    if (ov.borderWidth !== undefined && ov.borderWidth !== null) entry.borderWidth = clampNum(ov.borderWidth, 0, 12, 0);
    if (ov.borderRadius !== undefined && ov.borderRadius !== null) entry.borderRadius = clampNum(ov.borderRadius, 0, 48, 8);
    if (ov.opacity !== undefined && ov.opacity !== null) entry.opacity = clampNum(ov.opacity, 10, 100, 100);
    if (typeof ov.shadow === "boolean") entry.shadow = ov.shadow;
    if (ov.hidden) entry.hidden = true;
    if (Object.keys(entry).length > 0) {
      clean[String(slotId)] = entry;
    }
  });
  return clean;
}

function createBlankSlide(type, indexNum) {
  const cleanType = type || "bullets";
  if (cleanType === "blank") {
    return { type: "blank", title: "", elements: [], slot_overrides: {}, speaker_notes: "" };
  }
  const title = tr("slides.slide_default_title", { n: indexNum || 1 });
  if (cleanType === "title") {
    return { type: "title", title, subtitle: tr("slides.field_subtitle"), elements: [], slot_overrides: {}, speaker_notes: "" };
  }
  if (cleanType === "section_header") {
    return {
      type: "section_header",
      section_number: String(indexNum || 1).padStart(2, "0"),
      title,
      subtitle: tr("slides.field_subtitle"),
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "timeline") {
    return {
      type: "timeline",
      title,
      steps: [
        { date: "Q1", title: "Discovery", note: "Research & architecture" },
        { date: "Q2", title: "Launch", note: "Beta release & feedback" },
        { date: "Q3", title: "Scale", note: "Performance & growth" },
      ],
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "quote") {
    return {
      type: "quote",
      title,
      quote: "Simplicity is about subtracting the obvious and adding the meaningful.",
      author: "John Maeda",
      role: "Design & Technology",
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "two_columns") {
    return {
      type: "two_columns",
      title,
      left_title: tr("slides.field_left_col"),
      left_items: ["Point 1", "Point 2"],
      right_title: tr("slides.field_right_col"),
      right_items: ["Point 1", "Point 2"],
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "kpi") {
    return {
      type: "kpi",
      title,
      items: [
        { value: "+24%", label: "Metric A", note: "QoQ" },
        { value: "98%", label: "Metric B", note: "SLA" },
        { value: "1.2s", label: "Metric C", note: "Latency" },
      ],
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "table") {
    return {
      type: "table",
      title,
      headers: ["Metric", "Q1", "Q2"],
      rows: [
        ["Adoption", "64%", "78%"],
        ["Satisfaction", "82%", "91%"],
      ],
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  if (cleanType === "chart") {
    return {
      type: "chart",
      title,
      chart_type: "column",
      categories: ["Q1", "Q2", "Q3", "Q4"],
      series: [
        { name: `${tr("slides.series_prefix")} 1`, values: [25, 42, 58, 74] },
        { name: `${tr("slides.series_prefix")} 2`, values: [18, 30, 41, 53] },
      ],
      elements: [],
      slot_overrides: {},
      speaker_notes: "",
    };
  }
  return {
    type: "bullets",
    title,
    bullets: ["Key takeaway 1", "Key takeaway 2", "Key takeaway 3"],
    elements: [],
    slot_overrides: {},
    speaker_notes: "",
  };
}

function normalizeSlideSpec(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const allowed = new Set([
    "title",
    "section_header",
    "bullets",
    "two_columns",
    "kpi",
    "timeline",
    "quote",
    "table",
    "chart",
    "blank",
  ]);
  const type = allowed.has(String(src.type || "").toLowerCase())
    ? String(src.type).toLowerCase()
    : "bullets";
  const base = createBlankSlide(type, 1);
  const allowedTransitions = new Set(["none", "fade", "slide", "zoom"]);
  const rawTrans = String(src.transition || "none").toLowerCase();
  const resolvedNotes = String(src.notes ?? src.speaker_notes ?? "").trim();
  const out = {
    type,
    title: type === "blank" ? String(src.title ?? "").trim() : String(src.title ?? base.title ?? "").trim() || base.title,
    transition: allowedTransitions.has(rawTrans) ? rawTrans : "none",
    notes: resolvedNotes,
    speaker_notes: resolvedNotes,
    elements: Array.isArray(src.elements)
      ? src.elements.map((e, i) => normalizeElementSpec(e, i)).filter((e) => e.type !== "image" || Boolean(e.src))
      : [],
    slot_overrides: normalizeSlotOverrides(src.slot_overrides),
  };

  const rawTheme = String(src.theme || "").trim();
  if (rawTheme && SLIDE_THEMES[rawTheme]) {
    out.theme = rawTheme;
  }

  if (type === "title") {
    out.subtitle = String(src.subtitle ?? "");
  } else if (type === "section_header") {
    out.section_number = String(src.section_number ?? base.section_number ?? "01").trim() || "01";
    out.subtitle = String(src.subtitle ?? "");
  } else if (type === "timeline") {
    const steps = Array.isArray(src.steps) && src.steps.length > 0 ? src.steps : base.steps;
    out.steps = steps.slice(0, 5).map((s, idx) => ({
      date: String((s && s.date) ?? `Q${idx + 1}`),
      title: String((s && s.title) ?? `Phase ${idx + 1}`),
      note: String((s && s.note) ?? ""),
    }));
  } else if (type === "quote") {
    out.quote = String(src.quote ?? base.quote ?? "");
    out.author = String(src.author ?? base.author ?? "");
    out.role = String(src.role ?? "");
  } else if (type === "bullets") {
    const hasRawBullets = Array.isArray(src.bullets) || Array.isArray(src.items);
    const items = Array.isArray(src.bullets)
      ? src.bullets
      : Array.isArray(src.items)
        ? src.items
        : base.bullets;
    if (hasRawBullets && items.length === 0 && out.elements.length > 0) {
      out.bullets = [];
    } else {
      out.bullets = items.length > 0 ? items.map((x) => String(x ?? "")) : [""];
    }
  } else if (type === "two_columns") {
    const cols = Array.isArray(src.columns) ? src.columns : null;
    if (cols && cols.length >= 2) {
      out.left_title = String((cols[0] && cols[0].title) ?? base.left_title);
      out.left_items = Array.isArray(cols[0] && cols[0].items)
        ? cols[0].items.map((x) => String(x ?? ""))
        : [...base.left_items];
      out.right_title = String((cols[1] && cols[1].title) ?? base.right_title);
      out.right_items = Array.isArray(cols[1] && cols[1].items)
        ? cols[1].items.map((x) => String(x ?? ""))
        : [...base.right_items];
    } else {
      out.left_title = String(src.left_title ?? base.left_title);
      out.left_items = Array.isArray(src.left_items)
        ? src.left_items.map((x) => String(x ?? ""))
        : [...base.left_items];
      out.right_title = String(src.right_title ?? base.right_title);
      out.right_items = Array.isArray(src.right_items)
        ? src.right_items.map((x) => String(x ?? ""))
        : [...base.right_items];
    }
  } else if (type === "kpi") {
    const items = Array.isArray(src.items)
      ? src.items
      : Array.isArray(src.kpis)
        ? src.kpis
        : base.items;
    out.items = items.slice(0, 4).map((k) => ({
      value: String((k && k.value) ?? "0"),
      label: String((k && k.label) ?? "KPI"),
      note: String((k && k.note) ?? ""),
    }));
    if (out.items.length === 0) out.items = [...base.items];
  } else if (type === "table") {
    const headers = Array.isArray(src.headers) && src.headers.length > 0
      ? src.headers.map((h) => String(h ?? ""))
      : [...base.headers];
    const rows = Array.isArray(src.rows) && src.rows.length > 0
      ? src.rows.map((r) => {
          const arr = Array.isArray(r) ? r.map((c) => String(c ?? "")) : [];
          while (arr.length < headers.length) arr.push("");
          return arr.slice(0, headers.length);
        })
      : base.rows.map((r) => [...r]);
    out.headers = headers;
    out.rows = rows;
  } else if (type === "chart") {
    const allowedChart = new Set(["column", "bar", "line", "pie", "doughnut", "area"]);
    const ct = String(src.chart_type || src.chartType || "column").toLowerCase();
    out.chart_type = allowedChart.has(ct) ? ct : "column";
    out.categories =
      Array.isArray(src.categories) && src.categories.length > 0
        ? src.categories.map((c) => String(c ?? ""))
        : [...base.categories];
    out.series =
      Array.isArray(src.series) && src.series.length > 0
        ? src.series.map((s, idx) => ({
            name: String((s && s.name) ?? `${tr("slides.series_prefix")} ${idx + 1}`),
            color: s && s.color ? String(s.color) : "",
            values: out.categories.map((_, cIdx) => {
              const rawV = s && Array.isArray(s.values) ? s.values[cIdx] : 0;
              const num = Number(String(rawV ?? "0").replace(",", ".").replace(/[^\d.-]/g, ""));
              return Number.isFinite(num) ? num : 0;
            }),
          }))
        : base.series.map((s) => ({ ...s, values: [...s.values] }));
  }
  return out;
}

function convertImagePayloadToSlide(payload) {
  const src = String((payload && (payload.imageDataUrl || payload.previewDataUrl || payload.src)) || "");
  return normalizeSlideSpec({
    type: "bullets",
    title: String((payload && payload.title) || "").trim() || tr("slides.type_chart"),
    bullets: [],
    elements: src
      ? [
          {
            id: generateElementId(),
            type: "image",
            x: 7,
            y: 20,
            w: 86,
            h: 70,
            z: 1,
            src,
          },
        ]
      : [],
    speaker_notes: "",
  });
}

function convertTablePayloadToChartSlide(payload) {
  const headers = Array.isArray(payload.headers) ? payload.headers : [];
  const rows = Array.isArray(payload.rows) ? payload.rows : [];
  const categories = rows.map(
    (r, i) => String((r && r[0]) || "").trim() || `${tr("slides.category_prefix")} ${i + 1}`
  );
  const colCount = Math.max(headers.length, 2);
  const customColors = Array.isArray(payload.seriesColors) ? payload.seriesColors : [];
  const series = [];

  for (let c = 1; c < colCount; c += 1) {
    const sName = String(headers[c] || "").trim() || `${tr("slides.series_prefix")} ${c}`;
    const vals = rows.map((r) => {
      const raw = Array.isArray(r) ? r[c] : 0;
      const parsed = Number(String(raw ?? "0").replace(/\s+/g, "").replace(",", "."));
      return Number.isFinite(parsed) ? parsed : 0;
    });
    series.push({
      name: sName,
      color: customColors[c - 1] || "",
      values: vals,
    });
  }

  return normalizeSlideSpec({
    type: "chart",
    title: String(payload.title || "").trim() || tr("slides.type_chart"),
    chart_type: payload.chartType || "column",
    categories,
    series,
    speaker_notes: "",
  });
}

function convertTablePayloadToTableSlide(payload) {
  const headers =
    Array.isArray(payload.headers) && payload.headers.length > 0
      ? payload.headers.map((h) => String(h ?? ""))
      : ["Column 1", "Column 2"];
  const rows =
    Array.isArray(payload.rows) && payload.rows.length > 0
      ? payload.rows.map((r) => (Array.isArray(r) ? r.map((c) => String(c ?? "")) : []))
      : [["", ""]];
  return normalizeSlideSpec({
    type: "table",
    title: String(payload.title || "").trim() || tr("slides.type_table"),
    headers,
    rows,
    speaker_notes: "",
  });
}

const state = {
  userScopeKey: "guest",
  projects: [],
  activeProjectId: "",
  renamingProjectId: "",
  activeSlideIndex: 0,
  selectedBoxKeys: [],
  selectedElementId: "",
  selectedSlotId: "",
  pendingAutoEditElementId: "",
  activeRibbonTab: "home",
  activeInspTab: "style",
  showGrid: false,
  showCenterGuides: false,
  canvasZoom: "fit",
  textCaseCycle: 0,
  themeScope: "slide",
  themeCategory: "all",
  undoStack: [],
  redoStack: [],
  historyTypingTimer: null,
  historyTypingPending: false,
  saveTimer: null,
  toastTimer: null,
  aiBusy: false,
  aiDeckAbortController: null,
  aiImproveAbortController: null,
  aiWebSearch: false,
  aiThink: false,
  aiThinkExplicit: null,
  aiThinkingLevel: "auto",
  improveBusy: false,
  modelsMeta: {},
  isAdmin: false,
  pendingTransfer: null,
  isPresenting: false,
  isPresenterView: false,
  presenterTimerSec: 0,
  presenterTimerRunning: false,
  presenterTimerInterval: null,
  presenterNotesFontPx: 17,
  hudIdleTimer: null,
};

const el = {
  deckTitleInput: document.getElementById("slides-deck-title"),
  saveStatusEl: document.getElementById("slides-save-status"),
  undoBtn: document.getElementById("btn-slides-undo"),
  redoBtn: document.getElementById("btn-slides-redo"),
  projectsMenuBtn: document.getElementById("btn-projects-menu"),
  projectsPopover: document.getElementById("slides-projects-popover"),
  projectsList: document.getElementById("slides-projects-list"),
  newProjectBtn: document.getElementById("btn-new-slide-project"),
  openAiModalBtn: document.getElementById("btn-open-ai-modal"),
  openChartImportBtn: document.getElementById("btn-open-chart-import"),
  presentBtn: document.getElementById("btn-slides-present"),
  exportPptxBtn: document.getElementById("btn-slides-export-pptx"),
  slidesList: document.getElementById("slides-list"),
  addSlideMenuBtn: document.getElementById("btn-add-slide-menu"),
  addLayoutMenu: document.getElementById("slides-add-layout-menu"),
  addLayoutBtns: Array.from(document.querySelectorAll("[data-add-layout]")),
  transferBanner: document.getElementById("slides-transfer-banner"),
  transferTitleEl: document.getElementById("slides-transfer-title"),
  transferSubEl: document.getElementById("slides-transfer-sub"),
  transferImageBtn: document.getElementById("btn-transfer-image"),
  transferChartBtn: document.getElementById("btn-transfer-chart"),
  transferTableBtn: document.getElementById("btn-transfer-table"),
  transferBothBtn: document.getElementById("btn-transfer-both"),
  transferDismissBtn: document.getElementById("btn-transfer-dismiss"),
  ribbonTabs: Array.from(document.querySelectorAll("[data-ribbon-tab]")),
  ribbonPanels: Array.from(document.querySelectorAll("[data-ribbon-panel]")),
  ribbonNewSlideBtn: document.getElementById("btn-ribbon-new-slide"),
  ribbonNewSlideMenu: document.getElementById("ribbon-new-slide-menu"),
  ribbonAddLayoutBtns: Array.from(document.querySelectorAll("[data-ribbon-add-layout]")),
  ribbonDupSlideBtn: document.getElementById("btn-ribbon-dup-slide"),
  ribbonDelSlideBtn: document.getElementById("btn-ribbon-del-slide"),
  addTextElBtn: document.getElementById("btn-add-el-text"),
  addShapeElBtn: document.getElementById("btn-add-el-shape"),
  shapeMenu: document.getElementById("slides-shape-menu"),
  addShapeItems: Array.from(document.querySelectorAll("[data-add-shape]")),
  addImageElBtn: document.getElementById("btn-add-el-image"),
  imageMenu: document.getElementById("slides-image-menu"),
  imgUploadBtn: document.getElementById("btn-img-upload"),
  imgFromChartsBtn: document.getElementById("btn-img-from-charts"),
  imageFileInput: document.getElementById("slides-image-file-input"),
  ribbonImportChartsBtn: document.getElementById("btn-ribbon-import-charts"),
  addMiniTableBtn: document.getElementById("btn-add-el-table"),
  ribbonResetLayoutBtn: document.getElementById("btn-ribbon-reset-layout"),
  ribbonUngroupLayoutBtn: document.getElementById("btn-ribbon-ungroup-layout"),
  ribbonOpenThemesBtn: document.getElementById("btn-ribbon-open-themes"),
  ribbonThemeSwatch: document.getElementById("ribbon-theme-swatch"),
  ribbonThemeBadge: document.getElementById("ribbon-current-theme-badge"),
  ribbonScopeSlideBtn: document.getElementById("btn-ribbon-scope-slide"),
  ribbonScopeDeckBtn: document.getElementById("btn-ribbon-scope-deck"),
  ribbonApplyAllBtn: document.getElementById("btn-ribbon-apply-all"),
  ribbonTransBtns: Array.from(document.querySelectorAll("[data-ribbon-transition]")),
  previewTransitionBtn: document.getElementById("btn-preview-transition"),
  transitionApplyAllBtn: document.getElementById("btn-transition-apply-all"),
  alignBoxBtns: Array.from(document.querySelectorAll("[data-align-box]")),
  distributeBoxBtns: Array.from(document.querySelectorAll("[data-distribute-box]")),
  toggleGridBtn: document.getElementById("btn-toggle-grid"),
  toggleGuidesBtn: document.getElementById("btn-toggle-guides"),
  zoomSelect: document.getElementById("slides-zoom-select"),
  canvasZoomWrap: document.getElementById("slides-canvas-zoom-wrap"),
  elFormatBar: document.getElementById("slides-el-format-bar"),
  fmtFontFamily: document.getElementById("fmt-font-family"),
  fmtFontSize: document.getElementById("fmt-font-size"),
  fmtBoldBtn: document.getElementById("fmt-bold"),
  fmtItalicBtn: document.getElementById("fmt-italic"),
  fmtUnderlineBtn: document.getElementById("fmt-underline"),
  fmtStrikeBtn: document.getElementById("fmt-strike"),
  fmtCaseBtn: document.getElementById("fmt-case-btn"),
  fmtAlignBtns: Array.from(document.querySelectorAll("[data-fmt-align]")),
  fmtColorText: document.getElementById("fmt-color-text"),
  fmtColorBg: document.getElementById("fmt-color-bg"),
  elFrontBtn: document.getElementById("btn-el-front"),
  elForwardBtn: document.getElementById("btn-el-forward"),
  elBackwardBtn: document.getElementById("btn-el-backward"),
  elBackBtn: document.getElementById("btn-el-back"),
  elDupBtn: document.getElementById("btn-el-dup"),
  elDelBtn: document.getElementById("btn-el-del"),
  previewCounter: document.getElementById("slides-preview-counter"),
  previewCanvas: document.getElementById("slide-preview-canvas"),
  notesToggleBtn: document.getElementById("btn-toggle-notes"),
  notesBody: document.getElementById("slides-notes-body"),
  notesInput: document.getElementById("slide-notes-input"),
  inspTabs: Array.from(document.querySelectorAll("[data-insp-tab]")),
  inspPanels: Array.from(document.querySelectorAll("[data-insp-panel]")),
  themeGrid: document.getElementById("slides-theme-grid"),
  themeScopeSlideBtn: document.getElementById("btn-theme-scope-slide"),
  themeScopeDeckBtn: document.getElementById("btn-theme-scope-deck"),
  themeCatBtns: Array.from(document.querySelectorAll("[data-theme-cat]")),
  themeApplyAllBtn: document.getElementById("btn-theme-apply-all"),
  themeResetSlideBtn: document.getElementById("btn-theme-reset-slide"),
  boxStyleEmpty: document.getElementById("slides-box-style-empty"),
  boxStyleFields: document.getElementById("slides-box-style-fields"),
  boxOpacityInput: document.getElementById("insp-box-opacity"),
  boxOpacityVal: document.getElementById("insp-box-opacity-val"),
  boxRadiusInput: document.getElementById("insp-box-radius"),
  boxRadiusVal: document.getElementById("insp-box-radius-val"),
  boxBorderWInput: document.getElementById("insp-box-border-w"),
  boxBorderColorInput: document.getElementById("insp-box-border-color"),
  boxShadowCheck: document.getElementById("insp-box-shadow"),
  layoutButtons: Array.from(document.querySelectorAll("[data-slide-layout]")),
  resetSlotLayoutBtn: document.getElementById("btn-reset-slot-layout"),
  ungroupLayoutBtn: document.getElementById("btn-ungroup-layout"),
  inspectorControls: document.getElementById("slide-inspector-controls"),
  aiQuickBtns: Array.from(document.querySelectorAll("[data-ai-quick]")),
  aiQuickLang: document.getElementById("ai-quick-lang"),
  improveForm: document.getElementById("slide-improve-form"),
  improvePromptInput: document.getElementById("slide-improve-prompt"),
  improveModelSelect: document.getElementById("slide-improve-model"),
  improveModelTrigger: document.getElementById("btn-improve-ai-model-trigger"),
  improveModelLabel: document.getElementById("improve-ai-model-label"),
  improveModelTier: document.getElementById("improve-ai-model-tier"),
  improveModelPopover: document.getElementById("slide-improve-model-popover"),
  improveWebBtn: document.getElementById("btn-improve-ai-web"),
  improveThinkBtn: document.getElementById("btn-improve-ai-think"),
  improveThinkingDepthBtn: document.getElementById("btn-improve-thinking-depth"),
  improveThinkingDepthLabel: document.getElementById("improve-thinking-depth-label"),
  improveThinkingDepthPopover: document.getElementById("slide-improve-thinking-depth-popover"),
  improveThinkingBox: document.getElementById("slide-improve-thinking-box"),
  improveBtn: document.getElementById("btn-slide-improve"),
  improveStatusEl: document.getElementById("slide-improve-status"),
  aiModal: document.getElementById("slides-ai-modal"),
  closeAiModalBtn: document.getElementById("btn-close-ai-modal"),
  aiForm: document.getElementById("slides-ai-form"),
  aiTopicInput: document.getElementById("slides-ai-topic"),
  aiCountSelect: document.getElementById("slides-ai-count"),
  aiCountTrigger: document.getElementById("btn-slides-ai-count-trigger"),
  aiCountLabel: document.getElementById("slides-ai-count-label"),
  aiCountPopover: document.getElementById("slides-ai-count-popover"),
  aiModelSelect: document.getElementById("slides-ai-model"),
  aiModelTrigger: document.getElementById("btn-slides-ai-model-trigger"),
  aiModelLabel: document.getElementById("slides-ai-model-label"),
  aiModelTier: document.getElementById("slides-ai-model-tier"),
  aiModelPopover: document.getElementById("slides-ai-model-popover"),
  aiWebBtn: document.getElementById("btn-slides-ai-web"),
  aiThinkBtn: document.getElementById("btn-slides-ai-think"),
  aiThinkingDepthBtn: document.getElementById("btn-slides-thinking-depth"),
  aiThinkingDepthLabel: document.getElementById("slides-thinking-depth-label"),
  aiThinkingDepthPopover: document.getElementById("slides-ai-thinking-depth-popover"),
  aiThinkingBox: document.getElementById("slides-ai-thinking-box"),
  aiGenBtn: document.getElementById("btn-slides-ai-generate"),
  aiStatusEl: document.getElementById("slides-ai-status"),
  importModal: document.getElementById("slides-import-modal"),
  closeImportModalBtn: document.getElementById("btn-close-import-modal"),
  importList: document.getElementById("slides-import-list"),
  presentOverlay: document.getElementById("slides-present-overlay"),
  presentCanvas: document.getElementById("slides-present-canvas"),
  presentHud: document.getElementById("slides-present-hud"),
  presentPrevBtn: document.getElementById("btn-present-prev"),
  presentNextBtn: document.getElementById("btn-present-next"),
  presentExitBtn: document.getElementById("btn-present-exit"),
  presentCounter: document.getElementById("slides-present-counter"),
  presenterViewBtn: document.getElementById("btn-slides-presenter-view"),
  exportMenuBtn: document.getElementById("btn-slides-export-menu"),
  exportMenu: document.getElementById("slides-export-menu"),
  exportMenuPptxBtn: document.getElementById("btn-slides-menu-pptx"),
  exportPdfBtn: document.getElementById("btn-slides-export-pdf"),
  exportPngBtn: document.getElementById("btn-slides-export-png"),
  inspNotesInput: document.getElementById("slide-insp-notes-input"),
  presenterOverlay: document.getElementById("slides-presenter-overlay"),
  presenterDeckTitle: document.getElementById("presenter-deck-title"),
  presenterSlideCounter: document.getElementById("presenter-slide-counter"),
  presenterPrevBtn: document.getElementById("btn-presenter-prev"),
  presenterNextBtn: document.getElementById("btn-presenter-next"),
  presenterExitBtn: document.getElementById("btn-presenter-exit"),
  presenterCanvas: document.getElementById("slides-presenter-canvas"),
  presenterTimerDisplay: document.getElementById("presenter-timer-display"),
  presenterTimerToggleBtn: document.getElementById("btn-presenter-timer-toggle"),
  presenterTimerResetBtn: document.getElementById("btn-presenter-timer-reset"),
  presenterNextCanvas: document.getElementById("slides-presenter-next-canvas"),
  presenterEndBadge: document.getElementById("slides-presenter-end-badge"),
  presenterFontDecBtn: document.getElementById("btn-presenter-font-dec"),
  presenterFontIncBtn: document.getElementById("btn-presenter-font-inc"),
  presenterNotesBody: document.getElementById("slides-presenter-notes-body"),
  toastEl: document.getElementById("slides-toast"),
};
