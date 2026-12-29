"""Тесты промокодов, суточных квот моделей, подписок и Pro-доступа."""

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


class QuotaTests(IlkorPortalTestCase):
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
                    self.assertEqual(ultra_err.json().get("error_code"), "model_coming_soon")
                    self.assertIn("in preparation", ultra_err.json()["detail"])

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

        # Проверяем, что хелпер сайдбара и карточка Авто используют getEffectiveQuotaDisplay
        self.assertGreaterEqual(app_js.count("getEffectiveQuotaDisplay("), 3)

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


if __name__ == "__main__":
    unittest.main()
