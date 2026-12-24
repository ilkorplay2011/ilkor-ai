"""Очистка, рерайт и расширение поисковых запросов, пресеты и дедупликация результатов."""

from __future__ import annotations

import asyncio
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from backend.ollama_client import post_chat_completion, strip_think_tags
from config import (
    OLLAMA_BASE_URL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NUM_CTX,
    ROUTER_MODEL,
    SEARCH_PRESETS,
    SEARCH_QUERY_REWRITE_MAX_TOKENS,
    SEARCH_QUERY_REWRITE_TIMEOUT_SECONDS,
    SEARCH_REWRITE_MODEL,
)
from backend.search.security import (
    _CJK_CHAR_RE,
    _CYRILLIC_RE,
    _extract_domain,
    _is_google_news_url,
    _trim_source_text,
    logger,
    normalize_domain,
)

_FILLER_PREFIX_RE = re.compile(
    r"^(?:"
    r"привет|здравствуй(?:те)?|дарова|добр(?:ый\s+(?:день|вечер)|ое\s+утро)|"
    r"слушай(?:те)?|эй|пожалуйста|подскажи(?:те)?|скажи(?:те)?|расскажи(?:те)?|"
    r"найди(?:те)?(?:\s+мне)?(?:\s+в\s+(?:интернете|сети))?|"
    r"поищи(?:те)?(?:\s+мне)?(?:\s+в\s+(?:интернете|сети))?|"
    r"посмотри(?:те)?(?:\s+мне)?(?:\s+в\s+(?:интернете|сети))?|"
    r"узнай(?:те)?|глянь(?:те)?|погугли(?:те)?|проверь(?:те)?|"
    r"(?:а\s+)?можешь(?:\s+ли)?\s+(?:найти|сказать|подсказать|поискать|проверить|узнать)|"
    r"не\s+мог(?:ла)?\s+бы\s+ты\s+(?:найти|сказать|подсказать|поискать|проверить)|"
    r"hey|hi|hello|please|search(?:\s+for)?|google|find(?:\s+me)?|"
    r"(?:can|could|would)\s+you(?:\s+please)?\s+(?:find|tell\s+me|search|look\s+up|check)|"
    r"tell\s+me|look\s+up|check\s+online|"
    r"გამარჯობა|გთხოვ(?:თ)?|მითხარი(?:თ)?|მოძებნე(?:თ)?"
    r")(?:\s+|[,:;\-—]+|$)",
    re.IGNORECASE,
)
_FILLER_SUFFIX_RE = re.compile(
    r"(?:[\s,;:\-—]+(?:"
    r"пожалуйста|плиз|плз|спасибо(?:\s+большое|\s+заранее)?|заранее\s+спасибо|"
    r"в\s+интернете|в\s+сети|в\s+гугле|"
    r"please|thanks(?:\s+a\s+lot|\s+in\s+advance)?|thank\s+you|online|on\s+the\s+web|"
    r"გთხოვ(?:თ)?|მადლობა"
    r"))+$",
    re.IGNORECASE,
)

_KEYWORD_SYSTEM_PROMPT = (
    "Преврати вопрос пользователя в короткий поисковый запрос из 2-4 ключевых слов "
    "без лишних слов и знаков препинания. Верни только запрос."
)
_KEYWORD_LLM_TIMEOUT_SECONDS = 8.0
_KEYWORD_MAX_WORDS = 4
_LLM_PREFIX_RE = re.compile(
    r"^(?:поисковый\s+запрос|запрос|ключевые\s+слова|search\s+query|query|keywords?)\s*[:\-—]\s*",
    re.IGNORECASE,
)
_LLM_REFUSAL_RE = re.compile(
    r"^(?:извинит|простит|я\s+не\s+могу|не\s+могу|sorry|i\s+can(?:not|'t))",
    re.IGNORECASE,
)
_TOKEN_TRIM_CHARS = ".,!?;:()[]{}\"'«»—–…/\\`"

_SEARCH_STOP_WORDS: frozenset[str] = frozenset(
    {
        # Русские местоимения, союзы, предлоги, частицы и вопросительные слова
        "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то",
        "все", "всё", "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы",
        "за", "бы", "по", "только", "ее", "её", "мне", "было", "вот", "от", "меня",
        "еще", "ещё", "нет", "о", "об", "обо", "из", "ему", "теперь", "когда",
        "даже", "ну", "вдруг", "ли", "если", "уже", "или", "ни", "быть", "был",
        "была", "были", "будет", "будут", "него", "до", "вас", "нибудь", "опять",
        "уж", "вам", "ведь", "там", "потом", "себя", "ничего", "ей", "может",
        "они", "тут", "где", "есть", "надо", "ней", "для", "мы", "тебя", "их",
        "чем", "сам", "чтоб", "без", "будто", "чего", "раз", "тоже", "себе",
        "под", "после", "кто", "зачем", "почему", "какой", "какая", "какое",
        "какие", "кого", "кому", "кем", "сколько", "такой", "такая", "такое",
        "такие", "это", "этот", "эта", "эти", "этого", "этой", "этих", "про",
        "над", "между", "через", "при", "перед", "около", "среди",
        # Разговорные слова-филлеры и общие глаголы
        "привет", "здравствуй", "здравствуйте", "пожалуйста", "подскажи",
        "подскажите", "скажи", "скажите", "расскажи", "расскажите", "объясни",
        "объясните", "найди", "найдите", "поищи", "поищите", "погугли", "погуглите",
        "проверь", "проверьте", "можешь", "можете", "помоги", "помогите",
        "знаешь", "знаете", "является", "являются", "называется", "называются",
        "работает", "работают", "сделать", "делает", "сейчас", "сегодня", "вчера",
        "завтра", "нынешний", "актуальный", "актуальная", "актуальное",
        "актуальные", "последний", "последняя", "последнее", "последние",
        "год", "года", "году", "лет", "интернете", "интернет", "сети", "сеть",
        "началась", "начался", "началось", "начались", "начинается", "начинался",
        "произошла", "произошёл", "произошел", "произошло", "случилась", "случился",
        "стартовал", "стартовала", "стартовали", "история", "хронология", "дата", "даты",
        # Английские стоп-слова и разговорные маркеры
        "a", "an", "the", "and", "or", "but", "if", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "up", "about", "into", "over", "after", "is",
        "are", "am", "was", "were", "be", "been", "being", "have", "has", "had",
        "do", "does", "did", "can", "could", "would", "should", "will", "what",
        "which", "who", "whom", "whose", "where", "when", "why", "how", "me",
        "my", "you", "your", "he", "she", "it", "its", "they", "their", "this",
        "that", "these", "those", "please", "tell", "explain", "find", "search",
        "google", "look", "currently", "now", "today", "yesterday", "tomorrow",
        "start", "started", "begin", "began", "timeline", "history", "date",
    }
)


