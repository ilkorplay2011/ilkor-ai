/* Ilkor AI — Общие константы и утилиты для Presentation Studio (/slides) и Chart Studio (/charts). */
"use strict";

const STORAGE_THEME_KEY = "ilkor_theme";
const LEGACY_THEME_KEY = "ilkor_ai_theme_v1";
const STORAGE_LANG_KEY = "ilkor_lang";
const STORAGE_SETTINGS_KEY = "ilkor_ai_settings_v1";
const TRANSFER_SLIDE_KEY = "ilkor_pending_slide_transfer";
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

function setSaveStatus(statusKey) {
  if (!el.saveStatusEl) return;
  if (!statusKey) {
    el.saveStatusEl.textContent = "";
    return;
  }
  el.saveStatusEl.textContent = tr(statusKey);
}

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

function normalizeThinkingLevel(rawLevel) {
  const val = String(rawLevel || "").trim().toLowerCase();
  return THINKING_DEPTH_OPTIONS.includes(val) ? val : "auto";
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

function isAuthenticatedStudioUser() {
  return Boolean(
    typeof state !== "undefined" &&
      state &&
      state.userScopeKey &&
      state.userScopeKey !== "guest"
  );
}

function studioResolveErrorMessage(errorCode, fallbackMessage = "") {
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

async function _studioApiFetchJson(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (!res.ok) {
    const errorCode = body && typeof body.error_code === "string" ? body.error_code.trim() : "";
    const rawMsg =
      (body && (body.error || body.detail)) || `HTTP ${res.status}`;
    const err = new Error(studioResolveErrorMessage(errorCode, String(rawMsg)));
    err.status = res.status;
    err.errorCode = errorCode;
    throw err;
  }
  return body;
}

async function studioApiListProjects(studioType) {
  const data = await _studioApiFetchJson(`/api/studios/${studioType}/projects`, {
    method: "GET",
  });
  return Array.isArray(data && data.projects) ? data.projects : [];
}

async function studioApiGetProject(studioType, projectId) {
  const data = await _studioApiFetchJson(
    `/api/studios/${studioType}/projects/${encodeURIComponent(projectId)}`,
    { method: "GET" }
  );
  return (data && data.project) || null;
}

async function studioApiSaveProject(studioType, projectId, title, projectObj) {
  return _studioApiFetchJson(
    `/api/studios/${studioType}/projects/${encodeURIComponent(projectId)}`,
    {
      method: "PUT",
      body: JSON.stringify({
        title: String(title || "").slice(0, 200),
        data: projectObj,
      }),
    }
  );
}

async function studioApiDeleteProject(studioType, projectId) {
  return _studioApiFetchJson(
    `/api/studios/${studioType}/projects/${encodeURIComponent(projectId)}`,
    { method: "DELETE" }
  );
}

async function syncStudioProjectsWithServer(studioType, localProjects, getTitleFn) {
  if (!isAuthenticatedStudioUser()) return null;
  try {
    const remoteMetaList = await studioApiListProjects(studioType);
    const remoteProjects = [];
    const remoteIds = new Set();

    for (const meta of remoteMetaList) {
      if (!meta || !meta.id) continue;
      remoteIds.add(meta.id);
      try {
        const full = await studioApiGetProject(studioType, meta.id);
        if (full && full.data && typeof full.data === "object") {
          const parsedUpdated = Date.parse(full.updated_at || "");
          remoteProjects.push({
            ...full.data,
            id: full.id,
            updatedAt: Number.isFinite(parsedUpdated)
              ? parsedUpdated
              : Number(full.data.updatedAt) || Date.now(),
          });
        }
      } catch {
        // Пропускаем повреждённый/недоступный элемент без падения всей загрузки
      }
    }

    // Одноразовая мягкая миграция локальных проектов, которых ещё нет на сервере
    const locals = Array.isArray(localProjects) ? localProjects : [];
    for (const loc of locals) {
      if (!loc || !loc.id || remoteIds.has(loc.id)) continue;
      try {
        const title = typeof getTitleFn === "function" ? getTitleFn(loc) : loc.title || loc.name || "";
        await studioApiSaveProject(studioType, loc.id, title, loc);
        remoteIds.add(loc.id);
        remoteProjects.push(loc);
      } catch {
        // Если локальный проект не прошёл лимит/офлайн — оставляем его в памяти и не ломаем загрузку
        remoteProjects.push(loc);
      }
    }

    remoteProjects.sort((a, b) => (Number(b.updatedAt) || 0) - (Number(a.updatedAt) || 0));
    return remoteProjects;
  } catch {
    return null;
  }
}
