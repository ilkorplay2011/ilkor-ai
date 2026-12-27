"""Маршруты регистрации, входа, ролей, админ-панели и прототипа подписки."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel

import config
from backend.auth import (
    auth_http_error,
    extract_session_token,
    get_current_user,
    get_session_user_raw,
    hash_password,
    require_admin,
    serialize_user,
    verify_password,
)
from backend.rate_limit import enforce_rate_limit, get_client_ip, is_trusted_proxy
from backend.database import (
    _UNSET,
    admin_update_user,
    create_promo_code,
    create_session,
    create_user,
    delete_promo_code,
    delete_session,
    get_admin_logs,
    get_admin_summary,
    get_global_limits,
    get_user_by_id,
    get_user_by_username,
    get_user_with_stats,
    has_any_users,
    list_promo_codes,
    list_security_events,
    list_user_sessions,
    list_users_with_stats,
    log_admin_action,
    parse_user_agent_device,
    record_security_event,
    redeem_promo_code,
    reset_user_daily_quota,
    revoke_other_user_sessions,
    revoke_user_session,
    touch_user_activity,
    update_global_limits,
    update_user_password_hash,
    update_user_role,
)
from backend.ollama_client import check_ollama_status
from config import (
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    PRO_MODEL_ID,
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    VISION_OLLAMA_MODEL,
    get_ollama_model_name,
)

router = APIRouter(prefix="/api", tags=["auth"])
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

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-а-яА-ЯёЁ]{3,32}$")
MIN_PASSWORD_LENGTH = config.MIN_PASSWORD_LENGTH
MAX_PASSWORD_LENGTH = config.MAX_PASSWORD_LENGTH
AUTH_RATE_LIMIT_MAX_ATTEMPTS = 10
AUTH_RATE_LIMIT_WINDOW_SECONDS = 60.0
_DUMMY_PASSWORD_HASH = hash_password("ilkor-dummy-timing-guard-password")

_ADMIN_ERROR_MESSAGES: dict[str, str] = {
    "cannot_demote_self": "Нельзя снять права администратора с самого себя.",
    "cannot_block_self": "Нельзя заблокировать собственный аккаунт.",
    "last_admin": "Нельзя снять роль admin или заблокировать единственного администратора.",
    "invalid_role": "Некорректная роль пользователя.",
    "invalid_plan": "Некорректный тариф подписки.",
    "invalid_limit": "Дневной лимит должен быть целым числом от 0 до 100000 или -1 (безлимит).",
    "invalid_days": "Срок продления должен составлять от 1 до 3650 дней.",
    "invalid_date": "Некорректный формат даты (используйте ISO-дату).",
    "invalid_max_uses": "Количество активаций должно быть от 1 до 100000.",
    "invalid_promo_code": "Код промокода должен содержать 3–40 символов (A-Z, 0-9, -, _).",
    "promo_exists": "Промокод с таким кодом уже существует.",
    "promo_not_found": "Промокод не найден.",
    "promo_expired": "Срок действия промокода истёк.",
    "promo_exhausted": "Лимит активаций этого промокода исчерпан.",
    "promo_already_used": "Вы уже активировали этот промокод.",
}


class AuthCredentials(BaseModel):
    """Логин и пароль для регистрации или входа."""

    username: str = ""
    password: str = ""
    confirm_password: str | None = None


class PlanUpdateRequest(BaseModel):
    """Переключение тарифа подписки (прототип)."""

    plan: Literal["free", "pro"]


class RoleUpdateRequest(BaseModel):
    """Изменение роли пользователя в админ-панели."""

    role: Literal["admin", "user"]


class PromoRedeemRequest(BaseModel):
    """Активация промокода пользователем."""

    code: str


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


def _is_ollama_model_installed(installed: set[str], model_id: str) -> bool:
    ollama_model = get_ollama_model_name(model_id)
    return (
        ollama_model in installed
        or f"{ollama_model}:latest" in installed
        or model_id in installed
        or f"{model_id}:latest" in installed
        or any(name.startswith(f"{ollama_model}:") for name in installed)
    )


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
            f"Пароль должен содержать минимум {MIN_PASSWORD_LENGTH} символов.",
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(
            400,
            "password_too_long",
            f"Пароль не должен превышать {MAX_PASSWORD_LENGTH} символов.",
        )
    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        raise auth_http_error(
            400,
            "password_needs_letters_and_digits",
            "Пароль должен содержать хотя бы одну букву и хотя бы одну цифру.",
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
            "Слишком много неудачных попыток. Попробуйте через минуту.",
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
    """Возвращает статус авторизации и наличие пользователей в БД."""
    db_path = request.app.state.db_path
    users_exist = await asyncio.to_thread(has_any_users, db_path)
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
        }
    global_limits = await asyncio.to_thread(get_global_limits, db_path) if user else None
    return {
        "has_users": users_exist,
        "authenticated": user is not None,
        "blocked": False,
        "user": serialize_user(user, global_limits=global_limits) if user else None,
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
        message="Слишком много попыток регистрации. Попробуйте через минуту.",
    )
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise auth_http_error(400, "missing_fields", "Введите логин и пароль.")
    if not _USERNAME_PATTERN.match(username):
        raise auth_http_error(
            400,
            "invalid_username",
            "Логин должен содержать 3–32 символа (буквы, цифры, _, -, .).",
        )
    validate_password_policy(password)
    if payload.confirm_password is not None and payload.confirm_password != password:
        raise auth_http_error(
            400,
            "passwords_mismatch",
            "Пароли не совпадают.",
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
                "Пользователь с таким логином уже существует.",
            ) from exc
        raise auth_http_error(
            500,
            "server_error",
            "Ошибка сервера при регистрации. Попробуйте позже.",
        ) from exc
    except Exception as exc:
        raise auth_http_error(
            500,
            "server_error",
            "Ошибка сервера при регистрации. Попробуйте позже.",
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
        raise auth_http_error(400, "missing_fields", "Введите логин и пароль.")

    client_ip = get_client_ip(request)
    rate_key = f"{client_ip}:{username.lower()[:64]}"
    # Атомарный учёт попыток ДО asyncio.to_thread: защита от параллельного брутфорса и password spraying
    enforce_rate_limit(
        request,
        "login_attempts",
        rate_key,
        max_requests=AUTH_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Слишком много неудачных попыток. Попробуйте через минуту.",
    )
    enforce_rate_limit(
        request,
        "login_ip_attempts",
        f"ip:{client_ip}",
        max_requests=max(AUTH_RATE_LIMIT_MAX_ATTEMPTS * 4, 20),
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Слишком много попыток входа с вашего IP. Попробуйте через минуту.",
    )

    if len(password) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(401, "invalid_credentials", "Неверный логин или пароль.")

    db_path = request.app.state.db_path
    user_with_hash = await asyncio.to_thread(get_user_by_username, username, db_path)
    if not user_with_hash:
        await asyncio.to_thread(verify_password, password, _DUMMY_PASSWORD_HASH)
        raise auth_http_error(401, "invalid_credentials", "Неверный логин или пароль.")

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
        raise auth_http_error(401, "invalid_credentials", "Неверный логин или пароль.")

    buckets = getattr(request.app.state, "rate_limit_buckets", None)
    if isinstance(buckets, dict) and isinstance(buckets.get("login_attempts"), dict):
        buckets["login_attempts"].pop(rate_key, None)
    if user_with_hash.get("is_blocked"):
        raise auth_http_error(
            403,
            "account_blocked",
            "Ваш аккаунт заблокирован администратором.",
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
        message="Слишком много попыток смены пароля. Попробуйте через минуту.",
    )
    current_pw = payload.current_password or ""
    new_pw = payload.new_password or ""
    if not current_pw or not new_pw:
        raise auth_http_error(400, "missing_fields", "Заполните текущий и новый пароль.")
    if len(current_pw) > MAX_PASSWORD_LENGTH:
        raise auth_http_error(400, "password_too_long", "Пароль слишком длинный.")
    validate_password_policy(new_pw)

    db_path = request.app.state.db_path
    user_with_hash = await asyncio.to_thread(get_user_by_username, user["username"], db_path)
    if not user_with_hash:
        raise auth_http_error(404, "user_not_found", "Пользователь не найден.")

    valid = await asyncio.to_thread(
        verify_password, current_pw, user_with_hash["password_hash"]
    )
    if not valid:
        raise auth_http_error(
            400,
            "invalid_current_password",
            "Текущий пароль указан неверно.",
        )

    if new_pw == current_pw:
        raise auth_http_error(
            400,
            "password_same_as_old",
            "Новый пароль должен отличаться от текущего.",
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
        message="Слишком много запросов на отзыв сессий. Попробуйте через минуту.",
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
        message="Слишком много запросов на отзыв сессий. Попробуйте через минуту.",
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
        raise auth_http_error(404, "session_not_found", "Сессия не найдена.")
    if outcome == "cannot_revoke_current":
        raise auth_http_error(
            400,
            "cannot_revoke_current_session",
            "Нельзя отозвать текущую сессию. Используйте кнопку «Выйти».",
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


@router.post("/subscription/plan")
async def switch_subscription_plan(
    payload: PlanUpdateRequest,
    _user: dict = Depends(get_current_user),
) -> dict:
    """Отключённое самопереключение тарифа: активация Pro доступна по промокоду или через админа."""
    _ = payload
    raise HTTPException(
        status_code=403,
        detail="Бесплатное переключение на тариф Pro отключено. Активируйте промокод или обратитесь к администратору.",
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
        message="Слишком много попыток активации промокода. Попробуйте через минуту.",
    )
    enforce_rate_limit(
        request,
        "promo_ip_attempts",
        f"ip:{client_ip}",
        max_requests=max(AUTH_RATE_LIMIT_MAX_ATTEMPTS * 2, 10),
        window_seconds=AUTH_RATE_LIMIT_WINDOW_SECONDS,
        message="Слишком много попыток активации промокода с вашего IP. Попробуйте через минуту.",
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
            _ADMIN_ERROR_MESSAGES.get(code_err, "Не удалось активировать промокод."),
        ) from exc

    buckets = getattr(request.app.state, "rate_limit_buckets", None)
    if isinstance(buckets, dict) and isinstance(buckets.get("promo_attempts"), dict):
        buckets["promo_attempts"].pop(promo_rate_key, None)

    global_limits = await asyncio.to_thread(get_global_limits, db_path)
    promo = res["promo"]
    days_label = f"на {promo['duration_days']} дн." if promo.get("duration_days") else "бессрочно"
    return {
        "user": serialize_user(res["user"], global_limits=global_limits),
        "promo": promo,
        "message": f"Промокод {promo['code']} активирован: тариф {promo['plan'].upper()} ({days_label}).",
    }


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
                "Файл фидбека ещё не создан или пуст.",
            )
        raw_bytes = await asyncio.to_thread(fb_path.read_bytes)
    except HTTPException:
        raise
    except OSError as exc:
        raise auth_http_error(
            500,
            "feedback_export_failed",
            "Не удалось прочитать файл фидбека.",
        ) from exc

    if not raw_bytes or not raw_bytes.strip():
        raise auth_http_error(
            404,
            "feedback_dataset_empty",
            "Файл фидбека ещё не создан или пуст.",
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


@router.get("/admin/users")
async def admin_list_users(
    request: Request,
    search: str | None = Query(default=None),
    plan: Literal["all", "free", "pro"] = Query(default="all"),
    status_filter: Literal["all", "active_pro", "blocked", "active"] = Query(
        default="all", alias="status"
    ),
    _admin: dict = Depends(require_admin),
) -> dict:
    """Возвращает список пользователей со статистикой, поиском и фильтрацией."""
    db_path = request.app.state.db_path
    users, summary, global_limits = await asyncio.gather(
        asyncio.to_thread(
            list_users_with_stats,
            search=search,
            plan_filter=plan,
            status_filter=status_filter,
            db_path=db_path,
        ),
        asyncio.to_thread(get_admin_summary, db_path),
        asyncio.to_thread(get_global_limits, db_path),
    )
    return {
        "users": [serialize_user(u, global_limits=global_limits, include_stats=True) for u in users],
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
        raise HTTPException(status_code=404, detail="Пользователь не найден.")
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
        raise HTTPException(
            status_code=400,
            detail=_ADMIN_ERROR_MESSAGES.get(err_key, "Некорректная роль."),
        ) from exc

    if updated is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден.")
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
        raise HTTPException(
            status_code=400,
            detail=_ADMIN_ERROR_MESSAGES.get(err_key, "Некорректные параметры пользователя."),
        ) from exc

    if updated is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден.")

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
        raise HTTPException(
            status_code=400,
            detail=_ADMIN_ERROR_MESSAGES.get(err_key, "Некорректный лимит."),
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
        raise HTTPException(
            status_code=400,
            detail=_ADMIN_ERROR_MESSAGES.get(err_key, "Некорректные параметры промокода."),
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
        raise HTTPException(status_code=404, detail="Промокод не найден.")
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
