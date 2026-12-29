"""Потоковая SSE-генерация чата: vision, веб-поиск, семафор Ollama, дедлайн, refund_quota и сохранение."""

from __future__ import annotations

import asyncio
import logging

import httpx

from backend.chat_pipeline.context import PreparedChatContext
from backend.chat_pipeline.helpers import (
    CHAT_GENERATION_DEADLINE_SECONDS,
    SSE_HEARTBEAT_INTERVAL_SECONDS,
    SSE_KEEPALIVE_COMMENT,
    THINKING_DEPTH_LIMIT_NOTE,
    THINKING_SYSTEM_INSTRUCTION,
    _chat_route_attr,
    _release_user_generation_slot,
    _schedule_bg_task,
    _stream_with_sse_heartbeat,
    _trim_thought_for_fallback,
    format_sse,
    resolve_effective_thinking,
)
from backend.database import (
    add_message,
    get_chat_folder_system_prompt,
    refund_quota,
    update_message_attachments,
)
from backend.memory_service import extract_and_store_memory, is_likely_noise
from backend.ollama_client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    build_flash_think_system_prompt,
    build_thinking_system_prefix,
    build_user_think_language_suffix,
    contains_cjk,
    detect_user_language_label,
    sanitize_unexpected_cjk,
    should_allow_cjk,
    stream_chat_completion,
    strip_think_tags,
    strip_untagged_monologue_prefix,
)
from backend.rate_limit import get_memory_extract_semaphore, get_ollama_semaphore
from backend.vision import (
    VisionError,
    analyze_images_batch,
    format_exception_reason,
    inject_image_analysis_into_user_message,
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
    MODELS,
    OLLAMA_BASE_URL,
    build_runtime_system_prompt,
    format_current_datetime_ru,
    inject_search_context_into_user_message,
    model_uses_vision_pipeline,
)

logger = logging.getLogger("ilkor.chat")


