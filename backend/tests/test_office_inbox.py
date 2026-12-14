from datetime import UTC, datetime
from urllib.parse import quote

from app.models import Reminder, WorkItem


async def test_same_id_distinct_sources(team, client):
    row = await team.submit()
    step_id = row["current_step_id"]
    async with team.db() as db:
        db.add(
            WorkItem(
                id=step_id,
                organization_id=team.org,
                title="个人任务",
                assignee_membership_id=team.ids[1],
                created_by_membership_id=team.ids[1],
            )
        )
        db.add(
            Reminder(
                id=step_id,
                organization_id=team.org,
                user_id=team.users[1],
                title="个人提醒",
                due_date=datetime.now(UTC),
            )
        )
        await db.commit()
    result = await team.api(1, "/inbox")
    assert result["counts"] == dict(approval=1, work_item=1, reminder=1)
    assert [i["source_id"] for i in result["items"]] == [step_id] * 3
    assert (await team.api(0, "/inbox"))["total"] == 0
    response = await client.patch(
        f"/api/work-items/{step_id}/status", headers=team.headers[1], json=dict(status="completed")
    )
    assert response.status_code == 200, response.text
    items = (await team.api(1, "/inbox"))["items"]
    assert {i["source_type"] for i in items} == {"approval", "reminder"}
    assert (await team.api(0, f"/requests/{row['id']}"))["status"] == "processing"


async def test_counts_match_pages(team):
    await team.submit()
    async with team.db() as db:
        for i in range(7):
            db.add(
                Reminder(
                    organization_id=team.org,
                    user_id=team.users[1],
                    title=str(i),
                    due_date=datetime.now(UTC),
                )
            )
        await db.commit()
    cursor = ""
    seen = set()
    for _ in range(3):
        result = await team.api(1, "/inbox?limit=3" + cursor)
        assert result["total"] == 8
        seen.update((x["source_type"], x["source_id"]) for x in result["items"])
        cursor = "&cursor=" + quote(result["next_cursor"]) if result["next_cursor"] else ""
    assert not cursor and len(seen) == 8
    first = await team.api(1, "/inbox?limit=1")
    assert first["counts"] == {"approval": 1, "work_item": 0, "reminder": 7}
    # 游标已越过全部记录时，保留分页前的来源计数。
    end = quote('["0001-01-01", "reminder", 1]')
    empty = await team.api(1, "/inbox?cursor=" + end)
    assert empty["total"] == 8 and empty["items"] == [] and empty["next_cursor"] is None
    assert (await team.api(1, "/inbox?source=reminder"))["total"] == 7
    await team.api(1, "/inbox?cursor=bad", expect=422)
    for sid, status in ((4294967294, 200), (4294967295, 422), (0, 422)):
        cursor = quote(f'["0001-01-01","approval",{sid}]', safe="")
        await team.api(1, "/inbox?cursor=" + cursor, expect=status)


async def test_manager_inbox_checks_assignment_in_page_query(team, monkeypatch):
    from sqlalchemy import update
    from app.models import OrganizationPlacement
    from app.services import office_inbox
    from test_office_joint_review import start
    from test_office_flow_rules import node

    row = await start(team, [node()])

    async def no_full_scan(*args):
        raise AssertionError("直属主管节点不应加载全量失效任务编号")

    monkeypatch.setattr(office_inbox, "disqualified", no_full_scan)
    result = await team.api(1, "/inbox?limit=1")
    assert result["total"] == 1
    assert result["items"][0]["href"].endswith(f"requestId={row['id']}")
    async with team.db() as db:
        await db.execute(
            update(OrganizationPlacement)
            .where(
                OrganizationPlacement.organization_id == team.org,
                OrganizationPlacement.membership_id == team.ids[0],
            )
            .values(manager_membership_id=team.ids[3])
        )
        await db.commit()
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await team.api(3, "/inbox"))["total"] == 0


async def test_mixed_manager_and_named_reviewer_after_transfer(team, monkeypatch):
    from sqlalchemy import update
    from app.models import OrganizationPlacement
    from app.services import office_inbox
    from office_support import FORM

    for form, node in (
        (FORM, dict(name="主管", source="manager")),
        (
            dict(kind="general", reason="会务", fields={"category": "会议"}),
            dict(name="指定", source="members", members=[team.ids[1]]),
        ),
    ):
        await team.api(
            4,
            "/settings/flows/publish",
            dict(kind=form["kind"], nodes=[dict(key="review", **node)], expected_revision=0),
        )
        draft = await team.api(0, "/requests", form, expect=201)
        path = f"/requests/{draft['id']}"
        route = await team.api(0, path + "/route")
        await team.api(0, path + "/submit", dict(version=1, route_token=route["route_token"]))

    async def no_full_scan(*args):
        raise AssertionError("常见混合模板应在数据库内完成资格判断")

    monkeypatch.setattr(office_inbox, "disqualified", no_full_scan)
    assert (await team.api(1, "/inbox?limit=1"))["total"] == 2
    async with team.db() as db:
        await db.execute(
            update(OrganizationPlacement)
            .filter_by(organization_id=team.org, membership_id=team.ids[0])
            .values(manager_membership_id=team.ids[3])
        )
        await db.commit()
    page = await team.api(1, "/inbox")
    assert page["total"] == 1 and page["items"][0]["title"] == "指定"
    assert (await team.api(3, "/inbox"))["total"] == 0


async def test_mark_read_does_not_approve(team):
    await team.submit()
    msg = (await team.api(1, "/messages"))["items"][0]
    path = f"/messages/{msg['id']}/read"
    await team.api(0, path, {}, expect=404)
    await team.api(1, path, {})
    await team.api(1, path, {})
    assert (await team.api(1, "/messages"))["unread"] == 0
    assert (await team.api(1, "/inbox"))["total"] == 1
