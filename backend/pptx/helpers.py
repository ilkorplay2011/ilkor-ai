"""Вспомогательные функции XML, цветов, шрифтов, фигур, слотов и заметок python-pptx."""

from __future__ import annotations

from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt

from backend.pptx.themes import (
    FONT_NAME,
    SLIDE_HEIGHT_IN,
    SLIDE_WIDTH_IN,
    _HEX_COLOR_RE,
    _NUMERIC_TOKEN_RE,
    _XML_ILLEGAL_CTRL_RE,
)

def _parse_hex_rgb(value: Any, fallback: RGBColor) -> RGBColor:
    if isinstance(value, RGBColor):
        return value
    if not isinstance(value, str):
        return fallback
    match = _HEX_COLOR_RE.match(value.strip())
    if not match:
        return fallback
    hex_str = match.group(1)
    return RGBColor(int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))


def _to_float(value: Any, fallback: float = 0.0) -> float:
    if isinstance(value, bool):
        return fallback
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return fallback
    cleaned = text.replace(" ", "").replace("\u00a0", "").replace("%", "").replace("$", "")
    if "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return fallback


def _looks_numeric(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    text = str(value or "").strip()
    return bool(text and _NUMERIC_TOKEN_RE.match(text))


def _strip_xml_illegal_chars(value: str) -> str:
    return _XML_ILLEGAL_CTRL_RE.sub("", value or "")


def _clean_text(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = _strip_xml_illegal_chars(str(value)).strip()
    return text if text else fallback


def _set_slide_bg(slide: Any, rgb: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb


_FONT_MAP = {
    "inter": "Inter",
    "georgia": "Georgia",
    "jetbrains mono": "JetBrains Mono",
    "montserrat": "Montserrat",
    "calibri": "Calibri",
}


def _resolve_font_name(font_raw: Any) -> str:
    cleaned = str(font_raw or "").strip().lower()
    if not cleaned:
        return FONT_NAME
    return _FONT_MAP.get(cleaned, FONT_NAME)


def _apply_fill_opacity(fill_obj: Any, opacity_pct: Any) -> None:
    if opacity_pct is None:
        return
    pct = max(0.0, min(100.0, _to_float(opacity_pct, 100.0)))
    if pct >= 99.5:
        return
    fill_impl = getattr(fill_obj, "_fill", None)
    solid = getattr(fill_impl, "_solidFill", None) if fill_impl is not None else None
    if solid is None:
        x_pr = getattr(fill_obj, "_xPr", None)
        solid = x_pr.find(qn("a:solidFill")) if x_pr is not None else None
    if solid is None:
        return
    srgb = solid.find(qn("a:srgbClr"))
    if srgb is None:
        return
    old_alpha = srgb.find(qn("a:alpha"))
    if old_alpha is not None:
        srgb.remove(old_alpha)
    alpha_val = int(round(pct * 1000))
    alpha_el = parse_xml(f'<a:alpha {nsdecls("a")} val="{alpha_val}"/>')
    srgb.append(alpha_el)


def _add_shape_with_style(
    slide: Any,
    shape_type: MSO_SHAPE,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_rgb: RGBColor | None,
    border_rgb: RGBColor | None = None,
    border_width_pt: float = 1.0,
    radius_ratio: float | None = None,
    opacity: Any = 100,
    shadow: bool = False,
) -> Any:
    shape = slide.shapes.add_shape(
        shape_type,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    if fill_rgb is not None:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill_rgb
        _apply_fill_opacity(shape.fill, opacity)
    else:
        shape.fill.background()

    if border_rgb is not None and border_width_pt > 0:
        shape.line.color.rgb = border_rgb
        shape.line.width = Pt(max(0.25, min(12.0, float(border_width_pt))))
    else:
        shape.line.fill.background()

    if radius_ratio is not None and shape_type == MSO_SHAPE.ROUNDED_RECTANGLE and shape.adjustments:
        shape.adjustments[0] = max(0.0, min(0.45, float(radius_ratio)))
    shape.shadow.inherit = bool(shadow)
    return shape


def _add_rect(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_rgb: RGBColor,
    border_rgb: RGBColor | None = None,
    rounded: bool = False,
    radius_ratio: float = 0.04,
) -> Any:
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    return _add_shape_with_style(
        slide,
        shape_type,
        left,
        top,
        width,
        height,
        fill_rgb,
        border_rgb=border_rgb,
        border_width_pt=1.0,
        radius_ratio=radius_ratio if rounded else None,
    )


def _set_run_font(
    run: Any,
    size_pt: float,
    color: RGBColor,
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    strikethrough: bool = False,
    font_name: str | None = None,
) -> None:
    run.font.name = _resolve_font_name(font_name) if font_name else FONT_NAME
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.underline = underline
    run.font.color.rgb = color
    if strikethrough:
        try:
            r_pr = run._r.get_or_add_rPr()
            r_pr.set("strike", "sngStrike")
        except Exception:
            pass


def _apply_slot_run_extras(run: Any, ov: dict[str, Any]) -> None:
    if not ov:
        return
    if ov.get("fontFamily"):
        run.font.name = _resolve_font_name(ov.get("fontFamily"))
    if ov.get("strikethrough"):
        try:
            r_pr = run._r.get_or_add_rPr()
            r_pr.set("strike", "sngStrike")
        except Exception:
            pass


_ALIGN_MAP = {
    "left": PP_ALIGN.LEFT,
    "center": PP_ALIGN.CENTER,
    "right": PP_ALIGN.RIGHT,
}


def _get_slot_overrides(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = spec.get("slot_overrides")
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)}


def _is_slot_hidden(ov: dict[str, Any]) -> bool:
    return bool(ov.get("hidden", False))


def _slot_has_box_override(ov: dict[str, Any]) -> bool:
    return any(k in ov and ov[k] is not None for k in ("x", "y", "w", "h"))


def _resolve_slot_box(
    ov: dict[str, Any],
    def_x_in: float,
    def_y_in: float,
    def_w_in: float,
    def_h_in: float,
) -> tuple[float, float, float, float]:
    def_x_pct = (def_x_in / SLIDE_WIDTH_IN) * 100.0
    def_y_pct = (def_y_in / SLIDE_HEIGHT_IN) * 100.0
    def_w_pct = (def_w_in / SLIDE_WIDTH_IN) * 100.0
    def_h_pct = (def_h_in / SLIDE_HEIGHT_IN) * 100.0

    x_pct = max(0.0, min(96.0, _to_float(ov.get("x"), def_x_pct))) if "x" in ov else def_x_pct
    y_pct = max(0.0, min(96.0, _to_float(ov.get("y"), def_y_pct))) if "y" in ov else def_y_pct
    w_pct = max(2.0, min(100.0 - x_pct, _to_float(ov.get("w"), def_w_pct))) if "w" in ov else def_w_pct
    h_pct = max(1.0, min(100.0 - y_pct, _to_float(ov.get("h"), def_h_pct))) if "h" in ov else def_h_pct

    return (
        (x_pct / 100.0) * SLIDE_WIDTH_IN,
        (y_pct / 100.0) * SLIDE_HEIGHT_IN,
        max(0.25, (w_pct / 100.0) * SLIDE_WIDTH_IN),
        max(0.18, (h_pct / 100.0) * SLIDE_HEIGHT_IN),
    )


def _resolve_slot_text_style(
    ov: dict[str, Any],
    def_size: float,
    def_color: RGBColor,
    *,
    def_bold: bool = False,
    def_italic: bool = False,
    def_underline: bool = False,
    def_align: str = "left",
) -> tuple[float, RGBColor, bool, bool, bool, PP_ALIGN]:
    size_pt = max(8.0, min(72.0, _to_float(ov.get("fontSize"), def_size))) if ov.get("fontSize") is not None else def_size
    color_rgb = _parse_hex_rgb(ov.get("color"), def_color) if ov.get("color") else def_color
    bold = bool(ov["bold"]) if "bold" in ov else def_bold
    italic = bool(ov["italic"]) if "italic" in ov else def_italic
    underline = bool(ov["underline"]) if "underline" in ov else def_underline
    align_key = str(ov.get("align") or def_align).strip().lower()
    align_pp = _ALIGN_MAP.get(align_key, PP_ALIGN.LEFT)
    return size_pt, color_rgb, bold, italic, underline, align_pp


def _resolve_bg_rgb(ov: dict[str, Any], default_rgb: RGBColor | None) -> RGBColor | None:
    raw = str(ov.get("bgColor") or "").strip()
    if not raw or raw.lower() == "transparent":
        return default_rgb
    return _parse_hex_rgb(raw, default_rgb or RGBColor(0x1C, 0x21, 0x33))


def _apply_tb_bg(tb: Any, ov: dict[str, Any], theme: dict[str, Any]) -> None:
    bg_raw = str(ov.get("bgColor") or "").strip()
    if bg_raw and bg_raw.lower() != "transparent":
        tb.fill.solid()
        tb.fill.fore_color.rgb = _parse_hex_rgb(bg_raw, theme["surface"])
        _apply_fill_opacity(tb.fill, ov.get("opacity"))
    bw = _to_float(ov.get("borderWidth"), 0.0)
    if bw > 0:
        bcol = _parse_hex_rgb(ov.get("borderColor"), theme["border"])
        tb.line.color.rgb = bcol
        tb.line.width = Pt(min(12.0, bw))


def _add_slide_header(
    slide: Any,
    title: str,
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> None:
    _add_rect(slide, 0.0, 0.0, SLIDE_WIDTH_IN, 0.08, theme["accent"])

    ov = (overrides or {}).get("title", {})
    if not _is_slot_hidden(ov):
        tx, ty, tw, th = _resolve_slot_box(ov, 0.68, 0.32, 11.6, 0.82)
        tb = slide.shapes.add_textbox(Inches(tx), Inches(ty), Inches(tw), Inches(th))
        _apply_tb_bg(tb, ov, theme)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.06 if ov.get("bgColor") else 0)
        tf.margin_right = Inches(0.06 if ov.get("bgColor") else 0)
        tf.margin_top = Inches(0.04 if ov.get("bgColor") else 0)
        tf.margin_bottom = Inches(0)
        sz, col, bld, itl, und, aln = _resolve_slot_text_style(
            ov, 26, theme["title"], def_bold=True, def_align="left"
        )
        p = tf.paragraphs[0]
        p.alignment = aln
        run = p.add_run()
        run.text = title
        _set_run_font(run, sz, col, bold=bld, italic=itl, underline=und)
        _apply_slot_run_extras(run, ov)
        if not _slot_has_box_override(ov):
            _add_rect(slide, 0.68, 1.12, 1.15, 0.045, theme["accent"])

    foot = slide.shapes.add_textbox(Inches(11.7), Inches(7.04), Inches(1.1), Inches(0.32))
    ftf = foot.text_frame
    ftf.margin_left = Inches(0)
    ftf.margin_right = Inches(0)
    fp = ftf.paragraphs[0]
    fp.alignment = PP_ALIGN.RIGHT
    frun = fp.add_run()
    frun.text = f"{slide_index} / {total_slides}"
    _set_run_font(frun, 10, theme["muted"])


def _add_speaker_notes(slide: Any, notes: str) -> None:
    text = _strip_xml_illegal_chars(notes).strip()
    if not text:
        return
    notes_slide = slide.notes_slide
    notes_tf = notes_slide.notes_text_frame
    notes_tf.text = text


def _set_cell_border(cell: Any, hex_color: str, width_emu: int = 12700) -> None:
    """Устанавливает тонкие границы ячейки с соблюдением порядка элементов OOXML <a:tcPr>."""
    tc_pr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        existing = tc_pr.find(qn(tag))
        if existing is not None:
            tc_pr.remove(existing)

    ln_tags = ("lnL", "lnR", "lnT", "lnB")
    for idx, tag in enumerate(ln_tags):
        ln_xml = parse_xml(
            f'<a:{tag} {nsdecls("a")} w="{width_emu}" cap="flat" cmpd="sng" algn="ctr">'
            f'  <a:solidFill><a:srgbClr val="{hex_color}"/></a:solidFill>'
            f'  <a:prstDash val="solid"/>'
            f"</a:{tag}>"
        )
        tc_pr.insert(idx, ln_xml)


def _normalize_items(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        txt = _clean_text(item)
        if txt:
            out.append(txt)
    return out

