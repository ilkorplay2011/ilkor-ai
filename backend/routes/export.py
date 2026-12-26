"""Маршрут экспорта диалогов в формат Microsoft Word (.docx)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import io
import re
from urllib.parse import quote

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.auth import get_current_user
from backend.rate_limit import enforce_rate_limit
from config import DOCX_MIME_TYPE

router = APIRouter(prefix="/api", tags=["export"])

_THINK_BLOCK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)
_UNCLOSED_THINK_RE = re.compile(r"<think>[\s\S]*$", re.IGNORECASE)
_SEARCH_RESULTS_RE = re.compile(r"<search_results>[\s\S]*?</search_results>", re.IGNORECASE)
_FENCED_CODE_RE = re.compile(r"(```[^\r\n`]*\r?\n[\s\S]*?```|```[\s\S]*?```)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_BULLET_RE = re.compile(r"^\s*[-*•]\s+(.+)$")
_NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$")
_HR_RE = re.compile(r"^\s*[-*_]{3,}\s*$")
_INLINE_MD_RE = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+?\*\*|__[^_\n]+?__|\*[^*\n]+?\*)")
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_ASCII_SAFE_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_XML_ILLEGAL_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MAX_EXPORT_MESSAGES = 500
MAX_EXPORT_TOTAL_CHARS = 2_000_000


def _strip_xml_illegal_chars(text: str) -> str:
    return _XML_ILLEGAL_CTRL_RE.sub("", text or "")

_DOCX_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "portal": "Portal: Ilkor AI",
        "date": "Export date",
        "user": "User",
        "assistant": "Assistant",
        "attachments": "Attachments",
        "default_title": "Ilkor AI Conversation",
    },
    "ru": {
        "portal": "Портал: Ilkor AI",
        "date": "Дата экспорта",
        "user": "Пользователь",
        "assistant": "Ассистент",
        "attachments": "Вложения",
        "default_title": "Диалог Ilkor AI",
    },
    "ka": {
        "portal": "პორტალი: Ilkor AI",
        "date": "ექსპორტის თარიღი",
        "user": "მომხმარებელი",
        "assistant": "ასისტენტი",
        "attachments": "დანართები",
        "default_title": "Ilkor AI დიალოგი",
    },
}


class ExportAttachmentItem(BaseModel):
    """Описание прикреплённого файла в экспортируемом сообщении."""

    filename: str | None = None


class ExportMessageItem(BaseModel):
    """Сообщение диалога для экспорта в .docx."""

    role: str
    content: str = ""
    model: str | None = None
    created_at: str | None = None
    attachments: list[ExportAttachmentItem | str] | None = None


class DocxExportRequest(BaseModel):
    """Тело запроса на экспорт диалога в формат Word (.docx)."""

    title: str | None = None
    messages: list[ExportMessageItem] = Field(default_factory=list)
    lang: str | None = None


def _get_labels(lang: str | None) -> dict[str, str]:
    key = (lang or "en").strip().lower()
    return _DOCX_LABELS.get(key, _DOCX_LABELS["en"])


def _clean_message_content(raw_text: str) -> str:
    cleaned = _strip_xml_illegal_chars(raw_text or "")
    cleaned = _THINK_BLOCK_RE.sub("", cleaned)
    cleaned = _UNCLOSED_THINK_RE.sub("", cleaned)
    cleaned = _SEARCH_RESULTS_RE.sub("", cleaned)
    return cleaned.strip()


def _sanitize_filename_stem(title: str | None) -> str:
    raw = _UNSAFE_FILENAME_RE.sub("-", str(title or "")).strip(" .-")
    raw = re.sub(r"\s+", "-", raw)
    raw = re.sub(r"-{2,}", "-", raw).strip("-")
    return raw[:48] or "ilkor-chat"


def _build_content_disposition(title: str | None, date_stamp: str) -> str:
    stem = _sanitize_filename_stem(title)
    utf8_name = f"{stem}-{date_stamp}.docx"
    ascii_stem = _ASCII_SAFE_RE.sub("-", stem).strip(".-_") or "ilkor-chat"
    ascii_name = f"{ascii_stem}-{date_stamp}.docx"
    return f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(utf8_name)}'


def _set_run_shading(run, fill_hex: str) -> None:
    r_pr = run._r.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    r_pr.append(shd)


def _style_code_cell(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()

    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F3F4F6")
    tc_pr.append(shd)

    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        border = OxmlElement(f"w:{side}")
        border.set(qn("w:val"), "single")
        border.set(qn("w:sz"), "4")
        border.set(qn("w:space"), "0")
        border.set(qn("w:color"), "E5E7EB")
        borders.append(border)
    tc_pr.append(borders)

    margins = OxmlElement("w:tcMar")
    for side, value in (("top", "120"), ("bottom", "120"), ("left", "160"), ("right", "160")):
        mar = OxmlElement(f"w:{side}")
        mar.set(qn("w:w"), value)
        mar.set(qn("w:type"), "dxa")
        margins.append(mar)
    tc_pr.append(margins)


def _add_inline_markdown_runs(paragraph, text: str) -> None:
    cursor = 0
    for match in _INLINE_MD_RE.finditer(text):
        if match.start() > cursor:
            paragraph.add_run(text[cursor : match.start()])
        token = match.group(0)
        if token.startswith("`") and token.endswith("`") and len(token) >= 2:
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
            _set_run_shading(run, "EEF2F7")
        elif (token.startswith("**") and token.endswith("**")) or (
            token.startswith("__") and token.endswith("__")
        ):
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("*") and token.endswith("*") and len(token) >= 2:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        cursor = match.end()

    if cursor < len(text):
        paragraph.add_run(text[cursor:])


def _add_code_block(doc: Document, code_text: str, lang_hint: str = "") -> None:
    table = doc.add_table(rows=1, cols=1)
    table.autofit = False
    cell = table.rows[0].cells[0]
    cell.width = Inches(6.4)
    _style_code_cell(cell)

    first_para = cell.paragraphs[0]
    if lang_hint:
        first_para.paragraph_format.space_before = Pt(0)
        first_para.paragraph_format.space_after = Pt(3)
        lang_run = first_para.add_run(lang_hint)
        lang_run.font.name = "Consolas"
        lang_run.font.size = Pt(8.5)
        lang_run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        code_para = cell.add_paragraph()
    else:
        code_para = first_para

    code_para.paragraph_format.space_before = Pt(0)
    code_para.paragraph_format.space_after = Pt(0)
    code_para.paragraph_format.line_spacing = 1.15
    code_run = code_para.add_run(code_text.rstrip("\r\n"))
    code_run.font.name = "Consolas"
    code_run.font.size = Pt(9.5)
    code_run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _append_prose_markdown(doc: Document, prose_text: str) -> None:
    for line in prose_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if _HR_RE.match(stripped):
            continue

        heading_match = _HEADING_RE.match(stripped)
        if heading_match:
            level = min(len(heading_match.group(1)) + 1, 4)
            heading_para = doc.add_heading("", level=level)
            _add_inline_markdown_runs(heading_para, heading_match.group(2).strip())
            continue

        bullet_match = _BULLET_RE.match(line)
        if bullet_match:
            bullet_para = doc.add_paragraph(style="List Bullet")
            bullet_para.paragraph_format.space_after = Pt(2)
            _add_inline_markdown_runs(bullet_para, bullet_match.group(1).strip())
            continue

        numbered_match = _NUMBERED_RE.match(line)
        if numbered_match:
            num_para = doc.add_paragraph(style="List Number")
            num_para.paragraph_format.space_after = Pt(2)
            _add_inline_markdown_runs(num_para, numbered_match.group(1).strip())
            continue

        para = doc.add_paragraph()
        para.paragraph_format.space_after = Pt(4)
        _add_inline_markdown_runs(para, stripped)


def _append_markdown_body(doc: Document, markdown_text: str) -> None:
    segments = _FENCED_CODE_RE.split(markdown_text)
    for idx, segment in enumerate(segments):
        if not segment:
            continue
        if idx % 2 == 1:
            inner = segment[3:-3]
            if "\n" in inner:
                first_line, rest = inner.split("\n", 1)
                lang_hint = first_line.strip()
                code_body = rest
            else:
                lang_hint = ""
                code_body = inner.strip()
            _add_code_block(doc, code_body, lang_hint=lang_hint)
        else:
            _append_prose_markdown(doc, segment)


def build_docx_bytes(
    title: str | None,
    messages: list[ExportMessageItem],
    lang: str | None = "en",
) -> tuple[bytes, str]:
    """Формирует структурированный документ Word (.docx) в памяти и возвращает (байты, date_stamp)."""
    labels = _get_labels(lang)
    safe_title = _strip_xml_illegal_chars(title or "").strip() or labels["default_title"]
    now = datetime.now(timezone.utc)
    date_stamp = now.strftime("%Y-%m-%d")
    human_date = now.strftime("%Y-%m-%d %H:%M UTC")

    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x1A, 0x19, 0x17)

    doc.add_heading(safe_title, level=0)

    meta_para = doc.add_paragraph()
    meta_para.paragraph_format.space_after = Pt(10)
    meta_run = meta_para.add_run(f'{labels["portal"]}  |  {labels["date"]}: {human_date}')
    meta_run.font.size = Pt(9.5)
    meta_run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    for msg in messages:
        role = (msg.role or "").strip().lower()
        if role not in {"user", "assistant"}:
            continue
        cleaned = _clean_message_content(msg.content)
        if not cleaned:
            continue

        if role == "user":
            role_label = labels["user"]
        else:
            model_name = _strip_xml_illegal_chars(msg.model or "").strip()
            role_label = (
                f'{labels["assistant"]} ({model_name})'
                if model_name
                else labels["assistant"]
            )

        role_heading = doc.add_heading(role_label, level=1)
        role_heading.paragraph_format.space_before = Pt(10)
        role_heading.paragraph_format.space_after = Pt(4)

        if msg.attachments:
            att_names: list[str] = []
            for item in msg.attachments:
                name = item if isinstance(item, str) else (item.filename or "")
                name = _strip_xml_illegal_chars(name).strip()
                if name:
                    att_names.append(name)
            if att_names:
                att_para = doc.add_paragraph()
                att_para.paragraph_format.space_after = Pt(4)
                att_run = att_para.add_run(f'{labels["attachments"]}: {", ".join(att_names)}')
                att_run.italic = True
                att_run.font.size = Pt(9.5)
                att_run.font.color.rgb = RGBColor(0x57, 0x54, 0x4E)

        if role == "user":
            for line in cleaned.splitlines():
                if not line.strip():
                    continue
                p = doc.add_paragraph(line)
                p.paragraph_format.space_after = Pt(4)
        else:
            _append_markdown_body(doc, cleaned)

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue(), date_stamp


@router.post("/export/docx")
async def export_conversation_docx(
    payload: DocxExportRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> StreamingResponse:
    """Экспортирует переданный диалог в Microsoft Word (.docx)."""
    enforce_rate_limit(
        request,
        "export_docx",
        f"user:{user['id']}",
        max_requests=15,
        message="Слишком много запросов на экспорт документа. Попробуйте через минуту.",
    )
    raw_messages = payload.messages or []
    if len(raw_messages) > MAX_EXPORT_MESSAGES:
        raise HTTPException(
            status_code=413,
            detail=f"Слишком много сообщений для одного экспорта (лимит {MAX_EXPORT_MESSAGES}).",
        )
    valid_messages = [
        m
        for m in raw_messages
        if (m.role or "").strip().lower() in {"user", "assistant"}
        and _clean_message_content(m.content)
    ]
    total_chars = sum(len(m.content or "") for m in valid_messages)
    if total_chars > MAX_EXPORT_TOTAL_CHARS:
        raise HTTPException(
            status_code=413,
            detail="Объём текста диалога превышает допустимый лимит экспорта.",
        )
    if not valid_messages:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "export_empty",
                "error": "Нет сообщений для экспорта.",
            },
        )

    docx_bytes, date_stamp = await asyncio.to_thread(
        build_docx_bytes,
        payload.title,
        valid_messages,
        payload.lang,
    )
    content_disposition = _build_content_disposition(payload.title, date_stamp)
    return StreamingResponse(
        io.BytesIO(docx_bytes),
        media_type=DOCX_MIME_TYPE,
        headers={
            "Content-Disposition": content_disposition,
            "X-Content-Type-Options": "nosniff",
        },
    )
