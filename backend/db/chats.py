"""Папки, чаты, сообщения, поиск, перегенерация, история для LLM и оценки."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import uuid
from pathlib import Path

from config import (
    FLASH_MODEL_ID,
    MAX_LLM_HISTORY_ATTACHMENT_CHARS,
    MAX_LLM_HISTORY_MESSAGES,
    MAX_LLM_HISTORY_TOTAL_CHARS,
    MAX_LLM_LATEST_ATTACHMENT_CHARS,
    MAX_LLM_SINGLE_MESSAGE_CHARS,
    MODELS,
    resolve_model_id,
)
from backend.db.core import (
    _UNSET,
    _connect,
    _immediate_tx,
    _utc_now_iso,
)

FOLDER_COLOR_PRESETS = ("indigo", "sky", "emerald", "amber", "rose", "violet", "slate")


def _normalize_folder_color(color: str | None) -> str:
    clean = str(color or "").strip().lower()
    return clean if clean in FOLDER_COLOR_PRESETS else "indigo"


# ==============================================================================
# ЧАТЫ И СООБЩЕНИЯ (ИЗОЛИРОВАНЫ ПО user_id)
# ==============================================================================
def derive_chat_title(text: str) -> str:
    """Формирует аккуратный заголовок чата из первого сообщения пользователя."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean:
        return "Новый чат"
    return f"{clean[:42]}…" if len(clean) > 42 else clean


def _deserialize_json(raw_value: str | None, default):
    if not raw_value:
        return default
    try:
        return json.loads(raw_value)
    except ValueError:
        return default


def _sanitize_attachments_for_ui(raw_attachments: list | None) -> list[dict]:
    if not isinstance(raw_attachments, list):
        return []
    cleaned: list[dict] = []
    for item in raw_attachments:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "filename": item.get("filename", "file"),
                "extension": item.get("extension", ""),
                "mime_type": item.get("mime_type", ""),
                "is_image": bool(item.get("is_image", False)),
                "size_bytes": item.get("size_bytes", 0),
                "char_count": item.get("char_count", 0),
                "truncated": bool(item.get("truncated", False)),
                "files_inside": item.get("files_inside") or [],
            }
        )
    return cleaned


def normalize_legacy_model_meta(raw_meta: dict | None) -> dict | None:
    """Приводит сохранённую в БД метку модели к чистому формату Ilkor AI Flash/Pro."""
    if not isinstance(raw_meta, dict):
        return raw_meta
    from config import MODELS, resolve_model_id

    meta = dict(raw_meta)
    meta.pop("ollama_model", None)
    raw_model = str(meta.get("model") or "").strip()
    canonical = resolve_model_id(raw_model)
    model_info = MODELS.get(canonical) or {}

    meta["model"] = canonical
    if model_info:
        meta["name"] = str(model_info.get("name") or canonical)
        meta["badge"] = str(model_info.get("badge") or canonical)
        meta["icon"] = str(model_info.get("icon") or meta.get("icon") or "")
        meta["color"] = str(model_info.get("color") or meta.get("color") or "flash")
        meta["supports_thinking"] = bool(model_info.get("supports_thinking", False))
    return meta


def _normalize_message_variants(row: sqlite3.Row) -> tuple[list[dict], int]:
    """Возвращает нормализованный список вариантов ответа ассистента и активный индекс."""
    role = str(row["role"] or "")
    if role != "assistant":
        return [], 0

    keys = set(row.keys())
    raw_variants = _deserialize_json(row["variants"], None) if "variants" in keys else None
    raw_active = row["active_variant_index"] if "active_variant_index" in keys else 0

    variants: list[dict] = []
    if isinstance(raw_variants, list):
        for item in raw_variants:
            if not isinstance(item, dict):
                continue
            v_meta = normalize_legacy_model_meta(item.get("model_meta"))
            v_sources = item.get("sources")
            variants.append(
                {
                    "content": str(item.get("content") or ""),
                    "model_meta": v_meta,
                    "sources": v_sources if isinstance(v_sources, list) else [],
                    "error": item.get("error"),
                    "created_at": str(item.get("created_at") or row["created_at"] or ""),
                }
            )

    if not variants:
        variants = [
            {
                "content": str(row["content"] or ""),
                "model_meta": normalize_legacy_model_meta(_deserialize_json(row["model_meta"], None)),
                "sources": _deserialize_json(row["sources"], []),
                "error": row["error"],
                "created_at": str(row["created_at"] or ""),
            }
        ]

    try:
        active_idx = int(raw_active or 0)
    except (TypeError, ValueError):
        active_idx = 0
    if active_idx < 0 or active_idx >= len(variants):
        active_idx = len(variants) - 1
    return variants, active_idx


def _row_to_message(row: sqlite3.Row) -> dict:
    raw_attachments = _deserialize_json(row["attachments"], [])
    variants, active_idx = _normalize_message_variants(row)
    return {
        "id": row["id"],
        "chat_id": row["chat_id"],
        "role": row["role"],
        "content": row["content"],
        "model_meta": normalize_legacy_model_meta(_deserialize_json(row["model_meta"], None)),
        "sources": _deserialize_json(row["sources"], []),
        "attachments": _sanitize_attachments_for_ui(raw_attachments),
        "feedback": row["feedback"],
        "error": row["error"],
        "variants": variants,
        "active_variant_index": active_idx,
        "created_at": row["created_at"],
    }


def _row_to_folder(row: sqlite3.Row) -> dict:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "name": row["name"],
        "color": _normalize_folder_color(row["color"]),
        "system_prompt": row["system_prompt"] or "",
        "sort_order": int(row["sort_order"] or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "chat_count": int(row["chat_count"] or 0) if "chat_count" in keys else 0,
    }


def list_folders(user_id: int, db_path: Path | None = None) -> list[dict]:
    """Возвращает список папок-проектов пользователя с количеством диалогов в каждой."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                f.id,
                f.name,
                f.color,
                f.system_prompt,
                f.sort_order,
                f.created_at,
                f.updated_at,
                COUNT(c.id) AS chat_count
            FROM chat_folders f
            LEFT JOIN chats c ON c.folder_id = f.id AND c.user_id = f.user_id
            WHERE f.user_id = ?
            GROUP BY f.id
            ORDER BY f.sort_order ASC, f.created_at ASC;
            """,
            (user_id,),
        ).fetchall()
        return [_row_to_folder(row) for row in rows]
    finally:
        conn.close()


