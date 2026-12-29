"""Оркестрация гибридного и точечного веб-поиска, догрузка страниц и сборка контекста для модели."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable

import httpx

from config import (
    SEARCH_MAX_CHARS_PER_SOURCE,
    SEARCH_MAX_TOTAL_CHARS,
    SEARCH_TOP_PAGES_TO_FETCH,
    WEB_SEARCH_MAX_RESULTS,
    format_search_results_xml,
)
from backend.search.providers import (
    _search_via_bing_news_rss,
    _search_via_ddg_instant_answer,
    _search_via_duckduckgo,
    _search_via_google_news_rss,
    _search_via_wikinews,
    _search_via_wikipedia,
)
from backend.search.query import (
    _build_english_world_query,
    _classify_search_intent,
    _clean_english_search_keywords,
    _extract_history_entity_tokens,
    _extract_keywords_fallback,
    _merge_search_items,
    _reinforce_followup_queries_with_history,
    _targets_include_wikipedia,
    _url_matches_target_domains,
    build_site_queries,
    clean_search_query,
    is_factual_search_query,
    resolve_target_domains,
    rewrite_search_queries,
)
from backend.search.security import (
    SEARCH_FACTUAL_MAX_CHARS_PER_SOURCE,
    SEARCH_FACTUAL_TOP_PAGES_TO_FETCH,
    SEARCH_MIN_EXTRACTED_PAGE_CHARS,
    SEARCH_MIN_SOURCE_TEXT_CHARS,
    _CYRILLIC_RE,
    _is_google_news_url,
    _trim_source_text,
    clean_extracted_page_text,
    fetch_page_content,
    logger,
)

def _collect_fetch_candidates(
    items: list[dict],
) -> list[tuple[int, str]]:
    """Возвращает индексы и URL прямых внешних страниц (исключая news.google.com и уже загруженную Википедию)."""
    candidates: list[tuple[int, str]] = []
    for idx, item in enumerate(items):
        url = str(item.get("url") or "").strip()
        snippet = str(item.get("snippet") or "").strip()
        domain = str(item.get("domain") or "").lower()
        if not url or not url.startswith(("http://", "https://")):
            continue
        if _is_google_news_url(url, domain):
            continue
        if "wikipedia.org" in domain and len(snippet) >= 40:
            continue
        candidates.append((idx, url))
    return candidates


async def enrich_search_results(
    client: httpx.AsyncClient,
    items: list[dict],
    *,
    top_k: int = SEARCH_TOP_PAGES_TO_FETCH,
    min_content_chars: int = SEARCH_MIN_EXTRACTED_PAGE_CHARS,
    max_chars_per_source: int = SEARCH_MAX_CHARS_PER_SOURCE,
    max_total_chars: int = SEARCH_MAX_TOTAL_CHARS,
) -> list[dict]:
    """Догружает минимум top_k реальных страниц (>400 симв.), перебирая кандидатов при 403/таймаутах/заглушках."""
    if not items:
        return items

    candidates = _collect_fetch_candidates(items)
    target_readable = max(1, top_k)
    max_attempts = max(target_readable * 3, 10)

    strong_extracted: dict[int, str] = {}
    weak_extracted: dict[int, str] = {}
    cursor = 0
    attempts = 0

    while (
        candidates
        and cursor < len(candidates)
        and len(strong_extracted) < target_readable
        and attempts < max_attempts
    ):
        needed = target_readable - len(strong_extracted)
        batch_cap = min(needed, max_attempts - attempts, len(candidates) - cursor)
        batch = candidates[cursor : cursor + batch_cap]
        cursor += len(batch)
        attempts += len(batch)

        results = await asyncio.gather(
            *(fetch_page_content(client, url) for _, url in batch),
            return_exceptions=True,
        )
        for (idx, _url), res in zip(batch, results):
            if not isinstance(res, str):
                continue
            cleaned = re.sub(r"\s+", " ", res).strip()
            if len(cleaned) >= min_content_chars:
                strong_extracted[idx] = cleaned
            elif len(cleaned) >= 120:
                weak_extracted[idx] = cleaned

    wiki_with_content = sum(
        1
        for item in items
        if item.get("source_type") == "wikipedia"
        and len(str(item.get("full_text") or item.get("snippet") or "").strip()) >= 80
    )
    strong_primary_count = wiki_with_content + len(strong_extracted)
    non_gnews_count = sum(
        1
        for item in items
        if not _is_google_news_url(str(item.get("url") or ""), str(item.get("domain") or ""))
    )
    has_direct_web = any(item.get("source_type") == "web" for item in items)
    min_primary_to_drop_gnews = min(target_readable, SEARCH_TOP_PAGES_TO_FETCH)
    drop_google_news = strong_primary_count >= min_primary_to_drop_gnews or (
        has_direct_web and non_gnews_count >= min_primary_to_drop_gnews
    )

    ordered_indices: list[int] = []
    # 1. Статьи Wikipedia
    ordered_indices.extend(
        idx for idx, item in enumerate(items) if item.get("source_type") == "wikipedia"
    )
    # 2. Реально скачанные полноценные веб-страницы (>= min_content_chars)
    ordered_indices.extend(
        idx
        for idx, item in enumerate(items)
        if idx in strong_extracted and item.get("source_type") != "wikipedia"
    )
    # 3. Короткие извлечённые страницы (120..399 симв.), если не набрали квоту полноценных
    ordered_indices.extend(
        idx
        for idx, item in enumerate(items)
        if idx in weak_extracted
        and idx not in strong_extracted
        and item.get("source_type") != "wikipedia"
    )
    # 4. Оставшиеся прямые ссылки со сниппетом (кроме news.google.com)
    seen_ordered = set(ordered_indices)
    for idx, item in enumerate(items):
        if idx in seen_ordered:
            continue
        if _is_google_news_url(str(item.get("url") or ""), str(item.get("domain") or "")):
            continue
        ordered_indices.append(idx)
        seen_ordered.add(idx)
    # 5. Записи Google News RSS — только если не удалось набрать достаточно первоисточников
    if not drop_google_news:
        for idx in range(len(items)):
            if idx not in seen_ordered:
                ordered_indices.append(idx)
                seen_ordered.add(idx)

    remaining_budget = max_total_chars
    enriched: list[dict] = []
    for idx in ordered_indices:
        copy_item = dict(items[idx])
        extracted_text = strong_extracted.get(idx) or weak_extracted.get(idx)
        budget_for_item = min(max_chars_per_source, max(0, remaining_budget))
        if extracted_text and budget_for_item >= 120:
            trimmed_full = _trim_source_text(extracted_text, budget_for_item)
            copy_item["full_text"] = trimmed_full
            copy_item["content_fetched"] = True
            if not str(copy_item.get("snippet") or "").strip():
                copy_item["snippet"] = _trim_source_text(trimmed_full, 280)
            remaining_budget -= len(trimmed_full)
        else:
            copy_item["content_fetched"] = False
            existing_text = str(copy_item.get("full_text") or copy_item.get("snippet") or "").strip()
            if existing_text and budget_for_item >= 40:
                trimmed_snippet = _trim_source_text(existing_text, budget_for_item)
                copy_item["full_text"] = trimmed_snippet
                remaining_budget -= len(trimmed_snippet)
        enriched.append(copy_item)

    return enriched


def _source_effective_text(item: dict) -> str:
    """Возвращает основной текст, content или сниппет источника."""
    return str(item.get("full_text") or item.get("content") or item.get("snippet") or "").strip()


def sync_sources_with_context_budget(
    items: list[dict],
    *,
    max_per_source: int = SEARCH_MAX_CHARS_PER_SOURCE,
    max_total_chars: int = SEARCH_MAX_TOTAL_CHARS,
    min_text_chars: int = SEARCH_MIN_SOURCE_TEXT_CHARS,
) -> list[dict]:
    """Удаляет источники без текста (<=50 симв.) и гарантирует 1:1 совпадение с <search_results>."""
    if not items:
        return []

    synced: list[dict] = []
    used_chars = 0
    for item in items:
        remaining = max_total_chars - used_chars
        if remaining < 80:
            break
        raw_body = clean_extracted_page_text(_source_effective_text(item))
        if len(raw_body) <= min_text_chars:
            logger.debug(
                "Отброшен источник без содержательного текста (%d симв.): %s",
                len(raw_body),
                item.get("url") or item.get("title"),
            )
            continue
        per_source_budget = min(max_per_source, remaining)
        trimmed = _trim_source_text(raw_body, per_source_budget)
        if len(trimmed) <= min_text_chars:
            continue
        copy_item = dict(item)
        copy_item["full_text"] = trimmed
        if not str(copy_item.get("snippet") or "").strip():
            copy_item["snippet"] = _trim_source_text(trimmed, 280)
        synced.append(copy_item)
        used_chars += len(trimmed)

    return synced


async def perform_web_search(
    client: httpx.AsyncClient,
    user_query: str,
    *,
    dialog_history: list[dict] | None = None,
    search_mode: str = "web",
    presets: list[str] | None = None,
    custom_domains: list[str] | None = None,
    max_results: int = WEB_SEARCH_MAX_RESULTS,
    on_status: Callable[[dict], Awaitable[None]] | None = None,
) -> dict:
    """Выполняет умный общий или точечный (site:) веб-поиск с чтением страниц."""
    async def _notify(stage: str, message: str, **extra) -> None:
        if on_status is None:
            return
        try:
            await on_status({"stage": stage, "level": "info", "message": message, **extra})
        except Exception as exc:  # pragma: no cover - защитный перехват UI-колбэка
            logger.debug("Ошибка уведомления статуса поиска (%s): %s", stage, exc)

    domains = (
        resolve_target_domains(presets, custom_domains)
        if search_mode == "targeted"
        else []
    )

    await _notify("rewriting", "Formulating search query...", status_code="rewriting")
    rewritten_queries = await rewrite_search_queries(
        client,
        user_query,
        dialog_history=dialog_history,
        max_queries=2,
        target_domains=domains or None,
    )
    base_query = rewritten_queries[0] if rewritten_queries else ""
    if not base_query:
        logger.warning(
            "Веб-поиск отменён: пустой запрос после нормализации (mode=%s, raw=%r)",
            search_mode,
            user_query,
        )
        return {
            "query": "",
            "effective_queries": [],
            "mode": search_mode,
            "domains": domains,
            "items": [],
            "count": 0,
            "wiki_count": 0,
            "news_count": 0,
            "web_count": 0,
            "context_text": "",
            "context_chars": 0,
            "errors": ["Empty search query."],
            "warning": "Search returned no results (empty query), replying without web context.",
            "warning_code": "search_empty_query_warning",
            "warning_params": {},
        }

    if domains:
        queries: list[str] = []
        seen_q: set[str] = set()
        for rq in rewritten_queries:
            for site_q in build_site_queries(rq, domains):
                if site_q.lower() not in seen_q:
                    seen_q.add(site_q.lower())
                    queries.append(site_q)
    else:
        queries = rewritten_queries

    search_intent = _classify_search_intent(user_query)

    logger.info(
        "Веб-поиск старт | mode=%s | intent=%s | normalized_query=%r | presets=%s | domains=%s | queries=%s",
        search_mode,
        search_intent,
        base_query,
        presets or [],
        domains,
        queries,
    )

    errors: list[str] = []
    notes: list[str] = []

    if search_mode == "targeted" and not domains:
        notes.append("No domains selected — searched general sources instead.")

    await _notify(
        "searching",
        "Searching selected sources..." if domains else "Searching sources...",
        status_code="searching_targeted" if domains else "searching",
        domains=domains,
        query=base_query,
    )

    history_entities = _extract_history_entity_tokens(dialog_history, limit=4)
    history_context = " ".join(history_entities)
    has_history_entities = bool(history_entities)

    fallback_clean = clean_search_query(user_query)
    ru_keywords_raw = _extract_keywords_fallback(fallback_clean) or fallback_clean
    if history_entities and ru_keywords_raw:
        ru_reinforced = _reinforce_followup_queries_with_history(
            [ru_keywords_raw], user_query, dialog_history
        )
        ru_keywords = ru_reinforced[0] if ru_reinforced else ru_keywords_raw
    else:
        ru_keywords = ru_keywords_raw
    prefers_ru = bool(_CYRILLIC_RE.search(user_query or ""))
    localized_query = (
        ru_keywords
        if prefers_ru and not _CYRILLIC_RE.search(base_query) and ru_keywords
        else base_query
    )
    rss_query = queries[0] if queries else localized_query
    if prefers_ru and not domains and not _CYRILLIC_RE.search(rss_query) and ru_keywords:
        rss_query = ru_keywords
    english_query = (
        rss_query
        if domains
        else (
            _clean_english_search_keywords(base_query) or base_query
            if not _CYRILLIC_RE.search(base_query)
            else _build_english_world_query(rss_query, rewritten_queries, fallback_clean)
        )
    )
    news_cap = 6 if (search_intent == "news" and max_results >= 5) else 4

    async def _run_wikipedia() -> list[dict]:
        tried: set[str] = set()
        candidates_q: list[str] = [localized_query, ru_keywords, base_query]
        if len(rewritten_queries) > 1:
            candidates_q.append(rewritten_queries[1])
        if not has_history_entities and fallback_clean:
            candidates_q.append(fallback_clean)
        for cand_q in candidates_q:
            q_clean = str(cand_q or "").strip()
            if not q_clean or q_clean.lower() in tried:
                continue
            tried.add(q_clean.lower())
            res = await _search_via_wikipedia(
                client,
                q_clean,
                max_results=max_results,
                raw_query=user_query,
                english_query=english_query,
                has_history_entities=has_history_entities,
                history_context=history_context,
            )
            if res:
                return res
        return []

    async def _run_google_news() -> list[dict]:
        res = await _search_via_google_news_rss(
            client, rss_query, max_results=news_cap, english_query=english_query
        )
        if not res and not domains and fallback_clean and fallback_clean != rss_query:
            res = await _search_via_google_news_rss(
                client, fallback_clean, max_results=news_cap, english_query=english_query
            )
        return res

    async def _run_duckduckgo_single(q: str, cap: int) -> list[dict]:
        return await _search_via_duckduckgo(client, q, max_results=cap)

    wiki_items: list[dict] = []
    news_items: list[dict] = []
    web_items: list[dict] = []

    if search_mode == "targeted" and domains:
        # Точечный поиск: строгие site:-запросы через DuckDuckGo + строгая фильтрация доменов
        per_domain_queries: list[str] = []
        seen_td_q: set[str] = set()
        for dom in domains[:4]:
            sq = f"{base_query} site:{dom}"
            if sq.lower() not in seen_td_q:
                seen_td_q.add(sq.lower())
                per_domain_queries.append(sq)
        for combined_q in queries[:2]:
            if combined_q.lower() not in seen_td_q:
                seen_td_q.add(combined_q.lower())
                per_domain_queries.append(combined_q)

        ddg_tasks = [
            _run_duckduckgo_single(q, max(max_results, 4))
            for q in per_domain_queries[:5]
        ]
        include_wiki = _targets_include_wikipedia(domains)
        if include_wiki:
            ddg_results = await asyncio.gather(
                asyncio.gather(*ddg_tasks, return_exceptions=True),
                _run_wikipedia(),
                return_exceptions=True,
            )
            raw_ddg_batches = ddg_results[0] if isinstance(ddg_results[0], list) else []
            raw_wiki = ddg_results[1]
            if isinstance(raw_wiki, list):
                wiki_items = [
                    it
                    for it in raw_wiki
                    if _url_matches_target_domains(it.get("url", ""), domains)
                ]
            elif isinstance(raw_wiki, Exception):
                errors.append(f"Wikipedia API: {type(raw_wiki).__name__}: {raw_wiki}")
        else:
            raw_ddg_batches = await asyncio.gather(*ddg_tasks, return_exceptions=True)

        for batch_res in raw_ddg_batches:
            if isinstance(batch_res, Exception):
                err_text = f"DuckDuckGo Search: {type(batch_res).__name__}: {batch_res}"
                errors.append(err_text)
                logger.warning("Ошибка DuckDuckGo в точечном поиске | %s", err_text)
            elif isinstance(batch_res, list):
                for item in batch_res:
                    if _url_matches_target_domains(
                        item.get("url", ""), domains, item.get("publisher_domain", "")
                    ):
                        web_items.append(item)

        if len(web_items) + len(wiki_items) < max_results and per_domain_queries:
            try:
                site_rss_items = await _run_google_news()
                news_items = [
                    it
                    for it in site_rss_items
                    if _url_matches_target_domains(
                        it.get("url", ""), domains, it.get("publisher_domain", "")
                    )
                ]
            except Exception as exc:
                logger.debug("Targeted Google News RSS пропущен (%s)", exc)

        collected = _merge_search_items(
            wiki_items,
            news_items,
            web_items,
            wiki_limit=2,
            news_limit=news_cap,
            total_limit=max_results,
        )
        # Повторная жёсткая гарантия: ни один посторонний домен не попадёт в выдачу
        collected = [
            it
            for it in collected
            if _url_matches_target_domains(
                it.get("url", ""), domains, it.get("publisher_domain", "")
            )
        ]
    else:
        wiki_raw: list[dict] | BaseException = []
        news_raw: list[dict] | BaseException = []
        web_raw_batches: list[list[dict] | BaseException] = []

        ddg_queries: list[str] = []
        for cand_q in (rewritten_queries or [base_query])[:2]:
            clean_q = str(cand_q or "").strip()
            if clean_q and clean_q.lower() not in {x.lower() for x in ddg_queries}:
                ddg_queries.append(clean_q)
        if not ddg_queries and base_query:
            ddg_queries = [base_query]

        ddg_fetch_cap = max(max_results, 8)
        if search_intent == "encyclopedia":
            try:
                wiki_raw = await _run_wikipedia()
            except Exception as exc:
                wiki_raw = exc
            if not isinstance(wiki_raw, list) or not wiki_raw:
                gathered_fb = await asyncio.gather(
                    _run_google_news(),
                    asyncio.gather(
                        *(_run_duckduckgo_single(q, ddg_fetch_cap) for q in ddg_queries),
                        return_exceptions=True,
                    ),
                    return_exceptions=True,
                )
                news_raw = gathered_fb[0]
                web_raw_batches = (
                    gathered_fb[1] if isinstance(gathered_fb[1], list) else []
                )
        else:
            # Для обычного веб-поиска (включая события/новости и хронологию) опрашиваем Wikipedia + DuckDuckGo + Google News параллельно
            gathered = await asyncio.gather(
                _run_wikipedia(),
                _run_google_news(),
                asyncio.gather(
                    *(_run_duckduckgo_single(q, ddg_fetch_cap) for q in ddg_queries),
                    return_exceptions=True,
                ),
                return_exceptions=True,
            )
            wiki_raw = gathered[0]
            news_raw = gathered[1]
            web_raw_batches = gathered[2] if isinstance(gathered[2], list) else []

        if isinstance(wiki_raw, Exception):
            err_text = f"Wikipedia API: {type(wiki_raw).__name__}: {wiki_raw}"
            errors.append(err_text)
            logger.warning("Ошибка Wikipedia API | query=%r | %s", base_query, err_text)
        elif isinstance(wiki_raw, list):
            wiki_items = [
                it
                for it in wiki_raw
                if len(_source_effective_text(it)) > SEARCH_MIN_SOURCE_TEXT_CHARS
            ]

        if isinstance(news_raw, Exception):
            err_text = f"Google News RSS: {type(news_raw).__name__}: {news_raw}"
            errors.append(err_text)
            logger.warning("Ошибка Google News RSS | query=%r | %s", rss_query, err_text)
        elif isinstance(news_raw, list):
            news_items = news_raw

        for q_used, batch_res in zip(ddg_queries, web_raw_batches):
            if isinstance(batch_res, Exception):
                logger.debug("DuckDuckGo HTML пропущен | query=%r | %s", q_used, batch_res)
            elif isinstance(batch_res, list):
                web_items.extend(batch_res)

        if not web_items and not (search_intent == "encyclopedia" and wiki_items):
            # Резерв при антибот-капче DuckDuckGo (0 прямых ссылок): Bing News RSS (прямые URL издателей) + при нехватке Wikipedia — двуязычная Wikipedia/Wikinews/DDG Instant Answer
            fb_tasks: list = []
            bing_queries: list[str] = []
            for bq in (english_query or localized_query, localized_query if prefers_ru else ""):
                bq_clean = str(bq or "").strip()
                if bq_clean and bq_clean.lower() not in {x.lower() for x in bing_queries}:
                    bing_queries.append(bq_clean)
            bing_task = asyncio.gather(
                *(_search_via_bing_news_rss(client, bq, max_results=max(max_results, 6)) for bq in bing_queries),
                return_exceptions=True,
            )
            fb_tasks.append(bing_task)
            need_extra_wiki = len(wiki_items) < 2
            if need_extra_wiki:
                fb_tasks.append(
                    _search_via_wikipedia(
                        client,
                        localized_query,
                        max_results=2,
                        raw_query=user_query,
                        english_query=english_query,
                        langs_override=("en", "ru"),
                        has_history_entities=has_history_entities,
                        history_context=history_context,
                    )
                )
                fb_tasks.append(
                    _search_via_wikinews(
                        client,
                        localized_query,
                        max_results=2,
                        english_query=english_query,
                    )
                )
                fb_tasks.append(
                    _search_via_ddg_instant_answer(
                        client,
                        english_query or localized_query,
                        max_results=2,
                    )
                )

            fb_results = await asyncio.gather(*fb_tasks, return_exceptions=True)
            existing_urls = {it.get("url") for it in wiki_items + web_items}

            bing_batches = fb_results[0] if isinstance(fb_results[0], list) else []
            for b_batch in bing_batches:
                if isinstance(b_batch, list):
                    for item in b_batch:
                        if (
                            item.get("url") not in existing_urls
                            and len(_source_effective_text(item)) > SEARCH_MIN_SOURCE_TEXT_CHARS
                        ):
                            existing_urls.add(item.get("url"))
                            web_items.append(item)

            if need_extra_wiki and len(fb_results) >= 4:
                fb_wiki, fb_wn, fb_ia = fb_results[1], fb_results[2], fb_results[3]
                if isinstance(fb_wiki, list):
                    for item in fb_wiki:
                        if (
                            item.get("url") not in existing_urls
                            and len(_source_effective_text(item)) > SEARCH_MIN_SOURCE_TEXT_CHARS
                        ):
                            existing_urls.add(item.get("url"))
                            wiki_items.append(item)
                for extra_batch in (fb_wn, fb_ia):
                    if isinstance(extra_batch, list):
                        for item in extra_batch:
                            if (
                                item.get("url") not in existing_urls
                                and len(_source_effective_text(item)) > SEARCH_MIN_SOURCE_TEXT_CHARS
                            ):
                                existing_urls.add(item.get("url"))
                                web_items.append(item)

        candidate_pool_limit = max(max_results * 3, 12)
        collected = _merge_search_items(
            wiki_items,
            news_items,
            web_items,
            wiki_limit=2,
            news_limit=news_cap,
            total_limit=candidate_pool_limit,
        )

    is_factual_query = is_factual_search_query(user_query)
    effective_top_k = (
        SEARCH_FACTUAL_TOP_PAGES_TO_FETCH
        if is_factual_query
        else SEARCH_TOP_PAGES_TO_FETCH
    )
    effective_per_source_chars = (
        SEARCH_FACTUAL_MAX_CHARS_PER_SOURCE
        if is_factual_query
        else SEARCH_MAX_CHARS_PER_SOURCE
    )

    if collected:
        fetch_candidates = _collect_fetch_candidates(collected)
        if fetch_candidates:
            await _notify(
                "reading",
                "Reading web pages...",
                status_code="reading",
                query=base_query,
                candidates_count=len(fetch_candidates),
            )
        collected = await enrich_search_results(
            client,
            collected,
            top_k=effective_top_k,
            max_chars_per_source=effective_per_source_chars,
        )
        collected = sync_sources_with_context_budget(
            collected,
            max_per_source=effective_per_source_chars,
        )
        if web_items and search_mode != "targeted":
            final_cap = max(
                max_results,
                effective_top_k,
                min(len(wiki_items), 2) + effective_top_k,
            )
            collected = collected[:final_cap]

    wiki_count = sum(1 for item in collected if item.get("source_type") == "wikipedia")
    news_count = sum(1 for item in collected if item.get("source_type") == "google_news")
    web_count = sum(1 for item in collected if item.get("source_type") == "web")
    wiki_titles = [item.get("title", "") for item in collected if item.get("source_type") == "wikipedia"]
    news_titles = [item.get("title", "") for item in collected if item.get("source_type") == "google_news"]
    context_text = format_search_results_xml(
        collected,
        search_query=base_query,
        max_per_source=effective_per_source_chars,
    )
    context_chars = len(context_text)

    warning_text: str | None = None
    warning_code: str | None = None
    warning_params: dict[str, object] = {}
    if len(collected) == 0:
        if search_mode == "targeted" and domains:
            domains_label = ", ".join(domains[:3])
            warning_text = (
                f"Search across selected sources ({domains_label}) returned no results, replying without web context."
            )
            warning_code = "search_targeted_empty_warning"
            warning_params = {"domains": domains_label}
        elif errors:
            warning_text = "Search returned no results (sources unavailable), replying without web context."
            warning_code = "search_unavailable_warning"
        else:
            warning_text = "Search returned no results, replying without web context."
            warning_code = "search_empty_warning"
        logger.warning(
            "Веб-поиск завершён без результатов | mode=%s | intent=%s | query=%r | wikipedia=0 | google_news=0 | web=0 | chars=0 | errors=%s",
            search_mode,
            search_intent,
            base_query,
            errors,
        )
    else:
        if notes:
            warning_text = " ".join(notes)
        logger.info(
            "Веб-поиск завершён | mode=%s | intent=%s | query=%r | wikipedia=%d | google_news=%d | chars=%d | web=%d | wiki_titles=%s | news_titles=%s",
            search_mode,
            search_intent,
            base_query,
            wiki_count,
            news_count,
            context_chars,
            web_count,
            wiki_titles,
            news_titles,
        )

    return {
        "query": base_query,
        "effective_queries": queries,
        "mode": search_mode,
        "domains": domains,
        "items": collected,
        "count": len(collected),
        "wiki_count": wiki_count,
        "news_count": news_count,
        "web_count": web_count,
        "context_text": context_text,
        "context_chars": context_chars,
        "errors": errors,
        "warning": warning_text,
        "warning_code": warning_code,
        "warning_params": warning_params,
    }


def sanitize_source_for_client(item: dict) -> dict:
    """Подготавливает компактную карточку источника (без громоздкого full_text) для SSE и SQLite."""
    snippet_raw = str(item.get("snippet") or item.get("full_text") or item.get("content") or "").strip()
    compact = {
        "title": str(item.get("title") or "").strip() or str(item.get("domain") or "Источник"),
        "url": str(item.get("url") or "").strip(),
        "domain": str(item.get("domain") or "").strip(),
        "snippet": _trim_source_text(snippet_raw, 320),
        "source_type": str(item.get("source_type") or "web").strip(),
        "content_fetched": bool(item.get("content_fetched", False)),
    }
    if item.get("pub_date"):
        compact["pub_date"] = str(item["pub_date"])
    return compact
