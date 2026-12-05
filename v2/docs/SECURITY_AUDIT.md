# OmniDash v2 — Deep Security Audit Report (`M6c Phase 1`)

**Date:** 2026-12-01  
**Auditor:** Security Researcher & Auditor (M6c Phase 1)  
**Scope:**
- **Backend (`v2/backend/**/*.py`):** `main.py`, `core/{config,crypto,io,logging_config,security,storage,timeutil}.py`, `db/{database,engine,models}.py`, `models/timetable.py`, `routers/{academic,arena,contests,parity,projects,timetable,vault,vitals}.py`, `services/{calendar,capture,codeforces,config,contests,db,digest,gamification,inbox,math,notify,puzzles,quote,search,timer,typing,vault,vitals,watchers}.py`, `ws/gateway.py`.
- **Frontend (Completed M2/M3/M4 TSX):**
  - `v2/frontend/src/routes/{WarRoom,ProfileAnalytics,ReferenceView}.tsx`
  - `v2/frontend/src/components/calendar/WeeklyTimetable.tsx`
  - `v2/frontend/src/components/profile/ProjectsPanel.tsx`
  - `v2/frontend/src/components/modal/{CommandPalette,ShortcutsModal}.tsx`
  - `v2/frontend/src/components/layout/Header.tsx`
  - *(Deferred to M6c Phase 2: `ArenaView.tsx`, `VaultView.tsx`, `OmniReader.tsx`)*

---

## 1. Executive Summary & Severity Counts

OmniDash v2 already implements strong baseline defenses across its ASGI security perimeter (`SecurityPerimeterMiddleware`), Vault path containment (`ResilientVaultSupervisor`), SSRF IP/port filtering (`routers/projects.py`), parameterized PostgreSQL ORM queries, Fernet secret encryption (`core/crypto.py`), config scrubbing (`scrub_sensitive_config`), and frontend `DOMPurify` + `noopener,noreferrer` link hardening.

However, deep source-level auditing and negative regression testing uncovered **9 open security defects** (0 Critical, 3 High, 2 Medium, 4 Low) that should be remediated before final v2 cutover:

| Severity | Count | Summary |
|---|---:|---|
| **Critical** | **0** | — |
| **High** | **3** | `HIGH-1` IMAP plaintext overwrite on sync; `HIGH-2` Zip bomb memory DoS via unbounded `zf.read()`; `HIGH-3` CSRF missing `Origin`/`Referer` fail-open + state-mutating `GET /api/v2/quick-capture` |
| **Medium** | **2** | `MEDIUM-1` DNS rebinding TOCTOU in SSRF prober & `is_allowed_origin()` `Host` trust; `MEDIUM-2` Duplicate `X-Forwarded-For` header smuggling |
| **Low** | **4** | `LOW-1` Protocol-relative `//` course URLs; `LOW-2` Unencoded CP/GitHub handles & unbounded `refresh_interval_seconds`; `LOW-3` IMAP `Message-ID` search quote injection; `LOW-4` Arbitrary `color` string in timetable & static `CORSMiddleware` origin snapshot |
| **Hardened / Verified** | **6** | Perimeter IP/Funnel/50MB/CSP, `/calendar.ics` auth & prod fail-closed, SSRF static IP/scheme/redirect blocks, Vault traversal/symlink/dotfile/sandbox CSP, SQL parameterization, TSX XSS & `noopener,noreferrer` |

---

## 2. Detailed Findings

### [HIGH-1] `sync_gmail_imap()` Overwrites Encrypted IMAP `app_password` with Plaintext in PostgreSQL
- **Location:** `v2/backend/services/inbox.py:948-951` (with `get_imap_config()` at `v2/backend/services/inbox.py:712-719`)
- **Root Cause:**
  `save_imap_config()` (`inbox.py:758`) encrypts `app_password` with Fernet (`enc:v1:...`) before saving `email_imap_config` to PostgreSQL `system_config`. However, at the end of `sync_gmail_imap()`, lines 948–951 execute:
  ```python
  cfg = get_imap_config()
  if cfg:
      cfg["last_synced"] = datetime.now().isoformat()
      db_set_config("email_imap_config", cfg)
  ```
  Because `get_imap_config()` calls `decrypt_secret(str(cfg["app_password"]))` (`inbox.py:717`), `cfg["app_password"]` is **plaintext**. Writing `cfg` back to `system_config` via `db_set_config()` replaces the `enc:v1:` ciphertext with the **plaintext Gmail App Password** in PostgreSQL on the very first IMAP sync (and also writes `OMNIDASH_GMAIL_APP_PASSWORD` from env into PostgreSQL in plaintext if DB config was absent).
