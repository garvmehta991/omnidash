"""
Vault & Drive Filesystem API Endpoints.
Guards all filesystem interactions with mount checks returning HTTP 503 when the
external drive is unmounted/offline.
"""

from flask import Blueprint, jsonify, request
from backend.services import (
    build_vault_tree,
    delete_vault_item,
    create_vault_folder,
    save_vault_upload,
    rename_vault_item,
    batch_delete_vault_items,
    move_vault_items,
    is_vault_mounted,
    get_vault_dir,
    scan_removable_drives,
    configure_vault_drive,
    write_heartbeat,
)
from api.v1.schemas import require_json_dict

vault_bp = Blueprint("vault", __name__)


def _check_mount():
    """Returns 503 JSON error if vault drive is offline or unmounted."""
    if not is_vault_mounted():
        return jsonify({
            "status": "error",
            "error": "drive_offline",
            "message": "Vault drive is offline or not mounted"
        }), 503
    return None


@vault_bp.route("/vault/status", methods=["GET"])
def api_vault_status():
    """Returns the current mount status, active directory, and detected removable drives."""
    return jsonify({
        "status": "ok",
        "mounted": is_vault_mounted(),
        "vault_dir": get_vault_dir(),
        "removable_drives": scan_removable_drives(),
    })


@vault_bp.route("/vault/configure-drive", methods=["POST"])
def api_vault_configure_drive():
    """Configures the external vault drive path and optionally migrates existing files."""
    data, err = require_json_dict()
    if err:
        return err
    target_dir = str(data.get("vault_dir", "")).strip()
    migrate = bool(data.get("migrate", False))
    ok, msg = configure_vault_drive(target_dir, migrate=migrate)
    if not ok:
        return jsonify({"status": "error", "message": msg}), 400
    return jsonify({
        "status": "ok",
        "message": msg,
        "vault_dir": get_vault_dir(),
        "mounted": is_vault_mounted()
    })


@vault_bp.route("/vault/heartbeat", methods=["POST"])
def api_vault_heartbeat():
    """Touches a heartbeat file on the active vault drive to keep mechanical HDDs awake."""
    ok = write_heartbeat()
    if not ok:
        return jsonify({
            "status": "error",
            "error": "drive_offline",
            "message": "Vault drive is offline"
        }), 503
    return jsonify({"status": "ok", "message": "Heartbeat updated"})


@vault_bp.route("/vault/tree", methods=["GET"])
def api_vault_tree():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    tree = build_vault_tree()
    files = [f for f in tree if f.get("type") == "file"]
    folders = [f for f in tree if f.get("type") == "folder"]
    return jsonify({"status": "ok", "tree": tree, "files": files, "folders": folders})


@vault_bp.route("/vault/files", methods=["GET"])
def api_vault_files():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    tree = build_vault_tree()

    def get_all_files(items):
        res = []
        for item in items:
            if item.get("type") == "file":
                res.append(item)
            elif item.get("type") == "folder" and "children" in item:
                res.extend(get_all_files(item["children"]))
        return res

    return jsonify({"status": "ok", "files": get_all_files(tree)})


@vault_bp.route("/vault/files/<path:filename>", methods=["DELETE"])
def api_vault_delete_file_compat(filename):
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    success, message = delete_vault_item(filename)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@vault_bp.route("/vault/mkdir", methods=["POST"])
def api_vault_mkdir():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    data, err = require_json_dict()
    if err:
        return err
    path = str(data.get("path", "")).strip()
    success, message = create_vault_folder(path)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@vault_bp.route("/vault/upload", methods=["POST"])
def api_vault_upload():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    if "file" not in request.files:
        return jsonify({"status": "error", "message": "No file uploaded"}), 400
    file_obj = request.files["file"]
    path_param = request.form.get("path", "").strip()

    success, res = save_vault_upload(file_obj, path_param)
    if not success:
        return jsonify({"status": "error", "message": res.get("message", "Upload failed")}), 400
    return jsonify({"status": "ok", **res})


@vault_bp.route("/vault/rename", methods=["POST"])
def api_vault_rename():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    data, err = require_json_dict()
    if err:
        return err
    old_path = str(data.get("old_path", "")).strip()
    new_path = str(data.get("new_path", "")).strip()
    success, msg = rename_vault_item(old_path, new_path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 400
    return jsonify({"status": "ok", "message": msg})


@vault_bp.route("/vault/delete", methods=["POST", "DELETE"])
def api_vault_delete():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    data = request.get_json(silent=True)
    if data is not None and not isinstance(data, dict):
        return jsonify({"status": "error", "message": "Payload must be a JSON object"}), 400
    data = data or {}
    path = str(data.get("path", "")).strip() or str(request.args.get("path", "")).strip()
    success, msg = delete_vault_item(path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 404
    return jsonify({"status": "ok", "message": msg})


@vault_bp.route("/vault/batch-delete", methods=["POST"])
def api_vault_batch_delete():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    data, err = require_json_dict()
    if err:
        return err
    paths = data.get("paths")
    if not isinstance(paths, list):
        return jsonify({"status": "error", "message": "'paths' must be a list"}), 400
    res = batch_delete_vault_items(paths)
    return jsonify({"status": "ok", **res})


@vault_bp.route("/vault/move", methods=["POST"])
def api_vault_move():
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    data, err = require_json_dict()
    if err:
        return err
    sources = data.get("source_paths")
    if sources is None and data.get("source_path"):
        sources = [data.get("source_path")]
    if not isinstance(sources, list):
        return jsonify({"status": "error", "message": "'source_paths' must be a list"}), 400
    target_folder = str(data.get("target_folder", "")).strip()

    res = move_vault_items(sources, target_folder)
    if res.get("status") == "error":
        return jsonify(res), 400
    return jsonify(res)


import threading

_gdrive_sync_lock = threading.Lock()
_gdrive_sync_running = False
_last_gdrive_sync_res: dict = {}


@vault_bp.route("/vault/sync-gdrive", methods=["POST"])
def api_vault_sync_gdrive():
    """Triggers background synchronization of Google Drive folders to the external vault."""
    global _gdrive_sync_running, _last_gdrive_sync_res
    offline_err = _check_mount()
    if offline_err:
        return offline_err

    with _gdrive_sync_lock:
        if _gdrive_sync_running:
            return jsonify({
                "status": "running",
                "message": "Google Drive sync is already in progress"
            }), 409
        _gdrive_sync_running = True

    def _worker():
        global _gdrive_sync_running, _last_gdrive_sync_res
        try:
            from scripts.sync_gdrive import sync_all_google_drive
            _last_gdrive_sync_res = sync_all_google_drive()
        except Exception as e:
            _last_gdrive_sync_res = {"status": "error", "message": str(e)}
        finally:
            with _gdrive_sync_lock:
                _gdrive_sync_running = False

    threading.Thread(target=_worker, daemon=True).start()
    return jsonify({
        "status": "started",
        "message": "Google Drive sync started in background"
    })


@vault_bp.route("/vault/sync-gdrive/status", methods=["GET"])
def api_vault_sync_gdrive_status():
    """Returns the current status of Google Drive synchronization."""
    from scripts.sync_gdrive import is_rclone_configured
    return jsonify({
        "status": "ok",
        "running": _gdrive_sync_running,
        "configured": is_rclone_configured(),
        "last_result": _last_gdrive_sync_res,
    })
