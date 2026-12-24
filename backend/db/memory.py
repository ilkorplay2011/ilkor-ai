"""Глобальная долгосрочная память пользователя (таблица global_memory)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from backend.db.core import _connect, _immediate_tx, _utc_now_iso

# ==============================================================================
# ГЛОБАЛЬНАЯ ПАМЯТЬ ПОЛЬЗОВАТЕЛЯ
# ==============================================================================
def list_memory_facts(user_id: int, db_path: Path | None = None) -> list[dict]:
    """Возвращает сохранённые факты глобальной памяти пользователя."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, user_id, fact, category, source_chat_id, created_at
            FROM global_memory
            WHERE user_id = ?
            ORDER BY id DESC;
            """,
            (user_id,),
        ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "user_id": int(row["user_id"]),
                "fact": row["fact"],
                "category": row["category"],
                "source_chat_id": row["source_chat_id"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    finally:
        conn.close()


def add_memory_fact(
    user_id: int,
    fact: str,
    category: str = "general",
    source_chat_id: str | None = None,
    db_path: Path | None = None,
) -> dict | None:
    """Добавляет факт в глобальную память с дедупликацией без учёта регистра."""
    clean_fact = re.sub(r"\s+", " ", (fact or "")).strip()[:240]
    if not clean_fact:
        return None
    clean_cat = (category or "general").strip().lower()[:32] or "general"
    now = _utc_now_iso()

    conn = _connect(db_path)
    try:
        try:
            with _immediate_tx(conn):
                existing_rows = conn.execute(
                    "SELECT fact FROM global_memory WHERE user_id = ?;",
                    (user_id,),
                ).fetchall()
                normalized_new = clean_fact.lower()
                for existing in existing_rows:
                    if str(existing["fact"] or "").strip().lower() == normalized_new:
                        return None

                if source_chat_id is not None:
                    owns_chat = conn.execute(
                        "SELECT 1 FROM chats WHERE id = ? AND user_id = ?;",
                        (source_chat_id, user_id),
                    ).fetchone()
                    if owns_chat is None:
                        source_chat_id = None

                cursor = conn.execute(
                    """
                    INSERT INTO global_memory (user_id, fact, category, source_chat_id, created_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (user_id, clean_fact, clean_cat, source_chat_id, now),
                )
                fact_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError:
            return None
    finally:
        conn.close()

    return {
        "id": fact_id,
        "user_id": user_id,
        "fact": clean_fact,
        "category": clean_cat,
        "source_chat_id": source_chat_id,
        "created_at": now,
    }


def delete_memory_fact(
    fact_id: int,
    user_id: int,
    db_path: Path | None = None,
) -> bool:
    """Удаляет один факт из глобальной памяти пользователя."""
    conn = _connect(db_path)
    try:
        with conn:
            cursor = conn.execute(
                "DELETE FROM global_memory WHERE id = ? AND user_id = ?;",
                (fact_id, user_id),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def clear_memory_facts(user_id: int, db_path: Path | None = None) -> int:
    """Полностью очищает глобальную память указанного пользователя."""
    conn = _connect(db_path)
    try:
        with conn:
            cursor = conn.execute(
                "DELETE FROM global_memory WHERE user_id = ?;",
                (user_id,),
            )
            return int(cursor.rowcount)
    finally:
        conn.close()
