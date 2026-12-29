"""Маршруты управления папками-проектами (Workspaces) с отдельными инструкциями для LLM."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from backend.auth import auth_http_error, get_current_user
from backend.database import (
    _UNSET,
    create_folder,
    delete_folder,
    list_folders,
    update_folder,
)

router = APIRouter(prefix="/api", tags=["folders"])


class FolderCreateRequest(BaseModel):
    """Запрос на создание папки-проекта."""

    name: str
    color: str = "indigo"
    system_prompt: str = ""


class FolderUpdateRequest(BaseModel):
    """Запрос на редактирование папки-проекта."""

    name: str | None = None
    color: str | None = None
    system_prompt: str | None = None
    sort_order: int | None = None


@router.get("/folders")
async def get_folders_list(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает список папок текущего пользователя."""
    db_path = request.app.state.db_path
    folders = await asyncio.to_thread(list_folders, user["id"], db_path)
    return {"folders": folders}


@router.post("/folders", status_code=status.HTTP_201_CREATED)
async def create_user_folder(
    payload: FolderCreateRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Создаёт новую папку-проект для текущего пользователя."""
    db_path = request.app.state.db_path
    try:
        folder = await asyncio.to_thread(
            create_folder,
            user["id"],
            payload.name,
            payload.color,
            payload.system_prompt,
            None,
            db_path,
        )
    except ValueError as exc:
        if str(exc) == "empty_name":
            raise auth_http_error(
                400,
                "empty_folder_name",
                "Folder name cannot be empty.",
            ) from exc
        raise
    return folder


@router.patch("/folders/{folder_id}")
async def patch_user_folder(
    folder_id: str,
    payload: FolderUpdateRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Обновляет название, цвет, системную инструкцию или порядок папки."""
    fields = payload.model_fields_set
    if not fields:
        raise auth_http_error(400, "no_update_fields", "No fields provided for update.")

    db_path = request.app.state.db_path
    try:
        updated = await asyncio.to_thread(
            update_folder,
            folder_id,
            user["id"],
            name=payload.name if "name" in fields else _UNSET,
            color=payload.color if "color" in fields else _UNSET,
            system_prompt=payload.system_prompt if "system_prompt" in fields else _UNSET,
            sort_order=payload.sort_order if "sort_order" in fields else _UNSET,
            db_path=db_path,
        )
    except ValueError as exc:
        if str(exc) == "empty_name":
            raise auth_http_error(
                400,
                "empty_folder_name",
                "Folder name cannot be empty.",
            ) from exc
        raise

    if updated is None:
        raise auth_http_error(404, "folder_not_found", "Folder not found.")
    return updated


@router.delete("/folders/{folder_id}")
async def remove_user_folder(
    folder_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Удаляет папку, сохраняя все чаты внутри неё в общем списке."""
    db_path = request.app.state.db_path
    deleted = await asyncio.to_thread(delete_folder, folder_id, user["id"], db_path)
    if not deleted:
        raise auth_http_error(404, "folder_not_found", "Folder not found.")
    return {"deleted": True, "id": folder_id}
