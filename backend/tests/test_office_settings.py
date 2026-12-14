import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.office import OfficeSetting
from app.services.office_settings import approval_levels


@pytest.mark.asyncio
async def test_approval_levels_prefers_database_setting(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        db.add(OfficeSetting(organization_id=42, approval_levels=2))
        await db.commit()
        assert await approval_levels(db, 42) == 2
    await engine.dispose()


@pytest.mark.asyncio
async def test_approval_levels_falls_back_to_settings(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        monkeypatch.setattr(
            "app.services.office_settings.get_settings",
            lambda: type("S", (), {"office_approval_levels": {9: 2}})(),
        )
        assert await approval_levels(db, 9) == 2
        assert await approval_levels(db, 10) == 1
    await engine.dispose()


async def test_approval_configuration_does_not_change_running_request(team):
    path = "/settings/approvals"
    await team.api(0, path, {"approval_levels": 2}, method="PUT", expect=403)
    await team.api(4, path, {"approval_levels": 3}, method="PUT", expect=422)
    await team.api(4, path, {"approval_levels": 2}, method="PUT")
    first = await team.submit()
    await team.api(4, path, {"approval_levels": 1}, method="PUT")
    second = await team.submit()
    assert len(second["steps"]) == 1
    assert len((await team.api(0, f"/requests/{first['id']}"))["steps"]) == 2


async def test_member_change_uses_org_revision_and_retains_admin(team, client):
    base = "/api/organization"
    snapshot = await client.get(base + "/structure", headers=team.headers[4])
    version = snapshot.json()["revision"]
    body = {"expected_revision": version, "is_active": False}
    path = base + "/members/"
    for actor, member, status in [(0, 1, 403), (4, 4, 409), (4, 3, 200), (4, 1, 409)]:
        response = await client.patch(
            path + str(team.ids[member]), headers=team.headers[actor], json=body
        )
        assert response.status_code == status, response.text
        if status == 200:
            person = next(
                row for row in response.json()["people"] if row["membership_id"] == team.ids[3]
            )
            assert not person["is_active"]
            assert response.json()["revision"] == version + 1
