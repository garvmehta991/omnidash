"""
OmniDash v2 Vault Router.
Manages file exploration, safe viewing, folder CRUD, zip streaming,
full-text search, resilient uploads, and offline queue spooling.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import io
import json
import logging
import mimetypes
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any, Dict, List, Optional
import zipfile

from fastapi import APIRouter, Body, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from v2.backend.core.config import settings
from v2.backend.core.storage import (
    PROTECTED_ROOT_FOLDERS,
    PayloadTooLargeError,
    StorageTier,
    vault_supervisor,
)
from v2.backend.core.timeutil import IST
from v2.backend.db.database import get_pending_vault_operations
from v2.backend.services.search import (
    delete_indexed_vault_path,
    index_vault_and_puzzles,
    search_fts,
)
from v2.backend.services.vault import invalidate_vault_cache

logger = logging.getLogger("omnidash.v2.vault.router")

router = APIRouter(tags=["vault"])

_TEXT_PREVIEW_EXTENSIONS = {
    "md",
    "markdown",
    "txt",
    "cpp",
    "hpp",
    "h",
    "c",
    "py",
    "json",
    "csv",
    "log",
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
    "svg",
}
_CODE_EXTENSIONS = {
    "cpp",
    "hpp",
    "h",
    "c",
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "css",
    "sh",
    "sql",
    "yaml",
    "yml",
    "tex",
}
_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}
_AUDIO_EXTENSIONS = {"wav", "mp3", "ogg", "m4a", "flac", "aac"}
_VIDEO_EXTENSIONS = {"mp4", "webm", "mov", "mkv"}


def _format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _file_type_flags(ext: str) -> Dict[str, bool]:
    return {
        "is_text": ext in _TEXT_PREVIEW_EXTENSIONS,
        "is_md": ext in ("md", "markdown", "txt"),
        "is_pdf": ext == "pdf",
        "is_image": ext in _IMAGE_EXTENSIONS,
        "is_audio": ext in _AUDIO_EXTENSIONS,
        "is_video": ext in _VIDEO_EXTENSIONS,
        "is_html": ext in ("html", "htm"),
        "is_csv": ext == "csv",
        "is_json": ext == "json",
        "is_code": ext in _CODE_EXTENSIONS,
    }


async def _refresh_fts() -> None:
    try:
        await asyncio.to_thread(index_vault_and_puzzles, False)
    except Exception as exc:
        logger.debug("Vault FTS incremental reindex skipped: %s", exc)


async def _remove_from_fts(rel_path: str) -> None:
    try:
        await asyncio.to_thread(delete_indexed_vault_path, rel_path)
    except Exception as exc:
        logger.debug("Vault FTS removal skipped for %s: %s", rel_path, exc)


def _scan_directory(base_dir: Path, current_dir: Path) -> List[Dict[str, Any]]:
    if not current_dir.exists():
        return []

    base_resolved = base_dir.resolve()
    items: List[Dict[str, Any]] = []
    try:
        for entry in os.scandir(current_dir):
            if entry.name.startswith(".") or entry.is_symlink():
                continue

            try:
                if not Path(entry.path).resolve().is_relative_to(base_resolved):
                    continue
            except OSError:
                continue

            rel_path = os.path.relpath(entry.path, base_dir).replace("\\", "/")
            if entry.is_dir(follow_symlinks=False):
                items.append(
                    {
                        "type": "folder",
                        "name": entry.name,
                        "path": rel_path,
                        "children": _scan_directory(base_dir, Path(entry.path)),
                    }
                )
            elif entry.is_file(follow_symlinks=False):
                ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
                try:
                    stat_res = entry.stat(follow_symlinks=False)
                    size = stat_res.st_size
                    mtime_dt = datetime.fromtimestamp(stat_res.st_mtime, tz=IST)
                    mtime_str = mtime_dt.strftime("%d %b %Y, %I:%M %p")
                except OSError:
                    size = 0
                    mtime_str = "—"

                flags = _file_type_flags(ext)
                items.append(
                    {
                        "type": "file",
                        "name": entry.name,
                        "path": rel_path,
                        "ext": ext,
                        "size": size,
                        "size_str": _format_size(size),
                        "mtime": mtime_str,
                        **flags,
                        "download_url": f"/vault/{rel_path}",
                    }
                )
    except Exception:
        return []

    items.sort(key=lambda x: (0 if x["type"] == "folder" else 1, str(x["name"]).lower()))
    return items


def _resolve_existing_target(
    sanitized: str, tier: StorageTier, allow_linked: bool = False
) -> Path:
    """Resolves an existing vault file/folder across active tier and local mirror with symlink checks."""
    from v2.backend.services.vault_workspace import is_allowlisted_external_path

    active_dir = vault_supervisor.get_active_read_dir(tier)
    roots = [active_dir]
    if vault_supervisor.local_path != active_dir:
        roots.append(vault_supervisor.local_path)

    for root in roots:
        try:
            candidate = vault_supervisor.resolve_safe_path(root, sanitized)
        except PermissionError as exc:
            raw_candidate = root / sanitized
            if allow_linked and (raw_candidate.exists() or raw_candidate.is_symlink()):
                try:
                    resolved = raw_candidate.resolve()
                except (OSError, ValueError):
                    raise HTTPException(status_code=403, detail=str(exc))
                if is_allowlisted_external_path(resolved) and resolved.exists():
                    return resolved
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        if candidate.is_symlink():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root.resolve()) and not (
                allow_linked and is_allowlisted_external_path(resolved)
            ):
                raise HTTPException(status_code=403, detail="Forbidden: symlink escapes vault root")

        if candidate.exists():
            return candidate

    raise HTTPException(status_code=404, detail="File not found")


def _parse_relative_paths(
    relative_paths: Optional[List[str]],
    paths: Optional[List[str]],
) -> List[str]:
    raw_list = relative_paths if relative_paths is not None else paths
    if not raw_list:
        return []
    if len(raw_list) == 1:
        single = raw_list[0].strip()
        if single.startswith("["):
            try:
                parsed = json.loads(single)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except json.JSONDecodeError:
                pass
    return [str(item) for item in raw_list]


def _validate_raw_zip_member_name(name: str) -> str:
    """Strictly rejects Zip-Slip patterns before any normalization."""
    if not name or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        raise HTTPException(status_code=400, detail=f"Invalid zip member name: {name!r}")
    if "\\" in name or name.startswith("/") or re.match(r"^[a-zA-Z]:", name):
        raise HTTPException(status_code=400, detail=f"Unsafe zip member path: {name!r}")
    parts = [p for p in name.split("/") if p]
    if ".." in parts:
        raise HTTPException(status_code=400, detail=f"Zip-Slip traversal blocked: {name!r}")
    sanitized = vault_supervisor.sanitize_rel_path(name, allow_root=False)
    if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
        raise HTTPException(status_code=400, detail=f"Hidden or invalid zip member: {name!r}")
    return sanitized


@router.get("/api/v2/vault/tree")
async def api_get_vault_tree():
    tier = await vault_supervisor.check_tier_health()
    active_dir = vault_supervisor.get_active_read_dir(tier)

    tree = await asyncio.to_thread(_scan_directory, active_dir, active_dir)
    pending = await get_pending_vault_operations()

    return {
        "status": "success",
        "tier": tier.value,
        "active_root": str(active_dir),
        "tree": tree,
        "spool_count": len(pending),
    }


@router.get("/api/v2/vault/status")
async def api_get_vault_status():
    tier = await vault_supervisor.check_tier_health()
    active_dir = vault_supervisor.get_active_read_dir(tier)
    pending = await get_pending_vault_operations()

    return {
        "status": "success",
        "tier": tier.value,
        "mounted": tier in (StorageTier.ONLINE_RW, StorageTier.READ_ONLY),
        "writable": tier == StorageTier.ONLINE_RW,
        "active_root": str(active_dir),
        "external_path": str(vault_supervisor.ext_path),
        "local_path": str(vault_supervisor.local_path),
        "spool_count": len(pending),
    }


@router.post("/api/v2/vault/heartbeat")
async def api_vault_heartbeat():
    tier = await vault_supervisor.check_tier_health(force=True)
    alive = False
    if tier == StorageTier.ONLINE_RW:
        hb_file = vault_supervisor.ext_path / ".heartbeat"
        try:
            await asyncio.to_thread(
                hb_file.write_text,
                f"{datetime.now(tz=IST).isoformat()}\n",
                "utf-8",
            )
            alive = True
        except OSError:
            tier = await vault_supervisor.check_tier_health(force=True)

    pending = await get_pending_vault_operations()
    return {
        "status": "success",
        "alive": alive,
        "tier": tier.value,
        "mounted": tier in (StorageTier.ONLINE_RW, StorageTier.READ_ONLY),
        "active_root": str(vault_supervisor.get_active_read_dir(tier)),
        "spool_count": len(pending),
    }


@router.get("/api/v2/vault/file")
async def api_get_vault_file_preview(path: str):
    sanitized = vault_supervisor.sanitize_rel_path(path, allow_root=False)
    if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
        raise HTTPException(status_code=400, detail="Invalid file path")

    tier = await vault_supervisor.check_tier_health()
    file_path = _resolve_existing_target(sanitized, tier, allow_linked=True)

    if file_path.is_dir():
        raise HTTPException(status_code=400, detail="Path is a directory")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    ext = sanitized.rsplit(".", 1)[-1].lower() if "." in sanitized else ""
    flags = _file_type_flags(ext)
    file_size = file_path.stat().st_size

    content_text = ""
    if flags["is_text"] and file_size < 5 * 1024 * 1024:
        try:
            content_text = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            content_text = ""

    return {
        "status": "success",
        "path": sanitized,
        "filename": file_path.name,
        "ext": ext,
        "size": file_size,
        **flags,
        "content": content_text,
        "raw_url": f"/vault/{sanitized}",
    }


@router.post("/api/v2/vault/upload")
async def api_upload_vault_document(
    file: UploadFile = File(...),
    folder: str = Form(""),
):
    if not file.filename or not file.filename.strip():
        raise HTTPException(status_code=400, detail="No file selected")

    raw_name = file.filename.strip()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_name):
        raise HTTPException(status_code=400, detail="Invalid characters in filename")

    sanitized_folder = vault_supervisor.sanitize_rel_path(folder, allow_root=True)
    if sanitized_folder is None or (
        sanitized_folder and vault_supervisor.has_hidden_segment(sanitized_folder)
    ):
        raise HTTPException(status_code=400, detail="Invalid destination folder")

    rel_candidate = f"{sanitized_folder}/{raw_name}" if sanitized_folder else raw_name
    content = await file.read()
    if len(content) > settings.MAX_CONTENT_LENGTH:
        raise HTTPException(status_code=413, detail="File too large (maximum allowed size is 50 MB)")

    try:
        res = await vault_supervisor.save_document(rel_candidate, content)
    except PayloadTooLargeError as pte:
        raise HTTPException(status_code=413, detail=str(pte))
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    invalidate_vault_cache()
    await _refresh_fts()
    return {"status": "success", "result": res}


@router.post("/api/v2/vault/mkdir")
async def api_mkdir_vault_folder(payload: Dict[str, Any] = Body(...)):
    raw_path = payload.get("path")
    if not raw_path:
        folder = str(payload.get("folder") or payload.get("parent") or "").strip()
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Folder path or name is required")
        if "/" in name or "\\" in name:
            raise HTTPException(status_code=400, detail="Invalid folder name")
        if folder:
            sanitized_parent = vault_supervisor.sanitize_rel_path(folder, allow_root=True)
            if sanitized_parent is None:
                raise HTTPException(status_code=400, detail="Invalid parent folder path")
            raw_path = f"{sanitized_parent}/{name}" if sanitized_parent else name
        else:
            raw_path = name

    try:
        res = await vault_supervisor.create_folder(str(raw_path))
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    invalidate_vault_cache()
    return {"status": "success", "result": res}


@router.post("/api/v2/vault/rename")
async def api_rename_vault_item(payload: Dict[str, Any] = Body(...)):
    raw_src = payload.get("path") or payload.get("old_path") or payload.get("src_path")
    if not raw_src or not isinstance(raw_src, str):
        raise HTTPException(status_code=400, detail="Source path is required")

    src_sanitized = vault_supervisor.sanitize_rel_path(raw_src, allow_root=False)
    if not src_sanitized or vault_supervisor.has_hidden_segment(src_sanitized):
        raise HTTPException(status_code=400, detail="Invalid source path")

    raw_new_path = payload.get("new_path") or payload.get("target_path")
    raw_new_name = payload.get("new_name")

    if raw_new_path is not None:
        dst_candidate = str(raw_new_path)
    elif raw_new_name is not None:
        new_name = str(raw_new_name).strip()
        if (
            not new_name
            or "/" in new_name
            or "\\" in new_name
            or new_name in (".", "..")
            or new_name.startswith(".")
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in new_name)
        ):
            raise HTTPException(status_code=400, detail="Invalid new_name")
        parent = src_sanitized.rsplit("/", 1)[0] if "/" in src_sanitized else ""
        dst_candidate = f"{parent}/{new_name}" if parent else new_name
    else:
        raise HTTPException(status_code=400, detail="new_name or new_path is required")

    try:
        res = await vault_supervisor.rename_item(src_sanitized, dst_candidate)
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf))
    except FileExistsError as fee:
        raise HTTPException(status_code=409, detail=str(fee))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    invalidate_vault_cache()
    await _remove_from_fts(res["old_path"])
    await _refresh_fts()
    return {
        "status": "success",
        "old_path": res["old_path"],
        "new_path": res["new_path"],
        "result": res,
    }


@router.post("/api/v2/vault/move")
async def api_move_vault_items(payload: Dict[str, Any] = Body(...)):
    raw_dest = (
        payload.get("dest_folder")
        if "dest_folder" in payload
        else payload.get("target_folder")
        if "target_folder" in payload
        else payload.get("destination")
        if "destination" in payload
        else payload.get("dest")
        if "dest" in payload
        else payload.get("dst")
    )
    if raw_dest is None or not isinstance(raw_dest, str):
        raise HTTPException(status_code=400, detail="Destination folder is required")

    dest_sanitized = vault_supervisor.sanitize_rel_path(raw_dest, allow_root=True)
    if dest_sanitized is None or (
        dest_sanitized and vault_supervisor.has_hidden_segment(dest_sanitized)
    ):
        raise HTTPException(status_code=400, detail="Invalid destination folder")

    raw_paths = payload.get("paths") or payload.get("source_paths")
    if raw_paths is not None:
        if not isinstance(raw_paths, list) or not raw_paths:
            raise HTTPException(status_code=400, detail="paths must be a non-empty list")
        sources = [str(p) for p in raw_paths]
    else:
        single_src = (
            payload.get("src_path")
            or payload.get("source")
            or payload.get("src")
            or payload.get("path")
        )
        if not single_src or not isinstance(single_src, str):
            raise HTTPException(status_code=400, detail="Source path is required")
        sources = [single_src]

    tier = await vault_supervisor.check_tier_health()
    sanitized_sources: List[str] = []
    for src in sources:
        src_sanitized = vault_supervisor.sanitize_rel_path(src, allow_root=False)
        if not src_sanitized or vault_supervisor.has_hidden_segment(src_sanitized):
            raise HTTPException(status_code=400, detail=f"Invalid source path: {src}")
        if src_sanitized in PROTECTED_ROOT_FOLDERS:
            raise HTTPException(
                status_code=403, detail=f"Protected folder cannot be moved: {src_sanitized}"
            )
        sanitized_sources.append(src_sanitized)

    if dest_sanitized:
        dest_dir = _resolve_existing_target(dest_sanitized, tier)
        if not dest_dir.is_dir():
            raise HTTPException(status_code=400, detail="Destination is not a folder")

    moved: List[Dict[str, str]] = []
    for src_sanitized in sanitized_sources:
        basename = src_sanitized.rsplit("/", 1)[-1]
        target_rel = f"{dest_sanitized}/{basename}" if dest_sanitized else basename
        try:
            res = await vault_supervisor.rename_item(src_sanitized, target_rel)
            moved.append({"old_path": res["old_path"], "new_path": res["new_path"]})
            await _remove_from_fts(res["old_path"])
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        except FileNotFoundError as fnf:
            raise HTTPException(status_code=404, detail=str(fnf))
        except FileExistsError as fee:
            raise HTTPException(status_code=409, detail=str(fee))
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    invalidate_vault_cache()
    await _refresh_fts()
    return {"status": "success", "moved": moved, "result": moved[0] if len(moved) == 1 else moved}


@router.delete("/api/v2/vault/file")
async def api_delete_vault_file(path: str, permanent: bool = False):
    try:
        res = await vault_supervisor.delete_document(path, permanent=permanent)
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    invalidate_vault_cache()
    await _remove_from_fts(res["path"])
    return {"status": "success", "result": res}


@router.post("/api/v2/vault/batch-delete")
async def api_batch_delete_vault_items(payload: Dict[str, Any] = Body(...)):
    raw_paths = payload.get("paths")
    if not isinstance(raw_paths, list) or not raw_paths:
        raise HTTPException(status_code=400, detail="'paths' must be a non-empty list")

    permanent = bool(payload.get("permanent", False))
    tier = await vault_supervisor.check_tier_health()

    # Validate every path before mutating anything
    validated_paths: List[str] = []
    for raw in raw_paths:
        if not isinstance(raw, str):
            raise HTTPException(status_code=400, detail="Every path must be a string")
        sanitized = vault_supervisor.sanitize_rel_path(raw, allow_root=False)
        if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
            raise HTTPException(status_code=400, detail=f"Invalid path: {raw}")
        if sanitized in PROTECTED_ROOT_FOLDERS:
            raise HTTPException(
                status_code=403,
                detail=f"Deletion of protected folder '{sanitized}' is forbidden",
            )
        try:
            vault_supervisor.resolve_safe_path(vault_supervisor.local_path, sanitized)
            if tier == StorageTier.ONLINE_RW:
                vault_supervisor.resolve_safe_path(vault_supervisor.ext_path, sanitized)
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        validated_paths.append(sanitized)

    deleted: List[str] = []
    errors: List[str] = []
    for sanitized in validated_paths:
        try:
            res = await vault_supervisor.delete_document(sanitized, permanent=permanent)
            deleted.append(res["path"])
            await _remove_from_fts(res["path"])
        except FileNotFoundError:
            errors.append(f"{sanitized}: not found")
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    invalidate_vault_cache()
    return {
        "status": "success",
        "deleted": deleted,
        "deleted_count": len(deleted),
        "errors": errors,
    }


@router.post("/api/v2/vault/upload-folder")
async def api_upload_vault_folder(
    files: Optional[List[UploadFile]] = File(None),
    file: Optional[UploadFile] = File(None),
    relative_paths: Optional[List[str]] = Form(None),
    paths: Optional[List[str]] = Form(None),
    target_folder: str = Form(""),
    folder: str = Form(""),
):
    dest_raw = target_folder or folder
    dest_sanitized = vault_supervisor.sanitize_rel_path(dest_raw, allow_root=True)
    if dest_sanitized is None or (
        dest_sanitized and vault_supervisor.has_hidden_segment(dest_sanitized)
    ):
        raise HTTPException(status_code=400, detail="Invalid target_folder")

    parsed_rel_paths = _parse_relative_paths(relative_paths, paths)
    max_single_bytes = settings.MAX_CONTENT_LENGTH
    max_total_bytes = max_single_bytes * 2

    # Determine whether this is a .zip upload or a multi-file webkitdirectory upload
    zip_upload: Optional[UploadFile] = file
    if (
        zip_upload is None
        and files
        and len(files) == 1
        and not parsed_rel_paths
        and (files[0].filename or "").lower().endswith(".zip")
    ):
        zip_upload = files[0]

    staged_entries: List[tuple[str, bytes]] = []

    if zip_upload is not None:
        zip_bytes = await zip_upload.read()
        if len(zip_bytes) > max_single_bytes:
            raise HTTPException(status_code=413, detail="Zip archive exceeds 50 MB limit")

        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                infos = zf.infolist()
                declared_total = sum(max(0, info.file_size) for info in infos)
                if declared_total > max_total_bytes:
                    raise HTTPException(status_code=413, detail="Zip decompressed size exceeds limit")

                actual_total = 0
                for info in infos:
                    # Reject symlinks inside zip (POSIX S_IFLNK in upper 16 bits of external_attr)
                    mode = info.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        raise HTTPException(
                            status_code=400,
                            detail=f"Symlinks are not permitted in zip archives: {info.filename}",
                        )

                    member_sanitized = _validate_raw_zip_member_name(info.filename)
                    if info.is_dir():
                        continue

                    try:
                        vault_supervisor.validate_file_extension(member_sanitized)
                    except ValueError as ve:
                        raise HTTPException(status_code=400, detail=str(ve))

                    if info.file_size > max_single_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"Zip member '{member_sanitized}' exceeds 50 MB limit",
                        )

                    chunks: List[bytes] = []
                    member_size = 0
                    with zf.open(info, "r") as member_fp:
                        while True:
                            chunk = member_fp.read(4096)
                            if not chunk:
                                break
                            member_size += len(chunk)
                            actual_total += len(chunk)
                            if member_size > max_single_bytes:
                                raise HTTPException(
                                    status_code=413,
                                    detail=f"Zip member '{member_sanitized}' exceeds 50 MB limit",
                                )
                            if actual_total > max_total_bytes:
                                raise HTTPException(
                                    status_code=413,
                                    detail="Zip decompressed size exceeds limit",
                                )
                            chunks.append(chunk)
                    member_bytes = b"".join(chunks)

                    final_rel = (
                        f"{dest_sanitized}/{member_sanitized}"
                        if dest_sanitized
                        else member_sanitized
                    )
                    staged_entries.append((final_rel, member_bytes))
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="Invalid or corrupt zip archive")
    elif files:
        if parsed_rel_paths and len(parsed_rel_paths) != len(files):
            raise HTTPException(
                status_code=400,
                detail="Mismatch between uploaded files and relative_paths count",
            )

        total_bytes = 0
        for idx, upload_item in enumerate(files):
            raw_rel = parsed_rel_paths[idx] if parsed_rel_paths else (upload_item.filename or "")
            raw_fname = upload_item.filename or ""
            for raw_val in (raw_rel, raw_fname):
                if not raw_val or not raw_val.strip():
                    raise HTTPException(status_code=400, detail="Missing relative file path")
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_val):
                    raise HTTPException(status_code=400, detail="Invalid control characters in path")
                if raw_val.strip().startswith("/") or re.match(r"^[a-zA-Z]:", raw_val.strip()):
                    raise HTTPException(status_code=400, detail=f"Absolute path blocked: {raw_val}")

            sanitized_rel = vault_supervisor.sanitize_rel_path(raw_rel, allow_root=False)
            if not sanitized_rel or vault_supervisor.has_hidden_segment(sanitized_rel):
                raise HTTPException(status_code=400, detail=f"Unsafe or hidden path: {raw_rel}")

            try:
                vault_supervisor.validate_file_extension(sanitized_rel)
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve))

            payload_bytes = await upload_item.read()
            if len(payload_bytes) > max_single_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"File '{sanitized_rel}' exceeds 50 MB limit",
                )
            total_bytes += len(payload_bytes)
            if total_bytes > max_total_bytes:
                raise HTTPException(status_code=413, detail="Total folder upload size exceeds limit")

            final_rel = f"{dest_sanitized}/{sanitized_rel}" if dest_sanitized else sanitized_rel
            staged_entries.append((final_rel, payload_bytes))
    else:
        raise HTTPException(status_code=400, detail="No files or zip archive provided")

    # Pre-check path containment before writing any files
    tier = await vault_supervisor.check_tier_health()
    for final_rel, _ in staged_entries:
        try:
            vault_supervisor.resolve_safe_path(vault_supervisor.local_path, final_rel)
            if tier == StorageTier.ONLINE_RW:
                vault_supervisor.resolve_safe_path(vault_supervisor.ext_path, final_rel)
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    saved_results: List[Dict[str, Any]] = []
    for final_rel, payload_bytes in staged_entries:
        try:
            res = await vault_supervisor.save_document(final_rel, payload_bytes)
            saved_results.append(res)
        except PayloadTooLargeError as pte:
            raise HTTPException(status_code=413, detail=str(pte))
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    invalidate_vault_cache()
    await _refresh_fts()
    return {
        "status": "success",
        "uploaded_count": len(saved_results),
        "count": len(saved_results),
        "files": saved_results,
        "result": {
            "uploaded_count": len(saved_results),
            "files": saved_results,
        },
    }


def _build_folder_zip_spool(folder_path: Path, base_root: Path) -> tempfile.SpooledTemporaryFile:
    spool = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
    base_resolved = base_root.resolve()
    with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for walk_root, dirs, files in os.walk(folder_path, followlinks=False):
            # Never descend into dotfiles, .trash, or symlinks
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".") and not os.path.islink(os.path.join(walk_root, d))
            ]
            for fname in files:
                if fname.startswith("."):
                    continue
                full_p = Path(walk_root) / fname
                if full_p.is_symlink():
                    continue
                try:
                    resolved_p = full_p.resolve()
                    if not resolved_p.is_relative_to(base_resolved):
                        continue
                except OSError:
                    continue

                rel_arc = os.path.relpath(full_p, folder_path).replace("\\", "/")
                if rel_arc.startswith("..") or rel_arc.startswith("/"):
                    continue
                zf.write(full_p, arcname=rel_arc)
    spool.seek(0)
    return spool


@router.get("/api/v2/vault/download-folder")
async def api_download_vault_folder(path: str = ""):
    sanitized = vault_supervisor.sanitize_rel_path(path, allow_root=True)
    if sanitized is None or (sanitized and vault_supervisor.has_hidden_segment(sanitized)):
        raise HTTPException(status_code=400, detail="Invalid folder path")

    tier = await vault_supervisor.check_tier_health()
    active_dir = vault_supervisor.get_active_read_dir(tier)

    if sanitized:
        folder_path = _resolve_existing_target(sanitized, tier)
        base_root = (
            active_dir
            if folder_path.resolve().is_relative_to(active_dir.resolve())
            else vault_supervisor.local_path
        )
        if not folder_path.is_dir():
            raise HTTPException(status_code=400, detail="Target path is not a folder")
        raw_name = folder_path.name
    else:
        try:
            folder_path = vault_supervisor.resolve_safe_path(active_dir, "")
        except PermissionError as pe:
            raise HTTPException(status_code=403, detail=str(pe))
        base_root = active_dir
        if not folder_path.exists():
            folder_path = vault_supervisor.local_path
            base_root = vault_supervisor.local_path
        raw_name = "omnidash-vault"

    safe_zip_name = re.sub(r'["\r\n/\\]', "_", raw_name).strip() or "omnidash-vault"
    spool = await asyncio.to_thread(_build_folder_zip_spool, folder_path, base_root)

    def _stream_spool():
        try:
            while True:
                chunk = spool.read(65536)
                if not chunk:
                    break
                yield chunk
        finally:
            spool.close()

    return StreamingResponse(
        _stream_spool(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_zip_name}.zip"',
        },
    )


@router.get("/api/v2/vault/search")
async def api_search_vault(
    q: str = "",
    limit: int = Query(default=30, ge=1, le=100),
):
    clean_q = q.strip()
    if not clean_q:
        return {
            "status": "success",
            "query": "",
            "scope": "vault",
            "count": 0,
            "results": [],
        }

    results = await asyncio.to_thread(search_fts, clean_q, scope="vault", limit=limit)
    return {
        "status": "success",
        "query": clean_q,
        "scope": "vault",
        "count": len(results),
        "results": results,
    }


@router.post("/api/v2/vault/search/reindex")
async def api_reindex_vault_search():
    stats = await asyncio.to_thread(index_vault_and_puzzles, force=True)
    return {"status": "success", "stats": stats}


@router.get("/api/v2/vault/spool")
async def api_get_vault_spool():
    pending = await get_pending_vault_operations()
    return {
        "status": "success",
        "pending_count": len(pending),
        "operations": [
            {
                "id": op["id"],
                "operation": op["operation"],
                "rel_path": op["rel_path"],
                "created_at": op["created_at"],
                "retry_count": op["retry_count"],
            }
            for op in pending
        ],
    }


@router.post("/api/v2/vault/spool/drain")
async def api_drain_vault_spool():
    res = await vault_supervisor.drain_spooled_queue()
    invalidate_vault_cache()
    await _refresh_fts()
    return {"status": "success", "result": res}


@router.get("/api/v2/vault/linked-roots")
async def api_get_vault_linked_roots():
    from v2.backend.services.vault_workspace import get_vault_linked_roots

    roots = await asyncio.to_thread(get_vault_linked_roots)
    return {"status": "success", "roots": roots}


@router.put("/api/v2/vault/linked-roots")
async def api_put_vault_linked_roots(request: Request):
    from v2.backend.services.vault_workspace import save_vault_linked_roots

    body = await request.json()
    raw_roots = body.get("roots", []) if isinstance(body, dict) else []
    if not isinstance(raw_roots, list):
        raise HTTPException(status_code=422, detail="'roots' must be a list of directory paths")
    try:
        saved = await asyncio.to_thread(save_vault_linked_roots, [str(r) for r in raw_roots])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "success", "roots": saved}


@router.get("/api/v2/vault/workspace-context")
async def api_get_vault_workspace_context(path: str):
    from v2.backend.services.vault_workspace import get_workspace_context_sync

    tier = await vault_supervisor.check_tier_health()
    ctx = await asyncio.to_thread(get_workspace_context_sync, path, tier)
    return {"status": "success", **ctx}


@router.patch("/api/v2/vault/workspace-todo")
async def api_patch_vault_workspace_todo(request: Request):
    from v2.backend.services.vault_workspace import toggle_workspace_todo_sync

    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON body expected")
    root_path = str(body.get("path") or "").strip()
    file_rel = str(body.get("file") or "").strip()
    try:
        line_num = int(body.get("line"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="'line' must be an integer >= 1") from exc
    checked = body.get("checked")
    if checked is not None and not isinstance(checked, bool):
        raise HTTPException(status_code=422, detail="'checked' must be boolean or null")

    tier = await vault_supervisor.check_tier_health()
    result = await asyncio.to_thread(
        toggle_workspace_todo_sync,
        root_path,
        file_rel,
        line_num,
        checked,
        tier,
    )
    return {"status": "success", **result}


@router.get("/api/v2/vault/workspace-file")
async def api_get_vault_workspace_file(root: str, rel: str):
    from urllib.parse import quote
    from v2.backend.services.vault_workspace import read_workspace_file_sync

    tier = await vault_supervisor.check_tier_health()
    data = await asyncio.to_thread(read_workspace_file_sync, root, rel, tier)
    data["raw_url"] = (
        f"/api/v2/vault/workspace-raw?root={quote(root, safe='')}&rel={quote(rel, safe='')}"
    )
    return data


@router.get("/api/v2/vault/workspace-raw")
async def api_get_vault_workspace_raw(root: str, rel: str):
    from v2.backend.services.vault_workspace import _resolve_workspace_child_file

    tier = await vault_supervisor.check_tier_health()
    target, _, _ = await asyncio.to_thread(_resolve_workspace_child_file, root, rel, tier)
    mime_type, _ = mimetypes.guess_type(str(target))
    if not mime_type:
        mime_type = "application/octet-stream"
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none';",
    }
    return FileResponse(
        path=str(target),
        media_type=mime_type,
        filename=target.name,
        headers=headers,
    )


@router.get("/vault/{filepath:path}")
async def api_download_vault_raw(filepath: str):
    sanitized = vault_supervisor.sanitize_rel_path(filepath, allow_root=False)
    if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
        raise HTTPException(status_code=400, detail="Invalid path")

    tier = await vault_supervisor.check_tier_health()
    target = _resolve_existing_target(sanitized, tier, allow_linked=True)

    if target.is_dir() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    mime_type, _ = mimetypes.guess_type(str(target))
    if not mime_type:
        mime_type = "application/octet-stream"

    # CSP Sandbox headers for security
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none';",
    }

    return FileResponse(
        path=str(target),
        media_type=mime_type,
        filename=target.name,
        headers=headers,
    )
