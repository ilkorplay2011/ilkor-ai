"""Адаптеры поисковых источников: Wikipedia API, DuckDuckGo HTML/IA, Google News RSS, Bing News, Wikinews."""

from __future__ import annotations

import asyncio
import html
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx

from config import WEB_SEARCH_TIMEOUT_SECONDS
from backend.search.query import (
    _GENERIC_SEARCH_WORDS,
    _SEARCH_STOP_WORDS,
    _tokenize_keywords,
    clean_search_query,
)
from backend.search.security import (
    SEARCH_MIN_SOURCE_TEXT_CHARS,
    _CJK_CHAR_RE,
    _CYRILLIC_RE,
    _PAGE_FETCH_HEADERS,
    _VOID_HTML_TAGS,
    _WIKI_EXTRACT_MAX_CHARS,
    _WIKI_HEADERS,
    _extract_domain,
    _is_google_news_url,
    _parse_rss_xml_safe,
    _strip_html,
    fetch_page_content,
    logger,
    normalize_domain,
)

_GOOGLE_NEWS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


async def _fetch_wikipedia_extracts(
    client: httpx.AsyncClient,
    endpoint: str,
    lang: str,
    page_ids: list[str],
    titles: list[str] | None = None,
) -> dict[str, str]:
    """Дозапрашивает вводные абзацы (redirects=1, explaintext=1, до 2500 символов) для топ-статей Википедии."""
    if not page_ids and not titles:
        return {}

    params: dict[str, object] = {
        "action": "query",
        "prop": "extracts",
        "redirects": 1,
        "exintro": 1,
        "explaintext": 1,
        "format": "json",
        "utf8": 1,
    }
    if page_ids:
        params["pageids"] = "|".join(page_ids)
    elif titles:
        params["titles"] = "|".join(titles)

    try:
        response = await client.get(
            endpoint,
            params=params,
            headers=_WIKI_HEADERS,
            timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=5.0),
        )
        if response.status_code != 200:
            logger.warning(
                "Wikipedia extracts API (%s) вернул статус HTTP %s; пробую резервный REST API",
                lang,
                response.status_code,
            )
            return {}

        query_node = response.json().get("query", {}) or {}
        pages = query_node.get("pages", {})
        if not isinstance(pages, dict):
            return {}

        redirects_map: dict[str, list[str]] = {}
        for redir in query_node.get("redirects", []) or []:
            if isinstance(redir, dict) and redir.get("from") and redir.get("to"):
                to_key = str(redir["to"]).strip().lower()
                from_key = str(redir["from"]).strip().lower()
                redirects_map.setdefault(to_key, []).append(from_key)

        extracts: dict[str, str] = {}
        for page_key, page_data in pages.items():
            if not isinstance(page_data, dict):
                continue
            raw_extract = str(page_data.get("extract", "")).strip()
            normalized = re.sub(r"\s+", " ", raw_extract).strip()[:_WIKI_EXTRACT_MAX_CHARS]
            if normalized:
                page_id = str(page_data.get("pageid") or page_key)
                extracts[page_id] = normalized
                title_lower = str(page_data.get("title") or "").strip().lower()
                if title_lower:
                    extracts[f"title:{title_lower}"] = normalized
                    for from_title in redirects_map.get(title_lower, []):
                        extracts[f"title:{from_title}"] = normalized
        return extracts
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning(
            "Не удалось получить вводные абзацы Wikipedia (%s) для pageids=%s: %s",
            lang,
            ",".join(page_ids),
            exc,
        )
        return {}


async def _fetch_wikipedia_rest_summary(
    client: httpx.AsyncClient,
    lang: str,
    raw_title: str,
) -> str:
    """Резервное получение текста статьи Википедии через /api/rest_v1/page/summary/<title>."""
    clean_title = str(raw_title or "").strip()
    if not clean_title or client is None or not hasattr(client, "get"):
        return ""
    slug = quote(clean_title.replace(" ", "_"), safe="")
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}"
    try:
        response = await client.get(
            url,
            headers=_WIKI_HEADERS,
            timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=4.0),
            follow_redirects=True,
        )
        if response.status_code != 200:
            return ""
        payload = response.json()
        raw_extract = str(payload.get("extract") or "").strip()
        return re.sub(r"\s+", " ", raw_extract).strip()[:_WIKI_EXTRACT_MAX_CHARS]
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.debug("Wikipedia REST summary fallback пропущен (%s %r): %s", lang, clean_title, exc)
        return ""


