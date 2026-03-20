"""
Unit tests for db.py to improve coverage.
"""
import asyncio
import os
import pytest
from sqlmodel import SQLModel
from sqlalchemy.ext.asyncio import create_async_engine


def test_get_engine_raises_without_env(monkeypatch):
    """get_engine raises RuntimeError when DATABASE_URL is not set."""
    import app.db as db_module
    original = db_module.DATABASE_URL
    original_engine = db_module._engine
    monkeypatch.setattr(db_module, "DATABASE_URL", None)
    monkeypatch.setattr(db_module, "_engine", None)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        db_module.get_engine()
    # Restore
    monkeypatch.setattr(db_module, "DATABASE_URL", original)
    monkeypatch.setattr(db_module, "_engine", original_engine)


def test_get_engine_creates_engine(monkeypatch):
    """get_engine returns a valid engine when DATABASE_URL is set."""
    import app.db as db_module
    original_engine = db_module._engine
    monkeypatch.setattr(db_module, "DATABASE_URL", "sqlite+aiosqlite:///./test_db_cov.db")
    monkeypatch.setattr(db_module, "_engine", None)
    engine = db_module.get_engine()
    assert engine is not None
    # Calling again returns same cached engine
    engine2 = db_module.get_engine()
    assert engine is engine2
    # Cleanup
    monkeypatch.setattr(db_module, "_engine", original_engine)
    if os.path.exists("test_db_cov.db"):
        os.remove("test_db_cov.db")


def test_init_db(monkeypatch):
    """init_db creates tables in a test SQLite database."""
    import app.db as db_module
    test_url = "sqlite+aiosqlite:///./test_init_db.db"
    test_engine = create_async_engine(test_url, echo=False)
    original_engine = db_module._engine
    monkeypatch.setattr(db_module, "_engine", test_engine)

    async def run():
        await db_module.init_db()

    asyncio.run(run())
    monkeypatch.setattr(db_module, "_engine", original_engine)
    if os.path.exists("test_init_db.db"):
        os.remove("test_init_db.db")


def test_get_session(monkeypatch):
    """get_session yields a working AsyncSession."""
    import app.db as db_module
    test_url = "sqlite+aiosqlite:///./test_session.db"
    test_engine = create_async_engine(test_url, echo=False)
    original_engine = db_module._engine
    monkeypatch.setattr(db_module, "_engine", test_engine)

    async def run():
        async with test_engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        gen = db_module.get_session()
        session = await gen.__anext__()
        assert session is not None
        try:
            await gen.aclose()
        except StopAsyncIteration:
            pass

    asyncio.run(run())
    monkeypatch.setattr(db_module, "_engine", original_engine)
    if os.path.exists("test_session.db"):
        os.remove("test_session.db")
