"""Асинхронный клиент для взаимодействия с локальным API Ollama."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncGenerator

import httpx

from config import (
    AUTO_PRO_LENGTH_THRESHOLD,
    FLASH_LITE_15_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    FLASH_MODEL_ID,
    FLASH_TEMPERATURE,
    MAX_MEMORY_FACTS_IN_PROMPT,
    MAX_MEMORY_PROMPT_CHARS,
    OLLAMA_BASE_URL,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_NUM_CTX,
    OLLAMA_THINK_NUM_PREDICT,
    OLLAMA_THINK_REPEAT_PENALTY,
    OLLAMA_TIMEOUT,
    PRO_MODEL_ID,
    ROUTER_CATEGORY_TO_MODEL,
    ROUTER_MAX_TOKENS,
    ROUTER_MODEL,
    ROUTER_SYSTEM_PROMPT,
    ROUTER_TEMPERATURE,
    ROUTER_TIMEOUT_SECONDS,
    STREAM_READ_TIMEOUT_SECONDS,
    TRIVIAL_THINK_MAX_CHARS,
    get_ollama_model_name,
    get_thinking_depth_profile,
    model_supports_thinking,
    normalize_thinking_level,
    resolve_model_id,
)

logger = logging.getLogger("ilkor.ollama")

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

_THINK_TAG_BLOCK_RE = re.compile(
    r"<(?:think|thinking|thought)>.*?</(?:think|thinking|thought)>\s*",
    re.IGNORECASE | re.DOTALL,
)
_STRAY_THINK_TAG_RE = re.compile(r"</?(?:think|thinking|thought)>", re.IGNORECASE)
_THINK_OPEN_TAG_RE = re.compile(r"<(?:think|thinking|thought)>", re.IGNORECASE)
_THINK_CLOSE_TAG_RE = re.compile(r"</(?:think|thinking|thought)>\s*", re.IGNORECASE)
_CJK_IDEOGRAPHS_RE = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]+"
)
_CJK_PUNCT_RE = re.compile(r"[\u3000-\u303f\uff01-\uffef]+")
_STRAY_CJK_RE = re.compile(
    r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af\u1100-\u11ff\u3130-\u318f\uff01-\uffef]+"
)
_EXPLICIT_CJK_REQUEST_RE = re.compile(
    r"(китайск|японск|корейск|иероглиф|\bchinese\b|\bjapanese\b|\bkorean\b|"
    r"\bkanji\b|\bhanzi\b|\bmandarin\b|\bcjk\b|ჩინურ|იაპონურ|იეროგლიფ)",
    re.IGNORECASE,
)

NO_THINK_DIRECT_ANSWER_RULE = (
    "СТРОГОЕ ПРАВИЛО ПРЯМОГО ОТВЕТА: Режим размышлений выключен — "
    "категорически запрещено писать вслух внутренний план ответа, анализ запроса, черновик или рассуждения о том, "
    "что спросил пользователь (например: «Хорошо, пользователь спрашивает...», «Нужно сообщить пользователю...», «Thinking Process:»). "
    "Начинай сразу с готового чистого ответа пользователю."
)

_MONOLOGUE_OPENER_RE = re.compile(
    r"^(?:"
    r"(?:#{1,4}\s*|\*\*)?(?:thinking\s+process|internal\s+monologue|chain\s+of\s+thought|reasoning\s+steps?|"
    r"анализ\s+запроса|план\s+ответа|ход\s+мыслей|внутренние\s+размышления)\s*[:\*]*"
    r"|(?:хорошо|ладно|итак|так|посмотрим|проверим|давай(?:те)?)[,.:!\s]+(?:"
    r"пользователь\b|вопрос\s+пользователя\b|нужно\s+(?:сообщить|ответить|проверить|сказать)|"
    r"мне\s+нужно\b|я\s+должен\b|в\s+источниках\b|в\s+результатах\s+поиска\b|проверим\s+источники\b|разбер[её]мся\b)"
    r"|(?:пользователь\s+(?:спрашивает|зада[её]т|просит|интересуется|хочет\s+узнать)|"
    r"(?:мне\s+)?нужно\s+(?:сообщить|ответить|сказать)\s+пользователю|"
    r"надо\s+(?:сообщить|ответить|сказать)\s+пользователю|"
    r"я\s+должен\s+(?:сообщить|ответить|сказать)\s+пользователю|"
    r"проверим\s+(?:найденные\s+)?источники|посмотрим\s+в\s+источники)"
    r"|(?:okay|alright|let'?s\s+see|hmm)[,.:!\s]+(?:"
    r"the\s+user\s+(?:is\s+asking|asks|wants)|i\s+(?:need|should|must)\s+to|let\s+me\s+check)"
    r"|(?:the\s+user\s+(?:is\s+asking|asks|wants\s+to\s+know)|"
    r"i\s+(?:need|should|must)\s+to\s+(?:tell|inform|answer)\s+the\s+user)"
    r")",
    re.IGNORECASE,
)

_MONOLOGUE_CONT_PARA_RE = re.compile(
    r"^(?:"
    r"(?:мне\s+)?нужно\s+(?:сообщить|ответить|проверить|сказать|указать)|"
    r"надо\s+(?:сообщить|ответить|сказать)|"
    r"я\s+должен\s+(?:сообщить|ответить|сказать|написать)|"
    r"следовательно,?\s+(?:я\s+)?(?:должен|нужно|сообщу|отвечу)|"
    r"итак,?\s+(?:я\s+)?(?:отвечу|сообщу|нужно|надо)|"
    r"(?:по\s+правилам|согласно\s+инструкции|в\s+<search_results>|в\s+результатах\s+поиска\s+нет\s+упоминания)|"
    r"(?:проверим|посмотрим)\s+(?:источники|сниппеты|выдачу)|"
    r"пользователь\s+(?:спрашивает|просит|хочет)|"
    r"(?:step\s+\d+\s*:|wait,|let\s+me\s+|i\s+(?:should|need\s+to|will)\s+(?:tell|inform|respond|check)|"
    r"therefore,?\s+i\s+(?:should|must|will)|based\s+on\s+the\s+(?:instructions|rules))"
    r")",
    re.IGNORECASE,
)

_ANSWER_LABEL_PREFIX_RE = re.compile(
    r"^(?:\*\*)?(?:финальный\s+ответ|итоговый\s+ответ|ответ|final\s+answer|answer)\s*:\s*(?:\*\*)?\s*",
    re.IGNORECASE,
)

_MONOLOGUE_LEADING_WORDS: tuple[str, ...] = (
    "хорошо",
    "ладно",
    "итак",
    "так",
    "посмотрим",
    "проверим",
    "давай",
    "пользователь",
    "нужно",
    "мне нужно",
    "надо",
    "я должен",
    "анализ запроса",
    "план ответа",
    "ход мыслей",
    "внутренние размышления",
    "thinking process",
    "internal monologue",
    "chain of thought",
    "reasoning",
    "okay",
    "alright",
    "let's see",
    "lets see",
    "hmm",
    "the user",
    "i need",
    "i should",
    "i must",
    "**thinking",
    "### thinking",
    "## thinking",
    "# thinking",
)


def _could_be_monologue_prefix(text: str) -> bool:
    """Возвращает True, если начало строки совпадает с потенциальным префиксом внутреннего монолога."""
    probe = str(text or "").lstrip(" \t\r\n").lower()
    if not probe:
        return True
    for word in _MONOLOGUE_LEADING_WORDS:
        if probe.startswith(word) or word.startswith(probe):
            return True
    return False


def _is_monologue_paragraph(paragraph: str, *, is_first: bool = False) -> bool:
    clean = str(paragraph or "").strip()
    if not clean:
        return False
    if _MONOLOGUE_OPENER_RE.match(clean):
        return True
    if not is_first and _MONOLOGUE_CONT_PARA_RE.match(clean):
        return True
    return False


def strip_untagged_monologue_prefix(text: str) -> str:
    """Отсекает нетегованный внутренний монолог ('Хорошо, пользователь спрашивает...', 'Thinking Process:') до первого абзаца финального ответа."""
    if not text:
        return ""
    raw = str(text)
    stripped_lead = raw.lstrip(" \t\r\n")
    if not stripped_lead or not _MONOLOGUE_OPENER_RE.match(stripped_lead):
        return raw

    # 1. Пробуем отсечь по абзацам (\n\n)
    para_parts = re.split(r"(\r?\n\s*\r?\n)", stripped_lead)
    paragraphs = [para_parts[i] for i in range(0, len(para_parts), 2)]
    separators = [para_parts[i] for i in range(1, len(para_parts), 2)]

    if len(paragraphs) > 1:
        drop_idx = 0
        while drop_idx < len(paragraphs) and _is_monologue_paragraph(
            paragraphs[drop_idx], is_first=(drop_idx == 0)
        ):
            drop_idx += 1
        if 0 < drop_idx < len(paragraphs):
            rebuilt = paragraphs[drop_idx]
            for j in range(drop_idx, len(separators)):
                rebuilt += separators[j] + paragraphs[j + 1]
            rebuilt = _ANSWER_LABEL_PREFIX_RE.sub("", rebuilt.lstrip("\r\n"))
            if rebuilt.strip():
                return rebuilt

    # 2. Если абзацы разделены одиночным переносом строки (\n)
    lines = stripped_lead.splitlines(keepends=True)
    if len(lines) > 1:
        drop_line = 0
        while drop_line < len(lines) and (
            not lines[drop_line].strip()
            or _is_monologue_paragraph(lines[drop_line], is_first=(drop_line == 0))
            or _ANSWER_LABEL_PREFIX_RE.fullmatch(lines[drop_line].strip())
        ):
            drop_line += 1
        if 0 < drop_line < len(lines):
            tail = "".join(lines[drop_line:]).lstrip("\r\n")
            tail = _ANSWER_LABEL_PREFIX_RE.sub("", tail)
            if tail.strip():
                return tail

    # 3. Одиночный абзац: отсекаем явный заголовок вида "Thinking Process: ... Ответ: ..."
    label_match = re.search(
        r"(?:^|\n|\.\s+)(?:\*\*)?(?:финальный\s+ответ|итоговый\s+ответ|ответ|final\s+answer)\s*:\s*(?:\*\*)?\s*",
        stripped_lead,
        flags=re.IGNORECASE,
    )
    if label_match:
        tail = stripped_lead[label_match.end() :].lstrip("\r\n")
        if tail.strip():
            return tail

    return raw


class _MonologueStreamGuard:
    """Потоковый буфер на старте ответа при think=False: отсекает нетегованный монолог без задержки для обычных ответов."""

    _MAX_BUFFER_CHARS = 1500
    _DECISION_MIN_CHARS = 42

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = bool(enabled)
        self._passthrough = not self._enabled
        self._buf = ""

    def feed(self, delta: str) -> str:
        if not delta:
            return ""
        if self._passthrough:
            return delta
        self._buf += delta
        lead = self._buf.lstrip(" \t\r\n")
        if not lead:
            return ""

        # Если начало точно НЕ может быть внутренним монологом — мгновенно переходим в passthrough без задержки
        if not _could_be_monologue_prefix(lead):
            out = self._buf
            self._buf = ""
            self._passthrough = True
            return out

        # Если буфер уже длиннее порога, но регулярка монолога НЕ совпала — это обычный ответ
        if len(lead) >= self._DECISION_MIN_CHARS and not _MONOLOGUE_OPENER_RE.match(lead):
            out = self._buf
            self._buf = ""
            self._passthrough = True
            return out

        # Монолог подтверждён: ждём границу абзаца (\n\n) и проверяем, начался ли чистый финальный ответ
        if _MONOLOGUE_OPENER_RE.match(lead):
            cleaned = strip_untagged_monologue_prefix(self._buf)
            if cleaned != self._buf and cleaned.strip():
                # Убеждаемся, что после отсечённого монолога уже есть не-монологовый текст
                if not _could_be_monologue_prefix(cleaned) or len(cleaned.strip()) >= self._DECISION_MIN_CHARS:
                    self._buf = ""
                    self._passthrough = True
                    return cleaned

        if len(self._buf) >= self._MAX_BUFFER_CHARS:
            out = strip_untagged_monologue_prefix(self._buf)
            self._buf = ""
            self._passthrough = True
            return out

        return ""

    def flush(self) -> str:
        if not self._buf:
            return ""
        out = strip_untagged_monologue_prefix(self._buf) if not self._passthrough else self._buf
        self._buf = ""
        self._passthrough = True
        return out


def strip_think_tags(text: str) -> str:
    """Удаляет блоки рассуждений (<think>/<thinking>/<thought>), незакрытые хвосты и одиночные теги."""
    if not text:
        return ""
    without_blocks = _THINK_TAG_BLOCK_RE.sub("", text)
    # Если остался незакрытый открывающий тег — отрезаем хвост рассуждений, не пуская его в content
    open_match = _THINK_OPEN_TAG_RE.search(without_blocks)
    if open_match:
        without_blocks = without_blocks[: open_match.start()]
    # Если остался ведущий фрагмент до одиночного закрывающего тега — также вырезаем его
    close_match = _THINK_CLOSE_TAG_RE.search(without_blocks)
    if close_match:
        without_blocks = without_blocks[close_match.end() :]
    return _STRAY_THINK_TAG_RE.sub("", without_blocks).lstrip("\r\n")


def contains_cjk(text: str) -> bool:
    """Проверяет, содержит ли строка символы CJK (китайские/японские иероглифы)."""
    return bool(text and _STRAY_CJK_RE.search(text))


def should_allow_cjk(user_message: str = "") -> bool:
    """Разрешает CJK-символы только если пользователь писал на CJK или просил перевод/разбор языка."""
    raw = str(user_message or "")
    return bool(_STRAY_CJK_RE.search(raw) or _EXPLICIT_CJK_REQUEST_RE.search(raw))


def sanitize_unexpected_cjk(
    text: str,
    *,
    user_message: str | None = None,
    allow_cjk: bool | None = None,
    collapse_spaces: bool = False,
) -> str:
    """Удаляет случайные CJK-иероглифы и китайскую/японскую пунктуацию, если запрос пользователя не на CJK."""
    if not text:
        return ""
    effective_allow = (
        should_allow_cjk(user_message or "") if allow_cjk is None else bool(allow_cjk)
    )
    if effective_allow or not _STRAY_CJK_RE.search(text):
        return text
    cleaned = _CJK_IDEOGRAPHS_RE.sub("", text)
    # Если между словами осталась одиночная восточноазиатская запятая/точка («Привет，мир»), заменяем на пробел/запятую,
    # иначе просто удаляем CJK-пунктуацию без склейки слов.
    cleaned = re.sub(r"(?<=\w)[，、]+(?=\w)", ", ", cleaned)
    cleaned = re.sub(r"(?<=\w)[。；：]+(?=\w)", ". ", cleaned)
    cleaned = _CJK_PUNCT_RE.sub("", cleaned)
    if collapse_spaces:
        cleaned = re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned)
        cleaned = re.sub(r"[ \t]+([,.;:!?])", r"\1", cleaned)
    return cleaned


def _longest_partial_tag_prefix(text: str, tag: str) -> int:
    """Возвращает длину максимального суффикса строки, совпадающего с префиксом тега."""
    lower_text = text.lower()
    max_len = min(len(tag) - 1, len(lower_text))
    for size in range(max_len, 0, -1):
        if lower_text.endswith(tag[:size]):
            return size
    return 0


def _longest_partial_any_prefix(text: str, tags: tuple[str, ...]) -> int:
    """Возвращает максимальную длину частичного суффикса среди набора тегов."""
    return max((_longest_partial_tag_prefix(text, tag) for tag in tags), default=0)


def _find_earliest_tag(lower_buf: str, tags: tuple[str, ...]) -> tuple[int, str]:
    """Ищет самый ранний тег из списка в буфере в нижнем регистре."""
    best_idx = -1
    best_tag = ""
    for tag in tags:
        idx = lower_buf.find(tag)
        if idx != -1 and (best_idx == -1 or idx < best_idx):
            best_idx = idx
            best_tag = tag
    return best_idx, best_tag


class ThinkingStreamSplitter:
    """Разделяет потоковый вывод Ollama на размышления (<think>/<thinking>/<thought>/native) и основной текст."""

    _OPEN_TAGS = ("<thinking>", "<think>", "<thought>")
    _CLOSE_TAGS = ("</thinking>", "</think>", "</thought>")

    def __init__(self, allow_thinking: bool = True) -> None:
        self.allow_thinking = bool(allow_thinking)
        self._in_think = False
        self._buffer = ""
        self._just_closed_think = False
        self._has_emitted_content = False

    @property
    def in_think(self) -> bool:
        """Возвращает True, если поток в данный момент находится внутри незакрытого блока рассуждений."""
        return self._in_think

    def feed(self, native_thinking: str = "", raw_content: str = "") -> tuple[str, str]:
        """Принимает очередной чанк Ollama и возвращает кортеж (thinking_delta, content_delta)."""
        thinking_parts: list[str] = []
        content_parts: list[str] = []

        if native_thinking and self.allow_thinking:
            thinking_parts.append(native_thinking)

        if raw_content:
            self._buffer += raw_content
            while self._buffer:
                if self._in_think:
                    lower_buf = self._buffer.lower()
                    close_idx, matched_close = _find_earliest_tag(lower_buf, self._CLOSE_TAGS)
                    if close_idx != -1:
                        think_chunk = self._buffer[:close_idx]
                        if self.allow_thinking and think_chunk:
                            thinking_parts.append(think_chunk)
                        self._buffer = self._buffer[close_idx + len(matched_close) :]
                        self._in_think = False
                        self._just_closed_think = True
                        continue

                    keep = _longest_partial_any_prefix(self._buffer, self._CLOSE_TAGS)
                    emit_len = len(self._buffer) - keep
                    if emit_len > 0:
                        if self.allow_thinking:
                            thinking_parts.append(self._buffer[:emit_len])
                        self._buffer = self._buffer[emit_len:]
                    break

                if self._just_closed_think:
                    stripped = self._buffer.lstrip("\r\n")
                    if stripped:
                        self._buffer = stripped
                        self._just_closed_think = False
                    else:
                        self._buffer = ""
                        break

                lower_buf = self._buffer.lower()
                open_idx, matched_open = _find_earliest_tag(lower_buf, self._OPEN_TAGS)
                if open_idx != -1:
                    before = self._buffer[:open_idx]
                    if before:
                        content_parts.append(before)
                        if before.strip():
                            self._has_emitted_content = True
                    self._buffer = self._buffer[open_idx + len(matched_open) :].lstrip("\r\n")
                    self._in_think = True
                    continue

                # Если модель закрыла блок </think>/</thinking>/</thought> до начала основного ответа,
                # относим накопленное строго к thinking (или отбрасываем при allow_thinking=False), не пуская в content.
                stray_close_idx, matched_stray = _find_earliest_tag(lower_buf, self._CLOSE_TAGS)
                if stray_close_idx != -1:
                    before = self._buffer[:stray_close_idx]
                    if before:
                        if not self._has_emitted_content:
                            if self.allow_thinking:
                                thinking_parts.append(before)
                        else:
                            content_parts.append(before)
                    self._buffer = self._buffer[stray_close_idx + len(matched_stray) :].lstrip("\r\n")
                    continue

                keep_open = _longest_partial_any_prefix(self._buffer, self._OPEN_TAGS)
                keep_close = _longest_partial_any_prefix(self._buffer, self._CLOSE_TAGS)
                keep = max(keep_open, keep_close)
                emit_len = len(self._buffer) - keep
                if emit_len > 0:
                    chunk_text = self._buffer[:emit_len]
                    content_parts.append(chunk_text)
                    if chunk_text.strip():
                        self._has_emitted_content = True
                    self._buffer = self._buffer[emit_len:]
                break

        return "".join(thinking_parts), "".join(content_parts)

    def flush(self) -> tuple[str, str]:
        """Сбрасывает остаток буфера по завершении потока Ollama."""
        if not self._buffer:
            return "", ""
        remainder = self._buffer
        self._buffer = ""
        if self._in_think:
            return (remainder if self.allow_thinking else ""), ""
        return "", remainder


class OllamaConnectionError(Exception):
    """Ошибка подключения к локальному серверу Ollama."""


class OllamaModelNotFoundError(Exception):
    """Запрошенная модель не найдена в локальной Ollama."""

    def __init__(self, model: str, message: str | None = None) -> None:
        self.model = model
        super().__init__(message or f"Модель '{model}' не найдена в Ollama.")


class OllamaAPIError(Exception):
    """Общая ошибка ответа от Ollama API."""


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


def _normalize_model_names(models_payload: list[dict]) -> set[str]:
    """Собирает набор доступных имён моделей (включая базовые имена без :latest)."""
    names: set[str] = set()
    for item in models_payload:
        raw_name = str(item.get("name", "")).strip()
        if not raw_name:
            continue
        names.add(raw_name)
        if ":" in raw_name:
            base, tag = raw_name.split(":", 1)
            if tag == "latest":
                names.add(base)
    return names


async def check_ollama_status(client: httpx.AsyncClient) -> dict:
    """Проверяет доступность Ollama и возвращает список установленных моделей."""
    try:
        response = await client.get(
            f"{OLLAMA_BASE_URL}/api/tags",
            timeout=httpx.Timeout(2.5),
        )
        if response.status_code != 200:
            return {"online": False, "installed_models": []}
        data = response.json()
        raw_models = data.get("models", [])
        installed = sorted(_normalize_model_names(raw_models))
        return {"online": True, "installed_models": installed}
    except (httpx.HTTPError, ValueError):
        return {"online": False, "installed_models": []}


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


def _extract_error_message(raw_body: bytes, fallback: str) -> str:
    """Достаёт текст ошибки из JSON-ответа Ollama."""
    try:
        payload = json.loads(raw_body.decode("utf-8", errors="replace"))
        if isinstance(payload, dict) and payload.get("error"):
            return str(payload["error"])
    except (ValueError, UnicodeDecodeError):
        pass
    decoded = raw_body.decode("utf-8", errors="replace").strip()
    return decoded or fallback


def _extract_latest_user_text(messages: list[dict]) -> str:
    """Возвращает текст последнего сообщения пользователя."""
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            return str(messages[idx].get("content", "")).strip()
    return ""


def _is_flash_lite_model(raw_model: str | None, canonical_model: str) -> bool:
    """Возвращает True, если модель относится к семейству Flash-Lite."""
    raw_lower = str(raw_model or "").strip().lower()
    canon_lower = str(canonical_model or "").strip().lower()
    return (
        "flash-lite" in raw_lower
        or "flash-lite" in canon_lower
        or canonical_model in (FLASH_LITE_15_MODEL_ID, FLASH_LITE_MODEL_ID)
    )


async def post_chat_completion(
    client: httpx.AsyncClient,
    model: str,
    messages: list[dict],
    *,
    temperature: float = 0.0,
    num_predict: int = 128,
    timeout_seconds: float = ROUTER_TIMEOUT_SECONDS,
    think: bool = False,
) -> dict:
    """Выполняет одиночный non-stream запрос к `/api/chat` с num_ctx, keep_alive и fallback без think."""
    canonical_model = resolve_model_id(model)
    ollama_model = get_ollama_model_name(canonical_model)
    effective_think = (
        False
        if _is_flash_lite_model(model, canonical_model)
        else bool(think) and model_supports_thinking(canonical_model)
    )
    attempt_flags: list[bool | None] = [effective_think, None]
    timeout = httpx.Timeout(timeout_seconds, connect=5.0)

    for idx, use_think in enumerate(attempt_flags):
        payload: dict = {
            "model": ollama_model,
            "messages": messages,
            "stream": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": temperature,
                "num_predict": num_predict,
                "num_ctx": OLLAMA_NUM_CTX,
            },
        }
        if use_think is not None:
            payload["think"] = use_think

        try:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/chat",
                json=payload,
                timeout=timeout,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaConnectionError(
                f"Не удалось подключиться к Ollama по адресу {OLLAMA_BASE_URL}."
            ) from exc

        if response.status_code == 404:
            raise OllamaModelNotFoundError(
                ollama_model,
                _extract_error_message(response.content, f"Модель {ollama_model} не найдена"),
            )
        if response.status_code == 400 and use_think is not None and idx + 1 < len(attempt_flags):
            err_msg = _extract_error_message(response.content, "HTTP 400")
            logger.warning(
                "Модель %s не приняла параметр think=%s (%s); повторяю запрос без think",
                ollama_model,
                use_think,
                err_msg,
            )
            continue
        if response.status_code >= 400:
            raise OllamaAPIError(
                _extract_error_message(response.content, f"Ошибка Ollama (HTTP {response.status_code})")
            )

        try:
            return response.json()
        except ValueError as exc:
            raise OllamaAPIError(f"Некорректный JSON от Ollama: {exc}") from exc

    raise OllamaAPIError("Не удалось получить ответ от Ollama /api/chat.")


async def classify_intent(
    client: httpx.AsyncClient,
    messages: list[dict],
    *,
    has_pro_access: bool = True,
    has_attachments: bool = False,
    search_enabled: bool = False,
) -> tuple[str, str]:
    """Умный роутер режима Авто: выбирает Ilkor AI Flash-Lite, Flash (в т.ч. с think) или Pro."""
    latest_text = _extract_latest_user_text(messages)
    prompt_text = _build_router_prompt(messages)
    if not latest_text and not prompt_text:
        return "FLASH_LITE", FLASH_LITE_15_MODEL_ID

    heuristic_choice = heuristic_route_category(
        latest_text,
        has_attachments=has_attachments,
        search_enabled=search_enabled,
    )
    if heuristic_choice == "FLASH_LITE":
        return "FLASH_LITE", FLASH_LITE_15_MODEL_ID
    if heuristic_choice == "PRO":
        if has_pro_access:
            return "PRO", PRO_MODEL_ID
        return "FLASH_THINK", FLASH_MODEL_ID

    router_messages = [
        {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
        {"role": "user", "content": prompt_text},
    ]

    try:
        data = await post_chat_completion(
            client,
            ROUTER_MODEL,
            router_messages,
            temperature=ROUTER_TEMPERATURE,
            num_predict=ROUTER_MAX_TOKENS,
            timeout_seconds=ROUTER_TIMEOUT_SECONDS,
            think=False,
        )
    except (httpx.TimeoutException, httpx.HTTPError, OllamaAPIError) as exc:
        logger.warning("Авто-роутер завершился с ошибкой (%s), применяю эвристику", exc)
        fallback_cat = "FLASH" if (not has_pro_access and heuristic_choice == "PRO") else heuristic_choice
        return fallback_cat, ROUTER_CATEGORY_TO_MODEL.get(fallback_cat, FLASH_MODEL_ID)

    raw_content = str(data.get("message", {}).get("content", ""))
    explicit = _extract_explicit_category(raw_content)
    category = explicit or heuristic_choice
    if category == "PRO" and not has_pro_access:
        return "FLASH_THINK", FLASH_MODEL_ID
    target_model = ROUTER_CATEGORY_TO_MODEL.get(category, FLASH_MODEL_ID)
    return category, target_model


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


async def stream_chat_completion(
    client: httpx.AsyncClient,
    model: str,
    messages: list[dict],
    think: bool = True,
    thinking_level: str = "auto",
    allow_cjk: bool | None = None,
    is_trivial: bool | None = None,
) -> AsyncGenerator[dict, None]:
    """Потоково читает ответ от /api/chat Ollama с num_ctx, keep_alive и раздельным thinking-потоком."""
    canonical_model = resolve_model_id(model)
    ollama_model = get_ollama_model_name(canonical_model)
    supports_think = (
        False
        if _is_flash_lite_model(model, canonical_model)
        else model_supports_thinking(canonical_model)
    )
    effective_think = bool(think) and supports_think
    latest_user_text = _extract_latest_user_text(messages)
    effective_allow_cjk = (
        should_allow_cjk(latest_user_text)
        if allow_cjk is None
        else bool(allow_cjk)
    )
    trivial_flag = is_trivial_message(latest_user_text) if is_trivial is None else bool(is_trivial)
    effective_level = (
        "low"
        if trivial_flag
        else resolve_effective_thinking_level(thinking_level, latest_user_text, canonical_model)
    )
    if effective_think:
        if trivial_flag:
            max_thinking_chars = TRIVIAL_THINK_MAX_CHARS
        else:
            depth_profile = get_thinking_depth_profile(effective_level, canonical_model)
            raw_max_think = depth_profile.get("max_thinking_chars")
            default_cap = 1100 if canonical_model == FLASH_MODEL_ID else 7500
            max_thinking_chars = int(raw_max_think) if raw_max_think is not None else default_cap
    else:
        max_thinking_chars = None

    timeout = httpx.Timeout(
        connect=10.0,
        read=float(OLLAMA_TIMEOUT),
        write=30.0,
        pool=10.0,
    )

    attempt_flags: list[bool | None] = [effective_think, None]
    for idx, use_think in enumerate(attempt_flags):
        options: dict[str, int | float] = {
            "num_ctx": OLLAMA_NUM_CTX,
        }
        if canonical_model == FLASH_MODEL_ID:
            options["temperature"] = FLASH_TEMPERATURE
        if effective_think:
            options["repeat_penalty"] = OLLAMA_THINK_REPEAT_PENALTY
            options["num_predict"] = OLLAMA_THINK_NUM_PREDICT

        payload: dict = {
            "model": ollama_model,
            "messages": messages,
            "stream": True,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": options,
        }
        if use_think is not None:
            payload["think"] = use_think

        emitted_any = False
        got_done = False
        retry_without_think = False
        emitted_thinking_chars = 0
        has_non_ws_thinking = False
        overflow_thinking_chars = 0
        saw_any_content = False
        thinking_truncated = False
        early_truncated_reason: str | None = None
        post_truncate_grace = (
            max(600, max_thinking_chars // 2) if max_thinking_chars is not None else None
        )
        splitter = ThinkingStreamSplitter(allow_thinking=effective_think)
        monologue_guard = _MonologueStreamGuard(enabled=not effective_think)

        def _cap_thinking(delta: str) -> str:
            nonlocal emitted_thinking_chars, has_non_ws_thinking, thinking_truncated
            if not delta or not effective_think:
                return ""
            if emitted_thinking_chars == 0 and not delta.strip():
                return ""
            if max_thinking_chars is None:
                emitted_thinking_chars += len(delta)
                if delta.strip():
                    has_non_ws_thinking = True
                return delta
            remaining = max_thinking_chars - emitted_thinking_chars
            if remaining <= 0:
                if has_non_ws_thinking:
                    thinking_truncated = True
                return ""
            if len(delta) > remaining:
                clipped = delta[:remaining]
                if clipped.strip():
                    has_non_ws_thinking = True
                if has_non_ws_thinking:
                    thinking_truncated = True
                emitted_thinking_chars += len(clipped)
                return clipped
            emitted_thinking_chars += len(delta)
            if delta.strip():
                has_non_ws_thinking = True
            return delta

        try:
            async with client.stream(
                "POST",
                f"{OLLAMA_BASE_URL}/api/chat",
                json=payload,
                timeout=timeout,
            ) as response:
                if response.status_code != 200:
                    body = await response.aread()
                    err_msg = _extract_error_message(
                        body, f"Ошибка Ollama (HTTP {response.status_code})"
                    )
                    if response.status_code == 404:
                        raise OllamaModelNotFoundError(ollama_model, err_msg)
                    if (
                        use_think is not None
                        and idx + 1 < len(attempt_flags)
                        and response.status_code == 400
                    ):
                        logger.warning(
                            "Модель %s не поддерживает think=%s (%s); повторяю запрос без think",
                            ollama_model,
                            use_think,
                            err_msg,
                        )
                        retry_without_think = True
                    else:
                        raise OllamaAPIError(err_msg)

                if not retry_without_think:
                    async for line in response.aiter_lines():
                        stripped = line.strip()
                        if not stripped:
                            continue
                        try:
                            chunk = json.loads(stripped)
                        except ValueError:
                            logger.warning("Пропущена некорректная JSON-строка потока Ollama")
                            continue

                        if "error" in chunk:
                            err_msg = str(chunk["error"])
                            if (
                                use_think is not None
                                and idx + 1 < len(attempt_flags)
                                and not emitted_any
                            ):
                                logger.warning(
                                    "Модель %s вернула ошибку think=%s (%s); повторяю без think",
                                    ollama_model,
                                    use_think,
                                    err_msg,
                                )
                                retry_without_think = True
                                break
                            raise OllamaAPIError(err_msg)

                        msg_obj = chunk.get("message") or {}
                        raw_thinking = str(msg_obj.get("thinking") or "")
                        raw_content = str(msg_obj.get("content") or "")
                        thinking_delta, content_delta = splitter.feed(raw_thinking, raw_content)
                        if not effective_allow_cjk:
                            if thinking_delta and contains_cjk(thinking_delta):
                                thinking_delta = sanitize_unexpected_cjk(thinking_delta, allow_cjk=False)
                            if content_delta and contains_cjk(content_delta):
                                content_delta = sanitize_unexpected_cjk(content_delta, allow_cjk=False)
                        raw_thinking_len = len(thinking_delta)
                        was_already_truncated = thinking_truncated
                        thinking_delta = _cap_thinking(thinking_delta)
                        if was_already_truncated and thinking_truncated and raw_thinking_len > 0:
                            overflow_thinking_chars += raw_thinking_len - len(thinking_delta)
                        if content_delta and not effective_think:
                            content_delta = monologue_guard.feed(content_delta)
                        if content_delta:
                            saw_any_content = True
                        if thinking_delta or content_delta:
                            emitted_any = True
                            yield {
                                "type": "token",
                                "thinking": thinking_delta,
                                "content": content_delta,
                            }

                        if chunk.get("done"):
                            was_in_think = splitter.in_think
                            got_done = True
                            f_thinking, f_content = splitter.flush()
                            if not effective_allow_cjk:
                                if f_thinking and contains_cjk(f_thinking):
                                    f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                                if f_content and contains_cjk(f_content):
                                    f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
                            f_thinking = _cap_thinking(f_thinking)
                            if not effective_think:
                                f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
                            if f_thinking or f_content:
                                emitted_any = True
                                yield {
                                    "type": "token",
                                    "thinking": f_thinking,
                                    "content": f_content,
                                }
                            total_ns = chunk.get("total_duration")
                            total_ms = round(total_ns / 1_000_000) if total_ns else None
                            yield {
                                "type": "done",
                                "eval_count": chunk.get("eval_count"),
                                "total_duration_ms": total_ms,
                                "done_reason": chunk.get("done_reason"),
                                "thinking_unclosed": was_in_think,
                                "thinking_truncated": thinking_truncated and has_non_ws_thinking,
                            }
                            return

                        if (
                            thinking_truncated
                            and has_non_ws_thinking
                            and not saw_any_content
                            and post_truncate_grace is not None
                            and overflow_thinking_chars >= post_truncate_grace
                        ):
                            logger.info(
                                "Превышен пост-лимит размышлений (%d+%d симв.) без ответа для %s; прерываю поток для фоллбэка",
                                emitted_thinking_chars,
                                overflow_thinking_chars,
                                ollama_model,
                            )
                            got_done = True
                            early_truncated_reason = "length"
                            yield {
                                "type": "done",
                                "eval_count": None,
                                "total_duration_ms": None,
                                "done_reason": early_truncated_reason,
                                "thinking_unclosed": True,
                                "thinking_truncated": True,
                            }
                            return

                    if not retry_without_think and not got_done:
                        was_in_think = splitter.in_think
                        f_thinking, f_content = splitter.flush()
                        if not effective_allow_cjk:
                            if f_thinking and contains_cjk(f_thinking):
                                f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                            if f_content and contains_cjk(f_content):
                                f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
                        f_thinking = _cap_thinking(f_thinking)
                        if not effective_think:
                            f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
                        if f_thinking or f_content:
                            emitted_any = True
                            yield {
                                "type": "token",
                                "thinking": f_thinking,
                                "content": f_content,
                            }
                        yield {
                            "type": "done",
                            "eval_count": None,
                            "total_duration_ms": None,
                            "done_reason": "interrupted",
                            "interrupted": True,
                            "thinking_unclosed": was_in_think,
                            "thinking_truncated": thinking_truncated and has_non_ws_thinking,
                        }
                        return
        except (asyncio.CancelledError, GeneratorExit):
            logger.debug("Поток Ollama закрыт или отменён клиентом/сервером.")
            return
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise OllamaConnectionError(
                f"Не удалось подключиться к Ollama по адресу {OLLAMA_BASE_URL}."
            ) from exc
        except (
            httpx.ReadTimeout,
            httpx.RemoteProtocolError,
            httpx.TimeoutException,
            httpx.TransportError,
        ) as exc:
            logger.warning(
                "Сетевой обрыв или таймаут потока Ollama (%s) для модели %s: %s",
                type(exc).__name__,
                ollama_model,
                exc,
            )
            was_in_think = splitter.in_think
            f_thinking, f_content = splitter.flush()
            if not effective_allow_cjk:
                if f_thinking and contains_cjk(f_thinking):
                    f_thinking = sanitize_unexpected_cjk(f_thinking, allow_cjk=False)
                if f_content and contains_cjk(f_content):
                    f_content = sanitize_unexpected_cjk(f_content, allow_cjk=False)
            f_thinking = _cap_thinking(f_thinking)
            if not effective_think:
                f_content = monologue_guard.feed(f_content) + monologue_guard.flush()
            if f_thinking or f_content:
                yield {
                    "type": "token",
                    "thinking": f_thinking,
                    "content": f_content,
                }
            yield {
                "type": "done",
                "eval_count": None,
                "total_duration_ms": None,
                "done_reason": "interrupted",
                "interrupted": True,
                "stream_error": str(exc) or type(exc).__name__,
                "thinking_unclosed": was_in_think,
                "thinking_truncated": thinking_truncated and has_non_ws_thinking,
            }
            return

        if not retry_without_think:
            return
