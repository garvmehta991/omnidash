"""
Gmail & Email Inbox Event Connector API Endpoints (Phase 6).
Supports direct Google App Password IMAP SSL & Google Cloud OAuth 2.0.
"""

from flask import Blueprint, jsonify, request, redirect, send_file
import os
from backend.services.inbox import (
    get_email_service_status,
    save_imap_config,
    disconnect_email,
    sync_email_inbox,
    get_oauth_authorization_url,
    exchange_code_for_tokens,
    save_inbox_candidate_to_deadlines,
    dismiss_inbox_candidate,
    fetch_email_details_on_demand,
    save_attachment_to_vault,
)
from backend.services.db import db_list_inbox_items, db_get_inbox_item

inbox_bp = Blueprint("inbox", __name__)


@inbox_bp.route("/inbox", methods=["GET"])
def api_inbox_list():
    """Returns list of pending inbox candidates and connectivity state."""
    status = request.args.get("status", "pending")
    items = db_list_inbox_items(status=status)
    conn_info = get_email_service_status()
    return jsonify({
        "status": "ok",
        "connected": conn_info["connected"],
        "configured": conn_info["configured"],
        "email_address": conn_info["email_address"],
        "mode": conn_info["mode"],
        "last_synced": conn_info["last_synced"],
        "items": items,
        "count": len(items),
    })


@inbox_bp.route("/inbox/config", methods=["GET", "POST"])
def api_inbox_config():
    """
    GET: Returns current email connection configuration and status.
    POST: Configures Google App Password IMAP connection for direct inbox scanning.
    """
    if request.method == "GET":
        return jsonify(get_email_service_status())

    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    email_addr = (payload.get("email") or "garvmehta441@gmail.com").strip()
    app_password = (payload.get("app_password") or "").strip()

    if not app_password:
        return jsonify({
            "status": "error",
            "message": "App Password is required. Generate one at https://myaccount.google.com/apppasswords"
        }), 400

    ok, msg = save_imap_config(email_addr, app_password)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 400

    # Trigger immediate initial sync
    sync_ok, sync_res = sync_email_inbox(days_back=7)
    pending = db_list_inbox_items(status="pending")

    return jsonify({
        "status": "ok",
        "message": msg,
        "sync_result": sync_res if sync_ok else None,
        "items": pending,
        "count": len(pending),
    })


@inbox_bp.route("/inbox/disconnect", methods=["POST"])
def api_inbox_disconnect():
    """Disconnects email credentials and resets inbox connection."""
    disconnect_email()
    return jsonify({
        "status": "ok",
        "message": "Email disconnected successfully"
    })


@inbox_bp.route("/inbox/sync", methods=["POST"])
def api_inbox_sync():
    """Triggers email sync (via IMAP or OAuth) for recent event and deadline messages."""
    days_back = int(request.args.get("days", 7))
    ok, res = sync_email_inbox(days_back=days_back)
    if not ok:
        status_code = 401 if res.get("error") in ("not_authenticated", "not_configured", "auth_failed") else 400
        return jsonify({"status": "error", **res}), status_code

    pending = db_list_inbox_items(status="pending")
    return jsonify({
        "status": "ok",
        **res,
        "items": pending,
        "count": len(pending),
    })


@inbox_bp.route("/inbox/<item_id>", methods=["GET"])
def api_inbox_get_item(item_id):
    """Retrieves details of a single inbox candidate with on-demand attachment enrichment."""
    item = fetch_email_details_on_demand(item_id)
    if not item:
        return jsonify({"status": "error", "message": "Candidate not found"}), 404
    return jsonify({"status": "ok", "item": item})


@inbox_bp.route("/inbox/<item_id>/attachment/<int:att_idx>", methods=["GET"])
def api_inbox_get_attachment(item_id, att_idx):
    """Streams an email attachment safely for download or preview."""
    item = db_get_inbox_item(item_id)
    if not item:
        return jsonify({"status": "error", "message": "Candidate not found"}), 404

    attachments = item.get("attachments") or []
    if att_idx < 0 or att_idx >= len(attachments):
        return jsonify({"status": "error", "message": "Attachment not found"}), 404

    att = attachments[att_idx]
    file_path = att.get("file_path")
    if not file_path or not os.path.exists(file_path):
        return jsonify({"status": "error", "message": "Attachment file missing from storage"}), 404

    return send_file(
        file_path,
        mimetype=att.get("content_type", "application/octet-stream"),
        as_attachment=True,
        download_name=att.get("filename", "attachment")
    )


@inbox_bp.route("/inbox/<item_id>/attachment/<int:att_idx>/save-to-vault", methods=["POST"])
def api_inbox_save_attachment_to_vault(item_id, att_idx):
    """Saves an email attachment directly into the active external HDD vault."""
    data = request.get_json(silent=True) or {}
    dest_folder = data.get("dest_folder")
    ok, msg, info = save_attachment_to_vault(item_id, att_idx, custom_dest_dir=dest_folder)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 400
    return jsonify({"status": "ok", "message": msg, **info})


@inbox_bp.route("/inbox/<item_id>/save", methods=["POST"])
def api_inbox_save(item_id):
    """Converts a pending inbox candidate to an academic deadline and marks it saved."""
    data = request.get_json(silent=True) or {}
    custom_title = data.get("title")
    custom_course = data.get("course")
    custom_due_date = data.get("due_date")
    ok, msg = save_inbox_candidate_to_deadlines(
        item_id,
        title=custom_title,
        course=custom_course,
        due_date=custom_due_date
    )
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
        redirect_uri = request.host_url.rstrip("/") + "/api/inbox/auth/callback"

    url = get_oauth_authorization_url(redirect_uri)
    if not url:
        return jsonify({
            "status": "error",
            "message": "OAuth credentials not configured. Please place credentials.json in project root or configure an App Password."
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
    sync_email_inbox(days_back=7)

    return redirect("/?inbox_connected=1")
