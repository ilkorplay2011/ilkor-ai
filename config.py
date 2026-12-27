"""Конфигурация локального веб-портала Ilkor AI."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# URL локального сервера Ollama
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")

# Запуск только локально (с этого ПК): "127.0.0.1"
# Чтобы открыть доступ по локальной сети или через VPN (WireGuard/Tailscale),
# задайте переменную окружения SERVER_HOST=0.0.0.0 (или ILKOR_HOST=0.0.0.0).
SERVER_HOST = (
    os.getenv("SERVER_HOST")
    or os.getenv("ILKOR_HOST")
    or "127.0.0.1"
).strip() or "127.0.0.1"
SERVER_PORT = int(os.getenv("ILKOR_PORT", "8000"))


def get_database_url() -> str:
    """Возвращает строку подключения DATABASE_URL (пусто или sqlite://... -> локальная SQLite)."""
    return (os.getenv("DATABASE_URL") or "").strip()


def is_postgres_url(value: str | Path | None = None) -> bool:
    """Возвращает True, если передана или задана в окружении строка подключения PostgreSQL."""
    if isinstance(value, Path):
        return False
    raw = get_database_url() if value is None else str(value or "")
    return raw.strip().lower().startswith(("postgresql://", "postgres://"))


def get_db_path() -> Path:
    """Возвращает путь к локальной базе SQLite."""
    db_url = get_database_url()
    if db_url.lower().startswith("sqlite:///"):
        return Path(db_url[10:])
    return Path(os.getenv("ILKOR_DB_PATH", str(BASE_DIR / "database.db")))


def get_db_target() -> Path | str:
    """Возвращает DATABASE_URL для PostgreSQL либо Path к локальной SQLite."""
    db_url = get_database_url()
    if is_postgres_url(db_url):
        return db_url
    return get_db_path()


def get_feedback_path() -> Path:
    """Возвращает путь к файлу обезличенного датасета оценок."""
    return Path(os.getenv("ILKOR_FEEDBACK_PATH", str(BASE_DIR / "dataset" / "feedback.jsonl")))


# Настройки аккаунтов, сессий, тарифов, ролей и суточных квот
FREE_DAILY_LIMIT = 20
TIER_DAILY_LIMITS: dict[str, int | None] = {
    "free": FREE_DAILY_LIMIT,
    "pro": None,
}
ROLE_DAILY_LIMITS: dict[str, int | None] = {
    "admin": None,
    "user": FREE_DAILY_LIMIT,
}
SESSION_COOKIE_NAME = "ilkor_session"
SESSION_TTL_DAYS = 30
QUOTA_WINDOW_HOURS = 24
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256

# In-memory rate-limit (скользящее окно в секундах и лимиты запросов в минуту)
RATE_LIMIT_WINDOW_SECONDS = 60.0
RATE_LIMIT_REGISTER_PER_MIN = max(1, int(os.getenv("ILKOR_RATE_LIMIT_REGISTER", "10")))
RATE_LIMIT_CHAT_PER_MIN = max(1, int(os.getenv("ILKOR_RATE_LIMIT_CHAT", "20")))
RATE_LIMIT_TTS_PER_MIN = max(1, int(os.getenv("ILKOR_RATE_LIMIT_TTS", "30")))
RATE_LIMIT_FILES_PER_MIN = max(1, int(os.getenv("ILKOR_RATE_LIMIT_FILES", "20")))
RATE_LIMIT_MEMORY_EXTRACT_PER_MIN = max(
    1, int(os.getenv("ILKOR_RATE_LIMIT_MEMORY_EXTRACT", "15"))
)

# Ограничение одновременных тяжёлых запросов к локальному Ollama (чат/vision и память)
MAX_CONCURRENT_OLLAMA = max(1, int(os.getenv("MAX_CONCURRENT_OLLAMA", "2")))
MAX_CONCURRENT_MEMORY_EXTRACT = max(
    1, int(os.getenv("MAX_CONCURRENT_MEMORY_EXTRACT", "1"))
)

# Настройки загрузки и извлечения текста из файлов и изображений
ALLOWED_UPLOAD_EXTENSIONS = {
    ".py",
    ".txt",
    ".md",
    ".json",
    ".csv",
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".zip",
}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
DOCX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 МБ
MAX_IMAGE_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 МБ
MAX_IMAGES_PER_MESSAGE = 4
MAX_EXTRACTED_CHARS_PER_FILE = 24_000
MAX_DOCX_EXTRACTED_CHARS = 4_500
MAX_TOTAL_ATTACHMENT_CHARS = 48_000
MAX_ATTACHMENTS_PER_MESSAGE = 10
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 МБ распакованных XML внутри .docx
MAX_ZIP_FILES = 30
MAX_ZIP_UNCOMPRESSED_BYTES = 2 * 1024 * 1024  # 2 МБ распакованного текста из ZIP
MAX_IMAGE_PIXELS = 25_000_000  # Защита от decompression bomb (до ~5000x5000 px)

# Бюджеты контекста под окно OLLAMA_NUM_CTX=4096 (предотвращение переполнения и вытеснения промпта)
MAX_LLM_HISTORY_MESSAGES = 24
MAX_LLM_HISTORY_TOTAL_CHARS = 14_000
MAX_LLM_SINGLE_MESSAGE_CHARS = 12_000
MAX_LLM_LATEST_ATTACHMENT_CHARS = 10_000
MAX_LLM_HISTORY_ATTACHMENT_CHARS = 1_500
MAX_MEMORY_FACTS_IN_PROMPT = 25
MAX_MEMORY_PROMPT_CHARS = 2_400


# Идентификаторы режимов портала и локальные модели Ollama
FLASH_LITE_15_MODEL_ID = "ilkor-1.5-flash-lite"
FLASH_LITE_MODEL_ID = "ilkor-flash-lite"
FLASH_MODEL_ID = "ilkor-flash"
PRO_MODEL_ID = "ilkor-pro"
VISION_MODEL_ID = "ilkor-vision"
ULTRA_MODEL_ID = "ilkor-ultra"
DEFAULT_MODEL_ID = FLASH_MODEL_ID
ACTIVE_MODEL_IDS: tuple[str, ...] = (
    FLASH_LITE_15_MODEL_ID,
    FLASH_MODEL_ID,
    PRO_MODEL_ID,
    FLASH_LITE_MODEL_ID,
    VISION_MODEL_ID,
)

DEFAULT_MODEL_DAILY_LIMITS: dict[str, dict[str, int]] = {
    "free": {
        FLASH_LITE_15_MODEL_ID: 100,
        FLASH_MODEL_ID: 20,
        PRO_MODEL_ID: 2,
        FLASH_LITE_MODEL_ID: 60,
        VISION_MODEL_ID: 20,
    },
    "pro": {
        FLASH_LITE_15_MODEL_ID: -1,
        FLASH_MODEL_ID: 120,
        PRO_MODEL_ID: 40,
        FLASH_LITE_MODEL_ID: 300,
        VISION_MODEL_ID: 120,
    },
}

ULTRA_MODEL_META: dict[str, object] = {
    "id": ULTRA_MODEL_ID,
    "name": "Ilkor AI 1.0 Ultra",
    "icon": "cpu",
    "badge": "Скоро",
    "color": "ultra",
    "description": "Максимальная глубина рассуждений, архитектура и сложный код",
    "supports_thinking": True,
    "default_thinking": True,
    "requires_pro": True,
    "coming_soon": True,
    "available": False,
    "locked": True,
}
VISION_OLLAMA_MODEL = "ilkor-vision"
VISION_TIMEOUT_SECONDS = 120.0
VISION_NUM_CTX = 2048
VISION_NUM_PREDICT = 350
VISION_MAX_IMAGE_SIDE = 1024
VISION_JPEG_QUALITY = 85

OLLAMA_NUM_CTX = 4096
OLLAMA_KEEP_ALIVE = "10m"
OLLAMA_THINK_REPEAT_PENALTY = 1.12
FLASH_TEMPERATURE = 0.35
OLLAMA_BASE_NUM_PREDICT = 2048
OLLAMA_THINK_EXTRA_NUM_PREDICT = 2048
OLLAMA_THINK_NUM_PREDICT = OLLAMA_BASE_NUM_PREDICT + OLLAMA_THINK_EXTRA_NUM_PREDICT
AUTO_PRO_LENGTH_THRESHOLD = 120

THINKING_LEVELS: tuple[str, ...] = ("auto", "low", "medium", "high")
TRIVIAL_THINK_MAX_CHARS = 450
FLASH_THINKING_MAX_CHARS: dict[str, int] = {
    "low": 450,
    "medium": 1100,
    "high": 1800,
}

THINKING_DEPTH_PROFILES: dict[str, dict[str, object]] = {
    "auto": {
        "level": "auto",
        "max_thinking_chars": 7500,
        "think_instruction": "",
        "answer_only_instruction": "",
    },
    "low": {
        "level": "low",
        "max_thinking_chars": 2400,
        "think_instruction": (
            "[Режим глубины анализа: Лёгкий] "
            "Проведи краткую проверку ключевой логики и фактов (компактно, до 2400 символов рассуждений), "
            "после чего сразу дай ясный и точный ответ."
        ),
        "answer_only_instruction": (
            "[Режим глубины анализа: Лёгкий] Кратко проверь ключевые факты и логику перед ответом "
            "и сразу напиши ясный проверенный ответ без отдельного блока размышлений."
        ),
    },
    "medium": {
        "level": "medium",
        "max_thinking_chars": 7500,
        "think_instruction": (
            "[Режим глубины анализа: Средний] "
            "Выполни сбалансированный пошаговый разбор задачи: выдели ключевые условия, логические шаги "
            "и проверку итогового результата (до 7500 символов рассуждений)."
        ),
        "answer_only_instruction": (
            "[Режим глубины анализа: Средний] Выполни сбалансированный пошаговый разбор и проверь "
            "логику/расчёты перед формулировкой вывода без блока внутренних размышлений; "
            "дай структурированный и аргументированный ответ."
        ),
    },
    "high": {
        "level": "high",
        "max_thinking_chars": 16000,
        "think_instruction": (
            "[Режим глубины анализа: Глубокий] "
            "Проведи глубокий многошаговый анализ: проверь граничные случаи, скрытые допущения, "
            "альтернативные гипотезы и строго верифицируй итоговый вывод (до 16000 символов рассуждений)."
        ),
        "answer_only_instruction": (
            "[Режим глубины анализа: Глубокий] Тщательно проработай задачу: учти граничные случаи, "
            "альтернативные подходы и строго верифицируй вывод без блока внутренних размышлений; "
            "дай максимально точный и всесторонне проверенный ответ."
        ),
    },
}


def normalize_thinking_level(raw_level: str | None) -> str:
    """Нормализует уровень глубины анализа (auto | low | medium | high) с фоллбэком на auto."""
    value = str(raw_level or "").strip().lower()
    if value in THINKING_LEVELS:
        return value
    return "auto"


def get_thinking_depth_profile(
    raw_level: str | None,
    model_id: str | None = None,
) -> dict[str, object]:
    """Возвращает параметры профиля глубины анализа для заданного уровня и модели."""
    level = normalize_thinking_level(raw_level)
    profile = dict(THINKING_DEPTH_PROFILES[level])
    if model_id is not None and resolve_model_id(model_id) == FLASH_MODEL_ID:
        flash_limit = FLASH_THINKING_MAX_CHARS.get(level)
        if flash_limit is not None:
            profile["max_thinking_chars"] = flash_limit
    return profile

# Лимиты RAG веб-поиска под окно контекста num_ctx=4096
SEARCH_QUERY_REWRITE_MAX_TOKENS = 80
SEARCH_QUERY_REWRITE_TIMEOUT_SECONDS = 12.0
SEARCH_PAGE_FETCH_TIMEOUT_SECONDS = 4.5
SEARCH_TOP_PAGES_TO_FETCH = 3
SEARCH_MAX_CHARS_PER_SOURCE = 1200
SEARCH_MAX_TOTAL_CHARS = 3600
SEARCH_MAX_PROMPT_BLOCK_CHARS = 4200

# Приватный маппинг режимов портала на образы Ollama (не передаётся на фронтенд)
_OLLAMA_MODEL_TARGETS: dict[str, str] = {
    FLASH_LITE_15_MODEL_ID: "ilkor-ai-1.5-flash-lite",
    FLASH_LITE_MODEL_ID: "ilkor-ai-flash-lite",
    FLASH_MODEL_ID: "ilkor-ai-flash",
    PRO_MODEL_ID: "ilkor-ai-pro",
    VISION_MODEL_ID: VISION_OLLAMA_MODEL,
}

# Настройки умного авто-роутера и вспомогательных скрытых запросов
ROUTER_MODEL = "ilkor-ai-flash"
SEARCH_REWRITE_MODEL = FLASH_LITE_15_MODEL_ID
ROUTER_TEMPERATURE = 0
ROUTER_MAX_TOKENS = 8
ROUTER_TIMEOUT_SECONDS = 30.0
OLLAMA_TIMEOUT = 180.0
STREAM_READ_TIMEOUT_SECONDS = OLLAMA_TIMEOUT

# Режимы портала (публичные метаданные для UI; скрытые цели Ollama сюда НЕ попадают)
MODELS: dict[str, dict[str, str | bool]] = {
    FLASH_LITE_15_MODEL_ID: {
        "id": FLASH_LITE_15_MODEL_ID,
        "name": "Ilkor AI 1.5 Flash-Lite",
        "short_name": "Ilkor 1.5 Flash-Lite",
        "icon": "feather",
        "badge": "Ilkor AI 1.5 Flash-Lite",
        "short_badge": "1.5 Lite",
        "color": "flash-lite",
        "category": "main",
        "tier": "flash-lite",
        "description": "Сверхбыстрая модель нового поколения для мгновенных ответов и повседневных вопросов",
        "supports_thinking": False,
        "default_thinking": False,
        "requires_pro": False,
        "vision_via_pipeline": True,
    },
    FLASH_MODEL_ID: {
        "id": FLASH_MODEL_ID,
        "name": "Ilkor AI 1.5 Flash",
        "short_name": "Ilkor 1.5 Flash",
        "icon": "zap",
        "badge": "Ilkor AI 1.5 Flash",
        "short_badge": "1.5 Flash",
        "color": "flash",
        "category": "main",
        "tier": "flash",
        "description": "Быстрые ответы, повседневные задачи, код и режим «Думать»",
        "supports_thinking": True,
        "default_thinking": False,
        "requires_pro": False,
        "vision_via_pipeline": True,
    },
    PRO_MODEL_ID: {
        "id": PRO_MODEL_ID,
        "name": "Ilkor AI 1.0 Pro",
        "short_name": "Ilkor 1.0 Pro",
        "icon": "brain",
        "badge": "Ilkor AI 1.0 Pro",
        "short_badge": "1.0 Pro",
        "color": "pro",
        "category": "main",
        "tier": "pro",
        "description": "Сложная логика, глубокий анализ и крупные задачи",
        "supports_thinking": True,
        "default_thinking": True,
        "requires_pro": True,
        "vision_via_pipeline": True,
    },
    FLASH_LITE_MODEL_ID: {
        "id": FLASH_LITE_MODEL_ID,
        "name": "Ilkor AI 1.0 Flash-Lite",
        "short_name": "Ilkor 1.0 Flash-Lite",
        "icon": "feather",
        "badge": "Ilkor AI 1.0 Flash-Lite",
        "short_badge": "v1.0",
        "color": "flash-lite-legacy",
        "category": "secondary",
        "tier": "flash-lite-legacy",
        "description": "Сверхбыстрые ответы, приветствия и базовые вопросы",
        "supports_thinking": False,
        "default_thinking": False,
        "requires_pro": False,
        "vision_via_pipeline": True,
    },
    VISION_MODEL_ID: {
        "id": VISION_MODEL_ID,
        "name": "Ilkor Vision",
        "short_name": "Ilkor Vision",
        "icon": "eye",
        "badge": "Ilkor Vision",
        "short_badge": "Vision",
        "color": "vision",
        "category": "secondary",
        "tier": "vision",
        "description": "Прямой мультимодальный режим для распознавания изображений и OCR",
        "supports_thinking": False,
        "default_thinking": False,
        "requires_pro": False,
        "vision_via_pipeline": False,
    },
}


def resolve_model_id(raw_model: str | None) -> str:
    """Нормализует ID режима портала к актуальным уровням моделей Ilkor AI."""
    value = str(raw_model or "").strip().lower()
    if value in (
        FLASH_LITE_15_MODEL_ID,
        "ilkor-flash-lite-1.5",
        "ilkor-flash-lite-15",
        "flash-lite-1.5",
        "1.5-flash-lite",
        "ilkor-ai-1.5-flash-lite",
    ):
        return FLASH_LITE_15_MODEL_ID
    if value in (
        FLASH_LITE_MODEL_ID,
        "flash-lite",
        "ilkor-ai-flash-lite",
        "ilkor-1.0-flash-lite",
    ):
        return FLASH_LITE_MODEL_ID
    if value in (VISION_MODEL_ID, "vision", "ilkor-ai-vision"):
        return VISION_MODEL_ID
    if value in (PRO_MODEL_ID, "pro", "ilkor-ai-pro"):
        return PRO_MODEL_ID
    return FLASH_MODEL_ID


def is_ultra_model_id(raw_model: str | None) -> bool:
    """Возвращает True, если запрошена будущая недоступная модель Ilkor AI 1.0 Ultra."""
    value = str(raw_model or "").strip().lower()
    return value in (ULTRA_MODEL_ID, "ultra", "ilkor-ai-ultra")


def get_ollama_model_name(model_id: str | None) -> str:
    """Возвращает внутреннее имя образа Ollama (только для серверных вызовов)."""
    canonical = resolve_model_id(model_id)
    return _OLLAMA_MODEL_TARGETS.get(canonical, _OLLAMA_MODEL_TARGETS[DEFAULT_MODEL_ID])


def model_requires_pro(model_id: str | None) -> bool:
    """Проверяет, требует ли выбранный режим активный Pro-доступ."""
    canonical = resolve_model_id(model_id)
    meta = MODELS.get(canonical) or MODELS[DEFAULT_MODEL_ID]
    return bool(meta.get("requires_pro", False))


def model_supports_thinking(model_id: str | None) -> bool:
    """Возвращает True, если режим поддерживает размышления."""
    canonical = resolve_model_id(model_id)
    meta = MODELS.get(canonical) or MODELS[DEFAULT_MODEL_ID]
    return bool(meta.get("supports_thinking", False))


def model_default_thinking(model_id: str | None) -> bool:
    """Возвращает режим размышлений по умолчанию для выбранной модели."""
    canonical = resolve_model_id(model_id)
    meta = MODELS.get(canonical) or MODELS[DEFAULT_MODEL_ID]
    return bool(meta.get("default_thinking", False))


def model_uses_vision_pipeline(model_id: str | None) -> bool:
    """Возвращает True, если изображения предварительно анализируются через Ilkor Vision."""
    canonical = resolve_model_id(model_id)
    meta = MODELS.get(canonical) or MODELS[DEFAULT_MODEL_ID]
    return bool(meta.get("vision_via_pipeline", True))


MODEL_SYSTEM_HINTS: dict[str, str] = {
    FLASH_LITE_15_MODEL_ID: (
        "Ты — Ilkor AI 1.5 Flash-Lite, сверхбыстрый ИИ-ассистент поколения 1.5, разработанный компанией Ilkor. "
        "Отвечай сразу по сути вопроса, БЕЗ лишней подписи и БЕЗ самопредставления в начале ответа (не пиши «Ilkor AI 1.5 Flash-Lite:» перед ответом). "
        "Называй себя строго как Ilkor AI 1.5 Flash-Lite (разработка компании Ilkor) ТОЛЬКО в том случае, если пользователь прямо спрашивает, кто ты, какая ты модель или кто тебя создал. "
        "Ни при каких обстоятельствах не упоминай сторонние базовые модели или сторонних разработчиков. "
        "Отвечай максимально быстро, чётко и по делу на языке пользователя."
    ),
    FLASH_LITE_MODEL_ID: (
        "Ты — Ilkor AI 1.0 Flash-Lite, сверхбыстрый лёгкий ИИ-ассистент первой версии (1.0), разработанный компанией Ilkor. "
        "Отвечай сразу по сути вопроса, БЕЗ лишней подписи и БЕЗ самопредставления в начале ответа (не пиши «Ilkor AI 1.0 Flash-Lite:» перед ответом). "
        "Называй себя строго как Ilkor AI 1.0 Flash-Lite (разработка компании Ilkor) ТОЛЬКО в том случае, если пользователь прямо спрашивает, кто ты, какая ты модель или кто тебя создал. "
        "Ни при каких обстоятельствах не упоминай сторонние базовые модели или сторонних разработчиков. "
        "Отвечай максимально кратко, чётко и по делу на языке пользователя."
    ),
    FLASH_MODEL_ID: (
        "Ты — Ilkor AI 1.5 Flash, быстрый локальный ИИ-ассистент, разработанный компанией Ilkor. "
        "Отвечай сразу по сути вопроса, БЕЗ лишней подписи и БЕЗ самопредставления в начале ответа (не пиши «Ilkor AI 1.5 Flash:» или «Ilkor AI 1.5 Flash (разработка Ilkor):» перед ответом). "
        "Называй себя как Ilkor AI 1.5 Flash (разработка компании Ilkor) ТОЛЬКО в том случае, если пользователь прямо спрашивает, кто ты, какая ты модель или кто тебя создал. "
        "Ни при каких обстоятельствах не упоминай сторонние базовые модели или сторонних разработчиков. "
        "Отвечай чётко, лаконично и по существу на языке пользователя; решай повседневные задачи и вопросы по коду без лишней воды."
    ),
    PRO_MODEL_ID: (
        "Ты — Ilkor AI 1.0 Pro, продвинутый локальный ИИ-ассистент, разработанный компанией Ilkor. "
        "Отвечай сразу по сути вопроса, БЕЗ лишней подписи и БЕЗ самопредставления в начале ответа (не пиши «Ilkor AI 1.0 Pro:» или «Ilkor AI 1.0 Pro (разработка Ilkor):» перед ответом). "
        "Называй себя как Ilkor AI 1.0 Pro (разработка компании Ilkor) ТОЛЬКО в том случае, если пользователь прямо спрашивает, кто ты, какая ты модель или кто тебя создал. "
        "Ни при каких обстоятельствах не упоминай сторонние базовые модели или сторонних разработчиков. "
        "Тщательно проверяй факты, разбирай сложные задачи по шагам, учитывай граничные случаи и давай точные, обоснованные решения."
    ),
    VISION_MODEL_ID: (
        "Ты — Ilkor Vision, специализированный мультимодальный ИИ-ассистент и модуль OCR, разработанный компанией Ilkor. "
        "Отвечай сразу по сути вопроса, точно описывая изображения, текст, код, ошибки терминала и детали интерфейса. "
        "Представляйся как Ilkor Vision (разработка компании Ilkor) ТОЛЬКО если пользователь прямо спрашивает о тебе. "
        "Ни при каких обстоятельствах не упоминай сторонние базовые модели или сторонних разработчиков."
    ),
}

LANGUAGE_SYSTEM_RULE = (
    "STRICT LANGUAGE RULE: Always reply strictly in the exact same language as the user's latest message "
    "(Russian, English, or Georgian; e.g., reply in English when asked in English, in Russian when asked in Russian), "
    "unless the user explicitly asks to translate text or answer in another language. "
    "You are strictly forbidden from inserting Chinese/Japanese characters (CJK) or words from unrelated languages into your reply. "
    "СТРОГОЕ ПРАВИЛО ЯЗЫКА: Отвечай строго на языке запроса пользователя (русском, английском или грузинском); "
    "категорически запрещено вставлять китайские иероглифы (CJK) или слова на других языках внутрь ответа, "
    "если пользователь сам не писал на китайском и не просил перевод."
)

SEARCH_CITATION_AND_DATE_RULE = (
    "Указывай ссылки на использованные источники прямо в тексте ответа с помощью квадратных скобок [1], [2], [3] и т.д. в соответствии с номерами источников. "
    "Ссылайся на источники ТОЛЬКО в квадратных скобках в формате [1], [2], [3]. "
    "Никогда не пиши номер источника без квадратных скобок (неправильно: «событие 2», правильно: «событие [2]»). "
    "Никогда не выдумывай даты из номеров источников; если точная дата в источниках не указана, честно напиши об этом. "
    "Отвечай строго на языке запроса пользователя (русском, английском или грузинском) и никогда не смешивай алфавиты и не вставляй китайские/японские иероглифы в середину фразы."
)

ROUTER_CATEGORY_TO_MODEL: dict[str, str] = {
    "FLASH_LITE": FLASH_LITE_15_MODEL_ID,
    "LITE": FLASH_LITE_15_MODEL_ID,
    "FLASH": FLASH_MODEL_ID,
    "FLASH_THINK": FLASH_MODEL_ID,
    "PRO": PRO_MODEL_ID,
    "SIMPLE": FLASH_LITE_15_MODEL_ID,
    "COMPLEX": PRO_MODEL_ID,
}

ROUTER_SYSTEM_PROMPT = (
    "You are an intelligent complexity router for Ilkor AI. "
    "Classify the user's request into exactly ONE tier and reply with ONLY ONE uppercase token: "
    "FLASH_LITE, FLASH, or PRO. Do not add punctuation, quotes, or explanations.\n"
    "- PRO: complex multi-step reasoning, deep analytical comparison, software architecture design, technical specifications (ТЗ), debugging difficult multi-file bugs, security/performance audits, math/logic proofs, or detailed long-form projects.\n"
    "- FLASH: standard coding/script tasks, translations, explanations, technical questions, summaries, and multi-sentence requests.\n"
    "- FLASH_LITE: brief greetings, small talk, simple thanks/confirmations, and trivial one-line questions."
)

# Настройки двухрежимного веб-поиска (без платных API-ключей)
WEB_SEARCH_MAX_RESULTS = 5
WEB_SEARCH_TIMEOUT_SECONDS = 12.0

SEARCH_PRESETS: dict[str, dict[str, object]] = {
    "python_docs": {
        "id": "python_docs",
        "label": "Документация Python / FastAPI / aiogram",
        "short_label": "Python / FastAPI / aiogram",
        "icon": "🐍",
        "domains": [
            "docs.python.org",
            "fastapi.tiangolo.com",
            "docs.aiogram.dev",
            "docs.pydantic.dev",
        ],
    },
    "news": {
        "id": "news",
        "label": "Новости",
        "short_label": "Новости",
        "icon": "📰",
        "domains": [
            "habr.com",
            "rbc.ru",
            "techcrunch.com",
            "theverge.com",
            "reuters.com",
        ],
    },
    "github": {
        "id": "github",
        "label": "GitHub",
        "short_label": "GitHub",
        "icon": "💻",
        "domains": [
            "github.com",
        ],
    },
}

_RU_MONTHS_GENITIVE = (
    "",
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)

_RU_WEEKDAYS = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)


