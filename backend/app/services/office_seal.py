"""电子签章离线准备：只产生待签清单，不调用签章机构。"""

from sqlalchemy import select, desc

from app.models.office import OfficeRequest
from app.models.office_offline import OfficeControlledAttachment


async def prepare_seal(db, request_id: int, document_digest: str, org_id: int) -> dict:
    if len(document_digest) != 64 or any(
        c not in "0123456789abcdef" for c in document_digest.lower()
    ):
        return {"status": "rejected", "reason": "invalid_digest"}
    row = await db.scalar(
        select(OfficeRequest).where(
            OfficeRequest.id == request_id,
            OfficeRequest.organization_id == org_id,
            OfficeRequest.kind == "seal",
            OfficeRequest.status == "approved",
        )
    )
    if row is None:
        return {"status": "rejected", "reason": "not_approved_or_not_found"}
    attachment = await db.scalar(
        select(OfficeControlledAttachment)
        .where(
            OfficeControlledAttachment.organization_id == org_id,
            OfficeControlledAttachment.request_id == request_id,
        )
        .order_by(desc(OfficeControlledAttachment.version))
        .limit(1)
    )
    if attachment is None or attachment.sha256 != document_digest.lower():
        return {"status": "rejected", "reason": "attachment_digest_mismatch"}
    return {
        "status": "pending_seal",
        "organization_id": org_id,
        "request_id": request_id,
        "request_number": row.number,
        "attachment_version": attachment.version,
        "document_digest": attachment.sha256,
        "storage_ref": attachment.storage_ref,
        "signed": False,
    }


def validate_seal_receipts(pending: dict, receipts: list[dict]) -> dict:
    """模拟机构回执核验；同一回执重放幂等，冲突或拒绝均不得显示签署成功。"""
    if pending.get("status") != "pending_seal" or not pending.get("document_digest"):
        return {
            **pending,
            "signed": False,
            "receipt_exceptions": [{"reason": "invalid_pending_document"}],
        }
    valid = []
    by_id = {}
    exceptions = []
    for receipt in receipts:
        receipt_id = receipt.get("receipt_id")
        if not receipt_id:
            exceptions.append({"reason": "missing_receipt_id"})
            continue
        previous = by_id.get(receipt_id)
        if previous is not None:
            if previous == receipt:
                continue
            exceptions.append({"receipt_id": receipt_id, "reason": "conflicting_duplicate_receipt"})
            continue
        by_id[receipt_id] = receipt
        if any(
            receipt.get(k) != pending.get(k)
            for k in ("organization_id", "request_id", "document_digest")
        ):
            exceptions.append({"receipt_id": receipt_id, "reason": "receipt_scope_mismatch"})
        elif receipt.get("status") == "rejected":
            exceptions.append({"receipt_id": receipt_id, "reason": "institution_rejected"})
        elif receipt.get("status") == "accepted":
            valid.append(receipt)
        else:
            exceptions.append({"receipt_id": receipt_id, "reason": "invalid_receipt_status"})
    result = {
        **pending,
        "signed": bool(valid) and not exceptions,
        "receipt_status": "accepted" if valid and not exceptions else "pending_seal",
        "receipt_exceptions": exceptions,
    }
    return result
