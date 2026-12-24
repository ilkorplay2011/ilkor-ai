"""Сборка широкоформатных презентаций PowerPoint (.pptx) 16:9 на базе python-pptx.

Поддерживает 24 дизайнерские темы (общие для колоды и локальные для каждого слайда),
заметки докладчика, свободные перетаскиваемые элементы (текст, фигуры, картинки) и 9 макетов:
- ``title`` — титульный слайд;
- ``section_header`` — разделитель главы;
- ``bullets`` — маркированный список в карточке;
- ``two_columns`` — двухколоночное сравнение;
- ``kpi`` — 2–4 крупные карточки ключевых метрик;
- ``timeline`` — 3–5 последовательных этапов с датами и описанием;
- ``quote`` — крупная акцентная цитата с подписью автора;
- ``table`` — нативная редактируемая таблица PowerPoint (``add_table``);
- ``chart`` — нативная редактируемая диаграмма PowerPoint (``CategoryChartData`` + ``add_chart``).
"""

from __future__ import annotations

import base64
import io
import re
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt

SLIDE_WIDTH_IN = 13.333
SLIDE_HEIGHT_IN = 7.5
FONT_NAME = "Calibri"

MAX_SLIDES = 40
MAX_TABLE_ROWS = 18
MAX_TABLE_COLS = 10
MAX_CHART_CATEGORIES = 30
MAX_CHART_SERIES = 8
MAX_FREE_ELEMENTS = 40

_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_ASCII_SAFE_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_NUMERIC_TOKEN_RE = re.compile(r"^[\s+-]*\d+(?:[., ]\d+)*%?$")
_DATA_URL_RE = re.compile(r"^data:image/[a-zA-Z0-9.+-]+;base64,(.+)$", re.DOTALL)
_XML_ILLEGAL_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_MAX_EMBEDDED_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_EMBEDDED_IMAGE_B64_CHARS = ((_MAX_EMBEDDED_IMAGE_BYTES * 4) // 3) + 1024
_MAX_EMBEDDED_IMAGE_PIXELS = 25_000_000

CHART_TYPE_MAP: dict[str, XL_CHART_TYPE] = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
    "doughnut": XL_CHART_TYPE.DOUGHNUT,
    "area": XL_CHART_TYPE.AREA,
}


