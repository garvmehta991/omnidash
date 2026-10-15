# OmniDash Kiosk & Web UI Architecture Specification
> **Developer Handoff & Technical Blueprint**  
> *Target Audience: Frontend Engineers, Fullstack Developers, UI/UX Designers*  
> *Project Path: `/home/insan/omnidash`*  
> *Last Verified: 2026-10-15*

---

## 1. Executive Summary & Architecture Overview

**OmniDash** is an ultra-low-latency, developer/quant command center and kiosk dashboard. It blends an **academic timetable**, **live Codeforces/CP gamification**, **Intern Season War Room**, **Quant Speed Arena** (Zetamac + Code Typing + 300+ probability puzzles), **Academic Deadlines**, and a **Markdown Study Vault / Drive**.

### Core Architecture:
- **Backend**: Python 3.12+, Flask 3.1.3, SQLite with WAL persistence (`data/runtime/omnidash.db`), Gunicorn 26.2.0 with `gthread` workers (1 worker, 6 threads, preloaded).
- **Frontend**: Vanilla ES6+ JavaScript (modularized across `app.js`, `vault.js`, `global-timer.js`, `utils/`, `modules/arena-*.js`), Semantic HTML5 / Jinja2 templates, Modular CSS (`static/css/modules/*.css`).
- **Offline Resiliency**: 100% locally vendored KaTeX math engine and fonts (`static/vendor/katex/`); offline fallback caches for Codeforces, LeetCode, GitHub, and contest platforms. Zero CDN dependencies.
- **Design Philosophy**: Mission-control terminal instrument panel (Option A): dense kiosk layout, warm near-black canvas (`#0a0c0a`), JetBrains Mono tabular readouts for all metrics/data, sharp 3px corners, zero drop shadows, single muted green action accent (`#2ea043`), and strict semantic signal colors.

---

## 2. Directory Structure & Key Files

```
omnidash/
├── app.py                      # Development application runner (re-exports wsgi.app)
├── wsgi.py                     # WSGI production entry point
├── gunicorn.conf.py            # Gunicorn configuration (1 worker, 6 threads, preloaded)
├── omnidash.service            # Systemd service unit for 24/7 background operation (sandboxed)
├── Makefile                    # Developer task runner (make check, make test, etc.)
├── backend/
│   ├── factory.py              # Canonical Flask application factory (create_app, /healthz)
│   ├── core/                   # Central settings, atomic I/O, IST timeutil, TTL cache
│   ├── models/                 # Timetable schedule matrix and slot parser
│   ├── services/               # CF sync, contest cache, /proc telemetry, SQLite WAL
│   └── views/
│       └── pages.py            # Page view controllers (/, /profile, /vault, /arena, /reference, /roadmap)
├── api/v1/                     # Modular REST API Layer (routes/, schemas.py, api.py)
├── frontend/
│   ├── templates/
│   │   ├── index.html          # Main Dashboard (War Room, Timetable, Deadlines, Contests)
│   │   ├── arena.html          # Quant Speed Arena (Timer, Zetamac, Typing, Puzzles)
│   │   ├── profile.html        # Profile, Coding XP, and Platform Statistics
│   │   ├── vault.html          # File Vault & Markdown Study Notes Drive
│   │   ├── reference.html      # System Reference, Shortcuts & Cheatsheets (alias: /help)
│   │   └── partials/           # nav.html, ritual_tray.html, arena_nav.html, drive_toolbar.html
│   └── static/
│       ├── css/modules/        # tokens.css, components.css, dashboard.css, arena.css, vault.css, responsive.css
│       ├── js/                 # app.js, vault.js, global-timer.js, utils/, modules/arena-*.js
│       └── vendor/             # Vendored KaTeX CSS, JS, and 19 WOFF2 fonts
└── data/                       # seed/ (quant_puzzles, typing) and runtime/ (omnidash.db, caches)
```

---

## 3. Global Design System & Core Design Tokens

