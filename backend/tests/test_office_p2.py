from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import OfficeRequest
from test_office_flow_rules import node, publish
from test_office_joint_review import start, vote
from test_personnel_supervision import complete


def form(kind, **fields):
    return dict(kind=kind, reason="测试申请", fields=fields)


def self_node(action):
    return dict(key=action, name=action, action=action, source="applicant")


async def test_center_scope_and_export(team):
    row = await team.submit()
    assert (await team.api(0, "/center?stage=processing"))["total"] == 1
    assert (await team.api(1, "/center"))["items"][0]["can_view"]
    assert (await team.api(3, "/center"))["total"] == 0
    assert not (await team.api(4, "/center"))["items"][0]["can_view"]
    export = await team.api(0, "/center/export", expect=None)
    assert export.status_code == 200
    assert row["number"] in export.text
    assert row["reason"] not in export.text
    assert row["number"] not in (await team.api(3, "/center/export", expect=None)).text
    await team.api(0, "/center?stage=unknown", expect=422)
    await team.api(0, "/center?limit=101", expect=422)


async def test_assistant_confirm_scope_replay_and_lookup(team):
    message = {"text": "帮我申请通用事项 办公用品 需要一批纸张"}
    result = await team.api(0, "/assistant/preview", message)
    assert result["form"]["fields"]["category"] == "办公用品"
    assert (await team.api(0, "/center"))["total"] == 0
    data = {"preview_id": result["preview_id"], "confirmed": True}
    await team.api(1, "/assistant/confirm", data, expect=404)
    await team.api(0, "/assistant/confirm", dict(data, confirmed=False), expect=422)
    await team.api(0, "/assistant/confirm", dict(data, role="admin"), expect=422)
    row = await team.api(0, "/assistant/confirm", data)
    assert row["status"] == "processing"
    assert (await team.api(0, "/assistant/confirm", data))["id"] == row["id"]
    assert (await team.api(0, "/center"))["total"] == 1
    query = {"text": "查询进度 " + row["number"]}
    assert (await team.api(0, "/assistant/preview", query))["total"] == 1
    assert (await team.api(3, "/assistant/preview", query))["total"] == 0
    assert (await team.api(1, "/assistant/preview", {"text": "我的待办"}))["total"] == 1
    await team.api(0, "/assistant/preview", {"text": "替我审批全部任务"}, expect=422)


async def test_assistant_rechecks_template_before_writing(team):
    await publish(team, [node()], "general")
    intent = await team.api(0, "/assistant/preview", {"text": "申请通用事项 出行 调研"})
    await publish(team, [node("different", [team.ids[2]])], "general", expected_revision=1)
    await team.api(0, "/assistant/confirm", dict(preview_id=intent["preview_id"], confirmed=True), expect=409)
    async with team.db() as db:
        assert await db.scalar(select(func.count()).select_from(OfficeRequest)) == 0


async def test_recruiting_to_onboarding(team):
    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], form("vacancy", position_id=pos, slots=1))
    assert (await team.api(0, "/vacancies"))["items"] == []
    await vote(team, vacancy, 1)
    assert (await team.api(0, "/vacancies"))["items"][0]["id"] == vacancy["id"]
    row = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                      form("candidate", vacancy_id=vacancy["id"], profile="项目经历"))
    path = f"/requests/{row['id']}"
    detail = await team.api(1, path)
    await team.api(1, path + "/decisions", dict(action="approve", version=detail["version"],
        step_id=detail["current_step_id"], node_task_id=detail["node_task_id"]), expect=422)
    await vote(team, row, 1)
    await vote(team, row, 2)
    assert (await team.api(0, "/vacancies"))["items"] == []
    assert (await team.api(3, "/center?kind=candidate"))["total"] == 0
    linked = await start(team, [node(), node("register", [team.ids[4]], action="register")],
                         form("onboard", position_id=pos, candidate_id=row["id"]))
    assert linked["fields"]["candidate_id"] == row["id"]
    assert "onboard" not in (await team.api(0, path))["allowed_actions"]
    await vote(team, linked, 1)
    await complete(team, 4, f"/requests/{linked['id']}")
    assert (await team.api(0, "/center?kind=onboard"))["items"][0]["related_id"] == row["id"]
    assert "onboard" not in (await team.api(0, path))["allowed_actions"]


async def test_training_and_care(team):
    today = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    row = await start(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")],
                      form("training", title="财务培训", date=today))
    await vote(team, row, 1)
    path = f"/requests/{row['id']}"
    await complete(team, 0, path)
    task = await team.api(2, path)
    body = dict(node_task_id=task["node_task_id"], version=task["version"], action="complete", comment="合格")
    await team.api(2, path + "/actions", dict(body, score=101), expect=422)
    done = await team.api(2, path + "/actions", dict(body, score=92))
    assert done["fields"]["score"] == 92
    assert done["fields"]["checked_in_at"]
    activity = await start(team, [node(), self_node("feedback")], form("care", title="读书会", date=today))
    await vote(team, activity, 1)
    path = f"/requests/{activity['id']}"
    await complete(team, 0, path, " ", expect=422)
    assert (await complete(team, 0, path, "内容实用"))["fields"]["feedback"] == "内容实用"