def _hex_to_rgb(hex_str: str) -> RGBColor:
    clean = hex_str.lstrip("#")
    return RGBColor(int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def _make_theme(
    *,
    category: str,
    bg: str,
    card_bg: str,
    text: str,
    muted: str,
    accent: str,
    accent_secondary: str,
    border: str,
    chart_palette: tuple[str, ...],
    table_row_odd: str,
    table_header_text: str = "#FFFFFF",
) -> dict[str, Any]:
    return {
        "category": category,
        "bg": _hex_to_rgb(bg),
        "card_bg": _hex_to_rgb(card_bg),
        "surface": _hex_to_rgb(card_bg),
        "border": _hex_to_rgb(border),
        "border_hex": border.lstrip("#").upper(),
        "title": _hex_to_rgb(text),
        "text": _hex_to_rgb(text),
        "muted": _hex_to_rgb(muted),
        "accent": _hex_to_rgb(accent),
        "accent_secondary": _hex_to_rgb(accent_secondary),
        "accent_text": _hex_to_rgb(table_header_text),
        "table_header_bg": _hex_to_rgb(accent),
        "table_header_text": _hex_to_rgb(table_header_text),
        "table_row_even": _hex_to_rgb(card_bg),
        "table_row_odd": _hex_to_rgb(table_row_odd),
        "chart_palette": tuple(_hex_to_rgb(c) for c in chart_palette),
        "series": tuple(_hex_to_rgb(c) for c in chart_palette),
    }


PPTX_THEMES: dict[str, dict[str, Any]] = {
    # --- 1. Dark themes (6) ---
    "dark_pro": _make_theme(
        category="dark",
        bg="#121521",
        card_bg="#1C2133",
        text="#F8FAFC",
        muted="#94A3B8",
        accent="#6366F1",
        accent_secondary="#38BDF8",
        border="#313A56",
        table_row_odd="#232940",
        chart_palette=("#6366F1", "#38BDF8", "#10B981", "#F59E0B", "#EC4899", "#A855F7"),
    ),
    "obsidian_gold": _make_theme(
        category="dark",
        bg="#0E0F13",
        card_bg="#181A20",
        text="#FAF6ED",
        muted="#A89F8D",
        accent="#D4AF37",
        accent_secondary="#F59E0B",
        border="#322D22",
        table_row_odd="#20222A",
        table_header_text="#0E0F13",
        chart_palette=("#D4AF37", "#F59E0B", "#38BDF8", "#10B981", "#E11D48", "#A855F7"),
    ),
    "midnight_cyber": _make_theme(
        category="dark",
        bg="#070B19",
        card_bg="#0F172A",
        text="#E2E8F0",
        muted="#7DD3FC",
        accent="#06B6D4",
        accent_secondary="#D946EF",
        border="#1E3A5F",
        table_row_odd="#16213B",
        chart_palette=("#06B6D4", "#D946EF", "#38BDF8", "#22C55E", "#F59E0B", "#818CF8"),
    ),
    "deep_emerald": _make_theme(
        category="dark",
        bg="#081412",
        card_bg="#102420",
        text="#ECFDF5",
        muted="#6EE7B7",
        accent="#10B981",
        accent_secondary="#34D399",
        border="#1D423A",
        table_row_odd="#152E29",
        chart_palette=("#10B981", "#34D399", "#06B6D4", "#84CC16", "#F59E0B", "#38BDF8"),
    ),
    "crimson_night": _make_theme(
        category="dark",
        bg="#160C11",
        card_bg="#24141C",
        text="#FFF1F2",
        muted="#FDA4AF",
        accent="#F43F5E",
        accent_secondary="#FB7185",
        border="#4C1D2E",
        table_row_odd="#2E1924",
        chart_palette=("#F43F5E", "#FB7185", "#F59E0B", "#38BDF8", "#A855F7", "#10B981"),
    ),
    "cosmic_violet": _make_theme(
        category="dark",
        bg="#130D24",
        card_bg="#1E1538",
        text="#F5F3FF",
        muted="#C4B5FD",
        accent="#8B5CF6",
        accent_secondary="#EC4899",
        border="#3B2B66",
        table_row_odd="#261C47",
        chart_palette=("#8B5CF6", "#EC4899", "#38BDF8", "#10B981", "#F59E0B", "#C084FC"),
    ),
    # --- 2. Light themes (6) ---
    "light_clean": _make_theme(
        category="light",
        bg="#F8FAFC",
        card_bg="#FFFFFF",
        text="#0F172A",
        muted="#64748B",
        accent="#2563EB",
        accent_secondary="#0EA5E9",
        border="#CBD5E1",
        table_row_odd="#F1F5F9",
        chart_palette=("#2563EB", "#0EA5E9", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6"),
    ),
    "swiss_grid": _make_theme(
        category="light",
        bg="#F4F4F5",
        card_bg="#FFFFFF",
        text="#18181B",
        muted="#71717A",
        accent="#DC2626",
        accent_secondary="#27272A",
        border="#D4D4D8",
        table_row_odd="#F4F4F5",
        chart_palette=("#DC2626", "#27272A", "#2563EB", "#D97706", "#059669", "#7C3AED"),
    ),
    "corporate_navy": _make_theme(
        category="light",
        bg="#F1F5F9",
        card_bg="#FFFFFF",
        text="#0F172A",
        muted="#475569",
        accent="#1E3A8A",
        accent_secondary="#0284C7",
        border="#CBD5E1",
        table_row_odd="#E2E8F0",
        chart_palette=("#1E3A8A", "#0284C7", "#0D9488", "#D97706", "#DC2626", "#6366F1"),
    ),
    "slate_frost": _make_theme(
        category="light",
        bg="#EFF4F9",
        card_bg="#FFFFFF",
        text="#1E293B",
        muted="#64748B",
        accent="#0284C7",
        accent_secondary="#6366F1",
        border="#CBD5E1",
        table_row_odd="#F1F5F9",
        chart_palette=("#0284C7", "#6366F1", "#10B981", "#F59E0B", "#EC4899", "#0EA5E9"),
    ),
    "emerald_paper": _make_theme(
        category="light",
        bg="#F2FBF7",
        card_bg="#FFFFFF",
        text="#064E3B",
        muted="#4B7F6E",
        accent="#059669",
        accent_secondary="#0D9488",
        border="#BAE6D5",
        table_row_odd="#ECFDF5",
        chart_palette=("#059669", "#0D9488", "#0284C7", "#D97706", "#65A30D", "#6366F1"),
    ),
    "editorial_ink": _make_theme(
        category="light",
        bg="#FAF8F5",
        card_bg="#FFFFFF",
        text="#1C1917",
        muted="#78716C",
        accent="#B45309",
        accent_secondary="#44403C",
        border="#E7E5E4",
        table_row_odd="#F5F5F4",
        chart_palette=("#B45309", "#44403C", "#0F766E", "#1D4ED8", "#BE123C", "#D97706"),
    ),
    # --- 3. Pastel themes (6) ---
    "warm_cream": _make_theme(
        category="pastel",
        bg="#FAF7F0",
        card_bg="#FFFFFF",
        text="#2C221A",
        muted="#7D6B5B",
        accent="#B46930",
        accent_secondary="#2F6F6A",
        border="#DFD5C5",
        table_row_odd="#F5EEE3",
        chart_palette=("#B46930", "#2F6F6A", "#D97706", "#6366F1", "#BE123C", "#0284C7"),
    ),
    "terracotta_sand": _make_theme(
        category="pastel",
        bg="#FDF6F0",
        card_bg="#FFFFFF",
        text="#3E2723",
        muted="#8D6E63",
        accent="#C2410C",
        accent_secondary="#D97706",
        border="#EED8C9",
        table_row_odd="#FAEDE3",
        chart_palette=("#C2410C", "#D97706", "#0D9488", "#6366F1", "#BE123C", "#059669"),
    ),
    "sage_mist": _make_theme(
        category="pastel",
        bg="#F2F6F3",
        card_bg="#FFFFFF",
        text="#1F3328",
        muted="#5C7868",
        accent="#4D7C5F",
        accent_secondary="#0D9488",
        border="#CFE0D5",
        table_row_odd="#E9F2EC",
        chart_palette=("#4D7C5F", "#0D9488", "#D97706", "#0284C7", "#7C3AED", "#E11D48"),
    ),
    "lavender_soft": _make_theme(
        category="pastel",
        bg="#F6F4FC",
        card_bg="#FFFFFF",
        text="#2E2252",
        muted="#6D5E96",
        accent="#7C3AED",
        accent_secondary="#EC4899",
        border="#DDD6FE",
        table_row_odd="#EFEBFD",
        chart_palette=("#7C3AED", "#EC4899", "#0EA5E9", "#10B981", "#F59E0B", "#6366F1"),
    ),
    "peach_blossom": _make_theme(
        category="pastel",
        bg="#FFF5F2",
        card_bg="#FFFFFF",
        text="#431C16",
        muted="#9A5D52",
        accent="#EA580C",
        accent_secondary="#E11D48",
        border="#FED7CC",
        table_row_odd="#FFEBE4",
        chart_palette=("#EA580C", "#E11D48", "#0D9488", "#6366F1", "#D97706", "#0284C7"),
    ),
    "sky_breeze": _make_theme(
        category="pastel",
        bg="#F0F7FF",
        card_bg="#FFFFFF",
        text="#0C2D48",
        muted="#527999",
        accent="#0284C7",
        accent_secondary="#38BDF8",
        border="#CBE3F8",
        table_row_odd="#E5F1FD",
        chart_palette=("#0284C7", "#38BDF8", "#10B981", "#6366F1", "#F59E0B", "#EC4899"),
    ),
    # --- 4. Bold accent themes (6) ---
    "indigo": _make_theme(
        category="bold",
        bg="#161333",
        card_bg="#211C4A",
        text="#F5F3FF",
        muted="#A5B4FC",
        accent="#818CF8",
        accent_secondary="#22D3EE",
        border="#3B3478",
        table_row_odd="#272256",
        chart_palette=("#818CF8", "#22D3EE", "#C084FC", "#34D399", "#FBBF24", "#F472B6"),
    ),
    "emerald": _make_theme(
        category="bold",
        bg="#0B1916",
        card_bg="#122622",
        text="#ECFDF5",
        muted="#6EE7B7",
        accent="#10B981",
        accent_secondary="#06B6D4",
        border="#23473E",
        table_row_odd="#17302A",
        chart_palette=("#10B981", "#06B6D4", "#84CC16", "#F59E0B", "#38BDF8", "#A78BFA"),
    ),
    "royal_cobalt": _make_theme(
        category="bold",
        bg="#0D1B4C",
        card_bg="#15286B",
        text="#EFF6FF",
        muted="#93C5FD",
        accent="#38BDF8",
        accent_secondary="#FBBF24",
        border="#284299",
        table_row_odd="#1A317E",
        table_header_text="#0D1B4C",
        chart_palette=("#38BDF8", "#FBBF24", "#34D399", "#F472B6", "#A78BFA", "#FB923C"),
    ),
    "sunset_amber": _make_theme(
        category="bold",
        bg="#23110B",
        card_bg="#361B12",
        text="#FFFBEB",
        muted="#FCD34D",
        accent="#F59E0B",
        accent_secondary="#F43F5E",
        border="#5C2E1E",
        table_row_odd="#422217",
        table_header_text="#23110B",
        chart_palette=("#F59E0B", "#F43F5E", "#38BDF8", "#10B981", "#EC4899", "#A855F7"),
    ),
    "burgundy_luxe": _make_theme(
        category="bold",
        bg="#260B15",
        card_bg="#3B1221",
        text="#FFF1F2",
        muted="#FECDD3",
        accent="#FB7185",
        accent_secondary="#F59E0B",
        border="#631E38",
        table_row_odd="#471628",
        chart_palette=("#FB7185", "#F59E0B", "#38BDF8", "#34D399", "#C084FC", "#FDE047"),
    ),
    "teal_ocean": _make_theme(
        category="bold",
        bg="#092228",
        card_bg="#0F333B",
        text="#ECFEFF",
        muted="#67E8F9",
        accent="#14B8A6",
        accent_secondary="#38BDF8",
        border="#1B525E",
        table_row_odd="#143F49",
        chart_palette=("#14B8A6", "#38BDF8", "#F59E0B", "#84CC16", "#F472B6", "#818CF8"),
    ),
}

THEMES = PPTX_THEMES


def _safe_deck_filename(title: str | None, ext: str) -> tuple[str, str]:
    """Возвращает пару имён файла ``(ascii_fallback, utf8_name)`` с заданным расширением."""
    raw = str(title or "").strip() or "ilkor-presentation"
    cleaned = _UNSAFE_FILENAME_RE.sub(" ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "ilkor-presentation"
    cleaned = cleaned[:96]
    utf8_name = f"{cleaned}.{ext}"

    ascii_stem = _ASCII_SAFE_RE.sub("-", cleaned).strip(".-")
    if not ascii_stem:
        ascii_stem = "ilkor-presentation"
    ascii_name = f"{ascii_stem[:64]}.{ext}"
    return ascii_name, utf8_name


def safe_pptx_filename(title: str | None) -> tuple[str, str]:
    """Возвращает пару имён файла ``(ascii_fallback, utf8_name)`` с расширением ``.pptx``."""
    return _safe_deck_filename(title, "pptx")


def safe_pdf_filename(title: str | None) -> tuple[str, str]:
    """Возвращает пару имён файла ``(ascii_fallback, utf8_name)`` с расширением ``.pdf``."""
    return _safe_deck_filename(title, "pdf")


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


def _build_title_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    title_ov = overrides.get("title", {})
    sub_ov = overrides.get("subtitle", {})

    _add_rect(slide, 0.0, 0.0, 0.28, SLIDE_HEIGHT_IN, theme["accent"])
    if not _slot_has_box_override(title_ov) and not _slot_has_box_override(sub_ov):
        _add_rect(slide, 0.95, 1.85, 11.4, 3.85, theme["surface"], border_rgb=theme["border"], rounded=True)
        _add_rect(slide, 1.45, 2.35, 1.4, 0.08, theme["accent"])

    title_text = _clean_text(spec.get("title"), "Presentation Title")
    subtitle_text = _clean_text(spec.get("subtitle"), "")

    if not _is_slot_hidden(title_ov):
        tx, ty, tw, th = _resolve_slot_box(title_ov, 1.45, 2.6, 10.4, 1.55)
        tb = slide.shapes.add_textbox(Inches(tx), Inches(ty), Inches(tw), Inches(th))
        _apply_tb_bg(tb, title_ov, theme)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.06 if title_ov.get("bgColor") else 0)
        tf.margin_top = Inches(0.04 if title_ov.get("bgColor") else 0)
        sz, col, bld, itl, und, aln = _resolve_slot_text_style(
            title_ov, 40, theme["title"], def_bold=True, def_align="left"
        )
        p = tf.paragraphs[0]
        p.alignment = aln
        run = p.add_run()
        run.text = title_text
        _set_run_font(run, sz, col, bold=bld, italic=itl, underline=und)

    if subtitle_text and not _is_slot_hidden(sub_ov):
        sx, sy, sw, sh = _resolve_slot_box(sub_ov, 1.45, 4.2, 10.4, 1.1)
        sub_tb = slide.shapes.add_textbox(Inches(sx), Inches(sy), Inches(sw), Inches(sh))
        _apply_tb_bg(sub_tb, sub_ov, theme)
        sub_tf = sub_tb.text_frame
        sub_tf.word_wrap = True
        sub_tf.margin_left = Inches(0.06 if sub_ov.get("bgColor") else 0)
        sub_tf.margin_top = Inches(0.04 if sub_ov.get("bgColor") else 0)
        ssz, scol, sbld, sitl, sund, saln = _resolve_slot_text_style(
            sub_ov, 19, theme["muted"], def_align="left"
        )
        sp = sub_tf.paragraphs[0]
        sp.alignment = saln
        srun = sp.add_run()
        srun.text = subtitle_text
        _set_run_font(srun, ssz, scol, bold=sbld, italic=sitl, underline=sund)

    foot = slide.shapes.add_textbox(Inches(11.7), Inches(7.04), Inches(1.1), Inches(0.32))
    fp = foot.text_frame.paragraphs[0]
    fp.alignment = PP_ALIGN.RIGHT
    fr = fp.add_run()
    fr.text = f"{slide_index} / {total_slides}"
    _set_run_font(fr, 10, theme["muted"])


def _build_section_header_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    sec_ov = overrides.get("sec_num", {})
    title_ov = overrides.get("title", {})
    sub_ov = overrides.get("subtitle", {})

    _add_rect(slide, 0.0, 0.0, SLIDE_WIDTH_IN, 0.12, theme["accent"])
    if not any(_slot_has_box_override(o) for o in (sec_ov, title_ov, sub_ov)):
        _add_rect(slide, 0.9, 1.8, 11.53, 3.9, theme["surface"], border_rgb=theme["border"], rounded=True)

    sec_num = _clean_text(spec.get("section_number") or spec.get("number"), f"{slide_index:02d}")
    if not _is_slot_hidden(sec_ov):
        nx, ny, nw, nh = _resolve_slot_box(sec_ov, 1.4, 2.25, 1.35, 0.56)
        badge_bg = _resolve_bg_rgb(sec_ov, theme["accent"]) or theme["accent"]
        badge = _add_rect(slide, nx, ny, nw, nh, badge_bg, rounded=True, radius_ratio=0.18)
        btf = badge.text_frame
        btf.vertical_anchor = MSO_ANCHOR.MIDDLE
        nsz, ncol, nbld, nitl, nund, naln = _resolve_slot_text_style(
            sec_ov, 18, theme["accent_text"], def_bold=True, def_align="center"
        )
        bp = btf.paragraphs[0]
        bp.alignment = naln
        brun = bp.add_run()
        brun.text = sec_num
        _set_run_font(brun, nsz, ncol, bold=nbld, italic=nitl, underline=nund)

    title_text = _clean_text(spec.get("title"), f"Section {slide_index}")
    subtitle_text = _clean_text(spec.get("subtitle"), "")

    if not _is_slot_hidden(title_ov):
        tx, ty, tw, th = _resolve_slot_box(title_ov, 1.4, 3.02, 10.5, 1.35)
        tb = slide.shapes.add_textbox(Inches(tx), Inches(ty), Inches(tw), Inches(th))
        _apply_tb_bg(tb, title_ov, theme)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.06 if title_ov.get("bgColor") else 0)
        tsz, tcol, tbld, titl, tund, taln = _resolve_slot_text_style(
            title_ov, 36, theme["title"], def_bold=True, def_align="left"
        )
        p = tf.paragraphs[0]
        p.alignment = taln
        run = p.add_run()
        run.text = title_text
        _set_run_font(run, tsz, tcol, bold=tbld, italic=titl, underline=tund)

    if subtitle_text and not _is_slot_hidden(sub_ov):
        sx, sy, sw, sh = _resolve_slot_box(sub_ov, 1.4, 4.42, 10.5, 0.9)
        sub_tb = slide.shapes.add_textbox(Inches(sx), Inches(sy), Inches(sw), Inches(sh))
        _apply_tb_bg(sub_tb, sub_ov, theme)
        stf = sub_tb.text_frame
        stf.word_wrap = True
        stf.margin_left = Inches(0.06 if sub_ov.get("bgColor") else 0)
        ssz, scol, sbld, sitl, sund, saln = _resolve_slot_text_style(
            sub_ov, 18, theme["muted"], def_align="left"
        )
        sp = stf.paragraphs[0]
        sp.alignment = saln
        srun = sp.add_run()
        srun.text = subtitle_text
        _set_run_font(srun, ssz, scol, bold=sbld, italic=sitl, underline=sund)

    foot = slide.shapes.add_textbox(Inches(11.7), Inches(7.04), Inches(1.1), Inches(0.32))
    fp = foot.text_frame.paragraphs[0]
    fp.alignment = PP_ALIGN.RIGHT
    fr = fp.add_run()
    fr.text = f"{slide_index} / {total_slides}"
    _set_run_font(fr, 10, theme["muted"])


def _build_bullets_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Slide {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    body_ov = overrides.get("body", {})
    if _is_slot_hidden(body_ov):
        return

    bx, by, bw, bh = _resolve_slot_box(body_ov, 0.68, 1.42, 11.97, 5.4)
    card_bg = _resolve_bg_rgb(body_ov, theme["surface"]) or theme["surface"]
    _add_rect(slide, bx, by, bw, bh, card_bg, border_rgb=theme["border"], rounded=True)

    bullets = _normalize_items(spec.get("bullets") or spec.get("items"))
    if not bullets:
        return

    tb = slide.shapes.add_textbox(
        Inches(bx + 0.34),
        Inches(by + 0.28),
        Inches(max(0.5, bw - 0.68)),
        Inches(max(0.4, bh - 0.56)),
    )
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP

    def_sz = 18 if len(bullets) <= 6 else 15.5
    font_size, text_col, bld, itl, und, aln = _resolve_slot_text_style(
        body_ov, def_sz, theme["text"], def_bold=False, def_align="left"
    )
    space_after = 14 if len(bullets) <= 6 else 9

    for idx, item in enumerate(bullets):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = aln
        p.space_after = Pt(space_after)
        bullet_run = p.add_run()
        bullet_run.text = "\u25AA  " if item else ""
        _set_run_font(bullet_run, font_size, theme["accent"], bold=True)
        text_run = p.add_run()
        text_run.text = item
        _set_run_font(text_run, font_size, text_col, bold=bld, italic=itl, underline=und)


def _extract_two_columns(spec: dict[str, Any]) -> tuple[str, list[str], str, list[str]]:
    columns = spec.get("columns")
    if isinstance(columns, list) and len(columns) >= 2:
        left_col = columns[0] if isinstance(columns[0], dict) else {}
        right_col = columns[1] if isinstance(columns[1], dict) else {}
        return (
            _clean_text(left_col.get("title"), "Column 1"),
            _normalize_items(left_col.get("items") or left_col.get("bullets")),
            _clean_text(right_col.get("title"), "Column 2"),
            _normalize_items(right_col.get("items") or right_col.get("bullets")),
        )
    return (
        _clean_text(spec.get("left_title"), "Column 1"),
        _normalize_items(spec.get("left_items")),
        _clean_text(spec.get("right_title"), "Column 2"),
        _normalize_items(spec.get("right_items")),
    )


def _build_two_columns_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Slide {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )
    left_title, left_items, right_title, right_items = _extract_two_columns(spec)

    col_specs = [
        ("col_0", 0.68, left_title, left_items),
        ("col_1", 6.82, right_title, right_items),
    ]
    for slot_id, def_x, col_title, col_items in col_specs:
        ov = overrides.get(slot_id, {})
        if _is_slot_hidden(ov):
            continue
        cx, cy, cw, ch = _resolve_slot_box(ov, def_x, 1.44, 5.83, 5.38)
        card_bg = _resolve_bg_rgb(ov, theme["surface"]) or theme["surface"]
        _add_rect(slide, cx, cy, cw, ch, card_bg, border_rgb=theme["border"], rounded=True)
        _add_rect(slide, cx, cy, cw, 0.08, theme["accent"])

        inner_w = max(0.5, cw - 0.56)
        head_tb = slide.shapes.add_textbox(Inches(cx + 0.28), Inches(cy + 0.22), Inches(inner_w), Inches(0.5))
        htf = head_tb.text_frame
        htf.word_wrap = True
        hsz, hcol, hbld, hitl, hund, haln = _resolve_slot_text_style(
            ov, 18, theme["title"], def_bold=True, def_align="left"
        )
        hp = htf.paragraphs[0]
        hp.alignment = haln
        hrun = hp.add_run()
        hrun.text = col_title
        _set_run_font(hrun, hsz, hcol, bold=hbld, italic=hitl, underline=hund)

        body_tb = slide.shapes.add_textbox(
            Inches(cx + 0.28), Inches(cy + 0.82), Inches(inner_w), Inches(max(0.4, ch - 1.05))
        )
        btf = body_tb.text_frame
        btf.word_wrap = True
        items = col_items or [""]
        def_sz = 15.5 if len(items) <= 6 else 13.5
        font_sz, text_col, bld, itl, und, aln = _resolve_slot_text_style(
            ov, def_sz, theme["text"], def_align="left"
        )
        for idx, item in enumerate(items):
            p = btf.paragraphs[0] if idx == 0 else btf.add_paragraph()
            p.alignment = aln
            p.space_after = Pt(10)
            b_run = p.add_run()
            b_run.text = "\u25AA  " if item else ""
            _set_run_font(b_run, font_sz, theme["accent"], bold=True)
            t_run = p.add_run()
            t_run.text = item
            _set_run_font(t_run, font_sz, text_col, bold=bld, italic=itl, underline=und)


def _build_kpi_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Slide {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    raw_items = spec.get("items") or spec.get("kpis") or []
    cards: list[dict[str, str]] = []
    if isinstance(raw_items, list):
        for entry in raw_items[:4]:
            if isinstance(entry, dict):
                cards.append(
                    {
                        "value": _clean_text(entry.get("value"), "0"),
                        "label": _clean_text(entry.get("label"), "Metric"),
                        "note": _clean_text(entry.get("note"), ""),
                    }
                )
    if not cards:
        cards = [{"value": "0", "label": "KPI", "note": ""}]

    count = len(cards)
    area_left = 0.68
    area_width = 11.97
    gap = 0.28
    def_w = (area_width - gap * (count - 1)) / count
    def_top = 1.95
    def_h = 3.95

    for idx, card in enumerate(cards):
        ov = overrides.get(f"kpi_{idx}", {})
        if _is_slot_hidden(ov):
            continue
        def_x = area_left + idx * (def_w + gap)
        cx, cy, cw, ch = _resolve_slot_box(ov, def_x, def_top, def_w, def_h)
        accent_color = theme["series"][idx % len(theme["series"])]
        card_bg = _resolve_bg_rgb(ov, theme["surface"]) or theme["surface"]
        _add_rect(slide, cx, cy, cw, ch, card_bg, border_rgb=theme["border"], rounded=True)
        _add_rect(slide, cx, cy, cw, 0.1, accent_color)

        inner_w = max(0.5, cw - 0.48)
        def_val_size = 38 if count <= 3 else 32
        vsz, vcol, vbld, vitl, vund, valn = _resolve_slot_text_style(
            ov, def_val_size, accent_color, def_bold=True, def_align="left"
        )
        val_tb = slide.shapes.add_textbox(Inches(cx + 0.24), Inches(cy + 0.45), Inches(inner_w), Inches(1.1))
        vtf = val_tb.text_frame
        vtf.word_wrap = True
        vp = vtf.paragraphs[0]
        vp.alignment = valn
        vrun = vp.add_run()
        vrun.text = card["value"]
        _set_run_font(vrun, vsz, vcol, bold=vbld, italic=vitl, underline=vund)

        lbl_tb = slide.shapes.add_textbox(Inches(cx + 0.24), Inches(cy + 1.65), Inches(inner_w), Inches(0.8))
        ltf = lbl_tb.text_frame
        ltf.word_wrap = True
        lp = ltf.paragraphs[0]
        lp.alignment = valn
        lrun = lp.add_run()
        lrun.text = card["label"]
        _set_run_font(lrun, 16, theme["title"], bold=True)

        if card["note"]:
            note_tb = slide.shapes.add_textbox(Inches(cx + 0.24), Inches(cy + 2.45), Inches(inner_w), Inches(0.95))
            ntf = note_tb.text_frame
            ntf.word_wrap = True
            np_p = ntf.paragraphs[0]
            np_p.alignment = valn
            nrun = np_p.add_run()
            nrun.text = card["note"]
            _set_run_font(nrun, 13, theme["muted"])


def _build_timeline_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Timeline {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    raw_steps = spec.get("steps") or spec.get("items") or []
    steps: list[dict[str, str]] = []
    if isinstance(raw_steps, list):
        for entry in raw_steps[:5]:
            if isinstance(entry, dict):
                steps.append(
                    {
                        "date": _clean_text(entry.get("date"), f"Step {len(steps) + 1}"),
                        "title": _clean_text(entry.get("title"), "Milestone"),
                        "note": _clean_text(entry.get("note") or entry.get("description"), ""),
                    }
                )
    if not steps:
        steps = [
            {"date": "Q1", "title": "Discovery", "note": "Research & architecture"},
            {"date": "Q2", "title": "Launch", "note": "Production rollout"},
            {"date": "Q3", "title": "Scale", "note": "Optimization & growth"},
        ]

    count = len(steps)
    area_left = 0.68
    area_width = 11.97
    gap = 0.24
    def_w = (area_width - gap * (count - 1)) / count

    for idx, step in enumerate(steps):
        ov = overrides.get(f"step_{idx}", {})
        if _is_slot_hidden(ov):
            continue
        def_x = area_left + idx * (def_w + gap)
        cx, cy, cw, ch = _resolve_slot_box(ov, def_x, 2.0, def_w, 4.4)
        step_accent = theme["series"][idx % len(theme["series"])]
        card_bg = _resolve_bg_rgb(ov, theme["surface"]) or theme["surface"]

        _add_rect(slide, cx, cy, cw, ch, card_bg, border_rgb=theme["border"], rounded=True)
        _add_rect(slide, cx, cy, cw, 0.08, step_accent)

        inner_w = max(0.4, cw - 0.36)
        pill = _add_rect(
            slide,
            cx + 0.18,
            cy + 0.22,
            min(1.6, inner_w),
            0.46,
            step_accent,
            rounded=True,
            radius_ratio=0.22,
        )
        ptf = pill.text_frame
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = ptf.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        prun = pp.add_run()
        prun.text = step["date"]
        _set_run_font(prun, 12.5, theme["accent_text"], bold=True)

        tsz, tcol, tbld, titl, tund, taln = _resolve_slot_text_style(
            ov, 16 if count <= 4 else 14, theme["title"], def_bold=True, def_align="left"
        )
        st_tb = slide.shapes.add_textbox(Inches(cx + 0.18), Inches(cy + 0.8), Inches(inner_w), Inches(0.95))
        st_tf = st_tb.text_frame
        st_tf.word_wrap = True
        sp = st_tf.paragraphs[0]
        sp.alignment = taln
        srun = sp.add_run()
        srun.text = step["title"]
        _set_run_font(srun, tsz, tcol, bold=tbld, italic=titl, underline=tund)

        if step["note"]:
            nt_tb = slide.shapes.add_textbox(
                Inches(cx + 0.18), Inches(cy + 1.8), Inches(inner_w), Inches(max(0.4, ch - 2.0))
            )
            nt_tf = nt_tb.text_frame
            nt_tf.word_wrap = True
            np_p = nt_tf.paragraphs[0]
            np_p.alignment = taln
            nrun = np_p.add_run()
            nrun.text = step["note"]
            _set_run_font(nrun, 13 if count <= 4 else 11.5, theme["muted"])


def _build_quote_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Quote {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    q_ov = overrides.get("quote", {})
    a_ov = overrides.get("author", {})

    if not _slot_has_box_override(q_ov) and not _slot_has_box_override(a_ov):
        card_bg = _resolve_bg_rgb(q_ov, theme["surface"]) or theme["surface"]
        _add_rect(slide, 0.95, 1.65, 11.43, 4.95, card_bg, border_rgb=theme["border"], rounded=True)
        _add_rect(slide, 0.95, 1.65, 0.16, 4.95, theme["accent"])
        mark_tb = slide.shapes.add_textbox(Inches(1.45), Inches(1.82), Inches(1.0), Inches(0.9))
        mk_p = mark_tb.text_frame.paragraphs[0]
        mk_run = mk_p.add_run()
        mk_run.text = "\u201C"
        _set_run_font(mk_run, 54, theme["accent"], bold=True)

    quote_text = _clean_text(spec.get("quote") or spec.get("text"), "Key insight or statement.")
    author_text = _clean_text(spec.get("author"), "")
    role_text = _clean_text(spec.get("role"), "")

    if not _is_slot_hidden(q_ov):
        qx, qy, qw, qh = _resolve_slot_box(q_ov, 1.55, 2.55, 10.2, 2.5)
        q_tb = slide.shapes.add_textbox(Inches(qx), Inches(qy), Inches(qw), Inches(qh))
        if _slot_has_box_override(q_ov):
            _apply_tb_bg(q_tb, q_ov, theme)
        q_tf = q_tb.text_frame
        q_tf.word_wrap = True
        def_q_sz = 24 if len(quote_text) <= 160 else 20
        qsz, qcol, qbld, qitl, qund, qaln = _resolve_slot_text_style(
            q_ov, def_q_sz, theme["title"], def_italic=True, def_align="left"
        )
        qp = q_tf.paragraphs[0]
        qp.alignment = qaln
        qrun = qp.add_run()
        qrun.text = quote_text
        _set_run_font(qrun, qsz, qcol, bold=qbld, italic=qitl, underline=qund)

    attrib = author_text
    if role_text:
        attrib = f"{author_text} — {role_text}" if author_text else role_text
    if attrib and not _is_slot_hidden(a_ov):
        ax, ay, aw, ah = _resolve_slot_box(a_ov, 1.55, 5.25, 10.2, 0.9)
        a_tb = slide.shapes.add_textbox(Inches(ax), Inches(ay), Inches(aw), Inches(ah))
        _apply_tb_bg(a_tb, a_ov, theme)
        a_tf = a_tb.text_frame
        a_tf.word_wrap = True
        asz, acol, abld, aitl, aund, aaln = _resolve_slot_text_style(
            a_ov, 15, theme["accent"], def_bold=True, def_align="left"
        )
        ap = a_tf.paragraphs[0]
        ap.alignment = aaln
        arun = ap.add_run()
        arun.text = attrib
        _set_run_font(arun, asz, acol, bold=abld, italic=aitl, underline=aund)


def _normalize_table_data(spec: dict[str, Any]) -> tuple[list[str], list[list[str]]]:
    raw_headers = spec.get("headers")
    raw_rows = spec.get("rows")

    headers = [_clean_text(h, f"Col {i + 1}") for i, h in enumerate(raw_headers)] if isinstance(raw_headers, list) else []
    rows: list[list[str]] = []
    if isinstance(raw_rows, list):
        for r in raw_rows[:MAX_TABLE_ROWS]:
            if isinstance(r, list):
                rows.append(["" if cell is None else str(cell).strip() for cell in r[:MAX_TABLE_COLS]])

    max_row_cols = max((len(r) for r in rows), default=0)
    col_count = max(len(headers), max_row_cols, 1)
    col_count = min(col_count, MAX_TABLE_COLS)

    while len(headers) < col_count:
        headers.append(f"Col {len(headers) + 1}")
    headers = headers[:col_count]

    if not rows:
        rows = [["" for _ in range(col_count)]]
    else:
        rows = [(r + [""] * (col_count - len(r)))[:col_count] for r in rows]

    return headers, rows


def _build_table_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Slide {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    tbl_ov = overrides.get("table", {})
    if _is_slot_hidden(tbl_ov):
        return

    headers, rows = _normalize_table_data(spec)
    n_cols = len(headers)
    n_rows = 1 + len(rows)

    def_w = 11.97
    max_h = 5.32
    def_row_h = min(0.56, max_h / max(n_rows, 1))
    def_table_h = min(max_h, def_row_h * n_rows)

    tx, ty, total_w, table_h = _resolve_slot_box(tbl_ov, 0.68, 1.46, def_w, def_table_h)
    row_h = table_h / max(n_rows, 1)

    table_shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        Inches(tx),
        Inches(ty),
        Inches(total_w),
        Inches(table_h),
    )
    table = table_shape.table
    table.first_row = True
    table.horz_banding = False

    if n_cols == 1:
        col_widths = [total_w]
    elif n_cols <= 4:
        first_w = total_w * 0.34
        rest_w = (total_w - first_w) / (n_cols - 1)
        col_widths = [first_w] + [rest_w] * (n_cols - 1)
    else:
        col_widths = [total_w / n_cols] * n_cols

    for col_idx, w in enumerate(col_widths):
        table.columns[col_idx].width = Inches(w)

    def_font_sz = 13.5 if n_rows <= 8 and n_cols <= 5 else (12.0 if n_rows <= 12 else 10.5)
    font_sz, cell_text_col, cell_bld, cell_itl, cell_und, cell_aln = _resolve_slot_text_style(
        tbl_ov, def_font_sz, theme["text"], def_align="left"
    )
    has_custom_align = bool(tbl_ov.get("align"))
    custom_row_bg = _resolve_bg_rgb(tbl_ov, None)
    border_hex = theme["border_hex"]

    table.rows[0].height = Inches(row_h)
    for col_idx, h_text in enumerate(headers):
        cell = table.cell(0, col_idx)
        _set_cell_border(cell, border_hex)
        cell.fill.solid()
        cell.fill.fore_color.rgb = theme["table_header_bg"]
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.1)
        cell.margin_right = Inches(0.1)
        cell.margin_top = Inches(0.05)
        cell.margin_bottom = Inches(0.05)

        p = cell.text_frame.paragraphs[0]
        p.alignment = cell_aln if has_custom_align else (PP_ALIGN.LEFT if col_idx == 0 else PP_ALIGN.CENTER)
        run = p.add_run()
        run.text = h_text
        _set_run_font(run, font_sz, theme["table_header_text"], bold=True, italic=cell_itl, underline=cell_und)

    for row_idx, row_vals in enumerate(rows, start=1):
        table.rows[row_idx].height = Inches(row_h)
        bg_rgb = custom_row_bg or (theme["table_row_even"] if row_idx % 2 == 1 else theme["table_row_odd"])
        for col_idx, cell_val in enumerate(row_vals):
            cell = table.cell(row_idx, col_idx)
            _set_cell_border(cell, border_hex)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg_rgb
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.1)
            cell.margin_right = Inches(0.1)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)

            p = cell.text_frame.paragraphs[0]
            p.alignment = (
                cell_aln
                if has_custom_align
                else (PP_ALIGN.RIGHT if col_idx > 0 and _looks_numeric(cell_val) else PP_ALIGN.LEFT)
            )
            run = p.add_run()
            run.text = cell_val
            _set_run_font(
                run,
                font_sz,
                cell_text_col,
                bold=(cell_bld or col_idx == 0),
                italic=cell_itl,
                underline=cell_und,
            )


def _normalize_chart_payload(spec: dict[str, Any]) -> tuple[str, list[str], list[dict[str, Any]]]:
    chart_type_raw = str(spec.get("chart_type") or spec.get("chartType") or "column").strip().lower()
    if chart_type_raw not in CHART_TYPE_MAP:
        chart_type_raw = "column"

    raw_cats = spec.get("categories")
    raw_series = spec.get("series")

    if (not isinstance(raw_cats, list) or not isinstance(raw_series, list)) and isinstance(spec.get("headers"), list) and isinstance(spec.get("rows"), list):
        headers = [str(h) for h in spec["headers"]]
        rows = [r for r in spec["rows"] if isinstance(r, list)]
        raw_cats = [str(r[0]) if r else f"Item {i + 1}" for i, r in enumerate(rows)]
        raw_series = []
        series_colors = spec.get("seriesColors") if isinstance(spec.get("seriesColors"), list) else []
        for col_idx in range(1, max(len(headers), 2)):
            s_name = headers[col_idx] if col_idx < len(headers) else f"Series {col_idx}"
            s_vals = [_to_float(r[col_idx]) if col_idx < len(r) else 0.0 for r in rows]
            s_color = series_colors[col_idx - 1] if (col_idx - 1) < len(series_colors) else ""
            raw_series.append({"name": s_name, "values": s_vals, "color": s_color})

    categories = [
        _clean_text(c, f"Item {idx + 1}")
        for idx, c in enumerate((raw_cats or [])[:MAX_CHART_CATEGORIES])
    ]
    if not categories:
        categories = ["Item 1", "Item 2", "Item 3"]

    series_list: list[dict[str, Any]] = []
    if isinstance(raw_series, list):
        for idx, s in enumerate(raw_series[:MAX_CHART_SERIES]):
            if not isinstance(s, dict):
                continue
            s_name = _clean_text(s.get("name"), f"Series {idx + 1}")
            vals_raw = s.get("values") if isinstance(s.get("values"), list) else []
            vals = [_to_float(vals_raw[i]) if i < len(vals_raw) else 0.0 for i in range(len(categories))]
            series_list.append(
                {
                    "name": s_name,
                    "values": vals,
                    "color": s.get("color"),
                }
            )

    if not series_list:
        series_list = [
            {
                "name": "Value",
                "values": [0.0 for _ in categories],
                "color": None,
            }
        ]

    if chart_type_raw in ("pie", "doughnut"):
        series_list = [series_list[0]]

    return chart_type_raw, categories, series_list


def _build_chart_slide(
    slide: Any,
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
) -> None:
    overrides = _get_slot_overrides(spec)
    _add_slide_header(
        slide,
        _clean_text(spec.get("title"), f"Slide {slide_index}"),
        theme,
        slide_index,
        total_slides,
        overrides,
    )

    chart_ov = overrides.get("chart", {})
    if _is_slot_hidden(chart_ov):
        return

    cx, cy, cw, ch = _resolve_slot_box(chart_ov, 0.68, 1.42, 11.97, 5.42)
    card_bg = _resolve_bg_rgb(chart_ov, theme["surface"]) or theme["surface"]
    _add_rect(slide, cx, cy, cw, ch, card_bg, border_rgb=theme["border"], rounded=True)

    chart_key, categories, series_list = _normalize_chart_payload(spec)
    xl_chart_type = CHART_TYPE_MAP[chart_key]
    is_circular = chart_key in ("pie", "doughnut")

    chart_data = CategoryChartData()
    chart_data.categories = categories
    for s in series_list:
        chart_data.add_series(s["name"], tuple(s["values"]))

    chart_shape = slide.shapes.add_chart(
        xl_chart_type,
        Inches(cx + 0.25),
        Inches(cy + 0.2),
        Inches(max(1.2, cw - 0.5)),
        Inches(max(1.0, ch - 0.4)),
        chart_data,
    )
    chart = chart_shape.chart
    chart.has_title = False

    show_legend = bool(spec.get("show_legend", True))
    if show_legend:
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.RIGHT if is_circular else XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        try:
            chart.legend.font.name = FONT_NAME
            chart.legend.font.size = Pt(11)
            chart.legend.font.color.rgb = theme["text"]
        except Exception:
            pass
    else:
        chart.has_legend = False

    palette = theme["series"]
    if is_circular:
        if chart.series:
            first_series = chart.series[0]
            for pt_idx in range(len(categories)):
                try:
                    point = first_series.points[pt_idx]
                    point.format.fill.solid()
                    point.format.fill.fore_color.rgb = palette[pt_idx % len(palette)]
                except Exception:
                    pass
        try:
            plot = chart.plots[0]
            plot.has_data_labels = True
            data_labels = plot.data_labels
            data_labels.position = XL_LABEL_POSITION.BEST_FIT
            data_labels.show_percentage = True
            data_labels.show_value = False
            data_labels.show_category_name = False
            data_labels.font.name = FONT_NAME
            data_labels.font.size = Pt(11)
            data_labels.font.color.rgb = theme["title"]
        except Exception:
            pass
    else:
        for s_idx, s_obj in enumerate(chart.series):
            default_rgb = palette[s_idx % len(palette)]
            custom_color = series_list[s_idx].get("color") if s_idx < len(series_list) else None
            rgb = _parse_hex_rgb(custom_color, default_rgb)
            try:
                if chart_key == "line":
                    s_obj.format.line.color.rgb = rgb
                    s_obj.format.line.width = Pt(2.75)
                    s_obj.smooth = False
                else:
                    s_obj.format.fill.solid()
                    s_obj.format.fill.fore_color.rgb = rgb
            except Exception:
                pass

        for axis_attr in ("category_axis", "value_axis"):
            try:
                axis = getattr(chart, axis_attr)
                axis.tick_labels.font.name = FONT_NAME
                axis.tick_labels.font.size = Pt(11)
                axis.tick_labels.font.color.rgb = theme["muted"]
                if axis_attr == "value_axis":
                    axis.has_major_gridlines = True
                    axis.major_gridlines.format.line.color.rgb = theme["border"]
            except Exception:
                pass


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


def _rgb_tuple(rgb: RGBColor) -> tuple[int, int, int]:
    return (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _load_pil_font(size: int, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = (
        ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")
        if bold
        else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _decode_data_url_pdf_page(src: Any, bg_rgb: tuple[int, int, int] = (255, 255, 255)) -> Image.Image | None:
    if not isinstance(src, str):
        return None
    match = _DATA_URL_RE.match(src.strip())
    if not match:
        return None
    b64_body = match.group(1).strip()
    if not b64_body or len(b64_body) > _MAX_EMBEDDED_IMAGE_B64_CHARS:
        return None
    try:
        raw_bytes = base64.b64decode(b64_body, validate=False)
        if not raw_bytes or len(raw_bytes) > _MAX_EMBEDDED_IMAGE_BYTES:
            return None
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.width <= 0 or img.height <= 0 or (img.width * img.height) > _MAX_EMBEDDED_IMAGE_PIXELS:
                return None
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, bg_rgb)
                canvas.paste(rgba, mask=rgba.split()[-1])
                return canvas
            return img.convert("RGB")
    except Exception:
        return None


def _draw_wrapped_lines(
    draw: Any,
    text: str,
    x: int,
    y: int,
    max_width: int,
    font: Any,
    fill: tuple[int, int, int],
    line_step: int,
    max_lines: int = 8,
) -> int:
    words = str(text or "").replace("\r", "").split()
    if not words:
        return y
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    lines.append(cur)
    for line in lines[:max_lines]:
        draw.text((x, y), line, font=font, fill=fill)
        y += line_step
    return y


def _render_json_slide_pil(
    spec: dict[str, Any],
    theme: dict[str, Any],
    slide_index: int,
    total_slides: int,
    width: int = 1600,
    height: int = 900,
) -> Image.Image:
    """Резервный серверный рендер слайда из JSON-схемы в RGB-изображение для экспорта PDF."""
    bg = _rgb_tuple(theme["bg"])
    surface = _rgb_tuple(theme["surface"])
    accent = _rgb_tuple(theme["accent"])
    title_col = _rgb_tuple(theme["title"])
    text_col = _rgb_tuple(theme["text"])
    muted_col = _rgb_tuple(theme["muted"])
    border_col = _rgb_tuple(theme["border"])

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (width, 10)], fill=accent)

    f_title = _load_pil_font(44, bold=True)
    f_sub = _load_pil_font(26, bold=False)
    f_body = _load_pil_font(24, bold=False)
    f_small = _load_pil_font(18, bold=False)

    slide_type = str(spec.get("type") or "bullets").strip().lower()
    title = _clean_text(spec.get("title"), "")
    y = 64

    if slide_type == "title":
        draw.rounded_rectangle([(96, 220), (width - 96, height - 220)], radius=24, fill=surface, outline=border_col, width=2)
        next_y = _draw_wrapped_lines(draw, title or "Presentation", 150, 310, width - 300, _load_pil_font(54, bold=True), title_col, 66, 3)
        sub = _clean_text(spec.get("subtitle"), "")
        if sub:
            _draw_wrapped_lines(draw, sub, 150, next_y + 24, width - 300, f_sub, muted_col, 36, 3)
    elif slide_type == "section_header":
        sec_num = _clean_text(spec.get("section_number"), "01")
        draw.text((120, 220), sec_num, font=_load_pil_font(72, bold=True), fill=accent)
        next_y = _draw_wrapped_lines(draw, title or "Section", 120, 320, width - 240, _load_pil_font(52, bold=True), title_col, 64, 3)
        sub = _clean_text(spec.get("subtitle"), "")
        if sub:
            _draw_wrapped_lines(draw, sub, 120, next_y + 20, width - 240, f_sub, muted_col, 36, 3)
    elif slide_type == "quote":
        draw.rounded_rectangle([(110, 170), (width - 110, height - 170)], radius=24, fill=surface, outline=border_col, width=2)
        quote_txt = _clean_text(spec.get("quote") or title, "")
        next_y = _draw_wrapped_lines(draw, f'"{quote_txt}"', 165, 250, width - 330, _load_pil_font(38, bold=True), title_col, 50, 5)
        author = _clean_text(spec.get("author"), "")
        if author:
            draw.text((165, next_y + 36), f"— {author}", font=f_sub, fill=accent)
    else:
        if title:
            y = _draw_wrapped_lines(draw, title, 88, 56, width - 176, f_title, title_col, 54, 2) + 28
        if slide_type == "bullets":
            draw.rounded_rectangle([(88, y), (width - 88, height - 96)], radius=18, fill=surface, outline=border_col, width=2)
            cy = y + 36
            for b in (spec.get("bullets") or [])[:8]:
                cy = _draw_wrapped_lines(draw, f"• {_clean_text(b, '')}", 124, cy, width - 248, f_body, text_col, 34, 2) + 14
        elif slide_type == "two_columns":
            col_w = (width - 208) // 2
            for idx_col, (t_key, items_key, ox) in enumerate(
                (("left_title", "left_items", 88), ("right_title", "right_items", 88 + col_w + 32))
            ):
                draw.rounded_rectangle([(ox, y), (ox + col_w, height - 96)], radius=18, fill=surface, outline=border_col, width=2)
                ct = _clean_text(spec.get(t_key), f"Column {idx_col + 1}")
                cy = _draw_wrapped_lines(draw, ct, ox + 28, y + 26, col_w - 56, _load_pil_font(28, bold=True), accent, 38, 2) + 16
                for it in (spec.get(items_key) or [])[:7]:
                    cy = _draw_wrapped_lines(draw, f"• {_clean_text(it, '')}", ox + 28, cy, col_w - 56, f_body, text_col, 32, 2) + 10
        elif slide_type == "kpi":
            items = (spec.get("items") or [])[:4] or [{"value": "—", "label": "KPI", "note": ""}]
            gap = 24
            card_w = (width - 176 - gap * (len(items) - 1)) // len(items)
            for idx_k, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                kx = 88 + idx_k * (card_w + gap)
                draw.rounded_rectangle([(kx, y + 30), (kx + card_w, height - 140)], radius=18, fill=surface, outline=border_col, width=2)
                draw.text((kx + 28, y + 80), _clean_text(item.get("value"), "—")[:18], font=_load_pil_font(44, bold=True), fill=accent)
                ny = _draw_wrapped_lines(draw, _clean_text(item.get("label"), ""), kx + 28, y + 165, card_w - 56, f_sub, title_col, 34, 2)
                if item.get("note"):
                    _draw_wrapped_lines(draw, _clean_text(item.get("note"), ""), kx + 28, ny + 12, card_w - 56, f_small, muted_col, 26, 3)
        elif slide_type == "timeline":
            steps = (spec.get("steps") or [])[:5]
            if steps:
                gap = 20
                cw = (width - 176 - gap * (len(steps) - 1)) // len(steps)
                for idx_s, st in enumerate(steps):
                    if not isinstance(st, dict):
                        continue
                    sx = 88 + idx_s * (cw + gap)
                    draw.rounded_rectangle([(sx, y + 40), (sx + cw, height - 130)], radius=16, fill=surface, outline=border_col, width=2)
                    draw.text((sx + 20, y + 66), _clean_text(st.get("date"), f"Step {idx_s + 1}")[:20], font=f_small, fill=accent)
                    ny = _draw_wrapped_lines(draw, _clean_text(st.get("title"), ""), sx + 20, y + 104, cw - 40, _load_pil_font(22, bold=True), title_col, 30, 3)
                    _draw_wrapped_lines(draw, _clean_text(st.get("note"), ""), sx + 20, ny + 12, cw - 40, f_small, muted_col, 24, 5)
        elif slide_type == "table":
            headers = [_clean_text(h, "") for h in (spec.get("headers") or [])[:6]]
            rows = (spec.get("rows") or [])[:8]
            if headers:
                cols = len(headers)
                cw = (width - 176) // cols
                rh = 54
                for c_idx, h_txt in enumerate(headers):
                    rx = 88 + c_idx * cw
                    draw.rectangle([(rx, y), (rx + cw, y + rh)], fill=accent, outline=border_col)
                    draw.text((rx + 12, y + 14), h_txt[:22], font=f_small, fill=_rgb_tuple(theme["table_header_text"]))
                for r_idx, row in enumerate(rows):
                    ry = y + (r_idx + 1) * rh
                    row_bg = _rgb_tuple(theme["table_row_even"] if r_idx % 2 == 0 else theme["table_row_odd"])
                    for c_idx in range(cols):
                        rx = 88 + c_idx * cw
                        cell_val = _clean_text(row[c_idx], "") if isinstance(row, list) and c_idx < len(row) else ""
                        draw.rectangle([(rx, ry), (rx + cw, ry + rh)], fill=row_bg, outline=border_col)
                        draw.text((rx + 12, ry + 14), cell_val[:24], font=f_small, fill=text_col)
        elif slide_type == "chart":
            draw.rounded_rectangle([(88, y), (width - 88, height - 96)], radius=18, fill=surface, outline=border_col, width=2)
            cats = spec.get("categories") or []
            series = spec.get("series") or []
            s0 = series[0] if series and isinstance(series[0], dict) else {}
            vals = s0.get("values") or []
            numeric_vals = [abs(_to_float(v, 0.0)) for v in vals]
            vmax = max(numeric_vals) if numeric_vals else 1.0
            vmax = vmax if vmax > 0 else 1.0
            if cats:
                bar_area_w = width - 280
                step_w = max(40, bar_area_w // len(cats))
                bar_w = min(80, int(step_w * 0.55))
                base_y = height - 160
                max_h = max(120, base_y - (y + 60))
                for idx_c, cat in enumerate(cats[:12]):
                    v = abs(_to_float(vals[idx_c] if idx_c < len(vals) else 0, 0.0))
                    bh = int((v / vmax) * max_h)
                    bx = 140 + idx_c * step_w
                    draw.rectangle([(bx, base_y - bh), (bx + bar_w, base_y)], fill=accent)
                    draw.text((bx, base_y + 12), _clean_text(cat, "")[:10], font=f_small, fill=muted_col)

    for el_spec in (spec.get("elements") or [])[:MAX_FREE_ELEMENTS]:
        if not isinstance(el_spec, dict):
            continue
        txt = _clean_text(el_spec.get("text"), "")
        if not txt:
            continue
        ex = int(_clamp_pct(el_spec.get("x"), 10.0, 0.0, 96.0) * width / 100.0)
        ey = int(_clamp_pct(el_spec.get("y"), 15.0, 0.0, 96.0) * height / 100.0)
        ew = int(_clamp_pct(el_spec.get("w"), 30.0, 2.0, 100.0) * width / 100.0)
        _draw_wrapped_lines(draw, txt, ex, ey, max(80, ew), f_small, text_col, 24, 4)

    foot_txt = f"{slide_index} / {total_slides}"
    draw.text((width - 130, height - 48), foot_txt, font=f_small, fill=muted_col)
    return img


def build_pdf_bytes(payload: dict[str, Any]) -> bytes:
    """Генерирует многостраничный альбомный PDF (16:9) из растров слайдов или JSON-схемы."""
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a JSON object.")

    pages: list[Image.Image] = []
    raw_images = payload.get("images")
    if isinstance(raw_images, list) and raw_images:
        for src in raw_images[:MAX_SLIDES]:
            page_img = _decode_data_url_pdf_page(src)
            if page_img is not None:
                pages.append(page_img)

    if not pages:
        raw_slides = payload.get("slides")
        if not isinstance(raw_slides, list) or not raw_slides:
            raise ValueError("Presentation must contain at least one slide or rendered image.")
        if len(raw_slides) > MAX_SLIDES:
            raise ValueError(f"Presentation cannot exceed {MAX_SLIDES} slides.")
        deck_theme_key = str(payload.get("theme") or "dark_pro").strip().lower()
        deck_theme = PPTX_THEMES.get(deck_theme_key, PPTX_THEMES["dark_pro"])
        total_slides = len(raw_slides)
        for idx, raw_slide in enumerate(raw_slides, start=1):
            spec = raw_slide if isinstance(raw_slide, dict) else {}
            local_theme_key = _clean_text(spec.get("theme"), deck_theme_key).lower()
            slide_theme = PPTX_THEMES.get(local_theme_key, deck_theme)
            pages.append(_render_json_slide_pil(spec, slide_theme, idx, total_slides))

    if not pages:
        raise ValueError("No valid slides or images provided for PDF export.")

    buf = io.BytesIO()
    pages[0].save(
        buf,
        format="PDF",
        save_all=True,
        append_images=pages[1:],
        resolution=144.0,
    )
    return buf.getvalue()
