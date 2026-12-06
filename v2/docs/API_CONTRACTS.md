# OmniDash v2 — API Contracts (`v2/docs/API_CONTRACTS.md`)

> **Transport & Security Perimeter**: All REST and WebSocket endpoints run on FastAPI ASGI behind `SecurityPerimeterMiddleware` (Tailscale Funnel block, loopback/Tailnet IP allowlist, strict CORS + Origin/Referer CSRF verification on mutating requests, 50 MB body cap, CSP + security headers).  
> **Database**: PostgreSQL 16 via SQLAlchemy 2.x `AsyncSession` (`v2/backend/db/engine.py`).

---

## 1. System & Telemetry (`main.py`, `system.py`, `vitals.py`, `ws/gateway.py`)

| Method | Path | Query / Request | Response Summary |
|---|---|---|---|
| `GET`, `HEAD` | `/healthz`, `/api/v2/health` | — | `{"status": "ok", "version": "2.0.0", "engine": "FastAPI ASGI"}` |
| `GET` | `/api/v2/dashboard/summary` | — | Aggregated Home bootstrap payload (`config`, `deadlines`, `courses`, `contests`, `ritual`, `quote`, `codeforces`, `inbox`, `quick_notes`, `gamification`) |
| `GET` | `/api/v2/vitals` | — | `{"status": "healthy", "timestamp": "<IST ISO>", "cpu": {"percent": float}, "memory": {...}, "uptime": {"formatted": str}, "storage": {"tier": "online_rw\|read_only\|disconnected", "external_path": str, "local_path": str}}` |
| `WS` | `/ws/live` | Client JSON actions: `{"action": "subscribe"\|"unsubscribe", "channels": [...]}` or `{"action": "ping", "ts": number}` | Server pushes initial & 2s `vitals` telemetry `{"type": "telemetry", "channel": "vitals", "timestamp": str, "data": {...}}`, `{"type": "ack", ...}`, `{"type": "pong", "client_ts": ..., "server_ts": float}`. Channels: `vitals`, `contests`, `timer`, `vault`, `all`. |

---

## 2. Academic, Deadlines, Calendar & Ritual (`academic.py`)

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/courses` | — | `{"status": "success", "courses": {<code: {"name": str, "url": str}>}}` (returns `{}` when empty; deleted courses stay deleted) |
| `POST` | `/api/v2/courses` | `{"code": str, "name": str, "url": str = ""}` (`url` must be `http://`, `https://`, or `/...`, never `//`) | `{"status": "success", "courses": {...}}` (`400` on invalid URL or empty code/name) |
| `PATCH`, `PUT` | `/api/v2/courses/{code}` | `{"name"?: str, "url"?: str}` | `{"status": "success", "course": {...}, "courses": {...}}` (`404` if missing, `422` on blank name) |
| `DELETE` | `/api/v2/courses/{code}` | — | `{"status": "success"}` (`404` if missing) |
| `GET` | `/api/v2/deadlines` | — | `{"status": "success", "deadlines": [...]}` |
| `POST` | `/api/v2/deadlines` | `{"id"?: str, "course": str = "", "title": str, "due"?: str, "due_date"?: str, "due_time"?: str, "type"?: str = "assignment", "completed"?: bool = false, "add_to_calendar"?: bool = false, "duration_minutes"?: int, "calendar_category"?: str, "event_url"?: str}` | `{"status": "success", "deadline": {...}, "calendar_event": {...}\|null}` (auto-creates `timetable_events` entry when `type == "contest"` or `add_to_calendar=true`; `422` on blank title) |
| `PATCH`, `PUT` | `/api/v2/deadlines/{dl_id}` | `{"title"?: str, "course"?: str, "due_date"?: str, "due"?: str, "completed"?: bool}` | `{"status": "success", "deadline": {...}}` (`404` if missing, `422` on blank title) |
| `POST` | `/api/v2/deadlines/{dl_id}/toggle` | — | `{"status": "success", "deadline": {...}}` (`404` if missing) |
| `DELETE` | `/api/v2/deadlines/{dl_id}` | — | `{"status": "success"}` (`404` if missing) |
| `GET` | `/api/v2/timetable` | *(Handled by `timetable.py`; includes 7-day events + legacy 5x10 slot fields)* | `{"status": "success", "week_start": str, "week_end": str, "events": [...], "conflicts": [...], "days": [...], "time_slots": [...], "grid": [...]}` |
| `GET` | `/calendar.ics` | Query `token` or `X-Calendar-Token` / `Authorization: Bearer ...` (enforced when `CALENDAR_FEED_TOKEN` configured) | `text/calendar; charset=utf-8` RFC 5545 ICS feed (`401` on invalid/missing token) |
| `GET` | `/api/v2/ritual` | Query `date?: str` (`YYYY-MM-DD`) | `{"status": "success", "data": {...}}` |
| `POST` | `/api/v2/ritual/toggle` | `{"item": "math"\|"prob"\|"cp"\|"course", "date"?: str}` | `{"status": "success", "data": {...}}` (`422` on invalid item) |

