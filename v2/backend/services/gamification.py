"""
Unified Arena Gamification & Daily Ritual Sync Service (PostgreSQL 16).

Maintains XP ledger (`arena_xp_ledger`), unified profile progression
(`arena_profile_stats`), and daily ritual synchronization (`ritual_history`)
across Mental Math, Quant Puzzles, Code Typing, Focus Timers, and Class Study.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from v2.backend.core.timeutil import IST, now_ist
from v2.backend.db.engine import run_sync_db
from v2.backend.db.models import ArenaProfileStats, ArenaXpLedger, RitualHistory

XP_PER_LEVEL = 100
VALID_RITUAL_ITEMS = frozenset({"math", "prob", "cp", "course"})


def _compute_streak_update(
    stats: Optional[ArenaProfileStats],
    today_str: str,
) -> Tuple[int, int]:
    """Compute updated (streak_days, longest_streak) for today IST."""
    today_date = datetime.strptime(today_str, "%Y-%m-%d").date()
    yesterday_str = (today_date - timedelta(days=1)).strftime("%Y-%m-%d")

    if stats is None:
        return 1, 1

    prev_streak = int(stats.streak_days or 0)
    prev_longest = int(stats.longest_streak or 0)
    last_date = stats.last_active_date

    if last_date == today_str:
        new_streak = max(1, prev_streak)
    elif last_date == yesterday_str:
        new_streak = max(1, prev_streak) + 1
    else:
        new_streak = 1

    return new_streak, max(prev_longest, new_streak)


def _format_gamification_payload(
    stats: Optional[ArenaProfileStats],
    ritual_today: bool,
    recent_ledger: List[Dict[str, Any]],
) -> Dict[str, Any]:
    xp_total = int(stats.xp_total) if stats else 0
    level = (xp_total // XP_PER_LEVEL) + 1
    xp_current = xp_total % XP_PER_LEVEL
    streak_days = int(stats.streak_days) if stats else 0
    longest_streak = int(stats.longest_streak) if stats else 0
    last_active_date = stats.last_active_date if stats else None

    return {
        "xp_total": xp_total,
        "level": level,
        "xp_current": xp_current,
        "xp_target": XP_PER_LEVEL,
        "streak_days": streak_days,
        "longest_streak": longest_streak,
        "last_active_date": last_active_date,
        "ritual_today": ritual_today,
        "recent_ledger": recent_ledger,
    }


def _build_ledger_dicts(rows: Any) -> List[Dict[str, Any]]:
    return [
        {
            "id": int(r.id),
            "source": r.source,
            "source_ref_id": r.source_ref_id,
            "xp_delta": int(r.xp_delta),
            "reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


async def async_mark_ritual_item(
    db: AsyncSession,
    item: Optional[str],
    target_date: Optional[str] = None,
) -> bool:
    """Marks a specific ritual commitment (`math`|`prob`|`cp`|`course`) True without resetting siblings."""
    if not item or item not in VALID_RITUAL_ITEMS:
        return False

    date_str = target_date or now_ist().strftime("%Y-%m-%d")
    now_iso = now_ist().isoformat()

    res = await db.execute(select(RitualHistory).where(RitualHistory.date == date_str))
    row = res.scalar_one_or_none()

    if row is None:
        row = RitualHistory(
            date=date_str,
            math=(item == "math"),
            prob=(item == "prob"),
            cp=(item == "cp"),
            course=(item == "course"),
            completed=False,
            updated_at=now_iso,
        )
        db.add(row)
    else:
        setattr(row, item, True)
        row.updated_at = now_iso

    row.completed = bool(row.math and row.prob and row.cp and row.course)
    await db.flush()
    return True


async def async_award_xp(
    db: AsyncSession,
    source: str,
    xp_delta: int,
    reason: str,
    source_ref_id: Optional[str] = None,
    ritual_category: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Tuple[int, bool, Dict[str, Any]]:
    """
    Records an XP ledger entry, updates `arena_profile_stats`, optionally marks a
    ritual commitment True, and returns `(xp_awarded, ritual_updated, gamification)`.
    """
    today_str = now_ist().strftime("%Y-%m-%d")
    xp_val = max(0, int(xp_delta))

    if xp_val > 0:
        db.add(
            ArenaXpLedger(
                source=source,
                source_ref_id=source_ref_id,
                xp_delta=xp_val,
                reason=reason,
                metadata_json=metadata or {},
            )
        )

    res = await db.execute(
        select(ArenaProfileStats).where(ArenaProfileStats.id == "default")
    )
    stats = res.scalar_one_or_none()
    new_streak, new_longest = _compute_streak_update(stats, today_str)

    if stats is None:
        new_total = xp_val
        stats = ArenaProfileStats(
            id="default",
            xp_total=new_total,
            level=(new_total // XP_PER_LEVEL) + 1,
            streak_days=new_streak,
            longest_streak=new_longest,
            last_active_date=today_str,
            stats_json={},
            updated_at=datetime.now(IST),
        )
        db.add(stats)
    else:
        new_total = int(stats.xp_total or 0) + xp_val
        stats.xp_total = new_total
        stats.level = (new_total // XP_PER_LEVEL) + 1
        stats.streak_days = new_streak
        stats.longest_streak = new_longest
        stats.last_active_date = today_str
        stats.updated_at = datetime.now(IST)

    ritual_updated = await async_mark_ritual_item(db, ritual_category, today_str)
    await db.flush()

    snapshot = await async_get_gamification_snapshot(db, today_str)
    return xp_val, ritual_updated, snapshot


async def async_get_gamification_snapshot(
    db: AsyncSession,
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetches unified gamification snapshot (`xp_total`, `level`, `xp_current`, `xp_target`, `streak_days`, `ritual_today`, `recent_ledger`)."""
    date_str = target_date or now_ist().strftime("%Y-%m-%d")

    stats_res = await db.execute(
        select(ArenaProfileStats).where(ArenaProfileStats.id == "default")
    )
    stats = stats_res.scalar_one_or_none()

    ritual_res = await db.execute(
        select(RitualHistory.completed).where(RitualHistory.date == date_str)
    )
    ritual_today = bool(ritual_res.scalar_one_or_none() or False)

    ledger_res = await db.execute(
        select(ArenaXpLedger)
        .order_by(ArenaXpLedger.created_at.desc(), ArenaXpLedger.id.desc())
        .limit(50)
    )
    recent_ledger = _build_ledger_dicts(ledger_res.scalars().all())
    return _format_gamification_payload(stats, ritual_today, recent_ledger)


