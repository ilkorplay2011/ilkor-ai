"""Точка входа веб-портала Ilkor AI (FastAPI + Uvicorn)."""

from __future__ import annotations

import asyncio
import html as _html
import logging
import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

import config
from backend.auth import auth_http_error, get_session_user_raw
from backend.database import close_pg_pools, get_shared_chat_by_share_id, has_any_users, init_db, init_pg_pool
from backend.pptx_builder import build_pdf_bytes, build_pptx_bytes, safe_pdf_filename, safe_pptx_filename
from backend.log_buffer import install_log_buffer
from backend.rate_limit import enforce_rate_limit, get_client_ip, is_trusted_proxy
from backend.routes import admin, auth, chat, chats, export, extensions, files_feedback, folders, memory, security, studios, system_tts
from config import SERVER_HOST, SERVER_PORT, SESSION_COOKIE_NAME, get_db_target


def _configure_logging() -> None:
    """Настраивает видимое логирование портала (включая веб-поиск и роутер) в консоль и кольцевой буфер."""
    ilkor_logger = logging.getLogger("ilkor")
    ilkor_logger.setLevel(logging.INFO)
    if not ilkor_logger.handlers:
        handler = logging.StreamHandler()
        handler.setLevel(logging.INFO)
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        ilkor_logger.addHandler(handler)
    ilkor_logger.propagate = False
    install_log_buffer()


_configure_logging()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