---

## 3. Practice Arena & Gamification (`arena.py`)

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/math/mastery` | — | `{"status": "success", "data": {...}, "universe_sizes": {...}}` |
| `POST` | `/api/v2/math/mastery` | JSON mastery state (`completed_drill?: bool`, `modes: {...}`) | `{"status": "success", "data": {...}, "universe_sizes": {...}, "xp_awarded": int, "ritual_updated": bool, "gamification": {...}\|null}` |
| `POST` | `/api/v2/math/mastery/reset` | `{"mode": str, "force"?: bool = false}` | `{"status": "success", "message": str, "data": {...}, "universe_sizes": {...}}` (`400` on failure) |
| `GET` | `/api/v2/timer/sessions` | Query `period?: str`, `limit: int = 500` (`1..2000`) | `{"status": "success", "sessions": [...]}` |
| `POST` | `/api/v2/timer/sessions` | `{"id"?: str, "duration_ms"?: int, "duration_minutes"?: int, "label"?: str, "tag"?: str, "notes"?: str, "timestamp"?: int, "mode"?: str = "focus", "course_code"?: str, "ritual_category"?: str, "laps"?: [...], "laps_json"?: [...]}` | `{"status": "success", "xp_awarded": int, "ritual_updated": bool, "gamification": {...}, "session": {...}}` (idempotent on `id`; `422` if duration `<= 0`) |
| `DELETE` | `/api/v2/timer/sessions/{session_id}` | — | `{"status": "success", "deleted": session_id}` (`404` if missing) |
| `GET` | `/api/v2/timer/summary` | Query `range: str = "365d"` | `{"status": "success", "summary": {...}}` |
| `POST` | `/api/v2/timer/lap` | `{"session_id": str, "lap_index": int, "elapsed_ms": int}` | `{"status": "success", "laps": [...]}` (`404` if session missing) |
| `GET` | `/api/v2/arena/stats` | — | `{"status": "success", "stats": <gamification snapshot>}` |
| `GET` | `/api/v2/arena/gamification` | — | `{"status": "success", ...snapshot fields, "gamification": <snapshot>}` |
| `GET` | `/api/v2/typing/snippets` | Query `category?: str` | `{"status": "success", "snippets": [...]}` |
| `POST` | `/api/v2/typing/snippets` | `{"title": str, "category": str = "algebra", "code": str, "password": str = "", "snippet_id"?: str}` | Snippet creation payload |
| `GET` | `/api/v2/typing/stats` | — | `{"status": "success", "stats": {...}}` |
| `POST` | `/api/v2/typing/stats` | JSON run/stats (`snippet_id`, `wpm`, `accuracy`, `historyCleared`, etc.) | `{"status": "success", "stats": {...}, "xp_awarded": int, "ritual_updated": bool, "gamification": {...}\|null}` |
| `POST` | `/api/v2/typing/stats/clear` | — | `{"status": "success", "stats": {...}}` |
| `GET` | `/api/v2/puzzles` | Query `category?: str`, `difficulty?: str`, `limit?: int` | `{"status": "success", "total": int, "puzzles": [...], "mastered": [str]}` |
| `GET` | `/api/v2/puzzles/daily` | — | `{"status": "success", "puzzle": {...}\|null}` |
| `GET` | `/api/v2/puzzles/random` | — | `{"status": "success", "puzzle": {...}\|null}` |
| `GET` | `/api/v2/puzzles/mastered` | — | `{"status": "success", "count": int, "mastered": [str]}` |
| `POST` | `/api/v2/puzzles/{puzzle_id}/master` | Optional `{"mastered"?: bool = true, "title"?: str, "quality"?: int = 4}` | `{"status": "success", "puzzle_id": str, "mastered": bool, "total_mastered": int, "xp_awarded": int, "ritual_updated": bool, "gamification": {...}\|null}` |
| `POST` | `/api/v2/puzzles/mastered/sync` | `{"mastered": [str]}` | `{"status": "success", "count": int, "mastered": [str]}` |
| `GET` | `/api/v2/quote/daily` | Query `refresh: bool = false`, `date?: str` | `{"status": "success", "quote": {...}}` |
| `POST` | `/api/v2/quote/refresh` | — | `{"status": "success", "quote": {...}}` |

---

## 4. Contests & Developer Profile (`contests.py`)

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/contests` | — | Contest listing (`contests`, `platform_counts`, etc.) |
| `POST` | `/api/v2/contests/refresh` | — | Refreshed contest listing |
| `GET` | `/api/v2/profile/cp` | — | `{"status": "success", "profile": {...}, "codeforces": {...}, "leetcode": {...}, "github": {...}, "focus_summary": {...}}` |
| `POST` | `/api/v2/profile/sync` | — | Synchronizes CF/LC/GH caches and returns refreshed stats |
| `POST` | `/api/v2/profile/edit` | `ProfileEditPayload` (`display_name`, `batch`, `target_role`, `cf_handle`, `leetcode_handle`, `github_handle`, `codechef_handle`, `atcoder_handle`, `hackerrank_handle`, `handles`) | `{"status": "success", "profile": <secret-scrubbed config>}` |

