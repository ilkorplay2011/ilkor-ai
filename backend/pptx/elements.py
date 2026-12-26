"""Свободные элементы слайдов, макет blank и главная сборка PPTX (`build_pptx_bytes`)."""

from __future__ import annotations

import base64
import io
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from backend.pptx.themes import (
    MAX_FREE_ELEMENTS,
    MAX_SLIDES,
    PPTX_THEMES,
    SLIDE_HEIGHT_IN,
    SLIDE_WIDTH_IN,
    _DATA_URL_RE,
    _MAX_EMBEDDED_IMAGE_B64_CHARS,
    _MAX_EMBEDDED_IMAGE_BYTES,
    _MAX_EMBEDDED_IMAGE_PIXELS,
)
from backend.pptx.helpers import (
    _add_rect,
    _add_shape_with_style,
    _add_speaker_notes,
    _apply_fill_opacity,
    _clean_text,
    _parse_hex_rgb,
    _resolve_font_name,
    _set_cell_border,
    _set_run_font,
    _set_slide_bg,
    _strip_xml_illegal_chars,
    _to_float,
)
from backend.pptx.layouts import (
    _build_bullets_slide,
    _build_chart_slide,
    _build_kpi_slide,
    _build_quote_slide,
    _build_section_header_slide,
    _build_table_slide,
    _build_timeline_slide,
    _build_title_slide,
    _build_two_columns_slide,
    _normalize_table_data,
)

def _clamp_pct(val: Any, default: float, min_val: float = 0.0, max_val: float = 100.0) -> float:
    num = _to_float(val, default)
    return max(min_val, min(max_val, num))


def _decode_data_url_png_stream(src: Any) -> io.BytesIO | None:
    if not isinstance(src, str):
        return None
    raw = src.strip()
    match = _DATA_URL_RE.match(raw)
    if not match:
        return None
    b64_body = match.group(1).strip()
    if not b64_body or len(b64_body) > _MAX_EMBEDDED_IMAGE_B64_CHARS:
        return None
    try:
        raw_bytes = base64.b64decode(b64_body, validate=False)
        if not raw_bytes or len(raw_bytes) > _MAX_EMBEDDED_IMAGE_BYTES:
            return None
        with Image.open(io.BytesIO(raw_bytes)) as src_img:
            if src_img.width <= 0 or src_img.height <= 0 or (src_img.width * src_img.height) > _MAX_EMBEDDED_IMAGE_PIXELS:
                return None
            img = src_img.convert("RGBA") if src_img.mode not in ("RGB", "RGBA") else src_img.copy()
        out = io.BytesIO()
        img.save(out, format="PNG")
        out.seek(0)
        return out
    except Exception:
        return None


