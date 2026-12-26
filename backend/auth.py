"""Хэширование паролей, сессии и зависимости авторизации FastAPI."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status

from backend.database import (
    compute_quota_info,
    get_user_by_session_token,
    hash_session_token,
    parse_user_agent_device,
    update_user_last_device_if_changed,
    user_can_upload_files,
    user_can_use_web_search,
    user_has_pro_access,
)
from config import SESSION_COOKIE_NAME

_PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Создаёт солёный PBKDF2-HMAC-SHA256 хэш пароля."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Проверяет пароль против сохранённого PBKDF2-хэша за постоянное время."""
    try:
        algo, iter_str, salt_hex, hash_hex = (stored_hash or "").split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(actual, expected)


def serialize_user(
    user_row: dict,
    *,
    global_limits: dict | None = None,
    include_stats: bool = False,
) -> dict:
    """Возвращает безопасный профиль пользователя без password_hash."""
    allow_pro = user_has_pro_access(user_row)
    allow_web = user_can_use_web_search(user_row)
    allow_files = user_can_upload_files(user_row)
    plan = user_row["plan"]
    sub_exp = user_row.get("subscription_expires_at")
    payload = {
        "id": int(user_row["id"]),
        "username": user_row["username"],
        "email": user_row.get("email"),
        "role": user_row["role"],
        "plan": plan,
        "subscription_tier": plan,
        "subscription_expires_at": sub_exp,
        "subscription_is_permanent": bool(plan == "pro" and not sub_exp),
        "has_pro_access": allow_pro,
        "custom_daily_limit": user_row.get("custom_daily_limit"),
        "custom_model_limits": user_row.get("custom_model_limits") or {},
        "allow_pro": allow_pro,
        "allow_pro_override": user_row.get("allow_pro"),
        "allow_web_search": allow_web,
        "allow_file_upload": allow_files,
        "permissions": {
            "allow_pro": allow_pro,
            "allow_web_search": allow_web,
            "allow_file_upload": allow_files,
        },
        "is_blocked": bool(user_row.get("is_blocked", False)),
        "created_at": user_row["created_at"],
        "last_active_at": user_row.get("last_active_at") or user_row["created_at"],
        "last_device": user_row.get("last_device"),
        "plan_updated_at": user_row.get("plan_updated_at"),
        "quota": compute_quota_info(user_row, global_limits=global_limits),
    }
    if include_stats and "stats" in user_row:
        payload["stats"] = user_row["stats"]
    return payload


def extract_session_token(request: Request) -> str | None:
    """Достаёт токен сессии из заголовка Authorization: Bearer или HttpOnly-cookie."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        bearer_token = auth_header[7:].strip()
        if bearer_token:
            return bearer_token

    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


async def get_session_user_raw(request: Request) -> dict | None:
    """Возвращает пользователя по токену сессии и обновляет last_device / last_seen_at."""
    token = extract_session_token(request)
    if not token:
        return None
    from backend.rate_limit import get_client_ip

    db_path = request.app.state.db_path
    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)
    user = await asyncio.to_thread(
        lambda: get_user_by_session_token(
            token,
            db_path,
            user_agent=raw_ua,
            device_label=parsed_device,
            ip_address=client_ip,
        )
    )
    if user is not None and not user.get("is_blocked"):
        if parsed_device and parsed_device != user.get("last_device"):
            user["last_device"] = await asyncio.to_thread(
                update_user_last_device_if_changed,
                user["id"],
                user.get("last_device"),
                parsed_device,
                db_path,
            )
    return user


async def get_optional_user(request: Request) -> dict | None:
    """Возвращает текущего активного пользователя, если сессия валидна, иначе None."""
    user = await get_session_user_raw(request)
    if user is None or user.get("is_blocked"):
        return None
    return user


def auth_http_error(status_code: int, error_code: str, message: str) -> HTTPException:
    """Создаёт HTTPException со стандартизированным error_code и текстовым error."""
    return HTTPException(
        status_code=status_code,
        detail={"error_code": error_code, "error": message},
    )


async def get_current_user(request: Request) -> dict:
    """Обязательная зависимость авторизации (401 без сессии, 403 при блокировке)."""
    user = await get_session_user_raw(request)
    if user is None:
        raise auth_http_error(
            status.HTTP_401_UNAUTHORIZED,
            "session_required",
            "Требуется вход в аккаунт.",
        )
    if user.get("is_blocked"):
        raise auth_http_error(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Ваш аккаунт заблокирован администратором.",
        )
    return user


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Зависимость проверки прав администратора (HTTP 403 для не-админов)."""
    if user.get("role") != "admin":
        raise auth_http_error(
            status.HTTP_403_FORBIDDEN,
            "admin_required",
            "Доступ разрешён только администратору.",
        )
    return user
