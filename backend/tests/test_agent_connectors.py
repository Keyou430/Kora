"""通过真实路由校验工具、连接器及授权边界。"""

from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models import AuditEvent, ChatSession, OfficeRequest, OrganizationMembership, Project

SYNC = "/api/systems/crm/connector"
WORKSPACE = "/api/systems/crm/workspace"
CHAT = "/api/chat/sessions"


def snapshot(team, version=1):
    return {
        "version": version,
        "identities": [
            {"subject": f"u{i}", "membership_id": team.ids[i]} for i in range(3)
        ],
        "records": [
            {"external_id": str(i), "subject": f"u{i}", "title": f"商机{i}", "status": "跟进中"}
            for i in range(3)
        ],
    }


async def session_path(team, index=0):
    async with team.db() as db:
        session = ChatSession(
            organization_id=team.org, user_id=team.users[index], title="权限测试",
            hermes_session_id=uuid4().hex, hermes_backend="knowledge",
            surface="knowledge", knowledge_scope="none",
        )
        db.add(session)
        await db.commit()
        return f"{CHAT}/{session.id}"


async def revoke(client, team, *codes):
    path = "/api/access/matrix"
    admin = team.headers[4]
    roles = (await client.get(path, headers=admin)).json()["roles"]
    user = next(row for row in roles if row["name"] == "user")
    permissions = sorted(set(user["permissions"]) - set(codes))
    response = await client.put(path + "/user", headers=admin, json={
        "permissions": permissions, "revision": user["revision"], "scope": "SELF",
    })
    assert response.status_code == 200, response.text


async def test_native_counts_match_center_and_ignore_unrelated_records(team, client):
    path = await session_path(team) + "/messages"
    headers = team.headers[0]
    groups = {
        "oa": ["general", "attendance", "leave", "seal"],
        "hr": ["onboard", "regularize", "transfer", "offboard", "certificate"],
        "finance": ["expense"] * 6,
        "supervision": ["supervision"],
    }
    async with team.db() as db:
        for i, kind in enumerate([*sum(groups.values(), []), "purchase", "candidate"]):
            db.add(OfficeRequest(organization_id=team.org, applicant_id=team.ids[0],
                                 kind=kind, number=f"TEST-{i}"))
        db.add(Project(organization_id=team.org, owner_user_id=team.users[0],
                       name="费用报销", visibility="private"))
        await db.commit()
    center = (await team.api(0, "/center"))["items"]
    for code, kinds in groups.items():
        response = await client.get(f"/api/systems/{code}/workspace", headers=headers)
        block = response.json()["office_requests"]
        expected = [row for row in center if row["kind"] in kinds]
        assert block["items"] == expected[:5]
        assert block["total"] == len(expected) == len(kinds)
        reply = await client.post(path, headers=headers, json={"content": f"/工作台 {code}"})
        assert f"业务单据 {len(kinds)}" in reply.text
        assert "TEST-" not in reply.text
    assert "office_requests" not in (await client.get(WORKSPACE, headers=headers)).json()


async def test_native_counts_recheck_office_and_system_permissions(team, client):
    path = await session_path(team) + "/messages"
    headers = team.headers[0]
    prompt = {"content": "/工作台 hr"}
    url = "/api/systems/hr/workspace"
    assert "业务单据 0" in (await client.post(path, headers=headers, json=prompt)).text
    await revoke(client, team, "office:apply")
    assert "office_requests" not in (await client.get(url, headers=headers)).json()
    assert "业务单据" not in (await client.post(path, headers=headers, json=prompt)).text
    await client.put("/api/systems/hr", headers=team.headers[4], json={"enabled": False})
    assert (await client.get(url, headers=headers)).status_code == 403
    assert (await client.post(path, headers=headers, json=prompt)).status_code == 403


@pytest.mark.asyncio
async def test_connector_snapshot_and_scoped_workspace(team, client):
    admin = team.headers[4]
    body = snapshot(team)
    assert (await client.put(SYNC, headers=team.headers[0], json=body)).status_code == 403
    for replay in (False, True):
        response = await client.put(SYNC, headers=admin, json=body)
        assert response.status_code == 200, response.text
        assert response.json() == {"version": 1, "count": 3, "replayed": replay}
    for index, visible in ((0, ["0"]), (1, ["0", "1"]), (2, ["2"]), (4, ["0", "1", "2"])):
        data = (await client.get(WORKSPACE, headers=team.headers[index])).json()
        assert [item["external_id"] for item in data["records"]] == visible
        assert all("subject" not in item and "membership_id" not in item for item in data["records"])
    body["records"].pop()
    assert (await client.put(SYNC, headers=admin, json=body)).status_code == 409
    body["version"] = 2
    assert (await client.put(SYNC, headers=admin, json=body)).status_code == 200
    assert (await client.put(SYNC, headers=admin, json=snapshot(team))).status_code == 409
    assert (await client.get(WORKSPACE, headers=team.headers[2])).json()["records"] == []
    async with team.db() as db:
        events = (await db.scalars(select(AuditEvent).filter_by(action="connector.sync"))).all()
        assert len(events) == 2
        assert "商机" not in str([event.details for event in events])