def resolve_target_domains(
    presets: list[str] | None,
    custom_domains: list[str] | None,
) -> list[str]:
    """Объединяет домены из выбранных пресетов и пользовательского ввода."""
    seen: set[str] = set()
    result: list[str] = []

    def _add(raw_item: str) -> None:
        domain = normalize_domain(raw_item)
        if domain and domain not in seen:
            seen.add(domain)
            result.append(domain)

    for preset_id in presets or []:
        preset = SEARCH_PRESETS.get(preset_id)
        if not preset:
            continue
        for domain in preset.get("domains", []):
            _add(str(domain))

    for entry in custom_domains or []:
        for part in re.split(r"[,;\s]+", str(entry)):
            if part:
                _add(part)

    return result


def clean_search_query(raw_text: str) -> str:
    """Нормализует поисковый запрос: убирает код-блоки, вводные слова и лишние знаки препинания."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    without_code = re.sub(r"```[\s\S]*?```", " ", text)
    base = re.sub(r"\s+", " ", without_code).strip()
    if not base:
        for line in text.splitlines():
            line_stripped = line.strip()
            if line_stripped and not line_stripped.startswith("```"):
                base = re.sub(r"\s+", " ", line_stripped)
                break

    if not base:
        return ""

    light_clean = re.sub(r"[?!]{2,}", "", base)
    light_clean = re.sub(r"\.{2,}", " ", light_clean)
    light_clean = light_clean.strip(" ?!.,;:-—\"'«»()[]")
    light_clean = re.sub(r"\s+", " ", light_clean).strip()

    normalized = light_clean
    for _ in range(4):
        stripped = _FILLER_PREFIX_RE.sub("", normalized).strip(" ?!.,;:-—\"'«»")
        if stripped == normalized:
            break
        normalized = stripped

    result = normalized if normalized else light_clean
    for _ in range(3):
        stripped_tail = _FILLER_SUFFIX_RE.sub("", result).strip(" ?!.,;:-—\"'«»()[]")
        if not stripped_tail or stripped_tail == result:
            break
        result = stripped_tail
    return result[:180].strip()


def _tokenize_keywords(text: str) -> list[str]:
    """Разбивает строку на уникальные токены, сохраняя технические обозначения вроде C++23 и 3.14."""
    seen: set[str] = set()
    tokens: list[str] = []
    for raw_part in (text or "").split():
        cleaned = raw_part.strip(_TOKEN_TRIM_CHARS)
        if not cleaned or not any(ch.isalnum() for ch in cleaned):
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            tokens.append(cleaned)
    return tokens


def _extract_keywords_fallback(text: str) -> str:
    """Детерминированная запасная очистка запроса от стоп-слов до 2-4 ключевых слов."""
    cleaned = clean_search_query(text)
    if not cleaned:
        return ""
    raw_tokens = _tokenize_keywords(cleaned)
    if not raw_tokens:
        return ""
    filtered = [
        tok
        for tok in raw_tokens
        if tok.lower() not in _SEARCH_STOP_WORDS and not (len(tok) == 1 and tok.isalpha())
    ]
    selected = filtered[:_KEYWORD_MAX_WORDS] if filtered else raw_tokens[:_KEYWORD_MAX_WORDS]
    return " ".join(selected)


def _sanitize_llm_keywords(raw_reply: str) -> str:
    """Очищает короткий поисковый запрос из ответа LLM и ограничивает его 4 словами."""
    first_line = ""
    for line in (raw_reply or "").splitlines():
        stripped = line.strip()
        if stripped:
            first_line = stripped
            break
    if not first_line:
        return ""

    without_prefix = _LLM_PREFIX_RE.sub("", first_line).strip(" \t\r\n\"'«»`.,!?;:")
    normalized = re.sub(r"\s+", " ", without_prefix).strip()
    if not normalized or len(normalized) > 80 or _LLM_REFUSAL_RE.search(normalized):
        return ""

    tokens = _tokenize_keywords(normalized)
    if not tokens:
        return ""
    return " ".join(tokens[:_KEYWORD_MAX_WORDS])


async def extract_search_keywords(
    user_message: str,
    client: httpx.AsyncClient | None = None,
) -> str:
    """Превращает вопрос пользователя в короткий запрос из 2-4 ключевых слов через Ilkor AI Flash с fallback."""
    cleaned = clean_search_query(user_message)
    if not cleaned:
        return ""

    fallback = _extract_keywords_fallback(cleaned)
    payload = {
        "model": ROUTER_MODEL,
        "messages": [
            {"role": "system", "content": _KEYWORD_SYSTEM_PROMPT},
            {"role": "user", "content": cleaned},
        ],
        "stream": False,
        "keep_alive": OLLAMA_KEEP_ALIVE,
        "options": {
            "temperature": 0,
            "num_predict": 15,
            "num_ctx": OLLAMA_NUM_CTX,
        },
    }

    async def _call_ollama(active_client: httpx.AsyncClient) -> str:
        post_fn = getattr(active_client, "post", None)
        if not callable(post_fn):
            return ""
        response = await post_fn(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=httpx.Timeout(_KEYWORD_LLM_TIMEOUT_SECONDS, connect=2.5),
        )
        if response.status_code != 200:
            logger.warning(
                "Ollama (%s) вернула HTTP %s при извлечении ключевых слов; использую fallback",
                ROUTER_MODEL,
                response.status_code,
            )
            return ""
        data = response.json()
        raw_reply = str(data.get("message", {}).get("content", ""))
        return _sanitize_llm_keywords(raw_reply)

    extracted = ""
    try:
        if client is not None:
            if not callable(getattr(client, "post", None)):
                return fallback
            extracted = await _call_ollama(client)
        else:
            async with httpx.AsyncClient() as local_client:
                extracted = await _call_ollama(local_client)
    except Exception as exc:
        logger.warning(
            "Ошибка извлечения ключевых слов через %s (%s); использую fallback %r",
            ROUTER_MODEL,
            exc,
            fallback,
        )
        return fallback

    if extracted:
        logger.info(
            "Ключевые слова поиска (%s) | raw=%r -> keywords=%r",
            ROUTER_MODEL,
            cleaned,
            extracted,
        )
        return extracted

    logger.info("Ключевые слова fallback | raw=%r -> keywords=%r", cleaned, fallback)
    return fallback


def build_site_queries(base_query: str, domains: list[str]) -> list[str]:
    """Строит поисковые запросы с оператором site: для точечного поиска."""
    query = base_query.strip()
    if not query:
        return []
    if not domains:
        return [query]
    if len(domains) == 1:
        return [f"{query} site:{domains[0]}"]

    queries: list[str] = []
    chunk_size = 3
    for i in range(0, len(domains), chunk_size):
        chunk = domains[i : i + chunk_size]
        site_expr = " OR ".join(f"site:{domain}" for domain in chunk)
        queries.append(f"{query} ({site_expr})")
    return queries


def _url_matches_target_domains(
    url: str,
    domains: list[str],
    publisher_domain: str = "",
) -> bool:
    """Строго проверяет принадлежность URL (или Google News publisher) целевым доменам/поддоменам."""
    if not domains:
        return True
    url_host = normalize_domain(url)
    pub_host = normalize_domain(publisher_domain) if publisher_domain else None

    def _host_ok(host: str | None) -> bool:
        if not host:
            return False
        return any(host == d or host.endswith(f".{d}") for d in domains)

    if _host_ok(url_host):
        return True
    if url_host and (url_host == "news.google.com" or url_host.endswith(".news.google.com")):
        return _host_ok(pub_host)
    return False


def _targets_include_wikipedia(domains: list[str]) -> bool:
    """Возвращает True, если среди целевых доменов явно указана Википедия."""
    return any(d == "wikipedia.org" or d.endswith(".wikipedia.org") for d in domains)


_TRACKING_QUERY_PARAMS: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "yclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "spm",
        "_hsenc",
        "_hsmi",
        "ref_src",
        "si",
    }
)


def strip_tracking_params(url: str) -> str:
    """Удаляет трекинговые query-параметры и #fragment из URL, не меняя чистые ссылки."""
    raw = str(url or "").strip()
    if not raw or not raw.startswith(("http://", "https://")):
        return raw
    parsed = urlparse(raw)
    if not parsed.query and not parsed.fragment:
        return raw
    filtered_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_QUERY_PARAMS
    ]
    new_query = urlencode(filtered_q, doseq=True) if filtered_q else ""
    if not parsed.fragment and new_query == parsed.query:
        return raw
    return urlunparse(parsed._replace(query=new_query, fragment=""))


