"""Маршруты безопасности аккаунта: смена пароля, активные сессии и журнал событий."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from backend.auth import (
    auth_http_error,
    extract_session_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.database import (
    get_user_by_username,
    list_security_events,
    list_user_sessions,
    parse_user_agent_device,
    record_security_event,
    revoke_other_user_sessions,
    revoke_user_session,
    update_user_password_hash,
)
from backend.rate_limit import enforce_rate_limit, get_client_ip
from backend.routes.auth import (
    AUTH_RATE_LIMIT_WINDOW_SECONDS,
    MAX_PASSWORD_LENGTH,
    validate_password_policy,
)

router = APIRouter(prefix="/api", tags=["security"])


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str
    logout_others: bool = True


class RevokeAllSessionsRequest(BaseModel):
    keep_current: bool = True


@router.post("/auth/password")
async def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Смена пароля текущего пользователя с проверкой старого пароля и отзывом других сессий."""
    enforce_rate_limit(
        request,
        "password_change",
        f"user:{user['id']}",
        max_requests=5,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many password change attempts. Please try again in a minute.",
    )
    current_pw = payload.current_password or ""
    new_pw = payload.new_password or ""
    if not current_pw or not new_pw:
        raise auth_http_error(400, "missing_fields", "Please enter your current and new password.")
    if len(current_pw) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(400, "password_too_long", "Password is too long.")
    validate_password_policy(new_pw)

    db_path = request.app.state.db_path
    user_with_hash = await asyncio.to_thread(get_user_by_username, user["username"], db_path)
    if not user_with_hash:
        raise auth_http_error(404, "user_not_found", "User not found.")

    valid = await asyncio.to_thread(
        verify_password, current_pw, user_with_hash["password_hash"]
    )
    if not valid:
        raise auth_http_error(
            400,
            "invalid_current_password",
            "Current password is incorrect.",
        )

    if new_pw == current_pw:
        raise auth_http_error(
            400,
            "password_same_as_old",
            "New password must be different from the current password.",
        )

    new_hash = await asyncio.to_thread(hash_password, new_pw)
    await asyncio.to_thread(update_user_password_hash, user["id"], new_hash, db_path)

    revoked_others = 0
    if payload.logout_others:
        current_token = extract_session_token(request)
        revoked_others = await asyncio.to_thread(
            lambda: revoke_other_user_sessions(
                user["id"],
                current_token,
                keep_current=True,
                db_path=db_path,
            )
        )

    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user["id"],
                "password_changed",
                device_label=parsed_device,
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass

    return {
        "changed": True,
        "revoked_other_sessions": revoked_others,
    }


@router.get("/auth/sessions")
async def get_active_sessions(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает активные сессии текущего пользователя без выдачи токенов/хэшей."""
    current_token = extract_session_token(request)
    sessions = await asyncio.to_thread(
        list_user_sessions,
        user["id"],
        current_token,
        request.app.state.db_path,
    )
    return {"sessions": sessions}


@router.post("/auth/sessions/revoke-all")
async def revoke_all_sessions(
    request: Request,
    payload: RevokeAllSessionsRequest | None = None,
    user: dict = Depends(get_current_user),
) -> dict:
    """Отзывает все сессии пользователя (по умолчанию кроме текущей)."""
    enforce_rate_limit(
        request,
        "session_revoke",
        f"user:{user['id']}",
        max_requests=15,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many session revocation requests. Please try again in a minute.",
    )
    keep_current = True if payload is None else bool(payload.keep_current)
    current_token = extract_session_token(request)
    db_path = request.app.state.db_path
    revoked_count = await asyncio.to_thread(
        lambda: revoke_other_user_sessions(
            user["id"],
            current_token,
            keep_current=keep_current,
            db_path=db_path,
        )
    )
    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user["id"],
                "sessions_revoked_all",
                device_label=parsed_device,
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass
    return {"revoked_count": revoked_count, "keep_current": keep_current}


@router.delete("/auth/sessions/{session_id}")
async def revoke_single_session(
    session_id: str,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Отзывает одну указанную сессию текущего пользователя (кроме текущей)."""
    enforce_rate_limit(
        request,
        "session_revoke",
        f"user:{user['id']}",
        max_requests=30,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many session revocation requests. Please try again in a minute.",
    )
    current_token = extract_session_token(request)
    db_path = request.app.state.db_path
    outcome = await asyncio.to_thread(
        revoke_user_session,
        user["id"],
        session_id,
        current_token,
        db_path,
    )
    if outcome == "not_found":
        raise auth_http_error(404, "session_not_found", "Session not found.")
    if outcome == "cannot_revoke_current":
        raise auth_http_error(
            400,
            "cannot_revoke_current_session",
            "Cannot revoke the current session. Use Sign out instead.",
        )

    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user["id"],
                "session_revoked",
                device_label=parsed_device,
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass
    return {"revoked": True, "id": session_id}


@router.get("/auth/security-events")
async def get_security_events(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает последние 20 событий безопасности текущего пользователя."""
    events = await asyncio.to_thread(
        list_security_events,
        user["id"],
        20,
        request.app.state.db_path,
    )
    return {"events": events}
