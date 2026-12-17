import pytest
from pydantic import ValidationError

from app.config import Settings
from app.database import create_database_engine


def test_postgres_pool_must_be_positive(monkeypatch):
    monkeypatch.delenv("DATABASE_POOL_SIZE", raising=False)
    assert Settings(_env_file=None).database_pool_size is None
    for size in ("0", "-1", "3.5"):
        monkeypatch.setenv("DATABASE_POOL_SIZE", size)
        with pytest.raises(ValidationError, match="database_pool_size"):
            Settings(_env_file=None)


def test_worker_budget(monkeypatch):
    monkeypatch.delenv("DATABASE_POOL_SIZE", raising=False)
    monkeypatch.setenv("DATABASE_CONNECTION_BUDGET", "30")
    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    assert Settings(_env_file=None).worker_pool_size == 7
    monkeypatch.setenv("WEB_CONCURRENCY", "31")
    with pytest.raises(ValidationError, match="WEB_CONCURRENCY"):
        Settings(_env_file=None)
    monkeypatch.setenv("DATABASE_POOL_SIZE", "10")
    with pytest.raises(ValidationError, match="DATABASE_POOL_SIZE"):
        Settings(_env_file=None)


async def test_explicit_pool_size_only_affects_postgres(monkeypatch):
    monkeypatch.setenv("DATABASE_POOL_SIZE", "30")
    pg = create_database_engine(Settings(database_url="postgresql+asyncpg://localhost/test"))
    sqlite = create_database_engine(Settings(database_url="sqlite+aiosqlite:///:memory:"))
    try:
        assert pg.pool.size() == 30
        async with sqlite.connect() as conn:
            assert (await conn.exec_driver_sql("SELECT 1")).scalar() == 1
    finally:
        await pg.dispose()
        await sqlite.dispose()
