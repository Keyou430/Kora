import pytest
from office_support import FORM
from test_office_flow_rules import publish, node


async def start(team, nodes, form=FORM):
    await publish(team, nodes, form["kind"])
    draft = await team.api(0, "/requests", form, expect=201)
    path = f"/requests/{draft['id']}"
    route = await team.api(0, path + "/route")
    return await team.api(0, path + "/submit", {"version": 1, "route_token": route["route_token"]})


async def vote(team, r, i, action="approve", **kw):
    path = f"/requests/{r['id']}"
    detail = await team.api(i, path)
    data = dict(
        action=action,
        version=detail["version"],
        step_id=detail["current_step_id"],
        node_task_id=detail["node_task_id"],
        comment="核验",
    )
    return await team.api(i, path + "/decisions", data, **kw)


@pytest.mark.parametrize(
    "actions,final", [("raa", "approved"), ("rr", "rejected"), ("aa", "approved")]
)
async def test_two_of_three(team, actions, final):
    r = await start(team, [node("联合", team.ids[1:4], mode="quorum", quorum=2) | {"key": "joint"}])
    for i in (1, 2, 3):
        assert (await team.api(i, "/inbox"))["total"] == 1
    path = f"/requests/{r['id']}"
    await team.api(
        1,
        path + "/decisions",
        dict(action="approve", version=2, step_id=r["current_step_id"]),
        expect=409,
    )
    for i, a in enumerate(actions, 1):
        result = await vote(team, r, i, "reject" if a == "r" else "approve")
    assert result["status"] == final
    assert all(t["state"] != "pending" for t in result["workflow"]["tasks"])
    assert (await team.api(3, "/inbox"))["total"] == 0
    assert (await team.api(0, "/messages"))["unread"] == 1
    if len(actions) < 3:
        await team.api(3, path, expect=404)


async def test_serial_vote_and_template_snapshot(team):
    r = await start(team, [node("dept", team.ids[1:3], mode="sequence")])
    assert (await team.api(2, "/inbox"))["total"] == 0
    await publish(team, [node()], expected_revision=1)
    one = await vote(team, r, 1)
    assert one["status"] == "processing"
    assert (await vote(team, r, 2))["status"] == "approved"
    assert (await team.api(2, "/requests?scope=handled"))["total"] == 1


async def test_joint_vote_same_key_replay_and_budget(team):
    await team.api(4, "/business/budgets", dict(category="测试", budget_cents=500))
    r = await start(
        team,
        [node("finance", team.ids[1:3])],
        dict(kind="expense", reason="报销", fields=dict(category="测试", amount_cents=100)),
    )
    await vote(team, r, 2)
    detail = await team.api(1, f"/requests/{r['id']}")
    data = dict(
        action="approve",
        version=detail["version"],
        step_id=detail["current_step_id"],
        node_task_id=detail["node_task_id"],
    )
    for _ in range(2):
        result = await team.api(1, f"/requests/{r['id']}/decisions", data, key="same")
        assert result["status"] == "approved"
    ledger = (await team.api(4, "/business/ledger"))["items"][0]
    assert ledger["spent_cents"] == 100 and ledger["reserved_cents"] == 0


async def test_backlog_rechecks_each_distinct_route_and_revokes_all_old_tasks(team):
    from sqlalchemy import event, select, update
    from app.models import OrganizationPlacement
    from app.models.office_flow import FlowRun, FlowTask
    from app.services.flow_actions import disqualified

    # 同一模板的条件路径会让不同节点占据同一位置，避免按位置误合并。
    await team.api(4, "/business/budgets", dict(category="测试", budget_cents=5000))
    await publish(
        team,
        [
            node("fixed", [team.ids[1]], min_cents=200),
            node("manager"),
        ],
        "expense",
    )
    for amount in (100, 100, 200):
        form = dict(
            kind="expense", reason="报销", fields=dict(category="测试", amount_cents=amount)
        )
        draft = await team.api(0, "/requests", form, expect=201)
        path = f"/requests/{draft['id']}"
        route = await team.api(0, path + "/route")
        await team.api(0, path + "/submit", dict(version=1, route_token=route["route_token"]))
    assert (await team.api(1, "/inbox"))["total"] == 3

    async with team.db() as db:
        expected = list(await db.scalars(select(FlowTask.id).order_by(FlowTask.id).limit(2)))
        await db.execute(
            update(OrganizationPlacement)
            .where(OrganizationPlacement.membership_id == team.ids[0])
            .values(manager_membership_id=team.ids[3])
        )
        await db.commit()
        loaded = []

        def record_load(session, obj):
            if isinstance(obj, FlowRun):
                loaded.append(obj.id)

        event.listen(db.sync_session, "loaded_as_persistent", record_load)
        assert sorted(await disqualified(db, team.org, team.ids[1])) == expected
        assert not loaded  # 批量校验只读快照和身份字段，不加载完整流程实例。
    inbox = await team.api(1, "/inbox")
    assert inbox["total"] == 1
    assert inbox["items"][0]["title"] == "fixed"


