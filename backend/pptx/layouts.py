"""Построители 9 макетов слайдов PowerPoint (title, section_header, bullets, two_columns, kpi, timeline, quote, table, chart)."""

from __future__ import annotations

from typing import Any

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from backend.pptx.themes import (
    CHART_TYPE_MAP,
    FONT_NAME,
    MAX_CHART_CATEGORIES,
    MAX_CHART_SERIES,
    MAX_TABLE_COLS,
    MAX_TABLE_ROWS,
    SLIDE_HEIGHT_IN,
    SLIDE_WIDTH_IN,
)
from backend.pptx.helpers import (
    _add_rect,
    _add_shape_with_style,
    _add_slide_header,
    _apply_slot_run_extras,
    _apply_tb_bg,
    _clean_text,
    _get_slot_overrides,
    _is_slot_hidden,
    _looks_numeric,
    _normalize_items,
    _parse_hex_rgb,
    _resolve_bg_rgb,
    _resolve_slot_box,
    _resolve_slot_text_style,
    _set_cell_border,
    _set_run_font,
    _set_slide_bg,
    _slot_has_box_override,
    _to_float,
)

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