def canonicalize_search_url(url: str) -> str:
    """Строит канонический ключ URL для дедупликации (без www/m, трекинг-параметров, #fragment и завершающего /)."""
    cleaned = strip_tracking_params(url)
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    host = (parsed.netloc or "").lower()
    if ":" in host:
        host = host.split(":", 1)[0]
    for prefix in ("www.", "m.", "amp."):
        if host.startswith(prefix) and len(host) > len(prefix) + 3:
            host = host[len(prefix):]
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query_part = f"?{parsed.query}" if parsed.query else ""
    return f"{host}{path}{query_part}"


def _norm_dedup_tokens(text: str) -> set[str]:
    return {
        tok.lower()
        for tok in re.findall(r"[0-9A-Za-zА-Яа-яЁёა-ჰ]+", str(text or ""))
        if len(tok) >= 2
    }


def _tokens_highly_similar(a: str, b: str, threshold: float = 0.85) -> bool:
    norm_a = re.sub(r"\s+", " ", str(a or "")).strip().lower()
    norm_b = re.sub(r"\s+", " ", str(b or "")).strip().lower()
    if not norm_a or not norm_b:
        return False
    if norm_a == norm_b:
        return True
    toks_a = _norm_dedup_tokens(norm_a)
    toks_b = _norm_dedup_tokens(norm_b)
    if len(toks_a) < 3 or len(toks_b) < 3:
        return False
    union_len = len(toks_a | toks_b)
    if union_len == 0:
        return False
    return (len(toks_a & toks_b) / union_len) >= threshold


def deduplicate_search_items(items: list[dict]) -> list[dict]:
    """Удаляет дубли по каноническому URL и синдицированные дубли с близкими заголовком и сниппетом."""
    deduped: list[dict] = []
    seen_urls: set[str] = set()
    accepted_meta: list[tuple[str, str]] = []

    for item in items or []:
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("url") or "").strip()
        is_gnews = _is_google_news_url(raw_url, str(item.get("domain") or ""))
        clean_url = raw_url if is_gnews else strip_tracking_params(raw_url)
        url_key = canonicalize_search_url(clean_url) if clean_url else ""
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        snippet = re.sub(r"\s+", " ", str(item.get("snippet") or "")).strip()
        dedup_key = url_key or title.lower()
        if not dedup_key or dedup_key in seen_urls:
            continue

        is_syndicated_dup = False
        if title and len(snippet) >= 40:
            for prev_title, prev_snippet in accepted_meta:
                if _tokens_highly_similar(title, prev_title) and _tokens_highly_similar(
                    snippet, prev_snippet
                ):
                    is_syndicated_dup = True
                    break
        if is_syndicated_dup:
            continue

        seen_urls.add(dedup_key)
        copy_item = dict(item)
        if clean_url:
            copy_item["url"] = clean_url
            if not copy_item.get("domain"):
                copy_item["domain"] = _extract_domain(clean_url)
        deduped.append(copy_item)
        if title and len(snippet) >= 40:
            accepted_meta.append((title, snippet))

    return deduped


