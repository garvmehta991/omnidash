"""
OmniDash v2 Core Security Perimeter, Authentication, and Secret Sanitization.

Provides:
- Re-exported Fernet helpers from `v2.backend.core.crypto`
- Recursive `scrub_sensitive_config()` sanitizer
- Constant-time `verify_calendar_token()` and `verify_admin_password()`
- Tailscale/localhost IP & Origin/Referer CSRF validation
- Strict CORS origin regex builder
- Pure ASGI `SecurityPerimeterMiddleware` (HTTP + WebSocket IP/Funnel/CSRF/50MB cap/CSP)
"""

from __future__ import annotations

import copy
from functools import lru_cache
import hashlib
import hmac
from http.cookies import SimpleCookie
import ipaddress
import json
import os
import subprocess
import time
from typing import Any, FrozenSet, List, Optional
from urllib.parse import urlparse

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from werkzeug.security import check_password_hash

from v2.backend.core.config import DEFAULT_ADMIN_PASSWORD, get_settings
from v2.backend.core.crypto import (
    ENC_PREFIX,
    SECRET_PREFIX,
    decrypt_secret,
    encrypt_secret,
    generate_fernet_key,
    is_encrypted_secret,
)

__all__ = [
    "SECRET_PREFIX",
    "ENC_PREFIX",
    "DEFAULT_CSP",
    "generate_fernet_key",
    "is_encrypted_secret",
    "encrypt_secret",
    "decrypt_secret",
    "scrub_sensitive_config",
    "verify_calendar_token",
    "verify_admin_password",
    "SESSION_COOKIE_NAME",
    "SESSION_TTL_SECONDS",
    "create_session_cookie_value",
    "verify_session_cookie_value",
    "is_session_auth_required",
    "is_tailscale_or_local",
    "get_local_tailscale_hosts",
    "get_local_tailscale_origins",
    "is_allowed_origin",
    "build_cors_origin_regex",
    "SecurityPerimeterMiddleware",
]

DEFAULT_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "font-src 'self' data:; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob:; "
    "connect-src 'self' ws: wss:; "
    "worker-src 'self' blob:; "
    "frame-src 'self' blob:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'; "
    "form-action 'self';"
)

_SENSITIVE_EXACT_KEYS = frozenset(
    {
        "admin_password",
        "admin_password_hash",
        "app_password",
        "password",
        "client_secret",
        "secret",
        "secret_key",
        "fernet_key",
        "access_token",
        "refresh_token",
        "private_key",
        "api_key",
        "calendar_feed_token",
        "token",
        "authorization",
        "cookie",
    }
)

_SENSITIVE_SUFFIXES = (
    "_password",
    "_password_hash",
    "_secret",
    "_token",
    "_api_key",
    "_private_key",
)

_CORS_ORIGIN_REGEX = (
    r"^https?://("
    r"localhost|127\.0\.0\.1|\[::1\]|"
    r"100\.(?:6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])\.(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])|"
    r"\[fd7a:115c:a1e0:[0-9a-fA-F:]+\]"
    r")(:\d{1,5})?$"
)


def _is_sensitive_key(key: Any) -> bool:
    if not isinstance(key, str):
        return False
    lowered = key.strip().lower()
    if lowered in _SENSITIVE_EXACT_KEYS:
        return True
    return any(lowered.endswith(suffix) for suffix in _SENSITIVE_SUFFIXES)


def _scrub_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _scrub_value(v)
            for k, v in value.items()
            if not _is_sensitive_key(k)
        }
    if isinstance(value, list):
        return [_scrub_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_scrub_value(item) for item in value)
    return copy.deepcopy(value)


def scrub_sensitive_config(data: Any) -> Any:
    """Return a deep-copied structure with sensitive credential keys removed."""
    return _scrub_value(data)


def verify_calendar_token(
    provided: Optional[str],
    expected: Optional[str] = None,
    *,
    allow_unconfigured: bool = True,
) -> bool:
    """Verify calendar feed token in constant time."""
    if expected is None:
        expected = get_settings().CALENDAR_FEED_TOKEN
    expected_clean = expected.strip() if isinstance(expected, str) else ""
    if not expected_clean:
        return bool(allow_unconfigured)
    if not isinstance(provided, str):
        return False
    provided_clean = provided.strip()
    if not provided_clean:
        return False
    return hmac.compare_digest(provided_clean, expected_clean)


