"""Выборочное извлечение долгосрочных фактов о пользователе в глобальную память."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path

import httpx

from backend.database import add_memory_fact, list_memory_facts
from backend.ollama_client import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaModelNotFoundError,
    post_chat_completion,
)
from config import ROUTER_MODEL

logger = logging.getLogger("ilkor.memory")

_ALLOWED_CATEGORIES = {"name", "stack", "project", "preference", "general"}

_NOISE_PATTERN = re.compile(
    r"^(?:привет|здравствуй(?:те)?|хай|hello|hi|ок|окей|ok|понятно|ясн(?:о|енько)|"
    r"спасибо|благодарю|thx|thanks|да|нет|угу|ага|продолжай|ещё|дальше)[!.\s]*$",
    re.IGNORECASE,
)

_HEURISTIC_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "name",
        re.compile(
            r"(?:меня\s+зовут|мо[ёе]\s+имя|my\s+name\s+is)\s+([А-ЯЁA-Z][а-яёa-zА-ЯЁA-Z-]{1,40})",
            re.IGNORECASE,
        ),
        "Имя пользователя: {0}",
    ),
    (
        "stack",
        re.compile(
            r"(?:мой\s+(?:основной\s+)?стек(?:\s+технологий)?|я\s+(?:пишу|разрабатываю|кожу|работаю)\s+на|my\s+stack\s+is)\s+([^\n.!?;]{3,140})",
            re.IGNORECASE,
        ),
        "Стек технологий: {0}",
    ),
    (
        "project",
        re.compile(
            r"(?:мой\s+(?:текущий\s+)?проект|я\s+(?:делаю|создаю|разрабатываю)\s+(?:проект|сервис|бота|сайт|портал))\s*[:\-—]?\s*([^\n.!?]{3,160})",
            re.IGNORECASE,
        ),
        "Проект пользователя: {0}",
    ),
    (
        "preference",
        re.compile(
            r"(?:предпочитаю|мне\s+удобнее|отвечай\s+(?:мне\s+)?(?:всегда\s+)?|всегда\s+пиши\s+)([^\n.!?]{4,140})",
            re.IGNORECASE,
        ),
        "Предпочтение пользователя: {0}",
    ),
    (
        "general",
        re.compile(
            r"(?:запомни(?:,\s*что|\s+пожалуйста)?|учти\s+на\s+будущее(?:\s*,\s*что)?)\s*[:\-—]?\s*([^\n]{5,180})",
            re.IGNORECASE,
        ),
        "{0}",
    ),
]

_MEMORY_SYSTEM_PROMPT = (
    "Ты — модуль выборочной долгосрочной памяти Ilkor AI.\n"
    "Твоя задача: проанализировать реплику пользователя и решить, содержит ли она ВАЖНЫЕ долгосрочные факты "
    "о самом пользователе (его имя, стек технологий, постоянные проекты, предпочтения по стилю ответов/коду).\n"
    "ИГНОРИРУЙ разовые задачи, приветствия, мелкие уточнения, примеры кода, вопросы без фактов о пользователе и уже известные факты.\n"
    "Верни ТОЛЬКО валидный JSON вида:\n"
    '{"facts": [{"fact": "Краткая формулировка от третьего лица", "category": "name|stack|project|preference"}]}\n'
    'Если важных долгосрочных фактов нет, верни ровно: {"facts": []}'
)


def is_likely_noise(text: str) -> bool:
    """Отсекает короткие приветствия и служебные реплики от авто-извлечения."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) < 12:
        return True
    if _NOISE_PATTERN.match(clean):
        return True
    return False


def heuristic_extract_facts(text: str) -> list[dict]:
    """Резервное правило-ориентированное извлечение явных фактов о пользователе."""
    source = (text or "").strip()
    if not source:
        return []

    found: list[dict] = []
    seen_lower: set[str] = set()
    for category, pattern, template in _HEURISTIC_PATTERNS:
        for match in pattern.finditer(source):
            captured = re.sub(r"\s+", " ", match.group(1)).strip(" .,:;\"'")
            if len(captured) < 2:
                continue
            fact_text = template.format(captured).strip()
            lowered = fact_text.lower()
            if lowered not in seen_lower:
                seen_lower.add(lowered)
                found.append({"fact": fact_text[:220], "category": category})
    return found