def _merge_search_items(
    wiki_items: list[dict],
    news_items: list[dict],
    web_items: list[dict] | None = None,
    *,
    wiki_limit: int = 2,
    news_limit: int = 4,
    total_limit: int | None = None,
) -> list[dict]:
    """Объединяет выжимки Wikipedia, прямые веб-результаты DuckDuckGo и (в запас) Google News RSS без дублей URL и сниппетов."""
    merged: list[dict] = []
    seen_urls: set[str] = set()
    accepted_meta: list[tuple[str, str]] = []

    def _add_batch(batch: list[dict], limit: int | None = None) -> None:
        taken = 0
        for item in batch:
            if limit is not None and taken >= limit:
                break
            if total_limit is not None and len(merged) >= total_limit:
                break
            raw_url = str(item.get("url") or "").strip()
            is_gnews = _is_google_news_url(raw_url, str(item.get("domain") or ""))
            clean_url = raw_url if is_gnews else strip_tracking_params(raw_url)
            title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
            snippet = re.sub(r"\s+", " ", str(item.get("snippet") or "")).strip()
            key = canonicalize_search_url(clean_url) or title.lower()
            if not key or key in seen_urls:
                continue
            if title and len(snippet) >= 40 and any(
                _tokens_highly_similar(title, pt) and _tokens_highly_similar(snippet, ps)
                for pt, ps in accepted_meta
            ):
                continue
            seen_urls.add(key)
            copy_item = dict(item)
            if clean_url:
                copy_item["url"] = clean_url
            merged.append(copy_item)
            if title and len(snippet) >= 40:
                accepted_meta.append((title, snippet))
            taken += 1

    _add_batch(wiki_items, wiki_limit)
    if web_items:
        _add_batch(web_items, None)
    _add_batch(news_items, news_limit)

    return merged


_QUERY_REWRITE_SYSTEM_PROMPT = (
    "Ты переформулируешь запрос пользователя в короткие ключевые поисковые запросы для веб-поиска. "
    "Учитывай последние сообщения диалога, чтобы раскрыть местоимения и контекст ('он', 'она', 'эта война', 'там', 'этот проект', 'второй вариант'). "
    "Если в последнем вопросе есть ссылки на прошлый контекст («эта война», «он», «она», «там», «тогда», «когда это началось»), "
    "ОБЯЗАТЕЛЬНО восстанови главный объект, участников и год из предыдущих реплик диалога, чтобы поисковый запрос был полностью самодостаточным "
    "(например: из истории про войну США и Ирана 2026 + вопроса «эта война велась промежутками?» -> "
    "«война США и Ирана 2026 ход боевых действий перемирие»).\n"
    "Сформируй ровно 2 разных по углу поисковых запроса — каждый с новой строки:\n"
    "1) Первая строка — фактологический/обзорный запрос на языке пользователя; если в вопросе спрашивается о времени или истории "
    "(«когда», «дата», «началась», «начался», «история», «хронология» / «when», «date», «started», «history», «timeline»), "
    "добавь уточнение вроде «дата начала хронология» (для русского) или «start date timeline» (для английского).\n"
    "2) Вторая строка — уточняющий поисковый запрос с другого ракурса или короткий запрос на английском языке "
    "для международных событий, науки и программирования, если на русском мало первоисточников.\n"
    "3) Если вопрос фактологический или касается должности/персоны («кто», «что», «когда», «сколько», «who is», «current», «head of», «minister», «secretary»), "
    "ОБЯЗАТЕЛЬНО сохрани точную ключевую сущность/должность/страну из вопроса и добавь точные маркеры должности и имени "
    "(например: «who is current US Secretary of War Defense name» / «действующий министр обороны войны США имя»), "
    "НЕ подменяя запрос общими новостными фразами.\n"
    "Убери приветствия и вводные слова. НИКОГДА не добавляй оператор site: и не вставляй китайские/японские иероглифы "
    "или слова из чужих алфавитов. Только сами запросы: без нумерации, буллитов, кавычек и пояснений."
)

_FACTUAL_QUERY_RE = re.compile(
    r"\b(?:кто|что|когда|сколько|who\s+is|who\s+was|what\s+is|when\s+was|when\s+did|"
    r"how\s+many|how\s+much|current|incumbent|head\s+of|chief\s+of|minister|secretary|"
    r"president|prime\s+minister|chancellor|ceo|director|"
    r"м?инистр\w*|глав(?:а|ы|е|у|ой|ою)|президент\w*|премьер\w*|директор\w*|руководител\w*|действующ\w*|нынешн\w*)\b",
    re.IGNORECASE,
)

_OFFICEHOLDER_ROLE_RE = re.compile(
    r"\b(?:minister|secretary|head\s+of|chief\s+of|president|prime\s+minister|chancellor|ceo|director|governor|mayor|"
    r"м?инистр\w*|глав(?:а|ы|е|у|ой|ою)|президент\w*|премьер\w*|руководител\w*|директор\w*|госсекретар\w*|губернатор\w*|мэр\w*|пентагон\w*)\b",
    re.IGNORECASE,
)

_PERSON_OFFICE_QUERY_RE = re.compile(
    r"\b(?:кто|who\s+is|current|incumbent|head\s+of|chief\s+of|minister|secretary|м?инистр\w*|глав(?:а|ы|е|у|ой|ою)|президент\w*|премьер\w*)\b",
    re.IGNORECASE,
)

