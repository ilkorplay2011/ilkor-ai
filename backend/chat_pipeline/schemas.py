"""Pydantic-схемы, потоковая проверка лимита JSON-тела /api/chat и подготовка вложений/изображений."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError

from backend.auth import auth_http_error
from backend.chat_pipeline.helpers import _chat_route_attr
from backend.vision import VisionError, normalize_image_base64
from config import (
    MAX_ATTACHMENTS_PER_MESSAGE,
    MAX_IMAGES_PER_MESSAGE,
    MAX_TOTAL_ATTACHMENT_CHARS,
)

MAX_CHAT_REQUEST_BODY_BYTES = 20 * 1024 * 1024  # 20 МБ на JSON-тело запроса /api/chat


class ChatMessage(BaseModel):
    """Одно сообщение в истории диалога."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(..., max_length=120_000)


class AttachmentPayload(BaseModel):
    """Извлечённый текстовый контекст прикреплённого файла или изображения."""

    filename: str = Field(..., max_length=512)
    extension: str = Field("", max_length=32)
    size_bytes: int = 0
    char_count: int | None = None
    truncated: bool = False
    files_inside: list[str] = Field(default_factory=list, max_length=100)
    extracted_text: str = Field("", max_length=100_000)
    is_image: bool = False
    mime_type: str = Field("", max_length=128)
    image_base64: str = Field("", max_length=15_000_000)


class ImagePayload(BaseModel):
    """Прикреплённое изображение в base64 для модуля зрения ilkor-vision."""

    filename: str = Field("image.png", max_length=512)
    mime_type: str = Field("", max_length=128)
    image_base64: str = Field("", max_length=15_000_000)
    data_base64: str = Field("", max_length=15_000_000)
    base64: str = Field("", max_length=15_000_000)


class ChatRequest(BaseModel):
    """Запрос на генерацию ответа с авто-роутингом, поиском, зрением, файлами и памятью."""

    chat_id: str | None = Field(default=None, max_length=128)
    message: str | None = Field(default=None, max_length=120_000)
    messages: list[ChatMessage] | None = Field(default=None, max_length=200)
    mode: Literal["auto", "manual"] = "auto"
    model: str | None = Field(default=None, max_length=128)
    search_mode: Literal["off", "web", "targeted"] = "off"
    web_search: bool = False
    search_query: str | None = Field(default=None, max_length=2_000)
    search_presets: list[str] = Field(default_factory=list, max_length=20)
    search_domains: list[str] = Field(default_factory=list, max_length=20)
    attachments: list[AttachmentPayload] = Field(default_factory=list, max_length=20)
    images: list[ImagePayload] = Field(default_factory=list, max_length=10)
    incognito: bool = False
    think: bool | None = None
    enable_thinking: bool | None = None
    thinking_level: str | None = Field(default=None, max_length=32)
    regenerate: bool = False
    regenerate_message_id: int | None = None


async def _parse_chat_request_bounded(request: Request) -> ChatRequest:
    """Потоково читает JSON-тело /api/chat с жёстким лимитом размера до json.loads."""
    raw_cl = (request.headers.get("content-length") or "").strip()
    max_body_bytes = int(_chat_route_attr("MAX_CHAT_REQUEST_BODY_BYTES", MAX_CHAT_REQUEST_BODY_BYTES))
    if raw_cl.isdigit() and int(raw_cl) > max_body_bytes:
        raise auth_http_error(
            413,
            "payload_too_large",
            "Chat request payload exceeds the maximum allowed size (20 MB).",
        )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_body_bytes:
            raise auth_http_error(
                413,
                "payload_too_large",
                "Chat request payload exceeds the maximum allowed size (20 MB).",
            )
        chunks.append(chunk)

    try:
        raw_obj = json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc

    try:
        return ChatRequest.model_validate(raw_obj)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def _format_attachments_for_prompt(attachments: list[dict]) -> str:
    """Форматирует вложения в текстовый блок для временных (incognito) сообщений."""
    file_blocks: list[str] = []
    for att in attachments:
        fname = str(att.get("filename", "file"))
        extracted = str(att.get("extracted_text", "")).strip()
        if extracted:
            file_blocks.append(f"[Прикреплённый файл: {fname}]\n{extracted}")
    if not file_blocks:
        return ""
    return "\n\n" + "\n\n".join(file_blocks)


def _prepare_attachments_for_storage(raw_list: list[AttachmentPayload]) -> list[dict]:
    """Ограничивает суммарный объём текста текстовых вложений перед сохранением в чат."""
    remaining_budget = MAX_TOTAL_ATTACHMENT_CHARS
    prepared: list[dict] = []

    for att in raw_list:
        if att.is_image or (att.image_base64 or "").strip():
            continue
        text = (att.extracted_text or "").strip()
        if not text:
            continue
        if remaining_budget <= 0:
            break
        truncated = att.truncated
        if len(text) > remaining_budget:
            text = text[:remaining_budget] + "\n[... вложение усечено по общему лимиту ...]"
            truncated = True
        remaining_budget -= len(text)

        prepared.append(
            {
                "filename": att.filename,
                "extension": att.extension,
                "size_bytes": att.size_bytes,
                "char_count": len(text),
                "truncated": truncated,
                "files_inside": att.files_inside,
                "extracted_text": text,
            }
        )
    return prepared


def _collect_and_validate_images(
    raw_attachments: list[AttachmentPayload],
    raw_images: list[ImagePayload],
) -> list[dict]:
    """Собирает и валидирует прикреплённые изображения без сохранения base64 в истории чата."""
    candidates: list[tuple[str, str, str]] = []
    for att in raw_attachments:
        if (att.image_base64 or "").strip():
            candidates.append((att.filename or "image.png", att.mime_type or "", att.image_base64 or ""))
    for img in raw_images:
        raw_b64 = img.image_base64 or img.data_base64 or img.base64
        candidates.append((img.filename or "image.png", img.mime_type or "", raw_b64))

    if len(candidates) > MAX_IMAGES_PER_MESSAGE:
        raise VisionError(
            f"You can attach at most {MAX_IMAGES_PER_MESSAGE} images per message.",
            status_code=400,
        )

    validated: list[dict] = []
    for fname, mime, raw_b64 in candidates:
        validated.append(normalize_image_base64(raw_b64, filename=fname, mime_type=mime))
    return validated

