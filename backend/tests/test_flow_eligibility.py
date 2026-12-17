"""动态部门负责人以及撤权后的流程资格回查。"""

import pytest
from sqlalchemy import update

from app.models import OrganizationMembership as Membership, OrganizationPlacement as Placement
from app.models.office_flow import FlowRun, FlowTask
from app.schemas.office_flow import FlowNode
from app.services.flow_actions import invalid_tasks
from app.services.office_flow import candidates


def head_node():
    return FlowNode(key="head", name="部门负责人", source="department_head")


@pytest.mark.asyncio
async def test_department_head_is_unique_active_same_department_report_root(team):
    async with team.db() as db:
        node = head_node()
        assert await candidates(db, team.org, node, team.ids[0], "leave") == [team.ids[1]]
        # 另一部门独立识别其负责人，不会误用第一个部门的负责人。
        await db.execute(
            update(Placement)
            .where(Placement.organization_id == team.org, Placement.membership_id == team.ids[3])
            .values(manager_membership_id=team.ids[2])
        )
        await db.execute(
            update(Placement)
            .where(Placement.organization_id == team.org, Placement.membership_id == team.ids[4])
            .values(manager_membership_id=team.ids[2])
        )
        await db.flush()
        assert await candidates(db, team.org, node, team.ids[3], "leave") == [team.ids[2]]
        # 同部门汇报关系成环后没有唯一负责人。
        await db.execute(
            update(Placement)
            .where(Placement.organization_id == team.org, Placement.membership_id == team.ids[1])
            .values(manager_membership_id=team.ids[0])
        )
        await db.flush()
        assert await candidates(db, team.org, node, team.ids[0], "leave") == []


@pytest.mark.asyncio
async def test_department_head_task_revoked_after_membership_deactivation(team):
    node = head_node().model_dump() | {"actors": [team.ids[1]]}
    run = FlowRun(
        organization_id=team.org,
        kind="leave",
        resource_id=910001,
        applicant_id=team.ids[0],
        template_id=1,
        revision=1,
        nodes=[node],
    )
    async with team.db() as db:
        db.add(run)
        await db.flush()
        task = FlowTask(
            organization_id=team.org,
            run_id=run.id,
            position=0,
            cycle=1,
            member_id=team.ids[1],
            action="approve",
            name="部门负责人",
            state="pending",
        )
        db.add(task)
        await db.flush()
        await db.execute(
            update(Membership)
            .where(Membership.organization_id == team.org, Membership.id == team.ids[1])
            .values(is_active=False)
        )
        await db.flush()
        assert await invalid_tasks(db, team.org, [(task, run)]) == [task.id]


async def test_role_task_loses_inbox_detail_and_decision_after_permission_revocation(team, client):
    from test_access_policy import matrix, save
    from test_office_joint_review import start

    row = await start(team, [dict(key="review", name="经理会签", source="role", role="manager")])
    path = f"/requests/{row['id']}"
    detail = await team.api(1, path)
    assert (await team.api(1, "/inbox"))["total"] == 1
    policy = await matrix(client, team)
    policy["permissions"].remove("office:review")
    await save(client, team, policy, "DEPARTMENT")
    assert (await team.api(1, "/inbox"))["total"] == 0
    await team.api(1, path, expect=404)
    await team.api(1, path + "/decisions", dict(
        action="approve", version=detail["version"], step_id=detail["current_step_id"],
        node_task_id=detail["node_task_id"],
    ), expect=403)
