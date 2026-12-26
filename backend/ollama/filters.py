"""Фильтры вывода Ollama: разделение <think>, санитизация CJK и защита от нетегованного монолога."""

from __future__ import annotations

import re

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

