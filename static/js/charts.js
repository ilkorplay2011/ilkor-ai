/* Ilkor AI — Chart Studio (/charts): точка входа, привязка событий и инициализация. */
"use strict";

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

  const localProjects = readProjectsFromStorage();
  const syncedProjects = await syncStudioProjectsWithServer(
    "charts",
    localProjects,
    (p) => p.name || (p.settings && p.settings.title) || ""
  );
  state.projects = Array.isArray(syncedProjects) ? syncedProjects : localProjects;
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
