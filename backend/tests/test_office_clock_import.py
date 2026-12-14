from sqlalchemy import func, select
from app.models import OfficeClockEvent, OrganizationMembership
from app.services.office_clock_import import preview_clock_batch


async def test_clock_preview_classifies_events_without_writing(team):
    records = [
        {
            "membership_id": team.ids[0],
            "device_id": "door-a",
            "source_event_id": "e1",
            "occurred_at": "2026-12-13T17:30:00Z",
        },
        {
            "membership_id": team.ids[0],
            "device_id": "door-other",
            "source_event_id": "e1",
            "occurred_at": "2026-12-13T17:31:00Z",
        },
        {
            "membership_id": team.ids[0],
            "device_id": "door-a",
            "source_event_id": "e1",
            "occurred_at": "2026-12-13T17:30:00Z",
        },
        {
            "membership_id": 999999,
            "device_id": "door-b",
            "source_event_id": "e2",
            "occurred_at": "2026-12-14T01:00:00+08:00",
        },
        {
            "membership_id": team.ids[0],
            "device_id": "door-c",
            "source_event_id": "e3",
            "occurred_at": "bad",
        },
    ]
    async with team.db() as db:
        db.add(
            OfficeClockEvent(
                organization_id=team.org,
                membership_id=team.ids[0],
                device_id="door-old",
                source_event_id="old",
                occurred_at="2026-12-13T10:00:00Z",
            )
        )
        await db.commit()
        records.append(
            {
                "membership_id": team.ids[0],
                "device_id": "door-old",
                "source_event_id": "old",
                "occurred_at": "2026-12-13T10:00:00Z",
            }
        )
        result = await preview_clock_batch(db, team.org, records)
        count = await db.scalar(select(func.count()).select_from(OfficeClockEvent))
        from app.models.office_business import OfficeAttendance

        db.add(
            OfficeAttendance(
                organization_id=team.org,
                membership_id=team.ids[0],
                work_date="2026-12-14",
                action="in",
                clock_time="11:00",
                source="supplement",
            )
        )
        await db.commit()
        correction = await preview_clock_batch(
            db,
            team.org,
            [
                {
                    "membership_id": team.ids[0],
                    "device_id": "door-a",
                    "source_event_id": "correction-conflict",
                    "occurred_at": "2026-12-14T03:00:00Z",
                    "action": "in",
                }
            ],
        )
        member = await db.get(OrganizationMembership, team.ids[0])
        member.is_active = False
        await db.commit()
        departed = await preview_clock_batch(
            db,
            team.org,
            [
                {
                    "membership_id": team.ids[0],
                    "device_id": "door-a",
                    "source_event_id": "after-leave",
                    "occurred_at": "2026-12-14T02:00:00Z",
                }
            ],
        )
    assert len(result["matched"]) == 2
    assert result["matched"][0]["business_time"].startswith("2026-12-14T01:30:00")
    assert len(result["duplicates"]) == 2
    assert len(result["unknown_employees"]) == 1
    assert result["conflicts"][0]["reason"] == "invalid_source_time"
    assert count == 1
    assert len(departed["unknown_employees"]) == 1
    assert correction["conflicts"][0]["reason"] == "approved_correction_conflict"
