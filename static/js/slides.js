/* Ilkor AI - Presentation Studio (/slides) - Mini-PowerPoint with AI & Account Isolation */
(() => {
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

  function migrateLegacySlideProjectsIfNeeded() {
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

  function getActiveProject() {
    return state.projects.find((p) => p.id === state.activeProjectId) || state.projects[0] || null;
  }

  function getActiveSlide() {
    const deck = getActiveProject();
    if (!deck || !Array.isArray(deck.slides) || deck.slides.length === 0) return null;
    if (state.activeSlideIndex < 0 || state.activeSlideIndex >= deck.slides.length) {
      state.activeSlideIndex = 0;
    }
    return deck.slides[state.activeSlideIndex];
  }

  function showToast(message) {
    if (!el.toastEl || !message) return;
    if (state.toastTimer) clearTimeout(state.toastTimer);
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

  function syncUndoRedoButtons() {
    if (el.undoBtn) el.undoBtn.disabled = state.undoStack.length === 0;
    if (el.redoBtn) el.redoBtn.disabled = state.redoStack.length === 0;
  }

  function clearHistoryStacks() {
    state.undoStack = [];
    state.redoStack = [];
    state.historyTypingPending = false;
    if (state.historyTypingTimer) {
      clearTimeout(state.historyTypingTimer);
      state.historyTypingTimer = null;
    }
    syncUndoRedoButtons();
  }

  function switchRibbonTab(tabKey) {
    const cleanTab = ["home", "insert", "design", "arrange"].includes(tabKey) ? tabKey : "home";
    state.activeRibbonTab = cleanTab;
    el.ribbonTabs.forEach((btn) => {
      const isAct = btn.dataset.ribbonTab === cleanTab;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-selected", String(isAct));
    });
    el.ribbonPanels.forEach((panel) => {
      panel.classList.toggle("hidden", panel.dataset.ribbonPanel !== cleanTab);
    });
  }

  function switchInspectorTab(tabKey) {
    const cleanTab = ["style", "data", "ai"].includes(tabKey) ? tabKey : "style";
    state.activeInspTab = cleanTab;
    el.inspTabs.forEach((btn) => {
      const isAct = btn.dataset.inspTab === cleanTab;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-selected", String(isAct));
    });
    el.inspPanels.forEach((panel) => {
      panel.classList.toggle("hidden", panel.dataset.inspPanel !== cleanTab);
    });
  }

  function applyCanvasViewOptions() {
    if (el.previewCanvas) {
      el.previewCanvas.classList.toggle("has-grid", Boolean(state.showGrid));
      el.previewCanvas.querySelectorAll(".slide-center-guide-x, .slide-center-guide-y").forEach((g) => g.remove());
      if (state.showCenterGuides) {
        const gx = document.createElement("div");
        gx.className = "slide-center-guide-x";
        const gy = document.createElement("div");
        gy.className = "slide-center-guide-y";
        el.previewCanvas.appendChild(gx);
        el.previewCanvas.appendChild(gy);
      }
    }
    if (el.toggleGridBtn) {
      el.toggleGridBtn.classList.toggle("active", Boolean(state.showGrid));
      el.toggleGridBtn.setAttribute("aria-pressed", String(Boolean(state.showGrid)));
    }
    if (el.toggleGuidesBtn) {
      el.toggleGuidesBtn.classList.toggle("active", Boolean(state.showCenterGuides));
      el.toggleGuidesBtn.setAttribute("aria-pressed", String(Boolean(state.showCenterGuides)));
    }
    if (el.canvasZoomWrap) {
      const zoomVal = state.canvasZoom || "fit";
      if (zoomVal === "fit") {
        el.canvasZoomWrap.style.transform = "";
        el.canvasZoomWrap.style.maxWidth = "960px";
      } else {
        const scale = clampNum(Number(zoomVal), 0.4, 1.25, 1);
        el.canvasZoomWrap.style.maxWidth = "960px";
        el.canvasZoomWrap.style.transform = `scale(${scale})`;
      }
    }
    if (el.zoomSelect) {
      el.zoomSelect.value = state.canvasZoom || "fit";
    }
  }

  function captureDeckSnapshot() {
    const deck = getActiveProject();
    if (!deck) return null;
    return {
      title: String(deck.title || ""),
      theme: String(deck.theme || "dark_pro"),
      slides: JSON.parse(JSON.stringify(deck.slides || [])),
      activeSlideIndex: state.activeSlideIndex,
      selectedBoxKeys: [...(state.selectedBoxKeys || [])],
      selectedElementId: state.selectedElementId,
      selectedSlotId: state.selectedSlotId,
    };
  }

  function applyHistorySnapshot(snap) {
    const deck = getActiveProject();
    if (!deck || !snap) return;
    deck.title = snap.title;
    deck.theme = snap.theme;
    deck.slides = (snap.slides || []).map(normalizeSlideSpec);
    state.activeSlideIndex = Math.max(0, Math.min(deck.slides.length - 1, snap.activeSlideIndex || 0));
    const keys = Array.isArray(snap.selectedBoxKeys)
      ? snap.selectedBoxKeys
      : snap.selectedElementId
        ? [`el:${snap.selectedElementId}`]
        : snap.selectedSlotId
          ? [`slot:${snap.selectedSlotId}`]
          : [];
    state.selectedBoxKeys = keys;
    state.selectedElementId = snap.selectedElementId || "";
    state.selectedSlotId = snap.selectedSlotId || "";
    scheduleAutosave();
    syncDeckUI();
  }

  function pushHistory() {
    const snap = captureDeckSnapshot();
    if (!snap) return;
    state.undoStack.push(snap);
    if (state.undoStack.length > 40) {
      state.undoStack.shift();
    }
    state.redoStack = [];
    syncUndoRedoButtons();
  }

  function pushHistoryDebounced() {
    if (!state.historyTypingPending) {
      pushHistory();
      state.historyTypingPending = true;
    }
    if (state.historyTypingTimer) {
      clearTimeout(state.historyTypingTimer);
    }
    state.historyTypingTimer = setTimeout(() => {
      state.historyTypingPending = false;
      state.historyTypingTimer = null;
    }, 900);
  }

  function undo() {
    if (state.undoStack.length === 0) return;
    const current = captureDeckSnapshot();
    const prev = state.undoStack.pop();
    if (current) state.redoStack.push(current);
    applyHistorySnapshot(prev);
    syncUndoRedoButtons();
  }

  function redo() {
    if (state.redoStack.length === 0) return;
    const current = captureDeckSnapshot();
    const next = state.redoStack.pop();
    if (current) state.undoStack.push(current);
    applyHistorySnapshot(next);
    syncUndoRedoButtons();
  }

  function syncLangUI() {
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }
    document.title = tr("slides.page_title");
    syncAiTogglesUI();
    renderProjectsList();
    renderThemeSwatches();
    renderSlidesList();
    renderSlidePreview();
    renderInspector();
  }

  function generateProjectId() {
    return `deck_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
  }

  function setSaveStatus(statusKey) {
    if (!el.saveStatusEl) return;
    el.saveStatusEl.textContent = statusKey ? tr(statusKey) : "";
  }

  function readProjectsFromStorage() {
    try {
      const raw = localStorage.getItem(getScopedStorageKey(STORAGE_PROJECTS_KEY));
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed)
        ? parsed.filter((p) => p && typeof p === "object" && p.id && Array.isArray(p.slides))
        : [];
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
      // Ignore quota issues
    }
  }

  function flushAutosave() {
    if (state.saveTimer) {
      clearTimeout(state.saveTimer);
      state.saveTimer = null;
    }
    writeProjectsToStorage();
    setSaveStatus("slides.project_saved");
  }

  function scheduleAutosave() {
    const deck = getActiveProject();
    if (deck) deck.updatedAt = Date.now();
    setSaveStatus("slides.project_saving");
    if (state.saveTimer) clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(() => {
      state.saveTimer = null;
      flushAutosave();
    }, AUTOSAVE_MS);
  }

  function makeSvgIcon(kind) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "ui-icon ui-icon-xs");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.75");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");

    const addPath = (d) => {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    };

    if (kind === "rename") {
      addPath("M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z");
    } else if (kind === "duplicate") {
      const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      r.setAttribute("x", "9");
      r.setAttribute("y", "9");
      r.setAttribute("width", "13");
      r.setAttribute("height", "13");
      r.setAttribute("rx", "2");
      svg.appendChild(r);
      addPath("M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1");
    } else if (kind === "up") {
      addPath("m18 15-6-6-6 6");
    } else if (kind === "down") {
      addPath("m6 9 6 6 6-6");
    } else {
      addPath("M3 6h18");
      addPath("M8 6V4h8v2");
      addPath("M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6");
    }
    return svg;
  }

  function applySlideThemeVars(targetEl, themeKey) {
    const resolvedKey = SLIDE_THEMES[themeKey] ? themeKey : "dark_pro";
    const def = SLIDE_THEMES[resolvedKey];
    targetEl.setAttribute("data-slide-theme", resolvedKey);
    targetEl.style.setProperty("--slide-bg", def.bg);
    targetEl.style.setProperty("--slide-surface", def.surface);
    targetEl.style.setProperty("--slide-border", def.border);
    targetEl.style.setProperty("--slide-title", def.title);
    targetEl.style.setProperty("--slide-text", def.text);
    targetEl.style.setProperty("--slide-muted", def.muted);
    targetEl.style.setProperty("--slide-accent", def.accent);
    targetEl.style.setProperty("--slide-accent-2", def.accent2 || def.accent);
    targetEl.style.setProperty("--slide-tbl-head-bg", def.tblHeadBg);
    targetEl.style.setProperty("--slide-tbl-head-text", def.tblHeadText);
    targetEl.style.setProperty("--slide-tbl-even", def.tblEven);
    targetEl.style.setProperty("--slide-tbl-odd", def.tblOdd);
    return def;
  }

  function applyThemeSelection(key) {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide || !SLIDE_THEMES[key]) return;
    pushHistory();
    if (state.themeScope === "slide") {
      slide.theme = key;
    } else {
      deck.theme = key;
    }
    scheduleAutosave();
    renderThemeSwatches();
    renderSlidesList();
    renderSlidePreview();
  }

  function renderThemeSwatches() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    const deckTheme = deck && deck.theme && SLIDE_THEMES[deck.theme] ? deck.theme : "dark_pro";
    const activeTheme =
      state.themeScope === "slide" && slide
        ? getEffectiveSlideThemeKey(slide, deck)
        : deckTheme;

    if (el.themeScopeSlideBtn) {
      el.themeScopeSlideBtn.classList.toggle("active", state.themeScope === "slide");
    }
    if (el.themeScopeDeckBtn) {
      el.themeScopeDeckBtn.classList.toggle("active", state.themeScope === "deck");
    }
    if (el.ribbonScopeSlideBtn) {
      el.ribbonScopeSlideBtn.classList.toggle("active", state.themeScope === "slide");
    }
    if (el.ribbonScopeDeckBtn) {
      el.ribbonScopeDeckBtn.classList.toggle("active", state.themeScope === "deck");
    }
    if (el.ribbonThemeBadge) {
      el.ribbonThemeBadge.textContent = tr(`slides.theme_${activeTheme}`);
    }
    if (el.ribbonThemeSwatch) {
      const activeDef = SLIDE_THEMES[activeTheme] || SLIDE_THEMES.dark_pro;
      el.ribbonThemeSwatch.style.backgroundColor = activeDef.accent;
    }
    const activeTransition = (slide && slide.transition) || "none";
    el.ribbonTransBtns.forEach((btn) => {
      const isAct = (btn.dataset.ribbonTransition || "none") === activeTransition;
      btn.classList.toggle("active", isAct);
      btn.setAttribute("aria-pressed", String(isAct));
    });
    el.themeCatBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.themeCat === state.themeCategory);
    });
    if (el.themeResetSlideBtn) {
      const hasOverride = Boolean(slide && slide.theme && slide.theme !== deckTheme);
      el.themeResetSlideBtn.classList.toggle("hidden", !hasOverride);
    }

    if (!el.themeGrid) return;
    el.themeGrid.innerHTML = "";
    Object.keys(SLIDE_THEMES).forEach((key) => {
      const def = SLIDE_THEMES[key];
      if (state.themeCategory !== "all" && def.category !== state.themeCategory) {
        return;
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `slides-theme-btn${key === activeTheme ? " active" : ""}`;
      btn.dataset.pptxTheme = key;

      const labelSpan = document.createElement("span");
      labelSpan.textContent = tr(`slides.theme_${key}`);

      const swatch = document.createElement("span");
      swatch.className = "slides-theme-swatch";
      swatch.setAttribute("aria-hidden", "true");
      swatch.style.background = `linear-gradient(135deg, ${def.bg} 48%, ${def.accent} 48%, ${def.accent2 || def.accent} 100%)`;

      btn.appendChild(labelSpan);
      btn.appendChild(swatch);
      btn.addEventListener("click", () => applyThemeSelection(key));
      el.themeGrid.appendChild(btn);
    });
  }

  function renderProjectsList() {
    if (!el.projectsList) return;
    el.projectsList.innerHTML = "";
    state.projects.forEach((proj) => {
      const row = document.createElement("div");
      row.className = `slides-project-item${proj.id === state.activeProjectId ? " active" : ""}`;
      const main = document.createElement("div");
      main.className = "slides-item-main";

      if (state.renamingProjectId === proj.id) {
        const input = document.createElement("input");
        input.type = "text";
        input.className = "slides-rename-input";
        input.value = proj.title || tr("slides.project_untitled", { n: 1 });
        const commit = () => {
          const next = input.value.trim();
          if (next) {
            proj.title = next;
            if (proj.id === state.activeProjectId && el.deckTitleInput) {
              el.deckTitleInput.value = next;
            }
            writeProjectsToStorage();
          }
          state.renamingProjectId = "";
          renderProjectsList();
        };
        input.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter") {
            ev.preventDefault();
            commit();
          } else if (ev.key === "Escape") {
            state.renamingProjectId = "";
            renderProjectsList();
          }
        });
        input.addEventListener("blur", commit);
        input.addEventListener("click", (ev) => ev.stopPropagation());
        main.appendChild(input);
        setTimeout(() => {
          input.focus();
          input.select();
        }, 0);
      } else {
        const span = document.createElement("span");
        span.className = "slides-item-title";
        span.textContent = proj.title || tr("slides.project_untitled", { n: 1 });
        span.title = span.textContent;
        span.addEventListener("dblclick", (ev) => {
          ev.stopPropagation();
          state.renamingProjectId = proj.id;
          renderProjectsList();
        });
        main.appendChild(span);
      }

      const actions = document.createElement("div");
      actions.className = "slides-item-actions";

      const renBtn = document.createElement("button");
      renBtn.type = "button";
      renBtn.className = "slides-icon-btn";
      renBtn.title = tr("slides.project_rename");
      renBtn.setAttribute("aria-label", tr("slides.project_rename"));
      renBtn.appendChild(makeSvgIcon("rename"));
      renBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        state.renamingProjectId = proj.id;
        renderProjectsList();
      });

      const dupBtn = document.createElement("button");
      dupBtn.type = "button";
      dupBtn.className = "slides-icon-btn";
      dupBtn.title = tr("slides.project_duplicate");
      dupBtn.setAttribute("aria-label", tr("slides.project_duplicate"));
      dupBtn.appendChild(makeSvgIcon("duplicate"));
      dupBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        duplicateProject(proj.id);
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "slides-icon-btn is-danger";
      delBtn.title = tr("slides.project_delete");
      delBtn.setAttribute("aria-label", tr("slides.project_delete"));
      delBtn.appendChild(makeSvgIcon("delete"));
      delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        deleteProject(proj.id);
      });

      actions.appendChild(renBtn);
      actions.appendChild(dupBtn);
      actions.appendChild(delBtn);
      row.appendChild(main);
      row.appendChild(actions);
      row.addEventListener("click", () => {
        switchProject(proj.id);
        toggleProjectsPopover(false);
      });
      el.projectsList.appendChild(row);
    });
  }

  function toggleProjectsPopover(forceState) {
    if (!el.projectsPopover || !el.projectsMenuBtn) return;
    const nextOpen =
      forceState !== undefined
        ? Boolean(forceState)
        : el.projectsPopover.classList.contains("hidden");
    el.projectsPopover.classList.toggle("hidden", !nextOpen);
    el.projectsMenuBtn.setAttribute("aria-expanded", String(nextOpen));
  }

  function toggleAddLayoutMenu(forceState) {
    if (!el.addLayoutMenu || !el.addSlideMenuBtn) return;
    const nextOpen =
      forceState !== undefined
        ? Boolean(forceState)
        : el.addLayoutMenu.classList.contains("hidden");
    el.addLayoutMenu.classList.toggle("hidden", !nextOpen);
    el.addSlideMenuBtn.setAttribute("aria-expanded", String(nextOpen));
  }

  function switchProject(projectId) {
    if (!projectId || projectId === state.activeProjectId) return;
    abortSlidesDeckAi();
    abortSlidesImproveAi();
    flushAutosave();
    const target = state.projects.find((p) => p.id === projectId);
    if (!target) return;
    target.slides = (target.slides || []).map(normalizeSlideSpec);
    state.activeProjectId = target.id;
    state.activeSlideIndex = 0;
    setSelectedBoxKeys([]);
    state.renamingProjectId = "";
    clearHistoryStacks();
    writeProjectsToStorage();
    syncDeckUI();
  }

  function createNewProject() {
    abortSlidesDeckAi();
    abortSlidesImproveAi();
    flushAutosave();
    const n = state.projects.length + 1;
    const project = {
      id: generateProjectId(),
      title: tr("slides.project_untitled", { n }),
      theme: "dark_pro",
      updatedAt: Date.now(),
      slides: [
        normalizeSlideSpec({
          type: "title",
          title: tr("slides.project_untitled", { n }),
          subtitle: tr("slides.field_subtitle"),
          speaker_notes: "",
        }),
        createBlankSlide("bullets", 2),
      ],
    };
    state.projects.unshift(project);
    state.activeProjectId = project.id;
    state.activeSlideIndex = 0;
    setSelectedBoxKeys([]);
    clearHistoryStacks();
    writeProjectsToStorage();
    syncDeckUI();
    toggleProjectsPopover(false);
    showToast(tr("slides.project_created"));
  }

  function duplicateProject(projectId) {
    flushAutosave();
    const src = state.projects.find((p) => p.id === projectId);
    if (!src) return;
    const copy = JSON.parse(JSON.stringify(src));
    copy.id = generateProjectId();
    copy.title = `${src.title} (2)`;
    copy.updatedAt = Date.now();
    state.projects.unshift(copy);
    state.activeProjectId = copy.id;
    state.activeSlideIndex = 0;
    setSelectedBoxKeys([]);
    clearHistoryStacks();
    writeProjectsToStorage();
    syncDeckUI();
    showToast(tr("slides.project_duplicated"));
  }

  function deleteProject(projectId) {
    const idx = state.projects.findIndex((p) => p.id === projectId);
    if (idx === -1) return;
    const wasActive = state.projects[idx].id === state.activeProjectId;
    if (wasActive) {
      abortSlidesDeckAi();
      abortSlidesImproveAi();
    }
    state.projects.splice(idx, 1);

    if (state.projects.length === 0) {
      const starter = createStarterDeck(currentLang());
      const fresh = {
        id: generateProjectId(),
        updatedAt: Date.now(),
        ...starter,
        slides: starter.slides.map(normalizeSlideSpec),
      };
      state.projects.push(fresh);
      state.activeProjectId = fresh.id;
      state.activeSlideIndex = 0;
      setSelectedBoxKeys([]);
      clearHistoryStacks();
      writeProjectsToStorage();
      syncDeckUI();
      showToast(tr("slides.project_deleted"));
      return;
    }

    if (wasActive) {
      const next = state.projects[Math.min(idx, state.projects.length - 1)];
      state.activeProjectId = next.id;
      state.activeSlideIndex = 0;
      setSelectedBoxKeys([]);
      clearHistoryStacks();
    }
    writeProjectsToStorage();
    syncDeckUI();
    showToast(tr("slides.project_deleted"));
  }

  function populateThumbPreviewContent(previewBox, slide, deckThemeKey) {
    applySlideThemeVars(previewBox, deckThemeKey);
    previewBox.innerHTML = "";

    const bar = document.createElement("div");
    bar.className = "slide-thumb-accent-bar";
    previewBox.appendChild(bar);

    const t = document.createElement("div");
    t.className = "slide-thumb-title";
    t.textContent =
      slide.type === "section_header"
        ? `${slide.section_number || "01"}  ${slide.title || ""}`
        : slide.title || "";
    previewBox.appendChild(t);

    const body = document.createElement("div");
    body.className = "slide-thumb-mini-body";

    if (slide.type === "blank") {
      const els = Array.isArray(slide.elements) ? slide.elements : [];
      if (els.length > 0) {
        const box = document.createElement("div");
        box.className = "slide-thumb-mini-box";
        box.textContent = `+ ${els.length}`;
        body.appendChild(box);
      }
    } else if (slide.type === "title" || slide.type === "section_header") {
      const sub = document.createElement("div");
      sub.className = "slide-thumb-mini-line";
      sub.textContent = slide.subtitle || "";
      body.appendChild(sub);
    } else if (slide.type === "quote") {
      const q = document.createElement("div");
      q.className = "slide-thumb-mini-line";
      q.textContent = `"${String(slide.quote || "").slice(0, 48)}"`;
      const au = document.createElement("div");
      au.className = "slide-thumb-mini-line";
      au.textContent = slide.author ? `— ${slide.author}` : "";
      body.appendChild(q);
      if (slide.author) body.appendChild(au);
    } else if (slide.type === "timeline") {
      const cols = document.createElement("div");
      cols.className = "slide-thumb-mini-cols";
      const st = Array.isArray(slide.steps) ? slide.steps.slice(0, 3) : [];
      cols.style.gridTemplateColumns = `repeat(${Math.max(1, st.length)}, 1fr)`;
      st.forEach((s) => {
        const box = document.createElement("div");
        box.className = "slide-thumb-mini-box";
        box.textContent = `${s.date || ""} ${s.title || ""}`.trim();
        cols.appendChild(box);
      });
      body.appendChild(cols);
    } else if (slide.type === "bullets") {
      const bullets = slide.bullets || [];
      if (bullets.length > 0) {
        bullets.slice(0, 3).forEach((b) => {
          const line = document.createElement("div");
          line.className = "slide-thumb-mini-line";
          line.textContent = `\u2022 ${b}`;
          body.appendChild(line);
        });
      } else if (Array.isArray(slide.elements) && slide.elements.length > 0) {
        const box = document.createElement("div");
        box.className = "slide-thumb-mini-box";
        box.textContent = `+ ${slide.elements.length}`;
        body.appendChild(box);
      }
    } else if (slide.type === "two_columns") {
      const cols = document.createElement("div");
      cols.className = "slide-thumb-mini-cols";
      [slide.left_title, slide.right_title].forEach((ct) => {
        const box = document.createElement("div");
        box.className = "slide-thumb-mini-box";
        box.textContent = ct || "";
        cols.appendChild(box);
      });
      body.appendChild(cols);
    } else if (slide.type === "kpi") {
      const cols = document.createElement("div");
      cols.className = "slide-thumb-mini-cols";
      cols.style.gridTemplateColumns = `repeat(${Math.min(3, Math.max(2, (slide.items || []).length))}, 1fr)`;
      (slide.items || []).slice(0, 3).forEach((k) => {
        const box = document.createElement("div");
        box.className = "slide-thumb-mini-box";
        box.textContent = `${k.value || "0"}`;
        cols.appendChild(box);
      });
      body.appendChild(cols);
    } else if (slide.type === "table") {
      const box = document.createElement("div");
      box.className = "slide-thumb-mini-box";
      box.textContent = (slide.headers || []).join(" | ");
      body.appendChild(box);
    } else if (slide.type === "chart") {
      const bars = document.createElement("div");
      bars.className = "slide-thumb-mini-bars";
      const vals = (slide.series && slide.series[0] && slide.series[0].values) || [40, 75, 55, 90];
      const maxV = Math.max(1, ...vals.map((v) => Math.abs(Number(v) || 0)));
      vals.slice(0, 5).forEach((v) => {
        const b = document.createElement("div");
        b.className = "slide-thumb-mini-bar";
        b.style.height = `${Math.max(20, Math.round((Math.abs(Number(v) || 0) / maxV) * 100))}%`;
        bars.appendChild(b);
      });
      body.appendChild(bars);
    }

    previewBox.appendChild(body);
  }

  function refreshActiveThumbPreview() {
    if (!el.slidesList) return;
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide) return;
    const activeCard = el.slidesList.querySelector(
      `.slide-thumb-card[data-slide-idx="${state.activeSlideIndex}"] .slide-thumb-preview`
    );
    if (activeCard) {
      populateThumbPreviewContent(activeCard, slide, getEffectiveSlideThemeKey(slide, deck));
    }
  }

  function renderSlidesList() {
    if (!el.slidesList) return;
    el.slidesList.innerHTML = "";
    const deck = getActiveProject();
    if (!deck) return;

    if (el.previewCounter) {
      el.previewCounter.textContent = `${state.activeSlideIndex + 1} / ${deck.slides.length}`;
    }

    deck.slides.forEach((slide, idx) => {
      const card = document.createElement("div");
      card.className = `slide-thumb-card${idx === state.activeSlideIndex ? " active" : ""}`;
      card.dataset.slideIdx = String(idx);

      const meta = document.createElement("div");
      meta.className = "slide-thumb-meta";

      const numSpan = document.createElement("span");
      numSpan.className = "slide-thumb-num";
      numSpan.textContent = String(idx + 1);

      const actions = document.createElement("div");
      actions.className = "slide-thumb-actions";

      const upBtn = document.createElement("button");
      upBtn.type = "button";
      upBtn.className = "slides-icon-btn";
      upBtn.disabled = idx === 0;
      upBtn.title = tr("slides.move_up");
      upBtn.setAttribute("aria-label", tr("slides.move_up"));
      upBtn.appendChild(makeSvgIcon("up"));
      upBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (idx === 0) return;
        pushHistory();
        const tmp = deck.slides[idx - 1];
        deck.slides[idx - 1] = deck.slides[idx];
        deck.slides[idx] = tmp;
        state.activeSlideIndex = idx - 1;
        setSelectedBoxKeys([]);
        scheduleAutosave();
        syncSlideViewUI();
      });

      const downBtn = document.createElement("button");
      downBtn.type = "button";
      downBtn.className = "slides-icon-btn";
      downBtn.disabled = idx === deck.slides.length - 1;
      downBtn.title = tr("slides.move_down");
      downBtn.setAttribute("aria-label", tr("slides.move_down"));
      downBtn.appendChild(makeSvgIcon("down"));
      downBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (idx >= deck.slides.length - 1) return;
        pushHistory();
        const tmp = deck.slides[idx + 1];
        deck.slides[idx + 1] = deck.slides[idx];
        deck.slides[idx] = tmp;
        state.activeSlideIndex = idx + 1;
        setSelectedBoxKeys([]);
        scheduleAutosave();
        syncSlideViewUI();
      });

      const dupBtn = document.createElement("button");
      dupBtn.type = "button";
      dupBtn.className = "slides-icon-btn";
      dupBtn.title = tr("slides.duplicate_slide");
      dupBtn.setAttribute("aria-label", tr("slides.duplicate_slide"));
      dupBtn.appendChild(makeSvgIcon("duplicate"));
      dupBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        pushHistory();
        const clone = normalizeSlideSpec(JSON.parse(JSON.stringify(slide)));
        deck.slides.splice(idx + 1, 0, clone);
        state.activeSlideIndex = idx + 1;
        setSelectedBoxKeys([]);
        scheduleAutosave();
        syncSlideViewUI();
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "slides-icon-btn is-danger";
      delBtn.disabled = deck.slides.length <= 1;
      delBtn.title = tr("slides.delete_slide");
      delBtn.setAttribute("aria-label", tr("slides.delete_slide"));
      delBtn.appendChild(makeSvgIcon("delete"));
      delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (deck.slides.length <= 1) return;
        pushHistory();
        deck.slides.splice(idx, 1);
        if (state.activeSlideIndex >= deck.slides.length) {
          state.activeSlideIndex = deck.slides.length - 1;
        }
        setSelectedBoxKeys([]);
        scheduleAutosave();
        syncSlideViewUI();
      });

      actions.appendChild(upBtn);
      actions.appendChild(downBtn);
      actions.appendChild(dupBtn);
      actions.appendChild(delBtn);
      meta.appendChild(numSpan);
      meta.appendChild(actions);

      const previewBox = document.createElement("div");
      previewBox.className = "slide-thumb-preview";
      populateThumbPreviewContent(previewBox, slide, getEffectiveSlideThemeKey(slide, deck));

      card.appendChild(meta);
      card.appendChild(previewBox);
      card.addEventListener("click", () => {
        if (state.activeSlideIndex === idx) return;
        state.activeSlideIndex = idx;
        setSelectedBoxKeys([]);
        renderThemeSwatches();
        syncSlideViewUI();
      });
      el.slidesList.appendChild(card);
    });
  }

  function createSvgEl(tag, attrs = {}) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach((k) => {
      node.setAttribute(k, String(attrs[k]));
    });
    return node;
  }

  function renderChartSvgPreview(slide, themeDef) {
    const cats = Array.isArray(slide.categories) ? slide.categories : [];
    const series = Array.isArray(slide.series) ? slide.series : [];
    const box = document.createElement("div");
    box.className = "slide-canvas-chart-box";

    if (cats.length === 0 || series.length === 0) {
      const empty = document.createElement("p");
      empty.className = "slides-empty-note";
      empty.textContent = tr("slides.empty_chart_preview");
      box.appendChild(empty);
      return box;
    }

    const svgW = 640;
    const svgH = 260;
    const svg = createSvgEl("svg", {
      class: "slide-canvas-svg",
      viewBox: `0 0 ${svgW} ${svgH}`,
      preserveAspectRatio: "xMidYMid meet",
    });

    const chartType = slide.chart_type || "column";
    const palette = themeDef.series;
    const getSeriesColor = (s, idx) =>
      s && /^#[0-9a-fA-F]{6}$/.test(String(s.color || ""))
        ? String(s.color)
        : palette[idx % palette.length];

    if (chartType === "pie" || chartType === "doughnut") {
      const vals = series[0].values.map((v) => Math.max(0, Number(v) || 0));
      const total = vals.reduce((acc, v) => acc + v, 0) || 1;
      const cx = svgW / 2;
      const cy = svgH / 2;
      const outerR = 96;
      const innerR = chartType === "doughnut" ? 50 : 0;
      let startAngle = -Math.PI / 2;

      const nonZeroIndices = vals.map((v, i) => (v > 0 ? i : -1)).filter((i) => i >= 0);
      if (nonZeroIndices.length === 1) {
        const onlyIdx = nonZeroIndices[0];
        svg.appendChild(
          createSvgEl("circle", {
            cx,
            cy,
            r: outerR,
            fill: palette[onlyIdx % palette.length],
            stroke: themeDef.surface,
            "stroke-width": 2,
          })
        );
        if (innerR > 0) {
          svg.appendChild(
            createSvgEl("circle", {
              cx,
              cy,
              r: innerR,
              fill: themeDef.surface,
            })
          );
        }
      } else {
        vals.forEach((v, idx) => {
          const angle = (v / total) * Math.PI * 2;
          if (angle <= 0.001) return;
          const endAngle = startAngle + angle;
          const x1 = cx + outerR * Math.cos(startAngle);
          const y1 = cy + outerR * Math.sin(startAngle);
          const x2 = cx + outerR * Math.cos(endAngle);
          const y2 = cy + outerR * Math.sin(endAngle);
          const largeArc = angle > Math.PI ? 1 : 0;
          let d;
          if (innerR > 0) {
            const ix1 = cx + innerR * Math.cos(endAngle);
            const iy1 = cy + innerR * Math.sin(endAngle);
            const ix2 = cx + innerR * Math.cos(startAngle);
            const iy2 = cy + innerR * Math.sin(startAngle);
            d = `M ${x1} ${y1} A ${outerR} ${outerR} 0 ${largeArc} 1 ${x2} ${y2} L ${ix1} ${iy1} A ${innerR} ${innerR} 0 ${largeArc} 0 ${ix2} ${iy2} Z`;
          } else {
            d = `M ${cx} ${cy} L ${x1} ${y1} A ${outerR} ${outerR} 0 ${largeArc} 1 ${x2} ${y2} Z`;
          }
          svg.appendChild(
            createSvgEl("path", {
              d,
              fill: palette[idx % palette.length],
              stroke: themeDef.surface,
              "stroke-width": 2,
            })
          );
          startAngle = endAngle;
        });
      }
      box.appendChild(svg);

      const legend = document.createElement("div");
      legend.className = "slide-canvas-legend";
      cats.forEach((cat, idx) => {
        const item = document.createElement("span");
        item.className = "slide-canvas-legend-item";
        const dot = document.createElement("span");
        dot.className = "slide-canvas-legend-dot";
        dot.style.backgroundColor = palette[idx % palette.length];
        item.appendChild(dot);
        item.appendChild(document.createTextNode(`${cat} (${vals[idx] ?? 0})`));
        legend.appendChild(item);
      });
      box.appendChild(legend);
      return box;
    }

    const padL = chartType === "bar" ? 86 : 48;
    const padR = 20;
    const padT = 16;
    const padB = 34;
    const plotW = svgW - padL - padR;
    const plotH = svgH - padT - padB;
    const allVals = series.flatMap((s) => s.values.map((v) => Number(v) || 0));
    const maxVal = Math.max(1, ...allVals);

    for (let g = 0; g <= 4; g += 1) {
      const ratio = g / 4;
      if (chartType === "bar") {
        const gx = padL + ratio * plotW;
        svg.appendChild(
          createSvgEl("line", {
            x1: gx,
            y1: padT,
            x2: gx,
            y2: padT + plotH,
            stroke: themeDef.border,
            "stroke-width": 1,
          })
        );
      } else {
        const gy = padT + plotH - ratio * plotH;
        svg.appendChild(
          createSvgEl("line", {
            x1: padL,
            y1: gy,
            x2: padL + plotW,
            y2: gy,
            stroke: themeDef.border,
            "stroke-width": 1,
          })
        );
        const tickLbl = createSvgEl("text", {
          x: padL - 8,
          y: gy + 4,
          "text-anchor": "end",
          fill: themeDef.muted,
          "font-size": 10,
        });
        tickLbl.textContent = String(Math.round(maxVal * ratio));
        svg.appendChild(tickLbl);
      }
    }

    if (chartType === "bar") {
      const groupH = plotH / cats.length;
      const barH = Math.max(6, (groupH * 0.72) / series.length);
      cats.forEach((cat, cIdx) => {
        const groupTop = padT + cIdx * groupH + groupH * 0.14;
        const lbl = createSvgEl("text", {
          x: padL - 8,
          y: padT + cIdx * groupH + groupH * 0.56,
          "text-anchor": "end",
          fill: themeDef.muted,
          "font-size": 11,
        });
        lbl.textContent = cat.slice(0, 12);
        svg.appendChild(lbl);
        series.forEach((s, sIdx) => {
          const val = Math.max(0, Number(s.values[cIdx]) || 0);
          const w = (val / maxVal) * plotW;
          svg.appendChild(
            createSvgEl("rect", {
              x: padL,
              y: groupTop + sIdx * barH,
              width: Math.max(2, w),
              height: Math.max(4, barH - 2),
              rx: 2,
              fill: getSeriesColor(s, sIdx),
            })
          );
        });
      });
    } else if (chartType === "line" || chartType === "area") {
      const stepX = cats.length > 1 ? plotW / (cats.length - 1) : plotW / 2;
      cats.forEach((cat, cIdx) => {
        const cx = cats.length > 1 ? padL + cIdx * stepX : padL + plotW / 2;
        const lbl = createSvgEl("text", {
          x: cx,
          y: svgH - 10,
          "text-anchor": "middle",
          fill: themeDef.muted,
          "font-size": 11,
        });
        lbl.textContent = cat.slice(0, 10);
        svg.appendChild(lbl);
      });

      series.forEach((s, sIdx) => {
        const col = getSeriesColor(s, sIdx);
        const pts = cats.map((_, cIdx) => {
          const val = Math.max(0, Number(s.values[cIdx]) || 0);
          const px = cats.length > 1 ? padL + cIdx * stepX : padL + plotW / 2;
          const py = padT + plotH - (val / maxVal) * plotH;
          return [px, py];
        });
        if (chartType === "area" && pts.length > 0) {
          const areaD =
            `M ${pts[0][0]} ${padT + plotH} ` +
            pts.map((p) => `L ${p[0]} ${p[1]}`).join(" ") +
            ` L ${pts[pts.length - 1][0]} ${padT + plotH} Z`;
          svg.appendChild(createSvgEl("path", { d: areaD, fill: col, "fill-opacity": 0.25 }));
        }
        const lineD = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p[0]} ${p[1]}`).join(" ");
        svg.appendChild(createSvgEl("path", { d: lineD, fill: "none", stroke: col, "stroke-width": 2.6 }));
        pts.forEach(([px, py]) => {
          svg.appendChild(createSvgEl("circle", { cx: px, cy: py, r: 4, fill: col }));
        });
      });
    } else {
      const groupW = plotW / cats.length;
      const barW = Math.max(8, (groupW * 0.72) / series.length);
      cats.forEach((cat, cIdx) => {
        const groupLeft = padL + cIdx * groupW + groupW * 0.14;
        const lbl = createSvgEl("text", {
          x: padL + cIdx * groupW + groupW / 2,
          y: svgH - 10,
          "text-anchor": "middle",
          fill: themeDef.muted,
          "font-size": 11,
        });
        lbl.textContent = cat.slice(0, 10);
        svg.appendChild(lbl);
        series.forEach((s, sIdx) => {
          const val = Math.max(0, Number(s.values[cIdx]) || 0);
          const h = (val / maxVal) * plotH;
          svg.appendChild(
            createSvgEl("rect", {
              x: groupLeft + sIdx * barW,
              y: padT + plotH - h,
              width: Math.max(4, barW - 2),
              height: Math.max(2, h),
              rx: 2,
              fill: getSeriesColor(s, sIdx),
            })
          );
        });
      });
    }

    box.appendChild(svg);
    const legend = document.createElement("div");
    legend.className = "slide-canvas-legend";
    series.forEach((s, idx) => {
      const item = document.createElement("span");
      item.className = "slide-canvas-legend-item";
      const dot = document.createElement("span");
      dot.className = "slide-canvas-legend-dot";
      dot.style.backgroundColor = getSeriesColor(s, idx);
      item.appendChild(dot);
      item.appendChild(document.createTextNode(s.name));
      legend.appendChild(item);
    });
    box.appendChild(legend);
    return box;
  }

  function makeInlineEditable(node, onUpdate, options = {}) {
    if (!options.editable) return node;
    node.contentEditable = "true";
    node.spellcheck = false;
    node.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        node.blur();
      }
    });
    node.addEventListener("paste", (ev) => {
      ev.preventDefault();
      const text = (ev.clipboardData && ev.clipboardData.getData("text/plain")) || "";
      document.execCommand("insertText", false, text.replace(/\r?\n/g, " "));
    });
    node.addEventListener("input", () => {
      pushHistoryDebounced();
      onUpdate(node.textContent || "");
      scheduleAutosave();
      refreshActiveThumbPreview();
      if (options.syncInspector) {
        renderInspector();
      }
    });
    return node;
  }

  function getSelectedElement() {
    const slide = getActiveSlide();
    if (!slide || !Array.isArray(slide.elements) || !state.selectedElementId) return null;
    return slide.elements.find((e) => e.id === state.selectedElementId) || null;
  }

  function normalizeColorForPicker(colorStr, fallbackHex) {
    const s = String(colorStr || "").trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) return s;
    return fallbackHex || "#6366f1";
  }

  function getSlotOverrideObj(slide, slotId, create = false) {
    if (!slide || !slotId) return null;
    if (!slide.slot_overrides || typeof slide.slot_overrides !== "object") {
      if (!create) return null;
      slide.slot_overrides = {};
    }
    if (!slide.slot_overrides[slotId] || typeof slide.slot_overrides[slotId] !== "object") {
      if (!create) return null;
      slide.slot_overrides[slotId] = {};
    }
    return slide.slot_overrides[slotId];
  }

  function getSelectedTargetStyleObject() {
    const item = getSelectedElement();
    if (item) return { kind: "element", obj: item };
    const slide = getActiveSlide();
    if (slide && state.selectedSlotId) {
      const ov = getSlotOverrideObj(slide, state.selectedSlotId, false) || {};
      return { kind: "slot", slotId: state.selectedSlotId, obj: ov };
    }
    return null;
  }

  function makeBoxKey(kind, id) {
    return `${kind}:${id}`;
  }

  function parseBoxKey(key) {
    const s = String(key || "");
    const idx = s.indexOf(":");
    if (idx === -1) return { kind: "", id: "" };
    return { kind: s.slice(0, idx), id: s.slice(idx + 1) };
  }

  function syncLegacySelectionFromKeys() {
    const keys = Array.isArray(state.selectedBoxKeys) ? state.selectedBoxKeys : [];
    const lastKey = keys.length > 0 ? keys[keys.length - 1] : "";
    const parsed = parseBoxKey(lastKey);
    if (parsed.kind === "el") {
      state.selectedElementId = parsed.id;
      state.selectedSlotId = "";
    } else if (parsed.kind === "slot") {
      state.selectedSlotId = parsed.id;
      state.selectedElementId = "";
    } else {
      state.selectedElementId = "";
      state.selectedSlotId = "";
    }
  }

  function setSelectedBoxKeys(keys) {
    const unique = [];
    const seen = new Set();
    (Array.isArray(keys) ? keys : []).forEach((k) => {
      const s = String(k || "");
      if (s && !seen.has(s)) {
        seen.add(s);
        unique.push(s);
      }
    });
    state.selectedBoxKeys = unique;
    syncLegacySelectionFromKeys();
  }

  function toggleBoxKeyInSelection(key) {
    const k = String(key || "");
    if (!k) return;
    const cur = Array.isArray(state.selectedBoxKeys) ? [...state.selectedBoxKeys] : [];
    const idx = cur.indexOf(k);
    if (idx !== -1) {
      cur.splice(idx, 1);
    } else {
      cur.push(k);
    }
    setSelectedBoxKeys(cur);
  }

  function isBoxKeySelected(kind, id) {
    const target = makeBoxKey(kind, id);
    if (Array.isArray(state.selectedBoxKeys) && state.selectedBoxKeys.length > 0) {
      return state.selectedBoxKeys.includes(target);
    }
    if (kind === "el" && state.selectedElementId === id) return true;
    if (kind === "slot" && state.selectedSlotId === id) return true;
    return false;
  }

  function getSelectedBoxRecords() {
    const slide = getActiveSlide();
    if (!slide) return [];
    const keys =
      Array.isArray(state.selectedBoxKeys) && state.selectedBoxKeys.length > 0
        ? state.selectedBoxKeys
        : state.selectedElementId
          ? [`el:${state.selectedElementId}`]
          : state.selectedSlotId
            ? [`slot:${state.selectedSlotId}`]
            : [];
    const records = [];
    keys.forEach((k) => {
      const { kind, id } = parseBoxKey(k);
      if (kind === "el") {
        const item = (slide.elements || []).find((e) => e.id === id);
        if (item) records.push({ kind: "element", id, key: k, obj: item });
      } else if (kind === "slot") {
        records.push({ kind: "slot", id, key: k, obj: getSlotOverrideObj(slide, id, false) || {} });
      }
    });
    return records;
  }

  function syncBoxStyleInspector() {
    const records = getSelectedBoxRecords();
    const deck = getActiveProject();
    const slide = getActiveSlide();
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;
    const hasSel = records.length > 0;
    if (el.boxStyleEmpty) el.boxStyleEmpty.classList.toggle("hidden", hasSel);
    if (el.boxStyleFields) el.boxStyleFields.classList.toggle("hidden", !hasSel);
    if (!hasSel) return;

    const primary = records[records.length - 1];
    const obj = primary.obj || {};
    const op = clampNum(obj.opacity, 10, 100, 100);
    const rad = clampNum(obj.borderRadius, 0, 48, primary.kind === "element" && obj.subtype === "badge" ? 20 : 8);
    const bw = clampNum(obj.borderWidth, 0, 12, primary.kind === "element" && obj.type === "shape" ? 1 : 0);

    if (el.boxOpacityInput) el.boxOpacityInput.value = String(op);
    if (el.boxOpacityVal) el.boxOpacityVal.textContent = `${op}%`;
    if (el.boxRadiusInput) el.boxRadiusInput.value = String(rad);
    if (el.boxRadiusVal) el.boxRadiusVal.textContent = `${rad}px`;
    if (el.boxBorderWInput) el.boxBorderWInput.value = String(bw);
    if (el.boxBorderColorInput) {
      el.boxBorderColorInput.value = normalizeColorForPicker(obj.borderColor, themeDef.border);
      const chipBox =
        el.boxBorderColorInput.parentElement &&
        el.boxBorderColorInput.parentElement.querySelector(".slides-color-box");
      if (chipBox) chipBox.style.backgroundColor = el.boxBorderColorInput.value;
    }
    if (el.boxShadowCheck) el.boxShadowCheck.checked = Boolean(obj.shadow);
  }

  function syncElementFormatBar() {
    if (!el.elFormatBar) return;
    const target = getSelectedTargetStyleObject();
    const hasTarget = Boolean(target);
    el.elFormatBar.classList.remove("hidden");
    el.elFormatBar.classList.toggle("is-disabled-bar", !hasTarget);
    syncBoxStyleInspector();
    if (!hasTarget) {
      return;
    }

    const isEl = target.kind === "element";
    const item = target.obj;
    const deck = getActiveProject();
    const slide = getActiveSlide();
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;

    [el.elFrontBtn, el.elForwardBtn, el.elBackwardBtn, el.elBackBtn].forEach((b) => {
      if (b) b.disabled = !isEl;
    });
    if (el.elDupBtn) el.elDupBtn.disabled = false;

    if (el.fmtFontFamily) {
      el.fmtFontFamily.value = ["Inter", "Georgia", "JetBrains Mono", "Montserrat"].includes(item.fontFamily)
        ? item.fontFamily
        : "Inter";
    }
    if (el.fmtFontSize) {
      let defaultSz = 16;
      if (!isEl) {
        if (target.slotId === "title") defaultSz = slide.type === "title" ? 36 : 26;
        else if (target.slotId === "subtitle") defaultSz = 18;
        else if (target.slotId === "quote") defaultSz = 22;
        else if (String(target.slotId).startsWith("kpi_")) defaultSz = 32;
      }
      const sz = String(Math.round(item.fontSize || defaultSz));
      const hasOpt = Array.from(el.fmtFontSize.options).some((o) => o.value === sz);
      if (hasOpt) el.fmtFontSize.value = sz;
    }
    if (el.fmtBoldBtn) el.fmtBoldBtn.classList.toggle("active", Boolean(item.bold));
    if (el.fmtItalicBtn) el.fmtItalicBtn.classList.toggle("active", Boolean(item.italic));
    if (el.fmtUnderlineBtn) el.fmtUnderlineBtn.classList.toggle("active", Boolean(item.underline));
    if (el.fmtStrikeBtn) el.fmtStrikeBtn.classList.toggle("active", Boolean(item.strikethrough));
    el.fmtAlignBtns.forEach((b) => {
      b.classList.toggle("active", (item.align || "left") === b.dataset.fmtAlign);
    });
    if (el.fmtColorText) {
      el.fmtColorText.value = normalizeColorForPicker(item.color, themeDef.text);
    }
    if (el.fmtColorBg) {
      const bgFallback =
        isEl && item.type === "shape" && item.subtype === "badge" ? themeDef.accent : themeDef.surface;
      el.fmtColorBg.value = normalizeColorForPicker(item.bgColor, bgFallback);
      const chipBox = el.fmtColorBg.parentElement && el.fmtColorBg.parentElement.querySelector(".slides-color-box");
      if (chipBox) {
        chipBox.style.backgroundColor = el.fmtColorBg.value;
      }
    }
  }

  function selectElement(elId) {
    const nextId = elId ? String(elId) : "";
    setSelectedBoxKeys(nextId ? [`el:${nextId}`] : []);
    renderSlidePreview();
    syncElementFormatBar();
  }

  function selectSlot(slotId) {
    const nextSlot = slotId ? String(slotId) : "";
    setSelectedBoxKeys(nextSlot ? [`slot:${nextSlot}`] : []);
    renderSlidePreview();
    syncElementFormatBar();
  }

  function nextElementZ(slide) {
    const els = Array.isArray(slide.elements) ? slide.elements : [];
    return els.reduce((m, e) => Math.max(m, Number(e.z) || 0), 0) + 1;
  }

  function addFreeElement(spec) {
    const slide = getActiveSlide();
    if (!slide) return;
    pushHistory();
    if (!Array.isArray(slide.elements)) slide.elements = [];
    const normalized = normalizeElementSpec({ ...spec, z: nextElementZ(slide) }, slide.elements.length);
    slide.elements.push(normalized);
    setSelectedBoxKeys([`el:${normalized.id}`]);
    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    syncElementFormatBar();
  }

  function addTextElement() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;
    const newId = generateElementId();
    state.pendingAutoEditElementId = newId;
    addFreeElement({
      id: newId,
      type: "textbox",
      x: 16,
      y: 28,
      w: 36,
      h: 15,
      text: tr("slides.default_free_text"),
      fontSize: 16,
      color: themeDef.text,
      bgColor: "transparent",
      borderColor: "",
    });
  }

  function addShapeElement(subtype) {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;
    const rawSub = String(subtype || "round_rect");
    const cleanSub = rawSub === "rounded_card" ? "round_rect" : rawSub;
    if (cleanSub === "line") {
      addFreeElement({
        type: "shape",
        subtype: "line",
        x: 20,
        y: 50,
        w: 60,
        h: 3,
        bgColor: themeDef.accent,
      });
      return;
    }
    if (cleanSub === "badge") {
      addFreeElement({
        type: "shape",
        subtype: "badge",
        x: 10,
        y: 16,
        w: 20,
        h: 8,
        text: tr("slides.default_badge_text"),
        fontSize: 13,
        bold: true,
        align: "center",
        color: themeDef.accentText,
        bgColor: themeDef.accent,
        borderColor: themeDef.accent,
        borderWidth: 0,
        borderRadius: 20,
      });
      return;
    }
    if (cleanSub === "ellipse") {
      addFreeElement({
        type: "shape",
        subtype: "ellipse",
        x: 34,
        y: 28,
        w: 24,
        h: 30,
        text: "",
        fontSize: 15,
        align: "center",
        color: themeDef.text,
        bgColor: themeDef.surface,
        borderColor: themeDef.accent,
        borderWidth: 2,
      });
      return;
    }
    if (cleanSub === "arrow_right") {
      addFreeElement({
        type: "shape",
        subtype: "arrow_right",
        x: 28,
        y: 38,
        w: 28,
        h: 14,
        text: tr("slides.default_arrow_text"),
        fontSize: 14,
        bold: true,
        align: "center",
        color: themeDef.accentText,
        bgColor: themeDef.accent,
        borderColor: themeDef.accent,
        borderWidth: 0,
      });
      return;
    }
    addFreeElement({
      type: "shape",
      subtype: cleanSub,
      x: 18,
      y: 26,
      w: 34,
      h: 22,
      text: "",
      fontSize: 15,
      color: themeDef.text,
      bgColor: themeDef.surface,
      borderColor: themeDef.border,
      borderWidth: 1,
      borderRadius: cleanSub === "rect" ? 2 : 12,
    });
  }

  function addMiniTableElement() {
    addFreeElement({
      type: "table",
      x: 18,
      y: 26,
      w: 58,
      h: 34,
      headers: ["Metric", "Q1", "Q2"],
      rows: [
        ["Users", "1.2K", "2.4K"],
        ["Revenue", "$18K", "$34K"],
      ],
      fontSize: 12,
    });
  }

  function addImageElementFromDataUrl(src, naturalW = 16, naturalH = 9) {
    if (!src) return;
    const ratio = naturalW > 0 && naturalH > 0 ? naturalW / naturalH : 16 / 9;
    const wPct = 42;
    const hPct = clampNum((wPct / ratio) * (16 / 9), 14, 78, 38);
    addFreeElement({
      type: "image",
      x: 28,
      y: 24,
      w: wPct,
      h: hPct,
      src,
    });
  }

  function handleUploadedImageFile(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      if (!dataUrl) return;
      const img = new Image();
      img.onload = () => {
        // Scale down oversized local images so localStorage never fills up
        const maxDim = 1280;
        let finalUrl = dataUrl;
        if (img.naturalWidth > maxDim || img.naturalHeight > maxDim) {
          const scale = Math.min(maxDim / img.naturalWidth, maxDim / img.naturalHeight);
          const canvas = document.createElement("canvas");
          canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
          canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
          const ctx = canvas.getContext("2d");
          if (ctx) {
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
            finalUrl = canvas.toDataURL("image/png");
          }
        }
        addImageElementFromDataUrl(finalUrl, img.naturalWidth, img.naturalHeight);
      };
      img.src = dataUrl;
    };
    reader.readAsDataURL(file);
  }

  function updateSelectedElement(updater, needsPreview = true) {
    const slide = getActiveSlide();
    if (!slide) return;
    const records = getSelectedBoxRecords();
    if (records.length === 0) return;

    pushHistory();
    let touchedSlot = false;
    records.forEach((rec) => {
      if (rec.kind === "element") {
        updater(rec.obj, "element", rec.id);
      } else {
        const ov = getSlotOverrideObj(slide, rec.id, true);
        updater(ov, "slot", rec.id);
        touchedSlot = true;
      }
    });
    scheduleAutosave();
    if (needsPreview) renderSlidePreview();
    refreshActiveThumbPreview();
    if (touchedSlot) syncLayoutActionsUI();
    syncElementFormatBar();
  }

  function applyTextCaseTransform(rawText, mode) {
    const txt = String(rawText || "");
    if (!txt) return txt;
    if (mode === 0) return txt.toUpperCase();
    if (mode === 1) return txt.toLowerCase();
    const lower = txt.toLowerCase();
    return lower.charAt(0).toUpperCase() + lower.slice(1);
  }

  function toggleSelectedTextCase() {
    const slide = getActiveSlide();
    const records = getSelectedBoxRecords();
    if (!slide || records.length === 0) return;
    const mode = state.textCaseCycle % 3;
    state.textCaseCycle += 1;
    pushHistory();
    records.forEach((rec) => {
      if (rec.kind === "element" && typeof rec.obj.text === "string") {
        rec.obj.text = applyTextCaseTransform(rec.obj.text, mode);
      } else if (rec.kind === "slot") {
        if (rec.id === "title" && slide.title) slide.title = applyTextCaseTransform(slide.title, mode);
        else if (rec.id === "subtitle" && slide.subtitle) slide.subtitle = applyTextCaseTransform(slide.subtitle, mode);
        else if (rec.id === "quote" && slide.quote) slide.quote = applyTextCaseTransform(slide.quote, mode);
        else if (rec.id === "body" && Array.isArray(slide.bullets)) {
          slide.bullets = slide.bullets.map((b) => applyTextCaseTransform(b, mode));
        }
      }
    });
    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    renderInspector();
  }

  function deleteSelectedElement() {
    const slide = getActiveSlide();
    if (!slide) return;
    const records = getSelectedBoxRecords();
    if (records.length === 0) return;
    pushHistory();
    const delIds = new Set();
    let touchedSlot = false;
    records.forEach((rec) => {
      if (rec.kind === "element") {
        delIds.add(rec.id);
      } else {
        const ov = getSlotOverrideObj(slide, rec.id, true);
        ov.hidden = true;
        touchedSlot = true;
      }
    });
    if (delIds.size > 0 && Array.isArray(slide.elements)) {
      slide.elements = slide.elements.filter((e) => !delIds.has(e.id));
    }
    setSelectedBoxKeys([]);
    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    if (touchedSlot) syncLayoutActionsUI();
    syncElementFormatBar();
  }

  function duplicateSelectedElement() {
    duplicateSelectedBox();
  }

  function stepElementZ(direction) {
    const slide = getActiveSlide();
    const records = getSelectedBoxRecords().filter((r) => r.kind === "element");
    if (!slide || !Array.isArray(slide.elements) || slide.elements.length < 2 || records.length === 0) return;
    pushHistory();
    const sorted = [...slide.elements].sort((a, b) => (Number(a.z) || 0) - (Number(b.z) || 0));
    sorted.forEach((item, idx) => {
      item.z = idx + 1;
    });
    if (direction > 0) {
      for (let i = sorted.length - 2; i >= 0; i -= 1) {
        const curSel = isBoxKeySelected("el", sorted[i].id);
        const nextSel = isBoxKeySelected("el", sorted[i + 1].id);
        if (curSel && !nextSel) {
          const zTmp = sorted[i].z;
          sorted[i].z = sorted[i + 1].z;
          sorted[i + 1].z = zTmp;
        }
      }
    } else {
      for (let i = 1; i < sorted.length; i += 1) {
        const curSel = isBoxKeySelected("el", sorted[i].id);
        const prevSel = isBoxKeySelected("el", sorted[i - 1].id);
        if (curSel && !prevSel) {
          const zTmp = sorted[i].z;
          sorted[i].z = sorted[i - 1].z;
          sorted[i - 1].z = zTmp;
        }
      }
    }
    scheduleAutosave();
    renderSlidePreview();
  }

  function bringElementToFront() {
    const slide = getActiveSlide();
    const records = getSelectedBoxRecords().filter((r) => r.kind === "element");
    if (!slide || records.length === 0) return;
    pushHistory();
    let zTop = nextElementZ(slide);
    records.forEach((rec) => {
      rec.obj.z = zTop++;
    });
    scheduleAutosave();
    renderSlidePreview();
  }

  function sendElementToBack() {
    const slide = getActiveSlide();
    const records = getSelectedBoxRecords().filter((r) => r.kind === "element");
    if (!slide || records.length === 0) return;
    pushHistory();
    const selSet = new Set(records.map((r) => r.id));
    let zCursor = 1;
    records.forEach((rec) => {
      rec.obj.z = zCursor++;
    });
    (slide.elements || []).forEach((e) => {
      if (!selSet.has(e.id)) e.z = zCursor++;
    });
    scheduleAutosave();
    renderSlidePreview();
  }

  function getSelectedLiveGeometry(slide) {
    const records = getSelectedBoxRecords();
    if (!el.previewCanvas || records.length === 0) return [];
    const list = [];
    records.forEach((rec) => {
      if (rec.kind === "element") {
        list.push({
          rec,
          x: Number(rec.obj.x) || 0,
          y: Number(rec.obj.y) || 0,
          w: Number(rec.obj.w) || 20,
          h: Number(rec.obj.h) || 10,
          apply: (nx, ny) => {
            rec.obj.x = nx;
            rec.obj.y = ny;
          },
        });
      } else {
        const slotNode = el.previewCanvas.querySelector(`[data-slot-id="${rec.id}"]`);
        if (!slotNode) return;
        const curOv = getSlotOverrideObj(slide, rec.id, false) || {};
        const box = ensureSlotBoxPercentages(slotNode, curOv, el.previewCanvas);
        list.push({
          rec,
          x: box.x,
          y: box.y,
          w: box.w,
          h: box.h,
          apply: (nx, ny) => {
            const ov = getSlotOverrideObj(slide, rec.id, true);
            ov.x = nx;
            ov.y = ny;
            ov.w = box.w;
            ov.h = box.h;
          },
        });
      }
    });
    return list;
  }

  function alignSelectedBoxes(mode) {
    const slide = getActiveSlide();
    const items = getSelectedLiveGeometry(slide);
    if (!slide || items.length === 0) return;
    pushHistory();

    let minX = 5;
    let maxX = 95;
    let minY = 6;
    let maxY = 94;
    if (items.length > 1) {
      minX = Math.min(...items.map((it) => it.x));
      maxX = Math.max(...items.map((it) => it.x + it.w));
      minY = Math.min(...items.map((it) => it.y));
      maxY = Math.max(...items.map((it) => it.y + it.h));
    }

    items.forEach((it) => {
      let nx = it.x;
      let ny = it.y;
      if (mode === "left") nx = minX;
      else if (mode === "center") nx = (minX + maxX) / 2 - it.w / 2;
      else if (mode === "right") nx = maxX - it.w;
      else if (mode === "top") ny = minY;
      else if (mode === "middle") ny = (minY + maxY) / 2 - it.h / 2;
      else if (mode === "bottom") ny = maxY - it.h;
      it.apply(clampNum(nx, 0, Math.max(0, 100 - it.w), nx), clampNum(ny, 0, Math.max(0, 100 - it.h), ny));
    });

    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    syncLayoutActionsUI();
  }

  function distributeSelectedBoxes(axis) {
    const slide = getActiveSlide();
    const items = getSelectedLiveGeometry(slide);
    if (!slide || items.length < 2) return;
    pushHistory();

    if (axis === "horiz") {
      const sorted = [...items].sort((a, b) => a.x - b.x);
      if (sorted.length === 2) {
        const totalSpan = 90 - (sorted[0].w + sorted[1].w);
        const gap = Math.max(2, totalSpan / 3);
        sorted[0].apply(clampNum(5 + gap, 0, 100 - sorted[0].w, sorted[0].x), sorted[0].y);
        sorted[1].apply(clampNum(5 + gap + sorted[0].w + gap, 0, 100 - sorted[1].w, sorted[1].x), sorted[1].y);
      } else {
        const minX = sorted[0].x;
        const maxRight = Math.max(...sorted.map((s) => s.x + s.w));
        const sumW = sorted.reduce((acc, s) => acc + s.w, 0);
        const gap = (maxRight - minX - sumW) / (sorted.length - 1);
        let cursor = minX;
        sorted.forEach((it) => {
          it.apply(clampNum(cursor, 0, 100 - it.w, it.x), it.y);
          cursor += it.w + gap;
        });
      }
    } else {
      const sorted = [...items].sort((a, b) => a.y - b.y);
      if (sorted.length === 2) {
        const totalSpan = 88 - (sorted[0].h + sorted[1].h);
        const gap = Math.max(2, totalSpan / 3);
        sorted[0].apply(sorted[0].x, clampNum(6 + gap, 0, 100 - sorted[0].h, sorted[0].y));
        sorted[1].apply(sorted[1].x, clampNum(6 + gap + sorted[0].h + gap, 0, 100 - sorted[1].h, sorted[1].y));
      } else {
        const minY = sorted[0].y;
        const maxBottom = Math.max(...sorted.map((s) => s.y + s.h));
        const sumH = sorted.reduce((acc, s) => acc + s.h, 0);
        const gap = (maxBottom - minY - sumH) / (sorted.length - 1);
        let cursor = minY;
        sorted.forEach((it) => {
          it.apply(it.x, clampNum(cursor, 0, 100 - it.h, it.y));
          cursor += it.h + gap;
        });
      }
    }

    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    syncLayoutActionsUI();
  }

  function computeMagneticSnap(x, y, w, h) {
    const threshold = 1.25;
    let snappedX = x;
    let snappedY = y;
    let guideX = null;
    let guideY = null;

    const xTargets = [
      { edge: x, anchor: 5, setX: () => 5 },
      { edge: x + w / 2, anchor: 50, setX: () => 50 - w / 2 },
      { edge: x + w, anchor: 95, setX: () => 95 - w },
    ];
    for (const t of xTargets) {
      if (Math.abs(t.edge - t.anchor) <= threshold) {
        snappedX = t.setX();
        guideX = t.anchor;
        break;
      }
    }

    const yTargets = [
      { edge: y, anchor: 6, setY: () => 6 },
      { edge: y + h / 2, anchor: 50, setY: () => 50 - h / 2 },
      { edge: y + h, anchor: 94, setY: () => 94 - h },
    ];
    for (const t of yTargets) {
      if (Math.abs(t.edge - t.anchor) <= threshold) {
        snappedY = t.setY();
        guideY = t.anchor;
        break;
      }
    }

    return {
      x: clampNum(snappedX, 0, 100 - w, x),
      y: clampNum(snappedY, 0, 100 - h, y),
      guideX,
      guideY,
    };
  }

  function renderSnapGuides(canvasEl, guideX, guideY) {
    canvasEl.querySelectorAll(".slide-snap-guide-x, .slide-snap-guide-y").forEach((n) => n.remove());
    if (guideX !== null) {
      const gx = document.createElement("div");
      gx.className = "slide-snap-guide-x";
      gx.style.left = `${guideX}%`;
      canvasEl.appendChild(gx);
    }
    if (guideY !== null) {
      const gy = document.createElement("div");
      gy.className = "slide-snap-guide-y";
      gy.style.top = `${guideY}%`;
      canvasEl.appendChild(gy);
    }
  }

  function createUnifiedResizeHandle(dir, boxEl, options) {
    const handleEl = document.createElement("span");
    handleEl.className = `slide-resize-handle is-${dir}`;
    handleEl.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      const canvasEl = options.canvasEl;
      const rect = canvasEl ? canvasEl.getBoundingClientRect() : null;
      if (!rect || rect.width <= 0 || rect.height <= 0) return;

      const curBox = options.getBox();
      const startX = ev.clientX;
      const startY = ev.clientY;
      const origX = curBox.x;
      const origY = curBox.y;
      const origW = curBox.w;
      const origH = curBox.h;
      const minW = options.minW || 5;
      const minH = options.minH || 4;
      let moved = false;
      let snapSaved = null;

      const onMove = (mv) => {
        const dxPct = ((mv.clientX - startX) / rect.width) * 100;
        const dyPct = ((mv.clientY - startY) / rect.height) * 100;
        if (!moved) {
          snapSaved = captureDeckSnapshot();
          moved = true;
          if (options.onBeforeTransform) {
            options.onBeforeTransform();
          }
        }
        let nx = origX;
        let ny = origY;
        let nw = origW;
        let nh = origH;

        if (dir.includes("e")) nw = clampNum(origW + dxPct, minW, 100 - origX, origW);
        if (dir.includes("s")) nh = clampNum(origH + dyPct, minH, 100 - origY, origH);
        if (dir.includes("w")) {
          const right = origX + origW;
          nx = clampNum(origX + dxPct, 0, right - minW, origX);
          nw = right - nx;
        }
        if (dir.includes("n")) {
          const bottom = origY + origH;
          ny = clampNum(origY + dyPct, 0, bottom - minH, origY);
          nh = bottom - ny;
        }

        options.setBox(nx, ny, nw, nh);
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        if (moved && snapSaved) {
          state.undoStack.push(snapSaved);
          if (state.undoStack.length > 40) state.undoStack.shift();
          state.redoStack = [];
          syncUndoRedoButtons();
          if (options.onCommit) options.onCommit();
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
    return handleEl;
  }

  function appendUnifiedBoxHandles(boxEl, options) {
    boxEl.querySelectorAll(":scope > .slide-resize-handle").forEach((h) => h.remove());
    ["nw", "n", "ne", "e", "se", "s", "sw", "w"].forEach((dir) => {
      boxEl.appendChild(createUnifiedResizeHandle(dir, boxEl, options));
    });
  }

  function clearCanvasBoxSelection(canvasEl, exceptBox = null) {
    if (!canvasEl) return;
    canvasEl.querySelectorAll(".slide-box").forEach((node) => {
      if (node !== exceptBox) {
        node.classList.remove("is-selected", "is-editing-text");
        delete node.dataset.editingText;
        node.querySelectorAll(":scope > .slide-resize-handle").forEach((h) => h.remove());
      }
    });
  }

  function syncCanvasSelectionDom(canvasEl) {
    if (!canvasEl) return;
    canvasEl.querySelectorAll(".slide-box").forEach((node) => {
      const opts = node._slideBoxOptions;
      if (!opts) return;
      if (opts.isSelected()) {
        node.classList.add("is-selected");
        if (node.querySelectorAll(":scope > .slide-resize-handle").length === 0) {
          appendUnifiedBoxHandles(node, opts);
        }
      } else {
        node.classList.remove("is-selected", "is-editing-text");
        delete node.dataset.editingText;
        node.querySelectorAll(":scope > .slide-resize-handle").forEach((h) => h.remove());
      }
    });
  }

  function selectAllTextInNode(node) {
    if (!node || !window.getSelection || !document.createRange) return;
    try {
      const range = document.createRange();
      range.selectNodeContents(node);
      const sel = window.getSelection();
      if (sel) {
        sel.removeAllRanges();
        sel.addRange(range);
      }
    } catch {
      // Ignore selection error
    }
  }

  function attachUnifiedSlideBox(boxEl, options) {
    const canvasEl = options.canvasEl;
    const boxKey = options.boxKey || makeBoxKey(options.kind === "element" ? "el" : "slot", options.id);
    boxEl.classList.add("slide-box", "is-interactive");
    boxEl.dataset.boxKey = boxKey;
    boxEl._slideBoxOptions = options;

    const findEditableNode = (target) => {
      if (target && target.closest) {
        const direct = target.closest('[contenteditable="true"]');
        if (direct && boxEl.contains(direct)) return direct;
      }
      return boxEl.querySelector('[contenteditable="true"]');
    };

    const enterTextEditMode = (targetNode, selectAll = false) => {
      const edNode = findEditableNode(targetNode);
      if (!edNode) return;
      clearCanvasBoxSelection(canvasEl, boxEl);
      options.onSelect();
      boxEl.classList.add("is-selected", "is-editing-text");
      boxEl.dataset.editingText = "true";
      appendUnifiedBoxHandles(boxEl, options);
      syncElementFormatBar();
      if (document.activeElement !== edNode) {
        edNode.focus();
      }
      if (selectAll) {
        selectAllTextInNode(edNode);
      }
    };

    const exitTextEditMode = (keepSelected = true) => {
      const wasEditing = boxEl.dataset.editingText === "true" || boxEl.classList.contains("is-editing-text");
      if (!wasEditing) return;
      delete boxEl.dataset.editingText;
      boxEl.classList.remove("is-editing-text");
      try {
        if (document.activeElement && boxEl.contains(document.activeElement)) {
          document.activeElement.blur();
        }
        const sel = window.getSelection && window.getSelection();
        if (sel) sel.removeAllRanges();
      } catch {
        // Ignore blur/selection error
      }
      if (!keepSelected) {
        boxEl.classList.remove("is-selected");
        boxEl.querySelectorAll(":scope > .slide-resize-handle").forEach((h) => h.remove());
      }
      scheduleAutosave();
      refreshActiveThumbPreview();
    };

    boxEl._enterTextEditMode = enterTextEditMode;
    boxEl._exitTextEditMode = exitTextEditMode;

    if (options.isSelected()) {
      boxEl.classList.add("is-selected");
      appendUnifiedBoxHandles(boxEl, options);
    }

    boxEl.addEventListener("mousedown", (ev) => {
      if (ev.button !== 0) return;
      if (ev.target && ev.target.classList && ev.target.classList.contains("slide-resize-handle")) {
        return;
      }
      if (boxEl.dataset.editingText === "true") {
        ev.stopPropagation();
        return;
      }
      ev.stopPropagation();

      const wasSelected = options.isSelected();
      const multiCount = Array.isArray(state.selectedBoxKeys) ? state.selectedBoxKeys.length : 0;
      const clickedEditable =
        ev.target && ev.target.closest ? ev.target.closest('[contenteditable="true"]') : null;
      const validEditable = clickedEditable && boxEl.contains(clickedEditable) ? clickedEditable : null;

      if (ev.shiftKey || !wasSelected || !validEditable || multiCount > 1) {
        ev.preventDefault();
      }

      const rect = canvasEl ? canvasEl.getBoundingClientRect() : null;
      if (!rect || rect.width <= 0 || rect.height <= 0) return;

      const curBox = options.getBox();
      const startX = ev.clientX;
      const startY = ev.clientY;
      const origX = curBox.x;
      const origY = curBox.y;
      let moved = false;
      let snapSaved = null;
      let dragItems = null;

      const onMove = (mv) => {
        const dxPx = mv.clientX - startX;
        const dyPx = mv.clientY - startY;
        if (!moved && Math.hypot(dxPx, dyPx) <= 4) {
          return;
        }
        if (!moved) {
          snapSaved = captureDeckSnapshot();
          moved = true;
          try {
            if (document.activeElement && boxEl.contains(document.activeElement)) {
              document.activeElement.blur();
            }
            const sel = window.getSelection && window.getSelection();
            if (sel) sel.removeAllRanges();
          } catch {
            // Ignore selection cleanup
          }

          if (!options.isSelected()) {
            if (ev.shiftKey) {
              toggleBoxKeyInSelection(boxKey);
            } else {
              clearCanvasBoxSelection(canvasEl, boxEl);
              options.onSelect();
            }
          }
          syncCanvasSelectionDom(canvasEl);

          const selectedNodes = Array.from(canvasEl.querySelectorAll(".slide-box")).filter(
            (node) => node._slideBoxOptions && node._slideBoxOptions.isSelected()
          );
          if (!selectedNodes.includes(boxEl)) {
            selectedNodes.push(boxEl);
          }
          dragItems = selectedNodes.map((node) => {
            const opts = node._slideBoxOptions;
            const b = opts.getBox();
            if (opts.onBeforeTransform) opts.onBeforeTransform();
            node.classList.add("is-selected");
            return { node, opts, origX: b.x, origY: b.y, w: b.w, h: b.h };
          });
        }

        const dxPct = (dxPx / rect.width) * 100;
        const dyPct = (dyPx / rect.height) * 100;
        if (dragItems && dragItems.length > 1) {
          const snapped = computeMagneticSnap(origX + dxPct, origY + dyPct, curBox.w, curBox.h);
          let adx = snapped.x - origX;
          let ady = snapped.y - origY;
          dragItems.forEach((it) => {
            adx = Math.max(-it.origX, Math.min(100 - it.w - it.origX, adx));
            ady = Math.max(-it.origY, Math.min(100 - it.h - it.origY, ady));
          });
          dragItems.forEach((it) => {
            it.opts.setBox(
              clampNum(it.origX + adx, 0, 100 - it.w, it.origX),
              clampNum(it.origY + ady, 0, 100 - it.h, it.origY),
              it.w,
              it.h
            );
          });
          renderSnapGuides(canvasEl, snapped.guideX, snapped.guideY);
        } else {
          const snapped = computeMagneticSnap(origX + dxPct, origY + dyPct, curBox.w, curBox.h);
          options.setBox(snapped.x, snapped.y, curBox.w, curBox.h);
          renderSnapGuides(canvasEl, snapped.guideX, snapped.guideY);
        }
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        renderSnapGuides(canvasEl, null, null);
        if (moved && snapSaved) {
          state.undoStack.push(snapSaved);
          if (state.undoStack.length > 40) state.undoStack.shift();
          state.redoStack = [];
          syncUndoRedoButtons();
          if (options.onCommit) {
            options.onCommit();
          } else {
            scheduleAutosave();
            renderSlidePreview();
            refreshActiveThumbPreview();
            syncLayoutActionsUI();
            syncElementFormatBar();
          }
          return;
        }

        if (ev.shiftKey) {
          toggleBoxKeyInSelection(boxKey);
          syncCanvasSelectionDom(canvasEl);
          syncElementFormatBar();
          return;
        }

        if (wasSelected && validEditable && multiCount <= 1) {
          enterTextEditMode(validEditable, false);
          return;
        }

        clearCanvasBoxSelection(canvasEl, boxEl);
        options.onSelect();
        boxEl.classList.add("is-selected");
        appendUnifiedBoxHandles(boxEl, options);
        syncElementFormatBar();
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });

    boxEl.addEventListener("dblclick", (ev) => {
      if (ev.target && ev.target.classList && ev.target.classList.contains("slide-resize-handle")) {
        return;
      }
      ev.stopPropagation();
      const edNode = findEditableNode(ev.target);
      if (edNode) {
        enterTextEditMode(edNode, false);
      }
    });

    boxEl.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && boxEl.dataset.editingText === "true") {
        ev.preventDefault();
        ev.stopPropagation();
        exitTextEditMode(true);
      }
    });

    boxEl.addEventListener("focusout", (ev) => {
      if (boxEl.dataset.editingText !== "true") return;
      if (ev.relatedTarget && boxEl.contains(ev.relatedTarget)) return;
      exitTextEditMode(true);
    });
  }

  function renderFreeElementsOverlay(targetCanvas, slide, themeDef, editable) {
    const els = Array.isArray(slide.elements) ? slide.elements : [];
    if (els.length === 0) return;

    const sorted = els
      .map((item, idx) => ({ item, idx }))
      .sort((a, b) => (Number(a.item.z) || 0) - (Number(b.item.z) || 0) || a.idx - b.idx);

    sorted.forEach(({ item }, orderIdx) => {
      const elBoxKey = makeBoxKey("el", item.id);
      const box = document.createElement("div");
      box.className = "slide-free-el";
      box.dataset.elId = item.id;
      box.dataset.boxKey = elBoxKey;
      box.style.left = `${item.x}%`;
      box.style.top = `${item.y}%`;
      box.style.width = `${item.w}%`;
      box.style.height = `${item.h}%`;
      box.style.zIndex = String(15 + orderIdx);

      const inner = document.createElement("div");
      inner.className = "slide-free-el-inner";
      if (item.opacity !== undefined && Number(item.opacity) < 100) {
        inner.style.opacity = String(clampNum(item.opacity, 10, 100, 100) / 100);
      }
      if (item.shadow) {
        inner.classList.add("has-box-shadow");
      }

      const rawBw = Number(item.borderWidth);
      const hasBorderWidth = item.borderWidth !== undefined && item.borderWidth !== null && Number.isFinite(rawBw);

      let txtEl = null;
      if (item.type === "image") {
        const img = document.createElement("img");
        img.className = "slide-free-el-img";
        img.src = item.src || "";
        img.alt = "";
        inner.appendChild(img);
      } else if (item.type === "table") {
        if (item.bgColor && item.bgColor !== "transparent") {
          inner.style.backgroundColor = item.bgColor;
        } else {
          inner.style.backgroundColor = themeDef.surface;
        }
        const bw = hasBorderWidth ? Math.max(0, rawBw) : 1;
        inner.style.border = bw > 0 ? `${bw}px solid ${item.borderColor || themeDef.border}` : "none";
        inner.style.borderRadius = `${clampNum(item.borderRadius, 0, 48, 8)}px`;
        inner.style.padding = "4px";

        const wrap = document.createElement("div");
        wrap.className = "slide-free-table-wrap";
        const table = document.createElement("table");
        table.className = "slide-free-table";
        if (item.fontFamily) table.style.fontFamily = item.fontFamily;
        if (item.fontSize) table.style.fontSize = `${Math.max(8, Number(item.fontSize) || 12)}px`;

        const headers = Array.isArray(item.headers) && item.headers.length > 0 ? item.headers : ["Col 1", "Col 2"];
        const rows = Array.isArray(item.rows) ? item.rows : [];

        const thead = document.createElement("thead");
        const hTr = document.createElement("tr");
        headers.forEach((hText, cIdx) => {
          const th = document.createElement("th");
          th.style.backgroundColor = themeDef.accent;
          th.style.color = themeDef.accentText;
          const cellDiv = document.createElement("div");
          cellDiv.textContent = String(hText ?? "");
          if (editable) {
            cellDiv.contentEditable = "true";
            cellDiv.spellcheck = false;
            cellDiv.addEventListener("input", () => {
              pushHistoryDebounced();
              item.headers[cIdx] = cellDiv.textContent || "";
              scheduleAutosave();
              refreshActiveThumbPreview();
            });
          }
          th.appendChild(cellDiv);
          hTr.appendChild(th);
        });
        thead.appendChild(hTr);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        rows.forEach((rArr, rIdx) => {
          const trEl = document.createElement("tr");
          headers.forEach((_, cIdx) => {
            const td = document.createElement("td");
            td.style.color = item.color || themeDef.text;
            const cellDiv = document.createElement("div");
            cellDiv.textContent = String((rArr && rArr[cIdx]) ?? "");
            if (editable) {
              cellDiv.contentEditable = "true";
              cellDiv.spellcheck = false;
              cellDiv.addEventListener("input", () => {
                pushHistoryDebounced();
                if (!Array.isArray(item.rows[rIdx])) item.rows[rIdx] = [];
                item.rows[rIdx][cIdx] = cellDiv.textContent || "";
                scheduleAutosave();
                refreshActiveThumbPreview();
              });
            }
            td.appendChild(cellDiv);
            trEl.appendChild(td);
          });
          tbody.appendChild(trEl);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        inner.appendChild(wrap);
      } else if (item.type === "shape" && item.subtype === "line") {
        const line = document.createElement("div");
        line.className = "slide-free-el-line";
        line.style.backgroundColor = item.bgColor || themeDef.accent;
        if (hasBorderWidth && rawBw > 0) {
          line.style.height = `${Math.min(20, Math.max(2, rawBw))}px`;
        }
        inner.appendChild(line);
      } else {
        if (item.type === "shape") {
          const isBadge = item.subtype === "badge";
          const isEllipse = item.subtype === "ellipse";
          const isArrow = item.subtype === "arrow_right";
          if (isEllipse) inner.classList.add("is-ellipse");
          if (isArrow) inner.classList.add("is-arrow-right");

          const fillDefault = isBadge || isArrow ? themeDef.accent : themeDef.surface;
          inner.style.backgroundColor = item.bgColor || fillDefault;

          if (!isArrow) {
            const bw = hasBorderWidth ? Math.max(0, rawBw) : 1;
            const borderCol = item.borderColor || (isBadge ? themeDef.accent : themeDef.border);
            inner.style.border = bw > 0 ? `${bw}px solid ${borderCol}` : "none";
          }

          if (isEllipse) {
            inner.style.borderRadius = "999px";
            inner.style.padding = "8px 14px";
          } else if (isArrow) {
            inner.style.borderRadius = "0";
            inner.style.padding = "6px 26px 6px 12px";
          } else {
            const defaultRad = isBadge ? 20 : item.subtype === "rect" ? 2 : 12;
            inner.style.borderRadius = `${item.borderRadius ?? defaultRad}px`;
            inner.style.padding = isBadge ? "3px 10px" : "8px 12px";
          }
        } else {
          if (item.bgColor && item.bgColor !== "transparent") {
            inner.style.backgroundColor = item.bgColor;
          }
          const bw = hasBorderWidth ? Math.max(0, rawBw) : item.borderColor ? 1 : 0;
          if (bw > 0) {
            inner.style.border = `${bw}px solid ${item.borderColor || themeDef.border}`;
          }
          inner.style.borderRadius = `${item.borderRadius ?? 6}px`;
          inner.style.padding = "4px 6px";
        }

        txtEl = document.createElement("div");
        txtEl.className = "slide-free-el-text";
        txtEl.textContent = item.text || "";
        if (item.fontFamily) txtEl.style.fontFamily = item.fontFamily;
        txtEl.style.fontSize = `${Math.max(8, Number(item.fontSize) || 16)}px`;
        txtEl.style.fontWeight = item.bold ? "700" : "400";
        txtEl.style.fontStyle = item.italic ? "italic" : "normal";
        const decParts = [];
        if (item.underline) decParts.push("underline");
        if (item.strikethrough) decParts.push("line-through");
        txtEl.style.textDecoration = decParts.length > 0 ? decParts.join(" ") : "none";
        txtEl.style.textAlign = item.align || "left";
        const defaultColor =
          item.type === "shape" && (item.subtype === "badge" || item.subtype === "arrow_right")
            ? themeDef.accentText
            : themeDef.text;
        txtEl.style.color = item.color || defaultColor;

        if (editable) {
          txtEl.contentEditable = "true";
          txtEl.spellcheck = false;
          txtEl.addEventListener("paste", (ev) => {
            ev.preventDefault();
            const clipText = (ev.clipboardData && ev.clipboardData.getData("text/plain")) || "";
            document.execCommand("insertText", false, clipText);
          });
          txtEl.addEventListener("input", () => {
            pushHistoryDebounced();
            item.text = txtEl.textContent || "";
            scheduleAutosave();
            refreshActiveThumbPreview();
          });
        }
        inner.appendChild(txtEl);
      }

      box.appendChild(inner);
      targetCanvas.appendChild(box);

      if (editable) {
        attachUnifiedSlideBox(box, {
          canvasEl: targetCanvas,
          kind: "element",
          id: item.id,
          boxKey: elBoxKey,
          minW: 5,
          minH: item.type === "shape" && item.subtype === "line" ? 2 : 4,
          getBox: () => ({ x: item.x, y: item.y, w: item.w, h: item.h }),
          setBox: (nx, ny, nw, nh) => {
            item.x = nx;
            item.y = ny;
            item.w = nw;
            item.h = nh;
            box.style.left = `${nx}%`;
            box.style.top = `${ny}%`;
            box.style.width = `${nw}%`;
            box.style.height = `${nh}%`;
          },
          isSelected: () => isBoxKeySelected("el", item.id),
          onSelect: () => {
            setSelectedBoxKeys([elBoxKey]);
          },
          onCommit: () => {
            scheduleAutosave();
            renderSlidePreview();
            refreshActiveThumbPreview();
            syncLayoutActionsUI();
            syncElementFormatBar();
          },
        });

        if (txtEl && state.pendingAutoEditElementId === item.id) {
          state.pendingAutoEditElementId = "";
          setTimeout(() => {
            if (box._enterTextEditMode) {
              box._enterTextEditMode(txtEl, true);
            }
          }, 0);
        }
      }
    });
  }

  function slotHasBox(ov) {
    return Boolean(
      ov &&
        ov.x !== undefined &&
        ov.y !== undefined &&
        ov.w !== undefined &&
        ov.h !== undefined
    );
  }

  function applySlotStyleOverrides(slotEl, ov, textTargets, bgTarget) {
    if (!ov || typeof ov !== "object") return;
    const bgEl = bgTarget || slotEl;
    if (ov.bgColor && ov.bgColor !== "transparent") {
      bgEl.style.backgroundColor = ov.bgColor;
    }
    if (ov.opacity !== undefined && Number(ov.opacity) < 100) {
      bgEl.style.opacity = String(clampNum(ov.opacity, 10, 100, 100) / 100);
    }
    if (ov.borderRadius !== undefined) {
      bgEl.style.borderRadius = `${clampNum(ov.borderRadius, 0, 48, 0)}px`;
    }
    const rawBw = Number(ov.borderWidth);
    if (ov.borderWidth !== undefined && Number.isFinite(rawBw) && rawBw >= 0) {
      if (rawBw > 0) {
        bgEl.style.borderWidth = `${rawBw}px`;
        bgEl.style.borderStyle = "solid";
      } else {
        bgEl.style.border = "none";
      }
    }
    if (ov.borderColor) {
      bgEl.style.borderColor = ov.borderColor;
      if (!bgEl.style.borderStyle || bgEl.style.borderStyle === "none") {
        bgEl.style.borderWidth = Number.isFinite(rawBw) && rawBw > 0 ? `${rawBw}px` : "1px";
        bgEl.style.borderStyle = "solid";
      }
    }
    if (ov.shadow) {
      bgEl.classList.add("has-box-shadow");
    }

    const targets = Array.isArray(textTargets) && textTargets.length > 0 ? textTargets : [slotEl];
    targets.forEach((node) => {
      if (!node) return;
      if (ov.fontFamily) node.style.fontFamily = ov.fontFamily;
      if (ov.fontSize) node.style.fontSize = `${Math.max(8, Number(ov.fontSize) || 16)}px`;
      if (typeof ov.bold === "boolean") node.style.fontWeight = ov.bold ? "700" : "400";
      if (typeof ov.italic === "boolean") node.style.fontStyle = ov.italic ? "italic" : "normal";
      if (typeof ov.underline === "boolean" || typeof ov.strikethrough === "boolean") {
        const decs = [];
        if (ov.underline) decs.push("underline");
        if (ov.strikethrough) decs.push("line-through");
        node.style.textDecoration = decs.length > 0 ? decs.join(" ") : "none";
      }
      if (ov.align) node.style.textAlign = ov.align;
      if (ov.color) node.style.color = ov.color;
    });
  }

  function ensureSlotBoxPercentages(slotEl, ov, canvasEl) {
    if (slotHasBox(ov)) {
      return { x: ov.x, y: ov.y, w: ov.w, h: ov.h };
    }
    const cRect = canvasEl.getBoundingClientRect();
    const sRect = slotEl.getBoundingClientRect();
    if (cRect.width <= 0 || cRect.height <= 0) {
      return { x: 8, y: 12, w: 40, h: 20 };
    }
    return {
      x: clampNum(((sRect.left - cRect.left) / cRect.width) * 100, 0, 96, 8),
      y: clampNum(((sRect.top - cRect.top) / cRect.height) * 100, 0, 96, 12),
      w: clampNum((sRect.width / cRect.width) * 100, 4, 100, 40),
      h: clampNum((sRect.height / cRect.height) * 100, 3, 100, 20),
    };
  }

  function setupLayoutSlot(
    slotEl,
    slotId,
    slide,
    canvasEl,
    flowParent,
    editable,
    textTargets,
    bgTarget,
    usePlaceholder = false
  ) {
    const ov = getSlotOverrideObj(slide, slotId, false) || {};
    if (ov.hidden) {
      return false;
    }
    const slotBoxKey = makeBoxKey("slot", slotId);
    slotEl.dataset.slotId = slotId;
    slotEl.dataset.boxKey = slotBoxKey;
    slotEl.classList.add("slide-slot-el");
    applySlotStyleOverrides(slotEl, ov, textTargets, bgTarget);

    if (slotHasBox(ov)) {
      slotEl.classList.add("is-overridden");
      slotEl.style.left = `${ov.x}%`;
      slotEl.style.top = `${ov.y}%`;
      slotEl.style.width = `${ov.w}%`;
      slotEl.style.height = `${ov.h}%`;
      if (flowParent && usePlaceholder) {
        const ph = document.createElement("div");
        ph.className = "slide-slot-placeholder";
        ph.setAttribute("aria-hidden", "true");
        flowParent.appendChild(ph);
      }
      canvasEl.appendChild(slotEl);
    } else if (flowParent) {
      flowParent.appendChild(slotEl);
    }

    if (editable) {
      attachUnifiedSlideBox(slotEl, {
        canvasEl,
        kind: "slot",
        id: slotId,
        boxKey: slotBoxKey,
        minW: 6,
        minH: 4,
        getBox: () => {
          const latestOv = getSlotOverrideObj(slide, slotId, false) || {};
          return ensureSlotBoxPercentages(slotEl, latestOv, canvasEl);
        },
        setBox: (nx, ny, nw, nh) => {
          const ovTarget = getSlotOverrideObj(slide, slotId, true);
          ovTarget.x = nx;
          ovTarget.y = ny;
          ovTarget.w = nw;
          ovTarget.h = nh;
          slotEl.style.left = `${nx}%`;
          slotEl.style.top = `${ny}%`;
          slotEl.style.width = `${nw}%`;
          slotEl.style.height = `${nh}%`;
        },
        onBeforeTransform: () => {
          if (!slotEl.classList.contains("is-overridden")) {
            slotEl.classList.add("is-overridden");
            canvasEl.appendChild(slotEl);
          }
        },
        isSelected: () => isBoxKeySelected("slot", slotId),
        onSelect: () => {
          setSelectedBoxKeys([slotBoxKey]);
        },
        onCommit: () => {
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
          syncLayoutActionsUI();
          syncElementFormatBar();
        },
      });
    }
    return true;
  }

  function syncLayoutActionsUI() {
    const slide = getActiveSlide();
    if (!slide) return;
    const hasOverrides = Boolean(slide.slot_overrides && Object.keys(slide.slot_overrides).length > 0);
    if (el.resetSlotLayoutBtn) {
      el.resetSlotLayoutBtn.classList.toggle("hidden", !hasOverrides);
    }
    if (el.ribbonResetLayoutBtn) {
      el.ribbonResetLayoutBtn.classList.toggle("hidden", !hasOverrides);
    }
    if (el.ungroupLayoutBtn) {
      el.ungroupLayoutBtn.classList.toggle("hidden", slide.type === "blank");
    }
    if (el.ribbonUngroupLayoutBtn) {
      el.ribbonUngroupLayoutBtn.classList.toggle("hidden", slide.type === "blank");
    }
  }

  function resetSlideSlotLayout() {
    const slide = getActiveSlide();
    if (!slide || !slide.slot_overrides || Object.keys(slide.slot_overrides).length === 0) return;
    pushHistory();
    slide.slot_overrides = {};
    setSelectedBoxKeys([]);
    scheduleAutosave();
    syncSlideViewUI();
    syncLayoutActionsUI();
    syncElementFormatBar();
    showToast(tr("slides.layout_reset_done"));
  }

  function extractSlotFreeElementText(slotId, slide, slotNode) {
    if (slotId === "title") return slide.title || "";
    if (slotId === "subtitle") return slide.subtitle || "";
    if (slotId === "sec_num") return slide.section_number || "01";
    if (slotId === "quote") return slide.quote || "";
    if (slotId === "author") {
      return slide.role ? `${slide.author || ""}\n${slide.role}` : slide.author || "";
    }
    if (slotId === "body") {
      return (slide.bullets || []).map((b) => `\u2022 ${b}`).join("\n");
    }
    if (slotId === "col_0") {
      const items = (slide.left_items || []).map((b) => `\u2022 ${b}`).join("\n");
      return [slide.left_title || "", items].filter(Boolean).join("\n");
    }
    if (slotId === "col_1") {
      const items = (slide.right_items || []).map((b) => `\u2022 ${b}`).join("\n");
      return [slide.right_title || "", items].filter(Boolean).join("\n");
    }
    if (slotId.startsWith("kpi_")) {
      const idx = Number(slotId.slice(4));
      const item = (slide.items || [])[idx];
      return item ? [item.value, item.label, item.note].filter(Boolean).join("\n") : "";
    }
    if (slotId.startsWith("step_")) {
      const idx = Number(slotId.slice(5));
      const st = (slide.steps || [])[idx];
      return st ? [st.date, st.title, st.note].filter(Boolean).join("\n") : "";
    }
    if (slotId === "table") {
      const hdr = (slide.headers || []).join(" | ");
      const rows = (slide.rows || []).map((r) => r.join(" | ")).join("\n");
      return [hdr, rows].filter(Boolean).join("\n");
    }
    if (slotId === "chart") {
      const cats = slide.categories || [];
      const firstSeries = (slide.series && slide.series[0]) || null;
      if (!firstSeries) return slide.title || "";
      return cats
        .map((c, i) => `${c}: ${firstSeries.values[i] ?? 0}`)
        .join("\n");
    }
    return slotNode ? slotNode.textContent || "" : "";
  }

  function ungroupSlideToFreeBlocks() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide || slide.type === "blank" || !el.previewCanvas) return;

    pushHistory();
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;
    const slotNodes = Array.from(el.previewCanvas.querySelectorAll("[data-slot-id]"));
    const newElements = [];
    let zCursor = nextElementZ(slide);

    slotNodes.forEach((node) => {
      const slotId = node.dataset.slotId || "";
      const ov = getSlotOverrideObj(slide, slotId, false) || {};
      if (!slotId || ov.hidden) return;
      newElements.push(
        createSlideElementFromSlot(slide, slotId, node, el.previewCanvas, themeDef, zCursor++, 0)
      );
    });

    slide.elements = [...(Array.isArray(slide.elements) ? slide.elements : []), ...newElements];
    slide.type = "blank";
    slide.slot_overrides = {};
    setSelectedBoxKeys(newElements.length > 0 ? [makeBoxKey("el", newElements[0].id)] : []);
    scheduleAutosave();
    syncSlideViewUI();
    syncLayoutActionsUI();
    syncElementFormatBar();
    showToast(tr("slides.layout_ungrouped"));
  }

  function attachCanvasMarqueeSelector(canvasEl) {
    if (!canvasEl) return;
    canvasEl.onclick = null;
    canvasEl.onmousedown = (ev) => {
      if (ev.button !== 0) return;
      if (
        ev.target &&
        ev.target.closest &&
        (ev.target.closest(".slide-box") || ev.target.closest(".slide-resize-handle"))
      ) {
        return;
      }
      ev.preventDefault();
      const cRect = canvasEl.getBoundingClientRect();
      if (cRect.width <= 0 || cRect.height <= 0) return;
      const startX = ev.clientX;
      const startY = ev.clientY;
      const baseKeys = ev.shiftKey ? [...(state.selectedBoxKeys || [])] : [];
      let marqueeEl = null;
      let dragged = false;

      const updateMarqueeRect = (curX, curY) => {
        if (!marqueeEl) {
          marqueeEl = document.createElement("div");
          marqueeEl.className = "slide-marquee-box";
          canvasEl.appendChild(marqueeEl);
        }
        const scaleX = canvasEl.offsetWidth > 0 ? cRect.width / canvasEl.offsetWidth : 1;
        const scaleY = canvasEl.offsetHeight > 0 ? cRect.height / canvasEl.offsetHeight : 1;
        const x1 = Math.min(startX, curX) - cRect.left;
        const y1 = Math.min(startY, curY) - cRect.top;
        marqueeEl.style.left = `${x1 / scaleX}px`;
        marqueeEl.style.top = `${y1 / scaleY}px`;
        marqueeEl.style.width = `${Math.abs(curX - startX) / scaleX}px`;
        marqueeEl.style.height = `${Math.abs(curY - startY) / scaleY}px`;
      };

      const onMove = (mv) => {
        const dx = mv.clientX - startX;
        const dy = mv.clientY - startY;
        if (!dragged && Math.hypot(dx, dy) <= 4) return;
        dragged = true;
        updateMarqueeRect(mv.clientX, mv.clientY);
      };

      const onUp = (upEv) => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        if (marqueeEl && marqueeEl.parentNode) {
          marqueeEl.remove();
        }

        if (dragged) {
          const selLeft = Math.min(startX, upEv.clientX);
          const selRight = Math.max(startX, upEv.clientX);
          const selTop = Math.min(startY, upEv.clientY);
          const selBottom = Math.max(startY, upEv.clientY);
          const hitKeys = [...baseKeys];
          canvasEl.querySelectorAll(".slide-box[data-box-key]").forEach((node) => {
            const k = node.dataset.boxKey || "";
            if (!k) return;
            const r = node.getBoundingClientRect();
            const intersects =
              r.width > 0 &&
              r.height > 0 &&
              r.left <= selRight &&
              r.right >= selLeft &&
              r.top <= selBottom &&
              r.bottom >= selTop;
            if (intersects && !hitKeys.includes(k)) {
              hitKeys.push(k);
            }
          });
          setSelectedBoxKeys(hitKeys);
          syncCanvasSelectionDom(canvasEl);
          syncElementFormatBar();
          return;
        }

        if (!ev.shiftKey) {
          const hadSel =
            (Array.isArray(state.selectedBoxKeys) && state.selectedBoxKeys.length > 0) ||
            state.selectedElementId ||
            state.selectedSlotId;
          clearCanvasBoxSelection(canvasEl, null);
          if (hadSel) {
            setSelectedBoxKeys([]);
            renderSlidePreview();
            syncElementFormatBar();
          }
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    };
  }

  function renderSlideCanvasInto(targetCanvas, slide, deck, slideIdx, options = {}) {
    const editable = Boolean(options.editable);
    const total = deck.slides.length;
    const idxNum = slideIdx + 1;
    const themeKey = getEffectiveSlideThemeKey(slide, deck);
    const themeDef = applySlideThemeVars(targetCanvas, themeKey);
    targetCanvas.innerHTML = "";

    if (editable) {
      attachCanvasMarqueeSelector(targetCanvas);
    } else {
      targetCanvas.onmousedown = null;
      targetCanvas.onclick = null;
    }

    const topBar = document.createElement("div");
    topBar.className = "slide-canvas-top-bar";
    targetCanvas.appendChild(topBar);

    const overrides = slide.slot_overrides && typeof slide.slot_overrides === "object" ? slide.slot_overrides : {};

    if (slide.type === "blank") {
      // Blank canvas relies strictly on slide.elements[]
    } else if (slide.type === "title") {
      const anyMoved = slotHasBox(overrides.title) || slotHasBox(overrides.subtitle);
      const hero = document.createElement("div");
      hero.className = "slide-canvas-title-hero";
      if (anyMoved) {
        hero.style.border = "none";
        hero.style.background = "transparent";
        hero.style.padding = "0";
      }

      const h = document.createElement("h3");
      h.className = "slide-canvas-hero-h";
      h.textContent = slide.title || deck.title;
      makeInlineEditable(h, (val) => {
        slide.title = val;
      }, { editable });
      setupLayoutSlot(h, "title", slide, targetCanvas, hero, editable, [h], h, false);

      const sub = document.createElement("p");
      sub.className = "slide-canvas-hero-sub";
      sub.textContent = slide.subtitle || (editable ? tr("slides.field_subtitle") : "");
      makeInlineEditable(sub, (val) => {
        slide.subtitle = val;
      }, { editable });
      if (slide.subtitle || editable) {
        setupLayoutSlot(sub, "subtitle", slide, targetCanvas, hero, editable, [sub], sub, false);
      }
      targetCanvas.appendChild(hero);
    } else if (slide.type === "section_header") {
      const anyMoved =
        slotHasBox(overrides.sec_num) || slotHasBox(overrides.title) || slotHasBox(overrides.subtitle);
      const hero = document.createElement("div");
      hero.className = "slide-canvas-section-hero";
      if (anyMoved) {
        hero.style.border = "none";
        hero.style.background = "transparent";
        hero.style.padding = "0";
      }

      const num = document.createElement("div");
      num.className = "slide-canvas-sec-num";
      num.textContent = slide.section_number || String(idxNum).padStart(2, "0");
      makeInlineEditable(num, (val) => {
        slide.section_number = val;
      }, { editable, syncInspector: true });
      setupLayoutSlot(num, "sec_num", slide, targetCanvas, hero, editable, [num], num, false);

      const h = document.createElement("h3");
      h.className = "slide-canvas-hero-h";
      h.textContent = slide.title || "";
      makeInlineEditable(h, (val) => {
        slide.title = val;
      }, { editable });
      setupLayoutSlot(h, "title", slide, targetCanvas, hero, editable, [h], h, false);

      const sub = document.createElement("p");
      sub.className = "slide-canvas-hero-sub";
      sub.textContent = slide.subtitle || (editable ? tr("slides.field_subtitle") : "");
      makeInlineEditable(sub, (val) => {
        slide.subtitle = val;
      }, { editable });
      if (slide.subtitle || editable) {
        setupLayoutSlot(sub, "subtitle", slide, targetCanvas, hero, editable, [sub], sub, false);
      }
      targetCanvas.appendChild(hero);
    } else {
      const head = document.createElement("div");
      head.className = "slide-canvas-head";
      const h = document.createElement("h3");
      h.className = "slide-canvas-title";
      h.textContent = slide.title || tr("slides.slide_default_title", { n: idxNum });
      makeInlineEditable(h, (val) => {
        slide.title = val;
      }, { editable });
      const underline = document.createElement("div");
      underline.className = "slide-canvas-underline";
      head.appendChild(h);
      head.appendChild(underline);
      setupLayoutSlot(head, "title", slide, targetCanvas, targetCanvas, editable, [h], head, false);

      const body = document.createElement("div");
      body.className = "slide-canvas-body";

      if (slide.type === "bullets") {
        const card = document.createElement("div");
        card.className = "slide-canvas-card";
        const bullets = slide.bullets || [];
        const textNodes = [];
        if (bullets.length > 0) {
          const ul = document.createElement("ul");
          ul.className = "slide-canvas-bullets";
          bullets.forEach((bText, bIdx) => {
            const li = document.createElement("li");
            li.className = "slide-canvas-bullet-item";
            const dot = document.createElement("span");
            dot.className = "slide-canvas-bullet-dot";
            const txt = document.createElement("span");
            txt.className = "slide-canvas-bullet-text";
            txt.textContent = String(bText ?? "");
            makeInlineEditable(txt, (val) => {
              slide.bullets[bIdx] = val;
            }, { editable, syncInspector: true });
            textNodes.push(txt);
            li.appendChild(dot);
            li.appendChild(txt);
            ul.appendChild(li);
          });
          card.appendChild(ul);
        }
        setupLayoutSlot(card, "body", slide, targetCanvas, body, editable, textNodes, card, false);
      } else if (slide.type === "timeline") {
        const tl = document.createElement("div");
        tl.className = "slide-canvas-timeline";
        (slide.steps || []).forEach((st, stIdx) => {
          const card = document.createElement("div");
          card.className = "slide-canvas-tl-step";
          const stepColor = themeDef.series[stIdx % themeDef.series.length];
          card.style.borderTopColor = stepColor;

          const dateEl = document.createElement("div");
          dateEl.className = "slide-canvas-tl-date";
          dateEl.style.color = stepColor;
          dateEl.textContent = st.date || "";
          makeInlineEditable(dateEl, (val) => {
            st.date = val;
          }, { editable, syncInspector: true });

          const titleEl = document.createElement("div");
          titleEl.className = "slide-canvas-tl-title";
          titleEl.textContent = st.title || "";
          makeInlineEditable(titleEl, (val) => {
            st.title = val;
          }, { editable, syncInspector: true });

          const noteEl = document.createElement("div");
          noteEl.className = "slide-canvas-tl-note";
          noteEl.textContent = st.note || "";
          makeInlineEditable(noteEl, (val) => {
            st.note = val;
          }, { editable, syncInspector: true });

          card.appendChild(dateEl);
          card.appendChild(titleEl);
          if (st.note || editable) card.appendChild(noteEl);
          setupLayoutSlot(card, `step_${stIdx}`, slide, targetCanvas, tl, editable, [titleEl], card, true);
        });
        body.appendChild(tl);
      } else if (slide.type === "quote") {
        const anyMoved = slotHasBox(overrides.quote) || slotHasBox(overrides.author);
        const qCard = document.createElement("div");
        qCard.className = "slide-canvas-quote-card";
        if (anyMoved) {
          qCard.style.border = "none";
          qCard.style.background = "transparent";
          qCard.style.padding = "0";
        } else {
          const mark = document.createElement("div");
          mark.className = "slide-canvas-quote-mark";
          mark.textContent = "\u201C";
          qCard.appendChild(mark);
        }

        const qText = document.createElement("div");
        qText.className = "slide-canvas-quote-text";
        qText.textContent = slide.quote || "";
        makeInlineEditable(qText, (val) => {
          slide.quote = val;
        }, { editable, syncInspector: true });
        setupLayoutSlot(qText, "quote", slide, targetCanvas, qCard, editable, [qText], qText, false);

        const qMeta = document.createElement("div");
        qMeta.className = "slide-canvas-quote-meta";
        const qAuthor = document.createElement("div");
        qAuthor.className = "slide-canvas-quote-author";
        qAuthor.textContent = slide.author || "";
        makeInlineEditable(qAuthor, (val) => {
          slide.author = val;
        }, { editable, syncInspector: true });
        const qRole = document.createElement("div");
        qRole.className = "slide-canvas-quote-role";
        qRole.textContent = slide.role || "";
        makeInlineEditable(qRole, (val) => {
          slide.role = val;
        }, { editable, syncInspector: true });

        qMeta.appendChild(qAuthor);
        if (slide.role || editable) qMeta.appendChild(qRole);
        setupLayoutSlot(qMeta, "author", slide, targetCanvas, qCard, editable, [qAuthor, qRole], qMeta, false);
        body.appendChild(qCard);
      } else if (slide.type === "two_columns") {
        const cols = document.createElement("div");
        cols.className = "slide-canvas-cols";
        [
          { slotId: "col_0", titleProp: "left_title", itemsProp: "left_items" },
          { slotId: "col_1", titleProp: "right_title", itemsProp: "right_items" },
        ].forEach((colCfg) => {
          const colCard = document.createElement("div");
          colCard.className = "slide-canvas-col-card";
          const ct = document.createElement("h4");
          ct.className = "slide-canvas-col-title";
          ct.textContent = slide[colCfg.titleProp] || "";
          makeInlineEditable(ct, (val) => {
            slide[colCfg.titleProp] = val;
          }, { editable });
          colCard.appendChild(ct);

          const textNodes = [ct];
          const ul = document.createElement("ul");
          ul.className = "slide-canvas-bullets";
          (slide[colCfg.itemsProp] || []).forEach((bText, itemIdx) => {
            const li = document.createElement("li");
            li.className = "slide-canvas-bullet-item";
            const dot = document.createElement("span");
            dot.className = "slide-canvas-bullet-dot";
            const txt = document.createElement("span");
            txt.className = "slide-canvas-bullet-text";
            txt.textContent = String(bText ?? "");
            makeInlineEditable(txt, (val) => {
              slide[colCfg.itemsProp][itemIdx] = val;
            }, { editable, syncInspector: true });
            textNodes.push(txt);
            li.appendChild(dot);
            li.appendChild(txt);
            ul.appendChild(li);
          });
          colCard.appendChild(ul);
          setupLayoutSlot(colCard, colCfg.slotId, slide, targetCanvas, cols, editable, textNodes, colCard, true);
        });
        body.appendChild(cols);
      } else if (slide.type === "kpi") {
        const kpis = document.createElement("div");
        kpis.className = "slide-canvas-kpis";
        (slide.items || []).forEach((k, kIdx) => {
          const card = document.createElement("div");
          card.className = "slide-canvas-kpi-card";
          const cardColor = themeDef.series[kIdx % themeDef.series.length];
          card.style.borderTopColor = cardColor;

          const valEl = document.createElement("div");
          valEl.className = "slide-canvas-kpi-val";
          valEl.style.color = cardColor;
          valEl.textContent = k.value || "0";
          makeInlineEditable(valEl, (val) => {
            k.value = val;
          }, { editable, syncInspector: true });

          const lblEl = document.createElement("div");
          lblEl.className = "slide-canvas-kpi-label";
          lblEl.textContent = k.label || "";
          makeInlineEditable(lblEl, (val) => {
            k.label = val;
          }, { editable, syncInspector: true });

          const noteEl = document.createElement("div");
          noteEl.className = "slide-canvas-kpi-note";
          noteEl.textContent = k.note || "";
          makeInlineEditable(noteEl, (val) => {
            k.note = val;
          }, { editable, syncInspector: true });

          card.appendChild(valEl);
          card.appendChild(lblEl);
          if (k.note || editable) {
            card.appendChild(noteEl);
          }
          setupLayoutSlot(card, `kpi_${kIdx}`, slide, targetCanvas, kpis, editable, [valEl], card, true);
        });
        body.appendChild(kpis);
      } else if (slide.type === "table") {
        const wrap = document.createElement("div");
        wrap.className = "slide-canvas-table-wrap";
        const table = document.createElement("table");
        table.className = "slide-canvas-table";

        const thead = document.createElement("thead");
        const hRow = document.createElement("tr");
        (slide.headers || []).forEach((hText, colIdx) => {
          const th = document.createElement("th");
          th.textContent = String(hText ?? "");
          makeInlineEditable(th, (val) => {
            slide.headers[colIdx] = val;
          }, { editable, syncInspector: true });
          hRow.appendChild(th);
        });
        thead.appendChild(hRow);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        (slide.rows || []).forEach((rVals, rIdx) => {
          const trEl = document.createElement("tr");
          (slide.headers || []).forEach((_, cIdx) => {
            const td = document.createElement("td");
            td.textContent = String((rVals && rVals[cIdx]) ?? "");
            makeInlineEditable(td, (val) => {
              slide.rows[rIdx][cIdx] = val;
            }, { editable, syncInspector: true });
            trEl.appendChild(td);
          });
          tbody.appendChild(trEl);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        setupLayoutSlot(wrap, "table", slide, targetCanvas, body, editable, [table], wrap, false);
      } else if (slide.type === "chart") {
        const chartBox = renderChartSvgPreview(slide, themeDef);
        setupLayoutSlot(chartBox, "chart", slide, targetCanvas, body, editable, [chartBox], chartBox, false);
      }

      targetCanvas.appendChild(body);
    }

    const footer = document.createElement("div");
    footer.className = "slide-canvas-footer";
    footer.textContent = `${idxNum} / ${total}`;
    targetCanvas.appendChild(footer);

    renderFreeElementsOverlay(targetCanvas, slide, themeDef, editable);
  }

  function renderSlidePreview() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide || !el.previewCanvas) return;
    if (el.previewCounter) {
      el.previewCounter.textContent = `${state.activeSlideIndex + 1} / ${deck.slides.length}`;
    }
    renderSlideCanvasInto(el.previewCanvas, slide, deck, state.activeSlideIndex, { editable: true });
    const noteText = slide.notes ?? slide.speaker_notes ?? "";
    if (el.notesInput) {
      el.notesInput.value = noteText;
    }
    if (el.inspNotesInput) {
      el.inspNotesInput.value = noteText;
    }
    applyCanvasViewOptions();
    syncLayoutActionsUI();
    syncElementFormatBar();
    syncUndoRedoButtons();
  }

  function renderBulletsInspectorSection(parent, headingText, addBtnLabel, itemsArr) {
    const grp = document.createElement("div");
    grp.className = "slides-field-group";

    const head = document.createElement("div");
    head.className = "slides-field-head";
    const lbl = document.createElement("span");
    lbl.className = "slides-field-label";
    lbl.textContent = headingText;
    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "slides-mini-btn";
    addBtn.textContent = addBtnLabel;
    addBtn.addEventListener("click", () => {
      itemsArr.push("");
      scheduleAutosave();
      renderSlidePreview();
      refreshActiveThumbPreview();
      renderInspector();
    });
    head.appendChild(lbl);
    head.appendChild(addBtn);
    grp.appendChild(head);

    const list = document.createElement("div");
    list.className = "slides-repeater-list";
    itemsArr.forEach((val, idx) => {
      const row = document.createElement("div");
      row.className = "slides-repeater-row";
      const inp = document.createElement("input");
      inp.type = "text";
      inp.className = "slides-text-input";
      inp.value = String(val ?? "");
      inp.placeholder = tr("slides.bullet_placeholder");
      inp.addEventListener("input", () => {
        itemsArr[idx] = inp.value;
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
      });
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "slides-icon-btn is-danger";
      delBtn.disabled = itemsArr.length <= 1;
      delBtn.title = tr("slides.remove_item");
      delBtn.appendChild(makeSvgIcon("delete"));
      delBtn.addEventListener("click", () => {
        if (itemsArr.length <= 1) return;
        itemsArr.splice(idx, 1);
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
        renderInspector();
      });
      row.appendChild(inp);
      row.appendChild(delBtn);
      list.appendChild(row);
    });
    grp.appendChild(list);
    parent.appendChild(grp);
  }

  function renderInspector() {
    const slide = getActiveSlide();
    if (!slide) return;

    el.layoutButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.slideLayout === slide.type);
    });
    syncLayoutActionsUI();

    if (!el.inspectorControls) return;
    el.inspectorControls.innerHTML = "";

    const hint = document.createElement("p");
    hint.className = "slides-empty-note";
    hint.textContent = tr(slide.type === "blank" ? "slides.blank_hint" : "slides.canvas_edit_hint");
    el.inspectorControls.appendChild(hint);

    if (slide.type === "title" || slide.type === "blank") {
      return;
    }

    if (slide.type === "section_header") {
      const grp = document.createElement("div");
      grp.className = "slides-field-group";
      const lbl = document.createElement("label");
      lbl.className = "slides-field-label";
      lbl.textContent = tr("slides.field_sec_num");
      const inp = document.createElement("input");
      inp.type = "text";
      inp.className = "slides-text-input";
      inp.value = slide.section_number || "01";
      inp.addEventListener("input", () => {
        pushHistoryDebounced();
        slide.section_number = inp.value;
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
      });
      grp.appendChild(lbl);
      grp.appendChild(inp);
      el.inspectorControls.appendChild(grp);
      return;
    }

    if (slide.type === "timeline") {
      const grp = document.createElement("div");
      grp.className = "slides-field-group";
      const head = document.createElement("div");
      head.className = "slides-field-head";
      const lbl = document.createElement("span");
      lbl.className = "slides-field-label";
      lbl.textContent = tr("slides.field_steps");
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "slides-mini-btn";
      addBtn.disabled = (slide.steps || []).length >= 5;
      addBtn.textContent = tr("slides.add_step");
      addBtn.addEventListener("click", () => {
        if ((slide.steps || []).length >= 5) return;
        pushHistory();
        slide.steps.push({ date: `Q${slide.steps.length + 1}`, title: "Milestone", note: "" });
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
        renderInspector();
      });
      head.appendChild(lbl);
      head.appendChild(addBtn);
      grp.appendChild(head);

      const list = document.createElement("div");
      list.className = "slides-repeater-list";
      (slide.steps || []).forEach((st, stIdx) => {
        const card = document.createElement("div");
        card.className = "slides-kpi-mini-card";
        const top = document.createElement("div");
        top.className = "slides-kpi-mini-top";

        const dateIn = document.createElement("input");
        dateIn.type = "text";
        dateIn.className = "slides-text-input";
        dateIn.value = st.date || "";
        dateIn.placeholder = tr("slides.step_date_placeholder");
        dateIn.addEventListener("input", () => {
          pushHistoryDebounced();
          st.date = dateIn.value;
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
        });

        const titleIn = document.createElement("input");
        titleIn.type = "text";
        titleIn.className = "slides-text-input";
        titleIn.value = st.title || "";
        titleIn.placeholder = tr("slides.step_title_placeholder");
        titleIn.addEventListener("input", () => {
          pushHistoryDebounced();
          st.title = titleIn.value;
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
        });

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "slides-icon-btn is-danger";
        delBtn.disabled = slide.steps.length <= 1;
        delBtn.title = tr("slides.remove_item");
        delBtn.appendChild(makeSvgIcon("delete"));
        delBtn.addEventListener("click", () => {
          if (slide.steps.length <= 1) return;
          pushHistory();
          slide.steps.splice(stIdx, 1);
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
          renderInspector();
        });

        top.appendChild(dateIn);
        top.appendChild(titleIn);
        top.appendChild(delBtn);
        card.appendChild(top);

        const noteIn = document.createElement("input");
        noteIn.type = "text";
        noteIn.className = "slides-text-input";
        noteIn.value = st.note || "";
        noteIn.placeholder = tr("slides.step_note_placeholder");
        noteIn.addEventListener("input", () => {
          pushHistoryDebounced();
          st.note = noteIn.value;
          scheduleAutosave();
          renderSlidePreview();
        });
        card.appendChild(noteIn);
        list.appendChild(card);
      });
      grp.appendChild(list);
      el.inspectorControls.appendChild(grp);
      return;
    }

    if (slide.type === "quote") {
      const grp = document.createElement("div");
      grp.className = "slides-field-group";

      [
        ["slides.field_quote", "quote", true],
        ["slides.field_author", "author", false],
        ["slides.field_role", "role", false],
      ].forEach(([labelKey, prop, isArea]) => {
        const lbl = document.createElement("label");
        lbl.className = "slides-field-label";
        lbl.textContent = tr(labelKey);
        const inp = isArea ? document.createElement("textarea") : document.createElement("input");
        if (isArea) {
          inp.className = "slides-textarea";
          inp.rows = 3;
        } else {
          inp.type = "text";
          inp.className = "slides-text-input";
        }
        inp.value = slide[prop] || "";
        inp.addEventListener("input", () => {
          pushHistoryDebounced();
          slide[prop] = inp.value;
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
        });
        grp.appendChild(lbl);
        grp.appendChild(inp);
      });
      el.inspectorControls.appendChild(grp);
      return;
    }

    if (slide.type === "bullets") {
      renderBulletsInspectorSection(
        el.inspectorControls,
        tr("slides.field_bullets"),
        tr("slides.add_bullet"),
        slide.bullets
      );
      return;
    }

    if (slide.type === "two_columns") {
      renderBulletsInspectorSection(
        el.inspectorControls,
        slide.left_title || tr("slides.field_left_col"),
        tr("slides.add_left_bullet"),
        slide.left_items
      );
      renderBulletsInspectorSection(
        el.inspectorControls,
        slide.right_title || tr("slides.field_right_col"),
        tr("slides.add_right_bullet"),
        slide.right_items
      );
      return;
    }

    if (slide.type === "kpi") {
      const grp = document.createElement("div");
      grp.className = "slides-field-group";
      const head = document.createElement("div");
      head.className = "slides-field-head";
      const lbl = document.createElement("span");
      lbl.className = "slides-field-label";
      lbl.textContent = tr("slides.field_kpi_cards");
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "slides-mini-btn";
      addBtn.disabled = slide.items.length >= 4;
      addBtn.textContent = tr("slides.add_kpi");
      addBtn.addEventListener("click", () => {
        if (slide.items.length >= 4) return;
        slide.items.push({ value: "0", label: "KPI", note: "" });
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
        renderInspector();
      });
      head.appendChild(lbl);
      head.appendChild(addBtn);
      grp.appendChild(head);

      const list = document.createElement("div");
      list.className = "slides-repeater-list";
      slide.items.forEach((kpi, kIdx) => {
        const card = document.createElement("div");
        card.className = "slides-kpi-mini-card";
        const top = document.createElement("div");
        top.className = "slides-kpi-mini-top";

        const valIn = document.createElement("input");
        valIn.type = "text";
        valIn.className = "slides-text-input";
        valIn.value = kpi.value || "";
        valIn.placeholder = tr("slides.kpi_value_placeholder");
        valIn.addEventListener("input", () => {
          kpi.value = valIn.value;
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
        });

        const lblIn = document.createElement("input");
        lblIn.type = "text";
        lblIn.className = "slides-text-input";
        lblIn.value = kpi.label || "";
        lblIn.placeholder = tr("slides.kpi_label_placeholder");
        lblIn.addEventListener("input", () => {
          kpi.label = lblIn.value;
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
        });

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "slides-icon-btn is-danger";
        delBtn.disabled = slide.items.length <= 1;
        delBtn.title = tr("slides.remove_item");
        delBtn.appendChild(makeSvgIcon("delete"));
        delBtn.addEventListener("click", () => {
          if (slide.items.length <= 1) return;
          slide.items.splice(kIdx, 1);
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
          renderInspector();
        });

        top.appendChild(valIn);
        top.appendChild(lblIn);
        top.appendChild(delBtn);
        card.appendChild(top);

        const noteIn = document.createElement("input");
        noteIn.type = "text";
        noteIn.className = "slides-text-input";
        noteIn.value = kpi.note || "";
        noteIn.placeholder = tr("slides.kpi_note_placeholder");
        noteIn.addEventListener("input", () => {
          kpi.note = noteIn.value;
          scheduleAutosave();
          renderSlidePreview();
        });
        card.appendChild(noteIn);
        list.appendChild(card);
      });
      grp.appendChild(list);
      el.inspectorControls.appendChild(grp);
      return;
    }

    if (slide.type === "table") {
      const grp = document.createElement("div");
      grp.className = "slides-field-group";
      const head = document.createElement("div");
      head.className = "slides-field-head";
      const lbl = document.createElement("span");
      lbl.className = "slides-field-label";
      lbl.textContent = tr("slides.field_table");
      const btns = document.createElement("div");
      btns.className = "slides-add-row";

      const addRowBtn = document.createElement("button");
      addRowBtn.type = "button";
      addRowBtn.className = "slides-mini-btn";
      addRowBtn.textContent = tr("slides.add_row");
      addRowBtn.addEventListener("click", () => {
        slide.rows.push(slide.headers.map(() => ""));
        scheduleAutosave();
        renderSlidePreview();
        renderInspector();
      });

      const addColBtn = document.createElement("button");
      addColBtn.type = "button";
      addColBtn.className = "slides-mini-btn";
      addColBtn.textContent = tr("slides.add_col");
      addColBtn.addEventListener("click", () => {
        slide.headers.push(`Col ${slide.headers.length + 1}`);
        slide.rows.forEach((r) => r.push(""));
        scheduleAutosave();
        renderSlidePreview();
        renderInspector();
      });

      btns.appendChild(addRowBtn);
      btns.appendChild(addColBtn);
      head.appendChild(lbl);
      head.appendChild(btns);
      grp.appendChild(head);

      const scroll = document.createElement("div");
      scroll.className = "slides-table-editor-scroll";
      const tbl = document.createElement("table");
      tbl.className = "slides-editor-table";

      const thead = document.createElement("thead");
      const hRow = document.createElement("tr");
      slide.headers.forEach((hText, cIdx) => {
        const th = document.createElement("th");
        const wrap = document.createElement("div");
        wrap.className = "slides-repeater-row";
        const inp = document.createElement("input");
        inp.type = "text";
        inp.className = "slides-cell-input is-header";
        inp.value = String(hText ?? "");
        inp.addEventListener("input", () => {
          slide.headers[cIdx] = inp.value;
          scheduleAutosave();
          renderSlidePreview();
        });
        const delCol = document.createElement("button");
        delCol.type = "button";
        delCol.className = "slides-icon-btn is-danger";
        delCol.disabled = slide.headers.length <= 2;
        delCol.appendChild(makeSvgIcon("delete"));
        delCol.addEventListener("click", () => {
          if (slide.headers.length <= 2) return;
          slide.headers.splice(cIdx, 1);
          slide.rows.forEach((r) => r.splice(cIdx, 1));
          scheduleAutosave();
          renderSlidePreview();
          renderInspector();
        });
        wrap.appendChild(inp);
        wrap.appendChild(delCol);
        th.appendChild(wrap);
        hRow.appendChild(th);
      });
      hRow.appendChild(document.createElement("th"));
      thead.appendChild(hRow);
      tbl.appendChild(thead);

      const tbody = document.createElement("tbody");
      slide.rows.forEach((rVals, rIdx) => {
        const trEl = document.createElement("tr");
        slide.headers.forEach((_, cIdx) => {
          const td = document.createElement("td");
          const inp = document.createElement("input");
          inp.type = "text";
          inp.className = "slides-cell-input";
          inp.value = String((rVals && rVals[cIdx]) ?? "");
          inp.addEventListener("input", () => {
            slide.rows[rIdx][cIdx] = inp.value;
            scheduleAutosave();
            renderSlidePreview();
          });
          td.appendChild(inp);
          trEl.appendChild(td);
        });
        const actTd = document.createElement("td");
        const delRow = document.createElement("button");
        delRow.type = "button";
        delRow.className = "slides-icon-btn is-danger";
        delRow.disabled = slide.rows.length <= 1;
        delRow.appendChild(makeSvgIcon("delete"));
        delRow.addEventListener("click", () => {
          if (slide.rows.length <= 1) return;
          slide.rows.splice(rIdx, 1);
          scheduleAutosave();
          renderSlidePreview();
          renderInspector();
        });
        actTd.appendChild(delRow);
        trEl.appendChild(actTd);
        tbody.appendChild(trEl);
      });
      tbl.appendChild(tbody);
      scroll.appendChild(tbl);
      grp.appendChild(scroll);
      el.inspectorControls.appendChild(grp);
      return;
    }

    if (slide.type === "chart") {
      const ctGrp = document.createElement("div");
      ctGrp.className = "slides-field-group";
      const ctLbl = document.createElement("label");
      ctLbl.className = "slides-field-label";
      ctLbl.textContent = tr("slides.field_chart_type");
      const ctSelect = document.createElement("select");
      ctSelect.className = "slides-select";
      ["column", "bar", "line", "pie", "doughnut", "area"].forEach((ctKey) => {
        const opt = document.createElement("option");
        opt.value = ctKey;
        opt.textContent = tr(`slides.chart_${ctKey}`);
        if ((slide.chart_type || "column") === ctKey) opt.selected = true;
        ctSelect.appendChild(opt);
      });
      ctSelect.addEventListener("change", () => {
        slide.chart_type = ctSelect.value;
        scheduleAutosave();
        renderSlidePreview();
      });
      ctGrp.appendChild(ctLbl);
      ctGrp.appendChild(ctSelect);
      el.inspectorControls.appendChild(ctGrp);

      const grp = document.createElement("div");
      grp.className = "slides-field-group";
      const head = document.createElement("div");
      head.className = "slides-field-head";
      const lbl = document.createElement("span");
      lbl.className = "slides-field-label";
      lbl.textContent = tr("slides.field_chart_data");
      const btns = document.createElement("div");
      btns.className = "slides-add-row";

      const addCatBtn = document.createElement("button");
      addCatBtn.type = "button";
      addCatBtn.className = "slides-mini-btn";
      addCatBtn.textContent = tr("slides.add_category");
      addCatBtn.addEventListener("click", () => {
        slide.categories.push(`${tr("slides.category_prefix")} ${slide.categories.length + 1}`);
        slide.series.forEach((s) => s.values.push(0));
        scheduleAutosave();
        renderSlidePreview();
        refreshActiveThumbPreview();
        renderInspector();
      });

      const addSerBtn = document.createElement("button");
      addSerBtn.type = "button";
      addSerBtn.className = "slides-mini-btn";
      addSerBtn.textContent = tr("slides.add_series");
      addSerBtn.addEventListener("click", () => {
        slide.series.push({
          name: `${tr("slides.series_prefix")} ${slide.series.length + 1}`,
          color: "",
          values: slide.categories.map(() => 10),
        });
        scheduleAutosave();
        renderSlidePreview();
        renderInspector();
      });

      btns.appendChild(addCatBtn);
      btns.appendChild(addSerBtn);
      head.appendChild(lbl);
      head.appendChild(btns);
      grp.appendChild(head);

      const scroll = document.createElement("div");
      scroll.className = "slides-table-editor-scroll";
      const tbl = document.createElement("table");
      tbl.className = "slides-editor-table";

      const thead = document.createElement("thead");
      const hRow = document.createElement("tr");
      const catTh = document.createElement("th");
      const catLbl = document.createElement("div");
      catLbl.className = "slides-cell-input is-header";
      catLbl.textContent = tr("slides.category_col_label");
      catTh.appendChild(catLbl);
      hRow.appendChild(catTh);

      slide.series.forEach((s, sIdx) => {
        const th = document.createElement("th");
        const wrap = document.createElement("div");
        wrap.className = "slides-repeater-row";
        const inp = document.createElement("input");
        inp.type = "text";
        inp.className = "slides-cell-input is-header";
        inp.value = s.name || "";
        inp.addEventListener("input", () => {
          s.name = inp.value;
          scheduleAutosave();
          renderSlidePreview();
        });
        const delSer = document.createElement("button");
        delSer.type = "button";
        delSer.className = "slides-icon-btn is-danger";
        delSer.disabled = slide.series.length <= 1;
        delSer.appendChild(makeSvgIcon("delete"));
        delSer.addEventListener("click", () => {
          if (slide.series.length <= 1) return;
          slide.series.splice(sIdx, 1);
          scheduleAutosave();
          renderSlidePreview();
          renderInspector();
        });
        wrap.appendChild(inp);
        wrap.appendChild(delSer);
        th.appendChild(wrap);
        hRow.appendChild(th);
      });
      hRow.appendChild(document.createElement("th"));
      thead.appendChild(hRow);
      tbl.appendChild(thead);

      const tbody = document.createElement("tbody");
      slide.categories.forEach((catVal, cIdx) => {
        const trEl = document.createElement("tr");
        const catTd = document.createElement("td");
        const catIn = document.createElement("input");
        catIn.type = "text";
        catIn.className = "slides-cell-input";
        catIn.value = String(catVal ?? "");
        catIn.addEventListener("input", () => {
          slide.categories[cIdx] = catIn.value;
          scheduleAutosave();
          renderSlidePreview();
        });
        catTd.appendChild(catIn);
        trEl.appendChild(catTd);

        slide.series.forEach((s) => {
          const td = document.createElement("td");
          const valIn = document.createElement("input");
          valIn.type = "number";
          valIn.step = "any";
          valIn.className = "slides-cell-input";
          valIn.value = String(s.values[cIdx] ?? 0);
          valIn.addEventListener("input", () => {
            const num = Number(valIn.value);
            s.values[cIdx] = Number.isFinite(num) ? num : 0;
            scheduleAutosave();
            renderSlidePreview();
            refreshActiveThumbPreview();
          });
          td.appendChild(valIn);
          trEl.appendChild(td);
        });

        const actTd = document.createElement("td");
        const delCat = document.createElement("button");
        delCat.type = "button";
        delCat.className = "slides-icon-btn is-danger";
        delCat.disabled = slide.categories.length <= 1;
        delCat.appendChild(makeSvgIcon("delete"));
        delCat.addEventListener("click", () => {
          if (slide.categories.length <= 1) return;
          slide.categories.splice(cIdx, 1);
          slide.series.forEach((s) => s.values.splice(cIdx, 1));
          scheduleAutosave();
          renderSlidePreview();
          refreshActiveThumbPreview();
          renderInspector();
        });
        actTd.appendChild(delCat);
        trEl.appendChild(actTd);
        tbody.appendChild(trEl);
      });
      tbl.appendChild(tbody);
      scroll.appendChild(tbl);
      grp.appendChild(scroll);
      el.inspectorControls.appendChild(grp);
    }
  }

  function syncSlideViewUI() {
    renderSlidesList();
    renderSlidePreview();
    renderInspector();
  }

  function syncDeckUI() {
    const deck = getActiveProject();
    if (deck && el.deckTitleInput) {
      el.deckTitleInput.value = deck.title || "";
    }
    renderProjectsList();
    renderThemeSwatches();
    syncSlideViewUI();
    setSaveStatus("slides.project_saved");
  }

  function insertSlidesIntoDeck(newSlides) {
    const deck = getActiveProject();
    if (!deck || !Array.isArray(newSlides) || newSlides.length === 0) return;
    pushHistory();
    const insertAt = Math.min(deck.slides.length, state.activeSlideIndex + 1);
    deck.slides.splice(insertAt, 0, ...newSlides);
    state.activeSlideIndex = insertAt;
    setSelectedBoxKeys([]);
    scheduleAutosave();
    renderThemeSwatches();
    syncSlideViewUI();
    showToast(tr("slides.transfer_added"));
  }

  function clearPendingTransferStorage() {
    state.pendingTransfer = null;
    if (el.transferBanner) {
      el.transferBanner.classList.add("hidden");
    }
    if (el.transferImageBtn) {
      el.transferImageBtn.classList.add("hidden");
    }
    const scopedKey = getScopedStorageKey(TRANSFER_SLIDE_KEY);
    [localStorage, sessionStorage].forEach((store) => {
      try {
        store.removeItem(scopedKey);
        if (state.userScopeKey === "guest") store.removeItem(TRANSFER_SLIDE_KEY);
      } catch {
        // Ignore
      }
    });
  }

  function checkPendingTransfer() {
    const scopedKey = getScopedStorageKey(TRANSFER_SLIDE_KEY);
    let raw = "";
    try {
      raw =
        sessionStorage.getItem(scopedKey) ||
        localStorage.getItem(scopedKey) ||
        (state.userScopeKey === "guest"
          ? sessionStorage.getItem(TRANSFER_SLIDE_KEY) || localStorage.getItem(TRANSFER_SLIDE_KEY)
          : "") ||
        "";
    } catch {
      raw = "";
    }
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw);
      const hasTableData = parsed && Array.isArray(parsed.headers) && Array.isArray(parsed.rows);
      const hasImage = Boolean(parsed && parsed.imageDataUrl);
      if (!hasTableData && !hasImage) {
        clearPendingTransferStorage();
        return;
      }
      state.pendingTransfer = parsed;
      if (el.transferTitleEl) {
        el.transferTitleEl.textContent = tr("slides.transfer_banner_title", {
          title: parsed.title || tr("slides.studio_title"),
        });
      }
      if (el.transferSubEl) {
        el.transferSubEl.textContent = hasImage
          ? tr("slides.transfer_image_only_sub")
          : tr("slides.transfer_banner_sub");
      }
      if (el.transferImageBtn) {
        el.transferImageBtn.classList.toggle("hidden", !hasImage);
      }
      if (el.transferChartBtn) {
        el.transferChartBtn.classList.toggle("hidden", hasImage && parsed.transferMode === "chart_image" && !hasTableData);
      }
      if (el.transferTableBtn) {
        el.transferTableBtn.classList.toggle("hidden", !hasTableData);
      }
      if (el.transferBothBtn) {
        el.transferBothBtn.classList.toggle("hidden", !hasTableData);
      }
      if (el.transferBanner) {
        el.transferBanner.classList.remove("hidden");
      }
    } catch {
      clearPendingTransferStorage();
    }
  }

  function applyTransferPayload(payload, mode) {
    if (!payload) return;
    const toInsert = [];
    if (mode === "image" && payload.imageDataUrl) {
      toInsert.push(convertImagePayloadToSlide(payload));
    }
    if (mode === "chart" || mode === "both") {
      toInsert.push(convertTablePayloadToChartSlide(payload));
    }
    if (mode === "table" || mode === "both") {
      toInsert.push(convertTablePayloadToTableSlide(payload));
    }
    insertSlidesIntoDeck(toInsert);
  }

  function openChartImportModal() {
    if (!el.importModal || !el.importList) return;
    let projects = [];
    try {
      const raw = localStorage.getItem(getScopedStorageKey(CHARTS_PROJECTS_KEY));
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) projects = parsed;
      }
    } catch {
      projects = [];
    }

    el.importList.innerHTML = "";
    if (projects.length === 0) {
      const empty = document.createElement("p");
      empty.className = "slides-empty-note";
      empty.textContent = tr("slides.import_empty");
      el.importList.appendChild(empty);
    } else {
      projects.forEach((proj) => {
        const tbl = proj && proj.table ? proj.table : {};
        const headers = Array.isArray(tbl.headers) ? tbl.headers : [];
        const rows = Array.isArray(tbl.rows) ? tbl.rows : [];
        const rawType = (proj.settings && proj.settings.chartType) || "bar";
        let mappedType = "column";
        if (rawType === "barh") mappedType = "bar";
        else if (rawType === "line") mappedType = "line";
        else if (rawType === "area") mappedType = "area";
        else if (rawType === "pie") mappedType = "pie";
        else if (rawType === "donut") mappedType = "doughnut";

        const payload = {
          title: (proj.settings && proj.settings.title) || proj.name || "Chart",
          chartType: mappedType,
          headers,
          rows,
          seriesColors: (proj.settings && proj.settings.seriesColors) || [],
          imageDataUrl: String((proj && (proj.previewDataUrl || proj.imageDataUrl)) || ""),
        };

        const item = document.createElement("div");
        item.className = "slides-import-item";

        const meta = document.createElement("div");
        meta.className = "slides-import-meta";
        const nameEl = document.createElement("span");
        nameEl.className = "slides-import-name";
        nameEl.textContent = proj.name || payload.title;
        const descEl = document.createElement("span");
        descEl.className = "slides-import-desc";
        descEl.textContent = `${payload.title} (${rows.length}×${headers.length})`;
        meta.appendChild(nameEl);
        meta.appendChild(descEl);

        const actions = document.createElement("div");
        actions.className = "slides-import-actions";

        const btnDefs = [
          ["slides.import_as_chart", "chart", "slides-mini-btn"],
          ["slides.import_as_table", "table", "slides-mini-btn"],
          ["slides.import_as_both", "both", "slides-primary-btn"],
        ];
        if (payload.imageDataUrl) {
          btnDefs.unshift(["slides.import_as_png", "image", "slides-mini-btn"]);
        }

        btnDefs.forEach(([labelKey, mode, cls]) => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = cls;
          b.textContent = tr(labelKey);
          b.addEventListener("click", () => {
            applyTransferPayload(payload, mode);
            closeChartImportModal();
          });
          actions.appendChild(b);
        });

        item.appendChild(meta);
        item.appendChild(actions);
        el.importList.appendChild(item);
      });
    }
    el.importModal.classList.remove("hidden");
  }

  function closeChartImportModal() {
    if (el.importModal) {
      el.importModal.classList.add("hidden");
    }
  }

  function openAiModal() {
    if (el.aiModal) {
      el.aiModal.classList.remove("hidden");
      syncAiTogglesUI();
      if (el.aiTopicInput) {
        setTimeout(() => el.aiTopicInput.focus(), 20);
      }
    }
  }

  function closeAiModal() {
    if (state.aiBusy) {
      abortSlidesDeckAi();
    }
    if (el.aiModal) {
      el.aiModal.classList.add("hidden");
    }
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
      shortKey: "slides.ai_model_flash_short",
      fullName: "Ilkor AI 1.5 Flash",
      tierKey: "slides.ai_model_tier_fast",
      tierClass: "tier-fast",
      descKey: "model.desc_flash",
    },
    {
      id: "ilkor-pro",
      shortKey: "slides.ai_model_pro_short",
      fullName: "Ilkor AI 1.0 Pro",
      tierKey: "slides.ai_model_tier_pro",
      tierClass: "tier-pro",
      descKey: "model.desc_pro",
    },
  ];
  const SLIDE_COUNT_OPTIONS = [4, 6, 8, 10, 12];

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

  function isFlashLiteModel(modelId) {
    return /flash-lite/i.test(String(modelId || ""));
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

  function positionStudioPopover(triggerEl, popoverEl) {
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

  function syncModelPickerTrigger(selectEl, labelEl, tierEl) {
    if (!selectEl) return;
    const entry = getCatalogModelEntry(selectEl.value);
    if (labelEl) {
      labelEl.textContent = tr(entry.shortKey);
    }
    if (tierEl) {
      tierEl.textContent = tr(entry.tierKey);
      tierEl.className = `studio-model-tier-badge ${entry.tierClass}`;
    }
  }

  function renderModelPopover(popoverEl, selectEl, triggerEl, labelEl, tierEl) {
    if (!popoverEl || !selectEl) return;
    popoverEl.innerHTML = "";
    const header = document.createElement("div");
    header.className = "studio-popover-header";
    header.textContent = tr("slides.ai_model_popover_title");
    popoverEl.appendChild(header);

    const activeId = selectEl.value || "ilkor-flash";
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
        selectEl.value = entry.id;
        syncModelPickerTrigger(selectEl, labelEl, tierEl);
        syncAiTogglesUI();
        closeAllStudioPopovers();
      });

      popoverEl.appendChild(btn);
    });
  }

  function syncSlideCountTrigger() {
    if (!el.aiCountSelect || !el.aiCountLabel) return;
    const count = Number(el.aiCountSelect.value) || 6;
    el.aiCountLabel.textContent = tr("slides.ai_count_option", { count });
  }

  function renderSlideCountPopover() {
    if (!el.aiCountPopover || !el.aiCountSelect) return;
    el.aiCountPopover.innerHTML = "";
    const header = document.createElement("div");
    header.className = "studio-popover-header";
    header.textContent = tr("slides.ai_count_popover_title");
    el.aiCountPopover.appendChild(header);

    const activeCount = Number(el.aiCountSelect.value) || 6;
    SLIDE_COUNT_OPTIONS.forEach((n) => {
      const isActive = n === activeCount;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `studio-count-option${isActive ? " is-active" : ""}`;
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", String(isActive));

      const span = document.createElement("span");
      span.textContent = tr("slides.ai_count_option", { count: n });
      btn.appendChild(span);

      if (isActive) {
        btn.appendChild(createCheckIconSvg("studio-count-check"));
      }

      btn.addEventListener("click", () => {
        el.aiCountSelect.value = String(n);
        syncSlideCountTrigger();
        closeAllStudioPopovers();
      });

      el.aiCountPopover.appendChild(btn);
    });
  }

  function closeAllStudioPopovers() {
    const pairs = [
      [el.aiModelTrigger, el.aiModelPopover],
      [el.improveModelTrigger, el.improveModelPopover],
      [el.aiCountTrigger, el.aiCountPopover],
      [el.aiThinkingDepthBtn, el.aiThinkingDepthPopover],
      [el.improveThinkingDepthBtn, el.improveThinkingDepthPopover],
    ];
    pairs.forEach(([trigger, popover]) => {
      if (popover) popover.classList.add("hidden");
      if (trigger) {
        trigger.classList.remove("is-open");
        trigger.setAttribute("aria-expanded", "false");
      }
    });
  }

  function toggleStudioPopover(triggerEl, popoverEl, renderFn) {
    if (!triggerEl || !popoverEl) return;
    const isHidden = popoverEl.classList.contains("hidden");
    closeAllStudioPopovers();
    if (!isHidden) return;
    if (typeof renderFn === "function") renderFn();
    triggerEl.classList.add("is-open");
    triggerEl.setAttribute("aria-expanded", "true");
    positionStudioPopover(triggerEl, popoverEl);
  }

  function syncAllStudioPickers() {
    syncModelPickerTrigger(el.aiModelSelect, el.aiModelLabel, el.aiModelTier);
    syncModelPickerTrigger(el.improveModelSelect, el.improveModelLabel, el.improveModelTier);
    syncSlideCountTrigger();
    syncSlidesThinkingDepthControls();
  }

  async function fetchStudioModels() {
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
      syncAllStudioPickers();
    } catch {
      // Ignore network errors for guest/offline state
    }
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

  function resolveEffectiveSlidesThinkFlag(selectedModel) {
    if (isFlashLiteModel(selectedModel)) return false;
    const depthActive = normalizeThinkingLevel(state.aiThinkingLevel) !== "auto";
    if (state.aiThinkExplicit === false) return false;
    if (state.aiThinkExplicit === true) return true;
    if (selectedModel === "ilkor-pro") return true;
    return depthActive;
  }

  function abortSlidesDeckAi() {
    if (state.aiDeckAbortController) {
      try {
        state.aiDeckAbortController.abort();
      } catch {
        // Ignore abort error
      }
      state.aiDeckAbortController = null;
    }
  }

  function abortSlidesImproveAi() {
    if (state.aiImproveAbortController) {
      try {
        state.aiImproveAbortController.abort();
      } catch {
        // Ignore abort error
      }
      state.aiImproveAbortController = null;
    }
  }

  function syncThinkButtonUI(btnEl, selectedModel) {
    if (!btnEl) return;
    const locked = isFlashLiteModel(selectedModel);
    const activeThink = resolveEffectiveSlidesThinkFlag(selectedModel);
    if (locked) {
      btnEl.disabled = true;
      btnEl.classList.add("is-disabled");
      btnEl.classList.remove("active");
      btnEl.setAttribute("aria-pressed", "false");
      btnEl.title = tr("think.flash_lite_disabled");
    } else {
      btnEl.disabled = false;
      btnEl.classList.remove("is-disabled");
      btnEl.classList.toggle("active", Boolean(activeThink));
      btnEl.setAttribute("aria-pressed", String(Boolean(activeThink)));
      btnEl.title = tr("slides.ai_think_title");
    }
  }

  function syncThinkingDepthBtnUI(btnEl, labelEl, selectedModel) {
    if (!btnEl) return;
    const level = normalizeThinkingLevel(state.aiThinkingLevel);
    const locked = isFlashLiteModel(selectedModel);
    const isDepthActive = !locked && level !== "auto";
    const labelText = tr(`thinking_depth.label_${level}`);
    if (labelEl) {
      labelEl.textContent = labelText;
    }
    btnEl.disabled = locked;
    btnEl.classList.toggle("is-disabled", locked);
    btnEl.classList.toggle("active", isDepthActive);
    btnEl.setAttribute("aria-pressed", String(isDepthActive));
    btnEl.title = locked
      ? tr("think.flash_lite_disabled")
      : isDepthActive
        ? labelText
        : tr("thinking_depth.btn_title_auto");
  }

  function syncSlidesThinkingDepthControls() {
    const level = normalizeThinkingLevel(state.aiThinkingLevel);
    state.aiThinkingLevel = level;
    const modalModel = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
    const improveModel = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
    syncThinkingDepthBtnUI(el.aiThinkingDepthBtn, el.aiThinkingDepthLabel, modalModel);
    syncThinkingDepthBtnUI(el.improveThinkingDepthBtn, el.improveThinkingDepthLabel, improveModel);
  }

  function selectSlidesThinkingLevel(level, modelSelectEl) {
    const nextLevel = normalizeThinkingLevel(level);
    state.aiThinkingLevel = nextLevel;
    const selectedModel = modelSelectEl ? modelSelectEl.value : "ilkor-flash";
    if (!isFlashLiteModel(selectedModel) && (nextLevel === "low" || nextLevel === "medium" || nextLevel === "high")) {
      if (state.aiThinkExplicit === false) {
        state.aiThinkExplicit = null;
      }
    }
    saveAiTogglePrefs();
    syncAiTogglesUI();
    closeAllStudioPopovers();
  }

  function renderThinkingDepthPopover(popoverEl, modelSelectEl) {
    if (!popoverEl) return;
    const activeLevel = normalizeThinkingLevel(state.aiThinkingLevel);
    popoverEl.innerHTML = "";

    const header = document.createElement("div");
    header.className = "thinking-depth-popover-header";
    header.textContent = tr("thinking_depth.popover_header");
    popoverEl.appendChild(header);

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
        selectSlidesThinkingLevel(opt, modelSelectEl);
      });
      popoverEl.appendChild(btn);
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

  function syncAiTogglesUI() {
    [el.aiWebBtn, el.improveWebBtn].forEach((btn) => {
      if (!btn) return;
      btn.classList.toggle("active", Boolean(state.aiWebSearch));
      btn.setAttribute("aria-pressed", String(Boolean(state.aiWebSearch)));
    });
    const modalModel = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
    const improveModel = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
    const activeFocusModel =
      el.aiModal && !el.aiModal.classList.contains("hidden") ? modalModel : improveModel;
    state.aiThink = resolveEffectiveSlidesThinkFlag(activeFocusModel);
    syncThinkButtonUI(el.aiThinkBtn, modalModel);
    syncThinkButtonUI(el.improveThinkBtn, improveModel);
    syncSlidesThinkingDepthControls();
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

  function extractJsonFromAiReply(rawReply) {
    const cleaned = String(rawReply || "")
      .replace(/<(?:think|thinking|thought)>[\s\S]*?<\/(?:think|thinking|thought)>/gi, "")
      .replace(/<(?:think|thinking|thought)>[\s\S]*$/gi, "")
      .trim();
    if (!cleaned) return null;

    const fenced = /```(?:json)?\s*\r?\n([\s\S]*?)```/i.exec(cleaned);
    const candidate = fenced && fenced[1] ? fenced[1].trim() : cleaned;
    try {
      return JSON.parse(candidate);
    } catch {
      const start = candidate.indexOf("{");
      const end = candidate.lastIndexOf("}");
      if (start !== -1 && end > start) {
        try {
          return JSON.parse(candidate.slice(start, end + 1));
        } catch {
          return null;
        }
      }
      return null;
    }
  }

  function setStatusText(elNode, text, kind = "") {
    if (!elNode) return;
    if (!text) {
      elNode.className = "slides-ai-status hidden";
      elNode.textContent = "";
      return;
    }
    elNode.className = `slides-ai-status${kind ? ` is-${kind}` : ""}`;
    elNode.textContent = text;
  }

  async function runChatJsonPrompt(model, promptText, options = {}) {
    const webSearch = Boolean(options.webSearch);
    const thinking = Boolean(options.enableThinking);
    const thinkingLevel = normalizeThinkingLevel(options.thinkingLevel || state.aiThinkingLevel);
    const searchQuery = options.searchQuery ? String(options.searchQuery) : undefined;
    const statusEl = options.statusEl || null;
    const thinkingBox = options.thinkingBox || null;
    const signal = options.signal || undefined;
    const isAutoMode = model === "auto";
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
    updateStudioThinkingBox(thinkingBox, thinkUiState);

    let streamReader = null;
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal,
        body: JSON.stringify({
          mode: isAutoMode ? "auto" : "manual",
          model: isAutoMode ? null : model,
          incognito: true,
          think: thinking,
          enable_thinking: thinking,
          thinking_level: thinkingLevel,
          web_search: webSearch,
          search_mode: webSearch ? "web" : "off",
          search_query: webSearch ? searchQuery : undefined,
          message: promptText,
        }),
      });

      if (response.status === 401) {
        throw new Error(tr("slides.ai_auth_required"));
      }
      if (!response.ok || !response.body) {
        let detail = "";
        try {
          const errBody = await response.json();
          detail = String((errBody && (errBody.detail || errBody.error)) || "");
        } catch {
          // Ignore parse error
        }
        if (response.status === 429) {
          throw new Error(detail && currentLang() === "ru" ? detail : tr("slides.ai_err_rate_limit"));
        }
        if (response.status === 403) {
          throw new Error(detail && currentLang() === "ru" ? detail : tr("slides.ai_err_forbidden"));
        }
        throw new Error(tr("slides.ai_error", { message: detail || response.status }));
      }

      const reader = response.body.getReader();
      streamReader = reader;
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let fullText = "";
      let streamErr = "";
      let sourcesCount = 0;

      const handleParsed = (parsed) => {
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
            updateStudioThinkingBox(thinkingBox, thinkUiState);
          }
        } else if (parsed.event === "token" && parsed.data) {
          const tokenStr = parsed.data.content ?? parsed.data.text ?? "";
          if (thinkUiState.isStreaming) {
            thinkUiState.isStreaming = false;
            updateStudioThinkingBox(thinkingBox, thinkUiState);
          }
          fullText += String(tokenStr);
        } else if (parsed.event === "done" && parsed.data) {
          thinkUiState.isStreaming = false;
          thinkUiState.completed = true;
          thinkUiState.truncated = Boolean(parsed.data.thinking_truncated);
          thinkUiState.interrupted = Boolean(parsed.data.thinking_interrupted);
          thinkUiState.doneReason = String(parsed.data.done_reason || "");
          if (Number.isFinite(parsed.data.total_duration_ms) && parsed.data.total_duration_ms >= 500) {
            thinkUiState.durationSec = Math.max(1, Math.round(parsed.data.total_duration_ms / 1000));
          }
          updateStudioThinkingBox(thinkingBox, thinkUiState);
        } else if (parsed.event === "sources") {
          const items = parsed.data && Array.isArray(parsed.data.items) ? parsed.data.items : [];
          sourcesCount = items.length;
          if (statusEl && webSearch) {
            setStatusText(
              statusEl,
              sourcesCount > 0
                ? tr("status.sources_found_generating", { count: sourcesCount })
                : tr("status.sources_empty")
            );
          }
        } else if (parsed.event === "status" && statusEl) {
          const stage = String((parsed.data && parsed.data.stage) || "").toLowerCase();
          if (stage === "rewriting") {
            setStatusText(statusEl, tr("status.rewriting"));
          } else if (stage === "searching") {
            const q = parsed.data && parsed.data.query ? String(parsed.data.query).trim().slice(0, 52) : "";
            setStatusText(statusEl, q ? tr("status.searching_query", { query: q }) : tr("status.searching"));
          } else if (stage === "reading") {
            setStatusText(statusEl, tr("status.reading"));
          } else if (stage === "generating" && thinking) {
            setStatusText(statusEl, tr("slides.ai_thinking"));
          }
        } else if (parsed.event === "error") {
          streamErr = String(parsed.data.message || "");
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split(/\r?\n\r?\n/);
        buffer = blocks.pop() || "";
        for (const blk of blocks) {
          if (!blk.trim()) continue;
          handleParsed(parseSseBlock(blk));
        }
      }
      if (buffer.trim()) {
        handleParsed(parseSseBlock(buffer));
      }
      if (streamErr) {
        throw new Error(tr("slides.ai_error", { message: streamErr }));
      }
      const data = extractJsonFromAiReply(fullText);
      if (!data || typeof data !== "object") {
        throw new Error(tr("slides.ai_parse_error"));
      }
      return { data, sourcesCount };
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
        updateStudioThinkingBox(thinkingBox, thinkUiState);
      }
      throw err;
    }
  }

  function buildDeckGenerationPrompt(topic, slideCount, webSearch) {
    const themeKeys = Object.keys(SLIDE_THEMES).join(", ");
    const lines = [
      "Generate a structured presentation deck strictly as valid JSON (no markdown commentary outside JSON).",
      `Target slide count: ${slideCount} slides.`,
      "Respond in the same language as the user's topic.",
      `Available theme IDs for deck.theme and optional per-slide slide.theme: ${themeKeys}.`,
      "Use strong design variety across slides: combine title, section_header, bullets, two_columns, kpi, timeline, quote, table, and chart.",
      "Optionally assign a contrasting per-slide \"theme\" on title or section_header slides (e.g. bold/dark divider slides with light/pastel content slides).",
      "Schema:",
      "{",
      '  "title": "Presentation Title",',
      '  "theme": "dark_pro",',
      '  "slides": [',
      '    {"type": "title", "theme": "royal_cobalt", "title": "...", "subtitle": "...", "speaker_notes": "..."},',
      '    {"type": "section_header", "theme": "obsidian_gold", "section_number": "01", "title": "...", "subtitle": "...", "speaker_notes": "..."},',
      '    {"type": "bullets", "title": "...", "bullets": ["...", "..."], "speaker_notes": "..."},',
      '    {"type": "two_columns", "title": "...", "left_title": "...", "left_items": ["..."], "right_title": "...", "right_items": ["..."], "speaker_notes": "..."},',
      '    {"type": "kpi", "title": "...", "items": [{"value": "+45%", "label": "...", "note": "..."}], "speaker_notes": "..."},',
      '    {"type": "timeline", "title": "...", "steps": [{"date": "Q1", "title": "...", "note": "..."}, {"date": "Q2", "title": "...", "note": "..."}, {"date": "Q3", "title": "...", "note": "..."}], "speaker_notes": "..."},',
      '    {"type": "quote", "title": "...", "quote": "...", "author": "...", "role": "...", "speaker_notes": "..."},',
      '    {"type": "table", "title": "...", "headers": ["Col1", "Col2", "Col3"], "rows": [["A", "10", "20"]], "speaker_notes": "..."},',
      '    {"type": "chart", "title": "...", "chart_type": "column|bar|line|pie|doughnut|area", "categories": ["C1", "C2"], "series": [{"name": "S1", "values": [10, 20]}], "speaker_notes": "..."}',
      "  ]",
      "}",
      "Include at least one chart or table slide when quantitative metrics apply.",
    ];
    if (webSearch) {
      lines.push(
        "WEB SEARCH ENABLED: Use verified current statistics, figures, and facts from <search_results> inside KPI cards, tables, timeline, and charts."
      );
    }
    lines.push(`Topic / Brief: ${topic}`);
    return lines.join("\n");
  }

  async function handleGenerateDeckSubmit(ev) {
    ev.preventDefault();
    if (state.aiBusy) return;
    const topic = el.aiTopicInput ? el.aiTopicInput.value.trim() : "";
    if (!topic) {
      setStatusText(el.aiStatusEl, tr("slides.ai_empty_topic"), "error");
      return;
    }
    const count = Number(el.aiCountSelect ? el.aiCountSelect.value : 6) || 6;
    const model = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
    const useWebSearch = Boolean(state.aiWebSearch);
    const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
    const useThinking = resolveEffectiveSlidesThinkFlag(model);

    const targetProjectId = state.activeProjectId;
    state.aiBusy = true;
    abortSlidesDeckAi();
    const deckController = new AbortController();
    state.aiDeckAbortController = deckController;
    if (el.aiGenBtn) el.aiGenBtn.disabled = true;
    setStatusText(
      el.aiStatusEl,
      useWebSearch
        ? tr("slides.ai_searching")
        : useThinking
          ? tr("slides.ai_thinking")
          : tr("slides.ai_generating")
    );

    try {
      const result = await runChatJsonPrompt(
        model,
        buildDeckGenerationPrompt(topic, count, useWebSearch),
        {
          webSearch: useWebSearch,
          enableThinking: useThinking,
          thinkingLevel,
          searchQuery: topic.slice(0, 400),
          statusEl: el.aiStatusEl,
          thinkingBox: el.aiThinkingBox,
          signal: deckController.signal,
        }
      );
      const jsonDeck = result.data;
      const slidesRaw = Array.isArray(jsonDeck.slides) ? jsonDeck.slides : [];
      if (slidesRaw.length === 0) {
        throw new Error(tr("slides.ai_parse_error"));
      }
      const deck = getActiveProject();
      if (!deck) return;
      if (state.activeProjectId !== targetProjectId) {
        // User switched projects while the AI was generating: don't overwrite another deck.
        setStatusText(el.aiStatusEl, "");
        return;
      }
      pushHistory();
      if (jsonDeck.title) deck.title = String(jsonDeck.title).trim();
      if (jsonDeck.theme && SLIDE_THEMES[String(jsonDeck.theme).trim()]) {
        deck.theme = String(jsonDeck.theme).trim();
      }
      deck.slides = slidesRaw.map(normalizeSlideSpec);
      state.activeSlideIndex = 0;
      setSelectedBoxKeys([]);
      scheduleAutosave();
      syncDeckUI();
      const doneMsg =
        useWebSearch && result.sourcesCount > 0
          ? tr("slides.ai_generated_web", {
              count: deck.slides.length,
              sources: result.sourcesCount,
            })
          : tr("slides.ai_generated", { count: deck.slides.length });
      setStatusText(el.aiStatusEl, doneMsg, "success");
      showToast(doneMsg);
      closeAiModal();
    } catch (err) {
      if (err && err.name === "AbortError") {
        setStatusText(el.aiStatusEl, "");
      } else {
        setStatusText(el.aiStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
      }
    } finally {
      if (state.aiDeckAbortController === deckController) {
        state.aiDeckAbortController = null;
      }
      state.aiBusy = false;
      if (el.aiGenBtn) el.aiGenBtn.disabled = false;
    }
  }

  async function runQuickAiAction(actionKey) {
    if (state.improveBusy) return;
    const slide = getActiveSlide();
    const deck = getActiveProject();
    if (!slide || !deck) return;
    const model = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
    const cleanAction = String(actionKey || "").trim();
    let instruction = "";
    if (cleanAction === "condense") {
      instruction =
        "Condense and sharpen the text of this slide into crisp, high-impact executive phrasing with at most 5 concise bullets (if bullets apply), preserving key facts and schema.";
    } else if (cleanAction === "kpi") {
      instruction =
        'Transform the slide facts and metrics into a KPI layout ("type": "kpi") with 3 or 4 concise KPI cards in "items": [{"value": "...", "label": "...", "note": "..."}], keeping a strong title.';
    } else if (cleanAction === "translate") {
      const langCode = el.aiQuickLang ? el.aiQuickLang.value : "en";
      const langLabel = langCode === "ru" ? "Russian" : langCode === "ka" ? "Georgian" : "English";
      instruction = `Translate ALL visible text fields on this slide (title, subtitle, bullets, left_title, right_title, left_items, right_items, headers, rows, quote, author, role, items, steps, speaker_notes, and elements[].text) accurately into ${langLabel}, preserving layout, numbers, and JSON structure.`;
    } else if (cleanAction === "notes") {
      instruction =
        'Generate rich, natural presenter speaker notes (3-5 crisp sentences with key talking points and smooth transitions) in BOTH "notes" and "speaker_notes" fields for this slide while keeping its visual layout and content intact.';
    } else {
      return;
    }

    const prompt = [
      "Apply this quick action to the single presentation slide and return ONLY valid JSON matching the exact slide schema.",
      `Current slide JSON: ${JSON.stringify(slide)}`,
      `Task: ${instruction}`,
    ].join("\n");

    const targetProjectId = state.activeProjectId;
    const targetSlideIndex = state.activeSlideIndex;
    state.improveBusy = true;
    abortSlidesImproveAi();
    const quickController = new AbortController();
    state.aiImproveAbortController = quickController;
    if (el.improveBtn) el.improveBtn.disabled = true;
    el.aiQuickBtns.forEach((b) => {
      b.disabled = true;
    });
    setStatusText(el.improveStatusEl, tr("slides.improving"));

    try {
      const result = await runChatJsonPrompt(model, prompt, {
        enableThinking: resolveEffectiveSlidesThinkFlag(model),
        thinkingLevel: normalizeThinkingLevel(state.aiThinkingLevel),
        statusEl: el.improveStatusEl,
        thinkingBox: el.improveThinkingBox,
        signal: quickController.signal,
      });
      const latestDeck = getActiveProject();
      if (!latestDeck) return;
      if (
        state.activeProjectId !== targetProjectId ||
        state.activeSlideIndex !== targetSlideIndex ||
        latestDeck.slides[targetSlideIndex] !== slide
      ) {
        setStatusText(el.improveStatusEl, "");
        return;
      }
      pushHistory();
      const preservedElements = Array.isArray(slide.elements) ? slide.elements : [];
      const improved = normalizeSlideSpec(result.data);
      if ((!improved.elements || improved.elements.length === 0) && preservedElements.length > 0) {
        improved.elements = preservedElements;
      }
      if (!improved.theme && slide.theme) improved.theme = slide.theme;
      if ((!improved.transition || improved.transition === "none") && slide.transition) {
        improved.transition = slide.transition;
      }
      latestDeck.slides[state.activeSlideIndex] = improved;
      scheduleAutosave();
      syncSlideViewUI();
      setStatusText(el.improveStatusEl, tr("slides.improved"), "success");
    } catch (err) {
      if (err && err.name === "AbortError") {
        setStatusText(el.improveStatusEl, "");
      } else {
        setStatusText(el.improveStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
      }
    } finally {
      if (state.aiImproveAbortController === quickController) {
        state.aiImproveAbortController = null;
      }
      state.improveBusy = false;
      if (el.improveBtn) el.improveBtn.disabled = false;
      el.aiQuickBtns.forEach((b) => {
        b.disabled = false;
      });
    }
  }

  async function handleImproveSlideSubmit(ev) {
    ev.preventDefault();
    if (state.improveBusy) return;
    const slide = getActiveSlide();
    if (!slide) return;
    const instruction = el.improvePromptInput ? el.improvePromptInput.value.trim() : "";
    if (!instruction) {
      setStatusText(el.improveStatusEl, tr("slides.improve_empty"), "error");
      return;
    }
    const model = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
    const useWebSearch = Boolean(state.aiWebSearch);
    const thinkingLevel = normalizeThinkingLevel(state.aiThinkingLevel);
    const useThinking = resolveEffectiveSlidesThinkFlag(model);
    const prompt = [
      "Improve this single presentation slide and return ONLY valid JSON matching the same schema.",
      `Current slide JSON: ${JSON.stringify(slide)}`,
      `Instruction: ${instruction}`,
    ].join("\n");

    const targetProjectId = state.activeProjectId;
    const targetSlideIndex = state.activeSlideIndex;
    state.improveBusy = true;
    abortSlidesImproveAi();
    const improveController = new AbortController();
    state.aiImproveAbortController = improveController;
    if (el.improveBtn) el.improveBtn.disabled = true;
    setStatusText(
      el.improveStatusEl,
      useWebSearch
        ? tr("slides.ai_searching")
        : useThinking
          ? tr("slides.ai_thinking")
          : tr("slides.improving")
    );

    try {
      const result = await runChatJsonPrompt(model, prompt, {
        webSearch: useWebSearch,
        enableThinking: useThinking,
        thinkingLevel,
        searchQuery: instruction,
        statusEl: el.improveStatusEl,
        thinkingBox: el.improveThinkingBox,
        signal: improveController.signal,
      });
      const deck = getActiveProject();
      if (!deck) return;
      if (
        state.activeProjectId !== targetProjectId ||
        state.activeSlideIndex !== targetSlideIndex ||
        deck.slides[targetSlideIndex] !== slide
      ) {
        setStatusText(el.improveStatusEl, "");
        return;
      }
      pushHistory();
      const preservedElements = Array.isArray(slide.elements) ? slide.elements : [];
      const improved = normalizeSlideSpec(result.data);
      if ((!improved.elements || improved.elements.length === 0) && preservedElements.length > 0) {
        improved.elements = preservedElements;
      }
      if (!improved.theme && slide.theme) improved.theme = slide.theme;
      if ((!improved.transition || improved.transition === "none") && slide.transition) {
        improved.transition = slide.transition;
      }
      deck.slides[targetSlideIndex] = improved;
      scheduleAutosave();
      syncSlideViewUI();
      setStatusText(el.improveStatusEl, tr("slides.improved"), "success");
    } catch (err) {
      if (err && err.name === "AbortError") {
        setStatusText(el.improveStatusEl, "");
      } else {
        setStatusText(el.improveStatusEl, (err && err.message) || tr("slides.ai_error", { message: "" }), "error");
      }
    } finally {
      if (state.aiImproveAbortController === improveController) {
        state.aiImproveAbortController = null;
      }
      state.improveBusy = false;
      if (el.improveBtn) el.improveBtn.disabled = false;
    }
  }

  async function handleExportPptx() {
    toggleExportMenu(false);
    const deck = getActiveProject();
    if (!deck || !Array.isArray(deck.slides) || deck.slides.length === 0) return;
    if (el.exportPptxBtn) el.exportPptxBtn.disabled = true;
    showToast(tr("slides.exporting_pptx"));

    try {
      const response = await fetch("/api/slides/export-pptx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: deck.title || "Ilkor Presentation",
          theme: deck.theme || "dark_pro",
          slides: deck.slides,
        }),
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const blob = await response.blob();
      const safeStem = (deck.title || "presentation").replace(/[<>:"/\\|?*\x00-\x1f]+/g, "_").trim() || "presentation";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${safeStem}.pptx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast(tr("slides.export_done"));
    } catch {
      showToast(tr("slides.export_error"));
    } finally {
      if (el.exportPptxBtn) el.exportPptxBtn.disabled = false;
    }
  }

  function toggleExportMenu(forceState) {
    if (!el.exportMenu || !el.exportMenuBtn) return;
    const nextOpen =
      forceState !== undefined ? Boolean(forceState) : el.exportMenu.classList.contains("hidden");
    el.exportMenu.classList.toggle("hidden", !nextOpen);
    el.exportMenuBtn.setAttribute("aria-expanded", String(nextOpen));
  }

  function drawRoundedRectPath(ctx, x, y, w, h, r) {
    const rad = Math.max(0, Math.min(r || 0, Math.min(w, h) / 2));
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") {
      ctx.roundRect(x, y, w, h, rad);
      return;
    }
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
  }

  function wrapCanvasTextLines(ctx, text, maxW, maxLines = 12) {
    const rawParas = String(text || "").replace(/\r/g, "").split("\n");
    const out = [];
    for (let p = 0; p < rawParas.length; p += 1) {
      const words = rawParas[p].trim().split(/\s+/).filter(Boolean);
      if (words.length === 0) {
        if (out.length < maxLines) out.push("");
        continue;
      }
      let cur = words[0];
      for (let i = 1; i < words.length; i += 1) {
        const cand = `${cur} ${words[i]}`;
        if (ctx.measureText(cand).width <= maxW) {
          cur = cand;
        } else {
          out.push(cur);
          cur = words[i];
          if (out.length >= maxLines) return out.slice(0, maxLines);
        }
      }
      out.push(cur);
      if (out.length >= maxLines) return out.slice(0, maxLines);
    }
    return out;
  }

  function drawWrappedCanvasText(ctx, text, x, y, maxW, lineH, align = "left", maxLines = 12) {
    const lines = wrapCanvasTextLines(ctx, text, maxW, maxLines);
    ctx.textAlign = align;
    ctx.textBaseline = "top";
    const anchorX = align === "center" ? x + maxW / 2 : align === "right" ? x + maxW : x;
    lines.forEach((line, idx) => {
      ctx.fillText(line, anchorX, y + idx * lineH);
    });
    return y + lines.length * lineH;
  }

  function loadCanvasImageAsync(src) {
    return new Promise((resolve) => {
      if (!src) {
        resolve(null);
        return;
      }
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = src;
    });
  }

  async function renderSlideToCanvas2D(slide, deck, slideIdx, width = 1920, height = 1080) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;

    const themeKey = getEffectiveSlideThemeKey(slide, deck);
    const themeDef = SLIDE_THEMES[themeKey] || SLIDE_THEMES.dark_pro;
    const scale = width / 1920;
    const px = (n) => Math.round(n * scale);
    const ovMap = slide.slot_overrides && typeof slide.slot_overrides === "object" ? slide.slot_overrides : {};
    const fontBase = "Inter, Segoe UI, Arial, sans-serif";

    ctx.fillStyle = themeDef.bg;
    ctx.fillRect(0, 0, width, height);

    ctx.fillStyle = themeDef.accent;
    ctx.fillRect(0, 0, width, Math.max(4, px(12)));

    const slotBoxPx = (slotId, dx, dy, dw, dh) => {
      const ov = ovMap[slotId];
      if (ov && ov.hidden) return null;
      if (ov && ov.x !== undefined && ov.y !== undefined && ov.w !== undefined && ov.h !== undefined) {
        return {
          x: (Number(ov.x) / 100) * width,
          y: (Number(ov.y) / 100) * height,
          w: (Number(ov.w) / 100) * width,
          h: (Number(ov.h) / 100) * height,
          ov,
        };
      }
      return { x: dx, y: dy, w: dw, h: dh, ov: ov || {} };
    };

    const stype = slide.type || "bullets";
    if (stype === "title") {
      const tBox = slotBoxPx("title", px(140), px(310), width - px(280), px(220));
      const sBox = slotBoxPx("subtitle", px(140), px(530), width - px(280), px(140));
      drawRoundedRectPath(ctx, px(100), px(220), width - px(200), height - px(440), px(28));
      ctx.fillStyle = themeDef.surface;
      ctx.fill();
      ctx.strokeStyle = themeDef.border;
      ctx.lineWidth = Math.max(1, px(2));
      ctx.stroke();

      if (tBox) {
        ctx.fillStyle = tBox.ov.color || themeDef.title;
        ctx.font = `700 ${px((tBox.ov.fontSize || 48) * 1.45)}px ${tBox.ov.fontFamily || fontBase}`;
        drawWrappedCanvasText(ctx, slide.title || deck.title, tBox.x, tBox.y, tBox.w, px(92), tBox.ov.align || "center", 3);
      }
      if (sBox && slide.subtitle) {
        ctx.fillStyle = sBox.ov.color || themeDef.muted;
        ctx.font = `400 ${px((sBox.ov.fontSize || 24) * 1.45)}px ${sBox.ov.fontFamily || fontBase}`;
        drawWrappedCanvasText(ctx, slide.subtitle, sBox.x, sBox.y, sBox.w, px(48), sBox.ov.align || "center", 3);
      }
    } else if (stype === "section_header") {
      const nBox = slotBoxPx("sec_num", px(140), px(250), px(240), px(110));
      const tBox = slotBoxPx("title", px(140), px(375), width - px(280), px(180));
      const sBox = slotBoxPx("subtitle", px(140), px(555), width - px(280), px(120));
      if (nBox) {
        ctx.fillStyle = nBox.ov.color || themeDef.accent;
        ctx.font = `700 ${px(96)}px ${fontBase}`;
        drawWrappedCanvasText(ctx, slide.section_number || "01", nBox.x, nBox.y, nBox.w, px(104), nBox.ov.align || "left", 1);
      }
      if (tBox) {
        ctx.fillStyle = tBox.ov.color || themeDef.title;
        ctx.font = `700 ${px((tBox.ov.fontSize || 44) * 1.45)}px ${tBox.ov.fontFamily || fontBase}`;
        drawWrappedCanvasText(ctx, slide.title || "", tBox.x, tBox.y, tBox.w, px(84), tBox.ov.align || "left", 3);
      }
      if (sBox && slide.subtitle) {
        ctx.fillStyle = sBox.ov.color || themeDef.muted;
        ctx.font = `400 ${px(34)}px ${fontBase}`;
        drawWrappedCanvasText(ctx, slide.subtitle, sBox.x, sBox.y, sBox.w, px(48), sBox.ov.align || "left", 3);
      }
    } else if (stype === "quote") {
      drawRoundedRectPath(ctx, px(120), px(180), width - px(240), height - px(360), px(28));
      ctx.fillStyle = themeDef.surface;
      ctx.fill();
      ctx.strokeStyle = themeDef.border;
      ctx.lineWidth = Math.max(1, px(2));
      ctx.stroke();

      const qBox = slotBoxPx("quote", px(190), px(270), width - px(380), px(360));
      const aBox = slotBoxPx("author", px(190), px(670), width - px(380), px(100));
      if (qBox) {
        ctx.fillStyle = qBox.ov.color || themeDef.title;
        ctx.font = `italic 600 ${px((qBox.ov.fontSize || 34) * 1.4)}px ${qBox.ov.fontFamily || fontBase}`;
        drawWrappedCanvasText(ctx, `"${slide.quote || slide.title || ""}"`, qBox.x, qBox.y, qBox.w, px(68), qBox.ov.align || "center", 5);
      }
      if (aBox && (slide.author || slide.role)) {
        const authTxt = slide.role ? `${slide.author} — ${slide.role}` : slide.author;
        ctx.fillStyle = aBox.ov.color || themeDef.accent;
        ctx.font = `600 ${px(32)}px ${fontBase}`;
        drawWrappedCanvasText(ctx, authTxt, aBox.x, aBox.y, aBox.w, px(44), aBox.ov.align || "center", 2);
      }
    } else if (stype !== "blank") {
      const hBox = slotBoxPx("title", px(96), px(72), width - px(192), px(110));
      let contentY = px(200);
      if (hBox) {
        ctx.fillStyle = hBox.ov.color || themeDef.title;
        ctx.font = `700 ${px((hBox.ov.fontSize || 34) * 1.45)}px ${hBox.ov.fontFamily || fontBase}`;
        contentY = drawWrappedCanvasText(ctx, slide.title || "", hBox.x, hBox.y, hBox.w, px(64), hBox.ov.align || "left", 2) + px(36);
      }

      if (stype === "bullets") {
        const bBox = slotBoxPx("body", px(96), contentY, width - px(192), height - contentY - px(105));
        if (bBox) {
          drawRoundedRectPath(ctx, bBox.x, bBox.y, bBox.w, bBox.h, px(22));
          ctx.fillStyle = bBox.ov.bgColor && bBox.ov.bgColor !== "transparent" ? bBox.ov.bgColor : themeDef.surface;
          ctx.fill();
          ctx.strokeStyle = bBox.ov.borderColor || themeDef.border;
          ctx.lineWidth = Math.max(1, px(2));
          ctx.stroke();

          ctx.fillStyle = bBox.ov.color || themeDef.text;
          ctx.font = `400 ${px((bBox.ov.fontSize || 22) * 1.45)}px ${bBox.ov.fontFamily || fontBase}`;
          let cy = bBox.y + px(42);
          (slide.bullets || []).slice(0, 8).forEach((b) => {
            if (cy > bBox.y + bBox.h - px(50)) return;
            cy = drawWrappedCanvasText(ctx, `\u2022  ${b}`, bBox.x + px(46), cy, bBox.w - px(92), px(44), bBox.ov.align || "left", 3) + px(18);
          });
        }
      } else if (stype === "two_columns") {
        const colW = (width - px(228)) / 2;
        [
          { id: "col_0", title: slide.left_title, items: slide.left_items || [], dx: px(96) },
          { id: "col_1", title: slide.right_title, items: slide.right_items || [], dx: px(96) + colW + px(36) },
        ].forEach((col) => {
          const cBox = slotBoxPx(col.id, col.dx, contentY, colW, height - contentY - px(105));
          if (!cBox) return;
          drawRoundedRectPath(ctx, cBox.x, cBox.y, cBox.w, cBox.h, px(22));
          ctx.fillStyle = cBox.ov.bgColor && cBox.ov.bgColor !== "transparent" ? cBox.ov.bgColor : themeDef.surface;
          ctx.fill();
          ctx.strokeStyle = cBox.ov.borderColor || themeDef.border;
          ctx.lineWidth = Math.max(1, px(2));
          ctx.stroke();

          ctx.fillStyle = themeDef.accent;
          ctx.font = `700 ${px(34)}px ${fontBase}`;
          let cy = drawWrappedCanvasText(ctx, col.title || "", cBox.x + px(36), cBox.y + px(32), cBox.w - px(72), px(46), "left", 2) + px(22);
          ctx.fillStyle = cBox.ov.color || themeDef.text;
          ctx.font = `400 ${px(28)}px ${fontBase}`;
          col.items.slice(0, 7).forEach((it) => {
            if (cy > cBox.y + cBox.h - px(45)) return;
            cy = drawWrappedCanvasText(ctx, `\u2022  ${it}`, cBox.x + px(36), cy, cBox.w - px(72), px(40), "left", 2) + px(14);
          });
        });
      } else if (stype === "kpi") {
        const items = (slide.items || []).slice(0, 4);
        const gap = px(28);
        const cardW = items.length > 0 ? (width - px(192) - gap * (items.length - 1)) / items.length : width - px(192);
        items.forEach((item, idx) => {
          const kBox = slotBoxPx(`kpi_${idx}`, px(96) + idx * (cardW + gap), contentY + px(36), cardW, height - contentY - px(175));
          if (!kBox) return;
          drawRoundedRectPath(ctx, kBox.x, kBox.y, kBox.w, kBox.h, px(22));
          ctx.fillStyle = kBox.ov.bgColor && kBox.ov.bgColor !== "transparent" ? kBox.ov.bgColor : themeDef.surface;
          ctx.fill();
          ctx.strokeStyle = kBox.ov.borderColor || themeDef.border;
          ctx.lineWidth = Math.max(1, px(2));
          ctx.stroke();

          ctx.fillStyle = themeDef.accent;
          ctx.font = `700 ${px(64)}px ${fontBase}`;
          let cy = drawWrappedCanvasText(ctx, String(item.value || "—"), kBox.x + px(32), kBox.y + px(56), kBox.w - px(64), px(76), "center", 2) + px(22);
          ctx.fillStyle = kBox.ov.color || themeDef.title;
          ctx.font = `600 ${px(30)}px ${fontBase}`;
          cy = drawWrappedCanvasText(ctx, String(item.label || ""), kBox.x + px(32), cy, kBox.w - px(64), px(42), "center", 2) + px(14);
          if (item.note) {
            ctx.fillStyle = themeDef.muted;
            ctx.font = `400 ${px(24)}px ${fontBase}`;
            drawWrappedCanvasText(ctx, String(item.note), kBox.x + px(32), cy, kBox.w - px(64), px(34), "center", 3);
          }
        });
      } else if (stype === "timeline") {
        const steps = (slide.steps || []).slice(0, 5);
        const gap = px(24);
        const cardW = steps.length > 0 ? (width - px(192) - gap * (steps.length - 1)) / steps.length : width - px(192);
        steps.forEach((st, idx) => {
          const sBox = slotBoxPx(`step_${idx}`, px(96) + idx * (cardW + gap), contentY + px(48), cardW, height - contentY - px(180));
          if (!sBox) return;
          drawRoundedRectPath(ctx, sBox.x, sBox.y, sBox.w, sBox.h, px(20));
          ctx.fillStyle = sBox.ov.bgColor && sBox.ov.bgColor !== "transparent" ? sBox.ov.bgColor : themeDef.surface;
          ctx.fill();
          ctx.strokeStyle = sBox.ov.borderColor || themeDef.border;
          ctx.lineWidth = Math.max(1, px(2));
          ctx.stroke();

          ctx.fillStyle = themeDef.accent;
          ctx.font = `700 ${px(24)}px ${fontBase}`;
          let cy = drawWrappedCanvasText(ctx, String(st.date || ""), sBox.x + px(26), sBox.y + px(34), sBox.w - px(52), px(34), "left", 1) + px(16);
          ctx.fillStyle = sBox.ov.color || themeDef.title;
          ctx.font = `700 ${px(28)}px ${fontBase}`;
          cy = drawWrappedCanvasText(ctx, String(st.title || ""), sBox.x + px(26), cy, sBox.w - px(52), px(38), "left", 3) + px(14);
          if (st.note) {
            ctx.fillStyle = themeDef.muted;
            ctx.font = `400 ${px(22)}px ${fontBase}`;
            drawWrappedCanvasText(ctx, String(st.note), sBox.x + px(26), cy, sBox.w - px(52), px(32), "left", 5);
          }
        });
      } else if (stype === "table") {
        const tBox = slotBoxPx("table", px(96), contentY, width - px(192), height - contentY - px(110));
        const headers = slide.headers || [];
        const rows = (slide.rows || []).slice(0, 9);
        if (tBox && headers.length > 0) {
          const cols = headers.length;
          const cw = tBox.w / cols;
          const rh = Math.min(px(74), tBox.h / (rows.length + 1));
          headers.forEach((hTxt, cIdx) => {
            ctx.fillStyle = themeDef.tblHeadBg || themeDef.accent;
            ctx.fillRect(tBox.x + cIdx * cw, tBox.y, cw, rh);
            ctx.strokeStyle = themeDef.border;
            ctx.lineWidth = Math.max(1, px(1.5));
            ctx.strokeRect(tBox.x + cIdx * cw, tBox.y, cw, rh);
            ctx.fillStyle = themeDef.tblHeadText || themeDef.accentText;
            ctx.font = `700 ${px(24)}px ${fontBase}`;
            drawWrappedCanvasText(ctx, String(hTxt), tBox.x + cIdx * cw + px(14), tBox.y + px(18), cw - px(28), px(30), "left", 1);
          });
          rows.forEach((rArr, rIdx) => {
            const ry = tBox.y + (rIdx + 1) * rh;
            const rbg = rIdx % 2 === 0 ? themeDef.tblEven : themeDef.tblOdd;
            headers.forEach((_, cIdx) => {
              ctx.fillStyle = rbg || themeDef.surface;
              ctx.fillRect(tBox.x + cIdx * cw, ry, cw, rh);
              ctx.strokeStyle = themeDef.border;
              ctx.strokeRect(tBox.x + cIdx * cw, ry, cw, rh);
              ctx.fillStyle = themeDef.text;
              ctx.font = `400 ${px(23)}px ${fontBase}`;
              drawWrappedCanvasText(ctx, String((rArr && rArr[cIdx]) ?? ""), tBox.x + cIdx * cw + px(14), ry + px(18), cw - px(28), px(28), "left", 1);
            });
          });
        }
      } else if (stype === "chart") {
        const chBox = slotBoxPx("chart", px(96), contentY, width - px(192), height - contentY - px(105));
        if (chBox) {
          drawRoundedRectPath(ctx, chBox.x, chBox.y, chBox.w, chBox.h, px(22));
          ctx.fillStyle = chBox.ov.bgColor && chBox.ov.bgColor !== "transparent" ? chBox.ov.bgColor : themeDef.surface;
          ctx.fill();
          ctx.strokeStyle = chBox.ov.borderColor || themeDef.border;
          ctx.lineWidth = Math.max(1, px(2));
          ctx.stroke();

          const cats = Array.isArray(slide.categories) ? slide.categories : [];
          const series = Array.isArray(slide.series) ? slide.series : [];
          const pal = Array.isArray(themeDef.palette) && themeDef.palette.length > 0 ? themeDef.palette : [themeDef.accent];
          const cType = String(slide.chart_type || "column").toLowerCase();

          if ((cType === "pie" || cType === "doughnut") && cats.length > 0 && series.length > 0) {
            const vals = (series[0].values || []).map((v) => Math.max(0, Number(v) || 0));
            const sum = vals.reduce((a, b) => a + b, 0) || 1;
            const cx = chBox.x + chBox.w * 0.36;
            const cy = chBox.y + chBox.h * 0.52;
            const rad = Math.min(chBox.w * 0.25, chBox.h * 0.36);
            let ang = -Math.PI / 2;
            vals.forEach((v, i) => {
              const slice = (v / sum) * Math.PI * 2;
              ctx.beginPath();
              ctx.moveTo(cx, cy);
              ctx.arc(cx, cy, rad, ang, ang + slice);
              ctx.closePath();
              ctx.fillStyle = pal[i % pal.length];
              ctx.fill();
              ang += slice;
            });
            if (cType === "doughnut") {
              ctx.beginPath();
              ctx.arc(cx, cy, rad * 0.52, 0, Math.PI * 2);
              ctx.fillStyle = themeDef.surface;
              ctx.fill();
            }
            cats.slice(0, 8).forEach((cat, i) => {
              const ly = chBox.y + px(80) + i * px(46);
              const lx = chBox.x + chBox.w * 0.64;
              ctx.fillStyle = pal[i % pal.length];
              ctx.fillRect(lx, ly, px(24), px(24));
              ctx.fillStyle = themeDef.text;
              ctx.font = `400 ${px(24)}px ${fontBase}`;
              ctx.textAlign = "left";
              ctx.textBaseline = "top";
              ctx.fillText(`${cat}: ${vals[i] ?? 0}`, lx + px(38), ly);
            });
          } else if (cats.length > 0 && series.length > 0) {
            const padL = px(100);
            const padR = px(56);
            const padT = px(82);
            const padB = px(92);
            const plotX = chBox.x + padL;
            const plotY = chBox.y + padT;
            const plotW = Math.max(100, chBox.w - padL - padR);
            const plotH = Math.max(100, chBox.h - padT - padB);

            let maxV = 1;
            series.forEach((s) => {
              (s.values || []).forEach((v) => {
                maxV = Math.max(maxV, Math.abs(Number(v) || 0));
              });
            });

            ctx.strokeStyle = themeDef.border;
            ctx.lineWidth = Math.max(1, px(1.5));
            for (let g = 0; g <= 4; g += 1) {
              const gy = plotY + plotH - (g / 4) * plotH;
              ctx.beginPath();
              ctx.moveTo(plotX, gy);
              ctx.lineTo(plotX + plotW, gy);
              ctx.stroke();
            }

            if (cType === "line" || cType === "area") {
              series.forEach((s, sIdx) => {
                const col = s.color || pal[sIdx % pal.length];
                const pts = cats.map((_, i) => ({
                  x: cats.length === 1 ? plotX + plotW / 2 : plotX + (i / (cats.length - 1)) * plotW,
                  y: plotY + plotH - (Math.max(0, Number((s.values || [])[i]) || 0) / maxV) * plotH,
                }));
                if (cType === "area" && pts.length > 1) {
                  ctx.save();
                  ctx.globalAlpha = 0.22;
                  ctx.beginPath();
                  ctx.moveTo(pts[0].x, plotY + plotH);
                  pts.forEach((p) => ctx.lineTo(p.x, p.y));
                  ctx.lineTo(pts[pts.length - 1].x, plotY + plotH);
                  ctx.closePath();
                  ctx.fillStyle = col;
                  ctx.fill();
                  ctx.restore();
                }
                ctx.beginPath();
                pts.forEach((p, i) => {
                  if (i === 0) ctx.moveTo(p.x, p.y);
                  else ctx.lineTo(p.x, p.y);
                });
                ctx.strokeStyle = col;
                ctx.lineWidth = Math.max(2, px(5));
                ctx.stroke();
                pts.forEach((p) => {
                  ctx.beginPath();
                  ctx.arc(p.x, p.y, px(7), 0, Math.PI * 2);
                  ctx.fillStyle = col;
                  ctx.fill();
                });
              });
            } else {
              const grpW = plotW / cats.length;
              const barW = Math.min(px(64), (grpW * 0.7) / Math.max(1, series.length));
              cats.forEach((_, cIdx) => {
                const startX = plotX + cIdx * grpW + (grpW - barW * series.length) / 2;
                series.forEach((s, sIdx) => {
                  const val = Math.max(0, Number((s.values || [])[cIdx]) || 0);
                  const bh = (val / maxV) * plotH;
                  ctx.fillStyle = s.color || pal[sIdx % pal.length];
                  drawRoundedRectPath(ctx, startX + sIdx * barW, plotY + plotH - bh, Math.max(4, barW - px(4)), bh, px(4));
                  ctx.fill();
                });
              });
            }

            ctx.fillStyle = themeDef.muted;
            ctx.font = `400 ${px(22)}px ${fontBase}`;
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            cats.forEach((cat, i) => {
              const cx = cType === "line" || cType === "area"
                ? (cats.length === 1 ? plotX + plotW / 2 : plotX + (i / (cats.length - 1)) * plotW)
                : plotX + (i + 0.5) * (plotW / cats.length);
              ctx.fillText(String(cat).slice(0, 14), cx, plotY + plotH + px(16));
            });

            let lx = chBox.x + padL;
            series.forEach((s, i) => {
              const col = s.color || pal[i % pal.length];
              ctx.fillStyle = col;
              ctx.fillRect(lx, chBox.y + px(28), px(22), px(22));
              ctx.fillStyle = themeDef.text;
              ctx.font = `600 ${px(22)}px ${fontBase}`;
              ctx.textAlign = "left";
              ctx.textBaseline = "top";
              const name = String(s.name || `Series ${i + 1}`);
              ctx.fillText(name, lx + px(30), chBox.y + px(26));
              lx += ctx.measureText(name).width + px(70);
            });
          }
        }
      }
    }

    const freeEls = Array.isArray(slide.elements) ? [...slide.elements] : [];
    freeEls.sort((a, b) => (Number(a.z) || 0) - (Number(b.z) || 0));
    for (let i = 0; i < freeEls.length; i += 1) {
      const item = freeEls[i];
      const ex = (Number(item.x || 0) / 100) * width;
      const ey = (Number(item.y || 0) / 100) * height;
      const ew = (Number(item.w || 25) / 100) * width;
      const eh = (Number(item.h || 12) / 100) * height;

      ctx.save();
      ctx.globalAlpha = clampNum(item.opacity ?? 100, 10, 100, 100) / 100;

      if (item.type === "image" && item.src) {
        const img = await loadCanvasImageAsync(item.src);
        if (img) {
          ctx.drawImage(img, ex, ey, ew, eh);
        }
      } else if (item.type === "shape" && item.subtype === "line") {
        ctx.fillStyle = item.bgColor || themeDef.accent;
        const lh = Math.max(px(4), px((Number(item.borderWidth) || 3) * 1.4));
        ctx.fillRect(ex, ey + (eh - lh) / 2, ew, lh);
      } else if (item.type === "table") {
        const headers = Array.isArray(item.headers) ? item.headers : ["Col 1", "Col 2"];
        const rows = Array.isArray(item.rows) ? item.rows : [];
        const cols = Math.max(1, headers.length);
        const cw = ew / cols;
        const rh = eh / Math.max(1, rows.length + 1);
        headers.forEach((hTxt, cIdx) => {
          ctx.fillStyle = themeDef.accent;
          ctx.fillRect(ex + cIdx * cw, ey, cw, rh);
          ctx.strokeStyle = item.borderColor || themeDef.border;
          ctx.strokeRect(ex + cIdx * cw, ey, cw, rh);
          ctx.fillStyle = themeDef.accentText;
          ctx.font = `700 ${px((item.fontSize || 12) * 1.4)}px ${item.fontFamily || fontBase}`;
          drawWrappedCanvasText(ctx, String(hTxt), ex + cIdx * cw + px(8), ey + px(8), cw - px(16), px(22), "left", 1);
        });
        rows.forEach((rArr, rIdx) => {
          headers.forEach((_, cIdx) => {
            const ry = ey + (rIdx + 1) * rh;
            ctx.fillStyle = item.bgColor && item.bgColor !== "transparent" ? item.bgColor : themeDef.surface;
            ctx.fillRect(ex + cIdx * cw, ry, cw, rh);
            ctx.strokeStyle = item.borderColor || themeDef.border;
            ctx.strokeRect(ex + cIdx * cw, ry, cw, rh);
            ctx.fillStyle = item.color || themeDef.text;
            ctx.font = `400 ${px((item.fontSize || 12) * 1.4)}px ${item.fontFamily || fontBase}`;
            drawWrappedCanvasText(ctx, String((rArr && rArr[cIdx]) ?? ""), ex + cIdx * cw + px(8), ry + px(8), cw - px(16), px(22), "left", 1);
          });
        });
      } else {
        if (item.type === "shape") {
          const isBadge = item.subtype === "badge";
          const isArrow = item.subtype === "arrow_right";
          const isEllipse = item.subtype === "ellipse";
          const fillCol = item.bgColor || (isBadge || isArrow ? themeDef.accent : themeDef.surface);
          ctx.fillStyle = fillCol;
          if (isEllipse) {
            ctx.beginPath();
            ctx.ellipse(ex + ew / 2, ey + eh / 2, ew / 2, eh / 2, 0, 0, Math.PI * 2);
            ctx.fill();
            if ((Number(item.borderWidth) ?? 1) > 0) {
              ctx.strokeStyle = item.borderColor || themeDef.border;
              ctx.lineWidth = Math.max(1, px(Number(item.borderWidth) || 1));
              ctx.stroke();
            }
          } else if (isArrow) {
            ctx.beginPath();
            ctx.moveTo(ex, ey + eh * 0.2);
            ctx.lineTo(ex + ew * 0.72, ey + eh * 0.2);
            ctx.lineTo(ex + ew * 0.72, ey);
            ctx.lineTo(ex + ew, ey + eh * 0.5);
            ctx.lineTo(ex + ew * 0.72, ey + eh);
            ctx.lineTo(ex + ew * 0.72, ey + eh * 0.8);
            ctx.lineTo(ex, ey + eh * 0.8);
            ctx.closePath();
            ctx.fill();
          } else {
            drawRoundedRectPath(ctx, ex, ey, ew, eh, px(item.borderRadius ?? (isBadge ? 24 : 12)));
            ctx.fill();
            if ((Number(item.borderWidth) ?? 1) > 0) {
              ctx.strokeStyle = item.borderColor || themeDef.border;
              ctx.lineWidth = Math.max(1, px(Number(item.borderWidth) || 1));
              ctx.stroke();
            }
          }
        } else if (item.bgColor && item.bgColor !== "transparent") {
          drawRoundedRectPath(ctx, ex, ey, ew, eh, px(item.borderRadius ?? 6));
          ctx.fillStyle = item.bgColor;
          ctx.fill();
        }
        if (item.text) {
          const defaultTxtCol =
            item.type === "shape" && (item.subtype === "badge" || item.subtype === "arrow_right")
              ? themeDef.accentText
              : themeDef.text;
          const fs = px((Number(item.fontSize) || 16) * 1.45);
          ctx.fillStyle = item.color || defaultTxtCol;
          ctx.font = `${item.italic ? "italic " : ""}${item.bold ? "700" : "400"} ${fs}px ${item.fontFamily || fontBase}`;
          drawWrappedCanvasText(ctx, item.text, ex + px(12), ey + px(10), Math.max(40, ew - px(24)), Math.round(fs * 1.35), item.align || "left", 10);
        }
      }
      ctx.restore();
    }

    ctx.fillStyle = themeDef.muted;
    ctx.font = `400 ${px(22)}px ${fontBase}`;
    ctx.textAlign = "right";
    ctx.textBaseline = "bottom";
    ctx.fillText(`${slideIdx + 1} / ${deck.slides.length}`, width - px(48), height - px(30));
    return canvas;
  }

  async function handleExportPng() {
    toggleExportMenu(false);
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide) return;
    const canvas = await renderSlideToCanvas2D(slide, deck, state.activeSlideIndex, 1920, 1080);
    const safeStem = (deck.title || "presentation").replace(/[<>:"/\\|?*\x00-\x1f]+/g, "_").trim() || "presentation";
    const dataUrl = canvas.toDataURL("image/png");
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = `${safeStem}_slide_${state.activeSlideIndex + 1}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    showToast(tr("slides.export_png_done"));
  }

  async function handleExportPdf() {
    toggleExportMenu(false);
    const deck = getActiveProject();
    if (!deck || !Array.isArray(deck.slides) || deck.slides.length === 0) return;
    if (el.exportPptxBtn) el.exportPptxBtn.disabled = true;
    showToast(tr("slides.exporting_pdf"));

    try {
      const images = [];
      for (let i = 0; i < deck.slides.length; i += 1) {
        const rendered = await renderSlideToCanvas2D(deck.slides[i], deck, i, 1600, 900);
        images.push(rendered.toDataURL("image/jpeg", 0.92));
      }
      const response = await fetch("/api/slides/export-pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: deck.title || "Ilkor Presentation",
          theme: deck.theme || "dark_pro",
          slides: deck.slides,
          images,
        }),
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const blob = await response.blob();
      const safeStem = (deck.title || "presentation").replace(/[<>:"/\\|?*\x00-\x1f]+/g, "_").trim() || "presentation";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${safeStem}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast(tr("slides.export_pdf_done"));
    } catch {
      showToast(tr("slides.export_error"));
    } finally {
      if (el.exportPptxBtn) el.exportPptxBtn.disabled = false;
    }
  }

  /* Fullscreen Slideshow Mode (F5) */
  function bumpPresentHudActivity() {
    if (!el.presentOverlay) return;
    el.presentOverlay.classList.remove("is-hud-idle");
    if (state.hudIdleTimer) clearTimeout(state.hudIdleTimer);
    state.hudIdleTimer = setTimeout(() => {
      if (el.presentOverlay) el.presentOverlay.classList.add("is-hud-idle");
    }, 2200);
  }

  function renderPresentSlide() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide || !el.presentCanvas) return;

    renderSlideCanvasInto(el.presentCanvas, slide, deck, state.activeSlideIndex, { editable: false });

    const total = deck.slides.length;
    const cur = state.activeSlideIndex + 1;
    if (el.presentCounter) {
      el.presentCounter.textContent = tr("slides.present_counter", { current: cur, total });
    }
    if (el.presentPrevBtn) el.presentPrevBtn.disabled = state.activeSlideIndex <= 0;
    if (el.presentNextBtn) el.presentNextBtn.disabled = state.activeSlideIndex >= total - 1;
  }

  function enterSlideshow() {
    const deck = getActiveProject();
    if (!deck || deck.slides.length === 0 || !el.presentOverlay) return;
    state.isPresenting = true;
    el.presentOverlay.classList.remove("hidden");
    renderPresentSlide();
    bumpPresentHudActivity();
    if (document.documentElement.requestFullscreen && !document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    }
  }

  function exitSlideshow() {
    if (!state.isPresenting) return;
    state.isPresenting = false;
    if (state.hudIdleTimer) {
      clearTimeout(state.hudIdleTimer);
      state.hudIdleTimer = null;
    }
    if (el.presentOverlay) {
      el.presentOverlay.classList.add("hidden");
      el.presentOverlay.classList.remove("is-hud-idle");
    }
    if (document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
    syncSlideViewUI();
  }

  function playCanvasTransition(canvasEl, transitionKey) {
    if (!canvasEl) return;
    const classes = ["is-trans-fade", "is-trans-slide", "is-trans-zoom"];
    canvasEl.classList.remove(...classes);
    const key = String(transitionKey || "none").toLowerCase();
    if (key !== "fade" && key !== "slide" && key !== "zoom") return;
    void canvasEl.offsetWidth;
    const cls = `is-trans-${key}`;
    canvasEl.classList.add(cls);
    const cleanup = () => {
      canvasEl.classList.remove(cls);
    };
    canvasEl.addEventListener("animationend", cleanup, { once: true });
    setTimeout(cleanup, 600);
  }

  function stepPresentSlide(delta) {
    const deck = getActiveProject();
    if (!deck || deck.slides.length === 0) return;
    const nextIdx = Math.max(0, Math.min(deck.slides.length - 1, state.activeSlideIndex + delta));
    if (nextIdx === state.activeSlideIndex) return;
    state.activeSlideIndex = nextIdx;
    renderPresentSlide();
    const slide = getActiveSlide();
    playCanvasTransition(el.presentCanvas, slide ? slide.transition : "none");
    bumpPresentHudActivity();
  }

  /* Presenter View Mode (Current Slide + Timer / Next Slide / Speaker Notes) */
  function formatTimerClock(totalSec) {
    const s = Math.max(0, Math.floor(Number(totalSec) || 0));
    const hrs = Math.floor(s / 3600);
    const mins = Math.floor((s % 3600) / 60);
    const secs = s % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
  }

  function updatePresenterTimerUI() {
    if (el.presenterTimerDisplay) {
      el.presenterTimerDisplay.textContent = formatTimerClock(state.presenterTimerSec);
    }
    if (el.presenterTimerToggleBtn) {
      el.presenterTimerToggleBtn.textContent = tr(
        state.presenterTimerRunning ? "slides.presenter_pause" : "slides.presenter_start"
      );
    }
  }

  function startPresenterTimer() {
    if (state.presenterTimerInterval) {
      clearInterval(state.presenterTimerInterval);
    }
    state.presenterTimerRunning = true;
    state.presenterTimerInterval = setInterval(() => {
      state.presenterTimerSec += 1;
      updatePresenterTimerUI();
    }, 1000);
    updatePresenterTimerUI();
  }

  function pausePresenterTimer() {
    state.presenterTimerRunning = false;
    if (state.presenterTimerInterval) {
      clearInterval(state.presenterTimerInterval);
      state.presenterTimerInterval = null;
    }
    updatePresenterTimerUI();
  }

  function togglePresenterTimer() {
    if (state.presenterTimerRunning) {
      pausePresenterTimer();
    } else {
      startPresenterTimer();
    }
  }

  function resetPresenterTimer() {
    state.presenterTimerSec = 0;
    updatePresenterTimerUI();
  }

  function renderPresenterViewSlide(withTransition = false) {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide || !el.presenterCanvas) return;

    renderSlideCanvasInto(el.presenterCanvas, slide, deck, state.activeSlideIndex, { editable: false });
    if (withTransition) {
      playCanvasTransition(el.presenterCanvas, slide.transition);
    }

    const total = deck.slides.length;
    const cur = state.activeSlideIndex + 1;
    if (el.presenterDeckTitle) {
      el.presenterDeckTitle.textContent = deck.title || tr("slides.studio_title");
    }
    if (el.presenterSlideCounter) {
      el.presenterSlideCounter.textContent = `${cur} / ${total}`;
    }
    if (el.presenterPrevBtn) el.presenterPrevBtn.disabled = state.activeSlideIndex <= 0;
    if (el.presenterNextBtn) el.presenterNextBtn.disabled = state.activeSlideIndex >= total - 1;

    const nextIdx = state.activeSlideIndex + 1;
    if (nextIdx < total && el.presenterNextCanvas) {
      el.presenterNextCanvas.classList.remove("hidden");
      if (el.presenterEndBadge) el.presenterEndBadge.classList.add("hidden");
      renderSlideCanvasInto(el.presenterNextCanvas, deck.slides[nextIdx], deck, nextIdx, { editable: false });
    } else {
      if (el.presenterNextCanvas) el.presenterNextCanvas.classList.add("hidden");
      if (el.presenterEndBadge) el.presenterEndBadge.classList.remove("hidden");
    }

    if (el.presenterNotesBody) {
      const notesTxt = String(slide.notes ?? slide.speaker_notes ?? "").trim();
      el.presenterNotesBody.style.fontSize = `${state.presenterNotesFontPx}px`;
      if (notesTxt) {
        el.presenterNotesBody.classList.remove("is-empty");
        el.presenterNotesBody.textContent = notesTxt;
      } else {
        el.presenterNotesBody.classList.add("is-empty");
        el.presenterNotesBody.textContent = tr("slides.presenter_no_notes");
      }
    }
  }

  function enterPresenterView() {
    const deck = getActiveProject();
    if (!deck || deck.slides.length === 0 || !el.presenterOverlay) return;
    state.isPresenterView = true;
    state.presenterTimerSec = 0;
    el.presenterOverlay.classList.remove("hidden");
    renderPresenterViewSlide(false);
    startPresenterTimer();
  }

  function exitPresenterView() {
    if (!state.isPresenterView) return;
    state.isPresenterView = false;
    pausePresenterTimer();
    if (el.presenterOverlay) {
      el.presenterOverlay.classList.add("hidden");
    }
    syncSlideViewUI();
  }

  function stepPresenterSlide(delta) {
    const deck = getActiveProject();
    if (!deck || deck.slides.length === 0) return;
    const nextIdx = Math.max(0, Math.min(deck.slides.length - 1, state.activeSlideIndex + delta));
    if (nextIdx === state.activeSlideIndex) return;
    state.activeSlideIndex = nextIdx;
    renderPresenterViewSlide(true);
  }

  function toggleRibbonNewSlideMenu(forceState) {
    if (!el.ribbonNewSlideMenu || !el.ribbonNewSlideBtn) return;
    const nextOpen =
      forceState !== undefined
        ? Boolean(forceState)
        : el.ribbonNewSlideMenu.classList.contains("hidden");
    el.ribbonNewSlideMenu.classList.toggle("hidden", !nextOpen);
    el.ribbonNewSlideBtn.setAttribute("aria-expanded", String(nextOpen));
    if (nextOpen) {
      toggleShapeMenu(false);
      toggleImageMenu(false);
      toggleAddLayoutMenu(false);
    }
  }

  function duplicateActiveSlide() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide) return;
    pushHistory();
    const clone = normalizeSlideSpec(JSON.parse(JSON.stringify(slide)));
    const insertIdx = Math.min(deck.slides.length, state.activeSlideIndex + 1);
    deck.slides.splice(insertIdx, 0, clone);
    state.activeSlideIndex = insertIdx;
    setSelectedBoxKeys([]);
    scheduleAutosave();
    renderThemeSwatches();
    syncSlideViewUI();
  }

  function deleteActiveSlide() {
    const deck = getActiveProject();
    if (!deck || deck.slides.length <= 1) return;
    pushHistory();
    deck.slides.splice(state.activeSlideIndex, 1);
    if (state.activeSlideIndex >= deck.slides.length) {
      state.activeSlideIndex = deck.slides.length - 1;
    }
    setSelectedBoxKeys([]);
    scheduleAutosave();
    renderThemeSwatches();
    syncSlideViewUI();
  }

  function toggleShapeMenu(forceState) {
    if (!el.shapeMenu || !el.addShapeElBtn) return;
    const nextOpen =
      forceState !== undefined ? Boolean(forceState) : el.shapeMenu.classList.contains("hidden");
    el.shapeMenu.classList.toggle("hidden", !nextOpen);
    el.addShapeElBtn.setAttribute("aria-expanded", String(nextOpen));
    if (nextOpen) {
      toggleImageMenu(false);
      toggleRibbonNewSlideMenu(false);
    }
  }

  function toggleImageMenu(forceState) {
    if (!el.imageMenu || !el.addImageElBtn) return;
    const nextOpen =
      forceState !== undefined ? Boolean(forceState) : el.imageMenu.classList.contains("hidden");
    el.imageMenu.classList.toggle("hidden", !nextOpen);
    el.addImageElBtn.setAttribute("aria-expanded", String(nextOpen));
    if (nextOpen) {
      toggleShapeMenu(false);
      toggleRibbonNewSlideMenu(false);
    }
  }

  function isEditableTextTarget(target) {
    if (!target) return false;
    const tag = String(target.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
    const edHost =
      target.isContentEditable
        ? target
        : target.closest && target.closest("[contenteditable='true']");
    if (!edHost) return false;
    const box = edHost.closest ? edHost.closest(".slide-box") : null;
    if (box) {
      return box.dataset.editingText === "true";
    }
    return Boolean(target.isContentEditable);
  }

  function nudgeSelectedBox(dxPct, dyPct) {
    const slide = getActiveSlide();
    if (!slide || !el.previewCanvas) return;
    const items = getSelectedLiveGeometry(slide);
    if (items.length === 0) return;
    pushHistoryDebounced();
    let touchedSlot = false;
    items.forEach((it) => {
      const nx = clampNum(it.x + dxPct, 0, Math.max(0, 100 - it.w), it.x);
      const ny = clampNum(it.y + dyPct, 0, Math.max(0, 100 - it.h), it.y);
      it.apply(nx, ny);
      if (it.rec && it.rec.kind === "slot") touchedSlot = true;
    });
    scheduleAutosave();
    renderSlidePreview();
    if (touchedSlot) syncLayoutActionsUI();
  }

  function createSlideElementFromSlot(slide, slotId, slotNode, canvasEl, themeDef, zOrder, offsetPct = 0) {
    const ov = getSlotOverrideObj(slide, slotId, false) || {};
    const cRect = canvasEl ? canvasEl.getBoundingClientRect() : null;
    const sRect = slotNode ? slotNode.getBoundingClientRect() : null;
    const box = slotHasBox(ov)
      ? { x: ov.x, y: ov.y, w: ov.w, h: ov.h }
      : cRect && sRect && cRect.width > 0 && cRect.height > 0
        ? {
            x: clampNum(((sRect.left - cRect.left) / cRect.width) * 100, 0, 96, 8),
            y: clampNum(((sRect.top - cRect.top) / cRect.height) * 100, 0, 96, 12),
            w: clampNum((sRect.width / cRect.width) * 100, 6, 100, 40),
            h: clampNum((sRect.height / cRect.height) * 100, 4, 100, 18),
          }
        : { x: 8, y: 15, w: 40, h: 16 };

    const textVal = extractSlotFreeElementText(slotId, slide, slotNode);
    const isCardSlot =
      slotId === "body" ||
      slotId.startsWith("col_") ||
      slotId.startsWith("kpi_") ||
      slotId.startsWith("step_") ||
      slotId === "table" ||
      slotId === "chart";
    const isBadgeSlot = slotId === "sec_num";

    return normalizeElementSpec({
      id: generateElementId(),
      type: isCardSlot || isBadgeSlot ? "shape" : "textbox",
      subtype: isBadgeSlot ? "badge" : "rounded_card",
      x: clampNum(box.x + offsetPct, 0, Math.max(0, 100 - box.w), box.x),
      y: clampNum(box.y + offsetPct, 0, Math.max(0, 100 - box.h), box.y),
      w: box.w,
      h: box.h,
      z: zOrder,
      text: textVal,
      fontFamily: ov.fontFamily || "",
      fontSize: ov.fontSize || (slotId === "title" ? 26 : slotId === "quote" ? 20 : 15),
      bold: ov.bold !== undefined ? ov.bold : slotId === "title" || isBadgeSlot,
      italic: Boolean(ov.italic || slotId === "quote"),
      underline: Boolean(ov.underline),
      strikethrough: Boolean(ov.strikethrough),
      align: ov.align || (isBadgeSlot ? "center" : "left"),
      color: ov.color || (isBadgeSlot ? themeDef.accentText : themeDef.text),
      bgColor: ov.bgColor || (isBadgeSlot ? themeDef.accent : isCardSlot ? themeDef.surface : "transparent"),
      borderColor: ov.borderColor || (isCardSlot ? themeDef.border : ""),
      borderWidth: ov.borderWidth,
      borderRadius: ov.borderRadius,
      opacity: ov.opacity,
      shadow: Boolean(ov.shadow),
    });
  }

  function duplicateSelectedBox() {
    const deck = getActiveProject();
    const slide = getActiveSlide();
    if (!deck || !slide) return;
    const records = getSelectedBoxRecords();
    if (records.length === 0) return;

    pushHistory();
    if (!Array.isArray(slide.elements)) slide.elements = [];
    const themeDef = SLIDE_THEMES[getEffectiveSlideThemeKey(slide, deck)] || SLIDE_THEMES.dark_pro;
    let zCursor = nextElementZ(slide);
    const clonedKeys = [];

    records.forEach((rec) => {
      if (rec.kind === "element") {
        const cloned = normalizeElementSpec(JSON.parse(JSON.stringify(rec.obj)));
        cloned.id = generateElementId();
        cloned.x = clampNum((Number(rec.obj.x) || 0) + 3, 0, Math.max(0, 100 - cloned.w), rec.obj.x);
        cloned.y = clampNum((Number(rec.obj.y) || 0) + 3, 0, Math.max(0, 100 - cloned.h), rec.obj.y);
        cloned.z = zCursor++;
        slide.elements.push(cloned);
        clonedKeys.push(makeBoxKey("el", cloned.id));
      } else if (rec.kind === "slot" && el.previewCanvas) {
        const slotNode = el.previewCanvas.querySelector(`[data-slot-id="${rec.id}"]`);
        if (!slotNode) return;
        const cloned = createSlideElementFromSlot(
          slide,
          rec.id,
          slotNode,
          el.previewCanvas,
          themeDef,
          zCursor++,
          3
        );
        slide.elements.push(cloned);
        clonedKeys.push(makeBoxKey("el", cloned.id));
      }
    });

    if (clonedKeys.length === 0) return;
    setSelectedBoxKeys(clonedKeys);
    scheduleAutosave();
    renderSlidePreview();
    refreshActiveThumbPreview();
    syncElementFormatBar();
  }

  function bindEvents() {
    window.addEventListener("storage", (ev) => {
      if (ev.key === STORAGE_THEME_KEY || ev.key === LEGACY_THEME_KEY) {
        applyThemeFromStorage();
      } else if (ev.key === STORAGE_LANG_KEY) {
        syncLangUI();
      }
    });

    window.addEventListener("beforeunload", flushAutosave);

    document.addEventListener("click", (ev) => {
      if (
        el.projectsPopover &&
        !el.projectsPopover.classList.contains("hidden") &&
        el.projectsMenuBtn &&
        !el.projectsPopover.contains(ev.target) &&
        !el.projectsMenuBtn.contains(ev.target)
      ) {
        toggleProjectsPopover(false);
      }
      if (
        el.addLayoutMenu &&
        !el.addLayoutMenu.classList.contains("hidden") &&
        el.addSlideMenuBtn &&
        !el.addLayoutMenu.contains(ev.target) &&
        !el.addSlideMenuBtn.contains(ev.target)
      ) {
        toggleAddLayoutMenu(false);
      }
      if (
        el.shapeMenu &&
        !el.shapeMenu.classList.contains("hidden") &&
        el.addShapeElBtn &&
        !el.shapeMenu.contains(ev.target) &&
        !el.addShapeElBtn.contains(ev.target)
      ) {
        toggleShapeMenu(false);
      }
      if (
        el.imageMenu &&
        !el.imageMenu.classList.contains("hidden") &&
        el.addImageElBtn &&
        !el.imageMenu.contains(ev.target) &&
        !el.addImageElBtn.contains(ev.target)
      ) {
        toggleImageMenu(false);
      }
      if (
        el.ribbonNewSlideMenu &&
        !el.ribbonNewSlideMenu.classList.contains("hidden") &&
        el.ribbonNewSlideBtn &&
        !el.ribbonNewSlideMenu.contains(ev.target) &&
        !el.ribbonNewSlideBtn.contains(ev.target)
      ) {
        toggleRibbonNewSlideMenu(false);
      }
      if (
        el.exportMenu &&
        !el.exportMenu.classList.contains("hidden") &&
        el.exportMenuBtn &&
        !el.exportMenu.contains(ev.target) &&
        !el.exportMenuBtn.contains(ev.target)
      ) {
        toggleExportMenu(false);
      }
      const inStudioPopover =
        (el.aiModelPopover && (el.aiModelPopover.contains(ev.target) || (el.aiModelTrigger && el.aiModelTrigger.contains(ev.target)))) ||
        (el.improveModelPopover && (el.improveModelPopover.contains(ev.target) || (el.improveModelTrigger && el.improveModelTrigger.contains(ev.target)))) ||
        (el.aiCountPopover && (el.aiCountPopover.contains(ev.target) || (el.aiCountTrigger && el.aiCountTrigger.contains(ev.target)))) ||
        (el.aiThinkingDepthPopover && (el.aiThinkingDepthPopover.contains(ev.target) || (el.aiThinkingDepthBtn && el.aiThinkingDepthBtn.contains(ev.target)))) ||
        (el.improveThinkingDepthPopover && (el.improveThinkingDepthPopover.contains(ev.target) || (el.improveThinkingDepthBtn && el.improveThinkingDepthBtn.contains(ev.target))));
      if (!inStudioPopover) {
        closeAllStudioPopovers();
      }
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        const hasOpenPopover =
          (el.aiModelPopover && !el.aiModelPopover.classList.contains("hidden")) ||
          (el.improveModelPopover && !el.improveModelPopover.classList.contains("hidden")) ||
          (el.aiCountPopover && !el.aiCountPopover.classList.contains("hidden")) ||
          (el.aiThinkingDepthPopover && !el.aiThinkingDepthPopover.classList.contains("hidden")) ||
          (el.improveThinkingDepthPopover && !el.improveThinkingDepthPopover.classList.contains("hidden"));
        if (hasOpenPopover) {
          closeAllStudioPopovers();
        }
      }
      if (state.isPresenterView) {
        if (ev.key === "Escape") {
          ev.preventDefault();
          exitPresenterView();
        } else if (ev.key === "ArrowRight" || ev.key === " " || ev.key === "PageDown") {
          ev.preventDefault();
          stepPresenterSlide(1);
        } else if (ev.key === "ArrowLeft" || ev.key === "PageUp") {
          ev.preventDefault();
          stepPresenterSlide(-1);
        }
        return;
      }

      if (state.isPresenting) {
        if (ev.key === "Escape") {
          ev.preventDefault();
          exitSlideshow();
        } else if (ev.key === "ArrowRight" || ev.key === " " || ev.key === "PageDown") {
          ev.preventDefault();
          stepPresentSlide(1);
        } else if (ev.key === "ArrowLeft" || ev.key === "PageUp") {
          ev.preventDefault();
          stepPresentSlide(-1);
        }
        return;
      }

      if (ev.key === "F5") {
        ev.preventDefault();
        enterSlideshow();
        return;
      }

      if (isEditableTextTarget(ev.target)) {
        return;
      }

      const mod = ev.ctrlKey || ev.metaKey;
      const keyLow = String(ev.key || "").toLowerCase();
      const hasSelection = getSelectedBoxRecords().length > 0;
      if (mod && keyLow === "z" && !ev.shiftKey) {
        ev.preventDefault();
        undo();
      } else if ((mod && keyLow === "y") || (mod && ev.shiftKey && keyLow === "z")) {
        ev.preventDefault();
        redo();
      } else if (mod && keyLow === "d" && hasSelection) {
        ev.preventDefault();
        duplicateSelectedBox();
      } else if (
        (ev.key === "ArrowUp" || ev.key === "ArrowDown" || ev.key === "ArrowLeft" || ev.key === "ArrowRight") &&
        hasSelection
      ) {
        ev.preventDefault();
        const step = ev.shiftKey ? 2 : 0.5;
        const dx = ev.key === "ArrowLeft" ? -step : ev.key === "ArrowRight" ? step : 0;
        const dy = ev.key === "ArrowUp" ? -step : ev.key === "ArrowDown" ? step : 0;
        nudgeSelectedBox(dx, dy);
      } else if ((ev.key === "Delete" || ev.key === "Backspace") && hasSelection) {
        ev.preventDefault();
        deleteSelectedElement();
      } else if (ev.key === "Escape" && hasSelection) {
        setSelectedBoxKeys([]);
        renderSlidePreview();
        syncElementFormatBar();
      }
    });

    document.addEventListener("fullscreenchange", () => {
      if (!document.fullscreenElement && state.isPresenting) {
        exitSlideshow();
      }
    });

    if (el.undoBtn) el.undoBtn.addEventListener("click", undo);
    if (el.redoBtn) el.redoBtn.addEventListener("click", redo);

    if (el.projectsMenuBtn) {
      el.projectsMenuBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleProjectsPopover();
      });
    }

    if (el.deckTitleInput) {
      el.deckTitleInput.addEventListener("input", () => {
        const deck = getActiveProject();
        if (!deck) return;
        pushHistoryDebounced();
        deck.title = el.deckTitleInput.value;
        scheduleAutosave();
        renderProjectsList();
      });
    }

    if (el.newProjectBtn) {
      el.newProjectBtn.addEventListener("click", createNewProject);
    }

    if (el.openAiModalBtn) {
      el.openAiModalBtn.addEventListener("click", openAiModal);
    }
    if (el.closeAiModalBtn) {
      el.closeAiModalBtn.addEventListener("click", closeAiModal);
    }
    if (el.aiModal) {
      el.aiModal.addEventListener("click", (ev) => {
        if (ev.target === el.aiModal) closeAiModal();
      });
    }

    const toggleWebPref = () => {
      state.aiWebSearch = !state.aiWebSearch;
      saveAiTogglePrefs();
      syncAiTogglesUI();
    };
    const toggleThinkPref = (selectEl) => {
      const selectedModel = selectEl ? selectEl.value : "ilkor-flash";
      if (isFlashLiteModel(selectedModel)) {
        return;
      }
      const nextVal = !resolveEffectiveSlidesThinkFlag(selectedModel);
      state.aiThinkExplicit = nextVal;
      state.aiThink = nextVal;
      saveAiTogglePrefs();
      syncAiTogglesUI();
    };

    if (el.aiModelSelect) {
      el.aiModelSelect.addEventListener("change", () => {
        syncAllStudioPickers();
        syncAiTogglesUI();
      });
    }
    if (el.improveModelSelect) {
      el.improveModelSelect.addEventListener("change", () => {
        syncAllStudioPickers();
        syncAiTogglesUI();
      });
    }
    if (el.aiCountSelect) {
      el.aiCountSelect.addEventListener("change", syncSlideCountTrigger);
    }
    if (el.aiModelTrigger) {
      el.aiModelTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleStudioPopover(el.aiModelTrigger, el.aiModelPopover, () => {
          renderModelPopover(
            el.aiModelPopover,
            el.aiModelSelect,
            el.aiModelTrigger,
            el.aiModelLabel,
            el.aiModelTier
          );
        });
      });
    }
    if (el.improveModelTrigger) {
      el.improveModelTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleStudioPopover(el.improveModelTrigger, el.improveModelPopover, () => {
          renderModelPopover(
            el.improveModelPopover,
            el.improveModelSelect,
            el.improveModelTrigger,
            el.improveModelLabel,
            el.improveModelTier
          );
        });
      });
    }
    if (el.aiCountTrigger) {
      el.aiCountTrigger.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleStudioPopover(el.aiCountTrigger, el.aiCountPopover, renderSlideCountPopover);
      });
    }
    if (el.aiWebBtn) {
      el.aiWebBtn.addEventListener("click", toggleWebPref);
    }
    if (el.improveWebBtn) {
      el.improveWebBtn.addEventListener("click", toggleWebPref);
    }
    if (el.aiThinkBtn) {
      el.aiThinkBtn.addEventListener("click", () => toggleThinkPref(el.aiModelSelect));
    }
    if (el.improveThinkBtn) {
      el.improveThinkBtn.addEventListener("click", () => toggleThinkPref(el.improveModelSelect));
    }
    if (el.aiThinkingDepthBtn) {
      el.aiThinkingDepthBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const modalModel = el.aiModelSelect ? el.aiModelSelect.value : "ilkor-flash";
        if (isFlashLiteModel(modalModel)) return;
        toggleStudioPopover(el.aiThinkingDepthBtn, el.aiThinkingDepthPopover, () => {
          renderThinkingDepthPopover(el.aiThinkingDepthPopover, el.aiModelSelect);
        });
      });
    }
    if (el.improveThinkingDepthBtn) {
      el.improveThinkingDepthBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const improveModel = el.improveModelSelect ? el.improveModelSelect.value : "ilkor-flash";
        if (isFlashLiteModel(improveModel)) return;
        toggleStudioPopover(el.improveThinkingDepthBtn, el.improveThinkingDepthPopover, () => {
          renderThinkingDepthPopover(el.improveThinkingDepthPopover, el.improveModelSelect);
        });
      });
    }
    window.addEventListener("ilkor:langchange", () => {
      syncAllStudioPickers();
      syncAiTogglesUI();
    });
    window.addEventListener("resize", closeAllStudioPopovers);

    if (el.presentBtn) {
      el.presentBtn.addEventListener("click", enterSlideshow);
    }
    if (el.presenterViewBtn) {
      el.presenterViewBtn.addEventListener("click", enterPresenterView);
    }
    if (el.presenterPrevBtn) {
      el.presenterPrevBtn.addEventListener("click", () => stepPresenterSlide(-1));
    }
    if (el.presenterNextBtn) {
      el.presenterNextBtn.addEventListener("click", () => stepPresenterSlide(1));
    }
    if (el.presenterExitBtn) {
      el.presenterExitBtn.addEventListener("click", exitPresenterView);
    }
    if (el.presenterTimerToggleBtn) {
      el.presenterTimerToggleBtn.addEventListener("click", togglePresenterTimer);
    }
    if (el.presenterTimerResetBtn) {
      el.presenterTimerResetBtn.addEventListener("click", resetPresenterTimer);
    }
    if (el.presenterFontDecBtn) {
      el.presenterFontDecBtn.addEventListener("click", () => {
        state.presenterNotesFontPx = Math.max(12, state.presenterNotesFontPx - 2);
        renderPresenterViewSlide(false);
      });
    }
    if (el.presenterFontIncBtn) {
      el.presenterFontIncBtn.addEventListener("click", () => {
        state.presenterNotesFontPx = Math.min(34, state.presenterNotesFontPx + 2);
        renderPresenterViewSlide(false);
      });
    }
    if (el.presentPrevBtn) {
      el.presentPrevBtn.addEventListener("click", () => stepPresentSlide(-1));
    }
    if (el.presentNextBtn) {
      el.presentNextBtn.addEventListener("click", () => stepPresentSlide(1));
    }
    if (el.presentExitBtn) {
      el.presentExitBtn.addEventListener("click", exitSlideshow);
    }
    if (el.presentCanvas) {
      el.presentCanvas.addEventListener("click", () => stepPresentSlide(1));
    }
    if (el.presentOverlay) {
      el.presentOverlay.addEventListener("mousemove", bumpPresentHudActivity);
    }

    if (el.exportPptxBtn) {
      el.exportPptxBtn.addEventListener("click", handleExportPptx);
    }
    if (el.exportMenuPptxBtn) {
      el.exportMenuPptxBtn.addEventListener("click", handleExportPptx);
    }
    if (el.exportMenuBtn) {
      el.exportMenuBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleExportMenu();
      });
    }
    if (el.exportPdfBtn) {
      el.exportPdfBtn.addEventListener("click", handleExportPdf);
    }
    if (el.exportPngBtn) {
      el.exportPngBtn.addEventListener("click", handleExportPng);
    }

    el.ribbonTabs.forEach((btn) => {
      btn.addEventListener("click", () => {
        switchRibbonTab(btn.dataset.ribbonTab || "home");
      });
    });
    el.inspTabs.forEach((btn) => {
      btn.addEventListener("click", () => {
        switchInspectorTab(btn.dataset.inspTab || "style");
      });
    });

    if (el.ribbonNewSlideBtn) {
      el.ribbonNewSlideBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleRibbonNewSlideMenu();
      });
    }
    el.ribbonAddLayoutBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const deck = getActiveProject();
        if (!deck) return;
        const layoutType = btn.dataset.ribbonAddLayout || "bullets";
        const newSlide = createBlankSlide(layoutType, deck.slides.length + 1);
        toggleRibbonNewSlideMenu(false);
        insertSlidesIntoDeck([newSlide]);
      });
    });
    if (el.ribbonDupSlideBtn) {
      el.ribbonDupSlideBtn.addEventListener("click", duplicateActiveSlide);
    }
    if (el.ribbonDelSlideBtn) {
      el.ribbonDelSlideBtn.addEventListener("click", deleteActiveSlide);
    }

    if (el.openChartImportBtn) {
      el.openChartImportBtn.addEventListener("click", openChartImportModal);
    }
    if (el.ribbonImportChartsBtn) {
      el.ribbonImportChartsBtn.addEventListener("click", openChartImportModal);
    }
    if (el.closeImportModalBtn) {
      el.closeImportModalBtn.addEventListener("click", closeChartImportModal);
    }
    if (el.importModal) {
      el.importModal.addEventListener("click", (ev) => {
        if (ev.target === el.importModal) closeChartImportModal();
      });
    }

    if (el.addTextElBtn) {
      el.addTextElBtn.addEventListener("click", addTextElement);
    }
    if (el.addMiniTableBtn) {
      el.addMiniTableBtn.addEventListener("click", addMiniTableElement);
    }
    if (el.addShapeElBtn) {
      el.addShapeElBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleShapeMenu();
      });
    }
    el.addShapeItems.forEach((btn) => {
      btn.addEventListener("click", () => {
        toggleShapeMenu(false);
        addShapeElement(btn.dataset.addShape || "rounded_card");
      });
    });
    if (el.addImageElBtn) {
      el.addImageElBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleImageMenu();
      });
    }
    if (el.imgUploadBtn && el.imageFileInput) {
      el.imgUploadBtn.addEventListener("click", () => {
        toggleImageMenu(false);
        el.imageFileInput.value = "";
        el.imageFileInput.click();
      });
      el.imageFileInput.addEventListener("change", () => {
        const file = el.imageFileInput.files && el.imageFileInput.files[0];
        if (file) handleUploadedImageFile(file);
      });
    }
    if (el.imgFromChartsBtn) {
      el.imgFromChartsBtn.addEventListener("click", () => {
        toggleImageMenu(false);
        openChartImportModal();
      });
    }

    if (el.fmtFontFamily) {
      el.fmtFontFamily.addEventListener("change", () => {
        const fam = el.fmtFontFamily.value || "";
        updateSelectedElement((item) => {
          item.fontFamily = fam;
        });
      });
    }
    if (el.fmtFontSize) {
      el.fmtFontSize.addEventListener("change", () => {
        const n = Number(el.fmtFontSize.value) || 16;
        updateSelectedElement((item) => {
          item.fontSize = n;
        });
      });
    }
    if (el.fmtBoldBtn) {
      el.fmtBoldBtn.addEventListener("click", () => {
        updateSelectedElement((item) => {
          item.bold = !item.bold;
        });
      });
    }
    if (el.fmtItalicBtn) {
      el.fmtItalicBtn.addEventListener("click", () => {
        updateSelectedElement((item) => {
          item.italic = !item.italic;
        });
      });
    }
    if (el.fmtUnderlineBtn) {
      el.fmtUnderlineBtn.addEventListener("click", () => {
        updateSelectedElement((item) => {
          item.underline = !item.underline;
        });
      });
    }
    if (el.fmtStrikeBtn) {
      el.fmtStrikeBtn.addEventListener("click", () => {
        updateSelectedElement((item) => {
          item.strikethrough = !item.strikethrough;
        });
      });
    }
    if (el.fmtCaseBtn) {
      el.fmtCaseBtn.addEventListener("click", toggleSelectedTextCase);
    }
    el.fmtAlignBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const al = btn.dataset.fmtAlign || "left";
        updateSelectedElement((item) => {
          item.align = al;
        });
      });
    });
    if (el.fmtColorText) {
      el.fmtColorText.addEventListener("input", () => {
        updateSelectedElement((item) => {
          item.color = el.fmtColorText.value;
        });
      });
    }
    if (el.fmtColorBg) {
      el.fmtColorBg.addEventListener("input", () => {
        updateSelectedElement((item) => {
          item.bgColor = el.fmtColorBg.value;
        });
      });
    }
    if (el.elFrontBtn) el.elFrontBtn.addEventListener("click", bringElementToFront);
    if (el.elForwardBtn) el.elForwardBtn.addEventListener("click", () => stepElementZ(1));
    if (el.elBackwardBtn) el.elBackwardBtn.addEventListener("click", () => stepElementZ(-1));
    if (el.elBackBtn) el.elBackBtn.addEventListener("click", sendElementToBack);
    if (el.elDupBtn) el.elDupBtn.addEventListener("click", duplicateSelectedBox);
    if (el.elDelBtn) el.elDelBtn.addEventListener("click", deleteSelectedElement);

    el.alignBoxBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        alignSelectedBoxes(btn.dataset.alignBox || "left");
      });
    });
    el.distributeBoxBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        distributeSelectedBoxes(btn.dataset.distributeBox || "horiz");
      });
    });
    if (el.toggleGridBtn) {
      el.toggleGridBtn.addEventListener("click", () => {
        state.showGrid = !state.showGrid;
        applyCanvasViewOptions();
      });
    }
    if (el.toggleGuidesBtn) {
      el.toggleGuidesBtn.addEventListener("click", () => {
        state.showCenterGuides = !state.showCenterGuides;
        applyCanvasViewOptions();
      });
    }
    if (el.zoomSelect) {
      el.zoomSelect.addEventListener("change", () => {
        state.canvasZoom = el.zoomSelect.value || "fit";
        applyCanvasViewOptions();
      });
    }

    if (el.addSlideMenuBtn) {
      el.addSlideMenuBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleAddLayoutMenu();
      });
    }

    el.addLayoutBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const deck = getActiveProject();
        if (!deck) return;
        const layoutType = btn.dataset.addLayout || "bullets";
        const newSlide = createBlankSlide(layoutType, deck.slides.length + 1);
        toggleAddLayoutMenu(false);
        insertSlidesIntoDeck([newSlide]);
      });
    });

    const applyThemeScope = (scope) => {
      state.themeScope = scope;
      renderThemeSwatches();
    };
    const applyCurrentThemeToAllSlides = () => {
      const deck = getActiveProject();
      const slide = getActiveSlide();
      if (!deck || !slide) return;
      pushHistory();
      const targetKey = getEffectiveSlideThemeKey(slide, deck);
      deck.theme = targetKey;
      deck.slides.forEach((s) => {
        delete s.theme;
      });
      scheduleAutosave();
      renderThemeSwatches();
      renderSlidesList();
      renderSlidePreview();
    };

    if (el.themeScopeSlideBtn) {
      el.themeScopeSlideBtn.addEventListener("click", () => applyThemeScope("slide"));
    }
    if (el.themeScopeDeckBtn) {
      el.themeScopeDeckBtn.addEventListener("click", () => applyThemeScope("deck"));
    }
    if (el.ribbonOpenThemesBtn) {
      el.ribbonOpenThemesBtn.addEventListener("click", () => {
        switchInspectorTab("style");
        if (el.themeGrid) {
          el.themeGrid.scrollIntoView({ block: "nearest", behavior: "smooth" });
        }
      });
    }
    if (el.ribbonScopeSlideBtn) {
      el.ribbonScopeSlideBtn.addEventListener("click", () => applyThemeScope("slide"));
    }
    if (el.ribbonScopeDeckBtn) {
      el.ribbonScopeDeckBtn.addEventListener("click", () => applyThemeScope("deck"));
    }
    el.themeCatBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.themeCategory = btn.dataset.themeCat || "all";
        renderThemeSwatches();
      });
    });
    if (el.themeApplyAllBtn) {
      el.themeApplyAllBtn.addEventListener("click", applyCurrentThemeToAllSlides);
    }
    if (el.ribbonApplyAllBtn) {
      el.ribbonApplyAllBtn.addEventListener("click", applyCurrentThemeToAllSlides);
    }
    el.ribbonTransBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const slide = getActiveSlide();
        if (!slide) return;
        const nextTrans = btn.dataset.ribbonTransition || "none";
        if ((slide.transition || "none") === nextTrans) return;
        pushHistory();
        slide.transition = nextTrans;
        scheduleAutosave();
        renderThemeSwatches();
      });
    });
    if (el.transitionApplyAllBtn) {
      el.transitionApplyAllBtn.addEventListener("click", () => {
        const deck = getActiveProject();
        const slide = getActiveSlide();
        if (!deck || !slide) return;
        pushHistory();
        const targetTrans = slide.transition || "none";
        deck.slides.forEach((s) => {
          s.transition = targetTrans;
        });
        scheduleAutosave();
        showToast(tr("slides.trans_applied_all"));
      });
    }
    if (el.previewTransitionBtn) {
      el.previewTransitionBtn.addEventListener("click", () => {
        const slide = getActiveSlide();
        const key = (slide && slide.transition) || "none";
        playCanvasTransition(el.previewCanvas, key === "none" ? "fade" : key);
      });
    }
    if (el.themeResetSlideBtn) {
      el.themeResetSlideBtn.addEventListener("click", () => {
        const slide = getActiveSlide();
        if (!slide || !slide.theme) return;
        pushHistory();
        delete slide.theme;
        scheduleAutosave();
        renderThemeSwatches();
        renderSlidesList();
        renderSlidePreview();
      });
    }

    if (el.boxOpacityInput) {
      el.boxOpacityInput.addEventListener("input", () => {
        const v = clampNum(el.boxOpacityInput.value, 10, 100, 100);
        if (el.boxOpacityVal) el.boxOpacityVal.textContent = `${v}%`;
        updateSelectedElement((item) => {
          item.opacity = v;
        });
      });
    }
    if (el.boxRadiusInput) {
      el.boxRadiusInput.addEventListener("input", () => {
        const v = clampNum(el.boxRadiusInput.value, 0, 48, 0);
        if (el.boxRadiusVal) el.boxRadiusVal.textContent = `${v}px`;
        updateSelectedElement((item) => {
          item.borderRadius = v;
        });
      });
    }
    if (el.boxBorderWInput) {
      el.boxBorderWInput.addEventListener("change", () => {
        const bw = clampNum(el.boxBorderWInput.value, 0, 12, 0);
        updateSelectedElement((item) => {
          item.borderWidth = bw;
        });
      });
    }
    if (el.boxBorderColorInput) {
      el.boxBorderColorInput.addEventListener("input", () => {
        const col = el.boxBorderColorInput.value;
        updateSelectedElement((item) => {
          item.borderColor = col;
          if (!Number(item.borderWidth)) item.borderWidth = 1;
        });
      });
    }
    if (el.boxShadowCheck) {
      el.boxShadowCheck.addEventListener("change", () => {
        const checked = Boolean(el.boxShadowCheck.checked);
        updateSelectedElement((item) => {
          item.shadow = checked;
        });
      });
    }

    if (el.resetSlotLayoutBtn) {
      el.resetSlotLayoutBtn.addEventListener("click", resetSlideSlotLayout);
    }
    if (el.ribbonResetLayoutBtn) {
      el.ribbonResetLayoutBtn.addEventListener("click", resetSlideSlotLayout);
    }
    if (el.ungroupLayoutBtn) {
      el.ungroupLayoutBtn.addEventListener("click", ungroupSlideToFreeBlocks);
    }
    if (el.ribbonUngroupLayoutBtn) {
      el.ribbonUngroupLayoutBtn.addEventListener("click", ungroupSlideToFreeBlocks);
    }

    el.layoutButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const deck = getActiveProject();
        const cur = getActiveSlide();
        if (!deck || !cur) return;
        const nextType = btn.dataset.slideLayout || "bullets";
        if (nextType === cur.type) return;
        pushHistory();
        const fresh = createBlankSlide(nextType, state.activeSlideIndex + 1);
        fresh.title = nextType === "blank" ? "" : cur.title || fresh.title;
        fresh.speaker_notes = cur.speaker_notes || "";
        fresh.elements = Array.isArray(cur.elements) ? cur.elements : [];
        fresh.slot_overrides = {};
        if (cur.theme) fresh.theme = cur.theme;
        if (cur.transition) fresh.transition = cur.transition;
        setSelectedBoxKeys([]);
        deck.slides[state.activeSlideIndex] = normalizeSlideSpec(fresh);
        scheduleAutosave();
        syncSlideViewUI();
      });
    });

    el.aiQuickBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        runQuickAiAction(btn.dataset.aiQuick || "");
      });
    });

    if (el.notesToggleBtn && el.notesBody) {
      el.notesToggleBtn.addEventListener("click", () => {
        const open = el.notesBody.classList.contains("hidden");
        el.notesBody.classList.toggle("hidden", !open);
        el.notesToggleBtn.setAttribute("aria-expanded", String(open));
      });
    }

    const syncSlideNotesValue = (val, sourceEl) => {
      const slide = getActiveSlide();
      if (!slide) return;
      pushHistoryDebounced();
      slide.notes = val;
      slide.speaker_notes = val;
      if (el.notesInput && el.notesInput !== sourceEl) el.notesInput.value = val;
      if (el.inspNotesInput && el.inspNotesInput !== sourceEl) el.inspNotesInput.value = val;
      scheduleAutosave();
    };

    if (el.notesInput) {
      el.notesInput.addEventListener("input", () => {
        syncSlideNotesValue(el.notesInput.value, el.notesInput);
      });
    }
    if (el.inspNotesInput) {
      el.inspNotesInput.addEventListener("input", () => {
        syncSlideNotesValue(el.inspNotesInput.value, el.inspNotesInput);
      });
    }

    if (el.transferImageBtn) {
      el.transferImageBtn.addEventListener("click", () => {
        applyTransferPayload(state.pendingTransfer, "image");
        clearPendingTransferStorage();
      });
    }
    if (el.transferChartBtn) {
      el.transferChartBtn.addEventListener("click", () => {
        applyTransferPayload(state.pendingTransfer, "chart");
        clearPendingTransferStorage();
      });
    }
    if (el.transferTableBtn) {
      el.transferTableBtn.addEventListener("click", () => {
        applyTransferPayload(state.pendingTransfer, "table");
        clearPendingTransferStorage();
      });
    }
    if (el.transferBothBtn) {
      el.transferBothBtn.addEventListener("click", () => {
        applyTransferPayload(state.pendingTransfer, "both");
        clearPendingTransferStorage();
      });
    }
    if (el.transferDismissBtn) {
      el.transferDismissBtn.addEventListener("click", clearPendingTransferStorage);
    }

    if (el.aiForm) {
      el.aiForm.addEventListener("submit", handleGenerateDeckSubmit);
    }
    if (el.improveForm) {
      el.improveForm.addEventListener("submit", handleImproveSlideSubmit);
    }
  }

  async function bootstrap() {
    applyThemeFromStorage();
    loadAiTogglePrefs();
    if (typeof window.applyTranslations === "function") {
      window.applyTranslations(document);
    }
    document.title = tr("slides.page_title");
    syncAllStudioPickers();
    syncAiTogglesUI();
    bindEvents();
    fetchStudioModels();

    await resolveUserScopeKey();
    migrateLegacySlideProjectsIfNeeded();

    state.projects = readProjectsFromStorage();
    let activeId = "";
    try {
      activeId = localStorage.getItem(getScopedStorageKey(STORAGE_ACTIVE_PROJECT_KEY)) || "";
    } catch {
      activeId = "";
    }

    if (state.projects.length === 0) {
      const starter = createStarterDeck(currentLang());
      const firstProj = {
        id: generateProjectId(),
        updatedAt: Date.now(),
        ...starter,
        slides: starter.slides.map(normalizeSlideSpec),
      };
      state.projects = [firstProj];
      state.activeProjectId = firstProj.id;
      writeProjectsToStorage();
    } else {
      const found = state.projects.find((p) => p.id === activeId) || state.projects[0];
      found.slides = found.slides.map(normalizeSlideSpec);
      state.activeProjectId = found.id;
    }

    state.activeSlideIndex = 0;
    switchRibbonTab(state.activeRibbonTab);
    switchInspectorTab(state.activeInspTab);
    syncDeckUI();
    applyCanvasViewOptions();
    if (!checkPendingChatToSlidesTransfer()) {
      checkPendingTransfer();
    }
  }

  function checkPendingChatToSlidesTransfer() {
    const scopedKey = getScopedStorageKey(CHAT_TO_SLIDES_KEY);
    let raw = "";
    try {
      raw = localStorage.getItem(scopedKey) || "";
      if (!raw && state.userScopeKey === "guest") {
        raw = localStorage.getItem(CHAT_TO_SLIDES_KEY) || "";
      }
      if (raw) {
        localStorage.removeItem(scopedKey);
        if (state.userScopeKey === "guest") localStorage.removeItem(CHAT_TO_SLIDES_KEY);
      }
    } catch {
      raw = "";
    }
    if (!raw) return false;

    let payload = null;
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = null;
    }
    if (!payload || (!payload.content && !payload.prompt)) return false;

    createNewProject();
    const parts = [];
    if (payload.prompt) parts.push(`Topic / User Request: ${String(payload.prompt).trim()}`);
    if (payload.content) {
      parts.push(`Structure a clear presentation deck with key slides, KPIs/tables where helpful, and speaker_notes based on this AI response:\n\n${String(payload.content).trim()}`);
    }
    const topicText = parts.join("\n\n").slice(0, 6000);
    openAiModal();
    if (el.aiTopicInput) {
      el.aiTopicInput.value = topicText;
    }
    showToast(tr("slides.chat_transfer_generating"));
    handleGenerateDeckSubmit({ preventDefault() {} });
    return true;
  }

  bootstrap();
})();
