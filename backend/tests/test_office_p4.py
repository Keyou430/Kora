"""管理员模板、Agent 联合办理和敏感明细导出。"""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import OrganizationPlacement
from test_office_flow_rules import node, publish, template
from test_office_joint_review import start, vote
from test_office_p2 import form, self_node


async def test_parallel_join_return_and_version_snapshot(team):
    nodes = [node("lead", [team.ids[1]], parallel_group="joint"),
             node("finance", [team.ids[2]], parallel_group="joint"),
             node("final", [team.ids[3]], return_to="lead")]
    row = await start(team, nodes)
    assert (await team.api(2, "/inbox"))["total"] == 1
    assert (await vote(team, row, 1))["workflow"]["cursor"] == 0
    detail = await vote(team, row, 2)
    assert detail["workflow"]["cursor"] == 1
    await publish(team, [node()], expected_revision=1)
    returned = await vote(team, row, 3, "back")
    assert returned["workflow"]["revision"] == 1
    assert returned["status"] == "processing"
    assert [t["name"] for t in returned["workflow"]["tasks"] if t["cycle"] == 2] == ["lead", "finance"]
    await vote(team, row, 1)
    await vote(team, row, 2)
    assert (await vote(team, row, 3))["status"] == "approved"


@pytest.mark.parametrize("case", ["overlap", "lone", "future", "conditional", "missing"])
async def test_invalid_branch_or_return_is_rejected(team, case):
    first = node("first", [team.ids[1]], parallel_group="group")
    second = node("second", [team.ids[2]], parallel_group="group")
    nodes = {
        "overlap": [first, {**second, "members": first["members"]}],
        "lone": [first],
        "future": [node("a", return_to="b"), node("b")],
        "conditional": [node("lead", unit_id=1), node("b", return_to="lead")],
        "missing": [node("a", return_to="unknown")],
    }[case]
    await team.api(4, "/settings/flows/publish", template(nodes), expect=422)


async def test_branch_any_matches_department_or_amount(team):
    async with team.db() as db:
        unit = (await db.get(OrganizationPlacement, team.ids[0])).unit_id
    nodes = [node(), node("second", [team.ids[2]], unit_id=unit, min_cents=500, match="any")]
    await publish(team, nodes, "expense")
    body = form("expense", category="交通", amount_cents=100)
    row = await team.api(0, "/requests", body, expect=201)
    assert len((await team.api(0, f"/requests/{row['id']}/route"))["nodes"]) == 2


async def test_assistant_briefing_training_and_amount_confirmation(team):
    day = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
    course = await team.api(4, "/courses", {"title": "合同实务", "description": "实训"})
    plan = await team.api(4, "/training-plans", {
        "course_id": course["id"], "date": day, "capacity": 1, "instructor": "讲师",
    })
    await publish(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")], "training")
    preview = "/assistant/preview"
    report = await team.api(0, preview, {"text": "我的办公简报"})
    assert report["intent"] == "briefing"
    assert report["plans"][0]["id"] == plan["id"]
    result = await team.api(0, preview, {"text": f"报名培训 {plan['id']} 提高业务能力"})
    confirmed = {"preview_id": result["preview_id"], "confirmed": True}
    assert (await team.api(0, "/assistant/confirm", confirmed))["kind"] == "training"
    await team.api(0, preview, {"text": f"报名培训 {plan['id']} 再次报名"}, expect=409)
    expense = await team.api(0, preview, {"text": "申请报销 交通 12.30元 客户拜访"})
    data = {"preview_id": expense["preview_id"], "confirmed": True}
    await team.api(0, "/assistant/confirm", data, expect=422)
    await team.api(0, "/assistant/confirm", {**data, "verified_cents": 123}, expect=422)
    await team.api(4, "/business/budgets", {"category": "交通", "budget_cents": 5000})
    paid = await team.api(0, "/assistant/confirm", {**data, "verified_cents": 1230})
    assert paid["fields"]["amount_cents"] == 1230


async def test_sensitive_export_is_bound_to_snapshot_and_consumed_once(team):
    row = await team.submit()
    data = {"filters": {"kind": "leave"}, "reason": "归档核对"}
    await team.api(0, "/exports", data, expect=409)
    await publish(team, [node()], "data_export")
    ticket = await team.api(0, "/exports", data, key="archive")
    assert (await team.api(0, "/exports", data, key="archive"))["id"] == ticket["id"]
    path = f"/exports/{ticket['id']}/download"
    await team.api(0, path, {}, expect=409)
    await vote(team, ticket, 1)
    await team.api(1, path, {}, expect=404)
    detail = f"/requests/{ticket['id']}"
    assert (await team.api(0, detail))["allowed_actions"] == ["download"]
    later = await team.submit()
    res = await team.api(0, path, {}, expect=None)
    assert res.status_code == 200
    assert row["reason"] in res.text
    assert later["number"] not in res.text
    assert (await team.api(0, detail))["allowed_actions"] == ["view"]
    await team.api(0, path, {}, expect=409)


async def test_closed_candidate_masks_resume_for_previous_interviewer(team):
    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], form("vacancy", position_id=pos, slots=1))
    await vote(team, vacancy, 1)
    row = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                      form("candidate", vacancy_id=vacancy["id"], profile="私密履历"))
    path = f"/requests/{row['id']}"
    assert (await team.api(1, path))["fields"]["profile"] == "私密履历"
    await vote(team, row, 1)
    assert "私密履历" not in str(await team.api(1, path))
    assert (await team.api(1, "/records/candidate?q=私密履历"))["total"] == 0
    assert (await team.api(2, path))["fields"]["profile"] == "私密履历"
    assert (await team.api(0, path))["fields"]["profile"] == "私密履历"


