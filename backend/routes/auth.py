"""Маршруты регистрации, входа, выхода, профиля и активации подписки/промокодов."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

import config
from backend.auth import (
    auth_http_error,
    extract_session_token,
    get_current_user,
    get_session_user_raw,
    hash_password,
    serialize_user,
    verify_password,
)
from backend.database import (
    create_session,
    create_user,
    delete_session,
    get_global_limits,
    get_portal_settings,
    get_user_by_username,
    has_any_users,
    parse_user_agent_device,
    record_security_event,
    redeem_promo_code,
    touch_user_activity,
)
from backend.rate_limit import enforce_rate_limit, get_client_ip, is_trusted_proxy
from config import SESSION_COOKIE_NAME, SESSION_TTL_DAYS

router = APIRouter(prefix="/api", tags=["auth"])

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-а-яА-ЯёЁ]{3,32}$")
MIN_PASSWORD_LENGTH = config.MIN_PASSWORD_LENGTH
MAX_PASSWORD_LENGTH = config.MAX_PASSWORD_LENGTH
AUTH_RATE_LIMIT_MAX_ATTEMPTS = 10
AUTH_RATE_LIMIT_WINDOW_SECONDS = 60.0
_DUMMY_PASSWORD_HASH = hash_password("ilkor-dummy-timing-guard-password")

_ADMIN_ERROR_MESSAGES: dict[str, str] = {
    "cannot_demote_self": "You cannot remove administrator rights from yourself.",
    "cannot_block_self": "You cannot block your own account.",
    "last_admin": "You cannot remove the admin role or block the only remaining administrator.",
    "invalid_role": "Invalid user role.",
    "invalid_plan": "Invalid subscription plan.",
    "invalid_limit": "Daily limit must be an integer between 0 and 100000, or -1 (unlimited).",
    "invalid_days": "Extension duration must be between 1 and 3650 days.",
    "invalid_date": "Invalid date format (use ISO date).",
    "invalid_max_uses": "Maximum uses must be between 1 and 100000.",
    "invalid_promo_code": "Promo code must be 3–40 characters (A-Z, 0-9, -, _).",
    "promo_exists": "A promo code with this code already exists.",
    "promo_not_found": "Promo code not found.",
    "promo_expired": "This promo code has expired.",
    "promo_exhausted": "This promo code has reached its usage limit.",
    "promo_already_used": "You have already redeemed this promo code.",
}


class AuthCredentials(BaseModel):
    """Логин и пароль для регистрации или входа."""

    username: str = ""
    password: str = ""
    confirm_password: str | None = None


class PlanUpdateRequest(BaseModel):
    """Переключение тарифа подписки (прототип)."""

    plan: Literal["free", "pro"]


class PromoRedeemRequest(BaseModel):
    """Активация промокода пользователем."""

    code: str


def _is_https_request(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    if not is_trusted_proxy(request):
        return False
    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return forwarded_proto == "https"


def _set_session_cookie(response: Response, token: str, *, secure: bool = False) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def _clear_session_cookie(response: Response, *, secure: bool = False) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def validate_password_policy(password: str) -> None:
    """Единая проверка требований к паролю для регистрации и смены пароля."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise auth_http_error(
            400,
            "password_too_short",
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(
            400,
            "password_too_long",
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.",
        )
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        raise auth_http_error(
            400,
            "password_needs_letters_and_digits",
            "Password must contain at least one letter and one digit.",
        )


def _get_rate_bucket(request: Request, attr_name: str) -> dict[str, list[float]]:
    bucket = getattr(request.app.state, attr_name, None)
    if not isinstance(bucket, dict):
        bucket = {}
        setattr(request.app.state, attr_name, bucket)
    return bucket


