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
- **Server-Side Neural TTS (`POST /api/tts`):** powered by **`edge-tts`** (with quick voice selection in the active playback bar for English and Russian voices) and an in-memory LRU cache keyed by text, voice, and rate.
- **Automatic Fallback:** seamlessly falls back to **`gTTS`** on the server if `edge-tts` fails or times out, and to the browser **Web Speech API** on the client when needed.
- **Live Voice Switching:** changing the voice in the playback bar while audio is playing restarts playback immediately with the new voice.

### Files, Vision, Sandbox & Built-in Studios
- **Document Parsing:** safe text extraction from `.py`, `.txt`, `.md`, `.json`, `.csv`, `.xlsx`, `.pptx`, `.pdf`, `.docx`, and `.zip` (`POST /api/files/extract`) with magic-bytes MIME verification, size/page/count limits, and ZIP/OOXML-bomb protection. `.csv` (auto-detected encoding & delimiter) and `.xlsx` (`openpyxl`, multi-sheet) tables are converted to Markdown; `.pptx` extracts slide text, Markdown tables, and speaker notes (`python-pptx`).
- **Image Analysis:** attach up to 4 images (`.png`, `.jpg`, `.jpeg`, `.webp`, max 10 MB each, `MAX_IMAGE_PIXELS` guard) analyzed via `ilkor-vision`.
- **Live HTML/CSS/JS Preview & Python Sandbox:** built-in Canvas Drawer preview for HTML/CSS/JS snippets and in-browser Python execution powered by **Pyodide Web Worker** (`static/js/pyodide-worker.js`).
- **Charts Studio (`/charts`):** visual table/chart builder, in-browser Matplotlib/NumPy execution via Pyodide with watchdog timers, built-in AI assistant, PNG/HD/SVG export, and direct transfer from/to chat and Slides Studio.
- **Slides Studio (`/slides`):** 16:9 presentation editor with 24 themes, 9 slide layouts, speaker notes, draggable elements, AI generation/refinement, chart import from `/charts`, and editable **`.pptx`** / **`.pdf`** export.
- **Server-Side Studio Sync (`studio_projects`):** projects for both Slides and Charts are persisted and synced per user in **SQLite / PostgreSQL** via `backend/routes/studios.py` (`GET/PUT/DELETE /api/studios/{studio_type}/projects`, limits: **4 MB** per project, **50 projects** per studio per user). Includes one-time automatic migration from `localStorage` on first signed-in visit and seamless `localStorage` fallback for guests or offline mode.
- **Conversation Export:** export chats to **Markdown**, **TXT**, **JSON**, **HTML**, and **DOCX** (`POST /api/export/docx`).
- **Feedback Dataset:** thumbs up/down ratings stored anonymously in `dataset/feedback.jsonl` (`POST /api/feedback`, without leaking system prompts).

### Accounts, Security, Admin Panel & UI
- **Authentication & Sessions:** `PBKDF2-HMAC-SHA256` password hashing with a unified password policy (**minimum 8 characters, at least one letter and one digit** for both registration and password changes), `HttpOnly; SameSite=Lax` cookie sessions with **SHA-256 hashed session tokens** stored in the database, explicit DB session deletion on `POST /api/auth/logout`, and `Origin`/`Referer`/`Sec-Fetch-Site` CSRF protection on cookie-authenticated mutating requests (respecting `TRUSTED_PROXIES`).
- **Security Tab in Settings:** accessible via the compact dropdown section switcher in Portal Settings, providing:
  - **Password Change (`POST /api/auth/password`):** collapsible form with visibility toggles, strength indicator, and optional sign-out of all other devices.
  - **Active Devices & Sessions (`GET /api/auth/sessions`, `DELETE /api/auth/sessions/{session_id}`, `POST /api/auth/sessions/revoke-all`):** inspect active non-expired sessions (device label, IP, last activity, current-device badge), revoke individual sessions, or sign out all other devices at once.
  - **Security Activity Log (`GET /api/auth/security-events`):** recent 20 security events (`security_events` table: `login_success`, `login_failed`, `password_changed`, `session_revoked`, `sessions_revoked_all`).
  - **Account Sign-Out:** dedicated sign-out button inside the Security tab.
