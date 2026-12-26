/* Ilkor AI — Presentation Studio: SVG-диаграммы, выделение, свободные элементы, фигуры, выравнивание и снаппинг. */
"use strict";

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