_US_DEFENSE_WAR_MINISTER_RE = re.compile(
    r"(?:\b(?:м?инистр\w*|глав(?:а|ы|е|у|ой|ою))\s+(?:оборон\w*|войн\w*)\s+(?:сша|америк\w*)\b|"
    r"\b(?:сша|америк\w*)\s+(?:м?инистр\w*|глав(?:а|ы|е|у|ой|ою))\s+(?:оборон\w*|войн\w*)\b)",
    re.IGNORECASE,
)

_TYPO_MINISTER_RE = re.compile(r"\bинистр(\w*)", re.IGNORECASE)


def is_factual_search_query(user_query: str) -> bool:
    """Возвращает True для фактологических и вопросительных запросов (кто/что/когда/сколько/должности)."""
    return bool(_FACTUAL_QUERY_RE.search(str(user_query or "").strip()))


def is_officeholder_search_query(user_query: str) -> bool:
    """Возвращает True для запросов о действующем лице на конкретной должности (министр/глава/secretary/head of)."""
    text = str(user_query or "").strip()
    if not text:
        return False
    return bool(_OFFICEHOLDER_ROLE_RE.search(text) and _PERSON_OFFICE_QUERY_RE.search(text))

_ENCYCLOPEDIA_STRONG_RE = re.compile(
    r"\b(кто\s+так\w*|кто\s+президент\w*|кто\s+глав\w*|кто\s+премьер\w*|что\s+такое|что\s+означа\w*|определени\w*|биографи\w*|"
    r"who\s+is|who\s+was|what\s+is|biography|definition)\b",
    re.IGNORECASE,
)

_EVENT_NEWS_RE = re.compile(
    r"\b(войн\w*|конфликт\w*|кризис\w*|событи\w*|произошл\w*|происходит|случил\w*|новост\w*|обострен\w*|"
    r"атак\w*|удар\w*|санкци\w*|переговор\w*|экономик\w*|ситуаци\w*|выбор\w*|"
    r"war|conflict|crisis|happened|events|news|strikes?|sanctions|talks|economy|2025|2026)\b",
    re.IGNORECASE,
)

_CONFLICT_OR_EVENT_MARKER_RE = re.compile(
    r"\b(войн\w*|конфликт\w*|кризис\w*|событи\w*|произошл\w*|происходит|случил\w*|новост\w*|обострен\w*|атак\w*|удар\w*|"
    r"war|conflict|crisis|happened|events|news|strikes?)\b",
    re.IGNORECASE,
)

_RU_EN_WORLD_KEYWORD_MAP: dict[str, str] = {
    "сша": "US",
    "америка": "US",
    "америки": "US",
    "америкой": "US",
    "иран": "Iran",
    "ирана": "Iran",
    "иране": "Iran",
    "ирану": "Iran",
    "ираном": "Iran",
    "израиль": "Israel",
    "израиля": "Israel",
    "израилем": "Israel",
    "россия": "Russia",
    "россии": "Russia",
    "россией": "Russia",
    "украина": "Ukraine",
    "украины": "Ukraine",
    "украине": "Ukraine",
    "китай": "China",
    "китая": "China",
    "китаем": "China",
    "европа": "Europe",
    "европы": "Europe",
    "война": "war",
    "войны": "war",
    "войне": "war",
    "оборона": "defense",
    "обороны": "defense",
    "министр": "minister",
    "министра": "minister",
    "министром": "minister",
    "инистр": "minister",
    "инистра": "minister",
    "инистром": "minister",
    "глава": "head",
    "главы": "head",
    "пентагон": "Pentagon",
    "пентагона": "Pentagon",
    "президент": "president",
    "президента": "president",
    "премьер": "prime minister",
    "госсекретарь": "Secretary of State",
    "секретарь": "secretary",
    "директор": "director",
    "руководитель": "head",
    "конфликт": "conflict",
    "конфликта": "conflict",
    "конфликте": "conflict",
    "кризис": "crisis",
    "кризиса": "crisis",
    "удар": "strike",
    "удары": "strikes",
    "атака": "attack",
    "переговоры": "talks",
    "санкции": "sanctions",
    "нефть": "oil",
    "экономика": "economy",
    "экономики": "economy",
    "выборы": "elections",
    "события": "events",
    "новости": "news",
}


_CONCEPTUAL_TECH_RE = re.compile(
    r"\b(как\s+устроен\w*|как\s+работа\w*|принцип\s+работы|how\s+does|how\s+it\s+works)\b",
    re.IGNORECASE,
)


def _classify_search_intent(user_query: str) -> str:
    """Разделяет запросы на новостные ('news'), энциклопедические ('encyclopedia') и смешанные ('hybrid')."""
    text = (user_query or "").strip()
    if not text:
        return "hybrid"
    has_encyclopedia = bool(_ENCYCLOPEDIA_STRONG_RE.search(text))
    has_news = bool(_EVENT_NEWS_RE.search(text))
    has_conflict_or_event = bool(_CONFLICT_OR_EVENT_MARKER_RE.search(text))
    has_conceptual = bool(_CONCEPTUAL_TECH_RE.search(text))

    if has_conceptual and not has_conflict_or_event:
        return "hybrid"
    if has_news and (not has_encyclopedia or has_conflict_or_event):
        return "news"
    if has_encyclopedia:
        return "encyclopedia"
    return "hybrid"


def _clean_english_search_keywords(text: str) -> str:
    """Удаляет английские вопросительные и служебные стоп-слова, оставляя ключевые сущности."""
    tokens = _tokenize_keywords(clean_search_query(text))
    filtered = [
        tok
        for tok in tokens
        if tok.lower() not in _SEARCH_STOP_WORDS and not (len(tok) == 1 and tok.isalpha())
    ]
    selected = filtered[:6] if filtered else tokens[:6]
    return " ".join(selected)