def get_folder(folder_id: str, user_id: int, db_path: Path | None = None) -> dict | None:
    """Возвращает папку пользователя по ID или None."""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT
                f.id,
                f.name,
                f.color,
                f.system_prompt,
                f.sort_order,
                f.created_at,
                f.updated_at,
                COUNT(c.id) AS chat_count
            FROM chat_folders f
            LEFT JOIN chats c ON c.folder_id = f.id AND c.user_id = f.user_id
            WHERE f.id = ? AND f.user_id = ?
            GROUP BY f.id;
            """,
            (folder_id, user_id),
        ).fetchone()
        return _row_to_folder(row) if row is not None else None
    finally:
        conn.close()


def create_folder(
    user_id: int,
    name: str,
    color: str = "indigo",
    system_prompt: str = "",
    sort_order: int | None = None,
    db_path: Path | None = None,
) -> dict:
    """Создаёт папку-проект пользователя в SQLite."""
    clean_name = re.sub(r"\s+", " ", (name or "")).strip()[:60]
    if not clean_name:
        raise ValueError("empty_name")
    clean_color = _normalize_folder_color(color)
    clean_prompt = str(system_prompt or "").strip()[:4000]
    folder_id = str(uuid.uuid4())
    now = _utc_now_iso()

    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            if sort_order is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next_order FROM chat_folders WHERE user_id = ?;",
                    (user_id,),
                ).fetchone()
                next_order = int(row["next_order"] or 0) if row is not None else 0
            else:
                next_order = int(sort_order)

            conn.execute(
                """
                INSERT INTO chat_folders (
                    id, user_id, name, color, system_prompt, sort_order, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (folder_id, user_id, clean_name, clean_color, clean_prompt, next_order, now, now),
            )
    finally:
        conn.close()

    return {
        "id": folder_id,
        "name": clean_name,
        "color": clean_color,
        "system_prompt": clean_prompt,
        "sort_order": next_order,
        "created_at": now,
        "updated_at": now,
        "chat_count": 0,
    }


