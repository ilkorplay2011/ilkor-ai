"""Фасад обратной совместимости для пакета сборки презентаций `backend.pptx`."""

from __future__ import annotations

from backend.pptx import __all__ as _PPTX_PUBLIC_ALL
from backend.pptx.elements import (
    _SLIDE_BUILDERS,
    _build_blank_slide,
    _clamp_pct,
    _decode_data_url_png_stream,
    _render_free_elements,
    build_pptx_bytes,
)
from backend.pptx.helpers import (
    _add_rect,
    _add_shape_with_style,
    _add_slide_header,
    _add_speaker_notes,
    _apply_fill_opacity,
    _apply_slot_run_extras,
    _apply_tb_bg,
    _clean_text,
    _get_slot_overrides,
    _is_slot_hidden,
    _looks_numeric,
    _normalize_items,
    _parse_hex_rgb,
    _resolve_bg_rgb,
    _resolve_font_name,
    _resolve_slot_box,
    _resolve_slot_text_style,
    _set_cell_border,
    _set_run_font,
    _set_slide_bg,
    _slot_has_box_override,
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
    _extract_two_columns,
    _normalize_chart_payload,
    _normalize_table_data,
)
from backend.pptx.pdf_renderer import (
    _decode_data_url_pdf_page,
    _draw_wrapped_lines,
    _load_pil_font,
    _render_json_slide_pil,
    _rgb_tuple,
    build_pdf_bytes,
)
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
    _hex_to_rgb,
    _make_theme,
    _safe_deck_filename,
    safe_pdf_filename,
    safe_pptx_filename,
)

__all__ = list(_PPTX_PUBLIC_ALL)
