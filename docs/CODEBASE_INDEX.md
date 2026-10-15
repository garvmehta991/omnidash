# OmniDash: Comprehensive Codebase Index & Architecture Catalog

> **Version**: 2.4.0 (Production Stable)  
> **Last Updated**: 2026-09-28  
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
| **Language** | Python | `>= 3.10` (tested on 3.12) | Core server logic, API, background scrapers |
| **Web Framework** | Flask | `3.0.2` | WSGI application factory, blueprints, routing |
| **WSGI Server** | Gunicorn | `21.2.0` | Production concurrency (`gthread` worker class, 2 workers, 4 threads) |
| **System Diagnostics**| psutil | `5.9.8` | Real-time CPU usage, RAM utilization, and disk metrics |
| **Networking/HTTP** | requests | `2.31.0` | External API fetching (Codeforces, LeetCode, GitHub, contest feeds) |
| **Testing** | pytest | `8.0.0` | 52 passing automated unit and integration tests |

### Persistence & Storage
| Component | Technology | Storage Mechanism | Purpose |
| :--- | :--- | :--- | :--- |
| **Primary Database** | SQLite 3 | WAL Mode (`PRAGMA journal_mode = WAL`) | Zero-corruption ACID transactions, timer sessions, deadlines, ritual history |
| **Dual-Write Backups**| JSON | Atomic file writes (`data/*.json`) | Human-readable fallback, auto-migration into SQLite on startup |
| **User Vault** | Local Filesystem | Hierarchical directory tree (`user_vault/`) | Academic course notes, PDF syllabi, C++ blueprints, and personal drive |

### Frontend & Client Presentation
| Component | Technology | Characteristics | Purpose |
| :--- | :--- | :--- | :--- |
| **Markup Engine** | Jinja2 | Semantic HTML5 | Server-side rendered views, layout inheritance, partials |
| **Styling** | Modular CSS3 | CSS Variables (Tokens), Flexbox, CSS Grid | Deep zinc Linear/Vercel aesthetic, zero framework overhead |
| **Client Scripting** | Vanilla ES6+ JS | Decoupled event-driven modules | Zen mode, arena navigation, Zetamac math, typing engine, timer sync |
| **Math Typesetting** | KaTeX | `0.16.9` (100% self-hosted & vendored) | Fast LaTeX rendering for 315 quant interview problems |
| **Markdown Parser** | Marked.js | `9.1.6` (self-hosted) | Client-side Notion-style document rendering for vault markdown files |
| **Code Highlighting**| Highlight.js | `11.9.0` (self-hosted) | Syntax highlighting in code typing trainer and doc viewer |

### Infrastructure & Networking
| Component | Technology | Configuration | Purpose |
| :--- | :--- | :--- | :--- |
| **Private Mesh** | Tailscale | CGNAT `100.64.0.0/10`, ULA `fd7a:115c:a1e0::/48` | Secure multi-device phone and laptop access without public exposure |
| **Service Supervisor**| Systemd | `omnidash.service` (`Restart=always`) | 24/7 background operation, automatic pre-flight test execution |
| **Kiosk Engine** | Firefox / Chromium | `--kiosk` fullscreen mode | Dedicated hardware display on workstation monitor |

---

## 2. Complete Directory & File Registry

### Root Entrypoints & Configuration

