"""用固定的组织、模板及投票组合核对多人流程，独立于性能计时。"""

import asyncio
import os
from urllib.parse import quote
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app
from app.models import (
    OfficeMessage,
    OrganizationMembership,
    OrganizationPlacement,
    OrganizationPosition,
    OrganizationUnit,
    User,
)
from app.models.office_flow import FlowRun, FlowTask
from app.routers.auth import issue_token_pair
from office_support import FORM, build_team
from test_office_flow_rules import node, publish
from test_office_joint_review import vote
from test_personnel_supervision import approved, draft


@pytest_asyncio.fixture
async def scale_team(client):
    url = os.environ.get("OFFICE_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("规模回归需要独立 PostgreSQL 测试库")
    schema = "office_scale_" + uuid4().hex
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema + ",public"}}
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public"))
            await conn.execute(text("CREATE SCHEMA " + schema))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
        yield await build_team(async_sessionmaker(engine, expire_on_commit=False), client)
    finally:
        app.dependency_overrides.pop(get_db, None)
        async with engine.begin() as conn:
            await conn.execute(text("DROP SCHEMA IF EXISTS " + schema + " CASCADE"))
        await engine.dispose()


async def add_departments(team, count):
    units = []
    async with team.db() as db:
        employee = await db.get(User, team.users[0])
        for i in range(count):
            code = f"dept{i}"
            unit = OrganizationUnit(organization_id=team.org, code=code, name=f"分部{i}")
            user = User(
                username=code,
                email=f"{code}@example.com",
                role_id=employee.role_id,
                password_hash=employee.password_hash,
                default_organization_id=team.org,
            )
            db.add_all([unit, user])
            await db.flush()
            member = OrganizationMembership(
                organization_id=team.org,
                user_id=user.id,
                role_id=user.role_id,
                member_type="internal",
            )
            position = OrganizationPosition(organization_id=team.org, unit_id=unit.id, title="经办")
            db.add_all([member, position])
            await db.flush()
            db.add(
                OrganizationPlacement(
                    organization_id=team.org,
                    membership_id=member.id,
                    unit_id=unit.id,
                    position_id=position.id,
                    manager_membership_id=team.ids[1],
                )
            )
            token = await issue_token_pair(db, user.id, team.org)
            actor = len(team.headers)
            team.headers.append({"Authorization": "Bearer " + token.access_token})
            units.append((unit.id, actor))
    return units


async def inbox_ids(team, actor):
    ids = set()
    cursor = ""
    while True:
        page = await team.api(actor, "/inbox?source=approval&limit=5" + cursor)
        for item in page["items"]:
            request_id = int(item["href"].split("requestId=")[1])
            assert request_id not in ids
            ids.add(request_id)
        if not page["next_cursor"]:
            assert page["total"] == len(ids)
            return ids
        cursor = "&cursor=" + quote(page["next_cursor"], safe="")


async def test_postgres_duplicate_draft_returns_original_and_checks_payload(scale_team):
    team = scale_team

    async def create():
        return await team.api(0, "/requests", FORM, key="same-draft", expect=201)

    first, replay = await asyncio.gather(create(), create())
    assert first == replay
    await team.api(0, "/requests", dict(FORM, reason="变更"), key="same-draft", expect=409)
    assert len((await team.api(0, "/requests"))["items"]) == 1


