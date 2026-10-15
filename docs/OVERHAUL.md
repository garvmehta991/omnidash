# OmniDash — Overhaul Plan (Antigravity Prompt Pack)

> **Purpose:** A phased, copy-paste prompt pack for Antigravity. Each mission is
> self-contained: goal, files, steps, constraints, verification.
> **Owner:** Garv Mehta • **Project:** `/home/insan/omnidash`
> **Generated from:** a full read-only audit of the backend, frontend JS, data
> layer, infra, docs, and tests.

---

## 0. How to use this document with Antigravity

1. **One mission at a time.** Paste a single mission's prompt block into
   Antigravity, let it finish, review the diff, then move on. Do not paste the
   whole file at once — the missions are ordered and each assumes the previous
   one landed.
2. **Respect the priority order.** `P0` items are correctness/security bugs that
   can lose data or silently do nothing. Fix those before refactors.
3. **Always keep the test suite green.** The repo has ~53 tests in `tests/`. Run
   `./venv/bin/pytest tests/` after every mission.
4. **Never break the DOM contract** (see the global constraints below) — several
   tests assert exact ids, classes, and even whitespace.
5. **Commit after each mission.** (Repo currently has **no git** — Mission 0
   fixes that first.)

### Global constraints (Antigravity must honor these in *every* mission)

```
GLOBAL CONSTRAINTS — apply to every change in this project:

1. Do NOT rename or remove these DOM hooks (asserted by tests):
   #internWarRoom, #warRoomDays, #commitmentsCounter, #checkMath, #checkProb,
   #checkCp, #checkCourse, #tableGridWrap, #courseLinksModal,
   #addDeadlineModal, #navRitualCount.
2. Preserve the exact checkbox markup adjacency (a test asserts the literal
   newline + indentation):
     <input type="checkbox" id="checkCourse" class="commitment-checkbox" onchange="handleCommitmentChange('course')">
     <span class="custom-check-box"></span>
3. No new network/CDN dependencies. The kiosk must work 100% offline.
4. Do NOT change the public HTTP paths or JSON response shapes of existing
   endpoints unless the mission explicitly says to.
5. After every change run: ./venv/bin/pytest tests/  and keep it green.
6. Prefer editing existing files over adding new ones; delete dead code rather
   than commenting it out.
7. Do not touch anything inside data/ user data values (handles, deadlines,
   courses) as part of a refactor — only the format/storage layer.
```

### Priority map (do top to bottom)

| # | Mission | Priority | Area |
| :-- | :--- | :--- | :--- |
| 0 | Repo hygiene & safety net (git, seed/runtime split) | **P0** | infra |
| 1 | Correctness & security bug fixes | **P0** | backend |
| 2 | Watcher lifecycle under Gunicorn | **P0** | backend |
| 3 | Shared backend utilities (atomic write, DB conn, IST) | P1 | backend |
| 4 | API layer: split, validate, rate-limit | P1 | backend |
| 5 | Data layer: single source of truth + migrations | P1 | data |
| 6 | Frontend `utils/` foundation | P1 | frontend |
| 7 | One ticker, one audio service, one keyboard service | P1 | frontend |
| 8 | Live sync via SSE (retire polling) | P2 | full stack |
| 9 | Infra & dev workflow (deps, lint, CI, systemd) | P2 | infra |
| 10 | Documentation synchronization | P2 | docs |
| 11 | Feature: Command palette (Ctrl/Cmd+K) | P2 | frontend |
| 12 | Feature: Focus analytics heatmap | P2 | full stack |
| 13 | Feature: Spaced-repetition puzzle engine | P3 | full stack |
| 14 | Feature: Interview Gauntlet mode | P3 | frontend |
| 15 | Feature: Vault full-text search (SQLite FTS5) | P3 | full stack |
| 16 | Feature: PWA + offline shell | P3 | frontend |
| 17 | Feature: Push notifications to phone (ntfy) | P3 | full stack |

---

## Mission 0 — Repo hygiene & safety net  *(P0)*

**Why:** There is currently **no `.git` directory** — the project is not
version-controlled, so any bug fix is irreversible. The `.gitignore` also
matches nothing real (`user_vault/drive/*` does not exist; the real folder is
`user_vault/Class Work/`), and runtime state sits loose in `data/`.

