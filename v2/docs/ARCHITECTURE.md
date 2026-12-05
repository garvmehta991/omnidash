# OmniDash v2 — Architecture Overview

## 1. Process & Storage Topology
- **Production Service (`omnidash.service`)**: Runs `gunicorn -c v2/gunicorn_v2.conf.py v2.asgi:app` (`uvicorn.workers.UvicornWorker`) bound to `127.0.0.1:5000` and the host's Tailscale IPv4 interface (`100.110.99.78:5000` when active).
- **Development Mode (`v2/run_dev.sh`)**: Runs Uvicorn (`--reload`) on `127.0.0.1:5001` behind Vite dev server on `:5173` (proxying `/api`, `/ws`, `/vault`, `/calendar.ics`, `/healthz`).
- **Database**: Local PostgreSQL 16 Docker container (`omnidash-postgres`, bound strictly to `127.0.0.1:5432`, persistent storage at `v2/pgdata/`):
  - `omnidash_v2` — live production/runtime database (`OMNIDASH_V2_DATABASE_URL`)
  - `omnidash_test` — isolated test database (`OMNIDASH_TEST_DATABASE_URL`)
- **Legacy v1 Archive (`legacy_v1/`)**: Read-only code archive locked on `2026-12-01` after v2 cutover. Never executed or mutated by v2.

---

## 2. Backend Architecture (`v2/backend/`)

