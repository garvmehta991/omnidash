# OmniDash — Master Rebuild Plan (Prompt Pack + Design & Architecture Brief)

> Whole-project replan. Deliverable for Antigravity to execute mission-by-mission.
> Single user (me). Not a portfolio, not shared — every feature must earn its
> place by removing friction from my day.

---

## PART I — PHILOSOPHY (the north star)

OmniDash exists for one reason: **stop spending time on logistics**. No hunting
through email for an event, no hopping between five websites to check a contest,
a rating, a deadline, a study file. One place, always open (kiosk at the desk,
phone in the pocket), fast, quiet, and complete.

Principles that decide every trade-off:
1. **Minimalism is the feature.** If a screen doesn't reduce friction, it's gone.
   Fewer boxes, fewer labels, fewer clicks. Emptiness is allowed.
2. **One source of truth per fact.** SQLite for mutable data; JSON only as
   read-only seed. localStorage is a cache, never the record.
3. **No dead code, no ghost features.** If it isn't wired end-to-end, delete it.
4. **It must feel calm and professional** — a tool, not a toy. Consistent
   spacing, one accent system, no rainbow, no decoration.
5. **Mobile is first-class.** I use it from my phone; every page and every
   button row must be genuinely usable on a small screen.
6. **Offline / local-first.** No CDN, no external runtime dependency except
   optional integrations (Gmail, ntfy, CP APIs) that degrade gracefully.

---

## PART II — LOCKED DECISIONS (from the interview)

| Topic | Decision |
| :--- | :--- |
| Visual language | **Linear/Vercel clean minimal** for chrome + **refined terminal/mono** for data; **Monkeytype** for the typing area |
| Typography | Inter for UI chrome; **JetBrains Mono for all numerals/data/code** |
| Section wayfinding | **Keep 4 per-section hues**, muted, **wayfinding-chrome only** (nav active, page accent, active tab) — never on data/status |
| Status colors | keep semantic ok/amber/red/blue, reserved strictly for status |
| Remove | Gauntlet feature+page, ritual course-links *editor*, attendance tracker, mobile section nav + mobile day feed, in-day rotating quotes, **spaced-repetition reviews**, roadmap/concepts doc feature |
| Keep + improve | Daily quote (external API, new per day), XP/level bar (redesign), Reference page (slim + repurpose), focus heatmap (redesign), profile platform cards (keep as shortcuts, remove filler tags), contests panel, ritual tray |
| Keep (overhaul features) | SSE live sync, PWA/offline, ntfy push, weekly digest, command palette, calendar .ics feed, phone quick-capture |
| Ritual "Coursework" | replace broken editor trigger with **clickable per-course links** |
| Naming | **short kebab-case** file names (puzzles.js, math.js, typing.js, timer.js, …) |
| Tests | keep coverage, **de-brittle** (drop CSS-string / exact-HTML assertions) |
| Email connector | **Gmail read-only OAuth**, dashboard **Inbox panel + one-tap save**; full Google Cloud setup included |
| Vault storage | relocate to **external drive**, **mount check + clear offline state**, and **keep the old HDD awake** |

**Assumption to confirm:** the external drive is unlocked by the OS (LUKS/VeraCrypt)
before the app sees the mount, so OmniDash stores no password — it only points at
the mount path and detects presence. (Say the word if you want the app to handle
the unlock instead.)

---

## PART III — DESIGN SYSTEM SPEC (the target look)

Rebuild `frontend/static/css/modules/tokens.css` + `components.css` around this,
then refactor every page onto it.

**Surfaces (clean, calm — no nested boxes)**
```
--bg:        #0b0c0e;   --surface:   #111214;   --surface-2: #17191c;
--line:      #23262b;   --line-hi:   #363b42;
--text:      #e7e9ee;   --text-dim:  #9aa1ab;   --text-faint: #6b7280;
```
Rule: **one surface + one hairline per element.** Remove the box-inside-box
(borders on `.od-panel`, `.od-panel--quiet`, `.od-cell` simultaneously). Depth
comes from surface tone + spacing, not stacked borders.

**Status (semantic, unchanged meaning)**
```
--ok #3fb950  --warn #d29922  --danger #f85149  --info #58a6ff
```

**Section hues (wayfinding ONLY — muted to sit in the clean palette)**
```
--sec-dashboard #b98cf0;  --sec-profile #6ea8fe;  --sec-arena #e0a45e;  --sec-vault #eab308;
```
Applied only to: active nav item, the page's accent rule, active tab underline.

