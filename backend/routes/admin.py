"""Маршруты админ-панели: обзор, экспорт фидбека, пользователи, промокоды, лимиты и аудит-логи."""

from __future__ import annotations

import asyncio
import logging
import secrets
import string
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

import config
from backend.auth import (
    auth_http_error,
    extract_session_token,
    hash_password,
    require_admin,
    serialize_user,
)
from backend.database import (
    _UNSET,
    admin_update_user,
    create_promo_code,
    delete_promo_code,
    get_admin_analytics,
    get_admin_logs,
    get_admin_summary,
    get_all_security_events,
    get_global_limits,
    get_portal_settings,
    get_user_by_id,
    get_user_with_stats,
    list_feedback_entries,
    list_promo_codes,
    list_users_with_stats,
    log_admin_action,
    parse_user_agent_device,
    record_security_event,
    reset_user_daily_quota,
    revoke_other_user_sessions,
    update_global_limits,
    update_portal_settings,
    update_user_password_hash,
    update_user_role,
)
from backend.log_buffer import get_buffered_logs
from backend.ollama_client import check_ollama_status
from backend.rate_limit import enforce_rate_limit, get_client_ip, get_rate_limit_stats
from backend.routes.auth import _ADMIN_ERROR_MESSAGES
from backend.system_monitor import (
    collect_gpu_metrics,
    collect_host_metrics,
    fetch_ollama_ps,
    unload_ollama_model,
)
from config import (
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    PRO_MODEL_ID,
    VISION_OLLAMA_MODEL,
    get_ollama_model_name,
)

router = APIRouter(prefix="/api", tags=["admin"])
_audit_logger = logging.getLogger("ilkor.audit")


async def _safe_record_admin_log(
    request: Request,
    admin: dict,
    *,
    action: str,
    target_type: str = "",
    target_id: str | int | None = None,
    details: dict[str, Any] | str | None = None,
) -> None:
    """Безопасно пишет запись в admin_logs, не ломая основное действие при сбое БД."""
    try:
        await asyncio.to_thread(
            log_admin_action,
            admin_id=admin.get("id") if isinstance(admin, dict) else None,
            admin_username=str((admin or {}).get("username") or ""),
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            ip=get_client_ip(request),
            db_path=request.app.state.db_path,
        )
    except Exception:
        _audit_logger.exception("Не удалось записать аудит-лог действия %s", action)


class RoleUpdateRequest(BaseModel):
    """Изменение роли пользователя в админ-панели."""

    role: Literal["admin", "user"]


class PromoCreateRequest(BaseModel):
    """Создание промокода в админ-панели."""

    code: str | None = None
    plan: Literal["free", "pro"] = "pro"
    duration_days: int | None = 30
    max_uses: int = 1
    expires_at: str | None = None


class AdminUserUpdateRequest(BaseModel):
    """Комплексное обновление подписки, квот, прав и блокировки пользователя."""

    plan: Literal["free", "pro"] | None = None
    subscription_expires_at: str | None = None
    extend_days: int | None = None
    permanent: bool = False
    reset_to_free: bool = False
    role: Literal["admin", "user"] | None = None
    custom_daily_limit: int | None = None
    custom_model_limits: dict[str, int | None] | None = None
    allow_pro: bool | None = None
    allow_web_search: bool | None = None
    allow_file_upload: bool | None = None
    is_blocked: bool | None = None
    email: str | None = None


class GlobalLimitsUpdateRequest(BaseModel):
    """Настройка глобальных суточных лимитов по тарифам Free и Pro (общих и по моделям)."""

    free_daily_limit: int | None = None
    pro_daily_limit: int | None = None
    model_limits: dict[str, dict[str, int | None]] | None = None


class UnloadModelRequest(BaseModel):
    """Запрос на выгрузку модели Ollama из VRAM (keep_alive=0)."""

    model: str = Field(..., min_length=1, max_length=200)


