import pytest


@pytest.mark.asyncio
async def test_updates_reject_null_and_incomplete_recurrence(client, admin_headers):
    reminder = await client.post("/api/reminders", headers=admin_headers,
        json={"title":"回访", "due_date":"2032-01-01T00:00:00Z"})
    path = "/api/reminders/" + str(reminder.json()["id"])
    for bad in ({"title":None}, {"type":"recurring"}, {"due_date":None}):
        assert (await client.put(path, headers=admin_headers, json=bad)).status_code == 422
    assert (await client.put(path, headers=admin_headers, json={
        "type":"recurring", "recurrence":"weekly", "description":None,
    })).status_code == 200
    work = await client.post("/api/work-items", headers=admin_headers, json={"title":"拜访"})
    path = "/api/work-items/" + str(work.json()["id"])
    assert (await client.patch(path, headers=admin_headers, json={"priority":None})).status_code == 422


@pytest.mark.asyncio
async def test_reminder_page_and_filter(client, admin_headers):
    for title in ["提醒甲", "提醒乙"]:
        await client.post("/api/reminders", headers=admin_headers,
                          json={"title":title, "due_date":"2032-01-01T00:00:00Z"})
    first = (await client.get("/api/reminders?limit=1",headers=admin_headers)).json()
    second = (await client.get("/api/reminders?offset=1&limit=1",headers=admin_headers)).json()
    assert len(first["items"]) == 1 and first["total"] >= 2
    assert first["items"][0]["id"] != second["items"][0]["id"]


async def test_old_training_draft(team, monkeypatch):
    from app.services import office_learning
    from test_office_flow_rules import node, publish
    from test_office_p2 import form, self_node

    day = office_learning.today()
    course = await team.api(4, "/courses", {"title":"过期课程", "description":"测试"})
    plan = await team.api(4, "/training-plans", dict(course_id=course["id"], date=day,
                                                   capacity=1, instructor="讲师"))
    await publish(team, [node(), self_node("checkin"), node("assess", [team.ids[2]], action="assess")], "training")
    body = form("training", title="过期课程", date=day, plan_id=plan["id"])
    row = await team.api(0, "/requests", body, expect=201)
    path = "/requests/" + str(row["id"])
    monkeypatch.setattr(office_learning, "today", lambda: "2099-01-01")
    token = (await team.api(0, path + "/route"))["route_token"]
    await team.api(0, path + "/submit", dict(version=1, route_token=token), expect=409)
    assert (await team.api(0, path))["status"] == "draft"
