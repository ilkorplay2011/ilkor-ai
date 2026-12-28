"""Пользователи, роли, права доступа, сессии и админ-статистика."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from config import ACTIVE_MODEL_IDS, SESSION_TTL_DAYS, resolve_model_id
from backend.db.core import (
    _UNSET,
    _connect,
    _for_update_clause,
    _immediate_tx,
    _parse_iso_utc,
    _pg_advisory_xact_lock,
    _utc_now,
    _utc_now_iso,
    hash_session_token,
)

_PG_LOCK_USER_REGISTRATION = 710_001
_PG_LOCK_ADMIN_ROLE = 710_002
from backend.db.quotas import (
    _is_subscription_expired,
    _read_all_users_model_usage,
    _read_global_limits_from_conn,
    _read_user_model_usage,
    _row_to_user,
    _row_to_user_with_usage,
    _sync_all_expired_subscriptions,
    _sync_expired_user_row,
    _usage_date_str,
    compute_quota_info,
)

_UA_IPHONE_RE = re.compile(r"\b(?:iPhone|iPod)\b", re.IGNORECASE)
_UA_IPAD_RE = re.compile(r"\biPad\b", re.IGNORECASE)
_UA_ANDROID_RE = re.compile(r"\bAndroid\b", re.IGNORECASE)
_UA_MOBILE_RE = re.compile(r"\b(?:Mobile|Mobi|Phone)\b", re.IGNORECASE)
_UA_WINDOWS_RE = re.compile(r"\bWindows(?:\s+NT)?\b", re.IGNORECASE)
_UA_MAC_RE = re.compile(r"\b(?:Macintosh|Mac\s+OS\s+X)\b", re.IGNORECASE)
_UA_LINUX_RE = re.compile(r"\b(?:Linux|X11|Ubuntu|Fedora|Debian)\b", re.IGNORECASE)
_UA_CROS_RE = re.compile(r"\bCrOS\b", re.IGNORECASE)

_UA_BROWSER_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bYaBrowser/", re.IGNORECASE), "Яндекс Браузер"),
    (re.compile(r"\b(?:EdgA|EdgiOS|Edg|Edge)/", re.IGNORECASE), "Edge"),
    (re.compile(r"\b(?:OPR|Opera)/", re.IGNORECASE), "Opera"),
    (re.compile(r"\bSamsungBrowser/", re.IGNORECASE), "Samsung Internet"),
    (re.compile(r"\b(?:Firefox|FxiOS)/", re.IGNORECASE), "Firefox"),
    (re.compile(r"\b(?:Chrome|CriOS)/", re.IGNORECASE), "Chrome"),
    (re.compile(r"\bSafari/", re.IGNORECASE), "Safari"),
    (re.compile(r"\bcurl/", re.IGNORECASE), "curl"),
)


def parse_user_agent_device(user_agent: str | None) -> str | None:
    """Преобразует User-Agent в компактную строку «Тип устройства · ОС · Браузер»."""
    ua = (user_agent or "").strip()
    if not ua or ua.lower() == "testclient":
        return None

    if _UA_IPHONE_RE.search(ua):
        device_type, os_name = "iPhone", "iOS"
    elif _UA_IPAD_RE.search(ua):
        device_type, os_name = "iPad", "iPadOS"
    elif _UA_ANDROID_RE.search(ua):
        device_type = "Смартфон" if _UA_MOBILE_RE.search(ua) else "Планшет"
        os_name = "Android"
    elif _UA_WINDOWS_RE.search(ua):
        device_type, os_name = "ПК", "Windows"
    elif _UA_MAC_RE.search(ua):
        device_type, os_name = "ПК", "macOS"
    elif _UA_CROS_RE.search(ua):
        device_type, os_name = "ПК", "ChromeOS"
    elif _UA_LINUX_RE.search(ua):
        device_type, os_name = "ПК", "Linux"
    else:
        device_type = "Смартфон" if _UA_MOBILE_RE.search(ua) else "Устройство"
        os_name = "Неизв. ОС"

    browser_name = "Браузер" if "mozilla/" in ua.lower() else "HTTP-клиент"
    for pattern, label in _UA_BROWSER_RULES:
        if pattern.search(ua):
            browser_name = label
            break

    return f"{device_type} · {os_name} · {browser_name}"[:120]


def has_any_users(db_path: Path | None = None) -> bool:
    """Проверяет, зарегистрирован ли хотя бы один пользователь."""
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT 1 FROM users LIMIT 1;").fetchone()
        return row is not None
    finally:
        conn.close()


def create_user(
    username: str,
    password_hash: str,
    db_path: Path | None = None,
    *,
    last_device: str | None = None,
) -> dict:
    """Создаёт пользователя. Первый зарегистрированный пользователь получает роль admin."""
    clean_name = username.strip()
    lower_name = clean_name.lower()
    now = _utc_now_iso()
    clean_device = (last_device or "").strip()[:120] or None

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        _pg_advisory_xact_lock(conn, _PG_LOCK_USER_REGISTRATION)
        existing = conn.execute(
            "SELECT 1 FROM users WHERE username_lower = ?;",
            (lower_name,),
        ).fetchone()
        if existing is not None:
            conn.rollback()
            raise ValueError("username_taken")

        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()
        is_first = int(count_row["cnt"]) == 0
        role = "admin" if is_first else "user"

        try:
            cursor = conn.execute(
                """
                INSERT INTO users (
                    username, username_lower, password_hash, role, plan, daily_count,
                    created_at, last_active_at, last_device
                )
                VALUES (?, ?, ?, ?, 'free', 0, ?, ?, ?);
                """,
                (clean_name, lower_name, password_hash, role, now, now, clean_device),
            )
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError("username_taken") from exc
        user_id = int(cursor.lastrowid)

        # Первый админ забирает старые чаты без владельца (после миграции с Этапа 1)
        if is_first:
            conn.execute(
                "UPDATE chats SET user_id = ? WHERE user_id IS NULL;",
                (user_id,),
            )

        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
        return _row_to_user_with_usage(conn, row)
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def touch_user_activity(
    user_id: int,
    db_path: Path | None = None,
    *,
    last_device: str | None = None,
) -> None:
    """Обновляет метку последней активности и устройство пользователя (если изменилось)."""
    now = _utc_now_iso()
    clean_device = (last_device or "").strip()[:120] or None
    conn = _connect(db_path)
    try:
        with conn:
            if clean_device:
                conn.execute(
                    """
                    UPDATE users
                    SET last_active_at = ?,
                        last_device = CASE WHEN COALESCE(last_device, '') != ? THEN ? ELSE last_device END
                    WHERE id = ?;
                    """,
                    (now, clean_device, clean_device, user_id),
                )
            else:
                conn.execute(
                    "UPDATE users SET last_active_at = ? WHERE id = ?;",
                    (now, user_id),
                )
    finally:
        conn.close()


def update_user_last_device_if_changed(
    user_id: int,
    current_device: str | None,
    new_device: str | None,
    db_path: Path | None = None,
) -> str | None:
    """Обновляет last_device в БД, только если распознанное устройство изменилось."""
    clean_new = (new_device or "").strip()[:120] or None
    if not clean_new or clean_new == current_device:
        return current_device
    conn = _connect(db_path)
    try:
        with conn:
            conn.execute(
                "UPDATE users SET last_device = ? WHERE id = ?;",
                (clean_new, user_id),
            )
    finally:
        conn.close()
    return clean_new


def get_user_by_username(username: str, db_path: Path | None = None) -> dict | None:
    """Находит пользователя по логину без учёта регистра с автопроверкой подписки."""
    lower_name = (username or "").strip().lower()
    if not lower_name:
        return None
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE username_lower = ?;",
            (lower_name,),
        ).fetchone()
        if row is None:
            return None
        row = _sync_expired_user_row(conn, row)
        return _row_to_user_with_usage(conn, row, include_hash=True)
    finally:
        conn.close()


def get_user_by_id(user_id: int, db_path: Path | None = None) -> dict | None:
    """Находит пользователя по ID с автопроверкой срока подписки."""
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
        if row is None:
            return None
        row = _sync_expired_user_row(conn, row)
        return _row_to_user_with_usage(conn, row)
    finally:
        conn.close()


def list_users(db_path: Path | None = None) -> list[dict]:
    """Возвращает список всех пользователей для админ-панели."""
    conn = _connect(db_path)
    try:
        _sync_all_expired_subscriptions(conn)
        today_str = _usage_date_str()
        usage_by_user = _read_all_users_model_usage(conn, today_str)
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC;").fetchall()
        return [
            _row_to_user(
                row,
                model_usage_today=usage_by_user.get(int(row["id"]), {m: 0 for m in ACTIVE_MODEL_IDS}),
                usage_date=today_str,
            )
            for row in rows
        ]
    finally:
        conn.close()


def update_user_role(
    user_id: int,
    new_role: str,
    db_path: Path | None = None,
    *,
    actor_user_id: int | None = None,
) -> dict | None:
    """Меняет роль пользователя (user / admin) с защитой от снятия прав с себя или единственного admin."""
    if new_role not in ("admin", "user"):
        raise ValueError("invalid_role")
    if actor_user_id is not None and user_id == actor_user_id and new_role != "admin":
        raise ValueError("cannot_demote_self")

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        _pg_advisory_xact_lock(conn, _PG_LOCK_ADMIN_ROLE)
        target = conn.execute(
            f"SELECT * FROM users WHERE id = ?{_for_update_clause(conn)};",
            (user_id,),
        ).fetchone()
        if target is None:
            conn.rollback()
            return None

        if target["role"] == "admin" and new_role != "admin":
            admins_count = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin';"
                ).fetchone()["cnt"]
            )
            if admins_count <= 1:
                conn.rollback()
                raise ValueError("last_admin")

        conn.execute(
            "UPDATE users SET role = ? WHERE id = ?;",
            (new_role, user_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
        return _row_to_user_with_usage(conn, updated)
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


_SESSION_LAST_SEEN_THROTTLE_SECONDS = 300  # Не чаще 1 раза в 5 минут


def _derive_public_session_id(token_hash: str) -> str:
    """Формирует публичный непрозрачный ID сессии (без утечки сырого токена или его SHA-256 хэша)."""
    return hashlib.sha256(f"sid:{token_hash}".encode("utf-8")).hexdigest()[:20]


def create_session(
    user_id: int,
    db_path: Path | None = None,
    *,
    user_agent: str | None = None,
    device_label: str | None = None,
    ip_address: str | None = None,
) -> dict:
    """Создаёт токен сессии (в БД сохраняется только SHA-256 хэш и метаданные устройства) и очищает просроченные."""
    token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(token)
    session_id = _derive_public_session_id(token_hash)
    now = _utc_now()
    now_iso = now.isoformat()
    expires = now + timedelta(days=SESSION_TTL_DAYS)
    expires_iso = expires.isoformat()
    clean_ua = (user_agent or "").strip()[:300] or None
    clean_device = (device_label or "").strip()[:120] or (
        parse_user_agent_device(clean_ua) if clean_ua else None
    )
    clean_ip = (ip_address or "").strip()[:64] or None
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute("DELETE FROM sessions WHERE expires_at <= ?;", (now_iso,))
            conn.execute(
                """
                INSERT INTO sessions (
                    token, user_id, session_id, user_agent, device_label, ip_address,
                    last_seen_at, created_at, expires_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    token_hash,
                    user_id,
                    session_id,
                    clean_ua,
                    clean_device,
                    clean_ip,
                    now_iso,
                    now_iso,
                    expires_iso,
                ),
            )
    finally:
        conn.close()
    return {
        "id": session_id,
        "token": token,
        "user_id": user_id,
        "device_label": clean_device,
        "ip_address": clean_ip,
        "created_at": now_iso,
        "last_seen_at": now_iso,
        "expires_at": expires_iso,
    }


