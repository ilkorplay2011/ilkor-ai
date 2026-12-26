"""Тарифы, суточные лимиты по моделям, учёт квот и промокоды."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import (
    ACTIVE_MODEL_IDS,
    DEFAULT_MODEL_DAILY_LIMITS,
    FLASH_MODEL_ID,
    MODELS,
    PRO_MODEL_ID,
    QUOTA_WINDOW_HOURS,
    TIER_DAILY_LIMITS,
    resolve_model_id,
)
from backend.db.core import (
    _UNSET,
    _connect,
    _for_update_clause,
    _immediate_tx,
    _parse_iso_utc,
    _utc_now,
    _utc_now_iso,
)

_PROMO_CODE_PATTERN = re.compile(r"^[A-Z0-9_-]{3,40}$")
_PROMO_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _is_subscription_expired(
    plan: str | None,
    expires_at: str | None,
    now_utc: datetime | None = None,
) -> bool:
    """Возвращает True, если у платной подписки истёк срок действия."""
    if str(plan or "free").strip().lower() != "pro":
        return False
    exp_dt = _parse_iso_utc(expires_at)
    if exp_dt is None:
        return False
    now = now_utc or _utc_now()
    return exp_dt <= now


def _sync_expired_user_row(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    now_utc: datetime | None = None,
) -> sqlite3.Row:
    """Автоматически откатывает истёкшую подписку пользователя на базовый тариф free."""
    keys = set(row.keys())
    plan = str(row["plan"] or "free").strip().lower()
    exp_raw = row["subscription_expires_at"] if "subscription_expires_at" in keys else None
    now = now_utc or _utc_now()
    if _is_subscription_expired(plan, exp_raw, now_utc=now):
        now_iso = now.isoformat()
        in_tx = conn.in_transaction
        conn.execute(
            """
            UPDATE users
            SET plan = 'free', subscription_expires_at = NULL, plan_updated_at = ?
            WHERE id = ?;
            """,
            (now_iso, int(row["id"])),
        )
        if not in_tx:
            conn.commit()
        refreshed = conn.execute("SELECT * FROM users WHERE id = ?;", (int(row["id"]),)).fetchone()
        if refreshed is not None:
            return refreshed
    return row


def _sync_all_expired_subscriptions(
    conn: sqlite3.Connection,
    now_utc: datetime | None = None,
) -> int:
    """Откатывает все истёкшие Pro-подписки в БД на базовый тариф free."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()
    rows = conn.execute(
        "SELECT id, subscription_expires_at FROM users WHERE plan = 'pro' AND subscription_expires_at IS NOT NULL;"
    ).fetchall()
    expired_ids = [
        int(r["id"])
        for r in rows
        if _is_subscription_expired("pro", r["subscription_expires_at"], now_utc=now)
    ]
    if not expired_ids:
        return 0
    in_tx = conn.in_transaction
    placeholders = ",".join("?" for _ in expired_ids)
    conn.execute(
        f"""
        UPDATE users
        SET plan = 'free', subscription_expires_at = NULL, plan_updated_at = ?
        WHERE id IN ({placeholders});
        """,
        [now_iso, *expired_ids],
    )
    if not in_tx:
        conn.commit()
    return len(expired_ids)


def _usage_date_str(now_utc: datetime | None = None) -> str:
    return (now_utc or _utc_now()).astimezone(timezone.utc).date().isoformat()


def _next_day_reset_iso(now_utc: datetime | None = None) -> str:
    now = (now_utc or _utc_now()).astimezone(timezone.utc)
    next_midnight = datetime(now.year, now.month, now.day, tzinfo=timezone.utc) + timedelta(days=1)
    return next_midnight.isoformat()


