"""
OmniDash Full-Text Search (FTS5) Engine (Mission 15).
Provides incremental indexing and ranked full-text queries over vault notes & quant puzzles.
Degrades gracefully to simple substring search if FTS5 is unavailable or fails.
"""

import os
import re
import time
import logging
from typing import List, Dict, Any, Optional

from backend.core.config import settings, USER_VAULT_DIR
from backend.services.db import db_conn
from backend.services.puzzles import load_quant_puzzles

logger = logging.getLogger("omnidash.search")

_TEXT_EXTENSIONS = {
    ".md",
    ".markdown",
    ".txt",
    ".py",
    ".cpp",
    ".h",
    ".hpp",
    ".json",
    ".csv",
    ".sh",
    ".tex",
    ".sql",
    ".html",
}

_MAX_INDEX_FILE_SIZE = 512 * 1024  # 512 KB per file


def _extract_title(text: str, filename: str) -> str:
    """Extracts first H1 or markdown title, falling back to file basename."""
    for line in text.splitlines()[:15]:
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return os.path.basename(filename)


def index_vault_and_puzzles(force: bool = False) -> Dict[str, int]:
    """
    Incrementally indexes markdown/text files in USER_VAULT_DIR and puzzles in PUZZLES_FILE.
    Checks file mtimes against vault_fts_meta; only re-indexes modified/new files.
    """
    indexed_vault = 0
    indexed_puzzles = 0
    now = time.time()

    with db_conn() as conn:
        cursor = conn.cursor()

        # Check existing metadata
        cursor.execute("SELECT path, mtime FROM vault_fts_meta")
        known_meta = {row["path"]: row["mtime"] for row in cursor.fetchall()}

        # 1. Index Vault Files
        from backend.services.vault import get_vault_dir, is_vault_mounted
        vault_root = get_vault_dir()
        vault_mounted = is_vault_mounted()
        scanned_paths = set()

        if vault_mounted and os.path.exists(vault_root):
            for root, _, files in os.walk(vault_root):
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext not in _TEXT_EXTENSIONS:
                        continue

                    full_path = os.path.join(root, f)
                    try:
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
                        except Exception as e:
                            logger.debug("Failed to read %s for indexing: %s", full_path, e)
                            continue

                        title = _extract_title(content, f)

                        # Delete existing entry if present
                        cursor.execute("DELETE FROM vault_fts WHERE path = ?", (rel_path,))
                        cursor.execute(
                            "INSERT INTO vault_fts (path, title, scope, content) VALUES (?, ?, 'vault', ?)",
                            (rel_path, title, content)
                        )
                        cursor.execute(
                            "INSERT INTO vault_fts_meta (path, mtime, indexed_at) VALUES (?, ?, ?) ON CONFLICT(path) DO UPDATE SET mtime = excluded.mtime, indexed_at = excluded.indexed_at",
                            (rel_path, st.st_mtime, now)
                        )
                        indexed_vault += 1

        # Remove deleted vault files from index (only when vault drive is mounted)
        if vault_mounted:
            for old_path in list(known_meta.keys()):
                if old_path.startswith("puzzle:") or old_path == "__puzzles_file__":
                    continue
                if old_path not in scanned_paths:
                    cursor.execute("DELETE FROM vault_fts WHERE path = ?", (old_path,))
                    cursor.execute("DELETE FROM vault_fts_meta WHERE path = ?", (old_path,))

        # 2. Index Puzzles
        puzzles_file = settings.PUZZLES_FILE
        if os.path.exists(puzzles_file):
            try:
                p_mtime = os.path.getmtime(puzzles_file)
                last_p_mtime = known_meta.get("__puzzles_file__")
                if force or last_p_mtime is None or p_mtime > last_p_mtime:
                    cursor.execute("DELETE FROM vault_fts WHERE scope = 'puzzles'")
                    puzzles = load_quant_puzzles()
                    for p in puzzles:
                        p_id = str(p.get("id", ""))
                        title = p.get("title", "Quant Brainteaser")
                        q_text = p.get("question", "")
                        sol_text = p.get("solution", "")
                        hint_text = p.get("hint", "")
                        cat = p.get("category", "")
                        src = p.get("source", "")
                        body = f"{q_text}\n{hint_text}\n{sol_text}\n{cat} {src}"
                        path_ref = f"/arena#puzzle-{p_id}"

                        cursor.execute(
                            "INSERT INTO vault_fts (path, title, scope, content) VALUES (?, ?, 'puzzles', ?)",
                            (path_ref, title, body)
                        )
                        indexed_puzzles += 1

                    cursor.execute(
                        "INSERT INTO vault_fts_meta (path, mtime, indexed_at) VALUES ('__puzzles_file__', ?, ?) ON CONFLICT(path) DO UPDATE SET mtime = excluded.mtime, indexed_at = excluded.indexed_at",
                        (p_mtime, now)
                    )
            except Exception as e:
                logger.warning("Error indexing puzzles: %s", e)

        conn.commit()

    return {"vault_indexed": indexed_vault, "puzzles_indexed": indexed_puzzles}


