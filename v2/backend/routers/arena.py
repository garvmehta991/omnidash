"""
OmniDash v2 Practice Arena Router.
Unifies Zetamac Exhaustive Mental Math, AST-aware Typing, SM-2 Quant Puzzles,
Focus & Class Study Timers, Daily Ritual Commitments, and Unified XP/Streak Gamification.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from v2.backend.core.timeutil import IST
from datetime import datetime
from v2.backend.db.engine import get_db
from v2.backend.db.models import Course, Deadline, TimerSession
from v2.backend.services.db import (
    db_bulk_sync_mastered_puzzles,
    db_get_mastered_puzzle_ids,
    db_is_puzzle_mastered,
    db_list_mastered_puzzles,
    db_load_timer_sessions,
    db_record_puzzle_review,
    db_set_puzzle_mastered,
)
from v2.backend.services.gamification import (
    VALID_RITUAL_ITEMS,
    async_award_xp,
    async_get_gamification_snapshot,
    sync_award_xp,
)
from v2.backend.services.math import (
    UNIVERSE_SIZES,
    load_math_mastery,
    reset_math_mode_lap,
    save_math_mastery,
)
from v2.backend.services.puzzles import (
    get_daily_puzzle,
    get_daily_warmup_bundle,
    get_due_puzzles,
    get_random_puzzle,
    load_quant_puzzles,
)
from v2.backend.services.quote import get_daily_quote
from v2.backend.services.timer import get_timer_summary, invalidate_timer_cache
from v2.backend.services.typing import (
    add_typing_snippet,
    load_typing_snippets,
    load_typing_stats,
    reset_typing_stats,
    save_typing_stats,
)

router = APIRouter(prefix="/api/v2", tags=["arena"])


# --- Mental Math Schemas ---
class MathResetPayload(BaseModel):
    mode: str
    force: Optional[bool] = False


# --- Timer Schemas ---
class TimerSessionPayload(BaseModel):
    """Accepts both `PROJECT.md` contract fields and legacy/UI aliases."""

    id: Optional[str] = None
    duration_ms: Optional[int] = None
    duration_minutes: Optional[int] = None
    label: Optional[str] = None
    tag: Optional[str] = None
    notes: Optional[str] = ""
    timestamp: Optional[int] = None
    mode: Optional[str] = "focus"
    course_code: Optional[str] = None
    ritual_category: Optional[str] = None
    laps: Optional[List[Any]] = None
    laps_json: Optional[List[Any]] = None
    task_id: Optional[str] = None
    complete_task: bool = False

    @property
    def resolved_duration_ms(self) -> int:
        if self.duration_ms and self.duration_ms > 0:
            return int(self.duration_ms)
        if self.duration_minutes and self.duration_minutes > 0:
            return int(self.duration_minutes) * 60_000
        return 0

    @property
    def resolved_label(self) -> str:
        return (self.label or self.tag or "Focus Session").strip() or "Focus Session"

    @property
    def resolved_laps(self) -> List[Any]:
        return self.laps if self.laps is not None else (self.laps_json or [])


class LapPayload(BaseModel):
    session_id: str
    lap_index: int
    elapsed_ms: int


# --- Typing Schemas ---
class TypingStatsPayload(BaseModel):
    snippet_id: Optional[str] = ""
    wpm: Optional[float] = 0.0
    accuracy: Optional[float] = 100.0
    time_taken_seconds: Optional[float] = 0.0
    error_count: Optional[int] = 0
    bestWpm: Optional[float] = None
    runs: Optional[int] = None
    completedIds: Optional[List[str]] = None
    historyCleared: Optional[bool] = None


class TypingSnippetCreatePayload(BaseModel):
    title: str
    category: str = "algebra"
    code: str
    password: str = ""
    snippet_id: Optional[str] = None


class PuzzleMasterPayload(BaseModel):
    mastered: Optional[bool] = True
    title: Optional[str] = ""
    quality: Optional[int] = 4


# ==========================================
# 1. Zetamac Exhaustive Mastery Engine
# ==========================================


@router.get("/math/mastery")
async def api_get_math_mastery():
    data = await asyncio.to_thread(load_math_mastery)
    return {
        "status": "success",
        "data": data,
        "universe_sizes": UNIVERSE_SIZES,
    }


@router.post("/math/mastery")
async def api_post_math_mastery(request: Request):
    payload = await request.json()
    before = await asyncio.to_thread(load_math_mastery)
    updated = await asyncio.to_thread(save_math_mastery, payload)

    before_total = sum(
        len(m.get("mastered", {}))
        for m in (before.get("modes") or {}).values()
        if isinstance(m, dict)
    )
    after_total = sum(
        len(m.get("mastered", {}))
        for m in (updated.get("modes") or {}).values()
        if isinstance(m, dict)
    )
    new_solved = max(0, after_total - before_total)
    completed_drill = bool(isinstance(payload, dict) and payload.get("completed_drill"))

    xp_awarded = 0
    ritual_updated = False
    gamification = None
    if completed_drill or new_solved > 0:
        xp_delta = max(10, new_solved * 5) if completed_drill else max(5, new_solved * 3)
        xp_awarded, ritual_updated, gamification = await asyncio.to_thread(
            sync_award_xp,
            "math",
            xp_delta,
            "Mental Math Mastery Drill",
            None,
            "math",
        )

    return {
        "status": "success",
        "data": updated,
        "universe_sizes": UNIVERSE_SIZES,
        "xp_awarded": xp_awarded,
        "ritual_updated": ritual_updated,
        "gamification": gamification,
    }


@router.post("/math/mastery/reset")
async def api_reset_math_mode(payload: MathResetPayload):
    success, msg, state = await asyncio.to_thread(
        reset_math_mode_lap,
        mode_id=payload.mode,
        force=payload.force or False,
    )
    if not success:
        raise HTTPException(status_code=400, detail=msg)
    return {
        "status": "success",
        "message": msg,
        "data": state,
        "universe_sizes": UNIVERSE_SIZES,
    }


# ==========================================
# 2. Focus & Class Study Timer
# ==========================================


@router.get("/timer/sessions")
async def api_get_timer_sessions(
    period: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
):
    sessions = await asyncio.to_thread(
        db_load_timer_sessions, limit=limit, offset=0, period=period
    )
    return {"status": "success", "sessions": sessions}


@router.post("/timer/sessions")
async def api_add_timer_session(
    payload: TimerSessionPayload, db: AsyncSession = Depends(get_db)
):
    """Record a completed Focus/Class/Zen timer session to PostgreSQL (idempotent)."""
    now_ms = int(time.time() * 1000)
    sid = payload.id or f"{now_ms}_{time.time_ns() % 1_000_000}"
    dur_ms = payload.resolved_duration_ms
    if dur_ms <= 0:
        raise HTTPException(
            status_code=422, detail="duration_ms or duration_minutes required and > 0"
        )
    ts_ms = int(payload.timestamp) if payload.timestamp else now_ms
    mode = (payload.mode or "focus").strip().lower()
    course_code = payload.course_code.strip() if payload.course_code else None
    if mode == "class_study" and not course_code:
        raise HTTPException(
            status_code=422, detail="course_code is required for class_study sessions"
        )
    if course_code:
        course_exists = await db.execute(
            select(Course.code).where(Course.code == course_code)
        )
        if course_exists.scalar_one_or_none() is None:
            raise HTTPException(
                status_code=422, detail=f"Unknown course_code: {course_code}"
            )
    ritual_cat = (payload.ritual_category or "").strip().lower() or None
    if ritual_cat is None and (mode == "class_study" or course_code):
        ritual_cat = "course"
    if ritual_cat and ritual_cat not in VALID_RITUAL_ITEMS:
        ritual_cat = None

    xp_delta = max(5, (dur_ms // 60000) * 2)
    stmt = (
        pg_insert(TimerSession)
        .values(
            id=sid,
            label=payload.resolved_label,
            duration_ms=dur_ms,
            timestamp=ts_ms,
            mode=mode,
            course_code=course_code,
            ritual_category=ritual_cat,
            laps_json=payload.resolved_laps,
            xp_awarded=xp_delta,
        )
        .on_conflict_do_nothing(index_elements=["id"])
    )
    res = await db.execute(stmt)
    inserted = bool(res.rowcount and res.rowcount > 0)

    xp_awarded = 0
    ritual_updated = False
    task_completed = False
    if inserted:
        invalidate_timer_cache()
        xp_awarded, ritual_updated, gamification = await async_award_xp(
            db,
            source=mode,
            xp_delta=xp_delta,
            reason=f"Completed {max(1, dur_ms // 60000)}m {mode} session",
            source_ref_id=sid,
            ritual_category=ritual_cat,
            metadata={
                "course_code": course_code,
                "duration_ms": dur_ms,
                "task_id": payload.task_id,
            },
        )
        if payload.task_id and payload.complete_task:
            task_res = await db.execute(
                update(Deadline)
                .where(Deadline.id == payload.task_id)
                .values(completed=True, completed_at=datetime.now(IST).isoformat())
            )
            task_completed = bool(task_res.rowcount and task_res.rowcount > 0)
    else:
        gamification = await async_get_gamification_snapshot(db)

    return {
        "status": "success",
        "xp_awarded": xp_awarded,
        "ritual_updated": ritual_updated,
        "task_completed": task_completed,
        "gamification": gamification,
        "session": {
            "id": sid,
            "label": payload.resolved_label,
            "duration_ms": dur_ms,
            "duration_minutes": max(1, round(dur_ms / 60000)),
            "timestamp": ts_ms,
            "mode": mode,
            "course_code": course_code,
            "ritual_category": ritual_cat,
            "task_id": payload.task_id,
            "laps": payload.resolved_laps,
            "laps_json": payload.resolved_laps,
            "xp_awarded": xp_awarded,
            "ritual_updated": ritual_updated,
        },
    }


@router.delete("/timer/sessions/{session_id}")
async def api_delete_timer_session(
    session_id: str, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(TimerSession).where(TimerSession.id == session_id)
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(row)
    invalidate_timer_cache()
    return {"status": "success", "deleted": session_id}


@router.get("/timer/summary")
async def api_get_timer_summary(range: str = "365d"):
    summary = await asyncio.to_thread(get_timer_summary, range_str=range)
    return {"status": "success", "summary": summary}


@router.post("/timer/lap")
async def api_add_lap(payload: LapPayload, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TimerSession).where(TimerSession.id == payload.session_id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    laps = list(session.laps_json or [])
    laps.append({"idx": payload.lap_index, "elapsed_ms": payload.elapsed_ms})
    await db.execute(
        update(TimerSession)
        .where(TimerSession.id == payload.session_id)
        .values(laps_json=laps)
    )
    return {"status": "success", "laps": laps}


# ==========================================
# Gamification & Arena Stats
# ==========================================


@router.get("/arena/stats")
async def api_get_arena_stats(db: AsyncSession = Depends(get_db)):
    snapshot = await async_get_gamification_snapshot(db)
    return {"status": "success", "stats": snapshot}


@router.get("/arena/gamification")
async def api_get_arena_gamification(db: AsyncSession = Depends(get_db)):
    snapshot = await async_get_gamification_snapshot(db)
    return {
        "status": "success",
        **snapshot,
        "gamification": snapshot,
    }


# ==========================================
# 3. Typing Arena
# ==========================================


@router.get("/typing/snippets")
async def api_get_typing_snippets(category: Optional[str] = None):
    snippets = await asyncio.to_thread(load_typing_snippets, category=category)
    return {"status": "success", "snippets": snippets}


@router.post("/typing/snippets")
async def api_add_typing_snippet(payload: TypingSnippetCreatePayload):
    ok, status_code, body = await asyncio.to_thread(
        add_typing_snippet,
        title=payload.title,
        category=payload.category,
        code=payload.code,
        password=payload.password,
        snippet_id=payload.snippet_id,
    )
    if not ok:
        raise HTTPException(status_code=status_code, detail=body.get("message", "Error"))
    return body


@router.post("/typing/stats")
async def api_post_typing_stats(request: Request):
    raw = await request.json()
    if not isinstance(raw, dict):
        raise HTTPException(status_code=422, detail="JSON object expected")
    for field, lo, hi in (
        ("wpm", 0.0, 500.0),
        ("accuracy", 0.0, 100.0),
        ("time_taken_seconds", 0.0, 86400.0),
        ("error_count", 0.0, 100000.0),
    ):
        if field in raw and raw[field] is not None:
            try:
                num = float(raw[field])
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=f"{field} must be numeric") from exc
            if num < lo or num > hi:
                raise HTTPException(
                    status_code=422, detail=f"{field} must be between {lo} and {hi}"
                )
    res = await asyncio.to_thread(save_typing_stats, raw)

    xp_awarded = 0
    ritual_updated = False
    gamification = None
    if isinstance(raw, dict) and not raw.get("historyCleared"):
        xp_awarded, ritual_updated, gamification = await asyncio.to_thread(
            sync_award_xp,
            "typing",
            15,
            f"Completed code typing run ({raw.get('snippet_id') or 'practice'})",
            str(raw.get("snippet_id") or "") or None,
            "cp",
        )

    return {
        "status": "success",
        "stats": res,
        "xp_awarded": xp_awarded,
        "ritual_updated": ritual_updated,
        "gamification": gamification,
    }


@router.get("/typing/stats")
async def api_get_typing_stats():
    stats = await asyncio.to_thread(load_typing_stats)
    return {"status": "success", "stats": stats}


@router.post("/typing/stats/clear")
async def api_clear_typing_stats():
    stats = await asyncio.to_thread(reset_typing_stats)
    return {"status": "success", "stats": stats}


# ==========================================
# 4. Quant Puzzles (SM-2)
# ==========================================


@router.get("/puzzles")
async def api_list_puzzles(
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    limit: Optional[int] = None,
):
    puzzles = await asyncio.to_thread(load_quant_puzzles)
    mastered_ids = set(await asyncio.to_thread(db_get_mastered_puzzle_ids))

    filtered = []
    for p in puzzles:
        if category and category.lower() != "all":
            if (p.get("category") or "").lower() != category.lower():
                continue
        if difficulty and difficulty.lower() != "all":
            if (p.get("difficulty") or "").lower() != difficulty.lower():
                continue
        item = dict(p)
        item["mastered"] = p.get("id") in mastered_ids
        filtered.append(item)

    if limit and limit > 0:
        filtered = filtered[:limit]

    return {
        "status": "success",
        "total": len(filtered),
        "puzzles": filtered,
        "mastered": list(mastered_ids),
    }


@router.get("/puzzles/daily")
async def api_get_daily_puzzle():
    puzzle = await asyncio.to_thread(get_daily_puzzle)
    if puzzle:
        puzzle = dict(puzzle)
        puzzle["mastered"] = await asyncio.to_thread(
            db_is_puzzle_mastered, str(puzzle.get("id", ""))
        )
    return {"status": "success", "puzzle": puzzle}


@router.get("/puzzles/random")
async def api_get_random_puzzle():
    puzzle = await asyncio.to_thread(get_random_puzzle)
    if puzzle:
        puzzle = dict(puzzle)
        puzzle["mastered"] = await asyncio.to_thread(
            db_is_puzzle_mastered, str(puzzle.get("id", ""))
        )
    return {"status": "success", "puzzle": puzzle}


@router.get("/puzzles/mastered")
async def api_get_mastered_puzzles():
    mastered = await asyncio.to_thread(db_get_mastered_puzzle_ids)
    return {"status": "success", "count": len(mastered), "mastered": mastered}


@router.post("/puzzles/{puzzle_id}/master")
async def api_master_puzzle(
    puzzle_id: str, payload: Optional[PuzzleMasterPayload] = None
):
    known_ids = {
        str(p.get("id")) for p in await asyncio.to_thread(load_quant_puzzles)
    }
    if puzzle_id not in known_ids:
        raise HTTPException(status_code=404, detail=f"Puzzle not found: {puzzle_id}")
    body = payload or PuzzleMasterPayload()
    mastered = True if body.mastered is None else bool(body.mastered)
    already_mastered = await asyncio.to_thread(db_is_puzzle_mastered, puzzle_id)
    await asyncio.to_thread(
        db_set_puzzle_mastered, puzzle_id, title=body.title or "", mastered=mastered
    )
    all_mastered = await asyncio.to_thread(db_get_mastered_puzzle_ids)

    xp_awarded = 0
    ritual_updated = False
    gamification = None
    if mastered and not already_mastered:
        xp_awarded, ritual_updated, gamification = await asyncio.to_thread(
            sync_award_xp,
            "puzzle",
            25,
            f"Mastered Quant Puzzle ({puzzle_id[:12]})",
            puzzle_id,
            "prob",
        )

    return {
        "status": "success",
        "puzzle_id": puzzle_id,
        "mastered": mastered,
        "total_mastered": len(all_mastered),
        "xp_awarded": xp_awarded,
        "ritual_updated": ritual_updated,
        "gamification": gamification,
    }


class PuzzleReviewPayload(BaseModel):
    quality: int  # 1=Again, 3=Hard, 4=Good, 5=Easy
    title: Optional[str] = ""


@router.get("/puzzles/due")
async def api_get_due_puzzles(limit: int = Query(default=3, ge=1, le=20)):
    bundle = await asyncio.to_thread(get_due_puzzles, limit)
    return {"status": "success", **bundle}


@router.post("/puzzles/{puzzle_id}/review")
async def api_review_puzzle(
    puzzle_id: str,
    payload: PuzzleReviewPayload,
    db: AsyncSession = Depends(get_db),
):
    quality = max(1, min(5, int(payload.quality)))
    review_state = await asyncio.to_thread(
        db_record_puzzle_review,
        puzzle_id,
        quality,
        payload.title or "",
    )
    xp_awarded = 0
    ritual_updated = False
    if quality >= 3:
        xp_delta = 10 if quality == 3 else (15 if quality == 4 else 20)
        xp_awarded, ritual_updated, gamification = await async_award_xp(
            db,
            source="quant_puzzle",
            xp_delta=xp_delta,
            reason=f"SM-2 review ({quality}/5): {review_state.get('title') or puzzle_id}",
            source_ref_id=review_state["puzzle_id"],
            ritual_category="prob",
            metadata={"quality": quality, "interval_days": review_state["interval_days"]},
        )
    else:
        gamification = await async_get_gamification_snapshot(db)

    all_mastered = await asyncio.to_thread(db_get_mastered_puzzle_ids)
    return {
        "status": "success",
        "review": review_state,
        "total_mastered": len(all_mastered),
        "xp_awarded": xp_awarded,
        "ritual_updated": ritual_updated,
        "gamification": gamification,
    }


@router.get("/warmup/daily")
async def api_get_daily_warmup(
    math_limit: int = Query(default=8, ge=1, le=20),
    puzzle_limit: int = Query(default=2, ge=1, le=10),
):
    bundle = await asyncio.to_thread(get_daily_warmup_bundle, math_limit, puzzle_limit)
    return {"status": "success", **bundle}


@router.post("/puzzles/mastered/sync")
async def api_sync_mastered_puzzles(request: Request):
    data = await request.json()
    raw_list = data.get("mastered", []) if isinstance(data, dict) else []
    merged = await asyncio.to_thread(db_bulk_sync_mastered_puzzles, raw_list)
    return {"status": "success", "count": len(merged), "mastered": merged}


# ==========================================
# 5. Daily Quote
# ==========================================


@router.get("/quote/daily")
async def api_get_daily_quote(refresh: bool = False, date: Optional[str] = None):
    quote = await asyncio.to_thread(
        get_daily_quote, force_refresh=refresh, target_date=date
    )
    return {"status": "success", "quote": quote}


@router.post("/quote/refresh")
async def api_refresh_daily_quote():
    quote = await asyncio.to_thread(get_daily_quote, force_refresh=True)
    return {"status": "success", "quote": quote}