- [`app.py`](file:///home/insan/omnidash/app.py)  
  **Role**: Development application entrypoint.  
  **Usage**: Imports `create_app()` from `backend/factory.py` and runs Flask's built-in development server on `0.0.0.0:5000` with debug mode.

- [`wsgi.py`](file:///home/insan/omnidash/wsgi.py)  
  **Role**: Production WSGI entrypoint for Gunicorn.  
  **Usage**: Instantiates `app = create_app()` for Gunicorn master and worker processes.

- [`gunicorn.conf.py`](file:///home/insan/omnidash/gunicorn.conf.py)  
  **Role**: Production Gunicorn configuration.  
  **Usage**: Configures `bind = "0.0.0.0:5000"`, `workers = 2`, `threads = 4`, `worker_class = "gthread"`, and `preload_app = True` for minimal memory footprint and fast request throughput.

- [`omnidash.service`](file:///home/insan/omnidash/omnidash.service)  
  **Role**: Systemd unit definition for 24/7 background operation.  
  **Usage**: Runs `ExecStartPre` to execute automated test validation before launching Gunicorn. Configured with automatic 5-second restart policies.

- [`requirements.txt`](file:///home/insan/omnidash/requirements.txt)  
  **Role**: Version-pinned Python production dependencies.  
  **Usage**: Pinned with `==` to guarantee reproducible builds across environments.

- [`pytest.ini`](file:///home/insan/omnidash/pytest.ini)  
  **Role**: Pytest configuration file.  
  **Usage**: Configures test discovery in `tests/`, adds test paths, and suppresses unnecessary warnings.

- [`.gitignore`](file:///home/insan/omnidash/.gitignore)  
  **Role**: Git exclusion manifest.  
  **Usage**: Excludes virtual environments (`venv/`), cache files (`.pyc`, `__pycache__`), temporary database lock files (`*.db-shm`, `*.db-wal`), and private user drive uploads.

- [`.env.example`](file:///home/insan/omnidash/.env.example)  
  **Role**: Environment variable reference template.  
  **Usage**: Documents optional environment overrides (`PORT`, `OMNIDASH_ADMIN_PASSWORD`).

- [`README.md`](file:///home/insan/omnidash/README.md)  
  **Role**: Master project README and developer portal.

---

### Backend Core (`backend/core/`)

- [`backend/core/__init__.py`](file:///home/insan/omnidash/backend/core/__init__.py)  
  **Role**: Core module initialization; exports settings and paths.

- [`backend/core/config.py`](file:///home/insan/omnidash/backend/core/config.py)  
  **Role**: Single Source of Truth for system configuration.  
  **Key Exports**:  
  - `settings`: Central singleton containing `PROJECT_ROOT`, `DATA_DIR`, `USER_VAULT_DIR`, `DB_FILE`, `ALLOWED_NETWORKS`, and `FEATURES`.  
  - `ALLOWED_NETWORKS`: Enforces IP restrictions allowing only localhost and Tailscale mesh subnets.  
  - `IST`: Timezone object for Indian Standard Time (`UTC+05:30`).

---

### Backend Models (`backend/models/`)

- [`backend/models/__init__.py`](file:///home/insan/omnidash/backend/models/__init__.py)  
  **Role**: Models module initialization; re-exports timetable structures.

- [`backend/models/timetable.py`](file:///home/insan/omnidash/backend/models/timetable.py)  
  **Role**: Academic timetable schedule definition and slot parser.  
  **Key Exports**:  
  - `DAYS`: Mon–Fri array.  
  - `TIME_SLOTS`: Precise slot definitions matching IIT Roorkee lecture/lab timings (08:00 to 18:00).  
  - `RAW_TIMETABLE`: Raw schedule matrix mapping slots to course codes, lecture halls, and practical tags.  
  - `get_full_timetable()`: Builds normalized grid data for Jinja template rendering.

---

### Backend Services (`backend/services/`)

- [`backend/services/__init__.py`](file:///home/insan/omnidash/backend/services/__init__.py)  
  **Role**: Unified services public interface. Exposes clean service functions to views and APIs.

- [`backend/services/db.py`](file:///home/insan/omnidash/backend/services/db.py)  
  **Role**: Core SQLite database service with Write-Ahead Logging (WAL).  
  **Key Functions**:  
  - `get_db_connection()`: Provides thread-safe connection with `PRAGMA journal_mode = WAL`.  
  - `init_db()`: Initializes tables (`timer_sessions`, `deadlines`, `courses`, `system_config`, `ritual_history`) and runs automatic migration from legacy JSON.  
  - `db_get_ritual_status(target_date)`: Fetches ritual check-off state, task count, completion flag, and streak.  
  - `db_save_ritual_status(...)`: Upserts daily ritual progress and dual-writes to `data/ritual_history.json`.  
  - `db_calculate_ritual_streak(as_of_date)`: Computes unbroken consecutive ritual streak with same-day rollover preservation.  
  - `db_load_timer_sessions(...)`, `db_save_timer_session(...)`: Timer session queries and persistence.

- [`backend/services/codeforces.py`](file:///home/insan/omnidash/backend/services/codeforces.py)  
  **Role**: Competitive programming telemetry, caching, and background sync.  
  **Key Functions**:  
  - `fetch_cf_user_stats(handle, force_profile_scrape)`: Queries Codeforces official API for rating, rank, max rating, and recent verdicts, synchronizing official all-time solved count.  
  - `scrape_cf_profile_stats(handle)`: Headless Marionette scraper extracting canonical lifetime solved stats (`all_time`, `last_year`, `last_month`, `max_streak`) directly from the profile page, eliminating discrepancies caused by standard API omitting gym/team/unrated solves.  
  - `fetch_leetcode_stats(handle)`: Queries LeetCode GraphQL endpoint for solved problem breakdown.  
  - `fetch_github_stats(handle)`: Queries GitHub REST API for public repository and commit statistics.  
  - `start_cf_watcher(...)`: 45-second background daemon polling live Codeforces activity.

- [`backend/services/contests.py`](file:///home/insan/omnidash/backend/services/contests.py)  
  **Role**: Multi-platform contest aggregator.  
  **Key Functions**:  
  - `refresh_contests()`: Aggregates upcoming contests across Codeforces, AtCoder, and CodeChef with cached fallback.  
  - `start_contest_watcher(...)`: Background daemon refreshing contest calendar every 30 minutes.

- [`backend/services/puzzles.py`](file:///home/insan/omnidash/backend/services/puzzles.py)  
  **Role**: 315 Quant and probability interview puzzle provider.  
  **Key Functions**:  
  - `load_quant_puzzles()`: Reads sanitized puzzle database from `data/quant_puzzles.json`.  
  - `get_daily_puzzle()`: Computes deterministic daily puzzle based on epoch date hash.  
  - `get_random_puzzle(exclude_id)`: Selects randomized problem for rapid quant drill practice.  
  - `toggle_puzzle_mastery(puzzle_id)`: Tracks user mastery state.

- [`backend/services/timer.py`](file:///home/insan/omnidash/backend/services/timer.py)  
  **Role**: Arena stopwatch and Pomodoro session manager.  
  **Key Functions**:  
  - `add_timer_session(...)`, `delete_timer_session(...)`, `clear_all_timer_sessions()`: CRUD helpers backed by SQLite + JSON dual-write.

- [`backend/services/typing.py`](file:///home/insan/omnidash/backend/services/typing.py)  
  **Role**: Typing practice snippet loader and typing telemetry tracker.  
  **Key Functions**:  
  - `load_typing_snippets(category)`: Loads C++ algorithms (`snippets.json`), cognitive biases (`decision_lab.json`), and complex systems (`complexity_explorables.json`).  
  - `add_typing_snippet(...)`: Admin password-protected endpoint for appending custom code snippets.  
  - `load_typing_stats()`, `save_typing_stats(...)`: Persists WPM and accuracy metrics.

- [`backend/services/vault.py`](file:///home/insan/omnidash/backend/services/vault.py)  
  **Role**: Personal cloud storage and file vault manager.  
  **Key Functions**:  
  - `build_vault_tree()`: Generates recursive directory tree with file sizes, modified timestamps, and file types.  
  - `save_vault_upload(...)`: Handles secure multi-file and directory uploads.  
  - `rename_vault_item(...)`, `delete_vault_item(...)`, `batch_delete_vault_items(...)`, `move_vault_items(...)`: File operations.

- [`backend/services/vitals.py`](file:///home/insan/omnidash/backend/services/vitals.py)  
  **Role**: Host hardware telemetry via `psutil`.  
  **Key Functions**:  
  - `get_system_vitals()`: Returns CPU percent, RAM percent and usage (GB), and root disk percent.

- [`backend/services/config.py`](file:///home/insan/omnidash/backend/services/config.py)  
  **Role**: Configuration, courses, and deadlines persistence.  
  **Key Functions**:  
  - `load_config()`, `save_config(...)`: Manages `data/config.json`.  
  - `load_courses()`, `save_courses(...)`: Manages `data/courses.json`.  
  - `load_deadlines()`, `save_deadlines(...)`, `toggle_deadline(...)`: Manages `data/deadlines.json`.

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
  **Role**: Central REST API blueprint mounted at both `/api` and `/api/v1`.  
  **Contains**: All JSON endpoints for vitals, config, profile sync, contests, quant puzzles, timer sessions, typing snippets, vault file management, courses, deadlines, and daily rituals.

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
  **Role**: Main application controller. Initializes global hotkeys (`D`, `P`, `A`, `V`, `?`), clock ticking, timetable highlighting for the current active lecture slot, and deadline toggling.

- [`frontend/static/js/global-timer.js`](file:///home/insan/omnidash/frontend/static/js/global-timer.js)  
  **Role**: Global timer state, persistent ritual tray synchronization, and multi-device polling engine (`visibilitychange` and `focus` event hooks).

- [`frontend/static/js/vault.js`](file:///home/insan/omnidash/frontend/static/js/vault.js)  
  **Role**: Personal drive controller. Implements file tree rendering, asynchronous upload with progress bars, file deletion, batch move operations, and document preview rendering.

- [`frontend/static/js/modules/arena-nav.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-nav.js)  
  **Role**: Arena tab switcher and URL hash router (`#timer`, `#zetamac`, `#typing`, `#puzzles`).

- [`frontend/static/js/modules/arena-timer.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-timer.js)  
  **Role**: High-precision arena stopwatch and Pomodoro countdown engine. Tracks active session duration and sends completed sessions to `/api/v1/timer/sessions`.

- [`frontend/static/js/modules/arena-zetamac.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-zetamac.js)  
  **Role**: Authentic Zetamac arithmetic trainer. Generates clean division, non-negative subtraction, and configurable multiplication problems with 120-second sprint timer and score recording.

- [`frontend/static/js/modules/arena-typing.js`](file:///home/insan/omnidash/frontend/static/js/modules/arena-typing.js)  
  **Role**: Multi-domain speed typing practice engine. Measures WPM, accuracy, character-by-character validation, and syntax highlighting.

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

- [`data/omnidash.db`](file:///home/insan/omnidash/data/omnidash.db)  
  **Role**: Production SQLite 3 database operating in WAL mode. Contains `timer_sessions`, `deadlines`, `courses`, `system_config`, and `ritual_history`.

- [`data/ritual_history.json`](file:///home/insan/omnidash/data/ritual_history.json)  
  **Role**: Dual-write backup for daily ritual checklist completion history and streak verification.

- [`data/config.json`](file:///home/insan/omnidash/data/config.json)  
  **Role**: User profile settings, target handles, and intern season parameters.

- [`data/courses.json`](file:///home/insan/omnidash/data/courses.json)  
  **Role**: Course metadata and online resource links.

- [`data/deadlines.json`](file:///home/insan/omnidash/data/deadlines.json)  
  **Role**: Academic deadlines and project milestones.

- [`data/quant_puzzles.json`](file:///home/insan/omnidash/data/quant_puzzles.json)  
  **Role**: 315 sanitized quant and probability problems with KaTeX math annotations.

- [`data/typing/snippets.json`](file:///home/insan/omnidash/data/typing/snippets.json)  
  **Role**: C++ algorithms from CP-Algorithms (graphs, DP, number theory, strings).

- [`data/typing/decision_lab.json`](file:///home/insan/omnidash/data/typing/decision_lab.json)  
  **Role**: 116 cognitive biases and behavioral economics models from The Decision Lab.

- [`data/typing/complexity_explorables.json`](file:///home/insan/omnidash/data/typing/complexity_explorables.json)  
  **Role**: 43 complex systems models and dynamical theory principles.

- [`data/cf_cache.json`](file:///home/insan/omnidash/data/cf_cache.json), [`leetcode_cache.json`](file:///home/insan/omnidash/data/leetcode_cache.json), [`github_cache.json`](file:///home/insan/omnidash/data/github_cache.json), [`contests_cache.json`](file:///home/insan/omnidash/data/contests_cache.json)  
  **Role**: Offline caches for remote telemetry so the dashboard remains 100% operational during network outages.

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

- [`scripts/ingest_quant_puzzles.py`](file:///home/insan/omnidash/scripts/ingest_quant_puzzles.py)  
  **Role**: Data extraction and sanitization utility for ingesting quant interview problem sets into JSON.

- [`scripts/ingest_pdf.py`](file:///home/insan/omnidash/scripts/ingest_pdf.py)  
  **Role**: PDF text extraction and syllabus ingestion helper.

- [`scripts/launch_kiosk.sh`](file:///home/insan/omnidash/scripts/launch_kiosk.sh)  
  **Role**: Kiosk autostart wrapper script that polls `localhost:5000` until OmniDash is actively serving HTTP 200 before launching Firefox, eliminating reboot race conditions and "Unable to connect" screens.

---

### Test Suite (`tests/`)

- [`tests/test_routes.py`](file:///home/insan/omnidash/tests/test_routes.py)  
  **Role**: 41 automated tests validating all Flask page views, timetable structure, contest parsers, markdown routes, and navigation redirects.

- [`tests/test_api_and_db.py`](file:///home/insan/omnidash/tests/test_api_and_db.py)  
  **Role**: 12 automated integration tests validating SQLite schema integrity, WAL mode, daily ritual streak preservation, typing API CRUD, 120-day completed event retention, and design token consistency.

---

## 3. Core Feature Breakdown

### 1. Workstation Kiosk Dashboard
- **Active Lecture Highlighting**: Automatically detects the current IST time and highlights the ongoing lecture or lab in the weekly timetable.
- **Academic Deadlines & Events Management**: Interactive checklist for assignments, lab submissions, and exams with instant completion toggle, nearest-due sorting, and automatic 120-day retention window for completed events (retained in the collapsible drawer for 120 days before expiration).
- **Live Contest Radar**: Real-time aggregator tracking upcoming Codeforces rounds, AtCoder Beginner/Regular Contests, and CodeChef challenges with countdown timers.
- **Hardware Telemetry HUD**: Real-time bare-metal metrics monitoring host CPU %, RAM usage, and root disk capacity.
- **Day-1 Intern War Room**: Persistent countdown tracker ticking down toward August 1, 2027 target on-campus drive.

### 2. Daily Ritual HUD & Streak Engine
- **4 Non-Negotiable Core Tasks**:
  1. *Quant / Mental Math Drill*
  2. *Probability & Quant Puzzles*
  3. *Competitive Programming Problem*
  4. *Core Systems & OS Coursework*
- **ACID Persistence**: State is stored in SQLite (`ritual_history` table) and dual-written to `data/ritual_history.json`.
- **Intelligent Rollover Streak**: Preserves yesterday's accumulated streak count while today's tasks are in progress, resetting to 0 only if yesterday was missed.
- **Cross-Device Sync**: Synchronizes in real time across mobile (Tailscale) and desktop kiosk upon window focus or tab visibility changes.

### 3. Unified Practice Arena
- **Focus Timer**: High-precision stopwatch, Pomodoro sessions, and historical session logging.
- **Authentic Zetamac Arithmetic Trainer**: 120-second high-intensity mental math sprint covering Addition, Subtraction, Multiplication, and Division with clean integer answers.
- **Multi-Domain Typing Trainer**: Real-time WPM and accuracy tracker covering:
  - Canonical C++ algorithms from CP-Algorithms
  - Behavioral economics and cognitive biases from The Decision Lab
  - Complex systems theory from Complexity Explorables
- **315 Quant Puzzles**: Curated quant finance interview problems with KaTeX LaTeX formatting, random problem drills, and toggleable detailed solutions.
- **Zen Mode (`Z`)**: Distraction-free fullscreen view removing all peripheral headers and widgets.

### 4. Competitive Programming & Profile Telemetry
- **Live Codeforces Watcher**: Real-time background daemon checking for live contest and practice submissions every 45 seconds.
- **Multi-Platform Analytics**: Unified telemetry view visualizing Codeforces rating progression, LeetCode problem distribution (Easy/Medium/Hard), and GitHub contributions.

### 5. Drive / Vault Explorer
- **Personal Cloud Storage**: In-browser document explorer with hierarchical directory navigation.
- **File Management**: Drag-and-drop multi-file uploads, folder creation, renaming, single deletion, and batch movement.
- **Notion-Style Markdown Reader**: In-browser rendering of course notes, syllabi, and blueprints with KaTeX and syntax highlighting.
- **Code & PDF Previewer**: Direct inspection of C++, Python, and PDF documents.

### 6. Reference & Cheat Sheets
- Single-page quick reference containing the full keyboard navigation index, C++20 standard library memory layout, and rapid mental math shortcuts.

---

## 4. Database & Persistence Architecture

### SQLite Database (`data/omnidash.db`)
OmniDash uses SQLite in **Write-Ahead Logging (WAL) mode** to prevent database locks and provide non-blocking concurrent reads and writes:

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

### Dual-Write Pattern
Whenever an update occurs on `deadlines`, `courses`, `timer_sessions`, or `ritual_history`, OmniDash commits the transaction to SQLite WAL first, and then writes a pretty-printed JSON copy in `data/`. On application startup, if any SQLite table is empty, `_migrate_from_json_if_needed()` automatically seeds the database from the JSON files.

---

## 5. REST API Endpoint Matrix

All endpoints are accessible via `/api/...` and `/api/v1/...`:

| Endpoint | Method | Payload / Query | Description |
| :--- | :--- | :--- | :--- |
| `/api/v1/ritual` | `GET` | `?date=YYYY-MM-DD` | Returns ritual checklist, count, completion, streak, and history |
| `/api/v1/ritual` | `POST` | `{"date": "...", "math": true, "prob": true, "cp": true, "course": true}` | Upserts ritual checklist status and returns updated streak |
| `/api/v1/vitals` | `GET` | None | Returns CPU %, RAM %, and disk usage |
| `/api/v1/status` | `GET` | None | System status, background watcher telemetry, and uptime |
| `/api/v1/cf-stats` | `GET` | None | Codeforces rating, rank, recent submissions, and sync status |
| `/api/v1/contests` | `GET` | None | Upcoming contest schedule across CF, AtCoder, and CodeChef |
| `/api/v1/profile` | `GET` | None | Unified profile data (CF, LeetCode, GitHub) |
| `/api/v1/profile/sync` | `POST` | None | Forces background refresh of external platform stats |
| `/api/v1/puzzles` | `GET` | None | Full list of quant interview puzzles |
| `/api/v1/puzzles/daily`| `GET` | None | Deterministic daily quant puzzle |
| `/api/v1/puzzles/random`| `GET` | `?exclude_id=...` | Random quant puzzle for rapid drill |
| `/api/v1/puzzles/<id>/mastery` | `POST` | None | Toggles mastered status for a puzzle |
| `/api/v1/timer/sessions` | `GET` | `?limit=1000` | Historical arena timer sessions |
| `/api/v1/timer/sessions` | `POST` | `{"duration_ms": 300000, "label": "Focus"}` | Logs completed timer session |
| `/api/v1/timer/sessions/<id>` | `DELETE` | None | Deletes specific timer session |
| `/api/v1/timer/sessions/clear` | `DELETE` | None | Clears all timer sessions |
| `/api/v1/typing` | `GET` | `?category=cpp` | Loads typing snippets for selected domain |
| `/api/v1/typing` | `POST` | `{"category": "...", "title": "...", "code": "...", "password": "..."}` | Appends new typing snippet (Admin password protected) |
| `/api/v1/typing/stats` | `GET` / `POST` | WPM, accuracy payload | Reads or saves typing practice telemetry |
| `/api/v1/vault/list` | `GET` | None | Returns recursive directory tree of `user_vault/` |
| `/api/v1/vault/upload` | `POST` | `multipart/form-data` | Uploads files to destination vault directory |
| `/api/v1/vault/mkdir` | `POST` | `{"path": "relative/path"}` | Creates new vault directory |
| `/api/v1/vault/rename` | `POST` | `{"old_path": "...", "new_path": "..."}` | Renames a file or folder in the vault |
| `/api/v1/vault/delete` | `POST` | `{"path": "relative/path"}` | Deletes a file or directory from the vault |
| `/api/v1/vault/batch-delete` | `POST` | `{"paths": ["..."]}` | Batch deletes multiple vault items |
| `/api/v1/vault/move` | `POST` | `{"source_paths": [...], "target_directory": "..."}` | Moves files into target folder |
| `/api/v1/vault/preview` | `GET` | `?path=relative/path` | Returns text or markdown content for in-browser viewer |
| `/api/v1/courses` | `GET` / `POST` | Course code, name, and URL payload | Reads or updates academic course registry |
| `/api/v1/deadlines` | `GET` / `POST` | `{"title": "...", "course": "...", "due_date": "..."}` | Lists or creates academic deadlines |
| `/api/v1/deadlines/<id>/toggle` | `POST` | None | Toggles deadline completion state |
| `/api/v1/deadlines/<id>` | `DELETE` | None | Deletes academic deadline |
| `/api/v1/config` | `GET` / `POST` | Config JSON payload | Reads or updates user settings |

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
ExecStartPre=/home/insan/omnidash/venv/bin/python -m unittest discover -s tests
ExecStart=/home/insan/omnidash/venv/bin/gunicorn -c gunicorn.conf.py --preload --max-requests 1000 wsgi:app
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1
Environment=PORT=5000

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
./venv/bin/pytest tests/
# Or via unittest:
./venv/bin/python -m unittest discover -s tests
```
*Current test count: 52 tests, 100% passing.*