def get_user_by_session_token(
    token: str,
    db_path: Path | None = None,
    *,
    user_agent: str | None = None,
    device_label: str | None = None,
    ip_address: str | None = None,
) -> dict | None:
    """Возвращает пользователя по действующему токену сессии (SHA-256) и лениво обновляет last_seen_at (раз в 5 мин)."""
    if not token:
        return None
    token_hash = hash_session_token(token)
    now = _utc_now()
    now_iso = now.isoformat()
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT u.*,
                   s.expires_at AS session_expires_at,
                   s.session_id AS session_public_id,
                   s.last_seen_at AS session_last_seen_at,
                   s.user_agent AS session_user_agent,
                   s.device_label AS session_device_label,
                   s.ip_address AS session_ip_address
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?;
            """,
            (token_hash,),
        ).fetchone()
        if row is None:
            return None

        expires_dt = _parse_iso_utc(row["session_expires_at"])
        if expires_dt is None or expires_dt <= now:
            with _immediate_tx(conn):
                conn.execute("DELETE FROM sessions WHERE token = ?;", (token_hash,))
            return None

        last_seen_dt = _parse_iso_utc(row["session_last_seen_at"])
        needs_touch = (
            last_seen_dt is None
            or (now - last_seen_dt).total_seconds() >= _SESSION_LAST_SEEN_THROTTLE_SECONDS
            or not row["session_public_id"]
        )
        if needs_touch:
            pub_id = row["session_public_id"] or _derive_public_session_id(token_hash)
            clean_ua = (user_agent or "").strip()[:300] or row["session_user_agent"]
            clean_dev = (
                (device_label or "").strip()[:120]
                or row["session_device_label"]
                or (parse_user_agent_device(clean_ua) if clean_ua else None)
            )
            clean_ip = (ip_address or "").strip()[:64] or row["session_ip_address"]
            try:
                with conn:
                    conn.execute(
                        """
                        UPDATE sessions
                        SET session_id = ?, user_agent = ?, device_label = ?, ip_address = ?, last_seen_at = ?
                        WHERE token = ?;
                        """,
                        (pub_id, clean_ua, clean_dev, clean_ip, now_iso, token_hash),
                    )
            except Exception:
                pass

        user_row = _sync_expired_user_row(conn, row)
        return _row_to_user_with_usage(conn, user_row)
    finally:
        conn.close()


def delete_session(token: str, db_path: Path | None = None) -> int:
    """Удаляет сессию по SHA-256 хэшу токена (и на случай legacy-строк — по сырому токену)."""
    clean_token = str(token or "").strip()
    if not clean_token:
        return 0
    token_hash = hash_session_token(clean_token)
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            cur = conn.execute(
                "DELETE FROM sessions WHERE token = ? OR token = ?;",
                (token_hash, clean_token),
            )
            return max(0, int(cur.rowcount))
    finally:
        conn.close()


def list_user_sessions(
    user_id: int,
    current_token: str | None = None,
    db_path: Path | None = None,
) -> list[dict]:
    """Возвращает активные (не истёкшие) сессии пользователя без токенов/хэшей, помечая is_current."""
    now = _utc_now()
    now_iso = now.isoformat()
    current_hash = hash_session_token(current_token) if current_token else ""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?;",
                (int(user_id), now_iso),
            )
        rows = conn.execute(
            """
            SELECT token, session_id, device_label, ip_address, created_at, last_seen_at, expires_at
            FROM sessions
            WHERE user_id = ? AND expires_at > ?
            ORDER BY COALESCE(last_seen_at, created_at) DESC, created_at DESC;
            """,
            (int(user_id), now_iso),
        ).fetchall()

        sessions: list[dict] = []
        expired_hashes: list[str] = []
        for r in rows:
            tok_hash = str(r["token"] or "")
            exp_dt = _parse_iso_utc(r["expires_at"])
            if exp_dt is None or exp_dt <= now:
                if tok_hash:
                    expired_hashes.append(tok_hash)
                continue
            pub_id = str(r["session_id"] or "") or _derive_public_session_id(tok_hash)
            if not r["session_id"] and tok_hash:
                try:
                    with conn:
                        conn.execute(
                            "UPDATE sessions SET session_id = ? WHERE token = ?;",
                            (pub_id, tok_hash),
                        )
                except Exception:
                    pass
            sessions.append(
                {
                    "id": pub_id,
                    "device_label": r["device_label"] or None,
                    "ip_address": r["ip_address"] or None,
                    "created_at": str(r["created_at"]),
                    "last_seen_at": str(r["last_seen_at"] or r["created_at"]),
                    "is_current": bool(current_hash and tok_hash == current_hash),
                }
            )
        if expired_hashes:
            try:
                with _immediate_tx(conn):
                    for eh in expired_hashes:
                        conn.execute("DELETE FROM sessions WHERE token = ?;", (eh,))
            except Exception:
                pass
        sessions.sort(key=lambda s: (not s["is_current"],), reverse=False)
        return sessions
    finally:
        conn.close()


def revoke_user_session(
    user_id: int,
    session_id: str,
    current_token: str | None = None,
    db_path: Path | None = None,
) -> str:
    """Отзывает конкретную сессию владельца. Возвращает 'revoked' | 'cannot_revoke_current' | 'not_found'."""
    clean_sid = str(session_id or "").strip()
    if not clean_sid:
        return "not_found"
    current_hash = hash_session_token(current_token) if current_token else ""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT token, session_id FROM sessions WHERE user_id = ?;",
            (int(user_id),),
        ).fetchall()
        target_hash: str | None = None
        for r in rows:
            tok_hash = str(r["token"] or "")
            pub_id = str(r["session_id"] or "") or _derive_public_session_id(tok_hash)
            if pub_id == clean_sid:
                target_hash = tok_hash
                break
        if target_hash is None:
            return "not_found"
        if current_hash and target_hash == current_hash:
            return "cannot_revoke_current"
        with conn:
            cur = conn.execute(
                "DELETE FROM sessions WHERE token = ? AND user_id = ?;",
                (target_hash, int(user_id)),
            )
            return "revoked" if cur.rowcount > 0 else "not_found"
    finally:
        conn.close()


def revoke_other_user_sessions(
    user_id: int,
    current_token: str | None = None,
    *,
    keep_current: bool = True,
    db_path: Path | None = None,
) -> int:
    """Отзывает все сессии пользователя (кроме текущей при keep_current=True) и возвращает число удалённых."""
    current_hash = hash_session_token(current_token) if current_token else ""
    conn = _connect(db_path)
    try:
        with conn:
            if keep_current and current_hash:
                cur = conn.execute(
                    "DELETE FROM sessions WHERE user_id = ? AND token != ?;",
                    (int(user_id), current_hash),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM sessions WHERE user_id = ?;",
                    (int(user_id),),
                )
            return max(0, int(cur.rowcount))
    finally:
        conn.close()


def update_user_password_hash(
    user_id: int,
    new_password_hash: str,
    db_path: Path | None = None,
) -> bool:
    """Обновляет PBKDF2-хэш пароля пользователя."""
    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?;",
                (new_password_hash, int(user_id)),
            )
            return cur.rowcount > 0
    finally:
        conn.close()


def record_security_event(
    user_id: int,
    event_type: str,
    *,
    device_label: str | None = None,
    ip_address: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Записывает событие безопасности в таблицу security_events."""
    now_iso = _utc_now_iso()
    clean_type = str(event_type or "").strip()[:64]
    clean_dev = (device_label or "").strip()[:120] or None
    clean_ip = (ip_address or "").strip()[:64] or None
    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO security_events (user_id, event_type, device_label, ip_address, created_at)
                VALUES (?, ?, ?, ?, ?);
                """,
                (int(user_id), clean_type, clean_dev, clean_ip, now_iso),
            )
            ev_id = int(cur.lastrowid or 0)
        return {
            "id": ev_id,
            "user_id": int(user_id),
            "event_type": clean_type,
            "device_label": clean_dev,
            "ip_address": clean_ip,
            "created_at": now_iso,
        }
    finally:
        conn.close()


def list_security_events(
    user_id: int,
    limit: int = 20,
    db_path: Path | None = None,
) -> list[dict]:
    """Возвращает последние N событий безопасности пользователя."""
    safe_limit = max(1, min(100, int(limit)))
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, event_type, device_label, ip_address, created_at
            FROM security_events
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?;
            """,
            (int(user_id), safe_limit),
        ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "event_type": str(r["event_type"]),
                "device_label": r["device_label"] or None,
                "ip_address": r["ip_address"] or None,
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]
    finally:
        conn.close()


