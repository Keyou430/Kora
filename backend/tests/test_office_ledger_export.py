from sqlalchemy import select

from app.models import BusinessDetail, OfficeBudget, OfficeRequest
from app.services.office_ledger_export import preview_vouchers, reconcile_voucher_receipts


async def approved_expense(team, amount=2750):
    draft = await team.api(
        0,
        "/requests",
        {
            "kind": "expense",
            "reason": "合成报销",
            "fields": {"category": "差旅费", "amount_cents": amount, "purpose": "演练"},
        },
        expect=201,
    )
    submitted = await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})
    return await team.api(
        1,
        f"/requests/{draft['id']}/decisions",
        {
            "version": submitted["version"],
            "step_id": submitted["current_step_id"],
            "action": "approve",
        },
    )


async def test_voucher_preview_is_stable_and_does_not_change_budget(team):
    await team.api(4, "/business/budgets", {"category": "差旅费", "budget_cents": 10000})
    request = await approved_expense(team)
    async with team.db() as db:
        budget = await db.scalar(
            select(OfficeBudget).where(OfficeBudget.organization_id == team.org)
        )
        before = (budget.budget_cents, budget.reserved_cents, budget.spent_cents)
        first = await preview_vouchers(db, team.org, [request["id"], request["id"]])
        second = await preview_vouchers(db, team.org, [request["id"]])
        assert first == second
        assert first["total_cents"] == 2750 and first["difference_cents"] == 0
        assert len(first["vouchers"]) == 1
        assert first["vouchers"][0]["subject"] == "差旅费"
        assert first["vouchers"][0]["amount_cents"] == 2750
        assert first["vouchers"][0]["voucher_id"] == second["vouchers"][0]["voucher_id"]
        await db.refresh(budget)
        assert (budget.budget_cents, budget.reserved_cents, budget.spent_cents) == before
        row = await db.get(OfficeRequest, request["id"])
        detail = await db.scalar(select(BusinessDetail).where(BusinessDetail.request_id == row.id))
        assert row.status == "approved" and detail.fields["amount_cents"] == 2750


async def test_voucher_preview_separates_unapproved_and_foreign_requests(team):
    draft = await team.api(
        0,
        "/requests",
        {"kind": "expense", "reason": "草稿", "fields": {"category": "办公", "amount_cents": 500}},
        expect=201,
    )
    async with team.db() as db:
        result = await preview_vouchers(db, team.org, [draft["id"], 987654321])
    assert result["vouchers"] == [] and result["total_cents"] == 0
    assert [item["reason"] for item in result["exceptions"]] == [
        "not_approved_expense",
        "not_found",
    ]


async def test_voucher_preview_reports_missing_subject_and_receipt_anomalies(team):
    await team.api(4, "/business/budgets", {"category": "差旅费", "budget_cents": 10000})
    request = await approved_expense(team)
    async with team.db() as db:
        detail = await db.scalar(
            select(BusinessDetail).where(
                BusinessDetail.organization_id == team.org,
                BusinessDetail.request_id == request["id"],
            )
        )
        detail.fields = {**detail.fields, "category": ""}
        await db.commit()
        missing = await preview_vouchers(db, team.org, [request["id"]])
    assert missing["vouchers"] == []
    assert missing["exceptions"][0]["reason"] == "missing_account_or_amount"
    voucher = {"voucher_id": "v1"}
    receipt = {"receipt_id": "r1", "voucher_id": "v1", "status": "accepted"}
    duplicate = reconcile_voucher_receipts([voucher], [receipt, receipt.copy()])
    rejected = reconcile_voucher_receipts([voucher], [{**receipt, "status": "rejected"}])
    collision = reconcile_voucher_receipts([voucher], [receipt, {**receipt, "status": "rejected"}])
    assert len(duplicate["accepted_receipts"]) == 1 and duplicate["receipt_exceptions"] == []
    assert rejected["receipt_exceptions"][0]["reason"] == "ledger_rejected"
    assert collision["receipt_exceptions"][0]["reason"] == "conflicting_duplicate_receipt"


async def test_voucher_difference_aggregates_multiple_expenses_by_subject(team):
    await team.api(4, "/business/budgets", {"category": "差旅费", "budget_cents": 10000})
    first = await approved_expense(team, 2750)
    second = await approved_expense(team, 1000)
    async with team.db() as db:
        result = await preview_vouchers(db, team.org, [first["id"], second["id"]])
    assert result["total_cents"] == 3750
    assert result["category_differences"] == [
        {
            "subject": "差旅费",
            "voucher_cents": 3750,
            "budget_spent_cents": 3750,
            "difference_cents": 0,
        }
    ]
    assert result["difference_cents"] == 0