def delete_indexed_vault_path(rel_path: str):
    """Removes a vault item from FTS on delete or rename."""
    try:
        with db_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM vault_fts WHERE path = ? OR path LIKE ?", (rel_path, f"{rel_path}/%"))
            cursor.execute("DELETE FROM vault_fts_meta WHERE path = ? OR path LIKE ?", (rel_path, f"{rel_path}/%"))
            conn.commit()
    except Exception as e:
        logger.warning("Failed to remove %s from FTS: %s", rel_path, e)


def _sanitize_fts_query(q: str) -> str:
    """Escapes special FTS5 operators and builds clean prefix match query."""
    # Strip any dangerous punctuation
    cleaned = re.sub(r'[^\w\s]', ' ', q).strip()
    tokens = [t for t in cleaned.split() if len(t) > 0]
    if not tokens:
        return ""
    # Prefix match on last token, full match on earlier tokens
    terms = []
    for i, t in enumerate(tokens):
        if i == len(tokens) - 1:
            terms.append(f'"{t}"*')
        else:
            terms.append(f'"{t}"')
    return " AND ".join(terms)


def search_fts(query: str, scope: Optional[str] = None, limit: int = 30) -> List[Dict[str, Any]]:
    """
    Performs full-text search across vault notes and puzzles.
    Returns list of dicts: {path, title, scope, snippet, rank}.
    Falls back gracefully to LIKE search if FTS5 fails.
    """
    if not query or not query.strip():
        return []

    query = query.strip()
    results: List[Dict[str, Any]] = []

    # First, run incremental check if needed
    try:
        index_vault_and_puzzles(force=False)
    except Exception:
        pass

    with db_conn() as conn:
        cursor = conn.cursor()
        fts_query = _sanitize_fts_query(query)

        if fts_query:
            try:
                if scope and scope in ("vault", "puzzles"):
                    cursor.execute(
                        """
                        SELECT path, title, scope, snippet(vault_fts, 3, '<mark>', '</mark>', '...', 16) as snip, bm25(vault_fts) as score
                        FROM vault_fts
                        WHERE vault_fts MATCH ? AND scope = ?
                        ORDER BY score ASC
                        LIMIT ?
                        """,
                        (fts_query, scope, limit)
                    )
                else:
                    cursor.execute(
                        """
                        SELECT path, title, scope, snippet(vault_fts, 3, '<mark>', '</mark>', '...', 16) as snip, bm25(vault_fts) as score
                        FROM vault_fts
                        WHERE vault_fts MATCH ?
                        ORDER BY score ASC
                        LIMIT ?
                        """,
                        (fts_query, limit)
                    )
                rows = cursor.fetchall()
                for r in rows:
                    results.append({
                        "path": r["path"],
                        "title": r["title"],
                        "scope": r["scope"],
                        "snippet": r["snip"] or r["title"],
                        "score": round(float(r["score"] or 0), 2)
                    })
                if results:
                    return results
            except Exception as e:
                logger.debug("FTS5 query failed (%s), falling back to LIKE: %s", fts_query, e)

        # Fallback Graceful Degradation: Substring LIKE query
        try:
            like_pat = f"%{query}%"
            if scope and scope in ("vault", "puzzles"):
                cursor.execute(
                    """
                    SELECT path, title, scope, content
                    FROM vault_fts
                    WHERE (title LIKE ? OR content LIKE ?) AND scope = ?
                    LIMIT ?
                    """,
                    (like_pat, like_pat, scope, limit)
                )
            else:
                cursor.execute(
                    """
                    SELECT path, title, scope, content
                    FROM vault_fts
                    WHERE title LIKE ? OR content LIKE ?
                    LIMIT ?
                    """,
                    (like_pat, like_pat, limit)
                )

            for r in cursor.fetchall():
                c = r["content"] or ""
                # Simple snippet generation around match
                idx = c.lower().find(query.lower())
                if idx != -1:
                    start = max(0, idx - 40)
                    end = min(len(c), idx + len(query) + 40)
                    sub = c[start:end]
                    sub = sub.replace(query, f"<mark>{query}</mark>")
                    snip = ("..." if start > 0 else "") + sub + ("..." if end < len(c) else "")
                else:
                    snip = r["title"]

                results.append({
                    "path": r["path"],
                    "title": r["title"],
                    "scope": r["scope"],
                    "snippet": snip,
                    "score": 1.0
                })
        except Exception as e:
            logger.warning("FTS fallback LIKE search error: %s", e)

    return results
