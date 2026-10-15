"""
Gmail Inbox Event Connector API Endpoints (Phase 6).
"""

from flask import Blueprint, jsonify, request, redirect
from backend.services.inbox import (
    is_inbox_connected,
    is_inbox_configured,
    get_oauth_authorization_url,
    exchange_code_for_tokens,
    sync_gmail_inbox,
    save_inbox_candidate_to_deadlines,
    dismiss_inbox_candidate,
)
from backend.services.db import db_list_inbox_items, db_get_inbox_item

inbox_bp = Blueprint("inbox", __name__)


@inbox_bp.route("/inbox", methods=["GET"])
def api_inbox_list():
    """Returns list of pending inbox candidates and connectivity state."""
    status = request.args.get("status", "pending")
    items = db_list_inbox_items(status=status)
    return jsonify({
        "status": "ok",
        "connected": is_inbox_connected(),
        "configured": is_inbox_configured(),
        "items": items,
        "count": len(items),
    })


@inbox_bp.route("/inbox/sync", methods=["POST"])
def api_inbox_sync():
    """Triggers Gmail sync for recent event messages."""
    days_back = int(request.args.get("days", 7))
    ok, res = sync_gmail_inbox(days_back=days_back)
    if not ok:
        status_code = 401 if res.get("error") == "not_authenticated" else 400
        return jsonify({"status": "error", **res}), status_code

    pending = db_list_inbox_items(status="pending")
    return jsonify({
        "status": "ok",
        **res,
        "items": pending,
        "count": len(pending),
    })


@inbox_bp.route("/inbox/<item_id>/save", methods=["POST"])
def api_inbox_save(item_id):
    """Converts a pending inbox candidate to an academic deadline and marks it saved."""
    ok, msg = save_inbox_candidate_to_deadlines(item_id)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 404
    return jsonify({"status": "ok", "message": msg})


@inbox_bp.route("/inbox/<item_id>/dismiss", methods=["POST"])
def api_inbox_dismiss(item_id):
    """Marks a candidate as dismissed."""
    ok, msg = dismiss_inbox_candidate(item_id)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 404
    return jsonify({"status": "ok", "message": msg})


@inbox_bp.route("/inbox/auth/url", methods=["GET"])
def api_inbox_auth_url():
    """Generates the Google OAuth authorization URL for read-only Gmail access."""
    redirect_uri = request.args.get("redirect_uri")
    if not redirect_uri:
        # Construct redirect URI based on current request host
        redirect_uri = request.host_url.rstrip("/") + "/api/inbox/auth/callback"

    url = get_oauth_authorization_url(redirect_uri)
    if not url:
        return jsonify({
            "status": "error",
            "message": "OAuth credentials not configured. Please place credentials.json in project root."
        }), 400
    return jsonify({"status": "ok", "url": url, "redirect_uri": redirect_uri})


@inbox_bp.route("/inbox/auth/callback", methods=["GET"])
def api_inbox_auth_callback():
    """Handles OAuth redirect callback and exchanges code for credentials."""
    code = request.args.get("code")
    err = request.args.get("error")

    if err:
        return jsonify({"status": "error", "message": f"OAuth error: {err}"}), 400
    if not code:
        return jsonify({"status": "error", "message": "Missing authorization code"}), 400

    redirect_uri = request.base_url
    ok, msg = exchange_code_for_tokens(code, redirect_uri)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 400

    # Sync immediately upon successful authentication
    sync_gmail_inbox(days_back=7)

    # Redirect user back to dashboard with notification
    return redirect("/?inbox_connected=1")
