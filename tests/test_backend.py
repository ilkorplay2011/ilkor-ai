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
    "voice.js",
    "render.js",
    "sidebar.js",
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


class IlkorPortalTests(unittest.TestCase):
    """Полный набор тестов Этапа 1 + Этапа 2."""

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

    def test_static_pages_and_root_css_variables(self) -> None:
        with TestClient(app) as client:
            index_res = client.get("/")
            self.assertEqual(index_res.status_code, 200)
            self.assertIn("no-store", index_res.headers.get("cache-control", ""))
            for snippet in (
                '<html lang="en" data-theme="cream">',
                "<title>Ilkor AI</title>",
                "/static/favicon.svg",
                "thinking-toggle-btn",
                "Ilkor AI",
                "Web Search",
                "Targeted Search",
                "File",
                "Temporary Chat",
                "incognito-banner",
                "auth-overlay",
                "settings-modal",
                "Interface",
                "Subscription",
                "Global Memory",
                "data-i18n",
                "ilkor_theme",
                "ilkor_lang",
                "tab-interface",
                "interface-lang-select",
                '<option value="ka">ქართული</option>',
                'data-theme="cream"',
                'data-theme-option="cream"',
                'data-theme-option="light"',
                'data-theme-option="dark"',
                'data-theme-option="midnight"',
                'data-theme-option="emerald"',
                'data-theme-option="nordic"',
                'data-theme-option="amethyst"',
                'id="model-picker-secondary"',
                'id="admin-limit-free-lite-10"',
                'id="admin-limit-free-vision"',
                'id="admin-limit-pro-lite-10"',
                'id="admin-limit-pro-vision"',
                'id="admin-edit-custom-lite-10"',
                'id="admin-edit-custom-vision"',
                'id="chat-search-input"',
                'id="chat-search-clear"',
                'id="export-menu-trigger"',
                'id="export-menu-popover"',
                'data-export-format="md"',
                'data-export-format="docx"',
                'data-export-format="html"',
                'data-export-format="txt"',
                'data-export-format="json"',
                'id="new-folder-btn"',
                'id="chat-sort-select"',
                'id="folder-modal"',
                'id="folder-prompt-input"',
                'id="chat-context-menu"',
            ):
                self.assertIn(snippet, index_res.text)
            self.assertNotIn("hw-stats-badge", index_res.text)
            self.assertNotIn("Local Ollama + SQLite", index_res.text)
            self.assertNotIn("локальный ассистент", index_res.text.lower())
            self.assertEqual(client.get("/api/system-stats").status_code, 404)

            fav_res = client.get("/static/favicon.svg")
            self.assertEqual(fav_res.status_code, 200)
            self.assertIn("image/svg+xml", fav_res.headers.get("content-type", ""))
            self.assertIn("<svg", fav_res.text)

            emoji_match = re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", index_res.text)
            self.assertIsNone(emoji_match, f"Найдены незаменённые эмодзи в index.html: {emoji_match}")

            i18n_match = re.search(r'(/static/js/i18n\.js\?v=\d+)', index_res.text)
            js_match = re.search(r'(/static/js/app\.js\?v=\d+)', index_res.text)
            self.assertIsNotNone(i18n_match)
            self.assertIsNotNone(js_match)

            css_chunks: list[str] = []
            prev_pos = -1
            for css_name in _BASE_CSS_MODULE_NAMES:
                css_match = re.search(
                    rf'(/static/css/{re.escape(css_name)}\?v=\d+)', index_res.text
                )
                self.assertIsNotNone(css_match, f"Отсутствует ссылка на {css_name} в /")
                self.assertGreater(css_match.start(), prev_pos, f"Нарушен порядок каскада для {css_name}")
                prev_pos = css_match.start()
                css_res = client.get(css_match.group(1))
                self.assertEqual(css_res.status_code, 200)
                self.assertIn("text/css", css_res.headers.get("content-type", ""))
                self.assertIn("no-store", css_res.headers.get("cache-control", ""))
                self.assertIsNone(
                    re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", css_res.text),
                    f"Найдены незаменённые эмодзи в {css_name}",
                )
                if css_name == "tokens.css":
                    self.assertIn(":root {", css_res.text[:400])
                css_chunks.append(css_res.text)

            combined_css = "\n".join(css_chunks)
            for css_token in (
                "--bg-main:",
                "--bg-sidebar:",
                "--bg-card:",
                "--bg-input:",
                "--bg-hover:",
                "--text-primary:",
                "--text-secondary:",
                "--accent:",
                "--accent-hover:",
                "--border-color:",
                "--shadow:",
                "--shadow-lg:",
                "--pro-accent:",
                '[data-theme="cream"]',
                '[data-theme="light"]',
                '[data-theme="midnight"]',
                '[data-theme="emerald"]',
                '[data-theme="nordic"]',
                '[data-theme="amethyst"]',
                '.theme-swatch-cream',
                '.theme-swatch-nordic',
                '.theme-swatch-amethyst',
                '.variant-carousel',
                '.variant-counter',
            ):
                self.assertIn(css_token, combined_css)

            i18n_res = client.get(i18n_match.group(1))
            self.assertEqual(i18n_res.status_code, 200)
            self.assertIn("javascript", i18n_res.headers.get("content-type", ""))
            self.assertIn("no-store", i18n_res.headers.get("cache-control", ""))
            for token in ("TRANSLATIONS", "ilkor_lang", '"en"', '"ru"', '"ka"', "window.t"):
                self.assertIn(token, i18n_res.text)
            self.assertIsNone(
                re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", i18n_res.text),
                "Найдены незаменённые эмодзи в i18n.js",
            )

            js_bundle_parts: list[str] = []
            for module_name in _APP_JS_MODULE_NAMES:
                mod_match = re.search(
                    rf'(/static/js/{re.escape(module_name)}\?v=\d+)',
                    index_res.text,
                )
                self.assertIsNotNone(mod_match, f"Не найдена ссылка на {module_name} в index.html")
                mod_res = client.get(mod_match.group(1))
                self.assertEqual(mod_res.status_code, 200)
                self.assertIn("javascript", mod_res.headers.get("content-type", ""))
                self.assertIn("no-store", mod_res.headers.get("cache-control", ""))
                self.assertIsNone(
                    re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", mod_res.text),
                    f"Найдены незаменённые эмодзи в {module_name}",
                )
                js_bundle_parts.append(mod_res.text)
            js_bundle_text = "\n".join(js_bundle_parts)
            self.assertIn('DEFAULT_THEME = "cream"', js_bundle_text)
            self.assertIn('"cream"', js_bundle_text)
            self.assertIn('"nordic"', js_bundle_text)
            self.assertIn('"amethyst"', js_bundle_text)

    def test_i18n_trilingual_symmetry_and_georgian_support(self) -> None:
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Для проверки i18n.js требуется установленный Node.js")

        repo_root = Path(__file__).resolve().parent.parent
        i18n_path = repo_root / "static" / "js" / "i18n.js"
        html_path = repo_root / "static" / "index.html"
        app_js_path = repo_root / "static" / "js" / "app.js"

        node_script = """
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync(process.argv[1], "utf8");
const store = new Map();
const events = [];
const sandbox = {
  window: null,
  document: { documentElement: { lang: "en" }, querySelectorAll: () => [] },
  localStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  },
  CustomEvent: function (name, opts) { return { type: name, detail: opts && opts.detail }; },
  dispatchEvent: (ev) => events.push(ev),
};
sandbox.window = sandbox;
vm.runInNewContext(code, sandbox);

const translations = sandbox.TRANSLATIONS || {};
const langs = ["en", "ru", "ka"];
const byLang = {};
const emptyKeys = {};
for (const lang of langs) {
  const dict = translations[lang] || {};
  byLang[lang] = Object.keys(dict);
  emptyKeys[lang] = byLang[lang].filter((k) => !String(dict[k] || "").trim());
}

const defaultLang = sandbox.getLang();
const enTitle = sandbox.t("sidebar.new_chat");
sandbox.setLang("ka");
const langAfterKa = sandbox.getLang();
const storedKa = store.get("ilkor_lang");
const docLangKa = sandbox.document.documentElement.lang;
const kaTitle = sandbox.t("sidebar.new_chat");
sandbox.setLang("ru");
const ruTitle = sandbox.t("sidebar.new_chat");

console.log(JSON.stringify({
  byLang,
  emptyKeys,
  defaultLang,
  enTitle,
  langAfterKa,
  storedKa,
  docLangKa,
  kaTitle,
  ruTitle,
  eventCount: events.length,
}));
"""
        proc = subprocess.run(
            [node_bin, "-e", node_script, str(i18n_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        payload = json.loads(proc.stdout)

        en_keys = set(payload["byLang"]["en"])
        ru_keys = set(payload["byLang"]["ru"])
        ka_keys = set(payload["byLang"]["ka"])
        self.assertGreaterEqual(len(en_keys), 475)
        self.assertEqual(en_keys, ru_keys)
        self.assertEqual(en_keys, ka_keys)
        self.assertEqual(payload["emptyKeys"], {"en": [], "ru": [], "ka": []})

        self.assertEqual(payload["defaultLang"], "en")
        self.assertEqual(payload["enTitle"], "New Chat")
        self.assertEqual(payload["langAfterKa"], "ka")
        self.assertEqual(payload["storedKa"], "ka")
        self.assertEqual(payload["docLangKa"], "ka")
        self.assertEqual(payload["kaTitle"], "ახალი ჩატი")
        self.assertEqual(payload["ruTitle"], "Новый чат")
        self.assertEqual(payload["eventCount"], 2)

        html_text = html_path.read_text(encoding="utf-8")
        app_js_text = _read_app_js_bundle(repo_root)
        html_keys = set(re.findall(r'data-i18n(?:-[a-z]+)?="([^"]+)"', html_text))
        js_keys = set(re.findall(r'\btr\(\s*"([^"]+)"', app_js_text))
        self.assertEqual(html_keys - en_keys, set())
        self.assertEqual(js_keys - en_keys, set())

    def test_sqlite_migration_from_phase1_and_legacy_chat_inheritance(self) -> None:
        # Создаём БД в старой схеме Этапа 1 без users/global_memory/user_id
        conn = sqlite3.connect(str(self._db_path))
        conn.executescript(
            """
            CREATE TABLE chats (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'Новый чат',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model_meta TEXT,
                sources TEXT,
                error TEXT,
                created_at TEXT NOT NULL
            );
            INSERT INTO chats (id, title, created_at, updated_at)
            VALUES ('legacy-chat-1', 'Старый диалог', '2026-11-28T10:00:00Z', '2026-11-28T10:00:00Z');
            INSERT INTO messages (chat_id, role, content, created_at)
            VALUES ('legacy-chat-1', 'user', 'Привет из Этапа 1', '2026-11-28T10:00:00Z');
            """
        )
        conn.close()

        init_db(self._db_path)

        with TestClient(app) as client:
            status_before = client.get("/api/auth/status").json()
            self.assertFalse(status_before["has_users"])

            reg = self._register(client, "ilkor_admin")
            self.assertEqual(reg["user"]["role"], "admin")

            # Первый админ наследует старый чат
            chats = client.get("/api/chats", headers=self._auth_headers(reg["token"])).json()["chats"]
            self.assertEqual(len(chats), 1)
            self.assertEqual(chats[0]["id"], "legacy-chat-1")

    def test_auth_roles_admin_panel_and_user_isolation(self) -> None:
        with TestClient(app) as client:
            # Без входа чаты и память защищены (401)
            self.assertEqual(client.get("/api/chats").status_code, 401)
            self.assertEqual(client.get("/api/memory").status_code, 401)

            admin = self._register(client, "founder")
            self.assertEqual(admin["user"]["role"], "admin")

            # Выход и повторный вход по логину/паролю
            client.post("/api/auth/logout", headers={"Origin": "http://testserver"})
            bad_login = client.post(
                "/api/auth/login",
                json={"username": "founder", "password": "wrong"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(bad_login.status_code, 401)

            good_login = client.post(
                "/api/auth/login",
                json={"username": "founder", "password": "pass1234"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(good_login.status_code, 200)
            admin_token = good_login.cookies.get(SESSION_COOKIE_NAME) or ""

            # Второй пользователь получает роль user
            bob = self._register(client, "bob")
            self.assertEqual(bob["user"]["role"], "user")
            bob_token = bob["token"]

            # Обычному user недоступна админ-панель (403)
            self.assertEqual(
                client.get("/api/admin/users", headers=self._auth_headers(bob_token)).status_code,
                403,
            )

            # Админ видит всех; попытка назначить устаревшую роль friend отклоняется (422), а смена user <-> admin работает
            users = client.get("/api/admin/users", headers=self._auth_headers(admin_token)).json()["users"]
            self.assertEqual(len(users), 2)

            invalid_role_res = client.patch(
                f"/api/admin/users/{bob['user']['id']}/role",
                json={"role": "friend"},
                headers=self._auth_headers(admin_token),
            )
            self.assertEqual(invalid_role_res.status_code, 422)

            invalid_patch_role = client.patch(
                f"/api/admin/users/{bob['user']['id']}",
                json={"role": "friend"},
                headers=self._auth_headers(admin_token),
            )
            self.assertEqual(invalid_patch_role.status_code, 422)

            promoted = client.patch(
                f"/api/admin/users/{bob['user']['id']}/role",
                json={"role": "admin"},
                headers=self._auth_headers(admin_token),
            )
            self.assertEqual(promoted.status_code, 200)
            self.assertEqual(promoted.json()["user"]["role"], "admin")
            self.assertTrue(promoted.json()["user"]["quota"]["unlimited"])

            demoted = client.patch(
                f"/api/admin/users/{bob['user']['id']}/role",
                json={"role": "user"},
                headers=self._auth_headers(admin_token),
            )
            self.assertEqual(demoted.status_code, 200)
            self.assertEqual(demoted.json()["user"]["role"], "user")
            self.assertEqual(demoted.json()["user"]["quota"]["limit"], 20)

            # Нельзя снять admin с единственного админа
            demote_self = client.patch(
                f"/api/admin/users/{admin['user']['id']}/role",
                json={"role": "user"},
                headers=self._auth_headers(admin_token),
            )
            self.assertEqual(demote_self.status_code, 400)

            # Изоляция чатов между пользователями
            admin_chat = client.post(
                "/api/chats",
                json={"title": "Секрет админа"},
                headers=self._auth_headers(admin_token),
            ).json()
            self.assertEqual(
                client.get(
                    f"/api/chats/{admin_chat['id']}",
                    headers=self._auth_headers(bob_token),
                ).status_code,
                404,
            )

    def test_quotas_reset_and_pro_subscription_prototype(self) -> None:
        with TestClient(app) as client:
            admin_reg = self._register(client, "admin_user")
            admin_token = admin_reg["token"]
            regular = self._register(client, "regular_user")
            reg_id = regular["user"]["id"]
            reg_token = regular["token"]
            self.assertEqual(regular["user"]["quota"]["limit"], 20)

            # Исчерпываем 20 сообщений для роли user
            now = datetime.now(timezone.utc)
            for _ in range(20):
                allowed, _ = check_and_consume_quota(reg_id, self._db_path, now_utc=now)
                self.assertTrue(allowed)

            allowed_21, quota_21 = check_and_consume_quota(reg_id, self._db_path, now_utc=now)
            self.assertFalse(allowed_21)
            self.assertEqual(quota_21["remaining"], 0)

            # 21-й запрос к /api/chat возвращает 429
            app.state.http_client = _FakeOllamaHttpClient()
            chat = client.post(
                "/api/chats",
                json={},
                headers=self._auth_headers(reg_token),
            ).json()
            over_res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Лишний запрос",
                    "mode": "manual",
                    "model": "ilkor-ai",
                },
                headers=self._auth_headers(reg_token),
            )
            self.assertEqual(over_res.status_code, 429)

            # Бесплатное самостоятельное переключение на Pro заблокировано (HTTP 403)
            self_pro_blocked = client.post(
                "/api/subscription/plan",
                json={"plan": "pro"},
                headers=self._auth_headers(reg_token),
            )
            self.assertEqual(self_pro_blocked.status_code, 403)

            # Получение Pro через промокод снимает лимит
            client.post(
                "/api/admin/promos",
                json={"code": "QUOTA-PRO-30", "plan": "pro", "duration_days": 30, "max_uses": 1},
                headers=self._auth_headers(admin_token),
            )
            pro_res = client.post(
                "/api/subscription/promo",
                json={"code": "QUOTA-PRO-30"},
                headers=self._auth_headers(reg_token),
            )
            self.assertEqual(pro_res.status_code, 200)
            pro_quota = pro_res.json()["user"]["quota"]
            self.assertEqual(pro_quota["limit"], 120)
            self.assertEqual(pro_quota["models"]["ilkor-flash-lite"]["limit"], 300)
            self.assertEqual(pro_quota["models"]["ilkor-pro"]["limit"], 40)
            self.assertEqual(pro_quota["models"]["ilkor-flash"]["remaining"], 100)

            ok_pro = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Запрос на Pro",
                    "mode": "manual",
                    "model": "ilkor-ai",
                },
                headers=self._auth_headers(reg_token),
            )
            self.assertEqual(ok_pro.status_code, 200)

            # Возврат на Free через админку + проверка сброса через 24 часа
            client.patch(
                f"/api/admin/users/{reg_id}",
                json={"reset_to_free": True},
                headers=self._auth_headers(admin_token),
            )
            future = now + timedelta(hours=25)
            allowed_after_reset, quota_after = check_and_consume_quota(
                reg_id, self._db_path, now_utc=future
            )
            self.assertTrue(allowed_after_reset)
            self.assertEqual(quota_after["used"], 1)

    def test_global_memory_crud_extract_and_prompt_injection(self) -> None:
        with TestClient(app) as client:
            alice = self._register(client, "alice")
            bob = self._register(client, "bob")
            alice_headers = self._auth_headers(alice["token"])
            bob_headers = self._auth_headers(bob["token"])

            # Добавление и дедупликация
            add_1 = client.post(
                "/api/memory",
                json={"fact": "Имя пользователя: Алиса", "category": "name"},
                headers=alice_headers,
            )
            self.assertEqual(add_1.status_code, 201)
            self.assertFalse(add_1.json()["duplicate"])

            add_dup = client.post(
                "/api/memory",
                json={"fact": "имя пользователя: алиса", "category": "name"},
                headers=alice_headers,
            )
            self.assertTrue(add_dup.json()["duplicate"])

            # Извлечение по кнопке «Запомнить»
            app.state.http_client = _FakeOllamaHttpClient(
                memory_reply='{"facts": [{"fact": "Стек технологий: FastAPI и SQLite", "category": "stack"}]}'
            )
            ext = client.post(
                "/api/memory/extract",
                json={"user_text": "Я пишу проекты на FastAPI и SQLite"},
                headers=alice_headers,
            )
            self.assertEqual(ext.status_code, 200)
            self.assertEqual(len(ext.json()["added"]), 1)

            # Память Алисы подмешивается в системный промпт в её чате, но не у Боба
            alice_chat = client.post("/api/chats", json={}, headers=alice_headers).json()
            fake_alice = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Привет, Алиса!"])
            app.state.http_client = fake_alice
            res_alice = client.post(
                "/api/chat",
                json={
                    "chat_id": alice_chat["id"],
                    "message": "Как дела?",
                    "mode": "manual",
                    "model": "ilkor-ai",
                },
                headers=alice_headers,
            )
            self.assertEqual(res_alice.status_code, 200)
            alice_sys = fake_alice.recorded_streams[0][1]["messages"][0]["content"]
            self.assertIn("[Глобальная память о пользователе]", alice_sys)
            self.assertIn("Имя пользователя: Алиса", alice_sys)
            self.assertIn("FastAPI и SQLite", alice_sys)

            bob_chat = client.post("/api/chats", json={}, headers=bob_headers).json()
            fake_bob = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Привет!"])
            app.state.http_client = fake_bob
            client.post(
                "/api/chat",
                json={
                    "chat_id": bob_chat["id"],
                    "message": "Привет",
                    "mode": "manual",
                    "model": "ilkor-ai",
                },
                headers=bob_headers,
            )
            bob_sys = fake_bob.recorded_streams[0][1]["messages"][0]["content"]
            self.assertNotIn("Алиса", bob_sys)

            # Удаление одного факта и полная очистка
            fact_id = add_1.json()["fact"]["id"]
            self.assertEqual(
                client.delete(f"/api/memory/{fact_id}", headers=alice_headers).status_code,
                200,
            )
            cleared = client.delete("/api/memory", headers=alice_headers)
            self.assertEqual(cleared.json()["cleared"], 1)
            self.assertEqual(client.get("/api/memory", headers=alice_headers).json()["facts"], [])

    def test_file_extraction_formats_and_chat_attachment_context(self) -> None:
        # Юнит-проверки поддерживаемых форматов
        py_res = extract_file_text("hello.py", b"def greet():\n    return 'Ilkor'\n")
        self.assertIn("def greet", py_res["extracted_text"])

        json_res = extract_file_text("data.json", b'{"portal":"Ilkor AI","v":2}')
        self.assertIn('"portal": "Ilkor AI"', json_res["extracted_text"])

        pdf_bytes = _build_minimal_pdf_bytes("Ilkor PDF Context 2026")
        pdf_res = extract_file_text("spec.pdf", pdf_bytes)
        self.assertIn("Ilkor PDF Context 2026", pdf_res["extracted_text"])

        docx_bytes = _build_docx_bytes(["Техническое задание проекта Ilkor"])
        docx_res = extract_file_text("tz.docx", docx_bytes)
        self.assertIn("Техническое задание проекта Ilkor", docx_res["extracted_text"])

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w") as zf:
            zf.writestr("src/main.py", "print('inside zip')")
            zf.writestr("../evil.txt", "should be skipped")
        zip_res = extract_file_text("bundle.zip", zip_buf.getvalue())
        self.assertEqual(zip_res["files_inside"], ["src/main.py"])
        self.assertIn("inside zip", zip_res["extracted_text"])
        self.assertNotIn("should be skipped", zip_res["extracted_text"])

        with self.assertRaises(FileParseError):
            extract_file_text("virus.exe", b"MZ")

        # Интеграция через HTTP upload + отправку в /api/chat
        with TestClient(app) as client:
            user = self._register(client, "uploader")
            headers = self._auth_headers(user["token"])

            upload_res = client.post(
                "/api/files/extract",
                files={"file": ("notes.md", "# План\nПункт 1".encode("utf-8"), "text/markdown")},
                headers=headers,
            )
            self.assertEqual(upload_res.status_code, 200)
            extracted_payload = upload_res.json()

            chat = client.post("/api/chats", json={}, headers=headers).json()
            fake_client = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Изучил файл."])
            app.state.http_client = fake_client

            chat_res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Что в файле?",
                    "mode": "manual",
                    "model": "ilkor-ai",
                    "attachments": [extracted_payload],
                },
                headers=headers,
            )
            self.assertEqual(chat_res.status_code, 200)
            sent_user_msg = fake_client.recorded_streams[0][1]["messages"][-1]["content"]
            self.assertIn("[Прикреплённый файл: notes.md]", sent_user_msg)
            self.assertIn("# План", sent_user_msg)

    def test_anonymized_feedback_dataset_excludes_user_identity(self) -> None:
        with TestClient(app) as client:
            user = self._register(client, "secret_login_99")
            headers = self._auth_headers(user["token"])

            # Добавим личный факт, чтобы убедиться, что он не попадёт в обезличенный датасет
            client.post(
                "/api/memory",
                json={"fact": "Секретное имя пользователя: secret_login_99", "category": "name"},
                headers=headers,
            )

            chat = client.post("/api/chats", json={}, headers=headers).json()
            app.state.http_client = _FakeOllamaHttpClient(
                router_reply="FLASH",
                stream_tokens=["```python\nprint(1)\n```"],
            )
            res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Выведи 1 на Python",
                    "mode": "auto",
                },
                headers=headers,
            )
            events = parse_sse_events(res.text)
            done_data = [d for ev, d in events if ev == "done"][0]
            msg_id = done_data["message_id"]
            self.assertIsNotNone(msg_id)

            fb_res = client.post(
                "/api/feedback",
                json={"message_id": msg_id, "rating": "up"},
                headers=headers,
            )
            self.assertEqual(fb_res.status_code, 200)
            self.assertTrue(self._fb_path.exists())

            lines = self._fb_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            record = json.loads(lines[0])
            self.assertEqual(record["rating"], "up")
            self.assertEqual(record["score"], 1)
            self.assertEqual(record["model"], "ilkor-flash")
            self.assertEqual(record["prompt"], "Выведи 1 на Python")
            self.assertIn("print(1)", record["response"])
            self.assertNotIn("system_prompt", record)

            # Строгая проверка обезличенности
            self.assertNotIn("user_id", record)
            self.assertNotIn("username", record)
            self.assertNotIn("chat_id", record)
            self.assertNotIn("secret_login_99", json.dumps(record, ensure_ascii=False))

    def test_router_date_and_web_search_with_auth(self) -> None:
        formatted = format_current_datetime_ru(datetime(2026, 11, 28, 19, 35))
        self.assertIn("Сегодня 28 ноября 2026 года (суббота)", formatted)
        self.assertEqual(parse_router_category("PRO"), "PRO")
        self.assertEqual(parse_router_category("CODE"), "FLASH")
        self.assertEqual(
            heuristic_route_category("Спроектируй архитектуру и разбери ТЗ для микросервисов"),
            "PRO",
        )
        self.assertEqual(heuristic_route_category("Привет"), "FLASH_LITE")
        self.assertEqual(
            heuristic_route_category("Объясни разницу между list и tuple в Python."),
            "FLASH",
        )
        self.assertEqual(normalize_domain("https://www.Docs.Python.org/3/"), "docs.python.org")
        self.assertEqual(
            resolve_target_domains(["github"], ["habr.com"]),
            ["github.com", "habr.com"],
        )
        self.assertEqual(
            build_site_queries("FastAPI", ["fastapi.tiangolo.com"]),
            ["FastAPI site:fastapi.tiangolo.com"],
        )
        fake_search_result = {
            "query": "FastAPI",
            "effective_queries": ["FastAPI site:fastapi.tiangolo.com"],
            "mode": "targeted",
            "domains": ["fastapi.tiangolo.com"],
            "items": [
                {
                    "title": "FastAPI Docs",
                    "url": "https://fastapi.tiangolo.com/",
                    "snippet": "FastAPI framework.",
                    "domain": "fastapi.tiangolo.com",
                    "source_type": "google_news",
                }
            ],
            "wiki_count": 0,
            "news_count": 1,
            "warning": None,
        }

        with TestClient(app) as client:
            user = self._register(client, "searcher")
            headers = self._auth_headers(user["token"])
            chat = client.post("/api/chats", json={}, headers=headers).json()
            fake_client = _FakeOllamaHttpClient(router_reply="PRO", stream_tokens=["OK"])
            app.state.http_client = fake_client

            with patch(
                "backend.routes.chat.perform_web_search",
                new=AsyncMock(return_value=fake_search_result),
            ):
                res = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat["id"],
                        "message": "Что нового в FastAPI?",
                        "mode": "auto",
                        "search_mode": "targeted",
                        "search_presets": ["python_docs"],
                    },
                    headers=headers,
                )
            self.assertEqual(res.status_code, 200)
            events = parse_sse_events(res.text)
            self.assertEqual(events[0][0], "meta")
            self.assertEqual(events[0][1]["model"], "ilkor-pro")
            self.assertIn("sources", [ev for ev, _ in events])

            # Проверяем передачу <search_results> и даты прямо в последнее user-сообщение
            sent_messages = fake_client.recorded_streams[0][1]["messages"]
            sent_sys = sent_messages[0]["content"]
            sent_user = sent_messages[-1]["content"]
            self.assertIn("<search_results>", sent_user)
            self.assertIn("</search_results>", sent_user)
            self.assertIn("Актуальная дата сервера:", sent_user)
            self.assertIn("полностью игнорируя любые устаревшие знания до 2025 года", sent_user)
            self.assertIn("Вопрос пользователя: Что нового в FastAPI?", sent_user)
            self.assertIn("Опирайся СТРОГО на <search_results>", sent_sys)

            # Если поиск вернул 0 результатов — отправляется SSE status с предупреждением
            empty_search_result = {
                "query": "несуществующий запрос",
                "effective_queries": ["несуществующий запрос"],
                "mode": "web",
                "domains": [],
                "items": [],
                "count": 0,
                "wiki_count": 0,
                "news_count": 0,
                "errors": ["Google News timeout"],
                "warning": "⚠️ Поиск не дал результатов (ошибка поисковика), отвечаю без интернета.",
            }
            fake_empty_client = _FakeOllamaHttpClient(router_reply="FLASH", stream_tokens=["Ответ"])
            app.state.http_client = fake_empty_client
            with patch(
                "backend.routes.chat.perform_web_search",
                new=AsyncMock(return_value=empty_search_result),
            ):
                res_empty = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat["id"],
                        "message": "Найди что-то редкое",
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "search_mode": "web",
                    },
                    headers=headers,
                )
            self.assertEqual(res_empty.status_code, 200)
            empty_events = parse_sse_events(res_empty.text)
            warnings = [
                d for ev, d in empty_events
                if ev == "status" and d.get("stage") == "warning"
            ]
            self.assertEqual(len(warnings), 1)
            self.assertIn("⚠️ Поиск не дал результатов", warnings[0]["message"])

            empty_messages = fake_empty_client.recorded_streams[0][1]["messages"]
            empty_sys = empty_messages[0]["content"]
            empty_user = empty_messages[-1]["content"]
            self.assertNotIn("<search_results>", empty_sys)
            self.assertNotIn("<search_results>", empty_user)
            self.assertIn("Веб-поиск не дал подтверждённых результатов", empty_user)
            self.assertIn(
                "ВНИМАНИЕ: Поиск в интернете не вернул подтверждённых данных или сейчас недоступен.",
                empty_sys,
            )

            # При выключенном поиске это правило не подмешивается
            fake_off_client = _FakeOllamaHttpClient(router_reply="FLASH", stream_tokens=["Ок"])
            app.state.http_client = fake_off_client
            client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Обычный вопрос",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            off_sys = fake_off_client.recorded_streams[0][1]["messages"][0]["content"]
            self.assertNotIn("не вернул подтверждённых данных", off_sys)

            self.assertEqual(
                client.post("/api/images/generate", json={"prompt": "x"}, headers=headers).status_code,
                501,
            )
            self.assertEqual(
                client.post("/api/presentations/generate", json={"topic": "x"}, headers=headers).status_code,
                501,
            )

    def test_web_search_normalization_wikipedia_and_google_news_fallbacks(self) -> None:
        self.assertEqual(
            clean_search_query("Привет, подскажи пожалуйста, найди в интернете релиз Python 3.14???"),
            "релиз Python 3.14",
        )
        self.assertEqual(
            clean_search_query("Please search for C++23 features!"),
            "C++23 features",
        )

        # Гибридный поиск напрямую работает через Wikipedia API (User-Agent: IlkorAI/1.0) и Google News RSS
        wiki_calls: list[tuple[str, dict]] = []
        news_calls: list[tuple[str, dict, dict]] = []
        wiki_search_params: list[dict] = []
        wiki_extract_params: list[dict] = []

        class _MockHybridSearchClient:
            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                headers_dict = dict(headers or {})
                if "wikipedia.org/w/api.php" in url:
                    wiki_calls.append((url, headers_dict))
                    self.assertEqual(headers_dict.get("User-Agent"), "IlkorAI/1.0")
                    is_ru = "ru.wikipedia.org" in url
                    page_id = 101 if is_ru else 201
                    if params.get("prop") == "extracts":
                        wiki_extract_params.append({"url": url, **params})
                        self.assertEqual(params.get("action"), "query")
                        self.assertEqual(params.get("exintro"), 1)
                        self.assertEqual(params.get("explaintext"), 1)
                        self.assertEqual(params.get("redirects"), 1)
                        self.assertEqual(params.get("exintro"), 1)
                        self.assertEqual(params.get("explaintext"), 1)
                        self.assertNotIn("exchars", params)
                        self.assertEqual(params.get("format"), "json")
                        self.assertEqual(params.get("pageids"), str(page_id))
                        extract_text = (
                            "Python 3.14 — крупный релиз языка программирования Python,\n"
                            "вышедший с улучшенным JIT-компилятором и свободным GIL."
                            if is_ru
                            else "Python 3.14 is a major release of the Python programming language."
                        )
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        str(page_id): {
                                            "pageid": page_id,
                                            "title": "Python 3.14",
                                            "extract": extract_text,
                                        }
                                    }
                                }
                            },
                        )

                    wiki_search_params.append({"url": url, **params})
                    self.assertEqual(params.get("srsort"), "relevance")
                    self.assertEqual(params.get("srsearch"), "intitle:релиз Python 3.14")
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {
                                        "pageid": page_id,
                                        "title": "Python 3.14",
                                        "snippet": 'Вышел <span class="searchmatch">Python</span> 3.14 с обновлениями.',
                                    }
                                ]
                            }
                        },
                    )
                if "news.google.com/rss/search" in url:
                    news_calls.append((url, params, headers_dict))
                    hl = params.get("hl", "ru")
                    rss_xml = (
                        """<?xml version="1.0" encoding="UTF-8"?>
                        <rss version="2.0"><channel>
                          <item>
                            <title>Релиз Python 3.14 — Новости разработки</title>
                            <link>https://news.google.com/articles/python-3-14-ru</link>
                            <pubDate>Sat, 28 Nov 2026 12:00:00 GMT</pubDate>
                            <description>&lt;p&gt;Подробности нового релиза Python 3.14.&lt;/p&gt;</description>
                          </item>
                        </channel></rss>"""
                        if hl == "ru"
                        else """<?xml version="1.0" encoding="UTF-8"?>
                        <rss version="2.0"><channel>
                          <item>
                            <title>Python 3.14 Released Worldwide</title>
                            <link>https://news.google.com/articles/python-3-14-en</link>
                            <pubDate>Sat, 28 Nov 2026 14:00:00 GMT</pubDate>
                            <description>Global announcement of Python 3.14.</description>
                          </item>
                        </channel></rss>"""
                    )
                    return httpx.Response(200, text=rss_xml)
                raise AssertionError(f"Unexpected URL: {url}")

        async def _run_search():
            return await perform_web_search(
                _MockHybridSearchClient(),
                "Подскажи релиз Python 3.14?",
                search_mode="web",
                max_results=5,
            )

        with self.assertLogs("ilkor.search", level="INFO") as logs:
            result = asyncio.run(_run_search())

        self.assertEqual(result["wiki_count"], 2)
        self.assertEqual(result["news_count"], 2)
        self.assertEqual(result["count"], 4)
        self.assertEqual(len(wiki_search_params), 2)
        self.assertEqual(len(wiki_extract_params), 2)
        self.assertEqual(len(news_calls), 2)
        self.assertIn("Mozilla/5.0", news_calls[0][2].get("User-Agent", ""))
        self.assertTrue(all(h.get("User-Agent") == "IlkorAI/1.0" for _, h in wiki_calls))
        self.assertIn("<search_results>", result["context_text"])
        self.assertGreater(result["context_chars"], 100)

        wiki_ru = result["items"][0]
        self.assertEqual(wiki_ru["url"], "https://ru.wikipedia.org/wiki/Python_3.14")
        self.assertNotIn("<span", wiki_ru["snippet"])
        self.assertNotIn("\n", wiki_ru["snippet"])
        self.assertIn("крупный релиз языка программирования Python, вышедший с улучшенным JIT-компилятором", wiki_ru["snippet"])

        wiki_en = result["items"][1]
        self.assertEqual(wiki_en["url"], "https://en.wikipedia.org/wiki/Python_3.14")
        self.assertIn("major release of the Python programming language", wiki_en["snippet"])

        news_ru = result["items"][2]
        self.assertEqual(news_ru["url"], "https://news.google.com/articles/python-3-14-ru")
        self.assertIn("Sat, 28 Nov 2026", news_ru["snippet"])
        self.assertIn("Подробности нового релиза Python 3.14.", news_ru["snippet"])
        self.assertNotIn("<p>", news_ru["snippet"])

        joined_logs = "\n".join(logs.output)
        self.assertIn("wikipedia=2 | google_news=2 | chars=", joined_logs)

    def test_wikipedia_extracts_top2_limit_and_fallback(self):
        from backend.web_search import _search_via_wikipedia

        extract_requests: list[dict] = []

        class _MockTop2Client:
            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                self.assertEqual((headers or {}).get("User-Agent"), "IlkorAI/1.0")
                if params.get("list") == "search":
                    self.assertEqual(params.get("srsort"), "relevance")
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {"pageid": 11, "title": "Статья 1", "snippet": "Короткий сниппет 1"},
                                    {"pageid": 22, "title": "Статья 2", "snippet": "Короткий сниппет 2"},
                                    {"pageid": 33, "title": "Статья 3", "snippet": "Короткий <b>сниппет</b> 3"},
                                ]
                            }
                        },
                    )
                if params.get("prop") == "extracts":
                    self.assertEqual(params.get("redirects"), 1)
                    self.assertNotIn("exchars", params)
                    extract_requests.append(params)
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "pages": {
                                    "11": {"pageid": 11, "extract": "Полный вводный абзац первой статьи."},
                                    "22": {"pageid": 22, "extract": ""},
                                }
                            }
                        },
                    )
                raise AssertionError(f"Unexpected params: {params}")

        items = asyncio.run(_search_via_wikipedia(_MockTop2Client(), "Тестовый запрос", max_results=3))
        self.assertEqual(len(extract_requests), 1)
        self.assertEqual(extract_requests[0].get("pageids"), "11|22")
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["snippet"], "Полный вводный абзац первой статьи.")
        self.assertEqual(items[1]["snippet"], "Короткий сниппет 2")
        self.assertEqual(items[2]["snippet"], "Короткий сниппет 3")

        class _MockBrokenExtractClient:
            async def get(self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if params.get("list") == "search":
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {"pageid": 44, "title": "Статья 4", "snippet": "Резервный <span>сниппет</span> 4"},
                                ]
                            }
                        },
                    )
                if params.get("prop") == "extracts":
                    return httpx.Response(503, text="Service Unavailable")
                raise AssertionError(f"Unexpected params: {params}")

        with self.assertLogs("ilkor.search", level="WARNING") as warn_logs:
            fallback_items = asyncio.run(_search_via_wikipedia(_MockBrokenExtractClient(), "Запрос", max_results=1))
        self.assertEqual(len(fallback_items), 1)
        self.assertEqual(fallback_items[0]["snippet"], "Резервный сниппет 4")
        self.assertIn("HTTP 503", "\n".join(warn_logs.output))

        # Приоритет intitle: при 0 результатах откатывается к обычному поиску (srsort=relevance)
        title_fallback_searches: list[str] = []

        class _MockTitleFallbackClient:
            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if params.get("list") == "search":
                    self.assertEqual(params.get("srsort"), "relevance")
                    srsearch = str(params.get("srsearch", ""))
                    title_fallback_searches.append(srsearch)
                    if srsearch == "intitle:Редкая тема":
                        return httpx.Response(200, json={"query": {"search": []}})
                    if srsearch == "Редкая тема":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "search": [
                                        {"pageid": 51, "title": "Обзор редкой темы", "snippet": "Кратко 1"},
                                        {"pageid": 52, "title": "Детали редкой темы", "snippet": "Кратко 2"},
                                    ]
                                }
                            },
                        )
                    raise AssertionError(f"Unexpected srsearch: {srsearch}")
                if params.get("prop") == "extracts":
                    self.assertEqual(params.get("redirects"), 1)
                    self.assertNotIn("exchars", params)
                    self.assertEqual(params.get("pageids"), "51|52")
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "pages": {
                                    "51": {"pageid": 51, "extract": "Подробный абзац из обзора редкой темы."},
                                    "52": {"pageid": 52, "extract": "Подробный абзац про детали редкой темы."},
                                }
                            }
                        },
                    )
                raise AssertionError(f"Unexpected params: {params}")

        title_items = asyncio.run(
            _search_via_wikipedia(_MockTitleFallbackClient(), "Редкая тема", max_results=2)
        )
        self.assertEqual(title_fallback_searches, ["intitle:Редкая тема", "Редкая тема"])
        self.assertEqual(len(title_items), 2)
        self.assertEqual(title_items[0]["snippet"], "Подробный абзац из обзора редкой темы.")
        self.assertEqual(title_items[1]["snippet"], "Подробный абзац про детали редкой темы.")

    def test_extract_search_keywords_llm_and_stopword_fallback(self) -> None:
        from backend.web_search import extract_search_keywords

        llm_calls: list[tuple[str, dict]] = []

        class _MockKeywordLlmClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                llm_calls.append((url, json))
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": 'Запрос: "президент США 2026"!'}},
                )

        extracted = asyncio.run(
            extract_search_keywords(
                "Привет! Подскажи, пожалуйста, кто сейчас является президентом США в 2026 году?",
                client=_MockKeywordLlmClient(),
            )
        )
        self.assertEqual(extracted, "президент США 2026")
        self.assertEqual(len(llm_calls), 1)
        req_url, req_payload = llm_calls[0]
        self.assertTrue(req_url.endswith("/api/chat"))
        self.assertEqual(req_payload["model"], "ilkor-ai-flash")
        self.assertEqual(req_payload["keep_alive"], "10m")
        self.assertEqual(
            req_payload["options"],
            {"temperature": 0, "num_predict": 15, "num_ctx": 4096},
        )
        self.assertEqual(
            req_payload["messages"][0]["content"],
            "Преврати вопрос пользователя в короткий поисковый запрос из 2-4 ключевых слов "
            "без лишних слов и знаков препинания. Верни только запрос.",
        )

        class _MockFailingOllamaClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                raise httpx.ConnectError("Connection refused")

        with self.assertLogs("ilkor.search", level="WARNING"):
            fb_ru = asyncio.run(
                extract_search_keywords(
                    "Привет! Подскажи, пожалуйста, кто сейчас является президентом США в 2026 году?",
                    client=_MockFailingOllamaClient(),
                )
            )
        self.assertEqual(fb_ru, "президентом США 2026")

        with self.assertLogs("ilkor.search", level="WARNING"):
            fb_en = asyncio.run(
                extract_search_keywords(
                    "Please tell me what are the C++23 features today?",
                    client=_MockFailingOllamaClient(),
                )
            )
        self.assertEqual(fb_en, "C++23 features")

        with self.assertLogs("ilkor.search", level="WARNING"):
            fb_only_stop = asyncio.run(
                extract_search_keywords("кто что где", client=_MockFailingOllamaClient())
            )
        self.assertTrue(bool(fb_only_stop))

        class _MockRefusalClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "Извините, я не могу помочь"}},
                )

        fb_refusal = asyncio.run(
            extract_search_keywords(
                "Привет! Подскажи, пожалуйста, кто сейчас является президентом США в 2026 году?",
                client=_MockRefusalClient(),
            )
        )
        self.assertEqual(fb_refusal, "президентом США 2026")

        # Интеграция perform_web_search: гибридный поиск через Wikipedia API + Google News RSS
        wiki_seen: list[dict] = []

        class _MockFullSearchClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "квантовый компьютер"}},
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    is_ru = "ru.wikipedia.org" in url
                    pid = 77 if is_ru else 78
                    if params.get("prop") == "extracts":
                        self.assertEqual(params.get("redirects"), 1)
                        self.assertEqual(params.get("exintro"), 1)
                        self.assertEqual(params.get("explaintext"), 1)
                        self.assertNotIn("exchars", params)
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        str(pid): {
                                            "pageid": pid,
                                            "extract": (
                                                "Квантовый компьютер — вычислительное устройство на основе квантовых явлений."
                                                if is_ru
                                                else "A quantum computer is a computer that exploits quantum mechanical phenomena."
                                            ),
                                        }
                                    }
                                }
                            },
                        )
                    wiki_seen.append(params)
                    self.assertEqual(params.get("srsort"), "relevance")
                    self.assertEqual(params.get("srsearch"), "intitle:квантовый компьютер")
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {
                                        "pageid": pid,
                                        "title": "Квантовый компьютер" if is_ru else "Quantum computer",
                                        "snippet": "Кратко",
                                    }
                                ]
                            }
                        },
                    )
                if "news.google.com/rss/search" in url:
                    return httpx.Response(
                        200,
                        text='<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel></channel></rss>',
                    )
                raise AssertionError(f"Unexpected URL: {url}")

        full_result = asyncio.run(
            perform_web_search(
                _MockFullSearchClient(),
                "Привет! Подскажи, пожалуйста, как устроен квантовый компьютер в 2026 году?",
                search_mode="web",
                max_results=2,
            )
        )
        self.assertEqual(full_result["query"], "квантовый компьютер")
        self.assertGreaterEqual(len(wiki_seen), 1)
        self.assertEqual(full_result["count"], 2)
        self.assertIn("вычислительное устройство на основе квантовых явлений", full_result["items"][0]["snippet"])

    def test_pin_chat_migration_and_ordering(self) -> None:
        # Создаём старую БД со схемой chats без колонки is_pinned
        conn = sqlite3.connect(str(self._db_path))
        conn.executescript(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                username_lower TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                plan TEXT NOT NULL DEFAULT 'free',
                daily_count INTEGER NOT NULL DEFAULT 0,
                quota_reset_at TEXT,
                created_at TEXT NOT NULL,
                plan_updated_at TEXT
            );
            CREATE TABLE sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE TABLE chats (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                title TEXT NOT NULL DEFAULT 'Новый чат',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model_meta TEXT,
                sources TEXT,
                error TEXT,
                attachments TEXT,
                system_prompt TEXT,
                feedback TEXT,
                created_at TEXT NOT NULL
            );
            INSERT INTO chats (id, user_id, title, created_at, updated_at)
            VALUES ('old-chat-1', NULL, 'Старый чат', '2026-11-28T09:00:00Z', '2026-11-28T09:00:00Z');
            """
        )
        conn.close()

        with TestClient(app) as client:
            owner = self._register(client, "pin_owner")
            stranger = self._register(client, "pin_stranger")
            owner_headers = self._auth_headers(owner["token"])
            stranger_headers = self._auth_headers(stranger["token"])

            # Проверяем, что колонка is_pinned появилась в SQLite после init_db
            conn_check = sqlite3.connect(str(self._db_path))
            cols = {row[1] for row in conn_check.execute("PRAGMA table_info(chats);").fetchall()}
            old_row = conn_check.execute("SELECT is_pinned FROM chats WHERE id = 'old-chat-1';").fetchone()
            conn_check.close()
            self.assertIn("is_pinned", cols)
            self.assertEqual(old_row[0], 0)

            c2 = client.post("/api/chats", json={"title": "Чат 2"}, headers=owner_headers).json()
            c3 = client.post("/api/chats", json={"title": "Чат 3"}, headers=owner_headers).json()

            # Чужой пользователь не может закрепить чужой чат
            forbidden_pin = client.post(f"/api/chats/{c2['id']}/pin", headers=stranger_headers)
            self.assertEqual(forbidden_pin.status_code, 404)

            # Закрепляем самый старый чат old-chat-1 -> он должен встать первым
            pin_res = client.post("/api/chats/old-chat-1/pin", headers=owner_headers)
            self.assertEqual(pin_res.status_code, 200)
            self.assertTrue(pin_res.json()["is_pinned"])

            ordered_ids = [
                c["id"] for c in client.get("/api/chats", headers=owner_headers).json()["chats"]
            ]
            self.assertEqual(ordered_ids, ["old-chat-1", c3["id"], c2["id"]])

            # Повторный вызов снимает закрепление, возвращая сортировку по updated_at DESC
            unpin_res = client.post("/api/chats/old-chat-1/pin", headers=owner_headers)
            self.assertEqual(unpin_res.status_code, 200)
            self.assertFalse(unpin_res.json()["is_pinned"])

            restored_ids = [
                c["id"] for c in client.get("/api/chats", headers=owner_headers).json()["chats"]
            ]
            self.assertEqual(restored_ids, [c3["id"], c2["id"], "old-chat-1"])

    def test_incognito_chat_skips_sqlite_and_global_memory(self) -> None:
        with TestClient(app) as client:
            user = self._register(client, "incog_user")
            headers = self._auth_headers(user["token"])

            # Добавляем факт в глобальную память до режима инкогнито
            mem_res = client.post(
                "/api/memory",
                json={"fact": "Меня зовут Илья, пишу на Rust", "category": "name"},
                headers=headers,
            )
            self.assertEqual(mem_res.status_code, 201)

            conn = sqlite3.connect(str(self._db_path))
            before_counts = (
                conn.execute("SELECT COUNT(*) FROM chats;").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM messages;").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM global_memory;").fetchone()[0],
            )
            conn.close()

            fake_client = _FakeOllamaHttpClient(
                stream_tokens=["Ответ", " инкогнито"],
                memory_reply='{"facts": [{"fact": "Меня зовут Алекс, стек Go и Docker", "category": "stack"}]}',
            )
            app.state.http_client = fake_client

            res = client.post(
                "/api/chat",
                json={
                    "incognito": True,
                    "messages": [
                        {"role": "user", "content": "Первый вопрос"},
                        {"role": "assistant", "content": "Первый ответ"},
                    ],
                    "message": "Меня зовут Алекс, использую Go и Docker. Повтори.",
                    "mode": "manual",
                    "model": "ilkor-ai",
                },
                headers=headers,
            )
            self.assertEqual(res.status_code, 200)
            events = parse_sse_events(res.text)
            meta_ev = next(d for ev, d in events if ev == "meta")
            done_ev = next(d for ev, d in events if ev == "done")
            status_stages = [d.get("stage") for ev, d in events if ev == "status"]

            self.assertTrue(meta_ev["incognito"])
            self.assertIsNone(meta_ev["chat_id"])
            self.assertTrue(done_ev["incognito"])
            self.assertIsNone(done_ev["message_id"])
            self.assertIn("generating", status_stages)

            sent_messages = fake_client.recorded_streams[0][1]["messages"]
            sys_prompt = sent_messages[0]["content"]
            self.assertNotIn("Меня зовут Илья, пишу на Rust", sys_prompt)
            self.assertEqual(
                [m["content"] for m in sent_messages[1:]],
                [
                    "Первый вопрос",
                    "Первый ответ",
                    "Меня зовут Алекс, использую Go и Docker. Повтори.",
                ],
            )

            conn2 = sqlite3.connect(str(self._db_path))
            after_counts = (
                conn2.execute("SELECT COUNT(*) FROM chats;").fetchone()[0],
                conn2.execute("SELECT COUNT(*) FROM messages;").fetchone()[0],
                conn2.execute("SELECT COUNT(*) FROM global_memory;").fetchone()[0],
            )
            conn2.close()
            self.assertEqual(after_counts, before_counts)

    def test_tts_endpoint_cleans_markdown_and_selects_voice(self) -> None:
        from backend.routes.system_tts import (
            TTS_AUDIO_CACHE,
            clean_text_for_tts,
            format_tts_rate,
            get_tts_cache_key,
            select_tts_voice,
        )

        TTS_AUDIO_CACHE.clear()

        cleaned = clean_text_for_tts(
            "# Заголовок\n**Привет**, смотри [док](https://example.com)!\n```python\nprint('x')\n```"
        )
        self.assertNotIn("#", cleaned)
        self.assertNotIn("*", cleaned)
        self.assertNotIn("print('x')", cleaned)
        self.assertIn("Заголовок Привет, смотри док!", cleaned)

        html_cleaned = clean_text_for_tts(
            "<div>Привет,\nмир!</div> &amp; <b>тест: 1-2</b> ✨🚀★ <script>alert(1)</script> #*_`~<>& https://example.org/test"
        )
        self.assertEqual(html_cleaned, "Привет, мир! тест: 1-2")

        long_sentences = (
            ("Первое длинное предложение с полезным текстом для проверки обрезки по точке. " * 9)
            + "Финальное предложение внутри диапазона от шестисот до восьмисот символов. "
            + ("Хвост за пределами лимита который не должен попасть в ответ. " * 6)
        )
        truncated = clean_text_for_tts(long_sentences)
        self.assertGreaterEqual(len(truncated), 600)
        self.assertLessEqual(len(truncated), 800)
        self.assertTrue(truncated.endswith("."))
        self.assertNotIn("Хвост за пределами лимита", truncated)

        self.assertEqual(len(clean_text_for_tts("А" * 2000)), 800)

        self.assertEqual(select_tts_voice("Привет мир"), "ru-RU-DmitryNeural")
        self.assertEqual(select_tts_voice("Привет мир", "en-US-AndrewNeural"), "ru-RU-DmitryNeural")
        self.assertEqual(select_tts_voice("Hello world"), "en-US-AndrewNeural")
        self.assertEqual(format_tts_rate(1.25), "+25%")
        self.assertEqual(format_tts_rate(0.85), "-15%")

        captured_edge_calls: list[tuple[str, str, str]] = []
        captured_gtts_calls: list[tuple[str, str]] = []

        class _FakeEdgeCommunicate:
            def __init__(self, text: str, voice: str = "", *, rate: str = "+0%", **_kwargs) -> None:
                captured_edge_calls.append((text, voice, rate))
                self._text = text
                self._voice = voice
                self._rate = rate

            async def stream(self):
                yield {
                    "type": "audio",
                    "data": f"FAKE_EDGE_{self._voice}_{self._rate}:{self._text[:16]}".encode("utf-8"),
                }

        class _FailingEdgeCommunicate:
            def __init__(self, *_args, **_kwargs) -> None:
                pass

            async def stream(self):
                raise ConnectionError("Edge TTS temporarily unavailable")
                yield  # pragma: no cover

        class _FakeGTTS:
            def __init__(self, text: str, lang: str = "en", **_kwargs) -> None:
                captured_gtts_calls.append((text, lang))
                self._text = text
                self._lang = lang

            def write_to_fp(self, fp) -> None:
                fp.write(f"FAKE_GTTS_{self._lang}:{self._text[:16]}".encode("utf-8"))

        with TestClient(app) as client:
            user = self._register(client, "tts_user")
            headers = self._auth_headers(user["token"])

            tts_stdout = io.StringIO()
            with (
                patch("edge_tts.Communicate", _FakeEdgeCommunicate),
                patch("gtts.gTTS", _FakeGTTS),
                patch("sys.stdout", tts_stdout),
            ):
                ru_res = client.post(
                    "/api/tts",
                    json={
                        "text": "# План\n**Готово**: смотри [ссылку](https://example.com)\n```js\nalert(1)\n```",
                    },
                    headers=headers,
                )
                self.assertEqual(ru_res.status_code, 200)
                self.assertEqual(ru_res.headers.get("content-type"), "audio/mpeg")
                self.assertEqual(ru_res.headers.get("x-tts-engine"), "edge-tts")
                self.assertEqual(ru_res.headers.get("x-tts-voice"), "ru-RU-DmitryNeural")
                self.assertEqual(ru_res.headers.get("x-tts-cache"), "MISS")

                # Повторный запрос того же текста/голоса/скорости отдаётся из кэша
                ru_cached_res = client.post(
                    "/api/tts",
                    json={
                        "text": "# План\n**Готово**: смотри [ссылку](https://example.com)\n```js\nalert(1)\n```",
                    },
                    headers=headers,
                )
                self.assertEqual(ru_cached_res.status_code, 200)
                self.assertEqual(ru_cached_res.headers.get("x-tts-cache"), "HIT")
                self.assertEqual(ru_cached_res.content, ru_res.content)

                # Смена голоса (Светлана) и скорости (1.25x) должна пробивать кэш и генерировать новое аудио
                ru_svetlana_res = client.post(
                    "/api/tts",
                    json={
                        "text": "# План\n**Готово**: смотри [ссылку](https://example.com)\n```js\nalert(1)\n```",
                        "voice": "ru-RU-SvetlanaNeural",
                        "rate": 1.25,
                    },
                    headers=headers,
                )
                self.assertEqual(ru_svetlana_res.status_code, 200)
                self.assertEqual(ru_svetlana_res.headers.get("x-tts-engine"), "edge-tts")
                self.assertEqual(ru_svetlana_res.headers.get("x-tts-voice"), "ru-RU-SvetlanaNeural")
                self.assertEqual(ru_svetlana_res.headers.get("x-tts-rate"), "+25%")
                self.assertEqual(ru_svetlana_res.headers.get("x-tts-cache"), "MISS")
                self.assertNotEqual(ru_svetlana_res.content, ru_res.content)

                en_res = client.post(
                    "/api/tts",
                    json={"text": "Hello **world** from `Ilkor AI`!"},
                    headers=headers,
                )
                self.assertEqual(en_res.status_code, 200)
                self.assertEqual(en_res.headers.get("x-tts-engine"), "edge-tts")
                self.assertEqual(en_res.headers.get("x-tts-voice"), "en-US-AndrewNeural")
                self.assertEqual(en_res.headers.get("x-tts-cache"), "MISS")

                code_only_res = client.post(
                    "/api/tts",
                    json={"text": "```python\nx = 1\n```"},
                    headers=headers,
                )
                self.assertEqual(code_only_res.status_code, 200)
                self.assertEqual(code_only_res.headers.get("x-tts-engine"), "edge-tts")
                self.assertEqual(code_only_res.headers.get("x-tts-voice"), "ru-RU-DmitryNeural")

                huge_code_msg = "Привет!\n```html\n" + ("<div>test</div>\n" * 1700) + "```"
                self.assertGreater(len(huge_code_msg), 25000)
                huge_res = client.post(
                    "/api/tts",
                    json={"text": huge_code_msg},
                    headers=headers,
                )
                self.assertEqual(huge_res.status_code, 200)

                # Проверка лимита кэша (максимум 50 последних записей по ключу text+engine+voice+rate)
                with patch("config.RATE_LIMIT_TTS_PER_MIN", 100):
                    for idx in range(55):
                        cache_fill_res = client.post(
                            "/api/tts",
                            json={"text": f"Кэш тест номер {idx}"},
                            headers=headers,
                        )
                        self.assertEqual(cache_fill_res.status_code, 200)
                app.state.rate_limit_buckets.pop("tts", None)

                self.assertEqual(len(TTS_AUDIO_CACHE), 50)
                self.assertNotIn(get_tts_cache_key("Кэш тест номер 0"), TTS_AUDIO_CACHE)
                self.assertIn(get_tts_cache_key("Кэш тест номер 54"), TTS_AUDIO_CACHE)

            self.assertIn("TTS TEXT:", tts_stdout.getvalue())
            # 1 ru + 0 (hit) + 1 svetlana + 1 en + 1 code_only + 1 huge + 55 loop = 60 вызовов edge-tts
            self.assertEqual(len(captured_edge_calls), 60)
            self.assertEqual(len(captured_gtts_calls), 0)
            self.assertEqual(captured_edge_calls[0][1], "ru-RU-DmitryNeural")
            self.assertEqual(captured_edge_calls[0][2], "+0%")
            self.assertNotIn("alert(1)", captured_edge_calls[0][0])
            self.assertEqual(captured_edge_calls[1][1], "ru-RU-SvetlanaNeural")
            self.assertEqual(captured_edge_calls[1][2], "+25%")
            self.assertEqual(captured_edge_calls[2], ("Hello world from Ilkor AI!", "en-US-AndrewNeural", "+0%"))
            self.assertEqual(captured_edge_calls[3], ("Нет текста для озвучивания", "ru-RU-DmitryNeural", "+0%"))
            self.assertEqual(captured_edge_calls[4], ("Привет!", "ru-RU-DmitryNeural", "+0%"))

            # Автоматический fallback на gTTS при сбое edge-tts
            with (
                patch("edge_tts.Communicate", _FailingEdgeCommunicate),
                patch("gtts.gTTS", _FakeGTTS),
            ):
                fb_res = client.post(
                    "/api/tts",
                    json={"text": "Проверка резервного синтеза речи"},
                    headers=headers,
                )
            self.assertEqual(fb_res.status_code, 200)
            self.assertEqual(fb_res.headers.get("x-tts-engine"), "gtts:ru")
            self.assertEqual(fb_res.headers.get("x-tts-cache"), "MISS")
            self.assertEqual(len(captured_gtts_calls), 1)

            class _FailingGTTS:
                def __init__(self, text: str, lang: str = "en", **_kwargs) -> None:
                    _ = text, lang

                def write_to_fp(self, fp) -> None:
                    _ = fp
                    raise ConnectionError("Offline: Failed to connect to Google TTS")

            captured_stdout = io.StringIO()
            captured_stderr = io.StringIO()
            with (
                patch("edge_tts.Communicate", _FailingEdgeCommunicate),
                patch("gtts.gTTS", _FailingGTTS),
                patch("sys.stdout", captured_stdout),
                patch("sys.stderr", captured_stderr),
                self.assertLogs("ilkor.system_tts", level="ERROR") as log_ctx,
            ):
                err_res = client.post(
                    "/api/tts",
                    json={"text": "Уникальный текст для проверки ошибки без кэша"},
                    headers=headers,
                )

            self.assertEqual(err_res.status_code, 500)
            err_data = err_res.json()
            self.assertEqual(err_data.get("error_code"), "tts_unavailable")
            self.assertNotIn("Failed to connect to Google TTS", err_data["detail"])
            self.assertNotIn("error_type", err_data)
            self.assertNotIn("Проверьте подключение к интернету", err_res.text)
            self.assertIn("TTS TEXT:", captured_stdout.getvalue())
            self.assertIn("Failed to connect to Google TTS", captured_stdout.getvalue())
            self.assertIn(
                "Failed to connect to Google TTS",
                "\n".join(log_ctx.output),
            )

    def test_health_reports_background_tasks_and_active_generations(self) -> None:
        class _FakeTask:
            def __init__(self, is_done: bool) -> None:
                self._is_done = is_done

            def done(self) -> bool:
                return self._is_done

        with TestClient(app) as client:
            # Без авторизации /api/health не раскрывает ollama_url и внутренние счётчики
            anon_res = client.get("/api/health")
            self.assertEqual(anon_res.status_code, 200)
            anon_data = anon_res.json()
            self.assertEqual(anon_data["status"], "ok")
            self.assertNotIn("ollama_url", anon_data)
            self.assertNotIn("active_generations", anon_data)
            self.assertNotIn("bg_tasks_count", anon_data)

            admin = self._register(client, "health_admin")
            admin_h = self._auth_headers(admin["token"])

            idle_res = client.get("/api/health", headers=admin_h)
            self.assertEqual(idle_res.status_code, 200)
            idle_data = idle_res.json()
            self.assertEqual(idle_data["status"], "ok")
            self.assertNotIn("ollama_url", idle_data)
            self.assertEqual(idle_data["active_generations"], 0)
            self.assertEqual(idle_data["bg_tasks_count"], 0)
            self.assertFalse(idle_data["is_busy"])

            prev_tasks = set(app.state.bg_tasks)
            try:
                app.state.active_generations = 2
                app.state.bg_tasks = {_FakeTask(False), _FakeTask(True)}
                busy_res = client.get("/api/health", headers=admin_h)
                self.assertEqual(busy_res.status_code, 200)
                busy_data = busy_res.json()
                self.assertEqual(busy_data["active_generations"], 2)
                self.assertEqual(busy_data["bg_tasks_count"], 1)
                self.assertTrue(busy_data["is_busy"])
            finally:
                app.state.active_generations = 0
                app.state.bg_tasks = prev_tasks

    def test_thinking_payload_fallback_and_stream_merging(self) -> None:
        from backend.ollama_client import ThinkingStreamSplitter, strip_think_tags

        # Проверка потокового разделителя на разорванных тегах <think>...</think>
        splitter_on = ThinkingStreamSplitter(allow_thinking=True)
        chunks = [
            ("", "<thi"),
            ("", "nk>Шаг первый"),
            ("", "</thi"),
            ("", "nk>\n\nГотовый текст"),
        ]
        got_think = []
        got_content = []
        for t, c in chunks:
            dt, dc = splitter_on.feed(t, c)
            got_think.append(dt)
            got_content.append(dc)
        ft, fc = splitter_on.flush()
        got_think.append(ft)
        got_content.append(fc)
        self.assertEqual("".join(got_think), "Шаг первый")
        self.assertEqual("".join(got_content), "Готовый текст")

        splitter_off = ThinkingStreamSplitter(allow_thinking=False)
        off_content = []
        for t, c in chunks:
            dt, dc = splitter_off.feed(t, c)
            self.assertEqual(dt, "")
            off_content.append(dc)
        ft2, fc2 = splitter_off.flush()
        self.assertEqual(ft2, "")
        off_content.append(fc2)
        self.assertEqual("".join(off_content), "Готовый текст")
        self.assertEqual(strip_think_tags("<think>секрет</think>\n\nОтвет"), "Ответ")

        class _ThinkingOllamaClient(_FakeOllamaHttpClient):
            def __init__(self, *, reject_think: bool = False, inline_tags: bool = False) -> None:
                super().__init__(router_reply="PRO")
                self.reject_think = reject_think
                self.inline_tags = inline_tags

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                if self.reject_think and "think" in json:
                    yield _FakeStreamResponse(
                        400,
                        body=b'{"error":"\\"ilkor-ai-pro\\" does not support thinking"}',
                    )
                    return

                if self.inline_tags:
                    lines = [
                        '{"message":{"role":"assistant","content":"<think>Скрытое рассуждение"},"done":false}',
                        '{"message":{"role":"assistant","content":"</think>\\n\\nЧистый ответ"}, "done":false}',
                        '{"message":{"role":"assistant","content":""},"done":true,"eval_count":9,"total_duration":100000000}',
                    ]
                else:
                    lines = [
                        '{"message":{"role":"assistant","thinking":"Шаг 1: понять суть. ","content":""},"done":false}',
                        '{"message":{"role":"assistant","thinking":"Шаг 2: дать ответ.","content":""},"done":false}',
                        '{"message":{"role":"assistant","thinking":"","content":"Готовый ответ"},"done":false}',
                        '{"message":{"role":"assistant","content":""},"done":true,"eval_count":15,"total_duration":120000000}',
                    ]
                yield _FakeStreamResponse(200, lines=lines)

        with TestClient(app) as client:
            # Первый пользователь получает роль admin (есть Pro-доступ)
            user = self._register(client, "thinker")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Think"}, headers=headers).json()["id"]

            # 1. Ilkor AI Pro + Авто на сложной задаче: раздельные SSE thinking и token + сохранение <think> в БД
            thinking_client = _ThinkingOllamaClient(reject_think=False)
            app.state.http_client = thinking_client
            res_ok = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Спроектируй архитектуру и разбери ТЗ для сервиса аналитики",
                    "mode": "auto",
                },
                headers=headers,
            )
            self.assertEqual(res_ok.status_code, 200)
            self.assertEqual(len(thinking_client.recorded_streams), 1)
            sent_payload = thinking_client.recorded_streams[0][1]
            self.assertEqual(sent_payload.get("model"), "ilkor-ai-pro")
            self.assertIs(sent_payload.get("think"), True)
            self.assertEqual(sent_payload.get("keep_alive"), "10m")
            self.assertEqual((sent_payload.get("options") or {}).get("num_ctx"), 4096)
            self.assertIn("пошаговый", sent_payload["messages"][0]["content"])
            self.assertNotIn("<think>", sent_payload["messages"][0]["content"])
            self.assertNotIn("<thinking>", sent_payload["messages"][0]["content"])
            self.assertNotIn("</thought>", sent_payload["messages"][0]["content"])
            self.assertIn("Ilkor AI 1.0 Pro", sent_payload["messages"][0]["content"])

            ok_events = parse_sse_events(res_ok.text)
            self.assertEqual(ok_events[0][0], "meta")
            self.assertEqual(ok_events[0][1]["model"], "ilkor-pro")
            self.assertNotIn("ollama_model", ok_events[0][1])
            thinking_text = "".join(
                d.get("content", "") for ev, d in ok_events if ev == "thinking"
            )
            tokens_text = "".join(
                d.get("content", "") for ev, d in ok_events if ev == "token"
            )
            self.assertEqual(thinking_text, "Шаг 1: понять суть. Шаг 2: дать ответ.")
            self.assertEqual(tokens_text, "Готовый ответ")

            chat_data = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            self.assertEqual(
                chat_data["messages"][-1]["content"],
                "<think>\nШаг 1: понять суть. Шаг 2: дать ответ.\n</think>\n\nГотовый ответ",
            )

            # 2. Модель отклоняет think (HTTP 400) -> автоматический retry без think
            fallback_client = _ThinkingOllamaClient(reject_think=True)
            app.state.http_client = fallback_client
            res_fb = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Второй Pro-вопрос",
                    "mode": "manual",
                    "model": "ilkor-pro",
                },
                headers=headers,
            )
            self.assertEqual(res_fb.status_code, 200)
            self.assertEqual(len(fallback_client.recorded_streams), 2)
            self.assertIs(fallback_client.recorded_streams[0][1].get("think"), True)
            self.assertNotIn("think", fallback_client.recorded_streams[1][1])

            # 3. Ilkor AI Pro с enable_thinking=False: think=False, без инструкции и без <think> в токенах
            pro_off_client = _ThinkingOllamaClient(inline_tags=True)
            app.state.http_client = pro_off_client
            res_pro_off = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Ответь кратко",
                    "mode": "manual",
                    "model": "ilkor-pro",
                    "enable_thinking": False,
                },
                headers=headers,
            )
            self.assertEqual(res_pro_off.status_code, 200)
            off_payload = pro_off_client.recorded_streams[0][1]
            self.assertEqual(off_payload.get("model"), "ilkor-ai-pro")
            self.assertIs(off_payload.get("think"), False)
            self.assertNotIn("<think>", off_payload["messages"][0]["content"])
            pro_off_events = parse_sse_events(res_pro_off.text)
            self.assertFalse(any(ev == "thinking" for ev, _ in pro_off_events))
            self.assertEqual(
                "".join(d.get("content", "") for ev, d in pro_off_events if ev == "token"),
                "Чистый ответ",
            )

            # 4. Ilkor AI Flash: управляемый режим «Думать» (enable_thinking=True -> think=True)
            flash_client = _ThinkingOllamaClient(inline_tags=True)
            app.state.http_client = flash_client
            res_flash = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Вопрос с режимом «Думать» на Flash",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": True,
                },
                headers=headers,
            )
            self.assertEqual(res_flash.status_code, 200)
            flash_payload = flash_client.recorded_streams[0][1]
            self.assertEqual(flash_payload.get("model"), "ilkor-ai-flash")
            self.assertIs(flash_payload.get("think"), True)
            self.assertEqual(flash_payload.get("keep_alive"), "10m")
            self.assertEqual((flash_payload.get("options") or {}).get("num_ctx"), 4096)
            self.assertIn("Ilkor AI 1.5 Flash", flash_payload["messages"][0]["content"])
            flash_events = parse_sse_events(res_flash.text)
            self.assertTrue(any(ev == "thinking" for ev, _ in flash_events))

            # 5. Ilkor AI Flash-Lite: даже с enable_thinking=True передаёт think=False и вырезает случайные <think>
            lite_client = _ThinkingOllamaClient(inline_tags=True)
            app.state.http_client = lite_client
            res_lite = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Быстрый вопрос на Flash-Lite",
                    "mode": "manual",
                    "model": "ilkor-flash-lite",
                    "enable_thinking": True,
                },
                headers=headers,
            )
            self.assertEqual(res_lite.status_code, 200)
            lite_payload = lite_client.recorded_streams[0][1]
            self.assertEqual(lite_payload.get("model"), "ilkor-ai-flash-lite")
            self.assertIs(lite_payload.get("think"), False)
            self.assertEqual(lite_payload.get("keep_alive"), "10m")
            self.assertEqual((lite_payload.get("options") or {}).get("num_ctx"), 4096)
            self.assertNotIn("<think>", lite_payload["messages"][0]["content"])
            self.assertIn("Ilkor AI 1.0 Flash-Lite", lite_payload["messages"][0]["content"])
            lite_events = parse_sse_events(res_lite.text)
            self.assertFalse(any(ev == "thinking" for ev, _ in lite_events))
            self.assertEqual(
                "".join(d.get("content", "") for ev, d in lite_events if ev == "token"),
                "Чистый ответ",
            )

    def test_pro_access_gating_smart_auto_routing_and_ollama_options(self) -> None:
        with TestClient(app) as client:
            admin = self._register(client, "admin_owner")
            free_user = self._register(client, "free_member")
            admin_headers = self._auth_headers(admin["token"])
            free_headers = self._auth_headers(free_user["token"])

            self.assertTrue(admin["user"]["has_pro_access"])
            self.assertFalse(free_user["user"]["has_pro_access"])

            app.state.http_client = _FakeOllamaHttpClient(router_reply="FLASH")
            models_free = client.get("/api/models", headers=free_headers).json()
            self.assertEqual(
                [m["id"] for m in models_free["models"]],
                [
                    "ilkor-1.5-flash-lite",
                    "ilkor-flash",
                    "ilkor-pro",
                    "ilkor-flash-lite",
                    "ilkor-vision",
                ],
            )
            self.assertEqual(
                [m["id"] for m in models_free["models"] if m.get("category") == "main"],
                ["ilkor-1.5-flash-lite", "ilkor-flash", "ilkor-pro"],
            )
            self.assertEqual(
                [m["id"] for m in models_free["models"] if m.get("category") == "secondary"],
                ["ilkor-flash-lite", "ilkor-vision"],
            )
            self.assertFalse(models_free["has_pro_access"])
            for entry in models_free["models"]:
                self.assertNotIn("ollama_model", entry)
            self.assertNotIn("qwen", json.dumps(models_free).lower())
            pro_entry_free = next(m for m in models_free["models"] if m["id"] == "ilkor-pro")
            self.assertFalse(pro_entry_free["locked"])
            self.assertEqual(pro_entry_free["quota"]["limit"], 2)
            self.assertEqual(models_free["teaser_models"][0]["id"], "ilkor-ultra")
            self.assertEqual(models_free["teaser_models"][0]["badge"], "Скоро")

            models_admin = client.get("/api/models", headers=admin_headers).json()
            self.assertTrue(models_admin["has_pro_access"])
            self.assertFalse(
                next(m for m in models_admin["models"] if m["id"] == "ilkor-pro")["locked"]
            )

            # Если администратор отключил Pro пользователю (allow_pro=False) -> HTTP 403 без списания квоты
            blocked_pro_user = self._register(client, "blocked_pro_member")
            client.patch(
                f"/api/admin/users/{blocked_pro_user['user']['id']}",
                json={"allow_pro": False},
                headers=admin_headers,
            )
            blocked_pro_headers = self._auth_headers(blocked_pro_user["token"])
            free_chat = client.post("/api/chats", json={}, headers=free_headers).json()
            bypass_res = client.post(
                "/api/chat",
                json={
                    "message": "Попытка прямого доступа к Pro при запрете",
                    "mode": "manual",
                    "model": "ilkor-pro",
                    "incognito": True,
                },
                headers=blocked_pro_headers,
            )
            self.assertEqual(bypass_res.status_code, 403)
            me_after = client.get("/api/auth/me", headers=blocked_pro_headers).json()["user"]
            self.assertEqual(me_after["quota"]["used"], 0)

            # Free-пользователь в режиме «Авто» даже на длинном (>120 символов) запросе всегда идёт на Ilkor AI Flash
            free_auto_client = _FakeOllamaHttpClient(router_reply="PRO", stream_tokens=["OK"])
            app.state.http_client = free_auto_client
            long_prompt = (
                "Проведи подробный архитектурный анализ распределённой системы очередей, "
                "оцени риски отказоустойчивости и предложи пошаговый план миграции базы данных."
            )
            self.assertGreater(len(long_prompt), 120)
            res_free_auto = client.post(
                "/api/chat",
                json={"chat_id": free_chat["id"], "message": long_prompt, "mode": "auto"},
                headers=free_headers,
            )
            self.assertEqual(res_free_auto.status_code, 200)
            free_auto_events = parse_sse_events(res_free_auto.text)
            self.assertEqual(free_auto_events[0][1]["model"], "ilkor-flash")
            self.assertNotIn("ollama_model", free_auto_events[0][1])
            self.assertEqual(free_auto_client.recorded_streams[0][1]["model"], "ilkor-ai-flash")
            self.assertEqual(free_auto_client.recorded_streams[0][1]["keep_alive"], "10m")
            self.assertEqual(free_auto_client.recorded_streams[0][1]["options"]["num_ctx"], 4096)

            # Самостоятельное бесплатное переключение на Pro закрыто (403); выдаём Pro через админку
            blocked_upgrade = client.post(
                "/api/subscription/plan",
                json={"plan": "pro"},
                headers=free_headers,
            )
            self.assertEqual(blocked_upgrade.status_code, 403)

            up_res = client.patch(
                f"/api/admin/users/{free_user['user']['id']}",
                json={"permanent": True},
                headers=admin_headers,
            )
            self.assertEqual(up_res.status_code, 200)
            self.assertTrue(up_res.json()["user"]["has_pro_access"])

            pro_auto_client = _FakeOllamaHttpClient(router_reply="FLASH", stream_tokens=["Pro OK"])
            app.state.http_client = pro_auto_client
            res_pro_long = client.post(
                "/api/chat",
                json={"chat_id": free_chat["id"], "message": long_prompt, "mode": "auto"},
                headers=free_headers,
            )
            self.assertEqual(res_pro_long.status_code, 200)
            self.assertEqual(parse_sse_events(res_pro_long.text)[0][1]["model"], "ilkor-pro")
            self.assertEqual(pro_auto_client.recorded_streams[0][1]["model"], "ilkor-ai-pro")

            # Вложение файла в режиме Авто при Pro-доступе тоже направляется на Pro
            pro_att_client = _FakeOllamaHttpClient(router_reply="FLASH", stream_tokens=["Файл ок"])
            app.state.http_client = pro_att_client
            res_att = client.post(
                "/api/chat",
                json={
                    "chat_id": free_chat["id"],
                    "message": "Проверь файл",
                    "mode": "auto",
                    "attachments": [
                        {
                            "filename": "spec.txt",
                            "extension": ".txt",
                            "size_bytes": 16,
                            "extracted_text": "ТЗ тест",
                        }
                    ],
                },
                headers=free_headers,
            )
            self.assertEqual(res_att.status_code, 200)
            self.assertEqual(parse_sse_events(res_att.text)[0][1]["model"], "ilkor-pro")

            # Приветствие уходит в мгновенный Ilkor AI Flash-Lite без обращения к роутеру,
            # а средний запрос для Pro-пользователя проверяет параметры роутера (ilkor-ai-flash)
            pro_short_client = _FakeOllamaHttpClient(router_reply="FLASH", stream_tokens=["Кратко"])
            app.state.http_client = pro_short_client
            res_greet_auto = client.post(
                "/api/chat",
                json={"chat_id": free_chat["id"], "message": "Привет!", "mode": "auto"},
                headers=free_headers,
            )
            self.assertEqual(res_greet_auto.status_code, 200)
            self.assertEqual(parse_sse_events(res_greet_auto.text)[0][1]["model"], "ilkor-1.5-flash-lite")

            res_short_auto = client.post(
                "/api/chat",
                json={
                    "chat_id": free_chat["id"],
                    "message": "Объясни разницу между list и tuple в Python.",
                    "mode": "auto",
                },
                headers=free_headers,
            )
            self.assertEqual(res_short_auto.status_code, 200)
            self.assertEqual(parse_sse_events(res_short_auto.text)[0][1]["model"], "ilkor-flash")
            router_post = pro_short_client.recorded_posts[0][1]
            self.assertEqual(router_post["model"], "ilkor-ai-flash")
            self.assertEqual(router_post["keep_alive"], "10m")
            self.assertEqual(router_post["options"]["num_ctx"], 4096)

    def test_rag_query_rewriting_page_extraction_and_budget(self) -> None:
        from backend.web_search import enrich_search_results, fetch_page_content, rewrite_search_queries
        from config import build_runtime_system_prompt

        # 1. Query rewriting с учётом последних ходов диалога через Ilkor AI 1.5 Flash-Lite (think=False)
        ollama_mock = _FakeOllamaHttpClient(
            rewrite_reply="1. FastAPI 2026 release notes\n2. FastAPI changelog updates"
        )
        queries = asyncio.run(
            rewrite_search_queries(
                ollama_mock,
                "А какие главные изменения там появились?",
                dialog_history=[
                    {"role": "user", "content": "Расскажи про фреймворк FastAPI"},
                    {"role": "assistant", "content": "FastAPI — быстрый веб-фреймворк для Python."},
                ],
            )
        )
        self.assertEqual(queries, ["FastAPI 2026 release notes", "FastAPI changelog updates"])
        rewrite_payload = ollama_mock.recorded_posts[0][1]
        self.assertEqual(rewrite_payload["model"], "ilkor-ai-1.5-flash-lite")
        self.assertIs(rewrite_payload["think"], False)
        self.assertEqual(rewrite_payload["keep_alive"], "10m")
        self.assertEqual(rewrite_payload["options"]["num_ctx"], 4096)
        self.assertIn("FastAPI", rewrite_payload["messages"][1]["content"])

        # 2. Извлечение страницы: прямая загрузка HTML (trafilatura) + fallback через r.jina.ai
        class _RagFetchClient:
            async def get(_mock_self, url: str, **kwargs):
                if url == "https://example.org/article":
                    html_doc = (
                        "<html><body><article><h1>Python 3.14 Overview</h1>"
                        "<p>"
                        + ("Подробная статья о новых возможностях интерпретатора Python 3.14 и оптимизациях. " * 4)
                        + "</p></article></body></html>"
                    )
                    return httpx.Response(200, text=html_doc, headers={"content-type": "text/html"})
                if url == "https://blocked.example.com/news":
                    return httpx.Response(403, text="Forbidden")
                if url == "https://r.jina.ai/https://blocked.example.com/news":
                    return httpx.Response(
                        200,
                        text="Title: Blocked\nMarkdown Content:\nЧистый текст статьи, полученный через резервный парсер Jina AI без блокировок и рекламы.",
                    )
                raise httpx.TimeoutException("Timed out")

        direct_text = asyncio.run(fetch_page_content(_RagFetchClient(), "https://example.org/article"))
        self.assertIn("Python 3.14", direct_text)

        jina_text = asyncio.run(fetch_page_content(_RagFetchClient(), "https://blocked.example.com/news"))
        self.assertIn("резервный парсер Jina AI", jina_text)

        dead_text = asyncio.run(fetch_page_content(_RagFetchClient(), "https://timeout.example.org/dead"))
        self.assertEqual(dead_text, "")

        # 3. Контроль бюджета: <= 1200 на источник, суммарно <= 3600 символов в <search_results> (надёжно в пределах num_ctx=4096)
        long_para = "Факт " * 800  # ~4000 символов на каждую страницу

        class _HeavyPageClient:
            async def get(_mock_self, url: str, **kwargs):
                return httpx.Response(
                    200,
                    text=f"<html><body><article><p>{long_para}</p></article></body></html>",
                    headers={"content-type": "text/html"},
                )

        items = [
            {"title": f"Src {i}", "url": f"https://example.net/p{i}", "domain": "example.net", "snippet": "короткий сниппет"}
            for i in range(1, 5)
        ]
        enriched = asyncio.run(enrich_search_results(_HeavyPageClient(), items))
        for item in enriched[:3]:
            self.assertLessEqual(len(item.get("full_text", "")), 1200)
        prompt = build_runtime_system_prompt("ilkor-pro", search_results=enriched, search_query="test")
        self.assertIn("<search_results>", prompt)
        self.assertIn("</search_results>", prompt)
        self.assertIn("Категорически ЗАПРЕЩЕНО выдумывать", prompt)
        self.assertIn("[1], [2]", prompt)
        search_inner = prompt.split("<search_results>", 1)[1].split("</search_results>", 1)[0]
        self.assertLessEqual(sum(len(it.get("full_text", "")) for it in enriched), 3600)
        self.assertLess(len(search_inner), 4300)

    def test_legacy_sqlite_models_normalized_on_load(self) -> None:
        with TestClient(app) as client:
            reg = self._register(client, "legacy_reader")
            headers = self._auth_headers(reg["token"])
            chat_id = client.post("/api/chats", json={"title": "Legacy Models"}, headers=headers).json()["id"]

            conn = sqlite3.connect(str(self._db_path))
            now_iso = "2026-11-28T10:00:00Z"
            for idx, legacy_id in enumerate(("legacy-mode-a", "legacy-mode-b", "legacy-mode-c"), start=1):
                meta = json.dumps({"model": legacy_id, "name": legacy_id, "badge": legacy_id, "mode": "auto"}, ensure_ascii=False)
                conn.execute(
                    """
                    INSERT INTO messages (chat_id, role, content, model_meta, sources, error, created_at)
                    VALUES (?, 'assistant', ?, ?, '[]', NULL, ?)
                    """,
                    (chat_id, f"Ответ {idx}", meta, now_iso),
                )
            conn.commit()
            conn.close()

            chat_res = client.get(f"/api/chats/{chat_id}", headers=headers)
            self.assertEqual(chat_res.status_code, 200)
            msgs = chat_res.json()["messages"]
            self.assertEqual(len(msgs), 3)
            for msg in msgs:
                self.assertEqual(msg["model_meta"]["model"], "ilkor-flash")
                self.assertEqual(msg["model_meta"]["name"], "Ilkor AI 1.5 Flash")
                self.assertEqual(msg["model_meta"]["badge"], "Ilkor AI 1.5 Flash")
                self.assertNotIn("ollama_model", msg["model_meta"])
                self.assertTrue(msg["model_meta"]["supports_thinking"])
            from config import MODELS, FLASH_MODEL_ID
            self.assertFalse(MODELS[FLASH_MODEL_ID]["default_thinking"])

    def test_news_vs_encyclopedia_split_wiki_noise_filter_and_prompt_guardrails(self) -> None:
        from backend.web_search import _classify_search_intent, _is_noisy_wikipedia_title
        from config import (
            MODEL_SYSTEM_HINTS,
            build_runtime_system_prompt,
            inject_search_context_into_user_message,
        )

        # 1. Разделение интентов: новости/конфликты vs энциклопедия/биографии vs гибрид
        self.assertEqual(_classify_search_intent("Война США и Ирана 2026: что произошло?"), "news")
        self.assertEqual(_classify_search_intent("Экономический кризис в Европе 2025"), "news")
        self.assertEqual(_classify_search_intent("Кто такой Алан Тьюринг?"), "encyclopedia")
        self.assertEqual(_classify_search_intent("Что такое квантовая запутанность?"), "encyclopedia")
        self.assertEqual(_classify_search_intent("Подскажи релиз Python 3.14?"), "hybrid")

        # 2. Фильтрация мусорных заголовков Википедии (года и поп-культура)
        self.assertTrue(_is_noisy_wikipedia_title("2026 год", "Война США и Ирана 2026"))
        self.assertTrue(_is_noisy_wikipedia_title("List of conflicts", "US Iran conflict"))
        self.assertTrue(_is_noisy_wikipedia_title("Iran (film)", "США Иран конфликт"))
        self.assertFalse(_is_noisy_wikipedia_title("Iran (film)", "Кто снял фильм Iran (film)?"))
        self.assertFalse(_is_noisy_wikipedia_title("Алан Тьюринг", "Кто такой Алан Тьюринг?"))

        # 3. В обычном web-поиске Wikipedia опрашивается параллельно, но мусорные заголовки ('2026 год') отсекаются,
        # а при 0 валидных статей Википедии и 404 у DuckDuckGo срабатывают RU+EN Google News RSS
        wiki_calls: list[str] = []
        news_queries: list[tuple[str, str]] = []

        class _NewsSplitClient:
            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    wiki_calls.append(url)
                    return httpx.Response(
                        200,
                        json={"query": {"search": [{"pageid": 91, "title": "2026 год", "snippet": "Хроника года"}]}},
                    )
                if "news.google.com/rss/search" in url:
                    hl = str(params.get("hl", "ru"))
                    q = str(params.get("q", ""))
                    news_queries.append((hl, q))
                    if hl == "ru":
                        xml = """<?xml version="1.0" encoding="UTF-8"?>
                        <rss version="2.0"><channel>
                          <item>
                            <title>Переговоры и напряжённость между США и Ираном в 2026 году — РБК</title>
                            <link>https://news.google.com/articles/us-iran-ru-1</link>
                            <pubDate>Sat, 28 Nov 2026 10:00:00 GMT</pubDate>
                            <description>Актуальная сводка событий вокруг США и Ирана.</description>
                          </item>
                        </channel></rss>"""
                    else:
                        xml = """<?xml version="1.0" encoding="UTF-8"?>
                        <rss version="2.0"><channel>
                          <item>
                            <title>US and Iran 2026 tensions escalate — Reuters</title>
                            <link>https://news.google.com/articles/us-iran-en-1</link>
                            <pubDate>Sat, 28 Nov 2026 11:00:00 GMT</pubDate>
                            <description>Latest diplomatic and security updates on US and Iran in 2026.</description>
                          </item>
                        </channel></rss>"""
                    return httpx.Response(200, text=xml)
                return httpx.Response(404)

        with self.assertLogs("ilkor.search", level="INFO") as logs:
            news_res = asyncio.run(
                perform_web_search(
                    _NewsSplitClient(),
                    "Что происходит в конфликте США и Ирана в 2026 году?",
                    search_mode="web",
                    max_results=5,
                )
            )
        self.assertGreaterEqual(len(wiki_calls), 1)
        self.assertEqual(news_res["wiki_count"], 0)
        self.assertEqual(news_res["news_count"], 2)
        self.assertEqual(sorted(hl for hl, _ in news_queries), ["en-US", "ru"])
        en_q = next(q for hl, q in news_queries if hl == "en-US")
        self.assertIn("US", en_q)
        self.assertIn("Iran", en_q)
        self.assertIn("2026", en_q)
        joined_logs = "\n".join(logs.output)
        self.assertIn("news_titles=", joined_logs)
        self.assertIn("US and Iran 2026 tensions escalate", joined_logs)

        # 4. Для энциклопедического запроса мусорные статьи отфильтровываются, а валидная статья проходит
        class _WikiFilterClient:
            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "55": {
                                            "pageid": 55,
                                            "title": "Алан Тьюринг",
                                            "extract": "Алан Матисон Тьюринг — английский математик и криптограф.",
                                        }
                                    }
                                }
                            },
                        )
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {"pageid": 11, "title": "2026 год", "snippet": "Список событий"},
                                    {"pageid": 12, "title": "Alan Turing (film)", "snippet": "Фильм"},
                                    {"pageid": 55, "title": "Алан Тьюринг", "snippet": "Английский математик"},
                                ]
                            }
                        },
                    )
                raise AssertionError(f"Unexpected URL for encyclopedia query with wiki hit: {url}")

        wiki_res = asyncio.run(
            perform_web_search(
                _WikiFilterClient(),
                "Кто такой Алан Тьюринг?",
                search_mode="web",
                max_results=5,
            )
        )
        self.assertEqual(wiki_res["wiki_count"], 2)
        self.assertEqual(wiki_res["news_count"], 0)
        self.assertTrue(all("2026 год" not in it["title"] and "(film)" not in it["title"] for it in wiki_res["items"]))
        self.assertIn("Алан Тьюринг", wiki_res["items"][0]["title"])

        # 5. Промпты: запрет ложного отрицания + запрет самопредставления в обычных ответах
        injected_user = inject_search_context_into_user_message(
            "Что случилось в 2026 году?",
            search_results=news_res["items"],
            search_query="США Иран 2026",
            search_enabled=True,
        )
        self.assertIn("ЗАПРЕЩЕНО делать вывод, что события не существовало", injected_user)
        runtime_sys = build_runtime_system_prompt(
            "ilkor-pro", search_results=news_res["items"], search_query="США Иран 2026"
        )
        self.assertIn("ЗАПРЕЩЕНО делать вывод, что события не существовало", runtime_sys)
        for model_id in ("ilkor-flash-lite", "ilkor-flash", "ilkor-pro"):
            prompt_for_model = build_runtime_system_prompt(model_id)
            self.assertIn("STRICT LANGUAGE RULE", prompt_for_model)
            self.assertIn("СТРОГОЕ ПРАВИЛО ЯЗЫКА", prompt_for_model)
        self.assertIn("Always answer strictly in the language", injected_user)
        self.assertIn("БЕЗ самопредставления в начале ответа", MODEL_SYSTEM_HINTS["ilkor-flash"])
        self.assertIn("БЕЗ самопредставления в начале ответа", MODEL_SYSTEM_HINTS["ilkor-pro"])

    def test_admin_subscription_lifecycle_expiration_and_migration(self) -> None:
        # 1. Безопасная миграция таблицы users со старой схемой (без новых колонок)
        legacy_db = self._db_path.parent / "legacy_users_phase2.db"
        conn = sqlite3.connect(str(legacy_db))
        conn.execute(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                username_lower TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'friend', 'user')),
                plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free', 'pro')),
                daily_count INTEGER NOT NULL DEFAULT 0,
                quota_reset_at TEXT,
                created_at TEXT NOT NULL,
                plan_updated_at TEXT
            );
            """
        )
        conn.execute(
            """
            INSERT INTO users (username, username_lower, password_hash, role, plan, daily_count, created_at)
            VALUES
                ('old_boss', 'old_boss', 'hash', 'admin', 'pro', 3, '2026-01-01T00:00:00Z'),
                ('old_pal', 'old_pal', 'hash2', 'friend', 'free', 5, '2026-01-02T00:00:00Z');
            """
        )
        conn.commit()
        conn.close()

        init_db(legacy_db)
        mconn = sqlite3.connect(str(legacy_db))
        cols = {row[1] for row in mconn.execute("PRAGMA table_info(users);").fetchall()}
        tables = {
            row[0]
            for row in mconn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        preserved = mconn.execute("SELECT username, role, plan, daily_count FROM users ORDER BY id ASC;").fetchall()
        mconn.close()
        for col in (
            "email",
            "subscription_expires_at",
            "custom_daily_limit",
            "allow_pro",
            "allow_web_search",
            "allow_file_upload",
            "is_blocked",
            "last_active_at",
            "last_device",
        ):
            self.assertIn(col, cols)
        self.assertIn("promo_codes", tables)
        self.assertIn("promo_redemptions", tables)
        self.assertIn("app_settings", tables)
        self.assertEqual(
            [tuple(r) for r in preserved],
            [("old_boss", "admin", "pro", 3), ("old_pal", "user", "free", 5)],
        )

        # 2. Управление подпиской в админке: +7д, +30д (доп. продление), +1 год, навсегда, дата, сброс, авто-истечение
        with TestClient(app) as client:
            admin = self._register(client, "sub_admin")
            user = self._register(client, "sub_user")
            admin_h = self._auth_headers(admin["token"])
            user_h = self._auth_headers(user["token"])
            uid = user["user"]["id"]

            r_7d = client.patch(
                f"/api/admin/users/{uid}",
                json={"extend_days": 7},
                headers=admin_h,
            )
            self.assertEqual(r_7d.status_code, 200)
            u_7d = r_7d.json()["user"]
            self.assertEqual(u_7d["plan"], "pro")
            self.assertTrue(u_7d["has_pro_access"])
            exp_7 = datetime.fromisoformat(u_7d["subscription_expires_at"])

            # Повторное продление +30 дней добавляется к уже активному сроку
            r_30d = client.patch(
                f"/api/admin/users/{uid}",
                json={"extend_days": 30},
                headers=admin_h,
            )
            self.assertEqual(r_30d.status_code, 200)
            exp_37 = datetime.fromisoformat(r_30d.json()["user"]["subscription_expires_at"])
            self.assertAlmostEqual((exp_37 - exp_7).total_seconds(), 30 * 86400, delta=10)

            # Навсегда (без срока)
            r_perm = client.patch(
                f"/api/admin/users/{uid}",
                json={"permanent": True},
                headers=admin_h,
            )
            self.assertEqual(r_perm.status_code, 200)
            self.assertEqual(r_perm.json()["user"]["plan"], "pro")
            self.assertIsNone(r_perm.json()["user"]["subscription_expires_at"])
            self.assertTrue(r_perm.json()["user"]["subscription_is_permanent"])

            # Сброс до Free
            r_free = client.patch(
                f"/api/admin/users/{uid}",
                json={"reset_to_free": True},
                headers=admin_h,
            )
            self.assertEqual(r_free.status_code, 200)
            self.assertEqual(r_free.json()["user"]["plan"], "free")
            self.assertFalse(r_free.json()["user"]["has_pro_access"])

            # Точная дата окончания в будущем
            future_iso = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
            r_exact = client.patch(
                f"/api/admin/users/{uid}",
                json={"plan": "pro", "subscription_expires_at": future_iso},
                headers=admin_h,
            )
            self.assertEqual(r_exact.status_code, 200)
            self.assertEqual(r_exact.json()["user"]["plan"], "pro")
            self.assertTrue(r_exact.json()["user"]["has_pro_access"])

            # Имитируем истечение срока в прошлом -> автоматический откат на Free при запросе /api/auth/me и /api/chat
            past_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
            db_conn = sqlite3.connect(str(self._db_path))
            db_conn.execute(
                "UPDATE users SET plan = 'pro', subscription_expires_at = ? WHERE id = ?;",
                (past_iso, uid),
            )
            db_conn.commit()
            db_conn.close()

            me_after = client.get("/api/auth/me", headers=user_h)
            self.assertEqual(me_after.status_code, 200)
            self.assertEqual(me_after.json()["user"]["plan"], "free")
            self.assertIsNone(me_after.json()["user"]["subscription_expires_at"])
            self.assertFalse(me_after.json()["user"]["has_pro_access"])
            self.assertEqual(me_after.json()["user"]["quota"]["models"]["ilkor-pro"]["limit"], 2)

            # После истечения Pro пользователю доступно лишь 2 пробных Pro-запроса, а при запрете allow_pro=False -> 403
            app.state.http_client = _FakeOllamaHttpClient()
            for idx in range(2):
                trial_res = client.post(
                    "/api/chat",
                    json={"message": f"Тест Pro {idx}", "mode": "manual", "model": "ilkor-pro", "incognito": True},
                    headers=user_h,
                )
                self.assertEqual(trial_res.status_code, 200)
            chat_pro_429 = client.post(
                "/api/chat",
                json={"message": "Тест Pro сверх пробного лимита", "mode": "manual", "model": "ilkor-pro", "incognito": True},
                headers=user_h,
            )
            self.assertEqual(chat_pro_429.status_code, 429)

    def test_admin_custom_limits_feature_toggles_blocking_and_role_guards(self) -> None:
        with TestClient(app) as client:
            admin = self._register(client, "root_admin")
            second_admin = self._register(client, "co_admin")
            alice = self._register(client, "alice_limits")
            admin_h = self._auth_headers(admin["token"])
            alice_h = self._auth_headers(alice["token"])
            alice_id = alice["user"]["id"]

            # Делаем second_admin админом, чтобы проверить защиту именно от self-demote/self-block
            client.patch(
                f"/api/admin/users/{second_admin['user']['id']}/role",
                json={"role": "admin"},
                headers=admin_h,
            )
            self.assertEqual(
                client.patch(
                    f"/api/admin/users/{admin['user']['id']}",
                    json={"role": "user"},
                    headers=admin_h,
                ).status_code,
                400,
            )
            self.assertEqual(
                client.patch(
                    f"/api/admin/users/{admin['user']['id']}",
                    json={"is_blocked": True},
                    headers=admin_h,
                ).status_code,
                400,
            )

            # Персональный лимит = 2 сообщения, 3-е получает 429, затем reset-quota обнуляет счётчик
            r_lim = client.patch(
                f"/api/admin/users/{alice_id}",
                json={"custom_daily_limit": 2, "email": "alice@ilkor.ai"},
                headers=admin_h,
            )
            self.assertEqual(r_lim.status_code, 200)
            self.assertEqual(r_lim.json()["user"]["quota"]["limit"], 2)
            self.assertTrue(r_lim.json()["user"]["quota"]["is_custom_limit"])

            app.state.http_client = _FakeOllamaHttpClient(stream_tokens=["OK"])
            for i in range(2):
                ok = client.post(
                    "/api/chat",
                    json={"message": f"Hi {i}", "mode": "manual", "model": "ilkor-flash", "incognito": True},
                    headers=alice_h,
                )
                self.assertEqual(ok.status_code, 200)
            over = client.post(
                "/api/chat",
                json={"message": "Third", "mode": "manual", "model": "ilkor-flash", "incognito": True},
                headers=alice_h,
            )
            self.assertEqual(over.status_code, 429)

            r_reset = client.post(
                f"/api/admin/users/{alice_id}/reset-quota",
                headers=admin_h,
            )
            self.assertEqual(r_reset.status_code, 200)
            self.assertEqual(r_reset.json()["user"]["quota"]["used"], 0)
            self.assertEqual(r_reset.json()["user"]["quota"]["remaining"], 2)

            # Глобальные лимиты по тарифам Free/Pro и сброс персонального лимита
            r_glob = client.patch(
                "/api/admin/settings/limits",
                json={"free_daily_limit": 35, "pro_daily_limit": 100},
                headers=admin_h,
            )
            self.assertEqual(r_glob.status_code, 200)
            self.assertEqual(r_glob.json()["global_limits"]["free"], 35)
            self.assertEqual(r_glob.json()["global_limits"]["pro"], 100)

            r_glob_clear_pro = client.patch(
                "/api/admin/settings/limits",
                json={"free_daily_limit": 35, "pro_daily_limit": None},
                headers=admin_h,
            )
            self.assertEqual(r_glob_clear_pro.status_code, 200)
            self.assertIsNone(r_glob_clear_pro.json()["global_limits"]["pro"])

            r_clear = client.patch(
                f"/api/admin/users/{alice_id}",
                json={"custom_daily_limit": None},
                headers=admin_h,
            )
            self.assertEqual(r_clear.status_code, 200)
            self.assertEqual(r_clear.json()["user"]["quota"]["limit"], 35)

            # Переключатели возможностей: allow_pro=True на Free, и запрет web_search / file_upload
            r_perms = client.patch(
                f"/api/admin/users/{alice_id}",
                json={
                    "allow_pro": True,
                    "allow_web_search": False,
                    "allow_file_upload": False,
                },
                headers=admin_h,
            )
            self.assertEqual(r_perms.status_code, 200)
            self.assertTrue(r_perms.json()["user"]["allow_pro"])
            self.assertFalse(r_perms.json()["user"]["allow_web_search"])
            self.assertFalse(r_perms.json()["user"]["allow_file_upload"])

            # Pro модель теперь разрешена
            ok_pro = client.post(
                "/api/chat",
                json={"message": "Сложный вопрос", "mode": "manual", "model": "ilkor-pro", "incognito": True},
                headers=alice_h,
            )
            self.assertEqual(ok_pro.status_code, 200)

            # Веб-поиск и загрузка файлов возвращают 403
            no_web = client.post(
                "/api/chat",
                json={"message": "Поиск", "mode": "manual", "model": "ilkor-flash", "search_mode": "web", "incognito": True},
                headers=alice_h,
            )
            self.assertEqual(no_web.status_code, 403)

            no_upload = client.post(
                "/api/files/extract",
                files={"file": ("note.txt", b"hello", "text/plain")},
                headers=alice_h,
            )
            self.assertEqual(no_upload.status_code, 403)

            no_chat_att = client.post(
                "/api/chat",
                json={
                    "message": "Проанализируй",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "attachments": [{"filename": "a.txt", "extracted_text": "text"}],
                    "incognito": True,
                },
                headers=alice_h,
            )
            self.assertEqual(no_chat_att.status_code, 403)

            # Блокировка аккаунта: запрет /api/chat (403) и /api/auth/login (403)
            r_blk = client.patch(
                f"/api/admin/users/{alice_id}",
                json={"is_blocked": True},
                headers=admin_h,
            )
            self.assertEqual(r_blk.status_code, 200)
            self.assertTrue(r_blk.json()["user"]["is_blocked"])

            self.assertEqual(
                client.post(
                    "/api/chat",
                    json={"message": "hi", "mode": "manual", "model": "ilkor-flash", "incognito": True},
                    headers=alice_h,
                ).status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    json={"username": "alice_limits", "password": "pass1234"},
                ).status_code,
                403,
            )

    def test_admin_filters_user_stats_overview_and_promo_codes(self) -> None:
        with TestClient(app) as client:
            admin = self._register(client, "admin_ops")
            ivan = self._register(client, "ivan_ivanov")
            olga = self._register(client, "olga_blocked")
            admin_h = self._auth_headers(admin["token"])
            ivan_h = self._auth_headers(ivan["token"])

            # Задаём email, Pro-подписку и чат со статой для ivan; блокируем olga
            client.patch(
                f"/api/admin/users/{ivan['user']['id']}",
                json={"email": "ivan@ilkor.ru"},
                headers=admin_h,
            )
            client.patch(
                f"/api/admin/users/{olga['user']['id']}",
                json={"is_blocked": True, "email": "olga@ilkor.ru"},
                headers=admin_h,
            )

            app.state.http_client = _FakeOllamaHttpClient(
                installed_models=["ilkor-ai-flash"],
                stream_tokens=["Ответ"],
            )
            c_res = client.post("/api/chats", json={"title": "Тест чата"}, headers=ivan_h).json()
            client.post(
                "/api/chat",
                json={"chat_id": c_res["id"], "message": "Один запрос", "mode": "manual", "model": "ilkor-flash"},
                headers=ivan_h,
            )

            # Промокод: создание (фиксированный + авто), активация пользователем, защита от повтора/лимита/истечения, удаление
            p_custom = client.post(
                "/api/admin/promos",
                json={"code": "ILKOR-TEST-7", "plan": "pro", "duration_days": 7, "max_uses": 1},
                headers=admin_h,
            )
            self.assertEqual(p_custom.status_code, 201)
            self.assertEqual(p_custom.json()["promo"]["code"], "ILKOR-TEST-7")

            p_auto = client.post(
                "/api/admin/promos",
                json={"plan": "pro", "duration_days": 30, "max_uses": 5},
                headers=admin_h,
            )
            self.assertEqual(p_auto.status_code, 201)
            auto_code = p_auto.json()["promo"]["code"]
            self.assertTrue(auto_code.startswith("ILKOR-"))

            p_expired = client.post(
                "/api/admin/promos",
                json={
                    "code": "OLD-EXP",
                    "plan": "pro",
                    "duration_days": 10,
                    "max_uses": 5,
                    "expires_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
                },
                headers=admin_h,
            )
            self.assertEqual(p_expired.status_code, 201)

            # Обычный user активирует ILKOR-TEST-7
            redeem_1 = client.post(
                "/api/subscription/promo",
                json={"code": "ilkor-test-7"},
                headers=ivan_h,
            )
            self.assertEqual(redeem_1.status_code, 200)
            self.assertEqual(redeem_1.json()["user"]["plan"], "pro")
            self.assertIsNotNone(redeem_1.json()["user"]["subscription_expires_at"])

            # Повторно тот же код не сработает (и по лимиту max_uses=1, и для другого пользователя)
            self.assertEqual(
                client.post(
                    "/api/subscription/promo",
                    json={"code": "ILKOR-TEST-7"},
                    headers=ivan_h,
                ).status_code,
                400,
            )
            self.assertEqual(
                client.post(
                    "/api/subscription/promo",
                    json={"code": "ILKOR-TEST-7"},
                    headers=admin_h,
                ).status_code,
                400,
            )
            self.assertEqual(
                client.post(
                    "/api/subscription/promo",
                    json={"code": "OLD-EXP"},
                    headers=ivan_h,
                ).status_code,
                400,
            )

            # Второй промокод суммирует длительность к текущей Pro
            exp_before = datetime.fromisoformat(redeem_1.json()["user"]["subscription_expires_at"])
            redeem_2 = client.post(
                "/api/subscription/promo",
                json={"code": auto_code},
                headers=ivan_h,
            )
            self.assertEqual(redeem_2.status_code, 200)
            exp_after = datetime.fromisoformat(redeem_2.json()["user"]["subscription_expires_at"])
            self.assertAlmostEqual((exp_after - exp_before).total_seconds(), 30 * 86400, delta=10)

            # Поиск, фильтры и карточка статистики пользователя
            by_email = client.get(
                "/api/admin/users",
                params={"search": "ivan@ilkor.ru", "plan": "pro", "status": "active_pro"},
                headers=admin_h,
            ).json()["users"]
            self.assertEqual([u["username"] for u in by_email], ["ivan_ivanov"])
            self.assertGreaterEqual(by_email[0]["stats"]["chats_count"], 1)
            self.assertGreaterEqual(by_email[0]["stats"]["total_messages"], 1)
            self.assertEqual(by_email[0]["stats"]["messages_today"], 1)

            blocked_only = client.get(
                "/api/admin/users",
                params={"status": "blocked"},
                headers=admin_h,
            ).json()["users"]
            self.assertEqual([u["username"] for u in blocked_only], ["olga_blocked"])

            detail = client.get(
                f"/api/admin/users/{ivan['user']['id']}",
                headers=admin_h,
            )
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["user"]["stats"]["chats_count"], 1)

            # Мониторинг движка + сводка + проверка отсутствия посторонних названий моделей
            overview_res = client.get("/api/admin/overview", headers=admin_h)
            self.assertEqual(overview_res.status_code, 200)
            ov = overview_res.json()
            self.assertTrue(ov["ollama"]["models"]["ilkor-ai-flash"]["online"])
            self.assertFalse(ov["ollama"]["models"]["ilkor-ai-pro"]["online"])
            self.assertEqual(ov["summary"]["total_users"], 3)
            self.assertGreaterEqual(ov["summary"]["active_subscriptions"], 1)
            self.assertGreaterEqual(ov["summary"]["messages_today"], 1)
            lower_ov = overview_res.text.lower()
            self.assertNotIn("qwen", lower_ov)
            self.assertNotIn("alibaba", lower_ov)

            # Список и удаление промокода
            promos_list = client.get("/api/admin/promos", headers=admin_h).json()["promos"]
            self.assertGreaterEqual(len(promos_list), 3)
            del_res = client.delete(f"/api/admin/promos/{p_custom.json()['promo']['id']}", headers=admin_h)
            self.assertEqual(del_res.status_code, 200)

    def test_user_agent_device_tracking_and_blocked_self_pro_upgrade(self) -> None:
        from backend.database import parse_user_agent_device

        # 1. Парсер User-Agent (Тип устройства · ОС · Браузер)
        self.assertEqual(
            parse_user_agent_device(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "ПК · Windows · Chrome",
        )
        self.assertEqual(
            parse_user_agent_device(
                "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.6778.39 Mobile Safari/537.36"
            ),
            "Смартфон · Android · Chrome",
        )
        self.assertEqual(
            parse_user_agent_device(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1"
            ),
            "iPhone · iOS · Safari",
        )
        self.assertEqual(
            parse_user_agent_device(
                "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
            ),
            "ПК · Linux · Firefox",
        )
        self.assertIsNone(parse_user_agent_device(""))
        self.assertIsNone(parse_user_agent_device("testclient"))

        # 2. Сохранение и обновление last_device при регистрации, входе и проверке сессии + блокировка /api/subscription/plan
        with TestClient(app) as client:
            admin = self._register(client, "dev_admin")
            admin_h = self._auth_headers(admin["token"])

            ua_win = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            reg_res = client.post(
                "/api/auth/register",
                json={"username": "dev_user", "password": "pass1234"},
                headers={"User-Agent": ua_win, "Origin": "http://testserver"},
            )
            self.assertEqual(reg_res.status_code, 201)
            reg_data = reg_res.json()
            uid = reg_data["user"]["id"]
            user_token = reg_res.cookies.get(SESSION_COOKIE_NAME) or ""
            self.assertEqual(reg_data["user"]["last_device"], "ПК · Windows · Chrome")

            # Запрет самостоятельного бесплатного переключения на Pro или Free через /api/subscription/plan
            self.assertEqual(
                client.post(
                    "/api/subscription/plan",
                    json={"plan": "pro"},
                    headers=self._auth_headers(user_token),
                ).status_code,
                403,
            )
            self.assertEqual(
                client.post(
                    "/api/subscription/plan",
                    json={"plan": "free"},
                    headers=self._auth_headers(user_token),
                ).status_code,
                403,
            )

            # Вход с iPhone обновляет last_device
            ua_iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1"
            login_res = client.post(
                "/api/auth/login",
                json={"username": "dev_user", "password": "pass1234"},
                headers={"User-Agent": ua_iphone, "Origin": "http://testserver"},
            )
            self.assertEqual(login_res.status_code, 200)
            self.assertEqual(login_res.json()["user"]["last_device"], "iPhone · iOS · Safari")

            # Запрос по активной сессии с Linux Firefox обновляет last_device
            ua_linux = "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
            me_res = client.get(
                "/api/auth/me",
                headers={**self._auth_headers(user_token), "User-Agent": ua_linux},
            )
            self.assertEqual(me_res.status_code, 200)
            self.assertEqual(me_res.json()["user"]["last_device"], "ПК · Linux · Firefox")

            # В админке виден актуальный last_device (и None для пользователя без UA)
            users_list = client.get("/api/admin/users", headers=admin_h).json()["users"]
            by_name = {u["username"]: u for u in users_list}
            self.assertIsNone(by_name["dev_admin"]["last_device"])
            self.assertEqual(by_name["dev_user"]["last_device"], "ПК · Linux · Firefox")

            detail_res = client.get(f"/api/admin/users/{uid}", headers=admin_h)
            self.assertEqual(detail_res.status_code, 200)
            self.assertEqual(detail_res.json()["user"]["last_device"], "ПК · Linux · Firefox")

    def test_flash_lite_flash_pro_thinking_matrix_and_auto_router(self) -> None:
        class MatrixFakeClient:
            def __init__(self) -> None:
                self.post_calls: list[dict] = []
                self.stream_calls: list[dict] = []

            async def get(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {"name": "ilkor-ai-1.5-flash-lite:latest"},
                            {"name": "ilkor-ai-flash-lite:latest"},
                            {"name": "ilkor-ai-flash:latest"},
                            {"name": "ilkor-ai-pro:latest"},
                            {"name": "ilkor-vision:latest"},
                        ]
                    },
                )

            async def post(self, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.post_calls.append({"url": str(url), "payload": payload})
                if str(url).endswith("/api/chat"):
                    return httpx.Response(
                        200,
                        json={"message": {"role": "assistant", "content": "FLASH_THINK"}},
                    )
                return httpx.Response(200, json={})

            def stream(self, method, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.stream_calls.append(payload)

                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                lines = [
                                    json.dumps(
                                        {
                                            "message": {
                                                "role": "assistant",
                                                "thinking": "Шаг рассуждения",
                                                "content": "Итоговый ответ",
                                            },
                                            "done": False,
                                        }
                                    ),
                                    json.dumps({"message": {"role": "assistant", "content": ""}, "done": True}),
                                ]
                                for item in lines:
                                    yield item

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = MatrixFakeClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "matrix_test.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    admin_reg = client.post(
                        "/api/auth/register",
                        json={"username": "matrix_admin", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    free_reg = client.post(
                        "/api/auth/register",
                        json={"username": "matrix_free", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    admin_h = self._auth_headers(admin_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    free_h = self._auth_headers(free_reg.cookies.get(SESSION_COOKIE_NAME) or "")

                    # /api/models разделяет main (3) и secondary (ilkor-flash-lite, ilkor-vision)
                    models_resp = client.get("/api/models", headers=admin_h)
                    self.assertEqual(models_resp.status_code, 200)
                    models_payload = models_resp.json()["models"]
                    main_ids = [m["id"] for m in models_payload if m.get("category") == "main"]
                    sec_ids = [m["id"] for m in models_payload if m.get("category") == "secondary"]
                    self.assertEqual(main_ids, ["ilkor-1.5-flash-lite", "ilkor-flash", "ilkor-pro"])
                    self.assertEqual(sec_ids, ["ilkor-flash-lite", "ilkor-vision"])

                    # /api/admin/overview показывает статусы образов
                    ov_resp = client.get("/api/admin/overview", headers=admin_h)
                    self.assertEqual(ov_resp.status_code, 200)
                    ov_models = ov_resp.json()["ollama"]["models"]
                    for key in ("ilkor-ai-flash-lite", "ilkor-ai-flash", "ilkor-ai-pro", "ilkor-vision"):
                        self.assertTrue(ov_models[key]["online"], key)
                    self.assertIn("ilkor-1.5-flash-lite", ov_models)

                    # 1) Flash-Lite: think всегда False, даже если enable_thinking=True
                    r_lite = client.post(
                        "/api/chat",
                        json={
                            "message": "Скажи ок",
                            "mode": "manual",
                            "model": "ilkor-flash-lite",
                            "enable_thinking": True,
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(r_lite.status_code, 200)
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash-lite")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)

                    # 2) Flash по умолчанию think=False; по кнопке («Думать»=True) -> think=True
                    client.post(
                        "/api/chat",
                        json={
                            "message": "Опиши HTTP статус 200",
                            "mode": "manual",
                            "model": "ilkor-flash",
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)

                    client.post(
                        "/api/chat",
                        json={
                            "message": "Реши логическую задачу",
                            "mode": "manual",
                            "model": "ilkor-flash",
                            "enable_thinking": True,
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash")
                    self.assertIs(fake_client.stream_calls[-1]["think"], True)

                    # 3) Pro по умолчанию think=True, можно выключить enable_thinking=False
                    client.post(
                        "/api/chat",
                        json={
                            "message": "Сделай архитектурный разбор",
                            "mode": "manual",
                            "model": "ilkor-pro",
                            "incognito": True,
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-pro")
                    self.assertIs(fake_client.stream_calls[-1]["think"], True)

                    client.post(
                        "/api/chat",
                        json={
                            "message": "Короткий вывод без размышлений",
                            "mode": "manual",
                            "model": "ilkor-pro",
                            "enable_thinking": False,
                            "incognito": True,
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-pro")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)

                    # 4) Авто: приветствие -> 1.5 Flash-Lite (ilkor-ai-1.5-flash-lite, think=False); сложная задача -> Flash/Pro
                    client.post(
                        "/api/chat",
                        json={"message": "Привет!", "mode": "auto", "incognito": True},
                        headers=free_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-1.5-flash-lite")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)

                    client.post(
                        "/api/chat",
                        json={
                            "message": "Спроектируй архитектуру распределённой очереди задач и алгоритмы ретраев",
                            "mode": "auto",
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)

                    client.post(
                        "/api/chat",
                        json={
                            "message": "Спроектируй архитектуру распределённой очереди задач и алгоритмы ретраев",
                            "mode": "auto",
                            "thinking_level": "medium",
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash")
                    self.assertIs(fake_client.stream_calls[-1]["think"], True)

                    client.post(
                        "/api/chat",
                        json={
                            "message": "Спроектируй архитектуру распределённой очереди задач и алгоритмы ретраев",
                            "mode": "auto",
                            "incognito": True,
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-pro")
                    self.assertIs(fake_client.stream_calls[-1]["think"], True)
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_vision_pipeline_all_models_upload_and_permissions(self) -> None:
        import base64
        import struct
        import zlib

        def _make_png() -> bytes:
            def _chunk(ctype: bytes, data: bytes) -> bytes:
                return (
                    struct.pack("!I", len(data))
                    + ctype
                    + data
                    + struct.pack("!I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
                )

            raw = zlib.compress(b"\x00\xff\x00\x00\xff")
            return (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack("!IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
                + _chunk(b"IDAT", raw)
                + _chunk(b"IEND", b"")
            )

        png_bytes = _make_png()
        png_b64 = base64.b64encode(png_bytes).decode("ascii")

        class VisionFakeClient:
            def __init__(self) -> None:
                self.vision_calls: list[dict] = []
                self.stream_calls: list[dict] = []

            async def get(self, url, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                if payload.get("model") == "ilkor-vision":
                    self.vision_calls.append(payload)
                    return httpx.Response(
                        200,
                        json={
                            "message": {
                                "role": "assistant",
                                "content": "На изображении красный квадрат 1x1 и заголовок TEST-42.",
                            }
                        },
                    )
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "FLASH_LITE"}},
                )

            def stream(self, method, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.stream_calls.append(payload)

                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                yield json.dumps(
                                    {
                                        "message": {"role": "assistant", "content": "Вижу TEST-42 на скриншоте."},
                                        "done": True,
                                    }
                                )

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = VisionFakeClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "vision_test.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    admin_reg = client.post(
                        "/api/auth/register",
                        json={"username": "vis_admin", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    user_reg = client.post(
                        "/api/auth/register",
                        json={"username": "vis_user", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    admin_h = self._auth_headers(admin_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    user_data = user_reg.json()
                    user_id = user_data["user"]["id"]
                    user_h = self._auth_headers(user_reg.cookies.get(SESSION_COOKIE_NAME) or "")

                    # 1) /api/files/extract принимает PNG и отклоняет повреждённые байты
                    up_ok = client.post(
                        "/api/files/extract",
                        files={"file": ("shot.png", png_bytes, "image/png")},
                        headers=user_h,
                    )
                    self.assertEqual(up_ok.status_code, 200)
                    up_json = up_ok.json()
                    self.assertTrue(up_json["is_image"])
                    self.assertEqual(up_json["mime_type"], "image/jpeg")
                    self.assertEqual(up_json["extension"], ".jpg")
                    self.assertTrue(base64.b64decode(up_json["image_base64"]).startswith(b"\xff\xd8\xff"))

                    up_bad = client.post(
                        "/api/files/extract",
                        files={"file": ("bad.png", b"not-a-png", "image/png")},
                        headers=user_h,
                    )
                    self.assertEqual(up_bad.status_code, 400)

                    # 2) Отправка картинки на Ilkor AI Flash-Lite идёт через скрытый ilkor-vision -> <image_analysis>
                    chat_res = client.post(
                        "/api/chat",
                        json={
                            "message": "Что написано на картинке?",
                            "mode": "manual",
                            "model": "ilkor-flash-lite",
                            "images": [
                                {"filename": "shot.png", "mime_type": "image/png", "image_base64": png_b64}
                            ],
                        },
                        headers=user_h,
                    )
                    self.assertEqual(chat_res.status_code, 200)
                    body_text = chat_res.text
                    self.assertIn('"stage": "vision"', body_text)
                    self.assertEqual(len(fake_client.vision_calls), 1)
                    v_call = fake_client.vision_calls[0]
                    self.assertEqual(v_call["model"], "ilkor-vision")
                    self.assertIs(v_call["think"], False)
                    self.assertEqual(v_call["options"], {"num_ctx": 2048, "num_predict": 350})
                    self.assertTrue(
                        base64.b64decode(v_call["messages"][-1]["images"][0]).startswith(b"\xff\xd8\xff")
                    )

                    p_call = fake_client.stream_calls[-1]
                    self.assertEqual(p_call["model"], "ilkor-ai-flash-lite")
                    self.assertNotIn("images", p_call["messages"][-1])
                    self.assertIn("<image_analysis>", p_call["messages"][-1]["content"])
                    self.assertIn("TEST-42", p_call["messages"][-1]["content"])

                    # 3) История чата сохраняет метаданные картинки без image_base64
                    chats_list = client.get("/api/chats", headers=user_h).json()["chats"]
                    chat_id = chats_list[0]["id"]
                    chat_detail = client.get(f"/api/chats/{chat_id}", headers=user_h).json()
                    user_msgs = [m for m in chat_detail["messages"] if m["role"] == "user"]
                    self.assertEqual(len(user_msgs), 1)
                    stored_atts = user_msgs[0]["attachments"]
                    self.assertEqual(len(stored_atts), 1)
                    self.assertTrue(stored_atts[0]["is_image"])
                    self.assertEqual(stored_atts[0]["filename"], "shot.png")
                    self.assertNotIn("image_base64", stored_atts[0])

                    # 4) Запрет allow_file_upload=False блокирует и /api/files/extract, и /api/chat с картинкой ДО списания квоты
                    before_me = client.get("/api/auth/me", headers=user_h).json()["user"]
                    used_before = before_me["quota"]["used"]
                    toggle_off = client.patch(
                        f"/api/admin/users/{user_id}",
                        json={"allow_file_upload": False},
                        headers=admin_h,
                    )
                    self.assertEqual(toggle_off.status_code, 200)

                    blocked_up = client.post(
                        "/api/files/extract",
                        files={"file": ("shot.png", png_bytes, "image/png")},
                        headers=user_h,
                    )
                    self.assertEqual(blocked_up.status_code, 403)

                    blocked_chat = client.post(
                        "/api/chat",
                        json={
                            "message": "Проверь фото",
                            "mode": "manual",
                            "model": "ilkor-flash",
                            "images": [
                                {"filename": "shot.png", "mime_type": "image/png", "image_base64": png_b64}
                            ],
                        },
                        headers=user_h,
                    )
                    self.assertEqual(blocked_chat.status_code, 403)
                    after_me = client.get("/api/auth/me", headers=user_h).json()["user"]
                    self.assertEqual(after_me["quota"]["used"], used_before)
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_vision_resize_jpeg_exception_formatting_and_timeout_fallback(self) -> None:
        import base64
        import io
        from PIL import Image
        from backend.vision import format_exception_reason, validate_and_encode_image_bytes

        # 1. Изображение 1600x1200 RGBA PNG уменьшается до <=1024px (LANCZOS) и кодируется в RGB JPEG
        buf = io.BytesIO()
        big_img = Image.new("RGBA", (1600, 1200), (20, 120, 220, 180))
        big_img.save(buf, format="PNG")
        encoded = validate_and_encode_image_bytes("large.png", buf.getvalue(), "image/png")

        self.assertEqual(encoded["mime_type"], "image/jpeg")
        self.assertEqual(encoded["extension"], ".jpg")
        raw_out = base64.b64decode(encoded["image_base64"])
        with Image.open(io.BytesIO(raw_out)) as out_img:
            self.assertEqual(out_img.format, "JPEG")
            self.assertEqual(out_img.mode, "RGB")
            self.assertLessEqual(max(out_img.size), 1024)
            self.assertEqual(out_img.size, (1024, 768))

        # 2. Форматирование исключений без пустых скобок
        self.assertEqual(format_exception_reason(httpx.ReadTimeout("")), "ReadTimeout")
        self.assertEqual(
            format_exception_reason(RuntimeError("vision overloaded")),
            "RuntimeError: vision overloaded",
        )

        # 3. При таймауте ilkor-vision в /api/chat пишется тип ошибки и добавляется системная пометка
        class TimeoutVisionClient:
            def __init__(self) -> None:
                self.stream_calls: list[dict] = []

            async def get(self, url, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                if payload.get("model") == "ilkor-vision":
                    raise httpx.ReadTimeout("")
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "FLASH_LITE"}},
                )

            def stream(self, method, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.stream_calls.append(payload)

                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                yield json.dumps(
                                    {
                                        "message": {
                                            "role": "assistant",
                                            "content": "Модуль зрения временно не смог обработать фото.",
                                        },
                                        "done": True,
                                    }
                                )

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = TimeoutVisionClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "vision_timeout.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    reg = client.post(
                        "/api/auth/register",
                        json={"username": "vis_timeout_u", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    headers = self._auth_headers(reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    res = client.post(
                        "/api/chat",
                        json={
                            "message": "Что на фото?",
                            "mode": "manual",
                            "model": "ilkor-flash",
                            "incognito": True,
                            "images": [
                                {
                                    "filename": "large.png",
                                    "mime_type": "image/jpeg",
                                    "image_base64": encoded["image_base64"],
                                }
                            ],
                        },
                        headers=headers,
                    )
                    self.assertEqual(res.status_code, 200)
                    self.assertIn("Не удалось распознать изображение (ReadTimeout)", res.text)
                    self.assertNotIn("()", res.text)
                    sys_prompt = fake_client.stream_calls[-1]["messages"][0]["content"]
                    self.assertIn(
                        "Пользователь прикрепил изображение, но модуль распознавания временно не смог его обработать",
                        sys_prompt,
                    )
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_model_version_names_and_regeneration_without_duplicates(self) -> None:
        class RegenFakeClient:
            def __init__(self) -> None:
                self.counter = 0
                self.stream_calls: list[dict] = []

            async def get(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {"name": "ilkor-ai-flash-lite:latest"},
                            {"name": "ilkor-ai-flash:latest"},
                            {"name": "ilkor-ai-pro:latest"},
                        ]
                    },
                )

            async def post(self, url, **kwargs):
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "FLASH"}})

            def stream(self, method, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.stream_calls.append(payload)
                self.counter += 1
                reply_text = f"Ответ v{self.counter}"

                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                yield json.dumps(
                                    {
                                        "message": {"role": "assistant", "content": reply_text},
                                        "done": True,
                                    }
                                )

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = RegenFakeClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "regen_test.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    admin_reg = client.post(
                        "/api/auth/register",
                        json={"username": "regen_admin", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    free_reg = client.post(
                        "/api/auth/register",
                        json={"username": "regen_free", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    admin_h = self._auth_headers(admin_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    free_h = self._auth_headers(free_reg.cookies.get(SESSION_COOKIE_NAME) or "")

                    # 1. Новые названия моделей с версиями в /api/models и /api/admin/overview
                    models_json = client.get("/api/models", headers=admin_h).json()
                    by_id = {m["id"]: m for m in models_json["models"]}
                    self.assertEqual(by_id["ilkor-flash-lite"]["name"], "Ilkor AI 1.0 Flash-Lite")
                    self.assertEqual(by_id["ilkor-flash"]["name"], "Ilkor AI 1.5 Flash")
                    self.assertEqual(by_id["ilkor-pro"]["name"], "Ilkor AI 1.0 Pro")
                    self.assertNotIn("qwen", json.dumps(models_json).lower())

                    ov_models = client.get("/api/admin/overview", headers=admin_h).json()["ollama"]["models"]
                    self.assertEqual(ov_models["ilkor-ai-flash-lite"]["name"], "Ilkor AI 1.0 Flash-Lite")
                    self.assertEqual(ov_models["ilkor-ai-flash"]["name"], "Ilkor AI 1.5 Flash")
                    self.assertEqual(ov_models["ilkor-ai-pro"]["name"], "Ilkor AI 1.0 Pro")

                    # 2. Первичная отправка сообщения Free-пользователем
                    res1 = client.post(
                        "/api/chat",
                        json={"message": "Объясни теорему Пифагора", "mode": "manual", "model": "ilkor-flash"},
                        headers=free_h,
                    )
                    self.assertEqual(res1.status_code, 200)
                    chat_id = client.get("/api/chats", headers=free_h).json()["chats"][0]["id"]
                    msgs1 = client.get(f"/api/chats/{chat_id}", headers=free_h).json()["messages"]
                    self.assertEqual(len(msgs1), 2)
                    self.assertEqual(msgs1[0]["role"], "user")
                    self.assertEqual(msgs1[1]["content"], "Ответ v1")
                    msg_id_v1 = msgs1[1]["id"]

                    # 3. Перегенерация той же моделью не создаёт дубликатов в SQLite
                    res2 = client.post(
                        "/api/chat",
                        json={
                            "chat_id": chat_id,
                            "message": None,
                            "regenerate": True,
                            "regenerate_message_id": msg_id_v1,
                            "mode": "manual",
                            "model": "ilkor-flash",
                            "enable_thinking": False,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(res2.status_code, 200)
                    msgs2 = client.get(f"/api/chats/{chat_id}", headers=free_h).json()["messages"]
                    self.assertEqual(len(msgs2), 2)
                    self.assertEqual(msgs2[0]["role"], "user")
                    self.assertEqual(msgs2[0]["content"], "Объясни теорему Пифагора")
                    self.assertEqual(msgs2[1]["role"], "assistant")
                    self.assertEqual(msgs2[1]["content"], "Ответ v2")
                    self.assertNotEqual(msgs2[1]["id"], msg_id_v1)

                    # 4. Попытка пользователя с отключённым allow_pro=False переспросить у 1.0 Pro -> HTTP 403, старый ответ НЕ удаляется
                    free_uid = free_reg.json()["user"]["id"]
                    client.patch(
                        f"/api/admin/users/{free_uid}",
                        json={"allow_pro": False},
                        headers=admin_h,
                    )
                    res_403 = client.post(
                        "/api/chat",
                        json={
                            "chat_id": chat_id,
                            "regenerate": True,
                            "regenerate_message_id": msgs2[1]["id"],
                            "mode": "manual",
                            "model": "ilkor-pro",
                            "enable_thinking": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(res_403.status_code, 403)
                    msgs_after_403 = client.get(f"/api/chats/{chat_id}", headers=free_h).json()["messages"]
                    self.assertEqual(len(msgs_after_403), 2)
                    self.assertEqual(msgs_after_403[1]["content"], "Ответ v2")

                    # 5. Pro-пользователь: ответ на 1.5 Flash -> «Переспросить у 1.0 Pro» заменяет на Ilkor AI 1.0 Pro
                    res_admin_1 = client.post(
                        "/api/chat",
                        json={"message": "Разбери паттерн Saga", "mode": "manual", "model": "ilkor-flash"},
                        headers=admin_h,
                    )
                    self.assertEqual(res_admin_1.status_code, 200)
                    admin_chat_id = client.get("/api/chats", headers=admin_h).json()["chats"][0]["id"]
                    admin_msgs1 = client.get(f"/api/chats/{admin_chat_id}", headers=admin_h).json()["messages"]
                    self.assertEqual(len(admin_msgs1), 2)
                    self.assertEqual(admin_msgs1[1]["model_meta"]["name"], "Ilkor AI 1.5 Flash")

                    res_admin_pro = client.post(
                        "/api/chat",
                        json={
                            "chat_id": admin_chat_id,
                            "regenerate": True,
                            "regenerate_message_id": admin_msgs1[1]["id"],
                            "mode": "manual",
                            "model": "ilkor-pro",
                            "enable_thinking": True,
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(res_admin_pro.status_code, 200)
                    admin_msgs2 = client.get(f"/api/chats/{admin_chat_id}", headers=admin_h).json()["messages"]
                    self.assertEqual(len(admin_msgs2), 2)
                    self.assertEqual(admin_msgs2[1]["model_meta"]["model"], "ilkor-pro")
                    self.assertEqual(admin_msgs2[1]["model_meta"]["name"], "Ilkor AI 1.0 Pro")
                    self.assertIs(fake_client.stream_calls[-1]["think"], True)
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_per_model_quotas_calendar_reset_custom_overrides_and_ultra_rejection(self) -> None:
        import base64
        import io
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (32, 32), (10, 180, 90)).save(buf, format="PNG")
        tiny_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        class QuotaTrackingClient:
            def __init__(self) -> None:
                self.vision_calls = 0

            async def get(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {"name": "ilkor-ai-flash-lite:latest"},
                            {"name": "ilkor-ai-flash:latest"},
                            {"name": "ilkor-ai-pro:latest"},
                        ]
                    },
                )

            async def post(self, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                if payload.get("model") == "ilkor-vision":
                    self.vision_calls += 1
                    return httpx.Response(200, json={"message": {"role": "assistant", "content": "Зелёный квадрат"}})
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "FLASH"}})

            def stream(self, method, url, **kwargs):
                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                yield json.dumps({"message": {"role": "assistant", "content": "Готово"}, "done": True})

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = QuotaTrackingClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "per_model_quotas.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    admin_reg = client.post(
                        "/api/auth/register",
                        json={"username": "quota_admin", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    free_reg = client.post(
                        "/api/auth/register",
                        json={"username": "quota_free", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    pro_reg = client.post(
                        "/api/auth/register",
                        json={"username": "quota_pro", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    admin_h = self._auth_headers(admin_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    free_uid = free_reg.json()["user"]["id"]
                    free_h = self._auth_headers(free_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    pro_uid = pro_reg.json()["user"]["id"]
                    pro_h = self._auth_headers(pro_reg.cookies.get(SESSION_COOKIE_NAME) or "")

                    client.patch(
                        f"/api/admin/users/{pro_uid}",
                        json={"permanent": True},
                        headers=admin_h,
                    )

                    # 1. Дефолтные раздельные лимиты Free (100 / 20 / 2) и Pro (Безлимит / 120 / 40)
                    free_q = client.get("/api/auth/me", headers=free_h).json()["user"]["quota"]
                    self.assertEqual(free_q["models"]["ilkor-1.5-flash-lite"]["limit"], 100)
                    self.assertEqual(free_q["models"]["ilkor-flash-lite"]["limit"], 60)
                    self.assertEqual(free_q["models"]["ilkor-flash"]["limit"], 20)
                    self.assertEqual(free_q["models"]["ilkor-pro"]["limit"], 2)

                    pro_q = client.get("/api/auth/me", headers=pro_h).json()["user"]["quota"]
                    self.assertTrue(pro_q["models"]["ilkor-1.5-flash-lite"]["unlimited"])
                    self.assertEqual(pro_q["models"]["ilkor-1.5-flash-lite"]["raw_limit"], -1)
                    self.assertEqual(pro_q["models"]["ilkor-flash-lite"]["limit"], 300)
                    self.assertEqual(pro_q["models"]["ilkor-flash"]["limit"], 120)
                    self.assertEqual(pro_q["models"]["ilkor-pro"]["limit"], 40)

                    # 2. Тизер Ilkor AI 1.0 Ultra (Скоро) в /api/models и отказ HTTP 400 при попытке отправить запрос
                    models_res = client.get("/api/models", headers=free_h).json()
                    self.assertEqual(models_res["teaser_models"][0]["id"], "ilkor-ultra")
                    self.assertEqual(models_res["teaser_models"][0]["badge"], "Скоро")
                    ultra_err = client.post(
                        "/api/chat",
                        json={"message": "Тест Ultra", "mode": "manual", "model": "ilkor-ultra", "incognito": True},
                        headers=free_h,
                    )
                    self.assertEqual(ultra_err.status_code, 400)
                    self.assertIn("в подготовке", ultra_err.json()["detail"])

                    # 3. Исчерпание пробного лимита Pro (2/2) -> 3-й запрос возвращает 429 ДО вызова ilkor-vision
                    for i in range(2):
                        r_pro = client.post(
                            "/api/chat",
                            json={"message": f"Pro #{i}", "mode": "manual", "model": "ilkor-pro", "incognito": True},
                            headers=free_h,
                        )
                        self.assertEqual(r_pro.status_code, 200)
                    over_pro = client.post(
                        "/api/chat",
                        json={
                            "message": "3-й Pro с картинкой",
                            "mode": "manual",
                            "model": "ilkor-pro",
                            "incognito": True,
                            "images": [{"filename": "g.png", "mime_type": "image/png", "image_base64": tiny_b64}],
                        },
                        headers=free_h,
                    )
                    self.assertEqual(over_pro.status_code, 429)
                    self.assertIn("Ilkor AI 1.5 Flash", over_pro.json()["detail"])
                    self.assertEqual(fake_client.vision_calls, 0)

                    # При этом ilkor-flash и ilkor-1.5-flash-lite всё ещё доступны и возвращают обновлённую квоту в SSE done
                    auto_lite = client.post(
                        "/api/chat",
                        json={"message": "Привет!", "mode": "auto"},
                        headers=free_h,
                    )
                    self.assertEqual(auto_lite.status_code, 200)
                    auto_events = parse_sse_events(auto_lite.text)
                    self.assertEqual(auto_events[0][1]["model"], "ilkor-1.5-flash-lite")
                    done_ev = next(d for ev, d in auto_events if ev == "done")
                    self.assertEqual(done_ev["quota"]["models"]["ilkor-1.5-flash-lite"]["remaining"], 99)
                    self.assertEqual(done_ev["quota"]["models"]["ilkor-pro"]["remaining"], 0)

                    # Перегенерация списывает квоту целевой модели (ilkor-flash)
                    chat_id = client.get("/api/chats", headers=free_h).json()["chats"][0]["id"]
                    regen_res = client.post(
                        "/api/chat",
                        json={"chat_id": chat_id, "regenerate": True, "mode": "manual", "model": "ilkor-flash"},
                        headers=free_h,
                    )
                    self.assertEqual(regen_res.status_code, 200)
                    after_regen_q = client.get("/api/auth/me", headers=free_h).json()["user"]["quota"]
                    self.assertEqual(after_regen_q["models"]["ilkor-flash"]["used"], 1)
                    self.assertEqual(after_regen_q["models"]["ilkor-1.5-flash-lite"]["used"], 1)
                    self.assertEqual(after_regen_q["models"]["ilkor-pro"]["used"], 2)

                    # 4. Приоритет персональных лимитов (-1 = безлимит для Pro, 1 для 1.5 Flash-Lite)
                    client.patch(
                        f"/api/admin/users/{free_uid}",
                        json={"custom_model_limits": {"ilkor-pro": -1, "ilkor-1.5-flash-lite": 1}},
                        headers=admin_h,
                    )
                    custom_q = client.get("/api/auth/me", headers=free_h).json()["user"]["quota"]
                    self.assertTrue(custom_q["models"]["ilkor-pro"]["unlimited"])
                    self.assertEqual(custom_q["models"]["ilkor-1.5-flash-lite"]["remaining"], 0)
                    self.assertEqual(
                        client.post(
                            "/api/chat",
                            json={"message": "На лайт", "mode": "manual", "model": "ilkor-1.5-flash-lite", "incognito": True},
                            headers=free_h,
                        ).status_code,
                        429,
                    )
                    self.assertEqual(
                        client.post(
                            "/api/chat",
                            json={"message": "На Pro безлимит", "mode": "manual", "model": "ilkor-pro", "incognito": True},
                            headers=free_h,
                        ).status_code,
                        200,
                    )

                    # 5. Автоматический сброс при смене календарной даты (завтра)
                    tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
                    ok_tomorrow, tomorrow_q = check_and_consume_quota(
                        free_uid, app.state.db_path, now_utc=tomorrow, model_id="ilkor-1.5-flash-lite"
                    )
                    self.assertTrue(ok_tomorrow)
                    self.assertEqual(tomorrow_q["models"]["ilkor-1.5-flash-lite"]["used"], 1)
                    self.assertEqual(tomorrow_q["models"]["ilkor-flash"]["used"], 0)

                    # 6. Глобальные model_limits и сброс через reset-quota
                    lim_upd = client.patch(
                        "/api/admin/settings/limits",
                        json={
                            "model_limits": {
                                "free": {
                                    "ilkor-1.5-flash-lite": 150,
                                    "ilkor-flash-lite": 75,
                                    "ilkor-flash": 25,
                                    "ilkor-pro": 3,
                                }
                            }
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(lim_upd.status_code, 200)
                    self.assertEqual(lim_upd.json()["global_limits"]["models"]["free"]["ilkor-1.5-flash-lite"], 150)
                    self.assertEqual(lim_upd.json()["global_limits"]["models"]["free"]["ilkor-flash-lite"], 75)
                    reset_res = client.post(f"/api/admin/users/{free_uid}/reset-quota", headers=admin_h)
                    self.assertEqual(reset_res.status_code, 200)
                    self.assertEqual(reset_res.json()["user"]["quota"]["used"], 0)
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_flash_lite_15_secondary_models_and_vision_routing(self) -> None:
        import base64
        import struct
        import zlib

        def _make_png() -> str:
            def _chunk(ctype: bytes, data: bytes) -> bytes:
                return (
                    struct.pack("!I", len(data))
                    + ctype
                    + data
                    + struct.pack("!I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
                )

            raw = zlib.compress(b"\x00\x11\x22\x33\xff")
            png = (
                b"\x89PNG\r\n\x1a\n"
                + _chunk(b"IHDR", struct.pack("!IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
                + _chunk(b"IDAT", raw)
                + _chunk(b"IEND", b"")
            )
            return base64.b64encode(png).decode("ascii")

        png_b64 = _make_png()

        class Lite15FakeClient:
            def __init__(self) -> None:
                self.vision_calls: list[dict] = []
                self.stream_calls: list[dict] = []

            async def get(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {"name": "ilkor-ai-1.5-flash-lite:latest"},
                            {"name": "ilkor-ai-flash-lite:latest"},
                            {"name": "ilkor-ai-flash:latest"},
                            {"name": "ilkor-ai-pro:latest"},
                            {"name": "ilkor-vision:latest"},
                        ]
                    },
                )

            async def post(self, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                if payload.get("model") == "ilkor-vision":
                    self.vision_calls.append(payload)
                    return httpx.Response(
                        200,
                        json={"message": {"role": "assistant", "content": "OCR: CODE-15"}},
                    )
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "FLASH_LITE"}})

            def stream(self, method, url, **kwargs):
                raw_json = kwargs.get("json")
                payload = (
                    raw_json
                    if isinstance(raw_json, dict)
                    else json.loads((kwargs.get("content") or b"{}").decode("utf-8"))
                )
                self.stream_calls.append(payload)

                class _FakeStreamCtx:
                    async def __aenter__(self_inner):
                        class _Resp:
                            status_code = 200

                            async def aread(self_r):
                                return b""

                            async def aiter_lines(self_r):
                                yield json.dumps(
                                    {"message": {"role": "assistant", "content": "Готово"}, "done": True}
                                )

                        return _Resp()

                    async def __aexit__(self_inner, exc_type, exc, tb):
                        return False

                return _FakeStreamCtx()

        with tempfile.TemporaryDirectory() as tmp_dir:
            fake_client = Lite15FakeClient()
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                prev_client = getattr(app.state, "http_client", None)
                app.state.db_path = Path(tmp_dir) / "lite15_test.db"
                init_db(app.state.db_path)
                app.state.http_client = fake_client
                try:
                    admin_reg = client.post(
                        "/api/auth/register",
                        json={"username": "lite15_admin", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    free_reg = client.post(
                        "/api/auth/register",
                        json={"username": "lite15_free", "password": "pass1234"},
                        headers={"Origin": "http://testserver"},
                    )
                    admin_h = self._auth_headers(admin_reg.cookies.get(SESSION_COOKIE_NAME) or "")
                    free_h = self._auth_headers(free_reg.cookies.get(SESSION_COOKIE_NAME) or "")

                    # 1. /api/models категории main vs secondary, онлайн-доступность ilkor-ai-1.5-flash-lite без утечки бренда
                    models_res = client.get("/api/models", headers=free_h)
                    self.assertEqual(models_res.status_code, 200)
                    models_body = models_res.json()
                    self.assertNotIn("qwen", models_res.text.lower())
                    self.assertNotIn("alibaba", models_res.text.lower())
                    by_id = {m["id"]: m for m in models_body["models"]}
                    self.assertEqual(by_id["ilkor-1.5-flash-lite"]["category"], "main")
                    self.assertEqual(by_id["ilkor-1.5-flash-lite"]["tier"], "flash-lite")
                    self.assertTrue(by_id["ilkor-1.5-flash-lite"]["available"])
                    self.assertEqual(by_id["ilkor-1.5-flash-lite"]["quota"]["limit"], 100)
                    self.assertEqual(by_id["ilkor-flash-lite"]["category"], "secondary")
                    self.assertEqual(by_id["ilkor-vision"]["category"], "secondary")

                    ov_res = client.get("/api/admin/overview", headers=admin_h)
                    self.assertEqual(ov_res.status_code, 200)
                    self.assertNotIn("qwen", ov_res.text.lower())
                    self.assertTrue(ov_res.json()["ollama"]["models"]["ilkor-1.5-flash-lite"]["online"])

                    # 2. Текст на Ilkor 1.5 Flash-Lite -> ilkor-ai-1.5-flash-lite, think=False по умолчанию, строгое имя 1.5
                    r_txt = client.post(
                        "/api/chat",
                        json={
                            "message": "Что такое REST?",
                            "mode": "manual",
                            "model": "ilkor-1.5-flash-lite",
                            "incognito": True,
                        },
                        headers=free_h,
                    )
                    self.assertEqual(r_txt.status_code, 200)
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-1.5-flash-lite")
                    self.assertIs(fake_client.stream_calls[-1]["think"], False)
                    sys_15 = fake_client.stream_calls[-1]["messages"][0]["content"]
                    self.assertIn("1.5 Flash-Lite", sys_15)
                    self.assertNotIn("1.0 Flash-Lite", sys_15)
                    self.assertNotIn("1.6", sys_15)
                    self.assertNotIn("qwen", sys_15.lower())
                    self.assertNotIn("alibaba", sys_15.lower())
                    self.assertEqual(len(fake_client.vision_calls), 0)

                    # 3. Фото в Ilkor 1.5 Flash-Lite -> сначала ilkor-vision, затем только <image_analysis> текст в ilkor-ai-1.5-flash-lite
                    r_img = client.post(
                        "/api/chat",
                        json={
                            "message": "Прочитай код",
                            "mode": "manual",
                            "model": "ilkor-1.5-flash-lite",
                            "incognito": True,
                            "images": [
                                {"filename": "code.png", "mime_type": "image/png", "image_base64": png_b64}
                            ],
                        },
                        headers=free_h,
                    )
                    self.assertEqual(r_img.status_code, 200)
                    self.assertEqual(len(fake_client.vision_calls), 1)
                    self.assertEqual(fake_client.vision_calls[0]["model"], "ilkor-vision")
                    p_call = fake_client.stream_calls[-1]
                    self.assertEqual(p_call["model"], "ilkor-ai-1.5-flash-lite")
                    self.assertNotIn("images", p_call["messages"][-1])
                    self.assertIn("<image_analysis>", p_call["messages"][-1]["content"])
                    self.assertIn("OCR: CODE-15", p_call["messages"][-1]["content"])

                    # 4. Прямой выбор Ilkor Vision отправляет фото сразу в ilkor-vision без двойного вызова
                    r_dir = client.post(
                        "/api/chat",
                        json={
                            "message": "Что на фото?",
                            "mode": "manual",
                            "model": "ilkor-vision",
                            "incognito": True,
                            "images": [
                                {"filename": "direct.png", "mime_type": "image/png", "image_base64": png_b64}
                            ],
                        },
                        headers=free_h,
                    )
                    self.assertEqual(r_dir.status_code, 200)
                    self.assertEqual(len(fake_client.vision_calls), 1)
                    d_call = fake_client.stream_calls[-1]
                    self.assertEqual(d_call["model"], "ilkor-vision")
                    self.assertIs(d_call["think"], False)
                    self.assertEqual(len(d_call["messages"][-1].get("images") or []), 1)

                    # 5. Старый чат на ilkor-flash-lite сохраняет имя Ilkor AI 1.0 Flash-Lite и работает обратно совместимо
                    r_old = client.post(
                        "/api/chat",
                        json={
                            "message": "Старый чат",
                            "mode": "manual",
                            "model": "ilkor-flash-lite",
                        },
                        headers=free_h,
                    )
                    self.assertEqual(r_old.status_code, 200)
                    self.assertEqual(fake_client.stream_calls[-1]["model"], "ilkor-ai-flash-lite")
                    sys_10 = fake_client.stream_calls[-1]["messages"][0]["content"]
                    self.assertIn("1.0 Flash-Lite", sys_10)
                    self.assertNotIn("1.5 Flash-Lite", sys_10)
                    self.assertNotIn("1.5", sys_10)
                    self.assertNotIn("1.6", sys_10)
                    self.assertNotIn("qwen", sys_10.lower())
                    self.assertNotIn("alibaba", sys_10.lower())
                    from config import build_runtime_system_prompt
                    direct_sys_10 = build_runtime_system_prompt("ilkor-flash-lite")
                    self.assertIn("1.0 Flash-Lite", direct_sys_10)
                    self.assertNotIn("1.5 Flash-Lite", direct_sys_10)
                    self.assertNotIn("1.5", direct_sys_10)
                    self.assertNotIn("1.6", direct_sys_10)
                    chats = client.get("/api/chats", headers=free_h).json()["chats"]
                    loaded = client.get(f"/api/chats/{chats[0]['id']}", headers=free_h).json()
                    self.assertEqual(loaded["messages"][1]["model_meta"]["model"], "ilkor-flash-lite")
                    self.assertEqual(loaded["messages"][1]["model_meta"]["name"], "Ilkor AI 1.0 Flash-Lite")

                    # 6. Админ-управление дневными лимитами второстепенных моделей (ilkor-flash-lite, ilkor-vision)
                    lim_sec = client.patch(
                        "/api/admin/settings/limits",
                        json={
                            "model_limits": {
                                "free": {"ilkor-flash-lite": 45, "ilkor-vision": -1},
                                "pro": {"ilkor-flash-lite": -1, "ilkor-vision": 250},
                            }
                        },
                        headers=admin_h,
                    )
                    self.assertEqual(lim_sec.status_code, 200)
                    gl_models = lim_sec.json()["global_limits"]["models"]
                    self.assertEqual(gl_models["free"]["ilkor-flash-lite"], 45)
                    self.assertEqual(gl_models["free"]["ilkor-vision"], -1)
                    self.assertEqual(gl_models["pro"]["ilkor-flash-lite"], -1)
                    self.assertEqual(gl_models["pro"]["ilkor-vision"], 250)

                    ov_after = client.get("/api/admin/overview", headers=admin_h).json()
                    self.assertEqual(ov_after["global_limits"]["models"]["free"]["ilkor-flash-lite"], 45)
                    self.assertEqual(ov_after["global_limits"]["models"]["free"]["ilkor-vision"], -1)
                    self.assertEqual(ov_after["global_limits"]["models"]["pro"]["ilkor-vision"], 250)

                    me_after = client.get("/api/auth/me", headers=free_h).json()["user"]["quota"]["models"]
                    self.assertEqual(me_after["ilkor-flash-lite"]["limit"], 45)
                    self.assertTrue(me_after["ilkor-vision"]["unlimited"])

                    # 7. Индивидуальные лимиты пользователя для второстепенных моделей (ilkor-flash-lite, ilkor-vision)
                    free_uid = free_reg.json()["user"]["id"]
                    user_patch = client.patch(
                        f"/api/admin/users/{free_uid}",
                        json={"custom_model_limits": {"ilkor-flash-lite": 5, "ilkor-vision": -1}},
                        headers=admin_h,
                    )
                    self.assertEqual(user_patch.status_code, 200)
                    u_detail = client.get(f"/api/admin/users/{free_uid}", headers=admin_h).json()["user"]
                    self.assertEqual(u_detail["custom_model_limits"]["ilkor-flash-lite"], 5)
                    self.assertEqual(u_detail["custom_model_limits"]["ilkor-vision"], -1)
                    self.assertEqual(u_detail["quota"]["models"]["ilkor-flash-lite"]["limit"], 5)
                    self.assertTrue(u_detail["quota"]["models"]["ilkor-vision"]["unlimited"])
                finally:
                    app.state.db_path = prev_db
                    app.state.http_client = prev_client

    def test_chat_search_by_title_message_snippet_ordering_and_user_isolation(self) -> None:
        from backend.database import add_message

        with tempfile.TemporaryDirectory() as tmp_dir:
            with TestClient(app) as client:
                prev_db = getattr(app.state, "db_path", None)
                app.state.db_path = Path(tmp_dir) / "chat_search_test.db"
                init_db(app.state.db_path)
                try:
                    # 1. Без авторизации -> 401
                    self.assertEqual(client.get("/api/chats/search?q=docker").status_code, 401)

                    user_a = self._register(client, "search_user_a")
                    user_b = self._register(client, "search_user_b")
                    h_a = self._auth_headers(user_a["token"])
                    h_b = self._auth_headers(user_b["token"])

                    # 2. Создаём два чата для user_a:
                    # chat_title старше, но совпадение в заголовке ("Архитектура Docker")
                    # chat_msg новее, но совпадение только в тексте сообщения (с длинным контекстом и <think>)
                    chat_title = client.post(
                        "/api/chats",
                        json={"title": "Архитектура Docker кластера"},
                        headers=h_a,
                    ).json()
                    chat_msg = client.post(
                        "/api/chats",
                        json={"title": "Общие заметки"},
                        headers=h_a,
                    ).json()
                    chat_other = client.post(
                        "/api/chats",
                        json={"title": "Рецепт пасты"},
                        headers=h_a,
                    ).json()
                    # Чат другого пользователя user_b с тем же словом не должен утекать к user_a
                    chat_b = client.post(
                        "/api/chats",
                        json={"title": "Секретный Docker-деплой Боб"},
                        headers=h_b,
                    ).json()

                    add_message(
                        chat_title["id"],
                        "user",
                        "Подскажи основные правила настройки сети.",
                        db_path=app.state.db_path,
                    )
                    add_message(
                        chat_msg["id"],
                        "assistant",
                        "<think>Скрытые рассуждения про Docker.</think>\n\n"
                        "Для локального запуска контейнеров отлично подходит DOCKER Compose с изолированными томами и проверкой здоровья.",
                        db_path=app.state.db_path,
                    )
                    add_message(
                        chat_other["id"],
                        "user",
                        "Сколько варить спагетти аль денте?",
                        db_path=app.state.db_path,
                    )
                    add_message(
                        chat_b["id"],
                        "user",
                        "Приватные заметки Боба про Docker и пароли.",
                        db_path=app.state.db_path,
                    )

                    # 3. Поиск регистронезависим по латинице ("docker"):
                    # Сначала совпадение в заголовке (chat_title), затем совпадение в сообщении (chat_msg) со сниппетом
                    res = client.get("/api/chats/search", params={"q": "docker"}, headers=h_a)
                    self.assertEqual(res.status_code, 200)
                    found = res.json()["chats"]
                    self.assertEqual([c["id"] for c in found], [chat_title["id"], chat_msg["id"]])
                    self.assertTrue(found[0]["match_in_title"])
                    self.assertIsNone(found[0]["snippet"])
                    self.assertFalse(found[1]["match_in_title"])
                    self.assertTrue(found[1]["match_in_message"])
                    self.assertIsNotNone(found[1]["snippet"])
                    self.assertIn("DOCKER", found[1]["snippet"])
                    self.assertNotIn("<think>", found[1]["snippet"])
                    self.assertLessEqual(len(found[1]["snippet"]), 84)

                    # 4. Регистронезависимый поиск по кириллице ("КОНТЕЙНЕРОВ" находит "контейнеров" и не видит чаты user_b)
                    res_ru = client.get("/api/chats", params={"q": "КОНТЕЙНЕРОВ"}, headers=h_a)
                    self.assertEqual(res_ru.status_code, 200)
                    ru_chats = res_ru.json()["chats"]
                    self.assertEqual([c["id"] for c in ru_chats], [chat_msg["id"]])
                    self.assertIn("контейнеров", ru_chats[0]["snippet"].lower())

                    # 5. Изоляция user_b
                    res_b = client.get("/api/chats/search", params={"q": "docker"}, headers=h_b)
                    self.assertEqual(res_b.status_code, 200)
                    self.assertEqual([c["id"] for c in res_b.json()["chats"]], [chat_b["id"]])

                    # 6. Пустой q возвращает стандартный список всех 3 чатов user_a
                    res_empty = client.get("/api/chats/search", params={"q": "   "}, headers=h_a)
                    self.assertEqual(res_empty.status_code, 200)
                    self.assertEqual(len(res_empty.json()["chats"]), 3)
                finally:
                    app.state.db_path = prev_db

    def test_overhauled_search_pipeline_targeted_domains_html_extraction_and_sources_persistence(self) -> None:
        from backend.web_search import _extract_html_text_sync, rewrite_search_queries

        # 1. Query rewrite через ilkor-1.5-flash-lite + безопасный fallback при таймауте
        class _TimeoutOllamaClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                self.assertEqual(json["model"], "ilkor-ai-1.5-flash-lite")
                self.assertIs(json["think"], False)
                raise httpx.ReadTimeout("rewrite timeout")

        fallback_queries = asyncio.run(
            rewrite_search_queries(
                _TimeoutOllamaClient(),
                "Привет, подскажи пожалуйста документацию asyncio TaskGroup в Python?",
                dialog_history=[{"role": "user", "content": "Работаю с Python 3.12"}],
                target_domains=["docs.python.org"],
            )
        )
        self.assertEqual(fallback_queries, ["документацию asyncio TaskGroup в Python"])

        # 2. Чистка HTML от nav/header/footer/aside/script/style/cookie-баннеров (в fallback-парсере и trafilatura)
        noisy_html = """
        <html>
          <head><style>.nav { color: red; }</style><script>window.trackSecret = 1;</script></head>
          <body>
            <header><div>Site Top Nav Login Register</div></header>
            <nav><a href="/">Home</a><a href="/docs">Docs</a></nav>
            <div class="cookie-consent-banner">Accept all cookies and trackers!</div>
            <aside>Related Ads Promo Block</aside>
            <main><article>
              <h1>Asyncio TaskGroup Guide</h1>
              <p>TaskGroup provides structured concurrency in Python standard library since version 3.11 and cancels sibling tasks automatically on failure when entering the async context manager. Each spawned coroutine is tracked inside the task group block so unhandled exceptions propagate together as an ExceptionGroup instead of leaking background tasks silently across event loops and async web handlers in production Python services.</p>
            </article></main>
            <footer>Copyright 2026 Privacy Terms</footer>
          </body>
        </html>
        """
        with patch("backend.web_search.trafilatura", None):
            cleaned_html_text = _extract_html_text_sync(noisy_html)
        self.assertIn("Asyncio TaskGroup Guide", cleaned_html_text)
        self.assertIn("structured concurrency", cleaned_html_text)
        self.assertNotIn("window.trackSecret", cleaned_html_text)
        self.assertNotIn("Site Top Nav", cleaned_html_text)
        self.assertNotIn("Accept all cookies", cleaned_html_text)
        self.assertNotIn("Related Ads Promo Block", cleaned_html_text)
        self.assertNotIn("Copyright 2026 Privacy", cleaned_html_text)

        # 3. Точечный поиск: site: в DDG + строгая фильтрация доменов + параллельная догрузка HTML + fallback сниппета на 403
        self.assertEqual(normalize_domain("site:habr.com"), "habr.com")
        ddg_requests: list[str] = []
        status_events: list[dict] = []

        async def _collect_status(ev: dict) -> None:
            status_events.append(ev)

        ddg_html_sample = """
        <div class="results">
          <div class="result">
            <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.python.org%2F3%2Flibrary%2Fasyncio-task.html">asyncio TaskGroup — Python Docs</a>
            <a class="result__snippet">Structured concurrency with <b>TaskGroup</b> in Python documentation.</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://habr.com/ru/articles/800001/">Разбор asyncio.TaskGroup на Хабре</a>
            <a class="result__snippet">Сниппет Хабра про отмену корутин и ExceptionGroup при ошибках.</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://notgithub.com/spam">Fake Off-Domain Result</a>
            <a class="result__snippet">Should be strictly filtered out!</a>
          </div>
        </div>
        """

        class _TargetedMockHttpClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                self.assertEqual(json["model"], "ilkor-ai-1.5-flash-lite")
                self.assertIs(json["think"], False)
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "Python asyncio TaskGroup"}},
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    raise AssertionError("Wikipedia must NOT be queried when targeted domains exclude wikipedia.org")
                if "html.duckduckgo.com/html/" in url:
                    ddg_requests.append(str(params.get("q", "")))
                    return httpx.Response(200, text=ddg_html_sample)
                if url == "https://docs.python.org/3/library/asyncio-task.html":
                    return httpx.Response(200, text=noisy_html, headers={"content-type": "text/html"})
                if url == "https://habr.com/ru/articles/800001/" or "r.jina.ai/" in url:
                    return httpx.Response(403, text="Forbidden")
                return httpx.Response(404, text="")

        targeted_result = asyncio.run(
            perform_web_search(
                _TargetedMockHttpClient(),
                "Как устроен asyncio TaskGroup?",
                search_mode="targeted",
                custom_domains=["site:habr.com", "https://docs.python.org/3/"],
                max_results=5,
                on_status=_collect_status,
            )
        )
        self.assertTrue(any("site:habr.com" in q for q in ddg_requests))
        self.assertTrue(any("site:docs.python.org" in q for q in ddg_requests))
        self.assertEqual([it["stage"] for it in status_events], ["rewriting", "searching", "reading"])
        self.assertEqual(targeted_result["domains"], ["habr.com", "docs.python.org"])
        self.assertEqual(targeted_result["count"], 2)
        self.assertEqual(targeted_result["web_count"], 2)
        urls = [item["url"] for item in targeted_result["items"]]
        self.assertIn("https://docs.python.org/3/library/asyncio-task.html", urls)
        self.assertIn("https://habr.com/ru/articles/800001/", urls)
        self.assertNotIn("https://notgithub.com/spam", urls)

        py_doc_item = next(it for it in targeted_result["items"] if "docs.python.org" in it["url"])
        self.assertTrue(py_doc_item["content_fetched"])
        self.assertIn("structured concurrency", py_doc_item["full_text"])
        habr_item = next(it for it in targeted_result["items"] if "habr.com" in it["url"])
        self.assertFalse(habr_item["content_fetched"])
        self.assertIn("Сниппет Хабра", habr_item["full_text"])

        # При пустой выдаче в точечном поиске — 0 результатов и понятное предупреждение, без подмешивания чужих сайтов
        class _EmptyTargetedClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "rare query"}})

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                if "wikipedia.org" in url:
                    raise AssertionError("No fallback to Wikipedia in targeted mode")
                if "duckduckgo.com" in url:
                    return httpx.Response(
                        200,
                        text='<a class="result__a" href="https://offsite.example.org/x">Offsite</a><a class="result__snippet">Wrong domain</a>',
                    )
                return httpx.Response(200, text='<?xml version="1.0"?><rss version="2.0"><channel></channel></rss>')

        empty_targeted = asyncio.run(
            perform_web_search(
                _EmptyTargetedClient(),
                "Несуществующая страница",
                search_mode="targeted",
                custom_domains=["docs.pydantic.dev"],
            )
        )
        self.assertEqual(empty_targeted["count"], 0)
        self.assertIn("docs.pydantic.dev", empty_targeted["warning"] or "")

        # 4. SSE /api/chat: этапные status события + [1],[2] цитирование + сохранение sources в SQLite после перезагрузки
        async def _mock_perform_search_with_stages(client, user_query, *, on_status=None, **kwargs):
            if on_status:
                await on_status({"stage": "rewriting", "level": "info", "message": "Формулирую запрос..."})
                await on_status({"stage": "searching", "level": "info", "message": "Поиск по выбранным источникам...", "domains": ["docs.python.org"]})
                await on_status({"stage": "reading", "level": "info", "message": "Читаю страницы..."})
            return targeted_result

        with TestClient(app) as client:
            user = self._register(client, "search_overhaul_user")
            headers = self._auth_headers(user["token"])
            chat = client.post("/api/chats", json={"title": "Search Test"}, headers=headers).json()
            fake_llm = _FakeOllamaHttpClient(
                router_reply="FLASH",
                stream_tokens=["Смотрите описание TaskGroup [1] и пример на Хабре [2]."],
            )
            app.state.http_client = fake_llm

            with patch("backend.routes.chat.perform_web_search", new=_mock_perform_search_with_stages):
                res = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat["id"],
                        "message": "Как работает TaskGroup?",
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "search_mode": "targeted",
                        "search_domains": ["docs.python.org", "habr.com"],
                    },
                    headers=headers,
                )

            self.assertEqual(res.status_code, 200)
            events = parse_sse_events(res.text)
            stages = [d.get("stage") for ev, d in events if ev == "status"]
            self.assertEqual(stages[:4], ["rewriting", "searching", "reading", "generating"])

            sources_events = [d for ev, d in events if ev == "sources"]
            self.assertEqual(len(sources_events), 1)
            self.assertEqual(len(sources_events[0]["items"]), 2)
            # В SSE и БД отправляется компактная карточка без громоздкого full_text
            self.assertNotIn("full_text", sources_events[0]["items"][0])

            # Промпт для LLM содержит инструкцию строгого цитирования [1], [2], [3], запрет выдумки дат и CJK-утечек
            sent_sys = fake_llm.recorded_streams[0][1]["messages"][0]["content"]
            sent_user = fake_llm.recorded_streams[0][1]["messages"][-1]["content"]
            self.assertIn("[1], [2], [3]", sent_user)
            self.assertIn("событие [2]", sent_user)
            self.assertIn("Никогда не выдумывай даты из номеров источников", sent_user)
            self.assertIn("китайские/японские иероглифы", sent_sys)
            self.assertIn("событие [2]", sent_sys)
            self.assertIn("structured concurrency", sent_user)

            # После перезагрузки чата из SQLite источники сохранены и возвращаются полностью
            reloaded = client.get(f"/api/chats/{chat['id']}", headers=headers).json()
            assistant_msgs = [m for m in reloaded["messages"] if m["role"] == "assistant"]
            self.assertEqual(len(assistant_msgs), 1)
            saved_sources = assistant_msgs[0]["sources"]
            self.assertEqual(len(saved_sources), 2)
            self.assertEqual(saved_sources[0]["url"], "https://docs.python.org/3/library/asyncio-task.html")
            self.assertEqual(saved_sources[1]["domain"], "habr.com")

    def test_web_search_excludes_google_news_backfills_three_readable_pages_and_uses_wikipedia(self) -> None:
        from backend.web_search import (
            _QUERY_REWRITE_SYSTEM_PROMPT,
            _parse_rewritten_queries,
            enrich_search_results,
        )

        # 1. Проверка инструкций переформулирования (2 ракурса, дата/хронология, запрет CJK) и очистки CJK-утечек
        self.assertIn("дата начала хронология", _QUERY_REWRITE_SYSTEM_PROMPT)
        self.assertIn("start date timeline", _QUERY_REWRITE_SYSTEM_PROMPT)
        self.assertIn("2 разных по углу", _QUERY_REWRITE_SYSTEM_PROMPT)
        self.assertIn("китайские/японские иероглифы", _QUERY_REWRITE_SYSTEM_PROMPT)

        cleaned_queries = _parse_rewritten_queries(
            "1. событие история дата начала хронология 最新\n2. event timeline overview 战争",
            max_queries=2,
            allow_cjk=False,
        )
        self.assertEqual(
            cleaned_queries,
            ["событие история дата начала хронология", "event timeline overview"],
        )

        # 2. Исключение news.google.com и добор минимум 3 реально скачанных страниц > 400 символов
        fetched_urls: list[str] = []
        long_article_body = (
            "Detailed verified report explaining the exact chronology, background facts, "
            "official statements, and timeline dates of the international agreement. " * 6
        )

        class _BackfillClient:
            async def get(_mock_self, url: str, **kwargs):
                fetched_urls.append(url)
                if "news.google.com" in url:
                    raise AssertionError("news.google.com must NEVER be fetched")
                if url == "https://blocked.example.org/p1":
                    return httpx.Response(403, text="Forbidden")
                if "r.jina.ai/https://blocked.example.org/p1" in url:
                    return httpx.Response(403, text="Forbidden")
                if url == "https://jsstub.example.org/p2":
                    return httpx.Response(
                        200,
                        text="<html><body><article><p>Please subscribe to read the rest of this brief headline summary today on our site.</p></article></body></html>",
                        headers={"content-type": "text/html"},
                    )
                if "r.jina.ai/https://jsstub.example.org/p2" in url:
                    return httpx.Response(404, text="")
                if url.startswith("https://primary"):
                    return httpx.Response(
                        200,
                        text=f"<html><body><main><article><h1>Primary {url}</h1><p>{long_article_body}</p></article></main></body></html>",
                        headers={"content-type": "text/html"},
                    )
                return httpx.Response(404, text="")

        candidate_items = [
            {"title": "Google News Redirect", "url": "https://news.google.com/articles/abc123", "domain": "news.google.com", "snippet": "Redirect headline", "source_type": "google_news"},
            {"title": "Blocked 403", "url": "https://blocked.example.org/p1", "domain": "blocked.example.org", "snippet": "Snippet 1", "source_type": "web"},
            {"title": "Short JS Stub", "url": "https://jsstub.example.org/p2", "domain": "jsstub.example.org", "snippet": "Snippet 2", "source_type": "web"},
            {"title": "Primary 1", "url": "https://primary1.org/article", "domain": "primary1.org", "snippet": "S1", "source_type": "web"},
            {"title": "Primary 2", "url": "https://primary2.org/article", "domain": "primary2.org", "snippet": "S2", "source_type": "web"},
            {"title": "Primary 3", "url": "https://primary3.org/article", "domain": "primary3.org", "snippet": "S3", "source_type": "web"},
        ]
        enriched = asyncio.run(enrich_search_results(_BackfillClient(), candidate_items, top_k=3))
        self.assertFalse(any("news.google.com" in u for u in fetched_urls))
        self.assertFalse(any("news.google.com" in it["url"] for it in enriched))
        fetched_ok = [it for it in enriched if it.get("content_fetched")]
        self.assertGreaterEqual(len(fetched_ok), 3)
        for it in fetched_ok[:3]:
            self.assertGreater(len(it["full_text"]), 400)

        # 3. Полный цикл perform_web_search в режиме web: Wikipedia + DDG + фильтрация news.google.com + этап reading
        stages_seen: list[str] = []

        async def _capture_stage(ev: dict) -> None:
            stages_seen.append(str(ev.get("stage") or ""))

        ddg_html = """
        <div class="results">
          <div class="result">
            <a class="result__a" href="https://news.google.com/rss/articles/should-be-filtered">GNews Wrapper</a>
            <a class="result__snippet">Skip this redirect.</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://blocked.example.org/paywall">Blocked First Link</a>
            <a class="result__snippet">Paywalled snippet</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://primary1.org/chronology">Chronology Source 1</a>
            <a class="result__snippet">Timeline snippet 1</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://primary2.org/analysis">Analysis Source 2</a>
            <a class="result__snippet">Timeline snippet 2</a>
          </div>
          <div class="result">
            <a class="result__a" href="https://primary3.org/official">Official Source 3</a>
            <a class="result__snippet">Timeline snippet 3</a>
          </div>
        </div>
        """

        class _WebModeChronologyClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                self.assertEqual(json["model"], "ilkor-ai-1.5-flash-lite")
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": "договор Артемида дата начала хронология\nArtemis Accords start date timeline",
                        }
                    },
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "301": {
                                            "pageid": 301,
                                            "title": "Соглашения Артемиды",
                                            "extract": "Соглашения Артемиды были подписаны 13 октября 2020 года международной коалицией стран.",
                                        }
                                    }
                                }
                            },
                        )
                    return httpx.Response(
                        200,
                        json={
                            "query": {
                                "search": [
                                    {"pageid": 301, "title": "Соглашения Артемиды", "snippet": "Международное соглашение"}
                                ]
                            }
                        },
                    )
                if "html.duckduckgo.com/html/" in url:
                    return httpx.Response(200, text=ddg_html)
                if "news.google.com/rss/search" in url:
                    return httpx.Response(
                        200,
                        text="""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
                          <item>
                            <title>Новости про Артемиду</title>
                            <link>https://news.google.com/articles/rss-wrapper-1</link>
                            <description>Короткий заголовок</description>
                          </item>
                        </channel></rss>""",
                    )
                if url.startswith("https://primary"):
                    return httpx.Response(
                        200,
                        text=f"<html><body><main><article><h1>Doc</h1><p>{long_article_body}</p></article></main></body></html>",
                        headers={"content-type": "text/html"},
                    )
                if url == "https://blocked.example.org/paywall" or "r.jina.ai/" in url:
                    return httpx.Response(403, text="Forbidden")
                return httpx.Response(404, text="")

        web_res = asyncio.run(
            perform_web_search(
                _WebModeChronologyClient(),
                "Когда началась программа соглашений Артемиды и какова история?",
                search_mode="web",
                max_results=5,
                on_status=_capture_stage,
            )
        )
        self.assertEqual(stages_seen, ["rewriting", "searching", "reading"])
        self.assertGreaterEqual(web_res["wiki_count"], 1)
        self.assertEqual(web_res["news_count"], 0)
        self.assertGreaterEqual(
            sum(1 for it in web_res["items"] if it.get("content_fetched") and len(it["full_text"]) > 400),
            3,
        )
        self.assertTrue(any("13 октября 2020" in it.get("full_text", "") for it in web_res["items"]))
        self.assertFalse(any("news.google.com" in it["url"] for it in web_res["items"]))

    def test_wikipedia_redirects_rest_fallback_strict_source_sync_and_ddg_captcha_fallback(self) -> None:
        from backend.web_search import sanitize_source_for_client

        # 1. Wikipedia API: User-Agent, redirects=1, explaintext=1, exchars=2500 + REST summary fallback при пустом extract
        # + жёсткая отсечка пустых источников (<=50 симв.) и синхронизация нумерации [1],[2] между <search_results> и UI sources
        seen_wiki_requests: list[tuple[str, dict, dict]] = []

        class _WikiRedirectAndSyncClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "Аполлон-11 дата\nApollo 11 mission"}},
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                headers_d = dict(headers or {})
                if "wikipedia.org/w/api.php" in url:
                    seen_wiki_requests.append((url, params, headers_d))
                    self.assertEqual(headers_d.get("User-Agent"), "IlkorAI/1.0")
                    if "ru.wikipedia.org" in url:
                        if params.get("list") == "search":
                            return httpx.Response(
                                200,
                                json={
                                    "query": {
                                        "search": [
                                            {"pageid": 701, "title": "Аполлон-11", "snippet": "Кратко"},
                                            {"pageid": 702, "title": "Пустая заглушка", "snippet": "Коротко"},
                                        ]
                                    }
                                },
                            )
                        if params.get("prop") == "extracts":
                            self.assertEqual(params.get("redirects"), 1)
                            self.assertEqual(params.get("exintro"), 1)
                            self.assertEqual(params.get("explaintext"), 1)
                            self.assertNotIn("exchars", params)
                            # У 701 extract пустой — должен сработать REST fallback; у 702 пусто везде -> отбросится!
                            return httpx.Response(
                                200,
                                json={
                                    "query": {
                                        "pages": {
                                            "701": {"pageid": 701, "title": "Аполлон-11", "extract": ""},
                                            "702": {"pageid": 702, "title": "Пустая заглушка", "extract": ""},
                                        }
                                    }
                                },
                            )
                    if "en.wikipedia.org" in url:
                        if params.get("list") == "search":
                            return httpx.Response(
                                200,
                                json={"query": {"search": [{"pageid": 801, "title": "Apollo 11", "snippet": "Short"}]}},
                            )
                        if params.get("prop") == "extracts":
                            self.assertEqual(params.get("redirects"), 1)
                            return httpx.Response(
                                200,
                                json={
                                    "query": {
                                        "redirects": [{"from": "Apollo 11", "to": "Apollo 11 (mission)"}],
                                        "pages": {
                                            "899": {
                                                "pageid": 899,
                                                "title": "Apollo 11 (mission)",
                                                "extract": "Apollo 11 was the American spaceflight that first landed humans on the Moon in July 1969.",
                                            }
                                        },
                                    }
                                },
                            )
                if "ru.wikipedia.org/api/rest_v1/page/summary/" in url:
                    self.assertEqual(headers_d.get("User-Agent"), "IlkorAI/1.0")
                    if "%D0%90%D0%BF%D0%BE%D0%BB%D0%BB%D0%BE%D0%BD-11" in url or "Аполлон-11" in url:
                        return httpx.Response(
                            200,
                            json={
                                "extract": "«Аполлон-11» — американский пилотируемый космический корабль, стартовавший 16 июля 1969 года."
                            },
                        )
                    return httpx.Response(404, text="")
                if "html.duckduckgo.com" in url or "lite.duckduckgo.com" in url:
                    # Антибот-капча у DuckDuckGo: 0 прямых ссылок
                    return httpx.Response(202, text="Please complete captcha")
                if "wikinews.org/w/api.php" in url:
                    if params.get("list") == "search":
                        return httpx.Response(
                            200,
                            json={"query": {"search": [{"pageid": 910, "title": "Архив миссии Аполлон"}]}},
                        )
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "910": {
                                            "pageid": 910,
                                            "title": "Архив миссии Аполлон",
                                            "extract": "Опубликованы оцифрованные хроники запуска ракеты Сатурн-5 в июле 1969 года и переговоры экипажа.",
                                        }
                                    }
                                }
                            },
                        )
                if "api.duckduckgo.com" in url:
                    return httpx.Response(
                        200,
                        json={
                            "Heading": "Apollo 11 NASA",
                            "AbstractURL": "https://science.nasa.gov/mission/apollo-11/",
                            "AbstractText": "NASA Apollo 11 launched on July 16, 1969 and achieved the first crewed lunar landing on July 20, 1969.",
                            "RelatedTopics": [],
                        },
                    )
                if "news.google.com/rss/search" in url:
                    return httpx.Response(
                        200,
                        text="""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
                          <item>
                            <title>Короткий RSS заголовок</title>
                            <link>https://news.google.com/articles/empty-rss</link>
                            <description>Кратко</description>
                          </item>
                        </channel></rss>""",
                    )
                return httpx.Response(404, text="")

        res = asyncio.run(
            perform_web_search(
                _WikiRedirectAndSyncClient(),
                "Когда стартовал Аполлон-11?",
                search_mode="web",
                max_results=5,
            )
        )
        # Пустая заглушка (<=50 симв.) полностью удалена, [1] и [2] — реальные тексты Wikipedia (REST + redirects), далее прямые резервные источники
        titles = [it["title"] for it in res["items"]]
        self.assertNotIn("Пустая заглушка — Википедия", titles)
        self.assertGreaterEqual(len(res["items"]), 3)
        self.assertEqual(res["items"][0]["domain"], "ru.wikipedia.org")
        self.assertIn("16 июля 1969", res["items"][0]["full_text"])
        self.assertEqual(res["items"][1]["domain"], "en.wikipedia.org")
        self.assertIn("July 1969", res["items"][1]["full_text"])
        # При антибот-капче DDG резервный поиск дал текстовые источники Wikinews / NASA, а RSS news.google.com исключён
        self.assertFalse(any("news.google.com" in it["url"] for it in res["items"]))

        # Строгая синхронизация индексов [1], [2], ... между <search_results> и UI sources
        ui_sources = [sanitize_source_for_client(it) for it in res["items"]]
        context_xml = res["context_text"]
        for idx, ui_item in enumerate(ui_sources, start=1):
            marker = f"[{idx}] {ui_item['title']}"
            self.assertIn(marker, context_xml)
            self.assertGreater(len(ui_item["snippet"]), 50)
        self.assertIn("16 июля 1969", context_xml)

    def test_chat_endpoint_end_to_end_wikipedia_text_reading_stage_and_sources_index_sync(self) -> None:
        long_pub_body = (
            "Detailed primary source report explaining the initial February 28, 2026 military escalation, "
            "official briefings, regional diplomacy, and timeline of key events across the region. " * 5
        )
        wiki_extract_ru = (
            "Война США и Израиля с Ираном началась 28 февраля 2026 года с нанесения ударов по объектам "
            "на территории Ирана и последующих ответных действий в регионе Ближнего Востока."
        )

        class _E2EChatSearchAndOllamaClient(_FakeOllamaHttpClient):
            async def post(self_client, url: str, json: dict, **kwargs):
                sys_c = " ".join(str(m.get("content", "")).lower() for m in json.get("messages", []))
                if "поисковые запросы" in sys_c:
                    self_client.recorded_posts.append((url, json))
                    return _FakeJsonResponse(
                        200,
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Война США и Ирана дата начала хронология\nUS Iran war 2026 start date timeline",
                            }
                        },
                    )
                return await super().post(url, json, **kwargs)

            async def get(self_client, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "/api/tags" in url:
                    return await super().get(url, **kwargs)
                if "ru.wikipedia.org/w/api.php" in url:
                    if params.get("list") == "search":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "search": [
                                        {
                                            "pageid": 8801,
                                            "title": "Война США и Израиля с Ираном (2026)",
                                            "snippet": "Конфликт 2026 года",
                                        }
                                    ]
                                }
                            },
                        )
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "8801": {
                                            "pageid": 8801,
                                            "title": "Война США и Израиля с Ираном (2026)",
                                            "extract": wiki_extract_ru,
                                        }
                                    }
                                }
                            },
                        )
                if "en.wikipedia.org/w/api.php" in url:
                    if params.get("list") == "search":
                        return httpx.Response(
                            200,
                            json={"query": {"search": [{"pageid": 8802, "title": "2026 Iran war", "snippet": "Conflict"}]}},
                        )
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "8802": {
                                            "pageid": 8802,
                                            "title": "2026 Iran war",
                                            "extract": "The 2026 Iran war began on February 28, 2026 following joint strikes by the United States and Israel.",
                                        }
                                    }
                                }
                            },
                        )
                if "html.duckduckgo.com" in url or "lite.duckduckgo.com" in url:
                    return httpx.Response(202, text="captcha")
                if "bing.com/news/search" in url:
                    return httpx.Response(
                        200,
                        text="""<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
                          <item>
                            <title>Timeline of the 2026 US-Iran war</title>
                            <link>https://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fwww.reuters.com%2fworld%2fus-iran-war-2026-timeline</link>
                            <description>Full chronology of events starting February 28, 2026.</description>
                          </item>
                          <item>
                            <title>Background on US and Iran strikes</title>
                            <link>https://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fwww.bbc.com%2fnews%2fus-iran-2026</link>
                            <description>Diplomatic and military context from BBC correspondents.</description>
                          </item>
                        </channel></rss>""",
                    )
                if url in ("https://www.reuters.com/world/us-iran-war-2026-timeline", "https://www.bbc.com/news/us-iran-2026"):
                    return httpx.Response(
                        200,
                        text=f"<html><body><main><article><h1>Report</h1><p>{long_pub_body}</p></article></main></body></html>",
                        headers={"content-type": "text/html"},
                    )
                if "news.google.com/rss/search" in url:
                    return httpx.Response(
                        200,
                        text=f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
                          <item>
                            <title>Should be omitted when primary sources suffice</title>
                            <link>https://news.google.com/rss/articles/{'A' * 300}</link>
                            <description>News headline only summary with enough words to exceed minimum.</description>
                          </item>
                        </channel></rss>""",
                    )
                return httpx.Response(404, text="")

        with TestClient(app) as client:
            user = self._register(client, "e2e_wiki_chat_user")
            headers = self._auth_headers(user["token"])
            chat = client.post("/api/chats", json={"title": "Wiki E2E"}, headers=headers).json()
            e2e_client = _E2EChatSearchAndOllamaClient(
                router_reply="FLASH",
                stream_tokens=["Конфликт начался 28 февраля 2026 года [1][3]."],
            )
            app.state.http_client = e2e_client

            res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Когда началась война США и Ирана?",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "web",
                },
                headers=headers,
            )

        self.assertEqual(res.status_code, 200)
        events = parse_sse_events(res.text)
        stages = [d.get("stage") for ev, d in events if ev == "status"]
        self.assertEqual(stages[:4], ["rewriting", "searching", "reading", "generating"])

        sse_sources = next(d["items"] for ev, d in events if ev == "sources")
        self.assertGreaterEqual(len(sse_sources), 4)
        self.assertFalse(any("news.google.com" in it["url"] for it in sse_sources))

        # Реальное сообщение, переданное в ollama_client.stream: содержит [1], [2] Wikipedia И тексты статей
        ollama_user_msg = e2e_client.recorded_streams[0][1]["messages"][-1]["content"]
        self.assertIn("[1] Война США и Израиля с Ираном (2026) — Википедия", ollama_user_msg)
        self.assertIn("началась 28 февраля 2026 года", ollama_user_msg)
        self.assertIn("[2] 2026 Iran war — Wikipedia", ollama_user_msg)
        self.assertIn("February 28, 2026", ollama_user_msg)
        self.assertIn("February 28, 2026 military escalation", ollama_user_msg)

        # Полное совпадение нумерации [1]..[N] в <search_results> и SSE-событии sources
        for idx, ui_item in enumerate(sse_sources, start=1):
            self.assertIn(f"[{idx}] {ui_item['title']}", ollama_user_msg)

    def test_followup_pronoun_query_rewriting_restores_dialog_entity_and_cleans_history(self) -> None:
        from backend.database import add_message
        from backend.web_search import _QUERY_REWRITE_SYSTEM_PROMPT, rewrite_search_queries

        # 1. Промпт содержит правило восстановления объекта и пример с "эта война"
        self.assertIn("эта война", _QUERY_REWRITE_SYSTEM_PROMPT)
        self.assertIn("война США и Ирана 2026 ход боевых действий перемирие", _QUERY_REWRITE_SYSTEM_PROMPT)

        history = [
            {
                "role": "user",
                "content": "[Актуальная дата сервера: Сегодня 30 ноября]\n<search_results>[1] Секрет</search_results>\nВопрос пользователя: Когда началась война США и Ирана 2026?",
            },
            {
                "role": "assistant",
                "content": "<think>Внутреннее размышление модели про США и Иран</think>\n\nКонфликт США и Ирана начался 28 февраля 2026 года [1].",
            },
        ]

        # 2. Страховочный fallback: если LLM вернула слишком общий запрос ("война" / "war"), подклеиваются ключевые сущности из истории
        generic_client = _FakeOllamaHttpClient(rewrite_reply="война\nwar")
        reinforced = asyncio.run(
            rewrite_search_queries(
                generic_client,
                "а эта война велась промежутками?",
                dialog_history=history,
            )
        )
        self.assertIn("США", reinforced[0])
        self.assertIn("Ирана", reinforced[0])
        self.assertIn("2026", reinforced[0])
        self.assertIn("US", reinforced[1])
        self.assertIn("Iran", reinforced[1])
        self.assertIn("2026", reinforced[1])

        # В переданной истории к модели переформулировки нет блоков <think> и <search_results>
        rewrite_user_prompt = generic_client.recorded_posts[0][1]["messages"][1]["content"]
        self.assertNotIn("<think>", rewrite_user_prompt)
        self.assertNotIn("<search_results>", rewrite_user_prompt)
        self.assertIn("Когда началась война США и Ирана 2026?", rewrite_user_prompt)

        # Fallback при полном отказе клиента тоже сохраняет сущности из истории
        no_client_fb = asyncio.run(
            rewrite_search_queries(None, "а эта война велась промежутками?", dialog_history=history)
        )
        self.assertIn("США", no_client_fb[0])
        self.assertIn("Ирана", no_client_fb[0])
        self.assertIn("2026", no_client_fb[0])

        # 3. Проверка chat.py: в perform_web_search передаётся очищенная история последних сообщений чата
        with TestClient(app) as client:
            user = self._register(client, "followup_ctx_user")
            headers = self._auth_headers(user["token"])
            chat = client.post("/api/chats", json={"title": "Followup Context"}, headers=headers).json()
            add_message(
                chat["id"],
                "user",
                "Когда началась война США и Ирана 2026?",
                db_path=app.state.db_path,
            )
            add_message(
                chat["id"],
                "assistant",
                "<think>Скрытые мысли</think>\n\nКонфликт США и Ирана начался 28 февраля 2026 года.",
                db_path=app.state.db_path,
            )

            captured_history: list[dict] = []

            async def _fake_search(http_client, user_query, *, dialog_history=None, **kwargs):
                captured_history.extend(dialog_history or [])
                return {
                    "query": "война США и Ирана 2026 ход боевых действий перемирие",
                    "effective_queries": ["война США и Ирана 2026 ход боевых действий перемирие"],
                    "mode": "web",
                    "domains": [],
                    "items": [],
                    "count": 0,
                    "wiki_count": 0,
                    "news_count": 0,
                    "web_count": 0,
                    "errors": [],
                    "warning": None,
                }

            app.state.http_client = _FakeOllamaHttpClient(stream_tokens=["Ответ готов."])
            with patch("backend.routes.chat.perform_web_search", new=_fake_search):
                res = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat["id"],
                        "message": "а эта война длилась всё время с февраля?",
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "search_mode": "web",
                    },
                    headers=headers,
                )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(captured_history), 2)
            self.assertEqual(captured_history[0]["content"], "Когда началась война США и Ирана 2026?")
            self.assertNotIn("<think>", captured_history[1]["content"])
            self.assertIn("Конфликт США и Ирана начался 28 февраля 2026 года.", captured_history[1]["content"])

    def test_followup_war_question_reinforces_both_queries_and_filters_wrong_era_wikipedia(self) -> None:
        from backend.web_search import _is_noisy_wikipedia_title, rewrite_search_queries

        history = [
            {"role": "user", "content": "Когда началась война США и Ирана 2026?"},
            {"role": "assistant", "content": "Война США и Израиля с Ираном началась 28 февраля 2026 года."},
        ]

        # 1. И русский (включая частичный/общий), и английский запросы гарантированно получают США/Ирана/2026 и US/Iran/2026
        partial_llm = _FakeOllamaHttpClient(rewrite_reply="ход войны\nwar timeline")
        q_pair = asyncio.run(
            rewrite_search_queries(
                partial_llm,
                "а эта война длилась всё время с февраля?",
                dialog_history=history,
            )
        )
        self.assertEqual(len(q_pair), 2)
        self.assertIn("США", q_pair[0])
        self.assertIn("Ирана", q_pair[0])
        self.assertIn("2026", q_pair[0])
        self.assertIn("US", q_pair[1])
        self.assertIn("Iran", q_pair[1])
        self.assertIn("2026", q_pair[1])

        # 2. Фильтр эпох: отбрасывает Великую Отечественную / Вторую мировую при контексте 2026, но оставляет при явном вопросе о ВОВ
        self.assertTrue(_is_noisy_wikipedia_title("Великая Отечественная война", "война США Ирана 2026"))
        self.assertTrue(_is_noisy_wikipedia_title("Вторая мировая война", "война США Ирана 2026"))
        self.assertTrue(_is_noisy_wikipedia_title("World War II", "US Iran war 2026"))
        self.assertFalse(
            _is_noisy_wikipedia_title(
                "Великая Отечественная война",
                "Когда закончилась Великая Отечественная война?",
            )
        )

        # 3. Полный perform_web_search на уточняющий вопрос: в Википедию не уходит голое слово "война", а "Великая Отечественная война" отфильтрована
        wiki_srsearches: list[str] = []
        bing_queries: list[str] = []

        class _FollowupWarSearchClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(
                    200,
                    json={"message": {"role": "assistant", "content": "ход войны\nwar timeline"}},
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                params = dict(params or {})
                if "wikipedia.org/w/api.php" in url:
                    if params.get("list") == "search":
                        sr = str(params.get("srsearch", ""))
                        wiki_srsearches.append(sr)
                        self.assertNotIn(sr.lower(), ("война", "intitle:война"))
                        if "ru.wikipedia.org" in url:
                            return httpx.Response(
                                200,
                                json={
                                    "query": {
                                        "search": [
                                            {"pageid": 1941, "title": "Великая Отечественная война", "snippet": "1941-1945"},
                                            {"pageid": 1939, "title": "Вторая мировая война", "snippet": "1939-1945"},
                                            {"pageid": 2026, "title": "Война США и Израиля с Ираном (2026)", "snippet": "Конфликт 2026 года"},
                                        ]
                                    }
                                },
                            )
                        return httpx.Response(
                            200,
                            json={"query": {"search": [{"pageid": 2027, "title": "2026 Iran war", "snippet": "Conflict"}]}},
                        )
                    if params.get("prop") == "extracts":
                        if "ru.wikipedia.org" in url:
                            return httpx.Response(
                                200,
                                json={
                                    "query": {
                                        "pages": {
                                            "2026": {
                                                "pageid": 2026,
                                                "title": "Война США и Израиля с Ираном (2026)",
                                                "extract": "Война США и Израиля с Ираном (2026) сопровождалась сериями ударов и переговорами в течение года.",
                                            }
                                        }
                                    }
                                },
                            )
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "2027": {
                                            "pageid": 2027,
                                            "title": "2026 Iran war",
                                            "extract": "The 2026 Iran war saw waves of escalation and temporary pauses between February and November 2026.",
                                        }
                                    }
                                }
                            },
                        )
                if "bing.com/news/search" in url:
                    bing_queries.append(str(params.get("q", "")))
                    return httpx.Response(
                        200,
                        text="""<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
                          <item>
                            <title>US-Iran conflict pauses and escalations in 2026</title>
                            <link>https://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fwww.reuters.com%2fworld%2fus-iran-2026-pauses</link>
                            <description>Detailed report on the timeline of hostilities.</description>
                          </item>
                        </channel></rss>""",
                    )
                if url == "https://www.reuters.com/world/us-iran-2026-pauses":
                    return httpx.Response(
                        200,
                        text="<html><body><article><p>" + ("Detailed timeline of intermittent clashes between the US and Iran from February through late 2026. " * 6) + "</p></article></body></html>",
                        headers={"content-type": "text/html"},
                    )
                if "html.duckduckgo.com" in url or "lite.duckduckgo.com" in url:
                    return httpx.Response(202, text="captcha")
                return httpx.Response(404, text="")

        followup_res = asyncio.run(
            perform_web_search(
                _FollowupWarSearchClient(),
                "а эта война длилась всё время с февраля?",
                dialog_history=history,
                search_mode="web",
                max_results=5,
            )
        )
        self.assertGreaterEqual(len(wiki_srsearches), 1)
        self.assertTrue(all("США" in s or "US" in s for s in wiki_srsearches))
        self.assertTrue(any("US" in bq and "Iran" in bq and "2026" in bq for bq in bing_queries))
        returned_titles = [it["title"] for it in followup_res["items"]]
        self.assertFalse(any("Великая Отечественная" in t or "Вторая мировая" in t for t in returned_titles))
        self.assertTrue(any("Война США и Израиля с Ираном (2026)" in t for t in returned_titles))

    def test_wikipedia_filters_unrelated_vietnam_syria_and_keeps_iran_2026(self):
        from backend.web_search import (
            _compact_wikipedia_query,
            _search_via_wikipedia,
            perform_web_search,
        )

        compact = _compact_wikipedia_query("война США и Ирана 2026 ход боевых действий перемирие")
        compact_lower = compact.lower()
        for removed in ("ход", "боевых", "действий", "перемирие"):
            self.assertNotIn(removed, compact_lower)
        self.assertIn("сша", compact_lower)
        self.assertIn("иран", compact_lower)
        self.assertIn("2026", compact_lower)

        class _MockWikiConflictClient:
            def __init__(self, *, include_iran: bool):
                self.include_iran = include_iran
                self.srsearches: list[str] = []

            async def post(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": "война США и Ирана 2026\nUS Iran war 2026",
                        }
                    },
                )

            async def get(self, url, **kwargs):
                params = kwargs.get("params") or {}
                url_str = str(url)
                if "wikipedia.org/w/api.php" in url_str:
                    if params.get("list") == "search":
                        self.srsearches.append(params.get("srsearch", ""))
                        rows = [
                            {"pageid": 501, "title": "Война во Вьетнаме", "snippet": "Война во Вьетнаме 1955-1975"},
                            {"pageid": 502, "title": "Гражданская война в Сирии", "snippet": "Гражданская война в Сирии"},
                        ]
                        if self.include_iran:
                            rows.append(
                                {
                                    "pageid": 503,
                                    "title": "Война США и Израиля с Ираном (2026)",
                                    "snippet": "Военный конфликт США и Израиля с Ираном в 2026 году",
                                }
                            )
                        return httpx.Response(200, json={"query": {"search": rows}})
                    if params.get("prop") == "extracts":
                        pages = {
                            "501": {
                                "pageid": 501,
                                "title": "Война во Вьетнаме",
                                "fullurl": "https://ru.wikipedia.org/wiki/Vietnam_War",
                                "extract": "Война во Вьетнаме — один из крупнейших военных конфликтов второй половины XX века.",
                            },
                            "502": {
                                "pageid": 502,
                                "title": "Гражданская война в Сирии",
                                "fullurl": "https://ru.wikipedia.org/wiki/Syrian_civil_war",
                                "extract": "Гражданская война в Сирии началась в 2011 году и включала периоды перемирия.",
                            },
                        }
                        if self.include_iran:
                            pages["503"] = {
                                "pageid": 503,
                                "title": "Война США и Израиля с Ираном (2026)",
                                "fullurl": "https://ru.wikipedia.org/wiki/US_Israel_Iran_war_2026",
                                "extract": "Война США и Израиля с Ираном началась в феврале 2026 года и сопровождалась боевыми действиями.",
                            }
                        return httpx.Response(200, json={"query": {"pages": pages}})
                if "bing.com/news/search" in url_str:
                    rss = (
                        "<rss><channel>"
                        "<item><title>Reuters: US-Iran conflict timeline 2026</title>"
                        "<link>https://www.reuters.com/world/middle-east/us-iran-2026</link>"
                        "<description>Report on February 2026 US-Iran strikes and diplomacy.</description></item>"
                        "</channel></rss>"
                    )
                    return httpx.Response(200, text=rss)
                if "reuters.com" in url_str:
                    return httpx.Response(
                        200,
                        text="<html><body><article><p>In February 2026, hostilities between the US and Iran escalated with intermittent ceasefires.</p></article></body></html>",
                    )
                return httpx.Response(404, text="")

        # 1. Keeps Iran 2026 and discards Vietnam / Syria
        matched_client = _MockWikiConflictClient(include_iran=True)
        res_with_iran = asyncio.run(
            _search_via_wikipedia(
                matched_client,
                "война США и Ирана 2026 ход боевых действий перемирие",
                max_results=2,
                raw_query="война США и Ирана 2026 ход боевых действий перемирие",
                langs_override=("ru",),
            )
        )
        self.assertEqual(len(res_with_iran), 1)
        self.assertEqual(res_with_iran[0]["title"], "Война США и Израиля с Ираном (2026) — Википедия")
        self.assertIn("феврале 2026", res_with_iran[0]["full_text"])
        self.assertTrue(matched_client.srsearches)
        for q in matched_client.srsearches:
            self.assertNotIn("перемирие", q.lower())
            self.assertNotIn("ход", q.lower())

        # 2. Returns [] when Wikipedia only suggests Vietnam/Syria, leaving slots for web sources
        unmatched_client = _MockWikiConflictClient(include_iran=False)
        res_without_iran = asyncio.run(
            _search_via_wikipedia(
                unmatched_client,
                "война США и Ирана 2026 ход боевых действий перемирие",
                max_results=2,
                raw_query="война США и Ирана 2026 ход боевых действий перемирие",
                langs_override=("ru",),
            )
        )
        self.assertEqual(res_without_iran, [])

        web_fallback_res = asyncio.run(
            perform_web_search(
                _MockWikiConflictClient(include_iran=False),
                "война США и Ирана 2026 ход боевых действий перемирие",
                search_mode="web",
                max_results=4,
            )
        )
        titles = [item["title"] for item in web_fallback_res["items"]]
        self.assertFalse(any("Вьетнам" in t or "Сири" in t for t in titles))
        self.assertTrue(any("Reuters" in t for t in titles))

    def test_wikipedia_strict_title_lead250_and_past_era_filtering(self) -> None:
        from backend.web_search import (
            _extract_wiki_required_entities,
            _is_wikipedia_article_relevant,
            _search_via_wikipedia,
            perform_web_search,
        )

        required_entities, target_years = _extract_wiki_required_entities("война США и Ирана 2026")
        padding = " ".join(["подробности истории событий и дипломатических оценок"] * 8)
        self.assertGreater(len(padding), 300)

        # 1. Vietnam with past years 1955-1975 in first sentence and late Iran/2026 mention (>250 chars)
        self.assertFalse(
            _is_wikipedia_article_relevant(
                "Война во Вьетнаме",
                f"Война во Вьетнаме (1955—1975) — один из крупнейших конфликтов XX века. {padding} Иран и 2026 год в примечаниях.",
                required_entities,
                target_years,
            )
        )
        # 2. Syria operation with past year 2014 in first sentence and late Iran/2026 mention (>250 chars)
        self.assertFalse(
            _is_wikipedia_article_relevant(
                "Военная операция США в Сирии",
                f"Военная операция США в Сирии началась в 2014 году. {padding} Иран упоминается в сводке 2026 года.",
                required_entities,
                target_years,
            )
        )
        # 3. Syria operation with NO past year and US+2026 in lead, but Iran only after char 250
        self.assertFalse(
            _is_wikipedia_article_relevant(
                "Военная операция США в Сирии",
                f"Военная операция США продолжалась до 2026 года на территории региона. {padding} Иран упомянут в конце раздела.",
                required_entities,
                target_years,
            )
        )
        # 4. Valid Iran 2026 article passes
        self.assertTrue(
            _is_wikipedia_article_relevant(
                "Война США и Израиля с Ираном (2026)",
                "Вооружённый конфликт США и Израиля с Ираном в 2026 году.",
                required_entities,
                target_years,
            )
        )

        class _StrictWikiLeadClient:
            async def post(self, url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": "война США и Ирана 2026\nUS Iran war 2026",
                        }
                    },
                )

            async def get(self, url, **kwargs):
                params = kwargs.get("params") or {}
                url_str = str(url)
                if "wikipedia.org/w/api.php" in url_str:
                    if params.get("list") == "search":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "search": [
                                        {"pageid": 601, "title": "Война во Вьетнаме", "snippet": "1955—1975"},
                                        {"pageid": 602, "title": "Военная операция США в Сирии", "snippet": "2014"},
                                    ]
                                }
                            },
                        )
                    if params.get("prop") == "extracts":
                        return httpx.Response(
                            200,
                            json={
                                "query": {
                                    "pages": {
                                        "601": {
                                            "pageid": 601,
                                            "title": "Война во Вьетнаме",
                                            "extract": f"Война во Вьетнаме (1955—1975) — война в Юго-Восточной Азии. {padding} Иран 2026.",
                                        },
                                        "602": {
                                            "pageid": 602,
                                            "title": "Военная операция США в Сирии",
                                            "extract": f"Военная операция США в Сирии началась в 2014 году. {padding} Иран 2026.",
                                        },
                                    }
                                }
                            },
                        )
                if "bing.com/news/search" in url_str:
                    rss = (
                        "<rss><channel>"
                        "<item><title>Reuters: US and Iran 2026 diplomatic update</title>"
                        "<link>https://www.reuters.com/world/middle-east/us-iran-2026-update</link>"
                        "<description>Direct primary report from Reuters covering February 2026 diplomatic developments.</description></item>"
                        "<item><title>BBC: US-Iran 2026 conflict analysis</title>"
                        "<link>https://www.bbc.com/news/world-middle-east-2026</link>"
                        "<description>Detailed BBC timeline and correspondent analysis for 2026 Middle East events.</description></item>"
                        "</channel></rss>"
                    )
                    return httpx.Response(200, text=rss)
                if "reuters.com" in url_str or "bbc.com" in url_str:
                    return httpx.Response(
                        200,
                        text="<html><body><main><article><p>" + ("Primary coverage of the US and Iran events in 2026 with verified chronology details and regional diplomatic context. " * 4) + "</p></article></main></body></html>",
                        headers={"content-type": "text/html"},
                    )
                if "html.duckduckgo.com" in url_str or "lite.duckduckgo.com" in url_str:
                    return httpx.Response(202, text="captcha")
                return httpx.Response(404, text="")

        strict_client = _StrictWikiLeadClient()
        wiki_res = asyncio.run(
            _search_via_wikipedia(
                strict_client,
                "война США и Ирана 2026",
                max_results=2,
                raw_query="война США и Ирана 2026",
                langs_override=("ru",),
            )
        )
        self.assertEqual(wiki_res, [])

        search_res = asyncio.run(
            perform_web_search(
                strict_client,
                "война США и Ирана 2026",
                search_mode="web",
                max_results=4,
            )
        )
        self.assertEqual(search_res["wiki_count"], 0)
        titles = [item["title"] for item in search_res["items"]]
        self.assertFalse(any("Вьетнам" in t or "Сири" in t for t in titles))
        self.assertTrue(any("Reuters" in t for t in titles))
        self.assertTrue(any("BBC" in t for t in titles))

    def test_docx_upload_paragraphs_markdown_table_truncation_and_error_handling(self) -> None:
        from config import DOCX_MIME_TYPE, MAX_DOCX_EXTRACTED_CHARS

        docx_bytes = _build_docx_bytes(
            ["Отчёт проекта Ilkor", "Итоги квартала"],
            tables=[[["Показатель", "Значение"], ["Рост", "42%"]]],
        )

        # Проверка усечения большого .docx (~4500 символов)
        long_para = "Анализ данных Ilkor AI. " * 260
        large_docx = _build_docx_bytes([long_para])
        large_res = extract_file_text("large_report.docx", large_docx)
        self.assertTrue(large_res["truncated"])
        self.assertLess(len(large_res["extracted_text"]), MAX_DOCX_EXTRACTED_CHARS + 200)
        self.assertIn(f"первые {MAX_DOCX_EXTRACTED_CHARS} символов", large_res["extracted_text"])

        with TestClient(app) as client:
            user = self._register(client, "docx_user")
            headers = self._auth_headers(user["token"])

            # 1. Загрузка валидного .docx с абзацами и таблицей
            upload_res = client.post(
                "/api/files/extract",
                files={"file": ("report.docx", docx_bytes, DOCX_MIME_TYPE)},
                headers=headers,
            )
            self.assertEqual(upload_res.status_code, 200)
            payload = upload_res.json()
            self.assertEqual(payload["extension"], ".docx")
            self.assertEqual(payload["mime_type"], DOCX_MIME_TYPE)
            extracted = payload["extracted_text"]
            self.assertIn("Отчёт проекта Ilkor", extracted)
            self.assertIn("Итоги квартала", extracted)
            self.assertLess(extracted.index("Отчёт проекта Ilkor"), extracted.index("Итоги квартала"))
            self.assertIn("| Показатель | Значение |", extracted)
            self.assertIn("| --- | --- |", extracted)
            self.assertIn("| Рост | 42% |", extracted)

            # 2. Передача извлечённого .docx в /api/chat
            chat = client.post("/api/chats", json={}, headers=headers).json()
            fake_client = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Таблица изучена."])
            app.state.http_client = fake_client
            chat_res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Проанализируй документ",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "attachments": [payload],
                },
                headers=headers,
            )
            self.assertEqual(chat_res.status_code, 200)
            sent_msg = fake_client.recorded_streams[0][1]["messages"][-1]["content"]
            self.assertIn("[Прикреплённый файл: report.docx]", sent_msg)
            self.assertIn("| Показатель | Значение |", sent_msg)

            # 3. Повреждённый, зашифрованный (OLE2) и пустой .docx -> 400 без 500-й ошибки
            corrupt_res = client.post(
                "/api/files/extract",
                files={"file": ("broken.docx", b"not a zip docx archive", DOCX_MIME_TYPE)},
                headers=headers,
            )
            self.assertEqual(corrupt_res.status_code, 400)

            encrypted_bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + (b"\x00" * 64)
            encrypted_res = client.post(
                "/api/files/extract",
                files={"file": ("locked.docx", encrypted_bytes, DOCX_MIME_TYPE)},
                headers=headers,
            )
            self.assertEqual(encrypted_res.status_code, 400)

            empty_docx = _build_docx_bytes([])
            empty_res = client.post(
                "/api/files/extract",
                files={"file": ("empty.docx", empty_docx, DOCX_MIME_TYPE)},
                headers=headers,
            )
            self.assertEqual(empty_res.status_code, 400)

    def test_auth_error_codes_and_i18n_localization_coverage(self) -> None:
        with TestClient(app) as client:
            # 1. Регистрация: пустые поля, некорректный логин, короткий пароль, несовпадение паролей, дубликат
            empty_reg = client.post("/api/auth/register", json={"username": "", "password": ""})
            self.assertEqual(empty_reg.status_code, 400)
            self.assertEqual(empty_reg.json().get("error_code"), "missing_fields")
            self.assertTrue(empty_reg.json().get("error"))
            self.assertEqual(empty_reg.json().get("detail"), empty_reg.json().get("error"))

            bad_user_reg = client.post("/api/auth/register", json={"username": "a!", "password": "pass1234"})
            self.assertEqual(bad_user_reg.status_code, 400)
            self.assertEqual(bad_user_reg.json().get("error_code"), "invalid_username")
            self.assertTrue(bad_user_reg.json().get("error"))

            short_pw_reg = client.post("/api/auth/register", json={"username": "valid_user", "password": "123"})
            self.assertEqual(short_pw_reg.status_code, 400)
            self.assertEqual(short_pw_reg.json().get("error_code"), "password_too_short")
            self.assertTrue(short_pw_reg.json().get("error"))

            mismatch_reg = client.post(
                "/api/auth/register",
                json={"username": "valid_user", "password": "pass1234", "confirm_password": "other123"},
            )
            self.assertEqual(mismatch_reg.status_code, 400)
            self.assertEqual(mismatch_reg.json().get("error_code"), "passwords_mismatch")
            self.assertTrue(mismatch_reg.json().get("error"))

            first_user = self._register(client, "admin_one")
            admin_h = self._auth_headers(first_user["token"])
            second_user = self._register(client, "user_two")
            user_h = self._auth_headers(second_user["token"])

            client.cookies.clear()
            dup_reg = client.post(
                "/api/auth/register",
                json={"username": "user_two", "password": "pass1234"},
            )
            self.assertEqual(dup_reg.status_code, 409)
            self.assertEqual(dup_reg.json().get("error_code"), "username_taken")
            self.assertTrue(dup_reg.json().get("error"))

            # 2. Вход: пустые поля, несуществующий логин, неверный пароль, заблокированный аккаунт
            empty_login = client.post("/api/auth/login", json={"username": " ", "password": ""})
            self.assertEqual(empty_login.status_code, 400)
            self.assertEqual(empty_login.json().get("error_code"), "missing_fields")
            self.assertTrue(empty_login.json().get("error"))

            unknown_login = client.post(
                "/api/auth/login",
                json={"username": "no_such_user", "password": "pass1234"},
            )
            self.assertEqual(unknown_login.status_code, 401)
            self.assertEqual(unknown_login.json().get("error_code"), "invalid_credentials")
            self.assertTrue(unknown_login.json().get("error"))

            wrong_pw_login = client.post(
                "/api/auth/login",
                json={"username": "user_two", "password": "wrong_password"},
            )
            self.assertEqual(wrong_pw_login.status_code, 401)
            self.assertEqual(wrong_pw_login.json().get("error_code"), "invalid_credentials")

            blk_res = client.patch(
                f"/api/admin/users/{second_user['user']['id']}",
                json={"is_blocked": True},
                headers=admin_h,
            )
            self.assertEqual(blk_res.status_code, 200)

            blocked_login = client.post(
                "/api/auth/login",
                json={"username": "user_two", "password": "pass1234"},
            )
            self.assertEqual(blocked_login.status_code, 403)
            self.assertEqual(blocked_login.json().get("error_code"), "account_blocked")
            self.assertTrue(blocked_login.json().get("error"))

            # 3. Зависимости сессии и роли администратора
            client.cookies.clear()
            unauth_me = client.get("/api/auth/me")
            self.assertEqual(unauth_me.status_code, 401)
            self.assertEqual(unauth_me.json().get("error_code"), "session_required")

            blocked_me = client.get("/api/auth/me", headers=user_h)
            self.assertEqual(blocked_me.status_code, 403)
            self.assertEqual(blocked_me.json().get("error_code"), "account_blocked")

            client.patch(
                f"/api/admin/users/{second_user['user']['id']}",
                json={"is_blocked": False},
                headers=admin_h,
            )
            non_admin = client.get("/api/admin/overview", headers=user_h)
            self.assertEqual(non_admin.status_code, 403)
            self.assertEqual(non_admin.json().get("error_code"), "admin_required")

        # 4. Проверка наличия всех auth.errors.* в en/ru/ka
        i18n_path = Path(__file__).resolve().parent.parent / "static" / "js" / "i18n.js"
        i18n_text = i18n_path.read_text(encoding="utf-8")
        expected_codes = (
            "missing_fields",
            "invalid_credentials",
            "username_taken",
            "invalid_username",
            "password_too_short",
            "passwords_mismatch",
            "account_blocked",
            "session_required",
            "admin_required",
            "rate_limited",
            "server_error",
            "unknown",
        )
        for code in expected_codes:
            self.assertEqual(i18n_text.count(f'"auth.errors.{code}"'), 3, f"Missing lang entries for {code}")

    def test_export_docx_endpoint_valid_empty_and_unauthorized(self) -> None:
        from config import DOCX_MIME_TYPE

        with TestClient(app) as client:
            unauth = client.post(
                "/api/export/docx",
                json={
                    "title": "Unauth Chat",
                    "messages": [{"role": "user", "content": "Hello"}],
                },
            )
            self.assertEqual(unauth.status_code, 401)
            self.assertEqual(unauth.json().get("error_code"), "session_required")

            reg = self._register(client, "docx_exporter")
            headers = self._auth_headers(reg["token"])

            empty_res = client.post(
                "/api/export/docx",
                json={"title": "Empty", "messages": []},
                headers=headers,
            )
            self.assertEqual(empty_res.status_code, 400)
            self.assertEqual(empty_res.json().get("error_code"), "export_empty")

            whitespace_res = client.post(
                "/api/export/docx",
                json={
                    "title": "Whitespace",
                    "messages": [{"role": "assistant", "content": "<think>secret</think>   \n"}],
                },
                headers=headers,
            )
            self.assertEqual(whitespace_res.status_code, 400)
            self.assertEqual(whitespace_res.json().get("error_code"), "export_empty")

            valid_res = client.post(
                "/api/export/docx",
                json={
                    "title": "Архитектура API / Test",
                    "lang": "ru",
                    "messages": [
                        {
                            "role": "user",
                            "content": "Покажи пример эндпоинта",
                            "attachments": ["spec.docx"],
                        },
                        {
                            "role": "assistant",
                            "model": "Ilkor AI 1.5 Flash",
                            "content": (
                                "<think>internal hidden reasoning</think>"
                                "# Главный заголовок\n\n"
                                "## Подраздел\n\n"
                                "Обычный абзац с **жирным текстом** и `inline_fn()`.\n\n"
                                "- Первый пункт списка\n"
                                "- Второй пункт списка\n\n"
                                "1. Первый шаг\n"
                                "2. Второй шаг\n\n"
                                "```python\n"
                                "def greet():\n"
                                "    return 'hello docx'\n"
                                "```\n"
                            ),
                        },
                    ],
                },
                headers=headers,
            )
            self.assertEqual(valid_res.status_code, 200, valid_res.text)
            self.assertIn(DOCX_MIME_TYPE, valid_res.headers.get("content-type", ""))
            content_disp = valid_res.headers.get("content-disposition", "")
            self.assertIn(".docx", content_disp)
            self.assertIn("filename=", content_disp)
            self.assertIn("filename*=UTF-8''", content_disp)

            parsed = docx.Document(io.BytesIO(valid_res.content))
            top_texts = [p.text for p in parsed.paragraphs if p.text.strip()]
            table_texts = [
                p.text
                for t in parsed.tables
                for row in t.rows
                for cell in row.cells
                for p in cell.paragraphs
                if p.text.strip()
            ]
            combined_text = "\n".join(top_texts + table_texts)

            self.assertIn("Архитектура API / Test", combined_text)
            self.assertIn("Пользователь", combined_text)
            self.assertIn("Ассистент (Ilkor AI 1.5 Flash)", combined_text)
            self.assertIn("spec.docx", combined_text)
            self.assertIn("Главный заголовок", combined_text)
            self.assertIn("Подраздел", combined_text)
            self.assertIn("Первый пункт списка", combined_text)
            self.assertIn("Первый шаг", combined_text)
            self.assertIn("def greet():", combined_text)
            self.assertNotIn("internal hidden reasoning", combined_text)

            has_bold_run = any(
                run.bold and "жирным текстом" in run.text
                for p in parsed.paragraphs
                for run in p.runs
            )
            has_inline_code_font = any(
                run.font.name == "Consolas" and "inline_fn()" in run.text
                for p in parsed.paragraphs
                for run in p.runs
            )
            has_block_code_font = any(
                run.font.name == "Consolas" and "def greet():" in run.text
                for t in parsed.tables
                for row in t.rows
                for cell in row.cells
                for p in cell.paragraphs
                for run in p.runs
            )
            self.assertTrue(has_bold_run)
            self.assertTrue(has_inline_code_font)
            self.assertTrue(has_block_code_font)

    def test_folders_crud_move_chat_delete_preserves_chats_and_injects_system_prompt(self) -> None:
        # Проверяем безопасную миграцию старой таблицы chats без folder_id
        legacy_conn = sqlite3.connect(str(self._db_path))
        legacy_conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                username_lower TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                plan TEXT NOT NULL DEFAULT 'free',
                daily_count INTEGER NOT NULL DEFAULT 0,
                quota_reset_at TEXT,
                created_at TEXT NOT NULL,
                plan_updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS chats (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                title TEXT NOT NULL DEFAULT 'Новый чат',
                is_pinned INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        legacy_conn.close()

        with TestClient(app) as client:
            unauth_folders = client.get("/api/folders")
            self.assertEqual(unauth_folders.status_code, 401)

            conn_check = sqlite3.connect(str(self._db_path))
            chat_cols = {row[1] for row in conn_check.execute("PRAGMA table_info(chats);").fetchall()}
            folder_tables = {
                row[0]
                for row in conn_check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
            conn_check.close()
            self.assertIn("folder_id", chat_cols)
            self.assertIn("chat_folders", folder_tables)

            owner = self._register(client, "folder_owner")
            stranger = self._register(client, "folder_stranger")
            owner_h = self._auth_headers(owner["token"])
            stranger_h = self._auth_headers(stranger["token"])

            # Валидация пустого имени папки
            bad_folder = client.post(
                "/api/folders",
                json={"name": "   ", "color": "sky", "system_prompt": "test"},
                headers=owner_h,
            )
            self.assertEqual(bad_folder.status_code, 400)

            # Создание папки с цветом и системной инструкцией
            create_f = client.post(
                "/api/folders",
                json={
                    "name": "Backend Work",
                    "color": "sky",
                    "system_prompt": "Отвечай строго как Senior Python инженер с аннотациями типов.",
                },
                headers=owner_h,
            )
            self.assertEqual(create_f.status_code, 201, create_f.text)
            folder = create_f.json()
            folder_id = folder["id"]
            self.assertEqual(folder["name"], "Backend Work")
            self.assertEqual(folder["color"], "sky")
            self.assertIn("Senior Python инженер", folder["system_prompt"])

            # Изоляция папок между пользователями
            self.assertEqual(client.get("/api/folders", headers=stranger_h).json()["folders"], [])
            self.assertEqual(
                client.patch(
                    f"/api/folders/{folder_id}",
                    json={"name": "Hack"},
                    headers=stranger_h,
                ).status_code,
                404,
            )
            self.assertEqual(
                client.delete(f"/api/folders/{folder_id}", headers=stranger_h).status_code,
                404,
            )

            # Редактирование папки владельцем
            upd_f = client.patch(
                f"/api/folders/{folder_id}",
                json={
                    "name": "Backend Core",
                    "color": "emerald",
                    "system_prompt": "Пиши лаконичный код на FastAPI и всегда указывай edge-cases.",
                },
                headers=owner_h,
            )
            self.assertEqual(upd_f.status_code, 200)
            self.assertEqual(upd_f.json()["name"], "Backend Core")
            self.assertEqual(upd_f.json()["color"], "emerald")

            # Создание чата сразу внутри папки + защита чужой папки
            bad_chat_folder = client.post(
                "/api/chats",
                json={"title": "Чужая папка", "folder_id": folder_id},
                headers=stranger_h,
            )
            self.assertEqual(bad_chat_folder.status_code, 404)

            in_folder_chat = client.post(
                "/api/chats",
                json={"title": "API Router Spec", "folder_id": folder_id},
                headers=owner_h,
            )
            self.assertEqual(in_folder_chat.status_code, 201)
            in_folder_id = in_folder_chat.json()["id"]
            self.assertEqual(in_folder_chat.json()["folder_id"], folder_id)

            plain_chat = client.post(
                "/api/chats",
                json={"title": "General Chat"},
                headers=owner_h,
            ).json()
            self.assertIsNone(plain_chat["folder_id"])

            # Перемещение существующего чата в папку и обратно через PATCH /api/chats/{chat_id}
            moved_in = client.patch(
                f"/api/chats/{plain_chat['id']}",
                json={"folder_id": folder_id},
                headers=owner_h,
            )
            self.assertEqual(moved_in.status_code, 200)
            self.assertEqual(moved_in.json()["folder_id"], folder_id)
            self.assertEqual(moved_in.json()["title"], "General Chat")

            moved_out = client.patch(
                f"/api/chats/{plain_chat['id']}",
                json={"folder_id": None},
                headers=owner_h,
            )
            self.assertEqual(moved_out.status_code, 200)
            self.assertIsNone(moved_out.json()["folder_id"])

            chats_list = client.get("/api/chats", headers=owner_h).json()["chats"]
            by_id = {c["id"]: c for c in chats_list}
            self.assertEqual(by_id[in_folder_id]["folder_id"], folder_id)
            self.assertIsNone(by_id[plain_chat["id"]]["folder_id"])

            # Инъекция system_prompt папки в запрос к LLM только для чата в папке
            fake_in_folder = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Готово."])
            app.state.http_client = fake_in_folder
            res_folder_chat = client.post(
                "/api/chat",
                json={
                    "chat_id": in_folder_id,
                    "message": "Спроектируй эндпоинт",
                    "mode": "manual",
                    "model": "ilkor-flash",
                },
                headers=owner_h,
            )
            self.assertEqual(res_folder_chat.status_code, 200)
            folder_sys_prompt = fake_in_folder.recorded_streams[0][1]["messages"][0]["content"]
            self.assertIn("Backend Core", folder_sys_prompt)
            self.assertIn("Пиши лаконичный код на FastAPI и всегда указывай edge-cases.", folder_sys_prompt)

            fake_plain = _FakeOllamaHttpClient(router_reply="CHAT", stream_tokens=["Ок."])
            app.state.http_client = fake_plain
            res_plain_chat = client.post(
                "/api/chat",
                json={
                    "chat_id": plain_chat["id"],
                    "message": "Привет",
                    "mode": "manual",
                    "model": "ilkor-flash",
                },
                headers=owner_h,
            )
            self.assertEqual(res_plain_chat.status_code, 200)
            plain_sys_prompt = fake_plain.recorded_streams[0][1]["messages"][0]["content"]
            self.assertNotIn("Пиши лаконичный код на FastAPI", plain_sys_prompt)

            # Удаление папки сохраняет чаты в общем списке с folder_id = None
            del_f = client.delete(f"/api/folders/{folder_id}", headers=owner_h)
            self.assertEqual(del_f.status_code, 200)
            self.assertTrue(del_f.json()["deleted"])

            self.assertEqual(client.get("/api/folders", headers=owner_h).json()["folders"], [])
            kept_chat_res = client.get(f"/api/chats/{in_folder_id}", headers=owner_h)
            self.assertEqual(kept_chat_res.status_code, 200)
            self.assertIsNone(kept_chat_res.json()["folder_id"])
            chats_after = {c["id"]: c for c in client.get("/api/chats", headers=owner_h).json()["chats"]}
            self.assertIn(in_folder_id, chats_after)
            self.assertIsNone(chats_after[in_folder_id]["folder_id"])

    def test_pyodide_worker_static_asset_csp_and_runner_i18n(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        worker_path = repo_root / "static" / "js" / "pyodide-worker.js"
        app_js_path = repo_root / "static" / "js" / "app.js"
        i18n_path = repo_root / "static" / "js" / "i18n.js"
        self.assertTrue(worker_path.is_file(), "Отсутствует static/js/pyodide-worker.js")

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Для проверки JS требуется установленный Node.js")
        for js_file in (worker_path, app_js_path, i18n_path):
            check = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(check.returncode, 0, f"node --check failed for {js_file}: {check.stderr}")

        with TestClient(app) as client:
            index_res = client.get("/")
            self.assertEqual(index_res.status_code, 200)
            csp = index_res.headers.get("content-security-policy", "")
            self.assertIn("worker-src 'self' blob:", csp)
            self.assertIn("'wasm-unsafe-eval'", csp)
            self.assertIn("https://cdn.jsdelivr.net", csp)

            worker_res = client.get("/static/js/pyodide-worker.js")
            self.assertEqual(worker_res.status_code, 200)
            self.assertIn("javascript", worker_res.headers.get("content-type", ""))
            for token in (
                "loadPyodide",
                "cdn.jsdelivr.net/pyodide",
                "sys.stdout",
                "sys.stderr",
                "builtins.input",
            ):
                self.assertIn(token, worker_res.text)
            self.assertIsNone(
                re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", worker_res.text),
                "Найдены эмодзи в pyodide-worker.js",
            )

        app_text = _read_app_js_bundle(repo_root)
        for token in ("/static/js/pyodide-worker.js", "code-run-btn", "code-output-panel"):
            self.assertIn(token, app_text)

        i18n_text = i18n_path.read_text(encoding="utf-8")
        for key in (
            "run",
            "run_title",
            "stop",
            "stop_title",
            "loading",
            "running",
            "output_title",
            "clear",
            "no_output",
            "duration",
            "error_status",
            "stopped",
            "worker_unsupported",
            "worker_error",
        ):
            self.assertEqual(
                i18n_text.count(f'"code_runner.{key}"'),
                3,
                f"Ожидались переводы на 3 языках для code_runner.{key}",
            )

    def test_think_mode_repeat_penalty_num_predict_and_interrupted_stream(self) -> None:
        from config import (
            FLASH_TEMPERATURE,
            OLLAMA_NUM_CTX,
            OLLAMA_THINK_NUM_PREDICT,
            OLLAMA_THINK_REPEAT_PENALTY,
        )

        class _CustomStreamOllamaClient(_FakeOllamaHttpClient):
            def __init__(self, lines: list[str]) -> None:
                super().__init__(router_reply="FLASH")
                self._custom_lines = lines

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                yield _FakeStreamResponse(200, lines=self._custom_lines)

        with TestClient(app) as client:
            user = self._register(client, "think_limit_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Think limits"}, headers=headers).json()["id"]

            # 1. think=True -> передаются repeat_penalty=1.12 и num_predict=3072
            think_on_client = _FakeOllamaHttpClient(stream_tokens=["Ответ с размышлением."])
            app.state.http_client = think_on_client
            res_on = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Реши сложную логическую задачу",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": True,
                },
                headers=headers,
            )
            self.assertEqual(res_on.status_code, 200)
            on_payload = think_on_client.recorded_streams[-1][1]
            self.assertIs(on_payload.get("think"), True)
            self.assertEqual(
                on_payload.get("options"),
                {
                    "num_ctx": OLLAMA_NUM_CTX,
                    "temperature": FLASH_TEMPERATURE,
                    "repeat_penalty": OLLAMA_THINK_REPEAT_PENALTY,
                    "num_predict": OLLAMA_THINK_NUM_PREDICT,
                },
            )
            self.assertEqual(OLLAMA_THINK_REPEAT_PENALTY, 1.12)
            self.assertEqual(OLLAMA_THINK_NUM_PREDICT, 4096)

            # 2. think=False -> обычные параметры сохранены без repeat_penalty/num_predict
            think_off_client = _FakeOllamaHttpClient(stream_tokens=["Обычный ответ."])
            app.state.http_client = think_off_client
            res_off = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Обычный короткий вопрос",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": False,
                },
                headers=headers,
            )
            self.assertEqual(res_off.status_code, 200)
            off_payload = think_off_client.recorded_streams[-1][1]
            self.assertIs(off_payload.get("think"), False)
            self.assertEqual(
                off_payload.get("options"),
                {"num_ctx": OLLAMA_NUM_CTX, "temperature": FLASH_TEMPERATURE},
            )

            # 3. Завершение потока по лимиту токенов (done_reason="length") внутри незакрытого <think>
            limit_client = _CustomStreamOllamaClient(
                [
                    '{"message":{"role":"assistant","content":"<think>Шаг 1: проверяю гипотезу"},"done":false}',
                    '{"message":{"role":"assistant","content":", шаг 2: продолжаю анализ"},"done":false}',
                    '{"message":{"role":"assistant","content":"..."},"done":true,"done_reason":"length","eval_count":3072,"total_duration":500000000}',
                ]
            )
            app.state.http_client = limit_client
            res_limit = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Докажи теорему глубоко",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": True,
                },
                headers=headers,
            )
            self.assertEqual(res_limit.status_code, 200)
            limit_events = parse_sse_events(res_limit.text)
            limit_thinking = "".join(
                d.get("content", "") for ev, d in limit_events if ev == "thinking"
            )
            limit_tokens = "".join(
                d.get("content", "") for ev, d in limit_events if ev == "token"
            )
            limit_done = [d for ev, d in limit_events if ev == "done"]
            self.assertEqual(len(limit_done), 1)
            self.assertEqual(limit_thinking, "Шаг 1: проверяю гипотезу, шаг 2: продолжаю анализ...")
            self.assertEqual(limit_tokens, "")
            self.assertEqual(limit_done[0].get("done_reason"), "length")
            self.assertIs(limit_done[0].get("thinking_interrupted"), True)
            self.assertIs(limit_done[0].get("has_thinking"), True)

            chat_after_limit = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            self.assertEqual(
                chat_after_limit["messages"][-1]["content"],
                "<think>\nШаг 1: проверяю гипотезу, шаг 2: продолжаю анализ...\n</think>",
            )

            # 4. Внезапный обрыв потока (EOF без done:true) внутри незакрытого <think>
            eof_client = _CustomStreamOllamaClient(
                [
                    '{"message":{"role":"assistant","content":"<think>Неполная мысль в потоке"},"done":false}',
                    '{"message":{"role":"assistant","content":" без закрывающего тега"},"done":false}',
                ]
            )
            app.state.http_client = eof_client
            res_eof = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": "Запрос с обрывом соединения",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": True,
                },
                headers=headers,
            )
            self.assertEqual(res_eof.status_code, 200)
            eof_events = parse_sse_events(res_eof.text)
            eof_thinking = "".join(
                d.get("content", "") for ev, d in eof_events if ev == "thinking"
            )
            eof_done = [d for ev, d in eof_events if ev == "done"]
            self.assertEqual(len(eof_done), 1)
            self.assertEqual(eof_thinking, "Неполная мысль в потоке без закрывающего тега")
            self.assertEqual(eof_done[0].get("done_reason"), "interrupted")
            self.assertIs(eof_done[0].get("thinking_interrupted"), True)

            chat_after_eof = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            self.assertEqual(
                chat_after_eof["messages"][-1]["content"],
                "<think>\nНеполная мысль в потоке без закрывающего тега\n</think>",
            )

        # 5. Симметричные i18n-ключи прерванного размышления на en, ru, ka + контракты app.js
        repo_root = Path(__file__).resolve().parent.parent
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        app_text = _read_app_js_bundle(repo_root)
        for key in ("think.interrupted_limit", "think.interrupted_stream"):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ожидались переводы на 3 языках для {key}",
            )
            self.assertIn(key, app_text)
        self.assertIn("thinkingInterrupted", app_text)

    def test_flash_lite_think_lock_and_pyodide_matplotlib_support(self) -> None:
        from backend.ollama_client import stream_chat_completion
        from config import OLLAMA_NUM_CTX

        with TestClient(app) as client:
            user = self._register(client, "lite_lock_user")
            headers = self._auth_headers(user["token"])

            # 1. /api/models отключает supports_thinking для Flash-Lite и оставляет для Flash и Pro
            models_res = client.get("/api/models", headers=headers)
            self.assertEqual(models_res.status_code, 200)
            by_id = {m["id"]: m for m in models_res.json()["models"]}
            self.assertIs(by_id["ilkor-1.5-flash-lite"]["supports_thinking"], False)
            self.assertIs(by_id["ilkor-flash-lite"]["supports_thinking"], False)
            self.assertIs(by_id["ilkor-flash"]["supports_thinking"], True)
            self.assertIs(by_id["ilkor-pro"]["supports_thinking"], True)

            # 2. POST /api/chat с ilkor-1.5-flash-lite + enable_thinking=True принудительно передаёт think=False
            lite_client = _FakeOllamaHttpClient(stream_tokens=["Быстрый ответ без think."])
            app.state.http_client = lite_client
            res_lite = client.post(
                "/api/chat",
                json={
                    "message": "Короткий вопрос для лёгкой модели",
                    "mode": "manual",
                    "model": "ilkor-1.5-flash-lite",
                    "enable_thinking": True,
                    "incognito": True,
                },
                headers=headers,
            )
            self.assertEqual(res_lite.status_code, 200)
            lite_payload = lite_client.recorded_streams[-1][1]
            self.assertEqual(lite_payload.get("model"), "ilkor-ai-1.5-flash-lite")
            self.assertIs(lite_payload.get("think"), False)
            self.assertEqual(lite_payload.get("options"), {"num_ctx": OLLAMA_NUM_CTX})

            # 3. Прямой вызов stream_chat_completion(..., model="ilkor-1.5-flash-lite", think=True) страхуется на уровне клиента
            direct_client = _FakeOllamaHttpClient(stream_tokens=["ОК"])

            async def _collect_direct():
                items = []
                async for item in stream_chat_completion(
                    direct_client,
                    "ilkor-1.5-flash-lite",
                    [{"role": "user", "content": "Привет"}],
                    think=True,
                ):
                    items.append(item)
                return items

            direct_chunks = asyncio.run(_collect_direct())
            self.assertTrue(any(c.get("type") == "done" for c in direct_chunks))
            direct_payload = direct_client.recorded_streams[-1][1]
            self.assertIs(direct_payload.get("think"), False)
            self.assertEqual(direct_payload.get("options"), {"num_ctx": OLLAMA_NUM_CTX})

            # 4. Возврат на ilkor-flash с enable_thinking=True сохраняет think=True
            flash_client = _FakeOllamaHttpClient(stream_tokens=["Ответ с размышлением."])
            app.state.http_client = flash_client
            res_flash = client.post(
                "/api/chat",
                json={
                    "message": "Сложный вопрос для Flash",
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "enable_thinking": True,
                    "incognito": True,
                },
                headers=headers,
            )
            self.assertEqual(res_flash.status_code, 200)
            self.assertIs(flash_client.recorded_streams[-1][1].get("think"), True)

        # 5. Контракты фронтенда: Pyodide matplotlib + действия графиков + блокировка Flash-Lite + node --check
        repo_root = Path(__file__).resolve().parent.parent
        worker_path = repo_root / "static" / "js" / "pyodide-worker.js"
        app_path = repo_root / "static" / "js" / "app.js"
        i18n_path = repo_root / "static" / "js" / "i18n.js"

        worker_text = worker_path.read_text(encoding="utf-8")
        app_text = _read_app_js_bundle(repo_root)
        i18n_text = i18n_path.read_text(encoding="utf-8")

        for token in (
            'loadPackage("matplotlib")',
            "matplotlib.use('Agg'",
            "plt_mod.show",
            "dpi=150",
            "bbox_inches='tight'",
            "plt_mod.get_fignums()",
            "plt_mod.close('all')",
            "data:image/png;base64,",
            "'images': captured_images",
        ):
            self.assertIn(token, worker_text)

        for token in (
            "is-disabled",
            "think.flash_lite_disabled",
            "code-output-chart-card",
            "chart.png",
            "ilkor_chart_draft_code",
            "/charts",
        ):
            self.assertIn(token, app_text)

        for key in (
            "think.flash_lite_disabled",
            "model.hint_flash_lite_fast",
            "code_runner.loading_matplotlib",
            "code_runner.chart_download",
            "code_runner.chart_download_title",
            "code_runner.chart_open_editor",
            "code_runner.chart_open_editor_title",
            "code_runner.chart_alt",
        ):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ожидались переводы на 3 языках для {key}",
            )

        self.assertIn("model.hint_flash_lite_fast", app_text)
        for line in i18n_text.splitlines():
            if '"model.hint_flash_lite_fast"' in line or '"model.hint_flash_lite_15"' in line:
                lower_line = line.lower()
                self.assertNotIn("think", lower_line)
                self.assertNotIn("думать", lower_line)
                self.assertNotIn("ფიქრის", lower_line)

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Для проверки JS требуется установленный Node.js")
        for js_file in (worker_path, app_path, i18n_path):
            check = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(check.returncode, 0, f"node --check failed for {js_file}: {check.stderr}")

    def test_charts_studio_route_svg_worker_and_i18n(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        charts_html_path = repo_root / "static" / "charts.html"
        charts_css_path = repo_root / "static" / "css" / "charts.css"
        charts_js_path = repo_root / "static" / "js" / "charts.js"
        worker_path = repo_root / "static" / "js" / "pyodide-worker.js"
        i18n_path = repo_root / "static" / "js" / "i18n.js"
        index_html_path = repo_root / "static" / "index.html"

        charts_module_paths = tuple(
            repo_root / "static" / "js" / name for name in _CHARTS_JS_MODULE_NAMES
        )
        for asset in (charts_html_path, charts_css_path, *charts_module_paths):
            self.assertTrue(asset.is_file(), f"Отсутствует файл {asset}")

        with TestClient(app) as client:
            res = client.get("/charts")
            self.assertEqual(res.status_code, 200)
            self.assertIn("text/html", res.headers.get("content-type", ""))
            csp = res.headers.get("content-security-policy", "")
            self.assertIn("worker-src 'self' blob:", csp)
            self.assertIn("'wasm-unsafe-eval'", csp)
            self.assertIn("/static/css/charts.css?v=", res.text)
            for mod_name in _CHARTS_JS_MODULE_NAMES:
                self.assertIn(f"/static/js/{mod_name}?v=", res.text)
            self.assertIn("/static/js/i18n.js?v=", res.text)
            self.assertNotIn("qwen", res.text.lower())
            self.assertNotIn("alibaba", res.text.lower())

        index_text = index_html_path.read_text(encoding="utf-8")
        self.assertIn('id="charts-studio-link"', index_text)
        self.assertIn('href="/charts"', index_text)
        self.assertIn('class="sidebar-tool-item"', index_text)
        self.assertIn('class="sidebar-tool-item tool-stub-btn"', index_text)

        worker_text = worker_path.read_text(encoding="utf-8")
        for token in (
            "include_svg",
            "format='svg'",
            "io.StringIO()",
            "'svgs': captured_svgs",
            "dpi",
            'loadPackage(["matplotlib", "numpy"])',
            'loadPackage("numpy")',
            "codeNeedsNumpy",
        ):
            self.assertIn(token, worker_text)

        charts_js_text = _read_charts_js_bundle(repo_root)
        for token in (
            "ilkor_chart_draft_code",
            "/api/chat",
            "include_svg",
            "dpi: 300",
            "isCustomCodeMode",
            "trySyncTableFromPythonCode",
            "handleCsvFileSelected",
            "handleTransposeTable",
            "ctrlKey",
            "response.status === 429",
            '"line"',
            '"bar"',
            '"barh"',
            '"area"',
            '"stacked_bar"',
            '"pie"',
            '"donut"',
            '"scatter"',
            '"hist"',
            '"radar"',
            '"boxplot"',
            '"heatmap"',
            '"16:9"',
            '"4:3"',
            '"1:1"',
            "ocean",
            "neon",
            "pastel",
            "autumn",
            "devices",
            "activity",
            "expenses",
            "traffic",
            "seriesColors",
            "canvasBgMode",
            "gridColor",
            "fillAlpha",
        ):
            self.assertIn(token, charts_js_text)

        charts_css_text = charts_css_path.read_text(encoding="utf-8")
        self.assertIn("max-width: none", charts_css_text)
        self.assertIn("minmax(380px, 460px) 1fr", charts_css_text)
        self.assertIsNone(
            re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", charts_css_text),
            "В static/css/charts.css найдены жёстко заданные HEX/RGB-цвета вместо CSS-переменных",
        )

        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for path in (charts_html_path, charts_css_path, *charts_module_paths, worker_path):
            raw = path.read_text(encoding="utf-8")
            self.assertIsNone(emoji_re.search(raw), f"Найдены эмодзи в {path.name}")
            self.assertNotIn("qwen", raw.lower(), f"Найдено запрещённое слово в {path.name}")
            self.assertNotIn("alibaba", raw.lower(), f"Найдено запрещённое слово в {path.name}")

        # Убранные селекторы темы/языка в шапке charts.html + новые палитры, шаблоны и контролы цветов
        charts_html_text = charts_html_path.read_text(encoding="utf-8")
        self.assertNotIn("charts-theme-select", charts_html_text)
        self.assertNotIn("charts-lang-btn", charts_html_text)
        self.assertIn("btn-transpose-table", charts_html_text)
        self.assertIn("btn-import-csv", charts_html_text)
        for token in (
            "charts-series-colors-list",
            "charts-canvas-bg-mode",
            "chart-canvas-bg-color",
            "chart-grid-color",
            "chart-alpha-range",
            'data-palette="ocean"',
            'data-palette="neon"',
            'data-palette="pastel"',
            'data-palette="autumn"',
            'data-template="devices"',
            'data-template="activity"',
            'data-template="expenses"',
            'data-template="traffic"',
        ):
            self.assertIn(token, charts_html_text)

        i18n_keys_used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', charts_html_text))
        i18n_text = i18n_path.read_text(encoding="utf-8")
        self.assertEqual(i18n_text.count('"sidebar.tools_soon": "Tools"'), 1)
        self.assertEqual(i18n_text.count('"sidebar.tools_soon": "Инструменты"'), 1)
        self.assertEqual(i18n_text.count('"sidebar.tools_soon": "ინსტრუმენტები"'), 1)
        for key in sorted(i18n_keys_used):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ключ {key} из charts.html должен быть переведён на en, ru и ka",
            )

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Для проверки JS требуется установленный Node.js")
        for js_file in (*charts_module_paths, worker_path, i18n_path, repo_root / "static" / "js" / "app.js"):
            check = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(check.returncode, 0, f"node --check failed for {js_file}: {check.stderr}")

    def test_slides_studio_route_pptx_export_and_projects_transfer(self) -> None:
        from pptx import Presentation
        from pptx.enum.chart import XL_CHART_TYPE

        repo_root = Path(__file__).resolve().parent.parent
        slides_html_path = repo_root / "static" / "slides.html"
        slides_css_path = repo_root / "static" / "css" / "slides.css"
        slides_js_path = repo_root / "static" / "js" / "slides.js"
        charts_html_path = repo_root / "static" / "charts.html"
        charts_css_path = repo_root / "static" / "css" / "charts.css"
        charts_js_path = repo_root / "static" / "js" / "charts.js"
        i18n_path = repo_root / "static" / "js" / "i18n.js"
        index_html_path = repo_root / "static" / "index.html"

        slides_module_paths = tuple(
            repo_root / "static" / "js" / name for name in _SLIDES_JS_MODULE_NAMES
        )
        charts_module_paths = tuple(
            repo_root / "static" / "js" / name for name in _CHARTS_JS_MODULE_NAMES
        )
        for asset in (slides_html_path, slides_css_path, *slides_module_paths):
            self.assertTrue(asset.is_file(), f"Отсутствует файл {asset}")

        with TestClient(app) as client:
            res = client.get("/slides")
            self.assertEqual(res.status_code, 200)
            self.assertIn("text/html", res.headers.get("content-type", ""))
            csp = res.headers.get("content-security-policy", "")
            self.assertIn("default-src 'self'", csp)
            self.assertIn("/static/css/slides.css?v=", res.text)
            for mod_name in _SLIDES_JS_MODULE_NAMES:
                self.assertIn(f"/static/js/{mod_name}?v=", res.text)
            self.assertIn("/static/js/i18n.js?v=", res.text)
            self.assertNotIn("qwen", res.text.lower())
            self.assertNotIn("alibaba", res.text.lower())

            # Ошибка валидации на пустой презентации и битом JSON
            empty_res = client.post("/api/slides/export-pptx", json={"title": "Empty", "slides": []})
            self.assertEqual(empty_res.status_code, 400)
            bad_json_res = client.post(
                "/api/slides/export-pptx",
                content=b"{not-json",
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(bad_json_res.status_code, 400)

            # Полный экспорт .pptx со всеми 6 типами слайдов, нативной таблицей и нативными графиками
            deck_payload = {
                "title": "Q1 Отчёт Ilkor AI",
                "theme": "indigo",
                "slides": [
                    {
                        "type": "title",
                        "title": "Итоги Q1",
                        "subtitle": "Рост аудитории и аналитика",
                        "speaker_notes": "Открывающий слайд",
                    },
                    {
                        "type": "bullets",
                        "title": "Главные достижения",
                        "bullets": ["Запуск Студии диаграмм", "Запуск Студии презентаций"],
                    },
                    {
                        "type": "two_columns",
                        "title": "Сравнение направлений",
                        "left_title": "Скорость",
                        "left_items": ["Flash-Lite"],
                        "right_title": "Глубина",
                        "right_items": ["1.0 Pro"],
                    },
                    {
                        "type": "kpi",
                        "title": "Ключевые показатели",
                        "items": [
                            {"value": "+64%", "label": "DAU", "note": "Месяц к месяцу"},
                            {"value": "99.9%", "label": "SLA", "note": "Стабильность"},
                        ],
                    },
                    {
                        "type": "table",
                        "title": "Метрики по сегментам",
                        "headers": ["Сегмент", "Выручка", "Рост"],
                        "rows": [
                            ["SaaS", "180", "+22%"],
                            ["Enterprise", "310", "+41%"],
                        ],
                        "speaker_notes": "Таблица полностью редактируется в PowerPoint",
                    },
                    {
                        "type": "chart",
                        "title": "Динамика по кварталам",
                        "chart_type": "column",
                        "categories": ["Q1", "Q2", "Q3"],
                        "series": [
                            {"name": "Выручка", "values": [100, 140, 195], "color": "#4f46e5"},
                            {"name": "Прибыль", "values": [32, 51, 74], "color": "#10b981"},
                        ],
                        "speaker_notes": "Нативный редактируемый столбчатый график",
                    },
                    {
                        "type": "chart",
                        "title": "Доли каналов",
                        "chart_type": "pie",
                        "categories": ["Органика", "Партнёры"],
                        "series": [{"name": "Доля", "values": [68, 32]}],
                    },
                ],
            }
            export_res = client.post("/api/slides/export-pptx", json=deck_payload)
            self.assertEqual(export_res.status_code, 200)
            self.assertEqual(
                export_res.headers.get("content-type"),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
            self.assertIn(".pptx", export_res.headers.get("content-disposition", ""))

            prs = Presentation(io.BytesIO(export_res.content))
            self.assertEqual(len(prs.slides), 7)
            self.assertIn("Открывающий слайд", prs.slides[0].notes_slide.notes_text_frame.text)

            # Проверка нативной таблицы на слайде 5 (индекс 4)
            table_shapes = [s for s in prs.slides[4].shapes if s.has_table]
            self.assertEqual(len(table_shapes), 1)
            tbl = table_shapes[0].table
            self.assertEqual(len(tbl.rows), 3)
            self.assertEqual(len(tbl.columns), 3)
            self.assertEqual(tbl.cell(0, 0).text, "Сегмент")
            self.assertEqual(tbl.cell(1, 0).text, "SaaS")
            self.assertEqual(tbl.cell(2, 1).text, "310")
            self.assertIn("Таблица", prs.slides[4].notes_slide.notes_text_frame.text)

            # Проверка нативных графиков на слайдах 6 и 7 (индексы 5 и 6)
            col_charts = [s for s in prs.slides[5].shapes if s.has_chart]
            self.assertEqual(len(col_charts), 1)
            col_chart = col_charts[0].chart
            self.assertEqual(col_chart.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)
            self.assertEqual(len(col_chart.series), 2)
            self.assertEqual(list(col_chart.series[0].values), [100.0, 140.0, 195.0])
            self.assertIn("Нативный", prs.slides[5].notes_slide.notes_text_frame.text)

            pie_charts = [s for s in prs.slides[6].shapes if s.has_chart]
            self.assertEqual(len(pie_charts), 1)
            self.assertEqual(pie_charts[0].chart.chart_type, XL_CHART_TYPE.PIE)
            self.assertEqual(list(pie_charts[0].chart.series[0].values), [68.0, 32.0])

        # Ссылка в сайдбаре главной страницы
        index_text = index_html_path.read_text(encoding="utf-8")
        self.assertIn('id="slides-studio-link"', index_text)
        self.assertIn('href="/slides"', index_text)
        self.assertNotIn('data-stub="pptx"', index_text)

        # Проверка CSS правил: без HEX/RGB и на всю ширину
        slides_css_text = slides_css_path.read_text(encoding="utf-8")
        charts_css_text = charts_css_path.read_text(encoding="utf-8")
        self.assertIn("max-width: none", slides_css_text)
        for css_name, css_text in (("slides.css", slides_css_text), ("charts.css", charts_css_text)):
            self.assertIsNone(
                re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css_text),
                f"В {css_name} обнаружены жёстко заданные HEX/RGB/HSL цвета",
            )
        self.assertIn(".charts-seg-btn:hover", charts_css_text)
        self.assertIn(".charts-seg-btn:active", charts_css_text)
        self.assertIn(".charts-color-input:hover", charts_css_text)

        # Проверка проектов и прямого переноса /charts -> /slides
        charts_html_text = charts_html_path.read_text(encoding="utf-8")
        slides_html_text = slides_html_path.read_text(encoding="utf-8")
        charts_js_text = _read_charts_js_bundle(repo_root)
        slides_js_text = _read_slides_js_bundle(repo_root)

        self.assertIn("charts-projects-list", charts_html_text)
        self.assertIn("btn-send-to-slides", charts_html_text)
        self.assertIn("ilkor_chart_projects_v1", charts_js_text)
        self.assertIn("ilkor_pending_slide_transfer", charts_js_text)

        self.assertIn("slides-projects-list", slides_html_text)
        self.assertIn("slides-transfer-banner", slides_html_text)
        self.assertIn("btn-slides-present", slides_html_text)
        self.assertIn("btn-slides-export-pptx", slides_html_text)
        self.assertIn("btn-open-ai-modal", slides_html_text)
        self.assertIn("btn-slides-ai-web", slides_html_text)
        self.assertIn("btn-slides-ai-think", slides_html_text)
        self.assertIn("slides-present-overlay", slides_html_text)
        self.assertIn("slides-studio-grid", slides_html_text)

        self.assertIn("slides-studio-grid", slides_css_text)
        self.assertIn("slide-thumb-preview", slides_css_text)
        self.assertIn("slides-present-overlay", slides_css_text)

        for js_name, js_body in (("charts.js", charts_js_text), ("slides.js", slides_js_text)):
            self.assertIn("getScopedStorageKey", js_body, f"Отсутствует getScopedStorageKey в {js_name}")
            self.assertIn("/api/auth/status", js_body, f"Отсутствует проверка сессии в {js_name}")
        self.assertIn("migrateLegacyChartProjectsIfNeeded", charts_js_text)
        self.assertIn("migrateLegacySlideProjectsIfNeeded", slides_js_text)

        self.assertIn("ilkor_slide_projects_v1", slides_js_text)
        self.assertIn("ilkor_chart_projects_v1", slides_js_text)
        self.assertIn("ilkor_pending_slide_transfer", slides_js_text)
        self.assertIn("/api/slides/export-pptx", slides_js_text)
        self.assertIn("/api/chat", slides_js_text)
        self.assertIn("contentEditable", slides_js_text)
        self.assertIn("slide-thumb-preview", slides_js_text)
        self.assertIn("ArrowRight", slides_js_text)
        self.assertIn("Escape", slides_js_text)
        self.assertIn("F5", slides_js_text)
        self.assertIn("enterSlideshow", slides_js_text)

        # Без эмодзи и запрещённых слов
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for path in (slides_html_path, slides_css_path, *slides_module_paths, *charts_module_paths):
            raw = path.read_text(encoding="utf-8")
            self.assertIsNone(emoji_re.search(raw), f"Найдены эмодзи в {path.name}")
            self.assertNotIn("qwen", raw.lower(), f"Найдено запрещённое слово в {path.name}")
            self.assertNotIn("alibaba", raw.lower(), f"Найдено запрещённое слово в {path.name}")

        # Проверка переводов на 3 языка для всех ключей slides.* и новых ключей charts.*/sidebar.*
        i18n_text = i18n_path.read_text(encoding="utf-8")
        slides_html_keys = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', slides_html_text))
        slides_js_keys = set(re.findall(r'tr\("((?:slides|charts)\.[^"]+)"', slides_js_text))
        extra_keys = {
            "sidebar.slides_studio",
            "sidebar.slides_studio_title",
            "charts.projects_title",
            "charts.project_new",
            "charts.project_saved",
            "charts.project_saving",
            "charts.send_to_slides",
            "charts.send_to_slides_title",
            "slides.type_title",
            "slides.type_bullets",
            "slides.type_two_columns",
            "slides.type_kpi",
            "slides.type_table",
            "slides.type_chart",
            "slides.chart_column",
            "slides.chart_bar",
            "slides.chart_line",
            "slides.chart_pie",
            "slides.chart_doughnut",
            "slides.chart_area",
        }
        for key in sorted(slides_html_keys | slides_js_keys | extra_keys):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ключ {key} должен присутствовать в 3 языках (en, ru, ka)",
            )

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Для проверки JS требуется установленный Node.js")
        for js_file in (*slides_module_paths, *charts_module_paths, i18n_path, repo_root / "static" / "js" / "app.js"):
            check = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(check.returncode, 0, f"node --check failed for {js_file}: {check.stderr}")

    def test_charts_ai_assistant_web_search_and_think_toggles(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        charts_html = (repo_root / "static" / "charts.html").read_text(encoding="utf-8")
        charts_css = (repo_root / "static" / "css" / "charts.css").read_text(encoding="utf-8")
        charts_js = _read_charts_js_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        # 1. Кнопки-переключатели в static/charts.html и стили в charts.css
        self.assertIn('id="btn-charts-ai-web"', charts_html)
        self.assertIn('id="btn-charts-ai-think"', charts_html)
        self.assertIn("charts.ai_web_btn", charts_html)
        self.assertIn("charts.ai_think_btn", charts_html)
        self.assertIn(".charts-ai-toggle-btn", charts_css)
        self.assertIn(".charts-ai-toggle-btn.is-disabled", charts_css)
        self.assertIsNone(
            re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", charts_css),
            "В charts.css найдены жёстко заданные цвета вместо CSS-переменных",
        )

        # 2. Обработка переключателей, localStorage, системный промпт, Flash-Lite и SSE sources в charts.js
        for token in (
            "ilkor_charts_ai_web_v1",
            "ilkor_charts_ai_think_v1",
            "btn-charts-ai-web",
            "btn-charts-ai-think",
            "isFlashLiteModel",
            "flash-lite",
            "think.flash_lite_disabled",
            "web_search: useWebSearch",
            "enable_thinking: useThinking",
            "search_query:",
            "categories",
            "series_names",
            "series_data",
            "extractChartJsonFromAiReply",
            "applyAiChartJson",
            '"chart_type"',
            '"x_label"',
            '"y_label"',
            '"combo"',
            "createBlankDefaultProject",
            'parsed.event === "sources"',
            "charts.ai_applied_web_sources",
            "charts.ai_applied_web",
        ):
            self.assertIn(token, charts_js)

        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for content, label in ((charts_html, "charts.html"), (charts_css, "charts.css"), (charts_js, "charts.js")):
            self.assertIsNone(emoji_re.search(content), f"Найдены эмодзи в {label}")
            self.assertNotIn("qwen", content.lower())
            self.assertNotIn("alibaba", content.lower())

        # 3. Симметричная локализация всех новых ключей на en, ru и ka
        for key in (
            "charts.ai_web_btn",
            "charts.ai_web_title",
            "charts.ai_think_btn",
            "charts.ai_think_title",
            "charts.ai_searching",
            "charts.ai_thinking",
            "charts.ai_applied_web",
            "charts.ai_applied_web_sources",
        ):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ключ {key} должен быть переведён на en, ru и ka",
            )

        # 4. Бэкенд /api/chat принимает web_search=True + search_query + enable_thinking=True и шлёт event: sources
        captured_search_calls: list[str] = []

        async def _fake_search(client, query, **kwargs):
            captured_search_calls.append(query)
            return {
                "query": query,
                "mode": "web",
                "domains": [],
                "items": [
                    {
                        "title": "World Stats 2025",
                        "url": "https://example.org/stats",
                        "snippet": "Country A: 120, Country B: 95",
                        "source_type": "web",
                    }
                ],
                "errors": [],
                "warning": None,
            }

        with TestClient(app) as client:
            reg = self._register(client, "charts_ai_user")
            headers = self._auth_headers(reg["token"])
            fake_ollama = _FakeOllamaHttpClient(
                installed_models=["ilkor-ai-flash"],
                stream_tokens=["```python\ncategories = ['A', 'B']\nseries_names = ['Val']\nseries_data = [[120, 95]]\n```"],
            )
            app.state.http_client = fake_ollama

            with patch("backend.routes.chat.perform_web_search", side_effect=_fake_search):
                res = client.post(
                    "/api/chat",
                    json={
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "incognito": True,
                        "enable_thinking": True,
                        "web_search": True,
                        "search_query": "Статистика стран 2025",
                        "message": "System prompt wrapper\nUser instruction: Статистика стран 2025",
                    },
                    headers=headers,
                )

            self.assertEqual(res.status_code, 200)
            self.assertEqual(captured_search_calls, ["Статистика стран 2025"])
            events = parse_sse_events(res.text)
            sources_events = [data for ev, data in events if ev == "sources"]
            self.assertEqual(len(sources_events), 1)
            self.assertEqual(len(sources_events[0]["items"]), 1)
            self.assertGreaterEqual(len(fake_ollama.recorded_streams), 1)
            self.assertTrue(fake_ollama.recorded_streams[-1][1].get("think"))

    def test_slides_stage2_24_themes_free_elements_9_layouts_and_png_transfer(self) -> None:
        import base64
        from PIL import Image
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        from backend.pptx_builder import PPTX_THEMES, build_pptx_bytes

        repo_root = Path(__file__).resolve().parent.parent
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        slides_css = (repo_root / "static" / "css" / "slides.css").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        charts_html = (repo_root / "static" / "charts.html").read_text(encoding="utf-8")
        charts_css = (repo_root / "static" / "css" / "charts.css").read_text(encoding="utf-8")
        charts_js = _read_charts_js_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        # 1. Все 24 темы синхронизированы между бэкендом, фронтендом и i18n
        self.assertEqual(len(PPTX_THEMES), 24)
        for theme_key in PPTX_THEMES:
            self.assertIn(f"{theme_key}:", slides_js, f"Тема {theme_key} отсутствует в slides.js")
            self.assertEqual(
                i18n_text.count(f'"slides.theme_{theme_key}"'),
                3,
                f"Локализация темы slides.theme_{theme_key} должна быть во всех 3 языках",
            )

        # 2. В CSS студий по-прежнему запрещены зашитые HEX/RGB/HSL цвета и эмодзи
        css_color_re = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
        self.assertIsNone(css_color_re.search(slides_css), "В slides.css обнаружены жёстко заданные цвета")
        self.assertIsNone(css_color_re.search(charts_css), "В charts.css обнаружены жёстко заданные цвета")
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for content, label in (
            (slides_html, "slides.html"),
            (slides_css, "slides.css"),
            (slides_js, "slides.js"),
            (charts_html, "charts.html"),
            (charts_css, "charts.css"),
            (charts_js, "charts.js"),
        ):
            self.assertIsNone(emoji_re.search(content), f"Найдены эмодзи в {label}")
            self.assertNotIn("qwen", content.lower())
            self.assertNotIn("alibaba", content.lower())

        # 3. Проверяем элементы Stage 2 в HTML/JS и 3x перевод новых ключей
        for token in (
            "btn-slides-undo",
            "btn-slides-redo",
            "btn-add-el-text",
            "btn-add-el-shape",
            "btn-add-el-image",
            "slides-el-format-bar",
            "btn-theme-scope-slide",
            "btn-theme-scope-deck",
            "btn-theme-apply-all",
            "btn-theme-reset-slide",
            "btn-transfer-image",
        ):
            self.assertIn(token, slides_html)

        for token in (
            "SLIDE_THEMES",
            "getEffectiveSlideThemeKey",
            "computeMagneticSnap",
            "slide-resize-handle",
            "section_header",
            "timeline",
            "quote",
            "clearHistoryStacks",
            "convertImagePayloadToSlide",
        ):
            self.assertIn(token, slides_js)

        self.assertIn("charts-send-modal", charts_html)
        self.assertIn("chart_image", charts_js)
        self.assertIn("imageDataUrl", charts_js)

        for key in (
            "charts.send_modal_title",
            "charts.send_as_chart",
            "charts.send_as_image",
            "slides.undo",
            "slides.redo",
            "slides.type_section_header",
            "slides.type_timeline",
            "slides.type_quote",
            "slides.add_text_el",
            "slides.add_shape_el",
            "slides.add_image_el",
            "slides.theme_scope_slide",
            "slides.theme_scope_deck",
            "slides.transfer_add_image",
        ):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

        # 4. Экспорт .pptx: локальные темы на слайдах, новые макеты и свободные элементы (текст, фигура, картинка PNG)
        img_buf = io.BytesIO()
        Image.new("RGBA", (12, 8), (37, 99, 235, 255)).save(img_buf, format="PNG")
        sample_png_url = "data:image/png;base64," + base64.b64encode(img_buf.getvalue()).decode("ascii")

        deck_payload = {
            "title": "Stage 2 Executive Deck",
            "theme": "light_clean",
            "slides": [
                {
                    "type": "title",
                    "theme": "obsidian_gold",
                    "title": "Ilkor Presentation 2.0",
                    "subtitle": "24 Themes & Free Canvas",
                },
                {
                    "type": "section_header",
                    "theme": "royal_cobalt",
                    "section_number": "02",
                    "title": "Roadmap Section",
                    "subtitle": "Key Delivery Milestones",
                },
                {
                    "type": "timeline",
                    "theme": "warm_cream",
                    "title": "Quarterly Plan",
                    "steps": [
                        {"date": "Q1", "title": "Foundation", "note": "Core Engine"},
                        {"date": "Q2", "title": "Canvas", "note": "Drag & Resize"},
                        {"date": "Q3", "title": "AI Pro", "note": "Web + Reasoning"},
                    ],
                },
                {
                    "type": "quote",
                    "theme": "sage_mist",
                    "title": "Guiding Principle",
                    "quote": "Design is intelligence made visible.",
                    "author": "Alina Wheeler",
                    "role": "Brand Strategist",
                },
                {
                    "type": "bullets",
                    "title": "Annotated PNG Slide",
                    "bullets": [],
                    "elements": [
                        {
                            "type": "textbox",
                            "x": 10,
                            "y": 18,
                            "w": 35,
                            "h": 12,
                            "text": "Free Annotation Box",
                            "bold": True,
                            "fontSize": 18,
                            "color": "#0F172A",
                        },
                        {
                            "type": "shape",
                            "subtype": "badge",
                            "x": 70,
                            "y": 14,
                            "w": 18,
                            "h": 8,
                            "text": "VERIFIED",
                        },
                        {
                            "type": "image",
                            "x": 12,
                            "y": 32,
                            "w": 60,
                            "h": 50,
                            "src": sample_png_url,
                        },
                    ],
                },
            ],
        }

        pptx_raw = build_pptx_bytes(deck_payload)
        prs = Presentation(io.BytesIO(pptx_raw))
        self.assertEqual(len(prs.slides), 5)

        # Проверяем индивидуальные цвета фона на слайдах
        self.assertEqual(str(prs.slides[0].background.fill.fore_color.rgb), "0E0F13")  # obsidian_gold
        self.assertEqual(str(prs.slides[1].background.fill.fore_color.rgb), "0D1B4C")  # royal_cobalt
        self.assertEqual(str(prs.slides[2].background.fill.fore_color.rgb), "FAF7F0")  # warm_cream
        self.assertEqual(str(prs.slides[3].background.fill.fore_color.rgb), "F2F6F3")  # sage_mist
        self.assertEqual(str(prs.slides[4].background.fill.fore_color.rgb), "F8FAFC")  # light_clean (deck default)

        slide_texts = [
            "\n".join(getattr(sh, "text", "") for sh in s.shapes if hasattr(sh, "text"))
            for s in prs.slides
        ]
        self.assertIn("02", slide_texts[1])
        self.assertIn("Roadmap Section", slide_texts[1])
        self.assertIn("Foundation", slide_texts[2])
        self.assertIn("Q2", slide_texts[2])
        self.assertIn("Design is intelligence made visible.", slide_texts[3])
        self.assertIn("Alina Wheeler", slide_texts[3])
        self.assertIn("Free Annotation Box", slide_texts[4])
        self.assertIn("VERIFIED", slide_texts[4])

        pic_shapes = [sh for sh in prs.slides[4].shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual(len(pic_shapes), 1)

        with TestClient(app) as client:
            http_pptx = client.post("/api/slides/export-pptx", json=deck_payload)
            self.assertEqual(http_pptx.status_code, 200)
            self.assertGreater(len(http_pptx.content), 20000)

    def test_slides_slot_overrides_blank_layout_and_ungroup_i18n(self) -> None:
        from pptx import Presentation
        from backend.pptx_builder import SLIDE_HEIGHT_IN, SLIDE_WIDTH_IN, build_pptx_bytes

        repo_root = Path(__file__).resolve().parent.parent
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        slides_css = (repo_root / "static" / "css" / "slides.css").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        for token in ("btn-reset-slot-layout", "btn-ungroup-layout", 'data-slide-layout="blank"'):
            self.assertIn(token, slides_html)
        for token in (
            "slot_overrides",
            "setupLayoutSlot",
            "ungroupSlideToFreeBlocks",
            "resetSlideSlotLayout",
            "dataset.slotId = slotId",
            "attachUnifiedSlideBox",
            "editingText",
            "is-editing-text",
            "nudgeSelectedBox",
            "duplicateSelectedBox",
            "Math.hypot",
        ):
            self.assertIn(token, slides_js)
        for css_tok in (".slide-box", ".slide-box.is-selected", ".slide-box.is-editing-text"):
            self.assertIn(css_tok, slides_css)
        css_color_re = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
        self.assertIsNone(css_color_re.search(slides_css))
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        self.assertIsNone(emoji_re.search(slides_js))
        self.assertIsNone(emoji_re.search(slides_html))

        for key in (
            "slides.type_blank",
            "slides.reset_layout",
            "slides.ungroup_layout",
            "slides.layout_ungrouped",
            "slides.layout_reset_done",
            "slides.blank_hint",
        ):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

        deck_payload = {
            "title": "Slot Overrides & Blank Deck",
            "theme": "dark_pro",
            "slides": [
                {
                    "type": "title",
                    "title": "Moved Main Title",
                    "subtitle": "Should Stay Hidden",
                    "slot_overrides": {
                        "title": {
                            "x": 20,
                            "y": 40,
                            "w": 60,
                            "h": 20,
                            "fontSize": 32,
                            "italic": True,
                            "color": "#38BDF8",
                            "bgColor": "#181A20",
                        },
                        "subtitle": {"hidden": True},
                    },
                },
                {
                    "type": "kpi",
                    "title": "KPI Overrides",
                    "items": [
                        {"value": "+99%", "label": "Visible KPI", "note": "Keep"},
                        {"value": "-50%", "label": "Hidden KPI", "note": "Skip"},
                    ],
                    "slot_overrides": {
                        "kpi_0": {"x": 15, "y": 30, "w": 45, "h": 40, "bgColor": "#24141C"},
                        "kpi_1": {"hidden": True},
                    },
                },
                {
                    "type": "table",
                    "title": "Custom Positioned Table",
                    "headers": ["Col A", "Col B"],
                    "rows": [["X", "10"]],
                    "slot_overrides": {
                        "table": {"x": 25, "y": 35, "w": 50, "h": 30, "fontSize": 14},
                    },
                },
                {
                    "type": "blank",
                    "title": "",
                    "elements": [
                        {
                            "type": "textbox",
                            "x": 10,
                            "y": 20,
                            "w": 50,
                            "h": 20,
                            "text": "Free Blank Block",
                            "bold": True,
                        }
                    ],
                },
            ],
        }

        pptx_bytes = build_pptx_bytes(deck_payload)
        prs = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(len(prs.slides), 4)

        # Slide 0: title перемещён на (20%, 40%, 60%, 20%), subtitle скрыт
        s0_texts = [getattr(sh, "text", "") for sh in prs.slides[0].shapes if hasattr(sh, "text")]
        self.assertIn("Moved Main Title", s0_texts)
        self.assertNotIn("Should Stay Hidden", s0_texts)
        title_shape = [sh for sh in prs.slides[0].shapes if getattr(sh, "text", "") == "Moved Main Title"][0]
        self.assertAlmostEqual(title_shape.left.inches, SLIDE_WIDTH_IN * 0.20, places=2)
        self.assertAlmostEqual(title_shape.top.inches, SLIDE_HEIGHT_IN * 0.40, places=2)
        self.assertAlmostEqual(title_shape.width.inches, SLIDE_WIDTH_IN * 0.60, places=2)

        # Slide 1: kpi_1 скрыт
        s1_text = "\n".join(getattr(sh, "text", "") for sh in prs.slides[1].shapes if hasattr(sh, "text"))
        self.assertIn("Visible KPI", s1_text)
        self.assertNotIn("Hidden KPI", s1_text)

        # Slide 2: table перемещена на (25%, 35%, 50%, 30%)
        tbl_shapes = [sh for sh in prs.slides[2].shapes if sh.has_table]
        self.assertEqual(len(tbl_shapes), 1)
        self.assertAlmostEqual(tbl_shapes[0].left.inches, SLIDE_WIDTH_IN * 0.25, places=2)
        self.assertAlmostEqual(tbl_shapes[0].top.inches, SLIDE_HEIGHT_IN * 0.35, places=2)

        # Slide 3: blank рендерит только свободные элементы и номер страницы
        s3_texts = "\n".join(getattr(sh, "text", "") for sh in prs.slides[3].shapes if hasattr(sh, "text"))
        self.assertIn("Free Blank Block", s3_texts)
        self.assertIn("4 / 4", s3_texts)

    def test_slides_ribbon_inspector_multiselect_alignment_and_new_shapes_pptx(self) -> None:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
        from backend.pptx_builder import build_pptx_bytes

        repo_root = Path(__file__).resolve().parent.parent
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        slides_css = (repo_root / "static" / "css" / "slides.css").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        for html_id in (
            "tab-ribbon-home",
            "tab-ribbon-insert",
            "tab-ribbon-design",
            "tab-ribbon-arrange",
            "tab-insp-style",
            "tab-insp-data",
            "tab-insp-ai",
            "btn-add-el-table",
            "fmt-font-family",
            "fmt-strike",
            "fmt-case-btn",
            "btn-toggle-grid",
            "btn-toggle-guides",
            "slides-zoom-select",
            "btn-ribbon-open-themes",
            'data-ribbon-transition="fade"',
            "btn-transition-apply-all",
            "btn-preview-transition",
            "insp-box-opacity",
            "insp-box-radius",
            "insp-box-border-w",
            "insp-box-border-color",
            "insp-box-shadow",
            'data-align-box="left"',
            'data-distribute-box="horiz"',
            'data-add-shape="ellipse"',
            'data-add-shape="arrow_right"',
            'data-ai-quick="condense"',
        ):
            self.assertIn(html_id, slides_html)

        for js_tok in (
            "switchRibbonTab",
            "switchInspectorTab",
            "selectedBoxKeys",
            "attachCanvasMarqueeSelector",
            "alignSelectedBoxes",
            "distributeSelectedBoxes",
            "addMiniTableElement",
            "toggleSelectedTextCase",
            "playCanvasTransition",
            "runQuickAiAction",
        ):
            self.assertIn(js_tok, slides_js)

        for key in (
            "slides.ribbon_home",
            "slides.ribbon_insert",
            "slides.ribbon_design",
            "slides.ribbon_arrange",
            "slides.insp_tab_style",
            "slides.insp_tab_data",
            "slides.insp_tab_ai",
            "slides.shape_ellipse",
            "slides.shape_arrow_right",
            "slides.add_mini_table",
            "slides.align_left",
            "slides.dist_horiz",
            "slides.box_opacity",
            "slides.ai_quick_condense",
        ):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

        css_color_re = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
        self.assertIsNone(css_color_re.search(slides_css))

        deck_payload = {
            "title": "PowerPoint Ribbon Shapes Deck",
            "theme": "dark_pro",
            "slides": [
                {
                    "type": "blank",
                    "title": "",
                    "transition": "fade",
                    "elements": [
                        {
                            "type": "shape",
                            "subtype": "ellipse",
                            "x": 8,
                            "y": 14,
                            "w": 24,
                            "h": 22,
                            "text": "Core Hub",
                            "bgColor": "#1E293B",
                            "borderColor": "#3B82F6",
                            "borderWidth": 2,
                            "opacity": 75,
                            "shadow": True,
                            "fontFamily": "Georgia",
                            "fontSize": 18,
                            "bold": True,
                            "strikethrough": True,
                        },
                        {
                            "type": "shape",
                            "subtype": "arrow_right",
                            "x": 38,
                            "y": 18,
                            "w": 22,
                            "h": 14,
                            "text": "Next Step",
                            "bgColor": "#3B82F6",
                        },
                        {
                            "type": "table",
                            "x": 10,
                            "y": 46,
                            "w": 55,
                            "h": 32,
                            "headers": ["Metric", "Value"],
                            "rows": [["ARR", "$1.2M"], ["NRR", "128%"]],
                            "fontFamily": "Inter",
                            "fontSize": 13,
                        },
                    ],
                }
            ],
        }

        pptx_bytes = build_pptx_bytes(deck_payload)
        prs = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(len(prs.slides), 1)
        s0 = prs.slides[0]

        auto_shapes = [sh for sh in s0.shapes if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE]
        auto_types = [sh.auto_shape_type for sh in auto_shapes]
        self.assertIn(MSO_SHAPE.OVAL, auto_types)
        self.assertIn(MSO_SHAPE.RIGHT_ARROW, auto_types)

        oval_shapes = [sh for sh in auto_shapes if sh.auto_shape_type == MSO_SHAPE.OVAL]
        self.assertEqual(len(oval_shapes), 1)
        oval = oval_shapes[0]
        self.assertIn("Core Hub", oval.text)
        oval_xml = oval._element.xml
        self.assertIn("75000", oval_xml)
        first_run = oval.text_frame.paragraphs[0].runs[0]
        self.assertEqual(first_run.font.name, "Georgia")
        self.assertIn('strike="sngStrike"', oval_xml)

        tbl_shapes = [sh for sh in s0.shapes if sh.has_table]
        self.assertEqual(len(tbl_shapes), 1)
        tbl_cells = [cell.text for row in tbl_shapes[0].table.rows for cell in row.cells]
        self.assertIn("Metric", tbl_cells)
        self.assertIn("ARR", tbl_cells)
        self.assertIn("$1.2M", tbl_cells)

    def test_chat_studio_transfers_presenter_view_notes_and_pdf_png_export(self) -> None:
        import base64
        from PIL import Image
        from pptx import Presentation
        from backend.pptx_builder import build_pptx_bytes

        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        app_js = _read_app_js_bundle(repo_root)
        charts_js = _read_charts_js_bundle(repo_root)
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        slides_css = (repo_root / "static" / "css" / "slides.css").read_text(encoding="utf-8")
        charts_css = (repo_root / "static" / "css" / "charts.css").read_text(encoding="utf-8")
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        self.assertIn('href="/slides"', index_html)
        self.assertIn('href="/charts"', index_html)

        for tok in (
            "ilkor_pending_chat_to_slides",
            "ilkor_pending_chat_to_charts",
            "findPrecedingUserPrompt",
            "transferAssistantMessageToStudio",
            "chatTransfer",
        ):
            self.assertIn(tok, app_js)

        for tok in ("ilkor_pending_chat_to_charts", "checkPendingChatToChartsTransfer"):
            self.assertIn(tok, charts_js)

        for tok in (
            "btn-slides-presenter-view",
            "slides-presenter-overlay",
            "presenter-timer-display",
            "btn-presenter-timer-toggle",
            "btn-presenter-timer-reset",
            "slides-presenter-next-canvas",
            "slides-presenter-notes-body",
            "btn-presenter-font-dec",
            "btn-presenter-font-inc",
            "slide-insp-notes-input",
            "btn-slides-export-menu",
            "btn-slides-menu-pptx",
            "btn-slides-export-pdf",
            "btn-slides-export-png",
            "btn-ribbon-open-themes",
            "btn-transition-apply-all",
        ):
            self.assertIn(tok, slides_html)
        self.assertNotIn("ribbon-theme-select", slides_html)
        self.assertNotIn("slide-transition-select", slides_html)
        self.assertIn(".slides-export-menu.hidden", slides_css)
        self.assertIn("z-index: 200;", slides_css)

        for tok in (
            "ilkor_pending_chat_to_slides",
            "checkPendingChatToSlidesTransfer",
            "enterPresenterView",
            "exitPresenterView",
            "renderPresenterViewSlide",
            "renderSlideToCanvas2D",
            "handleExportPdf",
            "handleExportPng",
        ):
            self.assertIn(tok, slides_js)

        for key in (
            "chat.open_in_slides",
            "chat.open_in_slides_title",
            "chat.open_in_charts",
            "chat.open_in_charts_title",
            "charts.chat_transfer_building",
            "slides.presenter_btn",
            "slides.presenter_timer",
            "slides.presenter_next_label",
            "slides.presenter_end",
            "slides.presenter_no_notes",
            "slides.export_pdf",
            "slides.export_png",
            "slides.chat_transfer_generating",
            "slides.trans_apply_all",
            "slides.trans_applied_all",
            "slides.design_themes_btn",
            "slides.design_themes_title",
        ):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

        css_color_re = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
        self.assertIsNone(css_color_re.search(slides_css))
        self.assertIsNone(css_color_re.search(charts_css))

        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for txt in (app_js, charts_js, slides_js, slides_html, i18n_text):
            self.assertIsNone(emoji_re.search(txt))

        # 1. Проверка записи slide["notes"] и slide["speaker_notes"] в PowerPoint notes_slide
        pptx_bytes = build_pptx_bytes(
            {
                "title": "Presenter Notes Deck",
                "theme": "dark_pro",
                "slides": [
                    {
                        "type": "title",
                        "title": "Opening",
                        "subtitle": "Agenda",
                        "notes": "Focus on key ROI metrics and customer growth.",
                    },
                    {
                        "type": "bullets",
                        "title": "Details",
                        "bullets": ["Point A", "Point B"],
                        "speaker_notes": "Explain timeline milestones next.",
                    },
                ],
            }
        )
        prs = Presentation(io.BytesIO(pptx_bytes))
        self.assertEqual(
            prs.slides[0].notes_slide.notes_text_frame.text.strip(),
            "Focus on key ROI metrics and customer growth.",
        )
        self.assertEqual(
            prs.slides[1].notes_slide.notes_text_frame.text.strip(),
            "Explain timeline milestones next.",
        )

        # 2. Проверка POST /api/slides/export-pdf с PNG DataURL и с JSON-слайдами
        img1 = Image.new("RGBA", (320, 180), (20, 30, 60, 255))
        buf1 = io.BytesIO()
        img1.save(buf1, format="PNG")
        data_url_1 = f"data:image/png;base64,{base64.b64encode(buf1.getvalue()).decode('ascii')}"

        img2 = Image.new("RGB", (320, 180), (240, 244, 250))
        buf2 = io.BytesIO()
        img2.save(buf2, format="PNG")
        data_url_2 = f"data:image/png;base64,{base64.b64encode(buf2.getvalue()).decode('ascii')}"

        with TestClient(app) as client:
            pdf_img_res = client.post(
                "/api/slides/export-pdf",
                json={"title": "Rendered PDF", "images": [data_url_1, data_url_2]},
            )
            self.assertEqual(pdf_img_res.status_code, 200)
            self.assertEqual(pdf_img_res.headers.get("content-type"), "application/pdf")
            self.assertTrue(pdf_img_res.content.startswith(b"%PDF-"))
            self.assertIn(b"/Count 2", pdf_img_res.content)

            pdf_json_res = client.post(
                "/api/slides/export-pdf",
                json={
                    "title": "Fallback JSON PDF",
                    "theme": "light_clean",
                    "slides": [
                        {"type": "title", "title": "Hello PDF", "subtitle": "Q4 Review"},
                        {"type": "bullets", "title": "Summary", "bullets": ["Item 1", "Item 2"]},
                    ],
                },
            )
            self.assertEqual(pdf_json_res.status_code, 200)
            self.assertEqual(pdf_json_res.headers.get("content-type"), "application/pdf")
            self.assertTrue(pdf_json_res.content.startswith(b"%PDF-"))
            self.assertIn(b"/Count 2", pdf_json_res.content)

            bad_res = client.post("/api/slides/export-pdf", json={"title": "Empty", "slides": []})
            self.assertEqual(bad_res.status_code, 400)

    def test_chat_sidebar_order_stepwise_escalation_copy_contrast_and_chart_dedup(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        app_js = _read_app_js_bundle(repo_root)
        style_css = _read_base_css_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        charts_pos = index_html.find('id="charts-studio-link"')
        slides_pos = index_html.find('id="slides-studio-link"')
        comfy_pos = index_html.find('data-stub="comfyui"')
        self.assertGreater(charts_pos, 0)
        self.assertGreater(slides_pos, charts_pos)
        self.assertGreater(comfy_pos, slides_pos)

        for tok in (
            "getEscalationTargetModel",
            "targetModelOverride",
            "chat.retry_flash",
            "chat.retry_flash_title",
            "hasInlinePythonChartBlock",
            "pyodide-open-charts-btn",
        ):
            self.assertIn(tok, app_js)

        for key in ("chat.retry_flash", "chat.retry_flash_title"):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

        actions_block = style_css[style_css.find(".message-actions-bar {") : style_css.find(".user-message-actions {")]
        self.assertIn("flex-wrap: wrap;", actions_block)
        self.assertIn("white-space: nowrap;", actions_block)
        self.assertIn("opacity: 1;", actions_block)
        self.assertNotIn("opacity: 0.65;", actions_block)

    def test_cjk_sanitizer_system_rule_and_mobile_layout_css(self) -> None:
        from backend.ollama_client import contains_cjk, sanitize_unexpected_cjk, should_allow_cjk
        from config import LANGUAGE_SYSTEM_RULE

        self.assertIn("CJK", LANGUAGE_SYSTEM_RULE)
        self.assertFalse(should_allow_cjk("Привет! Расскажи о плавании."))
        self.assertTrue(should_allow_cjk("你好，请解释一下"))
        self.assertTrue(should_allow_cjk("Переведи слово вода на китайский язык"))

        self.assertEqual(
            sanitize_unexpected_cjk("Обязательно не冰水!", user_message="Что пить?"),
            "Обязательно не!",
        )
        self.assertEqual(
            sanitize_unexpected_cjk(
                "Это 漢字 тест!", user_message="Проверь текст", collapse_spaces=True
            ),
            "Это тест!",
        )
        self.assertEqual(
            sanitize_unexpected_cjk(
                "水 (shuǐ)", user_message="Переведи вода на китайский"
            ),
            "水 (shuǐ)",
        )
        self.assertFalse(contains_cjk("Обычный русский and English текст"))
        self.assertTrue(contains_cjk("не冰水!"))

        repo_root = Path(__file__).resolve().parent.parent
        style_css = _read_base_css_bundle(repo_root)
        app_js = _read_app_js_bundle(repo_root)

        mobile_block = style_css[
            style_css.find("@media (max-width: 768px) {") : style_css.find("@media (hover: none) {")
        ]
        self.assertIn("position: fixed;", mobile_block)
        self.assertIn("left: 12px;", mobile_block)
        self.assertIn("right: 12px;", mobile_block)
        self.assertIn("transform: none;", mobile_block)
        self.assertIn(".message-actions-bar", mobile_block)
        self.assertIn("flex-wrap: wrap;", mobile_block)
        self.assertIn('tr("composer.placeholder")', app_js)

        with TestClient(app) as client:
            reg = self._register(client, "cjk_guard_user")
            headers = self._auth_headers(reg["token"])
            chat = client.post("/api/chats", json={}, headers=headers).json()
            fake_client = _FakeOllamaHttpClient(
                router_reply="FLASH",
                stream_tokens=["Привет! ", "Главное не", "冰水", " в жару!"],
            )
            app.state.http_client = fake_client
            sse_res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat["id"],
                    "message": "Что делать в жару?",
                    "mode": "manual",
                    "model": "ilkor-flash",
                },
                headers=headers,
            )
            self.assertEqual(sse_res.status_code, 200)
            self.assertNotIn("冰", sse_res.text)
            self.assertNotIn("水", sse_res.text)
            history = client.get(f"/api/chats/{chat['id']}", headers=headers).json()
            assistant_msgs = [m for m in history["messages"] if m["role"] == "assistant"]
            self.assertEqual(len(assistant_msgs), 1)
            self.assertFalse(contains_cjk(assistant_msgs[0]["content"]))

    def test_effective_quota_display_auto_pool_and_model_sync(self) -> None:
        import json as _json
        import subprocess

        repo_root = Path(__file__).resolve().parent.parent
        app_js = _read_app_js_bundle(repo_root)
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        for tok in (
            "getEffectiveQuotaDisplay",
            "updateSidebarQuotaBadge",
            "showTriggerBadge",
            "sidebarLabel",
        ):
            self.assertIn(tok, app_js)

        self.assertEqual(
            i18n_text.count('"model.quota_auto_pool_title"'),
            3,
            'Ключ "model.quota_auto_pool_title" должен быть переведён на en, ru и ka',
        )

        # Проверяем, что оба бейджа (верхний триггер и сайдбар) и карточка Авто используют getEffectiveQuotaDisplay
        self.assertGreaterEqual(app_js.count("getEffectiveQuotaDisplay("), 4)

        norm_start = app_js.index("function normalizeModelId(")
        norm_end = app_js.index("function isSecondaryModelId(")
        norm_src = app_js[norm_start:norm_end]

        disp_start = app_js.index("function getEffectiveQuotaDisplay(")
        disp_end = app_js.index("function updateSidebarQuotaBadge(")
        disp_src = app_js[disp_start:disp_end]

        node_script = (
            "const state = { user: null, availableModels: [] };\n"
            "function tr(k, p) {\n"
            "  if (k === 'model.unlimited') return 'Unlimited';\n"
            "  if (k === 'topbar.auto' || k === 'model.auto_name') return 'Авто';\n"
            "  if (k === 'model.quota_remaining_title') return `Remaining: ${p.quota}`;\n"
            "  return k;\n"
            "}\n"
            "function getModelQuota() { return null; }\n"
            + norm_src
            + "\n"
            + disp_src
            + "\n"
            "const freeQuota = {\n"
            "  unlimited: false, plan: 'free',\n"
            "  models: {\n"
            "    'ilkor-1.5-flash-lite': { remaining: 100, limit: 100, unlimited: false },\n"
            "    'ilkor-flash': { remaining: 20, limit: 20, unlimited: false },\n"
            "    'ilkor-pro': { remaining: 2, limit: 2, unlimited: false },\n"
            "  }\n"
            "};\n"
            "const proQuota = {\n"
            "  unlimited: false, plan: 'pro',\n"
            "  models: {\n"
            "    'ilkor-1.5-flash-lite': { remaining: 95, limit: 100, unlimited: false },\n"
            "    'ilkor-flash': { remaining: 18, limit: 20, unlimited: false },\n"
            "    'ilkor-pro': { remaining: 15, limit: 15, unlimited: false },\n"
            "  }\n"
            "};\n"
            "console.log(JSON.stringify({\n"
            "  autoFree: getEffectiveQuotaDisplay('auto', freeQuota),\n"
            "  autoPro: getEffectiveQuotaDisplay('auto', proQuota),\n"
            "  lite: getEffectiveQuotaDisplay('ilkor-1.5-flash-lite', freeQuota),\n"
            "  flash: getEffectiveQuotaDisplay('ilkor-flash', freeQuota),\n"
            "  pro: getEffectiveQuotaDisplay('ilkor-pro', proQuota),\n"
            "  unlimited: getEffectiveQuotaDisplay('auto', { unlimited: true }),\n"
            "}));\n"
        )
        proc = subprocess.run(
            ["node", "-e", node_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        res = _json.loads(proc.stdout)
        self.assertTrue(res["autoFree"]["isAuto"])
        self.assertFalse(res["autoFree"]["showTriggerBadge"])
        self.assertIsNone(res["autoFree"]["remaining"])
        self.assertIsNone(res["autoFree"]["limit"])
        self.assertEqual(res["autoFree"]["label"], "")
        self.assertEqual(res["autoFree"]["sidebarLabel"], "Авто")
        self.assertEqual(res["autoFree"]["tooltip"], "Flash-Lite: 100/100 · Flash: 20/20 · Pro: 2/2")

        self.assertTrue(res["autoPro"]["isAuto"])
        self.assertFalse(res["autoPro"]["showTriggerBadge"])
        self.assertEqual(res["autoPro"]["sidebarLabel"], "Авто")
        self.assertEqual(res["autoPro"]["tooltip"], "Flash-Lite: 95/100 · Flash: 18/20 · Pro: 15/15")

        self.assertTrue(res["lite"]["showTriggerBadge"])
        self.assertEqual(res["lite"]["label"], "100 / 100")
        self.assertEqual(res["lite"]["sidebarLabel"], "100 / 100")
        self.assertEqual(res["flash"]["label"], "20 / 20")
        self.assertEqual(res["pro"]["label"], "15 / 15")
        self.assertTrue(res["unlimited"]["unlimited"])
        self.assertTrue(res["unlimited"]["showTriggerBadge"])

    def test_sidebar_footer_ollama_status_removed(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        style_css = _read_base_css_bundle(repo_root)
        app_js = _read_app_js_bundle(repo_root)

        self.assertNotIn("sidebar-footer", index_html)
        self.assertNotIn('id="ollama-status"', index_html)
        self.assertNotIn('id="refresh-status-btn"', index_html)
        self.assertIn("engine-pill", index_html)

        self.assertNotIn(".sidebar-footer", style_css)
        self.assertNotIn(".ollama-status", style_css)
        self.assertIn(".engine-pill .status-dot", style_css)

        self.assertIn("if (!el.ollamaStatus) return;", app_js)
        self.assertIn("if (el.refreshStatusBtn)", app_js)

    def test_studios_unified_ai_controls_and_popovers(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        charts_html = (repo_root / "static" / "charts.html").read_text(encoding="utf-8")
        slides_css = (repo_root / "static" / "css" / "slides.css").read_text(encoding="utf-8")
        charts_css = (repo_root / "static" / "css" / "charts.css").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        charts_js = _read_charts_js_bundle(repo_root)
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        for token in (
            'id="btn-slides-ai-model-trigger"',
            'id="slides-ai-model-popover"',
            'id="btn-improve-ai-model-trigger"',
            'id="slide-improve-model-popover"',
            'id="btn-slides-ai-count-trigger"',
            'id="slides-ai-count-popover"',
            'id="btn-improve-ai-web"',
            'id="btn-improve-ai-think"',
            'value="auto"',
            'value="ilkor-1.5-flash-lite"',
            "studio-tool-pill",
        ):
            self.assertIn(token, slides_html)
        for hidden_id in ("slides-ai-model", "slide-improve-model", "slides-ai-count"):
            self.assertRegex(slides_html, rf'id="{hidden_id}"\s+class="hidden"')

        for token in (
            'id="btn-charts-ai-model-trigger"',
            'id="charts-ai-model-popover"',
            'value="auto"',
            'value="ilkor-1.5-flash-lite"',
            "studio-tool-pill",
        ):
            self.assertIn(token, charts_html)
        self.assertRegex(charts_html, r'id="charts-ai-model"\s+class="hidden"')

        css_color_re = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
        for css_text in (slides_css, charts_css):
            self.assertIsNone(css_color_re.search(css_text))
            self.assertIn(".studio-tool-pill", css_text)
            self.assertIn('.studio-tool-pill:not(.active):not(.is-active):not([aria-pressed="true"]):hover', css_text)
            self.assertIn(".studio-tool-pill.active:hover", css_text)
            self.assertIn('.studio-tool-pill[aria-pressed="true"]:hover', css_text)
            self.assertIn(".studio-model-popover", css_text)
            self.assertIn("z-index: 260;", css_text)
            self.assertIn(".studio-model-popover.hidden", css_text)
        self.assertIn(".studio-count-popover.hidden", slides_css)

        for js_text in (slides_js, charts_js):
            self.assertIn('fetch("/api/models")', js_text)
            self.assertIn("studio-model-option", js_text)
            self.assertIn('mode: isAutoMode ? "auto" : "manual"', js_text)

        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for txt in (slides_html, charts_html, slides_css, charts_css, slides_js, charts_js, i18n_js):
            self.assertIsNone(emoji_re.search(txt))

        for key in (
            "slides.ai_count_option",
            "slides.ai_model_popover_title",
            "slides.ai_count_popover_title",
            "slides.ai_model_auto_short",
            "slides.ai_model_flash_lite_short",
            "slides.ai_model_flash_short",
            "slides.ai_model_pro_short",
            "slides.ai_model_tier_auto",
            "slides.ai_model_tier_lite",
            "slides.ai_model_tier_fast",
            "slides.ai_model_tier_pro",
            "charts.ai_model_popover_title",
        ):
            self.assertEqual(i18n_js.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")

    def test_thinking_depth_profiles_and_split_thoughts_controls(self) -> None:
        from config import (
            THINKING_DEPTH_PROFILES,
            THINKING_LEVELS,
            get_thinking_depth_profile,
            normalize_thinking_level,
        )
        from backend.ollama_client import build_thinking_system_prefix, stream_chat_completion

        # 1. Валидация уровней глубины и профилей (auto по умолчанию, off -> auto)
        self.assertEqual(THINKING_LEVELS, ("auto", "low", "medium", "high"))
        self.assertEqual(normalize_thinking_level(None), "auto")
        self.assertEqual(normalize_thinking_level("off"), "auto")
        self.assertEqual(normalize_thinking_level("invalid_level"), "auto")
        self.assertEqual(normalize_thinking_level(" HIGH "), "high")
        self.assertEqual(THINKING_DEPTH_PROFILES["low"]["max_thinking_chars"], 2400)
        self.assertEqual(THINKING_DEPTH_PROFILES["medium"]["max_thinking_chars"], 7500)
        self.assertEqual(THINKING_DEPTH_PROFILES["high"]["max_thinking_chars"], 16000)
        self.assertEqual(get_thinking_depth_profile("unknown")["max_thinking_chars"], 7500)

        prefix_on_high = build_thinking_system_prefix(
            think_enabled=True,
            thinking_level="high",
            base_think_instruction="Используй <think>...</think>.",
        )
        self.assertNotIn("<think>", prefix_on_high)
        self.assertNotIn("<thinking>", prefix_on_high)
        self.assertNotIn("</thought>", prefix_on_high)
        self.assertIn("Глубокий", prefix_on_high)

        prefix_off_med = build_thinking_system_prefix(
            think_enabled=False,
            thinking_level="medium",
            base_think_instruction="Используй <think>...</think>.",
        )
        self.assertNotIn("<think>", prefix_off_med)
        self.assertIn("Средний", prefix_off_med)

        # 2. Ограничение длины потока размышлений для уровня low (2400 символов)
        class _DepthStreamClient(_FakeOllamaHttpClient):
            def __init__(self, raw_lines: list[str]) -> None:
                super().__init__()
                self._raw_lines = raw_lines

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                yield _FakeStreamResponse(200, lines=self._raw_lines)

        long_thought = "A" * 3500
        cap_client = _DepthStreamClient(
            [
                json.dumps({"message": {"role": "assistant", "thinking": long_thought, "content": ""}, "done": False}),
                json.dumps({"message": {"role": "assistant", "thinking": "", "content": "Итог"}, "done": False}),
                json.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"}),
            ]
        )

        async def _collect_capped(model_name: str):
            thoughts: list[str] = []
            answers: list[str] = []
            async for ch in stream_chat_completion(
                cap_client,
                model_name,
                [{"role": "user", "content": "тест"}],
                think=True,
                thinking_level="low",
            ):
                if ch["type"] == "token":
                    if ch.get("thinking"):
                        thoughts.append(ch["thinking"])
                    if ch.get("content"):
                        answers.append(ch["content"])
            return "".join(thoughts), "".join(answers)

        capped_thinking_pro, capped_answer_pro = asyncio.run(_collect_capped("ilkor-pro"))
        self.assertEqual(len(capped_thinking_pro), 2400)
        self.assertEqual(capped_answer_pro, "Итог")

        capped_thinking_flash, capped_answer_flash = asyncio.run(_collect_capped("ilkor-flash"))
        self.assertEqual(len(capped_thinking_flash), 450)
        self.assertEqual(capped_answer_flash, "Итог")

        # 3. End-to-end POST /api/chat: think + thinking_level (high / low / invalid fallback)
        depth_client = _DepthStreamClient(
            [
                '{"message":{"role":"assistant","thinking":"Разбор...","content":""},"done":false}',
                '{"message":{"role":"assistant","thinking":"","content":"Готово"},"done":false}',
                '{"message":{"role":"assistant","content":""},"done":true,"done_reason":"stop"}',
            ]
        )
        with TestClient(app) as client:
            app.state.http_client = depth_client
            self._register(client, "depth_admin_seed")
            user = self._register(client, "depth_tester")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Depth"}, headers=headers).json()["id"]

            r_high = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "high",
                    "message": "Проверь решение",
                },
                headers=headers,
            )
            self.assertEqual(r_high.status_code, 200)
            ev_high = parse_sse_events(r_high.text)
            meta_high = next(d for e, d in ev_high if e == "meta")
            done_high = next(d for e, d in ev_high if e == "done")
            self.assertIs(meta_high["thinking_enabled"], True)
            self.assertEqual(meta_high["thinking_level"], "high")
            self.assertEqual(done_high["thinking_level"], "high")
            sent_high = depth_client.recorded_streams[-1][1]
            self.assertIs(sent_high.get("think"), True)
            self.assertIn("Глубокий", sent_high["messages"][0]["content"])

            r_low_off = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": False,
                    "thinking_level": "low",
                    "message": "Краткий разбор без мыслей",
                },
                headers=headers,
            )
            self.assertEqual(r_low_off.status_code, 200)
            ev_low = parse_sse_events(r_low_off.text)
            meta_low = next(d for e, d in ev_low if e == "meta")
            done_low = next(d for e, d in ev_low if e == "done")
            self.assertIs(meta_low["thinking_enabled"], False)
            self.assertEqual(meta_low["thinking_level"], "low")
            self.assertEqual(done_low["thinking_level"], "low")
            sent_low = depth_client.recorded_streams[-1][1]
            self.assertIs(sent_low.get("think"), False)
            self.assertNotIn("<think>", sent_low["messages"][0]["content"])
            self.assertIn("Лёгкий", sent_low["messages"][0]["content"])
            self.assertFalse(any(e == "thinking" for e, _ in ev_low))

            r_invalid = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": False,
                    "thinking_level": "unknown_depth",
                    "message": "Фоллбэк",
                },
                headers=headers,
            )
            self.assertEqual(r_invalid.status_code, 200)
            ev_inv = parse_sse_events(r_invalid.text)
            meta_inv = next(d for e, d in ev_inv if e == "meta")
            self.assertEqual(meta_inv["requested_thinking_level"], "auto")
            self.assertEqual(meta_inv["thinking_level"], "low")
            # 3 запроса = 3 списания квоты flash (из 20 -> 17)
            done_inv = next(d for e, d in ev_inv if e == "done")
            self.assertEqual(done_inv["quota"]["models"]["ilkor-flash"]["remaining"], 17)

        # 4. Контракты UI, CSS, JS и i18n
        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        style_css = _read_base_css_bundle(repo_root)
        app_js = _read_app_js_bundle(repo_root)
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        for token in (
            'id="think-toggle-btn"',
            "thinking-toggle-btn",
            'id="thinking-depth-picker"',
            'id="thinking-depth-btn"',
            'id="thinking-depth-btn-label"',
            'id="thinking-depth-popover"',
        ):
            self.assertIn(token, index_html)

        for css_tok in (
            ".thinking-depth-badge",
            ".thinking-depth-popover",
            ".thinking-depth-popover.hidden",
            ".thinking-depth-btn.active:hover:not(:disabled)",
            ".thinking-toggle-btn.active:hover:not(:disabled)",
            "max-width: calc(100vw - 24px)",
        ):
            self.assertIn(css_tok, style_css)

        for js_tok in (
            "normalizeThinkingLevel",
            "selectThinkingLevel",
            "thinking-depth-badge",
            "thinking_level: state.thinkingLevel",
            "think: thinkingInfo.payloadValue",
        ):
            self.assertIn(js_tok, app_js)

        for key in (
            "composer.think",
            "thinking_depth.auto",
            "thinking_depth.label_auto",
            "thinking_depth.label_low",
            "thinking_depth.label_medium",
            "thinking_depth.label_high",
            "thinking_depth.popover_header",
            "thinking_depth.level_auto",
            "thinking_depth.badge_auto_detail",
            "thinking_depth.level_low",
            "thinking_depth.level_medium",
            "thinking_depth.level_high",
            "thinking_depth.desc_auto",
            "thinking_depth.desc_low",
            "thinking_depth.desc_medium",
            "thinking_depth.desc_high",
        ):
            self.assertEqual(i18n_js.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")
        self.assertNotIn("thinking_depth.level_off", i18n_js)
        self.assertIn('"composer.think": "Thoughts"', i18n_js)
        self.assertIn('"composer.think": "Мысли"', i18n_js)
        self.assertIn('"composer.think": "აზრები"', i18n_js)

    def test_thinking_limit_isolation_and_clean_answer_fallback(self) -> None:
        from backend.ollama_client import ThinkingStreamSplitter, strip_think_tags

        # 1. strip_think_tags и ThinkingStreamSplitter не пускают незакрытые/оборванные мысли в content
        self.assertEqual(strip_think_tags("<think>Секрет без закрытия"), "")
        self.assertEqual(strip_think_tags("Скрытая преамбула</think>\n\nГотовый ответ"), "Готовый ответ")

        splitter = ThinkingStreamSplitter(allow_thinking=True)
        t1, c1 = splitter.feed("", "Мысль без открывающего тега</think>\n\nЧистый текст")
        ft, fc = splitter.flush()
        self.assertIn("Мысль без открывающего тега", t1 + ft)
        self.assertEqual(c1 + fc, "Чистый текст")

        # 2. Сценарий исчерпания лимита глубины на фазе thinking с пустым content -> фоллбэк think=False
        class _TwoPhaseDepthClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                if json.get("think") is True:
                    yield _FakeStreamResponse(
                        200,
                        lines=[
                            _json_dump_line({"message": {"role": "assistant", "thinking": "М" * 3100, "content": ""}, "done": False}),
                            _json_dump_line({"message": {"role": "assistant", "thinking": "", "content": ""}, "done": True, "done_reason": "length"}),
                        ],
                    )
                else:
                    yield _FakeStreamResponse(
                        200,
                        lines=[
                            _json_dump_line({"message": {"role": "assistant", "content": "Чистый финальный ответ пользователю."}, "done": False}),
                            _json_dump_line({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"}),
                        ],
                    )

        def _json_dump_line(obj: dict) -> str:
            return json.dumps(obj, ensure_ascii=False)

        with TestClient(app) as client:
            app.state.http_client = _TwoPhaseDepthClient()
            self._register(client, "fb_admin_seed")
            user = self._register(client, "fb_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Fallback"}, headers=headers).json()["id"]

            resp = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "low",
                    "message": "Сложный расчёт",
                },
                headers=headers,
            )
            self.assertEqual(resp.status_code, 200)
            events = parse_sse_events(resp.text)
            thinking_text = "".join(d.get("content", "") for e, d in events if e == "thinking")
            answer_text = "".join(d.get("content", "") for e, d in events if e == "token")
            done_data = next(d for e, d in events if e == "done")

            self.assertIn("достигнут предел глубины", thinking_text)
            self.assertNotIn("токен", thinking_text.lower())
            self.assertEqual(answer_text, "Чистый финальный ответ пользователю.")
            self.assertNotIn("МММ", answer_text)
            self.assertNotIn("достигнут предел глубины", answer_text)
            self.assertIs(done_data["thinking_truncated"], True)
            self.assertIs(done_data["thinking_interrupted"], False)
            self.assertEqual(done_data["quota"]["models"]["ilkor-flash"]["remaining"], 19)

            streams = app.state.http_client.recorded_streams
            self.assertEqual(len(streams), 2)
            self.assertIs(streams[0][1].get("think"), True)
            self.assertIs(streams[1][1].get("think"), False)
            self.assertIn("М" * 100, streams[1][1]["messages"][-1]["content"])

            saved_chat = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            saved_msg_content = saved_chat["messages"][-1]["content"]
            self.assertIn("<think>", saved_msg_content)
            self.assertIn("достигнут предел глубины", saved_msg_content)
            self.assertTrue(saved_msg_content.endswith("Чистый финальный ответ пользователю."))

        # 3. Проверка JS splitThinkingAndContent и i18n без упоминания токенов
        repo_root = Path(__file__).resolve().parent.parent
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        app_text = _read_app_js_bundle(repo_root)
        for line in i18n_text.splitlines():
            if '"think.interrupted_limit"' in line:
                self.assertNotIn("токен", line.lower())
                self.assertNotIn("token", line.lower())
                self.assertNotIn("ტოკენ", line.lower())
        self.assertIn("достигнут предел глубины", i18n_text)
        self.assertIn("thinking_truncated", app_text)

    def test_thinking_cjk_stream_cleaning_and_final_box_heading(self) -> None:
        from backend.ollama_client import (
            ThinkingStreamSplitter,
            build_thinking_system_prefix,
            contains_cjk,
            sanitize_unexpected_cjk,
            strip_think_tags,
        )

        # 1. Требования языка и краткости в build_thinking_system_prefix (без XML-тегов)
        prefix = build_thinking_system_prefix(
            think_enabled=True,
            thinking_level="low",
            base_think_instruction="Думай в <think>...</think>.",
        )
        self.assertIn("CJK", prefix)
        self.assertIn("Thinking Process:", prefix)
        for forbidden_tag in ("<think>", "</think>", "<thinking>", "</thinking>", "<thought>", "</thought>"):
            self.assertNotIn(forbidden_tag, prefix.lower())

        # Изоляция <thinking>...</thinking> и <thought>...</thought> в парсерах
        self.assertEqual(
            strip_think_tags("<thinking>Скрытый план</thinking>\n\nЧистый ответ"),
            "Чистый ответ",
        )
        self.assertEqual(
            strip_think_tags("Скрытый хвост</thought>\n\nЧистый ответ"),
            "Чистый ответ",
        )
        splitter_syn = ThinkingStreamSplitter(allow_thinking=True)
        dt1, dc1 = splitter_syn.feed("", "<thi")
        dt2, dc2 = splitter_syn.feed("", "nking>Шаг А</thin")
        dt3, dc3 = splitter_syn.feed("", "king>\n\nФинальный текст")
        ft, fc = splitter_syn.flush()
        self.assertEqual(dt1 + dt2 + dt3 + ft, "Шаг А")
        self.assertEqual(dc1 + dc2 + dc3 + fc, "Финальный текст")

        # 2. Очистка иероглифов и китайской пунктуации (、 。 ， ！ ：)
        dirty_thought = "Думаю，нужно проверить、данные！好的，ответ：готов。"
        self.assertTrue(contains_cjk(dirty_thought))
        cleaned_thought = sanitize_unexpected_cjk(
            dirty_thought, user_message="Привет, проверь данные", collapse_spaces=True
        )
        self.assertFalse(contains_cjk(cleaned_thought))
        self.assertNotIn("好", cleaned_thought)
        self.assertNotIn("，", cleaned_thought)
        self.assertNotIn("、", cleaned_thought)
        self.assertNotIn("。", cleaned_thought)

        # 3. End-to-end POST /api/chat: очистка CJK + китайских знаков препинания в потоке thinking
        class _CjkThinkingClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                yield _FakeStreamResponse(
                    200,
                    lines=[
                        json_mod.dumps(
                            {
                                "message": {
                                    "role": "assistant",
                                    "thinking": "Анализирую，вопрос、приветствия好的！",
                                    "content": "",
                                },
                                "done": False,
                            },
                            ensure_ascii=False,
                        ),
                        json_mod.dumps(
                            {
                                "message": {
                                    "role": "assistant",
                                    "thinking": "",
                                    "content": "Привет！Чем помочь。",
                                },
                                "done": False,
                            },
                            ensure_ascii=False,
                        ),
                        '{"message":{"role":"assistant","content":""},"done":true,"done_reason":"stop","total_duration":2500000000}',
                    ],
                )

        json_mod = json
        with TestClient(app) as client:
            app.state.http_client = _CjkThinkingClient()
            self._register(client, "cjk_think_admin")
            user = self._register(client, "cjk_think_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "CleanThink"}, headers=headers).json()["id"]

            res = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-pro",
                    "think": True,
                    "thinking_level": "low",
                    "message": "дарова",
                },
                headers=headers,
            )
            self.assertEqual(res.status_code, 200)
            events = parse_sse_events(res.text)
            sse_thinking = "".join(d.get("content", "") for e, d in events if e == "thinking")
            sse_tokens = "".join(d.get("content", "") for e, d in events if e == "token")
            self.assertFalse(contains_cjk(sse_thinking))
            self.assertFalse(contains_cjk(sse_tokens))
            self.assertNotIn("好", sse_thinking)
            self.assertNotIn("，", sse_thinking)
            self.assertNotIn("、", sse_thinking)
            sent_sys = app.state.http_client.recorded_streams[0][1]["messages"][0]["content"]
            sent_user = app.state.http_client.recorded_streams[0][1]["messages"][-1]["content"]
            self.assertIn("короткая бытовая реплика", sent_sys)
            self.assertIn("русском языке", sent_user)

            saved_chat = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            self.assertFalse(contains_cjk(saved_chat["messages"][-1]["content"]))

        # 4. Контракты app.js и i18n.js по финальному заголовку блока мыслей
        repo_root = Path(__file__).resolve().parent.parent
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        app_text = _read_app_js_bundle(repo_root)
        for key in ("think.shortened_heading", "think.heading_timed"):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, f"Ключ {key} должен быть переведён на en, ru и ka")
            self.assertIn(key, app_text)
        self.assertIn('filter((step) => step && step.stage !== "generating")', app_text)
        self.assertIn("currentThinkingLevel()", app_text)
        self.assertIn("(?:think|thinking|thought)", app_text)

    def test_thinking_auto_default_and_trivial_limiter(self) -> None:
        from config import THINKING_LEVELS, TRIVIAL_THINK_MAX_CHARS, normalize_thinking_level
        from backend.ollama_client import (
            is_trivial_message,
            resolve_effective_thinking_level,
            stream_chat_completion,
        )

        # 1. Дефолтный уровень — auto; off и некорректные значения -> auto
        self.assertEqual(THINKING_LEVELS, ("auto", "low", "medium", "high"))
        self.assertEqual(normalize_thinking_level(None), "auto")
        self.assertEqual(normalize_thinking_level("off"), "auto")
        self.assertEqual(normalize_thinking_level("OFF"), "auto")
        self.assertEqual(normalize_thinking_level(""), "auto")
        self.assertEqual(TRIVIAL_THINK_MAX_CHARS, 450)

        # 2. Тривиальные реплики снижают даже ручной high до low + лимит ~450 символов
        for phrase in ("привет", "дарова", "здравствуй", "ку", "hi", "hello", "გამარჯობა", "спасибо", "ок", "thanks"):
            self.assertTrue(is_trivial_message(phrase), f"Ожидалось trivial=True для {phrase!r}")
            self.assertEqual(resolve_effective_thinking_level("high", phrase, "ilkor-flash"), "low")
            self.assertEqual(resolve_effective_thinking_level("medium", phrase, "ilkor-pro"), "low")

        for non_trivial in ("Реши 2+2", "```\nprint(1)\n```", "Почему небо голубое?"):
            self.assertFalse(is_trivial_message(non_trivial))

        # 3. Автоматическая классификация сложности при requested_level == "auto"
        self.assertEqual(resolve_effective_thinking_level("auto", "Столица Франции?"), "low")
        self.assertEqual(
            resolve_effective_thinking_level("auto", "Объясни, как работают декораторы в Python"),
            "medium",
        )
        self.assertEqual(
            resolve_effective_thinking_level(
                "auto",
                "```python\ndef solve(): pass\n```\nСпроектируй архитектуру и сравни алгоритмы",
            ),
            "high",
        )

        # 4. E2E: ручной high + «дарова» -> low, без «3–5 пунктов», лимит мыслей 450 символов, директива языка только в Ollama
        class _TrivialHighClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                yield _FakeStreamResponse(
                    200,
                    lines=[
                        {"message": {"role": "assistant", "thinking": "П" * 900, "content": ""}, "done": False},
                        {"message": {"role": "assistant", "thinking": "", "content": "Дарова! Чем помочь?"}, "done": False},
                        {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                    ],
                )

            async def _unused(self):
                pass

        # Заворачиваем dict-строки в json.dumps внутри stream
        class _JsonLineClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict, **kwargs):
                self.recorded_streams.append((url, json))
                import json as _j
                yield _FakeStreamResponse(
                    200,
                    lines=[
                        _j.dumps({"message": {"role": "assistant", "thinking": "П" * 900, "content": ""}, "done": False}, ensure_ascii=False),
                        _j.dumps({"message": {"role": "assistant", "thinking": "", "content": "Дарова! Чем помочь?"}, "done": False}, ensure_ascii=False),
                        _j.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"}, ensure_ascii=False),
                    ],
                )

        # Проверка прямого стрима stream_chat_completion с high + тривиальной репликой
        async def _run_direct():
            chunks = []
            async for item in stream_chat_completion(
                _JsonLineClient(),
                "ilkor-flash",
                [{"role": "user", "content": "дарова"}],
                think=True,
                thinking_level="high",
            ):
                if item["type"] == "token" and item.get("thinking"):
                    chunks.append(item["thinking"])
            return "".join(chunks)

        self.assertEqual(len(asyncio.run(_run_direct())), 450)

        with TestClient(app) as client:
            app.state.http_client = _JsonLineClient()
            self._register(client, "triv_admin")
            user = self._register(client, "triv_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Trivial"}, headers=headers).json()["id"]

            r = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "high",
                    "message": "дарова",
                },
                headers=headers,
            )
            self.assertEqual(r.status_code, 200)
            evs = parse_sse_events(r.text)
            meta_ev = next(d for e, d in evs if e == "meta")
            self.assertEqual(meta_ev["requested_thinking_level"], "high")
            self.assertEqual(meta_ev["effective_thinking_level"], "low")
            self.assertEqual(meta_ev["thinking_level"], "low")
            self.assertIs(meta_ev["thinking_enabled"], False)

            sent_payload = app.state.http_client.recorded_streams[0][1]
            self.assertIs(sent_payload["think"], False)
            sent_sys = sent_payload["messages"][0]["content"]
            sent_usr = sent_payload["messages"][-1]["content"]
            self.assertNotIn("3–5 пунктов", sent_sys)
            self.assertIn("дружелюбно и лаконично", sent_sys)
            self.assertEqual(sent_usr, "дарова")

            # В БД сохраняется исходное сообщение пользователя без внутренней директивы
            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            user_msgs = [m for m in saved["messages"] if m["role"] == "user"]
            self.assertEqual(user_msgs[-1]["content"], "дарова")

            # Авто-сложный запрос -> high, think=True и чистый русский языковой суффикс без латиницы
            r_auto_hi = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "auto",
                    "message": "```python\ndef foo(): pass\n```\nСпроектируй архитектуру и выполни пошаговый разбор",
                },
                headers=headers,
            )
            self.assertEqual(r_auto_hi.status_code, 200)
            evs_hi = parse_sse_events(r_auto_hi.text)
            meta_hi = next(d for e, d in evs_hi if e == "meta")
            self.assertEqual(meta_hi["requested_thinking_level"], "auto")
            self.assertEqual(meta_hi["effective_thinking_level"], "high")
            self.assertIs(meta_hi["thinking_enabled"], True)

            sent_hi = app.state.http_client.recorded_streams[-1][1]
            self.assertIs(sent_hi["think"], True)
            sent_hi_usr = sent_hi["messages"][-1]["content"]
            self.assertIn("[Внутренние рассуждения и ответ пиши строго на русском языке.]", sent_hi_usr)
            self.assertIsNone(re.search(r"[A-Za-z]", sent_hi_usr.rsplit("\n\n", 1)[-1]))

        # 5. UI, i18n и CSS-проверки
        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        app_js = _read_app_js_bundle(repo_root)
        style_css = _read_base_css_bundle(repo_root)

        self.assertIn('data-i18n="thinking_depth.label_auto"', index_html)
        self.assertNotIn('data-thinking-level="off"', index_html)
        self.assertIn('THINKING_DEPTH_OPTIONS = ["auto", "low", "medium", "high"]', app_js)
        self.assertEqual(i18n_js.count('"thinking_depth.auto"'), 3)
        self.assertIn('.thinking-depth-badge[data-level="auto"]', style_css)

    def test_stream_timeout_and_trivial_flash_no_think(self):
        """Проверяет таймаут 180с, think=False на тривиальных репликах и штатное завершение SSE при обрыве."""
        import config
        from backend.ollama_client import build_user_think_language_suffix

        self.assertGreaterEqual(float(config.OLLAMA_TIMEOUT), 180.0)
        self.assertEqual(float(config.STREAM_READ_TIMEOUT_SECONDS), 180.0)

        ru_suffix = build_user_think_language_suffix("Объясни алгоритм Дейкстры")
        self.assertEqual(ru_suffix, "[Внутренние рассуждения и ответ пиши строго на русском языке.]")
        self.assertIsNone(re.search(r"[A-Za-z]", ru_suffix))

        class _MidStreamDropClient:
            def __init__(self, exc_factory):
                self.exc_factory = exc_factory
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}, kwargs.get("timeout")))
                exc_factory = self.exc_factory

                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        yield json_lib.dumps(
                            {
                                "message": {"role": "assistant", "content": "Начало ответа "},
                                "done": False,
                            },
                            ensure_ascii=False,
                        )
                        raise exc_factory()

                yield _Resp()

        json_lib = json

        with TestClient(app) as client:
            self._register(client, "drop_admin")
            user = self._register(client, "drop_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Stream drop"}, headers=headers).json()["id"]

            # 1. Имитация httpx.ReadTimeout в середине стрима (и проверка timeout.read == 180.0)
            drop_client = _MidStreamDropClient(lambda: httpx.ReadTimeout("read timed out"))
            app.state.http_client = drop_client

            r1 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": False,
                    "message": "дарова",
                },
                headers=headers,
            )
            self.assertEqual(r1.status_code, 200)
            evs1 = parse_sse_events(r1.text)
            tok1 = "".join(d.get("content", "") for e, d in evs1 if e == "token")
            done1 = next(d for e, d in evs1 if e == "done")
            self.assertEqual(tok1, "Начало ответа ")
            self.assertEqual(done1["done_reason"], "interrupted")
            self.assertIs(done1["interrupted"], True)

            _, sent_body1, sent_timeout1 = drop_client.recorded_streams[-1]
            self.assertIs(sent_body1["think"], False)
            self.assertEqual(sent_timeout1.read, 180.0)
            self.assertEqual(sent_timeout1.connect, 10.0)

            # 2. Имитация httpx.RemoteProtocolError в середине стрима в режиме auto на тривиальной реплике
            drop_client2 = _MidStreamDropClient(
                lambda: httpx.RemoteProtocolError("peer closed connection without sending complete message body")
            )
            app.state.http_client = drop_client2
            r2 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "auto",
                    "think": True,
                    "thinking_level": "auto",
                    "message": "привет",
                },
                headers=headers,
            )
            self.assertEqual(r2.status_code, 200)
            evs2 = parse_sse_events(r2.text)
            done2 = next(d for e, d in evs2 if e == "done")
            self.assertIs(done2["interrupted"], True)
            self.assertEqual(done2["done_reason"], "interrupted")
            self.assertIs(drop_client2.recorded_streams[-1][1]["think"], False)

            # 3. Прямое исключение httpx.ReadTimeout из stream_chat_completion также ловится event_generator
            async def _failing_stream(*args, **kwargs):
                yield {"type": "token", "thinking": "", "content": "Частичный текст"}
                raise httpx.ReadTimeout("simulated direct ReadTimeout")

            with patch("backend.routes.chat.stream_chat_completion", side_effect=_failing_stream):
                r3 = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat_id,
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "think": False,
                        "message": "Расскажи про HTTP",
                    },
                    headers=headers,
                )
            self.assertEqual(r3.status_code, 200)
            evs3 = parse_sse_events(r3.text)
            tok3 = "".join(d.get("content", "") for e, d in evs3 if e == "token")
            done3 = next(d for e, d in evs3 if e == "done")
            self.assertEqual(tok3, "Частичный текст")
            self.assertIs(done3["interrupted"], True)
            self.assertEqual(done3["done_reason"], "interrupted")

            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            assistant_msgs = [m for m in saved["messages"] if m["role"] == "assistant"]
            self.assertGreaterEqual(len(assistant_msgs), 3)
            self.assertEqual(assistant_msgs[-1]["content"], "Частичный текст")

    def test_flash_compact_thinking_limits_and_interrupted_think_fallback(self):
        """Проверяет лимиты мыслей 1.5 Flash (450/1100/1800) и авто-фоллбэк think=False при обрыве во время мыслей."""
        from config import FLASH_THINKING_MAX_CHARS, get_thinking_depth_profile
        from backend.ollama_client import build_thinking_system_prefix, stream_chat_completion

        self.assertEqual(FLASH_THINKING_MAX_CHARS, {"low": 450, "medium": 1100, "high": 1800})
        for lvl, expected_cap in (("low", 450), ("medium", 1100), ("high", 1800)):
            prof_flash = get_thinking_depth_profile(lvl, "ilkor-flash")
            self.assertEqual(prof_flash["max_thinking_chars"], expected_cap)
            prefix = build_thinking_system_prefix(
                think_enabled=True,
                thinking_level=lvl,
                base_think_instruction="Длинная базовая инструкция которая не должна попадать в 1.5 Flash",
                user_text="Сравни два алгоритма сортировки",
                model_id="ilkor-flash",
            )
            self.assertLess(len(prefix), 220)
            self.assertNotIn("СТРОГОЕ ПРАВИЛО", prefix)
            self.assertNotIn("Длинная базовая инструкция", prefix)

        class _FlashCapClient:
            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        yield json_lib.dumps(
                            {
                                "message": {"role": "assistant", "thinking": "М" * 3000, "content": ""},
                                "done": False,
                            },
                            ensure_ascii=False,
                        )
                        yield json_lib.dumps(
                            {
                                "message": {"role": "assistant", "thinking": "", "content": "Ответ"},
                                "done": False,
                            },
                            ensure_ascii=False,
                        )
                        yield json_lib.dumps(
                            {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                            ensure_ascii=False,
                        )

                yield _Resp()

        json_lib = json
        for lvl, expected_cap in (("low", 450), ("medium", 1100), ("high", 1800)):
            async def _collect_for_level(level_name: str):
                th = []
                ans = []
                async for ch in stream_chat_completion(
                    _FlashCapClient(),
                    "ilkor-flash",
                    [{"role": "user", "content": "Сложная задача по архитектуре и алгоритмам сортировки"}],
                    think=True,
                    thinking_level=level_name,
                ):
                    if ch["type"] == "token":
                        if ch.get("thinking"):
                            th.append(ch["thinking"])
                        if ch.get("content"):
                            ans.append(ch["content"])
                return "".join(th), "".join(ans)

            th_txt, ans_txt = asyncio.run(_collect_for_level(lvl))
            self.assertLessEqual(len(th_txt), expected_cap)
            self.assertEqual(len(th_txt), expected_cap)
            self.assertEqual(ans_txt, "Ответ")

        # 2. Обрыв стрима во время фазы мыслей (до появления ответа) -> авто-фоллбэк think=False
        class _ThinkDropThenFallbackClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))
                is_think = bool((json or {}).get("think"))

                class _DropDuringThinkResp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        if is_think:
                            yield json_lib.dumps(
                                {
                                    "message": {
                                        "role": "assistant",
                                        "thinking": "Анализирую этапы решения...",
                                        "content": "",
                                    },
                                    "done": False,
                                },
                                ensure_ascii=False,
                            )
                            raise httpx.RemoteProtocolError("proxy dropped connection mid-thinking")
                        else:
                            yield json_lib.dumps(
                                {
                                    "message": {
                                        "role": "assistant",
                                        "content": "Готовый ответ после авто-фоллбэка.",
                                    },
                                    "done": False,
                                },
                                ensure_ascii=False,
                            )
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                                ensure_ascii=False,
                            )

                yield _DropDuringThinkResp()

        with TestClient(app) as client:
            fb_client = _ThinkDropThenFallbackClient()
            app.state.http_client = fb_client
            self._register(client, "flash_fb_admin")
            user = self._register(client, "flash_fb_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "ThinkDrop"}, headers=headers).json()["id"]

            r = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "medium",
                    "message": "Объясни разницу между процессом и потоком в ОС",
                },
                headers=headers,
            )
            self.assertEqual(r.status_code, 200)
            events = parse_sse_events(r.text)
            thinking_out = "".join(d.get("content", "") for e, d in events if e == "thinking")
            answer_out = "".join(d.get("content", "") for e, d in events if e == "token")
            done_ev = next(d for e, d in events if e == "done")

            self.assertIn("Анализирую этапы решения", thinking_out)
            self.assertEqual(answer_out, "Готовый ответ после авто-фоллбэка.")
            self.assertIs(done_ev["interrupted"], False)
            self.assertEqual(done_ev["done_reason"], "stop")
            self.assertIs(done_ev["thinking_interrupted"], False)
            self.assertEqual(len(fb_client.recorded_streams), 2)
            self.assertIs(fb_client.recorded_streams[0][1]["think"], True)
            self.assertIs(fb_client.recorded_streams[1][1]["think"], False)

            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            assistant_msgs = [m for m in saved["messages"] if m["role"] == "assistant"]
            self.assertIn("Готовый ответ после авто-фоллбэка.", assistant_msgs[-1]["content"])

            # 3. Непредвиденный сбой парсера/генератора внутри event_generator всегда закрывает SSE событием done
            with patch("backend.routes.chat.stream_chat_completion", side_effect=RuntimeError("unexpected parser crash")):
                r_err = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat_id,
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "think": False,
                        "message": "Проверка терминального done при исключении",
                    },
                    headers=headers,
                )
            self.assertEqual(r_err.status_code, 200)
            err_events = parse_sse_events(r_err.text)
            self.assertTrue(any(e == "error" for e, _ in err_events))
            self.assertTrue(any(e == "done" and d.get("done_reason") == "error" for e, d in err_events))

        # 4. Фронтенд и i18n: нет сырого "network error", есть локализация на 3 языках
        repo_root = Path(__file__).resolve().parent.parent
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        app_js = _read_app_js_bundle(repo_root)
        self.assertEqual(i18n_js.count('"error.stream_connection_lost"'), 3)
        self.assertIn("error.stream_connection_lost", app_js)

    def test_custom_404_page_for_html_and_json_for_api(self):
        """Проверяет выдачу static/404.html для несуществующих страниц и JSON 404 для /api/."""
        with TestClient(app) as client:
            r_page = client.get("/nonexistent-page-404")
            self.assertEqual(r_page.status_code, 404)
            self.assertIn("text/html", r_page.headers.get("content-type", ""))
            self.assertIn('class="not-found-code"', r_page.text)
            self.assertIn('href="/"', r_page.text)
            self.assertIn('href="/slides"', r_page.text)
            self.assertIn('href="/charts"', r_page.text)
            self.assertIn("ilkor_theme", r_page.text)
            self.assertIn("ilkor_lang", r_page.text)

            r_json_accept = client.get(
                "/nonexistent-page-404",
                headers={"Accept": "application/json"},
            )
            self.assertEqual(r_json_accept.status_code, 404)
            self.assertIn("application/json", r_json_accept.headers.get("content-type", ""))
            self.assertIn("detail", r_json_accept.json())

            r_api = client.get("/api/nonexistent-endpoint")
            self.assertEqual(r_api.status_code, 404)
            self.assertIn("application/json", r_api.headers.get("content-type", ""))
            self.assertEqual(r_api.json().get("detail"), "Not Found")

        repo_root = Path(__file__).resolve().parent.parent
        page_404 = (repo_root / "static" / "404.html").read_text(encoding="utf-8")
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        style_css = _read_base_css_bundle(repo_root)

        for key in (
            "not_found.page_title",
            "not_found.badge",
            "not_found.heading",
            "not_found.description",
            "not_found.back_to_chat",
            "not_found.go_slides",
            "not_found.go_charts",
        ):
            self.assertEqual(i18n_js.count(f'"{key}"'), 3, f"Ключ {key} должен быть на en, ru и ka")
            self.assertIn(key, page_404)

        css_404_tail = style_css.split("404 NOT FOUND PAGE", 1)[1]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css_404_tail))

    def test_sse_heartbeat_keepalive_and_flash_lightweight_system_prompt(self):
        """Проверяет SSE keep-alive ': ping\\n\\n' при задержке >3с и облегчённый системный промпт 1.5 Flash."""
        import backend.routes.chat as chat_route

        self.assertEqual(chat_route.SSE_HEARTBEAT_INTERVAL_SECONDS, 3.0)
        self.assertEqual(chat_route.SSE_KEEPALIVE_COMMENT, ": ping\n\n")

        class _SlowFirstChunkClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))

                class _SlowResp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        await asyncio.sleep(3.25)
                        yield json_lib.dumps(
                            {
                                "message": {
                                    "role": "assistant",
                                    "thinking": "Короткий план.",
                                    "content": "Готово после паузы.",
                                },
                                "done": False,
                            },
                            ensure_ascii=False,
                        )
                        yield json_lib.dumps(
                            {
                                "message": {"role": "assistant", "content": ""},
                                "done": True,
                                "done_reason": "stop",
                            },
                            ensure_ascii=False,
                        )

                yield _SlowResp()

        json_lib = json
        with TestClient(app) as client:
            hb_client = _SlowFirstChunkClient()
            app.state.http_client = hb_client
            self._register(client, "hb_admin")
            user = self._register(client, "hb_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Heartbeat"}, headers=headers).json()["id"]

            r = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "medium",
                    "message": "Объясни принцип работы event loop в Python",
                },
                headers=headers,
            )
            self.assertEqual(r.status_code, 200)
            self.assertIn(": ping\n\n", r.text)

            evs = parse_sse_events(r.text)
            tok = "".join(d.get("content", "") for e, d in evs if e == "token")
            done_ev = next(d for e, d in evs if e == "done")
            self.assertEqual(tok, "Готово после паузы.")
            self.assertEqual(done_ev["done_reason"], "stop")
            self.assertIs(done_ev["interrupted"], False)

            sent_sys = hb_client.recorded_streams[0][1]["messages"][0]["content"]
            self.assertLess(len(sent_sys), 420)
            self.assertIn("Ilkor AI 1.5 Flash", sent_sys)
            self.assertIn("CJK", sent_sys)
            self.assertIn("Кратко наметь решение в 2–3 предложениях", sent_sys)
            self.assertNotIn("STRICT LANGUAGE RULE", sent_sys)

    def test_think_num_predict_budget_and_flash_prompt_language_rule(self):
        """Проверяет увеличенный num_predict при think=True и запрет Thinking Process в build_flash_think_system_prompt."""
        from config import OLLAMA_BASE_NUM_PREDICT, OLLAMA_THINK_EXTRA_NUM_PREDICT, OLLAMA_THINK_NUM_PREDICT
        from backend.ollama_client import build_flash_think_system_prompt, stream_chat_completion

        self.assertGreaterEqual(OLLAMA_THINK_EXTRA_NUM_PREDICT, 1536)
        self.assertGreaterEqual(OLLAMA_THINK_NUM_PREDICT, OLLAMA_BASE_NUM_PREDICT + 1536)
        self.assertGreaterEqual(OLLAMA_THINK_NUM_PREDICT, 4096)

        prompt_flash = build_flash_think_system_prompt(
            thinking_level="high",
            user_text="Напиши сервер на FastAPI",
        )
        self.assertLess(len(prompt_flash), 420)
        self.assertIn("Внутренние рассуждения", prompt_flash)
        self.assertIn("языке сообщения пользователя", prompt_flash)
        self.assertIn("Thinking Process:", prompt_flash)
        self.assertIn("CJK", prompt_flash)

        recorded_options = []

        class _OptionsCaptureClient:
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                recorded_options.append((bool((json or {}).get("think")), (json or {}).get("options") or {}))

                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        yield json_lib.dumps(
                            {"message": {"role": "assistant", "content": "OK"}, "done": True, "done_reason": "stop"},
                            ensure_ascii=False,
                        )

                yield _Resp()

        json_lib = json

        async def _run_calls():
            async for _ in stream_chat_completion(
                _OptionsCaptureClient(),
                "ilkor-flash",
                [{"role": "user", "content": "Реализуй бинарный поиск на Python с подробным кодом"}],
                think=True,
                thinking_level="medium",
            ):
                pass
            async for _ in stream_chat_completion(
                _OptionsCaptureClient(),
                "ilkor-flash",
                [{"role": "user", "content": "Реализуй бинарный поиск на Python"}],
                think=False,
                thinking_level="low",
            ):
                pass

        asyncio.run(_run_calls())
        self.assertEqual(len(recorded_options), 2)
        think_flag, think_opts = recorded_options[0]
        no_think_flag, no_think_opts = recorded_options[1]
        self.assertIs(think_flag, True)
        self.assertIs(no_think_flag, False)
        self.assertEqual(think_opts["num_predict"], OLLAMA_THINK_NUM_PREDICT)
        self.assertGreaterEqual(think_opts["num_predict"], 4096)
        self.assertNotIn("num_predict", no_think_opts)

    def test_sse_newline_preservation_and_flash_auto_temperature(self):
        """Проверяет 100% сохранение переносов строк/отступов в коде, think=False в auto и temperature=0.35 для 1.5 Flash."""
        from backend.ollama_client import ThinkingStreamSplitter

        sample_code = "def main():\n    print(1)\n\nif __name__ == '__main__':\n    main()\n"
        fenced_code = f"```python\n{sample_code}```"
        token_chunks = [
            "```python",
            "\n",
            "def main():",
            "\n",
            "    ",
            "print(1)",
            "\n\n",
            "if __name__ == '__main__':",
            "\n",
            "    ",
            "main()",
            "\n",
            "```",
        ]

        # 1. ThinkingStreamSplitter: каждый отдельный токен \n и отступ сохраняются без склеивания
        splitter = ThinkingStreamSplitter(allow_thinking=True)
        out_parts = []
        for tok in token_chunks:
            _, c_delta = splitter.feed("", tok)
            if c_delta:
                out_parts.append(c_delta)
        _, f_c = splitter.flush()
        if f_c:
            out_parts.append(f_c)
        self.assertEqual("".join(out_parts), fenced_code)
        self.assertEqual("".join(out_parts).splitlines(), fenced_code.splitlines())

        # И с прямым многострочным блоком sample_code без ограждения
        splitter_plain = ThinkingStreamSplitter(allow_thinking=False)
        plain_parts = []
        for tok in ["def main():", "\n", "    print(1)", "\n", "\n", "if __name__ == '__main__':", "\n", "    main()", "\n"]:
            _, c_delta = splitter_plain.feed("", tok)
            if c_delta:
                plain_parts.append(c_delta)
        _, f_plain = splitter_plain.flush()
        if f_plain:
            plain_parts.append(f_plain)
        self.assertEqual("".join(plain_parts), sample_code)

        # 2. End-to-end SSE-стрим через POST /api/chat: \n и пробелы-отступы доходят 1-в-1, плюс проверка auto -> think=False и temperature=0.35
        class _CodeStreamClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))

                class _CodeResp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        for tok in token_chunks:
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": tok}, "done": False},
                                ensure_ascii=False,
                            )
                        yield json_lib.dumps(
                            {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                            ensure_ascii=False,
                        )

                yield _CodeResp()

        json_lib = json
        with TestClient(app) as client:
            code_client = _CodeStreamClient()
            app.state.http_client = code_client
            self._register(client, "nl_admin")
            user = self._register(client, "nl_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "Newlines"}, headers=headers).json()["id"]

            # 1.5 Flash в режиме auto + thinking_level="auto" -> think=False, temperature=0.35
            r_auto = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "thinking_level": "auto",
                    "message": "Напиши пример программы на Python с main()",
                },
                headers=headers,
            )
            self.assertEqual(r_auto.status_code, 200)
            evs = parse_sse_events(r_auto.text)
            sse_answer = "".join(d.get("content", "") for e, d in evs if e == "token")
            self.assertEqual(sse_answer, fenced_code)
            self.assertIn(sample_code, sse_answer)

            sent_auto = code_client.recorded_streams[-1][1]
            self.assertIs(sent_auto["think"], False)
            self.assertEqual(sent_auto["options"].get("temperature"), 0.35)

            # Явный выбор уровня глубины (medium) включает think=True для 1.5 Flash при сохранении temperature=0.35
            r_explicit = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "thinking_level": "medium",
                    "message": "Напиши пример программы на Python с main() и объясни",
                },
                headers=headers,
            )
            self.assertEqual(r_explicit.status_code, 200)
            sent_exp = code_client.recorded_streams[-1][1]
            self.assertIs(sent_exp["think"], True)
            self.assertEqual(sent_exp["options"].get("temperature"), 0.35)

            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            assistant_msgs = [m for m in saved["messages"] if m["role"] == "assistant"]
            self.assertIn(sample_code, assistant_msgs[0]["content"])

        # 3. Клиентский парсер app.js принимает content и text дословно без обрезки
        repo_root = Path(__file__).resolve().parent.parent
        app_js = _read_app_js_bundle(repo_root)
        self.assertIn("parsed.data.content ?? parsed.data.text", app_js)

    def test_studios_thinking_depth_controls_and_backend_limits(self):
        """Проверяет управление глубиной размышлений и блок «Мысли» в /slides и /charts."""
        repo_root = Path(__file__).resolve().parent.parent
        slides_html = (repo_root / "static" / "slides.html").read_text(encoding="utf-8")
        charts_html = (repo_root / "static" / "charts.html").read_text(encoding="utf-8")
        slides_js = _read_slides_js_bundle(repo_root)
        charts_js = _read_charts_js_bundle(repo_root)
        style_css = _read_base_css_bundle(repo_root)
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        # 1. HTML-элементы управления глубиной размышлений и блока «Мысли» в обеих студиях
        for token in (
            'id="btn-slides-thinking-depth"',
            'id="slides-ai-thinking-depth-popover"',
            'id="slides-ai-thinking-box"',
            'id="btn-improve-thinking-depth"',
            'id="slide-improve-thinking-depth-popover"',
            'id="slide-improve-thinking-box"',
            'data-i18n="thinking_depth.label_auto"',
            'data-i18n="think.heading"',
        ):
            self.assertIn(token, slides_html)

        for token in (
            'id="btn-charts-thinking-depth"',
            'id="charts-thinking-depth-popover"',
            'id="charts-ai-thinking-box"',
            'data-i18n="thinking_depth.label_auto"',
            'data-i18n="think.heading"',
        ):
            self.assertIn(token, charts_html)

        for html_src in (slides_html, charts_html):
            self.assertIn("M12 5a3 3 0 1 0-5.997.125", html_src)
            self.assertIn("M15.09 14c.18-.98.65-1.74", html_src)
            self.assertIn("thinking-depth-btn", html_src)
            self.assertIn("thinking-depth-chevron", html_src)

        # 2. JS-логика в slides.js и charts.js
        for js_src in (slides_js, charts_js):
            self.assertIn('THINKING_DEPTH_OPTIONS = ["auto", "low", "medium", "high"]', js_src)
            self.assertIn("btn.dataset.thinkingLevel = opt", js_src)
            self.assertIn('btn.setAttribute("role", "option")', js_src)
            self.assertIn("thinking-depth-option-check", js_src)
            self.assertIn("thinking_level: thinkingLevel", js_src)
            self.assertIn("updateStudioThinkingBox", js_src)
            self.assertIn('parsed.event === "thinking"', js_src)
            self.assertIn('parsed.event === "done"', js_src)

        self.assertIn("ilkor_charts_ai_thinking_level_v1", charts_js)
        self.assertIn("ilkor_slides_ai_thinking_level_v1", slides_js)

        # 3. Гигиена CSS, порядок переопределения .studio-depth-popover и симметричные переводы
        studio_css_slice = style_css.split(".studio-thinking-box", 1)[1].split(".search-status-line", 1)[0]
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", studio_css_slice))
        self.assertIn(".thinking-depth-popover.studio-depth-popover", style_css)
        self.assertGreater(
            style_css.index(".thinking-depth-popover.studio-depth-popover"),
            style_css.index(".thinking-depth-popover {"),
        )
        for key in ("thinking_depth.label_auto", "thinking_depth.level_high", "think.heading", "think.shortened_heading"):
            self.assertEqual(i18n_js.count(f'"{key}"'), 3)

        # 4. Бэкенд /api/chat для студийных запросов (1.5 Flash auto/low/medium/high и 1.0 Pro auto)
        class _StudioDepthClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))

                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        yield json_lib.dumps(
                            {
                                "message": {
                                    "role": "assistant",
                                    "thinking": "Р" * 2000,
                                    "content": '{"title":"Demo",\n"chart_type":"bar"}',
                                },
                                "done": False,
                            },
                            ensure_ascii=False,
                        )
                        yield json_lib.dumps(
                            {
                                "message": {"role": "assistant", "content": ""},
                                "done": True,
                                "done_reason": "stop",
                                "total_duration": 1500000000,
                            },
                            ensure_ascii=False,
                        )

                yield _Resp()

        json_lib = json
        with TestClient(app) as client:
            studio_client = _StudioDepthClient()
            app.state.http_client = studio_client
            self._register(client, "studio_depth_admin")
            user = self._register(client, "studio_depth_user")
            headers = self._auth_headers(user["token"])

            # Flash + auto -> think=False
            r_flash_auto = client.post(
                "/api/chat",
                json={
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "incognito": True,
                    "thinking_level": "auto",
                    "message": "Build a clean sales chart JSON for Q1-Q4 metrics",
                },
                headers=headers,
            )
            self.assertEqual(r_flash_auto.status_code, 200)
            self.assertIs(studio_client.recorded_streams[-1][1]["think"], False)

            # Flash + low / medium / high -> think=True, лимит <= 450 / 1100 / 1800, num_predict=4096
            for lvl, cap in (("low", 450), ("medium", 1100), ("high", 1800)):
                r_flash_lvl = client.post(
                    "/api/chat",
                    json={
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "incognito": True,
                        "thinking_level": lvl,
                        "message": "Generate a 6-slide presentation JSON on AI infrastructure",
                    },
                    headers=headers,
                )
                self.assertEqual(r_flash_lvl.status_code, 200)
                sent = studio_client.recorded_streams[-1][1]
                self.assertIs(sent["think"], True)
                self.assertEqual(sent["options"].get("num_predict"), 4096)

                evs = parse_sse_events(r_flash_lvl.text)
                think_txt = "".join(d.get("content", "") for e, d in evs if e == "thinking")
                tok_txt = "".join(d.get("content", "") for e, d in evs if e == "token")
                done_ev = next(d for e, d in evs if e == "done")
                self.assertIn("достигнут предел глубины", think_txt)
                self.assertEqual(tok_txt, '{"title":"Demo",\n"chart_type":"bar"}')
                self.assertIs(done_ev["thinking_truncated"], True)
                self.assertEqual(done_ev["thinking_level"], lvl)
                # Основной текст мыслей до пометки обрезан точно по лимиту cap
                core_thought = think_txt.split("\n\n", 1)[0]
                self.assertEqual(len(core_thought), cap)

            # Pro + auto -> think=True и num_predict=4096
            r_pro_auto = client.post(
                "/api/chat",
                json={
                    "mode": "manual",
                    "model": "ilkor-pro",
                    "incognito": True,
                    "thinking_level": "auto",
                    "message": "Generate a detailed financial analysis presentation JSON",
                },
                headers=headers,
            )
            self.assertEqual(r_pro_auto.status_code, 200)
            sent_pro = studio_client.recorded_streams[-1][1]
            self.assertIs(sent_pro["think"], True)
            self.assertEqual(sent_pro["options"].get("num_predict"), 4096)

    def test_thinking_truncation_grace_stop_empty_guard_and_frontend_abort_sync(self) -> None:
        """Проверяет досрочный выход при зацикливании мыслей, защиту от пустого блока thinking, abort в студиях и синхронизацию."""
        from backend.ollama_client import stream_chat_completion

        # 1. Зацикленный поток мыслей без content завершается сразу после post-truncate grace-окна (не читает бесконечный хвост)
        consumed_lines = {"count": 0}

        class _RunawayThinkClient:
            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        for i in range(40):
                            consumed_lines["count"] += 1
                            yield json_lib.dumps(
                                {
                                    "message": {"role": "assistant", "thinking": "А" * 200, "content": ""},
                                    "done": False,
                                },
                                ensure_ascii=False,
                            )
                        yield json_lib.dumps(
                            {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                            ensure_ascii=False,
                        )

                yield _Resp()

        json_lib = json

        async def _run_runaway():
            out = []
            async for ch in stream_chat_completion(
                _RunawayThinkClient(),
                "ilkor-flash",
                [{"role": "user", "content": "Сложный архитектурный разбор микросервисов и баз данных"}],
                think=True,
                thinking_level="low",  # max_thinking_chars = 450, grace = 600 -> break вокруг 6-го чанка
            ):
                out.append(ch)
            return out

        runaway_chunks = asyncio.run(_run_runaway())
        done_chunk = next(c for c in runaway_chunks if c["type"] == "done")
        self.assertLess(consumed_lines["count"], 12)
        self.assertIs(done_chunk["thinking_truncated"], True)
        self.assertEqual(done_chunk["done_reason"], "length")
        self.assertIs(done_chunk["thinking_unclosed"], True)

        # 2. Пустые/пробельные чанки thinking не создают пустой блок <think>, но при пустом ответе запускают fallback think=False
        class _WhitespaceThinkingClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "FLASH_THINK"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))
                is_think = bool((json or {}).get("think"))

                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        if is_think:
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "thinking": "   \n  ", "content": ""}, "done": False},
                                ensure_ascii=False,
                            )
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "length"},
                                ensure_ascii=False,
                            )
                        else:
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": "Чистый ответ после фоллбэка."}, "done": False},
                                ensure_ascii=False,
                            )
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                                ensure_ascii=False,
                            )

                yield _Resp()

        with TestClient(app) as client:
            ws_client = _WhitespaceThinkingClient()
            app.state.http_client = ws_client
            self._register(client, "ws_think_admin")
            user = self._register(client, "ws_think_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "EmptyThink"}, headers=headers).json()["id"]

            r = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "think": True,
                    "thinking_level": "medium",
                    "message": "Объясни подробно работу индексов B-Tree в PostgreSQL",
                },
                headers=headers,
            )
            self.assertEqual(r.status_code, 200)
            events = parse_sse_events(r.text)
            think_ev_text = "".join(d.get("content", "") for e, d in events if e == "thinking")
            ans_ev_text = "".join(d.get("content", "") for e, d in events if e == "token")
            done_ev = next(d for e, d in events if e == "done")

            self.assertEqual(think_ev_text.strip(), "")
            self.assertNotIn("достигнут предел глубины", think_ev_text)
            self.assertIs(done_ev["has_thinking"], False)
            self.assertIs(done_ev["thinking_truncated"], False)
            self.assertEqual(ans_ev_text, "Чистый ответ после фоллбэка.")
            self.assertEqual(len(ws_client.recorded_streams), 2)

            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            last_msg = saved["messages"][-1]
            self.assertEqual(last_msg["content"], "Чистый ответ после фоллбэка.")
            self.assertNotIn("<think>", last_msg["content"])

        # 3. Проверка AbortController, think.stopped_heading и защиты от пустого блока во всех 3 фронтендах
        repo_root = Path(__file__).resolve().parent.parent
        app_js = _read_app_js_bundle(repo_root)
        charts_js = _read_charts_js_bundle(repo_root)
        slides_js = _read_slides_js_bundle(repo_root)
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")

        self.assertEqual(i18n_js.count('"think.stopped_heading"'), 3)
        self.assertIn("activeStreamPromise", app_js)
        self.assertIn("thinkingManualOffForDepth", app_js)
        self.assertIn("hasThinking: isThinkingOpen || combinedThinking.length > 0", app_js)
        self.assertIn('parsedThinking.thinkingInterruptedReason === "stopped"', app_js)
        self.assertIn("abortChartsAiRequest", charts_js)
        self.assertIn("new AbortController()", charts_js)
        self.assertIn("AbortError", charts_js)
        self.assertIn("abortSlidesDeckAi", slides_js)
        self.assertIn("abortSlidesImproveAi", slides_js)
        self.assertIn("new AbortController()", slides_js)
        self.assertIn("AbortError", slides_js)

    def test_web_search_query_cleanup_url_snippet_dedup_noise_filter_and_statuses(self) -> None:
        """Проверяет очистку поискового запроса, дедупликацию URL/сниппетов, фильтрацию шума, бюджет XML и локализованные статусы."""
        from backend.ollama_client import build_flash_think_system_prompt
        from backend.web_search import (
            canonicalize_search_url,
            clean_extracted_page_text,
            clean_search_query,
            deduplicate_search_items,
            strip_tracking_params,
        )
        from config import SEARCH_MAX_PROMPT_BLOCK_CHARS, format_search_results_xml

        # 1. Query rewriting/cleanup сохраняет суть и убирает разговорные фразы на разных языках
        self.assertEqual(
            clean_search_query("Привет, подскажи пожалуйста документацию asyncio TaskGroup в Python в интернете?"),
            "документацию asyncio TaskGroup в Python",
        )
        self.assertEqual(
            clean_search_query("Could you please find FastAPI lifespan changelog thanks"),
            "FastAPI lifespan changelog",
        )

        # 2. Канонизация URL и дедупликация по трекинг-параметрам + синдицированным сниппетам
        dirty_url = "https://www.example.com/news/ai-2026/?id=42&utm_source=tg&fbclid=abc123#comments"
        cleaned_url = strip_tracking_params(dirty_url)
        self.assertEqual(cleaned_url, "https://www.example.com/news/ai-2026/?id=42")
        self.assertEqual(
            canonicalize_search_url("http://m.example.com/news/ai-2026?id=42&gclid=xyz"),
            canonicalize_search_url(dirty_url),
        )

        dup_items = [
            {
                "title": "Global AI Infrastructure Report 2026",
                "url": "https://www.example.com/report/?utm_medium=social#top",
                "snippet": "Comprehensive benchmark covering local LLM inference latency, throughput, and memory efficiency in 2026.",
                "source_type": "web",
            },
            {
                "title": "Global AI Infrastructure Report 2026",
                "url": "https://example.com/report#section2",
                "snippet": "Duplicate URL without www.",
                "source_type": "web",
            },
            {
                "title": "Global AI Infrastructure Report 2026",
                "url": "https://mirror.syndicate.org/ai-report-copy",
                "snippet": "Comprehensive benchmark covering local LLM inference latency, throughput, and memory efficiency in 2026.",
                "source_type": "web",
            },
            {
                "title": "PostgreSQL 18 Indexing Features",
                "url": "https://pg.example.org/postgres-18",
                "snippet": "Distinct article detailing new B-Tree deduplication and asynchronous I/O improvements.",
                "source_type": "web",
            },
        ]
        deduped = deduplicate_search_items(dup_items)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["url"], "https://www.example.com/report/")
        self.assertEqual(deduped[1]["url"], "https://pg.example.org/postgres-18")

        # 3. Фильтрация навигационного мусора и cookie-баннеров из извлечённого текста
        noisy_page = (
            "Home | News | Docs | Pricing | Sign in\n"
            "[Skip to main content](#main)\n"
            "![Logo](https://cdn.example.org/logo.png)\n"
            "Мы используем файлы cookie для улучшения работы сайта.\n"
            "Python 3.14 introduces incremental garbage collection and faster asyncio scheduling."
        )
        cleaned_page = clean_extracted_page_text(noisy_page)
        self.assertIn("Python 3.14 introduces incremental garbage collection", cleaned_page)
        self.assertNotIn("Pricing", cleaned_page)
        self.assertNotIn("Skip to main content", cleaned_page)
        self.assertNotIn("cookie", cleaned_page.lower())
        self.assertNotIn("logo.png", cleaned_page)

        # 4. Строгий бюджет <search_results> и инструкция для Flash think-режима при активном поиске
        heavy_sources = [
            {
                "title": f"Heavy Source {idx} with detailed metadata header",
                "url": f"https://docs.example.org/article/{idx}",
                "domain": "docs.example.org",
                "source_type": "web",
                "full_text": "Контекстный факт " * 90,
            }
            for idx in range(1, 7)
        ]
        xml_block = format_search_results_xml(heavy_sources, search_query="python 3.14")
        inner_xml = xml_block.split("<search_results>\n", 1)[1].rsplit("\n</search_results>", 1)[0]
        self.assertLessEqual(len(inner_xml), SEARCH_MAX_PROMPT_BLOCK_CHARS)

        flash_search_prompt = build_flash_think_system_prompt(
            thinking_level="medium",
            user_text="Какие нововведения вышли?",
            search_results=deduped,
            search_enabled=True,
        )
        self.assertIn("[1], [2]", flash_search_prompt)
        self.assertIn("честно отмечай", flash_search_prompt)

        # 5. Предупреждения без эмодзи, query в статусе searching и симметрия новых ключей i18n
        repo_root = Path(__file__).resolve().parent.parent
        web_search_py = (repo_root / "backend" / "web_search.py").read_text(encoding="utf-8")
        chat_py = (repo_root / "backend" / "routes" / "chat.py").read_text(encoding="utf-8")
        i18n_js = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        self.assertNotIn("⚠️ Поиск не дал результатов", web_search_py)
        self.assertNotIn("⚠️ Поиск не дал результатов", chat_py)
        for key in (
            "status.searching_query",
            "status.sources_found",
            "status.sources_empty",
            "status.sources_found_generating",
        ):
            self.assertEqual(i18n_js.count(f'"{key}"'), 3, f"Ключ {key} должен присутствовать на en, ru и ka")

    def test_factual_officeholder_query_rewriting_five_sources_and_anti_hallucination_prompt(self) -> None:
        """Проверяет сохранение сущности и маркеров должности в query rewriting, 5 источников в бюджете 4200 и строгий запрет домыслов."""
        from backend.ollama_client import build_flash_think_system_prompt
        from backend.web_search import (
            SEARCH_FACTUAL_TOP_PAGES_TO_FETCH,
            is_factual_search_query,
            is_officeholder_search_query,
            perform_web_search,
            rewrite_search_queries,
        )
        from config import SEARCH_MAX_PROMPT_BLOCK_CHARS

        self.assertEqual(SEARCH_FACTUAL_TOP_PAGES_TO_FETCH, 5)
        self.assertTrue(is_factual_search_query("кто министр войны США?"))
        self.assertTrue(is_officeholder_search_query("кто министр войны США?"))
        self.assertTrue(is_officeholder_search_query("who is the current head of the Pentagon?"))

        # 1. Если LLM вернула расплывчатый общий запрос ("новости США" / "US news"),
        # query rewriting восстанавливает точную сущность и добавляет маркеры должности/имени
        vague_llm = _FakeOllamaHttpClient(rewrite_reply="новости США\nUS politics news")
        rewritten_ru = asyncio.run(rewrite_search_queries(vague_llm, "кто министр войны США?"))
        self.assertEqual(len(rewritten_ru), 2)
        self.assertIn("министр", rewritten_ru[0].lower())
        self.assertIn("войны", rewritten_ru[0].lower())
        self.assertIn("сша", rewritten_ru[0].lower())
        self.assertIn("действующий", rewritten_ru[0].lower())
        self.assertEqual(rewritten_ru[1], "US Secretary of Defense incumbent")
        self.assertLessEqual(len(rewritten_ru[1]), 60)

        # Fallback без клиента для англоязычного фактологического вопроса о должности тоже сохраняет сущность + 'who is current ... name'
        en_fb = asyncio.run(rewrite_search_queries(None, "who is the current secretary of defense?"))
        self.assertGreaterEqual(len(en_fb), 1)
        self.assertIn("who is current", en_fb[0].lower())
        self.assertIn("secretary", en_fb[0].lower())
        self.assertIn("defense", en_fb[0].lower())
        self.assertIn("name", en_fb[0].lower())

        # 2. Для фактологического вопроса отбираются и читаются до 5 источников в пределах SEARCH_MAX_PROMPT_BLOCK_CHARS = 4200
        ddg_five_html = """
        <div class="results">
          <div class="result"><a class="result__a" href="https://news1.example.org/p1">Pentagon Briefing Update 1</a><a class="result__snippet">General Pentagon press release overview about budget discussions and joint drills.</a></div>
          <div class="result"><a class="result__a" href="https://news2.example.org/p2">Defense Budget Analysis 2</a><a class="result__snippet">Congressional review of defense appropriations for the fiscal year.</a></div>
          <div class="result"><a class="result__a" href="https://news3.example.org/p3">Military Readiness Report 3</a><a class="result__snippet">Annual report summarizing global base logistics and personnel metrics.</a></div>
          <div class="result"><a class="result__a" href="https://news4.example.org/p4">Department Structure Overview 4</a><a class="result__snippet">Overview of military branches and civilian oversight committees.</a></div>
          <div class="result"><a class="result__a" href="https://official.example.gov/bio-5">Official Biography: Secretary of Defense</a><a class="result__snippet">Official Pentagon profile confirming Pete Hegseth as US Secretary of Defense / War.</a></div>
        </div>
        """

        class _FiveFactualSourcesClient:
            async def post(_mock_self, url: str, json: dict, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "message": {
                            "role": "assistant",
                            "content": "действующий министр войны США имя\nwho is current US minister war name",
                        }
                    },
                )

            async def get(_mock_self, url: str, params=None, headers=None, **kwargs):
                if "wikipedia.org/w/api.php" in url:
                    return httpx.Response(200, json={"query": {"search": []}})
                if "news.google.com/rss" in url:
                    return httpx.Response(200, text='<?xml version="1.0"?><rss version="2.0"><channel></channel></rss>')
                if "duckduckgo.com" in url:
                    return httpx.Response(200, text=ddg_five_html)
                if url == "https://official.example.gov/bio-5":
                    body = (
                        "Official Biography: Pete Hegseth serves as the current United States Secretary of Defense "
                        "(Department of Defense / War leadership profile and confirmation details). " * 8
                    )
                    return httpx.Response(200, text=f"<html><body><main><article><p>{body}</p></article></main></body></html>", headers={"content-type": "text/html"})
                if url.startswith("https://news"):
                    idx_ch = url[-1]
                    body = f"General defense report item {idx_ch} covering logistics, committees, and procurement without naming leadership. " * 10
                    return httpx.Response(200, text=f"<html><body><main><article><p>{body}</p></article></main></body></html>", headers={"content-type": "text/html"})
                return httpx.Response(404, text="")

        factual_res = asyncio.run(
            perform_web_search(
                _FiveFactualSourcesClient(),
                "кто министр войны США?",
                search_mode="web",
                max_results=5,
            )
        )
        self.assertEqual(factual_res["count"], 5)
        self.assertTrue(any("Pete Hegseth" in it.get("full_text", "") for it in factual_res["items"]))
        ctx_xml = factual_res["context_text"]
        inner_ctx = ctx_xml.split("<search_results>\n", 1)[1].rsplit("\n</search_results>", 1)[0]
        self.assertLessEqual(len(inner_ctx), SEARCH_MAX_PROMPT_BLOCK_CHARS)
        self.assertIn("Pete Hegseth", inner_ctx)

        # 3. Системный промпт 1.5 Flash при активном поиске запрещает домыслы/косвенные выводы и требует прямо сообщать об отсутствии ответа
        strict_prompt = build_flash_think_system_prompt(
            thinking_level="medium",
            user_text="кто министр войны США?",
            search_results=[
                {
                    "title": "Общие новости Пентагона",
                    "url": "https://news.example.org/1",
                    "snippet": "В Пентагоне обсудили оборонный бюджет без упоминания имён.",
                }
            ],
            search_enabled=True,
        )
        self.assertIn("Incumbent: Имя", strict_prompt)
        self.assertIn("не требуй буквального упоминания текущего года", strict_prompt)
        self.assertIn("КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО делать собственные логические выводы", strict_prompt)
        self.assertIn("склеивать косвенные упоминания", strict_prompt)
        self.assertIn("должности, персоны либо события не существует", strict_prompt)
        self.assertIn("в найденных источниках точного ответа нет", strict_prompt)

        # Без веб-поиска компактный промпт 1.5 Flash по-прежнему короче 420 символов
        no_search_prompt = build_flash_think_system_prompt(
            thinking_level="medium",
            user_text="Напиши сервер на FastAPI",
        )
        self.assertLess(len(no_search_prompt), 420)

    def test_typo_inistr_us_secretary_mapping_and_untagged_monologue_guard(self) -> None:
        """Проверяет опечатку 'инистр обороны сша?' -> US Secretary of Defense/War и отсечку нетегованного монолога 1.0 Pro при think=False."""
        from backend.ollama_client import (
            NO_THINK_DIRECT_ANSWER_RULE,
            build_thinking_system_prefix,
            strip_untagged_monologue_prefix,
        )
        from backend.web_search import (
            _build_english_world_query,
            is_factual_search_query,
            is_officeholder_search_query,
            rewrite_search_queries,
        )

        # 1. Опечатка "инистр обороны сша?" и маппинг на US Secretary of Defense / US Secretary of War
        self.assertTrue(is_factual_search_query("инистр обороны сша?"))
        self.assertTrue(is_officeholder_search_query("инистр обороны сша?"))
        self.assertEqual(
            _build_english_world_query("инистр обороны сша", [], "инистр обороны сша"),
            "US Secretary of Defense",
        )

        typo_queries = asyncio.run(rewrite_search_queries(None, "инистр обороны сша?"))
        self.assertEqual(len(typo_queries), 2)
        self.assertIn("министр обороны сша", typo_queries[0].lower())
        self.assertNotIn("инистр обороны", typo_queries[0].lower().replace("министр", ""))
        self.assertEqual(typo_queries[1], "US Secretary of Defense incumbent")
        self.assertLessEqual(len(typo_queries[1]), 60)
        self.assertNotIn("minister defense US", typo_queries[1])

        # 2. При think=False в системном промпте присутствует явный запрет писать внутренний план ответа вслух
        no_think_prefix = build_thinking_system_prefix(
            think_enabled=False,
            thinking_level="auto",
            user_text="инистр обороны сша?",
            model_id="ilkor-pro",
        )
        self.assertIn(NO_THINK_DIRECT_ANSWER_RULE, no_think_prefix)
        self.assertIn("категорически запрещено писать вслух внутренний план ответа", no_think_prefix)

        # 3. strip_untagged_monologue_prefix отсекает RU/EN нетегованный монолог, но не трогает обычные ответы и код
        leaked_ru = (
            "Хорошо, пользователь спрашивает про министра обороны США.\n"
            "Нужно сообщить пользователю, что в найденных источниках точного ответа нет.\n\n"
            "В найденных источниках точного ответа нет."
        )
        self.assertEqual(
            strip_untagged_monologue_prefix(leaked_ru),
            "В найденных источниках точного ответа нет.",
        )

        leaked_en = (
            "Thinking Process:\n"
            "The user is asking for the current US Secretary of Defense.\n\n"
            "Pete Hegseth is the current US Secretary of Defense [1]."
        )
        self.assertEqual(
            strip_untagged_monologue_prefix(leaked_en),
            "Pete Hegseth is the current US Secretary of Defense [1].",
        )

        normal_code = "Хорошо, вот готовый пример:\n```python\ndef f():\n    return 42\n```"
        self.assertEqual(strip_untagged_monologue_prefix(normal_code), normal_code)

        # 4. End-to-end стрим /api/chat с ilkor-pro (think=False): монолог отсекается прямо на потоке SSE и в SQLite
        class _LeakyProClient:
            def __init__(self):
                self.recorded_streams = []

            async def aclose(self):
                return None

            async def get(self, url: str, **kwargs):
                return httpx.Response(200, json={"models": []})

            async def post(self, url: str, json: dict | None = None, **kwargs):
                return httpx.Response(200, json={"message": {"content": "PRO"}})

            @asynccontextmanager
            async def stream(self, method: str, url: str, json: dict | None = None, **kwargs):
                self.recorded_streams.append((url, json or {}))

                class _Resp:
                    status_code = 200

                    async def aread(self):
                        return b""

                    async def aiter_lines(self):
                        chunks = [
                            "Хорошо, ",
                            "пользователь спрашивает про министра обороны США. ",
                            "Нужно сообщить пользователю, что данные подтверждены.\n\n",
                            "По данным официальных источников, ",
                            "пост занимает Пит Хегсет [1].",
                        ]
                        for c in chunks:
                            yield json_lib.dumps(
                                {"message": {"role": "assistant", "content": c}, "done": False},
                                ensure_ascii=False,
                            )
                        yield json_lib.dumps(
                            {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop"},
                            ensure_ascii=False,
                        )

                yield _Resp()

        json_lib = json
        with TestClient(app) as client:
            leaky_client = _LeakyProClient()
            app.state.http_client = leaky_client
            self._register(client, "monologue_admin")
            user = self._register(client, "monologue_user")
            headers = self._auth_headers(user["token"])
            chat_id = client.post("/api/chats", json={"title": "ProNoThink"}, headers=headers).json()["id"]

            r = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "mode": "manual",
                    "model": "ilkor-pro",
                    "think": False,
                    "thinking_level": "auto",
                    "message": "инистр обороны сша?",
                },
                headers=headers,
            )
            self.assertEqual(r.status_code, 200)
            evs = parse_sse_events(r.text)
            streamed_text = "".join(d.get("content", "") for e, d in evs if e == "token")
            self.assertEqual(
                streamed_text,
                "По данным официальных источников, пост занимает Пит Хегсет [1].",
            )
            self.assertNotIn("Хорошо, пользователь спрашивает", streamed_text)
            self.assertNotIn("Нужно сообщить пользователю", streamed_text)

            sent_sys = leaky_client.recorded_streams[-1][1]["messages"][0]["content"]
            self.assertIn(NO_THINK_DIRECT_ANSWER_RULE, sent_sys)

            saved = client.get(f"/api/chats/{chat_id}", headers=headers).json()
            self.assertEqual(
                saved["messages"][-1]["content"],
                "По данным официальных источников, пост занимает Пит Хегсет [1].",
            )

            # 5. Для 1.5 Flash при use_search=True и thinking_level="auto" короткий запрос получает минимум medium (а не low)
            fake_search_res = {
                "query": "US Secretary of Defense incumbent",
                "effective_queries": ["действующий министр обороны сша имя", "US Secretary of Defense incumbent"],
                "mode": "web",
                "domains": [],
                "items": [
                    {
                        "title": "United States Secretary of Defense — Wikipedia",
                        "url": "https://en.wikipedia.org/wiki/United_States_Secretary_of_Defense",
                        "domain": "en.wikipedia.org",
                        "snippet": "Incumbent: Pete Hegseth, United States Secretary of Defense.",
                        "full_text": "Incumbent: Pete Hegseth, United States Secretary of Defense.",
                        "source_type": "wikipedia",
                        "content_fetched": True,
                    }
                ],
                "count": 1,
                "wiki_count": 1,
                "news_count": 0,
                "web_count": 0,
                "errors": [],
                "warning": None,
            }
            with patch("backend.routes.chat.perform_web_search", new=AsyncMock(return_value=fake_search_res)):
                r_flash_web = client.post(
                    "/api/chat",
                    json={
                        "chat_id": chat_id,
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "think": True,
                        "thinking_level": "auto",
                        "search_mode": "web",
                        "message": "инистр обороны сша?",
                    },
                    headers=headers,
                )
            self.assertEqual(r_flash_web.status_code, 200)
            web_evs = parse_sse_events(r_flash_web.text)
            web_meta = next(d for e, d in web_evs if e == "meta")
            web_done = next(d for e, d in web_evs if e == "done")
            self.assertEqual(web_meta["effective_thinking_level"], "medium")
            self.assertEqual(web_done["effective_thinking_level"], "medium")
            sent_flash_web_sys = leaky_client.recorded_streams[-1][1]["messages"][0]["content"]
            self.assertIn("[Режим глубины: Средний]", sent_flash_web_sys)
            self.assertIn("Incumbent: Имя", sent_flash_web_sys)

    def test_sqlite_concurrency_immediate_tx_and_deleted_chat_integrity(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        from backend.database import (
            add_memory_fact,
            add_message,
            create_chat,
            create_folder,
            create_user,
            delete_chat,
            get_chat,
            list_folders,
            list_memory_facts,
        )

        init_db(self._db_path)
        user = create_user("concurrent_owner", "pbkdf2_sha256$1$aa$bb", self._db_path)
        uid = user["id"]

        # 1. Параллельная запись папок, дедупликация фактов памяти и списание квот без SQLITE_BUSY
        def _create_folder_worker(idx: int) -> dict:
            return create_folder(uid, f"Project {idx}", db_path=self._db_path)

        def _add_same_fact_worker(_idx: int) -> dict | None:
            return add_memory_fact(
                uid,
                "Стек пользователя: FastAPI + SQLite WAL",
                "stack",
                None,
                self._db_path,
            )

        with ThreadPoolExecutor(max_workers=8) as pool:
            created_folders = list(pool.map(_create_folder_worker, range(8)))
            dup_results = list(pool.map(_add_same_fact_worker, range(8)))

        self.assertEqual(len(created_folders), 8)
        sort_orders = sorted(f["sort_order"] for f in list_folders(uid, self._db_path))
        self.assertEqual(sort_orders, list(range(8)))

        non_none_facts = [r for r in dup_results if r is not None]
        self.assertEqual(len(non_none_facts), 1)
        self.assertEqual(len(list_memory_facts(uid, self._db_path)), 1)

        # 2. Целостность при удалении чата: очистка source_chat_id в global_memory и защита add_message mid-stream
        chat_obj = create_chat(uid, "Temporary Discussion", self._db_path)
        cid = chat_obj["id"]
        add_message(cid, "user", "Запомни мой любимый редактор", db_path=self._db_path)
        linked_fact = add_memory_fact(
            uid,
            "Любимый редактор: Neovim",
            "preference",
            cid,
            self._db_path,
        )
        self.assertIsNotNone(linked_fact)
        self.assertEqual(linked_fact["source_chat_id"], cid)

        self.assertTrue(delete_chat(cid, uid, self._db_path))
        self.assertIsNone(get_chat(cid, uid, self._db_path))

        # Попытка сохранить сообщение ассистента в уже удалённый во время стриминга чат не роняет сервер
        late_msg = add_message(
            cid,
            "assistant",
            "Ответ после удаления чата",
            db_path=self._db_path,
            ignore_missing_chat=True,
        )
        self.assertIsNone(late_msg)

        facts_after_delete = list_memory_facts(uid, self._db_path)
        neovim_fact = next(f for f in facts_after_delete if "Neovim" in f["fact"])
        self.assertIsNone(neovim_fact["source_chat_id"])

    def test_context_window_trimming_think_strip_and_memory_isolation(self) -> None:
        from backend.database import (
            add_message,
            create_chat,
            create_user,
            get_chat_history_for_llm,
        )
        from backend.ollama_client import build_flash_think_system_prompt
        from config import (
            MAX_LLM_HISTORY_ATTACHMENT_CHARS,
            MAX_LLM_HISTORY_MESSAGES,
            MAX_LLM_HISTORY_TOTAL_CHARS,
            MAX_MEMORY_FACTS_IN_PROMPT,
            build_runtime_system_prompt,
        )

        init_db(self._db_path)
        alice = create_user("ctx_alice", "pbkdf2_sha256$1$aa$bb", self._db_path)
        bob = create_user("ctx_bob", "pbkdf2_sha256$1$aa$bb", self._db_path)
        chat_obj = create_chat(alice["id"], "Long Context Chat", self._db_path)
        cid = chat_obj["id"]

        # Старое сообщение с огромным вложением и ответом, содержащим <think> блок и остановленный плейсхолдер
        old_big_att = [
            {
                "filename": "old_dump.txt",
                "extension": ".txt",
                "extracted_text": "A" * 9000,
            }
        ]
        add_message(cid, "user", "Разбери старый лог", attachments=old_big_att, db_path=self._db_path)
        add_message(
            cid,
            "assistant",
            "<think>\n" + ("Внутренний шаг рассуждений. " * 250) + "\n</think>\n\nКраткий вывод по логу.",
            db_path=self._db_path,
        )
        add_message(
            cid,
            "assistant",
            "_Генерация остановлена пользователем._",
            db_path=self._db_path,
        )

        for turn in range(30):
            add_message(cid, "user", f"Вопрос номер {turn}: " + ("детали " * 80), db_path=self._db_path)
            add_message(
                cid,
                "assistant",
                f"<think>Скрытая мысль {turn}</think>\nОтвет номер {turn}: " + ("пояснение " * 80),
                db_path=self._db_path,
            )

        add_message(cid, "user", "Финальный актуальный вопрос пользователя", db_path=self._db_path)

        # Защита от чтения истории чужого чата на уровне SQL
        self.assertEqual(
            get_chat_history_for_llm(cid, self._db_path, user_id=bob["id"]),
            [],
        )

        llm_history = get_chat_history_for_llm(cid, self._db_path, user_id=alice["id"])
        self.assertLessEqual(len(llm_history), MAX_LLM_HISTORY_MESSAGES)
        self.assertEqual(llm_history[-1]["content"], "Финальный актуальный вопрос пользователя")
        joined_history = "\n".join(m["content"] for m in llm_history)
        self.assertNotIn("<think>", joined_history)
        self.assertNotIn("Скрытая мысль", joined_history)
        self.assertNotIn("_Генерация остановлена пользователем._", joined_history)
        self.assertLessEqual(sum(len(m["content"]) for m in llm_history), MAX_LLM_HISTORY_TOTAL_CHARS + 500)

        # Проверка сокращения старых вложений в двухходовом чате
        short_chat = create_chat(alice["id"], "Two Turn Att", self._db_path)
        add_message(
            short_chat["id"],
            "user",
            "Первый файл",
            attachments=old_big_att,
            db_path=self._db_path,
        )
        add_message(short_chat["id"], "assistant", "<think>Мысль</think>\nГотово.", db_path=self._db_path)
        add_message(short_chat["id"], "user", "А что дальше?", db_path=self._db_path)
        two_turn_hist = get_chat_history_for_llm(short_chat["id"], self._db_path, user_id=alice["id"])
        self.assertLess(len(two_turn_hist[0]["content"]), MAX_LLM_HISTORY_ATTACHMENT_CHARS + 300)
        self.assertEqual(two_turn_hist[1]["content"], "Готово.")

        # Ограничение инъекции глобальной памяти в системный промпт и запрет чужого chat_id в /api/memory/extract
        many_facts = [{"fact": f"Факт номер {i}: " + ("стек " * 25)} for i in range(60)]
        sys_runtime = build_runtime_system_prompt("ilkor-pro", memory_facts=many_facts)
        sys_flash = build_flash_think_system_prompt(memory_facts=many_facts, user_text="Привет")
        self.assertLessEqual(sys_runtime.count("\n- Факт номер "), MAX_MEMORY_FACTS_IN_PROMPT)
        self.assertLessEqual(sys_flash.count("\n- Факт номер "), MAX_MEMORY_FACTS_IN_PROMPT)

        with TestClient(app) as client:
            u1 = self._register(client, "mem_owner_a")
            u2 = self._register(client, "mem_owner_b")
            h1 = self._auth_headers(u1["token"])
            h2 = self._auth_headers(u2["token"])
            c1 = client.post("/api/chats", json={"title": "Secret A"}, headers=h1).json()
            spoof_res = client.post(
                "/api/memory/extract",
                json={"chat_id": c1["id"], "user_text": "Меня зовут Боб"},
                headers=h2,
            )
            self.assertEqual(spoof_res.status_code, 404)

    def test_streaming_search_disconnect_cancellation_and_ssrf_guard(self) -> None:
        from backend.routes.chat import _schedule_bg_task
        from backend.web_search import _is_safe_external_url, _parse_rss_xml_safe, fetch_page_content

        # 1. Блокировка SSRF (loopback, private networks, metadata, open-redirect) и XML ENTITY бомб
        for unsafe_url in (
            "http://127.0.0.1:11434/api/tags",
            "http://localhost:8000/api/admin/overview",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.10/ status",
            "http://10.0.0.5/internal",
            "http://[::1]:8000/",
            "https://service.local/config",
            "ftp://example.com/file.txt",
        ):
            self.assertFalse(_is_safe_external_url(unsafe_url), unsafe_url)
        self.assertTrue(_is_safe_external_url("https://en.wikipedia.org/wiki/Python"))
        self.assertIsNone(normalize_domain("127.0.0.1"))
        self.assertIsNone(normalize_domain("admin.local"))

        class _RedirectToLocalClient:
            def __init__(self) -> None:
                self.calls: list[str] = []

            async def get(self, url: str, **kwargs):
                self.calls.append(url)
                return httpx.Response(
                    200,
                    text="<html><body>" + ("Secret internal dashboard " * 20) + "</body></html>",
                    headers={"content-type": "text/html"},
                    request=httpx.Request("GET", "http://127.0.0.1:8080/admin"),
                )

        redir_client = _RedirectToLocalClient()
        blocked_local = asyncio.run(fetch_page_content(redir_client, "http://127.0.0.1:11434/api/tags"))
        self.assertEqual(blocked_local, "")
        self.assertEqual(redir_client.calls, [])

        blocked_redir = asyncio.run(fetch_page_content(redir_client, "https://public.example.com/jump"))
        self.assertEqual(blocked_redir, "")

        with self.assertRaises(ValueError):
            _parse_rss_xml_safe(
                '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><rss><channel></channel></rss>'
            )

        # 2. Немедленная отмена search_task при отключении клиента и очистка падающих фоновых задач
        async def _verify_bg_and_search_cancel() -> None:
            class _DummyState:
                bg_tasks: set = set()

            class _DummyApp:
                state = _DummyState()

            async def _failing_bg_coro() -> None:
                await asyncio.sleep(0.01)
                raise RuntimeError("boom in background memory task")

            dummy_app = _DummyApp()
            _schedule_bg_task(dummy_app, _failing_bg_coro())
            await asyncio.sleep(0.05)
            self.assertEqual(len(dummy_app.state.bg_tasks), 0)

        asyncio.run(_verify_bg_and_search_cancel())

        search_cancelled = asyncio.Event()

        async def _slow_search(*args, **kwargs):
            on_status = kwargs.get("on_status")
            if on_status:
                await on_status({"stage": "searching", "level": "info", "message": "Ищу..."})
            try:
                await asyncio.sleep(10.0)
                return {"items": [], "query": "q", "warning": None}
            except asyncio.CancelledError:
                search_cancelled.set()
                raise

        with TestClient(app) as client:
            reg = self._register(client, "stream_cancel_user")
            headers = self._auth_headers(reg["token"])
            app.state.http_client = _FakeOllamaHttpClient()
            with (
                patch("backend.routes.chat.SSE_HEARTBEAT_INTERVAL_SECONDS", 0.05),
                patch("backend.routes.chat.perform_web_search", side_effect=_slow_search),
                patch.object(
                    Request_cls := __import__("fastapi").Request,
                    "is_disconnected",
                    new=AsyncMock(side_effect=[False, True]),
                ),
            ):
                res = client.post(
                    "/api/chat",
                    json={
                        "message": "Проверь отмену зависшего поиска",
                        "mode": "manual",
                        "model": "ilkor-flash",
                        "search_mode": "web",
                    },
                    headers=headers,
                )
                self.assertEqual(res.status_code, 200)
                self.assertTrue(search_cancelled.is_set())
                self.assertEqual(app.state.active_generations, 0)

    def test_security_upload_limits_bombs_auth_ratelimit_and_exports(self) -> None:
        import base64
        from PIL import Image

        from backend.database import compute_quota_info
        from backend.pptx_builder import build_pdf_bytes, build_pptx_bytes
        from backend.vision import VisionError, normalize_image_base64, validate_and_encode_image_bytes
        from config import MAX_UPLOAD_SIZE_BYTES

        # 1. Защита от огромного base64 и превышения MAX_IMAGE_PIXELS
        oversized_b64 = "A" * (((MAX_UPLOAD_SIZE_BYTES * 4) // 3) + 2048)
        with self.assertRaises(VisionError) as b64_ctx:
            normalize_image_base64(oversized_b64, filename="huge.png")
        self.assertEqual(b64_ctx.exception.status_code, 413)

        png_buf = io.BytesIO()
        Image.new("RGB", (64, 64), (12, 34, 56)).save(png_buf, format="PNG")
        with patch("backend.vision.MAX_IMAGE_PIXELS", 1000):
            with self.assertRaises(VisionError) as px_ctx:
                validate_and_encode_image_bytes("bomb.png", png_buf.getvalue(), "image/png")
            self.assertEqual(px_ctx.exception.status_code, 413)

        # 2. Защита от ZIP-бомбы с расхождением реального потока и лимита распаковки
        zip_bomb_buf = io.BytesIO()
        with zipfile.ZipFile(zip_bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("payload.txt", "Z" * 4096)
        with patch("backend.file_parser.MAX_ZIP_UNCOMPRESSED_BYTES", 512):
            with self.assertRaises(FileParseError):
                extract_file_text("archive.zip", zip_bomb_buf.getvalue())

        # 3. Защита allow_pro=False при заданном legacy custom_daily_limit
        quota_locked_pro = compute_quota_info(
            {
                "id": 99,
                "role": "user",
                "plan": "pro",
                "allow_pro": False,
                "custom_daily_limit": 50,
                "custom_model_limits": {},
            }
        )
        self.assertEqual(quota_locked_pro["models"]["ilkor-pro"]["limit"], 0)
        self.assertEqual(quota_locked_pro["models"]["ilkor-pro"]["remaining"], 0)

        # 4. Экспорт PDF со слайдом-таблицей (без KeyError) и очистка ANSI/XML-управляющих символов в PPTX/DOCX
        table_deck = {
            "title": "Report\x1b[31m\x07 2026",
            "theme": "dark_pro",
            "slides": [
                {
                    "type": "table",
                    "title": "KPI\x00 Table",
                    "headers": ["Metric", "Q1", "Q2"],
                    "rows": [["Revenue\x1b", "$100k", "$140k"]],
                    "notes": "Speaker\x07 note",
                }
            ],
        }
        pptx_raw = build_pptx_bytes(table_deck)
        self.assertGreater(len(pptx_raw), 5000)
        pdf_raw = build_pdf_bytes(table_deck)
        self.assertTrue(pdf_raw.startswith(b"%PDF-"))

        with TestClient(app) as client:
            # Слишком длинный пароль (>256 символов) отклоняется при регистрации
            long_pw = "p" * 300
            long_reg = client.post(
                "/api/auth/register",
                json={"username": "long_pw_user", "password": long_pw},
            )
            self.assertEqual(long_reg.status_code, 400)
            self.assertEqual(long_reg.json().get("error_code"), "password_too_long")

            admin = self._register(client, "sec_admin")
            regular = self._register(client, "sec_user")
            admin_h = self._auth_headers(admin["token"])
            user_h = self._auth_headers(regular["token"])

            # После появления пользователей в БД /api/slides/export-pptx и export-pdf требуют активную сессию
            client.cookies.clear()
            unauth_pptx = client.post("/api/slides/export-pptx", json=table_deck)
            self.assertEqual(unauth_pptx.status_code, 401)
            unauth_pdf = client.post("/api/slides/export-pdf", json=table_deck)
            self.assertEqual(unauth_pdf.status_code, 401)

            auth_pdf = client.post("/api/slides/export-pdf", json=table_deck, headers=user_h)
            self.assertEqual(auth_pdf.status_code, 200)
            self.assertTrue(auth_pdf.content.startswith(b"%PDF-"))

            # Потоковое отклонение файла > MAX_UPLOAD_SIZE_BYTES (413)
            with patch("backend.routes.files_feedback.MAX_UPLOAD_SIZE_BYTES", 1024):
                big_upload = client.post(
                    "/api/files/extract",
                    files={"file": ("big.txt", b"x" * 4096, "text/plain")},
                    headers=user_h,
                )
                self.assertEqual(big_upload.status_code, 413)

            # Экспорт DOCX с управляющими символами терминала не падает с 500
            docx_export = client.post(
                "/api/export/docx",
                json={
                    "title": "Terminal\x1b[0m Log",
                    "messages": [
                        {"role": "user", "content": "Check log\x07"},
                        {"role": "assistant", "content": "Output:\x1b[32m OK\x00"},
                    ],
                },
                headers=user_h,
            )
            self.assertEqual(docx_export.status_code, 200)

            # Защита от перебора паролей (/api/auth/login -> 429 после 10 неверных попыток)
            for _ in range(10):
                bad_login = client.post(
                    "/api/auth/login",
                    json={"username": "sec_user", "password": "wrong"},
                )
                self.assertEqual(bad_login.status_code, 401)
            limited_login = client.post(
                "/api/auth/login",
                json={"username": "sec_user", "password": "wrong"},
            )
            self.assertEqual(limited_login.status_code, 429)
            self.assertEqual(limited_login.json().get("error_code"), "rate_limited")

            # Защита от перебора промокодов (/api/subscription/promo -> 429 после 10 неверных попыток)
            for idx in range(10):
                bad_promo = client.post(
                    "/api/subscription/promo",
                    json={"code": f"ILKOR-FAKE-{idx:04d}"},
                    headers=user_h,
                )
                self.assertEqual(bad_promo.status_code, 400)
            limited_promo = client.post(
                "/api/subscription/promo",
                json={"code": "ILKOR-FAKE-9999"},
                headers=user_h,
            )
            self.assertEqual(limited_promo.status_code, 429)
            self.assertEqual(limited_promo.json().get("error_code"), "rate_limited")

            # Блокировка пользователя также закрывает доступ к экспорту презентаций (403)
            client.patch(
                f"/api/admin/users/{regular['user']['id']}",
                json={"is_blocked": True},
                headers=admin_h,
            )
            blocked_pptx = client.post("/api/slides/export-pptx", json=table_deck, headers=user_h)
            self.assertEqual(blocked_pptx.status_code, 403)

    def test_session_token_sha256_hashing_and_legacy_migration(self) -> None:
        from backend.auth import hash_session_token
        from backend.database import init_db

        # 1. В БД хранится SHA-256 хэш, а не сырой токен; вход и выход работают по сырому токену
        with TestClient(app) as client:
            reg = self._register(client, "hash_user")
            raw_token = reg["token"]
            expected_hash = hash_session_token(raw_token)
            self.assertNotEqual(raw_token, expected_hash)
            self.assertEqual(len(expected_hash), 64)

            conn = sqlite3.connect(str(self._db_path))
            stored_tokens = [row[0] for row in conn.execute("SELECT token FROM sessions;").fetchall()]
            conn.close()
            self.assertNotIn(raw_token, stored_tokens)
            self.assertIn(expected_hash, stored_tokens)

            me_ok = client.get("/api/auth/me", headers=self._auth_headers(raw_token))
            self.assertEqual(me_ok.status_code, 200)
            self.assertEqual(me_ok.json()["user"]["username"], "hash_user")

            logout_res = client.post("/api/auth/logout", headers=self._auth_headers(raw_token))
            self.assertEqual(logout_res.status_code, 200)

            me_after = client.get("/api/auth/me", headers=self._auth_headers(raw_token))
            self.assertEqual(me_after.status_code, 401)

        # 2. Безопасная однократная миграция старых сырых токенов при старте init_db
        legacy_raw_token = "legacy-plain-session-token-before-sha256"
        future_exp = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        conn = sqlite3.connect(str(self._db_path))
        uid = conn.execute("SELECT id FROM users WHERE username = 'hash_user';").fetchone()[0]
        conn.execute("DELETE FROM app_settings WHERE key = 'sessions_token_sha256_migrated';")
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?);",
            (legacy_raw_token, uid, datetime.now(timezone.utc).isoformat(), future_exp),
        )
        conn.commit()
        conn.close()

        init_db(self._db_path)
        # Повторный init_db идемпотентен и не перехэширует повторно
        init_db(self._db_path)

        conn = sqlite3.connect(str(self._db_path))
        migrated_tokens = [row[0] for row in conn.execute("SELECT token FROM sessions;").fetchall()]
        conn.close()
        self.assertNotIn(legacy_raw_token, migrated_tokens)
        self.assertIn(hash_session_token(legacy_raw_token), migrated_tokens)

        with TestClient(app) as client:
            migrated_me = client.get("/api/auth/me", headers=self._auth_headers(legacy_raw_token))
            self.assertEqual(migrated_me.status_code, 200)
            self.assertEqual(migrated_me.json()["user"]["username"], "hash_user")

    def test_password_min_length_extensions_auth_csrf_and_rate_limits(self) -> None:
        import config as app_config

        # Дефолтный SERVER_HOST (если не переопределён env) должен быть 127.0.0.1
        if not os.getenv("SERVER_HOST") and not os.getenv("ILKOR_HOST"):
            self.assertEqual(app_config.SERVER_HOST, "127.0.0.1")

        with TestClient(app) as client:
            # 1. Минимальная длина пароля 8 символов: 7 -> 400 password_too_short, 8 -> 201
            pw7 = client.post(
                "/api/auth/register",
                json={"username": "pw_len_user", "password": "1234567"},
            )
            self.assertEqual(pw7.status_code, 400)
            self.assertEqual(pw7.json().get("error_code"), "password_too_short")

            pw8 = client.post(
                "/api/auth/register",
                json={"username": "pw_len_user", "password": "12345678"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(pw8.status_code, 201)
            user_token = pw8.cookies.get(SESSION_COOKIE_NAME) or ""
            user_headers = self._auth_headers(user_token)

            # 2. Эндпоинты extensions.py закрыты авторизацией (401 без сессии)
            client.cookies.clear()
            self.assertEqual(client.get("/api/images/status").status_code, 401)
            self.assertEqual(
                client.post("/api/images/generate", json={"prompt": "cat"}).status_code, 401
            )
            self.assertEqual(
                client.post("/api/presentations/generate", json={"topic": "ai"}).status_code, 401
            )

            self.assertEqual(client.get("/api/images/status", headers=user_headers).status_code, 200)
            self.assertEqual(
                client.post(
                    "/api/images/generate", json={"prompt": "cat"}, headers=user_headers
                ).status_code,
                501,
            )
            self.assertEqual(
                client.post(
                    "/api/presentations/generate", json={"topic": "ai"}, headers=user_headers
                ).status_code,
                501,
            )

            # 3. CSRF-проверка Origin/Referer для мутирующих cookie-запросов (Bearer не затрагивается)
            client.cookies.set(app_config.SESSION_COOKIE_NAME, user_token)
            bad_origin = client.post(
                "/api/chats",
                json={},
                headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(bad_origin.status_code, 403)
            self.assertEqual(bad_origin.json().get("error_code"), "csrf_origin_mismatch")

            null_origin = client.post(
                "/api/chats",
                json={},
                headers={"Origin": "null"},
            )
            self.assertEqual(null_origin.status_code, 403)
            self.assertEqual(null_origin.json().get("error_code"), "csrf_origin_mismatch")

            bad_referer = client.post(
                "/api/chats",
                json={},
                headers={"Referer": "https://evil.example/form"},
            )
            self.assertEqual(bad_referer.status_code, 403)
            self.assertEqual(bad_referer.json().get("error_code"), "csrf_origin_mismatch")

            same_origin = client.post(
                "/api/chats",
                json={},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(same_origin.status_code, 201)

            # Bearer-запрос не блокируется проверкой cookie Origin
            bearer_cross = client.post(
                "/api/chats",
                json={},
                headers={**user_headers, "Origin": "https://evil.example"},
            )
            self.assertEqual(bearer_cross.status_code, 201)
            client.cookies.clear()

            # 4. Rate-limit (429) на /api/auth/register, /api/files/extract, /api/tts, /api/memory/extract, /api/chat
            app.state.rate_limit_buckets = {}
            with patch("config.RATE_LIMIT_REGISTER_PER_MIN", 2):
                r1 = client.post(
                    "/api/auth/register",
                    json={"username": "rl_reg_1", "password": "password123"},
                    headers={"Origin": "http://testserver"},
                )
                r2 = client.post(
                    "/api/auth/register",
                    json={"username": "rl_reg_2", "password": "password123"},
                    headers={"Origin": "http://testserver"},
                )
                r3 = client.post(
                    "/api/auth/register",
                    json={"username": "rl_reg_3", "password": "password123"},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r1.status_code, 201)
                self.assertEqual(r2.status_code, 201)
                self.assertEqual(r3.status_code, 429)
                self.assertEqual(r3.json().get("error_code"), "rate_limited")

            with patch("config.RATE_LIMIT_FILES_PER_MIN", 1):
                f1 = client.post(
                    "/api/files/extract",
                    files={"file": ("a.txt", b"hello world", "text/plain")},
                    headers=user_headers,
                )
                f2 = client.post(
                    "/api/files/extract",
                    files={"file": ("b.txt", b"hello world", "text/plain")},
                    headers=user_headers,
                )
                self.assertEqual(f1.status_code, 200)
                self.assertEqual(f2.status_code, 429)
                self.assertEqual(f2.json().get("error_code"), "rate_limited")

            class _TinyEdgeCommunicate:
                def __init__(self, *_args, **_kwargs) -> None:
                    pass

                async def stream(self):
                    yield {"type": "audio", "data": b"MP3DATA"}

            with patch("edge_tts.Communicate", _TinyEdgeCommunicate), patch("config.RATE_LIMIT_TTS_PER_MIN", 1):
                t1 = client.post("/api/tts", json={"text": "Hello rate limit"}, headers=user_headers)
                t2 = client.post("/api/tts", json={"text": "Hello rate limit 2"}, headers=user_headers)
                self.assertEqual(t1.status_code, 200)
                self.assertEqual(t2.status_code, 429)
                self.assertEqual(t2.json().get("error_code"), "rate_limited")

            app.state.http_client = _FakeOllamaHttpClient()
            with patch("config.RATE_LIMIT_MEMORY_EXTRACT_PER_MIN", 1):
                m1 = client.post(
                    "/api/memory/extract",
                    json={"user_text": "Меня зовут Алексей, я пишу на Python."},
                    headers=user_headers,
                )
                m2 = client.post(
                    "/api/memory/extract",
                    json={"user_text": "Мой проект называется Ilkor."},
                    headers=user_headers,
                )
                self.assertEqual(m1.status_code, 200)
                self.assertEqual(m2.status_code, 429)
                self.assertEqual(m2.json().get("error_code"), "rate_limited")

            with patch("config.RATE_LIMIT_CHAT_PER_MIN", 1):
                c1 = client.post(
                    "/api/chat",
                    json={"message": "Привет", "mode": "manual", "model": "ilkor-flash", "search_mode": "off"},
                    headers=user_headers,
                )
                c2 = client.post(
                    "/api/chat",
                    json={"message": "Привет 2", "mode": "manual", "model": "ilkor-flash", "search_mode": "off"},
                    headers=user_headers,
                )
                self.assertEqual(c1.status_code, 200)
                self.assertEqual(c2.status_code, 429)
                self.assertEqual(c2.json().get("error_code"), "rate_limited")

            # 5. Семафоры конкурентности инициализируются в lifespan согласно config.py
            self.assertIsInstance(app.state.ollama_semaphore, asyncio.Semaphore)
            self.assertIsInstance(app.state.memory_extract_semaphore, asyncio.Semaphore)

    def test_public_conversation_sharing_permissions_xss_and_revocation(self) -> None:
        from backend.database import add_memory_fact, add_message

        with TestClient(app) as client:
            owner = self._register(client, "share_owner")
            stranger = self._register(client, "share_stranger")
            owner_h = self._auth_headers(owner["token"])
            stranger_h = self._auth_headers(stranger["token"])

            # Создаём приватную память владельца — она не должна утечь в публичную страницу
            add_memory_fact(
                owner["user"]["id"],
                "Секретный факт памяти владельца: пароль от сейфа 9999",
                "general",
                None,
                self._db_path,
            )

            chat = client.post(
                "/api/chats",
                json={"title": "Публичный <script>alert('t')</script> диалог"},
                headers=owner_h,
            ).json()
            chat_id = chat["id"]

            add_message(
                chat_id,
                "user",
                "Покажи пример кода <img src=x onerror=alert(1)>",
                None,
                None,
                None,
                None,
                None,
                self._db_path,
            )
            add_message(
                chat_id,
                "assistant",
                "<think>Скрытые размышления</think>Вот **ответ** с кодом:\n```python\nprint('<script>x</script>')\n```",
                {"model": "ilkor-flash", "name": "Ilkor AI 1.5 Flash"},
                [
                    {
                        "title": "Python Docs",
                        "url": "https://docs.python.org/3/",
                        "domain": "docs.python.org",
                    },
                    {
                        "title": "Evil JS Link",
                        "url": "javascript:alert(1)",
                        "domain": "evil",
                    },
                ],
                None,
                None,
                None,
                self._db_path,
            )

            # Без авторизации создавать/отключать ссылку нельзя (401)
            client.cookies.clear()
            self.assertEqual(client.post(f"/api/conversations/{chat_id}/share").status_code, 401)
            self.assertEqual(client.delete(f"/api/conversations/{chat_id}/share").status_code, 401)

            # Чужой пользователь не может расшарить или отозвать чужой диалог (404)
            self.assertEqual(
                client.post(f"/api/conversations/{chat_id}/share", headers=stranger_h).status_code,
                404,
            )
            self.assertEqual(
                client.delete(f"/api/conversations/{chat_id}/share", headers=stranger_h).status_code,
                404,
            )

            # Владелец включает шаринг; повторный POST возвращает ту же самую ссылку
            share_res1 = client.post(f"/api/conversations/{chat_id}/share", headers=owner_h)
            self.assertEqual(share_res1.status_code, 200)
            share_data = share_res1.json()
            share_id = share_data["share_id"]
            self.assertTrue(share_id)
            self.assertEqual(share_data["url"], f"/s/{share_id}")
            self.assertTrue(share_data["is_shared"])

            share_res2 = client.post(f"/api/conversations/{chat_id}/share", headers=owner_h)
            self.assertEqual(share_res2.status_code, 200)
            self.assertEqual(share_res2.json()["share_id"], share_id)

            # Публичный GET /s/<share_id> работает без авторизации и безопасно экранирует HTML/XSS
            client.cookies.clear()
            pub_res = client.get(f"/s/{share_id}")
            self.assertEqual(pub_res.status_code, 200)
            html_body = pub_res.text
            self.assertIn("shared-page", html_body)
            self.assertIn("<strong>ответ</strong>", html_body)
            self.assertIn("https://docs.python.org/3/", html_body)
            self.assertIn("&lt;script&gt;alert(", html_body)
            self.assertNotIn("<script>alert('t')</script>", html_body)
            self.assertNotIn("<img src=x onerror=alert(1)>", html_body)
            self.assertNotIn("javascript:alert(1)", html_body)
            self.assertNotIn("Секретный факт памяти владельца", html_body)
            self.assertNotIn("Скрытые размышления", html_body)

            # Несуществующий share_id -> 404
            self.assertEqual(client.get("/s/nonexistent-share-id").status_code, 404)

            # Владелец отключает шаринг -> GET /s/<share_id> возвращает 404
            del_res = client.delete(f"/api/conversations/{chat_id}/share", headers=owner_h)
            self.assertEqual(del_res.status_code, 200)
            self.assertFalse(del_res.json()["is_shared"])
            self.assertEqual(client.get(f"/s/{share_id}").status_code, 404)

    def test_message_variants_regeneration_switching_user_edit_and_shared_view(self) -> None:
        import json as json_module

        answers = iter(["Вариант ответа один", "Вариант ответа два", "Ответ на отредактированный вопрос"])

        from contextlib import asynccontextmanager

        class _SequencedStreamClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json=None, timeout=None):  # noqa: A002
                next_text = next(answers, "Запасной ответ")
                lines = [
                    json_module.dumps(
                        {"message": {"role": "assistant", "content": next_text}, "done": False},
                        ensure_ascii=False,
                    ),
                    json_module.dumps(
                        {"message": {"role": "assistant", "content": ""}, "done": True},
                        ensure_ascii=False,
                    ),
                ]
                yield _FakeStreamResponse(200, lines=lines)

        with TestClient(app) as client:
            owner = self._register(client, "var_owner")
            stranger = self._register(client, "var_stranger")
            owner_h = self._auth_headers(owner["token"])
            stranger_h = self._auth_headers(stranger["token"])

            app.state.http_client = _SequencedStreamClient()

            # 1. Первый ответ создаёт 1 вариант (active_variant_index = 0)
            r1 = client.post(
                "/api/chat",
                json={"message": "Исходный вопрос", "mode": "manual", "model": "ilkor-flash", "search_mode": "off"},
                headers=owner_h,
            )
            self.assertEqual(r1.status_code, 200)
            chat_id = client.get("/api/chats", headers=owner_h).json()["chats"][0]["id"]
            msgs1 = client.get(f"/api/chats/{chat_id}", headers=owner_h).json()["messages"]
            self.assertEqual(len(msgs1), 2)
            user_msg_id = msgs1[0]["id"]
            asst_msg_id_v1 = msgs1[1]["id"]
            self.assertEqual(len(msgs1[1]["variants"]), 1)
            self.assertEqual(msgs1[1]["active_variant_index"], 0)
            self.assertEqual(msgs1[1]["content"], "Вариант ответа один")

            # 2. Перегенерация сохраняет оба варианта и делает второй активным
            r2 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": None,
                    "regenerate": True,
                    "regenerate_message_id": asst_msg_id_v1,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=owner_h,
            )
            self.assertEqual(r2.status_code, 200)
            msgs2 = client.get(f"/api/chats/{chat_id}", headers=owner_h).json()["messages"]
            self.assertEqual(len(msgs2), 2)
            asst_msg_id = msgs2[1]["id"]
            self.assertEqual(len(msgs2[1]["variants"]), 2)
            self.assertEqual(msgs2[1]["active_variant_index"], 1)
            self.assertEqual(msgs2[1]["variants"][0]["content"], "Вариант ответа один")
            self.assertEqual(msgs2[1]["variants"][1]["content"], "Вариант ответа два")
            self.assertEqual(msgs2[1]["content"], "Вариант ответа два")

            # 3. Проверка прав на переключение варианта и редактирование: 401 без сессии, 404 для чужого
            client.cookies.clear()
            self.assertEqual(
                client.patch(f"/api/messages/{asst_msg_id}/variant", json={"index": 0}).status_code,
                401,
            )
            self.assertEqual(
                client.patch(f"/api/messages/{user_msg_id}", json={"content": "Взлом"}).status_code,
                401,
            )
            self.assertEqual(
                client.patch(
                    f"/api/messages/{asst_msg_id}/variant", json={"index": 0}, headers=stranger_h
                ).status_code,
                404,
            )
            self.assertEqual(
                client.patch(
                    f"/api/messages/{user_msg_id}", json={"content": "Взлом"}, headers=stranger_h
                ).status_code,
                404,
            )
            self.assertEqual(
                client.patch(
                    f"/api/messages/{asst_msg_id}/variant", json={"index": 5}, headers=owner_h
                ).status_code,
                400,
            )

            # 4. Переключение активного варианта на 0 сохраняется в БД и отражается в GET /s/<share_id>
            sw0 = client.patch(
                f"/api/messages/{asst_msg_id}/variant",
                json={"index": 0},
                headers=owner_h,
            )
            self.assertEqual(sw0.status_code, 200)
            self.assertEqual(sw0.json()["message"]["active_variant_index"], 0)
            self.assertEqual(sw0.json()["message"]["content"], "Вариант ответа один")

            share_id = client.post(
                f"/api/conversations/{chat_id}/share", headers=owner_h
            ).json()["share_id"]

            pub0 = client.get(f"/s/{share_id}")
            self.assertEqual(pub0.status_code, 200)
            self.assertIn("Вариант ответа один", pub0.text)
            self.assertNotIn("Вариант ответа два", pub0.text)

            sw1 = client.patch(
                f"/api/messages/{asst_msg_id}/variant",
                json={"index": 1},
                headers=owner_h,
            )
            self.assertEqual(sw1.status_code, 200)
            pub1 = client.get(f"/s/{share_id}")
            self.assertIn("Вариант ответа два", pub1.text)
            self.assertNotIn("Вариант ответа один", pub1.text)

            # 5. Редактирование сообщения пользователя обновляет текст и усекает последующие сообщения
            self.assertEqual(
                client.patch(f"/api/messages/{user_msg_id}", json={"content": "   "}, headers=owner_h).status_code,
                400,
            )
            edit_res = client.patch(
                f"/api/messages/{user_msg_id}",
                json={"content": "Отредактированный вопрос"},
                headers=owner_h,
            )
            self.assertEqual(edit_res.status_code, 200)
            self.assertEqual(edit_res.json()["message"]["content"], "Отредактированный вопрос")
            self.assertEqual(edit_res.json()["deleted_after_count"], 1)

            msgs_after_edit = client.get(f"/api/chats/{chat_id}", headers=owner_h).json()["messages"]
            self.assertEqual(len(msgs_after_edit), 1)
            self.assertEqual(msgs_after_edit[0]["content"], "Отредактированный вопрос")

            # После усечения перегенерация (без regenerate_message_id) сразу даёт новый ответ на обновлённый текст
            r3 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": None,
                    "regenerate": True,
                    "regenerate_message_id": None,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=owner_h,
            )
            self.assertEqual(r3.status_code, 200)
            msgs_final = client.get(f"/api/chats/{chat_id}", headers=owner_h).json()["messages"]
            self.assertEqual(len(msgs_final), 2)
            self.assertEqual(msgs_final[0]["content"], "Отредактированный вопрос")
            self.assertEqual(msgs_final[1]["content"], "Ответ на отредактированный вопрос")
            self.assertEqual(len(msgs_final[1]["variants"]), 1)

    def test_regeneration_abort_preserves_prior_variants_empty_and_partial(self) -> None:
        import json as json_module
        from contextlib import asynccontextmanager

        mode_holder = {"mode": "normal", "text": "Вариант 1"}

        class _InterruptibleStreamResponse:
            def __init__(self, mode: str, text: str) -> None:
                self.status_code = 200
                self._mode = mode
                self._text = text

            async def aread(self) -> bytes:
                return b""

            async def aiter_lines(self):
                if self._mode == "abort_empty":
                    raise httpx.ReadTimeout("Client stopped before first token")
                if self._mode == "abort_partial":
                    yield json_module.dumps(
                        {"message": {"role": "assistant", "content": self._text}, "done": False},
                        ensure_ascii=False,
                    )
                    raise httpx.ReadTimeout("Stream interrupted mid-answer")
                yield json_module.dumps(
                    {"message": {"role": "assistant", "content": self._text}, "done": False},
                    ensure_ascii=False,
                )
                yield json_module.dumps(
                    {"message": {"role": "assistant", "content": ""}, "done": True},
                    ensure_ascii=False,
                )

        class _InterruptibleClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json=None, timeout=None):  # noqa: A002
                yield _InterruptibleStreamResponse(mode_holder["mode"], mode_holder["text"])

        with TestClient(app) as client:
            user = self._register(client, "abort_var_user")
            headers = self._auth_headers(user["token"])
            app.state.http_client = _InterruptibleClient()

            # 1. Создаём v1 и перегенерируем v2 (2 валидных варианта в БД)
            r1 = client.post(
                "/api/chat",
                json={"message": "Вопрос про варианты", "mode": "manual", "model": "ilkor-flash", "search_mode": "off"},
                headers=headers,
            )
            self.assertEqual(r1.status_code, 200)
            chat_id = client.get("/api/chats", headers=headers).json()["chats"][0]["id"]
            msg_v1_id = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]["id"]

            mode_holder["text"] = "Вариант 2"
            r2 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "regenerate": True,
                    "regenerate_message_id": msg_v1_id,
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            self.assertEqual(r2.status_code, 200)
            msg_v2 = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg_v2["variants"]), 2)

            # 2. Обрыв перегенерации ДО первых токенов -> восстанавливаются оба старых варианта, активный = v2
            mode_holder["mode"] = "abort_empty"
            r_empty = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "regenerate": True,
                    "regenerate_message_id": msg_v2["id"],
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            self.assertEqual(r_empty.status_code, 200)
            msg_after_empty = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg_after_empty["variants"]), 2)
            self.assertEqual(msg_after_empty["active_variant_index"], 1)
            self.assertEqual(msg_after_empty["content"], "Вариант 2")
            self.assertEqual(msg_after_empty["variants"][0]["content"], "Вариант 1")
            self.assertEqual(msg_after_empty["variants"][1]["content"], "Вариант 2")

            # 3. Обрыв перегенерации С ЧАСТИЧНЫМ текстом -> старые v1/v2 сохранены, частичный добавлен как v3
            mode_holder["mode"] = "abort_partial"
            mode_holder["text"] = "Частичный вариант 3"
            r_partial = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "regenerate": True,
                    "regenerate_message_id": msg_after_empty["id"],
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            self.assertEqual(r_partial.status_code, 200)
            msg_after_partial = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg_after_partial["variants"]), 3)
            self.assertEqual(msg_after_partial["active_variant_index"], 2)
            self.assertEqual(msg_after_partial["content"], "Частичный вариант 3")
            self.assertEqual(msg_after_partial["variants"][0]["content"], "Вариант 1")
            self.assertEqual(msg_after_partial["variants"][1]["content"], "Вариант 2")
            self.assertEqual(msg_after_partial["variants"][2]["content"], "Частичный вариант 3")

    def test_same_model_regeneration_identical_text_and_consecutive_variants(self) -> None:
        import json as json_module
        from contextlib import asynccontextmanager

        class _IdenticalAnswerClient(_FakeOllamaHttpClient):
            @asynccontextmanager
            async def stream(self, method: str, url: str, json=None, timeout=None):  # noqa: A002
                lines = [
                    json_module.dumps(
                        {"message": {"role": "assistant", "content": "Одинаковый ответ модели"}, "done": False},
                        ensure_ascii=False,
                    ),
                    json_module.dumps(
                        {"message": {"role": "assistant", "content": ""}, "done": True},
                        ensure_ascii=False,
                    ),
                ]
                yield _FakeStreamResponse(200, lines=lines)

        with TestClient(app) as client:
            user = self._register(client, "same_model_regen_u")
            headers = self._auth_headers(user["token"])
            app.state.http_client = _IdenticalAnswerClient()

            # 1. Первый ответ
            r1 = client.post(
                "/api/chat",
                json={"message": "Скажи привет", "mode": "manual", "model": "ilkor-flash", "search_mode": "off"},
                headers=headers,
            )
            self.assertEqual(r1.status_code, 200)
            chat_id = client.get("/api/chats", headers=headers).json()["chats"][0]["id"]
            msg1 = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg1["variants"]), 1)

            # 2. Обычная перегенерация той же моделью с тем же текстом -> len(variants) == 2 и SSE done содержит variants
            r2 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": None,
                    "regenerate": True,
                    "regenerate_message_id": msg1["id"],
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            self.assertEqual(r2.status_code, 200)
            done_events_2 = [data for ev, data in parse_sse_events(r2.text) if ev == "done"]
            self.assertTrue(done_events_2)
            self.assertEqual(len(done_events_2[-1]["variants"]), 2)
            self.assertEqual(done_events_2[-1]["active_variant_index"], 1)

            msg2 = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg2["variants"]), 2)
            self.assertEqual(msg2["active_variant_index"], 1)
            self.assertEqual(msg2["id"], done_events_2[-1]["message_id"])

            # 3. Повторная перегенерация подряд -> len(variants) == 3, active_variant_index == 2
            r3 = client.post(
                "/api/chat",
                json={
                    "chat_id": chat_id,
                    "message": None,
                    "regenerate": True,
                    "regenerate_message_id": msg2["id"],
                    "mode": "manual",
                    "model": "ilkor-flash",
                    "search_mode": "off",
                },
                headers=headers,
            )
            self.assertEqual(r3.status_code, 200)
            done_events_3 = [data for ev, data in parse_sse_events(r3.text) if ev == "done"]
            self.assertEqual(len(done_events_3[-1]["variants"]), 3)
            self.assertEqual(done_events_3[-1]["active_variant_index"], 2)

            msg3 = client.get(f"/api/chats/{chat_id}", headers=headers).json()["messages"][1]
            self.assertEqual(len(msg3["variants"]), 3)
            self.assertEqual(msg3["active_variant_index"], 2)


    def test_admin_audit_logs_recording_filtering_pagination_and_access(self) -> None:
        from backend.db.audit import log_admin_action

        with TestClient(app) as client:
            admin_reg = self._register(client, "audit_admin")
            user_reg = self._register(client, "audit_member")
            admin_headers = self._auth_headers(admin_reg["token"])
            user_headers = self._auth_headers(user_reg["token"])
            member_id = user_reg["user"]["id"]

            # Обычный пользователь получает 403 на GET /api/admin/logs
            forbidden = client.get("/api/admin/logs", headers=user_headers)
            self.assertEqual(forbidden.status_code, 403)

            # 1. Смена роли
            r1 = client.patch(
                f"/api/admin/users/{member_id}/role",
                json={"role": "admin"},
                headers=admin_headers,
            )
            self.assertEqual(r1.status_code, 200)
            r1b = client.patch(
                f"/api/admin/users/{member_id}/role",
                json={"role": "user"},
                headers=admin_headers,
            )
            self.assertEqual(r1b.status_code, 200)

            # 2. Блокировка и разблокировка
            r2 = client.patch(
                f"/api/admin/users/{member_id}",
                json={"is_blocked": True},
                headers=admin_headers,
            )
            self.assertEqual(r2.status_code, 200)
            r2b = client.patch(
                f"/api/admin/users/{member_id}",
                json={"is_blocked": False},
                headers=admin_headers,
            )
            self.assertEqual(r2b.status_code, 200)

            # 3. Сброс квоты
            r3 = client.post(
                f"/api/admin/users/{member_id}/reset-quota",
                headers=admin_headers,
            )
            self.assertEqual(r3.status_code, 200)

            # 4. Обновление глобальных лимитов
            r4 = client.patch(
                "/api/admin/settings/limits",
                json={"free_daily_limit": 25},
                headers=admin_headers,
            )
            self.assertEqual(r4.status_code, 200)

            # 5. Создание и удаление промокода
            r5 = client.post(
                "/api/admin/promos",
                json={"code": "AUDIT-TEST-30", "plan": "pro", "duration_days": 30, "max_uses": 5},
                headers=admin_headers,
            )
            self.assertEqual(r5.status_code, 201)
            promo_id = r5.json()["promo"]["id"]

            r6 = client.delete(f"/api/admin/promos/{promo_id}", headers=admin_headers)
            self.assertEqual(r6.status_code, 200)

            # Проверка полного списка
            all_res = client.get("/api/admin/logs?limit=50&offset=0", headers=admin_headers)
            self.assertEqual(all_res.status_code, 200)
            body = all_res.json()
            self.assertEqual(body["total"], 8)
            self.assertEqual(len(body["logs"]), 8)
            actions_seen = {row["action"] for row in body["logs"]}
            self.assertEqual(
                actions_seen,
                {
                    "user_role_update",
                    "user_ban",
                    "user_unban",
                    "user_quota_reset",
                    "limits_update",
                    "promo_create",
                    "promo_delete",
                },
            )
            for row in body["logs"]:
                self.assertEqual(row["admin_username"], "audit_admin")
                self.assertTrue(row["created_at"])

            # Фильтр по action
            ban_res = client.get("/api/admin/logs?action=user_ban", headers=admin_headers)
            self.assertEqual(ban_res.status_code, 200)
            self.assertEqual(ban_res.json()["total"], 1)
            self.assertEqual(ban_res.json()["logs"][0]["target_id"], str(member_id))

            # Поиск q
            search_res = client.get("/api/admin/logs?q=AUDIT-TEST-30", headers=admin_headers)
            self.assertEqual(search_res.status_code, 200)
            self.assertEqual(search_res.json()["total"], 2)

            # Пагинация
            page1 = client.get("/api/admin/logs?limit=3&offset=0", headers=admin_headers).json()
            page2 = client.get("/api/admin/logs?limit=3&offset=3", headers=admin_headers).json()
            self.assertEqual(page1["total"], 8)
            self.assertEqual(len(page1["logs"]), 3)
            self.assertEqual(len(page2["logs"]), 3)
            ids1 = {r["id"] for r in page1["logs"]}
            ids2 = {r["id"] for r in page2["logs"]}
            self.assertTrue(ids1.isdisjoint(ids2))

            # Санитизация секретов в details
            sanitized = log_admin_action(
                admin_id=admin_reg["user"]["id"],
                admin_username="audit_admin",
                action="user_update",
                target_type="user",
                target_id=str(member_id),
                details={"username": "audit_member", "password": "secret", "token": "abc"},
                ip="127.0.0.1",
                db_path=self._db_path,
            )
            self.assertEqual(sanitized["details"], {"username": "audit_member"})

            # Безопасный сбой: ошибка записи в admin_logs не ломает основное действие админа
            with patch("backend.routes.auth.log_admin_action", side_effect=RuntimeError("db down")):
                res_safe = client.post(
                    f"/api/admin/users/{member_id}/reset-quota",
                    headers=admin_headers,
                )
                self.assertEqual(res_safe.status_code, 200)

        # Проверка i18n-ключей на 3 языках (en, ru, ka)
        repo_root = Path(__file__).resolve().parent.parent
        i18n_src = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        for key in (
            "admin.subtab_logs",
            "admin.logs_action_all",
            "admin.logs_col_time",
            "admin.logs_col_admin",
            "admin.logs_col_action",
            "admin.logs_col_target",
            "admin.logs_col_details",
            "admin.logs_col_ip",
            "admin.logs_empty",
            "admin.logs_load_more",
        ):
            self.assertEqual(i18n_src.count(f'"{key}":'), 3, key)


class FrontendStaticTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_i18n_has_same_keys_in_all_languages(self) -> None:
        src = (self.ROOT / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        required = ["error.http_server", "error.payload_too_large"]
        for key in required:
            self.assertEqual(src.count(f'"{key}":'), 3, key)

    def test_stop_generation_keeps_controller_for_stream_cleanup(self) -> None:
        js = (self.ROOT / "static" / "js" / "chat.js").read_text(encoding="utf-8")
        m = re.search(r"function stopGeneration\(\) \{(.*?)\n\}", js, re.S)
        self.assertIsNotNone(m)
        self.assertNotIn("abortController = null", m.group(1))

    def test_studios_worker_watchdog_and_guarded_ai_apply(self) -> None:
        charts_js = _read_charts_js_bundle(self.ROOT)
        slides_js = _read_slides_js_bundle(self.ROOT)
        i18n = (self.ROOT / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn("armRunWatchdog", charts_js)
        self.assertIn("clearRunWatchdog();", charts_js)
        self.assertIn("worker.terminate()", charts_js)
        self.assertIn("targetSlideIndex", slides_js)
        self.assertIn("targetProjectId", slides_js)
        # Non-guest users must not wipe the shared legacy (unscoped) transfer keys.
        self.assertNotIn("\n      localStorage.removeItem(CHAT_TO_SLIDES_KEY);", slides_js)
        self.assertNotIn("\n      localStorage.removeItem(CHAT_TO_CHARTS_KEY);", charts_js)
        self.assertNotIn("\n        localStorage.removeItem(CHAT_TO_SLIDES_KEY);", slides_js)
        self.assertNotIn("\n        localStorage.removeItem(CHAT_TO_CHARTS_KEY);", charts_js)
        for key in ("charts.run_timeout", "charts.send_storage_failed"):
            self.assertEqual(i18n.count(f'"{key}":'), 3, key)


if __name__ == "__main__":
    unittest.main()
