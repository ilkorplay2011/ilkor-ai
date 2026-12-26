"""Эвристики роутинга моделей, определение языка и системные промпты режима размышлений."""

from __future__ import annotations

import re

from config import (
    AUTO_PRO_LENGTH_THRESHOLD,
    FLASH_MODEL_ID,
    MAX_MEMORY_FACTS_IN_PROMPT,
    MAX_MEMORY_PROMPT_CHARS,
    PRO_MODEL_ID,
    TRIVIAL_THINK_MAX_CHARS,
    get_thinking_depth_profile,
    normalize_thinking_level,
    resolve_model_id,
)
from backend.ollama.filters import NO_THINK_DIRECT_ANSWER_RULE, _STRAY_THINK_TAG_RE, strip_think_tags

_CATEGORY_PATTERN = re.compile(r"\b(FLASH_LITE|PRO|FLASH|COMPLEX|SIMPLE)\b")

_FLASH_LITE_GREETING_RE = re.compile(
    r"^(?:привет(?:ик|ствую)?|здравствуй(?:те)?|добр(?:ое\s+утро|ый\s+день|ый\s+вечер)|"
    r"хай|hello|hi|hey|спасибо|благодарю|thx|thanks|пока|до\s+свидания|"
    r"как\s+дела|что\s+нового|кто\s+ты|ты\s+кто|ок|окей|ok|да|нет|понятно|ясно)[!.,?\s]*$",
    re.IGNORECASE,
)

_FLASH_TASK_HINT_RE = re.compile(
    r"(?:\b(?:python|js|javascript|typescript|html|css|bash|git|api|json|regex|код|скрипт|функци|класс|перевед|перевод|объясни|помоги)\b|[{}[\]();=<>]|```)",
    re.IGNORECASE,
)

_PRO_HEURISTIC_PATTERN = re.compile(
    r"(?:\b(?:тз|mvp|crm|erp|saas|kpi|sla|roi|sql|docker|kubernetes|k8s|fastapi|oauth|jwt|rag|solid)\b|"
    r"техническ\w*\s+задан|"
    r"план\w*\s+проект|"
    r"глубок\w*\s+анализ|"
    r"подробн\w*\s+(?:разбор|анализ|план|сравнен)|"
    r"сравни\w*\s+подход|плюсы\s+и\s+минусы|"
    r"напиши\s+(?:код|скрипт|программ|функци|класс|сервис|парсер)|"
    r"исправ\w*\s+(?:код|ошибк|баг)|логическ\w*\s+задач|реши\s+(?:задач|уравнен)|"
    r"архитектур|декомпозиц|оптимизац|рефакторинг|отлад|traceback|stack\s*trace|"
    r"докаж|теорем|алгоритм\w*\s+сложност|многопоточн|асинхронн|"
    r"коммерческ\w*\s+предложен|дорожн\w*\s+карт|аудит\s+безопасност)",
    re.IGNORECASE,
)

_TRIVIAL_MESSAGE_RE = re.compile(
    r"^(?:привет(?:ик|ствую)?|дарова|здаров[ао]?|здравствуй(?:те)?|ку|хай|йоу|"
    r"добр(?:ое\s+утро|ый\s+день|ый\s+вечер|ой\s+ночи)|"
    r"hi|hello|hey|sup|yo|gm|bye|goodbye|ok|okay|k|yep|yeah|nope|no|yes|"
    r"thx|thanks|thank\s+you|please|pls|"
    r"спасибо|спс|благодарю|пожалуйста|пж|ок|окей|ага|угу|да|нет|понятно|ясно|круто|класс|супер|отлично|ладно|хорошо|пока|до\s+свидания|"
    r"как\s+дела|что\s+нового|кто\s+ты|ты\s+кто|"
    r"გამარჯობა(?:თ)?|სალამი|მადლობა|დიახ|არა|კარგი|ოკ|გასაგებია|ნახვამდის)"
    r"(?:\s*[!.,?)]*\s*(?:друг|бро|бот|чат|илкор|ilkor)?\s*[!.,?)]*)$",
    re.IGNORECASE,
)

