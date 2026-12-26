"""Рендеринг презентации в многостраничный PDF на базе Pillow (`build_pdf_bytes`)."""

from __future__ import annotations

import base64
import io
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from pptx.dml.color import RGBColor

from backend.pptx.themes import (
    MAX_FREE_ELEMENTS,
    MAX_SLIDES,
    PPTX_THEMES,
    _DATA_URL_RE,
    _MAX_EMBEDDED_IMAGE_B64_CHARS,
    _MAX_EMBEDDED_IMAGE_BYTES,
    _MAX_EMBEDDED_IMAGE_PIXELS,
)
from backend.pptx.elements import _clamp_pct
from backend.pptx.helpers import _clean_text, _normalize_items, _to_float
from backend.pptx.layouts import _extract_two_columns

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
