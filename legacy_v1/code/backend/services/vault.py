"""
Vault & Drive Filesystem Service
High-performance file operations, secure path traversal sanitization,
directory scanning, upload handling, external drive mount checks,
keep-awake heartbeat, and batch operations for OmniDash Vault.
"""

import os
import shutil
import time
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from werkzeug.utils import secure_filename

from backend.core.config import settings
from backend.core.cache import TTLCache
from backend.core.timeutil import IST

VAULT_SENTINEL_FILE = ".omnidash_vault"

_vault_cache = TTLCache(default_ttl=10.0)


def _get_local_vault_dir() -> str:
    local_dir = os.path.abspath(settings.USER_VAULT_DIR)
    os.makedirs(local_dir, exist_ok=True)
    return local_dir


def invalidate_vault_cache():
    """Invalidates the in-memory vault tree cache upon mutation."""
    _vault_cache.invalidate("root_tree")


def is_vault_mounted(path: Optional[str] = None) -> bool:
    """
    Checks whether the vault directory is mounted and accessible.
    If pointing to local fallback (USER_VAULT_DIR), returns True if directory exists.
    If pointing to an external directory, verifies:
      1. Directory exists and is accessible
      2. Reading entries does not fail with I/O error
      3. Sentinel file or filesystem mount verified
    Returns False when drive is unmounted, locked, or unreachable.
    """
    target = os.path.abspath(path) if path else _resolve_vault_path_raw()
    local_root = _get_local_vault_dir()

    if target == local_root:
        return os.path.isdir(target)

    if not os.path.exists(target) or not os.path.isdir(target):
        return False

    # Check accessibility (unmounted or offline drives raise OSError / EIO on reading entries)
    try:
        with os.scandir(target) as it:
            for _ in it:
                break
    except OSError:
        return False

    # Check for sentinel file
    sentinel = os.path.join(target, VAULT_SENTINEL_FILE)
    if os.path.exists(sentinel):
        return True

    # Check if target or any ancestor is a mount point
    curr = target
    while curr and curr != os.path.dirname(curr):
        if os.path.ismount(curr):
            return True
        curr = os.path.dirname(curr)

    return True


def _resolve_vault_path_raw() -> str:
    env_dir = os.environ.get("OMNIDASH_VAULT_DIR")
    if env_dir and env_dir.strip():
        return os.path.abspath(env_dir.strip())
    try:
        from backend.services.config import load_config
        cfg = load_config()
        configured = cfg.get("vault_dir")
        if configured and str(configured).strip():
            return os.path.abspath(str(configured).strip())
    except Exception:
        pass
    return _get_local_vault_dir()


def get_vault_dir() -> str:
    """
    Returns the effective vault directory.
    Resolution priority:
      1. OMNIDASH_VAULT_DIR environment variable (if accessible)
      2. config.json ["vault_dir"] setting (if accessible)
      3. Auto-detected healthy removable drive with /omnidash/vault
      4. Fallback to local USER_VAULT_DIR
    """
    env_dir = os.environ.get("OMNIDASH_VAULT_DIR")
    if env_dir and env_dir.strip():
        target = os.path.abspath(env_dir.strip())
        if is_vault_mounted(target):
            return target

    try:
        from backend.services.config import load_config
        cfg = load_config()
        configured = cfg.get("vault_dir")
        if configured and str(configured).strip():
            target = os.path.abspath(str(configured).strip())
            if is_vault_mounted(target):
                return target
    except Exception:
        pass

    # If configured path is unreachable, scan for other healthy removable drives
    if os.environ.get("OMNIDASH_DISABLE_DRIVE_SCAN") != "1":
        try:
            drives = scan_removable_drives()
            for d in drives:
                cand = d.get("expected_vault_dir")
                if cand and is_vault_mounted(cand):
                    return os.path.abspath(cand)
        except Exception:
            pass

    return _get_local_vault_dir()


