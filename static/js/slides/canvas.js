/* Ilkor AI — Presentation Studio: drag/resize-контейнеры, слоты макета, marquee-выделение и рендер канваса. */
"use strict";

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