async def _query_wikipedia_search(
    client: httpx.AsyncClient,
    endpoint: str,
    lang: str,
    srsearch: str,
    limit: int,
) -> list[dict]:
    """Выполняет поисковый запрос list=search к Wikipedia API с обязательным User-Agent."""
    response = await client.get(
        endpoint,
        params={
            "action": "query",
            "list": "search",
            "srsearch": srsearch,
            "srsort": "relevance",
            "srlimit": limit,
            "format": "json",
            "utf8": 1,
        },
        headers=_WIKI_HEADERS,
        timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=5.0),
    )
    if response.status_code != 200:
        raise RuntimeError(f"Wikipedia API ({lang}) вернул статус HTTP {response.status_code}")

    payload = response.json()
    entries = payload.get("query", {}).get("search", [])
    return entries if isinstance(entries, list) else []


_WIKI_NOISE_TITLE_RE = re.compile(
    r"(?:^\d{4}\s+год\b|^\d{4}\s+in\b|^List of\b|^Список\b|"
    r"\((?:film|TV series|television series|album|song|video game|novel|comic|franchise|"
    r"фильм|сериал|телесериал|альбом|песня|видеоигра|роман|комикс|мультфильм)(?:,\s*\d{4})?\)$)",
    re.IGNORECASE,
)

_WIKI_POP_CULTURE_QUERY_RE = re.compile(
    r"\b(?:фильм\w*|кино|сериал\w*|мультфильм\w*|альбом\w*|песн\w*|игр\w*|видеоигр\w*|роман\w*|книг\w*|список|"
    r"film|movie|series|album|song|game|novel|list of)\b",
    re.IGNORECASE,
)

_WIKI_WRONG_ERA_RE = re.compile(
    r"(?:великая\s+отечественн\w*|вторая\s+мировая|первая\s+мировая|гражданская\s+война|"
    r"world\s+war\s+(?:i|ii|1|2)|great\s+patriotic\s+war|civil\s+war)",
    re.IGNORECASE,
)
_RECENT_OR_MODERN_YEAR_RE = re.compile(r"\b(?:199\d|20\d{2})\b")


_WIKI_YEAR_RE = re.compile(r"\b(?:1[89]\d{2}|20\d{2})\b")
_WIKI_ANY_YEAR_RE = re.compile(r"\b(?:1[5-9]\d{2}|20\d{2})\b")
_WIKI_PAST_CENTURY_RE = re.compile(r"\b(?:xix|xx|19th|20th)\s+(?:век\w*|centur\w*)", re.IGNORECASE)
_WIKI_BROAD_ENTITIES: frozenset[str] = frozenset(
    {"сша", "us", "usa", "росс", "russia", "кита", "china", "нато", "nato", "оон", "un"}
)
_WIKI_TOPIC_GENERIC_WORDS: frozenset[str] = frozenset(
    {
        "война", "войны", "войне", "войну", "конфликт", "конфликта", "конфликте",
        "история", "истории", "событие", "события", "обзор", "кризис", "запрос",
        "ход", "хронология", "хроника", "дата", "даты", "начала", "начало",
        "боевых", "действий", "действия", "перемирие", "перемирия", "промежутками",
        "перерывами", "переговоры", "удары", "атаки",
        "war", "conflict", "history", "event", "events", "timeline", "overview",
        "date", "start", "started", "crisis", "ceasefire",
        "hostilities", "intermittent", "pauses", "february", "февраль", "февраля",
    }
)
_WIKI_ENTITY_OPTIONAL_WORDS: frozenset[str] = frozenset(
    {
        "договор", "соглашение", "соглашения", "программа", "релиз", "релизы",
        "версия", "закон", "проект", "treaty", "accord", "accords", "program",
        "release", "version", "features",
    }
)
_BILINGUAL_ENTITY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "сша": ("сша", "us", "u.s.", "united states", "usa", "американ"),
    "us": ("сша", "us", "u.s.", "united states", "usa", "американ"),
    "иран": ("иран", "iran"),
    "iran": ("иран", "iran"),
    "росс": ("росс", "russia"),
    "russ": ("росс", "russia"),
    "израил": ("израил", "israel"),
    "isra": ("израил", "israel"),
    "украин": ("украин", "ukrain"),
    "ukra": ("украин", "ukrain"),
    "кита": ("кита", "chin"),
    "chin": ("кита", "chin"),
    "квантов": ("квантов", "quantum"),
    "quant": ("квантов", "quantum"),
    "компьютер": ("компьютер", "computer"),
    "comput": ("компьютер", "computer"),
}