The foundational design tokens are defined in [`frontend/static/css/modules/tokens.css`](file:///home/insan/omnidash/frontend/static/css/modules/tokens.css) and core components in [`frontend/static/css/modules/components.css`](file:///home/insan/omnidash/frontend/static/css/modules/components.css). `tokens.css` is the single source of truth for all styles.

### 3.1 Three-Tier Surface Hierarchy & De-Boxing Rules
OmniDash enforces a strict 3-tier surface hierarchy to prevent visual clutter and "box-in-a-box" fatigue:
1. **Tier 1 (Page Canvas)**: `var(--bg)` (`#0a0c0a`) — The foundational dark canvas.
2. **Tier 2 (Surface Containers)**: `var(--surface)` (`#0a0c0a`) — Standalone panels (`.od-panel`), modals (`.modal-dialog`), and dropdown trays (`.daily-ritual-tray`). Bound by exactly **one surface + one hairline border** (`border: 1px solid var(--line)`).
3. **Tier 3 (Nested Rows & Cells)**: Inside surface containers, nested items (such as `.deadline-item`, `.contest-item`, `.od-panel--quiet`) never draw 4-sided box outlines. Instead, they sit seamlessly on the container surface, separated by thin hairline dividers (`border-bottom: 1px solid var(--line)`), lighting up to `var(--surface-2)` (`#111511`) on hover.

```css
/* Core Surfaces (Warm near-black mission-control identity) */
--bg:         #0a0c0a;   /* Page background */
--surface:    #0a0c0a;   /* Panel background — embedded seamlessly in bg */
--surface-2:  #111511;   /* Subtle hover/dropdown surface */

/* Borders & Hairlines (Crisp structural boundaries) */
--line:       #2b302b;   /* All borders/dividers */
--line-hi:    #3d443d;   /* Emphasized borders, active panel frames */

/* Typography Colors (Warm off-white to high-contrast dim) */
--text:       #e2ded4;   /* Primary text — warm off-white, never pure #fff */
--text-dim:   #9ca49b;   /* Secondary/label text — 7.66:1 against #0a0c0a (WCAG AAA) */
--text-faint: #788077;   /* Tertiary/caption text — 4.82:1 against #0a0c0a (WCAG AA) */
```

### 3.2 Panel Title Grammar (Plain Underline)
All panels across the application follow a single, standardized panel-title grammar:
- **Plain Underline Divider**: Every `.od-panel__header` or `.od-panel__titlebar` uses a crisp 1px hairline rule (`border-bottom: 1px solid var(--line)`) sitting directly above content.
- **Typography**: Uppercase JetBrains Mono with tracking (`letter-spacing: var(--tracking-label)`), colored `var(--text-dim)`.
- **Zero Box-Drawing Glyphs**: Terminal pseudo-box glyphs (`┌─ `, ` ─┐`) are completely eliminated for clean, robust rendering.

### 3.3 De-chromed Top & Header Telemetry
- **Primary Header (`.od-nav`)**: Sticky top single-row bar hosting branding, section wayfinding tabs, active global focus timer (`#navGlobalTimer`), compact ritual badge (`#navRitualBtn`), and server uptime (`#navVitalUptime`).
- **Demoted Telemetry Sub-Strip (`.kiosk-header`)**: Low-profile, transparent sub-bar housing date/clock, schedule status, and Codeforces telemetry. No duplicated timers or uptimes, and no loud decorative accent lines.

### 3.4 Semantic Signal Colors (Strict: Never Decorative)
Each signal color maps to **strictly semantic operational states**. Never use signal colors decoratively.

| Token | Hex Value | Semantic Meaning | Allowed Use Cases |
| :--- | :--- | :--- | :--- |
| `--ok` | `#3fb950` | **Success / Live / Synced / Done** | Active streaks, verified state, solved rituals, live practicals, mastered items |
| `--amber` | `#e69528` | **Warning / Medium / In-Progress** | Medium difficulty, pending items, upcoming deadlines, attention required |
| `--red` | `#e64a38` | **Error / Hard / Critical** | Hard difficulty, destructive actions, failed sync, urgent alerts |
| `--blue` | `#5c8ba0` | **Information / Reference** | Info badges, documentation tags, lecture reference links |
| `--amber-alarm` | `#ff9800` | **Alarming Urgency** | Deadlines < 24h, events starting immediately |
| `--red-alarm` | `#ff3b30` | **Severe Critical Alarm** | Overdue tasks, critical failures, zero solved hard target |

### 3.5 Section Identity Tokens (Wayfinding Chrome Only)
**Strict Rule**: Section hues = chrome only; `--ok` / `--amber` / `--red` / `--blue` = status only. Never mix.
All four section tokens are tuned in OKLCH for equal perceived lightness ($L=0.72$) and similar chroma ($C=0.14$) against canvas `--bg` (`#0a0c0a`):
- `--section-dashboard`: `oklch(0.72 0.14 145)` (Wayfinding Green)
- `--section-profile`: `oklch(0.72 0.14 250)` (Wayfinding Blue)
- `--section-arena`: `oklch(0.72 0.14 25)` (Wayfinding Red)
- `--section-vault`: `oklch(0.72 0.14 85)` (Wayfinding Gold/Amber)
- `--section-mix`: `color-mix(in srgb, var(--section-color, var(--section-dashboard)) 12%, transparent)`
- **Wayfinding Behavior**: Active nav link receives section hue on vector icon + label + 2px underline and `aria-current="page"`. Inactive nav item is `--text-dim`; hover/focus brightens to `--text`.

### 3.6 Single Primary Action Accent Token
To eliminate visual noise and maintain mission-control hierarchy:
- **`--accent-action: #2ea043`** (muted engineering green)
- **`--accent-action-hover: #3fb950`**
- **`--accent-action-fg: #0a0c0a`** (dark high-contrast foreground text)
- **Rule**: Exactly **ONE primary action** (`.od-btn--primary`) per page/view (e.g. "+ Add" on the dashboard). Modals host their own single primary confirmation action ("Save Links", "Add Event"). All secondary/ambient actions use outline (`.od-btn`) or ghost (`.od-btn--ghost`).

### 3.7 Strict Typography Scale & Visual Weight Tiers
```css
--font-mono:    'JetBrains Mono', ui-monospace, 'SF Mono', Consolas, monospace;
--font-sans:    'JetBrains Mono', ui-monospace, 'SF Mono', Consolas, monospace;
--font-digital: 'Share Tech Mono', 'JetBrains Mono', monospace;
```
- **Universal Tabular Data Rule**: JetBrains Mono tabular (`font-variant-numeric: tabular-nums`) is used for all metrics, timers, clocks, counters, and data tables to ensure zero layout jitter.
- **Visual Weight Tiers (30cm Kiosk Readability)**:
  - **Tier 1 (Focal readout)**: `--text-tier1` (52px), full brightness `--text`, tabular-nums (e.g. countdowns, hero clocks).
  - **Tier 2 (Bulk stats)**: `--text-tier2` (24px) (ratings, solved counts, WPM).
  - **Tier 3 (Labels & Metadata)**: `--text-tier3` (12px), `--tracking-label: 0.04em`, `--text-dim`.
- **Type Scale**:
  - `--text-2xs` (12px) — micro badges, status indicators
  - `--text-xs` (12px) — labels, metadata captions
  - `--text-sm` (13px) — secondary items, sub-meta
  - `--text-base` (14px) — default body, table rows, links
  - `--text-md` (16px) — panel titles, section headers
  - `--text-lg` (24px) — stats, key readouts (Tier 2)
  - `--text-xl` / `--text-2xl` / `--text-display` (52px) — hero displays (Tier 1)

### 3.8 Border Radii & Elevation (Sharp 3px Corners, Zero Shadows)
- **Corners**: Consistent sharp 3px corners across all UI tiers:
  - `--radius: 3px;`
  - `--radius-tag: 3px;`
  - `--radius-control: 3px;`
  - `--radius-panel: 3px;`
- **Elevation**: Zero soft drop-shadows. Depth is communicated strictly via hairline borders (`--line`, `--line-hi`) and surface tone shifts (`--bg` vs `--surface-2`):
  - `--elevate-panel: none;`
  - `--elevate-live: none;`

### 3.9 Spacing, Micro-Transitions & Accessibility Tokens
- **Spacing Scale**: `--space-1` (4px), `--space-2` (8px), `--space-3` (12px), `--space-4` (16px), `--space-5` (20px), `--space-6` (28px), `--space-7` (40px).
- **Transitions**: Snappy terminal response times:
  - `--transition-fast`: 80ms ease
  - `--transition-base`: 120ms ease
- **Focus Ring**: `--focus-ring: var(--accent-action)` (`#2ea043`) for high-contrast accessibility focus indication.
- **Streak Accent**: `--streak: #f97316` (energetic flame orange for active streaks).

---

## 4. Key Page Components & Wireframe Map

### 4.1 Main Dashboard (`/` $\to$ `templates/index.html`)

```
+-----------------------------------------------------------------------------------+
| [OMNIDASH]  Dashboard   Profile   Arena   Systems   Drive               [ 5:00 ⟳ ]|
+-----------------------------------------------------------------------------------+
| 21:45:00  Monday, 21 Sep 2026  [• LIVE: CS-201]        CPU: 12% • RAM: 4/16G • UP |
+-----------------------------------------------------------------------------------+
| [CF: Specialist (1420)]  [🔥 7d streak]  [2/3 solved]  [LVL 4 ███████░░░]   [⟳]   |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  INTERN SEASON WAR ROOM (BENTO)                                                   |
|  +---------------------------------------+-------------------------------------+  |
|  |  [TARGET: IITR DRIVE]  [AUG 1, 2027]  |  DAILY QUANT EXECUTION RITUAL       |  |
|  |                                       |  Counter: 2/4 Done   Progress: 50%  |  |
|  |     3 1 4    DAYS REMAINING           |  [✓] Sprint 1: Mental Math Drill    |  |
|  |                                       |  [✓] Sprint 2: Probability Puzzle   |  |
|  |  Target Date: 2027-08-01              |  [ ] Sprint 3: CP Typing & Algo     |  |
|  |                                       |  [ ] Sprint 4: Systems & Coursework |  |
|  +---------------------------------------+-------------------------------------+  |
|                                                                                   |
|  MAIN DASHBOARD GRID (2-Column 62% / 38%)                                         |
|  +---------------------------------------+-------------------------------------+  |
|  | ACADEMIC TIMETABLE (62%)              | ACADEMIC EVENTS & DEADLINES (38%)   |  |
|  | [Time] [Mon] [Tue] [Wed] [Thu] [Fri]  | [ ] CS-301: Assignment 2 (In 2d)   |  |
|  | 09:00  [L]   [T]   [L]   [P]   [L]    | [✓] MA-202: Quiz 1 (Done)           |  |
|  | 10:00  [L]   [L]   [T]   [P]   [T]    | [+ Add Event Modal]                 |  |
|  | 12:00  ----- L U N C H -----          |-------------------------------------|  |
|  | 14:00  [P]   [P]   [L]   [L]   [P]    | UPCOMING CONTESTS                   |  |
|  |                                       | [CF] Round 980 (Div. 2)  In 4h 20m  |  |
|  | [Legend: L/T/P/Lunch]  [Course Links] | [AC] Beginner 365        In 1d 08h  |  |
|  +---------------------------------------+-------------------------------------+  |
+-----------------------------------------------------------------------------------+
```

#### Critical DOM Identifiers (Required by Automated Tests):
- `#internWarRoom` — Wrapper for War Room panel.
- `#warRoomDays` — Numeric days remaining element.
- `#commitmentsCounter` — Counter text (e.g. `2/4 Done` or `4/4 Locked 🔥`).
- `#checkMath`, `#checkProb`, `#checkCp`, `#checkCourse` — Checkboxes for Sprints 1 to 4.
- `.war-room-2col`, `.war-room-countdown-col` — Layout containers.
- `#section-timetable`, `#section-deadlines`, `#section-contests` — Main panels.
- `#courseLinksModal`, `#addDeadlineModal` — Dialog overlays.

---

### 4.2 Quant Speed Arena (`/arena` $\to$ `templates/arena.html`)

Split into three dedicated training modes switchable via hash tabs (`#timer`, `#zetamac`, `#typing`, `#puzzles`):
1. **Focus Session Timer**: Large typographic countdown clock, session tags (Coding, Math, Reading), sound notifications, fullscreen Zen Mode.
2. **Zetamac Arithmetic Trainer**: 120-second mental arithmetic sprint simulating top HFT screening tests (addition, subtraction, multiplication, division). Real-time score ticker, sound synth chime on correct inputs, end-of-run WPM/accuracy scorecard.
3. **CP Code Typing Practice**: Monkeytype-style syntax engine with real-time caret, error highlighting, WPM calculation, and algorithmic C++ snippets from CP-Algorithms.
4. **Quant Probability Puzzles**: 300+ curated interview problems (Jane Street, Citadel, Optiver, Quadeye, Tower Research) categorized by *Markov Chains*, *Expected Value*, *Bayes' Theorem*, *Game Theory*.

---

### 4.3 Obsidian Study Drive & Vault (`/drive` or `/vault` $\to$ `templates/vault.html`)

- **File Tree Sidebar**: Nested directory hierarchy of `.md`, `.pdf`, and study files.
- **Search Bar with 150ms Debounce**: High-speed filtering without DOM thrashing.
- **Dual-Pane Markdown Viewer & Raw Editor**: Live rendering of headings, KaTeX math blocks (`$...$` and `$$...$$`), code fences, and study notes.
- **Action Toolbar**: Download file, copy raw text, toggle edit mode, full-screen study view.

---

### 4.4 Developer Profile & CP Telemetry (`/profile` or `/analytics` $\to$ `templates/profile.html`)

- **Telemetry Aggregator**: Live Codeforces rating, contest history graph, LeetCode solves breakdown (Easy/Medium/Hard), and GitHub contributions.
- **XP Progression Engine**: Leveling system (`LVL 1` to `LVL 100`) calculating XP points based on verified competitive programming submissions.

---

## 5. Client-Side State Management (LocalStorage Schema)

| Key | Type | Description |
| :--- | :--- | :--- |
| `commitments_YYYY-MM-DD` | `JSON Object` | `{ math: bool, prob: bool, cp: bool, course: bool }` daily sprint states |
| `commitments_history` | `JSON Object` | `{ "2026-09-20": true, ... }` completed ritual days for streak calculation |
| `commitments_streak` | `string (int)` | Current consecutive active streak days |
| `deadlines` | `JSON Array` | Client-side cached academic events and submissions |
| `course_links` | `JSON Object` | `{ "CS-201": "https://moodle.iitr.ac.in/...", ... }` custom course URLs |
| `cf_handle` | `string` | Tracked Codeforces username |
| `arena_timer_preset` | `number` | Default study timer length in minutes (e.g. 25, 45, 60) |
| `mastered_puzzle_ids` | `JSON Array` | IDs of solved/mastered quant probability puzzles |

---

## 6. Backend API Contracts (`app.py`)

All API routes return standardized JSON payloads:

### 6.1 Telemetry & Vitals
- `GET /api/vitals`
  ```json
  {
    "status": "ok",
    "cpu_percent": 14.2,
    "memory": { "used_gb": 4.1, "total_gb": 16.0, "percent": 25.6 },
    "uptime": "3d 14h 22m"
  }
  ```

### 6.2 Competitive Programming
- `GET /api/cf-stats`
  ```json
  {
    "status": "ok",
    "handle": "garvmehta991",
    "rating": 1420,
    "rank": "specialist",
    "solved_today": 2,
    "target_today": 3,
    "streak_days": 7,
    "level": 4,
    "xp_current": 340
  }
  ```
- `POST /api/refresh-cf` — Forces immediate cache invalidation and upstream scrape.

### 6.3 Quant Puzzles
- `GET /api/puzzles/daily` — Returns the pinned daily puzzle.
- `GET /api/puzzles/random?category=Expected%20Value` — Returns random puzzle matching query.
- `POST /api/puzzles/toggle-mastery` — Toggles puzzle solved status: `{"puzzle_id": "die-100", "mastered": true}`.

### 6.4 Academic Events & Deadlines
- `GET /api/deadlines` — Returns active deadline records from SQLite.
- `POST /api/deadlines` — Body: `{"title": "OS Lab 3", "course": "CS-201", "due_date": "2026-09-24T23:59"}`.
- `PUT /api/deadlines/<id>/toggle` — Toggles completion flag.
- `DELETE /api/deadlines/<id>` — Permanently removes deadline.

### 6.5 System Configuration
- `GET /api/config` / `POST /api/config` — Reads/writes persistent keys (`cf_handle`, `target_date`, etc.).
- Max upload limit: **50 MB** (`413 Request Entity Too Large` error handler configured).

---

## 7. Testing & Quality Assurance Guidelines

A comprehensive 61-test suite is located in [`tests/test_routes.py`](file:///home/insan/omnidash/tests/test_routes.py) (43 tests) and [`tests/test_api_and_db.py`](file:///home/insan/omnidash/tests/test_api_and_db.py) (18 tests).

### Running the Test Suite:
```bash
cd /home/insan/omnidash
make check
# Or directly via pytest:
./venv/bin/pytest tests/
```

### Critical Rules for Developers Making Upgrades:
1. **Never rename or remove DOM IDs**: Tests check exact DOM hooks like `#internWarRoom`, `#warRoomDays`, `#commitmentsCounter`, `#checkCounter`, `#checkMath`, `#checkProb`, `#checkCp`, `#checkCourse`, `#tableGridWrap`, `#courseLinksModal`, `#addDeadlineModal`, `#navGlobalTimer`, `#navRitualBtn`, `#navVitalUptime`. Always inspect `tests/test_routes.py` and `tests/test_api_and_db.py` before altering any template markup.
2. **Never change the CSS sibling structure of checkboxes**: Checkboxes in `.commitment-item` must directly precede `.custom-check-box` for `.commitment-checkbox:checked + .custom-check-box` to render the checkmark `✓`.
3. **Always preserve atomic writes**: When modifying configuration or JSON data, use atomic file writes (`atomic_write_json`) to avoid file corruption during sudden kiosk reboots.
4. **Offline first**: All new assets (fonts, icons, scripts) must be hosted locally or have local fallbacks. Zero external CDN calls.

---

## 8. Recommended Future Enhancements & Roadmap

If you are upgrading or extending this system, here are high-impact areas to consider:

### Feature Upgrades
1. **WebSocket / SSE Live Sync**:
   - Replace the 45s polling interval in `app.js` with a Server-Sent Events (`/api/stream`) endpoint for instant Codeforces submission notifications.
2. **PWA & Service Worker**:
   - Add a `manifest.json` and basic Service Worker to enable full installability on iPad / Android tablet kiosks with offline caching.
3. **Obsidian LiveSync Bi-directional Sync**:
   - The directory already has `setup_obsidian_livesync.sh` and `obsidian_livesync/`. Hooking this into an active CouchDB instance will enable seamless two-way syncing with mobile/desktop Obsidian vaults.
4. **Command Palette (`Ctrl+K` / `Cmd+K`)**:
   - Add a spotlight command palette to jump directly to courses, search quant puzzles, toggle Zen mode, or switch between Drive files.
5. **Interactive LeetCode Heatmap**:
   - Expand `/profile` to render a full SVG GitHub-style commit and solve activity matrix across the last 365 days.
