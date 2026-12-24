"""Независимый модуль компьютерного зрения и OCR для портала Ilkor AI (ilkor-vision)."""

from __future__ import annotations

import base64
import io
import logging
import re
import time
from pathlib import Path

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from backend.ollama_client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    strip_think_tags,
)
from config import (
    ALLOWED_IMAGE_EXTENSIONS,
    MAX_IMAGE_PIXELS,
    MAX_IMAGE_UPLOAD_SIZE_BYTES,
    MAX_IMAGES_PER_MESSAGE,
    OLLAMA_BASE_URL,
    OLLAMA_KEEP_ALIVE,
    VISION_JPEG_QUALITY,
    VISION_MAX_IMAGE_SIDE,
    VISION_NUM_CTX,
    VISION_NUM_PREDICT,
    VISION_OLLAMA_MODEL,
    VISION_TIMEOUT_SECONDS,
)

logger = logging.getLogger("ilkor.vision")

_MAX_BASE64_IMAGE_CHARS = ((MAX_IMAGE_UPLOAD_SIZE_BYTES * 4) // 3) + 1024

_MIME_BY_EXT: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_EXT_BY_MIME: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}

_DATA_URI_RE = re.compile(r"^data:([^;]+);base64,([\s\S]+)$", re.IGNORECASE)


