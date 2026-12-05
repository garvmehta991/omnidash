"""
PostgreSQL 16 Async & Sync SQLAlchemy 2.x Engine / Session Management.

Resolves `OMNIDASH_V2_DATABASE_URL` dynamically (`os.environ` first, then
`OMNIDASH_V2_ENV_FILE` or `/home/insan/omnidash/v2/.env`), caches async engines
per `(url, loop_id)` with `NullPool` under pytest, and exposes clean disposal.
"""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
from typing import AsyncGenerator, Dict, Iterator, Optional, Tuple

from dotenv import dotenv_values
from sqlalchemy import Engine, create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

_DEFAULT_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"

_ASYNC_ENGINES: Dict[Tuple[str, Optional[int]], AsyncEngine] = {}
_SYNC_ENGINES: Dict[str, Engine] = {}


def _resolve_env_file() -> Path:
    override = os.environ.get("OMNIDASH_V2_ENV_FILE", "").strip()
    return Path(override) if override else _DEFAULT_ENV_FILE


def _read_url_from_env_file(env_path: Path, key: str = "OMNIDASH_V2_DATABASE_URL") -> str:
    if not env_path.is_file():
        return ""
    values = dotenv_values(env_path)
    raw = values.get(key)
    return raw.strip() if isinstance(raw, str) else ""


def _normalize_url(url: str, sync: bool = False) -> str:
    target_scheme = "postgresql+psycopg://" if sync else "postgresql+asyncpg://"
    for prefix in (
        "postgresql+asyncpg://",
        "postgresql+psycopg://",
        "postgresql+psycopg2://",
        "postgresql://",
        "postgres://",
    ):
        if url.startswith(prefix):
            return target_scheme + url[len(prefix):]
    return url


def resolve_database_url(sync: bool = False, override_url: Optional[str] = None) -> str:
    """
    Resolve database URL dynamically:
      1. `override_url` if passed
      2. `os.environ["OMNIDASH_V2_DATABASE_URL"]` (raises if explicitly set to empty)
      3. `OMNIDASH_V2_DATABASE_URL` from `OMNIDASH_V2_ENV_FILE` or `v2/.env`
    """
    if override_url is not None:
        raw = override_url.strip()
        if not raw:
            raise ValueError("Database URL override cannot be empty")
        return _normalize_url(raw, sync=sync)

    if "OMNIDASH_V2_DATABASE_URL" in os.environ:
        raw = os.environ["OMNIDASH_V2_DATABASE_URL"].strip()
        if not raw:
            raise ValueError("OMNIDASH_V2_DATABASE_URL is set but empty")
        return _normalize_url(raw, sync=sync)

    raw = _read_url_from_env_file(_resolve_env_file(), "OMNIDASH_V2_DATABASE_URL")
    if not raw:
        raise RuntimeError(
            "OMNIDASH_V2_DATABASE_URL is not configured in environment or v2/.env"
        )
    return _normalize_url(raw, sync=sync)


def _running_loop_id() -> Optional[int]:
    try:
        return id(asyncio.get_running_loop())
    except RuntimeError:
        return None


def get_async_engine(database_url: Optional[str] = None) -> AsyncEngine:
    """Return a cached AsyncEngine keyed by `(url, running_loop_id)`."""
    url = resolve_database_url(sync=False, override_url=database_url)
    loop_id = _running_loop_id()
    cache_key = (url, loop_id)
    engine = _ASYNC_ENGINES.get(cache_key)
    if engine is not None:
        return engine

    in_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
    kwargs: dict = {"echo": False}
    if in_pytest:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10

    engine = create_async_engine(url, **kwargs)
    _ASYNC_ENGINES[cache_key] = engine
    return engine


def get_session_factory(
    database_url: Optional[str] = None,
) -> async_sessionmaker[AsyncSession]:
    """Return an async_sessionmaker bound to the resolved AsyncEngine."""
    engine = get_async_engine(database_url=database_url)
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an AsyncSession with commit/rollback lifecycle."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_sync_engine(database_url: Optional[str] = None) -> Engine:
    """Return a cached synchronous psycopg Engine for Alembic, ETL, and sync callers."""
    url = resolve_database_url(sync=True, override_url=database_url)
    engine = _SYNC_ENGINES.get(url)
    if engine is not None:
        return engine

    in_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
    kwargs: dict = {"echo": False}
    if in_pytest:
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 5
        kwargs["max_overflow"] = 10

    engine = create_engine(url, **kwargs)
    _SYNC_ENGINES[url] = engine
    return engine


@contextmanager
def run_sync_db(database_url: Optional[str] = None) -> Iterator[Session]:
    """Context manager yielding a synchronous SQLAlchemy Session with commit/rollback."""
    engine = get_sync_engine(database_url=database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispose_engines() -> None:
    """Dispose cached synchronous engines and drop stale async engine references."""
    for engine in list(_SYNC_ENGINES.values()):
        engine.dispose()
    _SYNC_ENGINES.clear()
    for async_engine in list(_ASYNC_ENGINES.values()):
        async_engine.sync_engine.dispose()
    _ASYNC_ENGINES.clear()


async def async_dispose_engines() -> None:
    """Asynchronously dispose all cached async and sync engines."""
    for async_engine in list(_ASYNC_ENGINES.values()):
        await async_engine.dispose()
    _ASYNC_ENGINES.clear()
    for engine in list(_SYNC_ENGINES.values()):
        engine.dispose()
    _SYNC_ENGINES.clear()
