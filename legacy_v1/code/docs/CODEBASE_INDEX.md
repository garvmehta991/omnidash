# OmniDash: Comprehensive Codebase Index & Architecture Catalog

> **Version**: 2.9.0 (Production Stable)  
> **Last Verified**: 2026-10-26  
> **Architecture Pattern**: Decoupled 3-Tier Layered Architecture (`frontend` / `backend` / `api`)  
> **Target Deployment**: Local Workstation Kiosk & Private Tailscale Mesh

---

## Table of Contents
1. [Tech Stack Breakdown](#1-tech-stack-breakdown)
2. [Complete Directory & File Registry](#2-complete-directory--file-registry)
   - [Root Entrypoints & Configuration](#root-entrypoints--configuration)
   - [Backend Core (`backend/core/`)](#backend-core-backendcore)
   - [Backend Models (`backend/models/`)](#backend-models-backendmodels)
   - [Backend Services (`backend/services/`)](#backend-services-backendservices)
   - [Backend Page Views (`backend/views/`)](#backend-page-views-backendviews)
   - [REST API Layer (`api/v1/`)](#rest-api-layer-apiv1)
   - [Frontend Templates & Partials (`frontend/templates/`)](#frontend-templates--partials-frontendtemplates)
   - [Frontend Modular CSS (`frontend/static/css/`)](#frontend-modular-css-frontendstaticcss)
   - [Frontend Modular JavaScript (`frontend/static/js/`)](#frontend-modular-javascript-frontendstaticjs)
   - [Vendored Libraries & Assets (`frontend/static/vendor/`)](#vendored-libraries--assets-frontendstaticvendor)
   - [Data Store & Caches (`data/`)](#data-store--caches-data)
   - [User Vault (`user_vault/`)](#user-vault-user_vault)
   - [Documentation & Scripts (`docs/`, `scripts/`)](#documentation--scripts-docs-scripts)
   - [Test Suite (`tests/`)](#test-suite-tests)
3. [Core Feature Breakdown](#3-core-feature-breakdown)
4. [Database & Persistence Architecture](#4-database--persistence-architecture)
5. [REST API Endpoint Matrix](#5-rest-api-endpoint-matrix)
6. [Security, Networking & Service Management](#6-security-networking--service-management)

---

## 1. Tech Stack Breakdown

### Backend Runtime & Framework
| Component | Technology | Version | Purpose |
| :--- | :--- | :--- | :--- |
| **Language** | Python | `>= 3.10` (tested on 3.12, 3.14) | Core server logic, API, background scrapers |
| **Web Framework** | Flask | `3.1.3` | WSGI application factory, blueprints, routing |
| **WSGI Server** | Gunicorn | `26.2.0` | Production concurrency (`gthread` worker class, 1 worker, 6 threads, preloaded) |
| **System Diagnostics**| Direct Linux `/proc` | Kernel Filesystem | Real-time CPU usage (`/proc/stat`), RAM utilization (`/proc/meminfo`), uptime (`/proc/uptime`) with zero external dependencies |
| **Networking/HTTP** | requests | `2.34.2` | External API fetching (Codeforces, LeetCode, GitHub, contest feeds) with retry backoff |
| **Push Alerts** | ntfy | REST API | Non-blocking push alerts for deadlines, contests, and CF solves |
| **Testing** | pytest | `8.3.4` | 70 passing automated unit and integration tests |

### Persistence & Storage
| Component | Technology | Storage Mechanism | Purpose |
| :--- | :--- | :--- | :--- |
| **Primary Database** | SQLite 3 | WAL Mode (`PRAGMA journal_mode = WAL`) + FTS5 | Single source of truth for mutable data (`timer_sessions`, `deadlines`, `courses`, `system_config`, `ritual_history`) + FTS5 full-text indexing |
| **Seed & Cache Stores**| JSON | Atomic file writes (`data/seed/`, `data/runtime/*.json`) | Seed puzzles/typing snippets and external API caches with fsync |
| **User Vault** | Local Filesystem | Hierarchical directory tree (`user_vault/`) | Academic course notes, PDF syllabi, C++ blueprints, and personal drive |

### Frontend & Client Presentation
| Component | Technology | Characteristics | Purpose |
| :--- | :--- | :--- | :--- |
| **Markup Engine** | Jinja2 | Semantic HTML5 | Server-side rendered views, layout inheritance, partials |
| **Styling** | Modular CSS3 | CSS Variables (Tokens), Flexbox, CSS Grid | Deep zinc Linear/Vercel aesthetic, zero framework overhead |
| **Client Scripting** | Vanilla ES6+ JS | Decoupled event-driven modules & utils | Zen mode, arena navigation, Zetamac math, typing engine, timer sync, centralized rAF ticker |
| **Math Typesetting** | KaTeX | `0.16.9` (100% self-hosted & vendored) | Fast LaTeX rendering for 315 quant interview problems |
| **Markdown Parser** | Marked.js | `9.1.6` (self-hosted) | Client-side Notion-style document rendering for vault markdown files |
| **Code Highlighting**| Highlight.js | `11.9.0` (self-hosted) | Syntax highlighting in code typing trainer and doc viewer |

### Infrastructure & Networking
| Component | Technology | Configuration | Purpose |
| :--- | :--- | :--- | :--- |
| **Private Mesh** | Tailscale | CGNAT `100.64.0.0/10`, ULA `fd7a:115c:a1e0::/48` | Secure multi-device phone and laptop access without public exposure |
| **Service Supervisor**| Systemd | `omnidash.service` (`Restart=on-failure`) | 24/7 background operation, sandboxed filesystem protection, journal logging |
| **Kiosk Engine** | Firefox / Chromium | `--kiosk` fullscreen mode | Dedicated hardware display on workstation monitor |

---

## 2. Complete Directory & File Registry

### Root Entrypoints & Configuration

- [`app.py`](file:///home/insan/omnidash/app.py)  
  **Role**: Development application entrypoint.  
  **Usage**: Thin re-export (`from wsgi import app`) and runner for local debugging on `0.0.0.0:5000`.

- [`wsgi.py`](file:///home/insan/omnidash/wsgi.py)  
  **Role**: Production WSGI entrypoint for Gunicorn.  
  **Usage**: Instantiates `app = create_app()` for Gunicorn master and worker processes.

- [`gunicorn.conf.py`](file:///home/insan/omnidash/gunicorn.conf.py)  
  **Role**: Production Gunicorn configuration.  
  **Usage**: Dynamic Tailscale + loopback binding (`127.0.0.1:5000` and Tailscale CGNAT IP), `workers = 1`, `threads = 6`, `worker_class = "gthread"`, and `preload_app = True` for single-worker in-memory cache coherence and high throughput.

- [`omnidash.service`](file:///home/insan/omnidash/omnidash.service)  
  **Role**: Systemd unit definition for 24/7 background operation.  
  **Usage**: Sandboxed with `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`, `ReadWritePaths=data/ user_vault/`, `Restart=on-failure`, and systemd journal logging.

- [`requirements.txt`](file:///home/insan/omnidash/requirements.txt)  
  **Role**: Version-pinned Python production dependencies (`Flask==3.1.3`, `gunicorn==26.2.0`, `requests==2.34.2`, etc.).

- [`requirements-dev.txt`](file:///home/insan/omnidash/requirements-dev.txt)  
  **Role**: Development and testing dependencies (`pytest`, `pytest-cov`, `ruff`, `mypy`).

- [`Makefile`](file:///home/insan/omnidash/Makefile)  
  **Role**: Task runner for developer workflow (`make run`, `make test`, `make lint`, `make fmt`, `make check`).

- [`pyproject.toml`](file:///home/insan/omnidash/pyproject.toml)  
  **Role**: Tooling configuration for Ruff (linter/formatter) and Mypy (type checker).

- [`.pre-commit-config.yaml`](file:///home/insan/omnidash/.pre-commit-config.yaml)  
  **Role**: Pre-commit hooks for formatting, linting, and sanity checks.

- [`pytest.ini`](file:///home/insan/omnidash/pytest.ini)  
  **Role**: Pytest configuration file. Configures discovery in `tests/`.

- [`.gitignore`](file:///home/insan/omnidash/.gitignore)  
  **Role**: Git exclusion manifest. Excludes virtual environments (`venv/`), runtime caches (`data/runtime/`), and private vault files.

- [`.env.example`](file:///home/insan/omnidash/.env.example)  
  **Role**: Environment variable reference template. Documents optional overrides (`PORT`, `OMNIDASH_ADMIN_PASSWORD`).

- [`README.md`](file:///home/insan/omnidash/README.md)  
  **Role**: Master project README and developer portal.

---

### Backend Core (`backend/core/`)

- [`backend/core/__init__.py`](file:///home/insan/omnidash/backend/core/__init__.py)  
  **Role**: Core module initialization; exports settings, paths, and shared utilities.

- [`backend/core/config.py`](file:///home/insan/omnidash/backend/core/config.py)  
  **Role**: Single Source of Truth for system configuration.  
  **Key Exports**:  
  - `settings`: Central singleton containing `PROJECT_ROOT`, `DATA_DIR`, `SEED_DIR`, `RUNTIME_DIR`, `USER_VAULT_DIR`, `DB_FILE`, and `ALLOWED_NETWORKS`.  
  - `ALLOWED_NETWORKS`: Enforces IP restrictions allowing only localhost and Tailscale mesh subnets.

- [`backend/core/io.py`](file:///home/insan/omnidash/backend/core/io.py)  
  **Role**: Robust atomic file writing with fsync (`atomic_write_json`) and safe JSON loading (`safe_read_json`).

- [`backend/core/timeutil.py`](file:///home/insan/omnidash/backend/core/timeutil.py)  
  **Role**: Standardized Indian Standard Time (`IST`, `UTC+05:30`) helpers: `now_ist()` and `format_duration()`.

- [`backend/core/cache.py`](file:///home/insan/omnidash/backend/core/cache.py)  
  **Role**: Thread-safe in-memory `TTLCache` with TTL invalidation.

---

### Backend Models (`backend/models/`)

- [`backend/models/__init__.py`](file:///home/insan/omnidash/backend/models/__init__.py)  
  **Role**: Models module initialization; re-exports timetable structures.

- [`backend/models/timetable.py`](file:///home/insan/omnidash/backend/models/timetable.py)  
  **Role**: Academic timetable schedule definition and slot parser.  
  **Key Exports**:  
  - `DAYS`: Mon–Fri array.  
  - `TIME_SLOTS`: Precise slot definitions matching IIT Roorkee lecture/lab timings (08:00 to 18:00).  
  - `RAW_SCHEDULE`: Raw schedule matrix mapping slots to course codes, lecture halls, and practical tags.  
  - `get_full_timetable()`: Builds normalized grid data for Jinja template rendering.

---

### Backend Services (`backend/services/`)

- [`backend/services/__init__.py`](file:///home/insan/omnidash/backend/services/__init__.py)  
  **Role**: Unified services public interface. Exposes clean service functions to views and APIs.

- [`backend/services/db.py`](file:///home/insan/omnidash/backend/services/db.py)  
  **Role**: Core SQLite database service with Write-Ahead Logging (WAL) and single source of truth for all mutable state (`courses`, `deadlines`, `timer_sessions`, `system_config`, `ritual_status`).  
  **Key Functions**:  
  - `db_conn()`: Context manager for thread-safe SQLite connection handling with automatic commit, rollback, and closing.  
  - `init_db()`: Initializes tables, runs `PRAGMA user_version = 1` migrations, and seeds from seed data if empty.  
  - `db_checkpoint()`: Executes `PRAGMA wal_checkpoint(TRUNCATE)` for low disk footprint.  
  - `db_get_ritual_status(target_date)`: Fetches ritual check-off state, task count, completion flag, and streak.  
  - `db_save_ritual_status(...)`: Upserts daily ritual progress into SQLite.  
  - `db_calculate_ritual_streak(as_of_date)`: Computes unbroken consecutive ritual streak.  
  - `db_load_timer_sessions(...)`, `db_save_timer_session(...)`: Timer session queries and persistence.

- [`backend/services/watchers.py`](file:///home/insan/omnidash/backend/services/watchers.py)  
  **Role**: Background daemon supervisor.  
  **Key Functions**:  
  - `start_watchers()`: Spawns CF submission watcher and contest sync threads safely once per server lifecycle (e.g. in Gunicorn worker 0 `post_fork`).  
  - `stop_watchers()`: Gracefully halts watcher threads on shutdown.

- [`backend/services/codeforces.py`](file:///home/insan/omnidash/backend/services/codeforces.py)  
  **Role**: Competitive programming telemetry, caching, and background sync.  
  **Key Functions**:  
  - `fetch_cf_user_stats(handle, force_profile_scrape)`: Queries Codeforces official API with retry backoff for rating, rank, max rating, and recent verdicts.  
  - `fetch_leetcode_stats(handle)`: Queries LeetCode GraphQL endpoint for solved problem breakdown.  
  - `fetch_github_stats(handle)`: Queries GitHub REST API for public repository and commit statistics.  
  - `start_cf_watcher(...)`: 300-second non-blocking background daemon polling live Codeforces activity.

- [`backend/services/contests.py`](file:///home/insan/omnidash/backend/services/contests.py)  
  **Role**: Multi-platform contest aggregator.  
  **Key Functions**:  
  - `refresh_contests()`: Aggregates upcoming contests across Codeforces, AtCoder, and CodeChef with cached fallback and retry backoff.  
  - `start_contest_watcher(...)`: Background daemon refreshing contest calendar every 30 minutes.

- [`backend/services/puzzles.py`](file:///home/insan/omnidash/backend/services/puzzles.py)  
  **Role**: 315 Quant and probability interview puzzle provider.  
  **Key Functions**:  
  - `load_quant_puzzles()`: Reads sanitized puzzle database from `data/seed/quant_puzzles.json`.  
  - `get_daily_puzzle()`: Computes deterministic daily puzzle based on epoch date hash.  
  - `get_random_puzzle(exclude_id)`: Selects randomized problem for rapid quant drill practice.  
  - `get_puzzle_reviews()`, `save_puzzle_reviews(...)`: Persists SM-2 spaced repetition review intervals and scores in SQLite.

- [`backend/services/timer.py`](file:///home/insan/omnidash/backend/services/timer.py)  
  **Role**: Arena stopwatch and Pomodoro session manager.  
  **Key Functions**:  
  - `add_timer_session(...)`, `delete_timer_session(...)`, `clear_all_timer_sessions()`: CRUD helpers backed directly by SQLite.  
  - `get_timer_summary(...)`: Computes daily focus minutes and session counts for the activity heatmap.

- [`backend/services/typing.py`](file:///home/insan/omnidash/backend/services/typing.py)  
  **Role**: Typing practice snippet loader and typing telemetry tracker.  
  **Key Functions**:  
  - `load_typing_snippets(category)`: Loads C++ algorithms (`snippets.json`), cognitive biases (`decision_lab.json`), and complex systems (`complexity_explorables.json`).  
  - `add_typing_snippet(...)`: Constant-time password protected endpoint for appending custom code snippets.  
  - `load_typing_stats()`, `save_typing_stats(...)`: Persists WPM and accuracy metrics.

- [`backend/services/vault.py`](file:///home/insan/omnidash/backend/services/vault.py)  
  **Role**: Personal cloud storage and file vault manager. Supports external 300GB LUKS drive mount (`/run/media/insan/Server/omnidash/vault`), keep-awake mechanical HDD heartbeat, path sanitization via `os.path.realpath`, and local fallback (`user_vault/`).  
  **Key Functions**:  
  - `build_vault_tree()`: Generates recursive directory tree with file sizes, modified timestamps, and file types.  
  - `is_vault_mounted()`: Verifies external drive presence and `.omnidash_vault` sentinel file.  
  - `write_heartbeat()`: Touches `.heartbeat` to keep mechanical hard drives awake.  
  - `save_vault_upload(...)`: Handles secure multi-file and directory uploads.  
  - `rename_vault_item(...)`, `delete_vault_item(...)`, `batch_delete_vault_items(...)`, `move_vault_items(...)`: File operations.

- [`backend/services/inbox.py`](file:///home/insan/omnidash/backend/services/inbox.py)  
  **Role**: Gmail & Email Event Connector (IMAP SSL & OAuth 2.0). Scans inbox for academic deadlines, exams, and contest announcements.  
  **Key Functions**:  
  - `sync_email_inbox(days_back=7)`: Connects to IMAP or Gmail API, extracts dates and course codes, and upserts candidate items.  
  - `save_imap_config(...)`, `disconnect_email()`: Manages email connection credentials in SQLite.  
  - `save_inbox_candidate_to_deadlines(...)`: Converts an inbox candidate into an academic deadline.

- [`backend/services/capture.py`](file:///home/insan/omnidash/backend/services/capture.py)  
  **Role**: Single-line quick-capture parser for iOS Shortcuts, Android Tasker, and phone widgets. Parses text into deadlines, courses, or persistent quick notes.

- [`backend/services/digest.py`](file:///home/insan/omnidash/backend/services/digest.py)  
  **Role**: Weekly digest compiler. Summarizes upcoming week deadlines, contest schedules, and ritual consistency.

- [`backend/services/notify.py`](file:///home/insan/omnidash/backend/services/notify.py)  
  **Role**: Asynchronous, non-blocking push alert dispatcher via ntfy (`ntfy.sh` or self-hosted) with deduplication for <24h deadlines, <1h contests, and CF solves.

- [`backend/services/quote.py`](file:///home/insan/omnidash/backend/services/quote.py)  
  **Role**: Daily curated quote service. Provides offline curated mathematics & systems quotes with fallback online API fetch.

- [`backend/services/vitals.py`](file:///home/insan/omnidash/backend/services/vitals.py)  
  **Role**: Host hardware telemetry via direct `/proc` filesystem reads (zero external dependencies).  
  **Key Functions**:  
  - `get_system_vitals()`: Returns CPU percent (`/proc/stat`), RAM usage and percent (`/proc/meminfo`), and server uptime (`/proc/uptime`).

- [`backend/services/config.py`](file:///home/insan/omnidash/backend/services/config.py)  
  **Role**: Configuration, courses, and deadlines persistence backed by SQLite single source of truth.  
  **Key Functions**:  
  - `load_config()`, `save_config(...)`: Manages persistent user configuration.  
  - `load_courses()`, `save_courses(...)`: Manages academic courses in SQLite.  
  - `load_deadlines()`, `save_deadlines(...)`, `toggle_deadline(...)`: Manages academic deadlines in SQLite with 120-day retention for completed items.

- [`backend/services/search.py`](file:///home/insan/omnidash/backend/services/search.py)  
  **Role**: Offline SQLite FTS5 search service indexing notes and puzzles.  
  **Key Functions**:  
  - `search_fts(query, limit=50)`: Executes full-text search with highlighted snippets.  
  - `reindex_all()`: Rebuilds search virtual table across vault files and quant puzzles.

---

### Backend Page Views (`backend/views/`)

- [`backend/views/__init__.py`](file:///home/insan/omnidash/backend/views/__init__.py)  
  **Role**: Views module initialization; exports page blueprints.

- [`backend/views/pages.py`](file:///home/insan/omnidash/backend/views/pages.py)  
  **Role**: Main Jinja template controllers.  
  **Routes**:  
  - `GET /`: Renders main dashboard (`index.html`) with timetable, contest calendar, deadlines, and vitals.  
  - `GET /profile`, `GET /analytics`: Renders CP profile analytics (`profile.html`).  
  - `GET /arena`: Renders unified practice arena (`arena.html`).  
  - `GET /vault`, `GET /drive`, `GET /systems`: Renders document vault and personal cloud drive (`vault.html`).  
  - `GET /reference`, `GET /help`: Renders system reference and shortcuts guide (`reference.html`).  
  - `GET /roadmap`, `GET /concepts`: Notion-style markdown viewer for HFT roadmap and OS syllabus.

---

### REST API Layer (`api/v1/`)

- [`api/__init__.py`](file:///home/insan/omnidash/api/__init__.py)  
  **Role**: API root package.

- [`api/v1/__init__.py`](file:///home/insan/omnidash/api/v1/__init__.py)  
  **Role**: API v1 package.

- [`api/v1/api.py`](file:///home/insan/omnidash/api/v1/api.py)  
  **Role**: Central REST API blueprint aggregating all modular domain route blueprints and mounted at both `/api` and `/api/v1`.

- [`api/v1/schemas.py`](file:///home/insan/omnidash/api/v1/schemas.py)  
  **Role**: Request schema validation helpers and sliding-window rate limiting.

- [`api/v1/routes/`](file:///home/insan/omnidash/api/v1/routes/)  
  **Role**: Domain-split modular route controllers:  
  - `vitals.py`: `/api/v1/vitals`, `/api/v1/status`  
  - `profiles.py`: `/api/v1/cf-stats`, `/api/v1/refresh-cf` (async 202 acceptance), `/api/v1/profile`  
  - `contests.py`: `/api/v1/contests`  
  - `ritual.py`: `/api/v1/ritual`  
  - `typing.py`: `/api/v1/typing`, `/api/v1/typing/stats`, `/api/v1/typing/stats/clear`  
  - `puzzles.py`: `/api/v1/puzzles`, `/api/v1/puzzles/daily`, `/api/v1/puzzles/random`, `/api/v1/puzzles/reviews` (ETag conditional caching)  
  - `vault.py`: `/api/v1/vault/tree`, `/api/v1/vault/files`, upload, move, rename, delete, batch-delete, mount check  
  - `deadlines.py`: `/api/v1/deadlines` CRUD and toggle  
  - `timer.py`: `/api/v1/timer/sessions` CRUD and `/api/v1/timer/summary`  
  - `courses.py`: `/api/v1/courses`  
  - `config.py`: `/api/v1/config` (with key whitelisting)  
  - `inbox.py`: `/api/v1/inbox`, `/api/v1/inbox/sync`, `/api/v1/inbox/config`, `/api/v1/inbox/<id>/save`, `/api/v1/inbox/<id>/dismiss`  
  - `capture.py`: `/api/v1/quick-capture`, `/api/v1/quick-notes`  
  - `digest.py`: `/api/v1/digest/preview`, `/api/v1/digest/send`  
  - `calendar.py`: `/api/v1/calendar.ics` (RFC 5545 calendar feed with token protection)  
  - `quote.py`: `/api/v1/quote/today`  
  - `search.py`: `/api/v1/search`, `/api/v1/reindex` (SQLite FTS5 full-text search)  
  - `stream.py`: `/api/v1/stream` (Server-Sent Events live sync)

---

### Frontend Templates & Partials (`frontend/templates/`)

- [`frontend/templates/index.html`](file:///home/insan/omnidash/frontend/templates/index.html)  
  **Role**: Master Workstation Kiosk Dashboard template.  
  **Sections**: Live digital header clock, Hardware telemetry readout, Day-1 Intern War Room counter, Academic Timetable grid, Upcoming Multi-Platform Contests, Academic Deadlines checklist, Daily Ritual streak tray.

- [`frontend/templates/arena.html`](file:///home/insan/omnidash/frontend/templates/arena.html)  
  **Role**: Unified Quant & Systems Arena template.  
  **Tabs**:  
  1. **Focus Timer**: High-precision stopwatch, Pomodoro, and session logs.  
  2. **Zetamac Math**: Mental math arithmetic engine (2-minute sprint, + - × ÷ operations).  
  3. **Code & Theory Typing**: Speed typing trainer across CP algorithms, cognitive models, and complex systems.  
  4. **Quant Puzzles**: 315 curated probability/quant interview questions with KaTeX rendering and solution toggle.  
  **Features**: Audio tick/sound effects, Zen mode full-screen toggle.

- [`frontend/templates/profile.html`](file:///home/insan/omnidash/frontend/templates/profile.html)  
  **Role**: Competitive programming and developer profile view (served at `/profile` and `/analytics`).  
  **Sections**: Codeforces rating chart, rank badge, contest count, problem rating distribution, LeetCode difficulty breakdown (Easy/Medium/Hard), GitHub contribution stats.

- [`frontend/templates/vault.html`](file:///home/insan/omnidash/frontend/templates/vault.html)  
  **Role**: Personal Cloud Storage & Markdown Study Vault (served at `/vault`, `/drive`, `/storage`).  
  **Features**: Directory navigation, file drag-and-drop upload, file rename, delete, batch move, and in-browser preview for Markdown, PDF, text, and C++ source code.

- [`frontend/templates/reference.html`](file:///home/insan/omnidash/frontend/templates/reference.html)  
  **Role**: System cheatsheets, keyboard shortcuts index, C++20 standard library memory layout, and mental math shortcuts (served at `/reference` and `/help`).

- [`frontend/templates/partials/nav.html`](file:///home/insan/omnidash/frontend/templates/partials/nav.html)  
  **Role**: Global top navigation bar included across all pages. Contains page links (`Dashboard`, `Profile`, `Arena`, `Vault`, `Reference`), live server time, and Daily Ritual quick counter badge.

- [`frontend/templates/partials/ritual_tray.html`](file:///home/insan/omnidash/frontend/templates/partials/ritual_tray.html)  
  **Role**: Slide-out Daily Ritual HUD tray. Houses the 4 daily commitments (Math, Probability, CP, Systems Coursework), live streak display, and multi-device sync indicator.

- [`frontend/templates/partials/arena_nav.html`](file:///home/insan/omnidash/frontend/templates/partials/arena_nav.html)  
  **Role**: Arena tab pill navigation bar for switching between Timer, Zetamac, Typing, and Puzzles.

- [`frontend/templates/partials/drive_toolbar.html`](file:///home/insan/omnidash/frontend/templates/partials/drive_toolbar.html)  
  **Role**: Vault file management toolbar (upload, new folder, batch actions, search).

---

### Frontend Modular CSS (`frontend/static/css/`)

- [`frontend/static/css/style.css`](file:///home/insan/omnidash/frontend/static/css/style.css)  
  **Role**: Master stylesheet manifest. Imports all CSS modules in cascading dependency order.

- [`frontend/static/css/modules/tokens.css`](file:///home/insan/omnidash/frontend/static/css/modules/tokens.css)  
  **Role**: Global design tokens: mission-control color palette (`--bg`, `--surface`, `--surface-2`, `--line`, `--line-hi`), typography (`--text`, `--text-dim`, `--text-faint`, `--font-mono`, `--font-sans`), single action accent (`--accent-action`), strict semantic signals (`--ok`, `--amber`, `--red`, `--blue`), and spacing scale.

- [`frontend/static/css/modules/components.css`](file:///home/insan/omnidash/frontend/static/css/modules/components.css)  
  **Role**: Core reusable components: buttons (`btn-primary`, `btn-secondary`), badge indicators, input fields, slide-out modal drawers, and daily ritual tray HUD.

- [`frontend/static/css/modules/dashboard.css`](file:///home/insan/omnidash/frontend/static/css/modules/dashboard.css)  
  **Role**: Main dashboard styling: academic timetable grid, deadline items, contest cards, system vitals bars, and intern target banner.

- [`frontend/static/css/modules/arena.css`](file:///home/insan/omnidash/frontend/static/css/modules/arena.css)  
  **Role**: Arena practice views: Zetamac math problem display and keypad, typing trainer character highlighting (correct/incorrect/cursor), KaTeX puzzle cards, and Zen mode overlay.

- [`frontend/static/css/modules/profile.css`](file:///home/insan/omnidash/frontend/static/css/modules/profile.css)  
  **Role**: Profile page styles: rating badges, platform cards, distribution bars, and sync triggers.

- [`frontend/static/css/modules/vault.css`](file:///home/insan/omnidash/frontend/static/css/modules/vault.css)  
  **Role**: Drive vault explorer: file list, tree browser, drag-and-drop dropzones, file preview drawer, and breadcrumbs.

- [`frontend/static/css/modules/reference.css`](file:///home/insan/omnidash/frontend/static/css/modules/reference.css)  
  **Role**: Cheatsheets, code blocks, keyboard shortcut tables, and reference typography.

- [`frontend/static/css/modules/responsive.css`](file:///home/insan/omnidash/frontend/static/css/modules/responsive.css)  
  **Role**: Responsive media queries for mobile devices, tablets, and desktop kiosk displays.

---

### Frontend Modular JavaScript (`frontend/static/js/`)

- [`frontend/static/js/app.js`](file:///home/insan/omnidash/frontend/static/js/app.js)  
  **Role**: Main application controller. Initializes global hotkeys (`D`, `P`, `A`, `V`, `?`), clock ticking, timetable highlighting for the current active lecture slot, deadline toggling, and SSE live stream listener with 60s poll fallback.

- [`frontend/static/js/global-timer.js`](file:///home/insan/omnidash/frontend/static/js/global-timer.js)  
  **Role**: Global timer state, persistent ritual tray synchronization, and top navigation widget sync.

- [`frontend/static/js/vault.js`](file:///home/insan/omnidash/frontend/static/js/vault.js)  
  **Role**: Personal drive controller. Implements file tree rendering, asynchronous upload with progress bars, file deletion, batch move operations, and document preview rendering with XSS escaping.

- [`frontend/static/js/utils/`](file:///home/insan/omnidash/frontend/static/js/utils/)  
  **Role**: Shared frontend primitives:  
  - `api.js`: Unified Fetch wrapper with JSON parsing, HTTP error standardization, and abort control.  
  - `storage.js`: Robust localStorage wrapper with memory fallback and namespace helpers.  
  - `dom.js`: Lightweight DOM querying (`$`, `$$`), HTML escaping (`escapeHtml`), and class toggling.  
  - `time.js`: Timestamp formatting and countdown calculations.  
  - `bus.js`: Central publish/subscribe EventBus for decoupling UI modules.  
  - `keys.js`: Scoped priority keyboard shortcut registry.  
  - `ticker.js`: Centralized requestAnimationFrame (rAF) ticker replacing drift-prone setIntervals.  
  - `audio.js`: Shared synthesized Web Audio API context for clicks and chimes.

- [`frontend/static/js/modules/arena-nav.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-nav.js)  
  **Role**: Arena tab switcher and URL hash router (`#timer`, `#zetamac`, `#typing`, `#puzzles`).

- [`frontend/static/js/modules/arena-timer.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-timer.js)  
  **Role**: High-precision arena stopwatch and Pomodoro countdown engine. Tracks active session duration and sends completed sessions to `/api/v1/timer/sessions`.

- [`frontend/static/js/modules/arena-zetamac.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-zetamac.js)  
  **Role**: Authentic Zetamac arithmetic trainer. Generates clean division, non-negative subtraction, and configurable multiplication problems with 120-second sprint timer and score recording.

- [`frontend/static/js/modules/arena-typing.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-typing.js)  
  **Role**: Multi-domain speed typing practice engine. Measures WPM, accuracy, character-by-character validation, DOM recycling, and syntax highlighting.

- [`frontend/static/js/modules/arena-puzzles.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-puzzles.js)  
  **Role**: Quant interview puzzles viewer. Implements KaTeX dynamic math rendering, solution reveal transitions, random problem fetching, and mastery tracking.

- [`frontend/static/js/modules/arena-audio.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-audio.js)  
  **Role**: Web Audio API synthesizer for tactile mechanical click and completion chime audio cues without external audio asset downloads.

- [`frontend/static/js/modules/arena-zen.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-zen.js)  
  **Role**: Distraction-free Zen Mode controller. Hides all headers, sidebars, and peripheral widgets when `Z` is pressed.

---

### Vendored Libraries & Assets (`frontend/static/vendor/`)

- [`frontend/static/vendor/katex/`](file:///home/insan/omnidash/frontend/static/vendor/katex/)  
  **Role**: Self-hosted KaTeX engine (`katex.min.js`, `katex.min.css`, `auto-render.min.js`, and 19 WOFF2 fonts) for offline mathematical typesetting.

- [`frontend/static/vendor/marked.min.js`](file:///home/insan/omnidash/frontend/static/vendor/marked.min.js)  
  **Role**: Self-hosted Markdown compiler for rendering `.md` files in the vault.

- [`frontend/static/vendor/highlight.min.js`](file:///home/insan/omnidash/frontend/static/vendor/highlight.min.js) & [`highlight.css`](file:///home/insan/omnidash/frontend/static/vendor/highlight.css)  
  **Role**: Self-hosted syntax highlighter for C++, Python, and Shell code blocks.

- [`frontend/static/logo.svg`](file:///home/insan/omnidash/frontend/static/logo.svg)  
  **Role**: Vector brand identity logo for OmniDash.

---

### Data Store & Caches (`data/`)

- [`data/seed/`](file:///home/insan/omnidash/data/seed/)  
  **Role**: Git-tracked immutable reference datasets:  
  - `quant_puzzles.json`: 315 curated quant finance and probability interview questions with solutions.  
  - `typing/`: Canonical typing snippets (`snippets.json`, `decision_lab.json`, `complexity_explorables.json`).

- [`data/runtime/`](file:///home/insan/omnidash/data/runtime/)  
  **Role**: Git-ignored runtime persistence:  
  - `omnidash.db`: Production SQLite 3 database operating in WAL mode. Single source of truth for mutable data.  
  - `config.json`, `courses.json`, `deadlines.json`, `timer_sessions.json`: SQLite single source of truth mirrors.  
  - `cf_cache.json`, `leetcode_cache.json`, `github_cache.json`, `contests_cache.json`: Offline caches for remote telemetry.

---

### User Vault (`user_vault/`)

- [`user_vault/Class Work/`](file:///home/insan/omnidash/user_vault/Class%20Work/)  
  **Role**: Semester course work directories (`1.1`, `1.2`, `2.1`).

- [`user_vault/HFT_SYSTEMS_PROJECTS_ROADMAP.md`](file:///home/insan/omnidash/user_vault/HFT_SYSTEMS_PROJECTS_ROADMAP.md)  
  **Role**: Low-Latency C++20 Systems Architecture & HFT Project Roadmap.

- [`user_vault/OS_CPP_CORE_CONCEPTS_SYLLABUS.md`](file:///home/insan/omnidash/user_vault/OS_CPP_CORE_CONCEPTS_SYLLABUS.md)  
  **Role**: 60-Day Operating Systems & C++ Core Engineering Curriculum.

- [`user_vault/SYSTEMS_TRACK_OVERVIEW.md`](file:///home/insan/omnidash/user_vault/SYSTEMS_TRACK_OVERVIEW.md)  
  **Role**: Systems engineering track overview and target profile requirements.

---

### Documentation & Scripts (`docs/`, `scripts/`)

- [`docs/UI_SPECIFICATION.md`](file:///home/insan/omnidash/docs/UI_SPECIFICATION.md)  
  **Role**: Exhaustive UI design system, color palette tokens, typography rules, and spacing scale specification.

- [`docs/setup_scripts/setup_kiosk_autostart.sh`](file:///home/insan/omnidash/docs/setup_scripts/setup_kiosk_autostart.sh)  
  **Role**: Shell automation script for configuring fullscreen browser autostart on Linux boot.

- [`docs/setup_scripts/setup_obsidian_livesync.sh`](file:///home/insan/omnidash/docs/setup_scripts/setup_obsidian_livesync.sh)  
  **Role**: Automation script for local Apache CouchDB synchronization with Obsidian mobile.

- [`scripts/archive/ingest_quant_puzzles.py`](file:///home/insan/omnidash/scripts/archive/ingest_quant_puzzles.py)  
  **Role**: Data extraction and sanitization utility for ingesting quant interview problem sets into JSON.

- [`scripts/archive/ingest_pdf.py`](file:///home/insan/omnidash/scripts/archive/ingest_pdf.py)  
  **Role**: PDF text extraction and syllabus ingestion helper.

- [`scripts/launch_kiosk.sh`](file:///home/insan/omnidash/scripts/launch_kiosk.sh)  
  **Role**: Kiosk autostart wrapper script that polls `http://localhost:5000/healthz` until OmniDash is actively serving HTTP 200 before launching the browser in kiosk mode.

---

### Test Suite (`tests/`)

- [`tests/conftest.py`](file:///home/insan/omnidash/tests/conftest.py)  
  **Role**: Pytest session fixture providing complete test isolation using a temporary database and workspace sandbox.

- [`tests/test_routes.py`](file:///home/insan/omnidash/tests/test_routes.py)  
  **Role**: 48 automated tests validating all Flask page views, timetable structure, contest parsers, markdown routes, and navigation redirects.

- [`tests/test_api_and_db.py`](file:///home/insan/omnidash/tests/test_api_and_db.py)  
  **Role**: 28 automated integration tests validating SQLite schema integrity, WAL mode, daily ritual streak calculation, typing API CRUD, 120-day completed event retention, and design token consistency.

- [`tests/test_inbox.py`](file:///home/insan/omnidash/tests/test_inbox.py)  
  **Role**: 16 automated tests validating Gmail IMAP SSL connection, heuristic event candidate parsing, candidate triage, and token lifecycle.

- [`tests/test_digest_and_capture.py`](file:///home/insan/omnidash/tests/test_digest_and_capture.py)  
  **Role**: 16 automated tests validating weekly digest compiler, message formatting, and single-line phone quick-capture parsing (dates, course aliases, and notes).

- [`tests/test_calendar.py`](file:///home/insan/omnidash/tests/test_calendar.py)  
  **Role**: 6 automated tests validating RFC 5545 iCalendar feed structure, line folding, VALARM reminder blocks, and token security.

- [`tests/test_attendance.py`](file:///home/insan/omnidash/tests/test_attendance.py)  
  **Role**: 3 automated tests validating clean deprecation and 404 safety for retired attendance routes.

---

## 3. Core Feature Breakdown

### 1. Workstation Kiosk Dashboard
- **Active Lecture Highlighting**: Automatically detects the current IST time and highlights the ongoing lecture or lab in the weekly timetable.
- **Academic Deadlines & Events Management**: Interactive checklist for assignments, lab submissions, and exams with instant completion toggle, nearest-due sorting, and automatic 120-day retention window for completed events.
- **Live Contest Radar**: Cached aggregator tracking upcoming Codeforces rounds, AtCoder Beginner/Regular Contests, and CodeChef challenges with retry backoff.
- **Hardware Telemetry HUD**: Direct `/proc` kernel metrics monitoring host CPU %, RAM usage, and uptime.
- **Day-1 Intern War Room**: Persistent countdown tracker ticking down toward August 1, 2027 target on-campus drive.

### 2. Daily Ritual HUD & Streak Engine
- **4 Non-Negotiable Core Tasks**:
  1. *Quant / Mental Math Drill*
  2. *Probability & Quant Puzzles*
  3. *Competitive Programming Problem*
  4. *Core Systems & OS Coursework*
- **ACID Persistence**: Single source of truth in SQLite (`ritual_history` table).
- **Intelligent Rollover Streak**: Preserves yesterday's accumulated streak count while today's tasks are in progress, resetting to 0 only if yesterday was missed.
- **Cross-Device Sync**: Live synchronization via Server-Sent Events (`/api/v1/stream`) with 60-second fallback polling.

### 3. Unified Practice Arena
- **Focus Timer**: High-precision stopwatch, Pomodoro sessions, and historical session logging.
- **Authentic Zetamac Arithmetic Trainer**: 120-second high-intensity mental math sprint covering Addition, Subtraction, Multiplication, and Division with clean integer answers.
- **Multi-Domain Typing Trainer**: Real-time WPM and accuracy tracker with DOM recycling covering C++ algorithms, cognitive biases, and complex systems.
- **315 Quant Puzzles**: Curated quant finance interview problems with KaTeX LaTeX formatting, random problem drills, ETag caching, and toggleable detailed solutions.
- **Zen Mode (`Z`)**: Distraction-free fullscreen view removing all peripheral headers and widgets.

### 4. Competitive Programming & Profile Telemetry
- **Live Codeforces Watcher**: 300-second non-blocking background daemon with requests.Session retry backoff.
- **Multi-Platform Analytics**: Unified telemetry view visualizing Codeforces rating progression, LeetCode problem distribution (Easy/Medium/Hard), and GitHub contributions.

### 5. Drive / Vault Explorer
- **Personal Cloud Storage**: In-browser document explorer with hierarchical directory navigation.
- **File Management**: Drag-and-drop multi-file uploads, folder creation, renaming, single deletion, and batch movement.
- **Notion-Style Markdown Reader**: In-browser rendering of course notes, syllabi, and blueprints with KaTeX and syntax highlighting.
- **Code & PDF Previewer**: Direct inspection of C++, Python, and PDF documents with XSS escaping.

### 6. Reference & Cheat Sheets
- Single-page quick reference containing the full keyboard navigation index, C++20 standard library memory layout, and rapid mental math shortcuts.

---

## 4. Database & Persistence Architecture

### SQLite Database (`data/runtime/omnidash.db`)
OmniDash uses SQLite in **Write-Ahead Logging (WAL) mode** as the single source of truth for all mutable application state:

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA foreign_keys = ON;
```

#### Database Schema Overview:
```sql
-- 1. Daily Ritual History & Streak
CREATE TABLE ritual_history (
    date TEXT PRIMARY KEY,           -- YYYY-MM-DD
    math INTEGER DEFAULT 0,         -- 0 or 1
    prob INTEGER DEFAULT 0,         -- 0 or 1
    cp INTEGER DEFAULT 0,           -- 0 or 1
    course INTEGER DEFAULT 0,       -- 0 or 1
    completed INTEGER DEFAULT 0,    -- 1 if all 4 completed
    updated_at TEXT NOT NULL        -- ISO timestamp
);

-- 2. Timer Sessions
CREATE TABLE timer_sessions (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    timestamp INTEGER NOT NULL
);

-- 3. Academic Deadlines
CREATE TABLE deadlines (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    course TEXT,
    due_date TEXT NOT NULL,
    completed INTEGER DEFAULT 0,
    completed_at TEXT               -- Timestamp of completion (retained for 120 days)
);

-- 4. Enrolled Courses
CREATE TABLE courses (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL
);

-- 5. System Configuration
CREATE TABLE system_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

### Migrations and Maintenance
The database schema is versioned via `PRAGMA user_version = 1`. During startup, migrations run idempotently, and checkpointing is performed via `db_checkpoint()` (`PRAGMA wal_checkpoint(TRUNCATE)`).

---

## 5. REST API Endpoint Matrix

All endpoints are accessible via `/api/...` and `/api/v1/...`:

| Endpoint | Method | Payload / Query | Description |
| :--- | :--- | :--- | :--- |
| `/healthz` | `GET` | None | Service liveness and health status |
| `/api/v1/stream` | `GET` | `?once=1` | Server-Sent Events (SSE) live sync stream |
| `/api/v1/ritual` | `GET` | `?date=YYYY-MM-DD` | Returns ritual checklist, count, completion, streak, and history |
| `/api/v1/ritual` | `POST` | `{"date": "...", "math": true, "prob": true, "cp": true, "course": true}` | Upserts ritual checklist status and returns updated streak |
| `/api/v1/vitals` | `GET` | None | Returns CPU %, RAM %, and uptime |
| `/api/v1/status` | `GET` | None | System status, background watcher telemetry, and uptime |
| `/api/v1/cf-stats` | `GET` | None | Codeforces rating, rank, recent submissions, and sync status |
| `/api/v1/refresh-cf` | `POST` | None | Enqueues background refresh of Codeforces stats (HTTP 202) |
| `/api/v1/contests` | `GET` | None | Upcoming contest schedule across CF, AtCoder, and CodeChef |
| `/api/v1/profile` | `GET` | None | Unified profile data (CF, LeetCode, GitHub) |
| `/api/v1/puzzles` | `GET` | None | Full list of quant interview puzzles (supports ETag) |
| `/api/v1/puzzles/daily`| `GET` | None | Deterministic daily quant puzzle |
| `/api/v1/puzzles/random`| `GET` | `?exclude_id=...` | Random quant puzzle for rapid drill |
| `/api/v1/puzzles/reviews` | `GET` / `POST` | `{"reviews": {...}}` | Reads or updates SM-2 spaced repetition review intervals and recall scores |
| `/api/v1/timer/summary` | `GET` | `?range=365d` | Daily focus minutes and session counts for the activity heatmap |
| `/api/v1/timer/sessions` | `GET` | `?limit=1000` | Historical arena timer sessions |
| `/api/v1/timer/sessions` | `POST` | `{"duration_ms": 300000, "label": "Focus"}` | Logs completed timer session |
| `/api/v1/timer/sessions` | `DELETE` | `?id=...` or `{"id": "..."}` | Deletes specific timer session, or clears all with `id=all` |
| `/api/v1/typing` | `GET` | `?category=cpp` | Loads typing snippets for selected domain |
| `/api/v1/typing` | `POST` | `{"category": "...", "title": "...", "code": "...", "password": "..."}` | Appends new typing snippet (Admin password protected) |
| `/api/v1/typing/stats` | `GET` / `POST` | WPM, accuracy payload | Reads or saves typing practice telemetry |
| `/api/v1/vault/tree` | `GET` | None | Returns recursive directory tree of `user_vault/` |
| `/api/v1/vault/files` | `GET` | None | Returns flat list of all vault files |
| `/vault/<path:filename>` | `GET` | None | Serves text, markdown, or binary files from vault |
| `/api/v1/vault/upload` | `POST` | `multipart/form-data` | Uploads files to destination vault directory |
| `/api/v1/vault/mkdir` | `POST` | `{"path": "relative/path"}` | Creates new vault directory |
| `/api/v1/vault/rename` | `POST` | `{"old_path": "...", "new_path": "..."}` | Renames a file or folder in the vault |
| `/api/v1/vault/delete` | `POST` / `DELETE` | `{"path": "relative/path"}` | Deletes a file or directory from the vault |
| `/api/v1/vault/batch-delete` | `POST` | `{"paths": ["..."]}` | Batch deletes multiple vault items |
| `/api/v1/vault/move` | `POST` | `{"source_paths": [...], "target_directory": "..."}` | Moves files into target folder |
| `/api/v1/courses` | `GET` / `POST` | Course code, name, and URL payload | Reads or updates academic course registry |
| `/api/v1/deadlines` | `GET` / `POST` | `{"title": "...", "course": "...", "due_date": "..."}` | Lists or creates academic deadlines |
| `/api/v1/deadlines/<id>/toggle` | `PUT` | None | Toggles deadline completion state |
| `/api/v1/deadlines/<id>` | `DELETE` | None | Deletes academic deadline |
| `/api/v1/config` | `GET` / `POST` | Config JSON payload | Reads or updates user settings |
| `/api/v1/search` | `GET` | `?q=query` | SQLite FTS5 full-text search across vault documents and puzzles |
| `/api/v1/reindex` | `POST` | None | Rebuilds SQLite FTS5 search index |

---

## 6. Security, Networking & Service Management

### Private Network Security
All incoming requests pass through `backend/factory.py`'s `restrict_to_tailscale_and_local()` pre-request hook:
1. **Loopback Access**: Only `127.0.0.0/8` and `::1/128` allowed locally.
2. **Tailscale Mesh**: Only `100.64.0.0/10` (IPv4) and `fd7a:115c:a1e0::/48` (IPv6) allowed remotely.
3. **Public Rejection**: Any request containing the `Tailscale-Funnel-Request` header or coming from outside the mesh is rejected immediately with `403 Forbidden`.

### Production Service Unit (`omnidash.service`)
```ini
[Unit]
Description=OmniDash Kiosk Timetable & Competitive Programming Dashboard
After=network.target network-online.target
Wants=network-online.target

[Service]
Type=simple
User=insan
WorkingDirectory=/home/insan/omnidash
EnvironmentFile=-/home/insan/omnidash/.env
Environment=PYTHONUNBUFFERED=1
Environment=PORT=5000
ExecStart=/home/insan/omnidash/venv/bin/gunicorn -c gunicorn.conf.py wsgi:app
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal

# Security & Sandboxing Hardening
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/home/insan/omnidash/data /home/insan/omnidash/user_vault

[Install]
WantedBy=multi-user.target
```

### Zero-Downtime Reload Command
Whenever backend services or migrations are updated, reload the master process cleanly:
```bash
sudo systemctl reload omnidash
# Or full restart:
sudo systemctl restart omnidash
```

### Running Automated Test Suite
```bash
make check
# Or directly via pytest:
./venv/bin/pytest tests/
```
*Current test count: 70 tests, 100% passing.*