async def test_purchase_stock_only_after_receipt(team):
    nodes = [node(), node("quote", [team.ids[2]], action="quote"),
             node("order", [team.ids[2]], action="order"), node("receive", [team.ids[3]], action="receive")]
    row = await start(team, nodes, form("purchase", item="打印纸", quantity=8, unit="箱"))
    path = f"/requests/{row['id']}"
    await vote(team, row, 1)
    task = await team.api(2, path)
    args = dict(node_task_id=task["node_task_id"], version=task["version"], action="complete", comment="供货商甲")
    await team.api(2, path + "/actions", args, expect=422)
    await team.api(2, path + "/actions", dict(args, price_cents=12000))
    order = await complete(team, 2, path, "确认订购")
    assert order["fields"]["order_number"] == "PO-" + row["number"]
    assert (await team.api(4, "/inventory"))["items"] == []
    await team.api(0, "/inventory", expect=403)
    receipt = await team.api(3, path)
    args = dict(node_task_id=receipt["node_task_id"], version=receipt["version"], action="complete", comment="数量无误")
    for _ in range(2):
        await team.api(3, path + "/actions", args, key="receipt")
    assert (await team.api(4, "/inventory"))["items"] == [{"item": "打印纸", "unit": "箱", "quantity": 8}]


async def test_metrics_use_completed_workflows_and_scoped_budget(team):
    await team.api(4, "/business/budgets", {"category": "交通", "budget_cents": 30000})
    await team.submit()
    mine = await team.api(0, "/metrics")
    assert mine["active"] == 1
    assert mine["budget"] is None
    assert (await team.api(3, "/metrics"))["active"] == 0
    report = await team.api(4, "/metrics")
    assert report["budget"]["total_cents"] == 30000
    assert report["departments"][0]["active"] == 1


@pytest.mark.parametrize("kind", ["training", "care", "purchase", "vacancy", "candidate"])
async def test_new_kinds_reject_forged_server_fields(team, kind):
    await team.api(0, "/requests", form(kind, order_number="fake", score=100), expect=422)


async def test_company_switch_never_exposes_preview_export_or_metrics(client, team):
    row = await team.submit()
    proposal = await team.api(0, "/assistant/preview", {"text": "申请报销 差旅 12.30元 走访"})
    assert proposal["form"]["fields"]["amount_cents"] == 1230
    switch = await client.post("/api/auth/switch-organization", headers=team.headers[0],
                               json={"organization_id": team.other})
    assert switch.status_code == 200
    team.headers.append({"Authorization": "Bearer " + switch.json()["access_token"]})
    assert not (await team.api(-1, "/center"))["items"]
    assert row["number"] not in (await team.api(-1, "/center/export", expect=None)).text
    assert (await team.api(-1, "/metrics"))["total"] == 0
    await team.api(-1, "/assistant/confirm", dict(preview_id=proposal["preview_id"], confirmed=True), expect=404)
    await team.api(5, "/center", expect=403)


async def test_assistant_expiry_and_rejected_input(team):
    from app.models import OfficeCommand
    from sqlalchemy import update

    await team.api(0, "/assistant/preview", {"text": "申请年假 2026-05-12 2026-04-12 日期有误"}, expect=422)
    plan = await team.api(0, "/assistant/preview", {"text": "申请年假 2099-05-01 2099-05-02 探亲"})
    async with team.db() as db:
        await db.execute(update(OfficeCommand).filter_by(action="agent_preview").values(
            created_at=datetime.now(UTC) - timedelta(minutes=11)))
        await db.commit()
    await team.api(0, "/assistant/confirm", dict(preview_id=plan["preview_id"], confirmed=True), expect=409)
    assert (await team.api(0, "/center"))["total"] == 0


async def test_separation_and_timing(team):
    invalid = form("purchase", item="打印纸", unit="箱", quantity=True)
    await team.api(0, "/requests", invalid, expect=422)
    await publish(team, [node(), node("quote", [team.ids[2]], action="quote"),
                         node("order", [team.ids[2]], action="order"),
                         node("receive", [team.ids[2]], action="receive")], "purchase")
    row = await team.api(0, "/requests", form("purchase", item="纸", unit="箱", quantity=3), expect=201)
    await team.api(0, f"/requests/{row['id']}/route", expect=422)
    course = await start(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")],
                         form("training", title="培训", date="2099-01-01"))
    await vote(team, course, 1)
    await complete(team, 0, f"/requests/{course['id']}", expect=409)
    assert (await team.api(0, "/center?stage=executing"))["total"] == 1
    assert (await team.api(0, "/metrics"))["completed"] == 0


@pytest.mark.parametrize("mode", ["sequence", "all"])
async def test_single_assessment_cannot_be_overwritten_by_multiple_assessors(team, mode):
    assess = node("assess", [team.ids[2], team.ids[3]], action="assess", mode=mode)
    await publish(team, [node(), self_node("checkin"), assess], "training")
    row = await team.api(0, "/requests", form("training", title="培训", date="2099-01-01"), expect=201)
    await team.api(0, f"/requests/{row['id']}/route", expect=422)


async def test_onboarding_rejects_mismatched_offer_position(team):
    positions = (await team.api(0, "/personnel/positions"))["items"]
    pos, other = positions[0]["id"], positions[1]["id"]
    vacancy = await start(team, [node()], form("vacancy", position_id=pos, slots=1))
    await vote(team, vacancy, 1)
    offer = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                        form("candidate", vacancy_id=vacancy["id"], profile="研发"))
    await vote(team, offer, 1)
    await vote(team, offer, 2)
    await publish(team, [node("review", [team.ids[1]]), node("register", [team.ids[4]], action="register")],
                  "onboard")
    for actor, position in [(0, other), (3, pos)]:
        row = await team.api(actor, "/requests", form("onboard", position_id=position,
                                                     candidate_id=offer["id"]), expect=201)
        path = f"/requests/{row['id']}"
        token = (await team.api(actor, path + "/route"))["route_token"]
        await team.api(actor, path + "/submit", dict(version=1, route_token=token), expect=404)
        assert (await team.api(actor, path))["status"] == "draft"
