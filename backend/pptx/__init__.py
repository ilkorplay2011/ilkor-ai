"""Пакет сборки презентаций PowerPoint (.pptx) и PDF (`backend.pptx`)."""

from __future__ import annotations

from backend.pptx.elements import build_pptx_bytes
from backend.pptx.pdf_renderer import build_pdf_bytes
from backend.pptx.themes import (
    CHART_TYPE_MAP,
    FONT_NAME,
    MAX_CHART_CATEGORIES,
    MAX_CHART_SERIES,
    MAX_FREE_ELEMENTS,
    MAX_SLIDES,
    MAX_TABLE_COLS,
    MAX_TABLE_ROWS,
    PPTX_THEMES,
    SLIDE_HEIGHT_IN,
    SLIDE_WIDTH_IN,
    safe_pdf_filename,
    safe_pptx_filename,
)

__all__ = [
    "CHART_TYPE_MAP",
    "FONT_NAME",
    "MAX_CHART_CATEGORIES",
    "MAX_CHART_SERIES",
    "MAX_FREE_ELEMENTS",
    "MAX_SLIDES",
    "MAX_TABLE_COLS",
    "MAX_TABLE_ROWS",
    "PPTX_THEMES",
    "SLIDE_HEIGHT_IN",
    "SLIDE_WIDTH_IN",
    "build_pdf_bytes",
    "build_pptx_bytes",
    "safe_pdf_filename",
    "safe_pptx_filename",
]