class VisionError(Exception):
    """Ошибка валидации или обработки изображения модулем зрения."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        self.status_code = status_code
        super().__init__(message)


def format_exception_reason(exc: BaseException) -> str:
    """Форматирует исключение без пустых сообщений: 'TypeName: msg' или 'TypeName'."""
    msg = str(exc).strip()
    return f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__


def _optimize_image_to_jpeg(raw_bytes: bytes, safe_name: str) -> bytes:
    """Уменьшает изображение до max 1024px (LANCZOS) и конвертирует в RGB JPEG (quality=85)."""
    try:
        with Image.open(io.BytesIO(raw_bytes)) as src_img:
            width, height = src_img.size
            if width <= 0 or height <= 0:
                raise VisionError(
                    f"Файл «{safe_name}» имеет некорректные размеры изображения.",
                    status_code=400,
                )
            if width * height > MAX_IMAGE_PIXELS:
                raise VisionError(
                    f"Разрешение изображения «{safe_name}» превышает допустимый предел безопасности.",
                    status_code=413,
                )
            img = ImageOps.exif_transpose(src_img)
            if max(img.size) > VISION_MAX_IMAGE_SIDE:
                img.thumbnail(
                    (VISION_MAX_IMAGE_SIDE, VISION_MAX_IMAGE_SIDE),
                    Image.Resampling.LANCZOS,
                )
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[3])
                rgb_img = background
            elif img.mode != "RGB":
                rgb_img = img.convert("RGB")
            else:
                rgb_img = img

            out = io.BytesIO()
            rgb_img.save(out, format="JPEG", quality=VISION_JPEG_QUALITY, optimize=True)
            return out.getvalue()
    except VisionError:
        raise
    except Image.DecompressionBombError as exc:
        raise VisionError(
            f"Разрешение изображения «{safe_name}» превышает допустимый предел безопасности.",
            status_code=413,
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise VisionError(
            f"Файл «{safe_name}» повреждён или не является корректным изображением.",
            status_code=400,
        ) from exc


def _detect_image_format(raw: bytes) -> str | None:
    if len(raw) >= 8 and raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(raw) >= 3 and raw.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return None


def validate_and_encode_image_bytes(
    filename: str,
    raw_bytes: bytes,
    mime_type: str | None = None,
) -> dict:
    """Проверяет PNG/JPG/JPEG/WEBP изображение, размер и кодирует в base64."""
    safe_name = Path(filename or "image.png").name
    ext = Path(safe_name).suffix.lower()
    clean_mime = (mime_type or "").split(";", 1)[0].strip().lower()

    if ext not in ALLOWED_IMAGE_EXTENSIONS and clean_mime in _EXT_BY_MIME:
        ext = _EXT_BY_MIME[clean_mime]

    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise VisionError(
            f"Неподдерживаемый формат изображения «{ext or 'без расширения'}». Разрешены: {allowed_str}.",
            status_code=400,
        )

    size_bytes = len(raw_bytes)
    if size_bytes == 0:
        raise VisionError("Файл изображения пуст.", status_code=400)
    if size_bytes > MAX_IMAGE_UPLOAD_SIZE_BYTES:
        max_mb = MAX_IMAGE_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise VisionError(
            f"Изображение «{safe_name}» слишком большое (лимит {max_mb} МБ).",
            status_code=413,
        )

    detected = _detect_image_format(raw_bytes)
    if detected is None:
        raise VisionError(
            f"Файл «{safe_name}» не является корректным изображением PNG, JPG или WEBP.",
            status_code=400,
        )

    optimized_bytes = _optimize_image_to_jpeg(raw_bytes, safe_name)
    b64_str = base64.b64encode(optimized_bytes).decode("ascii")
    return {
        "filename": safe_name,
        "extension": ".jpg",
        "mime_type": "image/jpeg",
        "size_bytes": len(optimized_bytes),
        "char_count": 0,
        "truncated": False,
        "files_inside": [],
        "extracted_text": "",
        "is_image": True,
        "image_base64": b64_str,
    }


def normalize_image_base64(
    raw_b64: str,
    filename: str = "image.png",
    mime_type: str = "",
) -> dict:
    """Нормализует base64-изображение из JSON-запроса чата с валидацией размера и формата."""
    payload = str(raw_b64 or "").strip()
    if not payload:
        raise VisionError("Передано пустое изображение.", status_code=400)

    resolved_mime = (mime_type or "").split(";", 1)[0].strip().lower()
    data_match = _DATA_URI_RE.match(payload)
    if data_match:
        if not resolved_mime:
            resolved_mime = data_match.group(1).strip().lower()
        payload = data_match.group(2).strip()

    if len(payload) > _MAX_BASE64_IMAGE_CHARS:
        max_mb = MAX_IMAGE_UPLOAD_SIZE_BYTES // (1024 * 1024)
        safe_name = Path(filename or "image.png").name
        raise VisionError(
            f"Изображение «{safe_name}» слишком большое (лимит {max_mb} МБ).",
            status_code=413,
        )

    try:
        raw_bytes = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise VisionError("Некорректное base64-кодирование изображения.", status_code=400) from exc

    return validate_and_encode_image_bytes(filename, raw_bytes, mime_type=resolved_mime)


async def analyze_image_with_vision(
    client: httpx.AsyncClient,
    image_item: dict,
    user_question: str = "",
) -> str:
    """Анализирует одно изображение через скрытый образ ilkor-vision (think=False)."""
    b64_data = str(image_item.get("image_base64") or "").strip()
    if not b64_data:
        return ""

    filename = str(image_item.get("filename") or "image.png")
    size_bytes = int(image_item.get("size_bytes") or 0)
    question_clean = (user_question or "").strip()

    prompt = (
        "Распознай весь текст (OCR), код, ошибки терминала, элементы интерфейса и ключевые визуальные детали изображения.\n"
        "Пиши строго по фактам, без приветствий и вводных слов.\n"
        + (f"Контекст вопроса пользователя: {question_clean[:600]}" if question_clean else "")
    ).strip()

    timeout = httpx.Timeout(VISION_TIMEOUT_SECONDS, connect=10.0)
    started_at = time.perf_counter()
    attempt_flags: list[bool | None] = [False, None]
    last_data: dict | None = None

    for idx, use_think in enumerate(attempt_flags):
        payload: dict = {
            "model": VISION_OLLAMA_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [b64_data],
                }
            ],
            "stream": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {
                "num_ctx": VISION_NUM_CTX,
                "num_predict": VISION_NUM_PREDICT,
            },
        }
        if use_think is not None:
            payload["think"] = use_think

        try:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/chat",
                json=payload,
                timeout=timeout,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaConnectionError(
                f"Не удалось подключиться к Ollama по адресу {OLLAMA_BASE_URL}."
            ) from exc

        if response.status_code == 404:
            raise OllamaModelNotFoundError(
                VISION_OLLAMA_MODEL,
                f"Модель зрения {VISION_OLLAMA_MODEL} не найдена в Ollama.",
            )
        if response.status_code == 400 and use_think is not None and idx + 1 < len(attempt_flags):
            logger.warning(
                "Модель %s не приняла параметр think=%s (HTTP 400); повторяю без think",
                VISION_OLLAMA_MODEL,
                use_think,
            )
            continue
        if response.status_code >= 400:
            raise OllamaAPIError(
                f"Ошибка модуля зрения {VISION_OLLAMA_MODEL} (HTTP {response.status_code})."
            )

        try:
            last_data = response.json()
        except ValueError as exc:
            raise OllamaAPIError(f"Некорректный JSON от {VISION_OLLAMA_MODEL}: {exc}") from exc
        break

    raw_text = str((last_data or {}).get("message", {}).get("content", "")).strip()
    clean_text = strip_think_tags(raw_text).strip()
    elapsed_ms = round((time.perf_counter() - started_at) * 1000)

    logger.info(
        "Vision анализ завершён | model=%s | file=%s | size_bytes=%d | result_chars=%d | elapsed_ms=%d",
        VISION_OLLAMA_MODEL,
        filename,
        size_bytes,
        len(clean_text),
        elapsed_ms,
    )
    return clean_text


async def analyze_images_batch(
    client: httpx.AsyncClient,
    images: list[dict],
    user_question: str = "",
) -> tuple[str, list[dict]]:
    """Последовательно анализирует до MAX_IMAGES_PER_MESSAGE изображений и собирает блок <image_analysis>."""
    selected = list(images[:MAX_IMAGES_PER_MESSAGE])
    descriptions: list[str] = []
    updated_meta: list[dict] = []

    for idx, img in enumerate(selected, start=1):
        fname = str(img.get("filename") or f"image_{idx}.png")
        result_text = await analyze_image_with_vision(client, img, user_question=user_question)
        clean_desc = result_text.strip()
        if clean_desc:
            if len(selected) > 1:
                descriptions.append(f"[Изображение {idx}: {fname}]\n{clean_desc}")
            else:
                descriptions.append(clean_desc)

        updated_meta.append(
            {
                "filename": fname,
                "extension": img.get("extension", ".png"),
                "mime_type": img.get("mime_type", "image/png"),
                "is_image": True,
                "size_bytes": int(img.get("size_bytes") or 0),
                "char_count": len(clean_desc),
                "truncated": False,
                "files_inside": [],
                "extracted_text": clean_desc,
            }
        )

    if not descriptions:
        return "", updated_meta

    combined = "\n\n".join(descriptions).strip()
    wrapped = f"<image_analysis>\n{combined}\n</image_analysis>"
    return wrapped, updated_meta


def inject_image_analysis_into_user_message(
    user_text: str,
    image_analysis_block: str,
) -> str:
    """Встраивает блок <image_analysis> в последнее сообщение пользователя перед отправкой в модель."""
    clean_block = str(image_analysis_block or "").strip()
    clean_user = str(user_text or "").strip()
    if not clean_block:
        return clean_user
    if not clean_user:
        return clean_block
    return f"{clean_block}\n\n{clean_user}"
