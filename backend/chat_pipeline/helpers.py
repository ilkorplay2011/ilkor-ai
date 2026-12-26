"""Общие утилиты чата: SSE-форматирование, heartbeat, фоновые задачи, per-user слоты и выбор режима thinking."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

from config import (
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    VISION_MODEL_ID,
    model_default_thinking,
    model_supports_thinking,
    normalize_thinking_level,
    resolve_model_id,
)

logger = logging.getLogger("ilkor.chat")

def _chat_route_attr(name: str, default: Any) -> Any:
    """Возвращает символ с фасада backend.routes.chat, сохраняя совместимость с monkeypatch в тестах."""
    facade = sys.modules.get("backend.routes.chat")
    if facade is not None and hasattr(facade, name):
        return getattr(facade, name)
    return default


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
    if current >= max(1, int(_chat_route_attr("MAX_CONCURRENT_GENERATIONS_PER_USER", MAX_CONCURRENT_GENERATIONS_PER_USER))):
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
        float(_chat_route_attr("SSE_HEARTBEAT_INTERVAL_SECONDS", SSE_HEARTBEAT_INTERVAL_SECONDS))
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
                yield ("ping", _chat_route_attr("SSE_KEEPALIVE_COMMENT", SSE_KEEPALIVE_COMMENT))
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

