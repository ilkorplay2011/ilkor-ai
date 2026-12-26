"""Маршруты чата, списка моделей, квот, глобальной памяти и потоковой передачи (SSE)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

import config
from backend.auth import get_current_user, get_optional_user
from backend.rate_limit import (
    enforce_rate_limit,
    get_memory_extract_semaphore,
    get_ollama_semaphore,
)
from backend.database import (
    add_message,
    check_and_consume_quota,
    compute_quota_info,
    create_chat,
    derive_chat_title,
    get_chat,
    get_chat_folder_system_prompt,
    get_chat_history_for_llm,
    get_global_limits,
    list_memory_facts,
    peek_regeneration_target,
    prepare_chat_for_regeneration,
    refund_quota,
    rename_chat,
    trim_dialog_history_for_llm,
    update_message_attachments,
    user_can_upload_files,
    user_can_use_web_search,
    user_has_pro_access,
)
from backend.memory_service import extract_and_store_memory, is_likely_noise
from backend.ollama_client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    build_flash_think_system_prompt,
    build_thinking_system_prefix,
    build_user_think_language_suffix,
    check_ollama_status,
    classify_intent,
    contains_cjk,
    detect_user_language_label,
    is_trivial_message,
    resolve_effective_thinking_level,
    sanitize_unexpected_cjk,
    should_allow_cjk,
    stream_chat_completion,
    strip_think_tags,
    strip_untagged_monologue_prefix,
)
from backend.vision import (
    VisionError,
    analyze_images_batch,
    format_exception_reason,
    inject_image_analysis_into_user_message,
    normalize_image_base64,
)
from backend.web_search import (
    clean_dialog_message_for_rewrite,
    perform_web_search,
    sanitize_source_for_client,
)
from config import (
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    MAX_ATTACHMENTS_PER_MESSAGE,
    MAX_IMAGES_PER_MESSAGE,
    MAX_TOTAL_ATTACHMENT_CHARS,
    MODELS,
    OLLAMA_BASE_URL,
    PRO_MODEL_ID,
    ULTRA_MODEL_META,
    VISION_MODEL_ID,
    build_runtime_system_prompt,
    format_current_datetime_ru,
    get_ollama_model_name,
    inject_search_context_into_user_message,
    is_ultra_model_id,
    model_default_thinking,
    model_requires_pro,
    model_supports_thinking,
    model_uses_vision_pipeline,
    normalize_thinking_level,
    resolve_model_id,
)

logger = logging.getLogger("ilkor.chat")

router = APIRouter(prefix="/api", tags=["chat"])

SSE_HEARTBEAT_INTERVAL_SECONDS = 3.0
SSE_KEEPALIVE_COMMENT = ": ping\n\n"
CHAT_GENERATION_DEADLINE_SECONDS = 300.0
MAX_CONCURRENT_GENERATIONS_PER_USER = 1
_HB_END = object()
_HB_ERR = object()


def _acquire_user_generation_slot(app_obj, user_id: int) -> bool:
    """Атомарно (в рамках event loop) резервирует слот активной генерации для user_id."""
    active_map = getattr(app_obj.state, "user_active_generations", None)
    if not isinstance(active_map, dict):
        active_map = {}
        app_obj.state.user_active_generations = active_map
    current = int(active_map.get(user_id, 0))
    if current >= max(1, int(MAX_CONCURRENT_GENERATIONS_PER_USER)):
        return False
    active_map[user_id] = current + 1
    return True


def _release_user_generation_slot(app_obj, user_id: int) -> None:
    """Освобождает слот активной генерации пользователя."""
    active_map = getattr(app_obj.state, "user_active_generations", None)
    if not isinstance(active_map, dict):
        return
    next_val = int(active_map.get(user_id, 0)) - 1
    if next_val <= 0:
        active_map.pop(user_id, None)
    else:
        active_map[user_id] = next_val


async def _stream_with_sse_heartbeat(
    agen,
    *,
    heartbeat_seconds: float | None = None,
    is_disconnected=None,
):
    """Читает асинхронный генератор через очередь и шлёт ': ping' при простое дольше timeout."""
    interval = (
        float(SSE_HEARTBEAT_INTERVAL_SECONDS)
        if heartbeat_seconds is None
        else max(0.05, float(heartbeat_seconds))
    )
    queue: asyncio.Queue[tuple[object, object]] = asyncio.Queue()

    async def _produce() -> None:
        try:
            async for item in agen:
                await queue.put(("item", item))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await queue.put((_HB_ERR, exc))
        else:
            await queue.put((_HB_END, None))

    producer_task = asyncio.create_task(_produce())
    try:
        while True:
            try:
                kind, payload = await asyncio.wait_for(queue.get(), timeout=interval)
            except TimeoutError:
                if is_disconnected is not None and await is_disconnected():
                    return
                yield ("ping", SSE_KEEPALIVE_COMMENT)
                continue
            if kind is _HB_END:
                return
            if kind is _HB_ERR:
                raise payload
            yield ("chunk", payload)
    finally:
        if not producer_task.done():
            producer_task.cancel()
        await asyncio.gather(producer_task, return_exceptions=True)
        if hasattr(agen, "aclose"):
            try:
                await agen.aclose()
            except Exception:
                pass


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
    if raw_cl.isdigit() and int(raw_cl) > MAX_CHAT_REQUEST_BODY_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Размер запроса к чату превышает допустимый лимит (20 МБ).",
        )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_CHAT_REQUEST_BODY_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Размер запроса к чату превышает допустимый лимит (20 МБ).",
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


THINKING_SYSTEM_INSTRUCTION = (
    "Перед тем как дать финальный ответ, проведи краткий пошаговый внутренний анализ задачи "
    "(3–5 пунктов) и сразу переходи к ясному итоговому ответу пользователю."
)
THINKING_DEPTH_LIMIT_NOTE = "Размышления сокращены (достигнут предел глубины)."


def _trim_thought_for_fallback(text: str, max_chars: int = 2400) -> str:
    """Компактно подготавливает сокращённый ход мыслей для дозапроса финального ответа с think=False."""
    cleaned = str(text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rstrip() + "..."


def format_sse(event: str, data: dict) -> str:
    """Форматирует сообщение в формате Server-Sent Events."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _reap_task_exception(task: asyncio.Task) -> None:
    """Помечает исключение фоновой/вспомогательной задачи прочитанным, предотвращая утечку предупреждений asyncio."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.warning("Фоновая задача завершилась с ошибкой: %s", exc)


def _schedule_bg_task(app, coro) -> None:
    """Запускает фоновую задачу с регистрацией в app.state.bg_tasks и безопасной очисткой исключений."""
    tasks: set[asyncio.Task] | None = getattr(app.state, "bg_tasks", None)
    if tasks is None:
        tasks = set()
        app.state.bg_tasks = tasks
    task = asyncio.create_task(coro)
    tasks.add(task)

    def _on_done(done_task: asyncio.Task) -> None:
        tasks.discard(done_task)
        _reap_task_exception(done_task)

    task.add_done_callback(_on_done)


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
            f"Можно прикрепить не более {MAX_IMAGES_PER_MESSAGE} изображений за одно сообщение.",
            status_code=400,
        )

    validated: list[dict] = []
    for fname, mime, raw_b64 in candidates:
        validated.append(normalize_image_base64(raw_b64, filename=fname, mime_type=mime))
    return validated


def resolve_effective_thinking(
    selected_model: str,
    enable_thinking: bool | None,
    *,
    mode: str,
    routed_category: str | None = None,
    is_trivial: bool = False,
    thinking_level: str | None = "auto",
) -> bool:
    """Определяет итоговый параметр think (False/True) по модели, кнопке, глубине и Авто-роутеру."""
    raw_lower = str(selected_model or "").strip().lower()
    canonical = resolve_model_id(selected_model)
    if (
        "flash-lite" in raw_lower
        or "flash-lite" in canonical.lower()
        or canonical in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID, VISION_MODEL_ID)
        or not model_supports_thinking(canonical)
    ):
        return False
    if is_trivial and (mode == "auto" or canonical == FLASH_MODEL_ID):
        return False
    if canonical == FLASH_MODEL_ID:
        if enable_thinking is True:
            return True
        if enable_thinking is False:
            return False
        return normalize_thinking_level(thinking_level) in ("low", "medium", "high")
    # PRO_MODEL_ID: по умолчанию True, можно отключить кнопкой в чате
    if enable_thinking is False:
        return False
    return model_default_thinking(canonical) or True


@router.get("/health")
async def health_check(
    request: Request,
    user: dict | None = Depends(get_optional_user),
) -> dict:
    """Проверка работоспособности веб-портала (внутренние счётчики видны только администратору)."""
    payload: dict[str, object] = {
        "status": "ok",
        "server_datetime": format_current_datetime_ru(),
    }
    if user is not None and user.get("role") == "admin":
        bg_tasks = getattr(request.app.state, "bg_tasks", set())
        active_bg_count = sum(1 for task in bg_tasks if not task.done())
        active_generations = max(0, int(getattr(request.app.state, "active_generations", 0)))
        payload["active_generations"] = active_generations
        payload["bg_tasks_count"] = active_bg_count
        payload["is_busy"] = (active_generations + active_bg_count) > 0
    return payload


@router.get("/models")
async def list_models(
    request: Request,
    user: dict | None = Depends(get_optional_user),
) -> dict:
    """Возвращает поддерживаемые модели, квоты по моделям, Pro-статус и тизер будущих моделей."""
    client: httpx.AsyncClient = request.app.state.http_client
    db_path = request.app.state.db_path
    status_info = await check_ollama_status(client)
    installed = set(status_info["installed_models"])
    has_pro_access = user_has_pro_access(user)
    global_limits = await asyncio.to_thread(get_global_limits, db_path) if user else None
    user_quota = compute_quota_info(user, global_limits=global_limits) if user else None

    models_list = []
    for model_meta in MODELS.values():
        model_id = str(model_meta["id"])
        ollama_model = get_ollama_model_name(model_id)
        requires_pro = bool(model_meta.get("requires_pro", False))
        is_available = (
            ollama_model in installed
            or f"{ollama_model}:latest" in installed
            or model_id in installed
            or f"{model_id}:latest" in installed
            or any(name.startswith(f"{ollama_model}:") for name in installed)
        )
        m_quota = user_quota["models"].get(model_id) if user_quota else None
        if user is not None and m_quota is not None:
            is_locked = bool(
                model_id == PRO_MODEL_ID
                and (
                    user.get("allow_pro") is False
                    or (not m_quota["unlimited"] and int(m_quota["limit"] or 0) <= 0)
                )
            )
        else:
            is_locked = bool(requires_pro and not has_pro_access)

        entry = {
            **model_meta,
            "available": is_available,
            "locked": is_locked,
        }
        if m_quota is not None:
            entry["quota"] = m_quota
        models_list.append(entry)

    return {
        "ollama_online": status_info["online"],
        "ollama_url": OLLAMA_BASE_URL,
        "default_mode": "auto",
        "has_pro_access": has_pro_access,
        "user_quota": user_quota,
        "models": models_list,
        "teaser_models": [dict(ULTRA_MODEL_META)],
    }


@router.post("/chat")
async def chat_stream(
    request: Request,
    payload: ChatRequest = Depends(_parse_chat_request_bounded),
    user: dict = Depends(get_current_user),
) -> StreamingResponse:
    """Потоковый эндпоинт чата: валидация модели и прав, списание квоты модели, память, RAG и SSE."""
    enforce_rate_limit(
        request,
        "chat",
        f"user:{user['id']}",
        max_requests=config.RATE_LIMIT_CHAT_PER_MIN,
        message="Слишком много запросов к чату. Подождите немного и попробуйте снова.",
    )
    if not _acquire_user_generation_slot(request.app, int(user["id"])):
        raise HTTPException(
            status_code=429,
            detail={
                "error_code": "too_many_concurrent_streams",
                "error": "У вас уже выполняется генерация ответа. Дождитесь её завершения или остановите текущий поток.",
            },
        )
    user_slot_handed_to_stream = False
    try:
        return await _chat_stream_inner(request, payload, user)
    except BaseException:
        if not user_slot_handed_to_stream:
            _release_user_generation_slot(request.app, int(user["id"]))
        raise


async def _chat_stream_inner(
    request: Request,
    payload: ChatRequest,
    user: dict,
) -> StreamingResponse:
    db_path = request.app.state.db_path
    if payload.mode == "manual" and is_ultra_model_id(payload.model):
        raise HTTPException(
            status_code=400,
            detail=(
                "Модель Ilkor AI 1.0 Ultra находится в подготовке и появится в следующем обновлении. "
                "Выберите Ilkor AI 1.0 Pro, Ilkor AI 1.5 Flash или Ilkor AI 1.5 Flash-Lite."
            ),
        )

    active_chat_id: str | None = None
    active_chat_title: str | None = None
    if len(payload.attachments) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise HTTPException(
            status_code=400,
            detail=f"Можно прикрепить не более {MAX_ATTACHMENTS_PER_MESSAGE} файлов за одно сообщение.",
        )
    prepared_attachments = _prepare_attachments_for_storage(payload.attachments)
    has_raw_images = bool(payload.images) or any(
        att.is_image or bool((att.image_base64 or "").strip())
        for att in payload.attachments
    )

    if (prepared_attachments or has_raw_images) and not user_can_upload_files(user):
        raise HTTPException(
            status_code=403,
            detail={
                "error_code": "file_upload_disabled",
                "error": "Загрузка файлов и изображений отключена администратором для вашего аккаунта.",
            },
        )

    try:
        prepared_images = await asyncio.to_thread(
            _collect_and_validate_images, payload.attachments, payload.images
        )
    except VisionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    stored_image_stubs = [
        {
            "filename": img["filename"],
            "extension": img["extension"],
            "mime_type": img["mime_type"],
            "is_image": True,
            "size_bytes": img["size_bytes"],
            "char_count": 0,
            "truncated": False,
            "files_inside": [],
            "extracted_text": "",
        }
        for img in prepared_images
    ]
    all_stored_attachments = [*prepared_attachments, *stored_image_stubs]
    has_any_attachments = bool(all_stored_attachments)
    has_pro_access = user_has_pro_access(user)

    is_incognito = bool(payload.incognito)

    # 1. Валидация входного сообщения и прав Pro-доступа (до списания квоты)
    if is_incognito:
        raw_user_text = (payload.message or "").strip()
        prior_messages = [
            {"role": msg.role, "content": msg.content.strip()}
            for msg in (payload.messages or [])
            if msg.role in ("user", "assistant") and msg.content.strip()
        ]
        if (
            not raw_user_text
            and not has_any_attachments
            and not any(m["role"] == "user" for m in prior_messages)
        ):
            raise HTTPException(
                status_code=400,
                detail="Передайте непустое сообщение или прикрепите файл.",
            )
        default_att_prompt = (
            "Проанализируй прикреплённое изображение."
            if prepared_images and not prepared_attachments
            else "Проанализируй прикреплённые материалы."
        )
        user_text = raw_user_text or (default_att_prompt if has_any_attachments else "")
        latest_user_text = user_text or next(
            (m["content"] for m in reversed(prior_messages) if m["role"] == "user"),
            "",
        )
        incognito_history = list(prior_messages)
        if raw_user_text or has_any_attachments:
            incognito_history.append(
                {
                    "role": "user",
                    "content": user_text + _format_attachments_for_prompt(prepared_attachments),
                }
            )
        active_chat_id = None
        active_chat_title = "Временный чат"
        stateless_messages = trim_dialog_history_for_llm(incognito_history)
    elif not is_incognito and payload.regenerate:
        if not payload.chat_id:
            raise HTTPException(
                status_code=400,
                detail="Для перегенерации ответа необходимо указать chat_id.",
            )
        regen_plan = await asyncio.to_thread(
            peek_regeneration_target,
            payload.chat_id,
            user["id"],
            payload.regenerate_message_id,
            db_path,
        )
        if regen_plan is None:
            raise HTTPException(status_code=404, detail="Чат не найден.")
        if regen_plan.get("error"):
            raise HTTPException(status_code=400, detail=str(regen_plan["error"]))
        active_chat_id = regen_plan["chat_id"]
        active_chat_title = regen_plan["chat_title"]
        latest_user_text = regen_plan["last_user_message"]["content"]
        has_any_attachments = has_any_attachments or bool(
            regen_plan["last_user_message"].get("has_attachments")
        )
        stateless_messages = None
    elif payload.chat_id is not None or payload.message is not None or has_any_attachments:
        raw_user_text = (payload.message or "").strip()
        if not raw_user_text and not has_any_attachments:
            raise HTTPException(
                status_code=400,
                detail="Передайте непустое сообщение или прикрепите файл.",
            )
        default_att_prompt = (
            "Проанализируй прикреплённое изображение."
            if prepared_images and not prepared_attachments
            else "Проанализируй прикреплённые материалы."
        )
        user_text = raw_user_text or default_att_prompt

        if payload.chat_id is not None:
            existing = await asyncio.to_thread(
                get_chat, payload.chat_id, user["id"], db_path
            )
            if existing is None:
                raise HTTPException(status_code=404, detail="Чат не найден.")
            active_chat_id = existing["id"]
            active_chat_title = existing["title"]
        latest_user_text = user_text
        stateless_messages: list[dict] | None = None
    else:
        clean_stateless = [
            {"role": msg.role, "content": msg.content}
            for msg in (payload.messages or [])
            if msg.role in ("user", "assistant") and msg.content.strip()
        ]
        if not clean_stateless or not any(m["role"] == "user" for m in clean_stateless):
            raise HTTPException(
                status_code=400,
                detail="Передайте хотя бы одно непустое сообщение пользователя.",
            )
        latest_user_text = next(
            (m["content"] for m in reversed(clean_stateless) if m["role"] == "user"),
            "",
        )
        stateless_messages = trim_dialog_history_for_llm(clean_stateless)

    # 2. Определение целевой модели, проверка прав и списание квоты КОНКРЕТНОЙ модели (до vision и записи в БД)
    if payload.web_search and payload.search_mode == "off":
        payload.search_mode = "web"

    if payload.search_mode in ("web", "targeted") and not user_can_use_web_search(user):
        raise HTTPException(
            status_code=403,
            detail="Доступ к веб-поиску отключён администратором для вашего аккаунта.",
        )

    client: httpx.AsyncClient = request.app.state.http_client
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    quota_preview = compute_quota_info(user, global_limits=global_limits)
    search_was_enabled = payload.search_mode in ("web", "targeted")

    if payload.mode == "manual":
        selected_model = resolve_model_id(payload.model)
        if selected_model == PRO_MODEL_ID:
            pro_q = quota_preview["models"][PRO_MODEL_ID]
            if user.get("allow_pro") is False or (
                not pro_q["unlimited"] and int(pro_q["limit"] or 0) <= 0
            ):
                raise HTTPException(
                    status_code=403,
                    detail={
                        "error_code": "pro_access_required",
                        "error": (
                            "Доступ к режиму Ilkor AI 1.0 Pro ограничен. "
                            "Активируйте тариф Pro в Настройках или выберите Ilkor AI 1.5 Flash."
                        ),
                    },
                )
        routed_category = None
    else:
        if stateless_messages is not None:
            routing_messages = stateless_messages
        elif active_chat_id is not None and not payload.regenerate:
            existing_history = await asyncio.to_thread(
                lambda: get_chat_history_for_llm(active_chat_id, db_path, user_id=user["id"])
            )
            routing_messages = [
                *existing_history,
                {
                    "role": "user",
                    "content": latest_user_text + _format_attachments_for_prompt(prepared_attachments),
                },
            ]
        else:
            routing_messages = [
                {
                    "role": "user",
                    "content": latest_user_text + _format_attachments_for_prompt(prepared_attachments),
                }
            ]

        ollama_router_sem = get_ollama_semaphore(request.app)
        async with ollama_router_sem:
            routed_category, selected_model = await classify_intent(
                client,
                routing_messages,
                has_pro_access=has_pro_access,
                has_attachments=bool(has_any_attachments),
                search_enabled=search_was_enabled,
            )
        if not has_pro_access and model_requires_pro(selected_model):
            selected_model = FLASH_MODEL_ID
            routed_category = "FLASH_THINK" if routed_category == "PRO" else "FLASH"

    allowed, quota_info = await asyncio.to_thread(
        check_and_consume_quota, user["id"], db_path, None, selected_model
    )
    if not allowed:
        m_quota = quota_info["models"][selected_model]
        limit_val = m_quota.get("limit") or 0
        model_display = m_quota.get("name") or MODELS[selected_model]["name"]
        if selected_model == PRO_MODEL_ID:
            detail_msg = (
                f"Дневной лимит для {model_display} ({limit_val} в день) исчерпан. "
                "Переключитесь на Ilkor AI 1.5 Flash или Ilkor AI 1.5 Flash-Lite, "
                "либо активируйте тариф Pro в Настройках."
            )
        elif selected_model == FLASH_MODEL_ID:
            detail_msg = (
                f"Дневной лимит для {model_display} ({limit_val} в день) исчерпан. "
                "Переключитесь на Ilkor AI 1.5 Flash-Lite или активируйте тариф Pro в Настройках."
            )
        else:
            detail_msg = (
                f"Дневной лимит для {model_display} ({limit_val} в день) исчерпан. "
                "Активируйте тариф Pro в Настройках или дождитесь обновления лимита завтра."
            )
        raise HTTPException(
            status_code=429,
            detail={"error_code": "quota_exceeded", "error": detail_msg},
        )

    # 3. Запись сообщения пользователя и загрузка изолированной истории чата
    saved_user_msg_id: int | None = None
    regen_prior_variants: list[dict] = []
    if stateless_messages is None:
        if payload.regenerate:
            regen_result = await asyncio.to_thread(
                prepare_chat_for_regeneration,
                active_chat_id,
                user["id"],
                payload.regenerate_message_id,
                db_path,
            )
            if regen_result is None or regen_result.get("error"):
                raise HTTPException(
                    status_code=400,
                    detail=(regen_result or {}).get(
                        "error", "Не удалось подготовить чат к перегенерации."
                    ),
                )
            saved_user_msg_id = regen_result["last_user_message"]["id"]
            regen_prior_variants = list(regen_result.get("prior_variants") or [])
            clean_messages = await asyncio.to_thread(
                lambda: get_chat_history_for_llm(active_chat_id, db_path, user_id=user["id"])
            )
        else:
            if active_chat_id is None:
                title_seed = (
                    raw_user_text
                    or (all_stored_attachments[0]["filename"] if all_stored_attachments else "Новый чат")
                )
                created = await asyncio.to_thread(
                    create_chat, user["id"], derive_chat_title(title_seed), db_path
                )
                active_chat_id = created["id"]
                active_chat_title = created["title"]
            elif active_chat_title == "Новый чат":
                existing_history = await asyncio.to_thread(
                    lambda: get_chat_history_for_llm(active_chat_id, db_path, user_id=user["id"])
                )
                if len(existing_history) == 0:
                    title_seed = (
                        raw_user_text
                        or (all_stored_attachments[0]["filename"] if all_stored_attachments else "Новый чат")
                    )
                    new_title = derive_chat_title(title_seed)
                    await asyncio.to_thread(
                        rename_chat, active_chat_id, user["id"], new_title, db_path
                    )
                    active_chat_title = new_title

            saved_user_msg = await asyncio.to_thread(
                lambda: add_message(
                    active_chat_id,
                    "user",
                    latest_user_text,
                    None,
                    None,
                    None,
                    all_stored_attachments,
                    None,
                    db_path,
                    ignore_missing_chat=True,
                )
            )
            if saved_user_msg is None:
                raise HTTPException(status_code=404, detail="Чат не найден.")
            saved_user_msg_id = saved_user_msg["id"]
            clean_messages = await asyncio.to_thread(
                lambda: get_chat_history_for_llm(active_chat_id, db_path, user_id=user["id"])
            )
    else:
        clean_messages = stateless_messages

    # В режиме инкогнито глобальная память не подгружается и не изменяется
    memory_facts = (
        []
        if is_incognito
        else await asyncio.to_thread(list_memory_facts, user["id"], db_path)
    )

    requested_thinking_level = normalize_thinking_level(payload.thinking_level)
    trivial_user_message = is_trivial_message(latest_user_text)
    effective_thinking_level = resolve_effective_thinking_level(
        requested_thinking_level, latest_user_text, selected_model
    )
    if (
        search_was_enabled
        and requested_thinking_level == "auto"
        and selected_model == FLASH_MODEL_ID
        and effective_thinking_level == "low"
    ):
        effective_thinking_level = "medium"
    requested_think = payload.think if payload.think is not None else payload.enable_thinking

    logger.info(
        "Запрос /api/chat | user=%s | pro=%s | mode=%s | model=%s | think=%s | req_level=%s | eff_level=%s | trivial=%s | incognito=%s | search_mode=%s | images=%d | presets=%s | domains=%s",
        user.get("username"),
        has_pro_access,
        payload.mode,
        selected_model,
        requested_think,
        requested_thinking_level,
        effective_thinking_level,
        trivial_user_message,
        is_incognito,
        payload.search_mode,
        len(prepared_images),
        payload.search_presets,
        payload.search_domains,
    )

    async def event_generator():
        request.app.state.active_generations = (
            getattr(request.app.state, "active_generations", 0) + 1
        )
        thinking_chunks: list[str] = []
        answer_chunks: list[str] = []
        model_meta: dict | None = None
        sources_items: list[dict] = []
        client_sources_items: list[dict] = []
        error_message: str | None = None
        anonymized_system_prompt: str = ""
        saved_assistant_msg = False
        was_cancelled = False
        was_hard_abort = False
        effective_thinking = False
        base_system_prompt = ""
        dialog_messages: list[dict] = [dict(m) for m in clean_messages if m.get("role") != "system"]
        allow_cjk_output = should_allow_cjk(latest_user_text)
        fallback_attempted = False
        done_emitted = False
        first_token_emitted = False
        quota_refunded = False
        ollama_sem = get_ollama_semaphore(request.app)
        acquired_ollama_sem = False

        async def _maybe_refund_quota(reason: str, *, schedule_bg: bool = False) -> None:
            nonlocal quota_refunded
            if quota_refunded or first_token_emitted:
                return
            quota_refunded = True
            if schedule_bg:
                _schedule_bg_task(
                    request.app,
                    asyncio.to_thread(refund_quota, user["id"], selected_model, db_path),
                )
                return
            try:
                await asyncio.shield(
                    asyncio.to_thread(refund_quota, user["id"], selected_model, db_path)
                )
            except (asyncio.CancelledError, GeneratorExit):
                _schedule_bg_task(
                    request.app,
                    asyncio.to_thread(refund_quota, user["id"], selected_model, db_path),
                )
            except Exception as ref_exc:
                logger.warning("Не удалось вернуть квоту (%s): %s", reason, ref_exc)

        def _build_done_payload(
            *,
            message_id: int | None = None,
            variants_val: list[dict] | None = None,
            active_variant_index_val: int | None = None,
            thinking_truncated_val: bool = False,
            has_thinking_val: bool = False,
            done_reason_val: str | None = None,
            interrupted_val: bool = False,
            thinking_interrupted_val: bool = False,
            eval_count_val: int | None = None,
            total_duration_ms_val: int | None = None,
        ) -> dict:
            return {
                "model": selected_model,
                "message_id": message_id,
                "variants": variants_val,
                "active_variant_index": active_variant_index_val,
                "incognito": is_incognito,
                "quota": quota_info,
                "thinking_enabled": effective_thinking,
                "thinking_level": effective_thinking_level,
                "requested_thinking_level": requested_thinking_level,
                "effective_thinking_level": effective_thinking_level,
                "thinking_truncated": thinking_truncated_val,
                "has_thinking": has_thinking_val,
                "done_reason": done_reason_val,
                "interrupted": interrupted_val,
                "thinking_interrupted": thinking_interrupted_val,
                "eval_count": eval_count_val,
                "total_duration_ms": total_duration_ms_val,
            }

        async def _iter_no_think_fallback(
            thought_text: str,
            fb_state: dict,
        ):
            nonlocal fallback_attempted, was_cancelled
            fallback_attempted = True
            yield format_sse(
                "status",
                {
                    "stage": "generating",
                    "level": "info",
                    "message": "Формирование финального ответа...",
                },
            )
            fb_base_prompt = base_system_prompt or build_runtime_system_prompt(selected_model)
            fallback_depth_prefix = build_thinking_system_prefix(
                think_enabled=False,
                thinking_level=effective_thinking_level,
                base_think_instruction="",
                user_text=latest_user_text,
                is_trivial=trivial_user_message,
                model_id=selected_model,
            )
            fallback_system = (
                f"{fallback_depth_prefix}\n\n{fb_base_prompt}"
                if fallback_depth_prefix
                else fb_base_prompt
            )
            thought_excerpt = _trim_thought_for_fallback(thought_text) if thought_text.strip() else ""
            fallback_dialog = [dict(m) for m in dialog_messages]
            if thought_excerpt:
                fallback_context_note = (
                    "Внутренние предварительные заметки анализа (НЕ повторяй их дословно и НЕ выводи блок мыслей — "
                    "сразу дай чистый, завершённый финальный ответ пользователю):\n"
                    f"{thought_excerpt}"
                )
                if fallback_dialog:
                    last_msg = dict(fallback_dialog[-1])
                    last_msg["content"] = (
                        f"{last_msg.get('content', '')}\n\n[{fallback_context_note}]"
                    ).strip()
                    fallback_dialog[-1] = last_msg
                else:
                    fallback_dialog = [{"role": "user", "content": fallback_context_note}]
            elif not fallback_dialog and latest_user_text:
                fallback_dialog = [{"role": "user", "content": latest_user_text}]
            fallback_messages = [
                {"role": "system", "content": fallback_system},
                *fallback_dialog,
            ]

            fb_chunks: list[str] = []
            fb_done_reason: str | None = None
            fb_interrupted = False
            try:
                async for fb_kind, fb_payload in _stream_with_sse_heartbeat(
                    stream_chat_completion(
                        client,
                        selected_model,
                        fallback_messages,
                        think=False,
                        thinking_level=effective_thinking_level,
                        allow_cjk=allow_cjk_output,
                        is_trivial=trivial_user_message,
                    ),
                    is_disconnected=request.is_disconnected,
                ):
                    if fb_kind == "ping":
                        yield str(fb_payload)
                        continue
                    fb_chunk = fb_payload
                    if await request.is_disconnected():
                        was_cancelled = True
                        break
                    if fb_chunk["type"] == "token":
                        fb_content = str(fb_chunk.get("content") or "")
                        if not allow_cjk_output and fb_content and contains_cjk(fb_content):
                            fb_content = sanitize_unexpected_cjk(fb_content, allow_cjk=False)
                        if fb_content:
                            fb_chunks.append(fb_content)
                            answer_chunks.append(fb_content)
                            yield format_sse("token", {"content": fb_content})
                    elif fb_chunk["type"] == "done":
                        fb_done_reason = fb_chunk.get("done_reason")
                        fb_interrupted = bool(
                            fb_chunk.get("interrupted") or fb_done_reason == "interrupted"
                        )
            except (asyncio.CancelledError, GeneratorExit):
                was_cancelled = True
            except Exception as fb_exc:
                fb_interrupted = True
                logger.warning(
                    "Фоллбэк-дозапрос финального ответа (%s) завершился с ошибкой: %s",
                    selected_model,
                    fb_exc,
                )

            fb_clean = sanitize_unexpected_cjk(
                strip_untagged_monologue_prefix(strip_think_tags("".join(fb_chunks))),
                allow_cjk=allow_cjk_output,
                collapse_spaces=False,
            )
            fb_state["clean_answer"] = fb_clean
            fb_state["done_reason"] = fb_done_reason
            fb_state["interrupted"] = fb_interrupted

        try:
            model_info = MODELS[selected_model]
            effective_thinking = resolve_effective_thinking(
                selected_model,
                requested_think,
                mode=payload.mode,
                routed_category=routed_category,
                is_trivial=trivial_user_message,
                thinking_level=requested_thinking_level,
            )
            model_meta = {
                "model": model_info["id"],
                "name": model_info["name"],
                "icon": model_info["icon"],
                "badge": model_info["badge"],
                "color": model_info["color"],
                "supports_thinking": bool(model_info.get("supports_thinking", False)),
                "thinking_enabled": effective_thinking,
                "thinking_level": effective_thinking_level,
                "requested_thinking_level": requested_thinking_level,
                "effective_thinking_level": effective_thinking_level,
                "mode": payload.mode,
                "routed_category": routed_category,
                "chat_id": active_chat_id,
                "chat_title": active_chat_title,
                "incognito": is_incognito,
                "server_datetime": format_current_datetime_ru(),
            }
            # Первым SSE-пакетом всегда отправляем метаданные выбранной модели
            yield format_sse("meta", model_meta)
            if payload.mode != "manual":
                yield format_sse(
                    "status",
                    {
                        "stage": "routing",
                        "level": "info",
                        "message": f"Выбрана модель: {model_info['name']} (Авто)",
                    },
                )

            async def _acquire_ollama_slot():
                nonlocal acquired_ollama_sem, was_cancelled
                if acquired_ollama_sem:
                    return
                acquire_task = asyncio.create_task(ollama_sem.acquire())
                try:
                    while not acquire_task.done():
                        try:
                            await asyncio.wait_for(
                                asyncio.shield(acquire_task),
                                timeout=SSE_HEARTBEAT_INTERVAL_SECONDS,
                            )
                        except TimeoutError:
                            if await request.is_disconnected():
                                was_cancelled = True
                                acquire_task.cancel()
                                try:
                                    await acquire_task
                                except asyncio.CancelledError:
                                    pass
                                else:
                                    ollama_sem.release()
                                return
                            yield SSE_KEEPALIVE_COMMENT
                    await acquire_task
                    acquired_ollama_sem = True
                except BaseException:
                    if not acquired_ollama_sem:
                        if (
                            acquire_task.done()
                            and not acquire_task.cancelled()
                            and acquire_task.exception() is None
                        ):
                            ollama_sem.release()
                        elif not acquire_task.done():
                            acquire_task.cancel()
                            try:
                                await acquire_task
                            except asyncio.CancelledError:
                                pass
                            else:
                                ollama_sem.release()
                    raise

            def _release_ollama_slot() -> None:
                nonlocal acquired_ollama_sem
                if acquired_ollama_sem:
                    acquired_ollama_sem = False
                    ollama_sem.release()

            image_analysis_block = ""
            vision_failed = False
            use_vision_pipeline = model_uses_vision_pipeline(selected_model)
            direct_vision_images = (
                [img["image_base64"] for img in prepared_images if img.get("image_base64")]
                if (prepared_images and not use_vision_pipeline)
                else []
            )
            if prepared_images:
                yield format_sse(
                    "status",
                    {
                        "stage": "vision",
                        "level": "info",
                        "message": "Анализ изображения модулем зрения...",
                    },
                )
                if use_vision_pipeline:
                    async for hb in _acquire_ollama_slot():
                        yield hb
                    if was_cancelled:
                        return
                    vision_task = asyncio.create_task(
                        analyze_images_batch(
                            client,
                            prepared_images,
                            user_question=latest_user_text,
                        )
                    )
                    vision_task.add_done_callback(
                        lambda t: None if t.cancelled() else t.exception()
                    )
                    try:
                        while not vision_task.done():
                            try:
                                await asyncio.wait_for(
                                    asyncio.shield(vision_task),
                                    timeout=SSE_HEARTBEAT_INTERVAL_SECONDS,
                                )
                            except TimeoutError:
                                if await request.is_disconnected():
                                    was_cancelled = True
                                    vision_task.cancel()
                                    break
                                yield SSE_KEEPALIVE_COMMENT
                        if was_cancelled:
                            return
                        image_analysis_block, vision_meta = await vision_task
                        if saved_user_msg_id is not None and vision_meta:
                            await asyncio.to_thread(
                                update_message_attachments,
                                saved_user_msg_id,
                                [*prepared_attachments, *vision_meta],
                                db_path,
                            )
                    except (
                        VisionError,
                        OllamaConnectionError,
                        OllamaModelNotFoundError,
                        OllamaAPIError,
                        httpx.TimeoutException,
                        httpx.HTTPError,
                    ) as vis_exc:
                        vision_failed = True
                        err_reason = format_exception_reason(vis_exc)
                        logging.getLogger("ilkor.vision").warning(
                            "Ошибка модуля зрения ilkor-vision: %s", err_reason
                        )
                        yield format_sse(
                            "status",
                            {
                                "stage": "warning",
                                "level": "warning",
                                "message": f"Не удалось распознать изображение ({err_reason}), продолжаю ответ по тексту.",
                            },
                        )
                    finally:
                        if not vision_task.done():
                            vision_task.cancel()
                        await asyncio.gather(vision_task, return_exceptions=True)
                        _release_ollama_slot()

            search_query_used: str | None = None
            if search_was_enabled:
                prior_dialog = [
                    {
                        "role": m.get("role"),
                        "content": clean_dialog_message_for_rewrite(str(m.get("content") or "")),
                    }
                    for m in clean_messages[:-1]
                    if m.get("role") in ("user", "assistant")
                ]
                prior_dialog = [m for m in prior_dialog if m["content"]][-4:]
                status_queue: asyncio.Queue[dict | None] = asyncio.Queue()

                async def _emit_search_status(event_payload: dict) -> None:
                    await status_queue.put(event_payload)

                raw_search_query = (payload.search_query or "").strip() or latest_user_text

                async def _run_search_task() -> dict:
                    try:
                        return await perform_web_search(
                            client,
                            raw_search_query,
                            dialog_history=prior_dialog,
                            search_mode=payload.search_mode,
                            presets=payload.search_presets,
                            custom_domains=payload.search_domains,
                            on_status=_emit_search_status,
                        )
                    finally:
                        await status_queue.put(None)

                search_task = asyncio.create_task(_run_search_task())
                search_task.add_done_callback(
                    lambda t: None if t.cancelled() else t.exception()
                )
                try:
                    while True:
                        try:
                            queued_status = await asyncio.wait_for(
                                status_queue.get(),
                                timeout=SSE_HEARTBEAT_INTERVAL_SECONDS,
                            )
                        except TimeoutError:
                            if await request.is_disconnected():
                                was_cancelled = True
                                search_task.cancel()
                                break
                            yield SSE_KEEPALIVE_COMMENT
                            continue
                        if queued_status is None:
                            break
                        yield format_sse("status", queued_status)
                        if await request.is_disconnected():
                            was_cancelled = True
                            search_task.cancel()
                            break
                    if not was_cancelled:
                        search_payload = await search_task
                    else:
                        await asyncio.gather(search_task, return_exceptions=True)
                        search_payload = {"items": [], "query": None, "warning": None}
                except asyncio.CancelledError:
                    if not search_task.done():
                        search_task.cancel()
                    await asyncio.gather(search_task, return_exceptions=True)
                    raise
                except Exception as search_exc:
                    logger.warning("Непредвиденная ошибка веб-поиска: %s", search_exc)
                    search_payload = {
                        "query": latest_user_text,
                        "mode": payload.search_mode,
                        "domains": [],
                        "items": [],
                        "errors": [str(search_exc)],
                        "warning": "Поиск не дал результатов (ошибка сервиса поиска), отвечаю без интернета.",
                    }
                finally:
                    if not search_task.done():
                        search_task.cancel()

                if was_cancelled:
                    return

                sources_items = search_payload.get("items", [])
                client_sources_items = [
                    sanitize_source_for_client(item) for item in sources_items
                ]
                search_query_used = search_payload.get("query") or None
                yield format_sse(
                    "sources",
                    {**search_payload, "items": client_sources_items},
                )

                if len(sources_items) == 0 or search_payload.get("warning"):
                    yield format_sse(
                        "status",
                        {
                            "stage": "warning",
                            "level": "warning",
                            "message": (
                                search_payload.get("warning")
                                or "Поиск не дал результатов, отвечаю без интернета."
                            ),
                            "errors": search_payload.get("errors", []),
                        },
                    )

            folder_name: str | None = None
            folder_system_prompt: str | None = None
            if not is_incognito and active_chat_id is not None:
                folder_name, folder_system_prompt = await asyncio.to_thread(
                    get_chat_folder_system_prompt,
                    active_chat_id,
                    user["id"],
                    db_path,
                )

            # Системный промпт для LLM включает глобальную память и инструкцию папки, а обезличенный — нет;
            # блок <search_results> и <image_analysis> передаются прямо в последнем сообщении пользователя.
            if effective_thinking and selected_model == FLASH_MODEL_ID:
                base_system_prompt = build_flash_think_system_prompt(
                    thinking_level=effective_thinking_level,
                    user_text=latest_user_text,
                    search_results=sources_items,
                    memory_facts=memory_facts,
                    search_enabled=search_was_enabled,
                    folder_system_prompt=folder_system_prompt,
                    folder_name=folder_name,
                )
                system_prompt = base_system_prompt
                anonymized_system_prompt = build_flash_think_system_prompt(
                    thinking_level=effective_thinking_level,
                    user_text=latest_user_text,
                    search_results=sources_items,
                    memory_facts=None,
                    search_enabled=search_was_enabled,
                )
            else:
                base_system_prompt = build_runtime_system_prompt(
                    selected_model,
                    search_results=sources_items,
                    search_query=search_query_used,
                    memory_facts=memory_facts,
                    search_enabled=search_was_enabled,
                    include_search_block=False,
                    folder_system_prompt=folder_system_prompt,
                    folder_name=folder_name,
                )
                base_anonymized_prompt = build_runtime_system_prompt(
                    selected_model,
                    search_results=sources_items,
                    search_query=search_query_used,
                    memory_facts=None,
                    search_enabled=search_was_enabled,
                    include_search_block=False,
                )
                thinking_prefix = build_thinking_system_prefix(
                    think_enabled=effective_thinking,
                    thinking_level=requested_thinking_level,
                    base_think_instruction=THINKING_SYSTEM_INSTRUCTION,
                    user_text=latest_user_text,
                    is_trivial=trivial_user_message,
                    model_id=selected_model,
                )
                if thinking_prefix:
                    system_prompt = f"{thinking_prefix}\n\n{base_system_prompt}"
                    anonymized_system_prompt = (
                        f"{thinking_prefix}\n\n{base_anonymized_prompt}"
                    )
                else:
                    system_prompt = base_system_prompt
                    anonymized_system_prompt = base_anonymized_prompt

            if vision_failed:
                vision_fallback_note = (
                    "\n\nСистемная пометка: Пользователь прикрепил изображение, но модуль распознавания "
                    "временно не смог его обработать. Коротко сообщи об этом пользователю и попроси "
                    "повторить отправку или описать вопрос текстом."
                )
                system_prompt = f"{system_prompt}{vision_fallback_note}"
                anonymized_system_prompt = f"{anonymized_system_prompt}{vision_fallback_note}"

            dialog_messages = [dict(m) for m in clean_messages if m["role"] != "system"]
            if (search_was_enabled or image_analysis_block or direct_vision_images) and dialog_messages:
                for idx in range(len(dialog_messages) - 1, -1, -1):
                    if dialog_messages[idx].get("role") == "user":
                        user_msg_content = str(dialog_messages[idx].get("content", ""))
                        if search_was_enabled:
                            user_msg_content = inject_search_context_into_user_message(
                                user_msg_content,
                                search_results=sources_items,
                                search_query=search_query_used,
                                search_enabled=search_was_enabled,
                            )
                        if image_analysis_block:
                            user_msg_content = inject_image_analysis_into_user_message(
                                user_msg_content,
                                image_analysis_block,
                            )
                        dialog_messages[idx]["content"] = user_msg_content
                        if direct_vision_images:
                            dialog_messages[idx]["images"] = direct_vision_images
                        break

            allow_cjk_output = should_allow_cjk(latest_user_text)
            cjk_sanitized_warned = False

            ollama_dialog_messages = [dict(m) for m in dialog_messages]
            if effective_thinking and not allow_cjk_output and ollama_dialog_messages:
                user_think_rule = build_user_think_language_suffix(latest_user_text)
                for idx in range(len(ollama_dialog_messages) - 1, -1, -1):
                    if ollama_dialog_messages[idx].get("role") == "user":
                        base_u = str(ollama_dialog_messages[idx].get("content", "")).rstrip()
                        ollama_dialog_messages[idx]["content"] = (
                            f"{base_u}\n\n{user_think_rule}" if base_u else user_think_rule
                        )
                        break

            ollama_messages = [
                {"role": "system", "content": system_prompt},
                *ollama_dialog_messages,
            ]

            gen_status = (
                "Размышление и подготовка ответа..."
                if effective_thinking
                else (
                    "Мгновенный ответ..."
                    if selected_model in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID)
                    else (
                        "Быстрая генерация ответа..."
                        if selected_model == FLASH_MODEL_ID
                        else "Генерация ответа..."
                    )
                )
            )
            yield format_sse(
                "status",
                {"stage": "generating", "level": "info", "message": gen_status},
            )

            async for hb in _acquire_ollama_slot():
                yield hb
            if was_cancelled:
                return

            async with asyncio.timeout(CHAT_GENERATION_DEADLINE_SECONDS):
                async for kind, item in _stream_with_sse_heartbeat(
                    stream_chat_completion(
                        client,
                        selected_model,
                        ollama_messages,
                        think=effective_thinking,
                        thinking_level=effective_thinking_level,
                        allow_cjk=allow_cjk_output,
                        is_trivial=trivial_user_message,
                    ),
                    is_disconnected=request.is_disconnected,
                ):
                    if kind == "ping":
                        yield str(item)
                        continue
                    chunk = item
                    if await request.is_disconnected():
                        logger.info("Клиент отключился, генерация прервана.")
                        was_cancelled = True
                        break

                    if chunk["type"] == "token":
                        raw_thinking = str(chunk.get("thinking") or "") if effective_thinking else ""
                        raw_content = str(chunk.get("content") or "")

                        if not allow_cjk_output:
                            if raw_thinking and contains_cjk(raw_thinking):
                                raw_thinking = sanitize_unexpected_cjk(raw_thinking, allow_cjk=False)
                                cjk_sanitized_warned = True
                            if raw_content and contains_cjk(raw_content):
                                raw_content = sanitize_unexpected_cjk(raw_content, allow_cjk=False)
                                cjk_sanitized_warned = True

                        if raw_thinking:
                            first_token_emitted = True
                            thinking_chunks.append(raw_thinking)
                            yield format_sse("thinking", {"content": raw_thinking})

                        if raw_content:
                            first_token_emitted = True
                            answer_chunks.append(raw_content)
                            yield format_sse("token", {"content": raw_content})
                    elif chunk["type"] == "done":
                        if cjk_sanitized_warned:
                            logger.warning(
                                "Обнаружены и удалены случайные CJK-символы из ответа модели %s",
                                selected_model,
                            )
                        has_real_thinking = bool(
                            effective_thinking and "".join(thinking_chunks).strip()
                        )
                        thinking_truncated = bool(chunk.get("thinking_truncated")) and has_real_thinking
                        if thinking_truncated:
                            note_delta = f"\n\n{THINKING_DEPTH_LIMIT_NOTE}"
                            thinking_chunks.append(note_delta)
                            yield format_sse("thinking", {"content": note_delta})

                        full_thinking = sanitize_unexpected_cjk(
                            "".join(thinking_chunks).strip() if has_real_thinking else "",
                            allow_cjk=allow_cjk_output,
                            collapse_spaces=True,
                        )
                        raw_answer_joined = strip_think_tags("".join(answer_chunks))
                        if not effective_thinking:
                            raw_answer_joined = strip_untagged_monologue_prefix(raw_answer_joined)
                        clean_answer = sanitize_unexpected_cjk(
                            raw_answer_joined,
                            allow_cjk=allow_cjk_output,
                            collapse_spaces=False,
                        )
                        done_reason = chunk.get("done_reason")
                        stream_interrupted = bool(
                            chunk.get("interrupted") or done_reason == "interrupted"
                        )

                        # Если поток оборвался во время мыслей до начала ответа или модель потратила бюджет на thinking,
                        # автоматически выполняем один быстрый дозапрос финального ответа с think=False.
                        need_fallback = bool(
                            effective_thinking
                            and not was_cancelled
                            and not fallback_attempted
                            and not clean_answer.strip()
                            and (
                                full_thinking
                                or thinking_truncated
                                or stream_interrupted
                                or chunk.get("thinking_unclosed")
                                or done_reason == "length"
                            )
                        )
                        if need_fallback:
                            logger.info(
                                "Запускаю авто-фоллбэк think=False для %s (done_reason=%s, interrupted=%s, thinking_chars=%d)",
                                selected_model,
                                done_reason,
                                stream_interrupted,
                                len(full_thinking),
                            )
                            fb_state: dict = {}
                            async for fb_sse in _iter_no_think_fallback(full_thinking, fb_state):
                                yield fb_sse
                            fb_clean = str(fb_state.get("clean_answer") or "")
                            if fb_clean.strip():
                                clean_answer = fb_clean
                                done_reason = fb_state.get("done_reason") or "stop"
                                stream_interrupted = False

                        thinking_interrupted = bool(
                            effective_thinking
                            and full_thinking
                            and not clean_answer.strip()
                            and (
                                chunk.get("thinking_unclosed")
                                or done_reason in ("length", "interrupted")
                                or thinking_truncated
                                or not answer_chunks
                            )
                        )
                        stored_text = (
                            f"<think>\n{full_thinking}\n</think>\n\n{clean_answer}".strip()
                            if full_thinking
                            else clean_answer
                        )

                        saved_msg_id: int | None = None
                        saved_variants: list[dict] | None = None
                        saved_active_idx: int | None = None
                        if active_chat_id is not None:
                            restore_done_only = bool(regen_prior_variants and not stored_text.strip())
                            saved = await asyncio.to_thread(
                                lambda: add_message(
                                    active_chat_id,
                                    "assistant",
                                    stored_text,
                                    model_meta,
                                    client_sources_items,
                                    None,
                                    None,
                                    anonymized_system_prompt,
                                    db_path,
                                    ignore_missing_chat=True,
                                    prior_variants=regen_prior_variants,
                                    restore_prior_only=restore_done_only,
                                )
                            )
                            if saved is not None:
                                saved_msg_id = saved["id"]
                                saved_variants = saved.get("variants")
                                saved_active_idx = saved.get("active_variant_index")
                            saved_assistant_msg = True

                        done_emitted = True
                        yield format_sse(
                            "done",
                            _build_done_payload(
                                message_id=saved_msg_id,
                                variants_val=saved_variants,
                                active_variant_index_val=saved_active_idx,
                                thinking_truncated_val=thinking_truncated,
                                has_thinking_val=bool(full_thinking),
                                done_reason_val=done_reason,
                                interrupted_val=stream_interrupted,
                                thinking_interrupted_val=thinking_interrupted,
                                eval_count_val=chunk.get("eval_count"),
                                total_duration_ms_val=chunk.get("total_duration_ms"),
                            ),
                        )

                        # Фоновое выборочное извлечение важных фактов в глобальную память (не в инкогнито)
                        if (
                            not is_incognito
                            and clean_answer.strip()
                            and not was_cancelled
                            and not is_likely_noise(latest_user_text)
                        ):
                            _schedule_bg_task(
                                request.app,
                                extract_and_store_memory(
                                    client,
                                    user["id"],
                                    latest_user_text,
                                    clean_answer,
                                    active_chat_id,
                                    db_path,
                                    force_manual=False,
                                    semaphore=get_memory_extract_semaphore(request.app),
                                ),
                            )
        except (asyncio.CancelledError, GeneratorExit):
            logger.debug("Поток генерации тихо завершён при закрытии соединения или остановке сервера.")
            was_cancelled = True
            was_hard_abort = True
        except OllamaConnectionError:
            await _maybe_refund_quota("ollama_unreachable")
            error_message = (
                f"Не удалось подключиться к Ollama ({OLLAMA_BASE_URL}). "
                "Убедитесь, что Ollama запущена."
            )
            yield format_sse(
                "error",
                {"code": "ollama_unreachable", "message": error_message},
            )
            if not done_emitted:
                done_emitted = True
                yield format_sse(
                    "done",
                    _build_done_payload(
                        variants_val=regen_prior_variants or None,
                        active_variant_index_val=(len(regen_prior_variants) - 1) if regen_prior_variants else None,
                        done_reason_val="error",
                        interrupted_val=True,
                    ),
                )
        except OllamaModelNotFoundError as exc:
            await _maybe_refund_quota("model_not_found")
            error_message = (
                f"Модель «{exc.model}» не найдена в Ollama. "
                "Проверьте список командой `ollama list`."
            )
            yield format_sse(
                "error",
                {"code": "model_not_found", "message": error_message},
            )
            if not done_emitted:
                done_emitted = True
                yield format_sse(
                    "done",
                    _build_done_payload(
                        variants_val=regen_prior_variants or None,
                        active_variant_index_val=(len(regen_prior_variants) - 1) if regen_prior_variants else None,
                        done_reason_val="error",
                        interrupted_val=True,
                    ),
                )
        except OllamaAPIError as exc:
            await _maybe_refund_quota("ollama_error")
            error_message = str(exc)
            yield format_sse(
                "error",
                {"code": "ollama_error", "message": error_message},
            )
            if not done_emitted:
                done_emitted = True
                yield format_sse(
                    "done",
                    _build_done_payload(
                        variants_val=regen_prior_variants or None,
                        active_variant_index_val=(len(regen_prior_variants) - 1) if regen_prior_variants else None,
                        done_reason_val="error",
                        interrupted_val=True,
                    ),
                )
        except (
            TimeoutError,
            httpx.ReadTimeout,
            httpx.RemoteProtocolError,
            httpx.TimeoutException,
            httpx.TransportError,
        ) as exc:
            await _maybe_refund_quota("stream_timeout_or_transport")
            logger.warning(
                "Сетевой обрыв или таймаут во время SSE-стриминга (%s): %s",
                type(exc).__name__,
                exc,
            )
            allow_cjk_err = should_allow_cjk(latest_user_text)
            full_thinking_err = sanitize_unexpected_cjk(
                "".join(thinking_chunks).strip() if effective_thinking else "",
                allow_cjk=allow_cjk_err,
                collapse_spaces=True,
            )
            clean_answer_err = sanitize_unexpected_cjk(
                strip_think_tags("".join(answer_chunks)),
                allow_cjk=allow_cjk_err,
                collapse_spaces=False,
            )
            err_done_reason = "interrupted"
            err_interrupted = True
            if (
                effective_thinking
                and not was_cancelled
                and not fallback_attempted
                and not clean_answer_err.strip()
            ):
                fb_err_state: dict = {}
                async for fb_sse in _iter_no_think_fallback(full_thinking_err, fb_err_state):
                    yield fb_sse
                fb_err_clean = str(fb_err_state.get("clean_answer") or "")
                if fb_err_clean.strip():
                    clean_answer_err = fb_err_clean
                    err_done_reason = fb_err_state.get("done_reason") or "stop"
                    err_interrupted = False

            stored_err_text = (
                f"<think>\n{full_thinking_err}\n</think>\n\n{clean_answer_err}".strip()
                if full_thinking_err
                else clean_answer_err
            )
            saved_err_msg_id: int | None = None
            saved_err_variants: list[dict] | None = None
            saved_err_active_idx: int | None = None
            if active_chat_id is not None and not saved_assistant_msg:
                restore_err_only = bool(regen_prior_variants and not stored_err_text.strip())
                try:
                    saved_err = await asyncio.to_thread(
                        lambda: add_message(
                            active_chat_id,
                            "assistant",
                            stored_err_text,
                            model_meta,
                            client_sources_items,
                            None,
                            None,
                            anonymized_system_prompt,
                            db_path,
                            ignore_missing_chat=True,
                            prior_variants=regen_prior_variants,
                            restore_prior_only=restore_err_only,
                        )
                    )
                    if saved_err is not None:
                        saved_err_msg_id = saved_err["id"]
                        saved_err_variants = saved_err.get("variants")
                        saved_err_active_idx = saved_err.get("active_variant_index")
                    saved_assistant_msg = True
                except Exception as save_exc:
                    logger.warning("Не удалось сохранить прерванный ответ: %s", save_exc)
            if not done_emitted:
                done_emitted = True
                yield format_sse(
                    "done",
                    _build_done_payload(
                        message_id=saved_err_msg_id,
                        variants_val=saved_err_variants,
                        active_variant_index_val=saved_err_active_idx,
                        has_thinking_val=bool(full_thinking_err),
                        done_reason_val=err_done_reason,
                        interrupted_val=err_interrupted,
                        thinking_interrupted_val=bool(
                            effective_thinking
                            and full_thinking_err
                            and not clean_answer_err.strip()
                        ),
                    ),
                )
        except Exception as exc:
            await _maybe_refund_quota("internal_error")
            logger.exception("Непредвиденная ошибка при стриминге ответа: %s", exc)
            error_message = "Внутренняя ошибка сервера при обработке запроса."
            yield format_sse(
                "error",
                {"code": "internal_error", "message": error_message},
            )
            if not done_emitted:
                done_emitted = True
                yield format_sse(
                    "done",
                    _build_done_payload(
                        variants_val=regen_prior_variants or None,
                        active_variant_index_val=(len(regen_prior_variants) - 1) if regen_prior_variants else None,
                        done_reason_val="error",
                        interrupted_val=True,
                    ),
                )
        finally:
            if (was_cancelled or error_message) and not first_token_emitted and not quota_refunded:
                await _maybe_refund_quota(
                    "cancelled_before_first_token",
                    schedule_bg=was_hard_abort,
                )
            if active_chat_id is not None and not saved_assistant_msg:
                allow_cjk_final = should_allow_cjk(latest_user_text)
                full_thinking = sanitize_unexpected_cjk(
                    "".join(thinking_chunks).strip() if effective_thinking else "",
                    allow_cjk=allow_cjk_final,
                    collapse_spaces=True,
                )
                clean_answer = sanitize_unexpected_cjk(
                    strip_think_tags("".join(answer_chunks)),
                    allow_cjk=allow_cjk_final,
                    collapse_spaces=False,
                )
                final_text = (
                    f"<think>\n{full_thinking}\n</think>\n\n{clean_answer}".strip()
                    if full_thinking
                    else clean_answer
                )
                restore_only = bool(regen_prior_variants and not final_text.strip())
                if not restore_only and was_cancelled and not final_text.strip() and not error_message:
                    final_text = "_Генерация остановлена пользователем._"
                try:
                    if was_hard_abort:
                        _schedule_bg_task(
                            request.app,
                            asyncio.to_thread(
                                add_message,
                                active_chat_id,
                                "assistant",
                                final_text,
                                model_meta,
                                client_sources_items,
                                error_message,
                                None,
                                anonymized_system_prompt,
                                db_path,
                                ignore_missing_chat=True,
                                prior_variants=regen_prior_variants,
                                restore_prior_only=restore_only,
                            ),
                        )
                    else:
                        await asyncio.shield(
                            asyncio.to_thread(
                                lambda: add_message(
                                    active_chat_id,
                                    "assistant",
                                    final_text,
                                    model_meta,
                                    client_sources_items,
                                    error_message,
                                    None,
                                    anonymized_system_prompt,
                                    db_path,
                                    ignore_missing_chat=True,
                                    prior_variants=regen_prior_variants,
                                    restore_prior_only=restore_only,
                                )
                            )
                        )
                except (asyncio.CancelledError, GeneratorExit):
                    pass
                except Exception as db_exc:
                    logger.exception("Ошибка сохранения ответа в SQLite: %s", db_exc)
            if acquired_ollama_sem:
                acquired_ollama_sem = False
                ollama_sem.release()
            _release_user_generation_slot(request.app, int(user["id"]))
            request.app.state.active_generations = max(
                0, getattr(request.app.state, "active_generations", 1) - 1
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
