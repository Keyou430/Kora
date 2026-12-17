"""统一办公基础台账的身份隔离回归。"""

import asyncio
import os
from uuid import uuid4
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.database import Base, get_db
from app.main import app
from office_support import build_team


@pytest.mark.parametrize("role", [0, 1])
async def test_attendance_is_scoped_to_membership(team, role):
    result = await team.api(role, "/business/attendance/clock", {"action": "in"}, key="clock-a")
    assert result["source"] == "clock" and result["action"] == "in"
    mine = await team.api(role, "/business/attendance/mine")
    assert result["id"] in [item["id"] for item in mine["items"]]
    # 同组织其他员工的个人打卡不可从本人视图读取。
    if role == 0:
        other = await team.api(1, "/business/attendance/mine")
        assert result["id"] not in [item["id"] for item in other["items"]]


async def test_business_budget_is_integer_and_asset_is_org_scoped(team):
    await team.api(4, "/business/budgets", {"category": "差旅", "budget_cents": 12000})
    ledger = await team.api(4, "/business/ledger")
    assert ledger["items"][0]["available_cents"] == 12000
    asset = await team.api(4, "/business/assets", {"name": "投影仪"})
    assert asset["id"] in [item["id"] for item in (await team.api(0, "/business/assets"))["items"]]
    await team.api(5, "/business/assets", expect=403)


async def test_non_leave_request_uses_shared_approval_flow(team):
    request = await team.api(
        0,
        "/requests",
        {"kind": "certificate", "reason": "在职证明", "fields": {"document": "在职证明"}},
        key="certificate",
        expect=201,
    )
    assert request["kind"] == "certificate"
    assert request["fields"] == {"document": "在职证明"}
    assert request["start_date"] is None and request["leave_type"] is None
    submitted = await team.api(
        0, f"/requests/{request['id']}/submit", {"version": 1}, key="certificate-submit"
    )
    assert submitted["status"] == "processing"
    assert (await team.api(1, f"/requests/{request['id']}"))["reason"] == "在职证明"


async def test_postgres_competing_budget_and_asset_reservations(client):
    url = os.getenv("OFFICE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("并发资源验证需要独立 PostgreSQL 测试库")
    schema = "office_business_" + uuid4().hex
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema + ",public"}}
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text("CREATE SCHEMA " + schema))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        team = await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
        asset = await team.api(4, "/business/assets", {"name": "共享设备"})
        await team.api(4, "/business/budgets", {"category": "差旅", "budget_cents": 10000})
        asset_requests = [
            await team.api(
                i,
                "/requests",
                {"kind": "asset", "reason": "借用", "fields": {"asset_id": asset["id"]}},
                expect=201,
            )
            for i in (0, 1)
        ]
        asset_results = await asyncio.gather(
            *[
                team.api(i, f"/requests/{r['id']}/submit", {"version": 1}, expect=None)
                for i, r in zip((0, 1), asset_requests, strict=True)
            ]
        )
        assert sorted(r.status_code for r in asset_results) == [200, 409]
        expenses = [
            await team.api(
                i,
                "/requests",
                {
                    "kind": "expense",
                    "reason": "差旅",
                    "fields": {"amount_cents": 7000, "category": "差旅"},
                },
                expect=201,
            )
            for i in (0, 1)
        ]
        expense_results = await asyncio.gather(
            *[
                team.api(i, f"/requests/{r['id']}/submit", {"version": 1}, expect=None)
                for i, r in zip((0, 1), expenses, strict=True)
            ]
        )
        assert sorted(r.status_code for r in expense_results) == [200, 409]
    finally:
        app.dependency_overrides.pop(get_db, None)
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA IF EXISTS " + schema + " CASCADE"))
        await engine.dispose()
