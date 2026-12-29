"""Маршруты извлечения текста из файлов и обезличенного датасета оценок (👍/👎)."""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

import config
from backend.auth import auth_http_error, get_current_user
from backend.rate_limit import enforce_rate_limit
from backend.database import (
    get_message_for_feedback,
    set_message_feedback,
    touch_user_activity,
    user_can_upload_files,
)
from backend.file_parser import FileParseError, extract_file_text
from backend.vision import VisionError, validate_and_encode_image_bytes
from config import (
    ALLOWED_IMAGE_EXTENSIONS,
    DOCX_MIME_TYPE,
    MAX_IMAGE_UPLOAD_SIZE_BYTES,
    MAX_UPLOAD_SIZE_BYTES,
    get_feedback_path,
)

router = APIRouter(prefix="/api", tags=["files_and_feedback"])

_FEEDBACK_WRITE_LOCK = threading.Lock()
_UPLOAD_READ_CHUNK_BYTES = 64 * 1024


async def _read_upload_bounded(
    file: UploadFile,
    *,
    max_bytes: int,
    safe_name: str,
    is_image: bool,
) -> bytes:
    """Читает UploadFile чанками, прерывая загрузку с HTTP 413 сразу при превышении лимита."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            kind = "Image" if is_image else "File"
            raise auth_http_error(
                413,
                "file_too_large",
                f'{kind} "{safe_name}" is too large (limit {max_mb} MB).',
            )
        chunks.append(chunk)
    return b"".join(chunks)


class FeedbackRequest(BaseModel):
    """Оценка ответа модели пользователем."""

    message_id: int
    rating: Literal["up", "down"]
    lang: str | None = None


def _resolve_feedback_lang(payload_lang: str | None, accept_lang: str | None) -> str:
    """Нормализует язык интерфейса к en / ru / ka / unknown."""
    for candidate in (payload_lang, accept_lang):
        raw = str(candidate or "").strip().lower()
        if not raw:
            continue
        primary = raw.split(",")[0].split(";")[0].split("-")[0].strip()
        if primary in {"en", "ru", "ka"}:
            return primary
    return "unknown"


def _parse_anonymous_ua(user_agent: str | None) -> dict[str, str]:
    """Извлекает анонимные device_type, os и browser из User-Agent без сохранения сырой строки."""
    ua = str(user_agent or "").strip()
    if not ua:
        return {"device_type": "unknown", "os": "unknown", "browser": "unknown"}
    low = ua.lower()

    if any(tok in low for tok in ("ipad", "tablet", "silk/", "playbook")) or (
        "android" in low and "mobile" not in low
    ):
        device_type = "tablet"
    elif any(tok in low for tok in ("iphone", "ipod", "android", "mobile", "windows phone")):
        device_type = "mobile"
    else:
        device_type = "desktop"

    if "windows" in low:
        os_name = "Windows"
    elif "android" in low:
        os_name = "Android"
    elif any(tok in low for tok in ("iphone", "ipad", "ipod")):
        os_name = "iOS"
    elif "mac os x" in low or "macintosh" in low:
        os_name = "macOS"
    elif "linux" in low:
        os_name = "Linux"
    else:
        os_name = "unknown"

    if "yabrowser" in low:
        browser = "Yandex"
    elif "edg/" in low or "edge/" in low:
        browser = "Edge"
    elif "opr/" in low or "opera" in low:
        browser = "Opera"
    elif "firefox/" in low or "fxios" in low:
        browser = "Firefox"
    elif "chrome/" in low or "crios" in low or "chromium" in low:
        browser = "Chrome"
    elif "safari/" in low:
        browser = "Safari"
    else:
        browser = "unknown"

    return {"device_type": device_type, "os": os_name, "browser": browser}


def _append_anonymized_feedback(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _FEEDBACK_WRITE_LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)


@router.post("/files/extract")
async def extract_uploaded_file(
    request: Request,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> dict:
    """Принимает документ (.py, .txt, .md, .json, .pdf, .docx, .zip) или изображение (.png, .jpg, .jpeg, .webp)."""
    if not user_can_upload_files(user):
        await file.close()
        raise auth_http_error(
            403,
            "file_upload_disabled",
            "File uploads are disabled by an administrator for your account.",
        )
    try:
        enforce_rate_limit(
            request,
            "files_extract",
            f"user:{user['id']}",
            max_requests=config.RATE_LIMIT_FILES_PER_MIN,
            message="Too many file uploads. Please try again in a minute.",
        )
    except HTTPException:
        await file.close()
        raise
    filename = file.filename or "attachment.txt"
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if not ext and content_type == DOCX_MIME_TYPE:
        filename = f"{filename}.docx"
        safe_name = f"{safe_name}.docx"
        ext = ".docx"
    is_image = ext in ALLOWED_IMAGE_EXTENSIONS or content_type.startswith("image/")
    max_allowed_bytes = MAX_IMAGE_UPLOAD_SIZE_BYTES if is_image else MAX_UPLOAD_SIZE_BYTES
    try:
        raw_bytes = await _read_upload_bounded(
            file,
            max_bytes=max_allowed_bytes,
            safe_name=safe_name,
            is_image=is_image,
        )
    finally:
        await file.close()
    if is_image:
        try:
            result = await asyncio.to_thread(
                validate_and_encode_image_bytes,
                filename,
                raw_bytes,
                file.content_type,
            )
        except VisionError as exc:
            raise auth_http_error(exc.status_code, "invalid_file", str(exc)) from exc
    else:
        try:
            result = await asyncio.to_thread(extract_file_text, filename, raw_bytes)
        except FileParseError as exc:
            raise auth_http_error(exc.status_code, "invalid_file", str(exc)) from exc
    await asyncio.to_thread(touch_user_activity, user["id"], request.app.state.db_path)
    return result


@router.post("/feedback")
async def save_feedback(
    payload: FeedbackRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Сохраняет обезличенную оценку ответа в dataset/feedback.jsonl (без system_prompt и дублей)."""
    enforce_rate_limit(
        request,
        "feedback",
        f"user:{user['id']}",
        max_requests=20,
        message="Too many feedback submissions. Please try again in a minute.",
    )
    db_path = request.app.state.db_path
    pair = await asyncio.to_thread(
        get_message_for_feedback, payload.message_id, user["id"], db_path
    )
    if pair is None:
        raise auth_http_error(404, "message_not_found", "Message not found.")

    previous_rating = pair.get("feedback")
    await asyncio.to_thread(
        set_message_feedback, payload.message_id, user["id"], payload.rating, db_path
    )

    if previous_rating != payload.rating:
        model_meta = pair.get("model_meta") or {}
        from config import resolve_model_id

        model_id = resolve_model_id(model_meta.get("model"))
        now_iso = datetime.now(timezone.utc).isoformat()
        ua_meta = _parse_anonymous_ua(request.headers.get("user-agent"))
        lang_val = _resolve_feedback_lang(
            payload.lang, request.headers.get("accept-language")
        )

        response_text = pair.get("response") or ""
        # Строго обезличенная запись без user_id, username, email, IP, chat_id, User-Agent и system_prompt
        anonymized_record = {
            "timestamp": now_iso,
            "created_at": now_iso,
            "rating": payload.rating,
            "score": 1 if payload.rating == "up" else -1,
            "model": model_id,
            "prompt": pair.get("prompt") or "",
            "response": response_text,
            "response_chars": len(response_text),
            "lang": lang_val,
            "device_type": ua_meta["device_type"],
            "os": ua_meta["os"],
            "browser": ua_meta["browser"],
            "web_search_used": bool(pair.get("web_search_used", False)),
            "has_attachments": bool(pair.get("has_attachments", False)),
            "response_time_ms": pair.get("response_time_ms"),
            "reasoning_mode": pair.get("reasoning_mode") or "unknown",
            "thinking_level": pair.get("thinking_level"),
            "router_used": pair.get("router_used"),
            "memory_used": pair.get("memory_used"),
            "is_regenerated": pair.get("is_regenerated"),
            "fallback_or_warning": pair.get("fallback_or_warning"),
        }
        feedback_path = get_feedback_path()
        await asyncio.to_thread(_append_anonymized_feedback, feedback_path, anonymized_record)

    return {
        "saved": True,
        "message_id": payload.message_id,
        "rating": payload.rating,
    }
