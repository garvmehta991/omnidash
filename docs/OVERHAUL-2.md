# OmniDash — Fix, Optimize, Declutter & New Features (Antigravity Prompt Pack)

> Follow-up to the completed overhaul. The 18 missions landed, but the refactor
> introduced several runtime breakages, plus there is leftover clutter and a few
> genuinely new things worth building.
> Paste ONE mission at a time into Antigravity.

**The headline bug:** the clock "not visible" is a symptom, not the cause.
`frontend/static/js/app.js` has an unmatched `}` (introduced in the 95–137
refactor), so the **entire file fails to parse** — the whole dashboard page JS is
dead (clock stuck at `--:--:--`, date "Loading", greeting "Calibrating…",
timetable/deadlines/contests/CF stats all frozen). Fixing that one block
restores the dashboard.

### Global constraints (paste with every mission)
```
CONSTRAINTS:
1. Do NOT rename/remove test-asserted DOM hooks: #internWarRoom, #warRoomDays,
   #commitmentsCounter, #checkMath, #checkProb, #checkCp, #checkCourse,
   #tableGridWrap, #courseLinksModal, #addDeadlineModal, #navRitualCount, plus
   the exact #checkCourse -> .custom-check-box adjacency.
2. Offline only: no new CDN/network dependencies.
3. Run after every change: ./venv/bin/pytest tests/  -> must stay green.
4. After editing ANY .js file, run: node --check <file>  -> must print nothing.
5. Delete dead code; don't comment it out.
```

### Priority order
| # | Mission | Prio |
| :-- | :--- | :--- |
| A1 | Restore `app.js` (unmatched brace) | **P0** |
| A2 | Fix arena module load failures (duplicate `escapeHtml`) | **P0** |
| A3 | Fix command palette + shared-API contract bugs | **P0** |
| B1 | SSE worker-thread safety + watcher heuristic | P1 |
| B2 | API 500-hardening (bad bodies / bad search fallback) | P1 |
| B3 | Delete dead backend code + `clist` leftovers | P1 |
| C1 | Clutter sweep (temp files, caches, orphan assets/scripts) | P1 |
| C2 | Consolidate frontend duplicates + IIFE-wrap arena modules | P2 |
| D1 | Phone access + installable PWA (HTTPS path) | P2 |
| D2 | Docs truth pass | P2 |
| E1 | Feature: calendar feed (.ics) for phone | P3 |
| E2 | Feature: course attendance tracker | P3 |
| E3 | Feature: weekly digest + phone quick-capture | P3 |

---

## Mission A1 — Restore `frontend/static/js/app.js`  *(P0)*

**Why:** A stray `}` after `updateClock` and a missing `}` in
`silentBackgroundSync` break the whole file. This is what makes "time not
visible."

```
GOAL: Repair the mangled block in frontend/static/js/app.js (around lines
95-140) so the file parses, and re-establish correct scope for the two functions.

CURRENT (broken):
    if (reloadTimerElem) {
      ...
    }
  }  if (secondsUntilReload <= 0) {          <- stray } closes updateClock early
      secondsUntilReload = PAGE_RELOAD_INTERVAL;
      silentBackgroundSync();
    }
  }

  function silentBackgroundSync() {
    fetch("/api/deadlines") ... .catch(() => {});
                                              <- MISSING closing brace here
  function updateContestsDisplay(data) { ... }

  fetch("/api/contests") .then(updateContestsDisplay).catch(() => {});
  }

REQUIRED SHAPE (inside the IIFE):
    if (reloadTimerElem) {
      const rm = Math.floor(secondsUntilReload / 60);
      const rs = pad(secondsUntilReload % 60);
      reloadTimerElem.textContent = `${rm}:${rs}`;
    }

    if (secondsUntilReload <= 0) {
      secondsUntilReload = PAGE_RELOAD_INTERVAL;
      silentBackgroundSync();
    }
  }

  function silentBackgroundSync() {
    fetch("/api/deadlines")
      .then((r) => r.json())
      .then((dls) => { if (Array.isArray(dls)) renderDeadlines(dls); })
      .catch(() => {});

    fetch("/api/contests")
      .then((r) => r.json())
      .then(updateContestsDisplay)
      .catch(() => {});
  }

  function updateContestsDisplay(data) { ...unchanged body... }

STEPS:
1. Make the edit above. Ensure updateContestsDisplay and silentBackgroundSync are
   top-level within the IIFE (so the SSE handler at ~line 1435 can call
   updateContestsDisplay without a ReferenceError).
2. Remove the stray blank lines at ~1149-1152 and the leftover "removed code"
   artifacts while here.
3. node --check frontend/static/js/app.js  -> must print nothing.

VERIFY: reload / in the browser; the clock ticks, date + greeting render, the
timetable highlights the current slot, and contests/deadlines populate. Console
shows no SyntaxError. Then run the test suite.
```

