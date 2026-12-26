"""Проверка URL, SSRF-фильтры, безопасная загрузка страниц и очистка HTML/текста."""

from __future__ import annotations

import asyncio
import html
import ipaddress
import logging
import re
import socket
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

try:
    import trafilatura
except ImportError:  # pragma: no cover - fallback на случай отсутствия пакета в окружении
    trafilatura = None  # type: ignore[assignment]

from config import (
    SEARCH_MAX_CHARS_PER_SOURCE,
    SEARCH_PAGE_FETCH_TIMEOUT_SECONDS,
)

logger = logging.getLogger("ilkor.search")


def _get_trafilatura():
    """Возвращает модуль trafilatura с учётом monkeypatch на фасаде backend.web_search."""
    facade = sys.modules.get("backend.web_search")
    if facade is not None and hasattr(facade, "trafilatura"):
        return getattr(facade, "trafilatura")
    return trafilatura


_DOMAIN_PATTERN = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$"
)
_WIKI_HEADERS = {
    "User-Agent": "IlkorAI/1.0",
}
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
_CJK_CHAR_RE = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]"
)
SEARCH_MIN_EXTRACTED_PAGE_CHARS = 400
SEARCH_MIN_SOURCE_TEXT_CHARS = 50
SEARCH_FACTUAL_TOP_PAGES_TO_FETCH = 5
SEARCH_FACTUAL_MAX_CHARS_PER_SOURCE = 720
_WIKI_EXTRACT_MAX_CHARS = 2500

_INTERNAL_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
_INTERNAL_EXACT_HOSTS = frozenset(
    {"localhost", "ip6-localhost", "ip6-loopback", "metadata.google.internal", "metadata"}
)
_MAX_RSS_XML_CHARS = 1_000_000
_MAX_PAGE_HTML_CHARS = 600_000
_MAX_PAGE_CONTENT_LENGTH_BYTES = 2 * 1024 * 1024
_ALLOWED_EXTERNAL_PORTS = frozenset({80, 443})
_MAX_PAGE_REDIRECT_HOPS = 3
_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_OBFUSCATED_IP_LABEL_RE = re.compile(r"^(?:0x[0-9a-f]+|\d+)$", re.IGNORECASE)
_XML_ENTITY_DECL_RE = re.compile(r"<!ENTITY\b", re.IGNORECASE)


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Проверяет, что IP-адрес является публично маршрутизируемым (не loopback/private/link-local/reserved)."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return bool(
        ip_obj.is_global
        and not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        )
    )


def _is_obfuscated_ip_host(host: str) -> bool:
    """Обнаруживает hex/octal/integer-записи IP-адресов (0x7f000001, 2130706433, 0177.0.0.1, 0x7f.0.0.1)."""
    labels = [part for part in host.split(".") if part != ""]
    if not labels:
        return True
    return all(bool(_OBFUSCATED_IP_LABEL_RE.match(label)) for label in labels)


