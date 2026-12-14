"""只读生成已审批报销单的拟记账凭证。"""

from sqlalchemy import select

from app.models.office import OfficeRequest
from app.models.office_business import BusinessDetail, OfficeBudget


async def preview_vouchers(db, org_id: int, request_ids: list[int]) -> dict:
    ids = list(dict.fromkeys(request_ids))
    rows = (
        (
            await db.execute(
                select(OfficeRequest, BusinessDetail)
                .join(
                    BusinessDetail,
                    (BusinessDetail.organization_id == OfficeRequest.organization_id)
                    & (BusinessDetail.request_id == OfficeRequest.id),
                )
                .where(
                    OfficeRequest.organization_id == org_id,
                    OfficeRequest.id.in_(ids),
                    OfficeRequest.kind == "expense",
                )
            )
        ).all()
        if ids
        else []
    )
    by_id = {request.id: (request, detail) for request, detail in rows}
    vouchers, exceptions = [], []
    for request_id in ids:
        pair = by_id.get(request_id)
        if not pair:
            exists = await db.scalar(
                select(OfficeRequest.id).where(
                    OfficeRequest.organization_id == org_id, OfficeRequest.id == request_id
                )
            )
            exceptions.append(
                {
                    "request_id": request_id,
                    "reason": "not_approved_expense" if exists else "not_found",
                }
            )
            continue
        request, detail = pair
        if request.status != "approved":
            exceptions.append({"request_id": request_id, "reason": "not_approved_expense"})
            continue
        fields = detail.fields
        category, amount = fields.get("category"), fields.get("amount_cents")
        if not category or not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            exceptions.append({"request_id": request_id, "reason": "missing_account_or_amount"})
            continue
        vouchers.append(
            {
                "voucher_id": f"office-{org_id}-{request.number}",
                "request_id": request.id,
                "request_number": request.number,
                "subject": category,
                "amount_cents": amount,
            }
        )
    totals = {}
    for voucher in vouchers:
        totals[voucher["subject"]] = totals.get(voucher["subject"], 0) + voucher["amount_cents"]
    category_differences = []
    for subject, amount_cents in sorted(totals.items()):
        budget = await db.scalar(
            select(OfficeBudget).where(
                OfficeBudget.organization_id == org_id, OfficeBudget.category == subject
            )
        )
        category_differences.append(
            {
                "subject": subject,
                "voucher_cents": amount_cents,
                "budget_spent_cents": budget.spent_cents if budget else 0,
                "difference_cents": (budget.spent_cents if budget else 0) - amount_cents,
            }
        )
    return {
        "vouchers": vouchers,
        "exceptions": exceptions,
        "category_differences": category_differences,
        "total_cents": sum(v["amount_cents"] for v in vouchers),
        "difference_cents": sum(item["difference_cents"] for item in category_differences),
    }


def reconcile_voucher_receipts(vouchers: list[dict], receipts: list[dict]) -> dict:
    """离线核对回执，不回写凭证状态、审批单或预算。"""
    known = {voucher["voucher_id"] for voucher in vouchers}
    accepted, exceptions, seen = [], [], {}
    for receipt in receipts:
        receipt_id = receipt.get("receipt_id")
        voucher_id = receipt.get("voucher_id")
        if not receipt_id or not voucher_id or voucher_id not in known:
            exceptions.append({"receipt_id": receipt_id, "reason": "unknown_or_incomplete_receipt"})
            continue
        previous = seen.get(receipt_id)
        if previous is not None:
            if previous == receipt:
                continue
            exceptions.append({"receipt_id": receipt_id, "reason": "conflicting_duplicate_receipt"})
            continue
        seen[receipt_id] = receipt
        if receipt.get("status") == "rejected":
            exceptions.append(
                {"receipt_id": receipt_id, "voucher_id": voucher_id, "reason": "ledger_rejected"}
            )
        elif receipt.get("status") == "accepted":
            accepted.append({"receipt_id": receipt_id, "voucher_id": voucher_id})
        else:
            exceptions.append({"receipt_id": receipt_id, "reason": "invalid_receipt_status"})
    return {"accepted_receipts": accepted, "receipt_exceptions": exceptions}
