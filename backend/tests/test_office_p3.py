"""P3 企业内办理、权限与数据一致性。"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.models import OfficeCommand


async def test_dialogue_is_scoped_and_single_use(team):
    path = "/assistant/preview"
    first = await team.api(0, path, {"text": "帮我申请报销"})
    assert first["intent"] == "clarify"
    assert first["field"] == "费用科目"
    body = dict(context_id=first["context_id"], text="交通")
    await team.api(1, path, body, expect=404)
    second = await team.api(0, path, body)
    assert second["field"] == "金额（元）"
    await team.api(0, path, body, expect=404)
    await team.api(0, path, dict(context_id=second["context_id"], text="abc 出差"), expect=422)
    result = await team.api(0, path, dict(context_id=second["context_id"], text="12.30元 走访"))
    assert result["form"]["fields"]["amount_cents"] == 1230
    assert result["form"]["fields"]["category"] == "交通"
    assert (await team.api(0, "/center"))["total"] == 0


async def test_assistant_cleanup_keeps_confirmation(team):
    path = "/assistant/preview"
    plan = await team.api(0, path, {"text": "申请通用事项 文具 领取纸张"})
    args = dict(preview_id=plan["preview_id"], confirmed=True)
    row = await team.api(0, "/assistant/confirm", args)
    await team.api(0, path, {"text": "申请年假"})
    await team.api(0, path, {"text": "申请通用事项 设备 耳机"})
    async with team.db() as db:
        await db.execute(update(OfficeCommand).where(OfficeCommand.action.in_(("agent_preview", "agent_dialogue")))
                         .values(created_at=datetime.now(UTC) - timedelta(minutes=12)))
        await db.commit()
    await team.api(0, path, {"text": "我的待办"})
    async with team.db() as db:
        left = await db.scalars(select(OfficeCommand.result).where(
            OfficeCommand.action.in_(("agent_preview", "agent_dialogue"))))
        assert list(left) == [{"request_id": row["id"]}]
    assert (await team.api(0, "/assistant/confirm", args))["id"] == row["id"]


async def test_stock_ledger_requires_receipt_and_serializes_count(team):
    from test_office_p2 import test_purchase_stock_only_after_receipt as buy

    await buy(team)
    await team.api(0, "/stock", expect=403)
    batch = (await team.api(4, "/stock"))["items"][0]
    assert batch["available"] == 8
    body = dict(request_id=batch["request_id"], action="issue", quantity=5, reason="领用")
    await team.api(0, "/stock", body, expect=403)
    for _ in range(2):
        result = await team.api(4, "/stock", body, key="issue")
        assert result["available"] == 3
    await team.api(4, "/stock", body, expect=409)
    await team.api(4, "/stock", dict(body, action="count", expected=8, quantity=4), expect=409)
    await team.api(4, "/stock", dict(body, action="count", expected=3, quantity=4))
    await team.api(4, "/stock", dict(body, action="return", quantity=2))
    await team.api(4, "/stock", dict(body, action="threshold", quantity=2))
    batch = (await team.api(4, "/stock"))["items"][0]
    assert batch["low"]
    assert batch["available"] == 2
    history = (await team.api(4, f"/stock/{batch['request_id']}/history"))["items"]
    assert [r["delta"] for r in history] == [0, -2, 1, -5, 8]
    await team.api(4, "/stock", dict(body, quantity=True), expect=422)
    await team.api(4, "/stock", dict(body, request_id=999999), expect=404)


async def test_course_catalog_capacity_and_transcript(team):
    from test_office_flow_rules import node, publish
    from test_office_joint_review import vote
    from test_office_p2 import form, self_node
    from test_personnel_supervision import complete

    today = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    data = {"title": "业务培训", "description": "审批和报销"}
    await team.api(0, "/courses", data, expect=403)
    course = await team.api(4, "/courses", data)
    session = await team.api(4, "/training-plans", dict(course_id=course["id"], date=today,
                             capacity=1, instructor="讲师甲"))
    assert (await team.api(0, "/courses"))["plans"][0]["available"] == 1
    await publish(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")], "training")
    body = form("training", title=data["title"], date=today, plan_id=session["id"])
    row = await team.api(0, "/requests", body, expect=201)
    path = f"/requests/{row['id']}"
    token = (await team.api(0, path + "/route"))["route_token"]
    await team.api(0, path + "/submit", dict(version=1, route_token=token))
    other = await team.api(0, "/requests", body, expect=201)
    await team.api(0, f"/requests/{other['id']}/submit", dict(version=1, route_token=token), expect=409)
    assert (await team.api(0, "/courses"))["plans"][0]["available"] == 0
    await vote(team, row, 1)
    await complete(team, 0, path)
    task = await team.api(2, path)
    await team.api(2, path + "/actions", dict(node_task_id=task["node_task_id"], version=task["version"],
                   action="complete", comment="通过", score=95))
    assert (await team.api(0, "/records/training"))["items"][0]["score"] == 95
    assert not (await team.api(3, "/records/training"))["items"]


async def test_only_current_interviewer_schedules_and_searches(team):
    from test_office_flow_rules import node
    from test_office_joint_review import start, vote
    from test_office_p2 import form

    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], form("vacancy", position_id=pos, slots=1))
    await vote(team, vacancy, 1)
    row = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                      form("candidate", vacancy_id=vacancy["id"], profile="项目管理"))
    path = f"/requests/{row['id']}"
    body = dict(version=2, at="2099-01-03T10:00:00+08:00", location="二号会议室")
    await team.api(3, path + "/interview", body, expect=404)
    await team.api(1, path + "/interview", dict(body, at="2020-01-01T00:00:00Z"), expect=422)
    await team.api(1, path + "/interview", body)
    assert (await team.api(0, path))["fields"]["interview_location"] == body["location"]
    assert (await team.api(1, "/records/candidate?q=管理"))["items"][0]["id"] == row["id"]
    assert not (await team.api(3, "/records/candidate"))["items"]
    await vote(team, row, 1)
    await team.api(1, path + "/interview", dict(body, version=4), expect=409)


async def test_admin_delegation_escalation_and_live_rights(team):
    from app.models.office_flow import FlowTask
    from app.services.office_delivery import remind_due
    from test_office_flow_rules import node
    from test_office_joint_review import start, vote

    row = await start(team, [node("review", [team.ids[1]], deputy_id=team.ids[2],
                                  escalation_id=team.ids[4])])
    await team.api(0, "/monitor", expect=403)
    async with team.db() as db:
        await db.execute(update(FlowTask).values(due_at=datetime.now(UTC) - timedelta(hours=1)))
        await db.commit()
        await remind_due(db)
        await remind_due(db)
    alerts = (await team.api(4, "/messages"))["items"]
    assert len([a for a in alerts if a["href"] == "/services?tab=monitor"]) == 1
    task = (await team.api(4, "/monitor?late=true"))["items"][0]
    assert task["can_delegate"]
    path = f"/requests/{row['id']}"
    await team.api(2, path, expect=404)
    body = dict(version=task["version"], task_id=task["id"], reason="负责人休假")
    await team.api(0, path + "/delegate", body, expect=403)
    await team.api(4, path + "/delegate", dict(body, reviewer_id=team.ids[3]), expect=422)
    await team.api(4, path + "/delegate", body)
    await team.api(4, path + "/delegate", body, expect=409)
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await team.api(2, "/inbox"))["total"] == 1
    await team.api(1, path, expect=404)
    assert (await vote(team, row, 2))["status"] == "approved"
    assert (await team.api(4, "/monitor"))["total"] == 0


async def test_purchase_quantity_branch_uses_saved_form(team):
    from test_office_flow_rules import node, publish
    from test_office_p2 import form

    tail = [node("quote", [team.ids[2]], action="quote"), node("order", [team.ids[2]], action="order"),
            node("receive", [team.ids[3]], action="receive")]
    await publish(team, [node(), node("large", [team.ids[2]], min_quantity=10), *tail], "purchase")
    for qty, length in [(9, 4), (10, 5)]:
        row = await team.api(0, "/requests", form("purchase", item="纸", quantity=qty, unit="包"), expect=201)
        route = await team.api(0, f"/requests/{row['id']}/route")
        assert len(route["nodes"]) == length


async def test_deputy_must_be_qualified_and_separate(team):
    from test_office_flow_rules import node, template

    path = "/settings/flows/publish"
    for deputy in [team.ids[1], team.ids[5]]:
        await team.api(4, path, template([node("review", [team.ids[1]], deputy_id=deputy)]), expect=422)
    await team.api(4, path, template([node("review", [team.ids[1]], escalation_id=team.ids[2])]), expect=422)
    # 模板发布时没有具体申请人，在试算和真实选路阶段校验发起人不能代理自审。
    from office_support import FORM
    await team.api(4, path, template([node("review", [team.ids[1]], deputy_id=team.ids[0])]))
    draft = await team.api(0, "/requests", FORM, expect=201)
    await team.api(0, f"/requests/{draft['id']}/route", expect=422)


async def test_configurable_report_and_links_never_grant_access(team):
    from test_office_p2 import test_recruiting_to_onboarding as recruit

    await recruit(team)
    rows = (await team.api(0, "/center"))["items"]
    candidate = next(r for r in rows if r["kind"] == "candidate")
    linked = await team.api(0, f"/center?linked_to={candidate['id']}")
    assert {r["kind"] for r in linked["items"]} == {"vacancy", "onboard"}
    await team.api(3, f"/center?linked_to={candidate['id']}", expect=404)
    args = "?group=stage&kind=onboard&since=2020-01-01"
    report = await team.api(0, "/reports" + args)
    assert report["items"] == [{"key": "completed", "count": 1}]
    assert not (await team.api(3, "/reports" + args))["items"]
    export = await team.api(0, "/reports/export" + args, expect=None)
    assert export.status_code == 200
    assert "已办结,1" in export.text
    assert "项目经历" not in export.text
    await team.api(0, "/reports?group=profile", expect=422)
    await team.api(0, "/reports?since=2030-01-01&until=2029-01-01", expect=422)
