# Ilkor AI

**Ilkor AI** is a self-hosted, multilingual (**English**, **Russian**, **Georgian**) web portal for working with local LLMs and vision models powered by [Ollama](https://ollama.com/). Built with **FastAPI**, a modular **SQLite / PostgreSQL** data layer, and pure **Vanilla HTML / CSS / JavaScript** (zero build tools or bundlers), it runs seamlessly on localhost or in Docker behind a reverse proxy / Cloudflare Tunnel.

---

## Key Features

### Multi-Model AI Chat, Routing & Reasoning
- **Local Ollama profiles:** `ilkor-1.5-flash-lite`, `ilkor-flash-lite`, `ilkor-flash`, `ilkor-pro`, and `ilkor-vision` (plus `ilkor-ultra` reserved as `coming_soon` in `config.py`).
- **Smart Auto-Routing:** automatically selects the best model based on task complexity, message length, attachments, web search mode, and user tier/permissions.
- **Real-time SSE streaming:** token-by-token responses via `POST /api/chat` with instant cancellation (**Stop** button via `AbortController`).
- **Configurable Thinking Mode:** adjustable reasoning depth (`auto`, `low`, `medium`, `high`) rendered in collapsible `<think>` blocks, with current server date/time injected into the system prompt.
- **Web Search (no API keys required):** hybrid and targeted search across **DuckDuckGo HTML**, **Wikipedia API** (with REST summary fallback), and **Google News RSS**, cleaned with `trafilatura`, protected by SSRF filters, with query rewriting and presets (`python_docs`, `news`, `github`).

### Conversation Editing, Variant Carousel & Sharing
- **Edit User Messages (branch truncation):** edit any previously sent user message inline (`PATCH /api/messages/{message_id}`), truncate subsequent messages in that thread, and immediately regenerate a fresh assistant response with the updated context.
- **Assistant Variant Carousel (`< 1 / 2 >`):** regenerating an answer (same model or different model) preserves previous versions instead of overwriting them. Users can switch active variants anytime (`PATCH /api/messages/{message_id}/variant`), and switching updates TTS playback and shared views automatically.
- **Safe Stop / Interruption Handling:** stopping a regeneration mid-stream (`AbortError` / disconnect / empty partial output) preserves all prior variants without losing the carousel.
- **Public Read-Only Sharing (`/s/{share_id}`):** generate a short shareable link (`POST /api/conversations/{chat_id}/share`), preview only the active variant of each message on a lightweight read-only page with XSS escaping (no sidebar, input box, or private memory), and revoke access at any time (`DELETE /api/conversations/{chat_id}/share`, returning `404`).

### Smart Folders, Memory & Search
- **Chats & Folders:** isolated conversations (`chats`, `messages`), pinned chats, incognito mode, and **Smart Folders** (`chat_folders`) with custom per-folder system prompts.
- **Full-Text Chat Search:** fast search across conversations via `GET /api/chats/search`.
- **Two-Tier Memory:**
  - *Local chat context* automatically trimmed to token/character budgets configured in `config.py`.
  - *Global user memory* (`global_memory`) with automatic background extraction (`POST /api/memory/extract`) and full CRUD management in Settings.

### Voice-to-Voice (STT & Neural TTS)
- **Voice Dictation:** built-in microphone input with an automatic **Voice ↔ Voice** mode — when a message is sent via microphone, the assistant's completed reply is automatically read aloud.
- **Server-Side Neural TTS (`POST /api/tts`):** powered by **`edge-tts`** (supporting voice and speech rate selection for English and Russian voices) with an in-memory LRU cache keyed by text, voice, and rate.
- **Automatic Fallback:** seamlessly falls back to **`gTTS`** on the server if `edge-tts` fails or times out, and to the browser **Web Speech API** on the client when needed.
- **Live Voice/Rate Switching:** changing the selected voice or speed while audio is playing restarts playback immediately with the new settings.

### Files, Vision, Sandbox & Built-in Studios
- **Document Parsing:** safe text extraction from `.py`, `.txt`, `.md`, `.json`, `.pdf`, `.docx`, and `.zip` (`POST /api/files/extract`) with size, count, and zip/docx-bomb protection.
- **Image Analysis:** attach up to 4 images (`.png`, `.jpg`, `.jpeg`, `.webp`, max 10 MB each, `MAX_IMAGE_PIXELS` guard) analyzed via `ilkor-vision`.
- **Live HTML/CSS/JS Preview & Python Sandbox:** built-in Canvas Drawer preview for HTML/CSS/JS snippets and in-browser Python execution powered by **Pyodide Web Worker** (`static/js/pyodide-worker.js`).
- **Charts Studio (`/charts`):** visual table/chart builder, in-browser Matplotlib/NumPy execution via Pyodide with watchdog timers, built-in AI assistant, PNG/HD/SVG export, and direct transfer from/to chat and Slides Studio.
- **Slides Studio (`/slides`):** 16:9 presentation editor with 24 themes, 9 slide layouts, speaker notes, draggable elements, AI generation/refinement, chart import from `/charts`, and editable **`.pptx`** / **`.pdf`** export.
- **Conversation Export:** export chats to **Markdown**, **TXT**, **JSON**, **HTML**, and **DOCX** (`POST /api/export/docx`).
- **Feedback Dataset:** thumbs up/down ratings stored anonymously in `dataset/feedback.jsonl` (`POST /api/feedback`).

### Accounts, Security, Admin Panel & UI
- **Authentication & Sessions:** `PBKDF2-HMAC-SHA256` password hashing (minimum 8 characters), `HttpOnly` cookie sessions with **SHA-256 hashed session tokens** stored in the database, and `Origin`/`Referer` CSRF protection on cookie-authenticated mutating requests.
- **Rate Limiting & Overload Protection:** in-memory sliding-window rate limits (`429`) on registration, chat, TTS, file extraction, and memory extraction, plus `asyncio.Semaphore` concurrency guards (`MAX_CONCURRENT_OLLAMA`, `MAX_CONCURRENT_MEMORY_EXTRACT`) to protect local Ollama/CPU resources.
- **Roles, Tiers & Quotas:** `admin` (unlimited access) and `user` roles, `free` and `pro` plans with daily per-model usage tracking (`user_model_daily_usage`), and promo code redemption (`promo_codes`, `promo_redemptions`).
- **Admin Panel:** manage users, roles, daily limits, quota resets, promo codes, and global settings (`/api/admin/*`).
- **Multilingual UI:** full translation in **English (`en`)**, **Russian (`ru`)**, and **Georgian (`ka`)** via `static/js/i18n.js` with no hardcoded UI text.
- **Theming:** 7 CSS-variable-driven themes — `cream`, `dark`, `light`, `midnight`, `emerald`, `nordic`, and `amethyst`.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.12, **FastAPI**, **Uvicorn**, **httpx**, `python-multipart` |
| **Database** | Custom dual-driver layer supporting **SQLite** (local dev & tests) and **PostgreSQL 16** (`psycopg[binary]`) |
| **AI / Vision** | Local **Ollama** HTTP API |
| **Search & Parsing** | `trafilatura`, DuckDuckGo HTML, Wikipedia API, Google News RSS, `pypdf`, `python-docx` |
| **Export & Graphics** | `python-pptx`, `python-docx`, `Pillow` |
| **Voice / TTS** | `edge-tts` (primary), `gTTS` (server fallback), Web Speech API (client fallback & dictation) |
| **Frontend** | Pure **Vanilla HTML / CSS / JavaScript** (modular `<script>` architecture, no bundler), **Pyodide Web Worker** |
| **Deployment** | **Docker**, **Docker Compose**, **Cloudflare Tunnel** friendly (`127.0.0.1:8001` default bind) |

---

## Project Structure

```text
ai_site_protoypey/
├── app.py                        # FastAPI entry point, lifespan, /, /charts, /slides, /s/{share_id}, cache-busting
├── config.py                     # Env vars, DB target, model catalog, rate limits, concurrency & context budgets
├── requirements.txt              # Python dependencies
├── Dockerfile                    # Production container image (Python 3.12-slim, port 8001)
├── docker-compose.yml            # Services: web (port 8001) + db (PostgreSQL 16-alpine with volume & healthcheck)
├── .env.example                  # Template for environment variables
├── .dockerignore                 # Excludes DBs, .env, .venv, backups, and caches from builds
├── scripts/
│   └── migrate_sqlite_to_pg.py   # One-time idempotent migration from SQLite to PostgreSQL (+ sequence sync)
├── dataset/
│   └── feedback.jsonl            # Anonymized 👍/👎 feedback dataset
├── backend/
│   ├── auth.py                   # PBKDF2 hashing, SHA-256 session tokens, Origin/Referer checks, role guards
│   ├── database.py               # Backwards-compatible facade re-exporting backend/db/*
│   ├── file_parser.py            # Safe document extraction (.py, .txt, .md, .json, .pdf, .docx, .zip)
│   ├── memory_service.py         # Selective extraction of long-term facts into global_memory
│   ├── ollama_client.py          # Async Ollama client, auto-routing, concurrency semaphores
│   ├── pptx_builder.py           # Slide deck builder for .pptx (python-pptx) and .pdf (Pillow)
│   ├── rate_limit.py             # In-memory sliding-window rate limiter (429 responses)
│   ├── vision.py                 # Image validation and requests to ilkor-vision
│   ├── web_search.py             # Backwards-compatible facade re-exporting backend/search/*
│   ├── db/
│   │   ├── __init__.py           # Public DB package exports
│   │   ├── core.py               # Connection management (SQLite/PostgreSQL), schema init & migrations, app_settings
│   │   ├── users.py              # Users, roles, hashed sessions, bans/locks
│   │   ├── quotas.py             # Daily limits, user_model_daily_usage, tiers, promo codes
│   │   ├── chats.py              # Folders, chats, messages, variants, sharing, search
│   │   └── memory.py             # Global user memory CRUD
│   ├── search/
│   │   ├── __init__.py           # Public search package exports
│   │   ├── security.py           # URL validation, SSRF protection, safe fetching, HTML cleaning (trafilatura)
│   │   ├── providers.py          # DuckDuckGo HTML, Wikipedia API, and Google News RSS adapters
│   │   ├── query.py              # LLM query rewriting, presets, deduplication, ranking
│   │   └── service.py            # Hybrid search orchestration and context formatting
│   └── routes/
│       ├── auth.py               # /api/auth/*, /api/subscription/*, /api/admin/*
│       ├── chat.py               # /api/health, /api/models, /api/chat (SSE)
│       ├── chats.py              # /api/chats/*, /api/conversations/{id}/share, /api/messages/*, /api/search/presets
│       ├── export.py             # /api/export/docx
│       ├── extensions.py         # Auth-protected stubs for ComfyUI and /api/presentations/generate
│       ├── files_feedback.py     # /api/files/extract, /api/feedback
│       ├── folders.py            # /api/folders CRUD
│       ├── memory.py             # /api/memory CRUD and /api/memory/extract
│       └── system_tts.py         # /api/tts (edge-tts -> gTTS fallback + LRU cache)
├── static/
│   ├── index.html                # Main chat UI, auth, settings, admin panel
│   ├── charts.html               # Charts Studio (/charts)
│   ├── slides.html               # Slides Studio (/slides)
│   ├── 404.html                  # Custom 404 page
│   ├── favicon.svg
│   ├── css/
│   │   ├── style.css             # Main themeable styles (7 themes via CSS variables)
│   │   ├── charts.css
│   │   └── slides.css
│   └── js/
│       ├── i18n.js               # Trilingual localization dictionaries (en, ru, ka)
│       ├── state.js              # Constants, state, DOM refs, themes, API helper, toast, Ollama status
│       ├── auth.js               # Auth modal, account, subscriptions, promos, admin panel, settings, memory
│       ├── voice.js              # Voice dictation, Voice↔Voice flag, edge-tts / Audio / Web Speech playback
│       ├── render.js             # Markdown/code, <think> blocks, Pyodide runner, Canvas preview, variants carousel, inline edit
│       ├── sidebar.js            # Chats, folders, search, pinning, incognito, model/search picker, sharing UI
│       ├── chat.js               # SSE streaming, stop/abort, regeneration, message editing, variant switching
│       ├── export.js             # Export dialog and MD/TXT/JSON/HTML/DOCX exporters
│       ├── app.js                # Entry point: event binding, localization refresh, bootstrap
│       ├── charts.js             # Charts Studio builder, AI assistant, Pyodide queue, export
│       ├── slides.js             # Slides Studio 16:9 editor, AI generation/refinement, export
│       └── pyodide-worker.js     # Isolated Web Worker for executing Python in the browser
└── tests/
    ├── __init__.py
    └── test_backend.py           # 87 unit, integration, security, and static frontend contract tests
```

---

## Environment Variables

Copy `.env.example` to `.env` and adjust values as needed. No real secrets should ever be committed.

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | *(empty → SQLite)* | PostgreSQL connection URL (e.g. `postgresql://user:password@host:5432/ilkor_ai`). Leave empty for local `database.db`. |
| `ILKOR_DB_PATH` | `database.db` | Path to the SQLite database file when `DATABASE_URL` is not set. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server URL (`http://host.docker.internal:11434` in Docker). |
| `SERVER_HOST` / `ILKOR_HOST` | `127.0.0.1` | Uvicorn bind host (`0.0.0.0` inside Docker or when exposing to LAN/VPN). |
| `ILKOR_PORT` | `8000` (`8001` in Docker) | HTTP server port (`8001` in Compose to avoid conflicting with services on `8000` behind Cloudflare Tunnel). |
| `ILKOR_BIND_ADDR` | `127.0.0.1` | Host interface published by Docker Compose. |
| `ILKOR_FEEDBACK_PATH` | `dataset/feedback.jsonl` | Path to the anonymized JSONL feedback dataset. |
| `POSTGRES_DB` | `ilkor_ai` | PostgreSQL database name (Docker Compose). |
| `POSTGRES_USER` | `ilkor` | PostgreSQL username (Docker Compose). |
| `POSTGRES_PASSWORD` | *(set in `.env`)* | PostgreSQL password (change before production use). |
| `MAX_CONCURRENT_OLLAMA` | `2` | Max concurrent chat/vision requests sent to Ollama. |
| `MAX_CONCURRENT_MEMORY_EXTRACT` | `1` | Max concurrent background memory extraction tasks. |
| `ILKOR_RATE_LIMIT_REGISTER` | `10` | Registration requests per minute (per IP). |
| `ILKOR_RATE_LIMIT_CHAT` | `20` | Chat requests per minute (per user). |
| `ILKOR_RATE_LIMIT_TTS` | `30` | TTS requests per minute (per user). |
| `ILKOR_RATE_LIMIT_FILES` | `20` | File extraction requests per minute (per user). |
| `ILKOR_RATE_LIMIT_MEMORY_EXTRACT` | `15` | Memory extraction requests per minute (per user). |
| `COMFYUI_BASE_URL` | *(optional)* | URL for future ComfyUI integration (`backend/routes/extensions.py`). |
| `ILKOR_PPTX_DIR` | *(optional)* | Output directory for the `/api/presentations/generate` stub. |

---

## Local Setup (SQLite)

1. **Ensure Ollama is running** on your machine and your target model profiles are created (`ilkor-1.5-flash-lite`, `ilkor-flash-lite`, `ilkor-flash`, `ilkor-pro`, `ilkor-vision`).
2. **Create/activate a virtual environment and install dependencies:**

   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Run the server:**

   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```

4. Open `http://127.0.0.1:8000` in your browser (`/charts` and `/slides` are also available). The first registered account automatically receives the `admin` role.

---

## Docker Deployment (PostgreSQL)

1. **Prepare environment configuration:**

   ```bash
   cp .env.example .env
   # Edit .env and set a strong POSTGRES_PASSWORD
   ```

2. **Build and start the stack (`web` + `db`):**

   ```bash
   docker compose up -d --build web
   ```

   - `web` listens on `http://127.0.0.1:8001` (ideal for pointing a **Cloudflare Tunnel** ingress rule directly to `http://127.0.0.1:8001`).
   - `db` runs **PostgreSQL 16 Alpine** with a persistent `ilkor_pgdata` volume and healthcheck.
   - `./dataset` is mounted into `/app/dataset` so `feedback.jsonl` persists across rebuilds.
   - `extra_hosts: ["host.docker.internal:host-gateway"]` connects the container to Ollama running on the host machine.

3. **Optional — One-Time Migration from SQLite to PostgreSQL:**

   If you already have data in `database.db`, run the idempotent migration script once (it preserves IDs, timestamps, and hashed session tokens, and resets PostgreSQL sequences):

   ```bash
   docker compose exec -e DATABASE_URL="postgresql://ilkor:<password>@db:5432/ilkor_ai" web \
     python scripts/migrate_sqlite_to_pg.py /path/to/database.db
   ```

   *(Or run it from the host with `DATABASE_URL` pointing to your exposed PostgreSQL instance.)*

---

## Testing

The test suite runs against an isolated local SQLite database and requires no running Docker container:

```bash
python -m unittest discover -s tests
```

On Windows PowerShell with the project venv:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Current suite status: **87 tests passing**, covering authentication, hashed sessions, CSRF Origin checks, rate limiting, quotas & promo codes, PostgreSQL/SQLite query compatibility, web search & SSRF filtering, vision, `edge-tts` / `gTTS` fallback, public sharing & revocation, message editing & branch truncation, variant carousel persistence (including interrupted regenerations), Pyodide worker contracts, i18n trilingual symmetry (`en`/`ru`/`ka`), themes, and modular JS loading.

---

## Roadmap

- **`ilkor-ultra` (`Ilkor AI 1.0 Ultra`)** — listed in `config.py` metadata as `coming_soon`.
- **ComfyUI image generation** — `/api/images/status` and `/api/images/generate` are auth-protected stubs (`501`).
- **One-prompt server-side `.pptx` generation** — `/api/presentations/generate` remains a stub; full slide deck export is available via `/api/slides/export-pptx` and `/api/slides/export-pdf`.
