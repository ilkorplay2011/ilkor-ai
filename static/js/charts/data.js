/* Ilkor AI — Chart Studio: редактор таблицы, CSV/TSV-парсинг, палитры, настройки и синхронизация с Python-кодом. */
"use strict";

function createDeleteIconSvg() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ui-icon ui-icon-xs");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.75");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M18 6 6 18M6 6l12 12");
  svg.appendChild(path);
  return svg;
}

function renderTable() {
  if (!el.tableHead || !el.tableBody) return;

  el.tableHead.innerHTML = "";
  const headRow = document.createElement("tr");
  const canDelCol = state.table.headers.length > 2;

  state.table.headers.forEach((headerVal, colIdx) => {
    const th = document.createElement("th");
    const wrap = document.createElement("div");
    wrap.className = "charts-th-wrap";

    const input = document.createElement("input");
    input.type = "text";
    input.className = "charts-col-input";
    input.value = String(headerVal ?? "");
    input.placeholder = `${tr("charts.col_placeholder")} ${colIdx + 1}`;
    input.dataset.kind = "header";
    input.dataset.col = String(colIdx);
    input.addEventListener("input", () => {
      state.table.headers[colIdx] = input.value;
      renderSeriesColorPickers();
      onBuilderMutated();
    });

    const delColBtn = document.createElement("button");
    delColBtn.type = "button";
    delColBtn.className = "charts-del-btn";
    delColBtn.disabled = !canDelCol;
    delColBtn.title = tr("charts.remove_col");
    delColBtn.setAttribute("aria-label", tr("charts.remove_col"));
    delColBtn.appendChild(createDeleteIconSvg());
    delColBtn.addEventListener("click", () => {
      if (state.table.headers.length <= 2) return;
      state.table.headers.splice(colIdx, 1);
      state.table.rows.forEach((row) => {
        row.splice(colIdx, 1);
      });
      if (colIdx > 0 && state.settings.chartType !== "pie" && state.settings.chartType !== "donut") {
        state.settings.seriesColors.splice(colIdx - 1, 1);
      }
      syncSeriesColors(false);
      renderSeriesColorPickers();
      renderTable();
      onBuilderMutated();
    });

    wrap.appendChild(input);
    wrap.appendChild(delColBtn);
    th.appendChild(wrap);
    headRow.appendChild(th);
  });

  const actTh = document.createElement("th");
  actTh.className = "charts-row-act-col";
  headRow.appendChild(actTh);
  el.tableHead.appendChild(headRow);

  el.tableBody.innerHTML = "";
  const canDelRow = state.table.rows.length > 1;
  state.table.rows.forEach((row, rowIdx) => {
    const trEl = document.createElement("tr");
    state.table.headers.forEach((_, colIdx) => {
      const td = document.createElement("td");
      const input = document.createElement("input");
      input.type = "text";
      input.className = "charts-cell-input";
      input.value = String(row[colIdx] ?? "");
      input.placeholder =
        colIdx === 0
          ? `${tr("charts.table_row_prefix")} ${rowIdx + 1}`
          : tr("charts.cell_placeholder");
      input.dataset.kind = "cell";
      input.dataset.row = String(rowIdx);
      input.dataset.col = String(colIdx);
      input.addEventListener("input", () => {
        state.table.rows[rowIdx][colIdx] = input.value;
        if (colIdx === 0) {
          renderSeriesColorPickers();
        }
        onBuilderMutated();
      });
      td.appendChild(input);
      trEl.appendChild(td);
    });

    const actTd = document.createElement("td");
    actTd.className = "charts-row-act-cell";
    const delRowBtn = document.createElement("button");
    delRowBtn.type = "button";
    delRowBtn.className = "charts-del-btn";
    delRowBtn.disabled = !canDelRow;
    delRowBtn.title = tr("charts.remove_row");
    delRowBtn.setAttribute("aria-label", tr("charts.remove_row"));
    delRowBtn.appendChild(createDeleteIconSvg());
    delRowBtn.addEventListener("click", () => {
      if (state.table.rows.length <= 1) return;
      state.table.rows.splice(rowIdx, 1);
      if (state.settings.chartType === "pie" || state.settings.chartType === "donut") {
        state.settings.seriesColors.splice(rowIdx, 1);
      }
      syncSeriesColors(false);
      renderSeriesColorPickers();
      renderTable();
      onBuilderMutated();
    });
    actTd.appendChild(delRowBtn);
    trEl.appendChild(actTd);
    el.tableBody.appendChild(trEl);
  });
}