def sync_award_xp(
    source: str,
    xp_delta: int,
    reason: str,
    source_ref_id: Optional[str] = None,
    ritual_category: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Tuple[int, bool, Dict[str, Any]]:
    """Synchronous equivalent of `async_award_xp` for threadpool callers."""
    today_str = now_ist().strftime("%Y-%m-%d")
    xp_val = max(0, int(xp_delta))

    with run_sync_db() as session:
        if xp_val > 0:
            session.add(
                ArenaXpLedger(
                    source=source,
                    source_ref_id=source_ref_id,
                    xp_delta=xp_val,
                    reason=reason,
                    metadata_json=metadata or {},
                )
            )

        stats = session.get(ArenaProfileStats, "default")
        new_streak, new_longest = _compute_streak_update(stats, today_str)
        if stats is None:
            new_total = xp_val
            stats = ArenaProfileStats(
                id="default",
                xp_total=new_total,
                level=(new_total // XP_PER_LEVEL) + 1,
                streak_days=new_streak,
                longest_streak=new_longest,
                last_active_date=today_str,
                stats_json={},
                updated_at=datetime.now(IST),
            )
            session.add(stats)
        else:
            new_total = int(stats.xp_total or 0) + xp_val
            stats.xp_total = new_total
            stats.level = (new_total // XP_PER_LEVEL) + 1
            stats.streak_days = new_streak
            stats.longest_streak = new_longest
            stats.last_active_date = today_str
            stats.updated_at = datetime.now(IST)

        ritual_updated = False
        if ritual_category and ritual_category in VALID_RITUAL_ITEMS:
            row = session.get(RitualHistory, today_str)
            if row is None:
                row = RitualHistory(
                    date=today_str,
                    math=(ritual_category == "math"),
                    prob=(ritual_category == "prob"),
                    cp=(ritual_category == "cp"),
                    course=(ritual_category == "course"),
                    completed=False,
                    updated_at=now_ist().isoformat(),
                )
                session.add(row)
            else:
                setattr(row, ritual_category, True)
                row.updated_at = now_ist().isoformat()
            row.completed = bool(row.math and row.prob and row.cp and row.course)
            ritual_updated = True

        session.flush()
        ritual_row = session.get(RitualHistory, today_str)
        ritual_today = bool(ritual_row.completed) if ritual_row else False
        ledger_rows = session.execute(
            select(ArenaXpLedger)
            .order_by(ArenaXpLedger.created_at.desc(), ArenaXpLedger.id.desc())
            .limit(50)
        ).scalars().all()
        snapshot = _format_gamification_payload(
            stats, ritual_today, _build_ledger_dicts(ledger_rows)
        )
        return xp_val, ritual_updated, snapshot
