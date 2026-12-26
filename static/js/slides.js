/* Ilkor AI — Presentation Studio (/slides): точка входа, меню ленты, привязка событий и инициализация. */
"use strict";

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

  const localProjects = readProjectsFromStorage();
  const syncedProjects = await syncStudioProjectsWithServer(
    "slides",
    localProjects,
    (p) => p.title || ""
  );
  state.projects = Array.isArray(syncedProjects)
    ? syncedProjects.filter((p) => p && typeof p === "object" && p.id && Array.isArray(p.slides))
    : localProjects;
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
    persistSlideProjectToServer(firstProj);
  } else {
    const found = state.projects.find((p) => p.id === activeId) || state.projects[0];
    found.slides = found.slides.map(normalizeSlideSpec);
    state.activeProjectId = found.id;
    writeProjectsToStorage();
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