def _compact_wikipedia_query(text: str, *, max_terms: int = 4) -> str:
    """Формирует компактный запрос для Wikipedia (2–4 главные сущности и год без длинных вводных фраз)."""
    tokens = _tokenize_keywords(clean_search_query(text))
    if not tokens:
        return ""

    specific: list[str] = []
    anchors: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        low = tok.lower()
        if low in _SEARCH_STOP_WORDS or (len(tok) == 1 and tok.isalpha()) or low in seen:
            continue
        seen.add(low)
        if low in _WIKI_TOPIC_GENERIC_WORDS or low in _GENERIC_SEARCH_WORDS:
            if low in {"война", "войны", "конфликт", "war", "conflict"} and not anchors:
                anchors.append("война" if _CYRILLIC_RE.search(tok) else "war")
            continue
        specific.append(tok)

    if len(specific) >= 2:
        chosen = [*anchors[:1], *specific[: max_terms - len(anchors[:1])]] if anchors else specific[:max_terms]
        if len(chosen) < len(tokens) and anchors and len(chosen) < max_terms and anchors[0].lower() not in {c.lower() for c in chosen}:
            chosen.insert(0, anchors[0])
        return " ".join(chosen[:max_terms])

    fallback_tokens = [
        tok
        for tok in tokens
        if tok.lower() not in _SEARCH_STOP_WORDS and not (len(tok) == 1 and tok.isalpha())
    ]
    return " ".join((fallback_tokens or tokens)[:max_terms])


def _extract_wiki_required_entities(query_text: str) -> tuple[list[str], list[str]]:
    """Возвращает (ключевые сущности, целевые годы) для фильтрации нерелевантных статей Wikipedia."""
    tokens = _tokenize_keywords(clean_search_query(query_text))
    years: list[str] = []
    entities: list[str] = []
    seen_y: set[str] = set()
    seen_e: set[str] = set()
    for tok in tokens:
        low = tok.lower()
        if _WIKI_YEAR_RE.fullmatch(tok):
            if tok not in seen_y:
                seen_y.add(tok)
                years.append(tok)
            continue
        if (
            low in _SEARCH_STOP_WORDS
            or low in _GENERIC_SEARCH_WORDS
            or low in _WIKI_TOPIC_GENERIC_WORDS
            or low in _WIKI_ENTITY_OPTIONAL_WORDS
            or (len(tok) == 1 and tok.isalpha())
        ):
            continue
        if low not in seen_e:
            seen_e.add(low)
            entities.append(tok)
    return entities, years


def _wiki_entity_matches_text(entity: str, text_lower: str) -> bool:
    """Проверяет наличие сущности (по корню/синониму) в заголовке или тексте статьи."""
    low = entity.lower()
    if low in text_lower:
        return True
    for prefix, aliases in _BILINGUAL_ENTITY_SYNONYMS.items():
        if low.startswith(prefix):
            if any(alias in text_lower for alias in aliases):
                return True
    if len(low) >= 5:
        root = low[:-1] if len(low) <= 6 else low[:-2]
        if len(root) >= 4 and root in text_lower:
            return True
    elif len(low) >= 4:
        if low[:4] in text_lower:
            return True
    return False


def _extract_first_sentence(text: str, max_chars: int = 250) -> str:
    """Возвращает первое предложение преамбулы статьи (ограничено max_chars)."""
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    if not normalized:
        return ""
    first = re.split(r"(?<=[.!?])\s+", normalized, maxsplit=1)[0]
    return first[:max_chars]


def _has_past_era_conflict(text: str, target_years: list[str]) -> bool:
    """Определяет, относится ли заголовок/преамбула к прошлому событию относительно целевого года."""
    numeric_targets = [int(y) for y in target_years if str(y).isdigit()]
    if not numeric_targets:
        return False
    min_target = min(numeric_targets)
    probe = text or ""
    if min_target >= 2000:
        for year_str in _WIKI_ANY_YEAR_RE.findall(probe):
            if int(year_str) < min_target - 1:
                return True
    if min_target >= 2020 and _WIKI_PAST_CENTURY_RE.search(probe):
        return True
    return False


def _is_wikipedia_article_relevant(
    raw_title: str,
    body_text: str,
    required_entities: list[str],
    target_years: list[str],
) -> bool:
    """Проверяет попадание статьи Wikipedia в ключевые сущности и целевой год по заголовку и первым 250 символам преамбулы."""
    title_clean = (raw_title or "").strip()
    title_lower = title_clean.lower()
    lead_text = re.sub(r"\s+", " ", (body_text or "")).strip()[:250]
    lead_window = f"{title_clean} {lead_text}".lower()
    first_sentence = _extract_first_sentence(body_text or "")
    header_sentence = f"{title_clean} {first_sentence}"

    title_has_target_year = False
    if target_years:
        if not any(y in lead_window for y in target_years):
            return False
        title_has_target_year = any(y in title_lower for y in target_years)
        if not title_has_target_year and _has_past_era_conflict(header_sentence, target_years):
            return False

    focal_entities = [
        ent
        for ent in required_entities[:3]
        if not any(ent.lower().startswith(broad) for broad in _WIKI_BROAD_ENTITIES)
    ] or required_entities[:1]

    if not all(_wiki_entity_matches_text(ent, lead_window) for ent in focal_entities):
        return False

    if len(required_entities) >= 2:
        all_in_lead = all(_wiki_entity_matches_text(ent, lead_window) for ent in required_entities[:3])
        if not all_in_lead:
            title_focused_match = (
                bool(target_years)
                and title_has_target_year
                and bool(focal_entities)
                and all(_wiki_entity_matches_text(ent, title_lower) for ent in focal_entities)
            )
            if not title_focused_match:
                return False
    elif len(required_entities) == 1 and target_years:
        if not _wiki_entity_matches_text(required_entities[0], lead_window):
            return False

    return True