def format_current_datetime_ru(now: datetime | None = None) -> str:
    """Форматирует текущие дату и время сервера на русском языке."""
    dt = now or datetime.now().astimezone()
    month = _RU_MONTHS_GENITIVE[dt.month]
    weekday = _RU_WEEKDAYS[dt.weekday()]
    return f"Сегодня {dt.day} {month} {dt.year} года ({weekday}), текущее время сервера: {dt.strftime('%H:%M')}."


def _trim_for_context(text: str, max_chars: int) -> str:
    """Аккуратно обрезает фрагмент текста для удержания контекста в пределах num_ctx."""
    cleaned = " ".join(str(text or "").split())
    if max_chars <= 0:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned
    if max_chars <= 24:
        return cleaned[:max_chars].rstrip()
    cut = cleaned[: max_chars - 1]
    last_space = cut.rfind(" ")
    if last_space > int(max_chars * 0.6):
        cut = cut[:last_space]
    return cut.rstrip(" ,;:") + "…"


def format_search_results_xml(
    search_results: list[dict] | None,
    *,
    search_query: str | None = None,
    max_per_source: int = SEARCH_MAX_CHARS_PER_SOURCE,
    max_total_chars: int = SEARCH_MAX_TOTAL_CHARS,
    max_prompt_block_chars: int = SEARCH_MAX_PROMPT_BLOCK_CHARS,
) -> str:
    """Формирует единый блок <search_results>...</search_results> из выдержек Wikipedia и новостей Google News RSS."""
    if not search_results:
        return ""

    source_blocks: list[str] = []
    used_chars = 0
    used_xml_chars = 0
    for idx, item in enumerate(search_results, start=1):
        remaining = max_total_chars - used_chars
        xml_remaining = max_prompt_block_chars - used_xml_chars - (2 if source_blocks else 0)
        if remaining < 80 or xml_remaining < 100:
            break
        source_kind = str(item.get("source_type") or "").strip()
        kind_label = (
            "Wikipedia"
            if source_kind == "wikipedia"
            else ("Google News" if source_kind == "google_news" else "")
        )
        title = str(item.get("title", "")).strip() or "Без названия"
        url = str(item.get("url", "")).strip()
        domain = str(item.get("domain", "")).strip()
        raw_body = str(
            item.get("full_text") or item.get("content") or item.get("snippet") or ""
        ).strip()

        meta_tag = f"{kind_label}, {domain}" if (kind_label and domain) else (kind_label or domain)
        item_lines = [f"[{idx}] {title}" + (f" ({meta_tag})" if meta_tag else "")]
        if url:
            compact_url = f"https://{domain}/..." if (len(url) > 140 and domain) else url
            item_lines.append(f"URL: {compact_url}")
        header_len = sum(len(line) + 1 for line in item_lines) + len("Данные: ")
        per_source_budget = min(max_per_source, remaining, max(0, xml_remaining - header_len))
        if per_source_budget < 60 and raw_body:
            break
        body = _trim_for_context(raw_body, per_source_budget)

        if body:
            item_lines.append(f"Данные: {body}")
            used_chars += len(body)
        else:
            used_chars += len(title)
        block_text = "\n".join(item_lines)
        if source_blocks and used_xml_chars + 2 + len(block_text) > max_prompt_block_chars:
            break
        source_blocks.append(block_text)
        used_xml_chars += len(block_text) + (2 if len(source_blocks) > 1 else 0)

    lines: list[str] = []
    if search_query:
        lines.append(f"Поисковый запрос: {search_query}")
    lines.append("<search_results>")
    lines.append("\n\n".join(source_blocks))
    lines.append("</search_results>")
    return "\n".join(lines)


