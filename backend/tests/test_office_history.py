from app.services.office_history import reconcile_history
from scripts.reconcile_office_history import rehearse_history
import json
import sqlite3
import pytest


def test_history_reconciliation_is_stable_and_preserves_exceptions():
    rows = [
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A1",
            "source_membership_id": 10,
            "type": "expense",
            "status": "approved",
            "approval_time": None,
            "amount_cents": 125,
            "attachment_digest": "abc",
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A2",
            "source_membership_id": 10,
            "type": "expense",
            "status": "in_progress",
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A3",
            "source_membership_id": 77,
            "type": "leave",
            "status": "approved",
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A4",
            "source_membership_id": 10,
            "type": "leave",
            "status": "approved",
            "attachment_missing": True,
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A1",
            "source_membership_id": 10,
            "type": "expense",
            "status": "approved",
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A5",
            "source_membership_id": 10,
            "type": "expense",
            "status": "rejected",
            "approval_time": "2026-12-10T12:00:00Z",
        },
        {
            "source_system": "legacy",
            "organization_id": 1,
            "source_number": "A6",
            "source_membership_id": 10,
            "type": "leave",
            "status": "approved",
            "attachment_digest_changed": True,
        },
    ]
    mapping = {(1, 10): 100}
    first = reconcile_history(rows, mapping)
    second = reconcile_history(rows, mapping)
    assert first == second
    assert first["source_count"] == 7
    assert [r["source_number"] for r in first["archive"]] == ["A1", "A5"]
    assert first["archive"][0]["approval_time"] is None
    assert [r["source_number"] for r in first["retain_in_source"]] == ["A2"]
    assert len(first["exceptions"]) == 4
    assert (
        sum(x["archive"] + x["retain_in_source"] + x["exceptions"] for x in first["summary"]) == 7
    )


def test_isolated_history_rehearsal_is_idempotent_and_restorable(tmp_path):
    records = [
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R1",
            "source_membership_id": 4,
            "type": "expense",
            "status": "approved",
            "approval_time": None,
            "amount_cents": 700,
            "attachment_digest": "abc",
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R2",
            "source_membership_id": 4,
            "type": "leave",
            "status": "in_progress",
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R3",
            "source_membership_id": 90,
            "type": "leave",
            "status": "approved",
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R4",
            "source_membership_id": 4,
            "type": "leave",
            "status": "approved",
            "attachment_missing": True,
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R1",
            "source_membership_id": 4,
            "type": "expense",
            "status": "approved",
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R5",
            "source_membership_id": 4,
            "type": "expense",
            "status": "rejected",
            "approval_time": "2026-12-01T00:00:00Z",
        },
        {
            "source_system": "old",
            "organization_id": 1,
            "source_number": "R6",
            "source_membership_id": 4,
            "type": "leave",
            "status": "approved",
            "attachment_digest_changed": True,
        },
    ]
    evidence = rehearse_history(
        records,
        {(1, 4): 40},
        tmp_path / "rehearsal.sqlite",
        tmp_path / "rehearsal-backup.sqlite",
        tmp_path / "rehearsal-restored.sqlite",
    )
    assert evidence["first_run"]["source_count"] == 7
    assert evidence["first_run"]["counts"]["archive"] == 2
    assert evidence["first_run"]["counts"]["retained"] == 1
    assert evidence["first_run"]["counts"]["exceptions"] == 4
    assert evidence["first_run"]["approval_time_null_count"] == 1
    assert evidence["second_run"]["new_rows"] == 0
    assert evidence["second_run"]["notifications_delta"] == 0
    assert evidence["second_run"]["budget_delta_cents"] == 0
    assert evidence["restore_verified"] is True
    with sqlite3.connect(tmp_path / "rehearsal-restored.sqlite") as db:
        row = db.execute("select record_json from archive_records").fetchone()
        with pytest.raises(sqlite3.IntegrityError, match="archive is read only"):
            db.execute("update archive_records set record_json='{}'")
    assert json.loads(row[0])["approval_time"] is None
