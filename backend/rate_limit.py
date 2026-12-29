"""Потокобезопасный in-memory rate-limiter и общие семафоры Ollama на базе app.state."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import os
import time
from collections import deque
from datetime import datetime, timezone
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


def _record_rate_limit_hit(request: Request, bucket_name: str) -> None:
    """Фиксирует срабатывание 429 в app.state.rate_limit_hits с хешированным IP."""
    state = getattr(request.app, "state", None)
    if state is None:
        return
    hits = getattr(state, "rate_limit_hits", None)
    if not isinstance(hits, dict):
        hits = {
            "total_429": 0,
            "by_bucket": {},
            "by_path": {},
            "by_ip_hash": {},
            "recent": deque(maxlen=50),
        }
        state.rate_limit_hits = hits

    client_ip = get_client_ip(request)
    ip_hash = hashlib.sha256(client_ip.encode("utf-8", errors="ignore")).hexdigest()[:10]
    path = str(request.url.path or "")[:120]

    hits["total_429"] = int(hits.get("total_429") or 0) + 1
    by_bucket = hits.setdefault("by_bucket", {})
    by_bucket[bucket_name] = int(by_bucket.get(bucket_name) or 0) + 1
    by_path = hits.setdefault("by_path", {})
    if path:
        by_path[path] = int(by_path.get(path) or 0) + 1
    by_ip = hits.setdefault("by_ip_hash", {})
    by_ip[ip_hash] = int(by_ip.get(ip_hash) or 0) + 1
    if len(by_ip) > 1024:
        oldest_key = min(by_ip, key=lambda k: by_ip[k])
        by_ip.pop(oldest_key, None)

    recent = hits.get("recent")
    if not isinstance(recent, deque):
        recent = deque(maxlen=50)
        hits["recent"] = recent
    recent.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "bucket": bucket_name,
            "path": path,
            "client_hash": ip_hash,
        }
    )


def get_rate_limit_stats(app_obj: Any) -> dict[str, Any]:
    """Возвращает безопасную сводку rate-limit (429) и активных бакетов без сырых IP."""
    state = getattr(app_obj, "state", None)
    buckets = getattr(state, "rate_limit_buckets", None) if state is not None else None
    active_buckets = 0
    if isinstance(buckets, dict):
        for bucket_map in buckets.values():
            if isinstance(bucket_map, dict):
                active_buckets += len(bucket_map)

    hits = getattr(state, "rate_limit_hits", None) if state is not None else None
    if not isinstance(hits, dict):
        return {
            "total_429": 0,
            "active_buckets": active_buckets,
            "by_bucket": [],
            "by_path": [],
            "top_clients": [],
            "recent": [],
        }

    by_bucket_raw = hits.get("by_bucket") if isinstance(hits.get("by_bucket"), dict) else {}
    by_path_raw = hits.get("by_path") if isinstance(hits.get("by_path"), dict) else {}
    by_ip_raw = hits.get("by_ip_hash") if isinstance(hits.get("by_ip_hash"), dict) else {}
    recent_raw = hits.get("recent")
    recent_list = list(recent_raw)[-20:] if isinstance(recent_raw, (deque, list)) else []
    recent_list.reverse()

    return {
        "total_429": int(hits.get("total_429") or 0),
        "active_buckets": active_buckets,
        "by_bucket": [
            {"bucket": k, "count": int(v)}
            for k, v in sorted(by_bucket_raw.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:10]
        ],
        "by_path": [
            {"path": k, "count": int(v)}
            for k, v in sorted(by_path_raw.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:10]
        ],
        "top_clients": [
            {"client_hash": k, "count": int(v)}
            for k, v in sorted(by_ip_raw.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:10]
        ],
        "recent": recent_list,
    }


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
        _record_rate_limit_hit(request, bucket_name)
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
