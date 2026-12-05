"""
OmniDash v2 Resilient Storage Supervisor.
Implements dual-tier storage with active canary probes, symlink/traversal guards,
soft-delete `.trash` staging, and PostgreSQL write-spooling.
"""

from __future__ import annotations

import asyncio
from enum import Enum
import logging
import os
from pathlib import Path
import posixpath
import re
import shutil
import time
from typing import Any, Dict, Optional
import urllib.parse
import uuid

from v2.backend.core.config import settings, ALLOWED_VAULT_EXTENSIONS
from v2.backend.db.database import (
    spool_vault_operation,
    get_pending_vault_operations,
    complete_vault_operation,
    fail_vault_operation,
)

logger = logging.getLogger("omnidash.v2.storage")

SAFE_VAULT_EXTENSIONS = set(ALLOWED_VAULT_EXTENSIONS) | {
    "html",
    "htm",
    "css",
    "js",
    "ts",
    "tsx",
    "jsx",
    "tex",
    "sh",
    "sql",
    "yaml",
    "yml",
    "wav",
    "mp3",
    "mp4",
    "webm",
    "ogg",
}

PROTECTED_ROOT_FOLDERS = frozenset({"Class Work", "Courses"})


class PayloadTooLargeError(ValueError):
    """Raised when an upload payload exceeds the configured size limit."""


class StorageTier(str, Enum):
    ONLINE_RW = "online_rw"
    READ_ONLY = "read_only"
    DISCONNECTED = "disconnected"