---

## Mission A2 — Fix arena modules that fail to load  *(P0)*

**Why:** `arena-typing.js:87` and `arena-puzzles.js:369` both declare a
top-level `const escapeHtml` in classic (non-module) scripts sharing one global
lexical scope. The second file throws
`SyntaxError: Identifier 'escapeHtml' has already been declared` and **never
executes**, killing the entire Puzzles tab (and its inline handlers).

```
GOAL: Remove the global-scope collisions so every arena module executes.

STEPS:
1. Delete the local `const escapeHtml` in frontend/static/js/modules/arena-typing.js
   (~:87) and frontend/static/js/modules/arena-puzzles.js (~:369). Use the shared
   helper from utils/dom.js instead (the canonical single copy).
2. Do the same for vault.js:1152 (third local copy) — use the shared helper.
3. Scan all frontend/static/js/modules/*.js and vault.js for other top-level
   `const`/`let`/`function` names that collide across files (tabBtns, views,
   allPuzzles, currentVolume, etc.). This is the root cause; the durable fix is
   Mission C2 (IIFE wrapping). At minimum, ensure no duplicate top-level names.
4. node --check every modules/*.js file.

VERIFY: open /arena, switch to the Puzzles tab — puzzles render, filters/search/
next/prev/mastery buttons work. Console: no SyntaxError, no "…is not defined".
```

---

## Mission A3 — Fix command palette + shared-API contract bugs  *(P0)*

**Why:** The new palette and heatmap call APIs with the wrong shape, and the
palette passes the wrong tab ids.

```
GOAL: Fix three concrete defects so the new features actually work.

DEFECT 1 — wrong arena tab ids.
  frontend/static/js/modules/command-palette.js (~:55,69,83,97) calls
  window.switchArenaTab('timer'|'zetamac'|'typing'|'puzzles'), but
  modules/arena-nav.js matches 'timer-view'|'zetamac-view'|'typing-view'|
  'puzzles-view'. Passing 'timer' deactivates every tab -> blank arena.
  Fix: pass the correct -view ids, or make switchArenaTab accept both.

DEFECT 2 — wrong API response shape.
  utils/api.js returns the parsed body directly (no {data} wrapper), but
  modules/command-palette.js (~:217) and modules/focus-heatmap.js (~:156) read
  res.data. Fix: read the body directly (res.summary, res.courses, ...).

DEFECT 3 — missing stream event.
  modules/focus-heatmap.js (~:184) subscribes to bus 'stream:timersummary',
  but app.js's initEventStream only emits stream:vitals/cfstats/contests/ritual.
  Either emit stream:timersummary when timer summary changes, or have the
  heatmap re-fetch on stream:ritual/stream:vitals.

VERIFY: Ctrl+K -> choosing an Arena tab switches correctly. Profile heatmap
shows data. No console errors.
```

---

## Mission B1 — SSE worker safety + watcher heuristic  *(P1)*

**Why:** The SSE endpoint (`api/v1/routes/stream.py`) holds one gthread worker
(threads=6) per open connection in an infinite loop and polls SQLite every 1s —
a handful of clients can exhaust the pool. Also `gunicorn.conf.py:~77` decides
"worker 0" via an age heuristic that breaks when `GUNICORN_WORKERS > 1`.

```
GOAL: Make SSE safe under the thread pool and make watcher startup robust.

STEPS:
1. stream.py: detect client disconnect (via request.environ / a socket check or
   the Werkzeug stream close) and exit the generator. Add a bounded client cap;
   if exceeded, return 503 rather than block a worker. Reduce internal polling
   cost (coalesce, or sleep on a shared condition/Event woken by the watchers
   instead of a 1s SQLite poll).
2. gunicorn.conf.py: replace the worker-index heuristic with a reliable
   `worker.age`-independent check, or start watchers from a `when_ready`/on-first-
   use guard. Ensure exactly one watcher set under any worker count.
3. Log (don't silently swallow) init_db failures in post_fork.

VERIFY: open 8 simultaneous EventSource connections and confirm the app still
serves normal requests; kill a client and confirm the worker is released.
```

---

## Mission B2 — API 500-hardening  *(P1)*

**Why:** Several handlers do `request.get_json() or {}` then `.get(...)`, so a
non-dict JSON body (array/string) raises `AttributeError` → 500. Non-string
typing fields (`{"code":123}`) reach `.replace()` → 500. The search LIKE
fallback runs outside its try, so a missing FTS5 table → 500.