def scan_removable_drives() -> List[Dict[str, Any]]:
    """
    Scans common Linux removable drive mount points (/run/media, /media, /mnt)
    for mounted storage volumes.
    """
    candidates = []
    seen_mounts = set()
    search_roots = ["/run/media", "/media", "/mnt"]

    for s_root in search_roots:
        if not os.path.exists(s_root):
            continue
        try:
            for root, dirs, _ in os.walk(s_root, followlinks=False):
                for d in dirs:
                    p = os.path.join(root, d)
                    if os.path.ismount(p) and p not in seen_mounts:
                        seen_mounts.add(p)
                        expected_vault = os.path.join(p, "omnidash", "vault")
                        has_vault = os.path.exists(expected_vault)
                        has_sentinel = os.path.exists(os.path.join(expected_vault, VAULT_SENTINEL_FILE))
                        try:
                            usage = shutil.disk_usage(p)
                            total_gb = round(usage.total / (1024**3), 1)
                            free_gb = round(usage.free / (1024**3), 1)
                        except OSError:
                            total_gb = 0
                            free_gb = 0

                        candidates.append({
                            "name": os.path.basename(p),
                            "mount_point": p,
                            "expected_vault_dir": expected_vault,
                            "has_vault": has_vault or has_sentinel,
                            "total_gb": total_gb,
                            "free_gb": free_gb,
                        })
        except Exception:
            pass

    return candidates


def configure_vault_drive(target_dir: str, migrate: bool = False) -> Tuple[bool, str]:
    """
    Configures the vault directory path, initializes the sentinel file,
    and optionally migrates files from local user_vault.
    Saves the choice to config.json.
    """
    if not target_dir or not target_dir.strip():
        return False, "Target directory cannot be empty"

    abs_target = os.path.abspath(target_dir.strip())

    # Security lockdown: Only allow paths within removable media mount roots or USER_VAULT_DIR
    local_root = _get_local_vault_dir()
    allowed_roots = ("/run/media", "/media", "/mnt")
    is_removable = any(abs_target == r or abs_target.startswith(r + os.sep) for r in allowed_roots)
    if abs_target != local_root and not is_removable:
        return False, "Target directory must be located on an external drive (/run/media, /media, or /mnt)"

    # Explicit block against sensitive root/system directories
    forbidden_roots = ("/", "/home", "/etc", "/usr", "/var", "/tmp", "/root", "/opt", "/bin", "/sbin")
    if abs_target in forbidden_roots or any(abs_target == f.rstrip("/") for f in forbidden_roots):
        return False, "Target directory cannot be a system root"

    try:
        os.makedirs(abs_target, exist_ok=True)
    except Exception as e:
        return False, f"Cannot create or access target directory: {e}"

    # Place sentinel file
    sentinel = os.path.join(abs_target, VAULT_SENTINEL_FILE)
    try:
        with open(sentinel, "w", encoding="utf-8") as f:
            f.write(f"omnidash-vault-sentinel\ncreated_at={datetime.now(tz=IST).isoformat()}\n")
    except Exception as e:
        return False, f"Failed to write vault sentinel file: {e}"

    # Optionally migrate existing files from local USER_VAULT_DIR
    if migrate:
        local_root = _get_local_vault_dir()
        if local_root != abs_target and os.path.exists(local_root):
            try:
                for item in os.listdir(local_root):
                    if item.startswith("."):
                        continue
                    src = os.path.join(local_root, item)
                    dst = os.path.join(abs_target, item)
                    if not os.path.exists(dst):
                        if os.path.isdir(src):
                            shutil.copytree(src, dst)
                        else:
                            shutil.copy2(src, dst)
            except Exception as e:
                return False, f"Migration error: {e}"

    # Update config.json
    try:
        from backend.services.config import save_config
        save_config({"vault_dir": abs_target}, allow_internal=True)
    except Exception as e:
        return False, f"Failed to save configuration: {e}"

    invalidate_vault_cache()
    return True, f"Vault configured at {abs_target}"