- **Reproduction:** Save encrypted IMAP credentials, invoke `sync_gmail_imap()` (with mocked `IMAP4_SSL`), then read `system_config` row `email_imap_config`: `app_password` no longer starts with `enc:v1:` and equals the raw secret.
- **Remediation:** Read the raw `db_get_config("email_imap_config")` record and update only `last_synced`, or re-encrypt `cfg["app_password"] = encrypt_secret(cfg["app_password"])` before calling `db_set_config()`.

### [HIGH-2] Zip Bomb Memory Exhaustion via Unbounded `zf.read(info)` Before Decompressed Size Check
- **Location:** `v2/backend/routers/vault.py:654-693`
- **Root Cause:**
  In `POST /api/v2/vault/upload-folder`, the `.zip` branch validates `declared_total = sum(info.file_size)` and `info.file_size > max_single_bytes` using the **untrusted central directory metadata**, then calls `member_bytes = zf.read(info)` (`vault.py:684`) **before** checking `len(member_bytes) > max_single_bytes` or `actual_total > max_total_bytes`.
- **Reproduction:** Upload a `<1 MB` deflate-compressed `.zip` whose central directory header claims `file_size = 10` while the compressed stream expands to `>50 MB` (or `>1 GB`). `zf.read(info)` decompresses and buffers the entire payload in RAM prior to the line 685 check, enabling OOM / DoS.
- **Remediation:** Stream members using `zf.open(info, "r")` in 64 KB chunks while incrementing per-member and cumulative decompressed byte counters, raising HTTP `413` immediately once the cap is exceeded without buffering the entire stream.

### [HIGH-3] CSRF Fail-Open When `Origin` and `Referer` Are Absent + State-Mutating `GET /api/v2/quick-capture`
- **Location:**
  - `v2/backend/core/security.py:358-372` (`SecurityPerimeterMiddleware.__call__`)
  - `v2/backend/routers/parity.py:211-237` (`@router.api_route("/quick-capture", methods=["GET", "POST"])`)
- **Root Cause:**
  1. In `SecurityPerimeterMiddleware`, mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`) only enforce `is_allowed_origin()` when `origin_val is not None`. Requests omitting both `Origin` and `Referer` pass through unblocked—contradicting the contract tested in `v2/tests/e2e/tier2/test_boundaries_vault_sec.py:418-435` (`test_t2_f10_03_missing_origin_referer_rejected_across_all_mutating_methods`, which asserts `403` across all mutating methods).
  2. `GET /api/v2/quick-capture` executes state-mutating PostgreSQL writes (`db_add_quick_note` / `save_deadlines`) via `GET`, completely bypassing `method in ("POST", "PUT", "PATCH", "DELETE")` CSRF checks (e.g., via cross-site `<img>` or top-level navigation).
- **Reproduction:**
  - `POST /api/v2/deadlines` with no `Origin` and no `Referer` returns `200` instead of `403`.
  - `GET /api/v2/quick-capture?text=csrf_note` creates a persistent `QuickNote` row over `GET`.
- **Remediation:**
  1. Reject mutating HTTP requests missing both `Origin` and `Referer` (or require an explicit non-browser API token/custom header for CLI callers), and update unit test clients (`test_security_core.py`, `test_fastapi_endpoints.py`) to supply `Origin` just as `e2e/conftest.py`'s `api_client` already does.
  2. Restrict `/api/v2/quick-capture` to `POST` (or require a secret token on `GET` webhook shortcuts).

### [MEDIUM-1] DNS Rebinding TOCTOU in SSRF Probe (`_probe_single_target`) & `Host` Header Trust (`is_allowed_origin`)
- **Location:**
  - `v2/backend/routers/projects.py:337-360` (`_probe_single_target`)
  - `v2/backend/core/security.py:230-241` (`is_allowed_origin`)
- **Root Cause:**
  1. `_probe_single_target()` resolves `host` via `socket.getaddrinfo()` inside `validate_project_url(target_url, require_dns=True)` and then calls `httpx.AsyncClient.get(safe_url)`, which performs a **second, independent DNS resolution**. A TTL=0 DNS rebinding server can answer `93.184.216.34` to `validate_project_url()` and `127.0.0.1` / `169.254.169.254` to `httpx` milliseconds later.
  2. `is_allowed_origin(origin, req_host)` unconditionally adds the hostname parsed from the incoming `Host` header (`req_hostname`) to `allowed_hosts`. Under DNS rebinding (`Host: evil.rebind.test:5001` + `Origin: http://evil.rebind.test:5001`), `origin_host == req_hostname` evaluates to `True`, bypassing the localhost/Tailscale origin allowlist on both mutating HTTP requests and `/ws/live` WebSockets.