### Core Infrastructure (`v2/backend/core/`)
- `config.py`: Dynamic `get_settings()` and `_SettingsProxy` (`os.environ` > `OMNIDASH_V2_ENV_FILE` > `v2/.env`). Enforces production fail-closed `OMNIDASH_ADMIN_PASSWORD`, strict data directory isolation (`OMNIDASH_V2_DATA_DIR`, defaulting to `v2/data/`), and read-only seed fallback.
- `security.py`: Outermost `SecurityPerimeterMiddleware` covering HTTP and WebSocket scopes:
  - Tailscale Funnel rejection (`403` / WS `1008`)
  - Loopback + Tailscale CGNAT/ULA IP allowlist (inspecting all `X-Forwarded-For` headers)
  - Strict CORS + `Origin`/`Referer` CSRF verification on mutating requests & WebSockets
  - 50 MB streaming request cap (`413`)
  - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Content-Security-Policy`)
  - Secret scrubbing (`scrub_sensitive_config`) and constant-time token checks
- `crypto.py`: Fernet `enc:v1:` encryption/decryption for sensitive stored config (e.g., IMAP credentials).
- `storage.py`: `ResilientVaultSupervisor` managing dual-tier storage between external drive (`/run/media/insan/Server1/omnidash/vault`) and local `user_vault/`, symlink/traversal/dotfile containment, soft-delete `.trash`, and `pending_vault_ops` PostgreSQL write-spooling.
- `io.py`, `cache.py`, `logging_config.py`, `timeutil.py`: Atomic JSON writes, TTL caching, IST timezone helpers, and dynamic logging.

### Database Layer (`v2/backend/db/`)
- `engine.py`: Dual SQLAlchemy 2.x async (`asyncpg`) + sync (`psycopg`) engines, per-loop caching, `NullPool` under pytest.
- `models.py`: 19-table PostgreSQL schema (see [DB_SCHEMA.md](DB_SCHEMA.md)).
- `database.py`: Async DB initialization (`init_db`) and vault spool helpers.

### Domain Routers (`v2/backend/routers/` & `v2/backend/ws/`)
- `academic.py`: Courses CRUD (`GET/POST/PATCH/PUT/DELETE`), Deadlines CRUD (`GET/POST/PATCH/PUT/DELETE` + toggle), Daily Ritual status/toggle, RFC 5545 `/calendar.ics`.
- `timetable.py`: Interactive 7-day weekly timetable (`GET /api/v2/timetable`, `events` CRUD, overlap detection, legacy 5x10 slot compatibility fields).
- `inbox.py`: Academic Gmail IMAP/OAuth config, sync, thread retrieval, sanitized attachment download/export to Vault, save-to-deadlines, dismiss.
- `integrations.py` + `services/google_sync.py`: Unified Google OAuth2 encrypted client/token flow (`gmail.readonly`, `calendar.readonly`, `drive.readonly`), Google Calendar v3 / SSRF-safe `.ics` import into `timetable_events`, and selective Google Drive folder-to-Vault mapping & sync.
- `contests.py`: Upcoming contests (`GET`, `POST /refresh`) and Developer/CP Profile (`GET /profile/cp`, `POST /profile/sync`, `POST /profile/edit`).
- `projects.py`: Profile Projects CRUD + SSRF-hardened DNS-pinned HTTP status prober (`_PinnedDNSTransport`).
- `arena.py`: Mental math mastery, Focus/Class Study timer sessions + laps + summary, Code typing snippets/stats, Quant puzzles + mastery, Daily quotes, and unified XP/streak gamification.
- `vault.py`: Vault tree/status/heartbeat, preview metadata, file/folder upload (zip-bomb streaming safe), zip download, mkdir/rename/move/batch-delete, FTS search/reindex, spool drain, and sandboxed `/vault/{filepath}` download.
- `system.py`: `GET /api/v2/health`, `GET /api/v2/dashboard/summary` (single-roundtrip bootstrap), Quick Capture & Notes, unified FTS search, Digest preview/send, and secret-scrubbed `/api/v2/config`.
- `vitals.py` & `ws/gateway.py`: System CPU/RAM/uptime & storage tier REST + multiplexed `/ws/live` telemetry broadcaster.

---

## 3. Frontend Architecture (`v2/frontend/src/`)
- **Entry & Shell**: `main.tsx`, `App.tsx` (sets `body[data-section]` for the 4 section themes, manages client routes `/`, `/profile`, `/arena`, `/vault`, `/reference`, and renders global modals).
- **Core Client Services (`src/core/`)**:
  - `websocket.ts`: Auto-reconnecting `/ws/live` client (`vitals`, `contests`).
  - `timer_lock.ts`: Multi-tab synchronized Pomodoro & Stopwatch engine (`WebLocks` leader election + `BroadcastChannel` + background Web Worker + `localStorage`).
  - `keyregistry.ts`: Scoped keyboard shortcut stack (`global`, `arena`, `reader`, `modal`).
- **Shared Foundation (`src/lib/`, `src/components/`)**:
  - `lib/api.ts`, `lib/types.ts`: Typed `apiFetch`, URL safety checks, IST formatters, local vendor script loader.
  - `components/ui/`: `Primitives.tsx` (`Button`, `Card`, `Badge`, `PillTabs`, `Input`, `Select`, `Textarea`, `EmptyState`), `Modal.tsx`, `Toast.tsx`.
  - `components/layout/TopBar.tsx`: Streamlined minimalist terminal top bar with `Dashboard`, `Profile`, `Arena`, `Vault` tabs (`[`/`]` + `Alt+1..5` shortcuts), search trigger, live timer pill, ritual progress chip, and system telemetry indicator.
  - `components/modal/`: `CommandPalette.tsx` (commands + live `/api/v2/search` FTS), `RitualModal.tsx`, `ShortcutsModal.tsx`.
- **Modular Feature Views (`src/features/`)**:
  - `dashboard/`: `DashboardPage.tsx` (minimalist terminal overview + enlarged reverse counter), `DeadlinesNotesCard.tsx`, `InboxCard.tsx`, `ContestsCoursesCard.tsx`
  - `calendar/`: `WeeklyTimetable.tsx` (drag/resize 7-day grid + conflict checks)
  - `profile/`: `ProfilePage.tsx`, `ProjectsPanel.tsx`
  - `arena/`: `ArenaPage.tsx`, `FocusClockPanel.tsx`, `MentalMathPanel.tsx`, `CodeTypingPanel.tsx`, `QuantPuzzlesPanel.tsx`
  - `vault/`: `VaultPage.tsx`, `OmniReaderModal.tsx` (Markdown+KaTeX, highlighted code, CSV, JSON, PDF.js, media, sandboxed HTML)
  - `reference/`: `ReferencePage.tsx`, `GoogleConnectionsPanel.tsx` (Google Calendar, Gmail & Drive selective folder sync + Workspace settings + `.ics` + shortcuts/guide)

---

## 4. Startup Lifespan & Static SPA Serving (`v2/backend/main.py`)
- Startup resolves settings, initializes DB metadata, starts WebSocket telemetry broadcaster, and starts background watchers unless `PYTEST_CURRENT_TEST` or `OMNIDASH_DISABLE_WATCHERS=1` is active.
- Serves `v2/frontend/dist/assets` at `/assets` and handles client-side route fallbacks with `.resolve().is_relative_to(dist_root)` traversal protection, returning `404`/`405` cleanly on unmatched `/api/*` paths.