def _parse_custom_model_limits(raw_value) -> dict[str, int]:
    """Разбирает персональные лимиты по моделям (-1 = безлимит, 0..100000 = лимит)."""
    if isinstance(raw_value, str):
        text = raw_value.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except ValueError:
            return {}
    elif isinstance(raw_value, dict):
        parsed = raw_value
    else:
        return {}

    if not isinstance(parsed, dict):
        return {}

    cleaned: dict[str, int] = {}
    for raw_key, raw_val in parsed.items():
        if raw_val is None or str(raw_val).strip() == "":
            continue
        key = resolve_model_id(str(raw_key))
        if key not in ACTIVE_MODEL_IDS:
            continue
        try:
            val = int(raw_val)
        except (TypeError, ValueError):
            continue
        if val < -1 or val > 100_000:
            continue
        cleaned[key] = val
    return cleaned


def _default_model_limits_copy() -> dict[str, dict[str, int]]:
    return {
        tier: {mid: int(DEFAULT_MODEL_DAILY_LIMITS[tier][mid]) for mid in ACTIVE_MODEL_IDS}
        for tier in ("free", "pro")
    }


def _read_global_limits_from_conn(conn: sqlite3.Connection) -> dict:
    model_limits = _default_model_limits_copy()
    has_json_override = False
    try:
        rows = conn.execute(
            """
            SELECT key, value
            FROM app_settings
            WHERE key IN ('free_daily_limit', 'pro_daily_limit', 'model_daily_limits_json');
            """
        ).fetchall()
    except sqlite3.Error:
        rows = []

    raw_by_key = {row["key"]: row["value"] for row in rows}
    raw_json = raw_by_key.get("model_daily_limits_json")
    if raw_json:
        try:
            parsed_json = json.loads(str(raw_json))
        except ValueError:
            parsed_json = None
        if isinstance(parsed_json, dict):
            has_json_override = True
            for tier in ("free", "pro"):
                tier_map = parsed_json.get(tier)
                if not isinstance(tier_map, dict):
                    continue
                for mid in ACTIVE_MODEL_IDS:
                    if mid not in tier_map:
                        continue
                    raw_val = tier_map[mid]
                    if raw_val is None or str(raw_val).strip().lower() in ("none", "null", "unlimited"):
                        model_limits[tier][mid] = -1
                        continue
                    try:
                        val = int(raw_val)
                    except (TypeError, ValueError):
                        continue
                    if -1 <= val <= 100_000:
                        model_limits[tier][mid] = val

    if not has_json_override:
        if "free_daily_limit" in raw_by_key:
            raw_free = str(raw_by_key["free_daily_limit"] or "").strip().lower()
            try:
                val = int(raw_free)
                if 1 <= val <= 100_000:
                    model_limits["free"][FLASH_MODEL_ID] = val
            except (TypeError, ValueError):
                pass
        if "pro_daily_limit" in raw_by_key:
            raw_pro = str(raw_by_key["pro_daily_limit"] or "").strip().lower()
            if raw_pro in ("", "none", "null", "unlimited", "-1"):
                model_limits["pro"][FLASH_MODEL_ID] = -1
            else:
                try:
                    val = int(raw_pro)
                    if 1 <= val <= 100_000:
                        model_limits["pro"][FLASH_MODEL_ID] = val
                except (TypeError, ValueError):
                    pass

    free_flash = model_limits["free"][FLASH_MODEL_ID]
    pro_flash = model_limits["pro"][FLASH_MODEL_ID]
    return {
        "free": None if free_flash < 0 else int(free_flash),
        "pro": None if pro_flash < 0 else int(pro_flash),
        "admin": None,
        "quota_window_hours": QUOTA_WINDOW_HOURS,
        "models": model_limits,
    }


def get_global_limits(db_path: Path | None = None) -> dict:
    """Возвращает глобальные дневные лимиты по тарифам Free/Pro и по каждой модели."""
    conn = _connect(db_path)
    try:
        return _read_global_limits_from_conn(conn)
    finally:
        conn.close()


