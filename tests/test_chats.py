"""Тесты чатов, сообщений, папок, глобальной памяти, шаринга, перегенерации, фидбека и стриминга."""

from __future__ import annotations

from tests.base import *
from tests.base import (
    _FakeJsonResponse,
    _FakeOllamaHttpClient,
    _FakeStreamResponse,
    _build_docx_bytes,
    _build_minimal_pdf_bytes,
    _json_str,
    _read_app_js_bundle,
    _read_base_css_bundle,
    _read_charts_js_bundle,
    _read_slides_js_bundle,
)


class ChatTests(IlkorPortalTestCase):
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


if __name__ == "__main__":
    unittest.main()
