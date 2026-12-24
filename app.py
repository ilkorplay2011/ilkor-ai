"""Точка входа веб-портала Ilkor AI (FastAPI + Uvicorn)."""

from __future__ import annotations

import asyncio
import logging
import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

import config
from backend.auth import auth_http_error, get_session_user_raw
from backend.database import has_any_users, init_db
from backend.pptx_builder import build_pdf_bytes, build_pptx_bytes, safe_pdf_filename, safe_pptx_filename
from backend.routes import auth, chat, chats, export, extensions, files_feedback, folders, memory, system_tts
from config import SERVER_HOST, SERVER_PORT, SESSION_COOKIE_NAME, get_db_path, get_db_target


def _configure_logging() -> None:
    """Настраивает видимое логирование портала (включая веб-поиск и роутер) в консоль."""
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


_configure_logging()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

_CSS_LINK_RE = re.compile(r"/static/css/style\.css(?:\?v=[^\"']*)?")
_CHARTS_CSS_LINK_RE = re.compile(r"/static/css/charts\.css(?:\?v=[^\"']*)?")
_SLIDES_CSS_LINK_RE = re.compile(r"/static/css/slides\.css(?:\?v=[^\"']*)?")
_I18N_JS_LINK_RE = re.compile(r"/static/js/i18n\.js(?:\?v=[^\"']*)?")
_JS_LINK_RE = re.compile(r"/static/js/app\.js(?:\?v=[^\"']*)?")
_CHARTS_JS_LINK_RE = re.compile(r"/static/js/charts\.js(?:\?v=[^\"']*)?")
_SLIDES_JS_LINK_RE = re.compile(r"/static/js/slides\.js(?:\?v=[^\"']*)?")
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
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "frame-src 'self' blob: data:; "
        "object-src 'none'; "
        "base-uri 'self'"
    ),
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
    app.state.http_client = httpx.AsyncClient()
    try:
        yield
    finally:
        pending = list(app.state.bg_tasks)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await app.state.http_client.aclose()


app = FastAPI(
    title="Ilkor AI Portal",
    description="Локальный веб-портал для работы с моделями Ollama",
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


def _render_not_found_html_response() -> HTMLResponse:
    """Отдаёт фирменную страницу 404 с версионированными стилями и локализацией."""
    html = (STATIC_DIR / "404.html").read_text(encoding="utf-8")
    css_ver = (STATIC_DIR / "css" / "style.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    html = _CSS_LINK_RE.sub(f"/static/css/style.css?v={css_ver}", html)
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
    """Вычисляет ожидаемый origin текущего запроса (с учётом заголовков reverse-proxy)."""
    forwarded_proto = (
        (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    )
    scheme = (
        forwarded_proto
        if forwarded_proto in ("http", "https")
        else str(request.url.scheme or "http").lower()
    )
    forwarded_host = (
        (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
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
                msg = "Запрос отклонён защитой от CSRF (cross-site запрос запрещён)."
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
                    msg = "Запрос отклонён защитой от CSRF (недопустимый Origin/Referer)."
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
app.include_router(memory.router)
app.include_router(files_feedback.router)
app.include_router(chat.router)
app.include_router(chats.router)
app.include_router(folders.router)
app.include_router(export.router)
app.include_router(system_tts.router)
app.include_router(extensions.router)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> HTMLResponse:
    """Отдаёт главную страницу SPA с актуальными версиями style.css, i18n.js и app.js."""
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css_ver = (STATIC_DIR / "css" / "style.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    js_ver = (STATIC_DIR / "js" / "app.js").stat().st_mtime_ns
    html = _CSS_LINK_RE.sub(f"/static/css/style.css?v={css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    html = _JS_LINK_RE.sub(f"/static/js/app.js?v={js_ver}", html)
    return HTMLResponse(content=html, headers=_INDEX_SECURITY_HEADERS)


@app.get("/charts", include_in_schema=False)
async def serve_charts() -> HTMLResponse:
    """Отдаёт страницу Студии диаграмм и таблиц (/charts) с актуальными версиями ассетов."""
    html = (STATIC_DIR / "charts.html").read_text(encoding="utf-8")
    css_ver = (STATIC_DIR / "css" / "style.css").stat().st_mtime_ns
    charts_css_ver = (STATIC_DIR / "css" / "charts.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    charts_js_ver = (STATIC_DIR / "js" / "charts.js").stat().st_mtime_ns
    html = _CSS_LINK_RE.sub(f"/static/css/style.css?v={css_ver}", html)
    html = _CHARTS_CSS_LINK_RE.sub(f"/static/css/charts.css?v={charts_css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    html = _CHARTS_JS_LINK_RE.sub(f"/static/js/charts.js?v={charts_js_ver}", html)
    return HTMLResponse(content=html, headers=_INDEX_SECURITY_HEADERS)


_PPTX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
MAX_SLIDES_EXPORT_PAYLOAD_BYTES = 32 * 1024 * 1024


async def _authorize_and_read_slides_export_json(request: Request) -> object:
    """Проверяет авторизацию (если в БД есть пользователи) и читает JSON-тело презентации с лимитом размера."""
    db_path = getattr(request.app.state, "db_path", None) or get_db_target()
    user = await get_session_user_raw(request)
    if user is not None and user.get("is_blocked"):
        raise auth_http_error(403, "account_blocked", "Ваш аккаунт заблокирован администратором.")
    if user is None and await asyncio.to_thread(has_any_users, db_path):
        raise auth_http_error(401, "session_required", "Требуется вход в аккаунт.")

    raw_cl = (request.headers.get("content-length") or "").strip()
    if raw_cl.isdigit() and int(raw_cl) > MAX_SLIDES_EXPORT_PAYLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Размер данных презентации превышает допустимый лимит (32 МБ).",
        )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_SLIDES_EXPORT_PAYLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Размер данных презентации превышает допустимый лимит (32 МБ).",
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
    css_ver = (STATIC_DIR / "css" / "style.css").stat().st_mtime_ns
    slides_css_ver = (STATIC_DIR / "css" / "slides.css").stat().st_mtime_ns
    i18n_ver = (STATIC_DIR / "js" / "i18n.js").stat().st_mtime_ns
    slides_js_ver = (STATIC_DIR / "js" / "slides.js").stat().st_mtime_ns
    html = _CSS_LINK_RE.sub(f"/static/css/style.css?v={css_ver}", html)
    html = _SLIDES_CSS_LINK_RE.sub(f"/static/css/slides.css?v={slides_css_ver}", html)
    html = _I18N_JS_LINK_RE.sub(f"/static/js/i18n.js?v={i18n_ver}", html)
    html = _SLIDES_JS_LINK_RE.sub(f"/static/js/slides.js?v={slides_js_ver}", html)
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