**Spacing & shape**
```
--space: 4 8 12 16 24 32 48;
--r-control 6px;  --r-panel 10px;  --r-tag 4px;   (tiered, never uniform)
```
**Controls:** one button system — height 32px, radius 6px; `.btn--primary`
(single accent solid, **one per view**), `.btn` (outline), `.btn--ghost`. Kill
mismatched pill/button sizes across arena/puzzles/math.

**Typography:** Inter (UI) + JetBrains Mono (data). No decorative fonts
(delete Orbitron/VT323/Share Tech Mono). No tiny 11px prose labels — min 12px,
bump contrast so dim text passes AA on `--bg`.

**Motion:** ≤120ms ease; respect `prefers-reduced-motion`; visible focus rings
(`:focus-visible`), never `outline:none`.

---

## PART IV — THE MISSION PROMPT PACK

### Global constraints (paste with EVERY mission)
```
CONSTRAINTS:
1. Do NOT rename/remove test-asserted DOM hooks unless this mission says to:
   #internWarRoom, #warRoomDays, #commitmentsCounter, #checkMath, #checkProb,
   #checkCp, #checkCourse, #tableGridWrap, #courseLinksModal, #addDeadlineModal,
   #navRitualCount, #dailyRitualTray, #ritualTrayCounter, #ritualToggleBtn,
   #dailyQuoteText/#dailyQuoteAuthor, #focusHeatmapSection/#focusHeatmapGrid,
   #heatmapScrollWrap, #profileSyncBtn, level-progression-panel.
2. Preserve the exact `<input id="checkCourse" ...>\n<span class="custom-check-box">`
   adjacency string.
3. Offline only: no new CDN. Self-host everything.
4. After any .js edit run `node --check <file>` (must print nothing).
5. After every change run `./venv/bin/pytest tests/` (keep green).
6. Single user — no auth/roles/sharing UI needed.
7. One surface + one hairline per element; one primary button per view.
8. Delete dead code; never comment it out.
```

### Order at a glance
| Phase | Missions | Prio |
| :-- | :--- | :--- |
| 0 — Stop the bleeding | 0.1 app.js · 0.2 arena collisions · 0.3 zen + palette + api bugs · 0.4 puzzle dup + reset | **P0** |
| 1 — Cuts & rename | 1.1 remove features · 1.2 kebab-case rename · 1.3 de-brittle tests · 1.4 dead-code/roadmap purge | **P0** |
| 2 — Design reset | 2.1 tokens+components · 2.2 kill boxes · 2.3 section hues + nav | **P0** |
| 3 — Page rebuilds | 3.1 dashboard · 3.2 timer · 3.3 math(+zen) · 3.4 typing(monkeytype) · 3.5 puzzles · 3.6 profile · 3.7 reference · 3.8 vault | **P1** |
| 4 — Mobile | 4.1 responsive pass every page | **P1** |
| 5 — Drive | 5.1 relocate vault + mount check + keep-awake | **P1** |
| 6 — Email | 6.1 Gmail OAuth service · 6.2 Inbox panel + save | **P2** |
| 7 — Data integrity | 7.1 stable puzzle IDs + storage migration + server SoT | **P2** |
| 8 — Polish kept features | 8.1 SSE/PWA/ntfy/digest · 8.2 palette/calendar/quick-capture · 8.3 pro practices | **P2** |

---

### PHASE 0 — Stop the bleeding (P0)

**0.1 — Restore `app.js`.** It fails to parse (stray `}` after `updateClock` +
`silentBackgroundSync` missing its close) → the whole dashboard page JS is dead
(clock/date/timetable/contests frozen). Fix the 95–140 block; ensure
`updateContestsDisplay` is top-level (the SSE handler calls it). `node --check`.

**0.2 — Arena modules fail to load.** `arena-typing.js:87` and
`arena-puzzles.js:369` both declare top-level `const escapeHtml` in classic
scripts → the second throws and never runs (Puzzles tab dead). Remove the local
copies; use `utils/dom.js`. Also fix the sw.js precache path for global-timer.js.

**0.3 — Zen + palette + API bugs.**
- Zen bug: `arena-zen.js:26-32` force-clicks the Timer tab for math/puzzles.
  Replace with a per-tab zen class (`zen-math`, `zen-puzzles`) — see Phase 3.
- Palette: `command-palette.js` passes `'timer'` not `'timer-view'` → blank
  arena; and reads `res.data` while `api.js` returns the body directly.
- `focus-heatmap.js` subscribes to a `stream:timersummary` event nobody emits.

**0.4 — Puzzle bugs.**
- Duplicate categoriser: `arena.html:537,551` native `<select>`s carry class
  `visually-hidden-select` which **has no CSS**, so the native dropdown AND the
  injected pill both render. Define it (`display:none`) or drop the native selects.
