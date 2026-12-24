# Ilkor AI

A local web portal built with **FastAPI + httpx + SQLite** and pure **HTML / CSS / JavaScript** (no bundlers) for working with local LLMs and vision models in **Ollama**. Supports streaming chat (SSE), API-key-free web search, image analysis, text-to-speech, document export, and two built-in studios: **Charts** (`/charts`) and **Slides** (`/slides`).

## Stack & Dependencies

- **Backend:** Python, `fastapi>=0.115.0`, `uvicorn>=0.32.0`, `httpx>=0.27.0`, `python-multipart>=0.0.9`
- **Database:** SQLite (automatic initialization and migration on startup)
- **LLM / Vision:** local [Ollama](https://ollama.com/) server (`Modelfile.*` in root)
- **Web Search & Parsing:** `trafilatura>=2.0.0`, `pypdf>=4.0.0`, `python-docx>=1.1.0`
- **Export & Graphics:** `python-pptx>=1.0.2`, `Pillow>=10.0.0` (DOCX, PPTX, PDF)
- **Text-to-Speech (TTS):** `gTTS>=2.5.0` (active server-side synthesis with in-memory MD5 cache), `edge-tts>=6.1.12` (dependency in the environment, checked at startup), and browser Web Speech API (fallback)
- **Frontend:** Vanilla HTML/CSS/JS, multilingual (`en`, `ru`, `ka` in `static/js/i18n.js`), Pyodide Web Worker (`v0.27.5` from `cdn.jsdelivr.net`) for running Python/Matplotlib/NumPy in the Charts Studio

## Project Structure

```text
ai_site_protoypey/
├── app.py                        # FastAPI entry point, lifespan, pages /, /charts, /slides, and PPTX/PDF export
├── config.py                     # Environment variables, models, limits, context budgets, thinking depth, search presets
├── requirements.txt              # Python dependencies
├── Modelfile.1.5-flash-lite      # Ollama profile (qwen3.5:2b, num_ctx=4096)
├── Modelfile.flash               # Ollama profile (qwen3.5:4b, num_ctx=4096)
├── Modelfile.flash-lite          # Ollama profile (qwen2.5:3b, num_ctx=4096)
├── Modelfile.pro                 # Ollama profile (qwen3:8b, num_ctx=4096)
├── Modelfile.vision              # Ollama profile (qwen3.5:4b, num_ctx=2048, num_predict=350)
├── database.db                   # Local SQLite database (created/migrated automatically)
├── dataset/
│   └── feedback.jsonl            # Anonymized 👍/👎 feedback dataset
├── backend/
│   ├── auth.py                   # Password hashing (PBKDF2), HttpOnly sessions, role verification
│   ├── database.py               # SQLite schema, migrations, quotas, promo codes, folders, chats, memory
│   ├── file_parser.py            # Safe text extraction (.py, .txt, .md, .json, .pdf, .docx, .zip)
│   ├── memory_service.py         # Selective extraction of long-term facts into global_memory
│   ├── ollama_client.py          # Async Ollama client and auto-routing logic
│   ├── pptx_builder.py           # Presentation builder for .pptx (python-pptx) and .pdf (Pillow)
│   ├── vision.py                 # Image processing and requests to ilkor-vision
│   ├── web_search.py             # Hybrid and targeted search without API keys
│   └── routes/
│       ├── auth.py               # /api/auth/*, /api/subscription/*, /api/admin/*
│       ├── chat.py               # /api/health, /api/models, /api/chat (SSE)
│       ├── chats.py              # /api/chats CRUD, chat search, pinning, /api/search/presets
│       ├── export.py             # /api/export/docx
│       ├── extensions.py         # Stubs for ComfyUI and /api/presentations/generate
│       ├── files_feedback.py     # /api/files/extract, /api/feedback
│       ├── folders.py            # /api/folders CRUD
│       ├── memory.py             # /api/memory CRUD and /api/memory/extract
│       └── system_tts.py         # /api/tts (gTTS + MD5 cache)
├── static/
│   ├── index.html                # Main chat, auth, settings, admin panel
│   ├── charts.html               # Charts Studio (/charts)
│   ├── slides.html               # Slides Studio (/slides)
│   ├── 404.html                  # 404 page
│   ├── favicon.svg
│   ├── css/
│   │   ├── style.css             # Main chat styles (themes: cream, dark, light, midnight, emerald, nordic, amethyst)
│   │   ├── charts.css
│   │   └── slides.css
│   └── js/
│       ├── app.js                # Chat, SSE, Thinking, TTS, files, images, memory, studio transfer
│       ├── charts.js             # Chart builder, AI assistant, Pyodide queue, and export
│       ├── slides.js             # 16:9 slide editor, AI generation/refinement, export
│       ├── pyodide-worker.js     # Web Worker for executing Python in the browser
│       └── i18n.js               # Localization dictionaries (en, ru, ka)
└── tests/
    └── test_backend.py           # Backend automated tests and static frontend checks (81 tests)
```

## Environment Variables

All variables are optional — default values are defined in `config.py`.

| Variable Name | Description |
| --- | --- |
| `OLLAMA_BASE_URL` | Base URL of the local Ollama server. |
| `ILKOR_HOST` | Uvicorn bind host (`127.0.0.1` for local only, `0.0.0.0` for LAN/VPN access). |
| `ILKOR_PORT` | HTTP server port for the portal. |
| `ILKOR_DB_PATH` | Path to the SQLite database file. |
| `ILKOR_FEEDBACK_PATH` | Path to the JSONL file for the anonymized feedback dataset. |
| `COMFYUI_BASE_URL` | URL of a future ComfyUI server (used by the stub in `backend/routes/extensions.py`). |
| `ILKOR_PPTX_DIR` | Output directory for the `/api/presentations/generate` stub (used in `backend/routes/extensions.py`). |

## Local Setup

1. **Install and start Ollama**, then pull the base models and create the profiles from `Modelfile.*`:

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

2. **Activate the virtual environment and install dependencies:**

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

3. **Start the portal:**

```powershell
.\.venv\Scripts\python.exe app.py
```

4. **Open in your browser:** `http://127.0.0.1:8000` (studios are available at `/charts` and `/slides`). The first registered user automatically receives the `admin` role.

### Running Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Implemented Features

### Models, Routing & Thinking
- Available profiles: `ilkor-1.5-flash-lite`, `ilkor-flash`, `ilkor-pro`, `ilkor-flash-lite`, `ilkor-vision`.
- **Auto** mode selects the appropriate model based on complexity, prompt length, attachments, web search, and access permissions.
- Streaming output via **SSE** (`POST /api/chat`) with **Stop** button support (`AbortController`).
- Configurable thinking depth (`auto`, `low`, `medium`, `high`) with a separate collapsible Thinking block and automatic injection of the current server date/time into the system prompt.

### Accounts, Plans, Limits & Admin Panel
- Login and registration with username/password (`PBKDF2-HMAC-SHA256`, `HttpOnly` cookie sessions in the `sessions` table, login attempt rate limiting).
- Roles: `admin` (unlimited access, admin panel access) and `user`.
- **`free`** and **`pro`** plans with separate daily limits per model (`user_model_daily_usage` table).
- Promo code support (`promo_codes`, `promo_redemptions`, `POST /api/subscription/promo`).
- Admin API (`/api/admin/overview`, `/api/admin/users`, role/limit changes, quota resets, promo code and global limit management).

### Local Chat Context & Global Memory
- **Local chat history:** isolated chats (`chats`, `messages`) and folders (`chat_folders`), pinning, renaming, deletion, and chat search (`GET /api/chats/search`). Context is trimmed according to budgets in `config.py` when sending a request.
- **Global memory (`global_memory`):** automatic and manual extraction of long-term facts about the user (`POST /api/memory/extract`), CRUD in settings, and injection of relevant facts across all of a user's chats.

### API-Key-Free Web Search
- Hybrid and targeted search in `backend/web_search.py`: **DuckDuckGo HTML**, **Wikipedia API** (with REST summary fallback), and **Google News RSS**, extracting main page content via `trafilatura`.
- Search presets (`python_docs`, `news`, `github`) via `GET /api/search/presets`.
- Query reformulation via a lightweight model (`ilkor-1.5-flash-lite`), length protection, and source citations displayed under the response.

### Files, Image Analysis, TTS & Feedback
- **Files:** upload and text extraction from `.py`, `.txt`, `.md`, `.json`, `.pdf`, `.docx`, `.zip` (`POST /api/files/extract`) with size/count limits and zip/docx bomb protection.
- **Images:** analysis of `.png`, `.jpg`, `.jpeg`, `.webp` (up to 4 images, up to 10 MB, `MAX_IMAGE_PIXELS` check) via `backend/vision.py` and the `ilkor-vision` model (works standalone or paired with text models).
- **Text-to-Speech (TTS):** server-side synthesis at `POST /api/tts` powered by **gTTS** (`ru`/`en` auto-detection, in-memory MD5 cache, markdown/code stripping before synthesis) and browser Web Speech API fallback.
- **Chat export:** export conversations to Microsoft Word (`POST /api/export/docx`).
- **Feedback:** 👍/👎 ratings save anonymized entries to `dataset/feedback.jsonl` (`POST /api/feedback`).

### Charts Studio (`/charts`)
- Visual table/chart builder and Python code editor running **Matplotlib/NumPy** directly in the browser inside an isolated **Pyodide Web Worker** (`static/js/pyodide-worker.js`).
- Execution (60s) and loading (180s) watchdog timers with automatic worker restart and cleanup of stale charts.
- Built-in AI assistant (SSE, web search, Thinking), PNG (including HD 300 DPI) and SVG export.
- Transfer data/charts from chat and send them to Slides Studio (`/slides`). Projects are stored in `localStorage` with per-user isolation.

### Slides Studio (`/slides`)
- Widescreen 16:9 slide editor: 24 themes (per deck or per slide), 9 layouts (`title`, `section_header`, `bullets`, `two_columns`, `kpi`, `timeline`, `quote`, `table`, `chart`), speaker notes, and draggable elements.
- AI generation of entire decks and refinement of the current slide (including quick actions: shorten, KPI, translate, speaker notes) with overwrite protection when switching projects/slides.
- Import charts from `/charts` and export to editable **`.pptx`** (`POST /api/slides/export-pptx`) and **`.pdf`** (`POST /api/slides/export-pdf`).

### Interface
- Localized into 3 languages: **English (`en`)**, **Russian (`ru`)**, **Georgian (`ka`)**.
- 7 color themes using CSS variables: `cream`, `dark`, `light`, `midnight`, `emerald`, `nordic`, `amethyst`.

## Roadmap

- **`ilkor-ultra` (`Ilkor AI 1.0 Ultra`)** — listed in `config.py` metadata as `coming_soon` (unavailable).
- **Image generation via ComfyUI** — `/api/images/status` and `/api/images/generate` in `backend/routes/extensions.py` currently return a stub (`501`).
- **One-prompt server-side `.pptx` generation** — `/api/presentations/generate` in `backend/routes/extensions.py` remains a stub; working slide export is handled via `/api/slides/export-pptx` and `/api/slides/export-pdf`.
