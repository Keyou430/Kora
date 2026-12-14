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