- Data resets: `storage.js:18-19,84-98` deletes the raw keys
  (`mastered_puzzle_ids`, `omnidash_puzzle_seq_idx`) that `arena-puzzles.js`
  still reads. Fix in Phase 7 (stable IDs + storage migration); here, at minimum
  stop the migration from deleting keys still in use.

---

### PHASE 1 — Cuts & rename (P0)

**1.1 — Remove features (delete markup + JS + CSS + backend where dead):**
- **Gauntlet**: delete `modules/arena-gauntlet.js`, its arena tab/view, CSS, and
  the integrations that reference it in `arena.html`/`arena_nav.html`.
- **Ritual course-links editor → clickable links**: in `ritual_tray.html:54-61`
  delete the broken button (`openCourseLinks` is undefined); render a small list
  of `<a href="{url}">{code}</a>` per course (fetch `/api/courses` in the tray, or
  pass `courses` to all pages). Skip courses with empty url.
- **Attendance tracker**: remove profile attendance card + `quickLogAttendance`
  JS + backing route/service.
- **Mobile section nav + day feed**: remove `index.html:134-145,181-193`,
  `app.js` `renderMobileDayFeed`/`setupMobileSectionNav`/`setupMobileDaySelector`
  and the resize wiring, plus the orphan CSS (`dashboard.css:1570-1583`,
  `responsive.css:21-52`). (Test-safe — nothing asserts them.)
- **In-day rotating quotes**: keep one quote/day from an external API (with
  offline fallback); remove the 4×/day rotation + dynamic greeting variants.
- **Spaced-repetition reviews**: remove the SM-2 review strip + engine
  (`arena-puzzles.js` review code, `arena.css` SM-2 block, `/api/puzzles/reviews`
  route + service). Keep simple mastered/unmastered.

**1.2 — Short kebab-case rename** (update all references, includes, tests, sw.js,
`style.css`): `arena-timer.js→timer.js`, `arena-zetamac.js→math.js`,
`arena-typing.js→typing.js`, `arena-puzzles.js→puzzles.js`,
`arena-nav.js→nav.js`, `arena-zen.js→zen.js`, `arena-audio.js→audio-ui.js`,
`command-palette.js→palette.js`, `focus-heatmap.js→heatmap.js`,
`global-timer.js→timer-global.js` (or `timer.js` split), and the CSS modules to
one-word names. Keep a mapping table in the commit message.

**1.3 — De-brittle tests:** delete assertions on exact CSS strings
(`.contest-item.is-ongoing`, `border-bottom: #3b82f6`, `minmax(180px…`), exact
HTML whitespace, and generated puzzle ids/titles. Replace with behavior checks
(page 200s, DB round-trips, API shape). Keep coverage count roughly the same.

**1.4 — Dead-code + roadmap/concepts purge** (all approved):
- `/api/roadmap-file`, `/api/concepts-file` (`vitals.py:15-27`) and
  `ROADMAP_FILE`/`CONCEPTS_FILE` (`config.py:88-89`).
- Palette entries pointing at dead `/roadmap` `/concepts`
  (`command-palette.js:134-147`) and the `vault.html:5` meta.
- `clist` leftovers (config, contests, vitals `/api/status`, `.env.example`).
- Legacy backend fns: `get_db_connection`, `save_timer_sessions`,
  `export_data_json`, unused `timeutil`/`cache` helpers, `SCHEMA_VERSION` if unused.
