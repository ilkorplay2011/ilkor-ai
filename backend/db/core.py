"""Подключение к БД (SQLite по умолчанию или PostgreSQL через DATABASE_URL), инициализация и миграции."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import get_db_path, get_db_target, is_postgres_url

try:
    import psycopg
    from psycopg.pq import TransactionStatus as _PgTransactionStatus
    from psycopg.rows import dict_row as _pg_dict_row
except ImportError:  # pragma: no cover - psycopg опционален для чисто локального SQLite
    psycopg = None  # type: ignore[assignment]
    _PgTransactionStatus = None  # type: ignore[assignment]
    _pg_dict_row = None  # type: ignore[assignment]

try:
    from psycopg_pool import ConnectionPool as _PgConnectionPool  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - fallback на прямое psycopg.connect, если psycopg_pool не установлен
    _PgConnectionPool = None  # type: ignore[assignment]

_PG_POOLS_LOCK = threading.Lock()
_PG_POOLS: dict[str, Any] = {}

_PG_SERIAL_TABLES = frozenset(
    {
        "users",
        "promo_codes",
        "promo_redemptions",
        "global_memory",
        "messages",
        "admin_logs",
        "security_events",
    }
)
_INSERT_TABLE_RE = re.compile(
    r"^\s*INSERT\s+INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)\b",
    re.IGNORECASE,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


_UNSET = object()
_SESSION_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def hash_session_token(token: str) -> str:
    """Возвращает SHA-256 hex-хэш сырого токена сессии для хранения и поиска в SQLite."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse_iso_utc(raw: str | None) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _resolve_db_target(db_path: Path | str | None = None) -> tuple[str, Path | str]:
    """Определяет движок ('postgres' | 'sqlite') и целевой DSN/путь для подключения."""
    if isinstance(db_path, Path):
        return ("sqlite", db_path)
    if isinstance(db_path, str) and db_path.strip():
        raw = db_path.strip()
        if is_postgres_url(raw):
            return ("postgres", raw)
        if raw.lower().startswith("sqlite:///"):
            return ("sqlite", Path(raw[10:]))
        return ("sqlite", Path(raw))
    target = get_db_target()
    if isinstance(target, str) and is_postgres_url(target):
        return ("postgres", target)
    return ("sqlite", Path(target))