_TRIVIAL_DISQUALIFIER_RE = re.compile(r"```|\d|[=+/*^{}<>|\\]")

_COMPLEX_THINK_RE = re.compile(
    r"(?:архитектур|отлад|сравн|плюсы\s+и\s+минусы|пошагов\w*\s+разбор|"
    r"глубок\w*\s+анализ|доказательств|докажи|теорем|уравнен|математ|"
    r"оптимизац|рефакторинг|алгоритм|аудит|техническ\w*\s+задан|"
    r"\barchitecture\b|\bdebug|\bcompare|\bproof\b|\bstep[- ]by[- ]step|\balgorithm|\boptimize)",
    re.IGNORECASE,
)


def _extract_explicit_category(raw_text: str) -> str | None:
    cleaned = strip_think_tags(raw_text or "").strip().upper()
    match = _CATEGORY_PATTERN.search(cleaned)
    if not match:
        return None
    token = match.group(1)
    if token in {"PRO", "COMPLEX"}:
        return "PRO"
    if token in {"FLASH_LITE", "SIMPLE"}:
        return "FLASH_LITE"
    return "FLASH"


def parse_router_category(raw_text: str) -> str:
    """Извлекает уровень сложности (FLASH_LITE, FLASH или PRO) из ответа роутера."""
    return _extract_explicit_category(raw_text) or "FLASH"


def heuristic_route_category(
    text: str,
    *,
    has_attachments: bool = False,
    search_enabled: bool = False,
) -> str:
    """Эвристическая оценка сложности задачи для Авто-роутера."""
    if has_attachments or search_enabled:
        return "PRO"
    source = (text or "").strip()
    if not source:
        return "FLASH_LITE"
    if len(source) > AUTO_PRO_LENGTH_THRESHOLD or _PRO_HEURISTIC_PATTERN.search(source):
        return "PRO"
    if _FLASH_LITE_GREETING_RE.match(source):
        return "FLASH_LITE"
    if len(source) <= 45 and not _FLASH_TASK_HINT_RE.search(source):
        return "FLASH_LITE"
    return "FLASH"


def _build_router_prompt(messages: list[dict]) -> str:
    """Формирует компактный запрос к роутеру по последнему сообщению пользователя."""
    last_user_idx = -1
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            last_user_idx = idx
            break

    if last_user_idx == -1:
        return ""

    latest_text = str(messages[last_user_idx].get("content", "")).strip()
    if len(latest_text) < 40 and last_user_idx > 0:
        prev_content = str(messages[last_user_idx - 1].get("content", "")).strip()
        if prev_content:
            snippet = prev_content[:200]
            return f"Предыдущий контекст: {snippet}\n\nТекущий запрос пользователя: {latest_text}"
    return latest_text


def is_trivial_message(text: str) -> bool:
    """Возвращает True для коротких бытовых реплик (приветствий, благодарностей, подтверждений)."""
    cleaned = " ".join(str(text or "").split()).strip()
    if not cleaned or len(cleaned) > 30:
        return False
    if _TRIVIAL_DISQUALIFIER_RE.search(cleaned):
        return False
    return bool(_TRIVIAL_MESSAGE_RE.match(cleaned))


def resolve_effective_thinking_level(
    requested_level: str | None,
    user_text: str,
    model_id: str | None = None,
) -> str:
    """Определяет эффективный уровень глубины (low | medium | high) с учётом тривиальных реплик и auto."""
    req = normalize_thinking_level(requested_level)
    source = str(user_text or "").strip()
    if is_trivial_message(source):
        return "low"
    if req in ("low", "medium", "high"):
        return req
    if not source:
        return "low"
    if (
        len(source) > 220
        or "```" in source
        or _COMPLEX_THINK_RE.search(source)
        or _PRO_HEURISTIC_PATTERN.search(source)
    ):
        return "high"
    if _FLASH_TASK_HINT_RE.search(source) or len(source) > 65:
        return "medium"
    return "low"


