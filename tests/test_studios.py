"""Тесты серверного хранения и синхронизации проектов Slides и Charts."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from backend.routes import studios as studios_route
from tests.base import IlkorPortalTestCase


class StudioProjectsTests(IlkorPortalTestCase):
    def test_studios_crud_for_slides_and_charts(self) -> None:
        with TestClient(app) as client:
            user = self._register(client, "studio_owner")
            headers = self._auth_headers(user["token"])

            # 1. Изначально списки пусты для обеих студий
            for stype in ("slides", "charts"):
                r_empty = client.get(f"/api/studios/{stype}/projects", headers=headers)
                self.assertEqual(r_empty.status_code, 200)
                self.assertEqual(r_empty.json()["projects"], [])

            # 2. Создание (PUT) и обновление (upsert) проекта slides
            slide_data = {
                "id": "deck_001",
                "title": "Квартальный отчёт",
                "theme": "dark_pro",
                "slides": [{"type": "title", "title": "Q4"}],
            }
            r_put = client.put(
                "/api/studios/slides/projects/deck_001",
                json={"title": "Квартальный отчёт", "data": slide_data},
                headers=headers,
            )
            self.assertEqual(r_put.status_code, 200, r_put.text)
            body = r_put.json()
            self.assertTrue(body["created"])
            self.assertEqual(body["project"]["id"], "deck_001")
            self.assertEqual(body["project"]["studio_type"], "slides")
            self.assertGreater(body["project"]["size_bytes"], 10)

            # Обновление того же проекта
            slide_data["title"] = "Квартальный отчёт v2"
            r_upd = client.put(
                "/api/studios/slides/projects/deck_001",
                json={"title": "Квартальный отчёт v2", "data": slide_data},
                headers=headers,
            )
            self.assertEqual(r_upd.status_code, 200)
            self.assertFalse(r_upd.json()["created"])
            self.assertEqual(r_upd.json()["project"]["title"], "Квартальный отчёт v2")

            # 3. Создание проекта charts
            chart_data = {
                "id": "chart_001",
                "name": "Выручка",
                "table": {"headers": ["Месяц", "План"], "rows": [["Янв", "100"]]},
            }
            r_chart = client.put(
                "/api/studios/charts/projects/chart_001",
                json={"title": "Выручка", "data": chart_data},
                headers=headers,
            )
            self.assertEqual(r_chart.status_code, 200)
            self.assertTrue(r_chart.json()["created"])

            # 4. GET списка не включает тяжёлый data_json и разделяет slides/charts
            r_list_slides = client.get("/api/studios/slides/projects", headers=headers)
            self.assertEqual(r_list_slides.status_code, 200)
            slides_list = r_list_slides.json()["projects"]
            self.assertEqual(len(slides_list), 1)
            self.assertEqual(slides_list[0]["id"], "deck_001")
            self.assertNotIn("data_json", slides_list[0])
            self.assertNotIn("data", slides_list[0])

            r_list_charts = client.get("/api/studios/charts/projects", headers=headers)
            self.assertEqual(len(r_list_charts.json()["projects"]), 1)
            self.assertEqual(r_list_charts.json()["projects"][0]["id"], "chart_001")

            # 5. GET полного проекта возвращает data
            r_get = client.get("/api/studios/slides/projects/deck_001", headers=headers)
            self.assertEqual(r_get.status_code, 200)
            self.assertEqual(r_get.json()["project"]["data"]["title"], "Квартальный отчёт v2")

            # 6. DELETE удаляет проект
            r_del = client.delete("/api/studios/slides/projects/deck_001", headers=headers)
            self.assertEqual(r_del.status_code, 200)
            self.assertTrue(r_del.json()["deleted"])

            r_gone = client.get("/api/studios/slides/projects/deck_001", headers=headers)
            self.assertEqual(r_gone.status_code, 404)
            self.assertEqual(r_gone.json().get("error_code"), "studio_project_not_found")

    def test_studios_user_isolation_and_idor_protection(self) -> None:
        with TestClient(app) as client:
            user_a = self._register(client, "studio_user_a")
            user_b = self._register(client, "studio_user_b")
            h_a = self._auth_headers(user_a["token"])
            h_b = self._auth_headers(user_b["token"])

            r_put = client.put(
                "/api/studios/slides/projects/secret_deck",
                json={"title": "Секрет A", "data": {"slides": [{"title": "Only A"}]}},
                headers=h_a,
            )
            self.assertEqual(r_put.status_code, 200)

            # User B не видит проект в списке
            self.assertEqual(
                client.get("/api/studios/slides/projects", headers=h_b).json()["projects"],
                [],
            )

            # User B не может прочитать, перезаписать или удалить проект User A
            r_get_b = client.get("/api/studios/slides/projects/secret_deck", headers=h_b)
            self.assertEqual(r_get_b.status_code, 404)
            self.assertEqual(r_get_b.json().get("error_code"), "studio_project_not_found")

            r_put_b = client.put(
                "/api/studios/slides/projects/secret_deck",
                json={"title": "Взлом", "data": {"slides": []}},
                headers=h_b,
            )
            self.assertEqual(r_put_b.status_code, 404)
            self.assertEqual(r_put_b.json().get("error_code"), "studio_project_not_found")

            r_del_b = client.delete("/api/studios/slides/projects/secret_deck", headers=h_b)
            self.assertEqual(r_del_b.status_code, 404)

            # Проект User A остался нетронутым
            r_get_a = client.get("/api/studios/slides/projects/secret_deck", headers=h_a)
            self.assertEqual(r_get_a.status_code, 200)
            self.assertEqual(r_get_a.json()["project"]["title"], "Секрет A")

    def test_studios_size_limit_count_limit_invalid_type_auth_and_csrf(self) -> None:
        with TestClient(app) as client:
            # 1. Без авторизации -> 401
            self.assertEqual(client.get("/api/studios/slides/projects").status_code, 401)
            self.assertEqual(
                client.put("/api/studios/slides/projects/p1", json={"title": "x", "data": {}}).status_code,
                401,
            )

            user = self._register(client, "studio_limits_u")
            headers = self._auth_headers(user["token"])

            # 2. Невалидный studio_type -> 400 invalid_studio_type
            r_bad_type = client.get("/api/studios/videos/projects", headers=headers)
            self.assertEqual(r_bad_type.status_code, 400)
            self.assertEqual(r_bad_type.json().get("error_code"), "invalid_studio_type")

            # 3. Лимит размера data_json -> 413 studio_project_too_large
            with patch.object(studios_route, "MAX_STUDIO_PROJECT_BYTES", 256):
                r_big = client.put(
                    "/api/studios/charts/projects/big_chart",
                    json={"title": "Big", "data": {"blob": "X" * 500}},
                    headers=headers,
                )
                self.assertEqual(r_big.status_code, 413)
                self.assertEqual(r_big.json().get("error_code"), "studio_project_too_large")

            # 4. Лимит количества проектов на пользователя -> 400 studio_project_limit_reached
            with patch.object(studios_route, "MAX_STUDIO_PROJECTS_PER_USER", 2):
                for idx in (1, 2):
                    r_ok = client.put(
                        f"/api/studios/charts/projects/c_{idx}",
                        json={"title": f"Chart {idx}", "data": {"n": idx}},
                        headers=headers,
                    )
                    self.assertEqual(r_ok.status_code, 200)

                r_over = client.put(
                    "/api/studios/charts/projects/c_3",
                    json={"title": "Chart 3", "data": {"n": 3}},
                    headers=headers,
                )
                self.assertEqual(r_over.status_code, 400)
                self.assertEqual(r_over.json().get("error_code"), "studio_project_limit_reached")

                # Обновление существующего проекта при достигнутом лимите разрешено
                r_upd_existing = client.put(
                    "/api/studios/charts/projects/c_1",
                    json={"title": "Chart 1 upd", "data": {"n": 10}},
                    headers=headers,
                )
                self.assertEqual(r_upd_existing.status_code, 200)

            # 5. CSRF-защита на мутирующих cookie-запросах (без Origin/Referer -> 403, с Origin -> 200)
            r_csrf_block = client.put(
                "/api/studios/charts/projects/c_1",
                json={"title": "No Origin", "data": {"n": 11}},
            )
            self.assertEqual(r_csrf_block.status_code, 403)
            self.assertEqual(r_csrf_block.json().get("error_code"), "csrf_origin_mismatch")

            r_csrf_ok = client.put(
                "/api/studios/charts/projects/c_1",
                json={"title": "With Origin", "data": {"n": 12}},
                headers={"Origin": "http://testserver"},
            )
            self.assertEqual(r_csrf_ok.status_code, 200)


if __name__ == "__main__":
    unittest.main()