- **Remediation:**
  1. Pin the validated IP address when executing the `httpx` probe (connect directly to the validated IP with explicit `Host` header and SNI `sni_hostname` extension, or enforce an `httpcore` socket validation hook).
  2. In `is_allowed_origin()`, only trust `req_hostname` if it is loopback (`localhost`, `127.0.0.1`, `::1`), a Tailscale IP, a `*.ts.net` MagicDNS hostname, or explicitly listed in `OMNIDASH_ALLOWED_ORIGINS`.

### [MEDIUM-2] Duplicate `X-Forwarded-For` Header Smuggling in `SecurityPerimeterMiddleware`
- **Location:** `v2/backend/core/security.py:313, 328-333, 360-365`
- **Root Cause:**
  `SecurityPerimeterMiddleware` calls `headers.get("x-forwarded-for")` (and `.get("tailscale-funnel-request")`, `.get("origin")`), which in Starlette returns only the **first** header value when multiple headers with the same name are present. A request containing two `X-Forwarded-For` headers (`X-Forwarded-For: 127.0.0.1` followed by `X-Forwarded-For: 203.0.113.10`) passes the perimeter check even though a downstream proxy or parser reading the last header sees the untrusted IP.
- **Remediation:** Use `headers.getlist("x-forwarded-for")` (and `.getlist("tailscale-funnel-request")`) and validate every header value and comma-separated hop.

### [LOW-1] Protocol-Relative URL (`//evil.com`) Accepted by `_validate_safe_course_url`
- **Location:** `v2/backend/routers/academic.py:37-49`
- **Root Cause:** `if cleaned.startswith("/"): return cleaned` accepts protocol-relative external URLs such as `//evil.com/phish`. (Mitigated in the UI because `WarRoom.tsx` and `WeeklyTimetable.tsx` gate rendering with `isSafeHttpUrl` matching `^https?://`).
- **Remediation:** Reject `cleaned.startswith("//")` in `_validate_safe_course_url()`.

### [LOW-2] Unencoded CP/GitHub Handles in Upstream URLs & Unbounded `refresh_interval_seconds`
- **Location:**
  - `v2/backend/services/codeforces.py:144, 160, 173, 180, 284, 532, 535`
  - `v2/backend/routers/contests.py:137-152`
  - `v2/backend/services/config.py:76-99` & `v2/backend/services/contests.py:364`
- **Root Cause:**
  1. `cf_handle` and `github_handle` persisted via `POST /api/v2/profile/edit` or `POST /api/v2/config` are interpolated unescaped into `https://codeforces.com/api/user.info?handles={handle}` and `https://api.github.com/users/{username}/repos`, allowing upstream path/query parameter manipulation.
  2. `POST /api/v2/config` accepts `refresh_interval_seconds <= 0` or non-integer values, which can cause tight polling in `start_contest_watcher()`.