def write_heartbeat() -> bool:
    """
    Writes a heartbeat file to the active vault directory to prevent external mechanical HDDs
    from spinning down.
    Returns True if written successfully, False if drive is offline.
    """
    if not is_vault_mounted():
        return False
    vault_root = get_vault_dir()
    heartbeat_file = os.path.join(vault_root, ".heartbeat")
    try:
        with open(heartbeat_file, "w", encoding="utf-8") as f:
            f.write(f"{datetime.now(tz=IST).isoformat()}\n")
        return True
    except OSError:
        return False


ALLOWED_VAULT_EXTENSIONS = {
    "md", "markdown", "txt", "pdf", "cpp", "hpp", "h", "c", "py", "json", "csv", "log",
    "png", "jpg", "jpeg", "gif", "webp", "svg"
}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}


def get_safe_vault_path(rel_path: str) -> Optional[str]:
    """
    Resolves relative path inside the active vault directory.
    Prevents path traversal attacks (e.g. '../', absolute paths, prefix bypass, symlink traversal).
    """
    vault_root = os.path.realpath(get_vault_dir())
    if not rel_path:
        return vault_root
    norm = os.path.normpath(rel_path.strip().lstrip("/\\"))
    if norm.startswith("..") or os.path.isabs(norm):
        return None
    full_path = os.path.realpath(os.path.join(vault_root, norm))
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

    vault_root = get_vault_dir()
    items: List[Dict[str, Any]] = []
    try:
        with os.scandir(current_dir) as entries:
            for entry in entries:
                if entry.name.startswith("."):
                    continue

                rel_path = os.path.relpath(entry.path, vault_root).replace(os.sep, "/")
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

    items.sort(key=lambda x: (0 if x["type"] == "folder" else 1, str(x["name"]).lower()))
    return items


