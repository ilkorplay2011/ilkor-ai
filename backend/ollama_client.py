"""Фасад обратной совместимости для пакета `backend.ollama`."""

from __future__ import annotations

from backend.ollama import __all__ as _OLLAMA_PUBLIC_ALL
from backend.ollama.client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    _extract_error_message,
    _extract_latest_user_text,
    _is_flash_lite_model,
    _normalize_model_names,
    check_ollama_status,
    classify_intent,
    post_chat_completion,
    stream_chat_completion,
)
from backend.ollama.filters import (
    NO_THINK_DIRECT_ANSWER_RULE,
    ThinkingStreamSplitter,
    _MonologueStreamGuard,
    _could_be_monologue_prefix,
    _find_earliest_tag,
    _is_monologue_paragraph,
    _longest_partial_any_prefix,
    _longest_partial_tag_prefix,
    contains_cjk,
    sanitize_unexpected_cjk,
    should_allow_cjk,
    strip_think_tags,
    strip_untagged_monologue_prefix,
)
from backend.ollama.prompts import (
    _build_router_prompt,
    _extract_explicit_category,
    build_flash_think_system_prompt,
    build_thinking_system_prefix,
    build_user_think_language_suffix,
    detect_user_language_label,
    heuristic_route_category,
    is_trivial_message,
    parse_router_category,
    resolve_effective_thinking_level,
)

__all__ = list(_OLLAMA_PUBLIC_ALL)
