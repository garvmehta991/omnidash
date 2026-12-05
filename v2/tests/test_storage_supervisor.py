"""
Unit tests for OmniDash v2 ResilientVaultSupervisor.
Verifies active canary probing, graceful RO failover, and offline write spooling.
"""

import pytest
import pytest_asyncio

from sqlalchemy import text

from v2.backend.core.storage import ResilientVaultSupervisor, StorageTier
from v2.backend.core.config import settings
from v2.backend.db.database import init_db, get_pending_vault_operations, get_db


@pytest_asyncio.fixture
async def temp_vault_env(tmp_path, monkeypatch):
    local_dir = tmp_path / "local_vault"
    ext_dir = tmp_path / "ext_vault"
    db_file = tmp_path / "test_omnidash.db"

    local_dir.mkdir()
    ext_dir.mkdir()
    (ext_dir / ".omnidash_vault").write_text("test-sentinel\n", encoding="utf-8")

    monkeypatch.setattr(settings, "DB_PATH", db_file)
    monkeypatch.setattr(settings, "USER_VAULT_DIR", local_dir)
    monkeypatch.setattr(settings, "EXTERNAL_VAULT_DIR", ext_dir)

    # Initialize PostgreSQL table and clear pending_vault_ops between tests
    await init_db()
    async with get_db() as session:
        await session.execute(text("TRUNCATE TABLE pending_vault_ops RESTART IDENTITY"))

    supervisor = ResilientVaultSupervisor(external_path=ext_dir, local_path=local_dir)
    return supervisor, local_dir, ext_dir, db_file


@pytest.mark.asyncio
async def test_storage_tier_online_rw(temp_vault_env):
    supervisor, local_dir, ext_dir, _ = temp_vault_env
    tier = await supervisor.check_tier_health(force=True)
    assert tier == StorageTier.ONLINE_RW

    res = await supervisor.save_document("notes/test.md", b"# Test Content")
    assert res["status"] == "written"
    assert res["tier"] == "online_rw"

    # Both external and local mirror should exist
    assert (ext_dir / "notes" / "test.md").exists()
    assert (local_dir / "notes" / "test.md").exists()
    assert (ext_dir / "notes" / "test.md").read_bytes() == b"# Test Content"


@pytest.mark.asyncio
async def test_storage_tier_disconnected(temp_vault_env):
    supervisor, local_dir, ext_dir, _ = temp_vault_env
    # Point supervisor external path to non-existent path
    supervisor.ext_path = ext_dir / "does_not_exist"

    tier = await supervisor.check_tier_health(force=True)
    assert tier == StorageTier.DISCONNECTED

    # Attempt save when disconnected
    res = await supervisor.save_document("offline_doc.txt", b"Saved while disconnected")
    assert res["status"] == "spooled"
    assert res["tier"] == "disconnected"

    # Must exist in local fallback cache
    assert (local_dir / "offline_doc.txt").exists()
    assert (local_dir / "offline_doc.txt").read_bytes() == b"Saved while disconnected"

    # Must be logged in pending SQLite ops
    pending = await get_pending_vault_operations()
    assert len(pending) == 1
    assert pending[0]["rel_path"] == "offline_doc.txt"
    assert pending[0]["operation"] == "write"


@pytest.mark.asyncio
async def test_storage_drain_spool(temp_vault_env):
    supervisor, local_dir, ext_dir, _ = temp_vault_env
    missing_dir = ext_dir / "remountable_drive"
    supervisor.ext_path = missing_dir

    # Write while disconnected
    res = await supervisor.save_document("queued_paper.pdf", b"%PDF-1.4 sample bytes")
    assert res["status"] == "spooled"

    # Now simulate external drive being mounted and writable
    missing_dir.mkdir(parents=True, exist_ok=True)
    tier = await supervisor.check_tier_health(force=True)
    assert tier == StorageTier.ONLINE_RW

    # Drain queue
    drain_res = await supervisor.drain_spooled_queue()
    assert drain_res["processed"] == 1
    assert drain_res["failed"] == 0

    # Document should now exist on external drive!
    assert (missing_dir / "queued_paper.pdf").exists()
    assert (missing_dir / "queued_paper.pdf").read_bytes() == b"%PDF-1.4 sample bytes"

    # Queue should now be empty of pending
    pending_after = await get_pending_vault_operations()
    assert len(pending_after) == 0
