"""Test fixtures — file-based SQLite in tmp, never touches dev data."""
import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.db import session as session_mod
from app.db.base import Base
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine


@pytest.fixture
def db_session_factory(tmp_path: Path) -> Iterator[tuple]:
    """Async session factory over a throwaway SQLite file."""
    dbfile = tmp_path / "test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{dbfile}")

    async def _create_all():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create_all())
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory, str(dbfile)

    async def _dispose():
        await engine.dispose()

    asyncio.run(_dispose())


@pytest.fixture
def patch_db(db_session_factory) -> Iterator[str]:
    """Point the app's session factory at the test DB. Yields the db file path."""
    factory, dbfile = db_session_factory
    original = session_mod._session_factory
    session_mod._session_factory = factory
    yield dbfile
    session_mod._session_factory = original


@pytest.fixture
def llm_env(monkeypatch):
    """Configure a fake LLM endpoint for tests."""
    monkeypatch.setenv("LLM_BASE_URL", "http://mock-llm:9/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
