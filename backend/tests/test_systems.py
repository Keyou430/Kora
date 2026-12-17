"""公共系统目录的权限、开关与全部旧门户入口契约。"""

import pytest
from sqlalchemy import select

from app.database import SessionLocal
from app.models import OfficeRequest, OrganizationMembership, Role, User, WorkItem
from app.models.access import SystemSetting


async def test_office_workspace_summary_and_detail_boundaries(client, team):
    row = await team.submit()
    path = "/api/systems/oa/workspace"
    async with team.db() as db:
        member = await db.get(OrganizationMembership, team.ids[2])
        member.role_id = await db.scalar(select(Role.id).filter_by(name="org_admin"))
        await db.commit()
    for index in (0, 1, 2, 3, 4):
        response = await client.get(path, headers=team.headers[index])
        block = response.json()["office_requests"]
        assert block == await team.api(index, "/center")
        assert block["total"] == (0 if index == 3 else 1)
        assert row["reason"] not in response.text
        if block["items"]:
            assert block["items"][0]["can_view"] == (index in (0, 1))
        if index >= 2:
            await team.api(index, f"/requests/{row['id']}", expect=404)
    assert (await client.get(path, headers=team.headers[5])).status_code == 403
    switch = await client.post("/api/auth/switch-organization", headers=team.headers[0],
                               json={"organization_id": team.other})
    other = {"Authorization": "Bearer " + switch.json()["access_token"]}
    assert (await client.get(path, headers=other)).json()["office_requests"]["total"] == 0


async def test_office_workspace_uses_live_supervision_stage(client, team):
    from test_personnel_supervision import approved, complete

    path = await approved(team, "supervision", title="跟进整改", deadline="2099-05-01")
    for stage in ("executing", "completed"):
        response = await client.get("/api/systems/supervision/workspace", headers=team.headers[0])
        block = response.json()["office_requests"]
        assert block == await team.api(0, "/center?kind=supervision")
        assert block["items"][0]["stage"] == stage
        if stage == "executing":
            await complete(team, 2, path)
            await complete(team, 0, path)


async def test_office_workspace_preview_counts_before_limit(client, team):
    path = "/api/systems/finance/workspace"
    for count in (0, 5, 6):
        async with team.db() as db:
            for i in range(5 if count == 5 else min(count, 1)):
                db.add(OfficeRequest(organization_id=team.org, applicant_id=team.ids[0],
                                     kind="expense", number=f"R{count}-{i}"))
            await db.commit()
        block = (await client.get(path, headers=team.headers[0])).json()["office_requests"]
        assert block == await team.api(0, "/center?kind=expense&limit=5")
        assert block["total"] == count
        assert len(block["items"]) == min(count, 5)


@pytest.mark.asyncio
async def test_systems_list_and_manage_require_auth(client, admin_headers):
    assert (await client.get("/api/systems")).status_code == 401
    assert (await client.get("/api/systems/manage")).status_code == 401
    available = await client.get("/api/systems", headers=admin_headers)
    managed = await client.get("/api/systems/manage", headers=admin_headers)
    assert available.status_code == 200, available.text
    assert managed.status_code == 200, managed.text
    assert len(available.json()["items"]) == 16
    assert {row["code"] for row in available.json()["items"]} == {
        "oa", "supervision", "hr", "recruit", "training", "care", "crm", "erp",
        "ticket", "supply-chain", "finance", "fixed-assets", "property", "repair",
        "data-hub", "party",
    }


