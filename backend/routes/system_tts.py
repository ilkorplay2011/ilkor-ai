"""Маршрут быстрой озвучки (gTTS + кэш в памяти) для портала Ilkor AI."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import hashlib
import html
import io
import logging
import re
import traceback

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

import config
from backend.auth import get_current_user
from backend.rate_limit import enforce_rate_limit

logger = logging.getLogger("ilkor.system_tts")

router = APIRouter(prefix="/api", tags=["system_tts"])

RU_TTS_VOICE = "ru-RU-DmitryNeural"
EN_TTS_VOICE = "en-US-AndrewNeural"
EMPTY_TTS_FALLBACK_TEXT = "Нет текста для озвучивания"
ALLOWED_TTS_VOICES = {
    "ru-RU-DmitryNeural",
    "ru-RU-SvetlanaNeural",
    "en-US-AndrewNeural",
    "en-US-JennyNeural",
}

_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
_SPEAKABLE_CHAR_RE = re.compile(r"[а-яА-ЯёЁa-zA-Z0-9]")
_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
_TILDE_CODE_RE = re.compile(r"~~~[\s\S]*?~~~")
_UNCLOSED_FENCE_RE = re.compile(r"```[\s\S]*$")
_SCRIPT_STYLE_RE = re.compile(
    r"<(?:script|style)\b[^>]*>[\s\S]*?</(?:script|style)>",
    re.IGNORECASE,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")
_NEWLINE_RE = re.compile(r"[\r\n]+")
_ALLOWED_TTS_CHAR_RE = re.compile(r"[^а-яА-ЯёЁa-zA-Z0-9\s.,!?\-:]")
_MULTISPACE_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([.,!?:])")
_SENTENCE_END_RE = re.compile(r"[.!?]+(?=\s|$)")

_MIN_TTS_SENTENCE_CUTOFF = 600
_MAX_TTS_CHARS = 800
_MAX_TTS_CACHE_ITEMS = 50

TTS_AUDIO_CACHE: OrderedDict[str, bytes] = OrderedDict()
_TTS_CACHE_LOCK = asyncio.Lock()


class TtsRequest(BaseModel):
    """Запрос на синтез речи из текста ответа ассистента."""

    text: str = Field(...)
    voice: str | None = None
    rate: float | None = None


def truncate_to_sentence_limit(
    text: str,
    min_chars: int = _MIN_TTS_SENTENCE_CUTOFF,
    max_chars: int = _MAX_TTS_CHARS,
) -> str:
    """Ограничивает текст 600–800 символами с приоритетом окончания по границе предложения."""
    if len(text) <= max_chars:
        return text

    window = text[:max_chars]
    sentence_ends = [match.end() for match in _SENTENCE_END_RE.finditer(window)]
    for end in reversed(sentence_ends):
        if end >= min_chars:
            return window[:end].strip()

    last_space = window.rfind(" ")
    if last_space >= min_chars:
        return window[:last_space].strip()

    return window.strip()


def clean_text_for_tts(raw_text: str) -> str:
    """Очищает переносы строк, код, HTML, markdown и нестандартный Unicode, ограничивая 600–800 симв."""
    text = str(raw_text or "")
    text = _FENCED_CODE_RE.sub(" ", text)
    text = _TILDE_CODE_RE.sub(" ", text)
    text = _UNCLOSED_FENCE_RE.sub(" ", text)
    text = html.unescape(text)
    text = _SCRIPT_STYLE_RE.sub(" ", text)
    text = _HTML_TAG_RE.sub(" ", text)
    text = _MD_IMAGE_RE.sub(" ", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _INLINE_CODE_RE.sub(r"\1", text)
    text = _URL_RE.sub(" ", text)
    text = _NEWLINE_RE.sub(" ", text)
    text = _ALLOWED_TTS_CHAR_RE.sub(" ", text)
    text = _MULTISPACE_RE.sub(" ", text).strip()
    text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    return truncate_to_sentence_limit(text)


def select_tts_voice(text: str, requested_voice: str | None = None) -> str:
    """Определяет логический голос для текста (RU для кириллицы, EN для латиницы)."""
    has_cyrillic = bool(_CYRILLIC_RE.search(text))
    default_voice = RU_TTS_VOICE if has_cyrillic else EN_TTS_VOICE
    candidate = (requested_voice or "").strip()
    if candidate in ALLOWED_TTS_VOICES:
        if has_cyrillic and not candidate.startswith("ru-"):
            return RU_TTS_VOICE
        return candidate
    return default_voice


def format_tts_rate(rate: float | None) -> str:
    """Преобразует множитель скорости (0.7..1.6) в строковый формат (+0%, +20%, -15%)."""
    val = 1.0 if rate is None else float(rate)
    clamped = max(0.7, min(1.6, val))
    pct = int(round((clamped - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def get_tts_cache_key(clean_text: str) -> str:
    """Вычисляет MD5-хэш нормализованного текста для кэша озвучки."""
    return hashlib.md5(clean_text.encode("utf-8")).hexdigest()


def synthesize_gtts_audio_sync(clean_text: str, lang: str) -> bytes:
    """Синтезирует MP3 через gTTS в память (io.BytesIO)."""
    from gtts import gTTS

    audio_buffer = io.BytesIO()
    tts = gTTS(text=clean_text, lang=lang, timeout=15)
    tts.write_to_fp(audio_buffer)
    return audio_buffer.getvalue()


async def synthesize_tts_audio(
    clean_text: str,
    voice: str = RU_TTS_VOICE,
    rate_str: str | None = None,
) -> tuple[bytes, str, bool]:
    """Возвращает MP3 из MD5-кэша или мгновенно синтезирует через gTTS."""
    _ = voice, rate_str
    gtts_lang = "ru" if _CYRILLIC_RE.search(clean_text) else "en"
    cache_key = get_tts_cache_key(clean_text)

    async with _TTS_CACHE_LOCK:
        cached_bytes = TTS_AUDIO_CACHE.get(cache_key)
        if cached_bytes:
            TTS_AUDIO_CACHE.move_to_end(cache_key)
            return cached_bytes, f"gtts:{gtts_lang}", True

    audio_bytes = await asyncio.to_thread(synthesize_gtts_audio_sync, clean_text, gtts_lang)

    if audio_bytes:
        async with _TTS_CACHE_LOCK:
            TTS_AUDIO_CACHE[cache_key] = audio_bytes
            TTS_AUDIO_CACHE.move_to_end(cache_key)
            while len(TTS_AUDIO_CACHE) > _MAX_TTS_CACHE_ITEMS:
                TTS_AUDIO_CACHE.popitem(last=False)

    return audio_bytes, f"gtts:{gtts_lang}", False


@router.post("/tts")
async def text_to_speech(
    payload: TtsRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> Response:
    """Озвучивает очищенный текст ответа через gTTS с MD5-кэшированием и отдаёт audio/mpeg."""
    enforce_rate_limit(
        request,
        "tts",
        f"user:{user['id']}",
        max_requests=config.RATE_LIMIT_TTS_PER_MIN,
        message="Слишком много запросов озвучки. Попробуйте через минуту.",
    )
    clean_text = clean_text_for_tts(payload.text)
    if not clean_text or not _SPEAKABLE_CHAR_RE.search(clean_text):
        clean_text = EMPTY_TTS_FALLBACK_TEXT

    voice = select_tts_voice(clean_text, payload.voice)
    rate_str: str | None = None
    if payload.rate is not None:
        candidate_rate = format_tts_rate(payload.rate)
        if candidate_rate != "+0%":
            rate_str = candidate_rate

    print("TTS TEXT:", repr(clean_text[:100]), flush=True)

    try:
        audio_bytes, engine, cache_hit = await synthesize_tts_audio(
            clean_text,
            voice=voice,
            rate_str=rate_str,
        )
    except Exception as exc:
        err_text = str(exc) or repr(exc)
        print(f"[TTS ERROR] {type(exc).__name__}: {err_text}", flush=True)
        traceback.print_exc()
        logger.exception("Ошибка синтеза gTTS: %s", err_text)
        return JSONResponse(
            status_code=500,
            content={
                "detail": err_text,
                "error": err_text,
                "error_type": type(exc).__name__,
            },
        )

    if not audio_bytes:
        empty_err = "gTTS вернул пустой аудиопоток (0 байт)."
        print(f"[TTS ERROR] {empty_err}", flush=True)
        logger.error(empty_err)
        return JSONResponse(
            status_code=500,
            content={
                "detail": empty_err,
                "error": empty_err,
                "error_type": "EmptyAudioStream",
            },
        )

    logger.info(
        "TTS запрос | engine=%s | cache=%s | chars=%d",
        engine,
        "HIT" if cache_hit else "MISS",
        len(clean_text),
    )

    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            "X-TTS-Voice": voice,
            "X-TTS-Engine": engine,
            "X-TTS-Cache": "HIT" if cache_hit else "MISS",
            "Cache-Control": "no-store",
        },
    )
