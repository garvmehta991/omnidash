# OmniDash v2 — Restartable Master Checklist (`v2/docs/MASTER_PLAN.md`)

> **Live v1 Boundary:** Never modify `http://127.0.0.1:5000`, `backend/`, `api/`, `frontend/`, `data/runtime/*`, `user_vault/`, or `/run/media/insan/Server1/omnidash/vault/`.
> **Resume Rule:** After interruption, inspect the first `[ ]` checkbox below and resume from that micro-task immediately.

## Milestone 1: Foundation, PostgreSQL 16 & API Parity
- [x] **M1.1** — Pre-migration backup, PostgreSQL 16 (`omnidash-postgres`), 20-table Alembic `0001_initial_schema`, idempotent ETL & `15/15` parity verification (`DB_SCHEMA.md`)
- [x] **M1.2** — Runtime/test isolation (`v2/data/`), `SecurityPerimeterMiddleware` (CORS/Tailnet IP/Funnel/CSRF/CSP/50MB cap/SPA traversal), encrypted secret helpers (`ARCHITECTURE.md`, `SECURITY.md`)
- [x] **M1.3a** — Verify PG cutover (`database.py`, `services/db.py`, `search.py`, `gamification.py`, `inbox.py`, `config.py`, `math.py`, `typing.py`), fix `ritual/toggle` + `/calendar.ics` token + `arena.py` contract compatibility + parity routers (`parity.py`), publish `v2/docs/API_CONTRACTS.md`.
  - **Gate:** `pytest tests/ -q` (`137 passed`) + `pytest v2/tests/ --ignore=v2/tests/e2e -v` (`39 passed`) + `M1.3a API SMOKE CHECK: ALL PASSED!`

## Milestone 2: UI/UX Alignment, Popup Contrast & Categorized Shortcuts
- [x] **M2a** (`ui-designer`) — Local assets in `v2/frontend/index.html` (zero CDN), remove opaque `#root > div` wrapper (`App.tsx`), `body[data-section]` + radial tints (`components.css`, `dashboard.css`, `profile.css`), `.od-panel` modal contrast fix (`alpha=1` frames / `alpha<1` backdrops), `/reference` (`ReferenceView.tsx`).
- [x] **M2b** (`lead-dev`) — `SELECT` guard in `keyregistry.ts`, `Alt+1..4` / `?` / `#liveStatusPill` / live `.nav-ritual-count` + tray in `Header.tsx`, categorized `Show`/`Hide` toggles in `CommandPalette.tsx` (`Ctrl+K`) and `#globalHelpModal` (`ShortcutsModal.tsx`).
  - **Gate:** `npx tsc --noEmit && npm run build` ✅, `test_f7_popups_visuals.py`: `6/7 PASSED` (`01,02,04,05,06,07`; `03` completes alongside `WarRoom`/`Projects`/`Vault` modals in M3/M4/M6).

## Milestone 3: Dashboard 7-Day Timetable & War Room Parity
- [x] **M3a** (`backend-db`) — `v2/backend/routers/timetable.py` + mount in `main.py` (`GET /api/v2/timetable?week_start=`, `POST/PATCH/DELETE /api/v2/timetable/events`, `POST /api/v2/timetable/check-conflict`, recurrence & overlap detection).
- [x] **M3b** (`lead-dev` + `ui-designer`) — `v2/frontend/src/components/calendar/WeeklyTimetable.tsx` integrated into `#section-timetable` (7-day Mon–Sun grid, CRUD modal, drag-drop, resize, category colors, recurring toggle, conflict warnings).
- [x] **M3c** (`lead-dev`) — War Room parity in `WarRoom.tsx`: dynamic countdown target, Inbox list + sanitized DOMPurify preview + IMAP config, Contests filters/badges/`+ Event`, deadline countdowns, editable Course Links (zero raw `alert()`).
  - **Gate:** `npm run build` + `pytest v2/tests/e2e/tier1/test_f1_timetable.py v2/tests/e2e/tier1/test_f2_warroom.py -v`