def _check_rate_limit(
    request: Request,
    attr_name: str,
    key: str,
    *,
    max_attempts: int = AUTH_RATE_LIMIT_MAX_ATTEMPTS,
    window_seconds: float = AUTH_RATE_LIMIT_WINDOW_SECONDS,
) -> None:
    bucket = _get_rate_bucket(request, attr_name)
    now = time.monotonic()
    cutoff = now - window_seconds
    recent = [ts for ts in bucket.get(key, []) if ts > cutoff]
    if recent:
        bucket[key] = recent
    else:
        bucket.pop(key, None)
    if len(recent) >= max_attempts:
        raise auth_http_error(
            429,
            "rate_limited",
            "Too many failed attempts. Please try again in a minute.",
        )


def _record_failed_attempt(
    request: Request,
    attr_name: str,
    key: str,
    *,
    window_seconds: float = AUTH_RATE_LIMIT_WINDOW_SECONDS,
) -> None:
    bucket = _get_rate_bucket(request, attr_name)
    now = time.monotonic()
    cutoff = now - window_seconds
    recent = [ts for ts in bucket.get(key, []) if ts > cutoff]
    recent.append(now)
    if len(bucket) > 2048:
        stale_keys = [
            k for k, vals in bucket.items() if not vals or vals[-1] <= cutoff
        ]
        for sk in stale_keys:
            bucket.pop(sk, None)
    bucket[key] = recent


def _clear_failed_attempts(request: Request, attr_name: str, key: str) -> None:
    bucket = _get_rate_bucket(request, attr_name)
    bucket.pop(key, None)


@router.get("/auth/status")
async def auth_status(request: Request, response: Response) -> dict:
    """Возвращает статус авторизации, наличие пользователей и публичные настройки портала."""
    db_path = request.app.state.db_path
    users_exist, portal_settings = await asyncio.gather(
        asyncio.to_thread(has_any_users, db_path),
        asyncio.to_thread(get_portal_settings, db_path),
    )
    effective_reg_enabled = True if not users_exist else bool(portal_settings["registration_enabled"])
    banner_text = str(portal_settings.get("announcement_banner") or "")
    user = await get_session_user_raw(request)
    if user and user.get("is_blocked"):
        token = extract_session_token(request)
        if token:
            await asyncio.to_thread(delete_session, token, db_path)
        _clear_session_cookie(response, secure=_is_https_request(request))
        return {
            "has_users": users_exist,
            "authenticated": False,
            "blocked": True,
            "user": None,
            "registration_enabled": effective_reg_enabled,
            "announcement_banner": banner_text,
        }
    global_limits = await asyncio.to_thread(get_global_limits, db_path) if user else None
    return {
        "has_users": users_exist,
        "authenticated": user is not None,
        "blocked": False,
        "user": serialize_user(user, global_limits=global_limits) if user else None,
        "registration_enabled": effective_reg_enabled,
        "announcement_banner": banner_text,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: AuthCredentials,
    request: Request,
    response: Response,
) -> dict:
    """Регистрирует нового пользователя. Первый пользователь получает роль admin."""
    enforce_rate_limit(
        request,
        "register",
        get_client_ip(request),
        max_requests=config.RATE_LIMIT_REGISTER_PER_MIN,
        message="Too many registration attempts. Please try again in a minute.",
    )
    db_path = request.app.state.db_path
    users_exist, portal_settings = await asyncio.gather(
        asyncio.to_thread(has_any_users, db_path),
        asyncio.to_thread(get_portal_settings, db_path),
    )
    if users_exist and not portal_settings.get("registration_enabled", True):
        raise auth_http_error(
            403,
            "registration_disabled",
            "New account registration is temporarily disabled by an administrator.",
        )

    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise auth_http_error(400, "missing_fields", "Please enter your username and password.")
    if not _USERNAME_PATTERN.match(username):
        raise auth_http_error(
            400,
            "invalid_username",
            "Username must be 3–32 characters (letters, digits, _, -, .).",
        )
    validate_password_policy(password)
    if payload.confirm_password is not None and payload.confirm_password != password:
        raise auth_http_error(
            400,
            "passwords_mismatch",
            "Passwords do not match.",
        )

    db_path = request.app.state.db_path
    pw_hash = await asyncio.to_thread(hash_password, password)
    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)
    client_ip = get_client_ip(request)

    try:
        user = await asyncio.to_thread(
            create_user,
            username,
            pw_hash,
            db_path,
            last_device=parsed_device,
        )
        session = await asyncio.to_thread(
            lambda: create_session(
                user["id"],
                db_path,
                user_agent=raw_ua,
                device_label=parsed_device,
                ip_address=client_ip,
            )
        )
    except ValueError as exc:
        if str(exc) == "username_taken":
            raise auth_http_error(
                409,
                "username_taken",
                "This username is already taken.",
            ) from exc
        raise auth_http_error(
            500,
            "server_error",
            "Server error during registration. Please try again later.",
        ) from exc
    except Exception as exc:
        raise auth_http_error(
            500,
            "server_error",
            "Server error during registration. Please try again later.",
        ) from exc

    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    _set_session_cookie(response, session["token"], secure=_is_https_request(request))
    return {
        "user": serialize_user(user, global_limits=global_limits),
    }


