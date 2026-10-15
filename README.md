# OmniDash: IIT Roorkee Day-1 Systems & Quantitative Engineering Dashboard

<div align="center">

**High-Performance Workstation Kiosk & Mission Control**  
*Built for CSE Undergrad, IIT Roorkee • Target: Day-1 On-Campus Intern Drive (August 1, 2027)*  
*Target Firms: Quadeye, Tower Research, Graviton, Rubrik, NK Securities*

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0%2B-black.svg)](https://flask.palletsprojects.com/)
[![Tests](https://img.shields.io/badge/Tests-53%2F53%20Passing-emerald.svg)]()
[![Architecture](https://img.shields.io/badge/Architecture-Frontend%20%7C%20Backend%20%7C%20API-orange.svg)]()
[![License](https://img.shields.io/badge/License-MIT-purple.svg)]()

</div>

---

## ⚡ Overview

**OmniDash** is an ultra-low-latency, zero-clutter mission control dashboard designed for local workstation kiosk deployment and secure multi-device access over private Tailscale networks. It unifies:

- 📅 **Academic Timetable & Events / Deadlines**: IIT Roorkee semester lecture schedule with active lecture highlighting, interactive assignment checklists, and 120-day retention window for completed events.
- 🔥 **Daily Ritual HUD & Streak Engine**: 4 core daily commitments backed by SQLite WAL persistence, JSON dual-writes, and multi-device real-time sync.
- ⚡ **Quant & Systems Arena**: Authentic Zetamac mental math trainer, multi-domain speed typing practice (200+ snippets across CP algorithms, cognitive models, and complex systems), 315 curated probability/quant interview puzzles with KaTeX math rendering, and a focus session stopwatch.
- 📊 **Competitive Programming Telemetry**: 45-second live Codeforces background submission watcher, rating progress tracking, LeetCode problem breakdown, and GitHub activity graphing.
- 📁 **Personal Drive & Vault**: Secure hierarchical document storage, drag-and-drop file uploader, batch management, and in-browser Notion-style Markdown and C++ code viewer.
- ⌨️ **Kiosk Ergonomics**: Zero-latency single-key global navigation (`D`, `P`, `A`, `V`, `?`, `Z`), self-hosted fonts and assets for 100% offline resiliency.

> 📖 **Deep Technical Index**: For a complete file-by-file function and class registry, refer to [`docs/CODEBASE_INDEX.md`](docs/CODEBASE_INDEX.md).  
> 🎨 **Design System & CSS Tokens**: For the complete color palette, typography, and UI rules, refer to [`docs/UI_SPECIFICATION.md`](docs/UI_SPECIFICATION.md).

---

## 🛠️ Complete Tech Stack

| Layer | Technologies | Role & Implementation |
| :--- | :--- | :--- |
| **Backend Runtime** | Python 3.12, Flask 3.0.2 | WSGI application factory, blueprint modularization, background daemons |
| **Production Server** | Gunicorn 21.2.0 | Multi-threaded concurrency (`gthread` worker class, 2 workers, 4 threads, `--preload`) |
| **System Diagnostics** | psutil 5.9.8 | Real-time hardware telemetry: CPU load, RAM utilization, root disk space |
| **Database & Storage** | SQLite 3 (`WAL` mode) | Thread-safe, zero-corruption ACID persistence in `data/omnidash.db` with JSON dual-write backups |
| **Networking & HTTP** | requests 2.31.0 | External scrapers and APIs (Codeforces official API, LeetCode GraphQL, GitHub API, AtCoder/CodeChef feeds) |
| **Test Automation** | pytest 8.0.0, unittest | 53 automated unit and integration tests covering routes, APIs, database, and design tokens |
| **Client Presentation** | Semantic HTML5, Jinja2 | Server-side rendered views, modular partials (`nav`, `ritual_tray`, `arena_nav`, `drive_toolbar`) |
| **Modular CSS** | Vanilla CSS3 (Tokens & BEM) | Mission-control terminal kiosk instrument panel (warm near-black `#0a0c0a` canvas, JetBrains Mono tabular readouts, strict semantic signal colors, single interaction accent `#2ea043`, sharp 3px corners, zero drop shadows) |
| **Client Logic** | Vanilla ES6+ JavaScript | Decoupled controllers: timer sync, Zetamac engine, typing validator, puzzle viewer, vault explorer |
| **Math Typesetting** | KaTeX 0.16.9 (Vendored) | 100% offline self-hosted LaTeX math engine with 19 WOFF2 fonts for quant puzzles |
| **Document Rendering** | Marked.js 9.1.6, Highlight.js 11.9 | In-browser Markdown compilation and C++/Python syntax highlighting |
| **Network Security** | Tailscale Private Mesh | Pre-request IP filtering restricting access exclusively to `127.0.0.1` and CGNAT `100.64.0.0/10` |
| **Service Supervisor** | Linux Systemd | `omnidash.service` with automatic test execution on boot and 5s auto-restart |

---

## 📂 Production Directory & File Structure

```text
omnidash/
├── api/                               # REST API Route Blueprints
│   ├── __init__.py                    # API package initialization
│   └── v1/
│       ├── __init__.py                # API v1 package initialization
│       └── api.py                     # All REST endpoints (vitals, ritual, typing, puzzles, vault, deadlines)
│
├── backend/                           # Core Application Logic & Services
│   ├── __init__.py
│   ├── factory.py                     # Canonical Flask Application Factory (create_app, Gzip, Tailscale filter)
│   ├── app.py                         # Backward-compatibility factory re-export
│   ├── core/                          # Central Infrastructure
│   │   ├── __init__.py
│   │   └── config.py                  # Single source of truth: Settings, paths, Tailscale networks, feature flags
│   ├── models/                        # Domain Models
│   │   ├── __init__.py
│   │   └── timetable.py               # Academic schedule matrix, lecture slots (08:00–18:00), grid builder
│   ├── services/                      # Business Logic & External Integrations
│   │   ├── __init__.py                # Public service re-exports
│   │   ├── db.py                      # SQLite WAL database service & daily ritual persistence engine
│   │   ├── codeforces.py              # CF submission watcher (45s daemon), LeetCode & GitHub stats sync
│   │   ├── contests.py                # Multi-platform contest aggregator (CF, AtCoder, CodeChef)
│   │   ├── puzzles.py                 # 315 Quant/Probability interview puzzle loader & daily selector
│   │   ├── timer.py                   # Focus timer session persistence & CRUD
│   │   ├── typing.py                  # Multi-domain typing practice snippet loader & admin append API
│   │   ├── vault.py                   # Drive filesystem manager: directory tree, upload, rename, move, delete
│   │   ├── vitals.py                  # Host hardware telemetry (CPU %, RAM %, Disk %) via psutil
│   │   └── config.py                  # Config, courses, and deadlines JSON/DB sync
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
│   │   │   ├── app.js                 # Global keybindings, active timetable slot highlighter, clock ticker
│   │   │   ├── global-timer.js        # Global timer state & real-time multi-device ritual tray sync
│   │   │   ├── vault.js               # Personal drive manager, file uploader, batch operations, previews
│   │   │   └── modules/               # Arena modules (arena-nav, arena-timer, arena-zetamac, arena-typing, arena-puzzles, arena-zen, arena-audio)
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
│   ├── omnidash.db                    # Core SQLite database (WAL mode)
│   ├── ritual_history.json            # Daily ritual dual-write backup & streak verification
│   ├── config.json                    # User profile handles, target role, and configuration
│   ├── courses.json                   # Enrolled academic courses and portal links
│   ├── deadlines.json                 # Academic deadlines and project milestones
│   ├── quant_puzzles.json             # 315 curated quant finance & probability interview questions
│   ├── timer_sessions.json            # Arena focus timer session logs
│   ├── cf_cache.json                  # Codeforces profile & submission cache
│   ├── leetcode_cache.json            # LeetCode statistics cache
│   ├── github_cache.json              # GitHub contribution stats cache
│   ├── contests_cache.json            # Multi-platform contest calendar cache
│   └── typing/                        # Typing practice libraries (200+ curated snippets)
│       ├── snippets.json              # CP-Algorithms C++ canonical implementations
│       ├── decision_lab.json          # 116 Cognitive Biases (The Decision Lab)
│       ├── complexity_explorables.json# 43 Complex Systems Models (Complexity Explorables)
│       └── stats.json                 # User typing performance statistics
│
├── docs/                              # Architecture Documentation & Setup Automation
│   ├── CODEBASE_INDEX.md              # Exhaustive file-by-file function & class catalog
│   ├── UI_SPECIFICATION.md            # Design system, CSS tokens, and typography specification
│   └── setup_scripts/
│       ├── setup_kiosk_autostart.sh   # Fullscreen kiosk browser autostart script
│       └── setup_obsidian_livesync.sh # Dedicated CouchDB synchronization script
│
├── scripts/                           # Maintenance & Ingestion Scripts
│   ├── ingest_quant_puzzles.py        # Quant puzzle scraper and JSON sanitizer
│   └── ingest_pdf.py                  # Syllabus and PDF document text extractor
│
├── tests/                             # Automated Test Suites (53 Tests, 100% Passing)
│   ├── test_routes.py                 # Route, view, timetable, and redirect validation (41 tests)
│   └── test_api_and_db.py             # Database WAL, streak calculation, API CRUD, and design tokens (12 tests)
│
├── user_vault/                        # Personal Document Vault (Isolated from Git)
│   ├── Class Work/                    # Semester notes (1.1, 1.2, 2.1)
│   ├── HFT_SYSTEMS_PROJECTS_ROADMAP.md# Systems Roadmap source
│   ├── OS_CPP_CORE_CONCEPTS_SYLLABUS.md# 60-Day OS Syllabus source
│   └── SYSTEMS_TRACK_OVERVIEW.md      # Systems engineering overview
│
├── app.py                             # Development application runner
├── wsgi.py                            # Production WSGI entrypoint for Gunicorn
├── gunicorn.conf.py                   # High-performance Gunicorn configuration (2 workers, 4 threads, preload)
├── omnidash.service                   # Systemd service unit for 24/7 background operation
├── requirements.txt                   # Version-pinned production dependencies
├── pytest.ini                         # Pytest configuration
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
*Current test count: 53 tests passing (100% OK).*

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
- **Zero-Corruption WAL Storage**: SQLite runs with Write-Ahead Logging (`PRAGMA journal_mode = WAL`) and dual-writes to JSON to ensure zero data loss during sudden power cuts or kiosk reboots.
- **Offline Self-Sufficiency**: KaTeX, Highlight.js, Marked.js, and all fonts are 100% self-hosted; the dashboard boots and operates with zero internet access.

---

## 📄 License

MIT License © 2026 Garv Mehta (IIT Roorkee).
