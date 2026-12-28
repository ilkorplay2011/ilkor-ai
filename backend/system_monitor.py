"""Безопасный сбор метрик хоста/контейнера, GPU и активных моделей Ollama (/api/ps)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

import config

try:
    import psutil  # type: ignore
except Exception:
    psutil = None  # type: ignore

_PROCESS_START_MONOTONIC = time.monotonic()


def _parse_iso_remaining_seconds(iso_str: str | None) -> int | None:
    if not iso_str:
        return None
    raw = str(iso_str).strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        return max(0, int(round(delta)))
    except Exception:
        return None


def _read_linux_meminfo() -> dict[str, Any] | None:
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    try:
        vals: dict[str, int] = {}
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split(":")
            if len(parts) < 2:
                continue
            key = parts[0].strip()
            num_parts = parts[1].strip().split()
            if num_parts and num_parts[0].isdigit():
                vals[key] = int(num_parts[0]) * 1024
        total = vals.get("MemTotal", 0)
        avail = vals.get("MemAvailable", vals.get("MemFree", 0))
        if total <= 0:
            return None
        used = max(0, total - avail)
        return {
            "total_bytes": total,
            "used_bytes": used,
            "percent": round((used / total) * 100.0, 1),
        }
    except Exception:
        return None


def collect_host_metrics(db_path: Path | str | None = None) -> dict[str, Any]:
    """Собирает CPU, RAM, Disk, uptime и метаданные БД без падений на Windows/Linux/Docker."""
    process_uptime = max(0, int(time.monotonic() - _PROCESS_START_MONOTONIC))
    system_uptime: int | None = None

    cpu_cores = os.cpu_count() or 1
    cpu_percent: float | None = None
    load_avg: list[float] | None = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = [round(v, 2) for v in os.getloadavg()]
        except OSError:
            load_avg = None

    ram: dict[str, Any] = {"total_bytes": 0, "used_bytes": 0, "percent": None}
    if psutil is not None:
        try:
            cpu_percent = round(float(psutil.cpu_percent(interval=0.05)), 1)
        except Exception:
            cpu_percent = None
        try:
            vm = psutil.virtual_memory()
            ram = {
                "total_bytes": int(vm.total),
                "used_bytes": int(vm.used),
                "percent": round(float(vm.percent), 1),
            }
        except Exception:
            pass
        try:
            boot_ts = float(psutil.boot_time())
            system_uptime = max(0, int(time.time() - boot_ts))
        except Exception:
            system_uptime = None
    else:
        linux_mem = _read_linux_meminfo()
        if linux_mem is not None:
            ram = linux_mem

    # Disk usage for workspace / DB drive
    disk_target = Path.cwd()
    db_engine = "sqlite"
    db_size_bytes: int | None = None
    if db_path is not None:
        raw_db = str(db_path).strip()
        if raw_db.lower().startswith(("postgres://", "postgresql://")):
            db_engine = "postgresql"
        else:
            p_db = Path(raw_db)
            if p_db.is_file():
                try:
                    db_size_bytes = int(p_db.stat().st_size)
                    disk_target = p_db.parent
                except OSError:
                    pass

    disk: dict[str, Any] = {"total_bytes": 0, "used_bytes": 0, "percent": None}
    try:
        du = shutil.disk_usage(str(disk_target))
        pct = round((du.used / du.total) * 100.0, 1) if du.total > 0 else 0.0
        disk = {
            "total_bytes": int(du.total),
            "used_bytes": int(du.used),
            "percent": pct,
        }
    except OSError:
        pass

    return {
        "cpu": {
            "percent": cpu_percent,
            "cores": int(cpu_cores),
            "load_avg": load_avg,
        },
        "ram": ram,
        "disk": disk,
        "uptime": {
            "process_seconds": process_uptime,
            "system_seconds": system_uptime,
        },
        "database": {
            "engine": db_engine,
            "size_bytes": db_size_bytes,
        },
    }


def collect_gpu_metrics() -> dict[str, Any]:
    """Опционально опрашивает nvidia-smi с коротким таймаутом; при отсутствии GPU не падает."""
    if not shutil.which("nvidia-smi"):
        return {"available": False, "gpus": []}
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"available": False, "gpus": []}
        gpus: list[dict[str, Any]] = []
        for line in proc.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 5:
                continue
            try:
                util = float(parts[1])
            except ValueError:
                util = 0.0
            try:
                vram_used_mb = float(parts[2])
                vram_total_mb = float(parts[3])
            except ValueError:
                vram_used_mb = 0.0
                vram_total_mb = 0.0
            try:
                temp_c: float | None = float(parts[4])
            except ValueError:
                temp_c = None
            vram_pct = round((vram_used_mb / vram_total_mb) * 100.0, 1) if vram_total_mb > 0 else 0.0
            gpus.append(
                {
                    "name": parts[0],
                    "utilization_percent": round(util, 1),
                    "vram_used_bytes": int(vram_used_mb * 1024 * 1024),
                    "vram_total_bytes": int(vram_total_mb * 1024 * 1024),
                    "vram_percent": vram_pct,
                    "temperature_c": temp_c,
                }
            )
        return {"available": bool(gpus), "gpus": gpus}
    except Exception:
        return {"available": False, "gpus": []}


async def fetch_ollama_ps(client: httpx.AsyncClient | None) -> dict[str, Any]:
    """Опрашивает {OLLAMA_BASE_URL}/api/ps для получения загруженных в RAM/VRAM моделей."""
    base_url = str(config.OLLAMA_BASE_URL or "http://127.0.0.1:11434").rstrip("/")
    url = f"{base_url}/api/ps"
    try:
        if client is not None:
            resp = await client.get(url, timeout=2.5)
        else:
            async with httpx.AsyncClient(timeout=2.5) as tmp_client:
                resp = await tmp_client.get(url)
        if resp.status_code != 200:
            return {"online": False, "models": []}
        payload = resp.json()
        raw_models = payload.get("models") if isinstance(payload, dict) else []
        if not isinstance(raw_models, list):
            raw_models = []
        models: list[dict[str, Any]] = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            expires_at = item.get("expires_at")
            models.append(
                {
                    "name": str(item.get("name") or item.get("model") or "unknown"),
                    "size": int(item.get("size") or 0),
                    "size_vram": int(item.get("size_vram") or 0),
                    "expires_at": str(expires_at) if expires_at else None,
                    "remaining_seconds": _parse_iso_remaining_seconds(expires_at),
                }
            )
        return {"online": True, "models": models}
    except Exception:
        return {"online": False, "models": []}


async def unload_ollama_model(
    client: httpx.AsyncClient | None,
    model_name: str,
) -> dict[str, Any]:
    """Выгружает указанную модель Ollama из RAM/VRAM через keep_alive=0."""
    clean_name = str(model_name or "").strip()
    if not clean_name or len(clean_name) > 200:
        raise ValueError("invalid_model_name")
    base_url = str(config.OLLAMA_BASE_URL or "http://127.0.0.1:11434").rstrip("/")
    url = f"{base_url}/api/generate"
    payload = {"model": clean_name, "keep_alive": 0}
    try:
        if client is not None:
            resp = await client.post(url, json=payload, timeout=5.0)
        else:
            async with httpx.AsyncClient(timeout=5.0) as tmp_client:
                resp = await tmp_client.post(url, json=payload)
        return {
            "unloaded": resp.status_code == 200,
            "model": clean_name,
            "status_code": resp.status_code,
        }
    except Exception as exc:
        return {
            "unloaded": False,
            "model": clean_name,
            "status_code": 0,
            "error": str(exc),
        }