async def test_export_rechecks_current_actor_after_approval(team):
    source = await start(team, [node("review", [team.ids[1]])])
    await publish(team, [node("final", [team.ids[2]])], "data_export")
    ticket = await team.api(1, "/exports", {"filters": {"kind": "leave"}, "reason": "归档"})
    await vote(team, ticket, 2)
    await vote(team, source, 1)
    await team.api(1, f"/exports/{ticket['id']}/download", {}, expect=403)


async def test_no_manual_export_request_or_unconfigured_return(team):
    await team.api(0, "/requests", form("data_export", records="1", scope="全部"), expect=422)
    row = await start(team, [node()])
    await vote(team, row, 1, "back", expect=403)
    assert (await team.api(1, "/inbox"))["total"] == 1


async def test_expired_export_and_spreadsheet_safe_values(team):
    from sqlalchemy import update
    from app.models import OfficeRequest
    from app.services.office_exports import safe_cell

    assert safe_cell(" =1+2") == "' =1+2"
    assert safe_cell("普通申请") == "普通申请"
    await team.submit()
    await publish(team, [node()], "data_export")
    row = await team.api(0, "/exports", {"filters": {"kind": "leave"}, "reason": "审计"})
    await vote(team, row, 1)
    async with team.db() as db:
        await db.execute(update(OfficeRequest).where(OfficeRequest.id == row["id"]).values(
            completed_at=datetime.now(UTC) - timedelta(days=2)))
        await db.commit()
    await team.api(0, f"/exports/{row['id']}/download", {}, expect=409)

    assert (await team.api(0, f"/requests/{row['id']}"))["allowed_actions"] == ["view"]


async def test_training_assessment_masked_in_history_as_well_as_fields(team):
    from test_personnel_supervision import complete

    today = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    row = await start(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")],
                      form("training", title="通识课", date=today))
    await vote(team, row, 1)
    path = f"/requests/{row['id']}"
    await complete(team, 0, path)
    task = await team.api(2, path)
    await team.api(2, path + "/actions", dict(node_task_id=task["node_task_id"], version=task["version"],
                                             action="complete", comment="单独辅导内容", score=65))
    assert "单独辅导内容" not in str(await team.api(1, path))
    assert (await team.api(0, path))["fields"]["assessment"] == "单独辅导内容"


async def test_talent_register_only_offers_unused_position_to_candidate(team):
    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], form("vacancy", position_id=pos, slots=1))
    await vote(team, vacancy, 1)
    row = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                      form("candidate", vacancy_id=vacancy["id"], profile="测试履历"))
    await vote(team, row, 1)
    await vote(team, row, 2)
    path = "/records/candidate"
    assert (await team.api(0, path))["items"][0]["onboard_position_id"] == pos
    assert "onboard_position_id" not in (await team.api(1, path))["items"][0]
    await start(team, [node(), node("register", [team.ids[4]], action="register")],
                form("onboard", position_id=pos, candidate_id=row["id"]))
    assert "onboard_position_id" not in (await team.api(0, path))["items"][0]
