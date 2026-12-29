"""Тесты веб-поиска, провайдеров, Wikipedia, query rewriting и защиты от SSRF."""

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


class SearchTests(IlkorPortalTestCase):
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
                "warning": "Search returned no results (sources unavailable), replying without web context.",
                "warning_code": "search_unavailable_warning",
                "warning_params": {},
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
            self.assertIn(
                warnings[0].get("status_code"),
                ("search_empty_warning", "search_unavailable_warning"),
            )
            self.assertIn("Search returned no results", warnings[0]["message"])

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
                404,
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


if __name__ == "__main__":
    unittest.main()