def detect_user_language_label(user_text: str) -> str:
    """Определяет целевой язык ответа/мыслей для внутренней директивы модели."""
    raw = str(user_text or "")
    if re.search(r"[\u10A0-\u10FF]", raw):
        return "грузинском языке (Georgian)"
    if re.search(r"[\u0400-\u04FF]", raw):
        return "русском языке (Russian)"
    if re.search(r"[A-Za-z]", raw):
        return "английском языке (English)"
    return "языке сообщения пользователя"


def build_user_think_language_suffix(user_text: str) -> str:
    """Возвращает языковой суффикс строго на языке пользователя без посторонних слов."""
    raw = str(user_text or "")
    if re.search(r"[\u10A0-\u10FF]", raw):
        return "[შიდა მსჯელობა და საბოლოო პასუხი დაწერე მხოლოდ ქართულ ენაზე.]"
    if re.search(r"[\u0400-\u04FF]", raw):
        return "[Внутренние рассуждения и ответ пиши строго на русском языке.]"
    if re.search(r"[A-Za-z]", raw):
        return "[Write both internal reasoning and the final answer strictly in English.]"
    return "[Внутренние рассуждения и ответ пиши строго на языке сообщения.]"


def build_flash_think_system_prompt(
    *,
    thinking_level: str | None = "auto",
    user_text: str = "",
    search_results: list[dict] | None = None,
    memory_facts: list[dict] | None = None,
    search_enabled: bool = False,
    folder_system_prompt: str | None = None,
    folder_name: str | None = None,
) -> str:
    """Собирает максимально компактный системный промпт для Ilkor AI 1.5 Flash в режиме мыслей."""
    if str(user_text or "").strip():
        effective_level = resolve_effective_thinking_level(
            thinking_level, user_text, FLASH_MODEL_ID
        )
    else:
        req = normalize_thinking_level(thinking_level)
        effective_level = "medium" if req == "auto" else req

    level_labels = {
        "low": "Лёгкий",
        "medium": "Средний",
        "high": "Глубокий",
    }
    level_label = level_labels.get(effective_level, "Средний")
    parts = [
        (
            "Ты — Ilkor AI 1.5 Flash (разработка Ilkor). "
            "Внутренние рассуждения и финальный ответ веди строго на языке сообщения пользователя; "
            "не используй английские заголовки вроде «Thinking Process:» и китайские, японские или корейские символы (CJK)."
        ),
        (
            f"[Режим глубины: {level_label}] "
            "Кратко наметь решение в 2–3 предложениях строго на языке пользователя "
            "и сразу дай полный готовый ответ."
        ),
    ]

    clean_folder_prompt = str(folder_system_prompt or "").strip()
    if clean_folder_prompt:
        clean_folder_name = str(folder_name or "").strip()
        header = f"[Папка «{clean_folder_name}»]" if clean_folder_name else "[Инструкция папки]"
        parts.append(f"{header}\n{clean_folder_prompt}")

    if memory_facts:
        mem_lines = ["[Память о пользователе]"]
        used_mem_chars = 0
        for item in memory_facts[:MAX_MEMORY_FACTS_IN_PROMPT]:
            fact_str = str(item.get("fact", "")).strip()
            if not fact_str:
                continue
            if used_mem_chars + len(fact_str) > MAX_MEMORY_PROMPT_CHARS:
                break
            mem_lines.append(f"- {fact_str}")
            used_mem_chars += len(fact_str)
        if len(mem_lines) > 1:
            parts.append("\n".join(mem_lines))

    if search_results:
        parts.append(
            "[Поиск] Опирайся строго на прямые факты из <search_results> в сообщении пользователя "
            "и указывай источники в квадратных скобках [1], [2]. "
            "Если в источнике персона прямо названа с нужной должностью (например, «министр обороны Имя» или «Incumbent: Имя»), "
            "сразу дай прямой ответ с этим именем — не требуй буквального упоминания текущего года. "
            "КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО делать собственные логические выводы, домысливать, склеивать косвенные упоминания "
            "или утверждать, что должности, персоны либо события не существует, если в новостных сниппетах не названо имя. "
            "Если в найденных источниках нет прямого ответа на вопрос пользователя, честно отмечай и прямо напиши, "
            "что в найденных источниках точного ответа нет (не выдумывай имена, должности и даты)."
        )
    elif search_enabled:
        parts.append(
            "[Поиск] Веб-поиск не дал результатов; честно отмечай и прямо напиши, что в найденных источниках точного ответа нет, "
            "и запрещено делать выводы об отсутствии должности/события или выдумывать факты и даты."
        )

    return "\n\n".join(parts)