- **Rate Limiting & Overload Protection:** in-memory sliding-window rate limits (`429`) on registration, login, promo redemption, chat, TTS, file extraction, feedback, exports, and security actions; per-user concurrent SSE stream limit; plus `asyncio.Semaphore` concurrency guards (`MAX_CONCURRENT_OLLAMA`, `MAX_CONCURRENT_MEMORY_EXTRACT`) to protect local Ollama/CPU resources.
- **Roles, Tiers & Quotas:** `admin` (unlimited access) and `user` roles, `free` and `pro` plans with atomic daily per-model usage tracking (`user_model_daily_usage`, automatic quota refund on pre-token stream failures), and promo code redemption (`promo_codes`, `promo_redemptions`).
- **Admin & Analytics Panel (`/admin`):** standalone protected page linked from Settings (`admin`-only entry; guests redirect to `/`, non-admins get `403`, served with `Cache-Control: no-store` and `X-Frame-Options: DENY`). Includes Overview & Analytics (7/14/30-day inline SVG charts, all active models breakdown, `feedback.jsonl` summary and export), live Monitoring (host CPU/RAM/Disk, GPU via `nvidia-smi`, Ollama `/api/ps` running models with one-click unload), Users (search/filters/sort/pagination, role/tier/limits/permissions editing, quota reset, session revocation, one-time temporary password reset), Promos/Limits/Portal Settings (global registration toggle and announcement banner), and Audit + Security Event logs.
- **Command Palette & Keyboard Shortcuts:** press `Ctrl+K` / `⌘K` to open the instant Command Palette (`static/js/command_palette.js`), or use direct layout-independent shortcuts with hover tooltips and macOS (`⌥`) labels: `Alt+N` (New Chat), `Alt+I` (Incognito), `Alt+F` (Search Chats), `Alt+,` (Settings), `Alt+U` (Attach File), `Alt+S` (Slides Studio), `Alt+C` (Chart Studio), and `Alt+M` (Model Picker).
- **Offline-Ready Frontend Assets:** `marked`, `DOMPurify`, and `highlight.js` (including the syntax-highlighting CSS theme) are vendored locally in `static/vendor/` so Markdown rendering and code highlighting work without depending on `cdn.jsdelivr.net`.
- **Multilingual UI:** full translation in **English (`en`)**, **Russian (`ru`)**, and **Georgian (`ka`)** via `static/js/i18n.js` with no hardcoded UI text.
- **Theming:** 7 CSS-variable-driven themes — `cream`, `dark`, `light`, `midnight`, `emerald`, `nordic`, and `amethyst`.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.12, **FastAPI**, **Uvicorn**, **httpx**, `python-multipart` |
| **Database** | Custom dual-driver layer supporting **SQLite** (local dev & tests) and **PostgreSQL 16** (`psycopg[binary]`, optional `psycopg_pool`) |
| **AI / Vision** | Local **Ollama** HTTP API |
| **Search & Parsing** | `trafilatura`, DuckDuckGo HTML, Wikipedia API, Google News RSS, `pypdf`, `python-docx`, `openpyxl`, `python-pptx` |
| **Export & Graphics** | `python-pptx`, `python-docx`, `Pillow` |
| **Voice / TTS** | `edge-tts` (primary), `gTTS` (server fallback), Web Speech API (client fallback & dictation) |
| **Frontend** | Pure **Vanilla HTML / CSS / JavaScript** (modular `<script>` architecture, locally vendored `marked` / `DOMPurify` / `highlight.js` in `static/vendor/`, no bundler), **Pyodide Web Worker** |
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
├── Modelfile.1.5-flash-lite      # Ollama profile for ilkor-ai-1.5-flash-lite (base: qwen3.5:2b)
├── Modelfile.flash               # Ollama profile for ilkor-ai-flash (base: qwen3.5:4b)
├── Modelfile.pro                 # Ollama profile for ilkor-ai-pro (base: qwen3:8b)
├── Modelfile.flash-lite          # Ollama profile for ilkor-ai-flash-lite (base: qwen2.5:3b)
├── Modelfile.vision              # Ollama profile for ilkor-vision (base: qwen3.5:4b)
├── scripts/
│   └── migrate_sqlite_to_pg.py   # One-time idempotent migration from SQLite to PostgreSQL (+ sequence sync)
├── dataset/
│   └── feedback.jsonl            # Anonymized 👍/👎 feedback dataset
├── backend/
│   ├── auth.py                   # PBKDF2 hashing, SHA-256 session tokens, session metadata, role guards
│   ├── database.py               # Backwards-compatible facade re-exporting backend/db/*
│   ├── file_parser.py            # Safe document extraction (.py, .txt, .md, .json, .csv, .xlsx, .pptx, .pdf, .docx, .zip) + magic bytes
│   ├── memory_service.py         # Selective extraction of long-term facts into global_memory
│   ├── ollama_client.py          # Backwards-compatible facade re-exporting backend/ollama/*
│   ├── pptx_builder.py           # Backwards-compatible facade re-exporting backend/pptx/*
│   ├── rate_limit.py             # Sliding-window rate limiter (429) & TRUSTED_PROXIES client IP extraction
│   ├── system_monitor.py         # Host (psutil/stdlib), GPU (nvidia-smi), Ollama /api/ps metrics & model unload
│   ├── vision.py                 # Image validation and requests to ilkor-vision
│   ├── web_search.py             # Backwards-compatible facade re-exporting backend/search/*
│   ├── chat_pipeline/
│   │   ├── schemas.py            # Pydantic request schemas & payload size limits for /api/chat
│   │   ├── helpers.py            # Streaming helpers, per-user concurrency tracking, message persistence
│   │   ├── context.py            # Context assembly: history, memory, attachments, vision, web search
│   │   └── stream.py             # SSE streaming pipeline, Ollama semaphore, deadlines, quota refunds
│   ├── ollama/
│   │   ├── client.py             # Async Ollama HTTP client, model resolution, auto-routing, NDJSON streaming
│   │   ├── filters.py            # Thinking/output stream filters and sanitization
│   │   └── prompts.py            # System prompts and prompt-building helpers
│   ├── pptx/
│   │   ├── themes.py             # Slide deck themes and color palettes
│   │   ├── helpers.py            # Layout, typography, and safe filename helpers
│   │   ├── elements.py           # Text boxes, tables, charts, and shapes rendering
│   │   ├── layouts.py            # Slide layout renderers and PPTX assembly
│   │   └── pdf_renderer.py       # Pillow-based PDF export for slide decks
│   ├── db/
│   │   ├── __init__.py           # Public DB package exports
│   │   ├── core.py               # SQLite/PostgreSQL connections & pool, schema init & migrations, app_settings
│   │   ├── users.py              # Users, roles, hashed sessions with device/IP metadata, security_events
│   │   ├── quotas.py             # Atomic daily limits, refunds, user_model_daily_usage, tiers, promo codes
│   │   ├── chats.py              # Folders, chats, messages, variants, sharing, search
│   │   ├── memory.py             # Global user memory CRUD
│   │   ├── audit.py              # Admin audit log (admin_logs)
│   │   ├── analytics.py          # Admin analytics aggregations & streaming feedback.jsonl summary
│   │   └── studios.py            # Server-side studio_projects CRUD and per-user/size limits
│   ├── search/
│   │   ├── __init__.py           # Public search package exports
│   │   ├── security.py           # Strict SSRF protection (ports 80/443, DNS IP checks, manual redirects, byte caps)
│   │   ├── providers.py          # DuckDuckGo HTML, Wikipedia API, and Google News RSS adapters
│   │   ├── query.py              # LLM query rewriting, presets, deduplication, ranking
│   │   └── service.py            # Hybrid search orchestration and context formatting
│   └── routes/
│       ├── auth.py               # /api/auth/* (status, register, login, logout, me), /api/subscription/*
│       ├── security.py           # /api/auth/password, /api/auth/sessions*, /api/auth/security-events
│       ├── admin.py              # /api/admin/* (overview, analytics, monitoring/unload, settings/portal, feedback/export, users, promos, logs, security-events)
│       ├── chat.py               # /api/health, /api/models, /api/chat (SSE)
│       ├── chats.py              # /api/chats/*, /api/conversations/{id}/share, /api/messages/*, /api/search/presets
│       ├── export.py             # /api/export/docx
│       ├── extensions.py         # Auth-protected ComfyUI stubs (/api/images/status hides internal URL from non-admins)
│       ├── files_feedback.py     # /api/files/extract, /api/feedback
│       ├── folders.py            # /api/folders CRUD
│       ├── memory.py             # /api/memory CRUD and /api/memory/extract
│       ├── studios.py            # /api/studios/{studio_type}/projects CRUD (slides & charts sync)
│       └── system_tts.py         # /api/tts (edge-tts -> gTTS fallback + LRU cache)
├── static/
│   ├── index.html                # Main chat UI, auth, settings (incl. Security tab and /admin link)
│   ├── admin.html                # Standalone Admin & Analytics Panel (/admin)
│   ├── charts.html               # Charts Studio (/charts)
│   ├── slides.html               # Slides Studio (/slides)
│   ├── 404.html                  # Custom 404 page
│   ├── favicon.svg
│   ├── vendor/                   # Locally vendored marked, DOMPurify, highlight.js, and syntax theme CSS
│   ├── css/
│   │   ├── tokens.css            # Design tokens & 7 themes via CSS variables
│   │   ├── layout.css            # App shell, sidebar, topbar, model picker
│   │   ├── chat.css              # Message bubbles, markdown, code blocks, composer
│   │   ├── modals.css            # Auth, settings dropdown nav, Security tab, command palette
│   │   ├── admin.css             # Standalone /admin dashboard styles (CSS variables only)
│   │   ├── drawer.css            # Canvas live-preview drawer
│   │   ├── responsive.css        # Mobile & tablet breakpoints
│   │   ├── charts.css
│   │   └── slides.css
│   └── js/
│       ├── i18n.js               # Trilingual localization dictionaries (en, ru, ka)
│       ├── state.js              # Constants, state, DOM refs, themes, API helper, toast, Ollama status
│       ├── auth.js               # Auth modal, settings nav, subscriptions, promos, global memory
│       ├── security.js           # Security tab: password change, active sessions, security activity log
│       ├── admin_page.js         # Standalone /admin panel: overview, monitoring, users, promos, logs
│       ├── voice.js              # Voice dictation, Voice↔Voice flag, edge-tts / Audio / Web Speech playback
│       ├── render/               # markdown.js, code.js, messages.js (Pyodide, Canvas, variants, inline edit)
│       ├── sidebar/              # chats.js, list.js, controls.js (folders, search, model/search picker, sharing)
│       ├── chat.js               # SSE streaming, stop/abort, regeneration, message editing, variant switching
│       ├── export.js             # Export dialog and MD/TXT/JSON/HTML/DOCX exporters
│       ├── command_palette.js    # Command Palette (Ctrl+K / ⌘K) and direct global keyboard shortcuts
│       ├── app.js                # Entry point: event binding, localization refresh, bootstrap
│       ├── studio_common.js      # Shared studio helpers & server sync API client for Slides and Charts
│       ├── charts/               # state.js, data.js, render.js, ai.js, projects.js (+ charts.js entry)
│       ├── slides/               # state.js, projects.js, elements.js, canvas.js, inspector.js, ai.js, export.js (+ slides.js entry)
│       └── pyodide-worker.js     # Isolated Web Worker for executing Python in the browser
└── tests/
    ├── __init__.py
    ├── base.py                   # Shared test fixtures, client helpers, Ollama/search mocks
    ├── test_auth.py              # Auth, password policy, sessions/logout, security events, CSRF, admin
    ├── test_quotas.py            # Quotas, atomic promo codes, subscriptions
    ├── test_chats.py             # Chats, folders, memory, sharing, variants, regenerate, feedback
    ├── test_search.py            # Web search providers, query rewriting, SSRF protection
    ├── test_files_export.py      # File parsing, vision, DOCX/PPTX/PDF export, TTS, static frontend checks
    ├── test_studios.py           # Server-side Slides & Charts project sync CRUD, IDOR, size/count limits
    ├── test_admin_page.py        # /admin access guards, analytics, monitoring/unload, portal settings, i18n
    └── test_audit_fixes.py       # Regression tests for security, concurrency, proxies, and stream limits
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
| `TRUSTED_PROXIES` | `127.0.0.1,::1,172.16.0.0/12` *(in Docker / `.env.example`)* | Comma-separated trusted proxy IPs/CIDRs (e.g. Docker Compose bridge, Nginx, Cloudflare Tunnel). Controls when `X-Forwarded-For`, `X-Forwarded-Host`, and `X-Forwarded-Proto` are trusted for rate limiting, session IP logging, and CSRF Origin checks. |
| `ILKOR_RATE_LIMIT_REGISTER` | `10` | Registration requests per minute (per IP). |
| `ILKOR_RATE_LIMIT_CHAT` | `20` | Chat requests per minute (per user). |
| `ILKOR_RATE_LIMIT_TTS` | `30` | TTS requests per minute (per user). |
| `ILKOR_RATE_LIMIT_FILES` | `20` | File extraction requests per minute (per user). |
| `ILKOR_RATE_LIMIT_MEMORY_EXTRACT` | `15` | Memory extraction requests per minute (per user). |
| `COMFYUI_BASE_URL` | *(optional)* | URL for future ComfyUI integration (`backend/routes/extensions.py`, hidden from non-admin users). |