def verify_admin_password(
    password: Optional[str],
    expected: Optional[str] = None,
) -> bool:
    """Verify admin password supporting Werkzeug hashes, settings hash, and constant-time digest."""
    if not isinstance(password, str) or not password:
        return False

    current_settings = get_settings()
    if expected is None:
        expected = current_settings.ADMIN_PASSWORD

    if not isinstance(expected, str) or not expected:
        return False

    if expected.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(expected, password)

    if expected == current_settings.ADMIN_PASSWORD and getattr(
        current_settings, "ADMIN_PASSWORD_HASH", ""
    ):
        return check_password_hash(current_settings.ADMIN_PASSWORD_HASH, password)

    return hmac.compare_digest(password, expected)


SESSION_COOKIE_NAME = "omnidash_session"
SESSION_TTL_SECONDS = 30 * 24 * 3600


def _session_signing_key() -> bytes:
    cur = get_settings()
    pw_material = getattr(cur, "ADMIN_PASSWORD_HASH", "") or cur.ADMIN_PASSWORD or ""
    fernet_raw = os.environ.get("OMNIDASH_V2_FERNET_KEY", "").strip()
    seed = f"omnidash-session-v1:{fernet_raw}:{pw_material}".encode("utf-8")
    return hashlib.sha256(seed).digest()


def create_session_cookie_value(ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    """Create signed `<exp_epoch>.<hmac_hex>` session cookie token."""
    exp = int(time.time()) + max(60, int(ttl_seconds))
    payload = str(exp).encode("ascii")
    sig = hmac.new(_session_signing_key(), payload, hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_session_cookie_value(raw_val: Optional[str]) -> bool:
    """Verify HMAC signature and expiry on an `omnidash_session` cookie."""
    if not isinstance(raw_val, str) or "." not in raw_val:
        return False
    exp_str, sig_hex = raw_val.strip().split(".", 1)
    if not exp_str.isdigit() or not sig_hex:
        return False
    if int(exp_str) <= int(time.time()):
        return False
    expected_sig = hmac.new(
        _session_signing_key(), exp_str.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(sig_hex, expected_sig)


def _extract_cookie_from_headers(headers: Headers, name: str) -> Optional[str]:
    for raw_cookie in headers.getlist("cookie"):
        if not raw_cookie:
            continue
        jar = SimpleCookie()
        try:
            jar.load(raw_cookie)
        except Exception:
            continue
        if name in jar:
            return jar[name].value
    return None


def is_session_auth_required() -> bool:
    """Return True when session cookie auth is enforced based on OMNIDASH_ADMIN_PASSWORD & env."""
    flag = os.environ.get("OMNIDASH_REQUIRE_SESSION", "").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    if flag in ("0", "false", "no"):
        return False
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    cur = get_settings()
    pw = (cur.ADMIN_PASSWORD or "").strip()
    return bool(pw and pw != DEFAULT_ADMIN_PASSWORD)


_PUBLIC_EXEMPT_PATHS = frozenset(
    {
        "/healthz",
        "/api/v2/health",
        "/api/v2/auth/status",
        "/api/v2/auth/login",
        "/api/v2/auth/logout",
        "/api/v2/integrations/google/callback",
        "/calendar.ics",
    }
)


def _requires_session_for_request(scope_type: str, req_path: str) -> bool:
    if scope_type == "websocket":
        return True
    if req_path in _PUBLIC_EXEMPT_PATHS:
        return False
    return req_path.startswith("/api/") or req_path.startswith("/vault/")


def is_tailscale_or_local(addr: Optional[str], *, allow_testclient: bool = False) -> bool:
    """Return True iff `addr` belongs to `ALLOWED_NETWORKS` (or testclient when allowed)."""
    if not isinstance(addr, str) or not addr.strip():
        return False
    cleaned = addr.strip()
    if allow_testclient and cleaned.lower() == "testclient":
        return True

    host_part = cleaned.split("%", 1)[0].strip()
    if host_part.startswith("[") and host_part.endswith("]"):
        host_part = host_part[1:-1]

    try:
        ip = ipaddress.ip_address(host_part)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return any(ip in net for net in get_settings().ALLOWED_NETWORKS)
    except ValueError:
        return False


@lru_cache(maxsize=1)
def get_local_tailscale_hosts() -> FrozenSet[str]:
    """Return this node's own Tailscale MagicDNS FQDN and short hostname (empty under pytest)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return frozenset()
    try:
        res = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return frozenset()
        data = json.loads(res.stdout)
        dns_name = str(((data.get("Self") or {}).get("DNSName")) or "").strip().rstrip(".").lower()
        if not dns_name:
            return frozenset()
        hosts = {dns_name}
        short_name = dns_name.split(".", 1)[0].strip()
        if short_name:
            hosts.add(short_name)
        return frozenset(hosts)
    except Exception:
        return frozenset()


def get_local_tailscale_origins() -> List[str]:
    """Return CORS-safe http/https origin strings for this node's Tailscale MagicDNS hostnames."""
    origins: List[str] = []
    for host in sorted(get_local_tailscale_hosts()):
        origins.append(f"https://{host}")
        origins.append(f"http://{host}")
        origins.append(f"http://{host}:5000")
        origins.append(f"https://{host}:5000")
    return origins


def is_allowed_origin(origin: Optional[str], req_host: Optional[str] = None) -> bool:
    """Validate `Origin` or `Referer` against localhost, req_host, Tailscale IPs/MagicDNS, and CORS allowlist."""
    if not isinstance(origin, str) or not origin.strip():
        return False
    raw_origin = origin.strip()
    if raw_origin.lower() == "null":
        return False

    try:
        parsed = urlparse(raw_origin)
    except ValueError:
        return False

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https", "ws", "wss"):
        return False

    origin_host = (parsed.hostname or "").lower().rstrip(".")
    if not origin_host:
        return False

    origin_base = f"{scheme}://{parsed.netloc}".lower()
    for configured in get_settings().CORS_ALLOWED_ORIGINS:
        if origin_base == configured.rstrip("/").lower():
            return True

    local_ts_hosts = get_local_tailscale_hosts()
    allowed_hosts = {"localhost", "127.0.0.1", "::1"} | set(local_ts_hosts)
    if isinstance(req_host, str) and req_host.strip():
        try:
            req_parsed = urlparse(f"//{req_host.strip()}")
            req_hostname = (req_parsed.hostname or "").lower().rstrip(".")
            if req_hostname and (
                req_hostname in ("localhost", "127.0.0.1", "::1", "testserver")
                or req_hostname in local_ts_hosts
                or is_tailscale_or_local(req_hostname, allow_testclient=False)
            ):
                allowed_hosts.add(req_hostname)
        except ValueError:
            pass

    if origin_host in allowed_hosts:
        return True

    return is_tailscale_or_local(origin_host, allow_testclient=False)


def build_cors_origin_regex() -> str:
    """Return strict regex matching localhost, 127.0.0.1, [::1], and Tailscale IPs."""
    return _CORS_ORIGIN_REGEX


class _PayloadTooLarge(Exception):
    """Internal signal raised when streaming HTTP request body exceeds MAX_CONTENT_LENGTH."""


async def _send_json_error(
    send: Send,
    status_code: int,
    message: str,
    *,
    extra: Optional[dict[str, Any]] = None,
) -> None:
    payload: dict[str, Any] = {"status": "error", "message": message}
    if extra:
        payload.update(extra)
    body = json.dumps(payload).encode("utf-8")
    headers = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(body)).encode("ascii")),
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"SAMEORIGIN"),
        (b"referrer-policy", b"strict-origin-when-cross-origin"),
        (b"content-security-policy", DEFAULT_CSP.encode("ascii")),
    ]
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": headers,
        }
    )
    await send(
        {
            "type": "http.response.body",
            "body": body,
            "more_body": False,
        }
    )


