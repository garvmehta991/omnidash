# OmniDash v2 — PostgreSQL 16 Schema & Migration Specification

## 1. Database Topology & Lifecycle
- **Container**: `omnidash-postgres` (`postgres:16-alpine`), bound strictly to `127.0.0.1:5432`, persistent volume `/home/insan/omnidash/v2/pgdata`.
- **Databases** (owned by `omnidash`):
  - `omnidash_v2` — v2 runtime database (`OMNIDASH_V2_DATABASE_URL`)
  - `omnidash_test` — isolated pytest database (`OMNIDASH_TEST_DATABASE_URL`)
- **Engine Layer (`v2/backend/db/engine.py`)**:
  - Dynamically resolves `OMNIDASH_V2_DATABASE_URL` (`os.environ` first, then `OMNIDASH_V2_ENV_FILE` or `/home/insan/omnidash/v2/.env`).
  - Normalizes URLs to `postgresql+asyncpg://` (async) or `postgresql+psycopg://` (sync).
  - Exports `get_async_engine`, `get_session_factory`, `get_db`, `get_sync_engine`, `run_sync_db`, `dispose_engines`, `async_dispose_engines`.
  - Uses `NullPool` when `PYTEST_CURRENT_TEST` is set and caches async engines per `(url, running_loop_id)`.
- **Migrations (`v2/alembic/`)**:
  - Config: `v2/alembic.ini` (`alembic -c v2/alembic.ini upgrade head`).
  - Initial revision: `0001_initial_schema` (`v2/alembic/versions/0001_initial_schema.py`), defining all 19 tables below.
- **Legacy Compatibility**: `v2/backend/db/database.py` remains intact during M1.1 for existing code/tests until M1.2/M1.3 completes the service cutover.

---

## 2. Migrated SQLite Tables (14 Tables)

All epoch millisecond/second columns use `BIGINT` (`BigInteger`) to avoid 32-bit integer overflow (e.g. 13-digit ms epoch `1790595341427`).

| # | Table | Primary Key | Key Columns & Types | Constraints & Indexes |
|---|---|---|---|---|
| 1 | `timer_sessions` | `id TEXT` | `label TEXT NOT NULL`, `duration_ms BIGINT NOT NULL`, `timestamp BIGINT NOT NULL`, v2 extensions: `mode TEXT DEFAULT 'focus'`, `course_code TEXT`, `ritual_category TEXT`, `laps_json JSONB DEFAULT '[]'`, `xp_awarded INT DEFAULT 0`, `started_at TIMESTAMPTZ`, `completed_at TIMESTAMPTZ` | `idx_timer_timestamp (timestamp DESC)`, `idx_timer_mode (mode)`, `idx_timer_course_code (course_code)` |
| 2 | `deadlines` | `id TEXT` | `title TEXT NOT NULL`, `course TEXT`, `due_date TEXT NOT NULL`, `completed BOOLEAN DEFAULT false`, `completed_at TEXT` | `idx_deadlines_order (completed ASC, due_date ASC)` |
| 3 | `courses` | `code TEXT` | `name TEXT NOT NULL`, `url TEXT NOT NULL`, `base_attended INT DEFAULT 0`, `base_missed INT DEFAULT 0` | PK on `code` |
| 4 | `course_attendance` | `id TEXT` | `course_code TEXT NOT NULL`, `date TEXT NOT NULL`, `slot_id TEXT NOT NULL`, `status TEXT DEFAULT 'attended'`, `notes TEXT DEFAULT ''`, `timestamp BIGINT NOT NULL` | `UNIQUE(course_code, date, slot_id)`, `idx_attendance_course`, `idx_attendance_date (date DESC)` |
| 5 | `ritual_history` | `date TEXT` | `math BOOLEAN`, `prob BOOLEAN`, `cp BOOLEAN`, `course BOOLEAN`, `completed BOOLEAN`, `updated_at TEXT NOT NULL` | `idx_ritual_date (date DESC)` |
| 6 | `system_config` | `key TEXT` | `value JSONB`, `updated_at TIMESTAMPTZ DEFAULT now()` | `email_imap_config.app_password` stored as `enc:v1:<fernet>` |
| 7 | `inbox_items` | `id TEXT` | `msg_id TEXT UNIQUE NOT NULL`, `subject TEXT NOT NULL`, `sender TEXT`, `snippet TEXT`, `guessed_date TEXT`, `course TEXT`, `status TEXT DEFAULT 'pending'`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`, `body TEXT`, `category TEXT DEFAULT 'academic'`, `confidence TEXT DEFAULT 'medium'`, `html_body TEXT`, `attachments JSONB DEFAULT '[]'` | `UNIQUE(msg_id)`, `idx_inbox_items_status (status, created_at DESC)` |
| 8 | `inbox_tokens` | `id TEXT` | `access_token TEXT NOT NULL`, `refresh_token TEXT`, `token_expiry TEXT`, `scopes TEXT`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL` | PK on `id` |
| 9 | `mastered_puzzles` | `puzzle_id TEXT` | `title TEXT DEFAULT ''`, `mastered_at TEXT NOT NULL`, `timestamp BIGINT NOT NULL` | `idx_mastered_puzzles_ts (timestamp DESC)` |
| 10 | `daily_quotes_history` | `date TEXT` | `text TEXT NOT NULL`, `author TEXT NOT NULL`, `source TEXT NOT NULL`, `timestamp BIGINT NOT NULL` | `idx_quotes_history_ts (timestamp DESC)` |
| 11 | `quick_notes` | `id TEXT` | `content TEXT NOT NULL`, `created_at TEXT NOT NULL`, `timestamp BIGINT NOT NULL` | `idx_quick_notes_ts (timestamp DESC)` |
| 12 | `pending_vault_ops` | `id BIGINT IDENTITY` | `operation TEXT NOT NULL`, `rel_path TEXT NOT NULL`, `content BYTEA`, `target_rel_path TEXT`, `created_at TEXT NOT NULL`, `status TEXT DEFAULT 'pending'`, `retry_count INT DEFAULT 0`, `last_error TEXT` | `idx_pending_vault_status (status)`, identity sequence reset after ETL |
| 13 | `vault_search_docs` *(from `vault_fts`)* | `id BIGINT IDENTITY` | `path TEXT UNIQUE NOT NULL`, `title TEXT NOT NULL`, `scope TEXT NOT NULL`, `content TEXT NOT NULL`, `mtime DOUBLE`, `indexed_at DOUBLE`, `search_vector TSVECTOR GENERATED ALWAYS AS (...) STORED` | Uses immutable 2-arg `to_tsvector('english', ...)` (`title` weight A, `content` weight B); `idx_vault_search_docs_scope`, GIN `idx_vault_search_docs_tsv` |
| 14 | `vault_fts_meta` | `path TEXT` | `mtime DOUBLE NOT NULL`, `indexed_at DOUBLE NOT NULL` | Tracks vault file mtimes + `'__puzzles_file__'` sentinel |

