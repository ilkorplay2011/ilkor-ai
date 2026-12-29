"""Аналитика админ-панели и глобальный журнал событий безопасности (SQLite и PostgreSQL)."""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import config
from backend.db.core import _connect, _utc_now
from backend.db.quotas import _usage_date_str

FEEDBACK_SUMMARY_MAX_BYTES = 20 * 1024 * 1024
FEEDBACK_SUMMARY_MAX_LINES = 50_000

_FEEDBACK_CACHE_LOCK = threading.Lock()
_FEEDBACK_CACHE: dict[tuple[str, int, int, int, int], dict[str, Any]] = {}


def _escape_like_pattern(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def summarize_feedback_dataset(
    feedback_path: Path | None = None,
    *,
    max_bytes: int = FEEDBACK_SUMMARY_MAX_BYTES,
    max_lines: int = FEEDBACK_SUMMARY_MAX_LINES,
) -> dict[str, Any]:
    """Потоково агрегирует dataset/feedback.jsonl с лимитом байт/строк и кэшем по (mtime_ns, size)."""
    path = Path(feedback_path) if feedback_path is not None else config.get_feedback_path()
    try:
        if not path.is_file():
            return {
                "exists": False,
                "size_bytes": 0,
                "total": 0,
                "up": 0,
                "down": 0,
                "up_rate": 0.0,
                "by_model": {},
                "truncated": False,
            }
        st = path.stat()
        size_bytes = int(st.st_size)
        mtime_ns = int(st.st_mtime_ns)
    except OSError:
        return {
            "exists": False,
            "size_bytes": 0,
            "total": 0,
            "up": 0,
            "down": 0,
            "up_rate": 0.0,
            "by_model": {},
            "truncated": False,
        }

    if size_bytes <= 0:
        return {
            "exists": True,
            "size_bytes": 0,
            "total": 0,
            "up": 0,
            "down": 0,
            "up_rate": 0.0,
            "by_model": {},
            "truncated": False,
        }

    cache_key = (str(path.resolve()), mtime_ns, size_bytes, int(max_bytes), int(max_lines))
    with _FEEDBACK_CACHE_LOCK:
        cached = _FEEDBACK_CACHE.get(cache_key)
        if cached is not None:
            return {
                **cached,
                "by_model": {k: dict(v) for k, v in cached["by_model"].items()},
            }

    up_count = 0
    down_count = 0
    by_model: dict[str, dict[str, int]] = {}
    truncated = False
    bytes_read = 0
    lines_read = 0

    try:
        with path.open("rb") as fh:
            for raw_line in fh:
                bytes_read += len(raw_line)
                if bytes_read > max_bytes or lines_read >= max_lines:
                    truncated = True
                    break
                lines_read += 1
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    rec = json.loads(stripped.decode("utf-8", errors="replace"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if not isinstance(rec, dict):
                    continue
                rating = str(rec.get("rating") or "").strip().lower()
                if rating not in ("up", "down"):
                    continue
                model_raw = str(rec.get("model") or "").strip()
                model_id = config.resolve_model_id(model_raw) if model_raw else "unknown"
                bucket = by_model.setdefault(model_id, {"up": 0, "down": 0, "total": 0})
                if rating == "up":
                    up_count += 1
                    bucket["up"] += 1
                else:
                    down_count += 1
                    bucket["down"] += 1
                bucket["total"] += 1
    except OSError:
        return {
            "exists": False,
            "size_bytes": 0,
            "total": 0,
            "up": 0,
            "down": 0,
            "up_rate": 0.0,
            "by_model": {},
            "truncated": False,
        }

    total = up_count + down_count
    up_rate = round((up_count / total) * 100.0, 1) if total > 0 else 0.0
    result = {
        "exists": True,
        "size_bytes": size_bytes,
        "total": total,
        "up": up_count,
        "down": down_count,
        "up_rate": up_rate,
        "by_model": by_model,
        "truncated": truncated,
    }
    with _FEEDBACK_CACHE_LOCK:
        if len(_FEEDBACK_CACHE) > 16:
            _FEEDBACK_CACHE.clear()
        _FEEDBACK_CACHE[cache_key] = {
            **result,
            "by_model": {k: dict(v) for k, v in by_model.items()},
        }
    return result


def get_admin_analytics(
    *,
    days: int = 14,
    db_path: Path | str | None = None,
    feedback_path: Path | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Возвращает агрегированную аналитику портала за последние N дней (SQLite и PostgreSQL)."""
    safe_days = max(1, min(90, int(days)))
    now = now_utc or _utc_now()
    date_list = [
        _usage_date_str(now - timedelta(days=offset))
        for offset in range(safe_days - 1, -1, -1)
    ]
    since_date = date_list[0]
    since_iso = f"{since_date}T00:00:00"

    conn = _connect(db_path)
    try:
        usage_rows = conn.execute(
            """
            SELECT usage_date, model_id, SUM(request_count) AS cnt
            FROM user_model_daily_usage
            WHERE usage_date >= ?
            GROUP BY usage_date, model_id
            ORDER BY usage_date ASC;
            """,
            (since_date,),
        ).fetchall()

        reg_rows = conn.execute(
            """
            SELECT created_at
            FROM users
            WHERE created_at >= ?;
            """,
            (since_iso,),
        ).fetchall()

        top_user_rows = conn.execute(
            """
            SELECT u.id AS user_id, u.username, u.plan, SUM(d.request_count) AS cnt
            FROM user_model_daily_usage d
            JOIN users u ON u.id = d.user_id
            WHERE d.usage_date >= ?
            GROUP BY u.id, u.username, u.plan
            ORDER BY cnt DESC, u.id ASC
            LIMIT 10;
            """,
            (since_date,),
        ).fetchall()

        studio_rows = conn.execute(
            """
            SELECT studio_type, COUNT(*) AS cnt, COALESCE(SUM(size_bytes), 0) AS total_bytes
            FROM studio_projects
            GROUP BY studio_type;
            """
        ).fetchall()
    finally:
        conn.close()

    daily_map: dict[str, dict[str, int]] = {d: {} for d in date_list}
    model_totals: dict[str, int] = {}
    total_requests = 0

    for row in usage_rows:
        d_str = str(row["usage_date"] or "")
        m_id = str(row["model_id"] or "unknown")
        cnt = int(row["cnt"] or 0)
        if cnt <= 0:
            continue
        if d_str in daily_map:
            daily_map[d_str][m_id] = daily_map[d_str].get(m_id, 0) + cnt
            model_totals[m_id] = model_totals.get(m_id, 0) + cnt
            total_requests += cnt

    daily_requests = [
        {
            "date": d_str,
            "total": sum(daily_map[d_str].values()),
            "by_model": dict(sorted(daily_map[d_str].items())),
        }
        for d_str in date_list
    ]

    catalog_order = {mid: idx for idx, mid in enumerate(config.ACTIVE_MODEL_IDS)}
    for mid in config.ACTIVE_MODEL_IDS:
        model_totals.setdefault(mid, 0)

    models_breakdown = [
        {
            "model_id": m_id,
            "name": str((config.MODELS.get(m_id) or {}).get("name") or m_id),
            "requests": cnt,
            "share_pct": round((cnt / total_requests) * 100.0, 1) if total_requests > 0 else 0.0,
        }
        for m_id, cnt in sorted(
            model_totals.items(),
            key=lambda kv: (-kv[1], catalog_order.get(kv[0], 999), kv[0]),
        )
    ]

    reg_counts: dict[str, int] = {d: 0 for d in date_list}
    for row in reg_rows:
        day = str(row["created_at"] or "")[:10]
        if day in reg_counts:
            reg_counts[day] += 1
    registrations_by_day = [{"date": d_str, "count": reg_counts[d_str]} for d_str in date_list]

    top_users = [
        {
            "user_id": int(row["user_id"]),
            "username": str(row["username"] or ""),
            "plan": str(row["plan"] or "free"),
            "requests": int(row["cnt"] or 0),
        }
        for row in top_user_rows
    ]

    slides_projects = 0
    charts_projects = 0
    total_studio_bytes = 0
    for row in studio_rows:
        stype = str(row["studio_type"] or "")
        cnt = int(row["cnt"] or 0)
        sbytes = int(row["total_bytes"] or 0)
        total_studio_bytes += sbytes
        if stype == "slides":
            slides_projects += cnt
        elif stype == "charts":
            charts_projects += cnt

    feedback_summary = summarize_feedback_dataset(feedback_path)

    return {
        "days": safe_days,
        "since_date": since_date,
        "total_requests": total_requests,
        "daily_requests": daily_requests,
        "models_breakdown": models_breakdown,
        "registrations_by_day": registrations_by_day,
        "top_users": top_users,
        "studios_summary": {
            "slides_projects": slides_projects,
            "charts_projects": charts_projects,
            "total_projects": slides_projects + charts_projects,
            "total_bytes": total_studio_bytes,
        },
        "feedback_summary": feedback_summary,
    }


def get_all_security_events(
    *,
    limit: int = 50,
    offset: int = 0,
    event_type: str | None = None,
    search: str | None = None,
    db_path: Path | str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Возвращает глобальный журнал security_events с именем пользователя, фильтрацией и пагинацией."""
    safe_limit = max(1, min(200, int(limit)))
    safe_offset = max(0, int(offset))
    clean_event = (event_type or "").strip()
    clean_search = (search or "").strip().lower()

    where_parts: list[str] = []
    params: list[Any] = []
    if clean_event and clean_event != "all":
        where_parts.append("se.event_type = ?")
        params.append(clean_event)
    if clean_search:
        like_val = f"%{_escape_like_pattern(clean_search)}%"
        where_parts.append(
            "(LOWER(COALESCE(u.username, '')) LIKE ? ESCAPE '\\' "
            "OR LOWER(COALESCE(se.ip_address, '')) LIKE ? ESCAPE '\\' "
            "OR LOWER(COALESCE(se.device_label, '')) LIKE ? ESCAPE '\\')"
        )
        params.extend([like_val, like_val, like_val])

    where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""

    conn = _connect(db_path)
    try:
        total_row = conn.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM security_events se
            LEFT JOIN users u ON u.id = se.user_id
            {where_sql};
            """,
            tuple(params),
        ).fetchone()
        total = int(total_row["cnt"] or 0) if total_row is not None else 0

        rows = conn.execute(
            f"""
            SELECT
                se.id,
                se.user_id,
                u.username,
                se.event_type,
                se.device_label,
                se.ip_address,
                se.created_at
            FROM security_events se
            LEFT JOIN users u ON u.id = se.user_id
            {where_sql}
            ORDER BY se.created_at DESC, se.id DESC
            LIMIT ? OFFSET ?;
            """,
            tuple(params) + (safe_limit, safe_offset),
        ).fetchall()
    finally:
        conn.close()

    events = [
        {
            "id": int(row["id"]),
            "user_id": int(row["user_id"]),
            "username": str(row["username"] or ""),
            "event_type": str(row["event_type"] or ""),
            "device_label": str(row["device_label"] or ""),
            "ip_address": str(row["ip_address"] or ""),
            "created_at": str(row["created_at"] or ""),
        }
        for row in rows
    ]
    return events, total


_VALID_REASONING_MODES = frozenset(
    {
        "thinking_high",
        "thinking_medium",
        "thinking_low",
        "thinking",
        "instant",
        "fast",
        "standard",
        "unknown",
    }
)
_VALID_THINKING_LEVELS = frozenset({"high", "medium", "low", "auto", "off"})
_FALLBACK_CODE_RE = re.compile(r"^[a-z0-9_]{1,48}$")


def list_feedback_entries(
    feedback_path: Path | None = None,
    *,
    rating: str = "all",
    model: str | None = None,
    device_type: str = "all",
    reasoning_mode: str = "all",
    search: str | None = None,
    limit: int = 25,
    offset: int = 0,
    max_bytes: int = FEEDBACK_SUMMARY_MAX_BYTES,
    max_lines: int = FEEDBACK_SUMMARY_MAX_LINES,
) -> dict[str, Any]:
    """Потоково читает анонимные записи dataset/feedback.jsonl с фильтрами и пагинацией."""
    path = Path(feedback_path) if feedback_path is not None else config.get_feedback_path()
    safe_limit = max(1, min(100, int(limit or 25)))
    safe_offset = max(0, int(offset or 0))
    rating_filter = (rating or "all").strip().lower()
    model_filter = (model or "").strip()
    if model_filter.lower() == "all":
        model_filter = ""
    device_filter = (device_type or "all").strip().lower()
    reasoning_filter = (reasoning_mode or "all").strip().lower()
    search_filter = (search or "").strip().lower()

    if not path.is_file():
        return {"items": [], "total": 0, "truncated": False, "models": [], "reasoning_modes": []}

    parsed: list[dict[str, Any]] = []
    models_seen: set[str] = set()
    reasoning_seen: set[str] = set()
    truncated = False
    bytes_read = 0
    lines_read = 0

    try:
        with path.open("rb") as fh:
            for raw_line in fh:
                bytes_read += len(raw_line)
                lines_read += 1
                if bytes_read > max_bytes or lines_read > max_lines:
                    truncated = True
                    break
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8", errors="replace"))
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue

                item_rating = str(obj.get("rating") or "").strip().lower()
                if item_rating not in {"up", "down"}:
                    continue

                item_model = str(obj.get("model") or "unknown").strip() or "unknown"
                models_seen.add(item_model)

                raw_device = str(obj.get("device_type") or "").strip().lower()
                item_device = (
                    raw_device
                    if raw_device in {"desktop", "mobile", "tablet", "unknown"}
                    else "unknown"
                )
                raw_lang = str(obj.get("lang") or "").strip().lower()
                item_lang = raw_lang if raw_lang in {"en", "ru", "ka", "unknown"} else None
                raw_os = str(obj.get("os") or "").strip() or None
                raw_browser = str(obj.get("browser") or "").strip() or None
                created_at = str(obj.get("created_at") or obj.get("timestamp") or "").strip()
                prompt_text = str(obj.get("prompt") or "")
                response_text = str(obj.get("response") or "")
                raw_rt = obj.get("response_time_ms")
                rt_ms = (
                    int(raw_rt)
                    if isinstance(raw_rt, (int, float)) and not isinstance(raw_rt, bool) and raw_rt >= 0
                    else None
                )
                web_used = (
                    bool(obj.get("web_search_used"))
                    if "web_search_used" in obj and obj.get("web_search_used") is not None
                    else None
                )
                has_att = (
                    bool(obj.get("has_attachments"))
                    if "has_attachments" in obj and obj.get("has_attachments") is not None
                    else None
                )

                raw_rm = str(obj.get("reasoning_mode") or "").strip().lower()
                item_rm = raw_rm if raw_rm in _VALID_REASONING_MODES else "unknown"
                reasoning_seen.add(item_rm)

                raw_tl = str(obj.get("thinking_level") or "").strip().lower()
                item_tl = raw_tl if raw_tl in _VALID_THINKING_LEVELS else None

                router_used = (
                    bool(obj.get("router_used"))
                    if "router_used" in obj and obj.get("router_used") is not None
                    else None
                )
                memory_used = (
                    bool(obj.get("memory_used"))
                    if "memory_used" in obj and obj.get("memory_used") is not None
                    else None
                )
                is_regen = (
                    bool(obj.get("is_regenerated"))
                    if "is_regenerated" in obj and obj.get("is_regenerated") is not None
                    else None
                )
                raw_chars = obj.get("response_chars")
                resp_chars = (
                    int(raw_chars)
                    if isinstance(raw_chars, (int, float)) and not isinstance(raw_chars, bool) and raw_chars >= 0
                    else len(response_text)
                )
                raw_fb_code = str(obj.get("fallback_or_warning") or "").strip().lower()
                fb_code = raw_fb_code if _FALLBACK_CODE_RE.match(raw_fb_code) else None

                # Строгий whitelist полей — без user_id, username, email, ip, token, system_prompt
                parsed.append(
                    {
                        "rating": item_rating,
                        "model": item_model,
                        "prompt": prompt_text,
                        "response": response_text,
                        "response_chars": resp_chars,
                        "created_at": created_at,
                        "lang": item_lang,
                        "device_type": item_device,
                        "os": raw_os,
                        "browser": raw_browser,
                        "web_search_used": web_used,
                        "has_attachments": has_att,
                        "response_time_ms": rt_ms,
                        "reasoning_mode": item_rm,
                        "thinking_level": item_tl,
                        "router_used": router_used,
                        "memory_used": memory_used,
                        "is_regenerated": is_regen,
                        "fallback_or_warning": fb_code,
                    }
                )
    except OSError:
        return {"items": [], "total": 0, "truncated": False, "models": [], "reasoning_modes": []}

    parsed.reverse()

    filtered: list[dict[str, Any]] = []
    for item in parsed:
        if rating_filter in {"up", "down"} and item["rating"] != rating_filter:
            continue
        if model_filter and item["model"] != model_filter:
            continue
        if device_filter in {"desktop", "mobile", "tablet", "unknown"} and item["device_type"] != device_filter:
            continue
        if reasoning_filter in _VALID_REASONING_MODES and item["reasoning_mode"] != reasoning_filter:
            continue
        if search_filter:
            if (
                search_filter not in item["prompt"].lower()
                and search_filter not in item["response"].lower()
            ):
                continue
        filtered.append(item)

    total = len(filtered)
    page_items = filtered[safe_offset : safe_offset + safe_limit]
    return {
        "items": page_items,
        "total": total,
        "truncated": truncated,
        "models": sorted(models_seen),
        "reasoning_modes": sorted(reasoning_seen),
    }
