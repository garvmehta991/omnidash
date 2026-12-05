"""
Calendar Feed Blueprint.
Serves RFC 5545 iCalendar (.ics) feed of deadlines and programming contests.
"""

import hmac
from flask import Blueprint, Response, request, jsonify
from backend.core.config import settings
from backend.services.calendar import generate_calendar_ics

calendar_bp = Blueprint("calendar", __name__)


@calendar_bp.route("/calendar.ics", methods=["GET"])
def get_calendar_feed():
    """Serves RFC 5545 iCalendar feed."""
    token = settings.CALENDAR_FEED_TOKEN
    if token:
        provided = request.args.get("token", "").strip()
        if not provided or not hmac.compare_digest(provided, token):
            return jsonify({
                "status": "error",
                "message": "Unauthorized: invalid or missing calendar feed token"
            }), 401

    ics_content = generate_calendar_ics()
    response = Response(ics_content, mimetype="text/calendar; charset=utf-8")
    response.headers["Content-Disposition"] = 'inline; filename="omnidash_calendar.ics"'
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response
