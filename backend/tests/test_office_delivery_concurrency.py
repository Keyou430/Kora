"""Office notice delivery concurrency against an isolated PostgreSQL schema."""

import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models import NotificationOutbox
from app.config import get_settings
from office_support import build_team


async def test_two_workers_do_not_send_the_same_notification_twice(client, monkeypatch):
    url = os.getenv("OFFICE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("并发验证需要独立 PostgreSQL 测试库")
    schema = "office_notify_" + uuid4().hex
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema + ",public"}})
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text("CREATE SCHEMA " + schema))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        team = await build_team(factory, client)
        monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
        await team.submit()
        entered = asyncio.Event()
        release = asyncio.Event()
        calls = 0

        async def send(*_args):
            nonlocal calls
            calls += 1
            entered.set()
            await release.wait()

        from app.services.office_delivery import deliver_due

        async def worker():
            async with factory() as db:
                return await deliver_due(db, send)

        first = asyncio.create_task(worker())
        await asyncio.wait_for(entered.wait(), timeout=5)
        second = await worker()
        release.set()
        assert await first == 1
        assert second == 0
        assert calls == 1
        async with factory() as db:
            job = await db.scalar(select(NotificationOutbox))
            assert job.status == "sent" and job.attempts == 1
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA IF EXISTS " + schema + " CASCADE"))
        await engine.dispose()