---

## 5. Inbox, Quick Capture, FTS Search, Digest & Config (`inbox.py`, `system.py`)

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/inbox` | Query `status: str = "pending"`, `limit: int = 50` | `{"status": "success", "connected": bool, "configured": bool, "email_address": str\|null, "mode": str, "last_synced": str\|null, "items": [...], "count": int}` |
| `GET` | `/api/v2/inbox/config` | — | `{"status": "success", ...email service status}` |
| `POST` | `/api/v2/inbox/config` | `{"email": str, "app_password": str}` | Saves encrypted IMAP config, syncs 7d, returns `items` & `count` (`400` if invalid) |
| `POST` | `/api/v2/inbox/disconnect` | — | `{"status": "success", "message": "Email disconnected successfully"}` |
| `POST` | `/api/v2/inbox/sync` | Query `days: int = 7` (`1..90`) | `{"status": "success", ...sync info, "items": [...], "count": int}` (`401` if unauthenticated) |
| `GET` | `/api/v2/inbox/{item_id}` | — | `{"status": "success", "item": {...}}` (`404` if missing) |
| `GET` | `/api/v2/inbox/{item_id}/attachment/{att_idx}` | — | Sandboxed `FileResponse` (`X-Content-Type-Options: nosniff`, `CSP: sandbox; default-src 'none';`; `403` outside allowed roots, `404` if missing) |
| `POST` | `/api/v2/inbox/{item_id}/attachment/{att_idx}/save-to-vault` | Optional `{"dest_folder"?: str}` | `{"status": "success", "message": str, ...}` |
| `POST` | `/api/v2/inbox/{item_id}/save` | Optional `{"title"?: str, "course"?: str, "due_date"?: str, "add_to_calendar"?: bool = true}` | `{"status": "success", "message": str, "deadline": {...}, "calendar_event": {...}\|null}` (saves to both `deadlines` and `timetable_events`) |
| `POST` | `/api/v2/inbox/{item_id}/dismiss` | — | `{"status": "success", "message": "Dismissed"}` (`404` if missing) |
| `GET`, `POST` | `/api/v2/quick-capture` | Query `text` / `q` / `type` or JSON `{"text"\|"line"\|"q": str, "type"?: str}` | Capture result (`400` if empty or failed) |
| `GET` | `/api/v2/quick-notes` | Query `limit: int = 50` (`1..200`) | `{"status": "success", "notes": [...]}` |
| `DELETE` | `/api/v2/quick-notes/{note_id}` | — | `{"status": "success", "deleted": note_id}` (`404` if missing) |
| `GET` | `/api/v2/search` | Query `q: str = ""`, `scope: str = "all"`, `limit: int = 30` (`1..100`) | `{"status": "success", "query": str, "scope": str, "count": int, "results": [...]}` |
| `POST` | `/api/v2/search/reindex` | — | `{"status": "success", "stats": {...}}` |
| `GET` | `/api/v2/digest/preview` | — | `{"status": "success", "digest": {...}}` |
| `POST` | `/api/v2/digest/send` | Query `force: bool = false` or JSON `{"force": bool}` | `{"status": "success", ...}` |
| `GET` | `/api/v2/config` | — | `{"status": "success", "config": <secret-scrubbed config>}` |
| `POST` | `/api/v2/config` | JSON object | `{"status": "success", "config": <secret-scrubbed config>}` |

---

## 6. Vault & Offline Spool (`vault.py`)

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/vault/tree` | — | `{"status": "success", "tier": str, "active_root": str, "tree": [...], "spool_count": int}` |
| `GET` | `/api/v2/vault/file` | Query `path: str` | `{"status": "success", "path": str, "filename": str, "ext": str, "size": int, "is_text": bool, "is_pdf": bool, "content": str, "raw_url": str}` (`400`/`404`) |
| `POST` | `/api/v2/vault/upload` | Multipart `file` + `folder: str = ""` | `{"status": "success", "result": {...}}` |
| `DELETE` | `/api/v2/vault/file` | Query `path: str` | `{"status": "success", "result": {...}}` |
| `GET` | `/api/v2/vault/spool` | — | `{"status": "success", "pending_count": int, "operations": [...]}` |
| `POST` | `/api/v2/vault/spool/drain` | — | `{"status": "success", "result": {...}}` |
| `GET` | `/vault/{filepath:path}` | — | Raw file download with `Content-Security-Policy: sandbox; default-src 'none';` and `X-Content-Type-Options: nosniff` |

