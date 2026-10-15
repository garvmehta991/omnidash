"""
Vault & Drive Filesystem API Endpoints.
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
)

vault_bp = Blueprint("vault", __name__)


@vault_bp.route("/vault/tree", methods=["GET"])
def api_vault_tree():
    tree = build_vault_tree()
    files = [f for f in tree if f.get("type") == "file"]
    return jsonify({"status": "ok", "tree": tree, "files": files})


@vault_bp.route("/vault/files", methods=["GET"])
def api_vault_files():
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
    success, message = delete_vault_item(filename)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@vault_bp.route("/vault/mkdir", methods=["POST"])
def api_vault_mkdir():
    data = request.get_json() or {}
    path = data.get("path", "").strip()
    success, message = create_vault_folder(path)
    if not success:
        return jsonify({"status": "error", "message": message}), 400
    return jsonify({"status": "ok", "message": message})


@vault_bp.route("/vault/upload", methods=["POST"])
def api_vault_upload():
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
    data = request.get_json() or {}
    old_path = data.get("old_path", "").strip()
    new_path = data.get("new_path", "").strip()
    success, msg = rename_vault_item(old_path, new_path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 400
    return jsonify({"status": "ok", "message": msg})


@vault_bp.route("/vault/delete", methods=["POST", "DELETE"])
def api_vault_delete():
    data = request.get_json() or {}
    path = data.get("path", "").strip() or request.args.get("path", "")
    success, msg = delete_vault_item(path)
    if not success:
        return jsonify({"status": "error", "message": msg}), 404
    return jsonify({"status": "ok", "message": msg})


@vault_bp.route("/vault/batch-delete", methods=["POST"])
def api_vault_batch_delete():
    data = request.get_json() or {}
    paths = data.get("paths") or []
    res = batch_delete_vault_items(paths)
    return jsonify({"status": "ok", **res})


@vault_bp.route("/vault/move", methods=["POST"])
def api_vault_move():
    data = request.get_json() or {}
    sources = data.get("source_paths") or []
    if not sources and data.get("source_path"):
        sources = [data.get("source_path")]
    target_folder = data.get("target_folder", "").strip()

    res = move_vault_items(sources, target_folder)
    if res.get("status") == "error":
        return jsonify(res), 400
    return jsonify(res)
