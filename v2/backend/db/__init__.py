"""
OmniDash v2 PostgreSQL database package exports.

Note: `v2/backend/db/database.py` remains untouched during M1.1 for legacy
SQLite spooler compatibility until M1.2/M1.3.
"""

from v2.backend.db.engine import (
    async_dispose_engines,
    dispose_engines,
    get_async_engine,
    get_db,
    get_session_factory,
    get_sync_engine,
    resolve_database_url,
    run_sync_db,
)
from v2.backend.db.models import (
    AppStateKV,
    ArenaProfileStats,
    ArenaXpLedger,
    Base,
    Course,
    CourseAttendance,
    DailyQuoteHistory,
    Deadline,
    InboxItem,
    InboxToken,
    MasteredPuzzle,
    PendingVaultOp,
    Project,
    QuickNote,
    RitualHistory,
    SystemConfig,
    TimerSession,
    TimetableEvent,
    VaultFtsMeta,
    VaultSearchDoc,
)

__all__ = [
    "Base",
    "TimerSession",
    "Deadline",
    "Course",
    "CourseAttendance",
    "RitualHistory",
    "SystemConfig",
    "InboxItem",
    "InboxToken",
    "MasteredPuzzle",
    "DailyQuoteHistory",
    "QuickNote",
    "PendingVaultOp",
    "VaultSearchDoc",
    "VaultFtsMeta",
    "AppStateKV",
    "TimetableEvent",
    "Project",
    "ArenaXpLedger",
    "ArenaProfileStats",
    "resolve_database_url",
    "get_async_engine",
    "get_session_factory",
    "get_db",
    "get_sync_engine",
    "run_sync_db",
    "dispose_engines",
    "async_dispose_engines",
]