def create_chat_event_generator(ctx: PreparedChatContext):
    """Создаёт асинхронный SSE-генератор ответа на базе подготовленного контекста чата."""
    request = ctx.request
    payload = ctx.payload
    user = ctx.user
    client = ctx.client
    db_path = ctx.db_path
    active_chat_id = ctx.active_chat_id
    active_chat_title = ctx.active_chat_title
    clean_messages = ctx.clean_messages
    is_incognito = ctx.is_incognito
    latest_user_text = ctx.latest_user_text
    memory_facts = ctx.memory_facts
    prepared_attachments = ctx.prepared_attachments
    prepared_images = ctx.prepared_images
    quota_info = ctx.quota_info
    regen_prior_variants = ctx.regen_prior_variants
    requested_think = ctx.requested_think
    requested_thinking_level = ctx.requested_thinking_level
    effective_thinking_level = ctx.effective_thinking_level
    routed_category = ctx.routed_category
    saved_user_msg_id = ctx.saved_user_msg_id
    search_was_enabled = ctx.search_was_enabled
    selected_model = ctx.selected_model
    trivial_user_message = ctx.trivial_user_message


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
                    "status_code": "finalizing_response",
                    "message": "Preparing final response...",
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
                    _chat_route_attr("stream_chat_completion", stream_chat_completion)(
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
            if effective_thinking:
                reasoning_mode_val = (
                    f"thinking_{effective_thinking_level}"
                    if effective_thinking_level in ("low", "medium", "high")
                    else "thinking"
                )
            elif selected_model in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID):
                reasoning_mode_val = "instant"
            elif selected_model == FLASH_MODEL_ID:
                reasoning_mode_val = "fast"
            else:
                reasoning_mode_val = "standard"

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
                "reasoning_mode": reasoning_mode_val,
                "router_used": bool(payload.mode != "manual" or routed_category),
                "memory_used": bool(memory_facts),
                "is_regenerated": bool(payload.regenerate or regen_prior_variants),
                "fallback_or_warning": None,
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
                        "status_code": "routing_selected",
                        "params": {"model": model_info["name"]},
                        "message": f"Selected model: {model_info['name']} (Auto)",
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
                                timeout=float(_chat_route_attr("SSE_HEARTBEAT_INTERVAL_SECONDS", SSE_HEARTBEAT_INTERVAL_SECONDS)),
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
                            yield _chat_route_attr("SSE_KEEPALIVE_COMMENT", SSE_KEEPALIVE_COMMENT)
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
                        "status_code": "vision",
                        "message": "Analyzing image via Ilkor Vision...",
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
                                    timeout=float(_chat_route_attr("SSE_HEARTBEAT_INTERVAL_SECONDS", SSE_HEARTBEAT_INTERVAL_SECONDS)),
                                )
                            except TimeoutError:
                                if await request.is_disconnected():
                                    was_cancelled = True
                                    vision_task.cancel()
                                    break
                                yield _chat_route_attr("SSE_KEEPALIVE_COMMENT", SSE_KEEPALIVE_COMMENT)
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
                        if model_meta is not None:
                            model_meta["fallback_or_warning"] = "vision_failed"
                        err_reason = format_exception_reason(vis_exc)
                        logging.getLogger("ilkor.vision").warning(
                            "Ошибка модуля зрения ilkor-vision: %s", err_reason
                        )
                        yield format_sse(
                            "status",
                            {
                                "stage": "warning",
                                "level": "warning",
                                "status_code": "vision_failed",
                                "params": {"reason": err_reason},
                                "message": f"Failed to recognize image ({err_reason}), continuing with text only.",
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
                        return await _chat_route_attr("perform_web_search", perform_web_search)(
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
                                timeout=float(_chat_route_attr("SSE_HEARTBEAT_INTERVAL_SECONDS", SSE_HEARTBEAT_INTERVAL_SECONDS)),
                            )
                        except TimeoutError:
                            if await request.is_disconnected():
                                was_cancelled = True
                                search_task.cancel()
                                break
                            yield _chat_route_attr("SSE_KEEPALIVE_COMMENT", SSE_KEEPALIVE_COMMENT)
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
                        "warning": "Search returned no results (search service error), replying without web context.",
                        "warning_code": "search_service_error",
                        "warning_params": {},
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
                    warn_code_val = search_payload.get("warning_code") or "search_empty_warning"
                    if model_meta is not None and not model_meta.get("fallback_or_warning"):
                        model_meta["fallback_or_warning"] = str(warn_code_val)[:48]
                    yield format_sse(
                        "status",
                        {
                            "stage": "warning",
                            "level": "warning",
                            "status_code": warn_code_val,
                            "params": search_payload.get("warning_params") or {},
                            "message": (
                                search_payload.get("warning")
                                or "Search returned no results, replying without web context."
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

            if effective_thinking:
                gen_status_code = "generating_thinking"
                gen_status = "Thinking and preparing response..."
            elif selected_model in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID):
                gen_status_code = "generating_instant"
                gen_status = "Instant response..."
            elif selected_model == FLASH_MODEL_ID:
                gen_status_code = "generating_fast"
                gen_status = "Fast response generation..."
            else:
                gen_status_code = "generating"
                gen_status = "Generating response..."
            yield format_sse(
                "status",
                {
                    "stage": "generating",
                    "level": "info",
                    "status_code": gen_status_code,
                    "message": gen_status,
                },
            )

            async for hb in _acquire_ollama_slot():
                yield hb
            if was_cancelled:
                return

            async with asyncio.timeout(float(_chat_route_attr("CHAT_GENERATION_DEADLINE_SECONDS", CHAT_GENERATION_DEADLINE_SECONDS))):
                async for kind, item in _stream_with_sse_heartbeat(
                    _chat_route_attr("stream_chat_completion", stream_chat_completion)(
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

                        if model_meta is not None:
                            if fallback_attempted and not model_meta.get("fallback_or_warning"):
                                model_meta["fallback_or_warning"] = "no_think_fallback"
                            raw_dur = chunk.get("total_duration_ms")
                            if isinstance(raw_dur, (int, float)) and raw_dur >= 0:
                                model_meta["response_time_ms"] = int(round(raw_dur))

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

    return event_generator()