class ResilientVaultSupervisor:
    """
    Manages dual-tier storage between fast NVMe local storage and external drives.
    Prevents 500 errors and data loss during external drive read-only locks or disconnections.
    """

    def __init__(self, external_path: Optional[Path] = None, local_path: Optional[Path] = None):
        self._explicit_external = external_path is not None
        self._ext_path: Optional[Path] = Path(external_path) if external_path is not None else None
        self._explicit_local: Optional[Path] = Path(local_path) if local_path is not None else None
        self._last_health_check = 0.0
        self._cached_tier = StorageTier.DISCONNECTED
        self._tier_cache_ttl = 3.0  # Cache health check for 3s to minimize disk I/O

    @property
    def local_path(self) -> Path:
        if self._explicit_local is not None:
            return self._explicit_local
        return Path(settings.USER_VAULT_DIR)

    @local_path.setter
    def local_path(self, value: Optional[Path]) -> None:
        self._explicit_local = Path(value) if value is not None else None

    def _resolve_configured_external_path(self) -> Path:
        from v2.backend.services.vault import _get_local_vault_dir, _resolve_vault_path_raw

        raw = Path(_resolve_vault_path_raw())
        local_default = Path(_get_local_vault_dir())
        if raw == local_default and settings.EXTERNAL_VAULT_DIR != self.local_path:
            return Path(settings.EXTERNAL_VAULT_DIR)
        return raw

    @property
    def ext_path(self) -> Path:
        if self._ext_path is not None:
            return self._ext_path
        return self._resolve_configured_external_path()

    @ext_path.setter
    def ext_path(self, value: Optional[Path]) -> None:
        if value is None:
            self._ext_path = None
            self._explicit_external = False
        else:
            self._ext_path = Path(value)
            self._explicit_external = True

    def reset_paths(self) -> None:
        """Reset cached dynamic paths and tier cache (primarily for test isolation)."""
        self._explicit_external = False
        self._ext_path = None
        self._explicit_local = None
        self._last_health_check = 0.0
        self._cached_tier = StorageTier.DISCONNECTED

    async def check_tier_health(self, force: bool = False) -> StorageTier:
        """Probes the external vault with a non-blocking write canary."""
        now = time.time()
        if not force and (now - self._last_health_check < self._tier_cache_ttl):
            return self._cached_tier

        tier = await asyncio.to_thread(self._probe_tier_sync)
        self._cached_tier = tier
        self._last_health_check = now
        return tier

    def _probe_tier_sync(self) -> StorageTier:
        from v2.backend.services.vault import is_vault_mounted

        if not self._explicit_external:
            self._ext_path = self._resolve_configured_external_path()
        if not is_vault_mounted(str(self.ext_path)):
            return StorageTier.DISCONNECTED

        canary = self.ext_path / ".omnidash_canary"
        try:
            with open(canary, "w") as f:
                f.write(str(time.time()))
            canary.unlink(missing_ok=True)
            return StorageTier.ONLINE_RW
        except (OSError, PermissionError):
            return StorageTier.READ_ONLY

    def get_active_read_dir(self, tier: Optional[StorageTier] = None) -> Path:
        """Determines the active root directory for reads."""
        current_tier = tier or self._cached_tier
        if current_tier in (StorageTier.ONLINE_RW, StorageTier.READ_ONLY):
            return self.ext_path
        return self.local_path

    def sanitize_rel_path(self, rel_path: str, *, allow_root: bool = False) -> Optional[str]:
        """Validates that a relative path stays within vault bounds."""
        if rel_path is None or not isinstance(rel_path, str):
            return None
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
            return "" if allow_root else None

        norm = posixpath.normpath(cleaned)
        if norm in ("", "."):
            return "" if allow_root else None
        if norm == ".." or norm.startswith("../") or norm.startswith("/"):
            return None
        return norm

    @staticmethod
    def has_hidden_segment(rel_path: str) -> bool:
        """Returns True if any path segment starts with a dot (hidden files/folders/.trash)."""
        return any(part.startswith(".") for part in rel_path.split("/") if part)

    @staticmethod
    def validate_file_extension(rel_path: str) -> str:
        """Validates non-hidden filename with an allowed extension."""
        basename = rel_path.rsplit("/", 1)[-1]
        if not basename or basename.startswith("."):
            raise ValueError(f"Invalid or hidden filename: {rel_path}")
        if "." not in basename:
            raise ValueError("Extensionless files are not permitted in vault.")
        ext = basename.rsplit(".", 1)[-1].lower()
        if ext not in SAFE_VAULT_EXTENSIONS:
            raise ValueError(f"File type '.{ext}' is not permitted in vault.")
        return ext

    @staticmethod
    def resolve_safe_path(base_root: Path, rel_path: str) -> Path:
        """
        Resolves `base_root / rel_path` and enforces symlink containment via `.resolve().is_relative_to()`.
        Raises PermissionError if resolved target escapes `base_root`.
        """
        root_resolved = base_root.resolve()
        target = base_root / rel_path if rel_path else base_root
        try:
            target_resolved = target.resolve()
        except (OSError, ValueError) as exc:
            raise ValueError(f"Invalid path: {rel_path}") from exc
        if not target_resolved.is_relative_to(root_resolved):
            raise PermissionError(f"Path escapes vault root: {rel_path}")
        return target

    async def save_document(
        self,
        rel_path: str,
        content: bytes,
        allow_spool: bool = True,
    ) -> Dict[str, Any]:
        """
        Saves a document to storage.
        If external drive is writable: writes directly and mirrors locally.
        If read-only or offline: saves to local cache and spools write in PostgreSQL queue.
        """
        if len(content) > settings.MAX_CONTENT_LENGTH:
            raise PayloadTooLargeError("File too large (maximum allowed size is 50 MB)")

        sanitized = self.sanitize_rel_path(rel_path, allow_root=False)
        if not sanitized or self.has_hidden_segment(sanitized):
            raise ValueError(f"Invalid or unsafe path: {rel_path}")

        self.validate_file_extension(sanitized)

        local_target = self.resolve_safe_path(self.local_path, sanitized)
        if local_target.is_dir():
            raise ValueError(f"Target path is a directory: {sanitized}")

        tier = await self.check_tier_health()

        if tier == StorageTier.ONLINE_RW:
            ext_target = self.resolve_safe_path(self.ext_path, sanitized)
            if ext_target.is_dir():
                raise ValueError(f"Target path is a directory: {sanitized}")

            ext_target.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(self._write_file_sync, ext_target, content)

            local_target.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(self._write_file_sync, local_target, content)

            return {
                "status": "written",
                "tier": tier.value,
                "path": sanitized,
                "size": len(content),
            }

        if not allow_spool:
            raise OSError(f"External storage is {tier.value} and spooling is disabled")

        op_id = await spool_vault_operation(
            operation="write",
            rel_path=sanitized,
            content=content,
        )

        local_target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(self._write_file_sync, local_target, content)

        return {
            "status": "spooled",
            "tier": tier.value,
            "spool_id": op_id,
            "path": sanitized,
            "size": len(content),
        }

    async def create_folder(self, rel_path: str) -> Dict[str, Any]:
        """Creates a folder safely across active tier and local mirror (or spools mkdir)."""
        sanitized = self.sanitize_rel_path(rel_path, allow_root=False)
        if not sanitized or self.has_hidden_segment(sanitized):
            raise ValueError(f"Invalid folder path: {rel_path}")

        local_target = self.resolve_safe_path(self.local_path, sanitized)
        if local_target.exists() and not local_target.is_dir():
            raise ValueError(f"A file already exists at '{sanitized}'")

        tier = await self.check_tier_health()

        if tier == StorageTier.ONLINE_RW:
            ext_target = self.resolve_safe_path(self.ext_path, sanitized)
            if ext_target.exists() and not ext_target.is_dir():
                raise ValueError(f"A file already exists at '{sanitized}'")
            await asyncio.to_thread(ext_target.mkdir, parents=True, exist_ok=True)
            await asyncio.to_thread(local_target.mkdir, parents=True, exist_ok=True)
            return {"status": "created", "tier": tier.value, "path": sanitized}

        await asyncio.to_thread(local_target.mkdir, parents=True, exist_ok=True)
        op_id = await spool_vault_operation(operation="mkdir", rel_path=sanitized)
        return {
            "status": "spooled_mkdir",
            "tier": tier.value,
            "spool_id": op_id,
            "path": sanitized,
        }

    async def rename_item(self, old_rel_path: str, new_rel_path: str) -> Dict[str, Any]:
        """Renames or moves a file/folder safely across active tier, local mirror, or spool."""
        old_sanitized = self.sanitize_rel_path(old_rel_path, allow_root=False)
        new_sanitized = self.sanitize_rel_path(new_rel_path, allow_root=False)
        if (
            not old_sanitized
            or not new_sanitized
            or self.has_hidden_segment(old_sanitized)
            or self.has_hidden_segment(new_sanitized)
        ):
            raise ValueError("Invalid source or destination path")

        if old_sanitized in PROTECTED_ROOT_FOLDERS:
            raise PermissionError(f"Protected folder '{old_sanitized}' cannot be renamed or moved")

        if new_sanitized.startswith(old_sanitized + "/"):
            raise ValueError("Cannot move a folder into itself")

        tier = await self.check_tier_health()
        local_old = self.resolve_safe_path(self.local_path, old_sanitized)
        local_new = self.resolve_safe_path(self.local_path, new_sanitized)

        ext_old: Optional[Path] = None
        ext_new: Optional[Path] = None
        if tier == StorageTier.ONLINE_RW:
            ext_old = self.resolve_safe_path(self.ext_path, old_sanitized)
            ext_new = self.resolve_safe_path(self.ext_path, new_sanitized)

        active_old = ext_old if (ext_old is not None and ext_old.exists()) else local_old
        if not active_old.exists():
            raise FileNotFoundError(f"Source path not found: {old_sanitized}")
        if active_old.is_symlink():
            raise PermissionError("Cannot rename or move symbolic links")

        if active_old.is_file():
            self.validate_file_extension(new_sanitized)

        if old_sanitized == new_sanitized:
            return {
                "status": "unchanged",
                "tier": tier.value,
                "old_path": old_sanitized,
                "new_path": new_sanitized,
            }

        if (ext_new is not None and ext_new.exists()) or local_new.exists():
            raise FileExistsError(f"Destination already exists: {new_sanitized}")

        if local_old.exists():
            local_new.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.move, str(local_old), str(local_new))

        if tier == StorageTier.ONLINE_RW and ext_old is not None and ext_new is not None:
            if ext_old.exists():
                ext_new.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(shutil.move, str(ext_old), str(ext_new))
            return {
                "status": "renamed",
                "tier": tier.value,
                "old_path": old_sanitized,
                "new_path": new_sanitized,
            }

        op_id = await spool_vault_operation(
            operation="rename",
            rel_path=old_sanitized,
            target_rel_path=new_sanitized,
        )
        return {
            "status": "spooled_rename",
            "tier": tier.value,
            "spool_id": op_id,
            "old_path": old_sanitized,
            "new_path": new_sanitized,
        }

    async def delete_document(self, rel_path: str, permanent: bool = False) -> Dict[str, Any]:
        """Soft-deletes a file/folder into `.trash` (or permanent delete if requested), or spools offline."""
        sanitized = self.sanitize_rel_path(rel_path, allow_root=False)
        if not sanitized or self.has_hidden_segment(sanitized):
            raise ValueError(f"Invalid path: {rel_path}")

        if sanitized in PROTECTED_ROOT_FOLDERS:
            raise PermissionError(f"Deletion of protected folder '{sanitized}' is forbidden")

        tier = await self.check_tier_health()

        local_target = self.resolve_safe_path(self.local_path, sanitized)
        local_exists = local_target.exists() or local_target.is_symlink()

        ext_target: Optional[Path] = None
        ext_exists = False
        if tier == StorageTier.ONLINE_RW:
            ext_target = self.resolve_safe_path(self.ext_path, sanitized)
            ext_exists = ext_target.exists() or ext_target.is_symlink()
            if not local_exists and not ext_exists:
                raise FileNotFoundError(f"Path not found: {sanitized}")

        if local_exists:
            await asyncio.to_thread(self._delete_file_sync, self.local_path, local_target, permanent)

        if tier == StorageTier.ONLINE_RW and ext_target is not None:
            if ext_exists:
                await asyncio.to_thread(self._delete_file_sync, self.ext_path, ext_target, permanent)
            return {
                "status": "deleted",
                "permanent": permanent,
                "tier": tier.value,
                "path": sanitized,
            }

        op_id = await spool_vault_operation(
            operation="delete",
            rel_path=sanitized,
        )
        return {
            "status": "spooled_delete",
            "permanent": permanent,
            "tier": tier.value,
            "spool_id": op_id,
            "path": sanitized,
        }

    async def drain_spooled_queue(self) -> Dict[str, Any]:
        """Flushes spooled operations to external drive once it recovers RW state."""
        tier = await self.check_tier_health(force=True)
        if tier != StorageTier.ONLINE_RW:
            return {"processed": 0, "skipped": 0, "tier": tier.value}

        pending = await get_pending_vault_operations()
        processed = 0
        failed = 0

        for op in pending:
            op_id = op["id"]
            action = op["operation"]
            rel_path = op["rel_path"]
            content = op.get("content")

            try:
                sanitized = self.sanitize_rel_path(rel_path, allow_root=False)
                if not sanitized or self.has_hidden_segment(sanitized):
                    raise ValueError(f"Unsafe spooled path: {rel_path}")

                target = self.resolve_safe_path(self.ext_path, sanitized)

                if action == "write":
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if content is not None:
                        await asyncio.to_thread(self._write_file_sync, target, content)
                elif action == "mkdir":
                    await asyncio.to_thread(target.mkdir, parents=True, exist_ok=True)
                elif action == "delete":
                    if target.exists() or target.is_symlink():
                        await asyncio.to_thread(self._delete_file_sync, self.ext_path, target, False)
                elif action == "rename":
                    target_rel = op.get("target_rel_path") or ""
                    sanitized_new = self.sanitize_rel_path(target_rel, allow_root=False)
                    if not sanitized_new or self.has_hidden_segment(sanitized_new):
                        raise ValueError(f"Unsafe spooled rename destination: {target_rel}")
                    target_new = self.resolve_safe_path(self.ext_path, sanitized_new)
                    target_new.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        await asyncio.to_thread(shutil.move, str(target), str(target_new))

                await complete_vault_operation(op_id)
                processed += 1
            except Exception as e:
                logger.error(f"Failed to drain spooled op #{op_id}: {e}")
                await fail_vault_operation(op_id, str(e))
                failed += 1

        return {"processed": processed, "failed": failed, "tier": tier.value}

    @staticmethod
    def _write_file_sync(path: Path, content: bytes) -> None:
        temp_path = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
        with open(temp_path, "wb") as f:
            f.write(content)
        temp_path.replace(path)

    @staticmethod
    def _delete_file_sync(vault_root: Path, path: Path, permanent: bool = False) -> None:
        if path.is_symlink():
            path.unlink(missing_ok=True)
            return
        if not path.exists():
            return
        if permanent:
            if path.is_file():
                path.unlink(missing_ok=True)
            elif path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            return

        trash_dir = vault_root / ".trash"
        trash_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}_{path.name}"
        shutil.move(str(path), str(trash_dir / unique_name))


vault_supervisor = ResilientVaultSupervisor()
