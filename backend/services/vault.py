"""
Vault & Drive Filesystem Service
High-performance file operations, secure path traversal sanitization,
directory scanning, upload handling, and batch operations for user_vault.
"""

import os
from backend.core.config import settings, USER_VAULT_DIR, DATA_DIR, PROJECT_ROOT
import shutil
import time
import threading
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from werkzeug.utils import secure_filename

os.makedirs(USER_VAULT_DIR, exist_ok=True)

_vault_tree_cache: Optional[List[Dict[str, Any]]] = None
_vault_cache_time: float = 0.0
_vault_lock = threading.Lock()
VAULT_CACHE_TTL = 10.0  # 10s TTL for fast navigation


def invalidate_vault_cache():
    """Invalidates the in-memory vault tree cache upon mutation."""
    global _vault_tree_cache, _vault_cache_time
    with _vault_lock:
        _vault_tree_cache = None
        _vault_cache_time = 0.0

IST = settings.IST

ALLOWED_VAULT_EXTENSIONS = {
    "md", "markdown", "txt", "pdf", "cpp", "hpp", "h", "c", "py", "json", "csv", "log",
    "png", "jpg", "jpeg", "gif", "webp", "svg"
}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}



def get_safe_vault_path(rel_path: str) -> Optional[str]:
    """
    Resolves relative path inside USER_VAULT_DIR.
    Prevents path traversal attacks (e.g. '../', absolute paths, prefix bypass).
    """
    if not rel_path:
        return USER_VAULT_DIR
    norm = os.path.normpath(rel_path.strip().lstrip("/\\"))
    if norm.startswith("..") or os.path.isabs(norm):
        return None
    full_path = os.path.abspath(os.path.join(USER_VAULT_DIR, norm))
    vault_root = os.path.abspath(USER_VAULT_DIR)
    if not (full_path == vault_root or full_path.startswith(vault_root + os.sep)):
        return None
    return full_path


def format_bytes(size: int) -> str:
    """Formats raw byte count into a human-readable string."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    else:
        return f"{size / (1024 * 1024):.1f} MB"


def _scan_vault_dir(current_dir: str) -> List[Dict[str, Any]]:
    if not os.path.exists(current_dir):
        return []

    items = []
    try:
        with os.scandir(current_dir) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue

                rel_path = os.path.relpath(entry.path, USER_VAULT_DIR).replace(os.sep, "/")
                if entry.is_dir(follow_symlinks=False):
                    items.append({
                        "type": "folder",
                        "name": entry.name,
                        "path": rel_path,
                        "children": _scan_vault_dir(entry.path)
                    })
                elif entry.is_file(follow_symlinks=False):
                    ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
                    try:
                        stat = entry.stat()
                        size = stat.st_size
                        mtime_dt = datetime.fromtimestamp(stat.st_mtime, tz=IST)
                        mtime_str = mtime_dt.strftime("%d %b %Y, %I:%M %p")
                    except OSError:
                        size = 0
                        mtime_str = "—"

                    items.append({
                        "type": "file",
                        "name": entry.name,
                        "path": rel_path,
                        "ext": ext,
                        "size": size,
                        "size_str": format_bytes(size),
                        "mtime": mtime_str,
                        "is_md": ext in ["md", "markdown", "txt"],
                        "is_pdf": ext == "pdf",
                        "is_image": ext in IMAGE_EXTENSIONS,
                        "download_url": f"/vault/{rel_path}",
                        "view_url": f"/drive?file={rel_path}"
                    })

    except Exception:
        return []

    items.sort(key=lambda x: (0 if x["type"] == "folder" else 1, x["name"].lower()))
    return items


def build_vault_tree(current_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Scans the vault directory with in-memory caching to avoid repeated disk stat calls across 700+ files.
    """
    global _vault_tree_cache, _vault_cache_time
    is_root = not current_dir or os.path.abspath(current_dir) == os.path.abspath(USER_VAULT_DIR)

    if is_root:
        now = time.time()
        with _vault_lock:
            if _vault_tree_cache is not None and (now - _vault_cache_time < VAULT_CACHE_TTL):
                return _vault_tree_cache

        tree = _scan_vault_dir(USER_VAULT_DIR)
        with _vault_lock:
            _vault_tree_cache = tree
            _vault_cache_time = time.time()
        return tree

    return _scan_vault_dir(current_dir)


def create_vault_folder(rel_path: str) -> Tuple[bool, str]:
    """Creates a new folder at rel_path inside USER_VAULT_DIR."""
    if not rel_path or rel_path.strip() in ("", ".", "/"):
        return False, "No valid folder path provided"
    target = get_safe_vault_path(rel_path)
    vault_root = os.path.abspath(USER_VAULT_DIR)
    if not target or os.path.abspath(target) == vault_root:
        return False, "Invalid destination path"
    try:
        os.makedirs(target, exist_ok=True)
        invalidate_vault_cache()
        return True, f"Folder created: {rel_path}"
    except Exception as e:
        return False, str(e)