class PortalSettingsUpdateRequest(BaseModel):
    """Глобальные настройки портала: регистрация и баннер-объявление."""

    registration_enabled: bool | None = None
    announcement_banner: str | None = Field(default=None, max_length=300)


def _generate_temporary_password(length: int = 12) -> str:
    """Генерирует криптостойкий временный пароль с гарантированными буквами и цифрами."""
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    digits = "23456789"
    alphabet = letters + digits
    chars = [
        secrets.choice(letters),
        secrets.choice(letters.lower()),
        secrets.choice(digits),
        secrets.choice(digits),
        *(secrets.choice(alphabet) for _ in range(max(4, length - 4))),
    ]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _is_ollama_model_installed(installed: set[str], model_id: str) -> bool:
    ollama_model = get_ollama_model_name(model_id)
    return (
        ollama_model in installed
        or f"{ollama_model}:latest" in installed
        or model_id in installed
        or f"{model_id}:latest" in installed
        or any(name.startswith(f"{ollama_model}:") for name in installed)
    )


def _get_feedback_dataset_meta() -> dict[str, int | bool]:
    """Возвращает лёгкую метаинформацию о файле dataset/feedback.jsonl."""
    fb_path = config.get_feedback_path()
    try:
        if not fb_path.is_file():
            return {"exists": False, "size_bytes": 0, "entries": 0}
        size_bytes = int(fb_path.stat().st_size)
        if size_bytes <= 0:
            return {"exists": True, "size_bytes": 0, "entries": 0}
        entries = 0
        if size_bytes <= 20 * 1024 * 1024:
            with fb_path.open("rb") as fh:
                entries = sum(1 for line in fh if line.strip())
        return {"exists": True, "size_bytes": size_bytes, "entries": entries}
    except OSError:
        return {"exists": False, "size_bytes": 0, "entries": 0}


@router.get("/admin/overview")
async def admin_overview(
    request: Request,
    _admin: dict = Depends(require_admin),
) -> dict:
    """Мониторинг локального движка Ollama (flash/pro), сводка и глобальные лимиты."""
    db_path = request.app.state.db_path
    client = request.app.state.http_client
    ollama_status, summary, global_limits, feedback_dataset = await asyncio.gather(
        check_ollama_status(client),
        asyncio.to_thread(get_admin_summary, db_path),
        asyncio.to_thread(get_global_limits, db_path),
        asyncio.to_thread(_get_feedback_dataset_meta),
    )
    installed = set(ollama_status.get("installed_models") or [])
    is_online = bool(ollama_status.get("online"))
    flash_lite_target = get_ollama_model_name(FLASH_LITE_MODEL_ID)
    flash_target = get_ollama_model_name(FLASH_MODEL_ID)
    pro_target = get_ollama_model_name(PRO_MODEL_ID)
    vision_installed = (
        VISION_OLLAMA_MODEL in installed
        or f"{VISION_OLLAMA_MODEL}:latest" in installed
        or any(name.startswith(f"{VISION_OLLAMA_MODEL}:") for name in installed)
    )
    return {
        "ollama": {
            "online": is_online,
            "models": {
                FLASH_LITE_15_MODEL_ID: {
                    "id": FLASH_LITE_15_MODEL_ID,
                    "name": "Ilkor AI 1.5 Flash-Lite",
                    "online": is_online
                    and _is_ollama_model_installed(installed, FLASH_LITE_15_MODEL_ID),
                },
                flash_lite_target: {
                    "id": flash_lite_target,
                    "name": "Ilkor AI 1.0 Flash-Lite",
                    "online": is_online
                    and _is_ollama_model_installed(installed, FLASH_LITE_MODEL_ID),
                },
                flash_target: {
                    "id": flash_target,
                    "name": "Ilkor AI 1.5 Flash",
                    "online": is_online
                    and _is_ollama_model_installed(installed, FLASH_MODEL_ID),
                },
                pro_target: {
                    "id": pro_target,
                    "name": "Ilkor AI 1.0 Pro",
                    "online": is_online
                    and _is_ollama_model_installed(installed, PRO_MODEL_ID),
                },
                VISION_OLLAMA_MODEL: {
                    "id": VISION_OLLAMA_MODEL,
                    "name": "Ilkor Vision",
                    "hidden": True,
                    "online": is_online and vision_installed,
                },
            },
        },
        "summary": summary,
        "global_limits": global_limits,
        "feedback_dataset": feedback_dataset,
    }


