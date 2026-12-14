
from app.models import OfficeControlledAttachment
from app.services.office_seal import prepare_seal, validate_seal_receipts


async def test_seal_preview_requires_approved_owned_attachment(team):
    draft = await team.api(
        0,
        "/requests",
        {"kind": "seal", "reason": "合同用印", "fields": {"document": "合同", "purpose": "测试"}},
        expect=201,
    )
    submitted = await team.api(0, f"/requests/{draft['id']}/submit", {"version": 1})
    approved = await team.api(
        1,
        f"/requests/{draft['id']}/decisions",
        {
            "version": submitted["version"],
            "step_id": submitted["current_step_id"],
            "action": "approve",
        },
    )
    assert approved["status"]=="approved"
    digest = "a" * 64
    async with team.db() as db:
        db.add(
            OfficeControlledAttachment(
                organization_id=team.org,
                request_id=draft["id"],
                version=1,
                sha256=digest,
                storage_ref="controlled://synthetic/1",
            )
        )
        db.add(
            OfficeControlledAttachment(
                organization_id=team.org,
                request_id=draft["id"],
                version=2,
                sha256="c" * 64,
                storage_ref="controlled://synthetic/2",
            )
        )
        await db.commit()
        ready = await prepare_seal(db, draft["id"], "c" * 64, team.org)
        duplicate = await prepare_seal(db, draft["id"], "c" * 64, team.org)
        changed = await prepare_seal(db, draft["id"], "b" * 64, team.org)
        stale = await prepare_seal(db, draft["id"], digest, team.org)
        foreign = await prepare_seal(db, draft["id"], "c" * 64, team.other)
    assert ready["status"] == "pending_seal" and ready["signed"] is False
    assert duplicate == ready
    assert changed["reason"] == "attachment_digest_mismatch"
    assert stale["reason"] == "attachment_digest_mismatch"
    assert foreign["status"] == "rejected"

    accepted_receipt = {
        "receipt_id": "receipt-1",
        "organization_id": team.org,
        "request_id": draft["id"],
        "document_digest": "c" * 64,
        "status": "accepted",
    }
    assert not validate_seal_receipts(foreign, [accepted_receipt])["signed"]
    accepted = validate_seal_receipts(ready, [accepted_receipt, accepted_receipt.copy()])
    refused = validate_seal_receipts(
        ready, [{**accepted_receipt, "receipt_id": "receipt-2", "status": "rejected"}]
    )
    altered_duplicate = validate_seal_receipts(
        ready, [accepted_receipt, {**accepted_receipt, "status": "rejected"}]
    )
    foreign_receipt = validate_seal_receipts(
        ready, [{**accepted_receipt, "receipt_id": "receipt-3", "organization_id": team.other}]
    )
    assert accepted["signed"] is True and accepted["receipt_status"] == "accepted"
    assert (
        refused["signed"] is False
        and refused["receipt_exceptions"][0]["reason"] == "institution_rejected"
    )
    assert altered_duplicate["signed"] is False
    assert (
        foreign_receipt["signed"] is False
        and foreign_receipt["receipt_exceptions"][0]["reason"] == "receipt_scope_mismatch"
    )
