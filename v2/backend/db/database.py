"""
OmniDash v2 Async PostgreSQL Database Layer (Spool Queue & Lifecycle Helpers).
Interfaces with SQLAlchemy 2.x AsyncEngine (`omnidash_v2` / `omnidash_test`)
for offline vault operation spooling and startup schema verification.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator, Dict, List, Optional

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from v2.backend.core.timeutil import now_ist_iso
from v2.backend.db.engine import get_async_engine, get_session_factory
from v2.backend.db.models import Base, PendingVaultOp


@asynccontextmanager
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Async PostgreSQL session context manager with automatic commit/rollback."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Verifies PostgreSQL connectivity and ensures schema tables exist if unmigrated."""
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
        # Safe idempotent DDL fallback (no-op when Alembic 0001_initial_schema is applied)
        await conn.run_sync(Base.metadata.create_all)


async def spool_vault_operation(
    operation: str,
    rel_path: str,
    content: Optional[bytes] = None,
    target_rel_path: Optional[str] = None,
) -> int:
    """Queues a vault write/delete/rename operation to PostgreSQL when storage is offline."""
    async with get_db() as session:
        op = PendingVaultOp(
            operation=operation,
            rel_path=rel_path,
            content=content,
            target_rel_path=target_rel_path,
            created_at=now_ist_iso(),
            status="pending",
            retry_count=0,
        )
        session.add(op)
        await session.flush()
        return int(op.id)


async def get_pending_vault_operations() -> List[Dict[str, Any]]:
    """Retrieves all pending vault operations ordered by ID."""
    async with get_db() as session:
        result = await session.execute(
            select(PendingVaultOp)
            .where(PendingVaultOp.status == "pending")
            .order_by(PendingVaultOp.id.asc())
        )
        rows = result.scalars().all()
        return [
            {
                "id": int(row.id),
                "operation": row.operation,
                "rel_path": row.rel_path,
                "content": row.content,
                "target_rel_path": row.target_rel_path,
                "created_at": row.created_at,
                "retry_count": int(row.retry_count),
            }
            for row in rows
        ]


async def complete_vault_operation(op_id: int) -> None:
    """Marks a spooled operation as completed."""
    async with get_db() as session:
        await session.execute(
            update(PendingVaultOp)
            .where(PendingVaultOp.id == op_id)
            .values(status="completed")
        )


async def fail_vault_operation(op_id: int, error_msg: str) -> None:
    """Increments retry count and stores error message on failure."""
    async with get_db() as session:
        await session.execute(
            update(PendingVaultOp)
            .where(PendingVaultOp.id == op_id)
            .values(
                retry_count=PendingVaultOp.retry_count + 1,
                last_error=error_msg,
            )
        )
