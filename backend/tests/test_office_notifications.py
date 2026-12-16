from types import SimpleNamespace
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import NotificationOutbox, OfficeMessage
from app.services import office_delivery, office_messages


def context(team, member=4):
    membership_id = team.ids[member]
    user_id = team.users[member]
    return SimpleNamespace(
        organization_id=team.org,
        user_id=user_id,
        membership=SimpleNamespace(
            id=membership_id, user_id=user_id, organization_id=team.org
        ),
    )


def test_template_input_rejects_empty_and_overlong_fields():
    assert office_messages.TemplateInput(name="值班", title="提醒", body="请办理").name == "值班"
    with pytest.raises(Exception):
        office_messages.TemplateInput(name="", title="提醒", body="请办理")
    with pytest.raises(Exception):
        office_messages.TemplateInput(name="x", title="x" * 121, body="请办理")


@pytest.mark.asyncio
async def test_template_management_requires_current_org_admin(team):
    await team.api(0, "/notifications/templates", expect=403)
    templates = await team.api(4, "/notifications/templates")
    assert templates == {"items": []}
    template = await team.api(
        4, "/notifications/templates",
        {"name": "值班", "title": "提醒", "body": "请查看"},
        expect=201,
    )
    assert template["name"] == "值班"


@pytest.mark.asyncio
async def test_retry_failed_only_requeues_organization_jobs(team):
    async with team.db() as db:
        own = NotificationOutbox(
            organization_id=team.org, event_key="office/email/retry-test",
            event_type="office.notice", payload={"member": team.ids[0], "key": "retry"},
            status="failed", attempts=5,
        )
        other = NotificationOutbox(
            organization_id=team.other, event_key="office/email/other-retry-test",
            event_type="office.notice", payload={"member": team.ids[0], "key": "other"},
            status="failed", attempts=5,
        )
        db.add_all([own, other])
        await db.commit()
        own_id, other_id = own.id, other.id
        assert await office_delivery.retry_failed(db, context(team), [own_id, other_id]) == {"retried": 1}
        own_after = await db.get(NotificationOutbox, own_id)
        other_after = await db.get(NotificationOutbox, other_id)
        assert (own_after.status, own_after.attempts, own_after.next_attempt_at) == ("pending", 0, None)
        assert (other_after.status, other_after.attempts) == ("failed", 5)


@pytest.mark.asyncio
async def test_template_dispatch_is_idempotent_and_receipts_are_sender_scoped(team):
    request = await team.submit()
    sender = context(team)
    async with team.db() as db:
        template = await office_messages.create_template(
            db, sender, office_messages.TemplateInput(name="shift", title="值班", body="请查看"), "template-key"
        )
        template = await office_messages.update_template(
            db, sender, template["id"],
            office_messages.TemplateInput(name="shift", title="值班提醒", body="请及时查看"),
            "template-update-key",
        )
        result = await office_messages.send_template(
            db, sender, template["id"],
            office_messages.SendTemplateInput(request_id=request["id"], recipient_ids=[team.ids[0], team.ids[1]]),
            "send-key",
        )
        replay = await office_messages.send_template(
            db, sender, template["id"],
            office_messages.SendTemplateInput(request_id=request["id"], recipient_ids=[team.ids[0], team.ids[1]]),
            "send-key",
        )
        assert result == replay == {"id": template["id"], "sent": 2}
        msg = await db.scalar(select(OfficeMessage).where(OfficeMessage.event_key.like("template/%")))
        assert msg.summary == "值班提醒：请及时查看"
        assert len((await office_messages.receipts(db, sender, msg.id))["items"]) == 1
        msg.superseded_at = datetime.now(UTC)
        await db.flush()
        sent = await office_messages.sent_messages(db, sender)
        assert next(item for item in sent["items"] if item["id"] == msg.id)["read_count"] == 0
        msg.read_at = datetime.now(UTC)
        await db.flush()
        sent = await office_messages.sent_messages(db, sender)
        assert next(item for item in sent["items"] if item["id"] == msg.id)["read_count"] == 1
        recipient = context(team, member=0)
        with pytest.raises(HTTPException) as exc:
            await office_messages.receipts(db, recipient, msg.id)
        assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_escalation_requeues_only_unread_recipients_and_is_idempotent(team):
    request = await team.submit()
    sender = context(team)
    async with team.db() as db:
        template = await office_messages.create_template(
            db, sender, office_messages.TemplateInput(name="duty", title="值班", body="处理"), "template-2"
        )
        await office_messages.send_template(
            db, sender, template["id"],
            office_messages.SendTemplateInput(request_id=request["id"], recipient_ids=[team.ids[0]]),
            "send-2",
        )
        original = await db.scalar(select(OfficeMessage).where(OfficeMessage.event_key.like("template/%")))
        first = await office_messages.escalate(db, sender, original.id, "escalation-key")
        second = await office_messages.escalate(db, sender, original.id, "escalation-key")
        assert first == second == {"id": original.id, "created": 1}
        escalations = await db.scalars(select(OfficeMessage).where(OfficeMessage.event_key.like("escalate/template/%")))
        rows = list(escalations)
        assert len(rows) == 1
        assert rows[0].recipient_id == team.ids[1]
        assert "值班" not in rows[0].summary
        assert "处理" not in rows[0].summary
        manager_feed = await office_messages.messages(db, context(team, member=1), 0, 30)
        escalated = next(item for item in manager_feed["items"] if item["id"] == rows[0].id)
        assert escalated["actionable"] is False
        assert escalated["href"] is None
        assert await office_messages.escalate(db, sender, original.id, "different-key") == {
            "id": original.id, "created": 0
        }


@pytest.mark.asyncio
async def test_escalation_skips_inactive_or_ineligible_direct_manager(team):
    from sqlalchemy import update
    from app.models import OrganizationPlacement

    request = await team.submit()
    sender = context(team)
    async with team.db() as db:
        template = await office_messages.create_template(
            db, sender, office_messages.TemplateInput(name="duty", title="提醒", body="处理"), "template-3"
        )
        await office_messages.send_template(
            db, sender, template["id"],
            office_messages.SendTemplateInput(request_id=request["id"], recipient_ids=[team.ids[0]]),
            "send-3",
        )
        original = await db.scalar(select(OfficeMessage).where(OfficeMessage.event_key.like("template/%")))
        await db.execute(
            update(OrganizationPlacement)
            .where(OrganizationPlacement.organization_id == team.org,
                   OrganizationPlacement.membership_id == team.ids[0])
            .values(manager_membership_id=team.ids[5])
        )
        await db.commit()
        assert await office_messages.escalate(db, sender, original.id, "escalation-3") == {
            "id": original.id, "created": 0
        }
