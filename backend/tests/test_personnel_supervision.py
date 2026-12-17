"""固定模板驱动督办和人事登记。"""

from sqlalchemy import select

from app.models import OfficeMessage, OrganizationMembership, OrganizationPlacement
from test_office_flow_rules import node, publish


async def draft(team, kind, **fields):
    row = await team.api(0, "/requests", dict(kind=kind, fields=fields, reason="业务验证"), expect=201)
    return f"/requests/{row['id']}"


async def approved(team, kind, action="approve", **fields):
    tail = [node("register", [team.ids[4]], action="register")]
    if kind == "supervision":
        tail = [
            node("work", [team.ids[2]], action="handover"),
            dict(key="accept", name="验收", action="accept", source="applicant", return_to="work"),
        ]
    await publish(team, [node(), *tail], kind)
    path = await draft(team, kind, **fields)
    route = await team.api(0, path + "/route")
    await team.api(0, path + "/submit", dict(version=1, route_token=route["route_token"]))
    row = await team.api(1, path)
    await team.api(1, path + "/decisions", dict(
        version=row["version"], step_id=row["current_step_id"], node_task_id=row["node_task_id"],
        action=action, comment="已核实",
    ))
    return path


async def complete(team, who, path, comment="办理完成", action="complete", expect=200):
    row = await team.api(who, path)
    return await team.api(who, path + "/actions", dict(
        node_task_id=row["node_task_id"], version=row["version"], action=action, comment=comment,
    ), expect=expect)


async def test_supervision_dispatch_urge_rework_archive(team):
    path = await approved(team, "supervision", title="跟进整改", deadline="2099-05-01")
    await team.api(3, path, expect=404)
    assert (await team.api(3, "/register?group=supervision"))["total"] == 0
    for who in (0, 1, 2, 4):
        page = await team.api(who, "/register?group=supervision")
        assert page["items"][0]["can_view"] is (who != 4)
    await team.api(2, path + "/urge", {"version": 3}, expect=403)
    for _ in range(2):
        result = await team.api(0, path + "/urge", {"version": 3}, key="first-urge")
        assert result["notified"] == 1
    assert (await team.api(0, path + "/urge", {"version": 3}))["notified"] == 0
    async with team.db() as db:
        notices = (await db.scalars(select(OfficeMessage).filter_by(
            summary="督办催办 · 请及时反馈", recipient_id=team.ids[2],
        ))).all()
        assert len(notices) == 1
    await complete(team, 2, path, "  ", expect=422)
    await complete(team, 2, path, "初次反馈")
    await complete(team, 0, path, "请补充结果", "back")
    await complete(team, 2, path, "复核完毕")
    row = await complete(team, 0, path)
    assert row["workflow"]["status"] == "completed"
    assert row["fields"]["archived_at"]
    assert row["fields"]["feedback"] == "复核完毕"
    assert (await team.api(0, "/register?group=supervision&stage=archived"))["total"] == 1
    assert (await team.api(3, "/register?group=supervision"))["total"] == 0
    await team.api(0, path + "/urge", {"version": row["version"]}, expect=409)


async def test_personnel_register_updates_placement_and_only_current_membership(team):
    options = (await team.api(0, "/personnel/positions"))["items"]
    async with team.db() as db:
        initial = (await db.get(OrganizationPlacement, team.ids[0])).position_id
        target = next(item for item in options if item["id"] != initial)
    path = await approved(team, "onboard", position_id=initial)
    await team.api(3, path, expect=404)
    assert (await complete(team, 4, path))["fields"]["employment"] == "probation"
    path = await approved(team, "regularize", summary="试用期考核通过")
    assert (await complete(team, 4, path))["fields"]["employment"] == "active"
    path = await approved(team, "transfer", position_id=target["id"])
    async with team.db() as db:
        assert (await db.get(OrganizationPlacement, team.ids[0])).position_id == initial
    await complete(team, 4, path)
    async with team.db() as db:
        assert (await db.get(OrganizationPlacement, team.ids[0])).position_id == target["id"]
    path = await approved(team, "offboard", handover="资料已交接")
    await complete(team, 4, path)
    await team.api(0, "/requests", expect=403)
    async with team.db() as db:
        assert not (await db.get(OrganizationMembership, team.ids[0])).is_active
        assert (await db.scalar(select(OrganizationMembership).filter_by(
            organization_id=team.other, user_id=team.users[0]))).is_active
    assert (await team.api(4, "/register?group=personnel&stage=archived"))["total"] == 4


async def test_no_template_no_fallback_and_invalid_fields(team):
    path = await draft(team, "supervision", title="核对", deadline="2099-01-01")
    await team.api(0, path + "/submit", {"version": 1}, expect=409)
    for kind, fields in (("transfer", {"position_id": True}), ("offboard", {"member_id": 2}),
                         ("supervision", {"deadline": "bad", "title": "核对"})):
        await team.api(0, "/requests", {"kind": kind, "reason": "核对", "fields": fields}, expect=422)
    await team.api(0, "/register?group=other", expect=422)


async def test_rejected_personnel_has_no_side_effects(team):
    path = await approved(team, "offboard", action="reject", handover="尚未完成")
    assert (await team.api(0, path))["status"] == "rejected"
    assert (await team.api(0, "/register?group=personnel&stage=archived"))["total"] == 0
    assert (await team.api(0, "/register?group=personnel&stage=rejected"))["total"] == 1


async def test_register_blocks_overlapping_requests_and_changed_placement(team):
    path = await approved(team, "offboard", handover="资料已交接")
    pending = await draft(team, "offboard", handover="重复申请")
    route = await team.api(0, pending + "/route")
    await team.api(0, pending + "/submit", dict(version=1, route_token=route["route_token"]), expect=409)
    async with team.db() as db:
        await db.delete(await db.get(OrganizationPlacement, team.ids[0]))
        await db.commit()
    await complete(team, 4, path, expect=409)
    assert (await team.api(0, path))["workflow"]["status"] == "active"


async def test_reassignment_must_keep_supervision_acceptance_independent(team):
    from test_office_joint_review import start, vote

    row = await start(team, [
        node("review", [team.ids[4]]),
        node("work", action="handover"),
        node("accept", [team.ids[2]], action="accept"),
    ], dict(kind="supervision", reason="整改", fields={"title": "验收分离", "deadline": "2099-01-01"}))
    await vote(team, row, 4)
    async with team.db() as db:
        placement = await db.get(OrganizationPlacement, team.ids[0])
        placement.manager_membership_id = team.ids[2]
        await db.commit()
    blocked = (await team.api(4, "/requests?scope=exceptions"))["items"][0]
    assert blocked["candidates"] == []
    await team.api(4, f"/requests/{row['id']}/reassign", dict(
        version=blocked["version"], step_id=blocked["step_id"],
        node_task_id=blocked["node_task_id"], reviewer_id=team.ids[2], reason="主管变更",
    ), expect=409)
