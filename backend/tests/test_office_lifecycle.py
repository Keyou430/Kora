import pytest


async def submit(team, kind, **fields):
    draft = await team.api(
        0, "/requests", dict(kind=kind, reason="审批测试", fields=fields), expect=201
    )
    return await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})


async def decide(team, row, action="approve"):
    return await team.api(
        1,
        f"/requests/{row['id']}/decisions",
        dict(
            version=row["version"], step_id=row["current_step_id"], action=action, comment="已核对"
        ),
    )


async def test_asset_only_returnable_after_approval(team):
    asset = await team.api(4, "/business/assets", {"name": "设备A"})
    row = await submit(team, "asset", asset_id=asset["id"])
    path = "/business/assets/return"
    args = {"request_id": row["id"]}
    assert not (await team.api(0, "/business/assets"))["items"][0]["can_return"]
    await team.api(0, path, args, expect=404)
    await decide(team, row)
    await team.api(1, path, args, expect=404)
    await team.api(0, path, args)
    second = await submit(team, "asset", asset_id=asset["id"])
    await decide(team, second, "reject")
    assert (await team.api(0, "/business/assets"))["items"][0]["available"]


async def test_no_overspend_or_double_settle(team):
    path = "/business/budgets"
    await team.api(4, path, dict(category="交通", budget_cents=200))
    for action in ("reject", "approve"):
        row = await submit(team, "expense", category="交通", amount_cents=101)
        await team.api(4, path, dict(category="交通", budget_cents=100), expect=409)
        await decide(team, row, action)
        ledger = (await team.api(4, "/business/ledger"))["items"][0]
        assert ledger["reserved_cents"] == 0
        assert ledger["spent_cents"] == (0 if action == "reject" else 101)


async def test_assignee_and_applicant_see_their_own_repair_actions(team):
    req = await submit(team, "repair", description="键盘损坏")
    path = f"/business/repair/{req['id']}"
    tasks = "/business/repair/requests"
    await decide(team, req)
    await team.api(4, path + "/dispatch", dict(assignee_id=team.ids[3]))
    assert not (await team.api(2, tasks))["items"]
    assert (await team.api(3, tasks))["items"][0]["allowed_actions"] == ["complete"]
    await team.api(0, path + "/complete", dict(resolution="误办"), expect=403)
    await team.api(3, path + "/complete", dict(resolution="已修复"))
    assert (await team.api(0, tasks))["items"][0]["allowed_actions"] == ["rating"]
    await team.api(0, path + "/rating", {"rating": 5})
    assert (await team.api(0, tasks))["items"][0]["fields"]["work_status"] == "rated"


@pytest.mark.parametrize(
    "kind,fields",
    [
        ("repair", dict(description="维修", work_status="completed")),
        ("attendance", dict(action="in", date="2026-02-31", clock_time="10:15")),
        ("asset", dict(asset_id=True)),
        ("general", dict(category=[])),
    ],
)
async def test_invalid_business_input(team, kind, fields):
    await team.api(0, "/requests", dict(kind=kind, reason="测试", fields=fields), expect=422)


async def test_draft_cannot_inject_workflow_state(team):
    draft = await team.api(
        0,
        "/requests",
        dict(kind="repair", reason="损坏", fields={"description": "维修"}),
        expect=201,
    )
    await team.api(
        0,
        f"/requests/{draft['id']}",
        {"version": 1, "fields": {"description": "测试", "assignee_id": 5}},
        method="PATCH",
        expect=422,
    )
