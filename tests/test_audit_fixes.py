"""Регрессионные тесты для Захода 1 исправлений по итогам аудита Ilkor AI."""

from __future__ import annotations

import asyncio
import io
import os
import socket
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import app
from backend.auth import hash_password
from backend.db.chats import add_message, create_chat, get_chat_history_for_llm
from backend.db.core import (
    _PgConnectionWrapper,
    _connect,
    _init_pg_db,
    close_pg_pools,
    init_db,
    init_pg_pool,
)
from backend.db.quotas import (
    check_and_consume_quota,
    create_promo_code,
    redeem_promo_code,
    refund_quota,
)
from backend.db.users import (
    admin_update_user,
    create_user,
    get_user_by_id,
    update_user_role,
)
from backend import file_parser
from backend.ollama_client import OllamaConnectionError
from backend.routes import chat as chat_route
from backend.search import security as search_security
from config import FLASH_MODEL_ID, PRO_MODEL_ID, SESSION_COOKIE_NAME
from scripts import migrate_sqlite_to_pg


class _FakePgCursor:
    def __init__(self, conn: "_FakePgConn") -> None:
        self._conn = conn
        self.description = None
        self.rowcount = 1
        self._rows: list[dict] = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql: str, params=None) -> None:
        self._conn.executed.append((sql.strip(), params))
        upper = sql.strip().upper()
        if upper == "BEGIN;":
            self._conn.tx_in_progress = True
            return
        if upper.startswith("SAVEPOINT ") or upper.startswith("RELEASE SAVEPOINT "):
            return
        if upper.startswith("ROLLBACK TO SAVEPOINT "):
            self._conn.tx_aborted = False
            return
        if self._conn.tx_aborted:
            raise self._conn.fake_error_cls("InFailedSqlTransaction")
        if "RAISE_BOOM" in upper:
            self._conn.tx_aborted = True
            raise self._conn.fake_error_cls("syntax or runtime error")
        if upper.startswith("SELECT "):
            self.description = [("val",)]
            self._rows = [{"val": 1}]
        else:
            self.description = None
            self._rows = []

    def fetchall(self):
        return list(self._rows)


class _FakePgConn:
    def __init__(self, fake_error_cls: type[Exception]) -> None:
        self.fake_error_cls = fake_error_cls
        self.executed: list[tuple[str, object]] = []
        self.tx_in_progress = False
        self.tx_aborted = False

    def cursor(self):
        return _FakePgCursor(self)

    def commit(self) -> None:
        self.tx_in_progress = False
        self.tx_aborted = False

    def rollback(self) -> None:
        self.tx_in_progress = False
        self.tx_aborted = False

    def close(self) -> None:
        pass


