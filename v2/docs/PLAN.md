# OmniDash v2 — Master Overhaul Plan

## 1. Overview & Strict Guardrails
OmniDash v2 (`/home/insan/omnidash/v2`) is being overhauled into a daily-driver personal productivity workspace covering Academic Timetable, War Room, Profile & Live Projects, Arena Clocks & Gamification, Vault Completeness & File Reader, and Deep Security Hardening.

### Non-Mutation Boundary (Live v1)
- **Live v1 stays 100% untouched**: `http://127.0.0.1:5000` (`omnidash.service`), `/home/insan/omnidash/data/runtime/omnidash.db`, `/home/insan/omnidash/data/runtime/*.json`, `/home/insan/omnidash/user_vault/`, and `/run/media/insan/Server1/omnidash/vault/`.
- All reads against v1 SQLite use read-only URI (`file:...?mode=ro`) or `scripts/backup_data.py --verify` (SQLite online backup API).
- v2 runtime state (`OMNIDASH_V2_DATA_DIR`) resolves to `/home/insan/omnidash/v2/data`, completely isolated from `data/runtime/`.
- Automated tests run exclusively against `omnidash_test` (`OMNIDASH_TEST_DATABASE_URL`) and `pytest` `tmp_path` directories.

---

## 2. Architecture & Isolation
- **Backend**: FastAPI + Uvicorn ASGI (`v2/backend/`), SQLAlchemy 2.x async (`asyncpg`) + sync (`psycopg`) engines, Alembic migrations (`v2/alembic/`).
- **Database**: Local PostgreSQL 16 (`postgres:16-alpine` Docker container `omnidash-postgres`, bound strictly to `127.0.0.1:5432`, persistent storage at `/home/insan/omnidash/v2/pgdata`):
  - `omnidash_v2`: v2 runtime database
  - `omnidash_test`: isolated test database
- **Secrets**: Stored in gitignored `/home/insan/omnidash/v2/.env` (`0600`), never committed or logged. Sensitive config (`email_imap_config.app_password`) is encrypted at rest using Fernet (`enc:v1:` prefix via `v2/backend/core/crypto.py`).
- **Frontend**: React 19 + TypeScript + Vite (`v2/frontend/`), self-hosted fonts and vendor assets (`public/fonts`, `public/vendor`), preserving v1's dark terminal aesthetic (`#0b0c0e` canvas, radial section tints, per-page accents, and solid `alpha = 1` popup frames over `alpha < 1` backdrops).

---

## 3. Milestone Roadmap & Status

| Milestone | Scope | Requirements | Status |
|---|---|---|---|
| **M1.1** | Verified backup, Postgres 16 provisioning (`127.0.0.1:5432`), `v2/.env`, `crypto.py`, 19-table SQLAlchemy schema + Alembic `0001_initial_schema`, idempotent SQLite+JSON ETL (`migrate_to_postgres.py`) & parity verifier (`verify_migration_parity.py`), `PLAN.md`, `DB_SCHEMA.md`, isolated migration tests | R1, R6 | **DONE** |
| **M1.2** | Runtime/test isolation (`OMNIDASH_V2_DATA_DIR`, `conftest.py`), CORS/Tailscale IP/Funnel/CSRF/CSP security middleware, admin/secret scrubbing, `serve_spa` traversal guard, `ARCHITECTURE.md`, `SECURITY.md` | R1, R6 | **DONE** |
| **M1.3** | Migrate services from SQLite/JSON to PostgreSQL, fix `timer/sessions`, `typing/stats`, `ritual/toggle`, enforce `CALENDAR_FEED_TOKEN`, port parity routers (`inbox`, `capture`, `search`, `digest`, `config`, `quote`, `puzzles`), `API_CONTRACTS.md` | R1, R4, R6 | PLANNED |
| **M2** | v1 shell & theme parity (`body[data-section]`, radial tints, `/reference`), popup contrast fix (`alpha=1` frames / `alpha<1` backdrops), categorized shortcuts w/ Show/Hide (`Ctrl+K`, `?`) | R4, R7 | PLANNED |
| **M3** | Dashboard 7-day Google Calendar-style timetable (`timetable_events` CRUD, drag-drop, resize, categories, recurring, conflict warnings) & War Room parity | R2, R6 | PLANNED |
| **M4** | Profile dual pages (`Analytics` + `Projects` w/ SSRF-safe live status polling) | R3 | PLANNED |
| **M5** | Arena 2/3 + 1/3 clock layout overhaul, Class Study timers, and unified Daily Ritual / XP / Streak gamification | R4 | PLANNED |
| **M6** | Vault CRUD, folder upload/zip download, Postgres `tsvector` content search, multi-format reader, deep security audit (`SECURITY_AUDIT.md`) & regression tests | R5, R6 | PLANNED |
| **E2E & Final** | Parallel 4-tier Playwright/API E2E suite, Tier 5 adversarial hardening, migration parity re-check, v1 non-mutation check | R1–R7 | IN_PROGRESS |

---

## 4. Synchronized Documentation Index
- `v2/docs/PLAN.md` — Master plan, isolation boundaries, and milestone tracker (this file)
- `v2/docs/DB_SCHEMA.md` — PostgreSQL 16 schema, Alembic migrations, `app_state_kv`, and ETL parity contracts
- `v2/docs/ARCHITECTURE.md` *(M1.2)* — Runtime layout, config resolution, and service/router architecture
- `v2/docs/SECURITY.md` *(M1.2)* — Perimeter, CSRF/CORS/CSP, secret handling, and Vault path safety
- `v2/docs/API_CONTRACTS.md` *(M1.3)* — REST & WebSocket endpoint contracts
- `v2/docs/SECURITY_AUDIT.md` *(M6)* — Comprehensive security audit findings and verified fixes

## 5. Isolated Test Invocation
To avoid Playwright `sync_playwright()` main-thread event loop interactions with `pytest-asyncio` / `asyncio.run`, invoke unit/integration and E2E suites separately:
- v1 suite: `/home/insan/omnidash/venv/bin/python -m pytest tests/ -v`
- v2 non-E2E suite: `/home/insan/omnidash/venv/bin/python -m pytest v2/tests/ --ignore=v2/tests/e2e -v`
- v2 E2E suite: `/home/insan/omnidash/venv/bin/python -m pytest v2/tests/e2e/ -v`