_BASE_CSS_MODULES: tuple[str, ...] = (
    "tokens.css",
    "layout.css",
    "chat.css",
    "modals.css",
    "drawer.css",
    "responsive.css",
)
_BASE_CSS_LINK_RES: dict[str, re.Pattern[str]] = {
    name: re.compile(rf"/static/css/{re.escape(name)}(?:\?v=[^\"']*)?")
    for name in _BASE_CSS_MODULES
}
_CHARTS_CSS_LINK_RE = re.compile(r"/static/css/charts\.css(?:\?v=[^\"']*)?")
_SLIDES_CSS_LINK_RE = re.compile(r"/static/css/slides\.css(?:\?v=[^\"']*)?")
_ADMIN_CSS_LINK_RE = re.compile(r"/static/css/admin\.css(?:\?v=[^\"']*)?")
_I18N_JS_LINK_RE = re.compile(r"/static/js/i18n\.js(?:\?v=[^\"']*)?")
_ADMIN_PAGE_JS_LINK_RE = re.compile(r"/static/js/admin_page\.js(?:\?v=[^\"']*)?")
_APP_MODULE_SCRIPTS: tuple[str, ...] = (
    "state.js",
    "auth.js",
    "security.js",
    "voice.js",
    "render/markdown.js",
    "render/code.js",
    "render/messages.js",
    "sidebar/chats.js",
    "sidebar/list.js",
    "sidebar/controls.js",
    "chat.js",
    "export.js",
    "app.js",
)
_APP_MODULE_LINK_RES: dict[str, re.Pattern[str]] = {
    name: re.compile(rf"/static/js/{re.escape(name)}(?:\?v=[^\"']*)?")
    for name in _APP_MODULE_SCRIPTS
}
_CHARTS_MODULE_SCRIPTS: tuple[str, ...] = (
    "studio_common.js",
    "charts/state.js",
    "charts/data.js",
    "charts/render.js",
    "charts/ai.js",
    "charts/projects.js",
    "charts.js",
)
_CHARTS_MODULE_LINK_RES: dict[str, re.Pattern[str]] = {
    name: re.compile(rf"/static/js/{re.escape(name)}(?:\?v=[^\"']*)?")
    for name in _CHARTS_MODULE_SCRIPTS
}
_SLIDES_MODULE_SCRIPTS: tuple[str, ...] = (
    "studio_common.js",
    "slides/state.js",
    "slides/projects.js",
    "slides/elements.js",
    "slides/canvas.js",
    "slides/inspector.js",
    "slides/ai.js",
    "slides/export.js",
    "slides.js",
)
_SLIDES_MODULE_LINK_RES: dict[str, re.Pattern[str]] = {
    name: re.compile(rf"/static/js/{re.escape(name)}(?:\?v=[^\"']*)?")
    for name in _SLIDES_MODULE_SCRIPTS
}
_NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}
_INDEX_SECURITY_HEADERS = {
    **_NO_CACHE_HEADERS,
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' https://cdn.jsdelivr.net; "
        "worker-src 'self' blob:; "
        "connect-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "frame-src 'self' blob: data:; "
        "object-src 'none'; "
        "base-uri 'self'"
    ),
}
_ADMIN_SECURITY_HEADERS = {
    **_INDEX_SECURITY_HEADERS,
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Инициализирует SQLite, фоновые задачи и общий асинхронный HTTP-клиент."""
    try:
        import edge_tts

        print(
            "TTS ENV:",
            sys.executable,
            getattr(edge_tts, "__version__", "unknown"),
            flush=True,
        )
    except Exception as exc:
        print("TTS ENV:", sys.executable, f"unavailable ({exc})", flush=True)

    db_target = get_db_target()
    init_pg_pool(db_target)
    init_db(db_target)
    app.state.db_path = db_target
    app.state.bg_tasks = set()
    app.state.active_generations = 0
    app.state.rate_limit_buckets = {}
    app.state.login_failed_attempts = {}
    app.state.promo_failed_attempts = {}
    app.state.ollama_semaphore = asyncio.Semaphore(
        max(1, int(config.MAX_CONCURRENT_OLLAMA))
    )
    app.state.memory_extract_semaphore = asyncio.Semaphore(
        max(1, int(config.MAX_CONCURRENT_MEMORY_EXTRACT))
    )
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=10.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
    )
    try:
        yield
    finally:
        pending = list(app.state.bg_tasks)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await app.state.http_client.aclose()
        close_pg_pools()


app = FastAPI(
    title="Ilkor AI Portal",
    description="Local web portal for Ollama models",
    version="2.1.0",
    lifespan=lifespan,
)


def _wants_json_not_found(request: Request) -> bool:
    """Определяет, нужно ли возвращать JSON 404 вместо фирменной HTML-страницы."""
    path = str(request.url.path or "")
    if path.startswith("/api/") or str(request.method or "").upper() != "GET":
        return True
    accept = str(request.headers.get("accept") or "").lower()
    return "application/json" in accept and "text/html" not in accept


def _apply_base_css_versions(html: str) -> str:
    """Подставляет актуальные ?v=<mtime_ns> для всех базовых CSS-модулей."""
    for css_name, pattern in _BASE_CSS_LINK_RES.items():
        css_ver = (STATIC_DIR / "css" / css_name).stat().st_mtime_ns
        html = pattern.sub(f"/static/css/{css_name}?v={css_ver}", html)
    return html


def _render_base_css_links() -> str:
    """Возвращает HTML-теги <link> всех базовых CSS-модулей в порядке каскада с ?v=<mtime_ns>."""
    links: list[str] = []
    for css_name in _BASE_CSS_MODULES:
        css_ver = (STATIC_DIR / "css" / css_name).stat().st_mtime_ns
        links.append(f'  <link rel="stylesheet" href="/static/css/{css_name}?v={css_ver}" />')
    return "\n".join(links)


def _render_not_found_html_response() -> HTMLResponse:
    """Отдаёт фирменную страницу 404 с версионированными стилями и локализацией."""
    html = (STATIC_DIR / "404.html").read_text(encoding="utf-8")
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    html = _apply_base_css_versions(html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    return HTMLResponse(content=html, status_code=404, headers=_INDEX_SECURITY_HEADERS)


def _build_json_http_exception_response(exc: StarletteHTTPException) -> JSONResponse:
    """Формирует JSON-ответ для ошибок API со стандартизированными полями."""
    detail = getattr(exc, "detail", "Not Found")
    headers = getattr(exc, "headers", None)
    status_code = int(getattr(exc, "status_code", 500))
    if isinstance(detail, dict) and "error_code" in detail:
        message = str(detail.get("error") or detail.get("detail") or "")
        return JSONResponse(
            status_code=status_code,
            content={
                "error_code": str(detail["error_code"]),
                "error": message,
                "detail": message,
            },
            headers=headers,
        )
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail},
        headers=headers,
    )


@app.exception_handler(404)
async def not_found_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
    """Отдаёт HTML-страницу 404 для пользовательских маршрутов и JSON для API."""
    if _wants_json_not_found(request):
        return _build_json_http_exception_response(exc)
    return _render_not_found_html_response()


@app.exception_handler(StarletteHTTPException)
@app.exception_handler(HTTPException)
async def structured_http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
    """Возвращает HTML 404 для страниц и стандартизированный JSON для остальных ошибок API."""
    if getattr(exc, "status_code", None) == 404 and not _wants_json_not_found(request):
        return _render_not_found_html_response()
    return _build_json_http_exception_response(exc)


_MUTATING_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _extract_origin_tuple(url_str: str) -> tuple[str, str, int] | None:
    """Извлекает нормализованный кортеж (scheme, hostname, port) из Origin/Referer."""
    raw = str(url_str or "").strip()
    if not raw or raw.lower() == "null":
        return None
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").lower()
    if scheme not in ("http", "https") or not hostname:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port is None:
        port = 443 if scheme == "https" else 80
    return (scheme, hostname, port)


def _request_expected_origin(request: Request) -> tuple[str, str, int] | None:
    """Вычисляет ожидаемый origin текущего запроса (X-Forwarded-* учитываются только от TRUSTED_PROXIES)."""
    trusted_proxy = is_trusted_proxy(request)
    forwarded_proto = (
        (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        if trusted_proxy
        else ""
    )
    scheme = (
        forwarded_proto
        if forwarded_proto in ("http", "https")
        else str(request.url.scheme or "http").lower()
    )
    forwarded_host = (
        (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
        if trusted_proxy
        else ""
    )
    host = (
        forwarded_host
        or (request.headers.get("host") or "").strip()
        or str(request.url.netloc or "")
    )
    if not host:
        return None
    return _extract_origin_tuple(f"{scheme}://{host}")


@app.middleware("http")
async def csrf_cookie_origin_guard(request: Request, call_next):
    """Проверяет Origin/Referer для мутирующих запросов с cookie-аутентификацией (Bearer не затрагивается)."""
    if request.method.upper() in _MUTATING_HTTP_METHODS:
        auth_header = (request.headers.get("authorization") or "").strip()
        is_bearer = auth_header.lower().startswith("bearer ") and bool(auth_header[7:].strip())
        has_session_cookie = bool((request.cookies.get(SESSION_COOKIE_NAME) or "").strip())
        if has_session_cookie and not is_bearer:
            sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
            if sec_fetch_site == "cross-site":
                msg = "Request rejected by CSRF protection (cross-site request forbidden)."
                return JSONResponse(
                    status_code=403,
                    content={"error_code": "csrf_origin_mismatch", "error": msg, "detail": msg},
                )

            origin_hdr = request.headers.get("origin")
            referer_hdr = request.headers.get("referer")
            source_hdr = origin_hdr if origin_hdr is not None else referer_hdr
            if source_hdr is not None:
                expected_origin = _request_expected_origin(request)
                actual_origin = _extract_origin_tuple(source_hdr)
                if expected_origin is None or actual_origin != expected_origin:
                    msg = "Request rejected by CSRF protection (invalid Origin/Referer)."
                    return JSONResponse(
                        status_code=403,
                        content={"error_code": "csrf_origin_mismatch", "error": msg, "detail": msg},
                    )
            elif sec_fetch_site != "same-origin":
                msg = "Request rejected by CSRF protection (missing Origin/Referer)."
                return JSONResponse(
                    status_code=403,
                    content={"error_code": "csrf_origin_mismatch", "error": msg, "detail": msg},
                )
    return await call_next(request)


@app.middleware("http")
async def disable_static_caching(request: Request, call_next):
    """Запрещает браузеру кешировать HTML, CSS и JS между обновлениями."""
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/charts", "/slides") or path.startswith("/static/"):
        for key, value in _NO_CACHE_HEADERS.items():
            response.headers[key] = value
    return response


app.include_router(auth.router)
app.include_router(security.router)
app.include_router(admin.router)
app.include_router(memory.router)
app.include_router(files_feedback.router)
app.include_router(chat.router)
app.include_router(chats.router)
app.include_router(folders.router)
app.include_router(export.router)
app.include_router(studios.router)
app.include_router(system_tts.router)
app.include_router(extensions.router)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


_FENCED_CODE_BLOCK_RE = re.compile(r"```([A-Za-z0-9_+\-.#]*)\r?\n([\s\S]*?)```")
_INLINE_CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
_MD_SAFE_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_MD_ITALIC_RE = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")


def _render_safe_inline_markdown(escaped_line: str) -> str:
    """Форматирует уже HTML-экранированную строку: inline-код, безопасные http(s) ссылки, жирный/курсив."""
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{idx}\x00"

    text = _INLINE_CODE_SPAN_RE.sub(_stash_code, escaped_line)
    text = _MD_SAFE_LINK_RE.sub(
        lambda m: (
            f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>'
        ),
        text,
    )
    text = _MD_BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = _MD_ITALIC_RE.sub(r"<em>\1</em>", text)
    for idx, snippet in enumerate(code_tokens):
        text = text.replace(f"\x00CODE{idx}\x00", snippet)
    return text


def _render_safe_shared_markdown(raw_text: str) -> str:
    """XSS-безопасно рендерит Markdown/код сообщения в HTML (с полным html.escape всего ввода)."""
    source = str(raw_text or "")
    if not source.strip():
        return ""

    blocks: list[str] = []

    def _render_text_chunk(chunk: str) -> str:
        out: list[str] = []
        in_ul = False
        in_ol = False

        def _close_lists() -> None:
            nonlocal in_ul, in_ol
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if in_ol:
                out.append("</ol>")
                in_ol = False

        for raw_line in chunk.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                _close_lists()
                continue
            heading_m = re.match(r"^(#{1,3})\s+(.+)$", stripped)
            if heading_m:
                _close_lists()
                level = min(3, len(heading_m.group(1)))
                body = _render_safe_inline_markdown(_html.escape(heading_m.group(2), quote=True))
                out.append(f"<h{level + 1}>{body}</h{level + 1}>")
                continue
            ul_m = re.match(r"^[-*+]\s+(.+)$", stripped)
            if ul_m:
                if in_ol:
                    out.append("</ol>")
                    in_ol = False
                if not in_ul:
                    out.append("<ul>")
                    in_ul = True
                body = _render_safe_inline_markdown(_html.escape(ul_m.group(1), quote=True))
                out.append(f"<li>{body}</li>")
                continue
            ol_m = re.match(r"^\d+\.\s+(.+)$", stripped)
            if ol_m:
                if in_ul:
                    out.append("</ul>")
                    in_ul = False
                if not in_ol:
                    out.append("<ol>")
                    in_ol = True
                body = _render_safe_inline_markdown(_html.escape(ol_m.group(1), quote=True))
                out.append(f"<li>{body}</li>")
                continue
            _close_lists()
            body = _render_safe_inline_markdown(_html.escape(stripped, quote=True))
            out.append(f"<p>{body}</p>")

        _close_lists()
        return "\n".join(out)

    last_end = 0
    for match in _FENCED_CODE_BLOCK_RE.finditer(source):
        before = source[last_end : match.start()]
        if before.strip():
            blocks.append(_render_text_chunk(before))
        lang_raw = (match.group(1) or "").strip()
        lang_escaped = _html.escape(lang_raw, quote=True)
        code_escaped = _html.escape(match.group(2), quote=True)
        lang_header = f'<div class="shared-code-lang">{lang_escaped}</div>' if lang_escaped else ""
        blocks.append(
            f'<div class="shared-code-block">{lang_header}<pre><code>{code_escaped}</code></pre></div>'
        )
        last_end = match.end()

    tail = source[last_end:]
    if tail.strip():
        blocks.append(_render_text_chunk(tail))

    return "\n".join(blocks)


def _render_shared_conversation_html(shared_chat: dict) -> str:
    """Собирает лёгкую публичную read-only HTML-страницу в стиле Ilkor AI."""
    base_css_links = _render_base_css_links()
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    safe_title = _html.escape(str(shared_chat.get("title") or "Ilkor AI"), quote=True)

    messages_html_parts: list[str] = []
    messages = shared_chat.get("messages") or []
    for msg in messages:
        role = str(msg.get("role") or "assistant")
        is_user = role == "user"
        role_class = "shared-msg-user" if is_user else "shared-msg-assistant"
        role_i18n = "share.role_user" if is_user else "share.role_assistant"
        role_default = "User" if is_user else "Ilkor AI"
        model_name = _html.escape(str(msg.get("model_name") or ""), quote=True)
        model_badge = (
            f'<span class="shared-msg-model">{model_name}</span>'
            if (not is_user and model_name)
            else ""
        )
        body_html = _render_safe_shared_markdown(str(msg.get("content") or ""))

        sources_html = ""
        sources = msg.get("sources") or []
        if not is_user and sources:
            src_links: list[str] = []
            for idx, src in enumerate(sources, start=1):
                s_url = _html.escape(str(src.get("url") or ""), quote=True)
                s_title = _html.escape(str(src.get("title") or s_url), quote=True)
                s_domain = _html.escape(str(src.get("domain") or ""), quote=True)
                domain_span = f'<span class="shared-source-domain">{s_domain}</span>' if s_domain else ""
                src_links.append(
                    f'<a class="shared-source-chip" href="{s_url}" target="_blank" rel="noopener noreferrer">'
                    f'<span class="shared-source-idx">{idx}</span>'
                    f'<span class="shared-source-title">{s_title}</span>'
                    f"{domain_span}"
                    f"</a>"
                )
            sources_html = (
                '<div class="shared-sources">'
                '<div class="shared-sources-title" data-i18n="share.sources_title">Sources</div>'
                f'<div class="shared-sources-list">{"".join(src_links)}</div>'
                "</div>"
            )

        messages_html_parts.append(
            f'<article class="shared-msg {role_class}">'
            '<div class="shared-msg-head">'
            f'<span class="shared-msg-role" data-i18n="{role_i18n}">{role_default}</span>'
            f"{model_badge}"
            "</div>"
            f'<div class="shared-msg-body">{body_html}</div>'
            f"{sources_html}"
            "</article>"
        )

    if not messages_html_parts:
        messages_html_parts.append(
            '<div class="shared-empty" data-i18n="share.empty_chat">This shared conversation has no messages yet.</div>'
        )

    messages_block = "\n".join(messages_html_parts)
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="cream">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title} — Ilkor AI</title>
  <link rel="icon" type="image/svg+xml" href="/static/favicon.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link
    href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
    rel="stylesheet"
  />
  <script>
    (function () {{
      try {{
        var validThemes = {{ cream: 1, light: 1, dark: 1, midnight: 1, emerald: 1, nordic: 1, amethyst: 1 }};
        var savedTheme =
          localStorage.getItem("ilkor_theme") ||
          localStorage.getItem("ilkor_ai_theme_v1") ||
          "cream";
        if (!validThemes[savedTheme]) savedTheme = "cream";
        document.documentElement.setAttribute("data-theme", savedTheme);
        var savedLang = localStorage.getItem("ilkor_lang");
        document.documentElement.lang =
          savedLang === "ru" || savedLang === "ka" ? savedLang : "en";
      }} catch (e) {{
        document.documentElement.setAttribute("data-theme", "cream");
      }}
    }})();
  </script>
{base_css_links}
</head>
<body class="shared-page">
  <header class="shared-header">
    <div class="shared-header-inner">
      <a href="/" class="shared-brand">
        <span class="brand-logo" aria-hidden="true">I</span>
        <span class="brand-title">Ilkor AI</span>
      </a>
      <span class="shared-readonly-badge" data-i18n="share.readonly_badge">Read-only shared chat</span>
      <a href="/" class="shared-open-btn" data-i18n="share.open_portal">Open Ilkor AI</a>
    </div>
  </header>

  <main class="shared-main">
    <h1 class="shared-title">{safe_title}</h1>
    <section class="shared-thread" aria-label="{safe_title}">
      {messages_block}
    </section>
  </main>

  <script src="/static/js/i18n.js?v={i18n_ver}"></script>
  <script>
    (function () {{
      if (typeof window.applyTranslations === "function") {{
        window.applyTranslations(document);
      }}
    }})();
  </script>
</body>
</html>"""


@app.get("/s/{share_id}", include_in_schema=False)
async def serve_shared_conversation(share_id: str, request: Request) -> HTMLResponse:
    """Публичная read-only страница расшаренного диалога без требования авторизации."""
    db_path = getattr(request.app.state, "db_path", None) or get_db_target()
    shared_chat = await asyncio.to_thread(get_shared_chat_by_share_id, share_id, db_path)
    if shared_chat is None:
        return _render_not_found_html_response()
    rendered = _render_shared_conversation_html(shared_chat)
    return HTMLResponse(content=rendered, headers=_INDEX_SECURITY_HEADERS)


@app.get("/", include_in_schema=False)
async def serve_index() -> HTMLResponse:
    """Отдаёт главную страницу SPA с актуальными версиями CSS-модулей, i18n.js и JS-модулей."""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    html = _apply_base_css_versions(html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    for script_name, pattern in _APP_MODULE_LINK_RES.items():
        script_ver = (STATIC_DIR / "js" / script_name).stat().st_mtime_ns
        html = pattern.sub(f"/static/js/{script_name}?v={script_ver}", html)
    return HTMLResponse(content=html, headers=_INDEX_SECURITY_HEADERS)


@app.get("/admin", include_in_schema=False)
async def serve_admin(request: Request) -> Response:
    """Защищённая отдельная страница админ-панели и аналитики (/admin)."""
    user = await get_session_user_raw(request)
    if user is None:
        return RedirectResponse(url="/", status_code=302, headers=_NO_CACHE_HEADERS)
    if user.get("is_blocked") or user.get("role") != "admin":
        return HTMLResponse(
            content=(
                "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"UTF-8\" />"
                "<title>403 Forbidden</title></head>"
                "<body><h1>403 Forbidden</h1><p>Administrator access required.</p></body></html>"
            ),
            status_code=403,
            headers=_ADMIN_SECURITY_HEADERS,
        )

    html = (STATIC_DIR / "admin.html").read_text(encoding="utf-8")
    admin_css_ver = (STATIC_DIR / "css" / "admin.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    admin_js_path = STATIC_DIR / "js" / "admin_page.js"
    admin_js_ver = admin_js_path.stat().st_mtime_ns if admin_js_path.is_file() else i18n_ver

    html = _apply_base_css_versions(html)
    html = _ADMIN_CSS_LINK_RE.sub(f"/static/css/admin.css?v={admin_css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    html = _ADMIN_PAGE_JS_LINK_RE.sub(f"/static/js/admin_page.js?v={admin_js_ver}", html)
    return HTMLResponse(content=html, headers=_ADMIN_SECURITY_HEADERS)


@app.get("/charts", include_in_schema=False)
async def serve_charts() -> HTMLResponse:
    """Отдаёт страницу Студии диаграмм и таблиц (/charts) с актуальными версиями ассетов."""
    html = (STATIC_DIR / "charts.html").read_text(encoding="utf-8")
    charts_css_ver = (STATIC_DIR / "css" / "charts.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    html = _apply_base_css_versions(html)
    html = _CHARTS_CSS_LINK_RE.sub(f"/static/css/charts.css?v={charts_css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    for script_name, pattern in _CHARTS_MODULE_LINK_RES.items():
        script_ver = (STATIC_DIR / "js" / script_name).stat().st_mtime_ns
        html = pattern.sub(f"/static/js/{script_name}?v={script_ver}", html)
    return HTMLResponse(content=html, headers=_INDEX_SECURITY_HEADERS)


_PPTX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
MAX_SLIDES_EXPORT_PAYLOAD_BYTES = 32 * 1024 * 1024


async def _authorize_and_read_slides_export_json(request: Request) -> object:
    """Проверяет авторизацию (если в БД есть пользователи) и читает JSON-тело презентации с лимитом размера."""
    db_path = getattr(request.app.state, "db_path", None) or get_db_target()
    user = await get_session_user_raw(request)
    if user is not None and user.get("is_blocked"):
        raise auth_http_error(403, "account_blocked", "Your account has been blocked by an administrator.")
    if user is None and await asyncio.to_thread(has_any_users, db_path):
        raise auth_http_error(401, "session_required", "Authentication required.")

    rate_key = f"user:{user['id']}" if user is not None else f"ip:{get_client_ip(request)}"
    enforce_rate_limit(
        request,
        "slides_export",
        rate_key,
        max_requests=15,
        message="Too many presentation export requests. Please try again in a minute.",
    )

    raw_cl = (request.headers.get("content-length") or "").strip()
    if raw_cl.isdigit() and int(raw_cl) > MAX_SLIDES_EXPORT_PAYLOAD_BYTES:
        raise auth_http_error(
            413,
            "export_payload_too_large",
            "Presentation payload exceeds the maximum allowed size (32 MB).",
        )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_SLIDES_EXPORT_PAYLOAD_BYTES:
            raise auth_http_error(
                413,
                "export_payload_too_large",
                "Presentation payload exceeds the maximum allowed size (32 MB).",
            )
        chunks.append(chunk)

    try:
        import json as _json

        return _json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc


@app.get("/slides", include_in_schema=False)
async def serve_slides() -> HTMLResponse:
    """Отдаёт страницу Студии презентаций (/slides) с актуальными версиями ассетов."""
    html = (STATIC_DIR / "slides.html").read_text(encoding="utf-8")
    slides_css_ver = (STATIC_DIR / "css" / "slides.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    html = _apply_base_css_versions(html)
    html = _SLIDES_CSS_LINK_RE.sub(f"/static/css/slides.css?v={slides_css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    for script_name, pattern in _SLIDES_MODULE_LINK_RES.items():
        script_ver = (STATIC_DIR / "js" / script_name).stat().st_mtime_ns
        html = pattern.sub(f"/static/js/{script_name}?v={script_ver}", html)
    return HTMLResponse(content=html, headers=_INDEX_SECURITY_HEADERS)


@app.post("/api/slides/export-pptx")
async def export_slides_pptx(request: Request) -> Response:
    """Собирает широкоформатную презентацию .pptx с нативными таблицами и диаграммами."""
    payload = await _authorize_and_read_slides_export_json(request)

    try:
        pptx_bytes = await asyncio.to_thread(build_pptx_bytes, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    deck_title = payload.get("title") if isinstance(payload, dict) else None
    ascii_name, utf8_name = safe_pptx_filename(deck_title)
    encoded_utf8 = quote(utf8_name, safe="")
    content_disposition = (
        f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{encoded_utf8}'
    )
    return Response(
        content=pptx_bytes,
        media_type=_PPTX_MIME_TYPE,
        headers={
            "Content-Disposition": content_disposition,
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.post("/api/slides/export-pdf")
async def export_slides_pdf(request: Request) -> Response:
    """Собирает многостраничную альбомную PDF-презентацию из рендеров слайдов или JSON-схемы."""
    payload = await _authorize_and_read_slides_export_json(request)

    try:
        pdf_bytes = await asyncio.to_thread(build_pdf_bytes, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    deck_title = payload.get("title") if isinstance(payload, dict) else None
    ascii_name, utf8_name = safe_pdf_filename(deck_title)
    encoded_utf8 = quote(utf8_name, safe="")
    content_disposition = (
        f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{encoded_utf8}'
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition,
            "X-Content-Type-Options": "nosniff",
        },
    )


if __name__ == "__main__":
    # По умолчанию сервер слушает 127.0.0.1:8000.
    # Чтобы изменить адрес прослушивания, задайте переменную окружения SERVER_HOST (или ILKOR_HOST).
    uvicorn.run(
        "app:app",
        host=SERVER_HOST,
        port=SERVER_PORT,
        reload=False,
    )