function parseDelimitedLine(line, delimiter) {
  const out = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (inQuotes) {
      if (ch === '"') {
        if (i + 1 < line.length && line[i + 1] === '"') {
          cur += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        cur += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === delimiter) {
      out.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

function parseDelimitedGrid(rawText) {
  const normalized = String(rawText || "")
    .replace(/^\uFEFF/, "")
    .replace(/\r\n/g, "\n")
    .replace(/\r/g, "\n")
    .trimEnd();
  if (!normalized) return [];
  const lines = normalized.split("\n").filter((l) => l.trim().length > 0);
  if (lines.length === 0) return [];
  const sample = lines[0];
  let delimiter = "\t";
  if (!sample.includes("\t")) {
    const semiCount = (sample.match(/;/g) || []).length;
    const commaCount = (sample.match(/,/g) || []).length;
    delimiter = semiCount > commaCount ? ";" : ",";
  }
  return lines.map((line) => parseDelimitedLine(line, delimiter));
}

function looksLikeHeaderRow(firstRow, secondRow) {
  if (!Array.isArray(firstRow) || !Array.isArray(secondRow)) return false;
  if (firstRow.length < 2 || secondRow.length < 2) return false;
  const secondHasNumbers = secondRow
    .slice(1)
    .some((v) => /^-?\d+(?:[.,]\d+)?$/.test(String(v || "").trim()));
  const firstSeriesAreLabels = firstRow
    .slice(1)
    .every((v) => !/^-?\d+(?:[.,]\d+)?$/.test(String(v || "").trim()));
  return secondHasNumbers && firstSeriesAreLabels;
}

function handleTablePaste(event) {
  const target = event.target;
  if (!target || target.tagName !== "INPUT") return;
  const text = event.clipboardData ? event.clipboardData.getData("text/plain") : "";
  if (!text || (!text.includes("\n") && !text.includes("\t") && !text.includes(",") && !text.includes(";"))) {
    return;
  }

  const matrix = parseDelimitedGrid(text);
  if (matrix.length === 0 || (matrix.length === 1 && matrix[0].length <= 1)) {
    return;
  }

  event.preventDefault();
  const isHeaderTarget = target.dataset.kind === "header";
  const startCol = Math.max(0, Number(target.dataset.col || 0));
  const startRow = isHeaderTarget ? 0 : Math.max(0, Number(target.dataset.row || 0));
  const maxPasteWidth = Math.max(...matrix.map((r) => r.length));
  const neededCols = Math.max(2, state.table.headers.length, startCol + maxPasteWidth);

  while (state.table.headers.length < neededCols) {
    state.table.headers.push(`${tr("charts.table_col_prefix")} ${state.table.headers.length}`);
    state.table.rows.forEach((r) => r.push("0"));
  }

  let dataStartIdx = 0;
  if (
    isHeaderTarget ||
    (startRow === 0 && startCol === 0 && matrix.length >= 2 && looksLikeHeaderRow(matrix[0], matrix[1]))
  ) {
    matrix[0].forEach((val, offset) => {
      state.table.headers[startCol + offset] = val;
    });
    dataStartIdx = 1;
  }

  const bodyRows = matrix.slice(dataStartIdx);
  const bodyBaseRow = isHeaderTarget ? 0 : startRow;
  while (state.table.rows.length < bodyBaseRow + bodyRows.length) {
    state.table.rows.push(new Array(state.table.headers.length).fill(""));
  }

  bodyRows.forEach((rowVals, rOffset) => {
    const targetRowIdx = bodyBaseRow + rOffset;
    rowVals.forEach((val, cOffset) => {
      state.table.rows[targetRowIdx][startCol + cOffset] = val;
    });
  });

  syncSeriesColors(false);
  renderSeriesColorPickers();
  renderTable();
  onBuilderMutated();
  showToast(tr("charts.pasted_rows", { rows: bodyRows.length || matrix.length }));
}

function handleCsvFileSelected(event) {
  const input = event.target;
  const file = input && input.files && input.files[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = () => {
    try {
      const matrix = parseDelimitedGrid(String(reader.result || ""));
      if (matrix.length === 0) {
        showToast(tr("charts.csv_import_error"));
        return;
      }
      const width = Math.max(2, ...matrix.map((r) => r.length));
      const padded = matrix.map((r) => {
        const copy = [...r];
        while (copy.length < width) copy.push("");
        return copy;
      });

      let nextHeaders;
      let nextRows;
      if (padded.length >= 2) {
        nextHeaders = padded[0].map((v, idx) => String(v || "").trim() || `${tr("charts.col_placeholder")} ${idx + 1}`);
        nextRows = padded.slice(1);
      } else {
        nextHeaders = padded[0].map((_, idx) => `${tr("charts.col_placeholder")} ${idx + 1}`);
        nextRows = [padded[0]];
      }

      state.table.headers = nextHeaders;
      state.table.rows = nextRows;
      syncSeriesColors(false);
      renderSeriesColorPickers();
      setCustomCodeMode(false);
      renderTable();
      syncCodeFromBuilder(true);
      showToast(tr("charts.csv_imported", { rows: nextRows.length }));
    } catch {
      showToast(tr("charts.csv_import_error"));
    } finally {
      input.value = "";
    }
  };
  reader.onerror = () => {
    input.value = "";
    showToast(tr("charts.csv_import_error"));
  };
  reader.readAsText(file, "utf-8");
}

function handleTransposeTable() {
  const fullGrid = [state.table.headers, ...state.table.rows];
  const rowCount = fullGrid.length;
  const colCount = Math.max(2, ...fullGrid.map((r) => r.length));
  const transposed = [];

  for (let c = 0; c < colCount; c += 1) {
    const nextRow = [];
    for (let r = 0; r < rowCount; r += 1) {
      nextRow.push(String((fullGrid[r] && fullGrid[r][c]) ?? ""));
    }
    transposed.push(nextRow);
  }

  let nextHeaders = transposed[0] || [tr("charts.col_placeholder") + " 1", tr("charts.col_placeholder") + " 2"];
  let nextRows = transposed.slice(1);
  while (nextHeaders.length < 2) {
    nextHeaders.push(`${tr("charts.table_col_prefix")} ${nextHeaders.length}`);
    nextRows.forEach((r) => r.push("0"));
  }
  if (nextRows.length === 0) {
    nextRows = [nextHeaders.map(() => "0")];
  }

  state.table.headers = nextHeaders;
  state.table.rows = nextRows;
  syncSeriesColors(false);
  renderSeriesColorPickers();
  renderTable();
  onBuilderMutated();
  showToast(tr("charts.table_transposed"));
}

function exportCsv() {
  const escapeCell = (val) => {
    const str = String(val ?? "");
    if (/[",\r\n]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };
  const allRows = [state.table.headers, ...state.table.rows];
  const csvContent = allRows.map((r) => r.map(escapeCell).join(",")).join("\r\n");
  const blob = new Blob([`\uFEFF${csvContent}`], { type: "text/csv;charset=utf-8;" });
  triggerBlobDownload(blob, "chart-data.csv");
  showToast(tr("charts.csv_exported"));
}

function getActivePaletteColors() {
  return PALETTES[state.settings.palette] || PALETTES.indigo;
}

function renderPaletteSwatches() {
  el.paletteButtons.forEach((btn) => {
    const colors = PALETTES[btn.dataset.palette] || PALETTES.indigo;
    const dots = btn.querySelectorAll(".charts-palette-dot");
    dots.forEach((dot, idx) => {
      dot.style.backgroundColor = colors[idx % colors.length];
    });
  });
}

function getColorItemsMeta() {
  const type = state.settings.chartType;
  if (type === "pie" || type === "donut") {
    return state.table.rows.map((r, idx) => String(r[0] || "").trim() || `${tr("charts.table_row_prefix")} ${idx + 1}`);
  }
  return state.table.headers.slice(1).map((h, idx) => String(h || "").trim() || `${tr("charts.table_col_prefix")} ${idx + 1}`);
}

function syncSeriesColors(resetToPalette = false) {
  const items = getColorItemsMeta();
  const palette = getActivePaletteColors();
  const needed = Math.max(1, items.length);
  if (resetToPalette || !Array.isArray(state.settings.seriesColors)) {
    state.settings.seriesColors = Array.from({ length: needed }, (_, i) => palette[i % palette.length]);
    return;
  }
  while (state.settings.seriesColors.length < needed) {
    const idx = state.settings.seriesColors.length;
    state.settings.seriesColors.push(palette[idx % palette.length]);
  }
  if (state.settings.seriesColors.length > needed) {
    state.settings.seriesColors.length = needed;
  }
}

function renderSeriesColorPickers() {
  if (!el.seriesColorsList) return;
  syncSeriesColors(false);
  const items = getColorItemsMeta();
  el.seriesColorsList.innerHTML = "";

  items.forEach((labelText, idx) => {
    const chip = document.createElement("label");
    chip.className = "charts-series-color-chip";

    const picker = document.createElement("input");
    picker.type = "color";
    picker.className = "charts-color-input";
    picker.value = state.settings.seriesColors[idx] || getActivePaletteColors()[idx % 5];
    picker.setAttribute("aria-label", tr("charts.series_color_aria", { name: labelText }));
    picker.addEventListener("input", () => {
      state.settings.seriesColors[idx] = picker.value;
      onBuilderMutated();
    });

    const nameSpan = document.createElement("span");
    nameSpan.className = "charts-series-color-name";
    nameSpan.textContent = labelText;
    nameSpan.title = labelText;

    chip.appendChild(picker);
    chip.appendChild(nameSpan);
    el.seriesColorsList.appendChild(chip);
  });
}

function isHexColorDark(hexStr) {
  const clean = String(hexStr || "").replace("#", "");
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return false;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance < 0.5;
}

function resolveCanvasAppearance() {
  const mode = state.settings.canvasBgMode || "auto";
  const appTheme = document.documentElement.getAttribute("data-theme") || "cream";
  let figBg = "#ffffff";
  let axBg = "#ffffff";
  let darkMode = false;

  if (mode === "dark") {
    figBg = "#0f172a";
    axBg = "#111827";
    darkMode = true;
  } else if (mode === "custom") {
    figBg = /^#[0-9a-fA-F]{6}$/.test(state.settings.canvasCustomBg)
      ? state.settings.canvasCustomBg
      : "#f8fafc";
    axBg = figBg;
    darkMode = isHexColorDark(figBg);
  } else if (mode === "auto") {
    if (appTheme === "cream") {
      figBg = "#faf9f6";
      axBg = "#faf9f6";
      darkMode = false;
    } else if (appTheme === "light") {
      figBg = "#ffffff";
      axBg = "#ffffff";
      darkMode = false;
    } else {
      figBg = "#0f172a";
      axBg = "#111827";
      darkMode = true;
    }
  }

  const defaultText = darkMode ? "#e2e8f0" : "#111827";
  const defaultGrid = darkMode ? "#334155" : "#e2e8f0";
  const defaultSpine = darkMode ? "#475569" : "#cbd5e1";
  const customGrid = /^#[0-9a-fA-F]{6}$/.test(state.settings.gridColor)
    ? state.settings.gridColor
    : "";

  return {
    figBg,
    axBg,
    textColor: defaultText,
    gridColor: customGrid || defaultGrid,
    spineColor: customGrid || defaultSpine,
    defaultGridPickerVal: customGrid || defaultSpine,
  };
}

function syncSettingsUI() {
  el.templateButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.template === state.activeTemplate);
  });
  el.typeButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.chartType === state.settings.chartType);
  });
  el.paletteButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.palette === state.settings.palette);
  });
  el.canvasBgButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.canvasBg === state.settings.canvasBgMode);
  });
  if (el.canvasBgColorInput) {
    el.canvasBgColorInput.classList.toggle("hidden", state.settings.canvasBgMode !== "custom");
    el.canvasBgColorInput.value = state.settings.canvasCustomBg || "#f8fafc";
  }
  const appearance = resolveCanvasAppearance();
  if (el.gridColorInput) {
    el.gridColorInput.value = appearance.defaultGridPickerVal;
  }
  const safeAlpha = Math.max(20, Math.min(100, Number(state.settings.fillAlpha) || 85));
  if (el.alphaRangeInput) {
    el.alphaRangeInput.value = String(safeAlpha);
  }
  if (el.alphaValueEl) {
    el.alphaValueEl.textContent = `${safeAlpha}%`;
  }
  el.aspectButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.aspect === state.settings.aspectRatio);
  });
  if (el.titleInput) el.titleInput.value = state.settings.title;
  if (el.xlabelInput) el.xlabelInput.value = state.settings.xlabel;
  if (el.ylabelInput) el.ylabelInput.value = state.settings.ylabel;
  if (el.gridCheck) el.gridCheck.checked = Boolean(state.settings.grid);
  if (el.legendCheck) el.legendCheck.checked = Boolean(state.settings.legend);
  if (el.valuesCheck) el.valuesCheck.checked = Boolean(state.settings.values);
  if (el.logXCheck) el.logXCheck.checked = Boolean(state.settings.logX);
  if (el.logYCheck) el.logYCheck.checked = Boolean(state.settings.logY);
  if (el.trendCheck) el.trendCheck.checked = Boolean(state.settings.trendLine);
  renderSeriesColorPickers();
}