class AuditPass1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmpdir.name) / "audit_test.db"
        init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_promo_code_atomic_last_use_and_same_user_race(self) -> None:
        admin = create_user("admin_p", hash_password("StrongPass123"), self.db_path)
        users = [
            create_user(f"promo_u{i}", hash_password("StrongPass123"), self.db_path)
            for i in range(6)
        ]
        promo = create_promo_code(
            code="LAST-USE-1",
            plan="pro",
            duration_days=14,
            max_uses=1,
            created_by=admin["id"],
            db_path=self.db_path,
        )

        barrier = threading.Barrier(len(users))

        def _try_redeem(uid: int) -> str:
            barrier.wait(timeout=5)
            try:
                redeem_promo_code(uid, promo["code"], db_path=self.db_path)
                return "ok"
            except ValueError as exc:
                return str(exc)

        with ThreadPoolExecutor(max_workers=len(users)) as pool:
            results = list(pool.map(_try_redeem, [u["id"] for u in users]))

        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(results.count("promo_exhausted"), len(users) - 1, results)

        # Повторная параллельная активация одним пользователем -> promo_already_used (без IntegrityError)
        promo2 = create_promo_code(
            code="MULTI-USE-5",
            plan="pro",
            duration_days=7,
            max_uses=5,
            created_by=admin["id"],
            db_path=self.db_path,
        )
        same_user = users[0]
        barrier2 = threading.Barrier(4)

        def _try_same_user(_idx: int) -> str:
            barrier2.wait(timeout=5)
            try:
                redeem_promo_code(same_user["id"], promo2["code"], db_path=self.db_path)
                return "ok"
            except ValueError as exc:
                return str(exc)

        with ThreadPoolExecutor(max_workers=4) as pool:
            same_results = list(pool.map(_try_same_user, range(4)))

        self.assertEqual(same_results.count("ok"), 1, same_results)
        self.assertEqual(same_results.count("promo_already_used"), 3, same_results)

    def test_quota_atomic_consumption_and_refund_quota(self) -> None:
        admin = create_user("admin_q", hash_password("StrongPass123"), self.db_path)
        user = create_user("quota_u", hash_password("StrongPass123"), self.db_path)
        admin_update_user(
            user["id"],
            custom_model_limits={FLASH_MODEL_ID: 2},
            actor_user_id=admin["id"],
            db_path=self.db_path,
        )

        barrier = threading.Barrier(5)

        def _try_consume(_i: int) -> bool:
            barrier.wait(timeout=5)
            allowed, _ = check_and_consume_quota(user["id"], self.db_path, None, FLASH_MODEL_ID)
            return allowed

        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(_try_consume, range(5)))

        self.assertEqual(outcomes.count(True), 2, outcomes)
        self.assertEqual(outcomes.count(False), 3, outcomes)

        # Возврат квоты уменьшает счётчик, не уходит ниже 0 и позволяет снова отправить запрос
        self.assertTrue(refund_quota(user["id"], FLASH_MODEL_ID, self.db_path))
        refreshed = get_user_by_id(user["id"], self.db_path)
        self.assertEqual(refreshed["model_usage_today"][FLASH_MODEL_ID], 1)
        self.assertEqual(refreshed["daily_count"], 1)

        self.assertTrue(refund_quota(user["id"], FLASH_MODEL_ID, self.db_path))
        self.assertFalse(refund_quota(user["id"], FLASH_MODEL_ID, self.db_path))
        refreshed_zero = get_user_by_id(user["id"], self.db_path)
        self.assertEqual(refreshed_zero["model_usage_today"][FLASH_MODEL_ID], 0)
        self.assertEqual(refreshed_zero["daily_count"], 0)

    def test_pg_wrapper_begin_savepoint_and_users_alter_migrations(self) -> None:
        class _FakePsycopgError(Exception):
            pass

        class _FakePsycopgMod:
            Error = _FakePsycopgError
            IntegrityError = type("_FakeIntegrity", (_FakePsycopgError,), {})

        raw_conn = _FakePgConn(_FakePsycopgError)
        wrapper = _PgConnectionWrapper(raw_conn)

        with patch("backend.db.core.psycopg", _FakePsycopgMod), patch.object(
            _PgConnectionWrapper,
            "in_transaction",
            new=property(lambda self: self._conn.tx_in_progress),
        ):
            wrapper.execute("BEGIN IMMEDIATE;")
            self.assertEqual(raw_conn.executed[0][0], "BEGIN;")
            self.assertTrue(raw_conn.tx_in_progress)

            # Ошибка внутри открытой транзакции откатывается до SAVEPOINT и не ломает транзакцию
            with self.assertRaises(sqlite3.OperationalError):
                wrapper.execute("SELECT RAISE_BOOM;")
            self.assertFalse(raw_conn.tx_aborted)
            sqls = [q for q, _ in raw_conn.executed]
            self.assertTrue(any(q.startswith("SAVEPOINT ilkor_sp_") for q in sqls))
            self.assertTrue(any(q.startswith("ROLLBACK TO SAVEPOINT ilkor_sp_") for q in sqls))

            # Следующий запрос в той же транзакции проходит успешно
            row = wrapper.execute("SELECT 1;").fetchone()
            self.assertEqual(row, {"val": 1})

            # _init_pg_db выполняет идемпотентные ALTER TABLE users ADD COLUMN IF NOT EXISTS
            raw_conn.executed.clear()
            raw_conn.tx_in_progress = False
            _init_pg_db(wrapper)
            alter_sqls = [
                q for q, _ in raw_conn.executed if "ALTER TABLE users ADD COLUMN IF NOT EXISTS" in q
            ]
            self.assertGreaterEqual(len(alter_sqls), 10)
            self.assertTrue(any("custom_model_limits_json" in q for q in alter_sqls))

    def test_chat_refunds_quota_on_ollama_failure_before_first_token(self) -> None:
        admin = create_user("admin_chat_ref", hash_password("StrongPass123"), self.db_path)
        regular = create_user("user_chat_ref", hash_password("StrongPass123"), self.db_path)
        admin_update_user(
            regular["id"],
            custom_model_limits={FLASH_MODEL_ID: 3},
            actor_user_id=admin["id"],
            db_path=self.db_path,
        )

        with TestClient(app) as client:
            app.state.db_path = self.db_path
            login_resp = client.post(
                "/api/auth/login",
                json={"username": "user_chat_ref", "password": "StrongPass123"},
            )
            self.assertEqual(login_resp.status_code, 200)

            async def _failing_stream(*_args, **_kwargs):
                raise OllamaConnectionError("Ollama down")
                yield  # pragma: no cover

            with patch.object(chat_route, "stream_chat_completion", side_effect=_failing_stream):
                resp = client.post(
                    "/api/chat",
                    json={"message": "Привет", "mode": "manual", "model": FLASH_MODEL_ID},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(resp.status_code, 200)
                self.assertIn("ollama_unreachable", resp.text)

            after_fail = get_user_by_id(regular["id"], self.db_path)
            self.assertEqual(after_fail["model_usage_today"][FLASH_MODEL_ID], 0)

            async def _timeout_after_token(*_args, **_kwargs):
                yield {"type": "token", "content": "Частичный ответ"}
                raise httpx.ReadTimeout("timeout after first token")

            with patch.object(chat_route, "stream_chat_completion", side_effect=_timeout_after_token):
                resp2 = client.post(
                    "/api/chat",
                    json={"message": "Привет 2", "mode": "manual", "model": FLASH_MODEL_ID},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(resp2.status_code, 200)
                self.assertIn("Частичный ответ", resp2.text)

            after_partial = get_user_by_id(regular["id"], self.db_path)
            self.assertEqual(after_partial["model_usage_today"][FLASH_MODEL_ID], 1)

    def test_chat_payload_size_limit_and_pydantic_max_length(self) -> None:
        create_user("admin_lim", hash_password("StrongPass123"), self.db_path)
        with TestClient(app) as client:
            app.state.db_path = self.db_path
            login_resp = client.post(
                "/api/auth/login",
                json={"username": "admin_lim", "password": "StrongPass123"},
            )
            self.assertEqual(login_resp.status_code, 200)

            # 1. Превышение лимита размера JSON-тела -> HTTP 413 до json.loads
            with patch.object(chat_route, "MAX_CHAT_REQUEST_BODY_BYTES", 256):
                resp_big = client.post(
                    "/api/chat",
                    json={"message": "A" * 500, "mode": "manual", "model": FLASH_MODEL_ID},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(resp_big.status_code, 413)

            # 2. Превышение Pydantic max_length для message -> HTTP 422
            resp_too_long = client.post(
                "/api/chat",
                json={"message": "B" * 125_000, "mode": "manual", "model": FLASH_MODEL_ID},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(resp_too_long.status_code, 422)

    def test_ssrf_ports_hex_ip_dns_redirects_and_chunked_limit(self) -> None:
        # 1. Нестандартные порты и hex/int/octal/IPv4-mapped IPv6
        for blocked in (
            "https://example.com:8443/secret",
            "http://example.com:11434/api/tags",
            "http://0x7f000001/admin",
            "http://0x7f.0.0.1/admin",
            "http://2130706433/admin",
            "http://0177.0.0.1/admin",
            "http://[::ffff:127.0.0.1]/admin",
            "https://user:pass@example.com/",
        ):
            self.assertFalse(search_security._is_safe_external_url(blocked), blocked)

        self.assertTrue(search_security._is_safe_external_url("https://example.com:443/page"))
        self.assertTrue(search_security._is_safe_external_url("http://example.com:80/page"))

        # 2. DNS-резолв в приватный IP блокируется до HTTP-запроса
        class _NeverCalledStreamClient:
            def __init__(self) -> None:
                self.called = False

            @asynccontextmanager
            async def stream(self, method: str, url: str, **kwargs):
                self.called = True
                raise AssertionError(f"Should not connect to {url}")
                yield  # pragma: no cover

        never_client = _NeverCalledStreamClient()
        fake_private_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with patch.object(search_security.socket, "getaddrinfo", return_value=fake_private_dns):
            res = asyncio.run(
                search_security.fetch_page_content(never_client, "https://rebind.example.com/data")
            )
            self.assertEqual(res, "")
            self.assertFalse(never_client.called)

        # 3. Ручной цикл редиректов блокирует редирект на 127.0.0.1 без перехода туда
        class _RedirectStreamResp:
            def __init__(self, status_code: int, headers: dict[str, str], chunks: list[bytes], url: str):
                self.status_code = status_code
                self.headers = headers
                self._chunks = chunks
                self.url = url
                self.encoding = "utf-8"

            async def aiter_bytes(self):
                for ch in self._chunks:
                    yield ch

        class _RedirectTestClient:
            def __init__(self) -> None:
                self.requested: list[str] = []

            @asynccontextmanager
            async def stream(self, method: str, url: str, **kwargs):
                self.requested.append(url)
                self.assert_no_follow = kwargs.get("follow_redirects") is False
                if url == "https://public.example.com/start":
                    yield _RedirectStreamResp(
                        302,
                        {"location": "http://127.0.0.1/internal"},
                        [],
                        url,
                    )
                    return
                if url == "https://public.example.com/chunked-huge":
                    # Chunked-ответ без Content-Length, превышающий лимит
                    yield _RedirectStreamResp(
                        200,
                        {"content-type": "text/html"},
                        [b"X" * 600, b"Y" * 600],
                        url,
                    )
                    return
                raise AssertionError(f"Unexpected URL requested: {url}")

        fake_public_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        redir_client = _RedirectTestClient()
        with patch.object(search_security.socket, "getaddrinfo", return_value=fake_public_dns):
            res_redir = asyncio.run(
                search_security.fetch_page_content(redir_client, "https://public.example.com/start")
            )
            self.assertEqual(res_redir, "")
            self.assertEqual(redir_client.requested, ["https://public.example.com/start"])

            # 4. Chunked-ответ без Content-Length обрывается по жёсткому лимиту байт (без fallback в Jina)
            redir_client.requested.clear()
            with patch.object(search_security, "_MAX_PAGE_CONTENT_LENGTH_BYTES", 1000):
                res_huge = asyncio.run(
                    search_security.fetch_page_content(
                        redir_client, "https://public.example.com/chunked-huge"
                    )
                )
                self.assertEqual(res_huge, "")
                self.assertEqual(redir_client.requested, ["https://public.example.com/chunked-huge"])

    def test_migrate_sqlite_to_pg_admin_logs_and_rowcount_zero(self) -> None:
        # 1. _normalize_row обнуляет admin_logs.admin_id, если такого пользователя нет в valid_user_ids
        normalized_orphan = migrate_sqlite_to_pg._normalize_row(
            "admin_logs",
            {"id": 1, "admin_id": 999, "action": "test", "created_at": "2026-01-01T00:00:00Z"},
            valid_user_ids={1, 2},
            valid_promo_ids=set(),
            valid_folder_ids=set(),
            valid_chat_ids=set(),
        )
        self.assertIsNotNone(normalized_orphan)
        self.assertIsNone(normalized_orphan["admin_id"])

        normalized_valid = migrate_sqlite_to_pg._normalize_row(
            "admin_logs",
            {"id": 2, "admin_id": 1, "action": "test", "created_at": "2026-01-01T00:00:00Z"},
            valid_user_ids={1, 2},
            valid_promo_ids=set(),
            valid_folder_ids=set(),
            valid_chat_ids=set(),
        )
        self.assertEqual(normalized_valid["admin_id"], 1)

        # 2. migrate_sqlite_to_postgres не добавляет ID в valid_user_ids при cur.rowcount == 0
        u1 = create_user("mig_u1", hash_password("StrongPass123"), self.db_path)
        create_chat(u1["id"], "Chat U1", self.db_path)

        inserted_tables: list[tuple[str, tuple]] = []

        class _FakeMigCursor:
            def __init__(self) -> None:
                self.rowcount = 0
                self._rows: list[tuple] = []

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def execute(self, sql: str, params=None) -> None:
                s = sql.strip()
                if s.startswith("SELECT id FROM"):
                    self._rows = []
                    return
                if s.startswith("SELECT COUNT(*) FROM"):
                    self._rows = [(0,)]
                    return
                if s.startswith("INSERT INTO users "):
                    # Имитируем конфликт username_lower -> ON CONFLICT DO NOTHING (rowcount=0)
                    self.rowcount = 0
                    inserted_tables.append(("users", params))
                    return
                if s.startswith("INSERT INTO chats "):
                    self.rowcount = 1
                    inserted_tables.append(("chats", params))
                    return
                self.rowcount = 1

            def fetchall(self):
                return list(self._rows)

            def fetchone(self):
                return self._rows[0] if self._rows else (0,)

        class _FakeMigConn:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def cursor(self):
                return _FakeMigCursor()

            def commit(self) -> None:
                pass

        fake_psycopg = type("_FakePsycopg", (), {"connect": staticmethod(lambda *_a, **_kw: _FakeMigConn())})
        with patch.object(migrate_sqlite_to_pg, "psycopg", fake_psycopg), patch.object(
            migrate_sqlite_to_pg, "init_db", return_value=None
        ):
            stats = migrate_sqlite_to_pg.migrate_sqlite_to_postgres(
                self.db_path, "postgresql://user:pass@localhost/ilkor"
            )
        self.assertEqual(stats["users"]["skipped"], 1)
        self.assertEqual(stats["chats"]["inserted"], 0)
        self.assertEqual(stats["chats"]["skipped"], 1)
        self.assertFalse(any(tbl == "chats" for tbl, _ in inserted_tables))

    def test_pg_connection_pool_init_and_putconn(self) -> None:
        pool_events: list[str] = []

        class _FakeRawConn:
            def rollback(self) -> None:
                pool_events.append("rollback")

            def close(self) -> None:
                pool_events.append("raw_close")

        class _FakePool:
            def __init__(self, **kwargs) -> None:
                pool_events.append("pool_init")
                self._conn = _FakeRawConn()

            def getconn(self):
                pool_events.append("getconn")
                return self._conn

            def putconn(self, conn) -> None:
                pool_events.append("putconn")

            def close(self) -> None:
                pool_events.append("pool_close")

        dsn = "postgresql://user:pass@localhost/ilkor_pool_test"
        with patch("backend.db.core._PgConnectionPool", _FakePool), patch(
            "backend.db.core.psycopg", object()
        ), patch("backend.db.core._pg_dict_row", object()):
            pool = init_pg_pool(dsn)
            self.assertIsNotNone(pool)
            conn = _connect(dsn)
            self.assertIsInstance(conn, _PgConnectionWrapper)
            conn.close()
            close_pg_pools()

        self.assertEqual(pool_events, ["pool_init", "getconn", "putconn", "pool_close"])

    def test_file_parser_pdf_page_limit_and_zip_nested_docx_budget(self) -> None:
        # 1. Лимит страниц PDF в _extract_pdf_text
        class _FakePdfPage:
            def __init__(self, idx: int) -> None:
                self._idx = idx

            def extract_text(self) -> str:
                return f"Текст страницы {self._idx}"

        class _FakePdfReader:
            def __init__(self, _stream) -> None:
                self.pages = [_FakePdfPage(i) for i in range(1, 25)]

        with patch.object(file_parser, "MAX_PDF_PAGES", 5), patch(
            "pypdf.PdfReader", _FakePdfReader
        ):
            extracted = file_parser._extract_pdf_text(b"%PDF-1.4 fake")
            self.assertIn("[Страница 5]", extracted)
            self.assertNotIn("[Страница 6]", extracted)

        # 2. Лимит числа записей в ZIP
        many_buf = io.BytesIO()
        with zipfile.ZipFile(many_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for i in range(6):
                zf.writestr(f"f{i}.txt", "hello")
        with patch.object(file_parser, "MAX_ZIP_TOTAL_ENTRIES", 4):
            with self.assertRaises(file_parser.FileParseError) as ctx_entries:
                file_parser._extract_zip_text("many.zip", many_buf.getvalue())
            self.assertEqual(ctx_entries.exception.status_code, 413)

        # 3. Общий бюджет распакованных байт на все вложенные .docx внутри .zip
        from docx import Document

        def _make_docx_bytes(payload_text: str) -> bytes:
            doc = Document()
            doc.add_paragraph(payload_text)
            buf = io.BytesIO()
            doc.save(buf)
            return buf.getvalue()

        docx_one = _make_docx_bytes("Первая часть " * 40)
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("a.docx", docx_one)
            zf.writestr("b.docx", docx_one)

        # Бюджет позволяет распаковать 1 docx, но 2-й суммарно превышает общий лимит -> 413
        single_uncompressed = file_parser._validate_docx_container_safety(docx_one)
        with patch.object(
            file_parser,
            "MAX_ZIP_NESTED_DOCX_UNCOMPRESSED_BYTES",
            single_uncompressed + 10,
        ):
            with self.assertRaises(file_parser.FileParseError) as ctx_docx:
                file_parser._extract_zip_text("nested_docx.zip", zip_buf.getvalue())
            self.assertEqual(ctx_docx.exception.status_code, 413)

    def test_trusted_proxies_csrf_without_origin_and_no_raw_token_in_json(self) -> None:
        with TestClient(app) as client:
            app.state.db_path = self.db_path
            reg = client.post(
                "/api/auth/register",
                json={"username": "csrf_u1", "password": "StrongPass123"},
            )
            self.assertEqual(reg.status_code, 201)
            self.assertNotIn("token", reg.json())
            self.assertTrue(reg.cookies.get(SESSION_COOKIE_NAME))

            login = client.post(
                "/api/auth/login",
                json={"username": "csrf_u1", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(login.status_code, 200)
            self.assertNotIn("token", login.json())

            # 1. Мутирующий cookie-запрос БЕЗ Origin/Referer и без Sec-Fetch-Site: same-origin -> 403 CSRF
            no_origin_resp = client.post("/api/chats", json={"title": "Blocked"})
            self.assertEqual(no_origin_resp.status_code, 403)
            self.assertEqual(no_origin_resp.json()["error_code"], "csrf_origin_mismatch")

            # 2. С Sec-Fetch-Site: same-origin (без Origin/Referer) -> разрешён
            same_origin_resp = client.post(
                "/api/chats",
                json={"title": "Allowed Same-Origin"},
                headers={"Sec-Fetch-Site": "same-origin"},
            )
            self.assertEqual(same_origin_resp.status_code, 201)

            # 3. Недоверенный X-Forwarded-Host игнорируется (TRUSTED_PROXIES пуст) -> 403
            with patch.dict(os.environ, {"TRUSTED_PROXIES": ""}, clear=False):
                spoof_resp = client.post(
                    "/api/chats",
                    json={"title": "Spoofed"},
                    headers={
                        "Origin": "https://evil.example",
                        "X-Forwarded-Host": "evil.example",
                        "X-Forwarded-Proto": "https",
                    },
                )
                self.assertEqual(spoof_resp.status_code, 403)

            # 4. Доверенный прокси (TRUSTED_PROXIES=testclient) принимает X-Forwarded-Host/Proto
            with patch.dict(os.environ, {"TRUSTED_PROXIES": "testclient"}, clear=False):
                trusted_resp = client.post(
                    "/api/chats",
                    json={"title": "Via Trusted Proxy"},
                    headers={
                        "Origin": "https://portal.example",
                        "X-Forwarded-Host": "portal.example",
                        "X-Forwarded-Proto": "https",
                    },
                )
                self.assertEqual(trusted_resp.status_code, 201)

    def test_get_chat_history_for_llm_uses_sql_limit(self) -> None:
        user = create_user("hist_u", hash_password("StrongPass123"), self.db_path)
        chat = create_chat(user["id"], "Long Chat", self.db_path)
        for i in range(1, 91):
            role = "user" if i % 2 == 1 else "assistant"
            add_message(chat["id"], role, f"Сообщение #{i}", db_path=self.db_path)

        executed_sql: list[str] = []
        real_connect = _connect

        class _SpyConn:
            def __init__(self, inner) -> None:
                self._inner = inner

            def execute(self, sql: str, params=()):
                executed_sql.append(sql)
                return self._inner.execute(sql, params)

            def close(self) -> None:
                self._inner.close()

        with patch("backend.db.chats._connect", side_effect=lambda p=None: _SpyConn(real_connect(p))):
            history = get_chat_history_for_llm(chat["id"], self.db_path, user_id=user["id"])

        self.assertTrue(any("ORDER BY m.id DESC" in q and "LIMIT ?" in q for q in executed_sql), executed_sql)
        self.assertGreater(len(history), 0)
        self.assertEqual(history[-1]["content"], "Сообщение #90")
        # Проверяем хронологический порядок (возрастание номеров)
        nums = [int(item["content"].split("#")[1]) for item in history]
        self.assertEqual(nums, sorted(nums))

    def test_health_hides_ollama_url_and_internal_counters_for_anonymous(self) -> None:
        with TestClient(app) as client:
            app.state.db_path = self.db_path
            app.state.active_generations = 3
            try:
                res = client.get("/api/health")
                self.assertEqual(res.status_code, 200)
                data = res.json()
                self.assertEqual(data["status"], "ok")
                self.assertNotIn("ollama_url", data)
                self.assertNotIn("active_generations", data)
                self.assertNotIn("bg_tasks_count", data)
                self.assertNotIn("is_busy", data)
            finally:
                app.state.active_generations = 0

    def test_feedback_excludes_system_prompt_deduplicates_and_rate_limits(self) -> None:
        import json as _json
        from backend.routes import files_feedback as fb_route

        fb_file = Path(self._tmpdir.name) / "feedback_audit.jsonl"
        user = create_user("fb_user", hash_password("StrongPass123"), self.db_path)
        chat = create_chat(user["id"], "FB Chat", self.db_path)
        add_message(chat["id"], "user", "Вопрос", db_path=self.db_path)
        asst_msg = add_message(
            chat["id"],
            "assistant",
            "Ответ",
            model_meta={"model": FLASH_MODEL_ID},
            system_prompt="SECRET_INTERNAL_SYSTEM_PROMPT",
            db_path=self.db_path,
        )

        with TestClient(app) as client:
            app.state.db_path = self.db_path
            login = client.post(
                "/api/auth/login",
                json={"username": "fb_user", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(login.status_code, 200)

            with patch.object(fb_route, "get_feedback_path", return_value=fb_file):
                # 1. Первый вызов записывает строку БЕЗ system_prompt
                r1 = client.post(
                    "/api/feedback",
                    json={"message_id": asst_msg["id"], "rating": "up"},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r1.status_code, 200)
                lines = fb_file.read_text(encoding="utf-8").strip().splitlines()
                self.assertEqual(len(lines), 1)
                rec = _json.loads(lines[0])
                self.assertNotIn("system_prompt", rec)
                self.assertNotIn("SECRET_INTERNAL_SYSTEM_PROMPT", lines[0])

                # 2. Повторная отправка той же оценки не плодит дубль в feedback.jsonl
                r2 = client.post(
                    "/api/feedback",
                    json={"message_id": asst_msg["id"], "rating": "up"},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(len(fb_file.read_text(encoding="utf-8").strip().splitlines()), 1)

                # 3. Rate limit (20/мин) срабатывает на 21-й запрос
                got_429 = False
                for _ in range(25):
                    r_lim = client.post(
                        "/api/feedback",
                        json={"message_id": asst_msg["id"], "rating": "up"},
                        headers={"Origin": "http://testserver"},
                    )
                    if r_lim.status_code == 429:
                        got_429 = True
                        self.assertEqual(r_lim.json().get("error_code"), "rate_limited")
                        break
                self.assertTrue(got_429)

    def test_tts_500_hides_raw_exception_and_promo_returns_error_code(self) -> None:
        from backend.routes import system_tts as tts_route

        create_user("tts_audit_u", hash_password("StrongPass123"), self.db_path)
        with TestClient(app) as client:
            app.state.db_path = self.db_path
            login = client.post(
                "/api/auth/login",
                json={"username": "tts_audit_u", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(login.status_code, 200)

            with patch.object(
                tts_route,
                "synthesize_tts_audio",
                side_effect=RuntimeError("INTERNAL_SECRET_TRACEBACK_DETAIL"),
            ):
                r_tts = client.post(
                    "/api/tts",
                    json={"text": "Привет мир"},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r_tts.status_code, 500)
                body = r_tts.json()
                self.assertEqual(body.get("error_code"), "tts_unavailable")
                self.assertNotIn("INTERNAL_SECRET_TRACEBACK_DETAIL", r_tts.text)
                self.assertNotIn("error_type", body)

            # Ошибка промокода теперь возвращает и error_code, и detail
            r_promo = client.post(
                "/api/subscription/promo",
                json={"code": "NO-SUCH-CODE"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_promo.status_code, 400)
            p_body = r_promo.json()
            self.assertEqual(p_body.get("error_code"), "promo_not_found")
            self.assertTrue(p_body.get("detail"))

    def test_per_user_concurrent_sse_stream_limit_and_release(self) -> None:
        user = create_user("stream_lim_u", hash_password("StrongPass123"), self.db_path)
        with TestClient(app) as client:
            app.state.db_path = self.db_path
            login = client.post(
                "/api/auth/login",
                json={"username": "stream_lim_u", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(login.status_code, 200)

            # 1. Имитируем уже активную генерацию для этого user_id -> второй запрос получает 429
            app.state.user_active_generations = {int(user["id"]): 1}
            try:
                r_dup = client.post(
                    "/api/chat",
                    json={"message": "Вторая вкладка", "mode": "manual", "model": FLASH_MODEL_ID},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r_dup.status_code, 429)
                self.assertEqual(r_dup.json().get("error_code"), "too_many_concurrent_streams")
            finally:
                app.state.user_active_generations = {}

            # 2. После завершения стрима (даже с ошибкой) слот освобождается в finally
            async def _ok_stream(*_args, **_kwargs):
                yield {"type": "token", "content": "Готово"}
                yield {"type": "done", "done_reason": "stop"}

            with patch.object(chat_route, "stream_chat_completion", side_effect=_ok_stream):
                r_ok = client.post(
                    "/api/chat",
                    json={"message": "Первая вкладка", "mode": "manual", "model": FLASH_MODEL_ID},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(
                    getattr(app.state, "user_active_generations", {}).get(int(user["id"]), 0),
                    0,
                )

    def test_magic_bytes_rejects_spoofed_extensions(self) -> None:
        # 1. Подмена расширения для PDF, ZIP, DOCX отклоняется до парсера
        for fname, raw in (
            ("spoofed.pdf", b"This is plain text disguised as PDF"),
            ("spoofed.zip", b"Not a zip archive"),
            ("spoofed.docx", b"<html>not a docx</html>"),
        ):
            with self.assertRaises(file_parser.FileParseError) as ctx:
                file_parser.extract_file_text(fname, raw)
            self.assertEqual(ctx.exception.status_code, 400)

        # 2. Проверка сигнатур изображений и офисных форматов
        for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".xlsx", ".pptx"):
            with self.assertRaises(file_parser.FileParseError):
                file_parser.validate_magic_bytes(ext, b"PLAIN_TEXT_NOT_BINARY")

        # 3. Валидные сигнатуры проходят проверку без ошибок
        file_parser.validate_magic_bytes(".pdf", b"%PDF-1.7\n...")
        file_parser.validate_magic_bytes(".zip", b"PK\x03\x04...")
        file_parser.validate_magic_bytes(".png", b"\x89PNG\r\n\x1a\n...")
        file_parser.validate_magic_bytes(".jpg", b"\xff\xd8\xff\xe0...")
        file_parser.validate_magic_bytes(".gif", b"GIF89a...")
        file_parser.validate_magic_bytes(".webp", b"RIFF\x00\x00\x00\x00WEBP...")

    def test_extensions_hide_internal_urls_and_remove_pptx_stub(self) -> None:
        create_user("ext_admin", hash_password("StrongPass123"), self.db_path)
        create_user("ext_user", hash_password("StrongPass123"), self.db_path)
        with TestClient(app) as client:
            app.state.db_path = self.db_path

            # Обычный пользователь: не видит COMFYUI_BASE_URL, /presentations/generate удалён
            r_login_u = client.post(
                "/api/auth/login",
                json={"username": "ext_user", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_login_u.status_code, 200)

            r_status_u = client.get("/api/images/status")
            self.assertEqual(r_status_u.status_code, 200)
            body_u = r_status_u.json()
            self.assertFalse(body_u.get("implemented"))
            self.assertIn("configured", body_u)
            self.assertNotIn("configured_url", body_u)

            r_gen_u = client.post(
                "/api/images/generate",
                json={"prompt": "cat"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_gen_u.status_code, 501)
            self.assertNotIn("comfyui_url", r_gen_u.json())

            r_pptx = client.post(
                "/api/presentations/generate",
                json={"topic": "Demo"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_pptx.status_code, 404)

            # Админ: может видеть configured_url в /api/images/status
            r_login_a = client.post(
                "/api/auth/login",
                json={"username": "ext_admin", "password": "StrongPass123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_login_a.status_code, 200)

            r_status_a = client.get("/api/images/status")
            self.assertEqual(r_status_a.status_code, 200)
            self.assertIn("configured_url", r_status_a.json())

    def test_frontend_vendors_markdown_and_highlight_locally(self) -> None:
        root = Path(__file__).resolve().parent.parent
        html = (root / "static" / "index.html").read_text(encoding="utf-8")
        for asset in (
            "marked.min.js",
            "purify.min.js",
            "highlight.min.js",
            "atom-one-dark.min.css",
        ):
            self.assertIn(f"/static/vendor/{asset}", html)
            vendor_file = root / "static" / "vendor" / asset
            self.assertTrue(vendor_file.is_file(), f"Missing vendor file: {vendor_file}")
            self.assertGreater(vendor_file.stat().st_size, 100)
        self.assertNotIn("cdn.jsdelivr.net", html)


if __name__ == "__main__":
    unittest.main()
