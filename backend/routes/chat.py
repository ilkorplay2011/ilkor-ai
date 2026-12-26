"""Тонкий FastAPI-роутер чата (/health, /models, /chat), делегирующий логику в `backend.chat_pipeline`."""

from __future__ import annotations

import asyncio
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

import config
from backend.auth import get_current_user, get_optional_user
from backend.chat_pipeline.context import PreparedChatContext, prepare_chat_context
from backend.chat_pipeline.helpers import (
    CHAT_GENERATION_DEADLINE_SECONDS,
    MAX_CONCURRENT_GENERATIONS_PER_USER,
    SSE_HEARTBEAT_INTERVAL_SECONDS,
    SSE_KEEPALIVE_COMMENT,
    THINKING_DEPTH_LIMIT_NOTE,
    THINKING_SYSTEM_INSTRUCTION,
    _acquire_user_generation_slot,
    _reap_task_exception,
    _release_user_generation_slot,
    _schedule_bg_task,
    _stream_with_sse_heartbeat,
    _trim_thought_for_fallback,
    format_sse,
    resolve_effective_thinking,
)
from backend.chat_pipeline.schemas import (
    MAX_CHAT_REQUEST_BODY_BYTES,
    AttachmentPayload,
    ChatMessage,
    ChatRequest,
    ImagePayload,
    _collect_and_validate_images,
    _format_attachments_for_prompt,
    _parse_chat_request_bounded,
    _prepare_attachments_for_storage,
)
from backend.chat_pipeline.stream import create_chat_event_generator
from backend.database import (
    compute_quota_info,
    get_global_limits,
    user_has_pro_access,
)
from backend.ollama_client import check_ollama_status, stream_chat_completion
from backend.rate_limit import enforce_rate_limit
from backend.web_search import perform_web_search
from config import (
    MODELS,
    OLLAMA_BASE_URL,
    PRO_MODEL_ID,
    ULTRA_MODEL_META,
    format_current_datetime_ru,
    get_ollama_model_name,
)

logger = logging.getLogger("ilkor.chat")

router = APIRouter(prefix="/api", tags=["chat"])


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
    """Потоковый эндпоинт чата: rate-limit, per-user слот, подготовка контекста и SSE."""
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
    try:
        ctx = await prepare_chat_context(request, payload, user)
        return StreamingResponse(
            create_chat_event_generator(ctx),
            media_type="text/event-stream; charset=utf-8",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    except BaseException:
        _release_user_generation_slot(request.app, int(user["id"]))
        raise