function loadTemplate(templateKey, shouldRender = true) {
  const templates = getLocalizedTemplates(currentLang());
  const tpl = templates[templateKey] || templates.sales;
  state.activeTemplate = templateKey;
  state.table.headers = [...tpl.headers];
  state.table.rows = tpl.rows.map((r) => [...r]);
  state.settings.chartType = tpl.chartType;
  state.settings.title = tpl.title;
  state.settings.xlabel = tpl.xlabel;
  state.settings.ylabel = tpl.ylabel;
  state.settings.palette = tpl.palette || "indigo";
  state.settings.grid = tpl.grid !== undefined ? Boolean(tpl.grid) : true;
  state.settings.legend = tpl.legend !== undefined ? Boolean(tpl.legend) : true;
  state.settings.values = tpl.values !== undefined ? Boolean(tpl.values) : false;
  state.settings.trendLine = tpl.trendLine !== undefined ? Boolean(tpl.trendLine) : false;
  state.settings.fillAlpha = tpl.fillAlpha !== undefined ? Number(tpl.fillAlpha) : 85;
  state.settings.logX = false;
  state.settings.logY = false;
  syncSeriesColors(true);
  setCustomCodeMode(false);
  syncSettingsUI();
  renderTable();
  if (shouldRender) {
    syncCodeFromBuilder(true);
    scheduleProjectAutosave();
  }
}

