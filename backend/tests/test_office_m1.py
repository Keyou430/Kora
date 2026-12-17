"""统一待办的撤权、请求重放与审批结果核对。"""

import pytest
from sqlalchemy import select, func

from app.models import AuditEvent, OrganizationPlacement
from test_access_policy import matrix, save
from test_office_flow_handover import own
from test_office_flow_rules import node
from test_office_joint_review import start, vote


def general():
    return dict(kind="general", reason="部门会议", fields={"category": "会议"})


def decision(detail, action="approve"):
    return dict(version=detail["version"], step_id=detail["current_step_id"],
                node_task_id=detail["node_task_id"], action=action, comment="核对结果")


@pytest.mark.parametrize("template", [False, True])
async def test_revoked_office_access_blocks_open_decision(team, client, template):
    row = await start(team, [node()], general()) if template else await team.submit()
    path = f"/requests/{row['id']}"
    detail = await team.api(1, path)
    role = await matrix(client, team)
    role["permissions"].remove("office:apply")
    assert "office:review" in role["permissions"]
    await save(client, team, role, role["scope"])
    await team.api(1, path, expect=403)
    await team.api(1, path + "/decisions", decision(detail), expect=403)
    assert (await team.api(0, path))["version"] == detail["version"]
    blocked = await team.api(4, "/requests?scope=exceptions")
    assert blocked["total"] == 1
    assert blocked["items"][0]["id"] == row["id"]


async def test_claim_replay_after_manager_change_cannot_read_old_snapshot(team):
    row = await start(
        team,
        [node("review", [team.ids[2]]), node("fix", action="repair", mode="any"),
         own("accept"), own("rate")],
        dict(kind="repair", fields={"description": "设备损坏"}, reason="内部报修"),
    )
    await vote(team, row, 2)
    path = f"/requests/{row['id']}"
    detail = await team.api(1, path)
    claim = dict(version=detail["version"], node_task_id=detail["node_task_id"], action="claim")
    first = await team.api(1, path + "/actions", claim, key="claim")
    assert await team.api(1, path + "/actions", claim, key="claim") == first
    async with team.db() as db:
        employee = await db.get(OrganizationPlacement, team.ids[0])
        employee.manager_membership_id = team.ids[3]
        await db.commit()
    await team.api(1, path, expect=404)
    await team.api(1, path + "/actions", claim, key="claim", expect=404)
    assert (await team.api(0, path))["version"] == first["version"]


@pytest.mark.parametrize("action,status", [("approve", "approved"), ("reject", "rejected")])
async def test_fixed_template_inbox_to_history_once(team, action, status):
    row = await start(team, [node()], general())
    path = f"/requests/{row['id']}"
    inbox = await team.api(1, "/inbox?source=approval")
    assert [item["href"] for item in inbox["items"]] == [f"/office?requestId={row['id']}"]
    payload = decision(await team.api(1, path), action)
    await team.api(3, path + "/decisions", payload, expect=404)
    result = await team.api(1, path + "/decisions", payload, key="review")
    assert await team.api(1, path + "/decisions", payload, key="review") == result
    await team.api(1, path + "/decisions", payload, expect=409)
    assert (await team.api(1, "/inbox"))["total"] == 0
    handled = await team.api(1, "/requests?scope=handled")
    assert [item["number"] for item in handled["items"]] == [row["number"]]
    assert (await team.api(0, path))["status"] == status
    assert (await team.api(0, "/messages"))["unread"] == 1
    async with team.db() as db:
        assert await db.scalar(select(func.count()).select_from(AuditEvent).filter_by(
            action="office.decide")) == 1
