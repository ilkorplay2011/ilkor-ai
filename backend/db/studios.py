"""Хранилище серверных проектов студий Presentation Studio (slides) и Chart Studio (charts)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.db.core import (
    _connect,
    _for_update_clause,
    _utc_now_iso,
)

VALID_STUDIO_TYPES = frozenset({"slides", "charts"})
MAX_STUDIO_PROJECT_BYTES = 4 * 1024 * 1024  # 4 МБ на проект (с запасом под embedded PNG)
MAX_STUDIO_PROJECTS_PER_USER = 50
MAX_STUDIO_PROJECT_TITLE_CHARS = 200
MAX_STUDIO_PROJECT_ID_CHARS = 128


def _row_to_studio_meta(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "studio_type": str(row["studio_type"]),
        "title": str(row["title"] or ""),
        "size_bytes": int(row["size_bytes"] or 0),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def list_studio_projects(
    user_id: int,
    studio_type: str,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Возвращает список метаданных проектов пользователя для указанной студии (без data_json)."""
    if studio_type not in VALID_STUDIO_TYPES:
        raise ValueError("invalid_studio_type")
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, studio_type, title, size_bytes, created_at, updated_at
            FROM studio_projects
            WHERE user_id = ? AND studio_type = ?
            ORDER BY updated_at DESC, id DESC;
            """,
            (int(user_id), studio_type),
        ).fetchall()
        return [_row_to_studio_meta(r) for r in rows]
    finally:
        conn.close()


def get_studio_project(
    user_id: int,
    studio_type: str,
    project_id: str,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Возвращает полный проект пользователя (с разобранным data и data_json) или None."""
    if studio_type not in VALID_STUDIO_TYPES:
        raise ValueError("invalid_studio_type")
    clean_id = str(project_id or "").strip()
    if not clean_id:
        return None
    conn = _connect(db_path)
    try:
        row = conn.execute(
            """
            SELECT id, studio_type, title, data_json, size_bytes, created_at, updated_at
            FROM studio_projects
            WHERE id = ? AND user_id = ? AND studio_type = ?;
            """,
            (clean_id, int(user_id), studio_type),
        ).fetchone()
        if row is None:
            return None
        meta = _row_to_studio_meta(row)
        raw_json = str(row["data_json"] or "{}")
        try:
            parsed_data = json.loads(raw_json)
        except Exception:
            parsed_data = {}
        meta["data"] = parsed_data
        meta["data_json"] = raw_json
        return meta
    finally:
        conn.close()


def upsert_studio_project(
    user_id: int,
    studio_type: str,
    project_id: str,
    title: str,
    data_json: str,
    *,
    max_bytes: int = MAX_STUDIO_PROJECT_BYTES,
    max_projects: int = MAX_STUDIO_PROJECTS_PER_USER,
    db_path: Path | str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Создаёт или обновляет проект студии владельца с контролем прав, размера и лимита числа проектов."""
    if studio_type not in VALID_STUDIO_TYPES:
        raise ValueError("invalid_studio_type")
    clean_id = str(project_id or "").strip()
    if not clean_id or len(clean_id) > MAX_STUDIO_PROJECT_ID_CHARS:
        raise ValueError("invalid_project_id")

    raw_json = str(data_json or "")
    size_bytes = len(raw_json.encode("utf-8"))
    if size_bytes > int(max_bytes):
        raise ValueError("studio_project_too_large")

    clean_title = " ".join(str(title or "").split())[:MAX_STUDIO_PROJECT_TITLE_CHARS]
    now_iso = _utc_now_iso()

    conn = _connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        # Блокируем строку пользователя на PG для сериализации проверки лимита проектов
        user_row = conn.execute(
            f"SELECT id FROM users WHERE id = ?{_for_update_clause(conn)};",
            (int(user_id),),
        ).fetchone()
        if user_row is None:
            conn.rollback()
            raise ValueError("user_not_found")

        existing = conn.execute(
            f"SELECT id, user_id, studio_type, created_at FROM studio_projects WHERE id = ?{_for_update_clause(conn)};",
            (clean_id,),
        ).fetchone()

        if existing is not None:
            if int(existing["user_id"]) != int(user_id) or str(existing["studio_type"]) != studio_type:
                conn.rollback()
                raise ValueError("studio_project_not_found")
            conn.execute(
                """
                UPDATE studio_projects
                SET title = ?, data_json = ?, size_bytes = ?, updated_at = ?
                WHERE id = ? AND user_id = ? AND studio_type = ?;
                """,
                (clean_title, raw_json, size_bytes, now_iso, clean_id, int(user_id), studio_type),
            )
            created_at = str(existing["created_at"])
            created = False
        else:
            count_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM studio_projects WHERE user_id = ? AND studio_type = ?;",
                (int(user_id), studio_type),
            ).fetchone()
            if int(count_row["cnt"]) >= int(max_projects):
                conn.rollback()
                raise ValueError("studio_project_limit_reached")

            try:
                conn.execute(
                    """
                    INSERT INTO studio_projects (
                        id, user_id, studio_type, title, data_json, size_bytes, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        clean_id,
                        int(user_id),
                        studio_type,
                        clean_title,
                        raw_json,
                        size_bytes,
                        now_iso,
                        now_iso,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                conn.rollback()
                raise ValueError("studio_project_not_found") from exc
            created_at = now_iso
            created = True

        conn.commit()
        return (
            {
                "id": clean_id,
                "studio_type": studio_type,
                "title": clean_title,
                "size_bytes": size_bytes,
                "created_at": created_at,
                "updated_at": now_iso,
            },
            created,
        )
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def delete_studio_project(
    user_id: int,
    studio_type: str,
    project_id: str,
    db_path: Path | str | None = None,
) -> bool:
    """Удаляет проект студии, проверяя принадлежность пользователю."""
    if studio_type not in VALID_STUDIO_TYPES:
        raise ValueError("invalid_studio_type")
    clean_id = str(project_id or "").strip()
    if not clean_id:
        return False
    conn = _connect(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM studio_projects WHERE id = ? AND user_id = ? AND studio_type = ?;",
                (clean_id, int(user_id), studio_type),
            )
            return cur.rowcount > 0
    finally:
        conn.close()