def _is_safe_external_url(raw_url: str) -> bool:
    """Блокирует SSRF-обращения к loopback, приватным, link-local, metadata, нестандартным портам и hex/int IP."""
    try:
        parsed = urlparse(str(raw_url or "").strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None and port not in _ALLOWED_EXTERNAL_PORTS:
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host in _INTERNAL_EXACT_HOSTS or host.endswith(_INTERNAL_HOST_SUFFIXES):
        return False
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        if _is_obfuscated_ip_host(host):
            return False
        return True
    return _is_public_ip(ip_obj)


async def _is_safe_external_url_with_dns(
    raw_url: str,
    *,
    fail_closed_on_dns_error: bool = True,
) -> bool:
    """Проверяет URL статически, а затем резолвит все A/AAAA записи и валидирует каждый IP."""
    if not _is_safe_external_url(raw_url):
        return False
    parsed = urlparse(str(raw_url or "").strip())
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addrinfos = await asyncio.to_thread(
            socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM
        )
    except OSError:
        return not fail_closed_on_dns_error

    if not addrinfos:
        return False
    for info in addrinfos:
        sockaddr = info[4]
        if not sockaddr:
            return False
        raw_ip = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            return False
        if not _is_public_ip(ip_obj):
            return False
    return True


def _parse_rss_xml_safe(raw_xml: str) -> ET.Element:
    """Безопасно разбирает RSS/XML с защитой от переполнения памяти и XML Entity Expansion."""
    xml_text = (raw_xml or "")[:_MAX_RSS_XML_CHARS]
    if _XML_ENTITY_DECL_RE.search(xml_text):
        raise ValueError("Forbidden XML ENTITY declaration in RSS feed")
    return ET.fromstring(xml_text)


def normalize_domain(raw: str) -> str | None:
    """Очищает и валидирует доменное имя для оператора site:."""
    value = (raw or "").strip().lower()
    value = re.sub(r"^site:\s*", "", value, flags=re.IGNORECASE).strip()
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        value = urlparse(value).netloc or ""
    value = value.split("/")[0].split("?")[0].split("#")[0].split(":")[0]
    if value.startswith("www."):
        value = value[4:]
    if not value or not _DOMAIN_PATTERN.match(value):
        return None
    if not _is_safe_external_url(f"https://{value}"):
        return None
    return value


def _extract_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc


def _strip_html(raw_html: str) -> str:
    without_tags = _HTML_TAG_RE.sub(" ", raw_html or "")
    unescaped = html.unescape(without_tags)
    return re.sub(r"\s+", " ", unescaped).strip()


def _is_google_news_url(url: str, domain: str = "") -> bool:
    """Возвращает True для JS-редиректов Google News (news.google.com)."""
    for candidate in (url, domain):
        host = normalize_domain(candidate)
        if host and (host == "news.google.com" or host.endswith(".news.google.com")):
            return True
    return False

_VOID_HTML_TAGS: frozenset[str] = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)


_BINARY_EXT_RE = re.compile(
    r"\.(?:pdf|png|jpe?g|gif|webp|svg|ico|zip|tar|gz|rar|7z|mp3|mp4|avi|mov|exe|dmg|apk)(?:$|\?)",
    re.IGNORECASE,
)
_BOT_BLOCK_RE = re.compile(
    r"(?:enable\s+javascript\s+and\s+cookies|checking\s+your\s+browser|cf-browser-verification|"
    r"please\s+turn\s+on\s+javascript|just\s+a\s+moment\.\.\.|verify\s+you\s+are\s+human)",
    re.IGNORECASE,
)
_PAGE_FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}
_HTML_SCRIPT_STYLE_RE = re.compile(
    r"<(?:script|style|noscript|svg)[^>]*>.*?</(?:script|style|noscript|svg)>",
    re.IGNORECASE | re.DOTALL,
)
_JINA_META_LINE_RE = re.compile(
    r"^(?:Title|URL Source|Published Time|Markdown Content):\s*",
    re.IGNORECASE,
)


def _trim_source_text(text: str, max_chars: int) -> str:
    """Обрезает извлечённый текст страницы по границе слова для экономии контекста."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if max_chars <= 0:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 24:
        return cleaned[:max_chars].rstrip()
    cut = cleaned[: max_chars - 1]
    last_space = cut.rfind(" ")
    if last_space > int(max_chars * 0.6):
        cut = cut[:last_space]
    return cut.rstrip(" ,;:") + "…"


_BOILERPLATE_SKIP_TAGS: frozenset[str] = frozenset(
    {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form", "iframe", "button"}
)
_NOISE_ATTR_RE = re.compile(
    r"\b(?:cookie|consent|gdpr|advert|promo-banner|popup|modal|newsletter|breadcrumbs?)\b",
    re.IGNORECASE,
)


class _HtmlBoilerplateExtractor(HTMLParser):
    """Удаляет служебные теги (script, style, nav, header, footer, aside, баннеры) и выделяет основной текст."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[bool] = []
        self._skip_depth = 0
        self._main_depth = 0
        self._main_chunks: list[str] = []
        self._body_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_low = tag.lower()
        if tag_low in _VOID_HTML_TAGS:
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        role = attr_map.get("role", "").lower()
        class_id = f"{attr_map.get('class', '')} {attr_map.get('id', '')}".strip()
        is_noise_block = tag_low in {"div", "section"} and bool(_NOISE_ATTR_RE.search(class_id))
        should_skip = (
            tag_low in _BOILERPLATE_SKIP_TAGS
            or role in {"navigation", "banner", "contentinfo", "complementary"}
            or is_noise_block
        )
        self._skip_stack.append(should_skip)
        if should_skip:
            self._skip_depth += 1
        if tag_low in {"main", "article"}:
            self._main_depth += 1

    def handle_endtag(self, tag: str) -> None:
        tag_low = tag.lower()
        if tag_low in _VOID_HTML_TAGS:
            return
        if tag_low in {"main", "article"} and self._main_depth > 0:
            self._main_depth -= 1
        if self._skip_stack:
            was_skip = self._skip_stack.pop()
            if was_skip and self._skip_depth > 0:
                self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not data:
            return
        stripped = data.strip()
        if not stripped:
            return
        self._body_chunks.append(stripped)
        if self._main_depth > 0:
            self._main_chunks.append(stripped)

    def extract_text(self) -> str:
        main_text = re.sub(r"\s+", " ", " ".join(self._main_chunks)).strip()
        if len(main_text) >= 120:
            return main_text
        return re.sub(r"\s+", " ", " ".join(self._body_chunks)).strip()