- Unused imports across `services/*.py`, `views/pages.py`; stray blank artifacts.
- Legacy duplicate data files at `data/` root + leftover `data/.tmp_*.json`.
- The roadmap/os **markdown content** stays (it's study material) — move the two
  `.md` files into the vault drive folder; only the *feature* is removed.

---

### PHASE 2 — Design system reset (P0)

**2.1 — `tokens.css` + `components.css` rebuild** to PART III (surfaces, spacing,
tiered radii, one button system, Inter + JetBrains Mono, section hues, focus
rings, reduced-motion). Delete decorative fonts + their woff2.

**2.2 — Kill box-in-box**: one surface + one hairline per element across
dashboard/profile/arena/vault/reference CSS. Remove the simultaneous borders on
`.od-panel` / `.od-panel--quiet` / `.od-cell`.

**2.3 — Section hues + nav**: apply the 4 hues to nav active state + page accent
rule + active tab only; `body[data-section]` drives it. Muted per PART III.

---

### PHASE 3 — Page rebuilds (P1)

**3.1 — Dashboard (`index.html`, `dashboard.css`, `app.js`)**: two calm columns,
one border per panel, generous spacing; profile/XP readout aside; remove mobile
nav; contests panel simplified; single primary action; War Room countdown as the
one focal Tier-1 element.

**3.2 — Timer (`timer.js`, arena timer view)**: minimal focus timer. Keep
Start/Pause/Reset + 3–4 presets; **drop** dual-phase mode and custom-minutes
chrome; keep the session log only as a **collapsed one-liner** (`History (N)`).
Zen = just the digits.

**3.3 — Math (`math.js`, `#zetamac-view`)**: redesign to a clean canvas;
**zen shows ONLY the calculation** (hide HUD/analytics/settings/results). Add a
`zetamac` branch in zen (`zen.js`) instead of force-clicking Timer. Buttons
(unified system): Skip, Pause, End.

**3.4 — Typing (`typing.js`, `#typing-view`) — Monkeytype style**: one unbordered
centered text canvas (no `.typing-card`/`.typing-display-box` borders), 3-line
window, caret, WPM/acc as a small inline readout, results as a compact overlay.
Delete the boxed header row.

**3.5 — Puzzles (`puzzles.js`, `#puzzles-view`)**: fix the duplicate categoriser
(§0.4); clean card; keep filters/search/next/prev/mastery; remove SM-2 strip;
make state stable (Phase 7).

**3.6 — Profile (`profile.html`, `profile.css`, `heatmap.js`)**: platform cards
become clean shortcuts — **remove** the `Practice/Rated/Solves/Circuits/N Repos`
tags; redesign the XP/level bar; redesign the focus heatmap visuals.

**3.7 — Reference (`reference.html`)**: slim to a genuinely useful page — keep
the live sections (PWA install, calendar sync, quick-capture) + a single
"how OmniDash works" summary; delete the stale static tables that duplicate code
constants (focus-protocols, keyboard-shortcuts, score-standards, typing-
benchmarks, cp-algorithms). The help modal already auto-generates shortcuts.

**3.8 — Vault (`vault.html`, `vault.js`, `vault.css`)**: apply the new system;
keep the tree + viewer; ensure it works against the relocated path (Phase 5).

---

### PHASE 4 — Mobile responsiveness (P1)

Every page and every button bar must be usable on a phone (dedicated mobile
layout, not a shrink). Touch targets ≥40px; horizontal tab rows that scroll;
modals full-screen on mobile; nav collapses to a clean bottom/top bar. Audit:
dashboard, arena (all four drills), vault, profile, reference.

---

### PHASE 5 — External drive + vault (P1)

```
GOAL: Move the vault to the external drive, handle unmount gracefully, keep the
old HDD from spinning down.

STEPS:
1. Add settings VAULT_DIR. On first run the app **scans for removable drives**,
   you pick the vault drive once, and it's stored in config. Migrate user_vault
   contents there (expected layout `<drive>/omnidash/vault`).
2. Mount check: expose is_mounted() (os.path.ismount / sentinel file); when the
   drive is offline, the Vault page + uploads show a clear "Drive offline" state
   with actions disabled, and APIs return 503 (never a 500). No other page breaks.
3. Keep-awake for the HDD: install a systemd timer (e.g. every 3 min) that writes
   a heartbeat file on the drive; document `hdparm -B 255 -S 0` and mount with
   `noatime`. Keep it configurable.
4. Update docs + .env.example. The OS handles disk unlock; the app stores no
   password.
```

---

### PHASE 6 — Email → event connector (P2)

```
GOAL: Read event-like Gmail messages (read-only) and surface them as one-tap
"save to schedule" rows on the dashboard.

STEPS:
1. Google Cloud setup (document in docs/email-setup.md): create a project, enable
   the Gmail API, configure the OAuth consent screen (Testing, add self as test
   user), create a Desktop/Web OAuth client, download client secret.
2. Deps: google-auth-oauthlib, google-api-python-client. Store the token in
   data/runtime (gitignored). One-time /google/auth + /google/callback flow.
3. Service (services/inbox.py): a background watcher (reuse the watcher registry)
   that polls the Gmail inbox (read-only scope) on an interval, extracts
   candidate events (date/time/keywords) with a conservative heuristic, and
   stores them in SQLite (a `inbox_items` table) with status: new/saved/dismissed.
4. API: GET /api/inbox (list), POST /api/inbox/<id>/save (creates a deadline from
   the parsed fields), POST /api/inbox/<id>/dismiss.
5. UI: a compact "Inbox" panel on the dashboard — each row: subject, parsed
   date, [Save] [Dismiss]. Nothing intrusive.
6. Degrade gracefully offline / when not authenticated (panel shows a one-line
   "Connect Gmail" link).
```

---

### PHASE 7 — Data integrity (P2)

```
GOAL: Puzzle/mastery state must never reset, and localStorage must stop clashing.

STEPS:
1. Stable puzzle IDs: replace positional `id = idx` with a content hash
   (sha1 of title+question) so dataset updates don't orphan marks. Migrate
   existing marks by matching on title.
2. Storage: route every plugin key through utils/storage.js with one namespace
   and a version; migrate old keys ONCE and only delete truly unused ones
   (fixes the current delete-while-in-use bug).
3. Server source of truth: persist mastered ids + (kept) progress in SQLite,
   synced across kiosk + phone; localStorage is a cache.
```

---

### PHASE 8 — Polish the kept features + professional practices (P2)

```
8.1 Fix + polish: SSE disconnect handling + bounded clients; PWA icons
    (192/512/maskable/apple-touch) + SW shell listing CSS modules & page JS;
    ntfy fire-and-forget + a small queue; Sunday digest scheduled task.
8.2 Command palette, calendar .ics, quick-capture: fix the tab-id/response-shape
    bugs, verify end-to-end on desktop + phone.
8.3 Professional practices: structured logging (dictConfig + rotation),
    env via .env (fail fast if admin password unset), one entrypoint,
    `/healthz` used by the kiosk launcher, CI (ruff+mypy+pytest), and
    requirements split runtime/dev.
```

---

## PART V — VERIFICATION

```
[x] node --check passes for EVERY frontend/static/js file.
[x] / dashboard: clock/date/greeting/timetable/deadlines/contests all render; no console errors.
[x] /arena: timer/minimal, math zen = calculation only, typing = monkeytype canvas,
    puzzles render + no duplicate categoriser + marks persist across reload.
[x] /profile: cards are clean shortcuts (no filler tags); XP bar + heatmap redesigned.
[x] /reference: slimmed, live sections work.
[x] Mobile: every page + button row usable at 390px and tablet width.
[x] Vault on the external drive; drive-offline state works; HDD stays awake.
[x] Gmail: auth flow completes; inbox panel lists events; one-tap save creates a deadline.
[x] ./venv/bin/pytest tests/ green; compileall passes; no dead code (ruff clean).
[x] No Google Fonts / CDN references; all assets local.
```

---

## PART VI — RESOLVED DECISIONS
1. External drive: **auto-detect removable drives on first run**; you pick the vault drive once in settings (stored in config). Expected layout `<drive>/omnidash/vault`.
2. Drive unlock: **the OS unlocks it** (LUKS/VeraCrypt) before mount; OmniDash only checks presence and never stores a password.
3. Section hues (wayfinding only): **dashboard=violet `#b98cf0`**, **profile=blue `#6ea8fe`**, **arena=amber `#e0a45e`**, **vault=yellow `#eab308`**.
4. Timer session log: **kept, collapsed to a single `History (N)` line.**

---

## PART VII — PHASE 9 UPGRADES (Hardening, 300GB Vault & DWU Engine)

1. **Security & Data Integrity**:
   - `save_config()` key whitelisting (`ALLOWED_USER_CONFIG_KEYS`) blocks arbitrary filesystem redirection.
   - `dom.sanitizeHtml()` eliminates XSS vectors in Markdown document previews.
   - HTTP security headers (`nosniff`, `DENY`, `strict-origin-when-cross-origin`) added to application factory.
2. **Bug Fixes**:
   - Typing history clear bug solved by routing stats exclusively through runtime storage with dedicated `/api/v1/typing/stats/clear`.
   - Contest "+ Event" matching glitch solved by normalizing titles against all deadlines (active & completed) and stripping HTML entities.
   - Inbox minimalization: 1-click silent background sync with unobtrusive inline candidate triage.
3. **300 GB External HDD Activation**:
   - Mounted at `/run/media/insan/Server/omnidash/vault` (`WDC WD3200BEV` on LUKS).
   - 2.1 GB of coursework migrated with verified sentinel file `.omnidash_vault`.
   - Heartbeat writes active to prevent mechanical sleep.
   - Automated Google Drive backup folder (`GDrive_Backup/`) established for `rclone` sync.
4. **Trillionaire Factor (Asymmetric Leverage)**:
   - Arena Timer now features the **`⚡ 90m DWU` (Deep Work Unit)** focus preset for compounding high-leverage cognitive work blocks.
   - Test suite expanded to **117 passing tests** with 0 Ruff lint errors and 0 Mypy typing errors.