async def test_invalid_manager_reassign_in_template(team):
    from app.models import OrganizationPlacement as P
    from sqlalchemy import update

    r = await start(team, [node()])
    async with team.db() as db:
        await db.execute(
            update(P)
            .where(P.membership_id == team.ids[0])
            .values(manager_membership_id=team.ids[3])
        )
        await db.commit()
    await team.api(1, f"/requests/{r['id']}", expect=404)
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await team.api(1, "/search?q=employee"))["items"] == []
    blocked = (await team.api(4, "/requests?scope=exceptions"))["items"][0]
    assert [p["id"] for p in blocked["candidates"]] == [team.ids[3]]
    url = f"/requests/{r['id']}"
    await team.api(
        4,
        url + "/reassign",
        dict(
            version=r["version"],
            step_id=r["current_step_id"],
            node_task_id=blocked["node_task_id"],
            reviewer_id=team.ids[3],
            reason="调岗",
        ),
    )
    await team.api(1, url, expect=404)
    assert (await team.api(1, "/inbox"))["total"] == 0
    assert (await vote(team, r, 3))["status"] == "approved"


async def test_postgres_concurrent_any_office_vote(client):
    import asyncio
    import os
    from uuid import uuid4
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.database import Base, get_db
    from app.main import app
    from office_support import build_team

    url = os.getenv("OFFICE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("需要独立 PostgreSQL")
    schema = "joint_" + uuid4().hex
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema + ",public"}}
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text("CREATE SCHEMA " + schema))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        t = await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
        data = dict(kind="general", nodes=[node()], expected_revision=0)
        published = await asyncio.gather(
            *(t.api(4, "/settings/flows/publish", data, expect=None) for _ in range(2))
        )
        assert sorted(response.status_code for response in published) == [200, 409]
        r = await start(t, [node("joint", t.ids[1:3], mode="any")])
        from app.services.office_delivery import remind_due

        async with t.db() as db:
            await db.execute(text("UPDATE flow_tasks SET due_at=now()-interval '1 day'"))
            await db.commit()
            assert await remind_due(db) == 2
            assert await remind_due(db) == 0
        path = f"/requests/{r['id']}"
        calls = []
        for i in (1, 2):
            d = await t.api(i, path)
            calls.append(
                t.api(
                    i,
                    path + "/decisions",
                    dict(
                        version=d["version"],
                        step_id=d["current_step_id"],
                        action="approve",
                        node_task_id=d["node_task_id"],
                    ),
                    expect=None,
                )
            )
        codes = sorted(res.status_code for res in await asyncio.gather(*calls))
        assert codes[0] == 200 and codes[1] in (404, 409)
        assert (await t.api(0, "/messages"))["unread"] == 1

        from test_office_flow_handover import own

        repair = await start(
            t,
            [
                node(),
                node("fix", t.ids[2:4], action="repair", mode="any"),
                dict(**own("accept"), return_to="fix"),
                own("rate"),
            ],
            dict(kind="repair", fields={"description": "并发抢单"}, reason="并发"),
        )
        await vote(t, repair, 1)
        endpoint = f"/requests/{repair['id']}"
        claims = []
        for actor in (2, 3):
            detail = await t.api(actor, endpoint)
            claims.append(
                t.api(
                    actor,
                    endpoint + "/actions",
                    dict(
                        action="claim",
                        node_task_id=detail["node_task_id"],
                        version=detail["version"],
                    ),
                    expect=None,
                )
            )
        results = await asyncio.gather(*claims)
        assert sorted(r.status_code for r in results) == [200, 409]
        tasks = await asyncio.gather(*(t.api(i, "/inbox") for i in (2, 3)))
        assert sum(p["total"] for p in tasks) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA IF EXISTS " + schema + " CASCADE"))
        await engine.dispose()