def _read_user_field(user: dict | sqlite3.Row, key: str, default=None):
    if isinstance(user, sqlite3.Row):
        return user[key] if key in user.keys() else default
    return user.get(key, default)


def user_has_pro_access(
    user: dict | sqlite3.Row | None,
    now_utc: datetime | None = None,
) -> bool:
    """Проверяет, есть ли у пользователя доступ к Ilkor AI Pro с учётом блокировки, срока подписки и прав."""
    if not user:
        return False
    if bool(_read_user_field(user, "is_blocked", False)):
        return False

    allow_pro = _read_user_field(user, "allow_pro", None)
    if allow_pro is not None:
        return bool(allow_pro)

    role = str(_read_user_field(user, "role", "user") or "user").strip().lower()
    raw_plan = str(_read_user_field(user, "plan", "free") or "free").strip().lower()
    exp_at = _read_user_field(user, "subscription_expires_at", None)
    effective_plan = "free" if _is_subscription_expired(raw_plan, exp_at, now_utc=now_utc) else raw_plan
    return role == "admin" or effective_plan == "pro"


def user_can_use_web_search(user: dict | sqlite3.Row | None) -> bool:
    """Проверяет, разрешён ли пользователю веб-поиск."""
    if not user or bool(_read_user_field(user, "is_blocked", False)):
        return False
    val = _read_user_field(user, "allow_web_search", True)
    return True if val is None else bool(val)