def _build_english_world_query(
    ru_query: str,
    rewritten_queries: list[str],
    fallback_clean: str,
) -> str | None:
    """Формирует компактный англоязычный запрос (без вопросительных слов) для Wikipedia EN и ленты новостей."""
    source_text = " ".join(part for part in (ru_query, fallback_clean) if part).strip()
    if _US_DEFENSE_WAR_MINISTER_RE.search(source_text):
        return "US Secretary of Defense"

    for candidate in rewritten_queries:
        clean_cand = (candidate or "").strip()
        if clean_cand and not _CYRILLIC_RE.search(clean_cand):
            cleaned_en = _clean_english_search_keywords(clean_cand)
            return cleaned_en or clean_cand

    tokens = re.findall(r"[0-9A-Za-zА-Яа-яЁё+-]+", source_text)
    en_tokens: list[str] = []
    seen_en: set[str] = set()
    for tok in tokens:
        low = tok.lower()
        mapped = _RU_EN_WORLD_KEYWORD_MAP.get(low)
        chosen: str | None = None
        if mapped:
            chosen = mapped
        elif re.fullmatch(r"[0-9A-Za-z.+-]+", tok):
            chosen = tok
        if chosen and chosen.lower() not in seen_en:
            seen_en.add(chosen.lower())
            en_tokens.append(chosen)
    if len(en_tokens) >= 2:
        return " ".join(en_tokens[:6])
    return None


_SEARCH_BLOCK_STRIP_RE = re.compile(
    r"<(?:search_results|image_analysis)>[\s\S]*?</(?:search_results|image_analysis)>",
    re.IGNORECASE,
)
_INJECTED_PREAMBLE_RE = re.compile(
    r"\[Актуальная дата сервера:[^\]]*\][\s\S]*?(?:Вопрос пользователя:\s*|$)",
    re.IGNORECASE,
)
_FOLLOWUP_REF_RE = re.compile(
    r"\b(?:это|эта|этот|эти|этого|этой|этим|этих|он|она|оно|они|его|её|их|там|туда|оттуда|тогда|ней|нем|нём|"
    r"у\s+него|у\s+неё|у\s+них|про\s+него|про\s+неё|про\s+это|об\s+этом|"
    r"а\s+что\s+насч[её]т|а\s+сколько|а\s+когда|а\s+где|а\s+кто|а\s+почему|"
    r"it|this|that|these|those|he|she|they|there|then|what\s+about|how\s+about|"
    r"ის|ამ|მას|იქ)\b",
    re.IGNORECASE,
)
_GENERIC_SEARCH_WORDS: frozenset[str] = frozenset(
    {
        "война", "войны", "войне", "войну", "конфликт", "конфликта", "конфликте",
        "история", "истории", "событие", "события", "событий", "проблема", "вопрос",
        "тема", "проект", "вариант", "ситуация", "ситуации", "кризис", "процесс",
        "время", "период", "длилась", "длился", "длились", "велась", "велся",
        "велись", "промежутками", "перерывами", "все", "всё", "долго", "сколько",
        "war", "conflict", "history", "event", "events", "situation", "crisis",
        "timeline", "overview", "details", "update", "updates", "lasted", "long",
    }
)


def clean_dialog_message_for_rewrite(raw_content: str) -> str:
    """Очищает реплику диалога от <think>, <search_results>, <image_analysis> и служебных инструкций."""
    text = strip_think_tags(str(raw_content or ""))
    text = _SEARCH_BLOCK_STRIP_RE.sub(" ", text)
    text = _INJECTED_PREAMBLE_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _format_recent_dialog_for_rewrite(dialog_history: list[dict] | None) -> str:
    """Форматирует последние 1–2 хода (до 4 сообщений) диалога без <think>/<search_results>."""
    if not dialog_history:
        return ""
    turns = [
        item
        for item in dialog_history
        if item.get("role") in {"user", "assistant"} and str(item.get("content") or "").strip()
    ]
    recent = turns[-4:]
    lines: list[str] = []
    for msg in recent:
        role_label = "Пользователь" if msg.get("role") == "user" else "Ассистент"
        cleaned = clean_dialog_message_for_rewrite(str(msg.get("content") or ""))
        snippet = _trim_source_text(cleaned, 240)
        if snippet:
            lines.append(f"{role_label}: {snippet}")
    return "\n".join(lines)


def _extract_history_entity_tokens(
    dialog_history: list[dict] | None,
    *,
    limit: int = 4,
) -> list[str]:
    """Извлекает ключевые объекты (страны, имена, сущности, годы) из предыдущих реплик пользователя."""
    if not dialog_history:
        return []
    user_msgs = [
        clean_dialog_message_for_rewrite(str(m.get("content") or ""))
        for m in dialog_history
        if m.get("role") == "user"
    ]
    user_msgs = [msg for msg in user_msgs if msg]
    if not user_msgs:
        user_msgs = [
            clean_dialog_message_for_rewrite(str(m.get("content") or ""))
            for m in dialog_history
            if m.get("role") == "assistant"
        ]
        user_msgs = [msg for msg in user_msgs if msg]

    tokens: list[str] = []
    seen: set[str] = set()
    for msg in reversed(user_msgs[-3:]):
        for tok in _tokenize_keywords(clean_search_query(msg)):
            low = tok.lower()
            if (
                low in _SEARCH_STOP_WORDS
                or low in _GENERIC_SEARCH_WORDS
                or (len(tok) == 1 and tok.isalpha())
            ):
                continue
            if low not in seen:
                seen.add(low)
                tokens.append(tok)
                if len(tokens) >= limit:
                    return tokens
    return tokens


def _to_english_entity_tokens(entity_tokens: list[str]) -> list[str]:
    """Переводит ключевые сущности истории в латиницу при необходимости для англоязычного запроса."""
    en_tokens: list[str] = []
    seen: set[str] = set()
    for tok in entity_tokens:
        low = tok.lower()
        chosen = _RU_EN_WORLD_KEYWORD_MAP.get(low)
        if not chosen and re.fullmatch(r"[0-9A-Za-z.+-]+", tok):
            chosen = tok
        if chosen and chosen.lower() not in seen:
            seen.add(chosen.lower())
            en_tokens.append(chosen)
    return en_tokens


