"""Подготовка контекста чата: права, вложения, авто-роутер, квоты, история БД и глобальная память."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
import httpx

from backend.chat_pipeline.schemas import (
    ChatRequest,
    _collect_and_validate_images,
    _format_attachments_for_prompt,
    _prepare_attachments_for_storage,
)
from backend.database import (
    add_message,
    check_and_consume_quota,
    compute_quota_info,
    create_chat,
    derive_chat_title,
    get_chat,
    get_chat_history_for_llm,
    get_global_limits,
    list_memory_facts,
    peek_regeneration_target,
    prepare_chat_for_regeneration,
    rename_chat,
    trim_dialog_history_for_llm,
    user_can_upload_files,
    user_can_use_web_search,
    user_has_pro_access,
)
from backend.ollama_client import (
    classify_intent,
    is_trivial_message,
    resolve_effective_thinking_level,
)
from backend.rate_limit import get_ollama_semaphore
from backend.vision import VisionError
from config import (
    FLASH_MODEL_ID,
    MAX_ATTACHMENTS_PER_MESSAGE,
    MODELS,
    PRO_MODEL_ID,
    is_ultra_model_id,
    model_requires_pro,
    normalize_thinking_level,
    resolve_model_id,
)

logger = logging.getLogger("ilkor.chat")


@dataclass
class PreparedChatContext:
    request: Request
    payload: ChatRequest
    user: dict
    client: Any
    db_path: Any
    active_chat_id: str | None
    active_chat_title: str | None
    clean_messages: list[dict]
    is_incognito: bool
    latest_user_text: str
    memory_facts: list[dict]
    prepared_attachments: list[dict]
    prepared_images: list[dict]
    quota_info: dict
    regen_prior_variants: list[dict]
    requested_think: bool | None
    requested_thinking_level: str
    effective_thinking_level: str
    routed_category: str | None
    saved_user_msg_id: int | None
    search_was_enabled: bool
    selected_model: str
    trivial_user_message: bool


async def prepare_chat_context(
    request: Request,
    payload: ChatRequest,
    user: dict,
) -> PreparedChatContext:
    """Валидирует запрос, проверяет права/квоты, сохраняет сообщение пользователя и собирает контекст."""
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

    return PreparedChatContext(
        request=request,
        payload=payload,
        user=user,
        client=client,
        db_path=db_path,
        active_chat_id=active_chat_id,
        active_chat_title=active_chat_title,
        clean_messages=clean_messages,
        is_incognito=is_incognito,
        latest_user_text=latest_user_text,
        memory_facts=memory_facts,
        prepared_attachments=prepared_attachments,
        prepared_images=prepared_images,
        quota_info=quota_info,
        regen_prior_variants=regen_prior_variants,
        requested_think=requested_think,
        requested_thinking_level=requested_thinking_level,
        effective_thinking_level=effective_thinking_level,
        routed_category=routed_category,
        saved_user_msg_id=saved_user_msg_id,
        search_was_enabled=search_was_enabled,
        selected_model=selected_model,
        trivial_user_message=trivial_user_message,
    )