def _count_meaningful_query_words(text: str) -> int:
    """Считает содержательные слова в поисковом запросе (исключая стоп-слова)."""
    tokens = _tokenize_keywords(clean_search_query(text))
    return sum(
        1
        for tok in tokens
        if tok.lower() not in _SEARCH_STOP_WORDS and not (len(tok) == 1 and tok.isalpha())
    )


def _is_noisy_wikipedia_title(title: str, query_text: str) -> bool:
    """Отсекает списки по годам, поп-культуру и исторические войны другой эпохи (при другом годе в запросе)."""
    clean_title = (title or "").strip()
    if not clean_title:
        return True
    q_probe = query_text or ""
    if _WIKI_NOISE_TITLE_RE.search(clean_title) and not _WIKI_POP_CULTURE_QUERY_RE.search(q_probe):
        return True
    if _WIKI_WRONG_ERA_RE.search(clean_title) and not _WIKI_WRONG_ERA_RE.search(q_probe):
        if _RECENT_OR_MODERN_YEAR_RE.search(q_probe):
            return True
    return False


async def _search_via_wikipedia(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 2,
    *,
    raw_query: str = "",
    english_query: str | None = None,
    langs_override: tuple[str, ...] | None = None,
    has_history_entities: bool = False,
    history_context: str = "",
) -> list[dict]:
    """Источник 2: официальный MediaWiki API Википедии (ru.wikipedia.org / en.wikipedia.org) с REST и HTML fallback."""
    compact_main = _compact_wikipedia_query(query) or query
    compact_en = _compact_wikipedia_query(english_query) if english_query else ""
    if has_history_entities and _count_meaningful_query_words(compact_main) < 2:
        logger.debug(
            "Wikipedia поиск по слишком короткому запросу %r пропущен (есть более конкретные сущности в истории)",
            compact_main,
        )
        return []
    langs = langs_override or (("ru", "en") if _CYRILLIC_RE.search(compact_main) else ("en", "ru"))
    items: list[dict] = []
    seen_urls: set[str] = set()
    wiki_limit = min(max_results, 2)
    intent_probe = f"{raw_query} {compact_main} {history_context}".strip()
    required_entities, target_years = _extract_wiki_required_entities(
        f"{compact_main} {history_context}".strip()
    )
    strict_topic_check = bool(target_years or len(required_entities) >= 2)

    for lang in langs:
        if len(items) >= wiki_limit:
            break
        endpoint = f"https://{lang}.wikipedia.org/w/api.php"
        srlimit = max(wiki_limit, 4)
        use_en_first = bool(
            langs_override
            and lang == "en"
            and _CYRILLIC_RE.search(compact_main)
            and compact_en
        )
        lang_queries = [compact_en] if use_en_first else [compact_main]
        if (
            not use_en_first
            and lang == "en"
            and _CYRILLIC_RE.search(compact_main)
            and compact_en
            and compact_en.lower() != compact_main.lower()
        ):
            lang_queries.append(compact_en)

        entries: list[dict] = []
        for lang_query in lang_queries:
            intitle_query = f"intitle:{lang_query}"
            entries = await _query_wikipedia_search(
                client, endpoint, lang, intitle_query, srlimit
            )
            if not entries:
                logger.info(
                    "Wikipedia API (%s) поиск по заголовку %r вернул 0 результатов; выполняю обычный поиск",
                    lang,
                    intitle_query,
                )
                entries = await _query_wikipedia_search(
                    client, endpoint, lang, lang_query, srlimit
                )
            if entries:
                break

        candidates: list[dict[str, str]] = []
        for entry in entries:
            title = str(entry.get("title", "")).strip()
            if not title or _is_noisy_wikipedia_title(title, intent_probe):
                if title:
                    logger.debug("Wikipedia noise title skipped (%s): %r", lang, title)
                continue
            if strict_topic_check and target_years:
                if not any(y in title.lower() for y in target_years) and _has_past_era_conflict(title, target_years):
                    logger.debug("Wikipedia candidate past-era title skipped (%s): %r", lang, title)
                    continue
            page_url = f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
            if page_url in seen_urls:
                continue
            seen_urls.add(page_url)
            raw_page_id = entry.get("pageid")
            page_id = str(raw_page_id).strip() if raw_page_id is not None else ""
            candidates.append(
                {
                    "title": f"{title} — Википедия" if lang == "ru" else f"{title} — Wikipedia",
                    "raw_title": title,
                    "url": page_url,
                    "fallback_snippet": _strip_html(str(entry.get("snippet", ""))),
                    "domain": f"{lang}.wikipedia.org",
                    "page_id": page_id,
                }
            )
            if len(items) + len(candidates) >= (max(max_results, 4) if strict_topic_check else max_results):
                break

        top_candidates = candidates[:4] if strict_topic_check else candidates[:2]
        top_page_ids = [cand["page_id"] for cand in top_candidates if cand["page_id"]]
        top_titles = [cand["raw_title"] for cand in top_candidates if cand.get("raw_title")]
        extracts = await _fetch_wikipedia_extracts(
            client,
            endpoint,
            lang,
            top_page_ids,
            titles=None if top_page_ids else top_titles,
        )

        for cand in candidates:
            extract_text = (
                extracts.get(cand["page_id"], "")
                or extracts.get(f"title:{cand['raw_title'].lower()}", "")
            )
            if len(extract_text) < SEARCH_MIN_SOURCE_TEXT_CHARS:
                rest_text = await _fetch_wikipedia_rest_summary(client, lang, cand["raw_title"])
                if len(rest_text) > len(extract_text):
                    extract_text = rest_text
            if len(extract_text) < SEARCH_MIN_SOURCE_TEXT_CHARS:
                html_text = await fetch_page_content(client, cand["url"])
                if len(html_text) > len(extract_text):
                    extract_text = html_text[:_WIKI_EXTRACT_MAX_CHARS]
            if not extract_text:
                extract_text = cand["fallback_snippet"]

            if strict_topic_check and not _is_wikipedia_article_relevant(
                cand["raw_title"],
                extract_text,
                required_entities,
                target_years,
            ):
                logger.debug(
                    "Wikipedia статья %r отфильтрована как нерелевантная (entities=%s, years=%s)",
                    cand["raw_title"],
                    required_entities,
                    target_years,
                )
                continue

            items.append(
                {
                    "title": cand["title"],
                    "url": cand["url"],
                    "snippet": extract_text[:_WIKI_EXTRACT_MAX_CHARS],
                    "full_text": extract_text[:_WIKI_EXTRACT_MAX_CHARS],
                    "domain": cand["domain"],
                    "source_type": "wikipedia",
                }
            )
            if len(items) >= max_results:
                break

    return items


