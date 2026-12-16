"""费用报销明细、权限边界与预算结转核对。"""

from sqlalchemy import update

from app.models.office_business import OfficeBudget

from test_office_lifecycle import decide


async def make_expense(team, member, amount, key):
    row = await team.api(member, "/requests", {
        "kind": "expense", "reason": "差旅报销", "fields": {
            "category": "交通", "amount_cents": amount, "purpose": "客户拜访"
        }
    }, key=key, expect=201)
    return row


async def test_expense_ledger_scope_pagination_and_budget_settlement(team):
    await team.api(4, "/business/budgets", {"category": "交通", "budget_cents": 10000})
    draft = await make_expense(team, 0, 1201, "draft")
    own = await team.api(0, "/business/finance-ledger")
    assert own["items"][0]["can_view"] is True
    assert own["total"] == 1
    assert own["items"][0]["status"] == "draft"
    assert own["summary"]["reserved_cents"] == 0
    assert own["summary"]["budget_cents"] is None
    assert (await team.api(1, "/business/finance-ledger"))["total"] == 0
    before = await team.api(4, "/business/finance-ledger")
    assert before["total"] == 0
    assert before["summary"]["reconciled"] is True

    submitted = await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})
    admin = await team.api(4, "/business/finance-ledger?offset=0&limit=1")
    assert admin["summary"]["reserved_cents"] == 1201
    assert admin["summary"]["reconciled"] is True
    assert admin["items"][0]["can_view"] is False
    assert admin["items"][0]["approval_steps"]
    await decide(team, submitted)
    settled = await team.api(4, "/business/finance-ledger")
    assert settled["summary"]["reserved_cents"] == 0
    assert settled["summary"]["spent_cents"] == 1201
    assert settled["summary"]["reconciled"] is True


async def test_rejected_expense_releases_reservation_and_invalid_paging(team):
    await team.api(4, "/business/budgets", {"category": "交通", "budget_cents": 10000})
    draft = await make_expense(team, 0, 509, "reject")
    row = await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})
    rejected = await decide(team, row, "reject")
    ledger = await team.api(4, "/business/finance-ledger")
    assert rejected["status"] == "rejected"
    assert ledger["summary"]["reserved_cents"] == ledger["summary"]["spent_cents"] == 0
    assert ledger["summary"]["reconciled"] is True
    await team.api(4, "/business/finance-ledger?offset=-1", expect=422)
    await team.api(4, "/business/finance-ledger?limit=101", expect=422)


async def test_category_variances_do_not_cancel_and_employee_cannot_read_budget(team):
    for category in ("交通", "差旅"):
        await team.api(4, "/business/budgets", {"category": category, "budget_cents": 10000})
    draft = await make_expense(team, 0, 507, "mismatch")
    await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})
    async with team.db() as db:
        for category, amount in (("交通", 0), ("差旅", 507)):
            await db.execute(update(OfficeBudget).filter_by(
                organization_id=team.org, category=category).values(reserved_cents=amount))
        await db.commit()
    summary = (await team.api(4, "/business/finance-ledger"))["summary"]
    assert summary["reconciled"] is False
    assert summary["reserved_variance_cents"] == 1014
    employee = (await team.api(0, "/business/finance-ledger"))["summary"]
    assert employee["reserved_cents"] == 507
    assert employee["reconciled"] is None
    assert all(set(item) == {"category"} for item in (await team.api(0, "/business/ledger"))["items"])


async def test_joint_review_ledger_shows_each_actual_decision(team):
    from test_office_flow_rules import node
    from test_office_joint_review import start, vote

    await team.api(4, "/business/budgets", {"category": "差旅", "budget_cents": 10000})
    row = await start(team, [node("joint", team.ids[1:3])], {
        "kind": "expense", "reason": "出差", "fields": {"category": "差旅", "amount_cents": 760},
    })
    await vote(team, row, 1)
    await vote(team, row, 2)
    ledger = await team.api(4, "/business/finance-ledger")
    trace = ledger["items"][0]["approval_steps"]
    assert {s["reviewer_name"] for s in trace} == {"manager", "director"}
    assert all(s["status"] == "approved" for s in trace)
    assert ledger["summary"]["spent_cents"] == 760