- **Remediation:** Validate handles against strict alphanumeric/dash/underscore/dot patterns (or `urllib.parse.quote(val, safe="")`), and clamp `refresh_interval_seconds` to `>= 60`.

### [LOW-3] Potential IMAP Search Quote Injection in `fetch_email_details_on_demand`
- **Location:** `v2/backend/services/inbox.py:1442-1443`
- **Root Cause:** `clean_mid = msg_id.split("#")[0]` is interpolated directly into `mail.search(None, f'(HEADER Message-ID "{clean_mid}")')` without stripping `"`, `\r`, or `\n` (unlike `clean_sub` on line 1445).
- **Remediation:** Strip `"`, `\r`, and `\n` from `clean_mid` before passing to `mail.search()`.

### [LOW-4] Unvalidated `TimetableEvent.color` String & Static Startup `CORS_ALLOWED_ORIGINS` Snapshot
- **Location:**
  - `v2/backend/routers/timetable.py:113-119`: `_validate_color()` checks `len <= 32` rather than a hex color regex (`^#[0-9a-fA-F]{3,8}$`). React inline `style` + `DEFAULT_CSP` prevent JS execution or external `url()` loads, keeping impact low.
  - `v2/backend/main.py:55, 65-72`: `CORSMiddleware` captures `_startup_settings.CORS_ALLOWED_ORIGINS` once at module import time, whereas `SecurityPerimeterMiddleware` resolves `get_settings()` dynamically.
- **Remediation:** Enforce `^#[0-9a-fA-F]{6}$` (or CSS safe palette) in `_validate_color()`, and document restart requirement for `OMNIDASH_ALLOWED_ORIGINS` changes.

*(Note: Unrouted legacy helpers in `v2/backend/services/vault.py` — `rename_vault_item`, `move_vault_items`, `configure_vault_drive` — also lack `PROTECTED_ROOT_FOLDERS` / `realpath` checks, though `routers/vault.py` exclusively delegates to `vault_supervisor` in `core/storage.py`.)*

---

## 3. Hardened Controls Verified

| Area | Control | Status | Evidence |
|---|---|---|---|
| **Perimeter & Auth** | Tailnet IPv4 (`100.64.0.0/10`) / IPv6 (`fd7a:115c:a1e0::/48`) / loopback + `::ffff:` unwrap | **PASS** | `core/security.py:183-201` |
| **Perimeter & Auth** | `Tailscale-Funnel-Request` blocked on HTTP (`403`) & WS (`1008`) | **PASS** | `core/security.py:313-320` |
| **Perimeter & Auth** | CORS never `*` with credentials; rejects `Origin: null` & `evil.com` | **PASS** | `main.py:65-72`, `security.py:204-248` |
| **Perimeter & Auth** | `/calendar.ics` fail-closed (`401`) when token set; `hmac.compare_digest` | **PASS** | `routers/academic.py:165-186`, `security.py:137-154` |
| **Perimeter & Auth** | Production `OMNIDASH_ADMIN_PASSWORD` fail-closed + `scrypt:`/`pbkdf2:` hashing | **PASS** | `core/config.py:229-240`, `security.py:157-180` |
| **Perimeter & Auth** | 50 MB body size cap (`Content-Length` + streaming byte counter -> `413`) | **PASS** | `core/security.py:375-427` |
| **Perimeter & Auth** | SPA fallback traversal guard (`..%2f..%2fv2%2f.env` -> `403`) | **PASS** | `main.py:100-116` |
| **SSRF** | Blocks `::ffff:127.0.0.1`, `::ffff:7f00:1`, `169.254.169.254`, RFC1918, `0.0.0.0`, dec/hex/oct/short IPv4, `:5000`/`:5432`, `javascript:`/`file:`/`data:`, `@` creds, `%` zones, `follow_redirects=False` | **PASS** | `routers/projects.py:72-223, 355-358` |
| **Vault** | Blocks `path=.`/`/`/`""` root-wipe, `%2e%2e`, null/CRLF, symlink escapes, Zip-Slip, zip `S_ISLNK`, dotfiles (`.env`, `.git/config`), extensionless files, `Class Work`/`Courses` delete/rename | **PASS** | `core/storage.py:156-218, 325-396`, `routers/vault.py:235-247, 661-676` |
| **Vault** | Raw `/vault/*` & `/api/v2/inbox/.../attachment/...` emit `CSP: sandbox; default-src 'none';` & `X-Content-Type-Options: nosniff` | **PASS** | `routers/vault.py:942-952`, `routers/parity.py:163-167`, `security.py:412-416` |
| **SQL & Secrets** | All DB queries parameterized via SQLAlchemy 2.x ORM / `plainto_tsquery` / `ilike(..., escape="\\")`; `scrub_sensitive_config()` strips secrets in `/api/v2/config` & `/api/v2/profile/edit` | **PASS** | `services/db.py`, `services/search.py:322-363`, `routers/{parity,contests,projects,timetable,arena}.py` |
| **XSS & Frontend TSX** | FTS `<mark>` snippets `html.escape()`'d; `SafeEmailHTMLParser` + `DOMPurify.sanitize()` in `WarRoom.tsx`; all external `<a>` & `window.open` use `isSafeHttpUrl` + `noopener,noreferrer`; zero CDN imports | **PASS** | `services/search.py:56-72`, `services/inbox.py:59-170`, `WarRoom.tsx:80, 1658-1663`, `ProjectsPanel.tsx:52, 466-487`, `ProfileAnalytics.tsx:772, 828, 871, 1063`, `WeeklyTimetable.tsx:137, 1083`, `CommandPalette.tsx:138` |