async def _fetch_google_news_feed(
    client: httpx.AsyncClient,
    query: str,
    *,
    hl: str,
    gl: str,
    ceid: str,
    max_items: int = 4,
) -> list[dict]:
    """Читает и парсит один RSS-поток Google News через xml.etree.ElementTree."""
    response = await client.get(
        "https://news.google.com/rss/search",
        params={
            "q": query,
            "hl": hl,
            "gl": gl,
            "ceid": ceid,
        },
        headers=_GOOGLE_NEWS_HEADERS,
        timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=5.0),
        follow_redirects=True,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Google News RSS ({hl}) вернул статус HTTP {response.status_code}")

    root = _parse_rss_xml_safe(response.text)
    items: list[dict] = []
    for item_el in root.findall(".//item"):
        title = re.sub(r"\s+", " ", (item_el.findtext("title") or "")).strip()
        link = (item_el.findtext("link") or "").strip()
        pub_date = re.sub(r"\s+", " ", (item_el.findtext("pubDate") or "")).strip()
        raw_desc = _strip_html(item_el.findtext("description") or "")
        source_el = item_el.find("source")
        publisher_domain = (
            normalize_domain(source_el.attrib.get("url", "")) or ""
            if source_el is not None
            else ""
        )

        if not link.startswith(("http://", "https://")) or not title:
            continue

        snippet_parts = []
        if pub_date:
            snippet_parts.append(f"Дата: {pub_date}")
        if raw_desc and raw_desc.lower() != title.lower():
            snippet_parts.append(raw_desc)
        snippet = ". ".join(snippet_parts)

        entry = {
            "title": title,
            "url": link,
            "pub_date": pub_date,
            "snippet": snippet,
            "domain": _extract_domain(link),
            "source_type": "google_news",
        }
        if publisher_domain:
            entry["publisher_domain"] = publisher_domain

        items.append(entry)
        if len(items) >= max_items:
            break

    return items