---

## 7. 7-Day Interactive Weekly Timetable (`timetable.py` — M3a)

Backed by PostgreSQL table `timetable_events` (`v2.backend.db.models.TimetableEvent`).

### Validation Rules
- `title`: required non-empty string after `.strip()` (`1..500` chars).
- `category`: one of `lecture`, `tutorial`, `lab`, `practical`, `study`, `contest`, `exam`, `deadline`, `focus`, `personal`, `ritual`, `other` (default `"study"`).
- `day_of_week`: integer `0..6` (`0 = Monday .. 6 = Sunday`); inferred from `event_date.weekday()` when omitted. At least one of `day_of_week` or `event_date` is required.
- `event_date`: optional `YYYY-MM-DD` date string (`""` normalized to `null`).
- `start_minutes` & `end_minutes`: integers satisfying `0 <= start_minutes < end_minutes <= 1440`. Exact-touch intervals (`end_a == start_b`) do **not** conflict; any overlap (`start_a < end_b and start_b < end_a`) produces a non-blocking conflict warning.

### Event Object Schema
```json
{
  "id": "tt-a1b2c3d4e5f6",
  "title": "Algorithms Lecture",
  "course_code": "CSC-203",
  "category": "lecture",
  "color": "#58a6ff",
  "day_of_week": 1,
  "event_date": "2026-12-01",
  "start_minutes": 840,
  "end_minutes": 930,
  "is_recurring": false,
  "recurrence_rule": null,
  "location": "APJ AKB-407",
  "instructor": "Prof. Sharma",
  "notes": "E2E test timetable slot",
  "has_conflict": false,
  "conflict_ids": [],
  "created_at": "2026-12-01T14:30:00+05:30",
  "updated_at": "2026-12-01T14:30:00+05:30"
}
```