---

## 4. Static Analysis & Regression Suite Results

1. **Static Analysis:** `bandit` is not installed in `/home/insan/omnidash/venv`; ran `/home/insan/omnidash/venv/bin/ruff check --select S v2/backend/` instead:
   - 49 findings reported, all informational/non-exploitable (`S110`/`S112` try/except/pass/continue in parsers/fallbacks, `S324` non-crypto `md5`/`sha1` for puzzle content IDs/ETags/quote date hashing, `S311` `random.choice` for daily quote/puzzle selection, `S105`/`S107` constant names like `SECRET_PREFIX` / `GOOGLE_TOKEN_URI`, `S108` `/tmp` in `forbidden_roots` blocklist, `S104` default `0.0.0.0` config key). Zero `S602`/`S608` command/SQL injection alerts.
2. **Automated Regression Suite:** `v2/tests/test_security_audit_regression.py` executed against `omnidash_test` and isolated `tmp_path` vaults (zero live v1 mutation). Tests reproducing unpatched findings (`HIGH-1`, `HIGH-2`, `HIGH-3`, `MEDIUM-1`, `MEDIUM-2`, `LOW-1`) are marked `@pytest.mark.xfail(strict=True)` so Phase 1 proves every vulnerability deterministically and Phase 2 patches immediately turn them into strict verification gates.


---

## Phase 2: Remediation & Final Closure (All 9 Findings Fixed)

All 9 audit findings (`3 High`, `2 Medium`, `4 Low`) and 2 vault perimeter hardening checks have been remediated and promoted from `xfail` to strict passing regression assertions in `v2/tests/test_security_audit_regression.py`.