---

## Step-by-Step Installation Guide

### Prerequisites

- **[Ollama](https://ollama.com/download)** installed and running on your machine.
- **Python 3.12+** (for local SQLite setup) **or** **Docker + Docker Compose** (for PostgreSQL deployment).
- **Hardware guide:**
  - *Minimal setup* (`1.5 Flash-Lite` + `1.5 Flash` + `Vision`): ~6–8 GB RAM / VRAM (uses `qwen3.5:2b` and `qwen3.5:4b`).
  - *Full setup* (adds `1.0 Pro` + `1.0 Flash-Lite`): ~12–16 GB RAM / VRAM (adds `qwen3:8b` and `qwen2.5:3b`).

---

### Step 1 — Clone the Repository

```bash
git clone <your-repo-url>
cd ai_site_protoypey
```

---

### Step 2 — Download Ollama Models & Create Ilkor Profiles

Ilkor AI does not call raw upstream model names directly — it uses custom Ollama profiles defined by the `Modelfile.*` files in the repository root.

| Portal Mode | Ollama Profile Name | Base Model | Modelfile | Role | Required? |
| --- | --- | --- | --- | --- | --- |
| **Ilkor AI 1.5 Flash-Lite** | `ilkor-ai-1.5-flash-lite` | `qwen3.5:2b` | `Modelfile.1.5-flash-lite` | Ultra-fast answers & search query rewrite | **Recommended** |
| **Ilkor AI 1.5 Flash** | `ilkor-ai-flash` | `qwen3.5:4b` | `Modelfile.flash` | Default daily model, Thinking mode & Auto-Router | **Required** |
| **Ilkor Vision** | `ilkor-vision` | `qwen3.5:4b` | `Modelfile.vision` | Image analysis & OCR (shares base with Flash) | **Recommended** |
| **Ilkor AI 1.0 Pro** | `ilkor-ai-pro` | `qwen3:8b` | `Modelfile.pro` | Deep reasoning, complex code & architecture | Optional (for Pro tier) |
| **Ilkor AI 1.0 Flash-Lite** | `ilkor-ai-flash-lite` | `qwen2.5:3b` | `Modelfile.flash-lite` | Secondary lightweight legacy model | Optional |

1. **Pull the base models** in Ollama:

   *Minimal setup (fastest to get started — 2 downloads):*
   ```bash
   ollama pull qwen3.5:2b
   ollama pull qwen3.5:4b
   ```

   *Full setup (also adds Pro and legacy 1.0 Flash-Lite):*
   ```bash
   ollama pull qwen3:8b
   ollama pull qwen2.5:3b
   ```

2. **Create the Ilkor AI model profiles** from the repository root (run the commands matching the base models you pulled):

   ```bash
   ollama create ilkor-ai-1.5-flash-lite -f Modelfile.1.5-flash-lite
   ollama create ilkor-ai-flash -f Modelfile.flash
   ollama create ilkor-vision -f Modelfile.vision
   ```

   *If you pulled the full set, also run:*
   ```bash
   ollama create ilkor-ai-pro -f Modelfile.pro
   ollama create ilkor-ai-flash-lite -f Modelfile.flash-lite
   ```

3. **Verify the profiles are installed:**

   ```bash
   ollama list
   ```

   You should see `ilkor-ai-1.5-flash-lite`, `ilkor-ai-flash`, `ilkor-vision` (and optionally `ilkor-ai-pro`, `ilkor-ai-flash-lite`) in the output.

> **Tip:** Want to use a different base model (e.g. a smaller or larger quantization)? Just edit the `FROM ...` line inside the corresponding `Modelfile.*` and re-run `ollama create ...`.

---

### Step 3A — Local Run (SQLite, Recommended for Personal Use)

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open **`http://127.0.0.1:8000`** in your browser:
- Main chat: `http://127.0.0.1:8000/`
- Admin & Analytics Panel: `http://127.0.0.1:8000/admin` *(admin role required)*
- Charts Studio: `http://127.0.0.1:8000/charts`
- Slides Studio: `http://127.0.0.1:8000/slides`

**First Login:** Register your first account on the sign-in screen (password must be **at least 8 characters** and include **both letters and digits**, e.g. `MyPass123`). The first registered user automatically receives the **`admin`** role (unlimited quotas + access to the Admin Panel in Settings).

---

### Step 3B — Docker Deployment (PostgreSQL, Recommended for Production / Tunnel)

1. **Create `.env` from the template:**

   ```bash
   cp .env.example .env
   ```

   Open `.env` and set at least:
   - `POSTGRES_PASSWORD` — replace with a strong password.
   - `TRUSTED_PROXIES` — defaults to `127.0.0.1,::1,172.16.0.0/12` (covers Docker Compose bridge, local Nginx, and Cloudflare Tunnel so `X-Forwarded-Proto` / `X-Forwarded-Host` / `X-Forwarded-For` and CSRF Origin checks work properly).

2. **Make sure Ollama accepts connections from Docker:**
   - On **Windows / macOS**, Ollama Desktop normally listens on localhost and is reachable via `host.docker.internal:11434`. If the portal shows Ollama as offline inside Docker, set the host environment variable `OLLAMA_HOST=0.0.0.0:11434` and restart Ollama.
   - On **Linux**, ensure Ollama listens on the Docker bridge or `0.0.0.0:11434` (with firewall rules blocking public access to port `11434`).

3. **Build and start the stack (`web` + `db`):**

   ```bash
   docker compose up -d --build web
   ```

   - `web` listens on **`http://127.0.0.1:8001`** (ideal for pointing a **Cloudflare Tunnel** ingress rule or Nginx reverse proxy directly to `http://127.0.0.1:8001`).
   - `db` runs **PostgreSQL 16 Alpine** with a persistent `ilkor_pgdata` volume and healthcheck.
   - `./dataset` is mounted into `/app/dataset` so `feedback.jsonl` persists across rebuilds.
   - `extra_hosts: ["host.docker.internal:host-gateway"]` connects the container to Ollama running on the host machine.

4. **Optional — One-Time Migration from SQLite to PostgreSQL:**

   If you already have data in `database.db`, run the idempotent migration script once (it preserves IDs, timestamps, hashed session tokens, studio projects, and security events, and resets PostgreSQL sequences):

   ```bash
   docker compose exec -e DATABASE_URL="postgresql://ilkor:<password>@db:5432/ilkor_ai" web \
     python scripts/migrate_sqlite_to_pg.py /path/to/database.db
   ```

   *(Or run it from the host with `DATABASE_URL` pointing to your exposed PostgreSQL instance.)*

---

### Troubleshooting

- **Portal says Ollama is offline or models are missing:**
  - Verify Ollama is running (`ollama list`) and check that the profile names match the table above (`ilkor-ai-flash`, `ilkor-ai-1.5-flash-lite`, `ilkor-vision`, etc.) — pulling `qwen3.5:4b` alone is not enough until you run `ollama create`.
  - In Docker, verify `OLLAMA_BASE_URL=http://host.docker.internal:11434` and that Ollama on the host is reachable from the container.
- **403 CSRF Origin mismatch behind Nginx / Cloudflare Tunnel:**
  - Check that `TRUSTED_PROXIES` includes your reverse proxy / Docker subnet IP (e.g. `127.0.0.1,::1,172.16.0.0/12`) and that your proxy forwards `Host` and `X-Forwarded-Proto`.
- **Slow first response:**
  - The first request loads the model into RAM/VRAM (`OLLAMA_KEEP_ALIVE=10m` keeps it warm for subsequent turns). If your machine has limited RAM, stick to the minimal setup (`1.5 Flash-Lite` + `1.5 Flash`).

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

Current suite status: **127 tests passing** across 8 test modules (`test_auth.py`, `test_quotas.py`, `test_chats.py`, `test_search.py`, `test_files_export.py`, `test_studios.py`, `test_admin_page.py`, `test_audit_fixes.py`), covering authentication, password policy, hashed sessions & logout cleanup, security events, CSRF Origin & `TRUSTED_PROXIES` checks, rate limiting, atomic quotas & promo codes, studio project sync & IDOR protection, standalone `/admin` access control, analytics, monitoring/model unload, portal registration toggle & announcement banner, API `error_code` and SSE `status_code` localization, PostgreSQL/SQLite query compatibility, web search & SSRF filtering, magic-bytes file validation & `.csv`/`.xlsx`/`.pptx` parsing, vision, `edge-tts` / `gTTS` fallback, public sharing & revocation, message editing & branch truncation, variant carousel persistence (including interrupted regenerations), Pyodide worker contracts, local vendor assets, i18n trilingual symmetry (`en`/`ru`/`ka`), themes, and modular JS loading.

---

## Roadmap

- **`ilkor-ultra` (`Ilkor AI 1.0 Ultra`)** — listed in `config.py` metadata as `coming_soon`.
- **ComfyUI image generation** — `/api/images/status` (hiding internal `COMFYUI_BASE_URL` from non-admin users) and `/api/images/generate` are auth-protected stubs (`501`).