function parseNumericValue(rawVal) {
  const normalized = String(rawVal ?? "")
    .trim()
    .replace(/\s+/g, "")
    .replace(",", ".");
  if (!normalized) return null;
  const num = Number(normalized);
  return Number.isFinite(num) ? num : null;
}

function pyStr(text) {
  return JSON.stringify(String(text ?? ""));
}

function parsePythonLiteralValue(src, posRef) {
  const skipWs = () => {
    while (posRef.i < src.length) {
      if (/\s/.test(src[posRef.i])) {
        posRef.i += 1;
      } else if (src[posRef.i] === "#") {
        while (posRef.i < src.length && src[posRef.i] !== "\n") {
          posRef.i += 1;
        }
      } else {
        break;
      }
    }
  };
  skipWs();
  if (posRef.i >= src.length) return { ok: false };
  const ch = src[posRef.i];

  if (ch === "[" || ch === "(") {
    const closeCh = ch === "[" ? "]" : ")";
    posRef.i += 1;
    const items = [];
    skipWs();
    while (posRef.i < src.length && src[posRef.i] !== closeCh) {
      const parsed = parsePythonLiteralValue(src, posRef);
      if (!parsed.ok) return { ok: false };
      items.push(parsed.val);
      skipWs();
      if (src[posRef.i] === ",") {
        posRef.i += 1;
        skipWs();
      } else {
        break;
      }
    }
    skipWs();
    if (src[posRef.i] !== closeCh) return { ok: false };
    posRef.i += 1;
    return { ok: true, val: items };
  }

  if (ch === '"' || ch === "'") {
    const quote = ch;
    posRef.i += 1;
    let out = "";
    while (posRef.i < src.length) {
      const c = src[posRef.i];
      if (c === "\\") {
        posRef.i += 1;
        if (posRef.i >= src.length) break;
        const esc = src[posRef.i];
        if (esc === "n") out += "\n";
        else if (esc === "t") out += "\t";
        else out += esc;
        posRef.i += 1;
      } else if (c === quote) {
        posRef.i += 1;
        return { ok: true, val: out };
      } else {
        out += c;
        posRef.i += 1;
      }
    }
    return { ok: false };
  }

  const tail = src.slice(posRef.i);
  const numMatch = /^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/.exec(tail);
  if (numMatch) {
    posRef.i += numMatch[0].length;
    return { ok: true, val: Number(numMatch[0]) };
  }

  const kwMatch = /^(True|False|None)\b/.exec(tail);
  if (kwMatch) {
    posRef.i += kwMatch[0].length;
    return {
      ok: true,
      val: kwMatch[1] === "True" ? true : kwMatch[1] === "False" ? false : null,
    };
  }

  return { ok: false };
}

