"""OmniDash Application Factory & Main Engine."""

import gzip
import ipaddress
import os
from flask import Flask, jsonify, request
from backend.core.config import settings

_COMPRESSIBLE_MIMETYPES = {
    "text/html",
    "text/css",
    "text/plain",
    "text/markdown",
    "application/json",
    "application/javascript",
    "text/javascript",
    "image/svg+xml",
}


def _is_tailscale_or_local(addr: str) -> bool:
    if not addr:
        return False
    try:
        ip = ipaddress.ip_address(addr.split("%")[0].strip())
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return any(ip in net for net in settings.ALLOWED_NETWORKS)
    except ValueError:
        return False


def create_app():
    templates_dir = os.path.join(settings.BASE_DIR, "frontend", "templates")
    static_dir = os.path.join(settings.BASE_DIR, "frontend", "static")

    app = Flask(
        __name__,
        template_folder=templates_dir,
        static_folder=static_dir,
    )
    app.config["MAX_CONTENT_LENGTH"] = settings.MAX_CONTENT_LENGTH
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    from backend.core.logging_config import setup_logging
    setup_logging()

    @app.before_request
    def restrict_to_tailscale_and_local():
        # Block public internet requests routed via Tailscale Funnel
        if request.headers.get("Tailscale-Funnel-Request"):
            return jsonify({
                "status": "error",
                "message": "Forbidden: OmniDash is restricted to private Tailscale devices only."
            }), 403
        if not _is_tailscale_or_local(request.remote_addr):
            return jsonify({
                "status": "error",
                "message": "Forbidden: OmniDash is restricted to private Tailscale devices only."
            }), 403

        # CSRF Protection: verify Origin and Referer on state-modifying requests
        if request.method in ("POST", "PUT", "DELETE", "PATCH"):
            origin = request.headers.get("Origin") or request.headers.get("Referer")
            if origin:
                from urllib.parse import urlparse
                parsed = urlparse(origin)
                origin_host = (parsed.hostname or "").lower()
                req_host = (request.host or "").split(":")[0].lower()
                allowed_hosts = {"localhost", "127.0.0.1", req_host}
                if origin_host and origin_host not in allowed_hosts and not _is_tailscale_or_local(origin_host):
                    return jsonify({
                        "status": "error",
                        "message": "Forbidden: Cross-site request rejected (CSRF protection)."
                    }), 403

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Content-Security-Policy", "base-uri 'self'; object-src 'self'; frame-ancestors 'self';")
        return response

    @app.after_request
    def compress_response(response):
        if (
            response.direct_passthrough
            or response.status_code < 200
            or response.status_code >= 300
            or "Content-Encoding" in response.headers
            or "gzip" not in request.headers.get("Accept-Encoding", "").lower()
            or response.mimetype not in _COMPRESSIBLE_MIMETYPES
        ):
            return response

        data = response.get_data()
        if len(data) < 512:
            return response

        compressed = gzip.compress(data, compresslevel=6)
        response.set_data(compressed)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Content-Length"] = str(len(compressed))
        vary = response.headers.get("Vary", "")
        if "Accept-Encoding" not in vary:
            response.headers["Vary"] = f"{vary}, Accept-Encoding".lstrip(", ")
        return response

    @app.errorhandler(413)
    def request_entity_too_large(error):
        return jsonify({
            "status": "error",
            "message": "File too large (maximum allowed size is 50 MB)"
        }), 413

    @app.context_processor
    def inject_ritual_context():
        try:
            from backend.services.db import db_get_ritual_status
            ritual_status = db_get_ritual_status()
        except Exception:
            ritual_status = {"streak": 1, "count": 0, "completed": False, "commitments": {}}
        try:
            from backend.services.config import load_courses
            courses = load_courses()
        except Exception:
            courses = {}
        return {
            "ritual_status": ritual_status,
            "courses": courses,
            "asset_version": settings.ASSET_VERSION,
        }

    # Initialize SQLite database schema
    from backend.services.db import init_db
    init_db()

    # Import and register blueprints (/api and /api/v1)
    from backend.views.pages import pages_bp
    from api.v1.api import api_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(api_bp, name="api_v1", url_prefix="/api/v1")

    @app.route("/healthz")
    def healthz():
        return jsonify({"status": "ok", "service": "omnidash"}), 200

    @app.route("/manifest.json")
    def manifest():
        return app.send_static_file("manifest.json")

    @app.route("/calendar.ics")
    def calendar_feed_root():
        from api.v1.routes.calendar import get_calendar_feed
        return get_calendar_feed()

    @app.route("/quick-capture", methods=["GET", "POST"])
    def quick_capture_root():
        from api.v1.routes.capture import api_quick_capture
        return api_quick_capture()

    @app.route("/sw.js")
    def service_worker():
        response = app.send_static_file("sw.js")
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Content-Type"] = "application/javascript"
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response

    # NOTE: Background watchers (CF and Contests) are intentionally NOT started
    # inside create_app() to keep create_app() import-safe and prevent duplicate
    # threads under Gunicorn master preloading. They are managed explicitly via
    # start_watchers() in gunicorn.conf.py (post_fork) or app.py (__main__).
    return app


app = create_app