**Files:** `.gitignore`, `data/` (layout only), new `data/seed/` + `data/runtime/`,
new `scripts/migrate_data_layout.py` (optional), `.env.example`

```
GOAL: Put the project under version control with a correct ignore file, and
separate read-only seed data from mutable runtime state, WITHOUT touching user
data values.

STEPS:
1. Run `git init` and create a baseline commit AFTER step 3, so the first
   commit does not include runtime state.
2. Rewrite .gitignore so it actually excludes:
   - Runtime/user state: data/omnidash.db*, data/*_cache.json,
     data/contests_cache.json, data/config.json, data/courses.json,
     data/deadlines.json, data/ritual_history.json, data/timer_sessions.json,
     data/typing/stats.json
   - The personal vault: user_vault/Class Work/**  (keep the .md syllabi)
   - venv/, .commandcode/, __pycache__/, *.log, .env
   Correct the dead rules (user_vault/drive/* and welcome_vault_guide.md do not
   exist).
3. Introduce a seed/runtime split:
   - data/seed/   -> quant_puzzles.json, typing/snippets.json,
                     typing/decision_lab.json, typing/complexity_explorables.json
                     (read-only fixtures, committed)
   - data/runtime/-> the DB, caches, config.json, user state (gitignored)
   Update backend/core/config.py paths to the new locations. Provide a one-time
   move script that relocates existing files and is safe to re-run.
4. Add a LICENSE file (MIT) to back the README badge.
5. Add a first .env.example entry documenting OMNIDASH_ADMIN_PASSWORD.

CONSTRAINTS: Do not delete or rewrite any user data values. The app must still
start and pass tests after the path change (create empty defaults if a runtime
file is missing).

VERIFY:
- `git status` shows no runtime DB, no caches, no personal vault files staged.
- `./venv/bin/pytest tests/` green.
- App boots: `python app.py` then GET / returns 200.
```

---

## Mission 1 — Correctness & security bug fixes  *(P0)*

**Why:** Several real bugs: leaked DB connections, a race on a live dict, a
blocking refresh endpoint, a hardcoded admin password, and click-id collisions.

**Files:** `backend/services/db.py`, `api/v1/api.py`, `backend/core/config.py`,
`backend/services/typing.py`, `backend/factory.py`