| ID | Remediation Applied | Status | Verification Evidence |
| :--- | :--- | :--- | :--- |
| **HIGH-1** | `v2/backend/services/inbox.py` (`sync_gmail_imap`): reads raw encrypted `email_imap_config`, preserves/enforces `enc:v1:` Fernet encryption before updating `last_synced`. | **FIXED / CLOSED** | `test_imap_sync_preserves_fernet_encryption_at_rest` + `test_t1_f10_06` |
| **HIGH-2** | `v2/backend/routers/vault.py` (`upload-folder`): streams ZIP members via `zf.open(..., "r")` in 4096-byte chunks, enforcing `max_single_bytes` and `max_total_bytes` on every chunk (`413`). Never calls `zf.read(info)`. | **FIXED / CLOSED** | `test_vault_zip_bomb_spoofed_header_aborts_streaming_before_full_read` |
| **HIGH-3** | `v2/backend/core/security.py` + `v2/backend/routers/parity.py`: requires `Origin` or `Referer` on all `POST`/`PUT`/`PATCH`/`DELETE` requests (`403` otherwise); `GET /api/v2/quick-capture` returns `405 Method Not Allowed`. | **FIXED / CLOSED** | `test_csrf_missing_origin_referer_and_mutating_get_blocked` + `test_t2_f10_03` |
| **MEDIUM-1a** | `v2/backend/routers/projects.py`: `_PinnedDNSTransport` wraps `httpcore.AsyncNetworkBackend.connect_tcp` to connect directly to the DNS-validated IP (`validate_project_url_with_pinned_ip`), preventing DNS rebinding TOCTOU while keeping TLS SNI intact. | **FIXED / CLOSED** | `test_projects_probe_prevents_dns_rebinding_toctou` |
| **MEDIUM-1b** | `v2/backend/core/security.py` (`is_allowed_origin`): accepts `Host` (`req_host`) only when loopback (`localhost`, `127.0.0.1`, `::1`, `testserver`) or Tailscale IP. | **FIXED / CLOSED** | `test_origin_validation_blocks_dns_rebinding_host_spoof` + `test_is_allowed_origin_and_cors_regex` |
| **MEDIUM-2** | `v2/backend/core/security.py`: uses `headers.getlist(...)` for `tailscale-funnel-request`, `x-forwarded-for`, `origin`, and `referer` to inspect every repeated header. | **FIXED / CLOSED** | `test_perimeter_duplicate_xff_header_smuggling_blocked` |
| **LOW-1** | `v2/backend/routers/academic.py`: `_validate_safe_course_url` rejects `//` and `/\` protocol-relative URLs (`400`). | **FIXED / CLOSED** | `test_courses_rejects_protocol_relative_url` |
| **LOW-2** | `v2/backend/routers/contests.py`, `v2/backend/services/codeforces.py`, `v2/backend/routers/parity.py`, `v2/backend/services/contests.py`: validates CP/GitHub handles (`^[A-Za-z0-9_.-]{1,64}$` -> `422`), URL-encodes upstream handle queries, and clamps `refresh_interval_seconds` to `>= 60`. | **FIXED / CLOSED** | `test_low2_low3_low4_input_hardening` |
| **LOW-3** | `v2/backend/services/inbox.py`: strips `"`, `\r`, `\n` from `clean_mid` before IMAP `HEADER Message-ID` search. | **FIXED / CLOSED** | `test_low2_low3_low4_input_hardening` |
| **LOW-4** | `v2/backend/routers/timetable.py`: validates event `color` against strict hex regex `#RGB` / `#RRGGBB` / `#RRGGBBAA` (`422`). | **FIXED / CLOSED** | `test_low2_low3_low4_input_hardening` |

### Phase 2 Frontend Security Scan (`v2/frontend/src/`)
- All `dangerouslySetInnerHTML` usages (`OmniReader.tsx`, `VaultView.tsx`, `ArenaView.tsx`, `WarRoom.tsx`) render DOMPurify-sanitized strings (`sanitized*`).
- Zero `innerHTML`, `outerHTML`, `document.write`, `eval(`, or `new Function(` sinks detected.
- All `target="_blank"` anchors across `WeeklyTimetable.tsx`, `WarRoom.tsx`, `ArenaView.tsx`, `ProfileAnalytics.tsx`, and `ProjectsPanel.tsx` enforce `rel="noopener noreferrer"`.
- Vault move/delete checks protected root folders (`Class Work`, `Courses` -> `403`) prior to resolving `dest_folder`, and `serve_spa` in `v2/backend/main.py` returns `404`/`405` on unknown/wrong-method `/api/*` paths.

### Suite Verification
- `pytest v2/tests/test_security_core.py v2/tests/test_security_audit_regression.py v2/tests/test_fastapi_endpoints.py -v` -> **77 passed** (0 failures, 0 xfails).
- `pytest v2/tests/e2e/tier1/test_f10_security.py v2/tests/e2e/tier1/test_f11_migration_iso.py -v` -> **13 passed**.
