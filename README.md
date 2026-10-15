# OmniDash: IIT Roorkee Day-1 Systems & Quantitative Engineering Dashboard

> *Last verified: 2026-10-15*

<div align="center">

**High-Performance Workstation Kiosk & Mission Control**  
*Built for CSE Undergrad, IIT Roorkee • Target: Day-1 On-Campus Intern Drive (August 1, 2027)*  
*Target Firms: Quadeye, Tower Research, Graviton, Rubrik, NK Securities*

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1.3-black.svg)](https://flask.palletsprojects.com/)
[![Tests](https://img.shields.io/badge/Tests-70%2F70%20Passing-emerald.svg)]()
[![Architecture](https://img.shields.io/badge/Architecture-Frontend%20%7C%20Backend%20%7C%20API-orange.svg)]()
[![PWA](https://img.shields.io/badge/PWA-Offline%20Shell-purple.svg)]()
[![License](https://img.shields.io/badge/License-MIT-purple.svg)]()

</div>

---

## ⚡ Overview

**OmniDash** is an ultra-low-latency, zero-clutter mission control dashboard designed for local workstation kiosk deployment and secure multi-device access over private Tailscale networks. It unifies:

- 📅 **Academic Timetable & Events / Deadlines**: IIT Roorkee semester lecture schedule with active lecture highlighting, interactive assignment checklists, and 120-day retention window for completed events.
- 🔥 **Daily Ritual HUD & Streak Engine**: 4 core daily commitments backed by SQLite WAL persistence, live SSE stream synchronization, and multi-device real-time sync.
- ⚡ **Quant & Systems Arena**: Authentic Zetamac mental math trainer, multi-domain speed typing practice (200+ snippets across CP algorithms, cognitive models, and complex systems), 315 curated probability/quant interview puzzles with KaTeX math rendering, and a focus session stopwatch.
- 🥊 **Interview Gauntlet**: Multi-stage timed pre-rehearsal combining 60s Zetamac, random quant puzzle, and 60s typing sprint into one unified composite score.
- 🧠 **Spaced-Repetition Review Queue**: SM-2 review queue prioritizing due probability puzzles with Easy/Good/Hard rating controls.
- 🔍 **Full-Text Vault Search**: Offline SQLite FTS5 search indexing study notes and puzzles with highlighted snippet extraction and instant `Ctrl+K` command palette integration.
- 📊 **Competitive Programming Telemetry**: 300-second live Codeforces background submission watcher with retry backoff, rating progress tracking, LeetCode problem breakdown, and GitHub activity graphing.
- 📱 **Push Notifications via ntfy**: Non-blocking best-effort push alerts for deadlines due <24h, contests starting in <1h, and accepted Codeforces solves.
- 📱 **Progressive Web App (PWA)**: Standalone kiosk installation with local Service Worker app shell caching and 100% self-hosted typography fonts (zero Google Fonts or remote CDN calls).
- 📁 **Personal Drive & Vault**: Secure hierarchical document storage, drag-and-drop file uploader, batch management, and in-browser Notion-style Markdown and C++ code viewer.
- ⌨️ **Kiosk Ergonomics**: Zero-latency single-key global navigation (`D`, `P`, `A`, `V`, `?`, `Z`), `Ctrl+K` command palette, self-hosted fonts and assets for 100% offline resiliency.

> 📖 **Deep Technical Index**: For a complete file-by-file function and class registry, refer to [`docs/CODEBASE_INDEX.md`](docs/CODEBASE_INDEX.md).  
> 🎨 **Design System & CSS Tokens**: For the complete color palette, typography, and UI rules, refer to [`docs/UI_SPECIFICATION.md`](docs/UI_SPECIFICATION.md).

---

## 🛠️ Complete Tech Stack

| Layer | Technologies | Role & Implementation |
| :--- | :--- | :--- |
| **Backend Runtime** | Python 3.12+, Flask 3.1.3 | WSGI application factory, blueprint modularization, background daemons |
| **Production Server** | Gunicorn 26.2.0 | Multi-threaded concurrency (`gthread` worker class, 1 worker, 6 threads, preloaded) |
| **System Diagnostics** | Direct Linux `/proc` | Zero-dependency kernel telemetry: CPU load (`/proc/stat`), RAM utilization (`/proc/meminfo`), uptime (`/proc/uptime`) |
| **Database & Storage** | SQLite 3 (`WAL` mode + FTS5) | Thread-safe, zero-corruption ACID persistence in `data/runtime/omnidash.db` with user_version migrations and FTS5 full-text indexing |
| **Networking & HTTP** | requests 2.34.2 | External scrapers and APIs (Codeforces official API, LeetCode, GitHub API, AtCoder/CodeChef feeds) with exponential backoff sessions |
| **Push Notifications** | ntfy (Self-hosted or ntfy.sh) | Non-blocking daemon dispatcher for <24h deadlines, upcoming contests, and CF solves |
| **Test Automation** | pytest 8.3+, unittest | 70 automated unit and integration tests covering routes, APIs, database, and design tokens |
| **Client Presentation** | Semantic HTML5, Jinja2, PWA | Server-side rendered views, Service Worker shell, standalone manifest |
| **Typography & Assets**| 100% Self-Hosted WOFF2 | Zero external CDN or Google Fonts calls; local JetBrains Mono, Share Tech Mono, and VT323 |
| **Modular CSS** | Vanilla CSS3 (Tokens & BEM) | Mission-control terminal kiosk instrument panel (warm near-black `#0a0c0a` canvas, JetBrains Mono tabular readouts, strict semantic signal colors, single interaction accent `#2ea043`, sharp 3px corners, zero drop shadows) |
| **Client Logic** | Vanilla ES6+ JavaScript | Decoupled controllers: timer sync, Zetamac engine, typing validator, puzzle viewer, vault explorer, command palette |
| **Math Typesetting** | KaTeX 0.16.9 (Vendored) | 100% offline self-hosted LaTeX math engine with 19 WOFF2 fonts for quant puzzles |
| **Document Rendering** | Marked.js 9.1.6, Highlight.js 11.9 | In-browser Markdown compilation and C++/Python syntax highlighting |
| **Network Security** | Tailscale Private Mesh | Pre-request IP filtering restricting access exclusively to `127.0.0.1` and CGNAT `100.64.0.0/10` |
| **Service Supervisor** | Linux Systemd | `omnidash.service` with sandboxed systemd security directives and automatic restart |

---

## 📂 Production Directory & File Structure

```text
omnidash/
├── api/                               # REST API Layer
│   ├── __init__.py                    # API package initialization
│   └── v1/
│       ├── __init__.py                # API v1 package initialization
│       ├── api.py                     # Aggregated blueprint (/api and /api/v1)
│       ├── schemas.py                 # Request validation and sliding-window rate limiter
│       └── routes/                    # Domain-split route handlers
│           ├── vitals.py              # System vitals endpoint
│           ├── profiles.py            # Codeforces stats, LeetCode, GitHub, and async refresh
│           ├── contests.py            # Aggregated contest feed
│           ├── ritual.py              # Daily ritual checkmarks and streak
│           ├── typing.py              # Typing snippets and user stats
│           ├── puzzles.py             # Quant puzzles API with ETag support
│           ├── vault.py               # Drive/Vault filesystem explorer and uploader
│           ├── deadlines.py           # Academic deadlines CRUD
│           ├── timer.py               # Focus timer sessions CRUD and summary heatmap
│           ├── courses.py             # Academic course registry
│           ├── config.py              # Configuration settings
│           ├── search.py              # SQLite FTS5 full-text search and reindexing
│           └── stream.py              # SSE live synchronization stream
│
├── backend/                           # Core Application Logic & Services
│   ├── __init__.py
│   ├── factory.py                     # Canonical Flask Application Factory (create_app, Gzip, Tailscale filter, /healthz)
│   ├── core/                          # Central Infrastructure
│   │   ├── __init__.py
│   │   ├── config.py                  # Single source of truth: Settings, paths, Tailscale networks
│   │   ├── io.py                      # Robust atomic file writes with fsync and safe JSON loading
│   │   ├── timeutil.py                # Standardized IST timezone operations and formatting
│   │   └── cache.py                   # Thread-safe TTL cache
│   ├── models/                        # Domain Models
│   │   ├── __init__.py
│   │   └── timetable.py               # Academic schedule matrix, lecture slots (08:00–18:00), grid builder
│   ├── services/                      # Business Logic & External Integrations
│   │   ├── __init__.py                # Public service re-exports
│   │   ├── db.py                      # SQLite WAL database service & single source of truth for mutable data
│   │   ├── watchers.py                # Background daemon supervisor (CF submission watcher and contest sync)
│   │   ├── codeforces.py              # CF submission watcher (300s daemon), LeetCode & GitHub stats sync
│   │   ├── contests.py                # Multi-platform contest aggregator (CF, AtCoder, CodeChef)
│   │   ├── puzzles.py                 # 315 Quant/Probability interview puzzle loader & daily selector
│   │   ├── timer.py                   # Focus timer session persistence & CRUD
│   │   ├── typing.py                  # Multi-domain typing practice snippet loader & admin append API
│   │   ├── vault.py                   # Drive filesystem manager: directory tree, upload, rename, move, delete
│   │   ├── vitals.py                  # Host hardware telemetry (CPU %, RAM %, uptime) via /proc direct read
│   │   └── config.py                  # System config, course links, and deadlines management
│   └── views/                         # Jinja Page Controllers
│       ├── __init__.py
│       └── pages.py                   # Main route handlers: /, /profile, /arena, /vault, /reference, /roadmap
│
├── frontend/                          # Client-Side Assets & Templates
│   ├── static/                        # Static Assets (CSS, JS, Fonts, Vendor)
│   │   ├── css/
│   │   │   ├── style.css              # Master stylesheet entrypoint
│   │   │   └── modules/               # Modular CSS (tokens, components, dashboard, arena, profile, vault, reference, responsive)
│   │   ├── js/
│   │   │   ├── app.js                 # Global keybindings, active timetable slot highlighter, SSE listener
│   │   │   ├── global-timer.js        # Global timer state & top navbar widget sync
│   │   │   ├── vault.js               # Personal drive manager, file uploader, batch operations, previews
│   │   │   ├── utils/                 # Modular frontend primitives
│   │   │   │   ├── api.js             # Unified Fetch wrapper with CSRF/error handling
│   │   │   │   ├── storage.js         # Safe LocalStorage wrapper with JSON fallback
│   │   │   │   ├── dom.js             # Lightweight query, escape, and class helpers
│   │   │   │   ├── time.js            # Client-side time formatting and countdown utilities
│   │   │   │   ├── bus.js             # Tiny EventBus for pub/sub decoupling
│   │   │   │   ├── keys.js            # Scoped keydown registry with priority
│   │   │   │   ├── ticker.js          # Centralized rAF ticker replacing independent intervals
│   │   │   │   └── audio.js           # Shared synthesized audio context
│   │   │   └── modules/               # Arena modules (arena-nav, arena-timer, arena-zetamac, arena-typing, arena-puzzles, arena-zen)
│   │   ├── vendor/                    # Self-hosted offline libraries (KaTeX, Marked.js, Highlight.js)
│   │   ├── logo.svg                   # OmniDash vector brand identity
│   │   └── favicon.ico
│   └── templates/                     # Jinja2 HTML Templates
│       ├── index.html                 # Kiosk Dashboard (Timetable, Deadlines, Contests, Vitals, Intern War Room)
│       ├── arena.html                 # Unified Arena (Timer, Zetamac Math, Typing, Quant Puzzles)
│       ├── profile.html               # Developer & CP Telemetry Analytics
│       ├── vault.html                 # Personal Drive & Markdown Study Vault
│       ├── reference.html             # System Reference, Shortcuts & Cheatsheets (alias: /help)
│       └── partials/                  # Reusable components (nav, ritual_tray, arena_nav, drive_toolbar)
│
├── data/                              # Persistent Databases & Structured Datasets
│   ├── seed/                          # Immutable seed data tracked in git
│   │   ├── quant_puzzles.json         # 315 curated quant finance & probability interview questions
│   │   └── typing/                    # Canonical typing snippets
│   └── runtime/                       # Mutable runtime data (gitignored)
│       ├── omnidash.db                # Core SQLite database (WAL mode)
│       ├── config.json                # User profile handles, target role, and configuration
│       ├── courses.json               # Enrolled academic courses and portal links
│       ├── deadlines.json             # Academic deadlines and project milestones
│       ├── timer_sessions.json        # Arena focus timer session logs
│       ├── cf_cache.json              # Codeforces profile & submission cache
│       ├── leetcode_cache.json        # LeetCode statistics cache
│       ├── github_cache.json          # GitHub contribution stats cache
│       └── contests_cache.json        # Multi-platform contest calendar cache
│
├── docs/                              # Architecture Documentation & Setup Automation
│   ├── CODEBASE_INDEX.md              # Exhaustive file-by-file function & class catalog
│   ├── UI_SPECIFICATION.md            # Design system, CSS tokens, and typography specification
│   └── setup_scripts/
│       ├── setup_kiosk_autostart.sh   # Fullscreen kiosk browser autostart script
│       └── setup_obsidian_livesync.sh # Dedicated CouchDB synchronization script
│
├── scripts/                           # Maintenance & Ingestion Scripts
│   ├── launch_kiosk.sh                # Kiosk browser launch script polling /healthz
│   └── archive/                       # Archived one-off migration and scraper utilities
│       ├── ingest_quant_puzzles.py    # Quant puzzle scraper and JSON sanitizer
│       ├── ingest_pdf.py              # Syllabus and PDF document text extractor
│       └── migrate_data_layout.py     # Legacy data-layout migration tool
│
├── tests/                             # Automated Test Suites (61 Tests, 100% Passing)
│   ├── conftest.py                    # Isolated test environment fixtures
│   ├── test_routes.py                 # Route, view, timetable, and redirect validation (43 tests)
│   └── test_api_and_db.py             # Database WAL, streak calculation, API CRUD, and design tokens (18 tests)
│
├── user_vault/                        # Personal Document Vault (Isolated from Git)
│   ├── Class Work/                    # Semester notes (1.1, 1.2, 2.1)
│   ├── HFT_SYSTEMS_PROJECTS_ROADMAP.md# Systems Roadmap source
│   ├── OS_CPP_CORE_CONCEPTS_SYLLABUS.md# 60-Day OS Syllabus source
│   └── SYSTEMS_TRACK_OVERVIEW.md      # Systems engineering overview
│
├── app.py                             # Development application runner (re-exports wsgi.app)
├── wsgi.py                            # Production WSGI entrypoint for Gunicorn
├── gunicorn.conf.py                   # High-performance Gunicorn configuration (1 worker, 6 threads, preloaded)
├── omnidash.service                   # Systemd service unit with security hardening
├── Makefile                           # Developer task runner (make run|test|lint|fmt|check)
├── pyproject.toml                     # Ruff, Black, and Mypy configurations
├── .pre-commit-config.yaml            # Pre-commit hook definitions
├── requirements.txt                   # Version-pinned production dependencies
├── requirements-dev.txt               # Development and test dependencies
└── pytest.ini                         # Pytest configuration
├── .gitignore                         # Production gitignore
└── .env.example                       # Environment template
```

---

## 🚀 Quickstart & Operations

### 1. Installation

```bash
# Clone or navigate to the repository
cd omnidash

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install version-pinned production dependencies
pip install -r requirements.txt
```

### 2. Running the Development Server

```bash
python app.py
```
Open [http://localhost:5000](http://localhost:5000) in your browser.

### 3. Running Production Gunicorn

```bash
gunicorn -c gunicorn.conf.py wsgi:app
```

### 4. Running the Automated Test Suite

```bash
./venv/bin/pytest tests/
# Or via Python's standard unittest runner:
./venv/bin/python -m unittest discover -s tests
```
*Current test count: 61 tests passing (100% OK).*

---

## ⚙️ Systemd Service Management

OmniDash runs as a 24/7 background service via systemd:

```bash
# Copy unit to systemd directory
sudo cp omnidash.service /etc/systemd/system/omnidash.service

# Reload systemd and start the service
sudo systemctl daemon-reload
sudo systemctl enable --now omnidash.service

# Check service status
systemctl status omnidash.service

# Reload or restart
sudo systemctl reload omnidash.service
sudo systemctl restart omnidash.service
```

---

## ⌨️ Global Keyboard Navigation

Navigate instantly across all views using single-key shortcuts:

| Key | Destination / Action | Description |
| :---: | :--- | :--- |
| `D` | **Dashboard** | Main dashboard with timetable, deadlines, contests, and vitals |
| `P` | **Profile** | Competitive programming profile and telemetry |
| `A` | **Arena** | Practice arena (Timer, Zetamac, Typing, Puzzles) |
| `V` | **Vault / Drive** | Personal cloud storage and document viewer |
| `?` | **Help / Reference** | Keyboard shortcuts cheatsheet and modal |
| `Z` | **Zen Mode** | Distraction-free full-screen practice mode in Arena |

---

## 🔒 Security & Multi-Device Mesh Networking

- **Private Mesh Isolation**: Access is restricted strictly to `localhost` (`127.0.0.1`, `::1`) and private Tailscale IP ranges (`100.64.0.0/10`, `fd7a:115c:a1e0::/48`). Public requests routed via Tailscale Funnel are blocked automatically with `403 Forbidden`.
- **Zero-Corruption WAL Storage**: SQLite runs with Write-Ahead Logging (`PRAGMA journal_mode = WAL`) and low-footprint checkpointing to ensure zero data loss during sudden power cuts or kiosk reboots.
- **Offline Self-Sufficiency**: KaTeX, Highlight.js, Marked.js, and all fonts are 100% self-hosted; the dashboard boots and operates with zero internet access.

---

## 📄 License

MIT License © 2026 Garv Mehta (IIT Roorkee).
