from office_support import FORM

ROOT = "/settings/flows"


def node(key="manager", members=None, **kw):
    return dict(
        key=key,
        name=key,
        action=kw.pop("action", "approve"),
        source="members" if members else "manager",
        members=members or [],
        **kw,
    )


def template(nodes, kind="leave", **kw):
    return dict(kind=kind, nodes=nodes, expected_revision=kw.pop("expected_revision", 0), **kw)


async def publish(team, nodes, kind="leave", **kw):
    return await team.api(4, ROOT + "/publish", template(nodes, kind, **kw))


async def test_department_and_company_boundaries(team):
    from app.models import OrganizationPlacement
    from app.services.office_flow import chosen

    async with team.db() as db:
        unit = (await db.get(OrganizationPlacement, team.ids[0])).unit_id
    await publish(team, [node("common", [team.ids[1]])])
    await publish(team, [node("special", [team.ids[2]])], unit_id=unit)
    async with team.db() as db:
        dept = await chosen(db, team.org, "leave", team.ids[0])
        common = await chosen(db, team.org, "leave", team.ids[3])
        assert dept["nodes"][0]["name"] == "special"
        assert common["nodes"][0]["name"] == "common"
        assert await chosen(db, team.other, "leave", team.ids[0]) is None
    await team.api(
        4,
        ROOT + "/disable",
        dict(kind="leave", unit_id=unit, expected_revision=1, reason="核对成员"),
    )
    d = await team.api(0, "/requests", FORM, expect=201)
    await team.api(0, f"/requests/{d['id']}/route", expect=409)
    assert (await team.api(0, f"/requests/{d['id']}"))["status"] == "draft"


async def test_locked_template_publishing(team):
    body = template([node()])
    for actor in (0, 1):
        await team.api(actor, ROOT + "/publish", body, expect=403)
    draft = await team.api(4, ROOT + "/draft", body)
    await team.api(4, ROOT + "/draft", dict(body, reason="旧编辑器"), expect=409)
    await team.api(4, ROOT + "/publish", body, expect=409)
    assert (await team.api(4, ROOT + "?kind=leave"))["draft"]["nodes"][0]["key"] == "manager"
    version = await publish(team, [node()], draft_token=draft["draft_token"])
    assert version["revision"] == 1
    await team.api(4, ROOT + "/publish", body, expect=409)
    req = await team.api(0, "/requests", FORM, expect=201)
    url = f"/requests/{req['id']}"
    await team.api(0, url + "/submit", {"version": 1, "reviewer_id": team.ids[2]}, expect=422)
    preview = await team.api(0, url + "/route")
    assert preview["nodes"][0]["name"] == "manager"
    await publish(team, [node("director", [team.ids[2]])], expected_revision=1)
    await team.api(
        0, url + "/submit", {"version": 1, "route_token": preview["route_token"]}, expect=409
    )
    await team.api(4, ROOT + "/disable", dict(kind="leave", expected_revision=2))
    await team.api(0, url + "/submit", {"version": 1}, expect=409)


async def test_route_bounds_and_no_client_override(team):
    nodes = [node(), node("finance", [team.ids[2]], min_cents=100000)]
    data = template(nodes, "expense")
    for amount, expected in [(99999, 1), (100000, 2), (100001, 2)]:
        result = await team.api(
            4, ROOT + "/preview", dict(**data, applicant_id=team.ids[0], amount_cents=amount)
        )
        assert len(result["nodes"]) == expected
    for invalid in (
        [node("self", [team.ids[0]])],
        [node("unknown", [999999])],
        [node(), node()],
        [node("bound", min_cents=1)],
        [node("bad", [team.ids[1]], mode="quorum", quorum=2)],
    ):
        await team.api(
            4,
            ROOT + "/preview",
            dict(**template(invalid, "expense"), applicant_id=team.ids[0]),
            expect=422,
        )
    assert (await team.api(4, "/insights"))["total"] == 0
