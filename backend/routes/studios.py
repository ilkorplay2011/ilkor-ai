"""Маршруты серверного хранения и синхронизации проектов студий (Slides / Charts)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from fastapi import APIRouter, Depends, Request

from backend.auth import auth_http_error, get_current_user
from backend.db.studios import (
    MAX_STUDIO_PROJECTS_PER_USER,
    MAX_STUDIO_PROJECT_BYTES,
    MAX_STUDIO_PROJECT_ID_CHARS,
    VALID_STUDIO_TYPES,
    delete_studio_project,
    get_studio_project,
    list_studio_projects,
    upsert_studio_project,
)
from backend.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/studios", tags=["studios"])

_PROJECT_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
_STUDIO_BODY_ENVELOPE_BYTES = 8 * 1024  # Запас на обёртку JSON {"title": ..., "data": ...}


def _validate_studio_type(studio_type: str) -> str:
    clean = str(studio_type or "").strip().lower()
    if clean not in VALID_STUDIO_TYPES:
        raise auth_http_error(
            400,
            "invalid_studio_type",
            "Unsupported studio type. Allowed: slides, charts.",
        )
    return clean


def _validate_project_id(project_id: str) -> str:
    clean = str(project_id or "").strip()
    if (
        not clean
        or len(clean) > MAX_STUDIO_PROJECT_ID_CHARS
        or not _PROJECT_ID_RE.match(clean)
    ):
        raise auth_http_error(
            400,
            "invalid_project_id",
            "Invalid studio project identifier.",
        )
    return clean


async def _read_bounded_studio_payload(request: Request) -> dict[str, Any]:
    """Потоково читает JSON-тело PUT-запроса с жёстким лимитом размера до json.loads."""
    max_body = int(MAX_STUDIO_PROJECT_BYTES) + _STUDIO_BODY_ENVELOPE_BYTES
    raw_cl = (request.headers.get("content-length") or "").strip()
    if raw_cl.isdigit() and int(raw_cl) > max_body:
        raise auth_http_error(
            413,
            "studio_project_too_large",
            "Studio project size exceeds the maximum allowed limit.",
        )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_body:
            raise auth_http_error(
                413,
                "studio_project_too_large",
                "Размер проекта студии превышает допустимый лимит.",
            )
        chunks.append(chunk)

    try:
        parsed = json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as exc:
        raise auth_http_error(
            400,
            "invalid_json",
            f"Invalid project JSON: {exc}",
        ) from exc

    if not isinstance(parsed, dict):
        raise auth_http_error(
            400,
            "invalid_json",
            "Expected a JSON object for project payload.",
        )
    return parsed


@router.get("/{studio_type}/projects")
async def get_studio_projects_list(
    studio_type: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Возвращает список метаданных проектов пользователя без тяжёлого data_json."""
    clean_type = _validate_studio_type(studio_type)
    projects = await asyncio.to_thread(
        list_studio_projects,
        user["id"],
        clean_type,
        request.app.state.db_path,
    )
    return {"projects": projects}


@router.get("/{studio_type}/projects/{project_id}")
async def get_studio_project_detail(
    studio_type: str,
    project_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Возвращает полный проект студии (с data и data_json) только его владельцу."""
    clean_type = _validate_studio_type(studio_type)
    clean_id = _validate_project_id(project_id)
    project = await asyncio.to_thread(
        get_studio_project,
        user["id"],
        clean_type,
        clean_id,
        request.app.state.db_path,
    )
    if project is None:
        raise auth_http_error(
            404,
            "studio_project_not_found",
            "Studio project not found.",
        )
    return {"project": project}


@router.put("/{studio_type}/projects/{project_id}")
async def save_studio_project(
    studio_type: str,
    project_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Создаёт или обновляет проект студии (upsert) с проверкой владельца, размера и лимита."""
    clean_type = _validate_studio_type(studio_type)
    clean_id = _validate_project_id(project_id)
    enforce_rate_limit(
        request,
        "studio_save",
        f"user:{user['id']}",
        max_requests=60,
        message="Project saves are too frequent. Please try again in a few seconds.",
    )

    body = await _read_bounded_studio_payload(request)
    raw_title = body.get("title")
    if "data" in body and body["data"] is not None:
        data_obj = body["data"]
        if not isinstance(data_obj, dict):
            raise auth_http_error(400, "invalid_json", "Field 'data' must be a JSON object.")
        data_json_str = json.dumps(data_obj, ensure_ascii=False, separators=(",", ":"))
        if raw_title is None:
            raw_title = data_obj.get("title") or data_obj.get("name") or ""
    elif isinstance(body.get("data_json"), str):
        data_json_str = body["data_json"]
        try:
            parsed_check = json.loads(data_json_str)
            if not isinstance(parsed_check, dict):
                raise ValueError("not_object")
        except Exception as exc:
            raise auth_http_error(
                400, "invalid_json", "Field 'data_json' must contain a valid JSON object."
            ) from exc
        if raw_title is None:
            raw_title = parsed_check.get("title") or parsed_check.get("name") or ""
    else:
        raise auth_http_error(
            400,
            "invalid_json",
            "Provide either 'data' (JSON object) or 'data_json'.",
        )

    if len(data_json_str.encode("utf-8")) > int(MAX_STUDIO_PROJECT_BYTES):
        raise auth_http_error(
            413,
            "studio_project_too_large",
            "Studio project size exceeds the maximum allowed limit.",
        )

    try:
        meta, created = await asyncio.to_thread(
            upsert_studio_project,
            user["id"],
            clean_type,
            clean_id,
            str(raw_title or ""),
            data_json_str,
            max_bytes=int(MAX_STUDIO_PROJECT_BYTES),
            max_projects=int(MAX_STUDIO_PROJECTS_PER_USER),
            db_path=request.app.state.db_path,
        )
    except ValueError as exc:
        code = str(exc)
        if code == "studio_project_too_large":
            raise auth_http_error(
                413,
                "studio_project_too_large",
                "Размер проекта студии превышает допустимый лимит.",
            ) from exc
        if code == "studio_project_limit_reached":
            raise auth_http_error(
                400,
                "studio_project_limit_reached",
                f"Maximum number of projects reached for this studio ({MAX_STUDIO_PROJECTS_PER_USER}). Delete unused projects first.",
            ) from exc
        if code == "studio_project_not_found":
            raise auth_http_error(
                404,
                "studio_project_not_found",
                "Studio project not found.",
            ) from exc
        raise auth_http_error(400, code, "Failed to save studio project.") from exc

    return {"project": meta, "created": created}


@router.delete("/{studio_type}/projects/{project_id}")
async def remove_studio_project(
    studio_type: str,
    project_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Удаляет проект студии (только владелец)."""
    clean_type = _validate_studio_type(studio_type)
    clean_id = _validate_project_id(project_id)
    enforce_rate_limit(
        request,
        "studio_delete",
        f"user:{user['id']}",
        max_requests=30,
        message="Too many project deletion requests. Please try again in a minute.",
    )
    deleted = await asyncio.to_thread(
        delete_studio_project,
        user["id"],
        clean_type,
        clean_id,
        request.app.state.db_path,
    )
    if not deleted:
        raise auth_http_error(
            404,
            "studio_project_not_found",
            "Studio project not found.",
        )
    return {"deleted": True, "id": clean_id}
