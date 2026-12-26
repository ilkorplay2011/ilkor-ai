"""Журнал аудита действий администраторов (admin_logs) для SQLite и PostgreSQL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.db.core import _connect, _utc_now_iso

_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "api_key",
    "apikey",
)


def _sanitize_details_value(value: Any, *, _depth: int = 0) -> Any:
    """Рекурсивно удаляет чувствительные поля (пароли, токены, секреты) из details."""
    if _depth > 6:
        return str(value)[:200]
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            lower_k = key_str.lower()
            if any(tok in lower_k for tok in _SENSITIVE_KEY_TOKENS):
                continue
            cleaned[key_str] = _sanitize_details_value(v, _depth=_depth + 1)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_sanitize_details_value(item, _depth=_depth + 1) for item in value[:50]]
    if isinstance(value, str) and len(value) > 1000:
        return value[:1000] + "..."
    return value


def _serialize_details(details: dict[str, Any] | list[Any] | str | None) -> str | None:
    if details is None:
        return None
    if isinstance(details, (dict, list)):
        safe = _sanitize_details_value(details)
        raw = json.dumps(safe, ensure_ascii=False, separators=(",", ":"))
    else:
        raw = str(details).strip()
        if not raw:
            return None
    if len(raw) > 4000:
        raw = raw[:3997] + "..."
    return raw


def _deserialize_details(raw: str | None) -> Any:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text[0] in ("{", "["):
        try:
            return json.loads(text)
        except Exception:
            return text
    return text


def _escape_like_pattern(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_admin_log(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "admin_id": int(row["admin_id"]) if row["admin_id"] is not None else None,
        "admin_username": str(row["admin_username"] or ""),
        "action": str(row["action"] or ""),
        "target_type": str(row["target_type"] or ""),
        "target_id": str(row["target_id"]) if row["target_id"] is not None else None,
        "details": _deserialize_details(row["details"]),
        "ip": str(row["ip"] or ""),
        "created_at": str(row["created_at"] or ""),
    }


def log_admin_action(
    *,
    admin_id: int | None,
    admin_username: str,
    action: str,
    target_type: str = "",
    target_id: str | int | None = None,
    details: dict[str, Any] | list[Any] | str | None = None,
    ip: str = "",
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Записывает действие администратора в таблицу admin_logs."""
    clean_action = str(action or "").strip()[:80]
    if not clean_action:
        raise ValueError("action_required")
    clean_username = str(admin_username or "").strip()[:120]
    clean_target_type = str(target_type or "").strip()[:60]
    clean_target_id = (
        str(target_id).strip()[:120]
        if target_id is not None and str(target_id).strip() != ""
        else None
    )
    clean_ip = str(ip or "").strip()[:80]
    serialized_details = _serialize_details(details)
    now = _utc_now_iso()

    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                """
                INSERT INTO admin_logs (
                    admin_id, admin_username, action, target_type, target_id,
                    details, ip, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    int(admin_id) if admin_id is not None else None,
                    clean_username,
                    clean_action,
                    clean_target_type,
                    clean_target_id,
                    serialized_details,
                    clean_ip,
                    now,
                ),
            )
            log_id = int(cur.lastrowid)
        return {
            "id": log_id,
            "admin_id": int(admin_id) if admin_id is not None else None,
            "admin_username": clean_username,
            "action": clean_action,
            "target_type": clean_target_type,
            "target_id": clean_target_id,
            "details": _deserialize_details(serialized_details),
            "ip": clean_ip,
            "created_at": now,
        }
    finally:
        conn.close()


def get_admin_logs(
    limit: int = 50,
    offset: int = 0,
    action: str | None = None,
    search: str | None = None,
    db_path: Path | str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Возвращает страницу записей admin_logs и общее количество с учётом фильтров."""
    safe_limit = max(1, min(200, int(limit)))
    safe_offset = max(0, int(offset))

    clauses: list[str] = []
    params: list[Any] = []

    clean_action = str(action or "").strip()
    if clean_action and clean_action.lower() != "all":
        clauses.append("action = ?")
        params.append(clean_action)

    clean_search = str(search or "").strip().lower()
    if clean_search:
        like_val = f"%{_escape_like_pattern(clean_search)}%"
        clauses.append(
            "("
            "LOWER(admin_username) LIKE ? ESCAPE '\\' "
            "OR LOWER(action) LIKE ? ESCAPE '\\' "
            "OR LOWER(target_type) LIKE ? ESCAPE '\\' "
            "OR LOWER(COALESCE(target_id, '')) LIKE ? ESCAPE '\\' "
            "OR LOWER(COALESCE(details, '')) LIKE ? ESCAPE '\\' "
            "OR LOWER(ip) LIKE ? ESCAPE '\\'"
            ")"
        )
        params.extend([like_val] * 6)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    conn = _connect(db_path)
    try:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM admin_logs {where_sql};",
            tuple(params),
        ).fetchone()
        total = int(total_row["cnt"]) if total_row is not None else 0

        rows = conn.execute(
            f"""
            SELECT id, admin_id, admin_username, action, target_type, target_id,
                   details, ip, created_at
            FROM admin_logs
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?;
            """,
            (*params, safe_limit, safe_offset),
        ).fetchall()
        return ([_row_to_admin_log(row) for row in rows], total)
    finally:
        conn.close()
