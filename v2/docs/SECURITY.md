# OmniDash v2 — Security Architecture & Controls

## 1. Network & Perimeter Middleware (`v2/backend/core/security.py`, `v2/backend/main.py`)
`SecurityPerimeterMiddleware` is registered outermost (wrapping `CORSMiddleware`) as a pure ASGI middleware covering both `http` and `websocket` scopes without buffering streaming uploads or `FileResponse` downloads:

1. **Tailscale Funnel Block**: Any request carrying a truthy `Tailscale-Funnel-Request` header is rejected immediately (`403` JSON for HTTP, close code `1008` for WebSocket).
2. **Private IP Allowlist (`ALLOWED_NETWORKS`)**:
   - Allows loopback (`127.0.0.0/8`, `::1/128`) and Tailscale private ranges (`100.64.0.0/10` CGNAT, `fd7a:115c:a1e0::/48` ULA), plus optional extra CIDRs in `OMNIDASH_ALLOWED_CIDRS` / `OMNIDASH_EXTRA_ALLOWED_CIDRS`.
   - `is_tailscale_or_local()` strips `%zone` IDs and unwraps IPv4-mapped IPv6 addresses (`::ffff:x.x.x.x`).
   - Starlette `"testclient"` host is accepted **only** when `PYTEST_CURRENT_TEST` is set (`allow_testclient=True`).
   - If `X-Forwarded-For` is present, all hops must satisfy `is_tailscale_or_local(..., allow_testclient=False)`.
3. **CORS Allowlist**:
   - `CORSMiddleware` never uses `allow_origins=["*"]` with `allow_credentials=True`.
   - Allows explicit origins in `OMNIDASH_ALLOWED_ORIGINS` / `OMNIDASH_CORS_ORIGINS`, this node's own Tailscale MagicDNS hostnames (`get_local_tailscale_hosts()` / `get_local_tailscale_origins()`), plus `build_cors_origin_regex()` matching `localhost`, `127.0.0.1`, `[::1]`, `100.64.0.0/10`, and `[fd7a:115c:a1e0:*]`.
4. **CSRF Validation**:
   - State-mutating HTTP requests (`POST`, `PUT`, `PATCH`, `DELETE`) carrying `Origin` or `Referer` (including `Origin: null`) and WebSocket handshakes carrying `Origin` are validated via `is_allowed_origin(origin, host)` -> `403` / WS `1008` on mismatch (or missing `Origin` and `Referer` on mutating HTTP requests). Only loopback, Tailscale CGNAT/ULA IPs, this node's own Tailscale MagicDNS hostnames (`*.ts.net` / short host), or configured `OMNIDASH_ALLOWED_ORIGINS` pass.
5. **Request Body Size Cap (`MAX_CONTENT_LENGTH`)**:
   - Enforces the 50 MB default cap (`OMNIDASH_MAX_CONTENT_LENGTH`) on both `Content-Length` headers and streaming `http.request` body chunks -> `413` JSON.
6. **Security Headers & Vault Sandbox CSP Preservation**:
   - Applies via `setdefault` semantics on `http.response.start`:
     - `X-Content-Type-Options: nosniff`
     - `X-Frame-Options: SAMEORIGIN`
     - `Referrer-Policy: strict-origin-when-cross-origin`
     - `Content-Security-Policy`: strict `'self'` policy (`object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'`, `form-action 'self'`, `connect-src 'self' ws: wss:`).
   - `/vault/{filepath:path}` sets `Content-Security-Policy: sandbox; default-src 'none';`, which `setdefault` preserves intact.

## 2. Path Traversal & Filesystem Guards
- **SPA Fallback (`serve_spa` in `v2/backend/main.py`)**: Strips leading `/` (`rel = full_path.lstrip("/")`), resolves `(dist_root / rel).resolve()`, verifies `.is_relative_to(dist_root)` and `.is_file()`, and returns `403` on traversal attempts (e.g. `..%2F..%2Fv2%2F.env`) or `400` on invalid paths.
- **Vault Path Containment (`v2/backend/core/storage.py`, `v2/backend/services/vault.py`)**: Normalizes relative paths, rejects `..` / absolute paths, and enforces `os.path.realpath` containment.

## 3. Secrets, Tokens & Password Hardening
- **Production Admin Password Fail-Closed (`v2/backend/core/config.py`)**: When `OMNIDASH_ENV=production` or `OMNIDASH_V2_ENV=production`, startup/settings resolution raises `RuntimeError` if `OMNIDASH_ADMIN_PASSWORD` is missing, empty `""`, or `"dev-insecure-admin-pass"`.
- **Constant-Time & Hashed Verification (`v2/backend/core/security.py`)**:
  - `verify_admin_password()` supports `scrypt:` / `pbkdf2:` Werkzeug password hashes and constant-time `hmac.compare_digest()`.
  - `verify_calendar_token()` validates `CALENDAR_FEED_TOKEN` (`OMNIDASH_CALENDAR_TOKEN`) via `hmac.compare_digest()`.
- **At-Rest Encryption (`v2/backend/core/crypto.py`, re-exported in `security.py`)**: `encrypt_secret()` / `decrypt_secret()` use Fernet (`enc:v1:` prefix) with key loaded dynamically from `OMNIDASH_V2_FERNET_KEY` or `v2/.env`.
- **Config Sanitization (`scrub_sensitive_config`)**: Deep-copies dictionaries/lists and strips sensitive keys (`admin_password`, `admin_password_hash`, `app_password`, `password`, `client_secret`, `fernet_key`, `access_token`, `refresh_token`, `api_key`, `calendar_feed_token`, `*_secret`, `*_token`, `*_password`) without mutating caller objects.
