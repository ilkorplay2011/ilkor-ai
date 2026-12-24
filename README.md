# Ilkor AI

Локальный веб-портал на **FastAPI + httpx + SQLite** и чистом **HTML / CSS / JavaScript** (без сборщиков) для работы с локальными LLM и vision-моделями в **Ollama**. Поддерживает потоковый чат (SSE), веб-поиск без API-ключей, анализ изображений, озвучку, экспорт документов и две встроенные студии: **диаграмм** (`/charts`) и **презентаций** (`/slides`).

## Стек и зависимости

- **Backend:** Python, `fastapi>=0.115.0`, `uvicorn>=0.32.0`, `httpx>=0.27.0`, `python-multipart>=0.0.9`
- **БД:** SQLite (автоматическая инициализация и миграция при старте)
- **LLM / Vision:** локальный сервер [Ollama](https://ollama.com/) (`Modelfile.*` в корне)
- **Веб-поиск и парсинг:** `trafilatura>=2.0.0`, `pypdf>=4.0.0`, `python-docx>=1.1.0`
- **Экспорт и графика:** `python-pptx>=1.0.2`, `Pillow>=10.0.0` (DOCX, PPTX, PDF)
- **Озвучка (TTS):** `gTTS>=2.5.0` (активный серверный синтез с MD5-кэшем в памяти), `edge-tts>=6.1.12` (зависимость в окружении, проверяется при старте) и браузерный Web Speech API (резервный вариант)
- **Frontend:** Vanilla HTML/CSS/JS, мультиязычность (`en`, `ru`, `ka` в `static/js/i18n.js`), Pyodide Web Worker (`v0.27.5` с `cdn.jsdelivr.net`) для выполнения Python/Matplotlib/NumPy в студии диаграмм

## Структура проекта

```text
ai_site_protoypey/
├── app.py                        # Точка входа FastAPI, lifespan, страницы /, /charts, /slides и экспорт PPTX/PDF
├── config.py                     # Переменные окружения, модели, лимиты, бюджеты контекста, глубина размышлений, пресеты поиска
├── requirements.txt              # Python-зависимости
├── Modelfile.1.5-flash-lite      # Профиль Ollama (qwen3.5:2b, num_ctx=4096)
├── Modelfile.flash               # Профиль Ollama (qwen3.5:4b, num_ctx=4096)
├── Modelfile.flash-lite          # Профиль Ollama (qwen2.5:3b, num_ctx=4096)
├── Modelfile.pro                 # Профиль Ollama (qwen3:8b, num_ctx=4096)
├── Modelfile.vision              # Профиль Ollama (qwen3.5:4b, num_ctx=2048, num_predict=350)
├── database.db                   # Локальная база SQLite (создаётся/мигрируется автоматически)
├── dataset/
│   └── feedback.jsonl            # Обезличенный датасет оценок 👍/👎
├── backend/
│   ├── auth.py                   # Хэширование паролей (PBKDF2), HttpOnly-сессии, проверка ролей
│   ├── database.py               # SQLite-схема, миграции, квоты, промокоды, папки, чаты, память
│   ├── file_parser.py            # Безопасное извлечение текста (.py, .txt, .md, .json, .pdf, .docx, .zip)
│   ├── memory_service.py         # Выборочное извлечение долгосрочных фактов в global_memory
│   ├── ollama_client.py          # Асинхронный клиент Ollama и логика авто-роутинга
│   ├── pptx_builder.py           # Сборка презентаций .pptx (python-pptx) и .pdf (Pillow)
│   ├── vision.py                 # Обработка изображений и запросы к ilkor-vision
│   ├── web_search.py             # Гибридный и точечный поиск без API-ключей
│   └── routes/
│       ├── auth.py               # /api/auth/*, /api/subscription/*, /api/admin/*
│       ├── chat.py               # /api/health, /api/models, /api/chat (SSE)
│       ├── chats.py              # /api/chats CRUD, поиск по чатам, закрепление, /api/search/presets
│       ├── export.py             # /api/export/docx
│       ├── extensions.py         # Заготовки (stubs) под ComfyUI и /api/presentations/generate
│       ├── files_feedback.py     # /api/files/extract, /api/feedback
│       ├── folders.py            # /api/folders CRUD
│       ├── memory.py             # /api/memory CRUD и /api/memory/extract
│       └── system_tts.py         # /api/tts (gTTS + MD5-кэш)
├── static/
│   ├── index.html                # Основной чат, авторизация, настройки, админ-панель
│   ├── charts.html               # Студия диаграмм (/charts)
│   ├── slides.html               # Студия презентаций (/slides)
│   ├── 404.html                  # Страница 404
│   ├── favicon.svg
│   ├── css/
│   │   ├── style.css             # Стили основного чата (темы: cream, dark, light, midnight, emerald, nordic, amethyst)
│   │   ├── charts.css
│   │   └── slides.css
│   └── js/
│       ├── app.js                # Чат, SSE, Thinking, TTS, файлы, изображения, память, перенос в студии
│       ├── charts.js             # Конструктор графиков, AI-ассистент, Pyodide-очередь и экспорт
│       ├── slides.js             # Редактор слайдов 16:9, AI-генерация/улучшение, экспорт
│       ├── pyodide-worker.js     # Web Worker для выполнения Python в браузере
│       └── i18n.js               # Словари локализации (en, ru, ka)
└── tests/
    └── test_backend.py           # Автотесты бэкенда и статические проверки фронтенда (81 тест)
```

## Переменные окружения

Все переменные необязательные — в `config.py` заданы значения по умолчанию.

| Имя переменной | Назначение |
| --- | --- |
| `OLLAMA_BASE_URL` | Базовый URL локального сервера Ollama. |
| `ILKOR_HOST` | Хост привязки Uvicorn (`127.0.0.1` — только локально, `0.0.0.0` — доступ из локальной сети/VPN). |
| `ILKOR_PORT` | Порт HTTP-сервера портала. |
| `ILKOR_DB_PATH` | Путь к файлу базы данных SQLite. |
| `ILKOR_FEEDBACK_PATH` | Путь к JSONL-файлу обезличенного датасета оценок. |
| `COMFYUI_BASE_URL` | URL будущего сервера ComfyUI (используется заглушкой в `backend/routes/extensions.py`). |
| `ILKOR_PPTX_DIR` | Каталог вывода для заглушки `/api/presentations/generate` (используется в `backend/routes/extensions.py`). |

## Локальный запуск

1. **Установите и запустите Ollama**, затем загрузите базовые модели и создайте профили из `Modelfile.*`:

```powershell
ollama pull qwen3.5:2b
ollama pull qwen3.5:4b
ollama pull qwen2.5:3b
ollama pull qwen3:8b

ollama create ilkor-1.5-flash-lite -f Modelfile.1.5-flash-lite
ollama create ilkor-flash -f Modelfile.flash
ollama create ilkor-flash-lite -f Modelfile.flash-lite
ollama create ilkor-pro -f Modelfile.pro
ollama create ilkor-vision -f Modelfile.vision
```

2. **Активируйте виртуальное окружение и установите зависимости:**

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. **Запустите портал:**

```powershell
.\.venv\Scripts\python.exe app.py
```

4. **Откройте в браузере:** `http://127.0.0.1:8000` (студии доступны на `/charts` и `/slides`). Первый зарегистрированный пользователь автоматически получает роль `admin`.

### Запуск тестов

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Реализованные возможности

### Модели, роутинг и размышления (Thinking)
- Доступные профили: `ilkor-1.5-flash-lite`, `ilkor-flash`, `ilkor-pro`, `ilkor-flash-lite`, `ilkor-vision`.
- Режим **Авто** выбирает подходящую модель в зависимости от сложности, длины запроса, вложений, веб-поиска и прав доступа.
- Потоковый вывод через **SSE** (`POST /api/chat`) с поддержкой кнопки **Стоп** (`AbortController`).
- Настраиваемая глубина размышлений (`auto`, `low`, `medium`, `high`) с отдельным сворачиваемым блоком Thinking и подстановкой текущей даты/времени сервера в системный промпт.

### Аккаунты, тарифы, лимиты и админ-панель
- Регистрация и вход по логину/паролю (`PBKDF2-HMAC-SHA256`, `HttpOnly` cookie-сессии в таблице `sessions`, ограничение попыток входа).
- Роли `admin` (безлимит, доступ к админ-панели) и `user`.
- Тарифы **`free`** и **`pro`** с отдельными суточными лимитами по каждой модели (таблица `user_model_daily_usage`).
- Поддержка промокодов (`promo_codes`, `promo_redemptions`, `POST /api/subscription/promo`).
- Админ-API (`/api/admin/overview`, `/api/admin/users`, смена ролей/лимитов, сброс квот, управление промокодами и глобальными лимитами).

### Локальный контекст чатов и глобальная память
- **Локальная история чата:** изолированные чаты (`chats`, `messages`) и папки (`chat_folders`), закрепление, переименование, удаление и поиск по чатам (`GET /api/chats/search`). При отправке запроса контекст обрезается по бюджетам из `config.py`.
- **Глобальная память (`global_memory`):** автоматическое и ручное извлечение долгосрочных фактов о пользователе (`POST /api/memory/extract`), CRUD в настройках и подмешивание релевантных фактов во все чаты пользователя.

### Веб-поиск без API-ключей
- Гибридный и точечный поиск в `backend/web_search.py`: **DuckDuckGo HTML**, **Wikipedia API** (с fallback на REST summary) и **Google News RSS**, извлечение основного текста страниц через `trafilatura`.
- Пресеты поиска (`python_docs`, `news`, `github`) через `GET /api/search/presets`.
- Переформулирование запроса через лёгкую модель (`ilkor-1.5-flash-lite`), защита от избыточной длины и вывод источников под ответом.

### Файлы, анализ изображений, озвучка и фидбек
- **Файлы:** загрузка и извлечение текста из `.py`, `.txt`, `.md`, `.json`, `.pdf`, `.docx`, `.zip` (`POST /api/files/extract`) с лимитами размера, числа вложений и защитой от zip/docx-бомб.
- **Изображения:** анализ `.png`, `.jpg`, `.jpeg`, `.webp` (до 4 шт., до 10 МБ, проверка `MAX_IMAGE_PIXELS`) через модуль `backend/vision.py` и модель `ilkor-vision` (работает как отдельно, так и в связке с текстовыми моделями).
- **Озвучка (TTS):** серверный синтез `POST /api/tts` на базе **gTTS** (автоопределение `ru`/`en`, MD5-кэш в памяти, очистка markdown/кода перед озвучкой) и резервный браузерный Web Speech API.
- **Экспорт диалогов:** выгрузка в Microsoft Word (`POST /api/export/docx`).
- **Фидбек:** оценки 👍/👎 сохраняют обезличенные записи в `dataset/feedback.jsonl` (`POST /api/feedback`).

### Студия диаграмм (`/charts`)
- Визуальный конструктор таблиц/графиков и редактор Python-кода с выполнением **Matplotlib/NumPy** прямо в браузере в изолированном **Pyodide Web Worker** (`static/js/pyodide-worker.js`).
- Сторожевой таймер выполнения (60 с) и загрузки (180 с) с автоматическим перезапуском воркера и очисткой устаревших графиков.
- Встроенный AI-ассистент (SSE, веб-поиск, Thinking), экспорт PNG (в т.ч. HD 300 DPI) и SVG.
- Перенос данных/графика из чата и отправка в студию презентаций (`/slides`). Проекты хранятся в `localStorage` с изоляцией по пользователю.

### Студия презентаций (`/slides`)
- Редактор широкоформатных слайдов 16:9: 24 темы (для всей колоды и на конкретный слайд), 9 макетов (`title`, `section_header`, `bullets`, `two_columns`, `kpi`, `timeline`, `quote`, `table`, `chart`), заметки докладчика и перетаскиваемые элементы.
- AI-генерация всей колоды и улучшение текущего слайда (включая быстрые действия: сокращение, KPI, перевод, заметки докладчика) с защитой от перезаписи при переключении проекта/слайда.
- Импорт графиков из `/charts` и экспорт в редактируемый **`.pptx`** (`POST /api/slides/export-pptx`) и **`.pdf`** (`POST /api/slides/export-pdf`).

### Интерфейс
- Локализация интерфейса на 3 языка: **English (`en`)**, **Русский (`ru`)**, **ქართული (`ka`)**.
- 7 цветовых тем на CSS-переменных: `cream`, `dark`, `light`, `midnight`, `emerald`, `nordic`, `amethyst`.

## В планах

- **`ilkor-ultra` (`Ilkor AI 1.0 Ultra`)** — описана в метаданных `config.py` как `coming_soon` (недоступна).
- **Генерация изображений через ComfyUI** — эндпоинты `/api/images/status` и `/api/images/generate` в `backend/routes/extensions.py` сейчас возвращают заглушку (`501`).
- **Автоматическая серверная генерация `.pptx` по одному запросу** — `/api/presentations/generate` в `backend/routes/extensions.py` остаётся заглушкой; рабочий экспорт готовых слайдов выполняется через `/api/slides/export-pptx` и `/api/slides/export-pdf`.