def update_folder(
    folder_id: str,
    user_id: int,
    *,
    name: object = _UNSET,
    color: object = _UNSET,
    system_prompt: object = _UNSET,
    sort_order: object = _UNSET,
    db_path: Path | None = None,
) -> dict | None:
    """Обновляет название, цвет, инструкцию или порядок папки пользователя."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            existing = conn.execute(
                "SELECT id, name, color, system_prompt, sort_order FROM chat_folders WHERE id = ? AND user_id = ?;",
                (folder_id, user_id),
            ).fetchone()
            if existing is None:
                return None

            next_name = existing["name"]
            if name is not _UNSET:
                clean_name = re.sub(r"\s+", " ", str(name or "")).strip()[:60]
                if not clean_name:
                    raise ValueError("empty_name")
                next_name = clean_name

            next_color = (
                _normalize_folder_color(str(color or ""))
                if color is not _UNSET
                else _normalize_folder_color(existing["color"])
            )
            next_prompt = (
                str(system_prompt or "").strip()[:4000]
                if system_prompt is not _UNSET
                else (existing["system_prompt"] or "")
            )
            next_order = (
                int(sort_order)
                if sort_order is not _UNSET and sort_order is not None
                else int(existing["sort_order"] or 0)
            )
            now = _utc_now_iso()
            conn.execute(
                """
                UPDATE chat_folders
                SET name = ?, color = ?, system_prompt = ?, sort_order = ?, updated_at = ?
                WHERE id = ? AND user_id = ?;
                """,
                (next_name, next_color, next_prompt, next_order, now, folder_id, user_id),
            )
        refreshed = conn.execute(
            """
            SELECT
                f.id,
                f.name,
                f.color,
                f.system_prompt,
                f.sort_order,
                f.created_at,
                f.updated_at,
                COUNT(c.id) AS chat_count
            FROM chat_folders f
            LEFT JOIN chats c ON c.folder_id = f.id AND c.user_id = f.user_id
            WHERE f.id = ? AND f.user_id = ?
            GROUP BY f.id;
            """,
            (folder_id, user_id),
        ).fetchone()
        return _row_to_folder(refreshed) if refreshed is not None else None
    finally:
        conn.close()


def delete_folder(
    folder_id: str,
    user_id: int,
    db_path: Path | None = None,
) -> bool:
    """Удаляет папку пользователя; чаты внутри сохраняются и переходят в общий список."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute(
                "UPDATE chats SET folder_id = NULL WHERE folder_id = ? AND user_id = ?;",
                (folder_id, user_id),
            )
            cursor = conn.execute(
                "DELETE FROM chat_folders WHERE id = ? AND user_id = ?;",
                (folder_id, user_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()
def get_chat_folder_system_prompt(
    chat_id: str,
    user_id: int,
    db_path: Path | None = None,
) -> tuple[str | None, str | None]:
    """Возвращает (folder_name, system_prompt), если чат относится к папке с непустой инструкцией."""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT f.name AS folder_name, f.system_prompt AS folder_system_prompt
            FROM chats c
            JOIN chat_folders f ON f.id = c.folder_id AND f.user_id = c.user_id
            WHERE c.id = ? AND c.user_id = ?;
            """,
            (chat_id, user_id),
        ).fetchone()
        if row is None:
            return None, None
        prompt = str(row["folder_system_prompt"] or "").strip()
        if not prompt:
            return None, None
        return str(row["folder_name"] or "").strip() or None, prompt
    finally:
        conn.close()


def list_chats(user_id: int, db_path: Path | None = None) -> list[dict]:
    """Возвращает список чатов конкретного пользователя (сначала закреплённые)."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                c.id,
                c.title,
                c.is_pinned,
                c.folder_id,
                c.share_id,
                c.is_shared,
                c.shared_at,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM chats c
            LEFT JOIN messages m ON m.chat_id = c.id
            WHERE c.user_id = ?
            GROUP BY c.id
            ORDER BY c.is_pinned DESC, c.updated_at DESC, c.created_at DESC;
            """,
            (user_id,),
        ).fetchall()
        return [
            {
                "id": row["id"],
                "title": row["title"],
                "is_pinned": bool(row["is_pinned"]),
                "folder_id": row["folder_id"],
                "share_id": row["share_id"],
                "is_shared": bool(row["is_shared"]),
                "shared_at": row["shared_at"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "message_count": int(row["message_count"]),
            }
            for row in rows
        ]
    finally:
        conn.close()


_SEARCH_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>\s*", re.IGNORECASE | re.DOTALL)
_SEARCH_THINK_TAG_RE = re.compile(r"</?think>", re.IGNORECASE)


def _escape_like_pattern(value: str) -> str:
    """Экранирует спецсимволы SQLite LIKE (\\, %, _) для безопасного поиска подстроки."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_search_snippet(raw_text: str, query: str, max_len: int = 76) -> str:
    """Формирует компактный сниппет (~60–80 символов) вокруг найденной подстроки без тегов <think>."""
    source = str(raw_text or "")
    q_clean = " ".join((query or "").split())
    without_think = " ".join(_SEARCH_THINK_BLOCK_RE.sub(" ", source).split())
    if q_clean and q_clean.casefold() in without_think.casefold():
        clean = without_think
    else:
        clean = " ".join(_SEARCH_THINK_TAG_RE.sub(" ", source).split())

    if not clean:
        return ""
    if len(clean) <= max_len:
        return clean

    idx = clean.casefold().find(q_clean.casefold()) if q_clean else -1
    if idx < 0:
        return clean[: max_len - 1].rstrip() + "…"

    match_len = len(q_clean)
    context_budget = max(16, max_len - match_len)
    start = max(0, idx - (context_budget // 2))
    end = min(len(clean), start + max_len)
    if end == len(clean):
        start = max(0, end - max_len)

    if start > 0:
        next_space = clean.find(" ", start)
        if 0 <= next_space < idx and (idx - next_space) >= 4:
            start = next_space + 1
    if end < len(clean):
        prev_space = clean.rfind(" ", idx + match_len, end)
        if prev_space > idx + match_len:
            end = prev_space

    fragment = clean[start:end].strip()
    if start > 0:
        fragment = f"…{fragment}"
    if end < len(clean):
        fragment = f"{fragment}…"
    return fragment


def search_chats(
    user_id: int,
    query: str | None,
    db_path: Path | None = None,
) -> list[dict]:
    """Ищет чаты user_id по заголовку и тексту сообщений (сначала совпадения в заголовке, затем по updated_at)."""
    clean_q = (query or "").strip()
    if not clean_q:
        return list_chats(user_id, db_path)

    like_pattern = f"%{_escape_like_pattern(clean_q.casefold())}%"
    conn = _connect(db_path)
    try:
        conn.create_function("LOWER", 1, lambda s: "" if s is None else str(s).casefold())
        rows = conn.execute(
            """
            SELECT
                c.id,
                c.title,
                c.is_pinned,
                c.folder_id,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count,
                CASE WHEN LOWER(c.title) LIKE ? ESCAPE '\\' THEN 1 ELSE 0 END AS title_match
            FROM chats c
            LEFT JOIN messages m ON m.chat_id = c.id
            WHERE c.user_id = ?
              AND (
                  LOWER(c.title) LIKE ? ESCAPE '\\'
                  OR EXISTS (
                      SELECT 1
                      FROM messages m2
                      WHERE m2.chat_id = c.id
                        AND m2.role IN ('user', 'assistant')
                        AND LOWER(m2.content) LIKE ? ESCAPE '\\'
                  )
              )
            GROUP BY c.id
            ORDER BY title_match DESC, c.updated_at DESC, c.created_at DESC;
            """,
            (like_pattern, user_id, like_pattern, like_pattern),
        ).fetchall()

        if not rows:
            return []

        chat_ids = [row["id"] for row in rows]
        placeholders = ",".join("?" for _ in chat_ids)
        msg_rows = conn.execute(
            f"""
            SELECT chat_id, content
            FROM messages
            WHERE chat_id IN ({placeholders})
              AND role IN ('user', 'assistant')
              AND LOWER(content) LIKE ? ESCAPE '\\'
            ORDER BY id DESC;
            """,
            [*chat_ids, like_pattern],
        ).fetchall()

        snippet_by_chat: dict[str, str] = {}
        for m_row in msg_rows:
            cid = m_row["chat_id"]
            if cid not in snippet_by_chat:
                snippet_by_chat[cid] = _build_search_snippet(m_row["content"], clean_q)

        results: list[dict] = []
        for row in rows:
            cid = row["id"]
            snippet = snippet_by_chat.get(cid)
            results.append(
                {
                    "id": cid,
                    "title": row["title"],
                    "is_pinned": bool(row["is_pinned"]),
                    "folder_id": row["folder_id"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "message_count": int(row["message_count"]),
                    "match_in_title": bool(row["title_match"]),
                    "match_in_message": snippet is not None,
                    "snippet": snippet,
                }
            )
        return results
    finally:
        conn.close()


def create_chat(
    user_id: int,
    title: str = "Новый чат",
    db_path: Path | None = None,
    folder_id: str | None = None,
) -> dict:
    """Создаёт новый пустой чат для пользователя в SQLite."""
    clean_title = re.sub(r"\s+", " ", (title or "")).strip()[:100] or "Новый чат"
    clean_folder_id = str(folder_id).strip() if folder_id is not None and str(folder_id).strip() else None
    chat_id = str(uuid.uuid4())
    now = _utc_now_iso()

    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            if clean_folder_id is not None:
                folder_row = conn.execute(
                    "SELECT id FROM chat_folders WHERE id = ? AND user_id = ?;",
                    (clean_folder_id, user_id),
                ).fetchone()
                if folder_row is None:
                    raise ValueError("folder_not_found")
            conn.execute(
                """
                INSERT INTO chats (id, user_id, title, is_pinned, folder_id, created_at, updated_at)
                VALUES (?, ?, ?, 0, ?, ?, ?);
                """,
                (chat_id, user_id, clean_title, clean_folder_id, now, now),
            )
    finally:
        conn.close()

    return {
        "id": chat_id,
        "title": clean_title,
        "is_pinned": False,
        "folder_id": clean_folder_id,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }


def get_chat(
    chat_id: str,
    user_id: int,
    db_path: Path | None = None,
) -> dict | None:
    """Возвращает чат и всю его изолированную историю сообщений, если он принадлежит user_id."""
    conn = _connect(db_path)
    try:
        chat_row = conn.execute(
            """
            SELECT id, title, is_pinned, folder_id, share_id, is_shared, shared_at, created_at, updated_at
            FROM chats
            WHERE id = ? AND user_id = ?;
            """,
            (chat_id, user_id),
        ).fetchone()
        if chat_row is None:
            return None

        msg_rows = conn.execute(
            """
            SELECT id, chat_id, role, content, model_meta, sources, attachments, feedback, error, variants, active_variant_index, created_at
            FROM messages
            WHERE chat_id = ?
            ORDER BY id ASC;
            """,
            (chat_id,),
        ).fetchall()

        return {
            "id": chat_row["id"],
            "title": chat_row["title"],
            "is_pinned": bool(chat_row["is_pinned"]),
            "folder_id": chat_row["folder_id"],
            "share_id": chat_row["share_id"],
            "is_shared": bool(chat_row["is_shared"]),
            "shared_at": chat_row["shared_at"],
            "created_at": chat_row["created_at"],
            "updated_at": chat_row["updated_at"],
            "messages": [_row_to_message(row) for row in msg_rows],
        }
    finally:
        conn.close()


def update_chat(
    chat_id: str,
    user_id: int,
    *,
    title: object = _UNSET,
    folder_id: object = _UNSET,
    db_path: Path | None = None,
) -> dict | None:
    """Обновляет заголовок и/или папку (folder_id) чата пользователя."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            existing = conn.execute(
                "SELECT id, title, is_pinned, folder_id, created_at, updated_at FROM chats WHERE id = ? AND user_id = ?;",
                (chat_id, user_id),
            ).fetchone()
            if existing is None:
                return None

            next_title = existing["title"]
            next_updated = existing["updated_at"]
            if title is not _UNSET:
                clean_title = re.sub(r"\s+", " ", str(title or "")).strip()[:100]
                if not clean_title:
                    return None
                next_title = clean_title
                next_updated = _utc_now_iso()

            next_folder_id = existing["folder_id"]
            if folder_id is not _UNSET:
                if folder_id is None or str(folder_id).strip() == "":
                    next_folder_id = None
                else:
                    clean_folder_id = str(folder_id).strip()
                    folder_row = conn.execute(
                        "SELECT id FROM chat_folders WHERE id = ? AND user_id = ?;",
                        (clean_folder_id, user_id),
                    ).fetchone()
                    if folder_row is None:
                        raise ValueError("folder_not_found")
                    next_folder_id = clean_folder_id

            conn.execute(
                """
                UPDATE chats
                SET title = ?, folder_id = ?, updated_at = ?
                WHERE id = ? AND user_id = ?;
                """,
                (next_title, next_folder_id, next_updated, chat_id, user_id),
            )

        row = conn.execute(
            "SELECT id, title, is_pinned, folder_id, created_at, updated_at FROM chats WHERE id = ? AND user_id = ?;",
            (chat_id, user_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "is_pinned": bool(row["is_pinned"]),
            "folder_id": row["folder_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def rename_chat(
    chat_id: str,
    user_id: int,
    title: str,
    db_path: Path | None = None,
) -> dict | None:
    """Переименовывает чат пользователя."""
    return update_chat(chat_id, user_id, title=title, db_path=db_path)


def toggle_pin_chat(
    chat_id: str,
    user_id: int,
    db_path: Path | None = None,
) -> dict | None:
    """Переключает закрепление чата пользователя (is_pinned) без изменения updated_at."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            cursor = conn.execute(
                """
                UPDATE chats
                SET is_pinned = CASE WHEN is_pinned = 1 THEN 0 ELSE 1 END
                WHERE id = ? AND user_id = ?;
                """,
                (chat_id, user_id),
            )
            if cursor.rowcount == 0:
                return None

        row = conn.execute(
            "SELECT id, title, is_pinned, folder_id, created_at, updated_at FROM chats WHERE id = ? AND user_id = ?;",
            (chat_id, user_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "is_pinned": bool(row["is_pinned"]),
            "folder_id": row["folder_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


def delete_chat(
    chat_id: str,
    user_id: int,
    db_path: Path | None = None,
) -> bool:
    """Удаляет чат пользователя, все его сообщения и очищает ссылки source_chat_id в памяти."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            owner_row = conn.execute(
                "SELECT 1 FROM chats WHERE id = ? AND user_id = ?;",
                (chat_id, user_id),
            ).fetchone()
            if owner_row is None:
                return False
            conn.execute(
                "UPDATE global_memory SET source_chat_id = NULL WHERE source_chat_id = ? AND user_id = ?;",
                (chat_id, user_id),
            )
            conn.execute("DELETE FROM messages WHERE chat_id = ?;", (chat_id,))
            cursor = conn.execute(
                "DELETE FROM chats WHERE id = ? AND user_id = ?;",
                (chat_id, user_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def enable_chat_share(
    chat_id: str,
    user_id: int,
    db_path: Path | str | None = None,
) -> dict | None:
    """Включает публичный доступ к чату по короткой ссылке (только для владельца)."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                "SELECT id, share_id, is_shared, shared_at FROM chats WHERE id = ? AND user_id = ?;",
                (chat_id, user_id),
            ).fetchone()
            if row is None:
                return None

            existing_share_id = str(row["share_id"] or "").strip()
            if existing_share_id and bool(row["is_shared"]):
                return {
                    "chat_id": row["id"],
                    "share_id": existing_share_id,
                    "is_shared": True,
                    "shared_at": row["shared_at"],
                    "url": f"/s/{existing_share_id}",
                }

            now = _utc_now_iso()
            new_share_id = ""
            for _ in range(5):
                candidate = secrets.token_urlsafe(8)
                conflict = conn.execute(
                    "SELECT 1 FROM chats WHERE share_id = ?;",
                    (candidate,),
                ).fetchone()
                if conflict is None:
                    new_share_id = candidate
                    break
            if not new_share_id:
                new_share_id = secrets.token_urlsafe(12)

            conn.execute(
                """
                UPDATE chats
                SET share_id = ?, is_shared = 1, shared_at = ?
                WHERE id = ? AND user_id = ?;
                """,
                (new_share_id, now, chat_id, user_id),
            )
            return {
                "chat_id": row["id"],
                "share_id": new_share_id,
                "is_shared": True,
                "shared_at": now,
                "url": f"/s/{new_share_id}",
            }
    finally:
        conn.close()


def disable_chat_share(
    chat_id: str,
    user_id: int,
    db_path: Path | str | None = None,
) -> bool:
    """Отключает публичный доступ к чату и аннулирует ссылку (только для владельца)."""
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            cursor = conn.execute(
                """
                UPDATE chats
                SET is_shared = 0, share_id = NULL, shared_at = NULL
                WHERE id = ? AND user_id = ?;
                """,
                (chat_id, user_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def get_shared_chat_by_share_id(
    share_id: str,
    db_path: Path | str | None = None,
) -> dict | None:
    """Возвращает публичную read-only проекцию расшаренного чата без приватных данных пользователя."""
    clean_share_id = str(share_id or "").strip()
    if not clean_share_id or len(clean_share_id) > 64:
        return None
    conn = _connect(db_path)
    try:
        chat_row = conn.execute(
            """
            SELECT id, title, share_id, shared_at, created_at, updated_at
            FROM chats
            WHERE share_id = ? AND is_shared = 1;
            """,
            (clean_share_id,),
        ).fetchone()
        if chat_row is None:
            return None

        msg_rows = conn.execute(
            """
            SELECT id, role, content, model_meta, sources, created_at
            FROM messages
            WHERE chat_id = ? AND role IN ('user', 'assistant')
            ORDER BY id ASC;
            """,
            (chat_row["id"],),
        ).fetchall()

        public_messages: list[dict] = []
        for row in msg_rows:
            role = str(row["role"] or "")
            raw_content = str(row["content"] or "")
            content = (
                _strip_history_think_blocks(raw_content)
                if role == "assistant"
                else raw_content
            )
            raw_sources = _deserialize_json(row["sources"], [])
            safe_sources: list[dict] = []
            if isinstance(raw_sources, list):
                for src in raw_sources:
                    if not isinstance(src, dict):
                        continue
                    url = str(src.get("url") or "").strip()
                    if not url.lower().startswith(("http://", "https://")):
                        continue
                    safe_sources.append(
                        {
                            "title": str(src.get("title") or url)[:180],
                            "url": url,
                            "domain": str(src.get("domain") or "")[:120],
                        }
                    )
            model_meta = normalize_legacy_model_meta(_deserialize_json(row["model_meta"], None))
            model_name = (
                str(model_meta.get("name") or "")
                if isinstance(model_meta, dict)
                else ""
            )
            public_messages.append(
                {
                    "id": int(row["id"]),
                    "role": role,
                    "content": content,
                    "model_name": model_name,
                    "sources": safe_sources,
                    "created_at": row["created_at"],
                }
            )

        return {
            "share_id": chat_row["share_id"],
            "title": chat_row["title"],
            "shared_at": chat_row["shared_at"],
            "created_at": chat_row["created_at"],
            "updated_at": chat_row["updated_at"],
            "messages": public_messages,
        }
    finally:
        conn.close()


def add_message(
    chat_id: str,
    role: str,
    content: str,
    model_meta: dict | None = None,
    sources: list[dict] | None = None,
    error: str | None = None,
    attachments: list[dict] | None = None,
    system_prompt: str | None = None,
    db_path: Path | None = None,
    *,
    ignore_missing_chat: bool = False,
    prior_variants: list[dict] | None = None,
    restore_prior_only: bool = False,
) -> dict | None:
    """Добавляет сообщение в конкретный чат и обновляет время изменения чата."""
    now = _utc_now_iso()
    normalized_meta = normalize_legacy_model_meta(model_meta) if model_meta is not None else None
    effective_content = content
    effective_sources = sources or []
    effective_error = error

    variants_list: list[dict] = []
    active_variant_index = 0
    variants_json: str | None = None
    if role == "assistant":
        if prior_variants:
            for prev in prior_variants:
                if isinstance(prev, dict):
                    variants_list.append(
                        {
                            "content": str(prev.get("content") or ""),
                            "model_meta": normalize_legacy_model_meta(prev.get("model_meta")),
                            "sources": prev.get("sources") if isinstance(prev.get("sources"), list) else [],
                            "error": prev.get("error"),
                            "created_at": str(prev.get("created_at") or now),
                        }
                    )
        if restore_prior_only and variants_list:
            last_prev = variants_list[-1]
            effective_content = str(last_prev.get("content") or "")
            normalized_meta = normalize_legacy_model_meta(last_prev.get("model_meta"))
            effective_sources = last_prev.get("sources") if isinstance(last_prev.get("sources"), list) else []
            effective_error = last_prev.get("error")
        else:
            variants_list.append(
                {
                    "content": effective_content,
                    "model_meta": normalized_meta,
                    "sources": effective_sources,
                    "error": effective_error,
                    "created_at": now,
                }
            )
        active_variant_index = len(variants_list) - 1
        variants_json = json.dumps(variants_list, ensure_ascii=False)

    meta_json = json.dumps(normalized_meta, ensure_ascii=False) if normalized_meta is not None else None
    sources_json = json.dumps(effective_sources, ensure_ascii=False) if effective_sources else None
    attachments_json = json.dumps(attachments, ensure_ascii=False) if attachments else None

    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            if ignore_missing_chat:
                exists = conn.execute(
                    "SELECT 1 FROM chats WHERE id = ?;",
                    (chat_id,),
                ).fetchone()
                if exists is None:
                    return None
            cursor = conn.execute(
                """
                INSERT INTO messages (
                    chat_id, role, content, model_meta, sources, error, attachments, system_prompt,
                    variants, active_variant_index, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    chat_id,
                    role,
                    effective_content,
                    meta_json,
                    sources_json,
                    effective_error,
                    attachments_json,
                    system_prompt,
                    variants_json,
                    active_variant_index,
                    now,
                ),
            )
            conn.execute(
                "UPDATE chats SET updated_at = ? WHERE id = ?;",
                (now, chat_id),
            )
            message_id = int(cursor.lastrowid)
    finally:
        conn.close()

    return {
        "id": message_id,
        "chat_id": chat_id,
        "role": role,
        "content": effective_content,
        "model_meta": normalized_meta,
        "sources": effective_sources,
        "attachments": attachments or [],
        "feedback": None,
        "error": effective_error,
        "variants": variants_list,
        "active_variant_index": active_variant_index,
        "created_at": now,
    }


def update_message_attachments(
    message_id: int,
    attachments: list[dict],
    db_path: Path | None = None,
) -> None:
    """Обновляет список вложений сообщения (например, сохраняет распознанный текст изображения)."""
    attachments_json = json.dumps(attachments, ensure_ascii=False) if attachments else None
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            conn.execute(
                "UPDATE messages SET attachments = ? WHERE id = ?;",
                (attachments_json, message_id),
            )
    finally:
        conn.close()


def _find_regeneration_plan(
    conn: sqlite3.Connection,
    chat_id: str,
    user_id: int,
    target_message_id: int | None = None,
) -> dict | None:
    """Вычисляет план перегенерации ответа ассистента без дублирования сообщений."""
    chat_row = conn.execute(
        "SELECT id, title FROM chats WHERE id = ? AND user_id = ?;",
        (chat_id, user_id),
    ).fetchone()
    if chat_row is None:
        return None

    rows = conn.execute(
        """
        SELECT id, role, content, attachments, model_meta, sources, error, variants, active_variant_index, created_at
        FROM messages
        WHERE chat_id = ?
        ORDER BY id ASC;
        """,
        (chat_id,),
    ).fetchall()

    delete_from_id: int | None = None
    deleted_ids: list[int] = []
    remaining_rows = list(rows)
    prior_variants: list[dict] = []

    if target_message_id is not None:
        target_idx = next(
            (
                idx
                for idx, row in enumerate(rows)
                if int(row["id"]) == int(target_message_id) and row["role"] == "assistant"
            ),
            None,
        )
        if target_idx is None:
            return {
                "chat_id": str(chat_row["id"]),
                "chat_title": str(chat_row["title"]),
                "error": "Target assistant message for regeneration was not found.",
            }
        prior_variants, _ = _normalize_message_variants(rows[target_idx])
        delete_from_id = int(rows[target_idx]["id"])
        deleted_ids = [int(r["id"]) for r in rows[target_idx:]]
        remaining_rows = list(rows[:target_idx])
    elif rows and rows[-1]["role"] == "assistant":
        prior_variants, _ = _normalize_message_variants(rows[-1])
        delete_from_id = int(rows[-1]["id"])
        deleted_ids = [int(rows[-1]["id"])]
        remaining_rows = list(rows[:-1])

    last_user_row = next(
        (row for row in reversed(remaining_rows) if row["role"] == "user"),
        None,
    )
    if last_user_row is None:
        return {
            "chat_id": str(chat_row["id"]),
            "chat_title": str(chat_row["title"]),
            "error": "No user message found to regenerate a response for.",
        }

    user_atts = _deserialize_json(last_user_row["attachments"], [])
    return {
        "chat_id": str(chat_row["id"]),
        "chat_title": str(chat_row["title"]),
        "error": None,
        "delete_from_id": delete_from_id,
        "deleted_ids": deleted_ids,
        "prior_variants": prior_variants,
        "last_user_message": {
            "id": int(last_user_row["id"]),
            "content": str(last_user_row["content"] or ""),
            "has_attachments": bool(user_atts),
        },
    }


def peek_regeneration_target(
    chat_id: str,
    user_id: int,
    target_message_id: int | None = None,
    db_path: Path | None = None,
) -> dict | None:
    """Проверяет возможность перегенерации (без изменения БД до проверок прав и квоты)."""
    conn = _connect(db_path)
    try:
        return _find_regeneration_plan(conn, chat_id, user_id, target_message_id)
    finally:
        conn.close()


def prepare_chat_for_regeneration(
    chat_id: str,
    user_id: int,
    target_message_id: int | None = None,
    db_path: Path | None = None,
) -> dict | None:
    """Удаляет целевой ответ ассистента (и устаревший хвост после него) перед повторной генерацией."""
    now = _utc_now_iso()
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            plan = _find_regeneration_plan(conn, chat_id, user_id, target_message_id)
            if plan is None or plan.get("error"):
                return plan
            delete_from_id = plan.get("delete_from_id")
            if delete_from_id is not None:
                conn.execute(
                    "DELETE FROM messages WHERE chat_id = ? AND id >= ?;",
                    (chat_id, int(delete_from_id)),
                )
                conn.execute(
                    "UPDATE chats SET updated_at = ? WHERE id = ?;",
                    (now, chat_id),
                )
            return plan
    finally:
        conn.close()


def set_message_active_variant(
    message_id: int,
    variant_index: int,
    user_id: int,
    db_path: Path | str | None = None,
) -> dict | None:
    """Переключает активный вариант ответа ассистента и синхронизирует content/model_meta/sources."""
    now = _utc_now_iso()
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                """
                SELECT m.id, m.chat_id, m.role, m.content, m.model_meta, m.sources,
                       m.attachments, m.feedback, m.error, m.variants, m.active_variant_index, m.created_at
                FROM messages m
                JOIN chats c ON c.id = m.chat_id
                WHERE m.id = ? AND c.user_id = ? AND m.role = 'assistant';
                """,
                (message_id, user_id),
            ).fetchone()
            if row is None:
                return None

            variants, _ = _normalize_message_variants(row)
            if variant_index < 0 or variant_index >= len(variants):
                raise ValueError("invalid_variant_index")

            chosen = variants[variant_index]
            meta_json = (
                json.dumps(chosen.get("model_meta"), ensure_ascii=False)
                if chosen.get("model_meta")
                else None
            )
            sources_json = (
                json.dumps(chosen.get("sources"), ensure_ascii=False)
                if chosen.get("sources")
                else None
            )
            variants_json = json.dumps(variants, ensure_ascii=False)

            conn.execute(
                """
                UPDATE messages
                SET content = ?,
                    model_meta = ?,
                    sources = ?,
                    error = ?,
                    variants = ?,
                    active_variant_index = ?
                WHERE id = ?;
                """,
                (
                    str(chosen.get("content") or ""),
                    meta_json,
                    sources_json,
                    chosen.get("error"),
                    variants_json,
                    int(variant_index),
                    message_id,
                ),
            )
            conn.execute(
                "UPDATE chats SET updated_at = ? WHERE id = ?;",
                (now, row["chat_id"]),
            )
            refreshed = conn.execute(
                """
                SELECT id, chat_id, role, content, model_meta, sources,
                       attachments, feedback, error, variants, active_variant_index, created_at
                FROM messages
                WHERE id = ?;
                """,
                (message_id,),
            ).fetchone()
            return _row_to_message(refreshed) if refreshed is not None else None
    finally:
        conn.close()


def edit_user_message_and_truncate(
    message_id: int,
    new_content: str,
    user_id: int,
    db_path: Path | str | None = None,
) -> dict | None:
    """Обновляет текст сообщения пользователя и удаляет все сообщения после него в этом чате."""
    clean_content = str(new_content or "").strip()
    if not clean_content:
        raise ValueError("empty_content")

    now = _utc_now_iso()
    conn = _connect(db_path)
    try:
        with _immediate_tx(conn):
            row = conn.execute(
                """
                SELECT m.id, m.chat_id, m.role
                FROM messages m
                JOIN chats c ON c.id = m.chat_id
                WHERE m.id = ? AND c.user_id = ? AND m.role = 'user';
                """,
                (message_id, user_id),
            ).fetchone()
            if row is None:
                return None

            chat_id = str(row["chat_id"])
            conn.execute(
                "UPDATE messages SET content = ? WHERE id = ?;",
                (clean_content, message_id),
            )
            del_cur = conn.execute(
                "DELETE FROM messages WHERE chat_id = ? AND id > ?;",
                (chat_id, message_id),
            )
            deleted_after = max(0, int(del_cur.rowcount or 0))
            conn.execute(
                "UPDATE chats SET updated_at = ? WHERE id = ?;",
                (now, chat_id),
            )
            refreshed = conn.execute(
                """
                SELECT id, chat_id, role, content, model_meta, sources,
                       attachments, feedback, error, variants, active_variant_index, created_at
                FROM messages
                WHERE id = ?;
                """,
                (message_id,),
            ).fetchone()
            return {
                "chat_id": chat_id,
                "message": _row_to_message(refreshed),
                "deleted_after_count": deleted_after,
            }
    finally:
        conn.close()


_HISTORY_THINK_BLOCK_RE = re.compile(
    r"<(?:think|thinking|thought)>.*?</(?:think|thinking|thought)>\s*",
    re.IGNORECASE | re.DOTALL,
)
_HISTORY_OPEN_THINK_RE = re.compile(r"<(?:think|thinking|thought)>", re.IGNORECASE)
_HISTORY_CLOSE_THINK_RE = re.compile(r"</(?:think|thinking|thought)>\s*", re.IGNORECASE)
_HISTORY_STRAY_THINK_RE = re.compile(r"</?(?:think|thinking|thought)>", re.IGNORECASE)
_STOPPED_PLACEHOLDER_TEXT = "_Генерация остановлена пользователем._"


def _strip_history_think_blocks(text: str) -> str:
    """Очищает исторические ответы ассистента от блоков <think> перед повторной отправкой в LLM."""
    if not text:
        return ""
    cleaned = _HISTORY_THINK_BLOCK_RE.sub("", text)
    open_match = _HISTORY_OPEN_THINK_RE.search(cleaned)
    if open_match:
        cleaned = cleaned[: open_match.start()]
    close_match = _HISTORY_CLOSE_THINK_RE.search(cleaned)
    if close_match:
        cleaned = cleaned[close_match.end() :]
    return _HISTORY_STRAY_THINK_RE.sub("", cleaned).strip()


def trim_dialog_history_for_llm(
    messages: list[dict],
    *,
    max_messages: int = MAX_LLM_HISTORY_MESSAGES,
    max_total_chars: int = MAX_LLM_HISTORY_TOTAL_CHARS,
    max_single_chars: int = MAX_LLM_SINGLE_MESSAGE_CHARS,
) -> list[dict]:
    """Ограничивает историю диалога скользящим окном под OLLAMA_NUM_CTX, сохраняя свежий ход."""
    if not messages:
        return []

    normalized: list[dict] = []
    for msg in messages:
        role = str(msg.get("role") or "").strip()
        if role not in ("user", "assistant"):
            continue
        raw_content = str(msg.get("content") or "")
        if role == "assistant":
            raw_content = _strip_history_think_blocks(raw_content)
            if not raw_content or raw_content == _STOPPED_PLACEHOLDER_TEXT:
                continue
        if not raw_content.strip():
            continue
        if max_single_chars > 0 and len(raw_content) > max_single_chars:
            raw_content = (
                raw_content[:max_single_chars].rstrip()
                + "\n[... сообщение сокращено по лимиту контекста ...]"
            )
        cloned = dict(msg)
        cloned["role"] = role
        cloned["content"] = raw_content
        normalized.append(cloned)

    if not normalized:
        return []

    selected_reversed: list[dict] = []
    used_chars = 0
    for idx, item in enumerate(reversed(normalized)):
        if max_messages > 0 and len(selected_reversed) >= max_messages:
            break
        item_len = len(item["content"])
        if idx == 0:
            # Всегда сохраняем самое последнее сообщение пользователя/диалога
            selected_reversed.append(item)
            used_chars += item_len
            continue
        if max_total_chars > 0 and used_chars + item_len > max_total_chars:
            remaining = max_total_chars - used_chars
            if remaining >= 400 and len(selected_reversed) < 2:
                clipped = dict(item)
                clipped["content"] = (
                    "…" + item["content"][-(remaining - 1) :].lstrip()
                )
                selected_reversed.append(clipped)
            break
        selected_reversed.append(item)
        used_chars += item_len

    selected_reversed.reverse()
    return selected_reversed


def get_chat_history_for_llm(
    chat_id: str,
    db_path: Path | None = None,
    *,
    user_id: int | None = None,
) -> list[dict]:
    """Возвращает изолированную историю сообщений ТОЛЬКО указанного чата для LLM с учётом бюджета контекста."""
    fetch_limit = max(int(MAX_LLM_HISTORY_MESSAGES) * 3, 60)
    conn = _connect(db_path)
    try:
        if user_id is not None:
            rows = conn.execute(
                """
                SELECT m.role, m.content, m.attachments, m.error
                FROM messages m
                JOIN chats c ON c.id = m.chat_id
                WHERE m.chat_id = ? AND c.user_id = ?
                ORDER BY m.id DESC
                LIMIT ?;
                """,
                (chat_id, user_id, fetch_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT role, content, attachments, error
                FROM messages
                WHERE chat_id = ?
                ORDER BY id DESC
                LIMIT ?;
                """,
                (chat_id, fetch_limit),
            ).fetchall()
        rows = list(reversed(rows))

        last_user_row_idx = -1
        for idx in range(len(rows) - 1, -1, -1):
            if rows[idx]["role"] == "user":
                last_user_row_idx = idx
                break

        history: list[dict] = []
        for idx, row in enumerate(rows):
            role = row["role"]
            content = str(row["content"] or "")
            raw_attachments = _deserialize_json(row["attachments"], [])
            if role == "assistant":
                if row["error"] and not content.strip():
                    continue
                content = _strip_history_think_blocks(content)
                if not content or content == _STOPPED_PLACEHOLDER_TEXT:
                    continue
            elif not content.strip() and not raw_attachments:
                continue

            if role == "user" and isinstance(raw_attachments, list) and raw_attachments:
                att_budget = (
                    MAX_LLM_LATEST_ATTACHMENT_CHARS
                    if idx == last_user_row_idx
                    else MAX_LLM_HISTORY_ATTACHMENT_CHARS
                )
                file_blocks = []
                for att in raw_attachments:
                    if not isinstance(att, dict) or att_budget <= 0:
                        continue
                    fname = str(att.get("filename", "file"))
                    extracted = str(att.get("extracted_text", "")).strip()
                    if not extracted:
                        continue
                    if len(extracted) > att_budget:
                        extracted = (
                            extracted[:att_budget].rstrip()
                            + "\n[... вложение сокращено по бюджету окна контекста ...]"
                        )
                    att_budget -= len(extracted)
                    prefix = "Изображение" if att.get("is_image") else "Прикреплённый файл"
                    file_blocks.append(f"[{prefix}: {fname}]\n{extracted}")
                if file_blocks:
                    content = f"{content}\n\n" + "\n\n".join(file_blocks)

            history.append({"role": role, "content": content})
        return trim_dialog_history_for_llm(history)
    finally:
        conn.close()


def get_message_for_feedback(
    message_id: int,
    user_id: int,
    db_path: Path | None = None,
) -> dict | None:
    """Возвращает пару запрос/ответ по message_id для обезличенной оценки в датасет."""
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT m.id, m.chat_id, m.content, m.model_meta, m.system_prompt, m.feedback, m.sources, m.variants
            FROM messages m
            JOIN chats c ON c.id = m.chat_id
            WHERE m.id = ? AND c.user_id = ? AND m.role = 'assistant';
            """,
            (message_id, user_id),
        ).fetchone()
        if row is None:
            return None

        prev_user = conn.execute(
            """
            SELECT content, attachments
            FROM messages
            WHERE chat_id = ? AND id < ? AND role = 'user'
            ORDER BY id DESC
            LIMIT 1;
            """,
            (row["chat_id"], message_id),
        ).fetchone()

        model_meta = _deserialize_json(row["model_meta"], {}) or {}
        sources_list = _deserialize_json(row["sources"], []) or []
        variants_list = _deserialize_json(row["variants"], []) or []
        prev_attachments = (
            _deserialize_json(prev_user["attachments"], []) or [] if prev_user else []
        )
        raw_rt = model_meta.get("response_time_ms")
        if raw_rt is None:
            raw_rt = model_meta.get("duration_ms")
        if raw_rt is None:
            raw_rt = model_meta.get("total_duration_ms")
        response_time_ms: int | None = None
        if isinstance(raw_rt, (int, float)) and raw_rt >= 0:
            response_time_ms = int(round(raw_rt))

        raw_t_level = model_meta.get("effective_thinking_level") or model_meta.get("thinking_level")
        t_enabled = model_meta.get("thinking_enabled")
        if isinstance(raw_t_level, str) and raw_t_level.strip().lower() in {"high", "medium", "low", "auto", "off"}:
            thinking_level: str | None = raw_t_level.strip().lower()
        elif t_enabled is False:
            thinking_level = "off"
        else:
            thinking_level = None

        raw_rm = str(model_meta.get("reasoning_mode") or "").strip().lower()
        valid_rm = {"thinking_high", "thinking_medium", "thinking_low", "thinking", "instant", "fast", "standard", "unknown"}
        if raw_rm in valid_rm:
            reasoning_mode = raw_rm
        elif t_enabled is True:
            reasoning_mode = (
                f"thinking_{thinking_level}"
                if thinking_level in {"low", "medium", "high"}
                else "thinking"
            )
        elif t_enabled is False:
            m_id = str(model_meta.get("model") or "").strip().lower()
            if "flash-lite" in m_id:
                reasoning_mode = "instant"
            elif m_id == "ilkor-flash" or m_id == "ilkor-ai-flash":
                reasoning_mode = "fast"
            else:
                reasoning_mode = "standard"
        else:
            reasoning_mode = "unknown"

        if "router_used" in model_meta and model_meta.get("router_used") is not None:
            router_used: bool | None = bool(model_meta.get("router_used"))
        elif model_meta.get("mode") in {"auto", "manual"}:
            router_used = model_meta.get("mode") == "auto"
        else:
            router_used = None

        memory_used: bool | None = (
            bool(model_meta.get("memory_used"))
            if "memory_used" in model_meta and model_meta.get("memory_used") is not None
            else None
        )
        is_regenerated = bool(model_meta.get("is_regenerated")) or len(variants_list) > 1

        raw_fb_code = str(model_meta.get("fallback_or_warning") or "").strip().lower()
        fallback_or_warning = (
            raw_fb_code
            if raw_fb_code and re.match(r"^[a-z0-9_]{1,48}$", raw_fb_code)
            else None
        )

        return {
            "id": int(row["id"]),
            "chat_id": row["chat_id"],
            "model_meta": model_meta,
            "system_prompt": row["system_prompt"] or "",
            "response": row["content"] or "",
            "prompt": (prev_user["content"] if prev_user else "") or "",
            "feedback": row["feedback"],
            "web_search_used": bool(sources_list),
            "has_attachments": bool(prev_attachments),
            "response_time_ms": response_time_ms,
            "reasoning_mode": reasoning_mode,
            "thinking_level": thinking_level,
            "router_used": router_used,
            "memory_used": memory_used,
            "is_regenerated": is_regenerated,
            "fallback_or_warning": fallback_or_warning,
        }
    finally:
        conn.close()


def set_message_feedback(
    message_id: int,
    user_id: int,
    rating: str,
    db_path: Path | None = None,
) -> bool:
    """Сохраняет оценку сообщения в SQLite, проверяя владельца чата."""
    conn = _connect(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """
                UPDATE messages
                SET feedback = ?
                WHERE id = ?
                  AND EXISTS (
                      SELECT 1 FROM chats c WHERE c.id = messages.chat_id AND c.user_id = ?
                  );
                """,
                (rating, message_id, user_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()