@router.get("/admin/feedback")
async def admin_list_feedback(
    request: Request,
    response: Response,
    rating: Literal["all", "up", "down"] = Query(default="all"),
    model: str | None = Query(default=None),
    device_type: Literal["all", "desktop", "mobile", "tablet", "unknown"] = Query(default="all"),
    reasoning_mode: Literal[
        "all",
        "thinking_high",
        "thinking_medium",
        "thinking_low",
        "thinking",
        "instant",
        "fast",
        "standard",
        "unknown",
    ] = Query(default="all"),
    q: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает анонимный список отзывов (👍/👎) с фильтрами и пагинацией (только для админа)."""
    enforce_rate_limit(
        request,
        "admin_feedback",
        f"admin:{admin['id']}",
        max_requests=60,
        window_seconds=60.0,
        message="Too many feedback list requests. Please try again in a minute.",
    )
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(
        list_feedback_entries,
        None,
        rating=rating,
        model=model,
        device_type=device_type,
        reasoning_mode=reasoning_mode,
        search=q,
        limit=limit,
        offset=offset,
    )


@router.get("/admin/feedback/export")
async def admin_export_feedback(
    request: Request,
    _admin: dict = Depends(require_admin),
) -> Response:
    """Скачивает обезличенный датасет dataset/feedback.jsonl (только для администратора)."""
    fb_path = config.get_feedback_path()
    try:
        exists = await asyncio.to_thread(fb_path.is_file)
        if not exists:
            raise auth_http_error(
                404,
                "feedback_dataset_empty",
                "Feedback dataset has not been created yet or is empty.",
            )
        raw_bytes = await asyncio.to_thread(fb_path.read_bytes)
    except HTTPException:
        raise
    except OSError as exc:
        raise auth_http_error(
            500,
            "feedback_export_failed",
            "Failed to read feedback dataset file.",
        ) from exc

    if not raw_bytes or not raw_bytes.strip():
        raise auth_http_error(
            404,
            "feedback_dataset_empty",
            "Feedback dataset has not been created yet or is empty.",
        )

    return Response(
        content=raw_bytes,
        media_type="application/x-ndjson",
        headers={
            "Content-Disposition": 'attachment; filename="feedback.jsonl"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/admin/monitoring")
async def admin_monitoring(
    request: Request,
    response: Response,
    admin: dict = Depends(require_admin),
) -> dict:
    """Живые метрики хоста (CPU/RAM/Disk/GPU), активных моделей Ollama (/api/ps) и нагрузки портала."""
    enforce_rate_limit(
        request,
        "admin_monitoring",
        f"admin:{admin['id']}",
        max_requests=60,
        window_seconds=60.0,
        message="Too many monitoring requests. Please try again in a minute.",
        error_code="monitoring_rate_limited",
    )
    response.headers["Cache-Control"] = "no-store"
    db_path = request.app.state.db_path
    client = request.app.state.http_client

    host_metrics, gpu_metrics, ollama_ps, ollama_status, feedback_meta = await asyncio.gather(
        asyncio.to_thread(collect_host_metrics, db_path),
        asyncio.to_thread(collect_gpu_metrics),
        fetch_ollama_ps(client),
        check_ollama_status(client),
        asyncio.to_thread(_get_feedback_dataset_meta),
    )

    bg_tasks = getattr(request.app.state, "bg_tasks", None)
    bg_tasks_count = len(bg_tasks) if bg_tasks is not None else 0
    active_generations = int(getattr(request.app.state, "active_generations", 0) or 0)
    installed_models = sorted(set(ollama_status.get("installed_models") or []))

    return {
        "host": host_metrics,
        "gpu": gpu_metrics,
        "ollama": {
            "online": bool(ollama_status.get("online")) or bool(ollama_ps.get("online")),
            "running_models": ollama_ps.get("models") or [],
            "installed_models": installed_models,
        },
        "portal": {
            "active_generations": active_generations,
            "max_concurrent_ollama": int(config.MAX_CONCURRENT_OLLAMA),
            "bg_tasks_count": bg_tasks_count,
            "max_concurrent_memory_extract": int(config.MAX_CONCURRENT_MEMORY_EXTRACT),
            "feedback_dataset": feedback_meta,
        },
    }


@router.get("/admin/monitoring/logs")
async def admin_monitoring_logs(
    request: Request,
    response: Response,
    level: Literal["ALL", "WARNING", "ERROR"] = Query(default="ALL"),
    limit: int = Query(default=100, ge=1, le=200),
    admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает буфер последних WARNING/ERROR логов (с маскировкой секретов) и сводку rate-limit (429)."""
    enforce_rate_limit(
        request,
        "admin_monitoring",
        f"admin:{admin['id']}",
        max_requests=60,
        window_seconds=60.0,
        message="Too many monitoring requests. Please try again in a minute.",
        error_code="monitoring_rate_limited",
    )
    response.headers["Cache-Control"] = "no-store"
    logs, total_buffered = get_buffered_logs(level=level, limit=limit)
    return {
        "logs": logs,
        "total_buffered": total_buffered,
        "rate_limits": get_rate_limit_stats(request.app),
    }


@router.post("/admin/monitoring/unload-model")
async def admin_unload_ollama_model(
    payload: UnloadModelRequest,
    request: Request,
    response: Response,
    admin: dict = Depends(require_admin),
) -> dict:
    """Выгружает выбранную модель Ollama из RAM/VRAM через keep_alive=0."""
    response.headers["Cache-Control"] = "no-store"
    model_name = (payload.model or "").strip()
    if not model_name:
        raise auth_http_error(400, "invalid_model_name", "Specify a model name to unload.")

    result = await unload_ollama_model(request.app.state.http_client, model_name)
    if not result.get("unloaded"):
        raise auth_http_error(
            502,
            "ollama_unload_failed",
            "Failed to unload model from Ollama.",
        )

    await _safe_record_admin_log(
        request,
        admin,
        action="ollama_model_unload",
        target_type="ollama_model",
        target_id=model_name,
        details={"model": model_name},
    )
    return {"unloaded": True, "model": model_name}


@router.get("/admin/settings/portal")
async def admin_get_portal_settings(
    request: Request,
    response: Response,
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает глобальные переключатели портала (регистрация и баннер)."""
    response.headers["Cache-Control"] = "no-store"
    settings = await asyncio.to_thread(get_portal_settings, request.app.state.db_path)
    return {"settings": settings}


@router.patch("/admin/settings/portal")
async def admin_update_portal_settings(
    payload: PortalSettingsUpdateRequest,
    request: Request,
    response: Response,
    admin: dict = Depends(require_admin),
) -> dict:
    """Обновляет глобальные переключатели портала и записывает событие в admin_logs."""
    response.headers["Cache-Control"] = "no-store"
    db_path = request.app.state.db_path
    fields = payload.model_fields_set
    before = await asyncio.to_thread(get_portal_settings, db_path)
    try:
        updated = await asyncio.to_thread(
            update_portal_settings,
            registration_enabled=(
                payload.registration_enabled if "registration_enabled" in fields else _UNSET
            ),
            announcement_banner=(
                payload.announcement_banner if "announcement_banner" in fields else _UNSET
            ),
            db_path=db_path,
        )
    except ValueError as exc:
        raise auth_http_error(
            400,
            "banner_too_long",
            "Announcement banner text must not exceed 300 characters.",
        ) from exc

    await _safe_record_admin_log(
        request,
        admin,
        action="portal_settings_update",
        target_type="settings",
        target_id="portal",
        details={"from": before, "to": updated},
    )
    return {"settings": updated}


@router.get("/admin/analytics")
async def admin_analytics(
    request: Request,
    response: Response,
    days: int = Query(default=14, ge=1, le=90),
    admin: dict = Depends(require_admin),
) -> dict:
    """Агрегированная аналитика портала за последние N дней (запросы, модели, регистрации, студии, фидбек)."""
    enforce_rate_limit(
        request,
        "admin_analytics",
        f"admin:{admin['id']}",
        max_requests=30,
        window_seconds=60.0,
        message="Too many analytics requests. Please try again in a minute.",
        error_code="analytics_rate_limited",
    )
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(
        get_admin_analytics,
        days=days,
        db_path=request.app.state.db_path,
    )


@router.get("/admin/security-events")
async def admin_list_security_events(
    request: Request,
    response: Response,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    event_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает глобальный журнал событий безопасности (security_events) с фильтрацией и пагинацией."""
    response.headers["Cache-Control"] = "no-store"
    events, total = await asyncio.to_thread(
        get_all_security_events,
        limit=limit,
        offset=offset,
        event_type=event_type,
        search=q,
        db_path=request.app.state.db_path,
    )
    return {"events": events, "total": total}


@router.get("/admin/users")
async def admin_list_users(
    request: Request,
    response: Response,
    search: str | None = Query(default=None),
    plan: Literal["all", "free", "pro"] = Query(default="all"),
    status_filter: Literal["all", "active_pro", "blocked", "active"] = Query(
        default="all", alias="status"
    ),
    role: Literal["all", "admin", "user"] = Query(default="all"),
    sort: Literal["id_asc", "created_desc", "active_desc", "usage_desc", "username_asc"] = Query(
        default="id_asc"
    ),
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает список пользователей со статистикой, поиском, фильтрацией, сортировкой и пагинацией."""
    response.headers["Cache-Control"] = "no-store"
    db_path = request.app.state.db_path
    (users, total), summary, global_limits = await asyncio.gather(
        asyncio.to_thread(
            list_users_with_stats,
            search=search,
            plan_filter=plan,
            status_filter=status_filter,
            role_filter=role,
            sort=sort,
            limit=limit,
            offset=offset,
            return_total=True,
            db_path=db_path,
        ),
        asyncio.to_thread(get_admin_summary, db_path),
        asyncio.to_thread(get_global_limits, db_path),
    )
    return {
        "users": [serialize_user(u, global_limits=global_limits, include_stats=True) for u in users],
        "total": total,
        "summary": summary,
        "global_limits": global_limits,
    }


@router.get("/admin/users/{user_id}")
async def admin_get_user_detail(
    user_id: int,
    request: Request,
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает подробную карточку пользователя и статистику активности."""
    db_path = request.app.state.db_path
    user_obj = await asyncio.to_thread(get_user_with_stats, user_id, db_path)
    if user_obj is None:
        raise auth_http_error(404, "user_not_found", "User not found.")
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    return {"user": serialize_user(user_obj, global_limits=global_limits, include_stats=True)}


@router.patch("/admin/users/{user_id}/role")
async def admin_change_role(
    user_id: int,
    payload: RoleUpdateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Изменяет роль пользователя (user / admin)."""
    db_path = request.app.state.db_path
    before = await asyncio.to_thread(get_user_by_id, user_id, db_path)
    try:
        updated = await asyncio.to_thread(
            update_user_role,
            user_id,
            payload.role,
            db_path,
            actor_user_id=admin["id"],
        )
    except ValueError as exc:
        err_key = str(exc)
        raise auth_http_error(
            400,
            err_key if err_key in _ADMIN_ERROR_MESSAGES else "invalid_role",
            _ADMIN_ERROR_MESSAGES.get(err_key, "Invalid role."),
        ) from exc

    if updated is None:
        raise auth_http_error(404, "user_not_found", "User not found.")
    await _safe_record_admin_log(
        request,
        admin,
        action="user_role_update",
        target_type="user",
        target_id=str(user_id),
        details={
            "username": updated.get("username"),
            "from": before.get("role") if before else None,
            "to": updated.get("role"),
        },
    )
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    return {"user": serialize_user(updated, global_limits=global_limits)}


@router.patch("/admin/users/{user_id}")
async def admin_patch_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Обновляет подписку, срок действия, лимиты, права доступа, роль и блокировку."""
    db_path = request.app.state.db_path
    fields = payload.model_fields_set
    before = await asyncio.to_thread(get_user_by_id, user_id, db_path)
    try:
        updated = await asyncio.to_thread(
            admin_update_user,
            user_id,
            plan=payload.plan if "plan" in fields else _UNSET,
            subscription_expires_at=(
                payload.subscription_expires_at
                if "subscription_expires_at" in fields
                else _UNSET
            ),
            extend_days=payload.extend_days,
            permanent=bool(payload.permanent),
            reset_to_free=bool(payload.reset_to_free),
            role=payload.role if "role" in fields else _UNSET,
            custom_daily_limit=(
                payload.custom_daily_limit if "custom_daily_limit" in fields else _UNSET
            ),
            custom_model_limits=(
                payload.custom_model_limits if "custom_model_limits" in fields else _UNSET
            ),
            allow_pro=payload.allow_pro if "allow_pro" in fields else _UNSET,
            allow_web_search=(
                payload.allow_web_search if "allow_web_search" in fields else _UNSET
            ),
            allow_file_upload=(
                payload.allow_file_upload if "allow_file_upload" in fields else _UNSET
            ),
            is_blocked=payload.is_blocked if "is_blocked" in fields else _UNSET,
            email=payload.email if "email" in fields else _UNSET,
            actor_user_id=admin["id"],
            db_path=db_path,
        )
    except ValueError as exc:
        err_key = str(exc)
        raise auth_http_error(
            400,
            err_key if err_key in _ADMIN_ERROR_MESSAGES else "invalid_user_params",
            _ADMIN_ERROR_MESSAGES.get(err_key, "Invalid user parameters."),
        ) from exc

    if updated is None:
        raise auth_http_error(404, "user_not_found", "User not found.")

    tracked_fields = (
        "role",
        "plan",
        "subscription_expires_at",
        "custom_daily_limit",
        "custom_model_limits",
        "allow_pro",
        "allow_web_search",
        "allow_file_upload",
        "is_blocked",
        "email",
    )
    changes: dict[str, Any] = {}
    for key in tracked_fields:
        old_val = before.get(key) if before else None
        new_val = updated.get(key)
        if old_val != new_val:
            changes[key] = {"from": old_val, "to": new_val}
    if payload.extend_days:
        changes["extend_days"] = payload.extend_days
    if payload.permanent:
        changes["permanent"] = True
    if payload.reset_to_free:
        changes["reset_to_free"] = True

    changed_keys = set(changes.keys())
    if changed_keys == {"is_blocked"}:
        audit_action = "user_ban" if updated.get("is_blocked") else "user_unban"
    elif changed_keys == {"role"}:
        audit_action = "user_role_update"
    elif changed_keys and changed_keys <= {"custom_daily_limit", "custom_model_limits"}:
        audit_action = "user_quota_update"
    else:
        audit_action = "user_update"

    await _safe_record_admin_log(
        request,
        admin,
        action=audit_action,
        target_type="user",
        target_id=str(user_id),
        details={
            "username": updated.get("username"),
            "changes": changes,
        },
    )
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    return {"user": serialize_user(updated, global_limits=global_limits, include_stats=True)}


@router.post("/admin/users/{user_id}/revoke-sessions")
async def admin_revoke_user_sessions(
    user_id: int,
    request: Request,
    response: Response,
    admin: dict = Depends(require_admin),
) -> dict:
    """Завершает все активные сессии пользователя (для самого админа — кроме текущей)."""
    response.headers["Cache-Control"] = "no-store"
    db_path = request.app.state.db_path
    target = await asyncio.to_thread(get_user_by_id, user_id, db_path)
    if target is None:
        raise auth_http_error(404, "user_not_found", "User not found.")

    is_self = int(user_id) == int(admin["id"])
    current_token = extract_session_token(request) if is_self else None
    revoked_count = await asyncio.to_thread(
        lambda: revoke_other_user_sessions(
            user_id,
            current_token,
            keep_current=is_self,
            db_path=db_path,
        )
    )
    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user_id,
                "sessions_revoked_all",
                device_label=f"Admin: {admin.get('username') or 'admin'} ({parsed_device})",
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass
    await _safe_record_admin_log(
        request,
        admin,
        action="user_sessions_revoke",
        target_type="user",
        target_id=str(user_id),
        details={"username": target.get("username"), "revoked_count": revoked_count},
    )
    return {
        "revoked_count": revoked_count,
        "user_id": user_id,
        "keep_current": is_self,
    }


@router.post("/admin/users/{user_id}/reset-password")
async def admin_reset_user_password(
    user_id: int,
    request: Request,
    response: Response,
    admin: dict = Depends(require_admin),
) -> dict:
    """Генерирует временный пароль, обновляет PBKDF2-хеш и завершает все сессии пользователя."""
    response.headers["Cache-Control"] = "no-store"
    db_path = request.app.state.db_path
    if int(user_id) == int(admin["id"]):
        raise auth_http_error(
            400,
            "cannot_reset_own_password",
            "Use the Security tab in Settings to change your own password.",
        )
    target = await asyncio.to_thread(get_user_by_id, user_id, db_path)
    if target is None:
        raise auth_http_error(404, "user_not_found", "User not found.")

    temp_password = _generate_temporary_password(12)
    new_hash = await asyncio.to_thread(hash_password, temp_password)
    await asyncio.to_thread(update_user_password_hash, user_id, new_hash, db_path)
    revoked_count = await asyncio.to_thread(
        lambda: revoke_other_user_sessions(
            user_id,
            None,
            keep_current=False,
            db_path=db_path,
        )
    )
    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user_id,
                "password_changed",
                device_label=f"Admin reset: {admin.get('username') or 'admin'} ({parsed_device})",
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass
    # Важно: сам временный пароль НИКОГДА не записывается в admin_logs!
    await _safe_record_admin_log(
        request,
        admin,
        action="user_password_reset",
        target_type="user",
        target_id=str(user_id),
        details={"username": target.get("username"), "revoked_sessions": revoked_count},
    )
    return {
        "reset": True,
        "user_id": user_id,
        "username": target.get("username"),
        "temporary_password": temp_password,
        "revoked_sessions": revoked_count,
    }


@router.post("/admin/users/{user_id}/reset-quota")
async def admin_reset_user_quota(
    user_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Мгновенно сбрасывает суточный счётчик сообщений пользователя."""
    db_path = request.app.state.db_path
    updated = await asyncio.to_thread(reset_user_daily_quota, user_id, db_path)
    if updated is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден.")
    await _safe_record_admin_log(
        request,
        admin,
        action="user_quota_reset",
        target_type="user",
        target_id=str(user_id),
        details={"username": updated.get("username")},
    )
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    return {"user": serialize_user(updated, global_limits=global_limits, include_stats=True)}


@router.patch("/admin/settings/limits")
async def admin_update_global_limits(
    payload: GlobalLimitsUpdateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Обновляет глобальные суточные лимиты сообщений по тарифам Free и Pro."""
    db_path = request.app.state.db_path
    fields = payload.model_fields_set
    before_limits = await asyncio.to_thread(get_global_limits, db_path)
    try:
        updated = await asyncio.to_thread(
            update_global_limits,
            payload.free_daily_limit if "free_daily_limit" in fields else _UNSET,
            payload.pro_daily_limit if "pro_daily_limit" in fields else _UNSET,
            db_path,
            model_limits=payload.model_limits if "model_limits" in fields else _UNSET,
        )
    except ValueError as exc:
        err_key = str(exc)
        raise auth_http_error(
            400,
            err_key if err_key in _ADMIN_ERROR_MESSAGES else "invalid_limit",
            _ADMIN_ERROR_MESSAGES.get(err_key, "Invalid limit."),
        ) from exc
    await _safe_record_admin_log(
        request,
        admin,
        action="limits_update",
        target_type="settings",
        target_id="global_limits",
        details={"from": before_limits, "to": updated},
    )
    return {"global_limits": updated}


@router.get("/admin/promos")
async def admin_list_promos(
    request: Request,
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает список промокодов."""
    promos = await asyncio.to_thread(list_promo_codes, request.app.state.db_path)
    return {"promos": promos}


@router.post("/admin/promos", status_code=status.HTTP_201_CREATED)
async def admin_create_promo(
    payload: PromoCreateRequest,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Создаёт новый промокод для активации подписки."""
    db_path = request.app.state.db_path
    try:
        created = await asyncio.to_thread(
            create_promo_code,
            code=payload.code,
            plan=payload.plan,
            duration_days=payload.duration_days,
            max_uses=payload.max_uses,
            expires_at=payload.expires_at,
            created_by=admin["id"],
            db_path=db_path,
        )
    except ValueError as exc:
        err_key = str(exc)
        raise auth_http_error(
            400,
            err_key if err_key in _ADMIN_ERROR_MESSAGES else "invalid_promo_params",
            _ADMIN_ERROR_MESSAGES.get(err_key, "Invalid promo code parameters."),
        ) from exc
    await _safe_record_admin_log(
        request,
        admin,
        action="promo_create",
        target_type="promo",
        target_id=str(created.get("id")),
        details={
            "code": created.get("code"),
            "plan": created.get("plan"),
            "duration_days": created.get("duration_days"),
            "max_uses": created.get("max_uses"),
        },
    )
    return {"promo": created}


@router.delete("/admin/promos/{promo_id}")
async def admin_remove_promo(
    promo_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
) -> dict:
    """Удаляет промокод по ID."""
    db_path = request.app.state.db_path
    existing_promos = await asyncio.to_thread(list_promo_codes, db_path)
    promo_code_str = next(
        (str(p.get("code") or "") for p in existing_promos if int(p.get("id", -1)) == promo_id),
        "",
    )
    deleted = await asyncio.to_thread(delete_promo_code, promo_id, db_path)
    if not deleted:
        raise auth_http_error(404, "promo_not_found", "Promo code not found.")
    await _safe_record_admin_log(
        request,
        admin,
        action="promo_delete",
        target_type="promo",
        target_id=str(promo_id),
        details={"id": promo_id, "code": promo_code_str} if promo_code_str else {"id": promo_id},
    )
    return {"deleted": True, "id": promo_id}


@router.get("/admin/logs")
async def admin_list_logs(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает журнал действий администраторов с фильтрацией и пагинацией."""
    logs, total = await asyncio.to_thread(
        get_admin_logs,
        limit=limit,
        offset=offset,
        action=action,
        search=q,
        db_path=request.app.state.db_path,
    )
    return {"logs": logs, "total": total}
