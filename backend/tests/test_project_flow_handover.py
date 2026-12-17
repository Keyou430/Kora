from uuid import uuid4
from test_office_flow_rules import node, publish


async def test_project_manager_reassignment_persists_and_revokes_old_access(team, client):
    from app.models import OrganizationPlacement

    await publish(
        team,
        [
            node("start", action="handover"),
            node("receive", team.ids[2:3], action="confirm"),
            node("last", team.ids[3:4], action="accept"),
        ],
        kind="project",
    )
    headers = team.headers[0]
    r = await client.post("/api/projects", headers=headers, json={"name": "交接"})
    p = r.json()["id"]
    r = await client.post(
        f"/api/projects/{p}/tasks",
        headers=headers,
        json={"title": "修复调岗失效", "task_scope": "week"},
    )
    assert r.status_code == 201, r.text
    async with team.db() as db:
        placement = await db.get(OrganizationPlacement, team.ids[0])
        placement.manager_membership_id = team.ids[3]
        await db.commit()
    assert (await team.api(1, "/inbox"))["total"] == 0
    blocked = (await team.api(4, "/requests?scope=exceptions"))["items"][0]
    assert blocked["kind"] == "project" and blocked["candidates"][0]["id"] == team.ids[3]
    body = dict(
        version=blocked["version"],
        step_id=0,
        node_task_id=blocked["node_task_id"],
        reviewer_id=team.ids[3],
        reason="主管调整",
    )
    path = f"/flows/{blocked['run_id']}/reassign"
    await team.api(0, path, body, expect=403)
    await team.api(4, path, body)
    assert (await team.api(3, "/inbox"))["counts"]["project"] == 1
    notice = (await team.api(3, "/messages"))["items"][0]
    assert notice["href"] == f"/projects?task={r.json()['id']}"
    assert (await team.api(1, "/messages"))["items"][0]["actionable"] is False
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await client.get("/api/projects/handovers", headers=team.headers[1])).json()[
        "items"
    ] == []
    assert (
        await client.get(f"/api/work-items/{r.json()['id']}", headers=team.headers[1])
    ).status_code == 404


async def test_fixed_project_handover_isolated_and_counted_once(team, client):
    a, b, c = team.ids[:3]
    await publish(
        team,
        [
            node("start", [a], action="handover"),
            node("second", [b], action="confirm"),
            node("last", [c], action="accept"),
        ],
        kind="project",
    )

    async def api(index, path, body=None, method=None, expected=200, key=None):
        r = await client.request(
            method or ("GET" if body is None else "POST"),
            "/api/" + path,
            json=body,
            headers={**team.headers[index], "Idempotency-Key": key or uuid4().hex},
        )
        assert r.status_code == expected, r.text
        return r.json()

    p = (await api(4, "projects", {"name": "A"}, expected=201))["id"]
    q = (await api(4, "projects", {"name": "B"}, expected=201))["id"]
    form = dict(title="交付记录", task_scope="week")
    await api(4, f"projects/{p}/tasks", dict(**form, assignee_membership_id=c), expected=422)
    item = await api(4, f"projects/{p}/tasks", form, expected=201)
    wid = item["id"]
    assert item["assigneeMembershipId"] == a
    base = f"work-items/{wid}"
    await api(0, base + "/status", dict(status="completed"), "PATCH", 409)
    await api(4, base, method="DELETE", expected=409)
    await api(
        4, f"projects/{q}/resources", dict(resource_type="work_item", ref_id=str(wid)), expected=409
    )
    await api(4, f"projects/{p}", method="DELETE", expected=409)
    assert (await api(3, "projects/handovers"))["items"] == []
    assert (await api(0, "projects"))["items"] == []
    for index in range(3):
        progress = await api(4, f"projects/{p}/progress")
        assert progress["completed_tasks"] == 0
        assert (await team.api(index, "/inbox"))["counts"]["project"] == 1
        handovers = await api(index, "projects/handovers")
        flow = handovers["items"][0]["workflow"]
        body = dict(node_task_id=flow["node_task_id"], version=flow["version"], action="complete")
        url = f"projects/{p}/tasks/{wid}/actions"
        await api(index, f"projects/{q}/tasks/{wid}/actions", body, expected=404)
        await api(3, url, body, expected=403)
        key = uuid4().hex
        reply = await api(index, url, body, key=key)
        assert reply == await api(index, url, body, key=key)
    assert (await api(4, f"projects/{p}/progress"))["completed_tasks"] == 1
    assert (await api(4, "projects?include_progress=true"))["items"][0]["progress"][
        "completed_tasks"
    ] == 1
    personal = await api(0, "work-items", form, expected=201)
    await api(0, f"work-items/{personal['id']}/status", dict(status="completed"), "PATCH")
