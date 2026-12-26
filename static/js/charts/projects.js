/* Ilkor AI — Chart Studio: проекты, изоляция по аккаунтам, автосохранение, отправка в Slides и трансфер из чата. */
"use strict";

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