function extractPythonListAssignments(code) {
  const found = {};
  const assignRe = /(?:^|\r?\n)[ \t]*([A-Za-z_]\w*)\s*=\s*[\[(]/g;
  let match;
  while ((match = assignRe.exec(code)) !== null) {
    const varName = match[1];
    const startBracket = code.indexOf(match[0].slice(-1), match.index + match[1].length);
    if (startBracket === -1) continue;
    const parsed = parsePythonLiteralValue(code, { i: startBracket });
    if (parsed.ok && Array.isArray(parsed.val)) {
      found[varName] = parsed.val;
    }
  }
  return found;
}

function isScalarVal(v) {
  return typeof v === "string" || typeof v === "number" || typeof v === "boolean";
}

function trySyncTableFromPythonCode(code) {
  const vars = extractPythonListAssignments(String(code || ""));
  const xKeys = ["categories", "labels", "x_labels", "x", "months", "names", "items"];
  let xArr = null;
  for (const k of xKeys) {
    if (Array.isArray(vars[k]) && vars[k].length > 0 && vars[k].every(isScalarVal)) {
      xArr = vars[k].map((v) => String(v));
      break;
    }
  }

  let yHeaders = [];
  let yColumns = [];

  if (
    Array.isArray(vars.series_data) &&
    vars.series_data.length > 0 &&
    vars.series_data.every((arr) => Array.isArray(arr) && arr.every(isScalarVal))
  ) {
    yColumns = vars.series_data.map((arr) => arr.map((v) => String(v)));
    if (
      Array.isArray(vars.series_names) &&
      vars.series_names.length === yColumns.length &&
      vars.series_names.every(isScalarVal)
    ) {
      yHeaders = vars.series_names.map((v) => String(v));
    } else {
      yHeaders = yColumns.map((_, idx) => `${tr("charts.table_col_prefix")} ${idx + 1}`);
    }
  } else if (xArr) {
    const preferredY = ["values", "y", "y1", "y2", "data", "scores", "counts", "sales", "revenue", "profit", "sizes"];
    const seenVars = new Set();
    preferredY.forEach((k) => {
      if (
        Array.isArray(vars[k]) &&
        vars[k].length === xArr.length &&
        vars[k].every((v) => typeof v === "number")
      ) {
        seenVars.add(k);
        yHeaders.push(k);
        yColumns.push(vars[k].map((v) => String(v)));
      }
    });
    if (yColumns.length === 0) {
      Object.keys(vars).forEach((k) => {
        if (seenVars.has(k) || xKeys.includes(k) || k === "colors") return;
        if (
          Array.isArray(vars[k]) &&
          vars[k].length === xArr.length &&
          vars[k].every((v) => typeof v === "number")
        ) {
          yHeaders.push(k);
          yColumns.push(vars[k].map((v) => String(v)));
        }
      });
    }
  }

  if (!xArr || yColumns.length === 0) return false;

  const nextHeaders = [state.table.headers[0] || `${tr("charts.col_placeholder")} 1`, ...yHeaders];
  const nextRows = xArr.map((xVal, rIdx) => [
    xVal,
    ...yColumns.map((colArr) => (rIdx < colArr.length ? colArr[rIdx] : "0")),
  ]);

  const sameHeaders = JSON.stringify(nextHeaders) === JSON.stringify(state.table.headers);
  const sameRows = JSON.stringify(nextRows) === JSON.stringify(state.table.rows);
  if (sameHeaders && sameRows) return false;

  state.table.headers = nextHeaders;
  state.table.rows = nextRows;
  syncSeriesColors(false);
  renderSeriesColorPickers();
  renderTable();
  return true;
}