@router.post("/auth/login")
async def login_user(
    payload: AuthCredentials,
    request: Request,
    response: Response,
) -> dict:
    """Выполняет вход по логину и паролю."""
    username = (payload.username or "").strip()
    password = payload.password or ""
    if not username or not password:
        raise auth_http_error(400, "missing_fields", "Please enter your username and password.")

    client_ip = get_client_ip(request)
    rate_key = f"{client_ip}:{username.lower()[:64]}"
    # Атомарный учёт попыток ДО asyncio.to_thread: защита от параллельного брутфорса и password spraying
    enforce_rate_limit(
        request,
        "login_attempts",
        rate_key,
        max_requests=AUTH_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many failed attempts. Please try again in a minute.",
    )
    enforce_rate_limit(
        request,
        "login_ip_attempts",
        f"ip:{client_ip}",
        max_requests=max(AUTH_RATE_LIMIT_MAX_ATTEMPTS * 4, 20),
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many login attempts from your IP. Please try again in a minute.",
    )

    if len(password) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(401, "invalid_credentials", "Invalid username or password.")

    db_path = request.app.state.db_path
    user_with_hash = await asyncio.to_thread(get_user_by_username, username, db_path)
    if not user_with_hash:
        await asyncio.to_thread(verify_password, password, _DUMMY_PASSWORD_HASH)
        raise auth_http_error(401, "invalid_credentials", "Invalid username or password.")

    raw_ua = request.headers.get("User-Agent")
    parsed_device = parse_user_agent_device(raw_ua)

    valid = await asyncio.to_thread(
        verify_password, password, user_with_hash["password_hash"]
    )
    if not valid:
        try:
            await asyncio.to_thread(
                lambda: record_security_event(
                    user_with_hash["id"],
                    "login_failed",
                    device_label=parsed_device,
                    ip_address=client_ip,
                    db_path=db_path,
                )
            )
        except Exception:
            pass
        raise auth_http_error(401, "invalid_credentials", "Invalid username or password.")

    buckets = getattr(request.app.state, "rate_limit_buckets", None)
    if isinstance(buckets, dict) and isinstance(buckets.get("login_attempts"), dict):
        buckets["login_attempts"].pop(rate_key, None)
    if user_with_hash.get("is_blocked"):
        raise auth_http_error(
            403,
            "account_blocked",
            "Your account has been blocked by an administrator.",
        )

    await asyncio.to_thread(
        touch_user_activity,
        user_with_hash["id"],
        db_path,
        last_device=parsed_device,
    )
    if parsed_device:
        user_with_hash["last_device"] = parsed_device
    session = await asyncio.to_thread(
        lambda: create_session(
            user_with_hash["id"],
            db_path,
            user_agent=raw_ua,
            device_label=parsed_device,
            ip_address=client_ip,
        )
    )
    try:
        await asyncio.to_thread(
            lambda: record_security_event(
                user_with_hash["id"],
                "login_success",
                device_label=parsed_device,
                ip_address=client_ip,
                db_path=db_path,
            )
        )
    except Exception:
        pass
    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    _set_session_cookie(response, session["token"], secure=_is_https_request(request))
    return {
        "user": serialize_user(user_with_hash, global_limits=global_limits),
    }


