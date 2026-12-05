"""
OmniDash PostgreSQL Full-Text Search Engine (`vault_search_docs` TSVECTOR + GIN).
Provides incremental mtime-based indexing and ranked full-text queries over
vault notes & quant puzzles with HTML-escaped `<mark>` snippets and ILIKE fallback.
"""

from __future__ import annotations

import html
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from v2.backend.core.config import settings
from v2.backend.db.engine import run_sync_db
from v2.backend.db.models import VaultFtsMeta, VaultSearchDoc
from v2.backend.services.puzzles import load_quant_puzzles

logger = logging.getLogger("omnidash.search")

_TEXT_EXTENSIONS = {
    ".md",
    ".markdown",
    ".txt",
    ".py",
    ".cpp",
    ".h",
    ".hpp",
    ".c",
    ".json",
    ".csv",
    ".log",
    ".sh",
    ".tex",
    ".sql",
    ".html",
}

_MAX_INDEX_FILE_SIZE = 512 * 1024  # 512 KB per file


def _extract_title(text_val: str, filename: str) -> str:
    """Extracts first H1 or markdown title, falling back to file basename."""
    for line in text_val.splitlines()[:15]:
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return os.path.basename(filename)


def _highlight_escaped_snippet(content: str, query: str, fallback: str) -> str:
    """Builds an HTML-escaped snippet around the first query match with safe `<mark>` tags."""
    if not content:
        return html.escape(fallback)
    idx = content.lower().find(query.lower())
    if idx == -1:
        preview = content[:140].replace("\n", " ").strip()
        return html.escape(preview or fallback)

    start = max(0, idx - 45)
    end = min(len(content), idx + len(query) + 45)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(content) else ""
    before = html.escape(content[start:idx])
    matched = html.escape(content[idx : idx + len(query)])
    after = html.escape(content[idx + len(query) : end])
    return f"{prefix}{before}<mark>{matched}</mark>{after}{suffix}"


def _active_vault_root_and_mounted() -> tuple[str, bool]:
    """Resolves the active Vault root safely (prefers external mounted tier if writable)."""
    from v2.backend.core.storage import vault_supervisor

    ext_dir = vault_supervisor.ext_path
    local_dir = vault_supervisor.local_path
    try:
        if (
            ext_dir.exists()
            and ext_dir.is_dir()
            and (ext_dir / ".omnidash_vault").exists()
        ):
            return str(ext_dir), True
    except OSError:
        pass

    if local_dir.exists() and local_dir.is_dir():
        return str(local_dir), True
    return str(local_dir), False


def index_vault_and_puzzles(force: bool = False) -> Dict[str, int]:
    """
    Incrementally indexes markdown/code/text files in the active Vault and quant puzzles
    into PostgreSQL `vault_search_docs` (`TSVECTOR` + GIN) and `vault_fts_meta`.
    """
    indexed_vault = 0
    indexed_puzzles = 0
    now_ts = time.time()

    with run_sync_db() as session:
        known_meta = {
            row.path: float(row.mtime)
            for row in session.execute(select(VaultFtsMeta)).scalars().all()
        }

        vault_root, vault_mounted = _active_vault_root_and_mounted()
        scanned_paths: set[str] = set()

        if vault_mounted and os.path.exists(vault_root):
            vault_real = os.path.realpath(vault_root)
            for root, dirs, files in os.walk(vault_root):
                # Skip dotfiles and .trash cleanly
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for fname in files:
                    if fname.startswith("."):
                        continue
                    ext = os.path.splitext(fname)[1].lower()
                    if ext not in _TEXT_EXTENSIONS:
                        continue

                    full_path = os.path.join(root, fname)
                    try:
                        real_file = os.path.realpath(full_path)
                        if not (
                            real_file == vault_real
                            or real_file.startswith(vault_real + os.sep)
                        ):
                            continue
                        st = os.stat(full_path)
                    except OSError:
                        continue

                    if st.st_size > _MAX_INDEX_FILE_SIZE:
                        continue

                    rel_path = os.path.relpath(full_path, vault_root).replace("\\", "/")
                    scanned_paths.add(rel_path)

                    last_mtime = known_meta.get(rel_path)
                    if force or last_mtime is None or st.st_mtime > last_mtime:
                        try:
                            with open(full_path, "r", encoding="utf-8", errors="ignore") as fp:
                                content = fp.read()
                        except Exception as exc:
                            logger.debug("Failed to read %s for indexing: %s", full_path, exc)
                            continue

                        # PostgreSQL rejects NUL bytes in text columns
                        content = content.replace("\x00", "")
                        title = _extract_title(content, fname).replace("\x00", "")

                        session.execute(
                            pg_insert(VaultSearchDoc)
                            .values(
                                path=rel_path,
                                title=title,
                                scope="vault",
                                content=content,
                                mtime=float(st.st_mtime),
                                indexed_at=now_ts,
                            )
                            .on_conflict_do_update(
                                index_elements=["path"],
                                set_={
                                    "title": title,
                                    "scope": "vault",
                                    "content": content,
                                    "mtime": float(st.st_mtime),
                                    "indexed_at": now_ts,
                                },
                            )
                        )
                        session.execute(
                            pg_insert(VaultFtsMeta)
                            .values(
                                path=rel_path,
                                mtime=float(st.st_mtime),
                                indexed_at=now_ts,
                            )
                            .on_conflict_do_update(
                                index_elements=["path"],
                                set_={
                                    "mtime": float(st.st_mtime),
                                    "indexed_at": now_ts,
                                },
                            )
                        )
                        indexed_vault += 1

        if vault_mounted:
            for old_path in list(known_meta.keys()):
                if old_path.startswith("puzzle:") or old_path == "__puzzles_file__":
                    continue
                if old_path not in scanned_paths:
                    session.execute(
                        delete(VaultSearchDoc).where(
                            VaultSearchDoc.path == old_path,
                            VaultSearchDoc.scope == "vault",
                        )
                    )
                    session.execute(
                        delete(VaultFtsMeta).where(VaultFtsMeta.path == old_path)
                    )

        # 2. Index Puzzles
        puzzles_file = settings.PUZZLES_FILE
        if os.path.exists(puzzles_file):
            try:
                p_mtime = float(os.path.getmtime(puzzles_file))
                last_p_mtime = known_meta.get("__puzzles_file__")
                if force or last_p_mtime is None or p_mtime > last_p_mtime:
                    session.execute(
                        delete(VaultSearchDoc).where(VaultSearchDoc.scope == "puzzles")
                    )
                    puzzles = load_quant_puzzles()
                    for p in puzzles:
                        p_id = str(p.get("id", ""))
                        title = str(p.get("title", "Quant Brainteaser"))
                        body = (
                            f"{p.get('question', '')}\n"
                            f"{p.get('hint', '')}\n"
                            f"{p.get('solution', '')}\n"
                            f"{p.get('category', '')} {p.get('source', '')}"
                        )
                        path_ref = f"/arena#puzzle-{p_id}"
                        session.execute(
                            pg_insert(VaultSearchDoc)
                            .values(
                                path=path_ref,
                                title=title,
                                scope="puzzles",
                                content=body,
                                mtime=p_mtime,
                                indexed_at=now_ts,
                            )
                            .on_conflict_do_update(
                                index_elements=["path"],
                                set_={
                                    "title": title,
                                    "scope": "puzzles",
                                    "content": body,
                                    "mtime": p_mtime,
                                    "indexed_at": now_ts,
                                },
                            )
                        )
                        indexed_puzzles += 1

                    session.execute(
                        pg_insert(VaultFtsMeta)
                        .values(
                            path="__puzzles_file__",
                            mtime=p_mtime,
                            indexed_at=now_ts,
                        )
                        .on_conflict_do_update(
                            index_elements=["path"],
                            set_={"mtime": p_mtime, "indexed_at": now_ts},
                        )
                    )
            except Exception as exc:
                logger.warning("Error indexing puzzles: %s", exc)

    return {"vault_indexed": indexed_vault, "puzzles_indexed": indexed_puzzles}