def _entity_present_in_tokens(entity_tok: str, cand_lowers: set[str]) -> bool:
    """Проверяет наличие ключевой сущности (с учётом падежных основ вроде иран/ирана и US/США)."""
    low = entity_tok.lower()
    if low in cand_lowers:
        return True
    mapped_en = _RU_EN_WORLD_KEYWORD_MAP.get(low)
    if mapped_en and mapped_en.lower() in cand_lowers:
        return True
    if len(low) >= 4:
        stem = low[:-1]
        if any(c.startswith(stem) or low.startswith(c[:4]) for c in cand_lowers if len(c) >= 4):
            return True
    return False


def _reinforce_followup_queries_with_history(
    queries: list[str],
    user_query: str,
    dialog_history: list[dict] | None,
) -> list[str]:
    """Гарантирует наличие ключевых сущностей и года из истории во всех переформулированных запросах."""
    entity_tokens = _extract_history_entity_tokens(dialog_history, limit=4)
    if not entity_tokens or not queries:
        return queries

    core_entities = entity_tokens[:3]
    en_entity_tokens = _to_english_entity_tokens(core_entities)
    has_followup_ref = bool(_FOLLOWUP_REF_RE.search(user_query or ""))
    user_specific = [
        tok
        for tok in _tokenize_keywords(clean_search_query(user_query))
        if tok.lower() not in _SEARCH_STOP_WORDS
        and tok.lower() not in _GENERIC_SEARCH_WORDS
        and not (len(tok) == 1 and tok.isalpha())
    ]
    user_lacks_entities = has_followup_ref or len(user_specific) == 0

    reinforced: list[str] = []
    for candidate in queries:
        cand_tokens = _tokenize_keywords(candidate)
        cand_lowers = {tok.lower() for tok in cand_tokens}
        specific_tokens = [
            tok
            for tok in cand_tokens
            if tok.lower() not in _SEARCH_STOP_WORDS and tok.lower() not in _GENERIC_SEARCH_WORDS
        ]
        is_latin_cand = bool(cand_tokens) and not _CYRILLIC_RE.search(candidate)
        target_entities = (
            en_entity_tokens
            if (is_latin_cand and en_entity_tokens)
            else core_entities
        )
        missing_entities = [
            ent for ent in target_entities if not _entity_present_in_tokens(ent, cand_lowers)
        ]
        is_too_generic = len(specific_tokens) == 0 or (
            len(specific_tokens) <= 1 and len(missing_entities) == len(target_entities)
        )

        if not missing_entities or (not is_too_generic and not user_lacks_entities):
            reinforced.append(candidate)
            continue

        meaningful_cand = [
            tok
            for tok in cand_tokens
            if tok.lower() not in _SEARCH_STOP_WORDS and not _FOLLOWUP_REF_RE.fullmatch(tok)
        ]
        if not meaningful_cand:
            meaningful_cand = cand_tokens[:2]

        merged_tokens: list[str] = []
        seen_merged: set[str] = set()
        seed_tokens = (
            [*missing_entities, *meaningful_cand]
            if is_too_generic
            else [*meaningful_cand, *missing_entities]
        )
        for tok in seed_tokens:
            low = tok.lower()
            if low not in seen_merged:
                seen_merged.add(low)
                merged_tokens.append(tok)
        reinforced.append(" ".join(merged_tokens)[:180].strip())

    return reinforced


def _extract_factual_entity_tokens(user_query: str, *, limit: int = 5) -> list[str]:
    """Извлекает ключевые сущности/должности из фактологического запроса пользователя без потери слов вроде 'министр'/'войны'."""
    cleaned = _TYPO_MINISTER_RE.sub(r"министр\1", clean_search_query(user_query))
    tokens: list[str] = []
    seen: set[str] = set()
    for tok in _tokenize_keywords(cleaned):
        low = tok.lower()
        if low in _SEARCH_STOP_WORDS or (len(tok) == 1 and tok.isalpha()):
            continue
        if low not in seen:
            seen.add(low)
            tokens.append(tok)
            if len(tokens) >= limit:
                break
    return tokens


def _has_officeholder_marker(query: str, *, is_latin: bool) -> bool:
    low = str(query or "").lower()
    if is_latin:
        return bool(
            re.search(r"\bwho\s+is\s+current\b", low)
            and re.search(r"\b(?:name|biography|incumbent)\b", low)
        )
    return bool(
        re.search(r"\b(?:действующ\w*|нынешн\w*)\b", low)
        and re.search(r"\b(?:имя|фамили\w*|биографи\w*|кто)\b", low)
    )