def _render_free_elements(slide: Any, elements: Any, theme: dict[str, Any]) -> None:
    """Отрисовывает свободные перетаскиваемые элементы поверх базового макета слайда."""
    if not isinstance(elements, list) or not elements:
        return

    align_map = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
    }

    for elem in elements[:MAX_FREE_ELEMENTS]:
        if not isinstance(elem, dict):
            continue
        kind = str(elem.get("kind") or elem.get("type") or "").strip().lower()
        x_pct = _clamp_pct(elem.get("x"), 10.0, 0.0, 96.0)
        y_pct = _clamp_pct(elem.get("y"), 15.0, 0.0, 96.0)
        w_pct = _clamp_pct(elem.get("w"), 30.0, 2.0, 100.0 - x_pct)
        h_pct = _clamp_pct(elem.get("h"), 15.0, 1.0, 100.0 - y_pct)

        left_in = (x_pct / 100.0) * SLIDE_WIDTH_IN
        top_in = (y_pct / 100.0) * SLIDE_HEIGHT_IN
        width_in = max(0.25, (w_pct / 100.0) * SLIDE_WIDTH_IN)
        height_in = max(0.06, (h_pct / 100.0) * SLIDE_HEIGHT_IN)

        if kind == "textbox":
            tb = slide.shapes.add_textbox(
                Inches(left_in),
                Inches(top_in),
                Inches(width_in),
                Inches(height_in),
            )
            bg_raw = str(elem.get("bgColor") or "").strip()
            if bg_raw and bg_raw.lower() != "transparent":
                tb.fill.solid()
                tb.fill.fore_color.rgb = _parse_hex_rgb(bg_raw, theme["surface"])
                _apply_fill_opacity(tb.fill, elem.get("opacity"))
            bw = _to_float(elem.get("borderWidth"), 0.0)
            if bw > 0:
                tb.line.color.rgb = _parse_hex_rgb(elem.get("borderColor"), theme["border"])
                tb.line.width = Pt(min(12.0, bw))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = Inches(0.08)
            tf.margin_right = Inches(0.08)
            tf.margin_top = Inches(0.05)
            tf.margin_bottom = Inches(0.05)

            align_key = str(elem.get("align") or "left").strip().lower()
            font_sz = max(9.0, min(72.0, _to_float(elem.get("fontSize"), 18.0)))
            color_rgb = _parse_hex_rgb(elem.get("color"), theme["text"])
            bold = bool(elem.get("bold", False))
            italic = bool(elem.get("italic", False))
            underline = bool(elem.get("underline", False))
            strike = bool(elem.get("strikethrough", False))
            font_name = elem.get("fontFamily")

            lines = _strip_xml_illegal_chars(str(elem.get("text") or "")).splitlines() or [""]
            for l_idx, line_str in enumerate(lines):
                p = tf.paragraphs[0] if l_idx == 0 else tf.add_paragraph()
                p.alignment = align_map.get(align_key, PP_ALIGN.LEFT)
                run = p.add_run()
                run.text = line_str
                _set_run_font(
                    run,
                    font_sz,
                    color_rgb,
                    bold=bold,
                    italic=italic,
                    underline=underline,
                    strikethrough=strike,
                    font_name=font_name,
                )

        elif kind == "shape":
            shape_kind = str(elem.get("shapeKind") or elem.get("subtype") or "round_rect").strip().lower()
            default_fill = theme["accent"] if shape_kind in ("badge", "line", "arrow_right") else theme["surface"]
            bg_raw = str(elem.get("bgColor") or "").strip()
            fill_rgb = None if bg_raw.lower() == "transparent" else _parse_hex_rgb(bg_raw, default_fill)
            border_raw = str(elem.get("borderColor") or "").strip()
            bw_raw = elem.get("borderWidth")
            border_width_pt = (
                _to_float(bw_raw, 1.0)
                if bw_raw is not None
                else (0.0 if shape_kind in ("line", "badge") and not border_raw else 1.0)
            )
            border_rgb = (
                None
                if border_width_pt <= 0 or (shape_kind in ("line", "badge") and not border_raw and bw_raw is None)
                else _parse_hex_rgb(border_raw, theme["border"])
            )
            opacity_pct = elem.get("opacity", 100)
            has_shadow = bool(elem.get("shadow", False))

            if shape_kind == "line":
                _add_shape_with_style(
                    slide,
                    MSO_SHAPE.RECTANGLE,
                    left_in,
                    top_in,
                    width_in,
                    max(0.04, min(0.25, height_in)),
                    fill_rgb or theme["accent"],
                    border_rgb=None,
                    border_width_pt=0.0,
                    opacity=opacity_pct,
                    shadow=has_shadow,
                )
            else:
                if shape_kind == "ellipse":
                    mso_type = MSO_SHAPE.OVAL
                    radius_ratio = None
                elif shape_kind == "arrow_right":
                    mso_type = MSO_SHAPE.RIGHT_ARROW
                    radius_ratio = None
                elif shape_kind == "rect":
                    mso_type = MSO_SHAPE.RECTANGLE
                    radius_ratio = None
                else:
                    mso_type = MSO_SHAPE.ROUNDED_RECTANGLE
                    raw_rad = _to_float(elem.get("borderRadius"), 20.0 if shape_kind == "badge" else 10.0)
                    radius_ratio = min(0.45, max(0.0, raw_rad / 80.0))

                shp = _add_shape_with_style(
                    slide,
                    mso_type,
                    left_in,
                    top_in,
                    width_in,
                    max(0.25, height_in),
                    fill_rgb,
                    border_rgb=border_rgb,
                    border_width_pt=border_width_pt,
                    radius_ratio=radius_ratio,
                    opacity=opacity_pct,
                    shadow=has_shadow,
                )
                txt = _strip_xml_illegal_chars(str(elem.get("text") or "")).strip()
                if txt:
                    tf = shp.text_frame
                    tf.word_wrap = True
                    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                    align_key = str(
                        elem.get("align") or ("center" if shape_kind in ("badge", "ellipse", "arrow_right") else "left")
                    ).strip().lower()
                    font_sz = max(9.0, min(64.0, _to_float(elem.get("fontSize"), 14.0)))
                    default_txt_rgb = (
                        theme["accent_text"] if shape_kind in ("badge", "arrow_right") else theme["text"]
                    )
                    txt_rgb = _parse_hex_rgb(elem.get("color"), default_txt_rgb)
                    p = tf.paragraphs[0]
                    p.alignment = align_map.get(align_key, PP_ALIGN.LEFT)
                    run = p.add_run()
                    run.text = txt
                    _set_run_font(
                        run,
                        font_sz,
                        txt_rgb,
                        bold=bool(elem.get("bold", shape_kind in ("badge", "arrow_right"))),
                        italic=bool(elem.get("italic", False)),
                        underline=bool(elem.get("underline", False)),
                        strikethrough=bool(elem.get("strikethrough", False)),
                        font_name=elem.get("fontFamily"),
                    )

        elif kind == "table":
            headers, rows = _normalize_table_data(elem)
            n_cols = len(headers)
            n_rows = 1 + len(rows)
            tbl_shape = slide.shapes.add_table(
                n_rows,
                n_cols,
                Inches(left_in),
                Inches(top_in),
                Inches(max(1.2, width_in)),
                Inches(max(0.6, height_in)),
            )
            tbl = tbl_shape.table
            tbl.first_row = True
            tbl.horz_banding = False
            col_w = max(0.3, width_in / max(1, n_cols))
            for ci in range(n_cols):
                tbl.columns[ci].width = Inches(col_w)
            row_h = max(0.22, height_in / max(1, n_rows))
            tbl.rows[0].height = Inches(row_h)
            border_hex = theme["border_hex"]
            font_sz = max(9.0, min(24.0, _to_float(elem.get("fontSize"), 12.0)))
            for ci, h_txt in enumerate(headers):
                cell = tbl.cell(0, ci)
                _set_cell_border(cell, border_hex)
                cell.fill.solid()
                cell.fill.fore_color.rgb = theme["table_header_bg"]
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = cell.text_frame.paragraphs[0]
                p.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.CENTER
                r = p.add_run()
                r.text = h_txt
                _set_run_font(r, font_sz, theme["table_header_text"], bold=True, font_name=elem.get("fontFamily"))
            for ri, r_vals in enumerate(rows, start=1):
                tbl.rows[ri].height = Inches(row_h)
                row_bg = theme["table_row_even"] if ri % 2 == 1 else theme["table_row_odd"]
                for ci, val in enumerate(r_vals):
                    cell = tbl.cell(ri, ci)
                    _set_cell_border(cell, border_hex)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = row_bg
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    p = cell.text_frame.paragraphs[0]
                    p.alignment = PP_ALIGN.LEFT
                    r = p.add_run()
                    r.text = val
                    _set_run_font(r, font_sz, theme["text"], font_name=elem.get("fontFamily"))

        elif kind == "image":
            img_stream = _decode_data_url_png_stream(elem.get("src"))
            if img_stream is not None:
                slide.shapes.add_picture(
                    img_stream,
                    Inches(left_in),
                    Inches(top_in),
                    width=Inches(width_in),
                    height=Inches(max(0.25, height_in)),
                )