def _parse_llm_facts_json(raw_text: str) -> list[dict] | None:
    """Извлекает список фактов из JSON-ответа модели."""
    text = (raw_text or "").strip()
    if not text:
        return None

    # Убираем возможную обёртку ```json ... ```
    fenced = re.search(r"\{[\s\S]*\}", text)
    candidate = fenced.group(0) if fenced else text
    try:
        parsed = json.loads(candidate)
    except ValueError:
        return None

    if not isinstance(parsed, dict) or not isinstance(parsed.get("facts"), list):
        return None

    items: list[dict] = []
    for entry in parsed["facts"]:
        if isinstance(entry, str):
            fact_str = re.sub(r"\s+", " ", entry).strip()
            cat = "general"
        elif isinstance(entry, dict):
            fact_str = re.sub(r"\s+", " ", str(entry.get("fact", ""))).strip()
            cat = str(entry.get("category", "general")).strip().lower()
            if cat not in _ALLOWED_CATEGORIES:
                cat = "general"
        else:
            continue

        if 5 <= len(fact_str) <= 220:
            items.append({"fact": fact_str, "category": cat})
    return items


async def extract_durable_facts(
    client: httpx.AsyncClient,
    user_text: str,
    assistant_text: str = "",
    existing_facts: list[dict] | None = None,
    force_manual: bool = False,
) -> list[dict]:
    """Извлекает долгосрочные факты о пользователе через Ilkor AI Flash с эвристическим fallback."""
    clean_user = (user_text or "").strip()
    clean_assistant = (assistant_text or "").strip()
    if not clean_user and not (force_manual and clean_assistant):
        return []

    if not force_manual and is_likely_noise(clean_user):
        return []

    existing_lines = "\n".join(
        f"- {item.get('fact', '')}" for item in (existing_facts or [])[:25]
    )
    prompt_parts = []
    if existing_lines:
        prompt_parts.append(f"Уже известные факты:\n{existing_lines}")
    if clean_user:
        prompt_parts.append(f"Сообщение пользователя:\n{clean_user[:1500]}")
    if force_manual and clean_assistant:
        prompt_parts.append(f"Ответ ассистента:\n{clean_assistant[:1000]}")

    parsed_facts: list[dict] | None = None
    try:
        data = await post_chat_completion(
            client,
            ROUTER_MODEL,
            [
                {"role": "system", "content": _MEMORY_SYSTEM_PROMPT},
                {"role": "user", "content": "\n\n".join(prompt_parts)},
            ],
            temperature=0.0,
            num_predict=180,
            timeout_seconds=15.0,
            think=False,
        )
        content = str(data.get("message", {}).get("content", ""))
        parsed_facts = _parse_llm_facts_json(content)
    except (
        OllamaConnectionError,
        OllamaModelNotFoundError,
        OllamaAPIError,
        httpx.HTTPError,
        ValueError,
    ) as exc:
        logger.debug("LLM-извлечение памяти недоступно (%s), использую эвристику", exc)

    if parsed_facts is not None:
        if parsed_facts:
            return parsed_facts
        heuristic = heuristic_extract_facts(clean_user)
        if heuristic:
            return heuristic
    else:
        heuristic = heuristic_extract_facts(clean_user)
        if heuristic:
            return heuristic

    # При ручной кнопке «Запомнить» сохраняем сжатый тезис, если явных шаблонов не нашлось
    if force_manual:
        source_text = clean_user or clean_assistant
        compact = re.sub(r"\s+", " ", source_text).strip()
        if len(compact) >= 5:
            snippet = compact[:180] + ("…" if len(compact) > 180 else "")
            return [{"fact": snippet, "category": "general"}]

    return []


async def extract_and_store_memory(
    client: httpx.AsyncClient,
    user_id: int,
    user_text: str,
    assistant_text: str,
    chat_id: str | None,
    db_path: Path | str,
    *,
    force_manual: bool = False,
    semaphore: asyncio.Semaphore | None = None,
) -> list[dict]:
    """Извлекает важные факты и сохраняет только новые в SQLite global_memory."""
    async def _run() -> list[dict]:
        existing = await asyncio.to_thread(list_memory_facts, user_id, db_path)
        candidates = await extract_durable_facts(
            client,
            user_text,
            assistant_text=assistant_text,
            existing_facts=existing,
            force_manual=force_manual,
        )

        added: list[dict] = []
        for item in candidates:
            saved = await asyncio.to_thread(
                add_memory_fact,
                user_id,
                item["fact"],
                item.get("category", "general"),
                chat_id,
                db_path,
            )
            if saved is not None:
                added.append(saved)
        return added

    if semaphore is not None:
        async with semaphore:
            return await _run()
    return await _run()
