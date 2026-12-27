"""Тесты загрузки/парсинга файлов, зрения, экспорта DOCX/PPTX/PDF, TTS, студий и статических проверок."""

from __future__ import annotations

from tests.base import *
from tests.base import (
    _APP_JS_MODULE_NAMES,
    _BASE_CSS_MODULE_NAMES,
    _CHARTS_JS_MODULE_NAMES,
    _FakeJsonResponse,
    _FakeOllamaHttpClient,
    _FakeStreamResponse,
    _SLIDES_JS_MODULE_NAMES,
    _build_docx_bytes,
    _build_minimal_pdf_bytes,
    _json_str,
    _read_app_js_bundle,
    _read_base_css_bundle,
    _read_charts_js_bundle,
    _read_slides_js_bundle,
)


class FilesExportAndStudiosTests(IlkorPortalTestCase):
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

    def test_csv_xlsx_pptx_direct_parsing_and_safety(self) -> None:
        import openpyxl
        from pptx import Presentation
        from pptx.util import Inches

        # 1. CSV с разделителем ';', кириллицей (cp1251) и экранированием '|' и переносов
        csv_text = 'Имя;Отдел;Комментарий\nИван;R&D;"Строка 1\nс | пайпом"\nАнна;QA;OK\n'
        csv_res = extract_file_text("report.csv", csv_text.encode("cp1251"))
        self.assertEqual(csv_res["extension"], ".csv")
        self.assertIn("| Имя | Отдел | Комментарий |", csv_res["extracted_text"])
        self.assertIn("| --- | --- | --- |", csv_res["extracted_text"])
        self.assertIn("Строка 1 с \\| пайпом", csv_res["extracted_text"])

        # 2. XLSX с несколькими листами
        wb = openpyxl.Workbook()
        ws1 = wb.active
        ws1.title = "Продажи"
        ws1.append(["Месяц", "Выручка"])
        ws1.append(["Январь", 120000])
        ws1.append(["Февраль", 145000])
        ws2 = wb.create_sheet("Итоги")
        ws2.append(["Метрика", "Значение"])
        ws2.append(["Всего", 265000])
        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        wb.close()
        xlsx_bytes = xlsx_buf.getvalue()

        xlsx_res = extract_file_text("metrics.xlsx", xlsx_bytes)
        self.assertEqual(xlsx_res["extension"], ".xlsx")
        self.assertIn("### Лист: Продажи", xlsx_res["extracted_text"])
        self.assertIn("| Месяц | Выручка |", xlsx_res["extracted_text"])
        self.assertIn("### Лист: Итоги", xlsx_res["extracted_text"])
        self.assertIn("| Всего | 265000 |", xlsx_res["extracted_text"])

        # Подмена сигнатуры .xlsx отклоняется (400), а превышение лимита распаковки — 413
        with self.assertRaises(FileParseError) as fake_xlsx:
            extract_file_text("fake.xlsx", b"not-a-zip")
        self.assertEqual(fake_xlsx.exception.status_code, 400)
        with patch("backend.file_parser.MAX_DOCX_UNCOMPRESSED_BYTES", 64):
            with self.assertRaises(FileParseError) as bomb_xlsx:
                extract_file_text("bomb.xlsx", xlsx_bytes)
            self.assertEqual(bomb_xlsx.exception.status_code, 413)

        # 3. PPTX с текстом, таблицей и заметками докладчика
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        title_box = slide.shapes.title
        if title_box is not None:
            title_box.text = "Квартальный отчёт"
        tbl = slide.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(5), Inches(1.5)).table
        tbl.cell(0, 0).text = "KPI"
        tbl.cell(0, 1).text = "Результат"
        tbl.cell(1, 0).text = "Рост"
        tbl.cell(1, 1).text = "+24%"
        slide.notes_slide.notes_text_frame.text = "Акцентировать внимание на росте выручки."
        pptx_buf = io.BytesIO()
        prs.save(pptx_buf)
        pptx_bytes = pptx_buf.getvalue()

        pptx_res = extract_file_text("deck.pptx", pptx_bytes)
        self.assertEqual(pptx_res["extension"], ".pptx")
        self.assertIn("### Слайд 1", pptx_res["extracted_text"])
        self.assertIn("Квартальный отчёт", pptx_res["extracted_text"])
        self.assertIn("| KPI | Результат |", pptx_res["extracted_text"])
        self.assertIn("| Рост | +24% |", pptx_res["extracted_text"])
        self.assertIn("**Заметки докладчика:** Акцентировать внимание на росте выручки.", pptx_res["extracted_text"])

        with self.assertRaises(FileParseError) as fake_pptx:
            extract_file_text("fake.pptx", b"not-a-pptx")
        self.assertEqual(fake_pptx.exception.status_code, 400)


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
