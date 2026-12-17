"""用两部门、两组织验证公共授权，所有请求均经过实际 FastAPI 依赖。"""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

MATRIX = "/api/access/matrix"
USERS = "/api/users"
STRUCTURE = "/api/organization/structure"
ME = "/api/auth/me"


async def matrix(client, team, role="manager"):
    response = await client.get(MATRIX, headers=team.headers[4])
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["roles"]) == 5
    assert len(data["permissions"]) == 53
    return next(row for row in data["roles"] if row["name"] == role)


async def save(client, team, row, scope, expected=200):
    body = {"scope": scope, "revision": row["revision"], "permissions": row["permissions"]}
    result = await client.put(f"{MATRIX}/{row['name']}", json=body, headers=team.headers[4])
    assert result.status_code == expected, result.text
    return result.json()


@pytest.mark.asyncio
async def test_scope_caps_list_count_detail_and_structure(team, client):
    role = await matrix(client, team)
    headers = team.headers[1]
    assert role["scope"] == "DEPARTMENT"
    response = await client.get(USERS, headers=headers)
    assert response.json()["total"] == 2
    detail = f"{USERS}/{team.users[2]}"
    assert (await client.get(detail, headers=headers)).status_code == 404
    structure = (await client.get(STRUCTURE, headers=headers)).json()
    assert {m["membership_id"] for m in structure["people"]} == set(team.ids[:2])
    assert {m["membership_id"] for m in structure["placements"]} == set(team.ids[:2])
    changed = await save(client, team, role, "SELF")
    await save(client, team, role, "ORGANIZATION", 409)
    assert (await client.get(USERS, headers=headers)).json()["total"] == 1
    changed = await save(client, team, changed, "ORGANIZATION")
    assert (await client.get(detail, headers=headers)).status_code == 200
    assert (await client.get(USERS, headers=headers)).json()["total"] == 6
    await save(client, team, changed, "DENY")
    assert (await client.get(USERS, headers=headers)).status_code == 403
    assert (await client.get("/api/dashboard", headers=headers)).status_code == 403


@pytest.mark.asyncio
async def test_permission_revocation_and_fixed_roles(team, client):
    role = await matrix(client, team)
    assert (await client.get(MATRIX, headers=team.headers[1])).status_code == 403
    await save(client, team, await matrix(client, team, "admin"), "SELF", 403)
    await save(client, team, dict(role, permissions=["org:admin"]), "SELF", 403)
    await save(client, team, dict(role, permissions=["bad:code"]), "SELF", 422)
    role["permissions"].remove("users:read")
    role["permissions"].remove("office:review")
    await save(client, team, role, "SELF")
    assert (await client.get(USERS, headers=team.headers[1])).status_code == 403
    assert "users:read" not in (await client.get(ME, headers=team.headers[1])).json()["permissions"]
    from app.services.office_flow import eligible
    async with team.db() as db:
        assert team.ids[1] not in (await db.scalars(eligible(team.org, "office:review"))).all()


@pytest.mark.asyncio
async def test_missing_route_declaration_is_denied(caplog):
    from app.main import app
    from app.auth.route_scope import missing_declarations
    assert not missing_declarations(app)
    isolated = FastAPI(dependencies=app.router.dependencies)

    @isolated.get("/api/undeclared")
    async def undeclared():
        raise AssertionError("未声明范围的处理函数不应执行")

    async with AsyncClient(transport=ASGITransport(app=isolated), base_url="http://test") as client:
        assert (await client.get("/api/undeclared")).status_code == 403
    assert "undeclared" in caplog.text


@pytest.mark.asyncio
async def test_empty_override_survives_reseed_and_isolated_between_organizations(team, client):
    from app.seed import seed_database

    current = await matrix(client, team)
    current["permissions"] = ["agent:admin"]  # 保留岗位原有的固定权限，移除可分配权限。
    await save(client, team, current, "SELF")
    async with team.db() as db:
        await seed_database(db)
    assert (await matrix(client, team))["permissions"] == current["permissions"]
    assert (await client.get(USERS, headers=team.headers[1])).status_code == 403

    switched = await client.post(
        "/api/auth/switch-organization",
        headers=team.headers[0],
        json={"organization_id": team.other},
    )
    headers = {"Authorization": "Bearer " + switched.json()["access_token"]}
    other = (await client.get(ME, headers=headers)).json()
    assert other["organization_id"] == team.other
    assert "users:read" in other["permissions"]
    # 另一组织的经理没有有效任职，不应扩大为全公司。
    assert (await client.get(USERS, headers=headers)).json()["total"] == 0


@pytest.mark.asyncio
async def test_restricted_user_can_switch_but_cannot_access_business(team, client):
    await save(client, team, await matrix(client, team, "user"), "DENY")
    headers = team.headers[0]
    assert (await client.get(ME, headers=headers)).json()["permissions"] == []
    assert (await client.get(STRUCTURE, headers=headers)).status_code == 403
    switched = await client.post(
        "/api/auth/switch-organization", headers=headers, json={"organization_id": team.other}
    )
    assert switched.status_code == 200


@pytest.mark.asyncio
async def test_default_lifetimes_and_rotation(team, client):
    from app.auth.security import decode_token
    from app.config import Settings

    assert Settings.model_fields["single_user_mode"].default is False
    login = await client.post(
        "/api/auth/login", json={"username": "employee", "password": team.password}
    )
    tokens = login.json()
    for kind, seconds in (("access", 900), ("refresh", 604800)):
        claims = decode_token(tokens[f"{kind}_token"], kind)
        assert claims["exp"] - claims["iat"] == seconds
    refresh = {"refresh_token": tokens["refresh_token"]}
    assert (await client.post("/api/auth/refresh", json=refresh)).status_code == 200
    assert (await client.post("/api/auth/refresh", json=refresh)).status_code == 401
    assert (await client.get(ME)).status_code == 401


def test_upgrade_and_downgrade_do_not_discard_organization_policies(tmp_path, monkeypatch):
    import sqlite3
    from alembic import command
    from alembic.config import Config
    from app.config import get_settings

    db_path = tmp_path / "isolated.sqlite"
    monkeypatch.setattr(get_settings(), "database_url", "sqlite+aiosqlite:///" + db_path.as_posix())
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "20261216_0034")
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO connector_states VALUES (?, ?, ?, ?)", (9, "oa", 1, "a" * 64))
    with pytest.raises(RuntimeError, match="请先迁出同步状态"):
        command.downgrade(cfg, "20261215_0033")
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT version FROM connector_states").fetchall() == [(1,)]
        conn.execute("DELETE FROM connector_states WHERE organization_id = ?", (9,))
    command.downgrade(cfg, "20261215_0033")
    with sqlite3.connect(db_path) as conn:
        conn.execute("INSERT INTO system_settings VALUES (?, ?, ?)", (9, "oa", False))
    with pytest.raises(RuntimeError, match="禁止直接降级"):
        command.downgrade(cfg, "-1")
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT enabled FROM system_settings").fetchall() == [(0,)]
        conn.execute("DELETE FROM system_settings WHERE organization_id = ?", (9,))
    command.downgrade(cfg, "-1")
    command.upgrade(cfg, "head")
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM access_grants").fetchone() == (0,)