async def _search_via_google_news_rss(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 4,
    *,
    english_query: str | None = None,
) -> list[dict]:
    """Источник 1: Google News RSS (параллельные RU-лента + EN-лента мировых новостей)."""
    cap = min(max_results, 6) if max_results > 0 else 4
    per_feed = max(cap, 4)
    world_query = (english_query or "").strip() or query

    ru_raw, en_raw = await asyncio.gather(
        _fetch_google_news_feed(
            client, query, hl="ru", gl="RU", ceid="RU:ru", max_items=per_feed
        ),
        _fetch_google_news_feed(
            client, world_query, hl="en-US", gl="US", ceid="US:en", max_items=per_feed
        ),
        return_exceptions=True,
    )

    ru_items: list[dict] = ru_raw if isinstance(ru_raw, list) else []
    en_items: list[dict] = en_raw if isinstance(en_raw, list) else []
    if isinstance(ru_raw, Exception):
        logger.debug("RU Google News RSS пропущен (%s)", ru_raw)
    if isinstance(en_raw, Exception):
        logger.debug("EN Google News RSS пропущен (%s)", en_raw)

    items: list[dict] = []
    seen_keys: set[str] = set()
    max_len = max(len(ru_items), len(en_items))
    for idx in range(max_len):
        for batch in (ru_items, en_items):
            if idx >= len(batch):
                continue
            entry = batch[idx]
            key = entry["url"] or entry["title"].lower()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            items.append(entry)
            if len(items) >= cap:
                return items

    return items


def _unwrap_ddg_url(href: str) -> str:
    """Извлекает прямой http(s)-URL из редирект-ссылок DuckDuckGo (/l/?uddg=...), отсекает рекламу и news.google.com."""
    raw = html.unescape(str(href or "")).strip()
    if not raw or raw.startswith(("#", "javascript:", "mailto:")):
        return ""
    if raw.startswith("//"):
        raw = f"https:{raw}"
    elif raw.startswith("/"):
        raw = f"https://duckduckgo.com{raw}"

    parsed = urlparse(raw)
    host = parsed.netloc.lower()
    if "ad_provider=" in parsed.query or parsed.path.startswith("/y.js"):
        return ""
    if host.endswith("duckduckgo.com"):
        if parsed.path.startswith("/l/"):
            qs = parse_qs(parsed.query)
            uddg_vals = qs.get("uddg")
            if uddg_vals and uddg_vals[0]:
                target = unquote(uddg_vals[0]).strip()
                if target.startswith(("http://", "https://")) and not _is_google_news_url(target):
                    return target
        return ""
    if not raw.startswith(("http://", "https://")) or _is_google_news_url(raw):
        return ""
    return raw


class _DuckDuckGoResultParser(HTMLParser):
    """Разбирает выдачу html.duckduckgo.com/html/ и lite.duckduckgo.com/lite/ без внешних зависимостей."""

    def __init__(self, max_results: int = 8) -> None:
        super().__init__(convert_charrefs=True)
        self.max_results = max(1, max_results)
        self.items: list[dict] = []
        self._current: dict | None = None
        self._capture_field: str | None = None
        self._capture_depth = 0
        self._buf: list[str] = []
        self._seen_urls: set[str] = set()

    def _flush_current(self) -> None:
        if not self._current:
            return
        url = str(self._current.get("url") or "").strip()
        title = re.sub(r"\s+", " ", str(self._current.get("title") or "")).strip()
        snippet = re.sub(r"\s+", " ", str(self._current.get("snippet") or "")).strip()
        self._current = None
        if not url or not title or url in self._seen_urls:
            return
        self._seen_urls.add(url)
        self.items.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet,
                "domain": _extract_domain(url),
                "source_type": "web",
            }
        )

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if len(self.items) >= self.max_results:
            return
        tag_low = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").lower().split())

        if self._capture_field is not None and tag_low not in _VOID_HTML_TAGS:
            self._capture_depth += 1

        if tag_low == "a" and ("result__a" in classes or "result-link" in classes):
            clean_url = _unwrap_ddg_url(attr_map.get("href", ""))
            if not clean_url:
                return
            self._flush_current()
            self._current = {"url": clean_url, "title": "", "snippet": ""}
            self._capture_field = "title"
            self._capture_depth = 1
            self._buf = []
            return

        if (
            self._current is not None
            and self._capture_field is None
            and ("result__snippet" in classes or "result-snippet" in classes)
        ):
            self._capture_field = "snippet"
            self._capture_depth = 1
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._capture_field is not None and data:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._capture_field is None or tag.lower() in _VOID_HTML_TAGS:
            return
        self._capture_depth -= 1
        if self._capture_depth <= 0:
            text_val = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if self._current is not None and text_val:
                self._current[self._capture_field] = text_val
                if self._capture_field == "snippet":
                    self._flush_current()
            self._capture_field = None
            self._capture_depth = 0
            self._buf = []

    def close(self) -> None:
        super().close()
        self._flush_current()


