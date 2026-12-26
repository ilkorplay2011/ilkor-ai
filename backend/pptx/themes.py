"""Темы, палитры, константы размеров слайдов и безопасные имена файлов для PPTX/PDF."""

from __future__ import annotations

import re
from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE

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