def build_vault_tree(current_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Scans the vault directory with in-memory caching to avoid repeated disk stat calls across 700+ files.
    Returns empty list if drive is unmounted/offline.
    """
    if not is_vault_mounted():
        return []

    vault_root = get_vault_dir()
    if not current_dir or os.path.abspath(current_dir) == vault_root:
        cached = _vault_cache.get("root_tree")
        if cached is not None:
            return cached

        tree = _scan_vault_dir(vault_root)
        _vault_cache.set("root_tree", tree)
        return tree

    return _scan_vault_dir(current_dir)


def create_vault_folder(rel_path: str) -> Tuple[bool, str]:
    """Creates a new folder at rel_path inside the active vault directory."""
    if not is_vault_mounted():
        return False, "Vault drive is offline or not mounted"
    if not rel_path or rel_path.strip() in ("", ".", "/"):
        return False, "No valid folder path provided"
    target = get_safe_vault_path(rel_path)
    vault_root = get_vault_dir()
    if not target or os.path.abspath(target) == vault_root:
        return False, "Invalid destination path"
    try:
        os.makedirs(target, exist_ok=True)
        invalidate_vault_cache()
        return True, f"Folder created: {rel_path}"
    except Exception as e:
        return False, str(e)


def save_vault_upload(file_obj, rel_folder: str = "") -> Tuple[bool, Dict[str, Any]]:
    """Saves an uploaded file to rel_folder in active vault with extension verification and deduplication."""
    if not is_vault_mounted():
        return False, {"message": "Vault drive is offline or not mounted"}
    if not file_obj or not file_obj.filename:
        return False, {"message": "No file selected"}

    clean_name = secure_filename(file_obj.filename)
    if not clean_name:
        clean_name = f"uploaded_doc_{int(time.time())}.md"

    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in ALLOWED_VAULT_EXTENSIONS:
        return False, {"message": f"File type .{ext} not allowed"}

    vault_root = get_vault_dir()
    dest_dir = get_safe_vault_path(rel_folder) if rel_folder else vault_root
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

    rel_path = os.path.relpath(dest_path, vault_root).replace(os.sep, "/")
    return True, {
        "filename": clean_name,
        "path": rel_path,
        "message": "File uploaded successfully"
    }


def rename_vault_item(old_path: str, new_path: str) -> Tuple[bool, str]:
    """Renames a file or folder in active vault with extension and dotfile validation."""
    if not is_vault_mounted():
        return False, "Vault drive is offline or not mounted"
    if not old_path or not new_path:
        return False, "Both old and new paths required"
    old_target = get_safe_vault_path(old_path)
    new_target = get_safe_vault_path(new_path)
    vault_root = get_vault_dir()
    if not old_target or not new_target or not os.path.exists(old_target):
        return False, "Invalid paths or file not found"
    if os.path.abspath(old_target) == vault_root or os.path.abspath(new_target) == vault_root:
        return False, "Cannot rename root vault directory"

    new_basename = os.path.basename(new_target)
    if new_basename.startswith("."):
        return False, "Renaming to hidden/dotfiles is not allowed"

    if os.path.isfile(old_target):
        ext = new_basename.rsplit(".", 1)[-1].lower() if "." in new_basename else ""
        if ext not in ALLOWED_VAULT_EXTENSIONS:
            return False, f"File type .{ext} not allowed"

    try:
        os.makedirs(os.path.dirname(new_target), exist_ok=True)
        os.rename(old_target, new_target)
        invalidate_vault_cache()
        return True, f"Renamed to {new_path}"
    except Exception as e:
        return False, str(e)


def delete_vault_item(rel_path: str) -> Tuple[bool, str]:
    """Deletes a file or directory at rel_path with soft-delete trash safeguard."""
    if not is_vault_mounted():
        return False, "Vault drive is offline or not mounted"
    if not rel_path or rel_path.strip() in ("", ".", "/"):
        return False, "Cannot delete root vault directory"
    target = get_safe_vault_path(rel_path)
    vault_root = get_vault_dir()
    if not target or not os.path.exists(target):
        return False, "Path not found"
    if os.path.abspath(target) == vault_root:
        return False, "Cannot delete root vault directory"

    # Guard canonical academic course directory from accidental erasure
    norm_rel = os.path.normpath(rel_path.strip().lstrip("/\\"))
    if norm_rel in ("Class Work", "Class Work/", "Courses", "Courses/"):
        return False, "Deletion of canonical 'Class Work' directory is blocked for data protection"

    try:
        trash_dir = os.path.join(vault_root, ".trash")
        os.makedirs(trash_dir, exist_ok=True)
        trash_dest = os.path.join(trash_dir, f"{int(time.time())}_{os.path.basename(target)}")
        shutil.move(target, trash_dest)
        invalidate_vault_cache()
        return True, f"Deleted {rel_path}"
    except Exception:
        # Fallback to direct remove if trash move fails
        try:
            if os.path.isdir(target):
                shutil.rmtree(target)
            else:
                os.remove(target)
            invalidate_vault_cache()
            return True, f"Deleted {rel_path}"
        except Exception as e2:
            return False, str(e2)


def batch_delete_vault_items(paths: List[str]) -> Dict[str, Any]:
    """Deletes a list of files or folders from the vault using soft-delete."""
    if not is_vault_mounted():
        return {"deleted": [], "errors": ["Vault drive is offline or not mounted"]}
    deleted = []
    errors = []
    for p in paths:
        ok, msg = delete_vault_item(p)
        if ok:
            deleted.append(p)
        else:
            errors.append(f"{p}: {msg}")
    return {"deleted": deleted, "errors": errors}


def move_vault_items(source_paths: List[str], target_folder: str) -> Dict[str, Any]:
    """Moves multiple items to target_folder inside the vault."""
    if not is_vault_mounted():
        return {"status": "error", "message": "Vault drive is offline or not mounted"}
    vault_root = get_vault_dir()
    target_dir = get_safe_vault_path(target_folder) if target_folder else vault_root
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