def _translate_sql_for_pg(sql: str) -> str:
    """Конвертирует SQLite-плейсхолдеры `?` в PostgreSQL `%s` с экранированием `%`."""
    out: list[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if in_single:
            if ch == "'":
                out.append(ch)
                if i + 1 < n and sql[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                in_single = False
            elif ch == "%":
                out.append("%%")
            else:
                out.append(ch)
        elif in_double:
            if ch == '"':
                out.append(ch)
                if i + 1 < n and sql[i + 1] == '"':
                    out.append('"')
                    i += 2
                    continue
                in_double = False
            elif ch == "%":
                out.append("%%")
            else:
                out.append(ch)
        else:
            if ch == "'":
                in_single = True
                out.append(ch)
            elif ch == '"':
                in_double = True
                out.append(ch)
            elif ch == "?":
                out.append("%s")
            elif ch == "%":
                out.append("%%")
            else:
                out.append(ch)
        i += 1
    return "".join(out)


def _append_returning_id_if_needed(pg_sql: str) -> tuple[str, bool]:
    """Добавляет `RETURNING id` к INSERT в таблицы с SERIAL id для совместимости с cursor.lastrowid."""
    match = _INSERT_TABLE_RE.match(pg_sql)
    if not match:
        return pg_sql, False
    table_name = match.group(1).lower()
    if table_name not in _PG_SERIAL_TABLES:
        return pg_sql, False
    if re.search(r"\bRETURNING\b", pg_sql, re.IGNORECASE):
        return pg_sql, False
    stripped = pg_sql.rstrip()
    has_semicolon = stripped.endswith(";")
    body = stripped[:-1].rstrip() if has_semicolon else stripped
    suffix = ";" if has_semicolon else ""
    return f"{body} RETURNING id{suffix}", True


class _PgCursorWrapper:
    """Тонкая обёртка курсора psycopg, совместимая с интерфейсом sqlite3.Cursor."""

    def __init__(
        self,
        *,
        rows: list[dict[str, Any]] | None = None,
        rowcount: int = -1,
        lastrowid: int | None = None,
    ) -> None:
        self._rows = list(rows) if rows is not None else []
        self._index = 0
        self.rowcount = int(rowcount)
        self.lastrowid = lastrowid

    def fetchone(self) -> dict[str, Any] | None:
        if self._index >= len(self._rows):
            return None
        row = self._rows[self._index]
        self._index += 1
        return row

    def fetchall(self) -> list[dict[str, Any]]:
        if self._index >= len(self._rows):
            return []
        rest = self._rows[self._index :]
        self._index = len(self._rows)
        return rest


class _PgConnectionWrapper:
    """Обёртка соединения psycopg v3 с интерфейсом, совместимым со слоем SQLite."""

    is_postgres = True

    def __init__(self, raw_conn: Any, *, pool: Any = None) -> None:
        self._conn = raw_conn
        self._pool = pool
        self._sp_counter = 0

    @property
    def in_transaction(self) -> bool:
        if _PgTransactionStatus is None:
            return False
        return self._conn.info.transaction_status != _PgTransactionStatus.IDLE

    def create_function(self, *_args: Any, **_kwargs: Any) -> None:
        """No-op: PostgreSQL LOWER() поддерживает Unicode из коробки."""

    def execute(self, sql: str, params: Any = None) -> _PgCursorWrapper:
        stripped_upper = sql.strip().upper().rstrip(";")
        if stripped_upper == "BEGIN IMMEDIATE":
            if not self.in_transaction:
                with self._conn.cursor() as cur:
                    cur.execute("BEGIN;")
            return _PgCursorWrapper(rows=[], rowcount=-1, lastrowid=None)

        pg_sql = _translate_sql_for_pg(sql)
        pg_sql, expect_id = _append_returning_id_if_needed(pg_sql)
        pg_params = None if params is None else tuple(params)
        use_savepoint = self.in_transaction and not stripped_upper.startswith(
            ("BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE")
        )
        sp_name: str | None = None
        if use_savepoint:
            self._sp_counter += 1
            sp_name = f"ilkor_sp_{self._sp_counter}"
        try:
            with self._conn.cursor() as cur:
                if sp_name is not None:
                    cur.execute(f"SAVEPOINT {sp_name};")
                cur.execute(pg_sql, pg_params)
                rowcount = cur.rowcount
                lastrowid: int | None = None
                rows: list[dict[str, Any]] = []
                if cur.description is not None:
                    fetched = cur.fetchall()
                    if expect_id:
                        if fetched:
                            lastrowid = int(fetched[0]["id"])
                    else:
                        rows = fetched
                if sp_name is not None:
                    cur.execute(f"RELEASE SAVEPOINT {sp_name};")
                return _PgCursorWrapper(rows=rows, rowcount=rowcount, lastrowid=lastrowid)
        except Exception as exc:
            if sp_name is not None and self.in_transaction:
                try:
                    with self._conn.cursor() as sp_cur:
                        sp_cur.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                        sp_cur.execute(f"RELEASE SAVEPOINT {sp_name};")
                except Exception:
                    pass
            if psycopg is not None and isinstance(exc, psycopg.IntegrityError):
                raise sqlite3.IntegrityError(str(exc)) from exc
            if psycopg is not None and isinstance(exc, psycopg.Error):
                raise sqlite3.OperationalError(str(exc)) from exc
            raise

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._pool is not None:
            try:
                if self.in_transaction:
                    self._conn.rollback()
            except Exception:
                pass
            self._pool.putconn(self._conn)
            return
        self._conn.close()

    def __enter__(self) -> "_PgConnectionWrapper":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()
        return False


def init_pg_pool(
    db_path: Path | str | None = None,
    *,
    min_size: int = 1,
    max_size: int = 10,
) -> Any | None:
    """Инициализирует пул соединений PostgreSQL (psycopg_pool.ConnectionPool) с безопасным fallback."""
    backend, target = _resolve_db_target(db_path)
    if backend != "postgres" or _PgConnectionPool is None or psycopg is None or _pg_dict_row is None:
        return None
    dsn = str(target)
    with _PG_POOLS_LOCK:
        existing = _PG_POOLS.get(dsn)
        if existing is not None:
            return existing
        pool = _PgConnectionPool(
            conninfo=dsn,
            min_size=max(1, int(min_size)),
            max_size=max(1, int(max_size)),
            open=True,
            kwargs={"row_factory": _pg_dict_row, "connect_timeout": 10},
        )
        _PG_POOLS[dsn] = pool
        return pool


def close_pg_pools() -> None:
    """Закрывает все открытые пулы соединений PostgreSQL (вызывается в lifespan shutdown)."""
    with _PG_POOLS_LOCK:
        pools = list(_PG_POOLS.values())
        _PG_POOLS.clear()
    for pool in pools:
        try:
            pool.close()
        except Exception:
            pass


def _connect(db_path: Path | str | None = None) -> Any:
    """Открывает подключение к PostgreSQL (через пул или напрямую) либо к локальной SQLite."""
    backend, target = _resolve_db_target(db_path)
    if backend == "postgres":
        if psycopg is None or _pg_dict_row is None:
            raise RuntimeError(
                "Для работы с PostgreSQL установите пакет psycopg[binary] (pip install -r requirements.txt)."
            )
        dsn = str(target)
        with _PG_POOLS_LOCK:
            pool = _PG_POOLS.get(dsn)
        if pool is not None:
            raw_conn = pool.getconn()
            return _PgConnectionWrapper(raw_conn, pool=pool)
        raw_conn = psycopg.connect(
            dsn,
            row_factory=_pg_dict_row,
            connect_timeout=10,
        )
        return _PgConnectionWrapper(raw_conn)

    sqlite_target = Path(target)
    sqlite_target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(sqlite_target), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


get_connection = _connect


@contextmanager
def _immediate_tx(conn: Any):
    """Выполняет транзакцию записи (BEGIN IMMEDIATE в SQLite / транзакция в PostgreSQL)."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise


def _pg_advisory_xact_lock(conn: Any, lock_id: int) -> None:
    """Берёт транзакционную advisory-блокировку в PostgreSQL (no-op в SQLite)."""
    if getattr(conn, "is_postgres", False):
        conn.execute("SELECT pg_advisory_xact_lock(?);", (int(lock_id),))


def _for_update_clause(conn: Any) -> str:
    """Возвращает ' FOR UPDATE' для PostgreSQL и пустую строку для SQLite."""
    return " FOR UPDATE" if getattr(conn, "is_postgres", False) else ""


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name});").fetchall()
    return {row["name"] for row in rows}


def _init_pg_db(conn: _PgConnectionWrapper) -> None:
    """Создаёт полную схему таблиц, внешних ключей и индексов в PostgreSQL."""
    with conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT NOT NULL,
                username_lower TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
                plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free', 'pro')),
                daily_count INTEGER NOT NULL DEFAULT 0,
                quota_reset_at TEXT,
                created_at TEXT NOT NULL,
                plan_updated_at TEXT,
                email TEXT,
                subscription_expires_at TEXT,
                custom_daily_limit INTEGER,
                custom_model_limits_json TEXT,
                allow_pro INTEGER,
                allow_web_search INTEGER NOT NULL DEFAULT 1,
                allow_file_upload INTEGER NOT NULL DEFAULT 1,
                is_blocked INTEGER NOT NULL DEFAULT 0,
                last_active_at TEXT,
                last_device TEXT
            );
            """
        )
        for col_ddl in (
            "email TEXT",
            "subscription_expires_at TEXT",
            "custom_daily_limit INTEGER",
            "custom_model_limits_json TEXT",
            "allow_pro INTEGER",
            "allow_web_search INTEGER NOT NULL DEFAULT 1",
            "allow_file_upload INTEGER NOT NULL DEFAULT 1",
            "is_blocked INTEGER NOT NULL DEFAULT 0",
            "last_active_at TEXT",
            "last_device TEXT",
        ):
            conn.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col_ddl};")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS promo_codes (
                id SERIAL PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                plan TEXT NOT NULL DEFAULT 'pro' CHECK(plan IN ('free', 'pro')),
                duration_days INTEGER,
                max_uses INTEGER NOT NULL DEFAULT 1,
                used_count INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_promo_codes_code
            ON promo_codes(code);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS promo_redemptions (
                id SERIAL PRIMARY KEY,
                promo_id INTEGER NOT NULL REFERENCES promo_codes(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                redeemed_at TEXT NOT NULL,
                UNIQUE(promo_id, user_id)
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "DELETE FROM app_settings WHERE key IN ('friend_daily_limit', 'user_daily_limit');"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                session_id TEXT,
                user_agent TEXT,
                device_label TEXT,
                ip_address TEXT,
                last_seen_at TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            """
        )
        for col_ddl in (
            "session_id TEXT",
            "user_agent TEXT",
            "device_label TEXT",
            "ip_address TEXT",
            "last_seen_at TEXT",
        ):
            conn.execute(f"ALTER TABLE sessions ADD COLUMN IF NOT EXISTS {col_ddl};")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sessions_user_id
            ON sessions(user_id);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sessions_session_id
            ON sessions(session_id);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS security_events (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL,
                device_label TEXT,
                ip_address TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_security_events_user_created
            ON security_events(user_id, created_at DESC, id DESC);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_security_events_created
            ON security_events(created_at DESC, id DESC);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_model_daily_usage (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                model_id TEXT NOT NULL,
                usage_date TEXT NOT NULL,
                request_count INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, model_id, usage_date)
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_user_model_daily_usage_date
            ON user_model_daily_usage(usage_date, user_id);
            """
        )
        # Идемпотентная миграция на случай, если в PostgreSQL попали сырые токены сессий
        migrated_row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'sessions_token_sha256_migrated';"
        ).fetchone()
        if migrated_row is None:
            legacy_sessions = conn.execute(
                "SELECT token, user_id, created_at, expires_at FROM sessions;"
            ).fetchall()
            for srow in legacy_sessions:
                raw_tok = str(srow["token"] or "")
                if raw_tok and not _SESSION_HASH_RE.match(raw_tok):
                    hashed_tok = hash_session_token(raw_tok)
                    conn.execute("DELETE FROM sessions WHERE token = ?;", (raw_tok,))
                    conn.execute(
                        """
                        INSERT INTO sessions (token, user_id, created_at, expires_at)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT (token) DO UPDATE SET
                            user_id = excluded.user_id,
                            created_at = excluded.created_at,
                            expires_at = excluded.expires_at;
                        """,
                        (
                            hashed_tok,
                            srow["user_id"],
                            srow["created_at"],
                            srow["expires_at"],
                        ),
                    )
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES ('sessions_token_sha256_migrated', '1', ?)
                ON CONFLICT (key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at;
                """,
                (_utc_now_iso(),),
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS global_memory (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                fact TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                source_chat_id TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_global_memory_user
            ON global_memory(user_id, id);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_folders (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                color TEXT NOT NULL DEFAULT 'indigo',
                system_prompt TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chat_folders_user
            ON chat_folders(user_id, sort_order ASC, created_at ASC);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL DEFAULT 'Новый чат',
                is_pinned INTEGER NOT NULL DEFAULT 0,
                folder_id TEXT REFERENCES chat_folders(id) ON DELETE SET NULL,
                share_id TEXT,
                is_shared INTEGER NOT NULL DEFAULT 0,
                shared_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute("ALTER TABLE chats ADD COLUMN IF NOT EXISTS share_id TEXT;")
        conn.execute(
            "ALTER TABLE chats ADD COLUMN IF NOT EXISTS is_shared INTEGER NOT NULL DEFAULT 0;"
        )
        conn.execute("ALTER TABLE chats ADD COLUMN IF NOT EXISTS shared_at TEXT;")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_chats_share_id
            ON chats(share_id) WHERE share_id IS NOT NULL;
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chats_user_id
            ON chats(user_id, updated_at);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chats_user_pinned
            ON chats(user_id, is_pinned DESC, updated_at DESC);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chats_user_folder
            ON chats(user_id, folder_id, is_pinned DESC, updated_at DESC);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id SERIAL PRIMARY KEY,
                chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                content TEXT NOT NULL,
                model_meta TEXT,
                sources TEXT,
                error TEXT,
                attachments TEXT,
                system_prompt TEXT,
                feedback TEXT,
                variants TEXT,
                active_variant_index INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute("ALTER TABLE messages ADD COLUMN IF NOT EXISTS variants TEXT;")
        conn.execute(
            "ALTER TABLE messages ADD COLUMN IF NOT EXISTS active_variant_index INTEGER NOT NULL DEFAULT 0;"
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_messages_chat_id
            ON messages(chat_id, id);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS studio_projects (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                studio_type TEXT NOT NULL CHECK(studio_type IN ('slides', 'charts')),
                title TEXT NOT NULL DEFAULT '',
                data_json TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_studio_projects_user_type_updated
            ON studio_projects(user_id, studio_type, updated_at DESC);
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_logs (
                id SERIAL PRIMARY KEY,
                admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                admin_username TEXT NOT NULL DEFAULT '',
                action TEXT NOT NULL,
                target_type TEXT NOT NULL DEFAULT '',
                target_id TEXT,
                details TEXT,
                ip TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_admin_logs_created_at
            ON admin_logs(created_at DESC, id DESC);
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_admin_logs_action
            ON admin_logs(action, created_at DESC);
            """
        )