def _build_blank_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    """Пустой свободный макет: только верхняя акцентная полоска, номер и свободные элементы."""
    _add_rect(slide, 0.0, 0.0, SLIDE_WIDTH_IN, 0.08, theme["accent"])
    foot = slide.shapes.add_textbox(Inches(11.7), Inches(7.04), Inches(1.1), Inches(0.32))
    ftf = foot.text_frame
    ftf.margin_left = Inches(0)
    ftf.margin_right = Inches(0)
    fp = ftf.paragraphs[0]
    fp.alignment = PP_ALIGN.RIGHT
    frun = fp.add_run()
    frun.text = f"{slide_index} / {total_slides}"
    _set_run_font(frun, 10, theme["muted"])


_SLIDE_BUILDERS = {
    "title": _build_title_slide,
    "section_header": _build_section_header_slide,
    "bullets": _build_bullets_slide,
    "two_columns": _build_two_columns_slide,
    "kpi": _build_kpi_slide,
    "timeline": _build_timeline_slide,
    "quote": _build_quote_slide,
    "table": _build_table_slide,
    "chart": _build_chart_slide,
    "blank": _build_blank_slide,
}


def build_pptx_bytes(payload: dict[str, Any]) -> bytes:
    """Генерирует бинарный файл ``.pptx`` из структуры презентации.

    Выбрасывает ``ValueError``, если ``payload`` некорректен или не содержит слайдов.
    """
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object.")

    raw_slides = payload.get("slides")
    if not isinstance(raw_slides, list) or not raw_slides:
        raise ValueError("Presentation must contain at least one slide.")
    if len(raw_slides) > MAX_SLIDES:
        raise ValueError(f"Presentation cannot exceed {MAX_SLIDES} slides.")

    deck_theme_key = str(payload.get("theme") or "dark_pro").strip().lower()
    deck_theme = PPTX_THEMES.get(deck_theme_key, PPTX_THEMES["dark_pro"])
    deck_title = _clean_text(payload.get("title"), "Ilkor AI Presentation")

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_WIDTH_IN)
    prs.slide_height = Inches(SLIDE_HEIGHT_IN)
    prs.core_properties.title = deck_title

    blank_layout = prs.slide_layouts[6]
    total_slides = len(raw_slides)

    for idx, raw_slide in enumerate(raw_slides, start=1):
        spec = raw_slide if isinstance(raw_slide, dict) else {}
        local_theme_key = _clean_text(spec.get("theme"), deck_theme_key).lower()
        slide_theme = PPTX_THEMES.get(local_theme_key, deck_theme)

        slide_type = str(spec.get("type") or "bullets").strip().lower()
        builder = _SLIDE_BUILDERS.get(slide_type, _build_bullets_slide)

        slide = prs.slides.add_slide(blank_layout)
        _set_slide_bg(slide, slide_theme["bg"])
        builder(slide, spec, slide_theme, idx, total_slides)
        _render_free_elements(slide, spec.get("elements"), slide_theme)
        slide_notes = _clean_text(spec.get("notes"), "") or _clean_text(spec.get("speaker_notes"), "")
        _add_speaker_notes(slide, slide_notes)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()

