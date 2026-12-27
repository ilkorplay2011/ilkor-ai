"""Тесты регистрации, входа, сессий, ролей, CSRF, прав доступа и админ-аудита."""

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


class AuthTests(IlkorPortalTestCase):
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
                json={"username": "pw_len_user", "password": "abc12345"},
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

    def test_security_tab_password_sessions_idor_revoke_all_and_events(self) -> None:
        from backend.database import hash_session_token

        with TestClient(app) as client:
            alice = self._register(client, "sec_alice", "OldPass1234")
            bob = self._register(client, "sec_bob", "BobPass1234")
            alice_tok1 = alice["token"]
            bob_headers = self._auth_headers(bob["token"])

            # Неудачная попытка входа записывает login_failed
            r_fail = client.post(
                "/api/auth/login",
                json={"username": "sec_alice", "password": "WrongPassword99"},
                headers={"Origin": "http://testserver", "User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/126.0"},
            )
            self.assertEqual(r_fail.status_code, 401)

            # Второй и третий вход Алисы (разные устройства) -> 3 активные сессии
            r_l2 = client.post(
                "/api/auth/login",
                json={"username": "sec_alice", "password": "OldPass1234"},
                headers={"Origin": "http://testserver", "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1"},
            )
            self.assertEqual(r_l2.status_code, 200)
            alice_tok2 = r_l2.cookies.get(SESSION_COOKIE_NAME) or ""

            r_l3 = client.post(
                "/api/auth/login",
                json={"username": "sec_alice", "password": "OldPass1234"},
                headers={"Origin": "http://testserver", "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Firefox/128.0"},
            )
            self.assertEqual(r_l3.status_code, 200)
            alice_tok3 = r_l3.cookies.get(SESSION_COOKIE_NAME) or ""

            h1 = self._auth_headers(alice_tok1)
            h2 = self._auth_headers(alice_tok2)
            h3 = self._auth_headers(alice_tok3)

            # 1. GET /api/auth/sessions не утекает сырой токен или SHA-256 хэш и помечает is_current
            sess_res = client.get("/api/auth/sessions", headers=h3)
            self.assertEqual(sess_res.status_code, 200)
            sessions = sess_res.json()["sessions"]
            self.assertEqual(len(sessions), 3)
            raw_body = sess_res.text
            for tok in (alice_tok1, alice_tok2, alice_tok3):
                self.assertNotIn(tok, raw_body)
                self.assertNotIn(hash_session_token(tok), raw_body)
            self.assertEqual(sum(1 for s in sessions if s["is_current"]), 1)
            self.assertTrue(sessions[0]["is_current"])
            current_sid = sessions[0]["id"]
            other_sid = sessions[1]["id"]

            # 2. Нельзя отозвать текущую сессию через DELETE (400)
            r_del_cur = client.delete(f"/api/auth/sessions/{current_sid}", headers=h3)
            self.assertEqual(r_del_cur.status_code, 400)
            self.assertEqual(r_del_cur.json().get("error_code"), "cannot_revoke_current_session")

            # 3. IDOR: Bob не может отозвать сессию Alice (404)
            r_idor = client.delete(f"/api/auth/sessions/{other_sid}", headers=bob_headers)
            self.assertEqual(r_idor.status_code, 404)
            self.assertEqual(r_idor.json().get("error_code"), "session_not_found")

            # 4. Alice может отозвать одну из своих других сессий
            r_del_one = client.delete(f"/api/auth/sessions/{other_sid}", headers=h3)
            self.assertEqual(r_del_one.status_code, 200)
            self.assertEqual(len(client.get("/api/auth/sessions", headers=h3).json()["sessions"]), 2)

            # 5. revoke-all убивает остальные сессии, оставляя текущую рабочей
            r_rev_all = client.post(
                "/api/auth/sessions/revoke-all",
                json={"keep_current": True},
                headers=h3,
            )
            self.assertEqual(r_rev_all.status_code, 200)
            self.assertEqual(r_rev_all.json()["revoked_count"], 1)
            self.assertEqual(client.get("/api/auth/me", headers=h3).status_code, 200)
            self.assertEqual(client.get("/api/auth/me", headers=h1).status_code, 401)
            self.assertEqual(client.get("/api/auth/me", headers=h2).status_code, 401)

            # 6. Смена пароля: неверный старый / короткий / совпадающий / успешная смена + отзыв других
            r_l4 = client.post(
                "/api/auth/login",
                json={"username": "sec_alice", "password": "OldPass1234"},
                headers={"Origin": "http://testserver"},
            )
            alice_tok4 = r_l4.cookies.get(SESSION_COOKIE_NAME) or ""
            h4 = self._auth_headers(alice_tok4)

            r_bad_old = client.post(
                "/api/auth/password",
                json={"current_password": "WrongOld99", "new_password": "NewStrongPass99"},
                headers=h3,
            )
            self.assertEqual(r_bad_old.status_code, 400)
            self.assertEqual(r_bad_old.json().get("error_code"), "invalid_current_password")

            r_short = client.post(
                "/api/auth/password",
                json={"current_password": "OldPass1234", "new_password": "short"},
                headers=h3,
            )
            self.assertEqual(r_short.status_code, 400)
            self.assertEqual(r_short.json().get("error_code"), "password_too_short")

            r_same = client.post(
                "/api/auth/password",
                json={"current_password": "OldPass1234", "new_password": "OldPass1234"},
                headers=h3,
            )
            self.assertEqual(r_same.status_code, 400)
            self.assertEqual(r_same.json().get("error_code"), "password_same_as_old")

            r_ok_pw = client.post(
                "/api/auth/password",
                json={
                    "current_password": "OldPass1234",
                    "new_password": "NewStrongPass99",
                    "logout_others": True,
                },
                headers=h3,
            )
            self.assertEqual(r_ok_pw.status_code, 200)
            self.assertTrue(r_ok_pw.json()["changed"])
            self.assertEqual(r_ok_pw.json()["revoked_other_sessions"], 1)
            # Текущая сессия h3 жива, h4 отозвана
            self.assertEqual(client.get("/api/auth/me", headers=h3).status_code, 200)
            self.assertEqual(client.get("/api/auth/me", headers=h4).status_code, 401)

            # Вход со старым паролем -> 401, с новым -> 200
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    json={"username": "sec_alice", "password": "OldPass1234"},
                    headers={"Origin": "http://testserver"},
                ).status_code,
                401,
            )
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    json={"username": "sec_alice", "password": "NewStrongPass99"},
                    headers={"Origin": "http://testserver"},
                ).status_code,
                200,
            )

            # 7. GET /api/auth/security-events возвращает все записанные события Alice (и 0 событий Bob)
            ev_res = client.get("/api/auth/security-events", headers=h3)
            self.assertEqual(ev_res.status_code, 200)
            ev_types = {e["event_type"] for e in ev_res.json()["events"]}
            self.assertTrue(
                {
                    "login_failed",
                    "login_success",
                    "session_revoked",
                    "sessions_revoked_all",
                    "password_changed",
                }.issubset(ev_types),
                ev_types,
            )
            bob_ev = client.get("/api/auth/security-events", headers=bob_headers).json()["events"]
            self.assertEqual(bob_ev, [])

    def test_logout_deletes_session_and_password_policy_letters_and_digits(self) -> None:
        with TestClient(app) as client:
            # 1. Регистрация отклоняет пароли только из цифр или только из букв
            for bad_pw in ("12345678", "abcdefgh"):
                r_bad = client.post(
                    "/api/auth/register",
                    json={"username": "policy_user", "password": bad_pw},
                    headers={"Origin": "http://testserver"},
                )
                self.assertEqual(r_bad.status_code, 400)
                self.assertEqual(r_bad.json().get("error_code"), "password_needs_letters_and_digits")

            # Принимает латиницу+цифры и кириллицу+цифры
            r_ok_lat = client.post(
                "/api/auth/register",
                json={"username": "policy_lat", "password": "abc12345"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_ok_lat.status_code, 201)
            tok1 = r_ok_lat.cookies.get(SESSION_COOKIE_NAME) or ""
            self.assertTrue(tok1)

            # 2. Logout удаляет текущую сессию из БД и чистит cookie
            r_out = client.post(
                "/api/auth/logout",
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_out.status_code, 200)
            self.assertTrue(r_out.json().get("logged_out"))

            # Старый токен больше не работает
            self.assertEqual(
                client.get("/api/auth/me", headers=self._auth_headers(tok1)).status_code,
                401,
            )

            # После повторного входа в GET /api/auth/sessions только 1 (новая) сессия
            r_relogin = client.post(
                "/api/auth/login",
                json={"username": "policy_lat", "password": "abc12345"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_relogin.status_code, 200)
            tok2 = r_relogin.cookies.get(SESSION_COOKIE_NAME) or ""
            self.assertTrue(tok2)
            self.assertNotEqual(tok1, tok2)

            sess_res = client.get("/api/auth/sessions", headers=self._auth_headers(tok2))
            self.assertEqual(sess_res.status_code, 200)
            sessions = sess_res.json()["sessions"]
            self.assertEqual(len(sessions), 1)
            self.assertTrue(sessions[0]["is_current"])

            # 3. Смена пароля также отклоняет 12345678 / abcdefgh и принимает Пароль123
            for bad_pw in ("12345678", "abcdefgh"):
                r_pw_bad = client.post(
                    "/api/auth/password",
                    json={"current_password": "abc12345", "new_password": bad_pw},
                    headers=self._auth_headers(tok2),
                )
                self.assertEqual(r_pw_bad.status_code, 400)
                self.assertEqual(r_pw_bad.json().get("error_code"), "password_needs_letters_and_digits")

            r_pw_ok = client.post(
                "/api/auth/password",
                json={"current_password": "abc12345", "new_password": "Пароль123"},
                headers=self._auth_headers(tok2),
            )
            self.assertEqual(r_pw_ok.status_code, 200)
            self.assertTrue(r_pw_ok.json().get("changed"))

            # Регистрация с кириллическим паролем тоже проходит
            client.cookies.clear()
            r_ok_cyr = client.post(
                "/api/auth/register",
                json={"username": "policy_cyr", "password": "Пароль123"},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_ok_cyr.status_code, 201)

    def test_admin_feedback_export_permissions_and_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            fb_file = Path(tmp_dir) / "feedback.jsonl"
            with patch("config.get_feedback_path", return_value=fb_file):
                with TestClient(app) as client:
                    admin = self._register(client, "fb_exp_admin", "AdminPass123")
                    user = self._register(client, "fb_exp_user", "UserPass123")
                    admin_h = self._auth_headers(admin["token"])
                    user_h = self._auth_headers(user["token"])

                    # 1. Без авторизации -> 401
                    client.cookies.clear()
                    self.assertEqual(client.get("/api/admin/feedback/export").status_code, 401)

                    # 2. Обычный пользователь -> 403
                    self.assertEqual(
                        client.get("/api/admin/feedback/export", headers=user_h).status_code,
                        403,
                    )

                    # 3. Админ при отсутствующем файле -> 404
                    r_empty = client.get("/api/admin/feedback/export", headers=admin_h)
                    self.assertEqual(r_empty.status_code, 404)
                    self.assertEqual(r_empty.json().get("error_code"), "feedback_dataset_empty")

                    # 4. Админ при заполненном файле -> 200 + nosniff + attachment
                    sample_jsonl = '{"rating":"up","model":"ilkor-flash"}\n'
                    fb_file.write_text(sample_jsonl, encoding="utf-8", newline="\n")
                    r_ok = client.get("/api/admin/feedback/export", headers=admin_h)
                    self.assertEqual(r_ok.status_code, 200)
                    self.assertEqual(r_ok.headers.get("x-content-type-options"), "nosniff")
                    self.assertIn('filename="feedback.jsonl"', r_ok.headers.get("content-disposition", ""))
                    self.assertIn("application/x-ndjson", r_ok.headers.get("content-type", ""))
                    self.assertEqual(r_ok.text, sample_jsonl)


if __name__ == "__main__":
    unittest.main()