_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]]{1,120})\]\((?:https?:\/\/|\/|#)[^)]*\)")
_PIPE_NAV_BAR_RE = re.compile(
    r"(?:^|(?<=\s))(?:[^|\n·»]{1,26}\s*(?:\||·|»)\s*){3,}[^|\n·»]{1,26}(?=$|\s)",
)
_PAGE_BOILERPLATE_PHRASE_RE = re.compile(
    r"(?:"
    r"skip\s+to\s+(?:main\s+)?content|перейти\s+к\s+основному\s+содержанию|"
    r"accept\s+all\s+cookies|manage\s+cookie\s+preferences|cookie\s+settings|"
    r"мы\s+используем\s+файлы\s+cookie[^.!?\n]{0,120}[.!?]?|"
    r"subscribe\s+to\s+(?:our\s+)?newsletter|подпишитесь\s+на\s+(?:нашу\s+)?рассылку|"
    r"share\s+on\s+(?:facebook|twitter|x|linkedin)|поделиться\s+в\s+соцсетях|"
    r"privacy\s+policy\s*\|\s*terms\s+of\s+use|sign\s+in\s*/\s*register"
    r")",
    re.IGNORECASE,
)


def clean_extracted_page_text(raw_text: str) -> str:
    """Удаляет остаточный навигационный шум, меню с разделителями '|', cookie-баннеры и markdown-хром."""
    text = str(raw_text or "")
    if not text.strip():
        return ""
    text = _MD_IMAGE_RE.sub(" ", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    cleaned_lines: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        line = _PAGE_BOILERPLATE_PHRASE_RE.sub(" ", line)
        line = _PIPE_NAV_BAR_RE.sub(" ", line)
        line = re.sub(r"\s+", " ", line).strip(" |-·»")
        if line:
            cleaned_lines.append(line)
    combined = " ".join(cleaned_lines)
    combined = _PIPE_NAV_BAR_RE.sub(" ", combined)
    combined = _PAGE_BOILERPLATE_PHRASE_RE.sub(" ", combined)
    return re.sub(r"\s+", " ", combined).strip()


def _extract_html_text_sync(raw_html: str) -> str:
    """Синхронно извлекает основной текст HTML через trafilatura или очищенный HTMLParser."""
    if not raw_html:
        return ""
    trafilatura_mod = _get_trafilatura()
    if trafilatura_mod is not None:
        try:
            extracted = trafilatura_mod.extract(
                raw_html,
                include_comments=False,
                include_tables=True,
                favor_precision=True,
            )
            if extracted:
                normalized = clean_extracted_page_text(extracted)
                if len(normalized) >= 120 and not _BOT_BLOCK_RE.search(normalized):
                    return normalized
        except Exception:
            pass

    try:
        parser = _HtmlBoilerplateExtractor()
        parser.feed(raw_html)
        parser.close()
        normalized = clean_extracted_page_text(parser.extract_text())
        if len(normalized) >= 120 and not _BOT_BLOCK_RE.search(normalized):
            return normalized
    except Exception:
        pass

    without_scripts = _HTML_SCRIPT_STYLE_RE.sub(" ", raw_html)
    plain = html.unescape(_HTML_TAG_RE.sub(" ", without_scripts))
    normalized = clean_extracted_page_text(plain)
    if len(normalized) >= 120 and not _BOT_BLOCK_RE.search(normalized):
        return normalized
    return ""


def _clean_jina_markdown(raw_markdown: str) -> str:
    """Очищает ответ r.jina.ai от мета-заголовков, навигационных меню и лишних разрывов."""
    if not raw_markdown or _BOT_BLOCK_RE.search(raw_markdown):
        return ""
    lines: list[str] = []
    for raw_line in raw_markdown.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if _JINA_META_LINE_RE.match(stripped):
            continue
        if stripped.startswith(("* [", "- [")) and "](" in stripped and len(stripped) < 90:
            continue
        lines.append(stripped)
    text = clean_extracted_page_text("\n".join(lines))
    return text if len(text) >= 80 else ""


async def _bounded_safe_get_text(
    client: httpx.AsyncClient,
    initial_url: str,
    *,
    headers: dict[str, str],
    timeout: httpx.Timeout,
    max_bytes: int = _MAX_PAGE_CONTENT_LENGTH_BYTES,
    max_chars: int = _MAX_PAGE_HTML_CHARS,
    strict_dns: bool = True,
) -> tuple[str, int, dict[str, str], str]:
    """Безопасно загружает текст по URL с ручными редиректами (<=3), DNS-валидацией и потоковым лимитом байт."""
    current_url = str(initial_url or "").strip()
    for hop in range(_MAX_PAGE_REDIRECT_HOPS + 1):
        if not await _is_safe_external_url_with_dns(
            current_url, fail_closed_on_dns_error=strict_dns
        ):
            logger.warning("Заблокирован небезопасный URL или DNS-адрес при чтении страницы: %s", current_url)
            return ("blocked", 0, {}, "")

        use_stream = isinstance(client, httpx.AsyncClient) or (
            hasattr(client, "stream") and not hasattr(client, "get")
        )
        if use_stream:
            async with client.stream(
                "GET",
                current_url,
                headers=headers,
                timeout=timeout,
                follow_redirects=False,
            ) as response:
                resp_headers = {
                    str(k).lower(): str(v)
                    for k, v in (getattr(response, "headers", None) or {}).items()
                }
                if response.status_code in _REDIRECT_STATUS_CODES:
                    location = (resp_headers.get("location") or "").strip()
                    if not location or hop >= _MAX_PAGE_REDIRECT_HOPS:
                        return ("blocked", response.status_code, resp_headers, "")
                    current_url = urljoin(current_url, location)
                    continue

                try:
                    final_url = str(response.url)
                except RuntimeError:
                    final_url = ""
                if final_url and not _is_safe_external_url(final_url):
                    logger.warning("Заблокирован редирект на внутренний адрес при чтении страницы: %s", final_url)
                    return ("blocked", 0, {}, "")

                if response.status_code != 200:
                    return ("ok", response.status_code, resp_headers, "")

                raw_cl = (resp_headers.get("content-length") or "").strip()
                if raw_cl.isdigit() and int(raw_cl) > max_bytes:
                    return ("blocked", response.status_code, resp_headers, "")

                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        return ("blocked", response.status_code, resp_headers, "")
                    chunks.append(chunk)
                encoding = getattr(response, "encoding", None) or "utf-8"
                text = b"".join(chunks).decode(encoding, errors="replace")[:max_chars]
                return ("ok", response.status_code, resp_headers, text)
        else:
            response = await client.get(
                current_url,
                headers=headers,
                timeout=timeout,
                follow_redirects=False,
            )
            resp_headers = {
                str(k).lower(): str(v)
                for k, v in (getattr(response, "headers", None) or {}).items()
            }
            if response.status_code in _REDIRECT_STATUS_CODES:
                location = (resp_headers.get("location") or "").strip()
                if not location or hop >= _MAX_PAGE_REDIRECT_HOPS:
                    return ("blocked", response.status_code, resp_headers, "")
                current_url = urljoin(current_url, location)
                continue

            try:
                final_url = str(response.url)
            except RuntimeError:
                final_url = ""
            if final_url and not _is_safe_external_url(final_url):
                logger.warning("Заблокирован редирект на внутренний адрес при чтении страницы: %s", final_url)
                return ("blocked", 0, {}, "")

            if response.status_code != 200:
                return ("ok", response.status_code, resp_headers, "")

            raw_cl = (resp_headers.get("content-length") or "").strip()
            if raw_cl.isdigit() and int(raw_cl) > max_bytes:
                return ("blocked", response.status_code, resp_headers, "")

            raw_bytes = getattr(response, "content", None)
            if isinstance(raw_bytes, (bytes, bytearray)):
                if len(raw_bytes) > max_bytes:
                    return ("blocked", response.status_code, resp_headers, "")
                encoding = getattr(response, "encoding", None) or "utf-8"
                text = bytes(raw_bytes).decode(encoding, errors="replace")[:max_chars]
            else:
                raw_text = response.text or ""
                if len(raw_text.encode("utf-8")) > max_bytes:
                    return ("blocked", response.status_code, resp_headers, "")
                text = raw_text[:max_chars]
            return ("ok", response.status_code, resp_headers, text)

    return ("blocked", 0, {}, "")


async def fetch_page_content(
    client: httpx.AsyncClient,
    url: str,
    timeout_seconds: float = SEARCH_PAGE_FETCH_TIMEOUT_SECONDS,
) -> str:
    """Загружает страницу и извлекает чистый текст (trafilatura + fallback через r.jina.ai)."""
    target_url = str(url or "").strip()
    if not target_url or not _is_safe_external_url(target_url):
        return ""
    parsed = urlparse(target_url)
    if _BINARY_EXT_RE.search(parsed.path or ""):
        return ""

    timeout = httpx.Timeout(timeout_seconds, connect=min(3.0, timeout_seconds))
    strict_dns = isinstance(client, httpx.AsyncClient)

    # 1. Прямая загрузка HTML + trafilatura
    try:
        outcome, status_code, resp_headers, raw_text = await _bounded_safe_get_text(
            client,
            target_url,
            headers=_PAGE_FETCH_HEADERS,
            timeout=timeout,
            max_bytes=_MAX_PAGE_CONTENT_LENGTH_BYTES,
            max_chars=_MAX_PAGE_HTML_CHARS,
            strict_dns=strict_dns,
        )
        if outcome == "blocked":
            return ""
        if status_code == 200:
            content_type = str(resp_headers.get("content-type") or "").lower()
            if "text/plain" in content_type and raw_text.strip():
                plain = re.sub(r"\s+", " ", raw_text).strip()
                if len(plain) >= 120 and not _BOT_BLOCK_RE.search(plain):
                    return plain
            if (not content_type or "html" in content_type or "xml" in content_type) and raw_text:
                extracted = await asyncio.to_thread(_extract_html_text_sync, raw_text)
                if extracted:
                    return extracted
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.debug("Прямая загрузка %s не удалась (%s), пробую r.jina.ai", target_url, exc)

    # 2. Резервный парсер r.jina.ai
    try:
        jina_url = f"https://r.jina.ai/{target_url}"
        jina_outcome, jina_status, _, jina_text = await _bounded_safe_get_text(
            client,
            jina_url,
            headers={"Accept": "text/plain", "User-Agent": _WIKI_HEADERS["User-Agent"]},
            timeout=timeout,
            max_bytes=_MAX_PAGE_CONTENT_LENGTH_BYTES,
            max_chars=_MAX_PAGE_HTML_CHARS,
            strict_dns=strict_dns,
        )
        if jina_outcome == "ok" and jina_status == 200:
            cleaned = _clean_jina_markdown(jina_text)
            if cleaned:
                return cleaned
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.debug("Jina reader %s не удался (%s), оставляю сниппет", target_url, exc)

    return ""