---

## 3. Runtime JSON Store (`app_state_kv`, Table #15)

| Key | Source File | Description |
|---|---|---|
| `math_mastery` | `data/runtime/math_mastery.json` | Mental math mastery state across 6 modes (`easy`, `tables12`, `zetamac_*`) |
| `typing_stats` | `data/runtime/typing/stats.json` | Typing best WPM, run totals, per-snippet PBs, completed IDs, history |
| `app_config` | `data/runtime/config.json` | User profile/handles, targets, refresh interval, and vault path config |

*(Superseded legacy JSON files `courses.json`, `deadlines.json`, and `timer_sessions.json` are intentionally excluded so deleted/stale records are not resurrected over authoritative SQLite tables.)*

---

## 4. v2 Feature Tables (M3–M6, Tables #16–#19)

| # | Table | Primary Key | Purpose & Key Columns | Constraints & Indexes |
|---|---|---|---|---|
| 16 | `timetable_events` | `id TEXT` | M3 7-day weekly timetable (`title`, `course_code`, `category`, `color`, `day_of_week`, `event_date`, `start_minutes`, `end_minutes`, `is_recurring`, `recurrence_rule`, `location`, `instructor`, `notes`, `created_at`, `updated_at`) | Check constraints on `start_minutes` `[0, 1440)`, `end_minutes > start_minutes` `<= 1440`, `day_of_week` `[0, 6]`; indexes `(day_of_week, start_minutes)` and `(event_date, start_minutes)` |
| 17 | `projects` | `id TEXT` | M4 Profile Projects tab (`name`, `description`, `url`, `health_url`, `category`, `tech_stack` JSONB, `display_order`, `is_pinned`, `last_status`, `last_status_code`, `last_latency_ms`, `last_checked_at`, `last_error`, `created_at`, `updated_at`) | PK on `id` |
| 18 | `arena_xp_ledger` | `id BIGINT IDENTITY` | M5 unified Arena/Ritual/Timer XP event log (`source`, `source_ref_id`, `xp_delta`, `reason`, `metadata_json` JSONB, `created_at`) | `idx_arena_xp_created_at (created_at DESC)`, `idx_arena_xp_source` |
| 19 | `arena_profile_stats` | `id TEXT DEFAULT 'default'` | M5 unified XP/level/streak summary (`xp_total`, `level`, `streak_days`, `longest_streak`, `last_active_date`, `stats_json` JSONB, `updated_at`) | PK on `id` |

---

## 5. Secrets & Idempotent ETL / Parity Verification
- **Encryption (`v2/backend/core/crypto.py`)**: Uses `cryptography.fernet.Fernet` with prefix `enc:v1:`. `encrypt_secret()` never double-encrypts values already prefixed with `enc:v1:`; `decrypt_secret()` passes through unprefixed legacy plaintext and raises `ValueError` on tampered `enc:v1:` payloads.
- **ETL (`v2/scripts/migrate_to_postgres.py`)**: Opens SQLite strictly via `file:...?mode=ro`, executes PostgreSQL `INSERT ... ON CONFLICT DO UPDATE`, preserves existing valid `enc:v1:` ciphertext for `email_imap_config.app_password`, resets `pending_vault_ops` & `vault_search_docs` identity sequences, and supports `--dry-run`.
- **Parity (`v2/scripts/verify_migration_parity.py`)**: Verifies exact row counts and field-by-field values for all 14 SQLite tables (including non-null `vault_search_docs.search_vector`), decrypts `email_imap_config.app_password` in memory without logging it, and verifies all 3 `app_state_kv` keys. Exits `0` on full parity, `1` on any discrepancy.
