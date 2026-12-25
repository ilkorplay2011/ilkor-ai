"""Маршруты управления чатами в SQLite (изолированы по пользователю) и пресетами поиска."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel

from backend.auth import get_current_user
from backend.database import (
    _UNSET,
    create_chat,
    delete_chat,
    disable_chat_share,
    enable_chat_share,
    get_chat,
    list_chats,
    search_chats,
    toggle_pin_chat,
    update_chat,
)
from config import SEARCH_PRESETS

router = APIRouter(prefix="/api", tags=["chats"])


class ChatCreateRequest(BaseModel):
    """Запрос на создание нового чата."""

    title: str | None = None
    folder_id: str | None = None


class ChatRenameRequest(BaseModel):
    """Запрос на обновление параметров чата (название и/или папка)."""

    title: str | None = None
    folder_id: str | None = None


@router.get("/chats")
async def get_chats_list(
    request: Request,
    q: str | None = Query(default=None),
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает список (или поиск по заголовку и сообщениям) чатов текущего пользователя."""
    db_path = request.app.state.db_path
    clean_q = (q or "").strip()
    if clean_q:
        chats = await asyncio.to_thread(search_chats, user["id"], clean_q, db_path)
        return {"query": clean_q, "chats": chats}
    chats = await asyncio.to_thread(list_chats, user["id"], db_path)
    return {"chats": chats}


@router.get("/chats/search")
async def search_user_chats(
    request: Request,
    q: str = Query(default=""),
    user: dict = Depends(get_current_user),
) -> dict:
    """Регистронезависимый поиск чатов текущего пользователя по заголовку и содержимому сообщений."""
    db_path = request.app.state.db_path
    clean_q = (q or "").strip()
    chats = await asyncio.to_thread(search_chats, user["id"], clean_q, db_path)
    return {"query": clean_q, "chats": chats}


@router.post("/chats", status_code=status.HTTP_201_CREATED)
async def create_new_chat(
    request: Request,
    payload: ChatCreateRequest | None = Body(default=None),
    user: dict = Depends(get_current_user),
) -> dict:
    """Создаёт новый чат с изолированной историей для текущего пользователя."""
    db_path = request.app.state.db_path
    title = payload.title if payload and payload.title else "Новый чат"
    folder_id = payload.folder_id if payload else None
    try:
        chat = await asyncio.to_thread(create_chat, user["id"], title, db_path, folder_id)
    except ValueError as exc:
        if str(exc) == "folder_not_found":
            raise HTTPException(status_code=404, detail="Папка не найдена.") from exc
        raise
    return chat


@router.get("/chats/{chat_id}")
async def get_single_chat(
    chat_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает один чат и его сообщения (только владельцу)."""
    db_path = request.app.state.db_path
    chat = await asyncio.to_thread(get_chat, chat_id, user["id"], db_path)
    if chat is None:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return chat


@router.patch("/chats/{chat_id}")
async def update_chat_title(
    chat_id: str,
    payload: ChatRenameRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Обновляет название и/или папку (folder_id) чата текущего пользователя."""
    fields = payload.model_fields_set
    if not fields or ("title" not in fields and "folder_id" not in fields):
        raise HTTPException(
            status_code=400,
            detail="Не переданы поля для обновления чата.",
        )

    next_title: object = _UNSET
    if "title" in fields:
        clean = (payload.title or "").strip()
        if not clean:
            raise HTTPException(
                status_code=400,
                detail="Название чата не может быть пустым.",
            )
        next_title = clean

    next_folder_id: object = payload.folder_id if "folder_id" in fields else _UNSET

    db_path = request.app.state.db_path
    try:
        updated = await asyncio.to_thread(
            update_chat,
            chat_id,
            user["id"],
            title=next_title,
            folder_id=next_folder_id,
            db_path=db_path,
        )
    except ValueError as exc:
        if str(exc) == "folder_not_found":
            raise HTTPException(status_code=404, detail="Папка не найдена.") from exc
        raise
    if updated is None:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return updated


@router.post("/chats/{chat_id}/pin")
async def pin_or_unpin_chat(
    chat_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Переключает закрепление чата текущего пользователя."""
    db_path = request.app.state.db_path
    updated = await asyncio.to_thread(
        toggle_pin_chat, chat_id, user["id"], db_path
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return updated


@router.delete("/chats/{chat_id}")
async def remove_chat(
    chat_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Удаляет чат и всю его историю из SQLite (только владельцу)."""
    db_path = request.app.state.db_path
    deleted = await asyncio.to_thread(delete_chat, chat_id, user["id"], db_path)
    if not deleted:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return {"deleted": True, "id": chat_id}


@router.post("/conversations/{chat_id}/share")
async def share_conversation(
    chat_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Включает публичный доступ по короткой ссылке /s/<share_id> для диалога владельца."""
    db_path = request.app.state.db_path
    result = await asyncio.to_thread(enable_chat_share, chat_id, user["id"], db_path)
    if result is None:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return {
        "share_id": result["share_id"],
        "url": result["url"],
        "is_shared": True,
        "shared_at": result["shared_at"],
    }


@router.delete("/conversations/{chat_id}/share")
async def unshare_conversation(
    chat_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Отключает публичный доступ к диалогу и аннулирует его ссылку (только владельцу)."""
    db_path = request.app.state.db_path
    revoked = await asyncio.to_thread(disable_chat_share, chat_id, user["id"], db_path)
    if not revoked:
        raise HTTPException(status_code=404, detail="Чат не найден.")
    return {
        "shared": False,
        "is_shared": False,
        "chat_id": chat_id,
    }


@router.get("/search/presets")
async def list_search_presets() -> dict:
    """Возвращает доступные пресеты точечного веб-поиска."""
    return {"presets": list(SEARCH_PRESETS.values())}