@pytest.mark.asyncio
async def test_system_toggle_is_org_scoped_and_open_is_audited(client, admin_headers):
    disabled = await client.put(
        "/api/systems/recruit", headers=admin_headers, json={"enabled": False}
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["enabled"] is False
    assert "recruit" not in {
        row["code"]
        for row in (await client.get("/api/systems", headers=admin_headers)).json()["items"]
    }
    assert (
        await client.post("/api/systems/recruit/open", headers=admin_headers)
    ).status_code == 403

    enabled = await client.put(
        "/api/systems/recruit", headers=admin_headers, json={"enabled": True}
    )
    assert enabled.status_code == 200, enabled.text
    opened = await client.post("/api/systems/recruit/open", headers=admin_headers)
    assert opened.status_code == 200, opened.text
    assert opened.json()["code"] == "recruit"


@pytest.mark.asyncio
async def test_every_legacy_system_has_a_filtered_internal_workspace(client, admin_headers):
    systems = (await client.get("/api/systems", headers=admin_headers)).json()["items"]
    for system in systems:
        code = system["code"]
        opened = await client.post(f"/api/systems/{code}/open", headers=admin_headers)
        assert opened.status_code == 200, f"{code}: {opened.text}"
        workspace = await client.get(
            f"/api/systems/{code}/workspace", headers=admin_headers
        )
        assert workspace.status_code == 200, f"{code}: {workspace.text}"
        payload = workspace.json()
        assert payload["system"]["code"] == code
        assert payload["system"]["path"] == f"/systems?code={code}"
        assert payload["actions"]
        tabs = {"hr": "personnel", "finance": "finance", "supervision": "supervision",
                "recruit": "recruit", "training": "training", "care": "care",
                "supply-chain": "purchase", "erp": "purchase"}
        if code in tabs:
            assert f"/services?tab={tabs[code]}" in {item["path"] for item in payload["actions"]}
        assert all(action["path"] in {
            "/office", "/organization", "/projects", "/library", "/inbox",
            "/services", "/portal", "/insights",
            "/services?tab=finance", "/services?tab=personnel", "/services?tab=supervision",
            "/services?tab=recruit", "/services?tab=training", "/services?tab=care", "/services?tab=purchase",
        } for action in payload["actions"])
        for key in ("work_items", "projects", "knowledge"):
            assert isinstance(payload[key], list), f"{code}: {key} must be an array"


@pytest.mark.asyncio
async def test_unknown_system_and_invalid_toggle_are_rejected(client, admin_headers):
    assert (
        await client.get("/api/systems/not-real/workspace", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/systems/not-real/open", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.put(
            "/api/systems/not-real", headers=admin_headers, json={"enabled": True}
        )
    ).status_code == 404
    assert (
        await client.put(
            "/api/systems/recruit", headers=admin_headers, json={"enabled": True, "extra": 1}
        )
    ).status_code == 422


@pytest.mark.asyncio
async def test_workspace_filters_real_personal_items_before_result_limit(client, admin_headers):
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.username == "admin"))
        membership = await db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == user.default_organization_id,
                OrganizationMembership.user_id == user.id,
            )
        )
        relevant = WorkItem(
            organization_id=membership.organization_id,
            assignee_membership_id=membership.id,
            created_by_membership_id=membership.id,
            title="新员工招聘面试计划",
            description="组织招聘候选人筛选",
        )
        unrelated = WorkItem(
            organization_id=membership.organization_id,
            assignee_membership_id=membership.id,
            created_by_membership_id=membership.id,
            title="日常维护",
            description="无领域关键词",
        )
        db.add_all([relevant, unrelated])
        await db.commit()
        relevant_id = relevant.id
        unrelated_id = unrelated.id

    response = await client.get(
        "/api/systems/recruit/workspace", headers=admin_headers
    )
    assert response.status_code == 200, response.text
    ids = {row["id"] for row in response.json()["work_items"]}
    assert relevant_id in ids
    assert unrelated_id not in ids


@pytest.mark.asyncio
async def test_system_switch_is_scoped_to_active_organization(client, team):
    async with team.db() as db:
        db.add(SystemSetting(organization_id=team.org, code="recruit", enabled=False))
        await db.commit()

    member_token = (await client.post(
        "/api/auth/switch-organization",
        headers=team.headers[0],
        json={"organization_id": team.other},
    ))
    assert member_token.status_code == 200, member_token.text
    other_headers = {"Authorization": f"Bearer {member_token.json()['access_token']}"}
    other_org_items = await client.get("/api/systems", headers=other_headers)
    assert other_org_items.status_code == 200, other_org_items.text
    assert "recruit" in {row["code"] for row in other_org_items.json()["items"]}

    active_items = await client.get("/api/systems", headers=team.headers[4])
    assert active_items.status_code == 200, active_items.text
    assert "recruit" not in {row["code"] for row in active_items.json()["items"]}


@pytest.mark.asyncio
async def test_guest_without_system_permissions_cannot_list_or_open(client, team):
    guest_headers = team.headers[5]
    assert (await client.get("/api/systems", headers=guest_headers)).status_code == 403
    assert (
        await client.post("/api/systems/oa/open", headers=guest_headers)
    ).status_code == 403
    assert (
        await client.get("/api/systems/oa/workspace", headers=guest_headers)
    ).status_code == 403
