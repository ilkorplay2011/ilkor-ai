"""Пакет клиента Ollama (фильтры вывода, промпты/эвристики роутинга и HTTP/NDJSON-клиент)."""

from __future__ import annotations

from backend.ollama.client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    check_ollama_status,
    classify_intent,
    post_chat_completion,
    stream_chat_completion,
)
from backend.ollama.filters import (
    NO_THINK_DIRECT_ANSWER_RULE,
    ThinkingStreamSplitter,
    _MonologueStreamGuard,
    contains_cjk,
    sanitize_unexpected_cjk,
    should_allow_cjk,
    strip_think_tags,
    strip_untagged_monologue_prefix,
)
from backend.ollama.prompts import (
    build_flash_think_system_prompt,
    build_thinking_system_prefix,
    build_user_think_language_suffix,
    detect_user_language_label,
    heuristic_route_category,
    is_trivial_message,
    parse_router_category,
    resolve_effective_thinking_level,
)

__all__ = [
    "NO_THINK_DIRECT_ANSWER_RULE",
    "OllamaAPIError",
    "OllamaConnectionError",
    "OllamaModelNotFoundError",
    "ThinkingStreamSplitter",
    "_MonologueStreamGuard",
    "build_flash_think_system_prompt",
    "build_thinking_system_prefix",
    "build_user_think_language_suffix",
    "check_ollama_status",
    "classify_intent",
    "contains_cjk",
    "detect_user_language_label",
    "heuristic_route_category",
    "is_trivial_message",
    "parse_router_category",
    "post_chat_completion",
    "resolve_effective_thinking_level",
    "sanitize_unexpected_cjk",
    "should_allow_cjk",
    "stream_chat_completion",
    "strip_think_tags",
    "strip_untagged_monologue_prefix",
]
