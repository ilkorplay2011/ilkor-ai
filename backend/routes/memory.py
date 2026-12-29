"""Маршруты управления выборочной глобальной памятью пользователя."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

import config
from backend.auth import auth_http_error, get_current_user
from backend.rate_limit import enforce_rate_limit, get_memory_extract_semaphore
from backend.database import (
    add_memory_fact,
    clear_memory_facts,
    delete_memory_fact,
    get_chat,
    get_message_for_feedback,
    list_memory_facts,
)
from backend.memory_service import extract_and_store_memory

router = APIRouter(prefix="/api/memory", tags=["memory"])


class MemoryFactCreateRequest(BaseModel):
    """Запрос на ручное добавление факта в глобальную память."""

    fact: str
    category: str = "general"


class MemoryExtractRequest(BaseModel):
    """Запрос на извлечение долгосрочных фактов из сообщения по кнопке «Запомнить»."""

    chat_id: str | None = None
    message_id: int | None = None
    user_text: str | None = None
    assistant_text: str | None = None


@router.get("")
async def get_user_memory(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает список фактов глобальной памяти пользователя."""
    db_path = request.app.state.db_path
    facts = await asyncio.to_thread(list_memory_facts, user["id"], db_path)
    return {"facts": facts}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_memory_fact(
    payload: MemoryFactCreateRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Добавляет факт вручную в глобальную память пользователя."""
    clean = (payload.fact or "").strip()
    if not clean:
        raise auth_http_error(400, "empty_fact", "Fact text cannot be empty.")

    db_path = request.app.state.db_path
    saved = await asyncio.to_thread(
        add_memory_fact,
        user["id"],
        clean,
        payload.category,
        None,
        db_path,
    )
    return {"fact": saved, "duplicate": saved is None}


@router.post("/extract")
async def extract_memory_from_turn(
    payload: MemoryExtractRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Извлекает важные долгосрочные факты из указанного сообщения и сохраняет в память."""
    enforce_rate_limit(
        request,
        "memory_extract",
        f"user:{user['id']}",
        max_requests=config.RATE_LIMIT_MEMORY_EXTRACT_PER_MIN,
        message="Too many memory extraction requests. Please try again in a minute.",
    )
    db_path = request.app.state.db_path
    chat_id = payload.chat_id
    user_text = (payload.user_text or "").strip()
    assistant_text = (payload.assistant_text or "").strip()

    if payload.message_id is not None:
        pair = await asyncio.to_thread(
            get_message_for_feedback, payload.message_id, user["id"], db_path
        )
        if pair is None:
            raise auth_http_error(404, "message_not_found", "Message not found.")
        chat_id = pair["chat_id"]
        if not user_text:
            user_text = pair["prompt"]
        if not assistant_text:
            assistant_text = pair["response"]
    elif chat_id is not None and str(chat_id).strip():
        clean_chat_id = str(chat_id).strip()
        owned_chat = await asyncio.to_thread(get_chat, clean_chat_id, user["id"], db_path)
        if owned_chat is None:
            raise auth_http_error(404, "chat_not_found", "Chat not found.")
        chat_id = owned_chat["id"]
    else:
        chat_id = None

    if not user_text and not assistant_text:
        raise auth_http_error(
            400,
            "empty_extract_text",
            "No text provided to extract facts from.",
        )

    client = request.app.state.http_client
    added = await extract_and_store_memory(
        client,
        user["id"],
        user_text,
        assistant_text,
        chat_id,
        db_path,
        force_manual=True,
        semaphore=get_memory_extract_semaphore(request.app),
    )
    all_facts = await asyncio.to_thread(list_memory_facts, user["id"], db_path)
    return {"added": added, "facts": all_facts}


@router.delete("/{fact_id}")
async def remove_memory_fact(
    fact_id: int,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Удаляет один факт из глобальной памяти пользователя."""
    db_path = request.app.state.db_path
    deleted = await asyncio.to_thread(
        delete_memory_fact, fact_id, user["id"], db_path
    )
    if not deleted:
        raise auth_http_error(404, "fact_not_found", "Fact not found.")
    return {"deleted": True, "id": fact_id}


@router.delete("")
async def wipe_user_memory(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Очищает всю глобальную память пользователя."""
    db_path = request.app.state.db_path
    cleared = await asyncio.to_thread(clear_memory_facts, user["id"], db_path)
    return {"cleared": cleared}
