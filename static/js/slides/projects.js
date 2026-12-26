/* Ilkor AI — Presentation Studio: проекты, изоляция по аккаунтам, undo/redo-история, темы и лента миниатюр. */
"use strict";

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
