from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import ApprovalStep, NotificationOutbox, OfficeMessage, OrganizationMembership
from office_support import FORM


async def test_personal_and_department_summary(team):
    row = await team.submit()
    for actor, total, scope in [(0, 1, "mine"), (1, 0, "mine"), (4, 1, "organization")]:
        data = await team.api(actor, "/insights")
        assert data["scope"] == scope and data["total"] == total
        assert FORM["reason"] not in str(data)
    assert (await team.api(4, "/insights"))["departments"][0]["total"] == 1
    assert (await team.api(1, "/search?q=" + row["number"]))["items"][0]["id"] == row["id"]
    assert (await team.api(4, "/search?q=" + row["number"]))["items"] == []
    await team.api(1, "/messages/read-all", {}, key="read-batch")
    assert (await team.api(1, "/messages"))["unread"] == 0
    assert (await team.api(1, "/inbox"))["total"] == 1


async def test_personal_delivery_disabled_by_default(team):
    await team.submit()
    async with team.db() as db:
        assert not await db.scalar(
            select(NotificationOutbox).where(NotificationOutbox.event_type.like("office.%"))
        )


async def test_delivery_and_reminders(team, monkeypatch):
    from app.services.office_delivery import deliver_due, remind_due

    cfg = get_settings()
    monkeypatch.setattr(
        cfg, "office_channels", {team.org: {team.ids[1]: ["email", "feishu", "dingtalk"]}}
    )
    await team.submit()
    send = AsyncMock()
    async with team.db() as db:
        assert await deliver_due(db, send) == 3
        assert await deliver_due(db, send) == 0
        assert send.await_count == 3
        assert FORM["reason"] not in str(send.call_args_list)
        step = await db.scalar(select(ApprovalStep))
        step.activated_at = datetime.now(UTC) - timedelta(days=3)
        await db.commit()
        assert await remind_due(db) == 1
        assert await remind_due(db) == 0
        person = await db.get(OrganizationMembership, team.ids[1])
        person.is_active = False
        await db.commit()
        assert await deliver_due(db, send) == 0
        assert send.await_count == 3


async def test_failed_delivery_retries_without_rolling_back(team, monkeypatch):
    from app.services.office_delivery import deliver_due

    monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    async with team.db() as db:
        assert await deliver_due(db, AsyncMock(side_effect=TimeoutError("provider timeout"))) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "pending" and job.attempts == 1
        assert job.payload["last_outcome"] == "unknown"
        job.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
        assert await deliver_due(db, AsyncMock()) == 1
    assert (await team.api(1, "/inbox"))["total"] == 1


async def test_platform_rejection_is_recorded_without_provider_text(team, monkeypatch):
    from app.services.office_delivery import DeliveryRejected, deliver_due

    monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    async with team.db() as db:
        assert await deliver_due(db, AsyncMock(side_effect=DeliveryRejected("secret provider detail"))) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "pending" and job.payload["last_outcome"] == "rejected"
        assert "secret provider detail" not in str(job.payload)


async def test_read_notification_is_skipped_without_external_send(team, monkeypatch):
    from app.services.office_delivery import deliver_due

    monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    send = AsyncMock()
    async with team.db() as db:
        message = await db.scalar(select(OfficeMessage))
        message.read_at = datetime.now(UTC)
        await db.commit()
        assert await deliver_due(db, send) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "skipped" and job.attempts == 0
    send.assert_not_awaited()


async def test_revoked_channel_is_skipped_without_external_send(team, monkeypatch):
    from app.services.office_delivery import deliver_due

    cfg = get_settings()
    monkeypatch.setattr(cfg, "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    monkeypatch.setattr(cfg, "office_channels", {})
    send = AsyncMock()
    async with team.db() as db:
        assert await deliver_due(db, send) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "skipped" and job.attempts == 0
    send.assert_not_awaited()


async def test_delivery_backoff_caps_at_fifth_attempt(team, monkeypatch):
    from app.services.office_delivery import deliver_due

    monkeypatch.setattr(get_settings(), "office_channels", {team.org: {team.ids[1]: ["email"]}})
    await team.submit()
    async with team.db() as db:
        for attempt, delay in enumerate((2, 4, 8, 16), start=1):
            failed_at = datetime.now(UTC)
            assert await deliver_due(db, AsyncMock(side_effect=RuntimeError("timeout"))) == 0
            job = await db.scalar(select(NotificationOutbox))
            assert job.attempts == attempt
            next_attempt = job.next_attempt_at.replace(tzinfo=UTC)
            assert timedelta(minutes=delay) - timedelta(seconds=2) <= next_attempt - failed_at <= timedelta(minutes=delay) + timedelta(seconds=2)
            job.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
            await db.commit()
        assert await deliver_due(db, AsyncMock(side_effect=RuntimeError("timeout"))) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "failed" and job.attempts == 5
        assert job.next_attempt_at is None


async def test_provider_formats(monkeypatch):
    from app.services.office_delivery import send_notice
    from pydantic import SecretStr

    cfg = get_settings()
    monkeypatch.setattr(
        cfg,
        "office_webhooks",
        {
            2: {
                3: {
                    "feishu": SecretStr("https://open.feishu.cn/open-apis/bot/v2/hook/test"),
                    "dingtalk": SecretStr("https://oapi.dingtalk.com/robot/send?access_token=test"),
                }
            }
        },
    )
    post = AsyncMock(
        return_value=httpx.Response(
            200,
            json={"code": 0, "errcode": 0},
            request=httpx.Request("POST", "https://local.invalid"),
        )
    )
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    for channel in ["feishu", "dingtalk"]:
        await send_notice(channel, 2, 3, "example@example.com")
    assert post.call_args_list[0].kwargs["json"]["msg_type"] == "text"
    assert post.call_args_list[1].kwargs["json"]["msgtype"] == "text"
    smtp = MagicMock()
    monkeypatch.setattr("smtplib.SMTP_SSL", smtp)
    monkeypatch.setattr(cfg, "smtp_username", "test@example.com")
    monkeypatch.setattr(cfg, "smtp_password", SecretStr("test"))
    monkeypatch.setattr(cfg, "smtp_host", "smtp.example.com")
    await send_notice("email", 2, 3, "example@example.com")
    import ssl

    context = smtp.call_args.kwargs["context"]
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert smtp.return_value.__enter__.return_value.send_message.call_count == 1

    from app.services.office_delivery import DeliveryRejected

    post.return_value = httpx.Response(
        200,
        json={"code": 19001},
        request=httpx.Request("POST", "https://local.invalid"),
    )
    with pytest.raises(DeliveryRejected):
        await send_notice("feishu", 2, 3, "example@example.com")