def _parse_duckduckgo_html(raw_html: str, max_results: int = 8) -> list[dict]:
    """Извлекает список органических результатов из HTML-страницы DuckDuckGo."""
    if not raw_html or len(self_text := raw_html.strip()) < 40:
        return []
    parser = _DuckDuckGoResultParser(max_results=max_results)
    parser.feed(self_text)
    parser.close()
    return parser.items[:max_results]


async def _search_via_wikinews(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 2,
    *,
    english_query: str | None = None,
) -> list[dict]:
    """Резервный поиск по открытому API Wikinews (ru/en) при блокировке DuckDuckGo."""
    clean_q = str(query or "").strip()
    if not clean_q or client is None or not hasattr(client, "get"):
        return []
    langs = ("ru", "en") if _CYRILLIC_RE.search(clean_q) else ("en", "ru")
    items: list[dict] = []
    seen_urls: set[str] = set()
    for lang in langs:
        if len(items) >= max_results:
            break
        q_lang = (
            english_query.strip()
            if (lang == "en" and _CYRILLIC_RE.search(clean_q) and english_query and english_query.strip())
            else clean_q
        )
        endpoint = f"https://{lang}.wikinews.org/w/api.php"
        try:
            entries = await _query_wikipedia_search(client, endpoint, lang, q_lang, max_results)
        except asyncio.CancelledError:
            raise
        except Exception:
            continue
        if not entries:
            continue
        page_ids = [str(e["pageid"]) for e in entries[:max_results] if e.get("pageid")]
        extracts = await _fetch_wikipedia_extracts(client, endpoint, lang, page_ids)
        for entry in entries[:max_results]:
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            url = f"https://{lang}.wikinews.org/wiki/{quote(title.replace(' ', '_'))}"
            if url in seen_urls:
                continue
            pid = str(entry.get("pageid") or "")
            text_val = (
                extracts.get(pid, "")
                or extracts.get(f"title:{title.lower()}", "")
                or _strip_html(str(entry.get("snippet") or ""))
            )
            if len(text_val) <= SEARCH_MIN_SOURCE_TEXT_CHARS:
                continue
            seen_urls.add(url)
            items.append(
                {
                    "title": f"{title} — Викиновости" if lang == "ru" else f"{title} — Wikinews",
                    "url": url,
                    "snippet": text_val[:2000],
                    "full_text": text_val[:2000],
                    "domain": f"{lang}.wikinews.org",
                    "source_type": "web",
                }
            )
    return items[:max_results]


async def _search_via_ddg_instant_answer(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 2,
) -> list[dict]:
    """Резервный JSON API api.duckduckgo.com при капче на HTML/Lite."""
    clean_q = re.sub(r"\s+", " ", str(query or "")).strip()
    if not clean_q or client is None or not hasattr(client, "get"):
        return []
    try:
        response = await client.get(
            "https://api.duckduckgo.com/",
            params={"q": clean_q, "format": "json", "no_html": 1, "skip_disambig": 1},
            headers=_WIKI_HEADERS,
            timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=4.0),
            follow_redirects=True,
        )
        if response.status_code != 200:
            return []
        data = response.json()
        if not isinstance(data, dict):
            return []
    except asyncio.CancelledError:
        raise
    except Exception:
        return []

    items: list[dict] = []
    seen_urls: set[str] = set()
    abs_url = str(data.get("AbstractURL") or "").strip()
    abs_text = re.sub(r"\s+", " ", str(data.get("AbstractText") or "")).strip()
    abs_title = str(data.get("Heading") or clean_q).strip()
    if (
        abs_url.startswith(("http://", "https://"))
        and not _is_google_news_url(abs_url)
        and len(abs_text) > SEARCH_MIN_SOURCE_TEXT_CHARS
    ):
        seen_urls.add(abs_url)
        items.append(
            {
                "title": abs_title,
                "url": abs_url,
                "snippet": abs_text[:_WIKI_EXTRACT_MAX_CHARS],
                "full_text": abs_text[:_WIKI_EXTRACT_MAX_CHARS],
                "domain": _extract_domain(abs_url),
                "source_type": "web",
            }
        )

    for rel in data.get("RelatedTopics", []) or []:
        if len(items) >= max_results:
            break
        if not isinstance(rel, dict):
            continue
        f_url = str(rel.get("FirstURL") or "").strip()
        f_text = re.sub(r"\s+", " ", str(rel.get("Text") or "")).strip()
        if (
            f_url.startswith(("http://", "https://"))
            and f_url not in seen_urls
            and not _is_google_news_url(f_url)
            and len(f_text) > SEARCH_MIN_SOURCE_TEXT_CHARS
        ):
            seen_urls.add(f_url)
            items.append(
                {
                    "title": f_text.split(" - ", 1)[0][:120].strip() or _extract_domain(f_url),
                    "url": f_url,
                    "snippet": f_text[:_WIKI_EXTRACT_MAX_CHARS],
                    "full_text": f_text[:_WIKI_EXTRACT_MAX_CHARS],
                    "domain": _extract_domain(f_url),
                    "source_type": "web",
                }
            )
    return items[:max_results]


