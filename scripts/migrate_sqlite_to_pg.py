#!/usr/bin/env python3
"""Безопасный идемпотентный перенос данных из SQLite (database.db) в PostgreSQL.

Примеры запуска:
    python scripts/migrate_sqlite_to_pg.py --sqlite database.db --pg postgresql://ilkor:pass@127.0.0.1:5432/ilkor_ai
    docker compose run --rm -v ./database.db:/tmp/database.db:ro web python scripts/migrate_sqlite_to_pg.py --sqlite /tmp/database.db
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.db.core import _SESSION_HASH_RE, hash_session_token, init_db  # noqa: E402
from config import get_database_url, get_db_path, is_postgres_url  # noqa: E402

try:
    import psycopg
except ImportError:
    psycopg = None  # type: ignore[assignment]


SERIAL_TABLES: tuple[str, ...] = (
    "users",
    "promo_codes",
    "promo_redemptions",
    "global_memory",
    "messages",
    "admin_logs",
)

# Спецификация таблиц в строгом порядке внешних ключей:
# (имя_таблицы, [(имя_колонки, значение_по_умолчанию), ...])
TABLE_SPECS: list[tuple[str, list[tuple[str, Any]]]] = [
    (
        "users",
        [
            ("id", None),
            ("username", ""),
            ("username_lower", ""),
            ("password_hash", ""),
            ("role", "user"),
            ("plan", "free"),
            ("daily_count", 0),
            ("quota_reset_at", None),
            ("created_at", ""),
            ("plan_updated_at", None),
            ("email", None),
            ("subscription_expires_at", None),
            ("custom_daily_limit", None),
            ("custom_model_limits_json", None),
            ("allow_pro", None),
            ("allow_web_search", 1),
            ("allow_file_upload", 1),
            ("is_blocked", 0),
            ("last_active_at", None),
            ("last_device", None),
        ],
    ),
    (
        "app_settings",
        [
            ("key", ""),
            ("value", ""),
            ("updated_at", ""),
        ],
    ),
    (
        "sessions",
        [
            ("token", ""),
            ("user_id", None),
            ("session_id", None),
            ("user_agent", None),
            ("device_label", None),
            ("ip_address", None),
            ("last_seen_at", None),
            ("created_at", ""),
            ("expires_at", ""),
        ],
    ),
    (
        "promo_codes",
        [
            ("id", None),
            ("code", ""),
            ("plan", "pro"),
            ("duration_days", None),
            ("max_uses", 1),
            ("used_count", 0),
            ("expires_at", None),
            ("created_by", None),
            ("created_at", ""),
        ],
    ),
    (
        "promo_redemptions",
        [
            ("id", None),
            ("promo_id", None),
            ("user_id", None),
            ("redeemed_at", ""),
        ],
    ),
    (
        "user_model_daily_usage",
        [
            ("user_id", None),
            ("model_id", ""),
            ("usage_date", ""),
            ("request_count", 0),
            ("updated_at", ""),
        ],
    ),
    (
        "chat_folders",
        [
            ("id", ""),
            ("user_id", None),
            ("name", ""),
            ("color", "indigo"),
            ("system_prompt", ""),
            ("sort_order", 0),
            ("created_at", ""),
            ("updated_at", ""),
        ],
    ),
    (
        "chats",
        [
            ("id", ""),
            ("user_id", None),
            ("title", "Новый чат"),
            ("is_pinned", 0),
            ("folder_id", None),
            ("share_id", None),
            ("is_shared", 0),
            ("shared_at", None),
            ("created_at", ""),
            ("updated_at", ""),
        ],
    ),
    (
        "messages",
        [
            ("id", None),
            ("chat_id", ""),
            ("role", "user"),
            ("content", ""),
            ("model_meta", None),
            ("sources", None),
            ("error", None),
            ("attachments", None),
            ("system_prompt", None),
            ("feedback", None),
            ("variants", None),
            ("active_variant_index", 0),
            ("created_at", ""),
        ],
    ),
    (
        "global_memory",
        [
            ("id", None),
            ("user_id", None),
            ("fact", ""),
            ("category", "general"),
            ("source_chat_id", None),
            ("created_at", ""),
        ],
    ),
    (
        "studio_projects",
        [
            ("id", ""),
            ("user_id", None),
            ("studio_type", "slides"),
            ("title", ""),
            ("data_json", "{}"),
            ("size_bytes", 0),
            ("created_at", ""),
            ("updated_at", ""),
        ],
    ),
    (
        "security_events",
        [
            ("id", None),
            ("user_id", None),
            ("event_type", ""),
            ("device_label", None),
            ("ip_address", None),
            ("created_at", ""),
        ],
    ),
    (
        "admin_logs",
        [
            ("id", None),
            ("admin_id", None),
            ("admin_username", ""),
            ("action", ""),
            ("target_type", ""),
            ("target_id", None),
            ("details", None),
            ("ip", ""),
            ("created_at", ""),
        ],
    ),
]


def _open_sqlite_readonly(sqlite_path: Path) -> sqlite3.Connection:
    """Открывает SQLite безопасно (в режиме read-only, если возможно, чтобы не трогать исходник)."""
    uri = f"file:{sqlite_path.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=30.0)
    except sqlite3.OperationalError:
        conn = sqlite3.connect(str(sqlite_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def _sqlite_existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table';").fetchall()
    return {str(row["name"]) for row in rows}


def _read_sqlite_rows(
    conn: sqlite3.Connection,
    table_name: str,
    col_specs: list[tuple[str, Any]],
) -> list[dict[str, Any]]:
    """Читает строки из SQLite с подстановкой дефолтов для отсутствующих колонок старой схемы."""
    available = {
        str(row["name"])
        for row in conn.execute(f"PRAGMA table_info({table_name});").fetchall()
    }
    select_cols = [col for col, _ in col_specs if col in available]
    if not select_cols:
        return []

    order_col = "id" if "id" in available else select_cols[0]
    sql = f"SELECT {', '.join(select_cols)} FROM {table_name} ORDER BY {order_col} ASC;"
    raw_rows = conn.execute(sql).fetchall()

    normalized: list[dict[str, Any]] = []
    for raw in raw_rows:
        item: dict[str, Any] = {}
        for col, default_val in col_specs:
            if col in available:
                val = raw[col]
                item[col] = default_val if (val is None and default_val is not None) else val
            else:
                item[col] = default_val
        normalized.append(item)
    return normalized


def _normalize_row(
    table_name: str,
    row: dict[str, Any],
    *,
    valid_user_ids: set[int],
    valid_promo_ids: set[int],
    valid_folder_ids: set[str],
    valid_chat_ids: set[str],
) -> dict[str, Any] | None:
    """Приводит старые значения к актуальной схеме и отбрасывает битые ссылки внешних ключей."""
    now_iso = datetime.now(timezone.utc).isoformat()
    out = dict(row)

    if table_name == "users":
        if str(out.get("role") or "").strip().lower() not in ("admin", "user"):
            out["role"] = "user"
        if str(out.get("plan") or "").strip().lower() not in ("free", "pro"):
            out["plan"] = "free"
        if not out.get("username_lower"):
            out["username_lower"] = str(out.get("username") or "").strip().lower()
        if not out.get("created_at"):
            out["created_at"] = now_iso
        return out

    if table_name == "app_settings":
        if out.get("key") in ("friend_daily_limit", "user_daily_limit"):
            return None
        if not out.get("updated_at"):
            out["updated_at"] = now_iso
        return out

    if table_name == "sessions":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        raw_tok = str(out.get("token") or "").strip()
        if not raw_tok:
            return None
        if not _SESSION_HASH_RE.match(raw_tok):
            out["token"] = hash_session_token(raw_tok)
        return out

    if table_name == "promo_codes":
        cb = out.get("created_by")
        if cb is not None and int(cb) not in valid_user_ids:
            out["created_by"] = None
        if str(out.get("plan") or "").strip().lower() not in ("free", "pro"):
            out["plan"] = "pro"
        return out

    if table_name == "promo_redemptions":
        pid = out.get("promo_id")
        uid = out.get("user_id")
        if pid is None or uid is None:
            return None
        if int(pid) not in valid_promo_ids or int(uid) not in valid_user_ids:
            return None
        return out

    if table_name == "user_model_daily_usage":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        return out

    if table_name == "chat_folders":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        return out

    if table_name == "chats":
        uid = out.get("user_id")
        if uid is not None and int(uid) not in valid_user_ids:
            return None
        fid = out.get("folder_id")
        if fid is not None and str(fid) not in valid_folder_ids:
            out["folder_id"] = None
        return out

    if table_name == "messages":
        cid = out.get("chat_id")
        if not cid or str(cid) not in valid_chat_ids:
            return None
        if str(out.get("role") or "") not in ("user", "assistant", "system"):
            return None
        return out

    if table_name == "global_memory":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        return out

    if table_name == "studio_projects":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        if str(out.get("studio_type") or "") not in ("slides", "charts"):
            return None
        if not str(out.get("id") or "").strip():
            return None
        return out

    if table_name == "security_events":
        uid = out.get("user_id")
        if uid is None or int(uid) not in valid_user_ids:
            return None
        if not str(out.get("event_type") or "").strip():
            return None
        return out

    if table_name == "admin_logs":
        aid = out.get("admin_id")
        if aid is not None and int(aid) not in valid_user_ids:
            out["admin_id"] = None
        return out

    return out


def migrate_sqlite_to_postgres(
    sqlite_path: Path,
    pg_url: str,
    *,
    dry_run: bool = False,
    abort_if_nonempty: bool = False,
) -> dict[str, dict[str, int]]:
    """Переносит все таблицы из SQLite в PostgreSQL и синхронизирует sequences."""
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Файл SQLite не найден: {sqlite_path}")
    if not dry_run and not is_postgres_url(pg_url):
        raise ValueError(
            "Укажите корректный PostgreSQL URL через --pg или переменную DATABASE_URL "
            "(начинается с postgresql:// или postgres://)."
        )

    sqlite_conn = _open_sqlite_readonly(sqlite_path)
    try:
        existing_tables = _sqlite_existing_tables(sqlite_conn)
        raw_data: dict[str, list[dict[str, Any]]] = {}
        for table_name, col_specs in TABLE_SPECS:
            if table_name in existing_tables:
                raw_data[table_name] = _read_sqlite_rows(sqlite_conn, table_name, col_specs)
            else:
                raw_data[table_name] = []
    finally:
        sqlite_conn.close()

    if dry_run:
        stats: dict[str, dict[str, int]] = {}
        for table_name, _ in TABLE_SPECS:
            count = len(raw_data.get(table_name, []))
            stats[table_name] = {"source": count, "inserted": 0, "skipped": 0}
        return stats

    if psycopg is None:
        raise RuntimeError(
            "Пакет psycopg не установлен. Установите зависимости: pip install -r requirements.txt"
        )

    # 1. Гарантируем наличие всей схемы таблиц, внешних ключей и индексов в PostgreSQL
    init_db(pg_url)

    stats = {}
    with psycopg.connect(pg_url, connect_timeout=15) as pg_conn:
        with pg_conn.cursor() as cur:
            if abort_if_nonempty:
                cur.execute("SELECT COUNT(*) FROM users;")
                existing_users = int(cur.fetchone()[0])
                if existing_users > 0:
                    raise RuntimeError(
                        f"Целевая PostgreSQL БД уже содержит пользователей ({existing_users}). "
                        "Запустите без --abort-if-nonempty для идемпотентного дозаполнения (ON CONFLICT DO NOTHING)."
                    )

            # Предзагружаем уже существующие ID в PostgreSQL (для безопасных повторных запусков)
            cur.execute("SELECT id FROM users;")
            valid_user_ids: set[int] = {int(r[0]) for r in cur.fetchall()}
            cur.execute("SELECT id FROM promo_codes;")
            valid_promo_ids: set[int] = {int(r[0]) for r in cur.fetchall()}
            cur.execute("SELECT id FROM chat_folders;")
            valid_folder_ids: set[str] = {str(r[0]) for r in cur.fetchall()}
            cur.execute("SELECT id FROM chats;")
            valid_chat_ids: set[str] = {str(r[0]) for r in cur.fetchall()}

            for table_name, col_specs in TABLE_SPECS:
                cols = [col for col, _ in col_specs]
                placeholders = ", ".join(["%s"] * len(cols))
                insert_sql = (
                    f"INSERT INTO {table_name} ({', '.join(cols)}) "
                    f"VALUES ({placeholders}) ON CONFLICT DO NOTHING;"
                )

                source_rows = raw_data.get(table_name, [])
                inserted = 0
                skipped = 0

                for raw_row in source_rows:
                    clean_row = _normalize_row(
                        table_name,
                        raw_row,
                        valid_user_ids=valid_user_ids,
                        valid_promo_ids=valid_promo_ids,
                        valid_folder_ids=valid_folder_ids,
                        valid_chat_ids=valid_chat_ids,
                    )
                    if clean_row is None:
                        skipped += 1
                        continue

                    values = tuple(clean_row[col] for col in cols)
                    cur.execute(insert_sql, values)
                    if cur.rowcount == 1:
                        inserted += 1
                        # Обновляем множество валидных родительских ID только для реально вставленных строк
                        if table_name == "users" and clean_row.get("id") is not None:
                            valid_user_ids.add(int(clean_row["id"]))
                        elif table_name == "promo_codes" and clean_row.get("id") is not None:
                            valid_promo_ids.add(int(clean_row["id"]))
                        elif table_name == "chat_folders" and clean_row.get("id"):
                            valid_folder_ids.add(str(clean_row["id"]))
                        elif table_name == "chats" and clean_row.get("id"):
                            valid_chat_ids.add(str(clean_row["id"]))
                    else:
                        skipped += 1

                stats[table_name] = {
                    "source": len(source_rows),
                    "inserted": inserted,
                    "skipped": skipped,
                }

            # Отмечаем, что токены сессий гарантированно захэшированы SHA-256
            cur.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES ('sessions_token_sha256_migrated', '1', %s)
                ON CONFLICT (key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at;
                """,
                (datetime.now(timezone.utc).isoformat(),),
            )

            # Синхронизируем PostgreSQL sequences для всех автоинкрементных таблиц
            for seq_table in SERIAL_TABLES:
                cur.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence(%s, 'id'),
                        COALESCE((SELECT MAX(id) FROM {seq_table}), 1),
                        (SELECT COUNT(*) > 0 FROM {seq_table})
                    );
                    """,
                    (seq_table,),
                )

        pg_conn.commit()

    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Одноразовый идемпотентный перенос данных Ilkor AI из SQLite в PostgreSQL."
    )
    parser.add_argument(
        "--sqlite",
        type=Path,
        default=get_db_path(),
        help="Путь к исходному файлу SQLite (по умолчанию database.db или ILKOR_DB_PATH).",
    )
    parser.add_argument(
        "--pg",
        "--database-url",
        dest="pg_url",
        default=get_database_url(),
        help="Строка подключения PostgreSQL (по умолчанию берётся из DATABASE_URL).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Только прочитать SQLite и показать количество строк без записи в PostgreSQL.",
    )
    parser.add_argument(
        "--abort-if-nonempty",
        action="store_true",
        help="Прервать выполнение с ошибкой, если в целевой PostgreSQL уже есть пользователи.",
    )
    args = parser.parse_args(argv)

    mode_label = "DRY-RUN" if args.dry_run else "MIGRATE"
    print(f"[{mode_label}] Источник SQLite: {args.sqlite}")
    if not args.dry_run:
        safe_target = (args.pg_url or "").split("@")[-1]
        print(f"[{mode_label}] Целевой PostgreSQL: ...@{safe_target}")

    stats = migrate_sqlite_to_postgres(
        args.sqlite,
        args.pg_url,
        dry_run=args.dry_run,
        abort_if_nonempty=args.abort_if_nonempty,
    )

    print("\nТаблица                    | Источник | Перенесено | Пропущено")
    print("---------------------------+----------+------------+----------")
    total_src = 0
    total_ins = 0
    total_skip = 0
    for table_name, _ in TABLE_SPECS:
        row = stats[table_name]
        total_src += row["source"]
        total_ins += row["inserted"]
        total_skip += row["skipped"]
        print(
            f"{table_name:<26} | {row['source']:>8} | {row['inserted']:>10} | {row['skipped']:>9}"
        )
    print("---------------------------+----------+------------+----------")
    print(f"{'ИТОГО':<26} | {total_src:>8} | {total_ins:>10} | {total_skip:>9}")

    if not args.dry_run:
        print("\nSequences PostgreSQL синхронизированы (users, promo_codes, promo_redemptions, global_memory, messages).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
