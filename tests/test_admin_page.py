"""Тесты бэкенда расширенной админ-панели и аналитики (/api/admin/analytics, /api/admin/security-events, /api/admin/users)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as app_module
import config as app_config
from backend.auth import hash_password
from backend.database import (
    check_and_consume_quota,
    create_user,
    get_admin_analytics,
    init_db,
    record_security_event,
    summarize_feedback_dataset,
    upsert_studio_project,
)
from config import FLASH_MODEL_ID, PRO_MODEL_ID


class AdminAnalyticsBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_path = self.tmp_dir / "test_admin_analytics.db"
        self.feedback_path = self.tmp_dir / "feedback.jsonl"
        init_db(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _login(self, client: TestClient, username: str, password: str) -> None:
        res = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
            headers={"Origin": "http://testserver"},
        )
        self.assertEqual(res.status_code, 200, res.text)

    def test_analytics_and_security_events_require_admin_and_set_no_store(self) -> None:
        create_user("boss_admin", hash_password("AdminPass123"), self.db_path)
        create_user("regular_u", hash_password("UserPass123"), self.db_path)

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}

            # Гость -> 401
            self.assertEqual(client.get("/api/admin/analytics").status_code, 401)
            self.assertEqual(client.get("/api/admin/security-events").status_code, 401)

            # Обычный пользователь -> 403
            self._login(client, "regular_u", "UserPass123")
            self.assertEqual(client.get("/api/admin/analytics").status_code, 403)
            self.assertEqual(client.get("/api/admin/security-events").status_code, 403)

            # Админ -> 200 + Cache-Control: no-store
            self._login(client, "boss_admin", "AdminPass123")
            with patch.object(app_config, "get_feedback_path", return_value=self.feedback_path):
                r_an = client.get("/api/admin/analytics?days=7")
                self.assertEqual(r_an.status_code, 200)
                self.assertEqual(r_an.headers.get("cache-control"), "no-store")
                body = r_an.json()
                self.assertEqual(body["days"], 7)
                self.assertEqual(len(body["daily_requests"]), 7)
                self.assertEqual(len(body["registrations_by_day"]), 7)
                self.assertIn("studios_summary", body)
                self.assertIn("feedback_summary", body)

                r_sec = client.get("/api/admin/security-events?limit=10&offset=0")
                self.assertEqual(r_sec.status_code, 200)
                self.assertEqual(r_sec.headers.get("cache-control"), "no-store")
                sec_body = r_sec.json()
                self.assertIn("events", sec_body)
                self.assertIn("total", sec_body)
                self.assertGreaterEqual(sec_body["total"], 2)

    def test_admin_users_filters_sorting_and_pagination(self) -> None:
        u_admin = create_user("alpha_admin", hash_password("Pass12345"), self.db_path)
        u_charlie = create_user("charlie_u", hash_password("Pass12345"), self.db_path)
        u_bravo = create_user("bravo_u", hash_password("Pass12345"), self.db_path)
        u_delta = create_user("delta_u", hash_password("Pass12345"), self.db_path)

        # Накрутим использование у bravo_u для проверки сортировки usage_desc
        check_and_consume_quota(u_bravo["id"], db_path=self.db_path, model_id=FLASH_MODEL_ID)
        check_and_consume_quota(u_bravo["id"], db_path=self.db_path, model_id=FLASH_MODEL_ID)
        check_and_consume_quota(u_charlie["id"], db_path=self.db_path, model_id=FLASH_MODEL_ID)

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}
            self._login(client, u_admin["username"], "Pass12345")

            # Обратная совместимость: без limit возвращаются все 4 + total == 4
            r_all = client.get("/api/admin/users")
            self.assertEqual(r_all.status_code, 200)
            self.assertEqual(r_all.headers.get("cache-control"), "no-store")
            d_all = r_all.json()
            self.assertEqual(d_all["total"], 4)
            self.assertEqual(len(d_all["users"]), 4)

            # Фильтр по роли
            r_admins = client.get("/api/admin/users?role=admin")
            self.assertEqual(r_admins.status_code, 200)
            self.assertEqual(r_admins.json()["total"], 1)
            self.assertEqual(r_admins.json()["users"][0]["username"], "alpha_admin")

            # Сортировка по имени + пагинация
            r_page = client.get("/api/admin/users?role=user&sort=username_asc&limit=2&offset=1")
            self.assertEqual(r_page.status_code, 200)
            d_page = r_page.json()
            self.assertEqual(d_page["total"], 3)
            self.assertEqual([u["username"] for u in d_page["users"]], ["charlie_u", "delta_u"])

            # Сортировка по usage_desc -> bravo_u первый (2 запроса)
            r_usage = client.get("/api/admin/users?role=user&sort=usage_desc&limit=2&offset=0")
            self.assertEqual(r_usage.status_code, 200)
            self.assertEqual(
                [u["username"] for u in r_usage.json()["users"]],
                ["bravo_u", "charlie_u"],
            )

    def test_analytics_aggregation_models_studios_top_users_and_feedback(self) -> None:
        u_admin = create_user("an_admin", hash_password("Pass12345"), self.db_path)
        u_member = create_user("an_member", hash_password("Pass12345"), self.db_path)

        check_and_consume_quota(u_member["id"], db_path=self.db_path, model_id=FLASH_MODEL_ID)
        check_and_consume_quota(u_member["id"], db_path=self.db_path, model_id=FLASH_MODEL_ID)
        check_and_consume_quota(u_admin["id"], db_path=self.db_path, model_id=PRO_MODEL_ID)

        upsert_studio_project(
            u_member["id"], "slides", "deck-1", "Demo Deck", '{"slides":[]}', db_path=self.db_path
        )
        upsert_studio_project(
            u_admin["id"], "charts", "chart-1", "Sales", '{"rows":[]}', db_path=self.db_path
        )

        # Пишем валидные + битую + пустую строки в feedback.jsonl
        lines = [
            json.dumps({"rating": "up", "model": FLASH_MODEL_ID, "prompt": "SECRET_PROMPT", "response": "ok"}),
            "NOT VALID JSON {{{",
            "",
            json.dumps({"rating": "down", "model": FLASH_MODEL_ID, "prompt": "p2", "response": "r2"}),
            json.dumps({"rating": "up", "model": PRO_MODEL_ID, "prompt": "p3", "response": "r3"}),
            json.dumps({"rating": "weird_value", "model": PRO_MODEL_ID}),
        ]
        self.feedback_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

        data = get_admin_analytics(days=7, db_path=self.db_path, feedback_path=self.feedback_path)
        self.assertEqual(data["total_requests"], 3)
        self.assertEqual(data["daily_requests"][-1]["total"], 3)
        self.assertEqual(data["models_breakdown"][0]["model_id"], FLASH_MODEL_ID)
        self.assertEqual(data["models_breakdown"][0]["requests"], 2)
        breakdown_ids = [m["model_id"] for m in data["models_breakdown"]]
        for active_mid in app_config.ACTIVE_MODEL_IDS:
            self.assertIn(active_mid, breakdown_ids)
        self.assertTrue(all(m.get("name") for m in data["models_breakdown"]))
        self.assertEqual(data["top_users"][0]["username"], "an_member")
        self.assertEqual(data["top_users"][0]["requests"], 2)
        self.assertEqual(data["studios_summary"]["slides_projects"], 1)
        self.assertEqual(data["studios_summary"]["charts_projects"], 1)
        self.assertEqual(data["studios_summary"]["total_projects"], 2)
        self.assertGreater(data["studios_summary"]["total_bytes"], 0)

        fb = data["feedback_summary"]
        self.assertTrue(fb["exists"])
        self.assertFalse(fb["truncated"])
        self.assertEqual(fb["total"], 3)
        self.assertEqual(fb["up"], 2)
        self.assertEqual(fb["down"], 1)
        self.assertEqual(fb["up_rate"], 66.7)
        self.assertEqual(fb["by_model"][FLASH_MODEL_ID], {"up": 1, "down": 1, "total": 2})
        self.assertEqual(fb["by_model"][PRO_MODEL_ID], {"up": 1, "down": 0, "total": 1})
        self.assertNotIn("SECRET_PROMPT", json.dumps(fb))

    def test_feedback_summary_handles_missing_empty_and_truncation(self) -> None:
        # 1. Отсутствующий файл
        missing = summarize_feedback_dataset(self.tmp_dir / "does_not_exist.jsonl")
        self.assertFalse(missing["exists"])
        self.assertEqual(missing["total"], 0)

        # 2. Пустой файл
        empty_path = self.tmp_dir / "empty.jsonl"
        empty_path.write_text("", encoding="utf-8")
        empty = summarize_feedback_dataset(empty_path)
        self.assertTrue(empty["exists"])
        self.assertEqual(empty["total"], 0)

        # 3. Лимит строк (max_lines=2) выставляет truncated=True
        many_path = self.tmp_dir / "many.jsonl"
        many_path.write_text(
            "\n".join(json.dumps({"rating": "up", "model": FLASH_MODEL_ID}) for _ in range(5)) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        trunc = summarize_feedback_dataset(many_path, max_lines=2)
        self.assertTrue(trunc["truncated"])
        self.assertEqual(trunc["total"], 2)

    def test_admin_security_events_filtering_and_pagination(self) -> None:
        u_admin = create_user("sec_admin", hash_password("Pass12345"), self.db_path)
        u_bob = create_user("sec_bob", hash_password("Pass12345"), self.db_path)

        record_security_event(
            u_bob["id"],
            "login_failed",
            device_label="Firefox · Linux",
            ip_address="203.0.113.55",
            db_path=self.db_path,
        )
        record_security_event(
            u_bob["id"],
            "password_changed",
            device_label="Chrome · Windows",
            ip_address="198.51.100.10",
            db_path=self.db_path,
        )

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}
            self._login(client, u_admin["username"], "Pass12345")

            # Фильтр по event_type=login_failed
            r_fail = client.get("/api/admin/security-events?event_type=login_failed")
            self.assertEqual(r_fail.status_code, 200)
            d_fail = r_fail.json()
            self.assertEqual(d_fail["total"], 1)
            self.assertEqual(d_fail["events"][0]["username"], "sec_bob")
            self.assertEqual(d_fail["events"][0]["ip_address"], "203.0.113.55")

            # Поиск по IP / username
            r_q = client.get("/api/admin/security-events?q=198.51.100.10")
            self.assertEqual(r_q.status_code, 200)
            self.assertEqual(r_q.json()["total"], 1)
            self.assertEqual(r_q.json()["events"][0]["event_type"], "password_changed")

            # Пагинация
            r_p = client.get("/api/admin/security-events?limit=1&offset=1")
            self.assertEqual(r_p.status_code, 200)
            self.assertEqual(len(r_p.json()["events"]), 1)
            self.assertGreaterEqual(r_p.json()["total"], 3)

    def test_admin_html_route_access_and_security_headers(self) -> None:
        create_user("page_admin", hash_password("AdminPass123"), self.db_path)
        create_user("page_user", hash_password("UserPass123"), self.db_path)

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}

            # Гость -> 302 редирект на /
            r_guest = client.get("/admin", follow_redirects=False)
            self.assertEqual(r_guest.status_code, 302)
            self.assertEqual(r_guest.headers.get("location"), "/")

            # Обычный пользователь -> 403 без утечки админской разметки
            self._login(client, "page_user", "UserPass123")
            r_user = client.get("/admin", follow_redirects=False)
            self.assertEqual(r_user.status_code, 403)
            self.assertNotIn("admin-page-shell", r_user.text)
            self.assertNotIn("ap-users-tbody", r_user.text)
            self.assertEqual(r_user.headers.get("x-frame-options"), "DENY")

            # Админ -> 200 + заголовки безопасности и кеш-бастинг
            self._login(client, "page_admin", "AdminPass123")
            r_admin = client.get("/admin", follow_redirects=False)
            self.assertEqual(r_admin.status_code, 200)
            self.assertIn("no-store", r_admin.headers.get("cache-control", ""))
            self.assertEqual(r_admin.headers.get("x-frame-options"), "DENY")
            self.assertEqual(r_admin.headers.get("referrer-policy"), "no-referrer")
            self.assertEqual(r_admin.headers.get("x-content-type-options"), "nosniff")
            self.assertIn("admin-page-shell", r_admin.text)
            self.assertIn("/static/css/admin.css?v=", r_admin.text)
            self.assertNotIn("cdn.jsdelivr.net", r_admin.text)

    def test_admin_css_no_hardcoded_colors_and_html_i18n_keys(self) -> None:
        import re

        root = Path(__file__).resolve().parent.parent
        admin_css = (root / "static" / "css" / "admin.css").read_text(encoding="utf-8")
        # В admin.css не должно быть жёстко заданных цветов (HEX, rgb/rgba, hsl/hsla)
        css_no_comments = re.sub(r"/\*.*?\*/", "", admin_css, flags=re.S)
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", css_no_comments))
        self.assertIsNone(re.search(r"\b(?:rgba?|hsla?)\s*\(", css_no_comments))

        # Все data-i18n* ключи в static/admin.html должны присутствовать в i18n.js во всех 3 языках
        admin_html = (root / "static" / "admin.html").read_text(encoding="utf-8")
        i18n_src = (root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        keys = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', admin_html))
        self.assertGreater(len(keys), 20)
        for key in sorted(keys):
            self.assertEqual(
                i18n_src.count(f'"{key}":'),
                3,
                f"i18n key {key!r} must exist in en, ru, and ka",
            )

        # В компактной мини-админке index.html есть ссылка на /admin
        index_html = (root / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/admin"', index_html)

    def test_admin_page_js_safety_and_lifecycle_contracts(self) -> None:
        root = Path(__file__).resolve().parent.parent
        admin_html = (root / "static" / "admin.html").read_text(encoding="utf-8")
        js_path = root / "static" / "js" / "admin_page.js"
        self.assertTrue(js_path.is_file())
        self.assertIn("/static/js/admin_page.js", admin_html)

        js_src = js_path.read_text(encoding="utf-8")
        # Безопасный DOM-рендер: без innerHTML/outerHTML/document.write и без внешних CDN
        self.assertNotIn("innerHTML", js_src)
        self.assertNotIn("outerHTML", js_src)
        self.assertNotIn("document.write", js_src)
        self.assertNotIn("cdn.jsdelivr.net", js_src)

        # Обязательные контракты сессии, видимости вкладки и API
        self.assertIn('credentials: "same-origin"', js_src)
        self.assertIn("visibilitychange", js_src)
        self.assertIn("beforeunload", js_src)
        self.assertIn("/api/admin/analytics", js_src)
        self.assertIn("/api/admin/monitoring", js_src)
        self.assertIn("/api/admin/security-events", js_src)
        self.assertIn("/api/admin/feedback/export", js_src)
        self.assertNotIn("👍", js_src)
        self.assertNotIn("👎", js_src)

    def test_admin_monitoring_endpoint_permissions_and_payload(self) -> None:
        from backend.routes import admin as admin_route

        create_user("mon_admin", hash_password("AdminPass123"), self.db_path)
        create_user("mon_user", hash_password("UserPass123"), self.db_path)

        async def _fake_ps(_client):
            return {
                "online": True,
                "models": [
                    {
                        "name": "ilkor-ai-flash:latest",
                        "size": 3200000000,
                        "size_vram": 3200000000,
                        "expires_at": "2099-01-01T00:00:00Z",
                        "remaining_seconds": 300,
                    }
                ],
            }

        async def _fake_status(_client):
            return {"online": True, "installed_models": ["ilkor-ai-flash:latest"]}

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}

            # Гость -> 401
            self.assertEqual(client.get("/api/admin/monitoring").status_code, 401)

            # Обычный пользователь -> 403
            self._login(client, "mon_user", "UserPass123")
            self.assertEqual(client.get("/api/admin/monitoring").status_code, 403)

            # Админ -> 200 + no-store + структура
            self._login(client, "mon_admin", "AdminPass123")
            with (
                patch.object(admin_route, "fetch_ollama_ps", side_effect=_fake_ps),
                patch.object(admin_route, "check_ollama_status", side_effect=_fake_status),
                patch.object(admin_route, "collect_gpu_metrics", return_value={"available": False, "gpus": []}),
            ):
                r_mon = client.get("/api/admin/monitoring")
                self.assertEqual(r_mon.status_code, 200)
                self.assertEqual(r_mon.headers.get("cache-control"), "no-store")
                body = r_mon.json()
                self.assertIn("host", body)
                self.assertIn("cpu", body["host"])
                self.assertIn("ram", body["host"])
                self.assertIn("disk", body["host"])
                self.assertIn("gpu", body)
                self.assertFalse(body["gpu"]["available"])
                self.assertTrue(body["ollama"]["online"])
                self.assertEqual(len(body["ollama"]["running_models"]), 1)
                self.assertEqual(body["ollama"]["running_models"][0]["name"], "ilkor-ai-flash:latest")
                self.assertIn("active_generations", body["portal"])
                self.assertIn("max_concurrent_ollama", body["portal"])

    def test_admin_unload_model_permissions_and_audit(self) -> None:
        from backend.routes import admin as admin_route

        create_user("unl_admin", hash_password("AdminPass123"), self.db_path)
        create_user("unl_user", hash_password("UserPass123"), self.db_path)

        called_models: list[str] = []

        async def _fake_unload(_client, model_name: str):
            called_models.append(model_name)
            return {"unloaded": True, "model": model_name, "status_code": 200}

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}

            # Гость -> 401
            self.assertEqual(
                client.post(
                    "/api/admin/monitoring/unload-model",
                    json={"model": "ilkor-ai-flash:latest"},
                    headers={"Origin": "http://testserver"},
                ).status_code,
                401,
            )

            # Обычный пользователь -> 403
            self._login(client, "unl_user", "UserPass123")
            self.assertEqual(
                client.post(
                    "/api/admin/monitoring/unload-model",
                    json={"model": "ilkor-ai-flash:latest"},
                    headers={"Origin": "http://testserver"},
                ).status_code,
                403,
            )

            # Админ -> 200 + no-store + аудит-лог
            self._login(client, "unl_admin", "AdminPass123")
            with patch.object(admin_route, "unload_ollama_model", side_effect=_fake_unload):
                r_ok = client.post(
                    "/api/admin/monitoring/unload-model",
                    json={"model": "ilkor-ai-flash:latest"},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(r_ok.headers.get("cache-control"), "no-store")
                self.assertEqual(called_models, ["ilkor-ai-flash:latest"])

            logs = client.get("/api/admin/logs?action=ollama_model_unload").json()["logs"]
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0]["target_id"], "ilkor-ai-flash:latest")

    def test_admin_revoke_sessions_and_reset_password_no_leak(self) -> None:
        from backend.database import create_session, list_user_sessions

        u_admin = create_user("rst_admin", hash_password("AdminPass123"), self.db_path)
        u_victim = create_user("rst_victim", hash_password("OldPass12345"), self.db_path)
        create_session(u_victim["id"], self.db_path, device_label="Chrome · Windows")
        create_session(u_victim["id"], self.db_path, device_label="Safari · iPhone")

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}
            self._login(client, u_admin["username"], "AdminPass123")

            # 1. Отзыв всех сессий пользователя
            r_rev = client.post(
                f"/api/admin/users/{u_victim['id']}/revoke-sessions",
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_rev.status_code, 200)
            self.assertEqual(r_rev.headers.get("cache-control"), "no-store")
            self.assertEqual(r_rev.json()["revoked_count"], 2)
            self.assertEqual(list_user_sessions(u_victim["id"], None, self.db_path), [])

            # 2. Нельзя сбросить собственный пароль через админ-кнопку -> 400
            r_self = client.post(
                f"/api/admin/users/{u_admin['id']}/reset-password",
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_self.status_code, 400)

            # 3. Сброс пароля пользователю + проверка отсутствия утечки в логах
            create_session(u_victim["id"], self.db_path, device_label="Edge · Windows")
            r_rst = client.post(
                f"/api/admin/users/{u_victim['id']}/reset-password",
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_rst.status_code, 200)
            self.assertEqual(r_rst.headers.get("cache-control"), "no-store")
            temp_pw = r_rst.json()["temporary_password"]
            self.assertGreaterEqual(len(temp_pw), 12)
            self.assertEqual(list_user_sessions(u_victim["id"], None, self.db_path), [])

            # Пароль НЕ попал ни в admin_logs, ни в security_events
            logs_raw = json.dumps(client.get("/api/admin/logs").json())
            sec_raw = json.dumps(client.get("/api/admin/security-events").json())
            self.assertNotIn(temp_pw, logs_raw)
            self.assertNotIn(temp_pw, sec_raw)

            # Старый пароль больше не работает, временный работает
            r_old = client.post(
                "/api/auth/login",
                json={"username": "rst_victim", "password": "OldPass12345"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_old.status_code, 401)
            r_new = client.post(
                "/api/auth/login",
                json={"username": "rst_victim", "password": temp_pw},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_new.status_code, 200)

    def test_portal_settings_registration_toggle_and_announcement_banner(self) -> None:
        create_user("cfg_admin", hash_password("AdminPass123"), self.db_path)
        create_user("cfg_user", hash_password("UserPass123"), self.db_path)

        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}

            # Гость и user не имеют доступа к /api/admin/settings/portal
            self.assertEqual(client.get("/api/admin/settings/portal").status_code, 401)
            self._login(client, "cfg_user", "UserPass123")
            self.assertEqual(client.get("/api/admin/settings/portal").status_code, 403)

            # Админ отключает регистрацию и задаёт баннер
            self._login(client, "cfg_admin", "AdminPass123")
            r_upd = client.patch(
                "/api/admin/settings/portal",
                json={
                    "registration_enabled": False,
                    "announcement_banner": "Maintenance at 03:00 UTC",
                },
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_upd.status_code, 200)
            self.assertEqual(r_upd.headers.get("cache-control"), "no-store")

            # Публичный /api/auth/status отдаёт флаг и баннер
            st = client.get("/api/auth/status").json()
            self.assertFalse(st["registration_enabled"])
            self.assertEqual(st["announcement_banner"], "Maintenance at 03:00 UTC")

            # Попытка регистрации заблокирована (403 registration_disabled)
            r_reg_blocked = client.post(
                "/api/auth/register",
                json={"username": "blocked_newbie", "password": "NewUser123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_reg_blocked.status_code, 403)
            self.assertEqual(r_reg_blocked.json().get("error_code"), "registration_disabled")

            # Включаем регистрацию обратно -> снова 201
            r_reopen = client.patch(
                "/api/admin/settings/portal",
                json={"registration_enabled": True, "announcement_banner": ""},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_reopen.status_code, 200)
            r_reg_ok = client.post(
                "/api/auth/register",
                json={"username": "allowed_newbie", "password": "NewUser123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_reg_ok.status_code, 201)

    def test_settings_links_directly_to_admin_page(self):
        repo_root = Path(__file__).resolve().parent.parent
        index_html = (repo_root / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="admin-tab-btn"', index_html)
        self.assertIn('href="/admin"', index_html)
        self.assertNotIn('id="tab-admin"', index_html)
        self.assertNotIn('id="admin-user-modal"', index_html)
        self.assertNotIn("/static/js/admin.js", index_html)
        self.assertFalse((repo_root / "static" / "js" / "admin.js").exists())

    def test_analytics_rate_limit_and_api_error_localization(self):
        import re

        cyr_re = re.compile(r"[А-Яа-яЁё]")
        create_user("rl_admin", hash_password("AdminPass123"), self.db_path)
        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}
            self._login(client, "rl_admin", "AdminPass123")
            last_resp = None
            for _ in range(32):
                last_resp = client.get("/api/admin/analytics?days=7")
                if last_resp.status_code == 429:
                    break
            self.assertIsNotNone(last_resp)
            self.assertEqual(last_resp.status_code, 429)
            body = last_resp.json()
            self.assertEqual(body.get("error_code"), "analytics_rate_limited")
            self.assertIsNone(cyr_re.search(str(body.get("detail") or "")))
            self.assertIsNone(cyr_re.search(str(body.get("error") or "")))

        repo_root = Path(__file__).resolve().parent.parent
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        for key in (
            "api.errors.rate_limited",
            "api.errors.analytics_rate_limited",
            "api.errors.monitoring_rate_limited",
            "api.errors.csrf_origin_mismatch",
            "api.errors.feedback_dataset_empty",
            "api.errors.feedback_export_failed",
            "api.errors.user_not_found",
            "api.errors.cannot_reset_own_password",
            "api.errors.model_coming_soon",
            "api.errors.chat_not_found",
            "api.errors.folder_not_found",
            "api.errors.invalid_file",
            "api.errors.export_empty",
            "api.errors.web_search_disabled",
        ):
            self.assertEqual(
                i18n_text.count(f'"{key}"'),
                3,
                f"Ключ {key} должен присутствовать в en, ru и ka",
            )

        admin_js = (repo_root / "static" / "js" / "admin_page.js").read_text(encoding="utf-8")
        self.assertIn("function resolveApiErrorMessage(", admin_js)
        self.assertIn("resolveApiErrorMessage(errorCode,", admin_js)
        self.assertIn("function currentLang(", admin_js)
        self.assertIn("window.getLang", admin_js)

    def test_admin_feedback_metadata_anonymity_and_filters(self):
        import json
        import config
        from backend.database import add_message, create_chat

        fb_path = self.db_path.parent / "test_feedback.jsonl"
        create_user("fb_admin", hash_password("AdminPass123"), self.db_path)
        fb_user = create_user("fb_user", hash_password("UserPass123"), self.db_path)
        chat = create_chat(fb_user["id"], "FB Chat", self.db_path)
        add_message(chat["id"], "user", "Explain quantum spin", db_path=self.db_path)
        a_msg = add_message(
            chat["id"],
            "assistant",
            "Quantum spin is intrinsic angular momentum.",
            model_meta={
                "model": "ilkor-flash",
                "response_time_ms": 412,
                "reasoning_mode": "thinking_high",
                "thinking_level": "high",
                "router_used": True,
                "memory_used": True,
                "is_regenerated": True,
                "fallback_or_warning": "search_unavailable_warning",
            },
            sources=[{"title": "Wiki", "url": "https://example.org", "domain": "example.org"}],
            db_path=self.db_path,
        )

        # Записываем старую (legacy) запись без новых метаданных и с лишними PII-полями (проверка whitelist)
        fb_path.write_text(
            json.dumps(
                {
                    "timestamp": "2026-01-01T00:00:00+00:00",
                    "rating": "down",
                    "model": "ilkor-pro",
                    "prompt": "Old prompt text",
                    "response": "Old response text",
                    "username": "leak_me_not",
                    "email": "secret@example.com",
                    "ip": "1.2.3.4",
                }
            )
            + "\n",
            encoding="utf-8",
        )

        with patch.object(config, "get_feedback_path", return_value=fb_path), patch(
            "backend.routes.files_feedback.get_feedback_path", return_value=fb_path
        ):
            with TestClient(app_module.app) as client:
                app_module.app.state.db_path = self.db_path
                app_module.app.state.rate_limit_buckets = {}

                # Гость и обычный пользователь не имеют доступа
                self.assertEqual(client.get("/api/admin/feedback").status_code, 401)
                self._login(client, "fb_user", "UserPass123")
                self.assertEqual(client.get("/api/admin/feedback").status_code, 403)

                # Сохранение нового отзыва от мобильного клиента
                r_save = client.post(
                    "/api/feedback",
                    json={"message_id": a_msg["id"], "rating": "up", "lang": "ru"},
                    headers={
                        "Origin": "http://testserver",
                        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1",
                    },
                )
                self.assertEqual(r_save.status_code, 200)

                # Админ просматривает отзывы с фильтрами
                self._login(client, "fb_admin", "AdminPass123")
                r_all = client.get("/api/admin/feedback?limit=10&offset=0")
                self.assertEqual(r_all.status_code, 200)
                self.assertEqual(r_all.headers.get("cache-control"), "no-store")
                data = r_all.json()
                self.assertEqual(data["total"], 2)
                newest = data["items"][0]
                oldest = data["items"][1]

                self.assertEqual(newest["rating"], "up")
                self.assertEqual(newest["lang"], "ru")
                self.assertEqual(newest["device_type"], "mobile")
                self.assertEqual(newest["os"], "iOS")
                self.assertEqual(newest["browser"], "Safari")
                self.assertTrue(newest["web_search_used"])
                self.assertEqual(newest["response_time_ms"], 412)
                self.assertEqual(newest["reasoning_mode"], "thinking_high")
                self.assertEqual(newest["thinking_level"], "high")
                self.assertTrue(newest["router_used"])
                self.assertTrue(newest["memory_used"])
                self.assertTrue(newest["is_regenerated"])
                self.assertEqual(
                    newest["response_chars"],
                    len("Quantum spin is intrinsic angular momentum."),
                )
                self.assertEqual(newest["fallback_or_warning"], "search_unavailable_warning")

                # Строгая анонимность: PII не должны утекать даже из legacy-записей
                for item in data["items"]:
                    for forbidden in ("username", "email", "ip", "user_id", "token", "system_prompt"):
                        self.assertNotIn(forbidden, item)
                self.assertEqual(oldest["device_type"], "unknown")
                self.assertIsNone(oldest["lang"])
                self.assertEqual(oldest["reasoning_mode"], "unknown")
                self.assertIsNone(oldest["thinking_level"])
                self.assertIsNone(oldest["router_used"])
                self.assertIsNone(oldest["memory_used"])
                self.assertIsNone(oldest["is_regenerated"])
                self.assertEqual(oldest["response_chars"], len("Old response text"))
                self.assertIsNone(oldest["fallback_or_warning"])

                # Фильтры rating / device_type / reasoning_mode / q
                self.assertEqual(client.get("/api/admin/feedback?rating=down").json()["total"], 1)
                self.assertEqual(client.get("/api/admin/feedback?device_type=mobile").json()["total"], 1)
                self.assertEqual(
                    client.get("/api/admin/feedback?reasoning_mode=thinking_high").json()["total"], 1
                )
                self.assertEqual(
                    client.get("/api/admin/feedback?reasoning_mode=unknown").json()["total"], 1
                )
                self.assertEqual(client.get("/api/admin/feedback?q=quantum").json()["total"], 1)

    def test_log_buffer_secret_masking_and_monitoring_logs_endpoint(self):
        import logging
        from backend.log_buffer import clear_buffered_logs, get_buffered_logs, install_log_buffer, mask_secrets

        handler = install_log_buffer(max_entries=200)
        clear_buffered_logs()
        self.assertIn("REDACTED", mask_secrets("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def"))
        self.assertNotIn("supersecret123", mask_secrets('{"password": "supersecret123", "api_key": "sk-999999"}'))
        self.assertNotIn("sk-999999", mask_secrets('api_key=sk-999999&token=tok123456'))
        self.assertNotIn("mycookie=1", mask_secrets("Cookie: mycookie=1; sid=xyz"))

        test_logger = logging.getLogger("ilkor.test_buf")
        test_logger.info("info should be ignored")
        test_logger.warning("warn with Bearer abcdef123456 and password=TopSecretValue")
        test_logger.error("error occurred api_key=sk-secretvalue")

        entries, total = get_buffered_logs(level="ALL", limit=50)
        self.assertEqual(total, 2)
        self.assertEqual(entries[0]["level"], "ERROR")
        self.assertNotIn("sk-secretvalue", entries[0]["message"])
        self.assertNotIn("abcdef123456", entries[1]["message"])
        self.assertNotIn("TopSecretValue", entries[1]["message"])

        # Проверяем лимит кольцевого буфера (200)
        for i in range(215):
            test_logger.warning("overflow item %d", i)
        _, total_after = get_buffered_logs(level="ALL", limit=200)
        self.assertEqual(total_after, 200)

        create_user("mon_log_admin", hash_password("AdminPass123"), self.db_path)
        create_user("mon_log_user", hash_password("UserPass123"), self.db_path)
        with TestClient(app_module.app) as client:
            app_module.app.state.db_path = self.db_path
            app_module.app.state.rate_limit_buckets = {}
            app_module.app.state.rate_limit_hits = None

            self.assertEqual(client.get("/api/admin/monitoring/logs").status_code, 401)
            self._login(client, "mon_log_user", "UserPass123")
            self.assertEqual(client.get("/api/admin/monitoring/logs").status_code, 403)

            self._login(client, "mon_log_admin", "AdminPass123")
            # Спровоцируем 429 на /api/admin/analytics (лимит 30/мин)
            for _ in range(31):
                r_rl = client.get("/api/admin/analytics?days=7")
                if r_rl.status_code == 429:
                    break

            res = client.get("/api/admin/monitoring/logs?level=ERROR&limit=20")
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.headers.get("cache-control"), "no-store")
            body = res.json()
            self.assertEqual(body["total_buffered"], 200)
            self.assertTrue(all(e["level"] in {"ERROR", "CRITICAL"} for e in body["logs"]))
            rl = body["rate_limits"]
            self.assertGreaterEqual(rl["total_429"], 1)
            self.assertTrue(rl["top_clients"])
            # Нет сырого IP в ответе
            self.assertNotIn("testclient", str(rl))
            self.assertNotIn("127.0.0.1", str(rl))

        clear_buffered_logs()
        _ = handler

    def test_feedback_and_logs_i18n_keys_parity(self):
        repo_root = Path(__file__).resolve().parent.parent
        i18n_text = (repo_root / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
        for key in (
            "admin_page.nav_feedback",
            "admin_page.monitoring.logs_title",
            "admin_page.monitoring.rl_total_429",
            "admin_page.monitoring.rl_active_buckets",
            "admin_page.monitoring.rl_by_bucket",
            "admin_page.monitoring.rl_top_clients",
            "admin_page.feedback.rating_all",
            "admin_page.feedback.rating_up",
            "admin_page.feedback.rating_down",
            "admin_page.feedback.device_desktop",
            "admin_page.feedback.device_mobile",
            "admin_page.feedback.device_tablet",
            "admin_page.feedback.prompt_label",
            "admin_page.feedback.response_label",
            "admin_page.feedback.reasoning_all",
            "admin_page.feedback.reasoning_thinking_high",
            "admin_page.feedback.reasoning_instant",
            "admin_page.feedback.reasoning_fast",
            "admin_page.feedback.meta_thinking_level",
            "admin_page.feedback.meta_router",
            "admin_page.feedback.meta_memory",
            "admin_page.feedback.meta_regenerated",
            "admin_page.feedback.meta_response_chars",
            "admin_page.feedback.meta_fallback",
        ):
            self.assertEqual(i18n_text.count(f'"{key}"'), 3, key)


if __name__ == "__main__":
    unittest.main()