def _unwrap_bing_news_url(link: str) -> str:
    """Извлекает прямой URL статьи издателя из ссылки Bing News RSS (/news/apiclick?...&url=...)."""
    raw = html.unescape(str(link or "")).strip()
    if not raw.startswith(("http://", "https://")):
        return ""
    parsed = urlparse(raw)
    host = parsed.netloc.lower()
    if "bing.com" in host and parsed.path.startswith("/news/apiclick"):
        qs = parse_qs(parsed.query)
        url_vals = qs.get("url")
        if url_vals and url_vals[0]:
            target = unquote(url_vals[0]).strip()
            if target.startswith(("http://", "https://")) and not _is_google_news_url(target):
                return target
        return ""
    if _is_google_news_url(raw):
        return ""
    return raw


async def _search_via_bing_news_rss(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 6,
) -> list[dict]:
    """Резервный поиск новостей и статей с прямыми URL первоисточников через Bing News RSS."""
    clean_q = re.sub(r"\s+", " ", str(query or "")).strip()
    if not clean_q or client is None or not hasattr(client, "get"):
        return []
    try:
        response = await client.get(
            "https://www.bing.com/news/search",
            params={"q": clean_q, "format": "rss"},
            headers=_GOOGLE_NEWS_HEADERS,
            timeout=httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=5.0),
            follow_redirects=True,
        )
        if response.status_code != 200 or "<item" not in (response.text or ""):
            return []
        root = _parse_rss_xml_safe(response.text)
    except asyncio.CancelledError:
        raise
    except Exception:
        return []

    items: list[dict] = []
    seen_urls: set[str] = set()
    for item_el in root.findall(".//item"):
        title = re.sub(r"\s+", " ", (item_el.findtext("title") or "")).strip()
        raw_link = (item_el.findtext("link") or "").strip()
        direct_url = _unwrap_bing_news_url(raw_link)
        if not direct_url or not title or direct_url in seen_urls:
            continue
        pub_date = re.sub(r"\s+", " ", (item_el.findtext("pubDate") or "")).strip()
        raw_desc = _strip_html(item_el.findtext("description") or "")
        snippet_parts = []
        if pub_date:
            snippet_parts.append(f"Дата: {pub_date}")
        if raw_desc and raw_desc.lower() != title.lower():
            snippet_parts.append(raw_desc)
        snippet = ". ".join(snippet_parts) or title
        seen_urls.add(direct_url)
        items.append(
            {
                "title": title,
                "url": direct_url,
                "pub_date": pub_date,
                "snippet": snippet,
                "domain": _extract_domain(direct_url),
                "source_type": "web",
            }
        )
        if len(items) >= max_results:
            break
    return items


async def _search_via_duckduckgo(
    client: httpx.AsyncClient,
    query: str,
    max_results: int = 6,
) -> list[dict]:
    """Веб-поиск через DuckDuckGo HTML (с резервом на Lite) и реалистичным User-Agent."""
    clean_q = re.sub(r"\s+", " ", str(query or "")).strip()
    if not clean_q or client is None or not hasattr(client, "get"):
        return []

    timeout = httpx.Timeout(WEB_SEARCH_TIMEOUT_SECONDS, connect=5.0)
    endpoints = (
        ("https://html.duckduckgo.com/html/", "https://html.duckduckgo.com/"),
        ("https://lite.duckduckgo.com/lite/", "https://lite.duckduckgo.com/"),
    )
    last_http_error: str | None = None

    for endpoint_url, referer in endpoints:
        headers = {
            **_PAGE_FETCH_HEADERS,
            "Referer": referer,
        }
        response = await client.get(
            endpoint_url,
            params={"q": clean_q},
            headers=headers,
            timeout=timeout,
            follow_redirects=True,
        )
        if response.status_code == 200:
            parsed = _parse_duckduckgo_html(response.text or "", max_results=max_results)
            if parsed:
                return parsed
            continue
        last_http_error = f"DuckDuckGo ({endpoint_url}) вернул статус HTTP {response.status_code}"
        logger.debug("%s", last_http_error)

    if last_http_error:
        logger.debug("DuckDuckGo завершился без результатов: %s", last_http_error)
    return []