## Milestone 4: Profile Dual Pages (`Analytics` & `Projects`)
- [x] **M4a** (`backend-db` + `security-auditor`) — `v2/backend/routers/projects.py` + mount (`GET/POST/PATCH/DELETE /api/v2/projects`, `POST /api/v2/projects/check-status`, `POST /api/v2/projects/{id}/check-status`) with strict SSRF protection (blocking `:5000`, `:5432`, `169.254.169.254`, `::1`, RFC1918; allowing test probe ports only via `OMNIDASH_PROJECT_PROBE_ALLOW_PORTS`).
- [x] **M4b** (`lead-dev` + `ui-designer`) — Dual `.od-tabs` (`Analytics | Projects`) on `/profile` (`ProfileAnalytics.tsx`, `ProjectsPanel.tsx`, `profile.css`), remove hardcoded `904`/`106`/`3554` fallbacks, live XP/level/streak display, Projects CRUD modal, live status pills & `Visit ↗` links.
  - **Gate:** `npm run build` + `pytest v2/tests/e2e/tier1/test_f3_profile_analytics.py v2/tests/e2e/tier1/test_f4_profile_projects.py -v`

## Milestone 5: Arena Overhaul — All Clocks, Class Study & Unified Gamification
- [x] **M5a** (`lead-dev` + `ui-designer`) — Count-up `Stopwatch` in `timer_lock.ts`, Class Study selector + `Finish & Save` + per-session `Delete` + IST `?period=day|week|month|all` + `body.zen-mode-active` (`Z`/`Esc`) preserving 2/3+1/3 clock layout in `ArenaView.tsx` & `arena.css`.
- [x] **M5b** (`lead-dev`) — Wire Mental Math completion/reset, Typing snippets/stats, Puzzles catalog + local KaTeX + `Mark Mastered`, and live header `.nav-ritual-count` & `.level-progression-panel` sync.
  - **Gate:** `npm run build` + `pytest v2/tests/e2e/tier1/test_f5_arena_clocks.py v2/tests/e2e/tier1/test_f6_arena_gamification.py -v`

## Milestone 6: Vault Completeness, File Reader & Deep Security Audit
- [x] **M6a** (`backend-db` + `security-auditor`) — Fix Vault security gaps (`path=.` root-wipe, symlink `is_relative_to`, dotfiles/extensionless/50MB, `.trash`) in `storage.py`/`vault.py`; add `upload-folder` (zip-slip safe), `download-folder` (streaming safe `.zip`), `mkdir`, `rename`, `move`, `batch-delete`, `search`, `search/reindex`, `status`, `heartbeat` in `routers/vault.py`.
- [x] **M6b** (`lead-dev` + `ui-designer`) — `VaultView.tsx` Grid/List, breadcrumbs, CRUD actions, folder upload/download, FTS search UI + `OmniReader.tsx` (Markdown+KaTeX+DOMPurify, `hljs` code, CSV/JSON tables, images, local PDF.js canvas + cMaps, sandboxed HTML iframe, audio/video). (`test_f8`: `8/8 PASSED`, `test_f9`: `7/7 PASSED`)
- [x] **M6c** (`security-auditor`) — Deep v2 backend + frontend security audit, remediate all 9 findings, update `v2/docs/SECURITY_AUDIT.md`, pass security regression suite. (`77/77` unit+audit+FastAPI passed, `test_f10`: `8/8 PASSED`)
  - **Gate:** `npm run build` + `pytest v2/tests/test_security*.py v2/tests/e2e/tier1/test_f8_vault_crud_search.py v2/tests/e2e/tier1/test_f9_vault_reader.py v2/tests/e2e/tier1/test_f10_security.py -v` ✅

## Milestone 7: Full Acceptance, Migration Parity & Live v1 Integrity Gate
- [x] **M7a** — Full `tests/` (`137 passed`), `v2/tests/ --ignore=v2/tests/e2e` (`93 passed`), `v2/tests/e2e/tier1` (`77 passed`), `v2/tests/e2e/tier2` (`70 passed`).
- [x] **M7b** — `verify_migration_parity.py` (`PARITY CHECK PASSED (0 mismatches)` across all 15 tables), live `:5000` untouched & `200 OK` verification, synced `v2/docs/{MASTER_PLAN,SECURITY_AUDIT}.md`, created `walkthrough.md` artifact.
