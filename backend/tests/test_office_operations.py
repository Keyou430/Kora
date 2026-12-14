from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.models import ApprovalStep, NotificationOutbox, OrganizationMembership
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
        assert await deliver_due(db, AsyncMock(side_effect=RuntimeError("provider failed"))) == 0
        job = await db.scalar(select(NotificationOutbox))
        assert job.status == "pending" and job.attempts == 1
        job.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        await db.commit()
        assert await deliver_due(db, AsyncMock()) == 1
    assert (await team.api(1, "/inbox"))["total"] == 1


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
    assert smtp.return_value.__enter__.return_value.send_message.call_count == 1
