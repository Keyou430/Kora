import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models import AuditEvent, OfficeMessage
from office_support import FORM, build_team


def decision(row, action="approve", comment="确认"):
    return dict(
        version=row["version"], step_id=row["current_step_id"], action=action, comment=comment
    )


async def test_two_step_decision(team, monkeypatch):
    monkeypatch.setattr(get_settings(), "office_approval_levels", {team.org: 2})
    r = await team.submit()
    path = f"/requests/{r['id']}/decisions"
    await team.api(0, path, decision(r), expect=403)
    await team.api(2, path, decision(r), expect=404)
    second = await team.api(1, path, decision(r), key="first")
    assert [s["status"] for s in second["steps"]] == ["approved", "active"]
    assert second["status"] == "processing"
    assert (await team.api(2, path, decision(second)))["status"] == "approved"
    assert await team.api(1, path, decision(r), key="first") == second
    assert (await team.api(0, "/messages"))["unread"] == 1


async def test_reject_and_resubmit(team):
    r = await team.submit()
    path = f"/requests/{r['id']}/decisions"
    await team.api(1, path, decision(r, "reject", " "), expect=422)
    assert (await team.api(1, path, decision(r, "reject")))["status"] == "rejected"
    draft = await team.api(0, "/requests", {**FORM, "previous_id": r["id"]}, expect=201)
    assert draft["previous_id"] == r["id"] != draft["id"]


async def test_parallel_decision(client):
    url = os.getenv("OFFICE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("并发验证需要独立 PostgreSQL 测试库")
    schema = "office_test_" + uuid4().hex
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema + ",public"}}
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text("CREATE SCHEMA " + schema))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        t = await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
        r = await t.submit()
        path = f"/requests/{r['id']}/decisions"
        results = await asyncio.gather(
            *(t.api(1, path, decision(r, a), expect=None) for a in ("approve", "reject"))
        )
        assert sorted(x.status_code for x in results) == [200, 409]
        async with t.db() as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(AuditEvent)
                    .where(AuditEvent.action == "office.decide")
                )
                == 1
            )
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(OfficeMessage)
                    .where(OfficeMessage.recipient_id == t.ids[0])
                )
                == 1
            )
    finally:
        app.dependency_overrides.pop(get_db, None)
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA IF EXISTS " + schema + " CASCADE"))
        await engine.dispose()


async def test_message_failure_rolls_back(team):
    r = await team.submit()

    def fail(*args):
        raise RuntimeError("模拟消息失败")

    event.listen(OfficeMessage, "before_insert", fail)
    try:
        result = await team.api(1, f"/requests/{r['id']}/decisions", decision(r), expect=500)
        assert result["error"]["code"] == "internal_error"
    finally:
        event.remove(OfficeMessage, "before_insert", fail)
    assert (await team.api(0, f"/requests/{r['id']}"))["status"] == "processing"
    async with team.db() as db:
        assert not await db.scalar(select(AuditEvent).filter_by(action="office.decide"))