### Endpoints

#### `GET /api/v2/timetable`
- **Query**: `week_start?: str` (`YYYY-MM-DD`; defaults to current IST Monday).
- **Response (`200`)**: Returns 7-day events occurring in `[week_start, week_start + 6d]` (including active `is_recurring=true` weekly events), detected overlap pairs, **plus** legacy 5x10 slot fields (`days`, `time_slots`, `grid`, `active_day`, `active_slot_id`, `next_slot_id`, `is_weekend`) for backward compatibility:
  ```json
  {
    "status": "success",
    "week_start": "2026-11-30",
    "week_end": "2026-12-06",
    "events": [ "...Event objects..." ],
    "count": 1,
    "conflicts": [
      {
        "event_a_id": "tt-...",
        "event_b_id": "tt-...",
        "day_of_week": 0,
        "titles": ["Study A", "Study B"]
      }
    ],
    "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    "time_slots": [ "..." ],
    "grid": [ "..." ],
    "active_day": "Tuesday",
    "active_slot_id": "slot-6",
    "next_slot_id": "slot-7",
    "is_weekend": false
  }
  ```

#### `GET /api/v2/timetable/events`
- **Query**: `week_start?: str` (`YYYY-MM-DD`), `day_of_week?: int` (`0..6`), `category?: str`.
- **Response (`200`)**:
  ```json
  {
    "status": "success",
    "week_start": "2026-11-30",
    "week_end": "2026-12-06",
    "events": [ "...Event objects..." ],
    "count": 1,
    "conflicts": []
  }
  ```

#### `POST /api/v2/timetable/events`
- **Request (`201 Created`)**:
  ```json
  {
    "title": "Algorithms Lecture",
    "course_code": "CSC-203",
    "category": "lecture",
    "color": "#00ff88",
    "day_of_week": 1,
    "event_date": "2026-12-01",
    "start_minutes": 840,
    "end_minutes": 930,
    "is_recurring": false,
    "recurrence_rule": null,
    "location": "APJ AKB-407",
    "instructor": "Prof. Sharma",
    "notes": "Optional notes"
  }
  ```
- **Response (`201`)**:
  ```json
  {
    "status": "success",
    "event": { "...Event object..." },
    "has_conflict": false,
    "conflicts": [],
    "warnings": []
  }
  ```
- **Errors**: `422` on empty title, invalid `category`, invalid `day_of_week`, invalid `event_date`, or invalid `start_minutes` / `end_minutes`.

#### `PATCH /api/v2/timetable/events/{event_id}` (also `PUT`)
- **Request**: Partial `TimetableEventPatch` (any subset of `TimetableEventCreate` fields). Merged `start_minutes`/`end_minutes` validated before DB write.
- **Response (`200`)**:
  ```json
  {
    "status": "success",
    "event": { "...Updated Event object..." },
    "has_conflict": false,
    "conflicts": [],
    "warnings": []
  }
  ```
- **Errors**: `404` if `event_id` does not exist; `422` on invalid bounds/category/title.

#### `DELETE /api/v2/timetable/events/{event_id}`
- **Response (`200`)**: `{"status": "success", "deleted": "<event_id>"}` (`404` if missing).