def user_can_upload_files(user: dict | sqlite3.Row | None) -> bool:
    """Проверяет, разрешена ли пользователю загрузка файлов."""
    if not user or bool(_read_user_field(user, "is_blocked", False)):
        return False
    val = _read_user_field(user, "allow_file_upload", True)
    return True if val is None else bool(val)


# ==============================================================================
# АДМИН-УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ, СТАТИСТИКА И ПРОМОКОДЫ
# ==============================================================================
def _attach_user_stats(
    row: sqlite3.Row,
    now_utc: datetime,
    global_limits: dict,
    model_usage: dict[str, int] | None = None,
) -> dict:
    today_str = _usage_date_str(now_utc)
    usage = model_usage if model_usage is not None else {m: 0 for m in ACTIVE_MODEL_IDS}
    user = _row_to_user(row, model_usage_today=usage, usage_date=today_str)
    keys = set(row.keys())
    chats_count = int(row["chats_count"] or 0) if "chats_count" in keys else 0
    total_messages_raw = int(row["total_messages"] or 0) if "total_messages" in keys else 0
    last_chat_at = row["last_chat_at"] if "last_chat_at" in keys else None
    quota = compute_quota_info(user, now_utc=now_utc, global_limits=global_limits, model_usage=usage)
    user["stats"] = {
        "chats_count": chats_count,
        "messages_today": int(quota["used"]),
        "total_messages": max(total_messages_raw, int(quota["used"])),
        "last_active_at": user.get("last_active_at") or last_chat_at or user.get("created_at"),
    }
    return user


