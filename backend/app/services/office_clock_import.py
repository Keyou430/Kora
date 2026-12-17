"""考勤设备批次的只读预演。"""

from datetime import datetime, timezone, timedelta
from sqlalchemy import select, tuple_
from app.models.office_business import OfficeAttendance
from app.services.office_flow import eligible

from app.models.entities import OrganizationMembership
from app.models.office_offline import OfficeClockEvent

BUSINESS_TZ = timezone(timedelta(hours=8))


async def preview_clock_batch(db, org_id: int, records: list[dict]) -> dict:
    member_ids = {
        r.get("membership_id") for r in records if isinstance(r.get("membership_id"), int)
    }
    members = set(
        await db.scalars(eligible(org_id).where(OrganizationMembership.id.in_(member_ids)))
    )
    event_keys = {
        (r.get("device_id"), r.get("source_event_id"))
        for r in records
        if r.get("device_id") and r.get("source_event_id")
    }
    event = OfficeClockEvent
    old = set(
        (
            await db.execute(
                select(event.device_id, event.source_event_id).where(
                    event.organization_id == org_id,
                    tuple_(event.device_id, event.source_event_id).in_(event_keys),
                )
            )
        ).all()
    )
    # 设备输入不可信，以系统内已终审的补签作为冲突依据。
    a = OfficeAttendance
    corrections = set(
        (
            await db.execute(
                select(a.membership_id, a.work_date, a.action).where(
                    a.organization_id == org_id,
                    a.membership_id.in_(members),
                    a.source == "supplement",
                )
            )
        ).all()
    )
    seen = set()
    matched, duplicates, conflicts, unknown = [], [], [], []
    for r in records:
        key = (r.get("device_id"), r.get("source_event_id"))
        if not r.get("device_id") or not r.get("source_event_id") or key in old or key in seen:
            duplicates.append(r)
            continue
        seen.add(key)
        if r.get("membership_id") not in members:
            unknown.append(r)
            continue
        try:
            source_time = datetime.fromisoformat(r["occurred_at"].replace("Z", "+00:00"))
            if source_time.tzinfo is None:
                raise ValueError("缺少时区")
        except (KeyError, TypeError, ValueError, AttributeError):
            conflicts.append({**r, "reason": "invalid_source_time"})
            continue
        normalized = {
            **r,
            "source_time": source_time.isoformat(),
            "business_time": source_time.astimezone(BUSINESS_TZ).isoformat(),
        }
        date = normalized["business_time"][:10]
        if r.get("conflicts_with_approved_correction") or any(
            (r["membership_id"], date, action) in corrections
            for action in ([r["action"]] if r.get("action") else ["in", "out"])
        ):
            conflicts.append({**normalized, "reason": "approved_correction_conflict"})
        else:
            matched.append(normalized)
    return {
        "matched": matched,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "unknown_employees": unknown,
    }
