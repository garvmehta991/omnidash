"""
Vault & Drive Filesystem Service
High-performance file operations, secure path traversal sanitization,
directory scanning, upload handling, external drive mount checks,
keep-awake heartbeat, and batch operations for OmniDash Vault.
"""

import os
import posixpath
import re
import shutil
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from v2.backend.core.config import settings
from v2.backend.core.cache import TTLCache
from v2.backend.core.timeutil import IST

VAULT_SENTINEL_FILE = ".omnidash_vault"

_vault_cache = TTLCache(default_ttl=10.0)


def _get_local_vault_dir() -> str:
    return os.path.abspath(str(settings.USER_VAULT_DIR))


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

    # Check sentinel file and mount boundaries (never treat '/' or '/tmp' alone as vault mount)
    if os.path.exists(os.path.join(target, ".omnidash_vault.e2e_off")):
        return False

    sentinel = os.path.join(target, VAULT_SENTINEL_FILE)
    if os.path.exists(sentinel):
        return True

    # Check if an ancestor directory carries the vault sentinel or is a removable-media mount
    removable_prefixes = ("/run/media/", "/media/", "/mnt/")
    curr = target
    while curr and curr != os.path.dirname(curr):
        if os.path.exists(os.path.join(curr, VAULT_SENTINEL_FILE)):
            return True
        if curr.startswith(removable_prefixes) and os.path.ismount(curr):
            return True
        curr = os.path.dirname(curr)

    return False


def _resolve_vault_path_raw() -> str:
    env_dir = os.environ.get("OMNIDASH_VAULT_DIR")
    if env_dir and env_dir.strip():
        return os.path.abspath(env_dir.strip())
    try:
        from v2.backend.services.config import load_config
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
        from v2.backend.services.config import load_config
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
    "png", "jpg", "jpeg", "gif", "webp", "svg",
    "html", "htm", "css", "js", "ts", "tsx", "jsx",
    "tex", "sh", "sql", "yaml", "yml",
    "wav", "mp3", "mp4", "webm", "ogg",
}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}


def get_safe_vault_path(rel_path: str) -> Optional[str]:
    """
    Resolves relative path inside the active vault directory.
    Prevents path traversal attacks (e.g. '../', absolute paths, prefix bypass, symlink traversal).
    """
    vault_root_path = Path(get_vault_dir()).resolve()
    vault_root = str(vault_root_path)
    if not rel_path:
        return vault_root
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in rel_path):
        return None
    raw = rel_path.strip()
    decoded = urllib.parse.unquote(raw)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in decoded):
        return None
    for candidate in (raw, decoded):
        if re.match(r"^[a-zA-Z]:", candidate):
            return None
        parts = [p for p in re.split(r"[/\\]+", candidate) if p != ""]
        if ".." in parts:
            return None

    cleaned = raw.replace("\\", "/").lstrip("/")
    if not cleaned or cleaned == ".":
        return vault_root
    norm = posixpath.normpath(cleaned)
    if norm in ("", "."):
        return vault_root
    if norm == ".." or norm.startswith("../") or norm.startswith("/"):
        return None

    try:
        full_resolved = (vault_root_path / norm).resolve()
    except (OSError, ValueError):
        return None
    if not full_resolved.is_relative_to(vault_root_path):
        return None
    return str(full_resolved)


def format_bytes(size: int) -> str:
    """Formats raw byte count into a human-readable string."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    else:
        return f"{size / (1024 * 1024):.1f} MB"