def _build_user_stats_query(single_user_id: int | None = None) -> tuple[str, tuple]:
    where_clause = "WHERE u.id = ?" if single_user_id is not None else ""
    params: tuple = (single_user_id,) if single_user_id is not None else ()
    sql = f"""
        SELECT
            u.*,
            COALESCE(cs.chats_count, 0) AS chats_count,
            COALESCE(ms.total_messages, 0) AS total_messages,
            cs.last_chat_at AS last_chat_at
        FROM users u
        LEFT JOIN (
            SELECT user_id, COUNT(*) AS chats_count, MAX(updated_at) AS last_chat_at
            FROM chats
            GROUP BY user_id
        ) cs ON cs.user_id = u.id
        LEFT JOIN (
            SELECT c.user_id, COUNT(m.id) AS total_messages
            FROM messages m
            JOIN chats c ON c.id = m.chat_id
            WHERE m.role = 'user'
            GROUP BY c.user_id
        ) ms ON ms.user_id = u.id
        {where_clause}
        ORDER BY u.id ASC;
    """
    return sql, params


def list_users_with_stats(
    *,
    search: str | None = None,
    plan_filter: str = "all",
    status_filter: str = "all",
    role_filter: str = "all",
    sort: str = "id_asc",
    limit: int | None = None,
    offset: int = 0,
    return_total: bool = False,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> list[dict] | tuple[list[dict], int]:
    """Возвращает пользователей с агрегированной статистикой, поиском, фильтрами, сортировкой и пагинацией."""
    now = now_utc or _utc_now()
    search_q = (search or "").strip().lower()
    p_filter = (plan_filter or "all").strip().lower()
    s_filter = (status_filter or "all").strip().lower()
    r_filter = (role_filter or "all").strip().lower()
    sort_key = (sort or "id_asc").strip().lower()

    conn = _connect(db_path)
    try:
        _sync_all_expired_subscriptions(conn, now_utc=now)
        today_str = _usage_date_str(now)
        global_limits = _read_global_limits_from_conn(conn)
        usage_by_user = _read_all_users_model_usage(conn, today_str)
        sql, params = _build_user_stats_query()
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    results: list[dict] = []
    for row in rows:
        uid = int(row["id"])
        user = _attach_user_stats(row, now, global_limits, usage_by_user.get(uid))
        if search_q:
            uname = str(user.get("username") or "").lower()
            email = str(user.get("email") or "").lower()
            if search_q not in uname and search_q not in email:
                continue
        if p_filter in ("free", "pro") and user.get("plan") != p_filter:
            continue
        if r_filter in ("admin", "user") and user.get("role") != r_filter:
            continue
        if s_filter == "active_pro":
            if user.get("plan") != "pro" or user.get("is_blocked"):
                continue
        elif s_filter == "blocked":
            if not user.get("is_blocked"):
                continue
        elif s_filter == "active":
            if user.get("is_blocked"):
                continue
        results.append(user)

    if sort_key == "created_desc":
        results.sort(key=lambda u: (str(u.get("created_at") or ""), int(u.get("id") or 0)), reverse=True)
    elif sort_key == "active_desc":
        results.sort(
            key=lambda u: (
                str((u.get("stats") or {}).get("last_active_at") or u.get("created_at") or ""),
                int(u.get("id") or 0),
            ),
            reverse=True,
        )
    elif sort_key == "usage_desc":
        results.sort(
            key=lambda u: (
                int((u.get("stats") or {}).get("messages_today") or 0),
                int((u.get("stats") or {}).get("total_messages") or 0),
                -int(u.get("id") or 0),
            ),
            reverse=True,
        )
    elif sort_key == "username_asc":
        results.sort(key=lambda u: (str(u.get("username") or "").lower(), int(u.get("id") or 0)))

    total = len(results)
    safe_offset = max(0, int(offset or 0))
    if limit is not None:
        safe_limit = max(1, min(200, int(limit)))
        page = results[safe_offset : safe_offset + safe_limit]
    elif safe_offset > 0:
        page = results[safe_offset:]
    else:
        page = results

    if return_total:
        return page, total
    return page


def get_user_with_stats(
    user_id: int,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict | None:
    """Возвращает подробную карточку пользователя со статистикой."""
    now = now_utc or _utc_now()
    conn = _connect(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
        if row is None:
            return None
        _sync_expired_user_row(conn, row, now_utc=now)
        global_limits = _read_global_limits_from_conn(conn)
        usage_map = _read_user_model_usage(conn, user_id, _usage_date_str(now))
        sql, params = _build_user_stats_query(single_user_id=user_id)
        enriched_row = conn.execute(sql, params).fetchone()
        return _attach_user_stats(enriched_row, now, global_limits, usage_map) if enriched_row else None
    finally:
        conn.close()


def admin_update_user(
    user_id: int,
    *,
    plan=_UNSET,
    subscription_expires_at=_UNSET,
    extend_days: int | None = None,
    permanent: bool = False,
    reset_to_free: bool = False,
    role=_UNSET,
    custom_daily_limit=_UNSET,
    custom_model_limits=_UNSET,
    allow_pro=_UNSET,
    allow_web_search=_UNSET,
    allow_file_upload=_UNSET,
    is_blocked=_UNSET,
    email=_UNSET,
    actor_user_id: int | None = None,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict | None:
    """Обновляет подписку, срок, квоты, права, роль и блокировку пользователя."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()

    if role is not _UNSET and role not in ("admin", "user"):
        raise ValueError("invalid_role")
    if plan is not _UNSET and plan not in ("free", "pro"):
        raise ValueError("invalid_plan")
    if extend_days is not None:
        if int(extend_days) < 1 or int(extend_days) > 3650:
            raise ValueError("invalid_days")
    if custom_daily_limit is not _UNSET and custom_daily_limit is not None:
        val = int(custom_daily_limit)
        if val < -1 or val == 0 or val > 100_000:
            raise ValueError("invalid_limit")

    validated_custom_models: dict[str, int] | None = None
    if custom_model_limits is not _UNSET:
        if custom_model_limits is None:
            validated_custom_models = {}
        else:
            if not isinstance(custom_model_limits, dict):
                raise ValueError("invalid_limit")
            validated_custom_models = {}
            for raw_k, raw_v in custom_model_limits.items():
                if raw_v is None or str(raw_v).strip() == "":
                    continue
                mid = resolve_model_id(str(raw_k))
                if mid not in ACTIVE_MODEL_IDS:
                    continue
                try:
                    val = int(raw_v)
                except (TypeError, ValueError) as exc:
                    raise ValueError("invalid_limit") from exc
                if val < -1 or val > 100_000:
                    raise ValueError("invalid_limit")
                validated_custom_models[mid] = val

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        if role is not _UNSET or is_blocked is not _UNSET:
            _pg_advisory_xact_lock(conn, _PG_LOCK_ADMIN_ROLE)
        target = conn.execute(
            f"SELECT * FROM users WHERE id = ?{_for_update_clause(conn)};",
            (user_id,),
        ).fetchone()
        if target is None:
            conn.rollback()
            return None

        target = _sync_expired_user_row(conn, target, now_utc=now)
        current = _row_to_user(target)

        if actor_user_id is not None and user_id == actor_user_id:
            if role is not _UNSET and role != "admin":
                conn.rollback()
                raise ValueError("cannot_demote_self")
            if is_blocked is True:
                conn.rollback()
                raise ValueError("cannot_block_self")

        next_role = current["role"] if role is _UNSET else role
        next_blocked = current["is_blocked"] if is_blocked is _UNSET else bool(is_blocked)

        if current["role"] == "admin" and (next_role != "admin" or next_blocked):
            active_admins = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM users WHERE role = 'admin' AND COALESCE(is_blocked, 0) = 0;"
                ).fetchone()["cnt"]
            )
            if active_admins <= 1 and not current["is_blocked"]:
                conn.rollback()
                raise ValueError("last_admin")

        next_plan = current["plan"]
        next_exp = current["subscription_expires_at"]
        plan_changed = False

        if reset_to_free:
            next_plan = "free"
            next_exp = None
            plan_changed = True
        elif permanent:
            next_plan = "pro"
            next_exp = None
            plan_changed = True
        elif extend_days is not None:
            days = int(extend_days)
            cur_exp_dt = _parse_iso_utc(current["subscription_expires_at"])
            base_dt = cur_exp_dt if (current["plan"] == "pro" and cur_exp_dt and cur_exp_dt > now) else now
            next_plan = "pro"
            next_exp = (base_dt + timedelta(days=days)).isoformat()
            plan_changed = True
        else:
            if plan is not _UNSET:
                next_plan = plan
                plan_changed = True
                if next_plan == "free":
                    next_exp = None
            if subscription_expires_at is not _UNSET:
                if subscription_expires_at is None or str(subscription_expires_at).strip() == "":
                    next_exp = None
                else:
                    parsed_exp = _parse_iso_utc(str(subscription_expires_at))
                    if parsed_exp is None:
                        conn.rollback()
                        raise ValueError("invalid_date")
                    if parsed_exp <= now:
                        next_plan = "free"
                        next_exp = None
                    else:
                        next_plan = "pro"
                        next_exp = parsed_exp.isoformat()
                plan_changed = True

        next_custom_limit = (
            current["custom_daily_limit"]
            if custom_daily_limit is _UNSET
            else (int(custom_daily_limit) if custom_daily_limit is not None else None)
        )
        next_custom_models_dict = (
            current.get("custom_model_limits") or {}
            if validated_custom_models is None
            else validated_custom_models
        )
        next_custom_models_json = (
            json.dumps(next_custom_models_dict, ensure_ascii=False)
            if next_custom_models_dict
            else None
        )

        if allow_pro is _UNSET:
            next_allow_pro_db = None if current["allow_pro"] is None else (1 if current["allow_pro"] else 0)
        elif allow_pro is None:
            next_allow_pro_db = None
        elif allow_pro is False:
            next_allow_pro_db = 0
        else:
            natural_pro = next_role == "admin" or next_plan == "pro"
            next_allow_pro_db = None if natural_pro else 1

        next_allow_web = current["allow_web_search"] if allow_web_search is _UNSET else bool(allow_web_search)
        next_allow_files = current["allow_file_upload"] if allow_file_upload is _UNSET else bool(allow_file_upload)

        if email is _UNSET:
            next_email = current["email"]
        elif email is None or str(email).strip() == "":
            next_email = None
        else:
            next_email = str(email).strip()[:120]

        next_plan_updated = now_iso if plan_changed else current["plan_updated_at"]

        conn.execute(
            """
            UPDATE users
            SET role = ?,
                plan = ?,
                subscription_expires_at = ?,
                plan_updated_at = ?,
                custom_daily_limit = ?,
                custom_model_limits_json = ?,
                allow_pro = ?,
                allow_web_search = ?,
                allow_file_upload = ?,
                is_blocked = ?,
                email = ?
            WHERE id = ?;
            """,
            (
                next_role,
                next_plan,
                next_exp,
                next_plan_updated,
                next_custom_limit,
                next_custom_models_json,
                next_allow_pro_db,
                1 if next_allow_web else 0,
                1 if next_allow_files else 0,
                1 if next_blocked else 0,
                next_email,
                user_id,
            ),
        )
        conn.commit()
        global_limits = _read_global_limits_from_conn(conn)
        usage_map = _read_user_model_usage(conn, user_id, _usage_date_str(now))
        sql, params = _build_user_stats_query(single_user_id=user_id)
        enriched = conn.execute(sql, params).fetchone()
        return _attach_user_stats(enriched, now, global_limits, usage_map) if enriched else None
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def reset_user_daily_quota(
    user_id: int,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict | None:
    """Мгновенно сбрасывает суточные счётчики запросов пользователя по всем моделям."""
    now = now_utc or _utc_now()
    today_str = _usage_date_str(now)
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            cursor = conn.execute(
                "UPDATE users SET daily_count = 0, quota_reset_at = NULL WHERE id = ?;",
                (user_id,),
            )
            if cursor.rowcount == 0:
                return None
            conn.execute(
                "DELETE FROM user_model_daily_usage WHERE user_id = ? AND usage_date = ?;",
                (user_id, today_str),
            )
        global_limits = _read_global_limits_from_conn(conn)
        usage_map = _read_user_model_usage(conn, user_id, today_str)
        sql, params = _build_user_stats_query(single_user_id=user_id)
        enriched = conn.execute(sql, params).fetchone()
        return _attach_user_stats(enriched, now, global_limits, usage_map) if enriched else None
    finally:
        conn.close()


def get_admin_summary(
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict:
    """Возвращает сводную статистику по пользователям, подпискам и сообщениям за сегодня."""
    now = now_utc or _utc_now()
    today_str = _usage_date_str(now)
    conn = _connect(db_path)
    try:
        _sync_all_expired_subscriptions(conn, now_utc=now)
        users_rows = conn.execute("SELECT plan, is_blocked FROM users;").fetchall()
        usage_row = conn.execute(
            "SELECT COALESCE(SUM(request_count), 0) AS cnt FROM user_model_daily_usage WHERE usage_date = ?;",
            (today_str,),
        ).fetchone()
        promo_rows = conn.execute(
            "SELECT max_uses, used_count, expires_at FROM promo_codes;"
        ).fetchall()
    finally:
        conn.close()

    total_users = len(users_rows)
    active_subscriptions = 0
    blocked_users = 0
    messages_today = int(usage_row["cnt"] or 0) if usage_row is not None else 0

    for row in users_rows:
        blocked = bool(row["is_blocked"] or 0)
        if blocked:
            blocked_users += 1
        elif row["plan"] == "pro":
            active_subscriptions += 1

    active_promos = 0
    for prow in promo_rows:
        exp_dt = _parse_iso_utc(prow["expires_at"])
        not_expired = exp_dt is None or exp_dt > now
        not_exhausted = int(prow["used_count"] or 0) < int(prow["max_uses"] or 0)
        if not_expired and not_exhausted:
            active_promos += 1

    return {
        "total_users": total_users,
        "active_subscriptions": active_subscriptions,
        "blocked_users": blocked_users,
        "messages_today": messages_today,
        "active_promos": active_promos,
    }
