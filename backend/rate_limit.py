"""Потокобезопасный in-memory rate-limiter и общие семафоры Ollama на базе app.state."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import time
from typing import Any

from fastapi import Request

import config
from backend.auth import auth_http_error


def is_trusted_proxy(request: Request) -> bool:
    """Проверяет, входит ли адрес непосредственного пира в список TRUSTED_PROXIES из окружения."""
    raw_trusted = os.getenv("TRUSTED_PROXIES", "").strip()
    if not raw_trusted:
        return False
    peer_host = (request.client.host if request.client else "").strip()
    if not peer_host:
        return False

    entries = [part.strip() for part in raw_trusted.split(",") if part.strip()]
    if not entries:
        return False

    try:
        peer_ip = ipaddress.ip_address(peer_host)
    except ValueError:
        peer_ip = None

    for entry in entries:
        if entry == "*" or entry == peer_host:
            return True
        if peer_ip is not None:
            try:
                if peer_ip in ipaddress.ip_network(entry, strict=False):
                    return True
            except ValueError:
                continue
    return False


def get_client_ip(request: Request) -> str:
    """Возвращает IP-адрес клиента (X-Forwarded-For учитывается только от TRUSTED_PROXIES)."""
    if is_trusted_proxy(request):
        xff = (request.headers.get("x-forwarded-for") or "").strip()
        if xff:
            first_ip = xff.split(",")[0].strip()
            if first_ip:
                return first_ip
    return (request.client.host if request.client else "local") or "local"


def _get_bucket(request: Request, bucket_name: str) -> dict[str, list[float]]:
    buckets = getattr(request.app.state, "rate_limit_buckets", None)
    if not isinstance(buckets, dict):
        buckets = {}
        request.app.state.rate_limit_buckets = buckets
    bucket = buckets.get(bucket_name)
    if not isinstance(bucket, dict):
        bucket = {}
        buckets[bucket_name] = bucket
    return bucket


def enforce_rate_limit(
    request: Request,
    bucket_name: str,
    key: str,
    *,
    max_requests: int,
    window_seconds: float | None = None,
    message: str = "Too many requests. Please try again in a minute.",
    error_code: str = "rate_limited",
) -> None:
    """Проверяет и фиксирует запрос в скользящем окне; при превышении лимита бросает HTTP 429."""
    if max_requests <= 0:
        return
    window = (
        float(config.RATE_LIMIT_WINDOW_SECONDS)
        if window_seconds is None
        else float(window_seconds)
    )
    bucket = _get_bucket(request, bucket_name)
    now = time.monotonic()
    cutoff = now - window
    recent = [ts for ts in bucket.get(key, []) if ts > cutoff]
    if len(recent) >= max_requests:
        bucket[key] = recent
        raise auth_http_error(429, error_code, message)
    recent.append(now)
    if len(bucket) > 2048:
        stale_keys = [
            k for k, vals in bucket.items() if not vals or vals[-1] <= cutoff
        ]
        for sk in stale_keys:
            bucket.pop(sk, None)
    bucket[key] = recent


def get_ollama_semaphore(app_obj: Any) -> asyncio.Semaphore:
    """Возвращает общий asyncio.Semaphore для тяжёлых запросов чата и vision к Ollama."""
    sem = getattr(app_obj.state, "ollama_semaphore", None)
    if not isinstance(sem, asyncio.Semaphore):
        sem = asyncio.Semaphore(max(1, int(config.MAX_CONCURRENT_OLLAMA)))
        app_obj.state.ollama_semaphore = sem
    return sem


def get_memory_extract_semaphore(app_obj: Any) -> asyncio.Semaphore:
    """Возвращает общий asyncio.Semaphore для извлечения фактов памяти."""
    sem = getattr(app_obj.state, "memory_extract_semaphore", None)
    if not isinstance(sem, asyncio.Semaphore):
        sem = asyncio.Semaphore(max(1, int(config.MAX_CONCURRENT_MEMORY_EXTRACT)))
        app_obj.state.memory_extract_semaphore = sem
    return sem