def build_thinking_system_prefix(
    *,
    think_enabled: bool,
    thinking_level: str | None = "auto",
    base_think_instruction: str = "",
    user_text: str = "",
    is_trivial: bool | None = None,
    model_id: str | None = None,
) -> str:
    """Собирает лаконичный системный префикс глубины и рассуждений без XML-тегов."""
    canonical_model = resolve_model_id(model_id) if model_id else None
    is_flash_model = canonical_model == FLASH_MODEL_ID
    is_trivial_flag = is_trivial_message(user_text) if is_trivial is None else bool(is_trivial)
    if is_trivial_flag:
        effective_level = "low"
    elif str(user_text or "").strip():
        effective_level = resolve_effective_thinking_level(
            thinking_level, user_text, canonical_model or ""
        )
    else:
        req = normalize_thinking_level(thinking_level)
        effective_level = "medium" if req == "auto" else req

    profile = get_thinking_depth_profile(effective_level, canonical_model)
    parts: list[str] = []

    if is_trivial_flag:
        if think_enabled:
            parts.append(
                "СТРОГОЕ ПРАВИЛО ДЛЯ ВНУТРЕННИХ РАССУЖДЕНИЙ: "
                "И внутренние рассуждения, и финальный ответ пиши строго на языке сообщения пользователя "
                "(русском, английском или грузинском) — без английских заголовков вроде «Thinking Process:» и без CJK."
            )
            parts.append(
                "Это короткая бытовая реплика: подумай максимум 1 короткую фразу на языке пользователя "
                "и сразу ответь дружелюбно и лаконично."
            )
        else:
            parts.append(
                "Это короткая бытовая реплика: сразу ответь дружелюбно и лаконично на языке пользователя, "
                "без внутреннего монолога и плана ответа вслух."
            )
        return "\n\n".join(parts)

    if think_enabled:
        if is_flash_model:
            flash_level_directives = {
                "low": (
                    "[Режим глубины: Лёгкий] "
                    "Кратко наметь решение в 1–2 предложениях строго на языке пользователя "
                    "и сразу переходи к ясному, полному ответу."
                ),
                "medium": (
                    "[Режим глубины: Средний] "
                    "Кратко наметь решение в 2–3 предложениях строго на языке пользователя "
                    "и сразу переходи к ясному, полному ответу."
                ),
                "high": (
                    "[Режим глубины: Глубокий] "
                    "Кратко наметь ключевые шаги решения в 2–3 предложениях строго на языке пользователя, "
                    "учитывая важные детали, и сразу переходи к ясному, полному ответу."
                ),
            }
            return flash_level_directives.get(effective_level, flash_level_directives["medium"])
        if base_think_instruction and not _STRAY_THINK_TAG_RE.search(str(base_think_instruction)):
            parts.append(str(base_think_instruction).strip())
        think_lang_rule = (
            "СТРОГОЕ ПРАВИЛО ДЛЯ ВНУТРЕННИХ РАССУЖДЕНИЙ: "
            "И внутренние рассуждения, и финальный ответ пиши строго на языке сообщения пользователя "
            "(русском, английском или грузинском) — никогда не переключайся на английские заголовки вроде «Thinking Process:» "
            "и не используй китайские, японские или корейские символы и пунктуацию (CJK)."
        )
        parts.append(think_lang_rule)
        think_instr = str(profile.get("think_instruction") or "").strip()
        if think_instr:
            parts.append(think_instr)
    else:
        parts.append(NO_THINK_DIRECT_ANSWER_RULE)
        answer_only_instr = str(profile.get("answer_only_instruction") or "").strip()
        if answer_only_instr:
            parts.append(answer_only_instr)
    return "\n\n".join(parts)