def _reinforce_factual_queries(
    queries: list[str],
    user_query: str,
    *,
    max_queries: int = 2,
) -> list[str]:
    """Сохраняет ключевые сущности в фактологических запросах и добавляет маркеры должности/персоны."""
    if not queries or not is_factual_search_query(user_query):
        return queries

    user_entities = _extract_factual_entity_tokens(user_query, limit=5)
    if not user_entities:
        return queries

    is_officeholder = is_officeholder_search_query(user_query)
    is_us_defense_war = bool(_US_DEFENSE_WAR_MINISTER_RE.search(str(user_query or "")))
    us_defense_en_query = "US Secretary of Defense incumbent"
    en_entities = (
        ["US", "Secretary", "of", "Defense", "incumbent"]
        if is_us_defense_war
        else _to_english_entity_tokens(user_entities)
    )
    reinforced: list[str] = []
    seen_out: set[str] = set()

    for candidate in queries:
        cand_clean = _TYPO_MINISTER_RE.sub(r"министр\1", str(candidate or "").strip())
        if not cand_clean:
            continue
        cand_tokens = _tokenize_keywords(cand_clean)
        cand_lowers = {tok.lower() for tok in cand_tokens}
        is_latin_cand = bool(cand_tokens) and not _CYRILLIC_RE.search(cand_clean)
        if is_latin_cand:
            target_entities = en_entities
        else:
            target_entities = user_entities
        missing_entities = [
            ent for ent in target_entities if not _entity_present_in_tokens(ent, cand_lowers)
        ]

        updated = cand_clean
        if is_us_defense_war and is_latin_cand:
            updated = us_defense_en_query
        # Восстанавливаем утерянную ключевую сущность (для должностей — при потере любой ключевой сущности; для прочих — только если потеряны все сущности)
        elif target_entities and missing_entities and (
            (is_officeholder and len(missing_entities) >= 1)
            or (not is_officeholder and len(missing_entities) == len(target_entities))
        ):
            entity_core = " ".join(target_entities)
            if is_officeholder:
                if is_latin_cand:
                    updated = f"who is current {entity_core} name"
                else:
                    updated = f"действующий {entity_core} имя"
            else:
                merged_toks: list[str] = []
                seen_m: set[str] = set()
                for tok in [*missing_entities, *cand_tokens]:
                    low = tok.lower()
                    if low not in seen_m:
                        seen_m.add(low)
                        merged_toks.append(tok)
                updated = " ".join(merged_toks)[:180].strip()
        elif is_officeholder and not _has_officeholder_marker(updated, is_latin=is_latin_cand):
            if is_latin_cand:
                core = re.sub(
                    r"^(?:who\s+is\s+)?(?:the\s+)?(?:current\s+)?",
                    "",
                    updated,
                    flags=re.IGNORECASE,
                ).strip()
                core = re.sub(r"\bname\b$", "", core, flags=re.IGNORECASE).strip()
                updated = f"who is current {core or updated} name"
            else:
                core = re.sub(r"^(?:кто\s+)?(?:сейчас\s+)?(?:действующий\s+)?", "", updated, flags=re.IGNORECASE).strip()
                updated = f"действующий {core or updated} имя"

        updated = re.sub(r"\s+", " ", updated).strip()[:180]
        if updated and updated.lower() not in seen_out:
            seen_out.add(updated.lower())
            reinforced.append(updated)

    # Для запросов о должности/персоне гарантируем наличие англоязычного точного запроса
    if is_officeholder and len(reinforced) < max_queries and en_entities:
        en_query = (
            us_defense_en_query
            if is_us_defense_war
            else f"who is current {' '.join(en_entities)} name"
        )
        if en_query.lower() not in seen_out:
            reinforced.append(en_query[:180].strip())

    return reinforced[:max_queries]


def _parse_rewritten_queries(
    raw_text: str,
    max_queries: int,
    *,
    allow_cjk: bool = False,
) -> list[str]:
    """Разбирает 1–2 строки поисковых запросов из ответа Ilkor AI 1.5 Flash-Lite."""
    cleaned_raw = strip_think_tags(raw_text or "")
    results: list[str] = []
    seen: set[str] = set()
    for line in cleaned_raw.splitlines():
        candidate = line.strip()
        candidate = re.sub(r"^(?:[-*•]+|\d+[.)])\s*", "", candidate)
        candidate = _LLM_PREFIX_RE.sub("", candidate).strip()
        candidate = re.sub(r"^['\"«»`]+|['\"«»`]+$", "", candidate).strip()
        candidate = re.sub(r"\bsite:\S+", "", candidate, flags=re.IGNORECASE).strip()
        if not allow_cjk:
            candidate = _CJK_CHAR_RE.sub("", candidate).strip()
        candidate = clean_search_query(candidate)
        if not candidate or len(candidate) < 2:
            continue
        key = candidate.lower()
        if key in seen:
            continue
        seen.add(key)
        results.append(candidate)
        if len(results) >= max_queries:
            break
    return results


async def rewrite_search_queries(
    client: httpx.AsyncClient | None,
    user_query: str,
    dialog_history: list[dict] | None = None,
    *,
    max_queries: int = 2,
    target_domains: list[str] | None = None,
) -> list[str]:
    """Переформулирует вопрос + последние 1–2 хода диалога в 1–2 точных запроса через Ilkor AI 1.5 Flash-Lite."""
    fallback = clean_search_query(user_query)
    if client is None or not hasattr(client, "post"):
        base_list = [fallback] if fallback else []
        reinforced = _reinforce_followup_queries_with_history(base_list, user_query, dialog_history)
        return _reinforce_factual_queries(reinforced, user_query, max_queries=max_queries)

    history_block = _format_recent_dialog_for_rewrite(dialog_history)
    prompt_parts: list[str] = []
    if history_block:
        prompt_parts.append(f"Последние сообщения диалога:\n{history_block}")
    if target_domains:
        prompt_parts.append(f"Целевые сайты (не пиши site: сам): {', '.join(target_domains[:5])}")
    prompt_parts.append(f"Текущий вопрос пользователя:\n{(user_query or '').strip()}")
    allow_cjk = bool(_CJK_CHAR_RE.search(user_query or ""))

    try:
        data = await post_chat_completion(
            client,
            SEARCH_REWRITE_MODEL,
            [
                {"role": "system", "content": _QUERY_REWRITE_SYSTEM_PROMPT},
                {"role": "user", "content": "\n\n".join(prompt_parts)},
            ],
            temperature=0.0,
            num_predict=SEARCH_QUERY_REWRITE_MAX_TOKENS,
            timeout_seconds=SEARCH_QUERY_REWRITE_TIMEOUT_SECONDS,
            think=False,
        )
        raw_reply = str(data.get("message", {}).get("content", ""))
        parsed = _parse_rewritten_queries(raw_reply, max_queries=max_queries, allow_cjk=allow_cjk)
        if parsed:
            reinforced = _reinforce_followup_queries_with_history(parsed, user_query, dialog_history)
            return _reinforce_factual_queries(reinforced, user_query, max_queries=max_queries)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.debug("Query rewriting fallback на детерминированный запрос (%s)", exc)

    base_list = [fallback] if fallback else []
    reinforced = _reinforce_followup_queries_with_history(base_list, user_query, dialog_history)
    return _reinforce_factual_queries(reinforced, user_query, max_queries=max_queries)