@pytest.mark.asyncio
async def test_reject_ambiguous_inactive_and_foreign_subjects(team, client):
    admin = team.headers[4]
    async with team.db() as db:
        foreign = await db.scalar(select(OrganizationMembership.id).filter_by(organization_id=team.other))
        member = await db.get(OrganizationMembership, team.ids[3])
        member.is_active = False
        await db.commit()
    for invalid in (foreign, team.ids[3], team.ids[5], team.ids[1]):
        body = snapshot(team)
        body["identities"][0]["membership_id"] = invalid
        assert (await client.put(SYNC, headers=admin, json=body)).status_code == 422
    for field, value in (("subject", "unknown"), ("external_id", "1"), ("url", "unexpected")):
        body = snapshot(team)
        body["records"][0][field] = value
        assert (await client.put(SYNC, headers=admin, json=body)).status_code == 422
    assert (await client.get(WORKSPACE, headers=admin)).json()["records"] == []
    await client.put("/api/systems/crm", headers=admin, json={"enabled": False})
    assert (await client.put(SYNC, headers=admin, json=snapshot(team))).status_code == 403


@pytest.mark.asyncio
async def test_local_agent_command_is_scoped_audited_and_rechecked(team, client):
    path = await session_path(team) + "/messages"
    headers = team.headers[0]
    await client.put(SYNC, headers=team.headers[4], json=snapshot(team))
    async with team.db() as db:
        for i in (0, 1):
            db.add(Project(organization_id=team.org, owner_user_id=team.users[i],
                           name=f"客户{i}", visibility="private"))
        await db.commit()
    workspace = (await client.get(WORKSPACE, headers=headers)).json()
    assert [p["name"] for p in workspace["projects"]] == ["客户0"]
    prompt = {"content": "/工作台 crm"}
    result = await client.post(path, headers=headers, json=prompt)
    assert result.status_code == 200, result.text
    assert "同步记录 1" in result.text
    assert "项目 1" in result.text
    assert "商机" not in result.text
    assert (await client.post(path, headers=team.headers[1], json=prompt)).status_code == 404
    await revoke(client, team, "projects:read")
    assert (await client.post(path, headers=headers, json=prompt)).status_code == 403
    assert (await client.get(WORKSPACE, headers=headers)).status_code == 403
    async with team.db() as db:
        decisions = (await db.scalars(select(AuditEvent).filter_by(
            action="agent.tool.authorize").order_by(AuditEvent.id))).all()
        assert [event.details["allowed"] for event in decisions] == [True, False]


@pytest.mark.asyncio
async def test_revoked_knowledge_blocks_selected_and_legacy_sources(team, client):
    path = await session_path(team)
    headers = team.headers[0]
    scope = path + "/knowledge-scope"
    assert (await client.put(scope, headers=headers, json={"mode": "all_visible"})).status_code == 200
    await revoke(client, team, "knowledge:read")
    assert (await client.put(scope, headers=headers, json={"mode": "all_visible"})).status_code == 403
    for body in ({"content": "制度"}, {"content": "制度", "source_ids": [1]}):
        assert (await client.post(path + "/messages", headers=headers, json=body)).status_code == 403
    assert (await client.put(scope, headers=headers, json={"mode": "none"})).status_code == 200


@pytest.mark.asyncio
async def test_connector_clear_replay_and_org_switch(client, team):
    admin = team.headers[4]
    assert (await client.get(SYNC, headers=admin)).json() == {"version": 0, "count": 0}
    assert (await client.put(SYNC, headers=admin, json=snapshot(team))).status_code == 200
    assert (await client.get(SYNC, headers=admin)).json() == {"version": 1, "count": 3}
    switched = await client.post("/api/auth/switch-organization", headers=team.headers[0],
                                 json={"organization_id": team.other})
    headers = {"Authorization": "Bearer " + switched.json()["access_token"]}
    assert (await client.get(WORKSPACE, headers=headers)).json()["records"] == []
    body = {"identities": [], "records": [], "version": 2}
    assert (await client.put(SYNC, headers=admin, json=body)).status_code == 422
    body["clear"] = True
    assert (await client.put(SYNC, headers=admin, json=body)).status_code == 200
    assert (await client.get(SYNC, headers=admin)).json() == {"version": 2, "count": 0}


@pytest.mark.asyncio
async def test_tool_registry_denies_unknown_and_requires_run_permission(team, client):
    from app.auth.dependencies import get_current_organization_context
    from app.models import User
    from app.services import agent_tools as tools

    await revoke(client, team, "pipeline:run", "knowledge:read")
    async with team.db() as db:
        for index in (0, 4):
            user = await db.get(User, team.users[index])
            ctx = await get_current_organization_context({"organization_id": team.org}, user, db)
            assert not tools.permitted(ctx, "unknown")
            assert tools.permitted(ctx, tools.DRAFT)
            assert tools.permitted(ctx, tools.RUN_DRAFT) == (index == 4)
            assert tools.permitted(ctx, tools.APPROVE) == (index == 4)
    assert (await client.post("/api/chat/link-preview", headers=team.headers[0],
                              json={"url": "https://example.feishu.cn/docx/one"})).status_code == 403
    path = await session_path(team) + "/messages"
    for content in ("/工作台 crm extra", "/工作台", "/工作台 ../hr"):
        assert (await client.post(path, headers=team.headers[0], json={"content": content})).status_code == 422
    await client.put("/api/systems/crm", headers=team.headers[4], json={"enabled": False})
    assert (await client.post(path, headers=team.headers[0], json={"content": "/工作台 crm"})).status_code == 403
