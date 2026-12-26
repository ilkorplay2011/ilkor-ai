"""HTTP/NDJSON-клиент Ollama: проверка статуса, классификация намерений и потоковая генерация."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator

import httpx

from config import (
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    FLASH_TEMPERATURE,
    OLLAMA_BASE_URL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NUM_CTX,
    OLLAMA_THINK_NUM_PREDICT,
    OLLAMA_THINK_REPEAT_PENALTY,
    OLLAMA_TIMEOUT,
    PRO_MODEL_ID,
    ROUTER_CATEGORY_TO_MODEL,
    ROUTER_MAX_TOKENS,
    ROUTER_MODEL,
    ROUTER_SYSTEM_PROMPT,
    ROUTER_TEMPERATURE,
    ROUTER_TIMEOUT_SECONDS,
    STREAM_READ_TIMEOUT_SECONDS,
    TRIVIAL_THINK_MAX_CHARS,
    get_ollama_model_name,
    get_thinking_depth_profile,
    model_supports_thinking,
    normalize_thinking_level,
    resolve_model_id,
)
from backend.ollama.filters import (
    ThinkingStreamSplitter,
    _MonologueStreamGuard,
    _STRAY_THINK_TAG_RE,
    contains_cjk,
    sanitize_unexpected_cjk,
    should_allow_cjk,
    strip_think_tags,
    strip_untagged_monologue_prefix,
)
from backend.ollama.prompts import (
    _build_router_prompt,
    _extract_explicit_category,
    heuristic_route_category,
    is_trivial_message,
    parse_router_category,
    resolve_effective_thinking_level,
)

logger = logging.getLogger("ilkor.ollama")

class OllamaConnectionError(Exception):
    """Ошибка подключения к локальному серверу Ollama."""


class OllamaModelNotFoundError(Exception):
    """Запрошенная модель не найдена в локальной Ollama."""

    def __init__(self, model: str, message: str | None = None) -> None:
        self.model = model
        super().__init__(message or f"Модель '{model}' не найдена в Ollama.")


class OllamaAPIError(Exception):
    """Общая ошибка ответа от Ollama API."""


def _normalize_model_names(models_payload: list[dict]) -> set[str]:
    """Собирает набор доступных имён моделей (включая базовые имена без :latest)."""
    names: set[str] = set()
    for item in models_payload:
        raw_name = str(item.get("name", "")).strip()
        if not raw_name:
            continue
        names.add(raw_name)
        if ":" in raw_name:
            base, tag = raw_name.split(":", 1)
            if tag == "latest":
                names.add(base)
    return names


async def check_ollama_status(client: httpx.AsyncClient) -> dict:
    """Проверяет доступность Ollama и возвращает список установленных моделей."""
    try:
        response = await client.get(
            f"{OLLAMA_BASE_URL}/api/tags",
            timeout=httpx.Timeout(2.5),
        )
        if response.status_code != 200:
            return {"online": False, "installed_models": []}
        data = response.json()
        raw_models = data.get("models", [])
        installed = sorted(_normalize_model_names(raw_models))
        return {"online": True, "installed_models": installed}
    except (httpx.HTTPError, ValueError):
        return {"online": False, "installed_models": []}


def _extract_error_message(raw_body: bytes, fallback: str) -> str:
    """Достаёт текст ошибки из JSON-ответа Ollama."""
    try:
        payload = json.loads(raw_body.decode("utf-8", errors="replace"))
        if isinstance(payload, dict) and payload.get("error"):
            return str(payload["error"])
    except (ValueError, UnicodeDecodeError):
        pass
    decoded = raw_body.decode("utf-8", errors="replace").strip()
    return decoded or fallback


def _extract_latest_user_text(messages: list[dict]) -> str:
    """Возвращает текст последнего сообщения пользователя."""
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            return str(messages[idx].get("content", "")).strip()
    return ""


def _is_flash_lite_model(raw_model: str | None, canonical_model: str) -> bool:
    """Возвращает True, если модель относится к семейству Flash-Lite."""
    raw_lower = str(raw_model or "").strip().lower()
    canon_lower = str(canonical_model or "").strip().lower()
    return (
        "flash-lite" in raw_lower
        or "flash-lite" in canon_lower
        or canonical_model in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID)
    )


async def post_chat_completion(
    client: httpx.AsyncClient,
    model: str,
    messages: list[dict],
    *,
    temperature: float = 0.0,
    num_predict: int = 128,
    timeout_seconds: float = ROUTER_TIMEOUT_SECONDS,
    think: bool = False,
) -> dict:
    """Выполняет одиночный non-stream запрос к `/api/chat` с num_ctx, keep_alive и fallback без think."""
    canonical_model = resolve_model_id(model)
    ollama_model = get_ollama_model_name(canonical_model)
    effective_think = (
        False
        if _is_flash_lite_model(model, canonical_model)
        else bool(think) and model_supports_thinking(canonical_model)
    )
    attempt_flags: list[bool | None] = [effective_think, None]
    timeout = httpx.Timeout(timeout_seconds, connect=5.0)

    for idx, use_think in enumerate(attempt_flags):
        payload: dict = {
            "model": ollama_model,
            "messages": messages,
            "stream": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
                "num_ctx": OLLAMA_NUM_CTX,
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
                ollama_model,
                _extract_error_message(response.content, f"Модель {ollama_model} не найдена"),
            )
        if response.status_code == 400 and use_think is not None and idx + 1 < len(attempt_flags):
            err_msg = _extract_error_message(response.content, "HTTP 400")
            logger.warning(
                "Модель %s не приняла параметр think=%s (%s); повторяю запрос без think",
                ollama_model,
                use_think,
                err_msg,
            )
            continue
        if response.status_code >= 400:
            raise OllamaAPIError(
                _extract_error_message(response.content, f"Ошибка Ollama (HTTP {response.status_code})")
            )

        try:
            return response.json()
        except ValueError as exc:
            raise OllamaAPIError(f"Некорректный JSON от Ollama: {exc}") from exc

    raise OllamaAPIError("Не удалось получить ответ от Ollama /api/chat.")


async def classify_intent(
    client: httpx.AsyncClient,
    messages: list[dict],
    *,
    has_pro_access: bool = True,
    has_attachments: bool = False,
    search_enabled: bool = False,
) -> tuple[str, str]:
    """Умный роутер режима Авто: выбирает Ilkor AI Flash-Lite, Flash (в т.ч. с think) или Pro."""
    latest_text = _extract_latest_user_text(messages)
    prompt_text = _build_router_prompt(messages)
    if not latest_text and not prompt_text:
        return "FLASH_LITE", FLASH_LITE_15_MODEL_ID

    heuristic_choice = heuristic_route_category(
        latest_text,
        has_attachments=has_attachments,
        search_enabled=search_enabled,
    )
    if heuristic_choice == "FLASH_LITE":
        return "FLASH_LITE", FLASH_LITE_15_MODEL_ID
    if heuristic_choice == "PRO":
        if has_pro_access:
            return "PRO", PRO_MODEL_ID
        return "FLASH_THINK", FLASH_MODEL_ID

    router_messages = [
        {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
        {"role": "user", "content": prompt_text},
    ]

    try:
        data = await post_chat_completion(
            client,
            ROUTER_MODEL,
            router_messages,
            temperature=ROUTER_TEMPERATURE,
            num_predict=ROUTER_MAX_TOKENS,
            timeout_seconds=ROUTER_TIMEOUT_SECONDS,
            think=False,
        )
    except (httpx.TimeoutException, httpx.HTTPError, OllamaAPIError) as exc:
        logger.warning("Авто-роутер завершился с ошибкой (%s), применяю эвристику", exc)
        fallback_cat = "FLASH" if (not has_pro_access and heuristic_choice == "PRO") else heuristic_choice
        return fallback_cat, ROUTER_CATEGORY_TO_MODEL.get(fallback_cat, FLASH_MODEL_ID)

    raw_content = str(data.get("message", {}).get("content", ""))
    explicit = _extract_explicit_category(raw_content)
    category = explicit or heuristic_choice
    if category == "PRO" and not has_pro_access:
        return "FLASH_THINK", FLASH_MODEL_ID
    target_model = ROUTER_CATEGORY_TO_MODEL.get(category, FLASH_MODEL_ID)
    return category, target_model


async def stream_chat_completion(
    client: httpx.AsyncClient,
    model: str,
    messages: list[dict],
    think: bool = True,
    thinking_level: str = "auto",
    allow_cjk: bool | None = None,
    is_trivial: bool | None = None,
) -> AsyncGenerator[dict, None]:
    """Потоково читает ответ от /api/chat Ollama с num_ctx, keep_alive и раздельным thinking-потоком."""
    canonical_model = resolve_model_id(model)
    ollama_model = get_ollama_model_name(canonical_model)
    supports_think = (
        False
        if _is_flash_lite_model(model, canonical_model)
        else model_supports_thinking(canonical_model)
    )
    effective_think = bool(think) and supports_think
    latest_user_text = _extract_latest_user_text(messages)
    effective_allow_cjk = (
        should_allow_cjk(latest_user_text)
        if allow_cjk is None
        else bool(allow_cjk)
    )
    trivial_flag = is_trivial_message(latest_user_text) if is_trivial is None else bool(is_trivial)
    effective_level = (
        "low"
        if trivial_flag
        else resolve_effective_thinking_level(thinking_level, latest_user_text, canonical_model)
    )
    if effective_think:
        if trivial_flag:
            max_thinking_chars = TRIVIAL_THINK_MAX_CHARS
        else:
            depth_profile = get_thinking_depth_profile(effective_level, canonical_model)
            raw_max_think = depth_profile.get("max_thinking_chars")
            default_cap = 1100 if canonical_model == FLASH_MODEL_ID else 7500
            max_thinking_chars = int(raw_max_think) if raw_max_think is not None else default_cap
    else:
        max_thinking_chars = None

    timeout = httpx.Timeout(
        connect=10.0,
        read=float(OLLAMA_TIMEOUT),
        write=30.0,
        pool=10.0,
    )

    attempt_flags: list[bool | None] = [effective_think, None]
    for idx, use_think in enumerate(attempt_flags):
        options: dict[str, int | float] = {
            "num_ctx": OLLAMA_NUM_CTX,
        }
        if canonical_model == FLASH_MODEL_ID:
            options["temperature"] = FLASH_TEMPERATURE
        if effective_think:
            options["repeat_penalty"] = OLLAMA_THINK_REPEAT_PENALTY
            options["num_predict"] = OLLAMA_THINK_NUM_PREDICT

        payload: dict = {
            "model": ollama_model,
            "messages": messages,
            "stream": True,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": options,
        }
        if use_think is not None:
            payload["think"] = use_think

        emitted_any = False
        got_done = False
        retry_without_think = False
        emitted_thinking_chars = 0
        has_non_ws_thinking = False
        overflow_thinking_chars = 0
        saw_any_content = False
        thinking_truncated = False
        early_truncated_reason: str | None = None
        post_truncate_grace = (
            max(600, max_thinking_chars // 2) if max_thinking_chars is not None else None
        )
        splitter = ThinkingStreamSplitter(allow_thinking=effective_think)
        monologue_guard = _MonologueStreamGuard(enabled=not effective_think)

        def _cap_thinking(delta: str) -> str:
            nonlocal emitted_thinking_chars, has_non_ws_thinking, thinking_truncated
            if not delta or not effective_think:
                return ""
            if emitted_thinking_chars == 0 and not delta.strip():
                return ""
            if max_thinking_chars is None:
                emitted_thinking_chars += len(delta)
                if delta.strip():
                    has_non_ws_thinking = True
                return delta
            remaining = max_thinking_chars - emitted_thinking_chars
            if remaining <= 0:
                if has_non_ws_thinking:
                    thinking_truncated = True
                return ""
            if len(delta) > remaining:
                clipped = delta[:remaining]
                if clipped.strip():
                    has_non_ws_thinking = True
                if has_non_ws_thinking:
                    thinking_truncated = True
                emitted_thinking_chars += len(clipped)
                return clipped
            emitted_thinking_chars += len(delta)
            if delta.strip():
                has_non_ws_thinking = True
            return delta

        try:
            async with client.stream(
                "POST",
                f"{OLLAMA_BASE_URL}/api/chat",
                json=payload,
                timeout=timeout,
            ) as response:
                if response.status_code != 200:
                    body = await response.aread()
                    err_msg = _extract_error_message(
                        body, f"Ошибка Ollama (HTTP {response.status_code})"
                    )
                    if response.status_code == 404:
                        raise OllamaModelNotFoundError(ollama_model, err_msg)
                    if (
                        use_think is not None
                        and idx + 1 < len(attempt_flags)
                        and response.status_code == 400
                    ):
                        logger.warning(
                            "Модель %s не поддерживает think=%s (%s); повторяю запрос без think",
                            ollama_model,
                            use_think,
                            err_msg,
                        )
                        retry_without_think = True
                    else:
                        raise OllamaAPIError(err_msg)

                if not retry_without_think:
                    async for line in response.aiter_lines():
                        stripped = line.strip()
                        if not stripped:
                            continue
                        try:
                            chunk = json.loads(stripped)
                        except ValueError:
                            logger.warning("Пропущена некорректная JSON-строка потока Ollama")
                            continue

                        if "error" in chunk:
                            err_msg = str(chunk["error"])
                            if (
                                use_think is not None
                                and idx + 1 < len(attempt_flags)
                                and not emitted_any
                            ):
                                logger.warning(
                                    "Модель %s вернула ошибку think=%s (%s); повторяю без think",
                                    ollama_model,
                                    use_think,
                                    err_msg,
                                )
                                retry_without_think = True
                                break
                            raise OllamaAPIError(err_msg)

                        msg_obj = chunk.get("message") or {}
                        raw_thinking = str(msg_obj.get("thinking") or "")
                        raw_content = str(msg_obj.get("content") or "")
                        thinking_delta, content_delta = splitter.feed(raw_thinking, raw_content)
                        if not effective_allow_cjk:
                            if thinking_delta and contains_cjk(thinking_delta):
                                thinking_delta = sanitize_unexpected_cjk(thinking_delta, allow_cjk=False)
                            if content_delta and contains_cjk(content_delta):
                                content_delta = sanitize_unexpected_cjk(content_delta, allow_cjk=False)
                        raw_thinking_len = len(thinking_delta)
                        was_already_truncated = thinking_truncated
                        thinking_delta = _cap_thinking(thinking_delta)
                        if was_already_truncated and thinking_truncated and raw_thinking_len > 0:
                            overflow_thinking_chars += raw_thinking_len - len(thinking_delta)
                        if content_delta and not effective_think:
                            content_delta = monologue_guard.feed(content_delta)
                        if content_delta:
                            saw_any_content = True
                        if thinking_delta or content_delta:
                            emitted_any = True
                            yield {
                                "type": "token",
                                "thinking": thinking_delta,
                                "content": content_delta,
                            }

                        if chunk.get("done"):
                            was_in_think = splitter.in_think
                            got_done = True
                            f_thinking, f_content = splitter.flush()
                            if not effective_allow_cjk:
                                if f_thinking and contains_cjk(f_thinking):
                                    f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                                if f_content and contains_cjk(f_content):
                                    f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
                            f_thinking = _cap_thinking(f_thinking)
                            if not effective_think:
                                f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
                            if f_thinking or f_content:
                                emitted_any = True
                                yield {
                                    "type": "token",
                                    "thinking": f_thinking,
                                    "content": f_content,
                                }
                            total_ns = chunk.get("total_duration")
                            total_ms = round(total_ns / 1_000_000) if total_ns else None
                            yield {
                                "type": "done",
                                "eval_count": chunk.get("eval_count"),
                                "total_duration_ms": total_ms,
                                "done_reason": chunk.get("done_reason"),
                                "thinking_unclosed": was_in_think,
                                "thinking_truncated": thinking_truncated and has_non_ws_thinking,
                            }
                            return

                        if (
                            thinking_truncated
                            and has_non_ws_thinking
                            and not saw_any_content
                            and post_truncate_grace is not None
                            and overflow_thinking_chars >= post_truncate_grace
                        ):
                            logger.info(
                                "Превышен пост-лимит размышлений (%d+%d симв.) без ответа для %s; прерываю поток для фоллбэка",
                                emitted_thinking_chars,
                                overflow_thinking_chars,
                                ollama_model,
                            )
                            got_done = True
                            early_truncated_reason = "length"
                            yield {
                                "type": "done",
                                "eval_count": None,
                                "total_duration_ms": None,
                                "done_reason": early_truncated_reason,
                                "thinking_unclosed": True,
                                "thinking_truncated": True,
                            }
                            return

                    if not retry_without_think and not got_done:
                        was_in_think = splitter.in_think
                        f_thinking, f_content = splitter.flush()
                        if not effective_allow_cjk:
                            if f_thinking and contains_cjk(f_thinking):
                                f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                            if f_content and contains_cjk(f_content):
                                f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
                        f_thinking = _cap_thinking(f_thinking)
                        if not effective_think:
                            f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
                        if f_thinking or f_content:
                            emitted_any = True
                            yield {
                                "type": "token",
                                "thinking": f_thinking,
                                "content": f_content,
                            }
                        yield {
                            "type": "done",
                            "eval_count": None,
                            "total_duration_ms": None,
                            "done_reason": "interrupted",
                            "interrupted": True,
                            "thinking_unclosed": was_in_think,
                            "thinking_truncated": thinking_truncated and has_non_ws_thinking,
                        }
                        return
        except (asyncio.CancelledError, GeneratorExit):
            logger.debug("Поток Ollama закрыт или отменён клиентом/сервером.")
            return
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaConnectionError(
                f"Не удалось подключиться к Ollama по адресу {OLLAMA_BASE_URL}."
            ) from exc
        except (
            httpx.ReadTimeout,
            httpx.RemoteProtocolError,
            httpx.TimeoutException,
            httpx.TransportError,
        ) as exc:
            logger.warning(
                "Сетевой обрыв или таймаут потока Ollama (%s) для модели %s: %s",
                type(exc).__name__,
                ollama_model,
                exc,
            )
            was_in_think = splitter.in_think
            f_thinking, f_content = splitter.flush()
            if not effective_allow_cjk:
                if f_thinking and contains_cjk(f_thinking):
                    f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                if f_content and contains_cjk(f_content):
                    f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
            f_thinking = _cap_thinking(f_thinking)
            if not effective_think:
                f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
            if f_thinking or f_content:
                yield {
                    "type": "token",
                    "thinking": f_thinking,
                    "content": f_content,
                }
            yield {
                "type": "done",
                "eval_count": None,
                "total_duration_ms": None,
                "done_reason": "interrupted",
                "interrupted": True,
                "stream_error": str(exc) or type(exc).__name__,
                "thinking_unclosed": was_in_think,
                "thinking_truncated": thinking_truncated and has_non_ws_thinking,
            }
            return

        if not retry_without_think:
            return