async def test_multi_department_templates_and_joint_decisions(scale_team):
    team = scale_team
    departments = await add_departments(team, 12)
    forms = [FORM, dict(kind="general", reason="会务", fields={"category": "会议"})]
    votes = {"all": (1, 2, 3), "any": (2,), "quorum": (3, 1), "sequence": (1, 2, 3)}
    modes = tuple(votes)
    cases = []
    for index, (unit, actor) in enumerate(departments):
        for offset, form in enumerate(forms):
            mode = modes[(index + offset) % len(modes)]
            name = f"review-{index}-{form['kind']}"
            group = node(name, team.ids[1:4], mode=mode)
            if mode == "quorum":
                group["quorum"] = 2
            await publish(team, [node(), group], kind=form["kind"], unit_id=unit)
            cases.append((actor, form, name, mode))

    async def submit(case):
        actor, form, name, mode = case
        draft = await team.api(actor, "/requests", form, expect=201)
        path = f"/requests/{draft['id']}"
        preview = await team.api(actor, path + "/route")
        assert preview["nodes"][-1]["name"] == name
        row = await team.api(
            actor, path + "/submit", dict(version=1, route_token=preview["route_token"])
        )
        assert row["workflow"]["nodes"][-1]["mode"] == mode
        return row

    rows = await asyncio.gather(*(submit(case) for case in cases))
    ids = {row["id"] for row in rows}
    assert len(ids) == 24 and await inbox_ids(team, 1) == ids
    assert not await inbox_ids(team, 2)
    await team.api(departments[-1][1], f"/requests/{rows[0]['id']}", expect=404)
    # 同一个用户切换到另一公司后不得看到原公司的流程。
    async with team.db() as db:
        reviewer = await db.get(OrganizationMembership, team.ids[1])
        db.add(
            OrganizationMembership(
                organization_id=team.other, user_id=reviewer.user_id, role_id=reviewer.role_id
            )
        )
        other = await issue_token_pair(db, reviewer.user_id, team.other)
    team.headers.append({"Authorization": "Bearer " + other.access_token})
    assert not await inbox_ids(team, len(team.headers) - 1)
    await team.api(len(team.headers) - 1, f"/requests/{rows[0]['id']}", expect=404)

    # 替换首个部门模板；已提交的单据只能按原来的多人规则办结。
    await publish(
        team, [node("new", [team.ids[2]])], unit_id=departments[0][0], expected_revision=1
    )
    await asyncio.gather(*(vote(team, row, 1) for row in rows))
    expected_parallel = {
        row["id"] for row, case in zip(rows, cases, strict=True) if case[-1] != "sequence"
    }
    assert await inbox_ids(team, 2) == expected_parallel
    assert await inbox_ids(team, 3) == expected_parallel

    async def finish(row, case):
        for actor in votes[case[-1]]:
            result = await vote(team, row, actor)
        assert result["status"] == "approved"
        assert result["workflow"]["revision"] == 1
        assert sum(t["state"] == "approved" for t in result["workflow"]["tasks"]) == 1 + len(
            votes[case[-1]]
        )

    await asyncio.gather(*(finish(row, case) for row, case in zip(rows, cases, strict=True)))
    for actor in (1, 2, 3):
        assert not await inbox_ids(team, actor)
    async with team.db() as db:
        assert (
            await db.scalar(
                select(func.count()).select_from(FlowRun).where(FlowRun.status == "completed")
            )
            == 24
        )
        assert await db.scalar(select(func.count()).select_from(FlowTask)) == 96
        assert (
            await db.scalar(
                select(func.count())
                .select_from(FlowTask)
                .where(FlowTask.state.in_(("pending", "claimed")))
            )
            == 0
        )


async def test_concurrent_urges_create_one_message(scale_team):
    team = scale_team
    path = await approved(team, "supervision", title="核实进展", deadline="2099-05-01")
    results = await asyncio.gather(*(
        team.api(0, path + "/urge", {"version": 3}) for _ in range(4)
    ))
    assert sorted(row["notified"] for row in results) == [0, 0, 0, 1]
    async with team.db() as db:
        assert await db.scalar(select(func.count(OfficeMessage.id)).where(
            OfficeMessage.organization_id == team.org, OfficeMessage.event_key.like("due/%/manual/%"),
        )) == 1


async def test_concurrent_personnel_submissions_create_one_active_run(scale_team):
    team = scale_team
    await publish(team, [node(), node("register", [team.ids[4]], action="register")], "offboard")
    paths = [await draft(team, "offboard", handover="交接清单") for _ in range(2)]
    route = await team.api(0, paths[0] + "/route")
    body = {"version": 1, "route_token": route["route_token"]}
    results = await asyncio.gather(*(
        team.api(0, path + "/submit", body, expect=None) for path in paths
    ))
    assert sorted(row.status_code for row in results) == [200, 409]
    page = await team.api(4, "/register?group=personnel&stage=active")
    assert page["total"] == 1


async def test_concurrent_agent_confirmation_submits_once(scale_team):
    team = scale_team
    preview = await team.api(0, "/assistant/preview", {"text": "申请通用事项 办公设备 调拨"})
    body = dict(preview_id=preview["preview_id"], confirmed=True)
    rows = await asyncio.gather(*(team.api(0, "/assistant/confirm", body) for _ in range(3)))
    assert len({r["id"] for r in rows}) == 1
    assert (await team.api(0, "/metrics"))["active"] == 1
    assert (await team.api(0, "/center"))["total"] == 1


