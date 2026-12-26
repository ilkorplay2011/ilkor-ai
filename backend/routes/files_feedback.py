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
from backend.auth import get_current_user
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
            kind = "Изображение" if is_image else "Файл"
            raise HTTPException(
                status_code=413,
                detail=f"{kind} «{safe_name}» слишком большой (лимит {max_mb} МБ)."
                if not is_image
                else f"{kind} «{safe_name}» слишком большое (лимит {max_mb} МБ).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


class FeedbackRequest(BaseModel):
    """Оценка ответа модели пользователем."""

    message_id: int
    rating: Literal["up", "down"]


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
        raise HTTPException(
            status_code=403,
            detail="Загрузка файлов отключена администратором для вашего аккаунта.",
        )
    try:
        enforce_rate_limit(
            request,
            "files_extract",
            f"user:{user['id']}",
            max_requests=config.RATE_LIMIT_FILES_PER_MIN,
            message="Слишком много загрузок файлов. Попробуйте через минуту.",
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
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    else:
        try:
            result = await asyncio.to_thread(extract_file_text, filename, raw_bytes)
        except FileParseError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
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
        message="Слишком много отправок оценок. Попробуйте через минуту.",
    )
    db_path = request.app.state.db_path
    pair = await asyncio.to_thread(
        get_message_for_feedback, payload.message_id, user["id"], db_path
    )
    if pair is None:
        raise HTTPException(status_code=404, detail="Сообщение для оценки не найдено.")

    previous_rating = pair.get("feedback")
    await asyncio.to_thread(
        set_message_feedback, payload.message_id, user["id"], payload.rating, db_path
    )

    if previous_rating != payload.rating:
        model_meta = pair.get("model_meta") or {}
        from config import resolve_model_id

        model_id = resolve_model_id(model_meta.get("model"))

        # Строго обезличенная запись без user_id, username, chat_id и system_prompt
        anonymized_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "rating": payload.rating,
            "score": 1 if payload.rating == "up" else -1,
            "model": model_id,
            "prompt": pair.get("prompt") or "",
            "response": pair.get("response") or "",
        }
        feedback_path = get_feedback_path()
        await asyncio.to_thread(_append_anonymized_feedback, feedback_path, anonymized_record)

    return {
        "saved": True,
        "message_id": payload.message_id,
        "rating": payload.rating,
    }
