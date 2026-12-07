"""
Vault Workspace Service: safely connects Vault folders (and explicitly allowlisted
local or Google Drive sync roots on Linux) to Courses and Projects.

Extracts README / notes previews, file listings, and interactive Markdown TODO
checkboxes without relaxing core Vault path-traversal or symlink-escape policies.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException

from v2.backend.core.storage import StorageTier, vault_supervisor
from v2.backend.core.timeutil import IST
from v2.backend.services.db import db_get_config, db_set_config

logger = logging.getLogger("omnidash.vault_workspace")

LINKED_ROOTS_CONFIG_KEY = "vault_linked_roots"
COURSE_VAULT_PATHS_CONFIG_KEY = "course_vault_paths"

FORBIDDEN_ROOT_PREFIXES = (
    "/bin",
    "/boot",
    "/dev",
    "/etc",
    "/lib",
    "/lib64",
    "/proc",
    "/root",
    "/run",
    "/sbin",
    "/sys",
    "/usr",
    "/var",
)

TODO_LINE_RE = re.compile(r"^(\s*(?:[-*]|\d+\.)\s+)\[([ xX])\]\s+(.+?)\s*$")
PRIMARY_DOC_CANDIDATES = (
    "README.md",
    "readme.md",
    "NOTES.md",
    "notes.md",
    "TODO.md",
    "todo.md",
    "INDEX.md",
    "index.md",
)

TEXT_EXTENSIONS = {
    "md",
    "txt",
    "csv",
    "json",
    "py",
    "ts",
    "tsx",
    "js",
    "jsx",
    "css",
    "html",
    "yml",
    "yaml",
    "toml",
    "sql",
    "sh",
    "c",
    "cpp",
    "h",
    "hpp",
    "rs",
    "go",
    "java",
}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}


def _file_flags(ext: str) -> Dict[str, bool]:
    ext_low = ext.lower()
    return {
        "is_text": ext_low in TEXT_EXTENSIONS,
        "is_pdf": ext_low == "pdf",
        "is_image": ext_low in IMAGE_EXTENSIONS,
        "is_markdown": ext_low == "md",
    }


def _validate_linked_root_candidate(raw_path: str) -> Path:
    cleaned = str(raw_path or "").strip()
    if not cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ValueError("Invalid linked root path")
    expanded = Path(cleaned).expanduser()
    if not expanded.is_absolute():
        raise ValueError(f"Linked root must be an absolute directory path: {cleaned}")
    resolved = expanded.resolve()
    resolved_str = str(resolved)
    if resolved_str == "/" or any(
        resolved_str == prefix or resolved_str.startswith(prefix + "/")
        for prefix in FORBIDDEN_ROOT_PREFIXES
    ):
        raise ValueError(f"System directory cannot be allowlisted: {resolved_str}")
    if len(resolved.parts) < 3:
        raise ValueError(f"Linked root must be a specific folder, not {resolved_str}")
    return resolved


def get_vault_linked_roots() -> List[str]:
    """Return list of user-allowlisted absolute directory roots."""
    raw = db_get_config(LINKED_ROOTS_CONFIG_KEY, default=[])
    if not isinstance(raw, list):
        return []
    cleaned: List[str] = []
    for item in raw:
        try:
            resolved = _validate_linked_root_candidate(str(item))
            s = str(resolved)
            if s not in cleaned:
                cleaned.append(s)
        except ValueError:
            continue
    return cleaned


def save_vault_linked_roots(raw_roots: List[str]) -> List[str]:
    """Validate and persist allowlisted local/Drive sync roots."""
    validated: List[str] = []
    for item in raw_roots or []:
        text_val = str(item or "").strip()
        if not text_val:
            continue
        resolved = _validate_linked_root_candidate(text_val)
        s = str(resolved)
        if s not in validated:
            validated.append(s)
    db_set_config(LINKED_ROOTS_CONFIG_KEY, validated)
    return validated


def is_allowlisted_external_path(resolved_target: Path) -> bool:
    """True iff `resolved_target` resides inside an explicitly configured linked root."""
    roots = get_vault_linked_roots()
    if not roots:
        return False
    for root_str in roots:
        try:
            root_path = Path(root_str).resolve()
            if resolved_target == root_path or resolved_target.is_relative_to(root_path):
                return True
        except Exception:
            continue
    return False


def get_course_vault_paths() -> Dict[str, str]:
    raw = db_get_config(COURSE_VAULT_PATHS_CONFIG_KEY, default={})
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if k and v}


def set_course_vault_path(code: str, vault_path: Optional[str]) -> Dict[str, str]:
    current = get_course_vault_paths()
    cleaned_code = str(code or "").strip()
    if not cleaned_code:
        return current
    cleaned_path = validate_workspace_link_value(vault_path)
    if cleaned_path:
        current[cleaned_code] = cleaned_path
    else:
        current.pop(cleaned_code, None)
    db_set_config(COURSE_VAULT_PATHS_CONFIG_KEY, current)
    return current


def attach_course_vault_paths(courses: Dict[str, Any]) -> Dict[str, Any]:
    path_map = get_course_vault_paths()
    enriched: Dict[str, Any] = {}
    for code, info in (courses or {}).items():
        if isinstance(info, dict):
            enriched[code] = {
                **info,
                "vault_path": path_map.get(code, ""),
            }
        else:
            enriched[code] = info
    return enriched


def validate_workspace_link_value(raw_path: Optional[str]) -> str:
    """Validate stored vault_path for a course or project (empty, vault-relative, or safe abs path)."""
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        return ""
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise HTTPException(status_code=422, detail="Workspace path contains invalid characters")
    if cleaned.startswith("~"):
        cleaned = str(Path(cleaned).expanduser())
    if os.path.isabs(cleaned):
        try:
            resolved = _validate_linked_root_candidate(cleaned)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not is_allowlisted_external_path(resolved):
            raise HTTPException(
                status_code=403,
                detail="Absolute path must reside inside an allowlisted Vault linked root",
            )
        return str(resolved)
    sanitized = vault_supervisor.sanitize_rel_path(cleaned, allow_root=False)
    if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
        raise HTTPException(status_code=422, detail="Invalid relative Vault folder path")
    return sanitized


def resolve_workspace_directory_sync(
    raw_path: str,
    tier: StorageTier,
) -> Tuple[Path, str, bool]:
    """
    Resolve a workspace folder from either:
      - an allowlisted absolute directory path, or
      - a relative Vault path (supporting symlinks pointing to allowlisted roots).
    Returns (resolved_dir, normalized_path, is_external).
    """
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Workspace path is required")
    if cleaned.startswith("~"):
        cleaned = str(Path(cleaned).expanduser())

    if os.path.isabs(cleaned):
        try:
            candidate = _validate_linked_root_candidate(cleaned)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not is_allowlisted_external_path(candidate):
            raise HTTPException(
                status_code=403,
                detail="External workspace directory is not in allowlisted vault_linked_roots",
            )
        if not candidate.exists() or not candidate.is_dir():
            raise HTTPException(status_code=404, detail="Workspace directory not found")
        return candidate, str(candidate), True

    sanitized = vault_supervisor.sanitize_rel_path(cleaned, allow_root=False)
    if not sanitized or vault_supervisor.has_hidden_segment(sanitized):
        raise HTTPException(status_code=400, detail="Invalid relative workspace path")

    active_dir = vault_supervisor.get_active_read_dir(tier)
    roots = [active_dir]
    if vault_supervisor.local_path != active_dir:
        roots.append(vault_supervisor.local_path)

    for root in roots:
        candidate = root / sanitized
        # Guard every non-symlink ancestor stays strictly inside root
        if not candidate.exists() and not candidate.is_symlink():
            continue
        try:
            resolved = candidate.resolve()
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid path: {cleaned}") from exc

        in_vault = resolved.is_relative_to(root.resolve())
        in_allowlist = is_allowlisted_external_path(resolved)
        if not in_vault and not in_allowlist:
            raise HTTPException(status_code=403, detail="Forbidden: symlink escapes vault root")

        if resolved.is_dir():
            return resolved, sanitized, (not in_vault)

    raise HTTPException(status_code=404, detail=f"Workspace folder not found: {sanitized}")


def _extract_markdown_todos(md_path: Path, rel_name: str, limit: int = 40) -> List[Dict[str, Any]]:
    todos: List[Dict[str, Any]] = []
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return todos

    for idx, line in enumerate(text.splitlines(), start=1):
        match = TODO_LINE_RE.match(line)
        if match:
            mark = match.group(2)
            body = match.group(3).strip()
            if body:
                todos.append(
                    {
                        "file": rel_name,
                        "line": idx,
                        "checked": mark.lower() == "x",
                        "text": body,
                    }
                )
            if len(todos) >= limit:
                break
    return todos


def get_workspace_context_sync(raw_path: str, tier: StorageTier) -> Dict[str, Any]:
    """Gather files, primary README/notes preview, and interactive TODO checkboxes."""
    dir_path, normalized_path, is_external = resolve_workspace_directory_sync(raw_path, tier)
    base_resolved = dir_path.resolve()

    files: List[Dict[str, Any]] = []
    md_candidates: List[Tuple[str, Path]] = []

    try:
        with os.scandir(dir_path) as it:
            entries = sorted(
                it,
                key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()),
            )
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to list workspace: {exc}") from exc

    for entry in entries:
        if entry.name.startswith("."):
            continue
        entry_path = Path(entry.path)
        try:
            resolved_entry = entry_path.resolve()
        except OSError:
            continue
        if not (
            resolved_entry.is_relative_to(base_resolved)
            or is_allowlisted_external_path(resolved_entry)
        ):
            continue

        rel_in_workspace = entry.name
        vault_rel = (
            f"{normalized_path}/{entry.name}" if not os.path.isabs(normalized_path) else ""
        )

        if entry.is_dir(follow_symlinks=True):
            files.append(
                {
                    "type": "folder",
                    "name": entry.name,
                    "rel": rel_in_workspace,
                    "vault_path": vault_rel,
                    "ext": "",
                    "size": 0,
                    "mtime": "—",
                    "is_text": False,
                    "is_pdf": False,
                    "is_image": False,
                    "is_markdown": False,
                }
            )
        else:
            ext = entry.name.rsplit(".", 1)[-1].lower() if "." in entry.name else ""
            flags = _file_flags(ext)
            try:
                st = entry.stat(follow_symlinks=True)
                size = st.st_size
                mtime_str = datetime.fromtimestamp(st.st_mtime, tz=IST).strftime(
                    "%d %b %Y, %I:%M %p"
                )
            except OSError:
                size = 0
                mtime_str = "—"

            files.append(
                {
                    "type": "file",
                    "name": entry.name,
                    "rel": rel_in_workspace,
                    "vault_path": vault_rel,
                    "ext": ext,
                    "size": size,
                    "mtime": mtime_str,
                    **flags,
                }
            )
            if ext in ("md", "txt"):
                md_candidates.append((entry.name, resolved_entry))

        if len(files) >= 120:
            break

    # Primary document (README.md -> notes.md -> TODO.md -> first .md/.txt)
    primary_doc: Optional[Dict[str, Any]] = None
    by_name = {name: p for name, p in md_candidates}
    chosen_pair: Optional[Tuple[str, Path]] = None
    for cand_name in PRIMARY_DOC_CANDIDATES:
        if cand_name in by_name:
            chosen_pair = (cand_name, by_name[cand_name])
            break
    if chosen_pair is None and md_candidates:
        chosen_pair = md_candidates[0]

    if chosen_pair is not None:
        doc_name, doc_path = chosen_pair
        try:
            if doc_path.stat().st_size <= 512 * 1024:
                primary_doc = {
                    "name": doc_name,
                    "rel": doc_name,
                    "content": doc_path.read_text(encoding="utf-8", errors="replace"),
                }
        except OSError:
            primary_doc = None

    # Extract TODO checkboxes from up to 10 markdown files
    todos: List[Dict[str, Any]] = []
    prioritized_md = sorted(
        md_candidates,
        key=lambda pair: (
            0
            if pair[0].lower() in ("todo.md", "notes.md", "readme.md")
            else 1,
            pair[0].lower(),
        ),
    )
    for md_name, md_path in prioritized_md[:10]:
        if not md_name.lower().endswith((".md", ".txt")):
            continue
        todos.extend(_extract_markdown_todos(md_path, md_name, limit=max(1, 50 - len(todos))))
        if len(todos) >= 50:
            break

    return {
        "path": normalized_path,
        "resolved_dir": str(base_resolved),
        "is_external": is_external,
        "files": files,
        "primary_doc": primary_doc,
        "todos": todos,
    }


def _resolve_workspace_child_file(
    root_path: str,
    file_rel: str,
    tier: StorageTier,
) -> Tuple[Path, str, Path]:
    dir_path, normalized_path, _ = resolve_workspace_directory_sync(root_path, tier)
    sanitized_rel = vault_supervisor.sanitize_rel_path(file_rel, allow_root=False)
    if not sanitized_rel or vault_supervisor.has_hidden_segment(sanitized_rel):
        raise HTTPException(status_code=400, detail="Invalid workspace file path")
    target = (dir_path / sanitized_rel).resolve()
    base_resolved = dir_path.resolve()
    if not target.is_relative_to(base_resolved):
        raise HTTPException(status_code=403, detail="File escapes workspace directory")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Workspace file not found")
    return target, sanitized_rel, base_resolved


def toggle_workspace_todo_sync(
    root_path: str,
    file_rel: str,
    line_number: int,
    checked: Optional[bool],
    tier: StorageTier,
) -> Dict[str, Any]:
    """Toggle a specific `- [ ]` / `- [x]` checkbox in a workspace Markdown file."""
    target, sanitized_rel, _ = _resolve_workspace_child_file(root_path, file_rel, tier)
    ext = sanitized_rel.rsplit(".", 1)[-1].lower() if "." in sanitized_rel else ""
    if ext not in ("md", "txt"):
        raise HTTPException(status_code=400, detail="Only Markdown/text checklists can be toggled")

    raw_text = target.read_text(encoding="utf-8", errors="replace")
    had_trailing_newline = raw_text.endswith("\n")
    lines = raw_text.splitlines()
    idx = int(line_number) - 1
    if idx < 0 or idx >= len(lines):
        raise HTTPException(status_code=404, detail="Checklist line out of range")

    match = TODO_LINE_RE.match(lines[idx])
    if not match:
        raise HTTPException(status_code=400, detail="Target line is not a Markdown checkbox")

    currently_checked = match.group(2).lower() == "x"
    new_checked = (not currently_checked) if checked is None else bool(checked)
    new_mark = "x" if new_checked else " "
    lines[idx] = f"{match.group(1)}[{new_mark}] {match.group(3)}"

    updated_content = "\n".join(lines) + ("\n" if had_trailing_newline else "")
    tmp_path = target.with_suffix(target.suffix + f".tmp.{os.getpid()}")
    tmp_path.write_text(updated_content, encoding="utf-8")
    tmp_path.replace(target)

    refreshed = get_workspace_context_sync(root_path, tier)
    return {
        "file": sanitized_rel,
        "line": line_number,
        "checked": new_checked,
        "todos": refreshed["todos"],
        "primary_doc": refreshed["primary_doc"],
    }


def read_workspace_file_sync(
    root_path: str,
    file_rel: str,
    tier: StorageTier,
) -> Dict[str, Any]:
    """Read a workspace child file cleanly for OmniReaderModal."""
    target, sanitized_rel, _ = _resolve_workspace_child_file(root_path, file_rel, tier)
    ext = sanitized_rel.rsplit(".", 1)[-1].lower() if "." in sanitized_rel else ""
    flags = _file_flags(ext)
    size = target.stat().st_size

    content_text = ""
    if flags["is_text"] and size < 5 * 1024 * 1024:
        try:
            content_text = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content_text = ""

    return {
        "status": "success",
        "path": sanitized_rel,
        "filename": target.name,
        "ext": ext,
        "size": size,
        **flags,
        "content": content_text,
    }
