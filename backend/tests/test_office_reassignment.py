from unittest.mock import AsyncMock

from sqlalchemy import select

from app.config import get_settings
from app.models import OrganizationMembership, AuditEvent
from office_support import FORM


async def blocked(team, monkeypatch):
    monkeypatch.setattr(get_settings(), "office_approval_levels", {team.org: 2})
    r = await team.submit()
    async with team.db() as db:
        (await db.get(OrganizationMembership, team.ids[2])).is_active = False
        await db.commit()
    return await team.api(
        1,
        f"/requests/{r['id']}/decisions",
        dict(action="approve", step_id=r["current_step_id"], version=2),
    )


async def test_inactive_second_reviewer(team, monkeypatch):
    row = await blocked(team, monkeypatch)
    assert row["status"] == "processing" and row["steps"][0]["status"] == "approved"
    await team.api(3, "/requests?scope=exceptions", expect=403)
    await team.api(4, f"/requests/{row['id']}", expect=404)
    result = await team.api(4, "/requests?scope=exceptions")
    assert len(result["items"]) == 1 and FORM["reason"] not in str(result)
    assert result["items"][0]["reviewer_id"] == team.ids[2]
    assert {p["id"] for p in result["items"][0]["candidates"]} == {team.ids[3], team.ids[4]}


async def test_reassignment_preserves_history(team, monkeypatch):
    r = await blocked(team, monkeypatch)
    path = f"/requests/{r['id']}"
    payload = dict(
        version=r["version"], step_id=r["current_step_id"], reviewer_id=team.ids[3], reason="调岗"
    )
    for actor in (0, 1):
        await team.api(
            4, path + "/reassign", {**payload, "reviewer_id": team.ids[actor]}, expect=409
        )
    result = await team.api(4, path + "/reassign", payload)
    assert FORM["reason"] not in str(result)
    async with team.db() as db:
        (await db.get(OrganizationMembership, team.ids[2])).is_active = True
        audit = await db.scalar(select(AuditEvent).filter_by(action="office.reassign"))
        assert audit.actor_user_id == team.users[4] and audit.details == dict(
            old=team.ids[2], new=team.ids[3], reason="调岗", step_order=2
        )
        await db.commit()
    await team.api(2, path, expect=404)
    history = await team.api(2, "/messages")
    assert history["unread"] == 0 and history["items"][0]["actionable"] is False
    assert "已改派" in history["items"][0]["summary"]
    assert (await team.api(3, "/messages"))["unread"] == 1
    new = await team.api(3, path)
    assert new["steps"][0] == r["steps"][0] and new["steps"][1]["status"] == "active"
    assert not (await team.api(4, "/requests?scope=exceptions"))["items"]


async def test_reassigned_notice_never_reaches_reactivated_old_reviewer(team, monkeypatch):
    from app.services.office_delivery import deliver_due

    monkeypatch.setattr(
        get_settings(),
        "office_channels",
        {team.org: {team.ids[2]: ["email"], team.ids[3]: ["email"]}},
    )
    r = await blocked(team, monkeypatch)
    await team.api(
        4,
        f"/requests/{r['id']}/reassign",
        dict(version=r["version"], step_id=r["current_step_id"], reviewer_id=team.ids[3], reason="调岗"),
    )
    async with team.db() as db:
        (await db.get(OrganizationMembership, team.ids[2])).is_active = True
        await db.commit()
        send = AsyncMock()
        assert await deliver_due(db, send) == 1
        assert send.await_count == 1
        assert send.await_args.args[2] == team.ids[3]