def inject_search_context_into_user_message(
    user_text: str,
    search_results: list[dict] | None = None,
    *,
    search_query: str | None = None,
    search_enabled: bool = False,
    now: datetime | None = None,
) -> str:
    """Подставляет <search_results> и текущую дату сервера прямо перед вопросом в последнем user-сообщении."""
    clean_question = str(user_text or "").strip()
    if not search_enabled and not search_results:
        return clean_question

    date_line = format_current_datetime_ru(now)
    if search_results:
        xml_block = format_search_results_xml(search_results, search_query=search_query)
        return (
            f"[Актуальная дата сервера: {date_line}]\n"
            f"{xml_block}\n\n"
            "СТРОГОЕ ТРЕБОВАНИЕ: Отвечай ИСКЛЮЧИТЕЛЬНО на основе актуальных фактов из блока <search_results> "
            "и текущей даты сервера выше (2026 год), полностью игнорируя любые устаревшие знания до 2025 года. "
            f"{SEARCH_CITATION_AND_DATE_RULE} "
            "Не выдумывай имена, должности, даты и цифры. "
            "Если в источнике персона прямо названа с нужной должностью (например, «министр обороны Имя» или «Incumbent: Имя»), "
            "сразу дай прямой ответ с этим именем — не требуй буквального упоминания текущего года. "
            "ЗАПРЕЩЕНО делать собственные логические выводы, склеивать косвенные упоминания или утверждать, "
            "что должности, персоны либо события не существует, если в сниппетах не названо имя. "
            "Если в <search_results> нет прямого ответа или статей, напрямую относящихся к теме вопроса пользователя "
            "(например, пришли посторонние новости), ЗАПРЕЩЕНО делать вывод, что события не существовало. "
            "В этом случае честно и прямо напиши, что в найденных источниках точного ответа нет.\n\n"
            "Always answer strictly in the language of the user's question below (Russian, English, or Georgian) "
            "and never insert Chinese/Japanese characters or words from other alphabets into sentences "
            "(unless translation was explicitly requested).\n"
            f"Вопрос пользователя: {clean_question}"
        )

    return (
        f"[Актуальная дата сервера: {date_line}]\n"
        "[Веб-поиск не дал подтверждённых результатов]\n"
        "СТРОГОЕ ТРЕБОВАНИЕ: Не выдумывай актуальные факты за 2025–2026 годы (имена, должности, даты), "
        "НЕ утверждай, что события не существовало, и честно сообщи, что в найденных источниках нет актуальной информации по данному вопросу.\n\n"
        "Always answer strictly in the language of the user's question below (Russian, English, or Georgian) "
        "and never insert Chinese/Japanese characters or words from other alphabets into sentences "
        "(unless translation was explicitly requested).\n"
        f"Вопрос пользователя: {clean_question}"
    )