def init_db(db_path: Path | str | None = None) -> Path | str:
    """Создаёт таблицы и выполняет безопасную миграцию БД (PostgreSQL или SQLite)."""
    backend, target = _resolve_db_target(db_path)
    conn = _connect(target)
    try:
        if backend == "postgres":
            _init_pg_db(conn)
            return target
        conn.execute("PRAGMA journal_mode = WAL;")
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    username_lower TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
                    plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free', 'pro')),
                    daily_count INTEGER NOT NULL DEFAULT 0,
                    quota_reset_at TEXT,
                    created_at TEXT NOT NULL,
                    plan_updated_at TEXT,
                    email TEXT,
                    subscription_expires_at TEXT,
                    custom_daily_limit INTEGER,
                    custom_model_limits_json TEXT,
                    allow_pro INTEGER,
                    allow_web_search INTEGER NOT NULL DEFAULT 1,
                    allow_file_upload INTEGER NOT NULL DEFAULT 1,
                    is_blocked INTEGER NOT NULL DEFAULT 0,
                    last_active_at TEXT,
                    last_device TEXT
                );
                """
            )

            # Безопасная миграция устаревшей роли friend -> user
            conn.execute("UPDATE users SET role = 'user' WHERE role = 'friend';")

            # Безопасная миграция существующей таблицы users без потери данных
            user_cols = _table_columns(conn, "users")
            if "email" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN email TEXT;")
            if "subscription_expires_at" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN subscription_expires_at TEXT;")
            if "custom_daily_limit" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN custom_daily_limit INTEGER;")
            if "custom_model_limits_json" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN custom_model_limits_json TEXT;")
            if "allow_pro" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN allow_pro INTEGER;")
            if "allow_web_search" not in user_cols:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN allow_web_search INTEGER NOT NULL DEFAULT 1;"
                )
            if "allow_file_upload" not in user_cols:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN allow_file_upload INTEGER NOT NULL DEFAULT 1;"
                )
            if "is_blocked" not in user_cols:
                conn.execute(
                    "ALTER TABLE users ADD COLUMN is_blocked INTEGER NOT NULL DEFAULT 0;"
                )
            if "last_active_at" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN last_active_at TEXT;")
            if "last_device" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN last_device TEXT;")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS promo_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    plan TEXT NOT NULL DEFAULT 'pro' CHECK(plan IN ('free', 'pro')),
                    duration_days INTEGER,
                    max_uses INTEGER NOT NULL DEFAULT 1,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    expires_at TEXT,
                    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_promo_codes_code
                ON promo_codes(code);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS promo_redemptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    promo_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    redeemed_at TEXT NOT NULL,
                    UNIQUE(promo_id, user_id),
                    FOREIGN KEY(promo_id) REFERENCES promo_codes(id) ON DELETE CASCADE,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "DELETE FROM app_settings WHERE key IN ('friend_daily_limit', 'user_daily_limit');"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    session_id TEXT,
                    user_agent TEXT,
                    device_label TEXT,
                    ip_address TEXT,
                    last_seen_at TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            sess_cols = _table_columns(conn, "sessions")
            if "session_id" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN session_id TEXT;")
            if "user_agent" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN user_agent TEXT;")
            if "device_label" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN device_label TEXT;")
            if "ip_address" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN ip_address TEXT;")
            if "last_seen_at" not in sess_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN last_seen_at TEXT;")
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_sessions_session_id
                ON sessions(session_id);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS security_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    device_label TEXT,
                    ip_address TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_security_events_user_created
                ON security_events(user_id, created_at DESC, id DESC);
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_security_events_created
                ON security_events(created_at DESC, id DESC);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_model_daily_usage (
                    user_id INTEGER NOT NULL,
                    model_id TEXT NOT NULL,
                    usage_date TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, model_id, usage_date),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_user_model_daily_usage_date
                ON user_model_daily_usage(usage_date, user_id);
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_sessions_user_id
                ON sessions(user_id);
                """
            )
            # Однократная безопасная миграция: перехэшируем старые сырые токены сессий в SHA-256 hex
            migrated_sessions_row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'sessions_token_sha256_migrated';"
            ).fetchone()
            if migrated_sessions_row is None:
                legacy_sessions = conn.execute(
                    "SELECT token, user_id, created_at, expires_at FROM sessions;"
                ).fetchall()
                for srow in legacy_sessions:
                    raw_tok = str(srow["token"] or "")
                    if raw_tok and not _SESSION_HASH_RE.match(raw_tok):
                        hashed_tok = hash_session_token(raw_tok)
                        conn.execute("DELETE FROM sessions WHERE token = ?;", (raw_tok,))
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO sessions (token, user_id, created_at, expires_at)
                            VALUES (?, ?, ?, ?);
                            """,
                            (
                                hashed_tok,
                                srow["user_id"],
                                srow["created_at"],
                                srow["expires_at"],
                            ),
                        )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO app_settings (key, value, updated_at)
                    VALUES ('sessions_token_sha256_migrated', '1', ?);
                    """,
                    (_utc_now_iso(),),
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS global_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    fact TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    source_chat_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_global_memory_user
                ON global_memory(user_id, id);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_folders (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    color TEXT NOT NULL DEFAULT 'indigo',
                    system_prompt TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chat_folders_user
                ON chat_folders(user_id, sort_order ASC, created_at ASC);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL DEFAULT 'Новый чат',
                    is_pinned INTEGER NOT NULL DEFAULT 0,
                    folder_id TEXT REFERENCES chat_folders(id) ON DELETE SET NULL,
                    share_id TEXT,
                    is_shared INTEGER NOT NULL DEFAULT 0,
                    shared_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
                    content TEXT NOT NULL,
                    model_meta TEXT,
                    sources TEXT,
                    error TEXT,
                    attachments TEXT,
                    system_prompt TEXT,
                    feedback TEXT,
                    variants TEXT,
                    active_variant_index INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(chat_id) REFERENCES chats(id) ON DELETE CASCADE
                );
                """
            )

            # Миграция существующей таблицы chats (Этап 1 -> Этап 2 -> закрепление чатов -> папки)
            chat_cols = _table_columns(conn, "chats")
            if "user_id" not in chat_cols:
                conn.execute(
                    "ALTER TABLE chats ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE;"
                )
            if "is_pinned" not in chat_cols:
                conn.execute(
                    "ALTER TABLE chats ADD COLUMN is_pinned INTEGER NOT NULL DEFAULT 0;"
                )
            if "folder_id" not in chat_cols:
                conn.execute(
                    "ALTER TABLE chats ADD COLUMN folder_id TEXT REFERENCES chat_folders(id) ON DELETE SET NULL;"
                )
            if "share_id" not in chat_cols:
                conn.execute("ALTER TABLE chats ADD COLUMN share_id TEXT;")
            if "is_shared" not in chat_cols:
                conn.execute(
                    "ALTER TABLE chats ADD COLUMN is_shared INTEGER NOT NULL DEFAULT 0;"
                )
            if "shared_at" not in chat_cols:
                conn.execute("ALTER TABLE chats ADD COLUMN shared_at TEXT;")
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_chats_share_id
                ON chats(share_id) WHERE share_id IS NOT NULL;
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chats_user_id
                ON chats(user_id, updated_at);
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chats_user_pinned
                ON chats(user_id, is_pinned DESC, updated_at DESC);
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chats_user_folder
                ON chats(user_id, folder_id, is_pinned DESC, updated_at DESC);
                """
            )

            # Миграция существующей таблицы messages (Этап 1 -> Этап 2)
            msg_cols = _table_columns(conn, "messages")
            if "attachments" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN attachments TEXT;")
            if "system_prompt" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN system_prompt TEXT;")
            if "feedback" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN feedback TEXT;")
            if "variants" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN variants TEXT;")
            if "active_variant_index" not in msg_cols:
                conn.execute(
                    "ALTER TABLE messages ADD COLUMN active_variant_index INTEGER NOT NULL DEFAULT 0;"
                )

            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_messages_chat_id
                ON messages(chat_id, id);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS studio_projects (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    studio_type TEXT NOT NULL CHECK(studio_type IN ('slides', 'charts')),
                    title TEXT NOT NULL DEFAULT '',
                    data_json TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_studio_projects_user_type_updated
                ON studio_projects(user_id, studio_type, updated_at DESC);
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    admin_username TEXT NOT NULL DEFAULT '',
                    action TEXT NOT NULL,
                    target_type TEXT NOT NULL DEFAULT '',
                    target_id TEXT,
                    details TEXT,
                    ip TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_admin_logs_created_at
                ON admin_logs(created_at DESC, id DESC);
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_admin_logs_action
                ON admin_logs(action, created_at DESC);
                """
            )
    finally:
        conn.close()
    return target


MAX_ANNOUNCEMENT_BANNER_LENGTH = 300


def get_portal_settings(db_path: Path | str | None = None) -> dict[str, Any]:
    """Читает глобальные настройки портала из app_settings (SQLite и PostgreSQL)."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT key, value
            FROM app_settings
            WHERE key IN ('registration_enabled', 'announcement_banner');
            """
        ).fetchall()
    finally:
        conn.close()

    values = {str(r["key"]): str(r["value"]) for r in rows}
    raw_reg = values.get("registration_enabled")
    registration_enabled = True if raw_reg is None else raw_reg.strip().lower() not in ("0", "false", "no", "off")
    announcement_banner = (values.get("announcement_banner") or "").strip()[:MAX_ANNOUNCEMENT_BANNER_LENGTH]
    return {
        "registration_enabled": registration_enabled,
        "announcement_banner": announcement_banner,
    }


def update_portal_settings(
    *,
    registration_enabled: bool | object = _UNSET,
    announcement_banner: str | None | object = _UNSET,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Обновляет registration_enabled и announcement_banner в app_settings."""
    now = _utc_now_iso()
    conn = _connect(db_path)
    try:
        with conn:
            if registration_enabled is not _UNSET:
                val = "1" if bool(registration_enabled) else "0"
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES ('registration_enabled', ?, ?)
                    ON CONFLICT (key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at;
                    """,
                    (val, now),
                )
            if announcement_banner is not _UNSET:
                clean_banner = str(announcement_banner or "").strip()
                if len(clean_banner) > MAX_ANNOUNCEMENT_BANNER_LENGTH:
                    raise ValueError("announcement_too_long")
                conn.execute(
                    """
                    INSERT INTO app_settings (key, value, updated_at)
                    VALUES ('announcement_banner', ?, ?)
                    ON CONFLICT (key) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at;
                    """,
                    (clean_banner, now),
                )
    finally:
        conn.close()
    return get_portal_settings(db_path)