async def test_concurrent_offers_preserve_capacity(scale_team):
    from test_office_joint_review import start

    team = scale_team
    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], dict(kind="vacancy", reason="补员",
                                               fields={"position_id": pos, "slots": 1}))
    await vote(team, vacancy, 1)
    await publish(team, [node("interview", [team.ids[1]]), node("offer", [team.ids[2]])], "candidate")
    pending = []
    for actor in (0, 3):
        row = await team.api(actor, "/requests", dict(kind="candidate", reason="内部应聘",
                             fields={"vacancy_id": vacancy["id"], "profile": "研发"}), expect=201)
        path = f"/requests/{row['id']}"
        token = (await team.api(actor, path + "/route"))["route_token"]
        await team.api(actor, path + "/submit", dict(version=1, route_token=token))
        await vote(team, row, 1)
        pending.append(row)
    responses = await asyncio.gather(*(vote(team, row, 2, expect=None) for row in pending))
    assert sorted(res.status_code for res in responses) == [200, 409]
    assert not (await team.api(0, "/vacancies"))["items"]


async def test_concurrent_onboarding_uses_offer_once(scale_team):
    from test_office_joint_review import start

    team = scale_team
    pos = (await team.api(0, "/personnel/positions"))["items"][0]["id"]
    vacancy = await start(team, [node()], dict(kind="vacancy", reason="增员",
                                               fields={"position_id": pos, "slots": 2}))
    await vote(team, vacancy, 1)
    offer = await start(team, [node("interview"), node("offer", [team.ids[2]])],
                        dict(kind="candidate", reason="内部应聘",
                             fields={"vacancy_id": vacancy["id"], "profile": "研发"}))
    await vote(team, offer, 1)
    await vote(team, offer, 2)
    path = f"/requests/{offer['id']}"
    assert "onboard" in (await team.api(0, path))["allowed_actions"]
    await publish(team, [node(), node("register", [team.ids[4]], action="register")], "onboard")
    drafts = [await draft(team, "onboard", position_id=pos, candidate_id=offer["id"]) for _ in range(2)]
    token = (await team.api(0, drafts[0] + "/route"))["route_token"]
    attempts = await asyncio.gather(*(
        team.api(0, url + "/submit", dict(version=1, route_token=token), expect=None) for url in drafts
    ))
    assert sorted(res.status_code for res in attempts) == [200, 409]
    assert (await team.api(0, "/center?kind=onboard&stage=processing"))["total"] == 1
    assert "onboard" not in (await team.api(0, path))["allowed_actions"]


async def test_stock_race_cannot_overdraw(scale_team):
    from test_office_p2 import test_purchase_stock_only_after_receipt as buy

    team = scale_team
    await buy(team)
    batch = (await team.api(4, "/stock"))["items"][0]
    body = dict(request_id=batch["request_id"], action="issue", quantity=6, reason="领用")
    attempts = await asyncio.gather(*(team.api(4, "/stock", body, expect=None) for _ in range(2)))
    assert sorted(res.status_code for res in attempts) == [200, 409]
    assert (await team.api(4, "/stock"))["items"][0]["available"] == 2


async def test_training_last_seat_and_rejection_release(scale_team):
    from app.services.office_learning import today
    from test_office_p2 import form, self_node

    team = scale_team
    title = "协同实训"
    day = today()
    course = await team.api(4, "/courses", {"title": title, "description": "培训名额核验"})
    plan = await team.api(4, "/training-plans", {
        "course_id": course["id"], "date": day, "capacity": 1, "instructor": "培训中心",
    })
    await publish(team, [node("review", [team.ids[1]]), self_node("checkin"),
                         node("assess", [team.ids[2]], action="assess")], "training")
    payload = form("training", title=title, date=day, plan_id=plan["id"])
    submissions = []
    for actor in (0, 3):
        row = await team.api(actor, "/requests", payload, expect=201)
        path = f"/requests/{row['id']}"
        route = await team.api(actor, path + "/route")
        submissions.append((actor, path + "/submit", {"version": 1, "route_token": route["route_token"]}))

    attempts = await asyncio.gather(*(team.api(*args, expect=None) for args in submissions))
    assert sorted(r.status_code for r in attempts) == [200, 409]
    assert (await team.api(0, "/courses"))["plans"][0]["available"] == 0
    winner = next(i for i, r in enumerate(attempts) if r.status_code == 200)
    await vote(team, attempts[winner].json(), 1, "reject")
    assert (await team.api(0, "/courses"))["plans"][0]["available"] == 1
    assert (await team.api(*submissions[1 - winner]))["status"] == "processing"
    assert (await team.api(0, "/courses"))["plans"][0]["available"] == 0
