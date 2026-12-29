"""Маршрут озвучки (edge-tts с fallback на gTTS + LRU-кэш в памяти) для портала Ilkor AI."""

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
EDGE_TTS_TIMEOUT_SECONDS = 15.0
_TTS_RATE_STR_RE = re.compile(r"^[+-]\d{1,2}%$")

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


def normalize_tts_rate_str(rate_str: str | None) -> str:
    """Валидирует строковый формат скорости для edge-tts (+0%, +20%, -15%)."""
    candidate = str(rate_str or "").strip()
    if _TTS_RATE_STR_RE.match(candidate):
        return candidate
    return "+0%"


def get_tts_cache_key(
    clean_text: str,
    voice: str = RU_TTS_VOICE,
    rate_str: str = "+0%",
    engine: str = "edge-tts",
) -> str:
    """Вычисляет MD5-хэш для кэша озвучки с учётом текста, движка, голоса и скорости."""
    raw_key = f"{engine}|{voice}|{rate_str}|{clean_text}"
    return hashlib.md5(raw_key.encode("utf-8")).hexdigest()


async def synthesize_edge_tts_audio(
    clean_text: str,
    voice: str = RU_TTS_VOICE,
    rate_str: str = "+0%",
) -> bytes:
    """Синтезирует MP3 через edge-tts в память с учётом голоса, скорости и таймаута."""
    import edge_tts

    effective_voice = select_tts_voice(clean_text, voice)
    effective_rate = normalize_tts_rate_str(rate_str)

    async def _stream_to_bytes() -> bytes:
        communicate = edge_tts.Communicate(
            text=clean_text,
            voice=effective_voice,
            rate=effective_rate,
            connect_timeout=8,
            receive_timeout=15,
        )
        audio_buffer = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                audio_buffer.write(chunk["data"])
        return audio_buffer.getvalue()

    return await asyncio.wait_for(_stream_to_bytes(), timeout=EDGE_TTS_TIMEOUT_SECONDS)


def synthesize_gtts_audio_sync(clean_text: str, lang: str) -> bytes:
    """Синтезирует MP3 через gTTS в память (io.BytesIO)."""
    from gtts import gTTS

    audio_buffer = io.BytesIO()
    tts = gTTS(text=clean_text, lang=lang, timeout=15)
    tts.write_to_fp(audio_buffer)
    return audio_buffer.getvalue()


async def _cache_get(cache_key: str) -> bytes | None:
    async with _TTS_CACHE_LOCK:
        cached_bytes = TTS_AUDIO_CACHE.get(cache_key)
        if cached_bytes:
            TTS_AUDIO_CACHE.move_to_end(cache_key)
            return cached_bytes
    return None


async def _cache_set(cache_key: str, audio_bytes: bytes) -> None:
    if not audio_bytes:
        return
    async with _TTS_CACHE_LOCK:
        TTS_AUDIO_CACHE[cache_key] = audio_bytes
        TTS_AUDIO_CACHE.move_to_end(cache_key)
        while len(TTS_AUDIO_CACHE) > _MAX_TTS_CACHE_ITEMS:
            TTS_AUDIO_CACHE.popitem(last=False)


async def synthesize_tts_audio(
    clean_text: str,
    voice: str = RU_TTS_VOICE,
    rate_str: str | None = None,
) -> tuple[bytes, str, bool]:
    """Возвращает MP3 из LRU-кэша или синтезирует через edge-tts с автоматическим fallback на gTTS."""
    effective_voice = select_tts_voice(clean_text, voice)
    effective_rate = normalize_tts_rate_str(rate_str)
    edge_cache_key = get_tts_cache_key(
        clean_text,
        voice=effective_voice,
        rate_str=effective_rate,
        engine="edge-tts",
    )

    cached_edge = await _cache_get(edge_cache_key)
    if cached_edge:
        return cached_edge, "edge-tts", True

    try:
        edge_bytes = await synthesize_edge_tts_audio(
            clean_text,
            voice=effective_voice,
            rate_str=effective_rate,
        )
        if edge_bytes:
            await _cache_set(edge_cache_key, edge_bytes)
            return edge_bytes, "edge-tts", False
        logger.warning(
            "edge-tts вернул пустой аудиопоток (voice=%s, rate=%s); переключаюсь на fallback gTTS",
            effective_voice,
            effective_rate,
        )
    except Exception as exc:
        logger.warning(
            "edge-tts недоступен (%s: %s; voice=%s, rate=%s); переключаюсь на fallback gTTS",
            type(exc).__name__,
            str(exc) or repr(exc),
            effective_voice,
            effective_rate,
        )

    gtts_lang = "ru" if _CYRILLIC_RE.search(clean_text) else "en"
    gtts_engine = f"gtts:{gtts_lang}"
    gtts_cache_key = get_tts_cache_key(
        clean_text,
        voice=gtts_lang,
        rate_str="+0%",
        engine=gtts_engine,
    )

    cached_gtts = await _cache_get(gtts_cache_key)
    if cached_gtts:
        return cached_gtts, gtts_engine, True

    audio_bytes = await asyncio.wait_for(
        asyncio.to_thread(synthesize_gtts_audio_sync, clean_text, gtts_lang),
        timeout=20.0,
    )
    await _cache_set(gtts_cache_key, audio_bytes)
    return audio_bytes, gtts_engine, False


@router.post("/tts")
async def text_to_speech(
    payload: TtsRequest,
    request: Request,
    user: dict = Depends(get_current_user),
) -> Response:
    """Озвучивает очищенный текст ответа через edge-tts (fallback gTTS) с кэшированием и отдаёт audio/mpeg."""
    enforce_rate_limit(
        request,
        "tts",
        f"user:{user['id']}",
        max_requests=config.RATE_LIMIT_TTS_PER_MIN,
        message="Too many text-to-speech requests. Please try again in a minute.",
    )
    clean_text = clean_text_for_tts(payload.text)
    if not clean_text or not _SPEAKABLE_CHAR_RE.search(clean_text):
        clean_text = EMPTY_TTS_FALLBACK_TEXT

    voice = select_tts_voice(clean_text, payload.voice)
    rate_str = format_tts_rate(payload.rate)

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
        logger.exception("Ошибка синтеза TTS: %s", err_text)
        safe_msg = "Failed to synthesize speech. Please try again later."
        return JSONResponse(
            status_code=500,
            content={
                "error_code": "tts_unavailable",
                "detail": safe_msg,
                "error": safe_msg,
            },
        )

    if not audio_bytes:
        empty_err = "TTS returned an empty audio stream (0 bytes)."
        print(f"[TTS ERROR] {empty_err}", flush=True)
        logger.error(empty_err)
        return JSONResponse(
            status_code=500,
            content={
                "error_code": "tts_empty_audio",
                "detail": empty_err,
                "error": empty_err,
                "error_type": "EmptyAudioStream",
            },
        )

    actual_voice = voice if engine == "edge-tts" else engine
    logger.info(
        "TTS запрос | engine=%s | voice=%s | rate=%s | cache=%s | chars=%d",
        engine,
        actual_voice,
        rate_str,
        "HIT" if cache_hit else "MISS",
        len(clean_text),
    )

    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={
            "X-TTS-Voice": actual_voice,
            "X-TTS-Engine": engine,
            "X-TTS-Rate": rate_str,
            "X-TTS-Cache": "HIT" if cache_hit else "MISS",
            "Cache-Control": "no-store",
        },
    )