async def _reject_websocket(send: Send, code: int = 1008, reason: str = "Forbidden") -> None:
    await send(
        {
            "type": "websocket.close",
            "code": code,
            "reason": reason,
        }
    )


class SecurityPerimeterMiddleware:
    """
    Pure ASGI security perimeter enforcing:
    1. Tailscale Funnel rejection (`Tailscale-Funnel-Request`)
    2. Private Tailscale / localhost IP allowlist (plus `X-Forwarded-For` validation)
    3. CSRF `Origin` / `Referer` check on state-mutating HTTP requests and WebSocket handshakes
    4. 50 MB max request body size (`Content-Length` + streaming byte count -> HTTP 413)
    5. Security headers (`setdefault` semantics preserving per-route CSP like Vault sandbox)
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope.get("type")
        if scope_type not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)

        # 1. Block Tailscale Funnel requests (inspect every header occurrence)
        funnel_hdrs = headers.getlist("tailscale-funnel-request")
        if any(h.strip() for h in funnel_hdrs if isinstance(h, str)):
            msg = "Forbidden: OmniDash is restricted to private Tailscale devices only."
            if scope_type == "websocket":
                await _reject_websocket(send, code=1008, reason=msg)
            else:
                await _send_json_error(send, 403, msg)
            return

        # 2. Enforce private Tailscale / localhost IP perimeter
        client = scope.get("client")
        client_host = client[0] if client else ""
        allow_testclient = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        ip_allowed = is_tailscale_or_local(client_host, allow_testclient=allow_testclient)

        xff_vals = headers.getlist("x-forwarded-for")
        if ip_allowed and xff_vals:
            hops = [
                h.strip()
                for val in xff_vals
                for h in val.split(",")
                if h.strip()
            ]
            if not hops or any(not is_tailscale_or_local(h, allow_testclient=False) for h in hops):
                ip_allowed = False

        if not ip_allowed:
            msg = "Forbidden: OmniDash is restricted to private Tailscale devices only."
            if scope_type == "websocket":
                await _reject_websocket(send, code=1008, reason=msg)
            else:
                await _send_json_error(send, 403, msg)
            return

        req_host = headers.get("host", "")
        req_path = scope.get("path") or "/"
        method = (scope.get("method") or "GET").upper()

        # 3. Sec-Fetch-Site protection on ALL HTTP methods (including GET against XS-leaks/CSRF)
        if scope_type == "http":
            sec_fetch_site = (headers.get("sec-fetch-site") or "").strip().lower()
            sec_fetch_mode = (headers.get("sec-fetch-mode") or "").strip().lower()
            if sec_fetch_site == "cross-site":
                allow_oauth_nav = (
                    method in ("GET", "HEAD")
                    and req_path == "/api/v2/integrations/google/callback"
                    and sec_fetch_mode == "navigate"
                )
                if not allow_oauth_nav:
                    await _send_json_error(
                        send,
                        403,
                        "Forbidden: Cross-site request blocked (Sec-Fetch-Site policy).",
                    )
                    return

        # 4. Single-user session cookie gate (when OMNIDASH_ADMIN_PASSWORD is enforced)
        if is_session_auth_required() and _requires_session_for_request(scope_type, req_path):
            cookie_val = _extract_cookie_from_headers(headers, SESSION_COOKIE_NAME)
            if not verify_session_cookie_value(cookie_val):
                if scope_type == "websocket":
                    await _reject_websocket(send, code=1008, reason="Unauthorized")
                else:
                    await _send_json_error(
                        send,
                        401,
                        "Authentication required",
                        extra={"auth_required": True},
                    )
                return

        # 5. WebSocket CSRF Origin check
        if scope_type == "websocket":
            origin_vals = headers.getlist("origin")
            if origin_vals:
                if any(not is_allowed_origin(ov, req_host) for ov in origin_vals):
                    await _reject_websocket(
                        send,
                        code=1008,
                        reason="Forbidden: Cross-site WebSocket rejected (CSRF protection).",
                    )
                    return
            await self.app(scope, receive, send)
            return

        # 6. HTTP CSRF Origin / Referer check on state-mutating methods
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            origin_vals = [v.strip() for v in headers.getlist("origin") if isinstance(v, str)]
            referer_vals = [v.strip() for v in headers.getlist("referer") if isinstance(v, str)]

            if origin_vals:
                if any(not v or not is_allowed_origin(v, req_host) for v in origin_vals):
                    await _send_json_error(
                        send,
                        403,
                        "Forbidden: Cross-site request rejected (CSRF protection).",
                    )
                    return
            elif referer_vals:
                if any(not v or not is_allowed_origin(v, req_host) for v in referer_vals):
                    await _send_json_error(
                        send,
                        403,
                        "Forbidden: Cross-site request rejected (CSRF protection).",
                    )
                    return
            else:
                await _send_json_error(
                    send,
                    403,
                    "Forbidden: Missing Origin or Referer header (CSRF protection).",
                )
                return

        # 5. Enforce 50 MB request body size cap (Content-Length + streaming guard)
        max_len = get_settings().MAX_CONTENT_LENGTH
        if "content-length" in headers:
            raw_cl = headers.get("content-length", "").strip()
            try:
                content_length = int(raw_cl)
            except ValueError:
                await _send_json_error(send, 400, "Invalid Content-Length header.")
                return
            if content_length < 0:
                await _send_json_error(send, 400, "Invalid Content-Length header.")
                return
            if content_length > max_len:
                await _send_json_error(
                    send,
                    413,
                    "File too large (maximum allowed size is 50 MB)",
                )
                return

        received_bytes = 0
        response_started = False

        async def guarded_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                chunk = message.get("body", b"")
                if chunk:
                    received_bytes += len(chunk)
                    if received_bytes > max_len:
                        raise _PayloadTooLarge()
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
                resp_headers = MutableHeaders(scope=message)
                resp_headers.setdefault("X-Content-Type-Options", "nosniff")
                resp_headers.setdefault("X-Frame-Options", "SAMEORIGIN")
                resp_headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                resp_headers.setdefault("Content-Security-Policy", DEFAULT_CSP)
            await send(message)

        try:
            await self.app(scope, guarded_receive, guarded_send)
        except _PayloadTooLarge:
            if not response_started:
                await _send_json_error(
                    send,
                    413,
                    "File too large (maximum allowed size is 50 MB)",
                )
