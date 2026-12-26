/* Ilkor AI — Presentation Studio: панель инспектора, синхронизация деки, импорт графиков и трансфер. */
"use strict";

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