def update_global_limits(
    free_daily_limit=_UNSET,
    pro_daily_limit=_UNSET,
    db_path: Path | None = None,
    *,
    model_limits=_UNSET,
) -> dict:
    """Обновляет глобальные дневные лимиты тарифов Free/Pro (в целом и раздельно по моделям)."""
    now_iso = _utc_now_iso()
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            current = _read_global_limits_from_conn(conn)
            next_models: dict[str, dict[str, int]] = {
                tier: dict(current["models"][tier]) for tier in ("free", "pro")
            }
            should_save_models_json = False

            if model_limits is not _UNSET and model_limits is not None:
                if not isinstance(model_limits, dict):
                    raise ValueError("invalid_limit")
                for tier in ("free", "pro"):
                    tier_payload = model_limits.get(tier)
                    if tier_payload is None:
                        continue
                    if not isinstance(tier_payload, dict):
                        raise ValueError("invalid_limit")
                    for raw_mid, raw_val in tier_payload.items():
                        mid = resolve_model_id(str(raw_mid))
                        if mid not in ACTIVE_MODEL_IDS:
                            continue
                        if raw_val is None or str(raw_val).strip() == "":
                            next_models[tier][mid] = -1
                        else:
                            val = int(raw_val)
                            if val < -1 or val > 100_000:
                                raise ValueError("invalid_limit")
                            next_models[tier][mid] = val
                should_save_models_json = True

            if free_daily_limit is not _UNSET:
                if free_daily_limit is None:
                    default_free_flash = int(DEFAULT_MODEL_DAILY_LIMITS["free"][FLASH_MODEL_ID])
                    next_models["free"][FLASH_MODEL_ID] = default_free_flash
                    conn.execute("DELETE FROM app_settings WHERE key = 'free_daily_limit';")
                else:
                    val = int(free_daily_limit)
                    if val < -1 or val == 0 or val > 100_000:
                        raise ValueError("invalid_limit")
                    next_models["free"][FLASH_MODEL_ID] = val
                    conn.execute(
                        """
                        INSERT INTO app_settings (key, value, updated_at)
                        VALUES ('free_daily_limit', ?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
                        """,
                        (str(val), now_iso),
                    )
                should_save_models_json = True

            if pro_daily_limit is not _UNSET:
                if pro_daily_limit is None:
                    next_models["pro"][FLASH_MODEL_ID] = -1
                    conn.execute("DELETE FROM app_settings WHERE key = 'pro_daily_limit';")
                else:
                    val = int(pro_daily_limit)
                    if val < -1 or val == 0 or val > 100_000:
                        raise ValueError("invalid_limit")
                    next_models["pro"][FLASH_MODEL_ID] = val
                    conn.execute(
                        """
                        INSERT INTO app_settings (key, value, updated_at)
                        VALUES ('pro_daily_limit', ?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
                        """,
                        (str(val), now_iso),
                    )
                should_save_models_json = True

            if should_save_models_json:
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES ('model_daily_limits_json', ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
                    """,
                    (json.dumps(next_models, ensure_ascii=False), now_iso),
                )
        return _read_global_limits_from_conn(conn)
    finally:
        conn.close()


def _read_user_model_usage(
    conn: sqlite3.Connection,
    user_id: int,
    usage_date: str | None = None,
) -> dict[str, int]:
    target_date = usage_date or _usage_date_str()
    usage = {mid: 0 for mid in ACTIVE_MODEL_IDS}
    try:
        rows = conn.execute(
            """
            SELECT model_id, request_count
            FROM user_model_daily_usage
            WHERE user_id = ? AND usage_date = ?;
            """,
            (user_id, target_date),
        ).fetchall()
    except sqlite3.Error:
        rows = []
    for row in rows:
        mid = resolve_model_id(str(row["model_id"]))
        usage[mid] = usage.get(mid, 0) + max(0, int(row["request_count"] or 0))
    return usage


def _read_all_users_model_usage(
    conn: sqlite3.Connection,
    usage_date: str | None = None,
) -> dict[int, dict[str, int]]:
    target_date = usage_date or _usage_date_str()
    result: dict[int, dict[str, int]] = {}
    try:
        rows = conn.execute(
            """
            SELECT user_id, model_id, request_count
            FROM user_model_daily_usage
            WHERE usage_date = ?;
            """,
            (target_date,),
        ).fetchall()
    except sqlite3.Error:
        rows = []
    for row in rows:
        uid = int(row["user_id"])
        mid = resolve_model_id(str(row["model_id"]))
        bucket = result.setdefault(uid, {m: 0 for m in ACTIVE_MODEL_IDS})
        bucket[mid] = bucket.get(mid, 0) + max(0, int(row["request_count"] or 0))
    return result


def _row_to_user(
    row: sqlite3.Row,
    include_hash: bool = False,
    *,
    model_usage_today: dict[str, int] | None = None,
    usage_date: str | None = None,
) -> dict:
    keys = set(row.keys())
    raw_custom_limit = row["custom_daily_limit"] if "custom_daily_limit" in keys else None
    raw_custom_models = row["custom_model_limits_json"] if "custom_model_limits_json" in keys else None
    raw_allow_pro = row["allow_pro"] if "allow_pro" in keys else None
    raw_allow_web = row["allow_web_search"] if "allow_web_search" in keys else 1
    raw_allow_files = row["allow_file_upload"] if "allow_file_upload" in keys else 1
    raw_blocked = row["is_blocked"] if "is_blocked" in keys else 0

    data = {
        "id": int(row["id"]),
        "username": row["username"],
        "role": row["role"],
        "plan": row["plan"],
        "daily_count": int(row["daily_count"] or 0),
        "quota_reset_at": row["quota_reset_at"],
        "created_at": row["created_at"],
        "plan_updated_at": row["plan_updated_at"],
        "email": row["email"] if "email" in keys else None,
        "subscription_expires_at": row["subscription_expires_at"] if "subscription_expires_at" in keys else None,
        "custom_daily_limit": int(raw_custom_limit) if raw_custom_limit is not None else None,
        "custom_model_limits": _parse_custom_model_limits(raw_custom_models),
        "allow_pro": bool(raw_allow_pro) if raw_allow_pro is not None else None,
        "allow_web_search": bool(1 if raw_allow_web is None else raw_allow_web),
        "allow_file_upload": bool(1 if raw_allow_files is None else raw_allow_files),
        "is_blocked": bool(raw_blocked or 0),
        "last_active_at": row["last_active_at"] if "last_active_at" in keys else None,
        "last_device": row["last_device"] if "last_device" in keys else None,
        "usage_date": usage_date,
        "model_usage_today": dict(model_usage_today) if model_usage_today is not None else None,
    }
    if include_hash:
        data["password_hash"] = row["password_hash"]
    return data


def _row_to_user_with_usage(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    *,
    include_hash: bool = False,
    now_utc: datetime | None = None,
) -> dict:
    today_str = _usage_date_str(now_utc)
    usage = _read_user_model_usage(conn, int(row["id"]), today_str)
    return _row_to_user(
        row,
        include_hash=include_hash,
        model_usage_today=usage,
        usage_date=today_str,
    )


def compute_quota_info(
    user_row: dict,
    now_utc: datetime | None = None,
    global_limits: dict | None = None,
    model_usage: dict[str, int] | None = None,
) -> dict:
    """Рассчитывает раздельные дневные лимиты по моделям с приоритетом персональных ограничений."""
    now = now_utc or _utc_now()
    today_str = _usage_date_str(now)
    next_reset_iso = _next_day_reset_iso(now)
    role = str(user_row.get("role", "user") or "user").strip().lower()
    raw_plan = str(user_row.get("plan", "free") or "free").strip().lower()
    plan = (
        "free"
        if _is_subscription_expired(raw_plan, user_row.get("subscription_expires_at"), now_utc=now)
        else raw_plan
    )
    allow_pro_override = user_row.get("allow_pro")

    raw_usage = model_usage
    if raw_usage is None:
        if user_row.get("usage_date") in (None, today_str):
            raw_usage = user_row.get("model_usage_today") or {}
        else:
            raw_usage = {}

    custom_models = _parse_custom_model_limits(user_row.get("custom_model_limits"))
    if not custom_models and user_row.get("custom_model_limits_json"):
        custom_models = _parse_custom_model_limits(user_row.get("custom_model_limits_json"))

    legacy_custom_limit = user_row.get("custom_daily_limit")
    tier_model_map = (
        global_limits.get("models", {}).get(plan)
        if isinstance(global_limits, dict) and isinstance(global_limits.get("models"), dict)
        else None
    )
    if not tier_model_map:
        tier_model_map = DEFAULT_MODEL_DAILY_LIMITS.get(plan, DEFAULT_MODEL_DAILY_LIMITS["free"])

    per_model: dict[str, dict] = {}
    total_used = 0
    for mid in ACTIVE_MODEL_IDS:
        used_m = max(0, int((raw_usage or {}).get(mid, 0) or 0))
        total_used += used_m

        is_custom = False
        unlimited = False
        limit_val: int | None = None

        if mid in custom_models:
            is_custom = True
            raw_lim = int(custom_models[mid])
            if raw_lim == -1:
                unlimited = True
            else:
                limit_val = max(0, raw_lim)
        elif legacy_custom_limit is not None:
            is_custom = True
            raw_lim = int(legacy_custom_limit)
            if raw_lim == -1:
                unlimited = True
            else:
                limit_val = max(1, raw_lim)
        elif role == "admin":
            unlimited = True
        else:
            if (
                mid == FLASH_MODEL_ID
                and isinstance(global_limits, dict)
                and "models" not in global_limits
                and plan in global_limits
            ):
                scalar_lim = global_limits.get(plan)
                if scalar_lim is None or int(scalar_lim) == -1:
                    unlimited = True
                else:
                    limit_val = max(1, int(scalar_lim))
            else:
                default_val = int(
                    DEFAULT_MODEL_DAILY_LIMITS.get(plan, DEFAULT_MODEL_DAILY_LIMITS["free"])[mid]
                )
                raw_tier_val = tier_model_map.get(mid, default_val)
                if raw_tier_val is None or int(raw_tier_val) == -1:
                    unlimited = True
                else:
                    limit_val = max(0, int(raw_tier_val))

        if mid == PRO_MODEL_ID and allow_pro_override is False and mid not in custom_models:
            limit_val = 0
            unlimited = False

        remaining_m = None if unlimited else max(0, int(limit_val or 0) - used_m)
        per_model[mid] = {
            "model_id": mid,
            "name": str(MODELS[mid]["name"]),
            "used": used_m,
            "limit": limit_val,
            "remaining": remaining_m,
            "unlimited": unlimited,
            "is_custom": is_custom,
            "raw_limit": -1 if unlimited else int(limit_val or 0),
        }

    flash_q = per_model[FLASH_MODEL_ID]
    all_unlimited = all(item["unlimited"] for item in per_model.values())
    return {
        "date": today_str,
        "used": total_used,
        "limit": None if all_unlimited else flash_q["limit"],
        "remaining": None if all_unlimited else flash_q["remaining"],
        "unlimited": all_unlimited,
        "is_custom_limit": bool(custom_models) or (legacy_custom_limit is not None),
        "reset_at": next_reset_iso,
        "models": per_model,
    }


def check_and_consume_quota(
    user_id: int,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
    model_id: str | None = FLASH_MODEL_ID,
) -> tuple[bool, dict]:
    """Проверяет и атомарно списывает 1 запрос для конкретной модели за текущую календарную дату."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()
    today_str = _usage_date_str(now)
    next_reset_iso = _next_day_reset_iso(now)
    target_model = resolve_model_id(model_id)

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        row = conn.execute(
            f"SELECT * FROM users WHERE id = ?{_for_update_clause(conn)};",
            (user_id,),
        ).fetchone()
        if row is None:
            conn.rollback()
            raise ValueError("user_not_found")

        row = _sync_expired_user_row(conn, row, now_utc=now)
        global_limits = _read_global_limits_from_conn(conn)
        usage_map = _read_user_model_usage(conn, user_id, today_str)
        user_data = _row_to_user(row, model_usage_today=usage_map, usage_date=today_str)

        quota_preview = compute_quota_info(
            user_data,
            now_utc=now,
            global_limits=global_limits,
            model_usage=usage_map,
        )
        m_quota = quota_preview["models"][target_model]

        if m_quota["unlimited"]:
            conn.execute(
                """
                INSERT INTO user_model_daily_usage (user_id, model_id, usage_date, request_count, updated_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(user_id, model_id, usage_date)
                DO UPDATE SET
                    request_count = user_model_daily_usage.request_count + 1,
                    updated_at = excluded.updated_at;
                """,
                (user_id, target_model, today_str, now_iso),
            )
        else:
            limit_val = int(m_quota["limit"] or 0)
            if limit_val <= 0 or m_quota["used"] >= limit_val:
                conn.execute(
                    "UPDATE users SET last_active_at = ? WHERE id = ?;",
                    (now_iso, user_id),
                )
                conn.commit()
                return False, quota_preview

            consume_cur = conn.execute(
                """
                INSERT INTO user_model_daily_usage (user_id, model_id, usage_date, request_count, updated_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(user_id, model_id, usage_date)
                DO UPDATE SET
                    request_count = user_model_daily_usage.request_count + 1,
                    updated_at = excluded.updated_at
                WHERE user_model_daily_usage.request_count < ?;
                """,
                (user_id, target_model, today_str, now_iso, limit_val),
            )
            if consume_cur.rowcount != 1:
                conn.execute(
                    "UPDATE users SET last_active_at = ? WHERE id = ?;",
                    (now_iso, user_id),
                )
                conn.commit()
                fresh_usage = _read_user_model_usage(conn, user_id, today_str)
                user_data["model_usage_today"] = dict(fresh_usage)
                return False, compute_quota_info(
                    user_data,
                    now_utc=now,
                    global_limits=global_limits,
                    model_usage=fresh_usage,
                )

        usage_map[target_model] = usage_map.get(target_model, 0) + 1
        total_used = sum(usage_map.values())
        conn.execute(
            "UPDATE users SET daily_count = ?, quota_reset_at = ?, last_active_at = ? WHERE id = ?;",
            (total_used, next_reset_iso, now_iso, user_id),
        )
        conn.commit()

        user_data["daily_count"] = total_used
        user_data["quota_reset_at"] = next_reset_iso
        user_data["model_usage_today"] = dict(usage_map)
        return True, compute_quota_info(
            user_data,
            now_utc=now,
            global_limits=global_limits,
            model_usage=usage_map,
        )
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def refund_quota(
    user_id: int,
    model_id: str | None = FLASH_MODEL_ID,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> bool:
    """Атомарно возвращает 1 единицу дневной квоты модели при сбое до первого токена."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()
    today_str = _usage_date_str(now)
    target_model = resolve_model_id(model_id)

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        user_row = conn.execute(
            f"SELECT id FROM users WHERE id = ?{_for_update_clause(conn)};",
            (user_id,),
        ).fetchone()
        if user_row is None:
            conn.rollback()
            return False

        cur = conn.execute(
            """
            UPDATE user_model_daily_usage
            SET request_count = request_count - 1, updated_at = ?
            WHERE user_id = ? AND model_id = ? AND usage_date = ? AND request_count > 0;
            """,
            (now_iso, user_id, target_model, today_str),
        )
        if cur.rowcount != 1:
            conn.rollback()
            return False

        usage_map = _read_user_model_usage(conn, user_id, today_str)
        total_used = sum(usage_map.values())
        conn.execute(
            "UPDATE users SET daily_count = ? WHERE id = ?;",
            (total_used, user_id),
        )
        conn.commit()
        return True
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def generate_promo_code_string() -> str:
    """Генерирует читаемый промокод вида ILKOR-XXXX-XXXX."""
    part1 = "".join(secrets.choice(_PROMO_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(_PROMO_ALPHABET) for _ in range(4))
    return f"ILKOR-{part1}-{part2}"


def _row_to_promo(row: sqlite3.Row, now_utc: datetime) -> dict:
    exp_raw = row["expires_at"]
    exp_dt = _parse_iso_utc(exp_raw)
    is_expired = exp_dt is not None and exp_dt <= now_utc
    used_count = int(row["used_count"] or 0)
    max_uses = int(row["max_uses"] or 1)
    is_exhausted = used_count >= max_uses
    return {
        "id": int(row["id"]),
        "code": row["code"],
        "plan": row["plan"],
        "duration_days": int(row["duration_days"]) if row["duration_days"] is not None else None,
        "max_uses": max_uses,
        "used_count": used_count,
        "expires_at": exp_raw,
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "is_expired": is_expired,
        "is_exhausted": is_exhausted,
        "is_active": not is_expired and not is_exhausted,
    }


def create_promo_code(
    *,
    code: str | None = None,
    plan: str = "pro",
    duration_days: int | None = 30,
    max_uses: int = 1,
    expires_at: str | None = None,
    created_by: int | None = None,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict:
    """Создаёт промокод на подписку в таблице promo_codes."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()
    clean_code = (code or "").strip().upper() or generate_promo_code_string()
    if not _PROMO_CODE_PATTERN.match(clean_code):
        raise ValueError("invalid_promo_code")

    clean_plan = (plan or "pro").strip().lower()
    if clean_plan not in ("free", "pro"):
        raise ValueError("invalid_plan")

    clean_days: int | None = None
    if clean_plan == "pro" and duration_days is not None:
        clean_days = int(duration_days)
        if clean_days < 1 or clean_days > 3650:
            raise ValueError("invalid_days")

    clean_max_uses = int(max_uses)
    if clean_max_uses < 1 or clean_max_uses > 100_000:
        raise ValueError("invalid_max_uses")

    clean_exp: str | None = None
    if expires_at is not None and str(expires_at).strip():
        parsed_exp = _parse_iso_utc(str(expires_at))
        if parsed_exp is None:
            raise ValueError("invalid_date")
        clean_exp = parsed_exp.isoformat()

    conn = _connect(db_path)
    try:
        with conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO promo_codes (
                        code, plan, duration_days, max_uses, used_count, expires_at, created_by, created_at
                    )
                    VALUES (?, ?, ?, ?, 0, ?, ?, ?);
                    """,
                    (
                        clean_code,
                        clean_plan,
                        clean_days,
                        clean_max_uses,
                        clean_exp,
                        created_by,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("promo_exists") from exc
            promo_id = int(cursor.lastrowid)
        row = conn.execute("SELECT * FROM promo_codes WHERE id = ?;", (promo_id,)).fetchone()
        return _row_to_promo(row, now)
    finally:
        conn.close()


def list_promo_codes(
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> list[dict]:
    """Возвращает список промокодов для админ-панели."""
    now = now_utc or _utc_now()
    conn = _connect(db_path)
    try:
        rows = conn.execute("SELECT * FROM promo_codes ORDER BY id DESC;").fetchall()
        return [_row_to_promo(row, now) for row in rows]
    finally:
        conn.close()


def delete_promo_code(promo_id: int, db_path: Path | None = None) -> bool:
    """Удаляет промокод по ID."""
    conn = _connect(db_path)
    try:
        with conn:
            cursor = conn.execute("DELETE FROM promo_codes WHERE id = ?;", (promo_id,))
            return cursor.rowcount > 0
    finally:
        conn.close()


def redeem_promo_code(
    user_id: int,
    raw_code: str,
    db_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict:
    """Проверяет и атомарно активирует промокод пользователю."""
    now = now_utc or _utc_now()
    now_iso = now.isoformat()
    clean_code = (raw_code or "").strip().upper()
    if not clean_code:
        raise ValueError("promo_not_found")

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        promo = conn.execute(
            f"SELECT * FROM promo_codes WHERE UPPER(code) = ?{_for_update_clause(conn)};",
            (clean_code,),
        ).fetchone()
        if promo is None:
            conn.rollback()
            raise ValueError("promo_not_found")

        exp_dt = _parse_iso_utc(promo["expires_at"])
        if exp_dt is not None and exp_dt <= now:
            conn.rollback()
            raise ValueError("promo_expired")

        used_count = int(promo["used_count"] or 0)
        max_uses = int(promo["max_uses"] or 1)
        if used_count >= max_uses:
            conn.rollback()
            raise ValueError("promo_exhausted")

        already = conn.execute(
            "SELECT 1 FROM promo_redemptions WHERE promo_id = ? AND user_id = ?;",
            (int(promo["id"]), user_id),
        ).fetchone()
        if already is not None:
            conn.rollback()
            raise ValueError("promo_already_used")

        user_row = conn.execute(
            f"SELECT * FROM users WHERE id = ?{_for_update_clause(conn)};",
            (user_id,),
        ).fetchone()
        if user_row is None:
            conn.rollback()
            raise ValueError("user_not_found")

        user_row = _sync_expired_user_row(conn, user_row, now_utc=now)
        current = _row_to_user(user_row)

        promo_plan = promo["plan"]
        promo_days = int(promo["duration_days"]) if promo["duration_days"] is not None else None

        if promo_plan == "free":
            next_plan = "free"
            next_exp = None
        elif promo_days is None:
            next_plan = "pro"
            next_exp = None
        else:
            if current["plan"] == "pro" and current["subscription_expires_at"] is None:
                # Бессрочный Pro остаётся бессрочным
                next_plan = "pro"
                next_exp = None
            else:
                cur_exp_dt = _parse_iso_utc(current["subscription_expires_at"])
                base_dt = cur_exp_dt if (current["plan"] == "pro" and cur_exp_dt and cur_exp_dt > now) else now
                next_plan = "pro"
                next_exp = (base_dt + timedelta(days=promo_days)).isoformat()

        try:
            conn.execute(
                """
                INSERT INTO promo_redemptions (promo_id, user_id, redeemed_at)
                VALUES (?, ?, ?);
                """,
                (int(promo["id"]), user_id, now_iso),
            )
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            raise ValueError("promo_already_used") from exc

        upd_cur = conn.execute(
            "UPDATE promo_codes SET used_count = used_count + 1 WHERE id = ? AND used_count < max_uses;",
            (int(promo["id"]),),
        )
        if upd_cur.rowcount != 1:
            conn.rollback()
            raise ValueError("promo_exhausted")

        conn.execute(
            """
            UPDATE users
            SET plan = ?, subscription_expires_at = ?, plan_updated_at = ?, last_active_at = ?
            WHERE id = ?;
            """,
            (next_plan, next_exp, now_iso, now_iso, user_id),
        )
        conn.commit()

        updated_user = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
        updated_promo = conn.execute(
            "SELECT * FROM promo_codes WHERE id = ?;", (int(promo["id"]),)
        ).fetchone()
        return {
            "user": _row_to_user_with_usage(conn, updated_user, now_utc=now),
            "promo": _row_to_promo(updated_promo, now),
        }
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()
