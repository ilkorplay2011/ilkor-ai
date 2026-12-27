"""Автоматические тесты бэкенда, миграции SQLite, аккаунтов, квот, памяти, файлов и фидбека Ilkor AI."""

from __future__ import annotations

import asyncio
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import docx
import httpx
from fastapi.testclient import TestClient

from app import app
from backend.database import (
    check_and_consume_quota,
    init_db,
)
from backend.file_parser import FileParseError, extract_file_text
from backend.ollama_client import heuristic_route_category, parse_router_category
from backend.web_search import (
    build_site_queries,
    clean_search_query,
    normalize_domain,
    perform_web_search,
    resolve_target_domains,
)
from config import SESSION_COOKIE_NAME, format_current_datetime_ru


def parse_sse_events(raw_body: str) -> list[tuple[str, dict]]:
    """Разбирает сырой текст SSE-потока в список кортежей (event, json_data)."""
    events: list[tuple[str, dict]] = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def _build_minimal_pdf_bytes(text: str) -> bytes:
    """Создаёт минимальный валидный PDF с одной страницей и заданным текстом."""
    stream_body = f"BT\n/F1 12 Tf\n72 720 Td\n({text}) Tj\nET\n".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        (
            f"4 0 obj\n<< /Length {len(stream_body)} >>\nstream\n".encode("latin-1")
            + stream_body
            + b"endstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return buf.getvalue()


def _build_docx_bytes(
    paragraphs: list[str],
    tables: list[list[list[str]]] | None = None,
) -> bytes:
    doc = docx.Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    for tbl in tables or []:
        if not tbl:
            continue
        cols = max(len(r) for r in tbl)
        table = doc.add_table(rows=len(tbl), cols=cols)
        for r_idx, row_vals in enumerate(tbl):
            for c_idx, val in enumerate(row_vals):
                table.rows[r_idx].cells[c_idx].text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


_APP_JS_MODULE_NAMES: tuple[str, ...] = (
    "state.js",
    "auth.js",
    "security.js",
    "admin.js",
    "voice.js",
    "render/markdown.js",
    "render/code.js",
    "render/messages.js",
    "sidebar/chats.js",
    "sidebar/list.js",
    "sidebar/controls.js",
    "chat.js",
    "export.js",
    "app.js",
)


def _read_app_js_bundle(repo_root: Path) -> str:
    """Читает все модули основного чата в порядке подключения в index.html."""
    js_dir = repo_root / "static" / "js"
    return "\n".join(
        (js_dir / name).read_text(encoding="utf-8") for name in _APP_JS_MODULE_NAMES
    )


_CHARTS_JS_MODULE_NAMES: tuple[str, ...] = (
    "studio_common.js",
    "charts/state.js",
    "charts/data.js",
    "charts/render.js",
    "charts/ai.js",
    "charts/projects.js",
    "charts.js",
)


def _read_charts_js_bundle(repo_root: Path) -> str:
    """Читает все модули Chart Studio в порядке подключения в charts.html."""
    js_dir = repo_root / "static" / "js"
    return "\n".join(
        (js_dir / name).read_text(encoding="utf-8") for name in _CHARTS_JS_MODULE_NAMES
    )


_SLIDES_JS_MODULE_NAMES: tuple[str, ...] = (
    "studio_common.js",
    "slides/state.js",
    "slides/projects.js",
    "slides/elements.js",
    "slides/canvas.js",
    "slides/inspector.js",
    "slides/ai.js",
    "slides/export.js",
    "slides.js",
)


def _read_slides_js_bundle(repo_root: Path) -> str:
    """Читает все модули Presentation Studio в порядке подключения в slides.html."""
    js_dir = repo_root / "static" / "js"
    return "\n".join(
        (js_dir / name).read_text(encoding="utf-8") for name in _SLIDES_JS_MODULE_NAMES
    )


_BASE_CSS_MODULE_NAMES: tuple[str, ...] = (
    "tokens.css",
    "layout.css",
    "chat.css",
    "modals.css",
    "drawer.css",
    "responsive.css",
)


def _read_base_css_bundle(repo_root: Path) -> str:
    """Читает все базовые CSS-модули в точном порядке каскада."""
    css_dir = repo_root / "static" / "css"
    return "\n".join(
        (css_dir / name).read_text(encoding="utf-8") for name in _BASE_CSS_MODULE_NAMES
    )


class _FakeStreamResponse:
    def __init__(self, status_code: int, lines: list[str] | None = None, body: bytes = b"") -> None:
        self.status_code = status_code
        self._lines = lines or []
        self._body = body

    async def aread(self) -> bytes:
        return self._body

    async def aiter_lines(self):
        for line in self._lines:
            yield line


class _FakeJsonResponse:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload
        self.content = json.dumps(payload).encode("utf-8")

    def json(self) -> dict:
        return self._payload


class _FakeOllamaHttpClient:
    """Мок-клиент вместо реального httpx.AsyncClient для изоляции от сети."""

    def __init__(
        self,
        *,
        tags_online: bool = True,
        installed_models: list[str] | None = None,
        router_reply: str = "FLASH",
        rewrite_reply: str = "актуальный поисковый запрос",
        memory_reply: str = '{"facts": []}',
        stream_tokens: list[str] | None = None,
        connect_error: bool = False,
        stream_status_code: int = 200,
        stream_error_body: str | None = None,
    ) -> None:
        self.tags_online = tags_online
        self.installed_models = installed_models or [
            "ilkor-ai-flash",
            "ilkor-ai-pro",
        ]
        self.router_reply = router_reply
        self.rewrite_reply = rewrite_reply
        self.memory_reply = memory_reply
        self.stream_tokens = stream_tokens if stream_tokens is not None else ["Привет", ", ", "мир!"]
        self.connect_error = connect_error
        self.stream_status_code = stream_status_code
        self.stream_error_body = stream_error_body
        self.recorded_posts: list[tuple[str, dict]] = []
        self.recorded_streams: list[tuple[str, dict]] = []

    async def get(self, url: str, **kwargs) -> _FakeJsonResponse:
        if not self.tags_online:
            raise httpx.ConnectError("Connection refused")
        return _FakeJsonResponse(
            200,
            {"models": [{"name": name} for name in self.installed_models]},
        )

    async def post(self, url: str, json: dict, **kwargs) -> _FakeJsonResponse:
        self.recorded_posts.append((url, json))
        if self.connect_error:
            raise httpx.ConnectError("Connection refused")
        sys_text = ""
        for msg in json.get("messages", []):
            if msg.get("role") == "system":
                sys_text = str(msg.get("content", ""))
        lower_sys = sys_text.lower()
        if "глобальной" in lower_sys or "долгосрочной памяти" in lower_sys:
            reply = self.memory_reply
        elif "поисковые запросы" in lower_sys:
            reply = self.rewrite_reply
        else:
            reply = self.router_reply
        return _FakeJsonResponse(
            200,
            {"message": {"role": "assistant", "content": reply}},
        )

    @asynccontextmanager
    async def stream(self, method: str, url: str, json: dict, **kwargs):
        self.recorded_streams.append((url, json))
        if self.connect_error:
            raise httpx.ConnectError("Connection refused")
        if self.stream_status_code != 200:
            err_bytes = (
                self.stream_error_body or '{"error":"model \'ilkor-ai-pro\' not found"}'
            ).encode("utf-8")
            yield _FakeStreamResponse(self.stream_status_code, body=err_bytes)
            return

        lines = [
            f'{{"message":{{"role":"assistant","content":{_json_str(tok)}}},"done":false}}'
            for tok in self.stream_tokens
        ]
        lines.append('{"message":{"role":"assistant","content":""},"done":true,"eval_count":12,"total_duration":250000000}')
        yield _FakeStreamResponse(200, lines=lines)

    async def aclose(self) -> None:
        return None


def _json_str(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)



class IlkorPortalTestCase(unittest.TestCase):
    """Базовый тестовый класс с изолированной SQLite БД, TestClient и хелперами авторизации."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._prev_db_env = os.environ.get("ILKOR_DB_PATH")
        self._prev_fb_env = os.environ.get("ILKOR_FEEDBACK_PATH")
        self._db_path = Path(self._tmp_dir.name) / "test_database.db"
        self._fb_path = Path(self._tmp_dir.name) / "dataset" / "feedback.jsonl"
        os.environ["ILKOR_DB_PATH"] = str(self._db_path)
        os.environ["ILKOR_FEEDBACK_PATH"] = str(self._fb_path)

    def tearDown(self) -> None:
        if self._prev_db_env is None:
            os.environ.pop("ILKOR_DB_PATH", None)
        else:
            os.environ["ILKOR_DB_PATH"] = self._prev_db_env
        if self._prev_fb_env is None:
            os.environ.pop("ILKOR_FEEDBACK_PATH", None)
        else:
            os.environ["ILKOR_FEEDBACK_PATH"] = self._prev_fb_env
        self._tmp_dir.cleanup()

    def _register(self, client: TestClient, username: str, password: str = "pass1234") -> dict:
        res = client.post(
            "/api/auth/register",
            json={"username": username, "password": password},
            headers={"Origin": "http://testserver"},
        )
        self.assertEqual(res.status_code, 201, res.text)
        data = res.json()
        self.assertNotIn("token", data)
        data["token"] = res.cookies.get(SESSION_COOKIE_NAME) or ""
        return data

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