def delete_indexed_vault_path(rel_path: str) -> None:
    """Removes a vault item (or folder prefix) from search index on delete or rename."""
    try:
        clean = rel_path.strip("/")
        if not clean:
            return
        with run_sync_db() as session:
            session.execute(
                delete(VaultSearchDoc).where(
                    or_(
                        VaultSearchDoc.path == clean,
                        VaultSearchDoc.path.like(f"{clean}/%"),
                    )
                )
            )
            session.execute(
                delete(VaultFtsMeta).where(
                    or_(
                        VaultFtsMeta.path == clean,
                        VaultFtsMeta.path.like(f"{clean}/%"),
                    )
                )
            )
    except Exception as exc:
        logger.warning("Failed to remove %s from search index: %s", rel_path, exc)


def search_fts(
    query: str, scope: Optional[str] = None, limit: int = 30
) -> List[Dict[str, Any]]:
    """
    Performs full-text search via PostgreSQL `TSVECTOR` + `ts_rank`, falling back
    to case-insensitive substring `ILIKE` match if stem search returns 0 hits.
    All returned snippets are HTML-escaped with `<mark>` match tags.
    """
    if not query or not query.strip():
        return []

    clean_query = query.strip()
    try:
        index_vault_and_puzzles(force=False)
    except Exception:
        pass

    results: List[Dict[str, Any]] = []
    with run_sync_db() as session:
        # 1. PostgreSQL GIN TSVECTOR query
        cleaned_tokens = re.sub(r"[^\w\s]", " ", clean_query).strip()
        if cleaned_tokens:
            try:
                ts_q = func.plainto_tsquery("english", cleaned_tokens)
                rank_expr = func.ts_rank(VaultSearchDoc.search_vector, ts_q)
                stmt = select(VaultSearchDoc, rank_expr.label("rank")).where(
                    VaultSearchDoc.search_vector.op("@@")(ts_q)
                )
                if scope in ("vault", "puzzles"):
                    stmt = stmt.where(VaultSearchDoc.scope == scope)
                stmt = stmt.order_by(rank_expr.desc()).limit(limit)

                for doc, rank_val in session.execute(stmt).all():
                    results.append(
                        {
                            "path": doc.path,
                            "title": doc.title,
                            "scope": doc.scope,
                            "snippet": _highlight_escaped_snippet(
                                doc.content, clean_query, doc.title
                            ),
                            "score": round(float(rank_val or 0.0), 4),
                        }
                    )
                if results:
                    return results
            except Exception as exc:
                logger.debug("PostgreSQL FTS query fallback (%s): %s", clean_query, exc)

        # 2. Substring ILIKE fallback (safe parameterized pattern)
        escaped_like = (
            clean_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        like_pat = f"%{escaped_like}%"
        stmt = select(VaultSearchDoc).where(
            or_(
                VaultSearchDoc.title.ilike(like_pat, escape="\\"),
                VaultSearchDoc.content.ilike(like_pat, escape="\\"),
            )
        )
        if scope in ("vault", "puzzles"):
            stmt = stmt.where(VaultSearchDoc.scope == scope)
        stmt = stmt.limit(limit)

        for doc in session.execute(stmt).scalars().all():
            results.append(
                {
                    "path": doc.path,
                    "title": doc.title,
                    "scope": doc.scope,
                    "snippet": _highlight_escaped_snippet(
                        doc.content, clean_query, doc.title
                    ),
                    "score": 1.0,
                }
            )

    return results
