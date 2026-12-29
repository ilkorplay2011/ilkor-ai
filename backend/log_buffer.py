"""Потокобезопасный кольцевой in-memory буфер логов WARNING/ERROR с маскировкой секретов."""

from __future__ import annotations

import logging
import re
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any

DEFAULT_LOG_BUFFER_SIZE = 200
_MAX_MESSAGE_CHARS = 1500

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{6,}"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)\b(Authorization|Cookie|Set-Cookie)\s*:\s*[^\r\n]+"), r"\1: [REDACTED]"),
    (
        re.compile(
            r'(?i)(["\']?(?:password|passwd|pwd|secret|token|access_token|refresh_token|api[_-]?key|session[_-]?id|ilkor_session)["\']?\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|[^\s,;}\]]+)'
        ),
        r"\1[REDACTED]",
    ),
)


def mask_secrets(text: str) -> str:
    """Маскирует токены, пароли, cookie и API-ключи в тексте логов."""
    result = str(text or "")
    for pattern, repl in _SECRET_PATTERNS:
        result = pattern.sub(repl, result)
    return result


class RingBufferLogHandler(logging.Handler):
    """Хранит последние N записей уровней WARNING/ERROR/CRITICAL в памяти."""

    def __init__(self, max_entries: int = DEFAULT_LOG_BUFFER_SIZE) -> None:
        super().__init__(level=logging.WARNING)
        self._lock = threading.Lock()
        self._entries: deque[dict[str, str]] = deque(maxlen=max(1, int(max_entries)))

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno < logging.WARNING:
            return
        try:
            raw_msg = self.format(record) if self.formatter else record.getMessage()
            if record.exc_info and not self.formatter:
                exc_text = logging.Formatter().formatException(record.exc_info)
                raw_msg = f"{raw_msg}\n{exc_text}"
            safe_msg = mask_secrets(raw_msg)
            if len(safe_msg) > _MAX_MESSAGE_CHARS:
                safe_msg = safe_msg[:_MAX_MESSAGE_CHARS] + "..."
            ts = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()
            entry = {
                "timestamp": ts,
                "level": record.levelname,
                "logger": record.name,
                "message": safe_msg,
            }
            with self._lock:
                self._entries.append(entry)
        except Exception:
            pass

    def get_entries(self, *, level: str = "ALL", limit: int = 100) -> tuple[list[dict[str, str]], int]:
        norm_level = (level or "ALL").strip().upper()
        safe_limit = max(1, min(200, int(limit or 100)))
        with self._lock:
            snapshot = list(self._entries)
        total_buffered = len(snapshot)
        snapshot.reverse()
        if norm_level == "WARNING":
            filtered = [e for e in snapshot if e["level"] == "WARNING"]
        elif norm_level == "ERROR":
            filtered = [e for e in snapshot if e["level"] in {"ERROR", "CRITICAL"}]
        else:
            filtered = snapshot
        return filtered[:safe_limit], total_buffered

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_GLOBAL_HANDLER_LOCK = threading.Lock()
_GLOBAL_LOG_HANDLER: RingBufferLogHandler | None = None


def install_log_buffer(max_entries: int = DEFAULT_LOG_BUFFER_SIZE) -> RingBufferLogHandler:
    """Создаёт (идемпотентно) глобальный RingBufferLogHandler и подключает его к ilkor и root."""
    global _GLOBAL_LOG_HANDLER
    with _GLOBAL_HANDLER_LOCK:
        if _GLOBAL_LOG_HANDLER is None:
            _GLOBAL_LOG_HANDLER = RingBufferLogHandler(max_entries=max_entries)
        handler = _GLOBAL_LOG_HANDLER

    for logger_obj in (logging.getLogger("ilkor"), logging.getLogger()):
        if handler not in logger_obj.handlers:
            logger_obj.addHandler(handler)
    return handler


def get_buffered_logs(*, level: str = "ALL", limit: int = 100) -> tuple[list[dict[str, str]], int]:
    """Возвращает последние записи буфера (от новых к старым) и общее число записей в буфере."""
    handler = _GLOBAL_LOG_HANDLER
    if handler is None:
        return [], 0
    return handler.get_entries(level=level, limit=limit)


def clear_buffered_logs() -> None:
    """Очищает кольцевой буфер логов (используется в тестах)."""
    handler = _GLOBAL_LOG_HANDLER
    if handler is not None:
        handler.clear()