```
GOAL: Fix the correctness and security bugs listed below. One focused change
per bug; do not refactor surrounding code.

BUG A — SQLite connections never close.
  backend/services/db.py:20 get_db_connection() is used in 15 places as
  `with get_db_connection() as conn:` but that only commits; it never closes.
  Add a @contextmanager `db_conn()` that yields the connection and closes it in
  finally, and migrate all call sites to it. Keep PRAGMAs centralized.

BUG B — Live-dict iteration race.
  api/v1/api.py:360 and :434 do jsonify(cf_cache) while the background poller
  mutates cf_cache in place -> RuntimeError / torn JSON. Use the existing
  copy-under-lock get_cf_stats() helper instead.

BUG C — Blocking refresh endpoint.
  api/v1/api.py:401 POST /api/refresh-cf calls fetch synchronously and joins up
  to 2s on a 10-30s fetch, blocking a worker thread. Make it async: kick the
  fetch thread and return HTTP 202 with {"status":"accepted"}. Update the
  frontend callers to poll GET /api/cf-stats afterwards (do not change the
  response shape of GET /api/cf-stats).

BUG D — Hardcoded admin password.
  backend/core/config.py:56 ADMIN_PASSWORD defaults to "quant2027"; compared
  with `==` in backend/services/typing.py:104. Require the env var (fail fast
  if unset in production), store/compare a hash with
  werkzeug.security.check_password_hash + hmac.compare_digest.

BUG E — Deadline id collisions.
  api/v1/api.py:492 builds id as f"dl-{int(time.time()*1000)}" -> PK conflict
  under concurrent POSTs -> unhandled 500. Use uuid4 hex.

BUG F — Default-allow IP filter.
  backend/factory.py:23 returns True when remote_addr is falsy. Change to
  default-DENY: an unparsable/empty address is rejected.

CONSTRAINTS: No API path changes; GET endpoints keep their JSON shape. Do not
alter the Tailscale allow-list ranges.

VERIFY:
- ./venv/bin/pytest tests/ green.
- Add a small test that opening N connections does not raise and that a second
  rapid POST /api/refresh-cf returns 202 without blocking.
- Confirm no `with get_db_connection(` call sites remain.
```

---

## Mission 2 — Background watcher lifecycle  *(P0)*

**Why:** The CF and contest pollers are started inside `create_app()`, but
`gunicorn.conf.py` sets `preload_app = True` (and the systemd unit adds
`--preload`). So watchers start in the master process, die on fork, and the
`_worker_started` flags prevent any worker from restarting them — **the pollers
never run in production.**

**Files:** `backend/factory.py`, `backend/services/codeforces.py`,
`backend/services/contests.py`, `gunicorn.conf.py`, `omnidash.service`

```
GOAL: Make background watchers run exactly once in the deployed process, and
stop starting threads as a side effect of create_app().

STEPS:
1. Add explicit start_watchers()/stop_watchers() functions (or a small daemon
   registry) instead of starting threads inside create_app().
2. In gunicorn.conf.py post_fork(server, worker), call start_watchers() only
   for worker index 0 when workers > 1, or for the single worker when
   workers == 1 (current default). Guarantee no double-start.
3. Remove the CLI `--preload` duplication from omnidash.service (config already
   sets preload_app = True) OR set preload_app=False — pick one and be
   consistent. Document the choice in a comment.
4. Lower CF polling pressure: add a requests.Session with retry/backoff, use an
   incremental fetch (from=<last submission>) instead of count=10000 every 45s,
   and raise the interval to 300s.

CONSTRAINTS: Keep create_app() import-safe (no thread spawn at import). Tests
must still be able to build the app without starting watchers.

VERIFY:
- Start gunicorn, hit GET /api/status twice 60s apart, confirm the contest/CF
  "last_updated" timestamps advance (proving the watcher runs).
- ./venv/bin/pytest tests/ green.
```

---

## Mission 3 — Shared backend utilities  *(P1)*

**Why:** There are 5+ hand-rolled atomic JSON writers (only one uses `fsync`; two
are not atomic at all), 4 duplicate definitions of `IST`, and inconsistent
cache implementations.

**Files:** new `backend/core/io.py`, new `backend/core/timeutil.py`,
new `backend/core/cache.py`; then `backend/services/config.py`,
`codeforces.py`, `contests.py`, `puzzles.py`, `timer.py`, `typing.py`,
`vault.py`, `models/timetable.py`

```
GOAL: Introduce three small shared utilities and migrate all duplicate
implementations to them. No behavior change beyond atomicity fixes.

STEP 1 — backend/core/io.py
  atomic_write_json(path, data): tmp file in same dir -> flush -> os.fsync ->
  os.replace. Migrate: config.py::_atomic_json_dump, and the save_* helpers in
  codeforces.py, puzzles.py, timer.py, typing.py. FIX the two non-atomic writers
  (contests.py:49-55 and typing.py:161) to use it.

STEP 2 — backend/core/timeutil.py
  Export IST (timezone.utc+5:30), now_ist(), format_duration(), iso helpers.
  Replace the 4 local IST definitions (config.py:19, codeforces.py:20,
  contests.py:16, puzzles.py:20) with imports.

STEP 3 — backend/core/cache.py
  A tiny TTL cache (get/set/invalidate, lock-guarded, per-key fetched_at).
  Migrate the ad-hoc _cached_* globals in vault.py, puzzles.py, typing.py and
  the hardcoded 300s caches in codeforces.py to it. Keep observable behavior.

CONSTRAINTS: Do not change function names that are imported elsewhere unless
you update every caller. Keep public service exports working.

VERIFY:
- ./venv/bin/pytest tests/ green.
- grep shows zero remaining definitions of IST other than timeutil.
- Corrupt one JSON cache by hand; confirm the loader logs a warning and falls
  back (after Mission 6 logging) rather than raising.
```

---

## Mission 4 — API layer: split, validate, rate-limit  *(P1)*

**Why:** `api/v1/api.py` is a 563-line module holding ~50 routes; every handler
does `request.get_json() or {}` with string defaults; there is no request
validation, no rate limiting, and no CSRF on mutating routes.

**Files:** `api/v1/api.py` → new `api/v1/routes/{vitals,ritual,timer,puzzles,
typing,vault,deadlines,courses,config,profiles}.py`; new `api/v1/schemas.py`;
`backend/factory.py`

```
GOAL: Split the API into per-domain blueprints and add request validation +
basic rate limiting, without changing any existing URL or response shape.

STEPS:
1. Split api/v1/api.py into domain blueprints under api/v1/routes/. The
   aggregate api_bp must register them with the SAME url_prefix so every
   existing path is byte-identical. /api and /api/v1 must both keep working.
2. Add api/v1/schemas.py with lightweight validation helpers (or Pydantic if
   you add the dep) for: deadlines (title, course, due_date ISO), timer
   duration_ms (>0, upper bound), typing snippet fields, vault paths. Return
   400 with {"status":"error","message":...} on invalid input.
3. Add rate limiting (Flask-Limiter or a tiny in-memory limiter) on:
   POST /api/typing/add-snippet (admin password verify) and POST /api/refresh-cf.
4. Remove the unused import get_cf_stats (api.py:15) and the unused `total`
   variable (api.py:264), and drop the duplicate manual gzip/ETag path
   (api.py:264-281) — the after_request hook in factory.py already gzips.

CONSTRAINTS: Zero URL changes. Zero response-shape changes for success paths.
The puzzles ETag behavior must remain.

VERIFY:
- ./venv/bin/pytest tests/ green (it asserts many exact paths/payloads).
- curl each moved endpoint under both /api and /api/v1 -> identical results.
```

---

## Mission 5 — Data layer: single source of truth  *(P1)*

**Why:** Courses, deadlines, timer sessions and ritual status are written to
**both** SQLite and JSON and re-synced by mtime — a double source of truth that
drifts. `ritual_history.json` and `timer_sessions.json` are stale and never
updated. There is no schema versioning and no WAL checkpointing.

**Files:** `backend/services/db.py`, `backend/services/config.py`,
`backend/services/timer.py`, `backend/services/typing.py`,
`backend/core/config.py`, `tests/*`

```
GOAL: Make SQLite the single source of truth for mutable structured data. JSON
becomes an optional read-only export. Add schema versioning.

STEPS:
1. Remove the JSON dual-write + mtime re-sync for courses and deadlines
   (config.py). SQLite only. If a JSON export is desired, generate it on demand
   (a /api/export endpoint), never as an input.
2. Fix timer persistence: add_timer_session writes only SQLite while
   save_timer_sessions writes only JSON -> the JSON mirror is stale. Drop the
   JSON mirror; SQLite is authoritative.
3. Remove ritual_history.json entirely (never written, never read at runtime;
   db.py only reads it in the one-time migration). Update tests that reference
   it.
4. Add PRAGMA user_version and a numbered migration list in db.py; convert the
   ad-hoc `ALTER TABLE deadlines ADD COLUMN completed_at` into migration #1.
   Delete the hardcoded '2026-09-27' seed write from init_db.
5. Add PRAGMA wal_checkpoint(TRUNCATE) on a low-frequency timer or on shutdown.
6. Replace the broad `except Exception: return defaults` in loaders with a
   logged warning + explicit fallback so corruption is visible.

CONSTRAINTS: Existing user data in the DB must be preserved. Tests currently
touch live data files — migrate them to a tmp_path fixture DB as part of this
mission (monkeypatch settings paths).

VERIFY:
- ./venv/bin/pytest tests/ green, and the suite no longer modifies data/*.
- Delete data/runtime/*.json caches; app still loads (empty states).
- PRAGMA user_version returns the expected number after init.
```

---

## Mission 6 — Frontend `utils/` foundation  *(P1)*

**Why:** No shared fetch wrapper (~30 raw `fetch` sites), `escapeHtml` is
duplicated 3×, `formatBytes` once, two KaTeX configs, and localStorage uses four
different key prefixes with no schema version.

**Files:** new `frontend/static/js/utils/{api,storage,dom,time,keys,bus}.js`;
templates to load them; then `app.js`, `global-timer.js`, `vault.js`,
`modules/arena-*.js`

```
GOAL: Create a small utils/ layer and migrate call sites to it. Behavior must
not change except where noted (escaping).

STEP 1 — utils/api.js
  api.get/post/put/del(url, body) -> parsed JSON, throws ApiError on !res.ok,
  has a timeout via AbortController. Replace the ~30 raw fetch sites.

STEP 2 — utils/storage.js
  A key registry with ONE namespace `omnidash:` and a `version` field, plus a
  safe JSON get/set. Migrate: kiosk_global_timer_state, kiosk_timer_sessions_
  backup_v1, kiosk_drive_view_mode, commitments_*, garv_arena_type_v2,
  garv_arena_math_v2, garv_arena_math_tool_v3, mastered_puzzle_ids,
  omnidash_puzzle_seq_idx. Write a one-time migration that reads old keys and
  re-saves under the new scheme, then deletes the old ones.

STEP 3 — utils/dom.js
  Export escapeHtml (single copy), formatBytes, on(root, selector, event, fn)
  delegated helper, and renderMath(el) (single KaTeX config). Replace the 3
  escapeHtml copies and 2 KaTeX configs.

STEP 4 — utils/time.js
  IST date + formatDuration(ms, style). Replace app.js getISTDate, global-timer
  formatDigital/formatStopwatch, app.js countdown formatting.

STEP 5 — Fix the XSS/broken-render bugs while migrating:
  - vault.js: escape file.size_str/file.mtime (currently raw).
  - arena-typing.js:444-463: stop rebuilding chars via raw innerHTML; build
    spans once and toggle classes, using textContent per char (C++ <, >, &).

STEP 6 — utils/bus.js
  Formalize the existing kiosk-timer-* CustomEvent pattern as a tiny typed bus.

CONSTRAINTS: Keep all window-exposed function names that templates call via
inline onclick (or migrate those templates to data-action in the same
mission). No CDN.
```

---

## Mission 7 — One ticker, one audio, one keyboard  *(P1)*

**Why:** ~5 independent timer engines, a 100ms hot loop that re-reads
localStorage 10×/s, two AudioContexts with volume systems that don't affect
each other, and **seven** global `keydown` listeners with conflicting Escape/
Space behavior (including a Zetamac double-start bug).

**Files:** `frontend/static/js/global-timer.js`, `app.js`, `modules/arena-*.js`,
`vault.js`, new `utils/ticker.js`, `utils/audio.js`, `utils/keys.js`

```
GOAL: Consolidate time, audio, and keyboard into three services. Fix the bugs
this exposes.

STEP 1 — utils/ticker.js
  One rAF-driven ticker gated on document.hidden, with 1Hz bucket memoization.
  Migrate: app.js clock (1349), vitals (1351), CF (1353), deadline countdowns
  (784), intern countdown (1088); global-timer 100ms loop (874); arena-zetamac
  1s (411); arena-typing 250ms (536). Render only when the formatted value
  changes.

STEP 2 — utils/audio.js
  One AudioContext, volume/muted persisted in storage, used by GlobalTimer and
  arena-audio. Delete the duplicate playBeep/playAlertChime in global-timer.js
  and the separate context in arena-audio.js.

STEP 3 — utils/keys.js
  A registry {keys, scope, priority, when, handler} with one global listener.
  Migrate all seven listeners (global-timer:1053, app.js:1193, vault.js:785,
  arena-timer:177, arena-zetamac:798, arena-typing:479/513, arena-zen:65).
  Resolve:
  - Escape has 3 different meanings on the arena page -> scope them
    (modal > zen > timer > blur).
  - Zetamac result Enter/Space double-start (arena-zen:101-107 vs
    arena-zetamac:798) -> single owner.
  - Typing Tab-restart vs zen Tab -> scope.

STEP 4 — Fix remaining timer bugs:
  - arena-zetamac.js:405-418 orphaned interval (cleared after session replaced)
    and non-idempotent finishSession -> guard with `if (currentSession.active)`.
  - global-timer.js:401-459 getCalculatedTime() has side effects (audio + POST)
    called from a render path -> split pure compute() from onElapsed().
  - global-timer deleteSession/clearAll return true on failed DELETE -> return
    the real result.
  - Generate the help modal + shortcut docs from the keys registry so they
    can't drift.

CONSTRAINTS: Preserve the kiosk-timer-* event contract consumed by
arena-timer.js. Keep single-key nav shortcuts working.

VERIFY:
- Manual: arena tab switch does not leave a hidden Zetamac interval running.
- Manual: Escape behavior is predictable on each page.
- ./venv/bin/pytest tests/ green.
```

---

## Mission 8 — Live sync via SSE  *(P2)*

**Why:** The client polls vitals (3s), CF (20s), deadlines (30s) and runs a
300s silent sync — but the server already owns freshness (CF daemon + contest
cache). One event stream collapses all of it.

**Files:** new `api/v1/routes/stream.py`, `backend/factory.py`,
`frontend/static/js/utils/bus.js`, `app.js`

```
GOAL: Add GET /api/stream (Server-Sent Events) broadcasting vitals, cf-stats,
contests and ritual updates. Client subscribes once; polling loops become a
slow fallback used only while the tab is hidden.

STEPS:
1. Implement /api/stream using Flask's streaming response. Emit named events
   (event: vitals|cftstats|contests|ritual) with JSON data. Push on change,
   plus a keepalive comment every 15s.
2. Source data from the existing watchers/caches (do not create new daemons).
3. Client: open one EventSource in app.js, dispatch to the existing bus, and
   remove/relax the 3s/20s/30s intervals. Keep a 60s fallback poll gated on
   document.hidden for when SSE drops.
4. Handle reconnect (EventSource auto-reconnects) and a first-paint initial
   fetch so the UI is correct before the first event.

CONSTRAINTS: SSE must work through the Tailscale/local-only bind (no extra
proxy). Endpoint returns 200 with text/event-stream. Do not break the existing
JSON endpoints (they remain for the fallback).

VERIFY:
- Browser devtools shows one open EventSource and live-updating values with the
  polling intervals disabled.
- Kill the server: client reconnects and recovers.
```

---

## Mission 9 — Infra & dev workflow  *(P2)*

**Why:** `requirements.txt` is missing `pytest` and `psutil` (so a clean install
can't run tests or import vitals), there is no CI, no linter/formatter/type
check, no `.env` loading, and the systemd unit is unhardened.

**Files:** `requirements.txt`, new `requirements-dev.txt`, new `pyproject.toml`,
new `.github/workflows/ci.yml`, new `.pre-commit-config.yaml`, `omnidash.service`,
`wsgi.py`/`app.py`, `.env.example`

```
GOAL: Make the project reproducible, lintable, and safely deployed.

STEPS:
1. requirements.txt: audit and add actually-used runtime deps. requirements-dev.txt:
   pytest, pytest-cov, ruff, mypy. Confirm every import in backend/ is satisfied.
2. Actually load env: call load_dotenv() at startup (or remove the dependency).
   Fail fast in production if OMNIDASH_ADMIN_PASSWORD is unset. Remove the
   "quant2027" default (see Mission 1).
3. Add pyproject.toml (ruff + black/isort config, mypy config), a
   .pre-commit-config.yaml, and a Makefile (make run|test|lint|fmt|check).
4. Add GitHub Actions CI: ruff check + mypy + pytest --cov on push/PR.
5. Deduplicate entrypoints: keep wsgi.py for prod and make app.py a thin dev
   runner (or a `from wsgi import app` re-export). Do not ship two identical
   entry files.
6. Harden omnidash.service: EnvironmentFile, harden flags (NoNewPrivileges,
   PrivateTmp, ProtectSystem=strict, ProtectHome=read-only, ReadWritePaths for
   data/ and user_vault/), Restart=on-failure, StandardOutput=journal. Remove
   the duplicate --preload.
7. Add a real GET /healthz and use it in scripts/launch_kiosk.sh instead of
   polling /api/v1/status.

CONSTRAINTS: Do not change app behavior; this mission is packaging.

VERIFY:
- Fresh venv: pip install -r requirements.txt && pip install -r
  requirements-dev.txt && pytest  -> green.
- ruff check . and mypy backend pass (or are cleanly configured).
- systemd-analyze verify omnidash.service passes.
```

---

## Mission 10 — Documentation synchronization  *(P2)*

**Why:** Docs describe a system that does not exist (wrong versions, non-existent
files/routes, wrong test counts, wrong function names), which will mislead
Antigravity on every future task.

**Files:** `docs/CODEBASE_INDEX.md`, `docs/UI_SPECIFICATION.md`, `README.md`

```
GOAL: Make the docs match reality. Delete claims about things that don't exist;
do not invent new ones.

FIX (verify each against the code before editing):
- versions: Flask 3.1.3, Gunicorn 26.2.0, requests 2.34.2, no psutil dependency
  (vitals reads /proc directly and reports no disk metric).
- gunicorn: dynamic loopback/Tailscale bind, workers=1, threads=6.
- service: no ExecStartPre; matches the real omnidash.service.
- remove non-existent files: backend/app.py, backend/core/db.py,
  frontend/templates/puzzles.html (it's a route redirect, not a file),
  test_dashboard.py, analytics.html, drive.html, doc_viewer.html.
- remove non-existent routes: /api/v1/puzzles/<id>/mastery, /api/v1/profile/sync,
  /api/v1/vault/list, /api/v1/vault/preview, and the wrong PUT toggle.
- fix function names: _atomic_json_dump (not atomic_write_json).
- test count: use the real number (run pytest --collect-only -q).
- README: fix the "52/53/11 tests" inconsistencies and the directory tree.
- UI_SPECIFICATION: point at tests/ and the real DOM-id contract.

CONSTRAINTS: Keep the docs' structure. Add a short "Last verified: <date>" line
at the top of each.

VERIFY: every file/route/version mentioned in docs exists (grep the codebase).
```

---

## Mission 11 — Feature: Command palette  *(P2)*

**Why:** The app is already keyboard-first. A palette turns navigation into one
keystroke and is a natural fit for a "mission control" kiosk.

**Files:** new `frontend/templates/partials/command_palette.html`, new
`frontend/static/js/modules/command-palette.js`, `components.css`, `utils/keys.js`

```
GOAL: Add a Ctrl/Cmd+K command palette.

STEPS:
1. Partial with an overlay input + results list (reuse the od-panel + modal
   styles; do not invent new tokens).
2. Sources (offline only): navigate to Dashboard/Profile/Arena/Vault/Reference,
   switch Arena tabs, jump to a course link, open a specific puzzle, open a
   vault file, toggle Zen, start/stop the focus timer.
3. Fuzzy filter, ↑/↓/Enter/Esc, focus trap. Register through utils/keys.js
   (scope 'global', high priority) so it plays nice with the other shortcuts.
4. Show a `kbd` hint in the nav.

CONSTRAINTS: No network. Must not break existing single-key shortcuts.
```

---

## Mission 12 — Feature: Focus analytics heatmap  *(P2)*

**Why:** `timer_sessions` is already persisted but never visualized.

**Files:** `backend/services/timer.py` (aggregate helper), `api/v1/routes/`
(new summary route), `frontend/templates/profile.html`, `profile.css`, new
`frontend/static/js/modules/focus-heatmap.js`

```
GOAL: A GitHub-style focus-minutes heatmap (last 365 days) plus weekly totals
on the Profile page, built from existing timer sessions.

STEPS:
1. Backend: add GET /api/timer/summary?range=365d returning per-day totals
   (minutes, session count) aggregated from SQLite.
2. Frontend: render an SVG/CSS grid heatmap with a token-based color scale
   (single accent, opacity steps — no new decorative hues), a legend, tooltips,
   and "focus minutes this week" + streak.
3. Cache the aggregate; refresh with the SSE stream.

CONSTRAINTS: Reuse existing tokens; keep it readable at kiosk distance.
```

---

## Mission 13 — Feature: Spaced-repetition puzzle engine  *(P3)*

**Why:** `mastered_puzzle_ids` already tracks solved puzzles, but selection is
random. A real review queue makes the 315 puzzles actually stick.

**Files:** `frontend/static/js/modules/arena-puzzles.js`, `utils/storage.js`,
optionally `api/v1/routes/puzzles.py`

```
GOAL: Turn puzzle selection into an SM-2 spaced-repetition queue.

STEPS:
1. Store per-puzzle {ease, interval, due, reps} in the versioned storage layer.
2. "Today's review" mode: show due puzzles first; Easy/Good/Hard buttons update
   the schedule; fall back to new puzzles when the queue is empty.
3. Keep the existing filter/browse UI; add a "Due today: N" badge.
4. (Optional) persist the schedule server-side so it syncs across devices.

CONSTRAINTS: Offline-first; do not break the existing mastery toggle.
```

---

## Mission 14 — Feature: Interview Gauntlet  *(P3)*

**Why:** The three drills (Zetamac, puzzle, typing) are separate. A timed
combined gauntlet is a much better prerehearsal for Day-1 screens.

**Files:** new `frontend/static/js/modules/arena-gauntlet.js`,
`templates/arena.html`, `arena_nav.html`

```
GOAL: A single timed mode chaining Zetamac -> a random puzzle -> a typing
sprint, producing one composite score and a result card.

STEPS:
1. New Arena tab "Gauntlet". Sequence stages with a shared timer and progress.
2. Score = weighted zetamac-score + puzzle-solved + typing-WPM.
3. Result card: per-stage breakdown, PB, and a share string for the vault.
4. Gate stage transitions through utils/keys.js so Space/Enter don't double-fire.

CONSTRAINTS: Reuse existing drill engines via their public APIs; do not fork
their logic.
```

---

## Mission 15 — Feature: Vault full-text search  *(P3)*

**Why:** 812 study files with only a client-side filename filter.

**Files:** `backend/services/db.py` (FTS5 table), `backend/services/vault.py`,
new `api/v1/routes/search.py`, `vault.js`

```
GOAL: Instant offline full-text search over vault markdown/notes and puzzles.

STEPS:
1. Add a SQLite FTS5 virtual table; index markdown/text files (skip PDFs or
   extract text at index time). Re-index incrementally on file mtime change.
2. GET /api/search?q=&scope=vault|puzzles returning ranked snippets (title +
   highlighted match).
3. Wire into the vault search box and the command palette (Mission 11).

CONSTRAINTS: Must degrade gracefully if FTS5 is unavailable (fall back to
filename match). Offline only.
```

---

## Mission 16 — Feature: PWA + offline shell  *(P3)*

**Why:** The README promises a 100% offline kiosk, but fonts and assets aren't
fully local and there's no installable app.

**Files:** `frontend/static/manifest.json`, new `frontend/static/sw.js`,
templates, `factory.py` (route for manifest)

```
GOAL: Make OmniDash installable and resilient offline.

STEPS:
1. manifest.json (name, icons from logo.svg, display: standalone, theme color
   from a token).
2. Service worker: cache the app shell (HTML, CSS, JS, fonts, vendor/). Network-
   first for /api/*, cache-first for static assets. Version the cache.
3. Ensure fonts are self-hosted (see the separate UI overhaul) so the shell is
   truly offline.
4. Register the SW; add an "Install" affordance on Reference.

CONSTRAINTS: Never cache API responses as the source of truth (staleness).
```

---

## Mission 17 — Feature: Push notifications to your phone  *(P3)*

**Why:** The kiosk sees what matters but only when you're in front of it. Push
deadline/contest alerts to your phone over your existing Tailscale.

**Files:** new `backend/services/notify.py`, watcher hooks in `contests.py`,
`config.py`, `.env.example`

```
GOAL: Send a push when (a) an event/deadline is <24h away, (b) a tracked
competition is about to start, (c) an accepted Codeforces submission lands.

STEPS:
1. notify.py posts to an ntfy topic (URL + topic from env). No new hosted
   dependency; must be optional and no-op when unset.
2. Trigger from the existing background watchers with de-duplication (do not
   re-notify the same item).
3. Add a settings field to enable/disable per category.

CONSTRAINTS: Network call is best-effort and non-blocking (fire-and-forget
thread). Never block a request or the watcher loop.
```

---

## Final verification checklist (run after the last mission)

```
[ ] ./venv/bin/pytest tests/  -> green, and tests no longer mutate data/.
[ ] Fresh venv: pip install -r requirements.txt && -r requirements-dev.txt works.
[ ] ruff check .  and  mypy backend  pass.
[ ] grep -rn "with get_db_connection("  -> no results.
[ ] grep -rn "quant2027"  -> no results.
[ ] grep -rn "fonts.googleapis" frontend/  -> no results.
[ ] git status  -> no runtime DB/caches/personal vault staged.
[ ] Gunicorn run: watchers advance timestamps; /healthz returns 200.
[ ] Browser: one EventSource open; no 3s/20s/300s polling loops.
[ ] All pages load at 1440px and iPad width; keyboard nav intact.
[ ] Docs (README, CODEBASE_INDEX, UI_SPECIFICATION) match the code.
```

---

*End of overhaul plan. Execute top to bottom; keep the test suite green after
every mission.*
