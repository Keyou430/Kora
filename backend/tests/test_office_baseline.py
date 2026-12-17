from office_support import FORM


async def test_eight_templates_and_resource_baseline(team):
    from office_baseline import snapshot

    asset = await team.api(4, "/business/assets", {"name": "会议设备"})
    await team.api(4, "/business/budgets", {"category": "活动", "budget_cents": 500000})
    cases = {
        "asset": {"asset_id": asset["id"]},
        "repair": {"description": "设备故障"},
        "certificate": {"document": "证明"},
        "general": {"category": "会议"},
        "seal": {"document": "合同", "purpose": "采购"},
        "expense": {"category": "活动", "amount_cents": 36157, "purpose": "交流"},
        "attendance": {"date": "2026-10-15", "clock_time": "08:20", "action": "in"},
    }
    for kind, fields in cases.items():
        row = await team.api(
            0, "/requests", dict(kind=kind, fields=fields, reason="回归"), expect=201
        )
        row = await team.api(0, f"/requests/{row['id']}/submit", {"version": 1})
        await decide(team, row, "approve")
    rejected = await team.submit()
    await decide(team, rejected, "reject")
    retry = await team.api(0, "/requests", dict(**FORM, previous_id=rejected["id"]), expect=201)
    await decide(
        team, await team.api(0, f"/requests/{retry['id']}/submit", {"version": 1}), "approve"
    )
    await team.api(0, "/requests", FORM, expect=201)
    result = await snapshot(team.db)
    assert result["counts"] == {"approved": 8, "rejected": 1, "draft": 1}
    assert result["budget"] == [500000, 0, 36157]
    assert len(result["kinds"]) == 8


async def decide(team, row, action):
    return await team.api(
        1,
        f"/requests/{row['id']}/decisions",
        dict(
            action=action, step_id=row["current_step_id"], version=row["version"], comment="已核对"
        ),
    )