@router.post("/auth/logout")
async def logout_user(request: Request, response: Response) -> dict:
    """Завершает текущую сессию пользователя, удаляя токен из БД и очищая cookie."""
    tokens_to_delete: list[str] = []
    cookie_token = (request.cookies.get(SESSION_COOKIE_NAME) or "").strip()
    if cookie_token:
        tokens_to_delete.append(cookie_token)
    extracted_token = (extract_session_token(request) or "").strip()
    if extracted_token and extracted_token not in tokens_to_delete:
        tokens_to_delete.append(extracted_token)

    db_path = request.app.state.db_path
    for tok in tokens_to_delete:
        await asyncio.to_thread(delete_session, tok, db_path)

    _clear_session_cookie(response, secure=_is_https_request(request))
    return {"logged_out": True}


@router.get("/auth/me")
async def current_profile(
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Возвращает профиль, роль, тариф и квоту текущего пользователя."""
    global_limits = await asyncio.to_thread(get_global_limits, request.app.state.db_path)
    return {"user": serialize_user(user, global_limits=global_limits)}


@router.post("/subscription/plan")
async def switch_subscription_plan(
    payload: PlanUpdateRequest,
    _user: dict = Depends(get_current_user),
) -> dict:
    """Отключённое самопереключение тарифа: активация Pro доступна по промокоду или через админа."""
    _ = payload
    raise auth_http_error(
        403,
        "pro_self_upgrade_disabled",
        "Self-service upgrade to the Pro plan is disabled. Redeem a promo code or contact an administrator.",
    )


@router.post("/subscription/promo")
async def redeem_subscription_promo(
    payload: PromoRedeemRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    """Активирует промокод для текущего пользователя и обновляет подписку."""
    client_ip = get_client_ip(request)
    promo_rate_key = f"user:{user['id']}"
    # Атомарный учёт попыток ДО asyncio.to_thread (per-user + per-IP)
    enforce_rate_limit(
        request,
        "promo_attempts",
        promo_rate_key,
        max_requests=AUTH_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many promo code redemption attempts. Please try again in a minute.",
    )
    enforce_rate_limit(
        request,
        "promo_ip_attempts",
        f"ip:{client_ip}",
        max_requests=max(AUTH_RATE_LIMIT_MAX_ATTEMPTS * 2, 10),
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Too many promo code redemption attempts from your IP. Please try again in a minute.",
    )
    raw_code = (payload.code or "").strip()
    if len(raw_code) > 64:
        raise auth_http_error(400, "invalid_promo_code", _ADMIN_ERROR_MESSAGES["invalid_promo_code"])
    db_path = request.app.state.db_path
    try:
        res = await asyncio.to_thread(redeem_promo_code, user["id"], raw_code, db_path)
    except ValueError as exc:
        code_err = str(exc)
        raise auth_http_error(
            400,
            code_err,
            _ADMIN_ERROR_MESSAGES.get(code_err, "Failed to redeem promo code."),
        ) from exc

    buckets = getattr(request.app.state, "rate_limit_buckets", None)
    if isinstance(buckets, dict) and isinstance(buckets.get("promo_attempts"), dict):
        buckets["promo_attempts"].pop(promo_rate_key, None)

    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    promo = res["promo"]
    days_label = f"{promo['duration_days']} days" if promo.get("duration_days") else "permanent"
    return {
        "user": serialize_user(res["user"], global_limits=global_limits),
        "promo": promo,
        "message": f"Promo code {promo['code']} redeemed: {promo['plan'].upper()} plan ({days_label}).",
    }
