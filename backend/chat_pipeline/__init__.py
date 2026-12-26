"""Сервисный пакет пайплайна чата: схемы, контекст, хелперы и SSE-стриминг."""

from __future__ import annotations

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

__all__ = [
    "AttachmentPayload",
    "CHAT_GENERATION_DEADLINE_SECONDS",
    "ChatMessage",
    "ChatRequest",
    "ImagePayload",
    "MAX_CHAT_REQUEST_BODY_BYTES",
    "MAX_CONCURRENT_GENERATIONS_PER_USER",
    "PreparedChatContext",
    "SSE_HEARTBEAT_INTERVAL_SECONDS",
    "SSE_KEEPALIVE_COMMENT",
    "THINKING_DEPTH_LIMIT_NOTE",
    "THINKING_SYSTEM_INSTRUCTION",
    "create_chat_event_generator",
    "format_sse",
    "prepare_chat_context",
    "resolve_effective_thinking",
]
