/* Ilkor AI — Presentation Studio: экспорт PPTX/PNG/PDF, Canvas2D-рендер, показ слайдов и режим докладчика. */
"use strict";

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