```
GOAL: No endpoint returns 500 on malformed input; return 400 with a JSON error.

STEPS:
1. In every mutating route handler (api/v1/routes/vault.py, profiles.py,
   deadlines.py, timer.py, typing.py, courses.py, config.py), validate
   `isinstance(data, dict)` and required field types before use. Reuse
   api/v1/schemas.py helpers.
2. Coerce/validate typing snippet fields to str before add_typing_snippet.
3. Wrap the search LIKE fallback (api/.../search.py) and the /search/reindex
   route in try/except -> 200 with an empty result or 400, never 500.

VERIFY: POST a JSON array body and a `{"code":123}` to the affected endpoints;
all return 4xx with a JSON message, no 500.
```

---

## Mission B3 — Delete dead backend code + leftovers  *(P1)*

**Why:** The refactor left superseded functions, unused imports, and the removed
`clist` feature still referenced everywhere.

```
GOAL: Remove dead code (verified zero call sites) and the clist leftovers.

DELETE:
- backend/services/db.py:39 get_db_connection() (superseded by db_conn) and its
  export in services/__init__.py.
- services/timer.py:127 save_timer_sessions() + export.
- services/config.py:144 export_data_json().
- db.py:53 SCHEMA_VERSION (unused) — or wire it into run_migrations.
- core/timeutil.py now_ist_str/now_ist_iso; core/cache.py get_with_meta/
  get_fetched_at.
- clist references: services/config.py:29-30, contests.py:32,270,338,
  api/v1/routes/vitals.py:53, .env.example:12-15, and strip clist_* keys from
  data/runtime/config.json.
- config.py:21 _atomic_json_dump (1-line wrapper over io.atomic_write_json) —
  inline it.
- Redundant double conn.commit() calls in db.py add/delete/clear helpers
  (db_conn already commits).
- Unused imports across services/*.py and views/pages.py (verified): settings,
  USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT, Response, os, json, threading where
  unused. Move contests.py's import block BELOW the module docstring (it
  currently shadows the docstring).
- services/__init__.py: add get_timer_summary to __all__; drop contest_lock/
  contest_cache from exports if only used internally.

VERIFY: grep shows no references to the deleted names; ./venv/bin/python -m
compileall -q backend api and pytest both pass.
```

---

## Mission C1 — Clutter sweep  *(P1)*

**Why:** Leftover temp files, cache dirs not ignored, orphaned font assets, and
one-off scripts.

```
GOAL: Remove junk and fix the ignore file.

STEPS:
1. Add to .gitignore: .mypy_cache/, .ruff_cache/ (currently untracked noise).
2. Delete the ~15 leftover data/.tmp_*.json files (interrupted atomic writes).
3. Delete the 6 orphaned frontend/static/fonts/orbitron-*.woff2 (no @font-face,
   no reference) — or add Orbitron @font-face if intended. Also fix README:55
   which claims Orbitron is self-hosted.
4. Move the one-off scripts scripts/ingest_pdf.py, scripts/ingest_quant_puzzles.py,
   scripts/migrate_data_layout.py into scripts/archive/ (they are not part of
   runtime). If kept runnable, retarget their output from scripts/quant_puzzles.json
   to data/seed/quant_puzzles.json.
5. Reconcile the legacy duplicate data files at data/ root (config.json,
   courses.json, deadlines.json, timer_sessions.json, quant_puzzles.json,
   *_cache.json, omnidash.db) that duplicate data/runtime/* and data/seed/*.
   Confirm which are symlinks vs copies and remove drift.

VERIFY: `git status` shows no unexpected files; app still boots and tests pass.
```

---

## Mission C2 — Frontend consolidation  *(P2)*

**Why:** The arena modules were extracted from one file but lost their IIFE
wrapper, leaking globals and colliding (see A2). Duplicate ritual/checkbox
helpers live in both app.js and global-timer.js.

```
GOAL: Stop global-scope leakage and duplicate definitions.

STEPS:
1. Wrap every file in modules/arena-*.js in `(function(){ ... })();` and
   explicitly export only what the templates call via inline handlers
   (window.X = X). This prevents future collisions structurally.
2. Remove the duplicate ritual/alias function definitions: app.js:~1318-1341 vs
   global-timer.js:~235-308 (openDailyRitualTray / closeDailyRitualTray /
   toggleDailyRitualTray + *Sidebar aliases). Keep ONE definition (global-timer)
   and delete the other.
3. De-duplicate the SVG-checkbox injector now present in both app.js and
   global-timer.js.
4. Make sw.js's global-timer.js precache path correct (/static/js/global-timer.js,
   not modules/).
5. Enable ruff F401/E722 (currently ignored in pyproject.toml) once B3 has
   cleared them, so dead imports can't creep back.

VERIFY: node --check all JS; arena + dashboard behave; tests green.
```

