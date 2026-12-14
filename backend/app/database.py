from collections.abc import AsyncIterator

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import Settings, get_settings


class Base(DeclarativeBase):
    pass


def create_database_engine(config: Settings) -> AsyncEngine:
    url = make_url(config.database_url)
    # 仅显式指定时给每个 PostgreSQL 进程固定连接上限，避免突发连接挤占其他进程。
    if url.get_backend_name() == "postgresql" and config.database_pool_size is not None:
        return create_async_engine(
            url, echo=config.debug, pool_size=config.database_pool_size, max_overflow=0
        )
    return create_async_engine(url, echo=config.debug)


settings = get_settings()
engine = create_database_engine(settings)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