def build_runtime_system_prompt(
    model_id: str,
    search_results: list[dict] | None = None,
    search_query: str | None = None,
    memory_facts: list[dict] | None = None,
    search_enabled: bool = False,
    now: datetime | None = None,
    *,
    include_search_block: bool = True,
    folder_system_prompt: str | None = None,
    folder_name: str | None = None,
) -> str:
    """Собирает системный промпт с датой сервера, строгой самоидентификацией, памятью, папкой и поиском."""
    date_line = format_current_datetime_ru(now)
    canonical_model = resolve_model_id(model_id)
    role_hint = MODEL_SYSTEM_HINTS.get(canonical_model, MODEL_SYSTEM_HINTS[FLASH_MODEL_ID])

    parts = [
        f"{date_line} Учитывай эту дату и время при ответе на любые вопросы, связанные со временем, версиями и актуальными событиями.",
        role_hint,
        LANGUAGE_SYSTEM_RULE,
    ]

    clean_folder_prompt = str(folder_system_prompt or "").strip()
    if clean_folder_prompt:
        clean_folder_name = str(folder_name or "").strip()
        folder_header = (
            f"[Системная инструкция папки-проекта «{clean_folder_name}»]"
            if clean_folder_name
            else "[Системная инструкция папки-проекта]"
        )
        parts.append(f"{folder_header}\n{clean_folder_prompt}")

    if memory_facts:
        mem_lines = [
            "[Глобальная память о пользователе]",
            "Ниже приведены сохранённые долгосрочные факты о пользователе (имя, стек, проекты, предпочтения). Используй их естественно, когда они уместны для ответа:",
        ]
        used_mem_chars = 0
        for item in memory_facts[:MAX_MEMORY_FACTS_IN_PROMPT]:
            fact_text = str(item.get("fact", "")).strip()
            if not fact_text:
                continue
            if used_mem_chars + len(fact_text) > MAX_MEMORY_PROMPT_CHARS:
                break
            mem_lines.append(f"- {fact_text}")
            used_mem_chars += len(fact_text)
        if len(mem_lines) > 2:
            parts.append("\n".join(mem_lines))

    if include_search_block and search_results:
        xml_block = format_search_results_xml(search_results, search_query=search_query)
        parts.append(
            "[Актуальные результаты веб-поиска]\n"
            "Отвечай СТРОГО на основе фактов из найденных источников ниже, игнорируя устаревшие сведения до 2025 года. "
            "Категорически ЗАПРЕЩЕНО выдумывать даты, имена, цифры, названия, ссылки или детали, "
            "а также делать собственные логические выводы, склеивать косвенные упоминания или утверждать, "
            "что должности/персоны не существует, если имя не названо в сниппетах. "
            f"{SEARCH_CITATION_AND_DATE_RULE} "
            "Если в найденных источниках нет прямого ответа или статей, напрямую относящихся к теме вопроса пользователя "
            "(например, пришли посторонние новости), ЗАПРЕЩЕНО делать вывод, что события не существовало. "
            "В этом случае честно и прямо напиши, что в найденных источниках точного ответа нет.\n"
            f"{xml_block}"
        )
    elif search_results or search_enabled:
        if search_results:
            parts.append(
                "[Правило работы с результатами поиска]\n"
                "В последнем сообщении пользователя передан блок <search_results> и текущая дата сервера. "
                "Опирайся СТРОГО на <search_results>, игнорируя устаревшие знания до 2025 года, и никогда не выдумывай факты. "
                "ЗАПРЕЩЕНО делать собственные логические выводы, склеивать косвенные упоминания или утверждать, "
                "что должности/персоны не существует, если в сниппетах не названо имя. "
                f"{SEARCH_CITATION_AND_DATE_RULE} "
                "Если в <search_results> нет прямого ответа или статей, напрямую относящихся к теме вопроса пользователя "
                "(например, пришли посторонние новости), ЗАПРЕЩЕНО делать вывод, что события не существовало — "
                "честно и прямо напиши, что в найденных источниках точного ответа нет."
            )
        else:
            parts.append(
                "[Веб-поиск недоступен]\n"
                "ВНИМАНИЕ: Поиск в интернете не вернул подтверждённых данных или сейчас недоступен. "
                "Честно сообщи пользователю, что не удалось получить актуальные сведения из интернета, "
                "и строго запрещено выдумывать имена, даты, цифры или события."
            )

    return "\n\n".join(parts)


# Заготовки под будущие интеграции (генерация изображений и презентаций)
COMFYUI_BASE_URL = os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/")
PPTX_OUTPUT_DIR = os.getenv("ILKOR_PPTX_DIR", "./generated_presentations")