#### `POST /api/v2/timetable/check-conflict`
- **Request**:
  ```json
  {
    "day_of_week": 0,
    "event_date": "2026-11-30",
    "start_minutes": 600,
    "end_minutes": 660,
    "is_recurring": false,
    "exclude_id": null
  }
  ```
- **Response (`200`)**:
  ```json
  {
    "status": "success",
    "has_conflict": true,
    "conflicts": [
      {
        "id": "tt-...",
        "title": "Study A",
        "course_code": "CSC-203",
        "category": "study",
        "day_of_week": 0,
        "event_date": "2026-11-30",
        "start_minutes": 540,
        "end_minutes": 630,
        "is_recurring": false
      }
    ]
  }
  ```

---

## 8. Profile Projects & SSRF-Safe Reachability Probes (`projects.py` — M4a)

Backed by PostgreSQL tables `projects` (`v2.backend.db.models.Project`) and `app_state_kv` (`key = "project_repo_urls"` for optional `repo_url`).

### SSRF Policy (`validate_project_url(url)`)
- **Allowed schemes**: `http://` and `https://` only (`javascript:`, `ftp:`, `file:`, `data:`, userinfo `user:pass@`, backslashes, and control characters rejected with `422`).
- **Blocked IP/hostname targets**:
  - Link-local & cloud metadata (`169.254.0.0/16`, `fe80::/10`, `metadata.google.internal`, `*.internal`)
  - Private / RFC1918 / CGNAT / ULA (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`, `fc00::/7`)
  - Unspecified (`0.0.0.0`, `::`), multicast, reserved, site-local, and non-canonical numeric/hex/octal IPv4 literals (`2130706433`, `0x7f000001`)
  - Loopback (`127.0.0.0/8`, `::1`, `localhost`): blocked **except** non-privileged ports (`> 1023` and never `5000`, `5001`, `5173`, `5432`) explicitly listed in `OMNIDASH_PROJECT_PROBE_ALLOW_PORTS` (or ephemeral test ports when running under `PYTEST_CURRENT_TEST` without an explicit override).
- **DNS rebinding & redirect protection**: All probes re-validate resolved `socket.getaddrinfo` IPs immediately prior to connecting and use `httpx.AsyncClient(timeout=3.0, follow_redirects=False)`.

### Project Object Schema
```json
{
  "id": "proj-a1b2c3d4e5f6",
  "name": "Local Mock",
  "description": "E2E monitored service",
  "url": "https://service.example.com",
  "health_url": "https://service.example.com/healthz",
  "repo_url": "https://github.com/example/omnidash-v2-e2e",
  "category": "web",
  "tech_stack": ["fastapi", "react"],
  "display_order": 1,
  "is_pinned": false,
  "last_status": "online",
  "last_status_code": 200,
  "last_latency_ms": 12,
  "last_checked_at": "2026-12-01T14:40:00+05:30",
  "last_error": null,
  "created_at": "2026-12-01T14:35:00+05:30",
  "updated_at": "2026-12-01T14:40:00+05:30"
}
```

### Endpoints

#### `GET /api/v2/projects`
- **Response (`200`)**:
  ```json
  {
    "status": "success",
    "projects": [ "...Project objects ordered by is_pinned DESC, display_order ASC..." ],
    "count": 1
  }
  ```

#### `POST /api/v2/projects`
- **Request (`201 Created`)**:
  ```json
  {
    "name": "Local Mock",
    "description": "E2E monitored service",
    "url": "https://service.example.com",
    "health_url": "https://service.example.com/healthz",
    "repo_url": "https://github.com/example/service",
    "category": "web",
    "tech_stack": ["fastapi", "react"],
    "display_order": 1,
    "is_pinned": false
  }
  ```
  *(Note: `tech_stack` accepts either `list[str]` or comma-separated `str`.)*
- **Response (`201`)**: `{"status": "success", "project": {...}}`
- **Errors**: `422` on blank/oversized `name` or SSRF/scheme violation on `url`, `health_url`, or `repo_url`.

#### `PATCH /api/v2/projects/{project_id}` (also `PUT`)
- **Request**: Partial `ProjectPatchPayload` (any subset of `ProjectCreatePayload` fields).
- **Response (`200`)**: `{"status": "success", "project": {...}}`
- **Errors**: `404` if missing; `422` on blank name or unsafe URL.

#### `DELETE /api/v2/projects/{project_id}`
- **Response (`200`)**: `{"status": "success", "deleted": "<project_id>"}` (`404` if missing).

#### `POST /api/v2/projects/check-status`
- **Behavior**: Probes `health_url or url` across all stored projects concurrently (bounded semaphore = 5, `timeout = 3.0s`, `follow_redirects = False`). `2xx`/`3xx` -> `online`; `4xx`/`5xx` -> `degraded`; timeout/network/DNS/SSRF failure -> `offline` (never HTTP 500).
- **Response (`200`)**: `{"status": "success", "projects": [...], "checked_count": int}`.

#### `POST /api/v2/projects/{project_id}/check-status`
- **Behavior**: Probes `health_url or url` for a single project and persists `last_status`, `last_status_code`, `last_latency_ms`, `last_checked_at`, and `last_error`.
- **Response (`200`)**: `{"status": "success", "project": {...}}` (`404` if missing).

---

## 9. Google Workspace Connections (`integrations.py`)

Backed by encrypted PostgreSQL `system_config` (`google_oauth_client`, `google_calendar_sync`, `google_drive_sync_folders`) and `inbox_tokens`.

| Method | Path | Request / Query | Response Summary |
|---|---|---|---|
| `GET` | `/api/v2/integrations/status` | — | Secret-free connection summary across Google OAuth (`oauth_configured`, `oauth_connected`, `account_email`), `gmail`, `calendar`, and `drive` (`folders`) |
| `POST` | `/api/v2/integrations/google/oauth-config` | `{"client_id": str, "client_secret": str}` | Encrypts `client_secret` via Fernet `enc:v1:` and stores OAuth client (`422` if blank) |
| `GET` | `/api/v2/integrations/google/auth-url` | — | Generates CSRF `state` and returns Google OAuth consent URL requesting `gmail.readonly`, `calendar.readonly`, `drive.readonly`, `userinfo.email` |
| `GET` | `/api/v2/integrations/google/callback` | Query `code`, `state`, `error` | Verifies CSRF `state`, exchanges code for encrypted OAuth tokens, and redirects to `/reference?tab=connections&connected=1` |
| `POST` | `/api/v2/integrations/google/disconnect` | — | Removes stored OAuth token and pending CSRF state |
| `POST` | `/api/v2/integrations/calendar/config` | `{"ics_url": str}` | Validates `https://` SSRF-safe `.ics` URL (or `""` to clear) (`422` on unsafe URL) |
| `POST` | `/api/v2/integrations/calendar/sync` | — | Imports events from Google Calendar API (OAuth) or SSRF-pinned `.ics` URL into `timetable_events` (`{"synced_events": int, "source": str}`) |
| `GET` | `/api/v2/integrations/drive/folders` | — | Lists configured Drive-folder-to-Vault sync rules |
| `POST` | `/api/v2/integrations/drive/folders` | `{"folder_input": str, "local_subfolder"?: str, "name"?: str}` | Extracts Drive folder ID, validates safe Vault relative path (`422` on traversal), and adds mapping rule |
| `DELETE` | `/api/v2/integrations/drive/folders/{rule_id}` | — | Removes Drive folder mapping (`404` if missing) |
| `GET` | `/api/v2/integrations/drive/remote-folders` | — | Lists non-trashed folders in user's Google Drive when OAuth connected (`401` if disconnected) |
| `POST` | `/api/v2/integrations/drive/sync` | Optional `{"rule_id"?: str}` | Recursively downloads/exports allowed files from configured Drive folder(s) (skipping cross-drive shortcuts) into `ResilientVaultSupervisor` + triggers FTS index (`401` if OAuth disconnected) |