---

## Mission D1 — Phone access + installable PWA  *(P2)*

**Why (answers your phone question):** The dashboard already works on your phone
over Tailscale — open **`http://<tailscale-ip>:5000/`** (get the IP with
`tailscale ip -4`; e.g. `http://100.x.y.z:5000/`) with Tailscale installed on the
phone. But over plain **HTTP the browser refuses to register a service worker**
(non-secure context), so it can't be "installed" like an app yet. To get the
installable/offline PWA, serve it over **HTTPS** via Tailscale `serve` (with a
cert), then "Add to Home Screen."

```
GOAL: Make OmniDash reachable and installable from the phone.

STEPS:
1. Document + bind the phone path: ensure gunicorn binds the Tailscale IP
   (already does), and update user_vault/SYSTEMS_TRACK_OVERVIEW.md which cites a
   Funnel https://dashboard.tail11e35e.ts.net/ URL that the IP filter 403s —
   replace with the private :5000 URL or the tailscale-serve URL.
2. Add HTTPS via Tailscale: provide a small setup script using
   `tailscale serve --bg 5000` (or `tailscale cert` + reverse proxy) so the
   phone gets a secure origin -> service worker + install prompt work.
3. Complete the PWA for phones:
   - Add icon-192.png, icon-512.png, a maskable PNG, and apple-touch-icon.png
     (generate from logo.svg).
   - In head_meta.html add <link rel="apple-touch-icon"> and
     <meta name="apple-mobile-web-app-capable" content="yes"> +
     apple-mobile-web-app-status-bar-style.
   - Fix manifest.json icons to point at the real PNGs with proper sizes/purpose.
4. Fix the service worker shell: add the @import'd CSS modules and the per-page
   JS to SHELL_URLS, and derive the precache version from ASSET_VERSION instead
   of a hardcoded ?v=2.7.

VERIFY: on the phone (HTTPS origin) Chrome/Safari shows "Add to Home Screen";
launched app opens standalone; airplane-mode reload still renders a styled shell.
```

---

## Mission D2 — Docs truth pass  *(P2)*

```
GOAL: Make docs match the code (they drifted badly again).

FIX (verify each against code first):
- docs/CODEBASE_INDEX.md: remove non-existent api/v1/routes/cf.py and endpoints
  /api/v1/vault/view, /api/v1/puzzles/toggle-mastery, /api/v1/timer/sessions/clear;
  correct names RAW_TIMETABLE->RAW_SCHEDULE, SEED_DATA_DIR/RUNTIME_DATA_DIR->
  SEED_DIR/RUNTIME_DIR, remove parse_iso_or_none(); fix test counts.
- README.md: remove the "dual-writes to JSON backup" claim (no longer true) and
  fix the Orbitron/fonts claims.
- Add "Last verified: <date>" to the top of each doc.

VERIFY: every file/route/version mentioned exists (grep the codebase).
```

---

## Mission E1 — Feature: calendar feed (.ics) for phone  *(P3)*

**Why:** The single biggest phone win. Subscribe your phone's calendar to your
deadlines + contests, and they show up natively with reminders.

```
GOAL: Serve GET /api/calendar.ics (RFC 5545) with all deadlines and upcoming
contests as VEVENTs (with VALARM reminders). Include a stable UID per item so
phone calendars de-dupe on refresh. Add a "Subscribe" link on Reference.
Optionally protect with a token query param.
```

---

## Mission E2 — Feature: course attendance tracker  *(P3)*

```
GOAL: Track attendance per course from the timetable and warn near the 75% cut.

STEPS:
1. Log "attended" per timetable slot (a tap on the current class).
2. Aggregate per course in SQLite; show % + "classes you can still miss" on the
   dashboard/profile.
3. ntfy alert when a course drops near 75%.
```

---

## Mission E3 — Feature: weekly digest + phone quick-capture  *(P3)*

```
GOAL: (a) A Sunday ntfy summary (XP gained, streak, focus minutes, solved,
upcoming week). (b) POST /api/quick-capture so you can add a deadline/note from
the phone home-screen shortcut in one line.
```

---

## Final verification checklist
```
[ ] node --check passes for EVERY frontend/static/js file (esp. app.js).
[ ] / dashboard: clock ticks, date + greeting render, timetable/deadlines/
    contests/CF all populate. No console SyntaxError.
[ ] /arena: all tabs incl. Puzzles load and work; Ctrl+K arena commands switch.
[ ] /profile: focus heatmap renders.
[ ] ./venv/bin/pytest tests/ green; compileall passes.
[ ] Phone: http://<tailscale-ip>:5000/ loads; over HTTPS the PWA installs.
[ ] git status clean of temp/cache junk; docs consistent.
```