def save_vault_upload(file_obj, rel_folder: str = "") -> Tuple[bool, Dict[str, Any]]:
    """Saves an uploaded file to rel_folder in user vault with extension verification and deduplication."""
    if not file_obj or not file_obj.filename:
        return False, {"message": "No file selected"}

    clean_name = secure_filename(file_obj.filename)
    if not clean_name:
        clean_name = f"uploaded_doc_{int(time.time())}.md"

    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in ALLOWED_VAULT_EXTENSIONS:
        return False, {"message": f"File type .{ext} not allowed"}

    dest_dir = get_safe_vault_path(rel_folder) if rel_folder else USER_VAULT_DIR
    if not dest_dir:
        return False, {"message": "Invalid destination folder"}

    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, clean_name)

    # Avoid silent clobbering: auto-deduplicate filename if file already exists
    if os.path.exists(dest_path):
        base, extension = os.path.splitext(clean_name)
        counter = 1
        while os.path.exists(dest_path):
            dest_path = os.path.join(dest_dir, f"{base} ({counter}){extension}")
            counter += 1
        clean_name = os.path.basename(dest_path)

    file_obj.save(dest_path)
    invalidate_vault_cache()

    rel_path = os.path.relpath(dest_path, USER_VAULT_DIR).replace(os.sep, "/")
    return True, {
        "filename": clean_name,
        "path": rel_path,
        "message": "File uploaded successfully"
    }


def rename_vault_item(old_path: str, new_path: str) -> Tuple[bool, str]:
    """Renames a file or folder in USER_VAULT_DIR."""
    if not old_path or not new_path:
        return False, "Both old and new paths required"
    old_target = get_safe_vault_path(old_path)
    new_target = get_safe_vault_path(new_path)
    vault_root = os.path.abspath(USER_VAULT_DIR)
    if not old_target or not new_target or not os.path.exists(old_target):
        return False, "Invalid paths or file not found"
    if os.path.abspath(old_target) == vault_root or os.path.abspath(new_target) == vault_root:
        return False, "Cannot rename root vault directory"

    try:
        os.makedirs(os.path.dirname(new_target), exist_ok=True)
        os.rename(old_target, new_target)
        invalidate_vault_cache()
        return True, f"Renamed to {new_path}"
    except Exception as e:
        return False, str(e)


def delete_vault_item(rel_path: str) -> Tuple[bool, str]:
    """Deletes a file or directory at rel_path. Strictly guards against root deletion."""
    if not rel_path or rel_path.strip() in ("", ".", "/"):
        return False, "Cannot delete root vault directory"
    target = get_safe_vault_path(rel_path)
    vault_root = os.path.abspath(USER_VAULT_DIR)
    if not target or not os.path.exists(target):
        return False, "Path not found"
    if os.path.abspath(target) == vault_root:
        return False, "Cannot delete root vault directory"

    try:
        if os.path.isdir(target):
            shutil.rmtree(target)
        else:
            os.remove(target)
        invalidate_vault_cache()
        return True, f"Deleted {rel_path}"
    except Exception as e:
        return False, str(e)


def batch_delete_vault_items(paths: List[str]) -> Dict[str, Any]:
    """Deletes a list of files or folders from the vault."""
    deleted = []
    errors = []
    vault_root = os.path.abspath(USER_VAULT_DIR)
    for p in paths:
        if not p or p.strip() in ("", ".", "/"):
            errors.append(f"{p}: Cannot delete root vault directory")
            continue
        target = get_safe_vault_path(p)
        if target and os.path.exists(target):
            if os.path.abspath(target) == vault_root:
                errors.append(f"{p}: Cannot delete root vault directory")
                continue
            try:
                if os.path.isdir(target):
                    shutil.rmtree(target)
                else:
                    os.remove(target)
                deleted.append(p)
            except Exception as e:
                errors.append(f"{p}: {str(e)}")
        else:
            errors.append(f"{p}: not found")
    if deleted:
        invalidate_vault_cache()
    return {"deleted": deleted, "errors": errors}


def move_vault_items(source_paths: List[str], target_folder: str) -> Dict[str, Any]:
    """Moves multiple items to target_folder inside the vault."""
    target_dir = get_safe_vault_path(target_folder) if target_folder else USER_VAULT_DIR
    if target_dir is None or not os.path.isdir(target_dir):
        return {"status": "error", "message": "Target folder does not exist"}

    moved = []
    errors = []
    for src in source_paths:
        src_path = get_safe_vault_path(src)
        if not src_path or not os.path.exists(src_path):
            errors.append(f"{src}: not found")
            continue

        dest_path = os.path.join(target_dir, os.path.basename(src_path))
        if os.path.abspath(src_path) == os.path.abspath(dest_path):
            continue

        try:
            shutil.move(src_path, dest_path)
            moved.append(src)
        except Exception as e:
            errors.append(f"{src}: {str(e)}")

    if moved:
        invalidate_vault_cache()
    return {"status": "ok", "moved": moved, "errors": errors}
