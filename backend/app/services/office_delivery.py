"""办公通知复用事务发件箱。默认没有收件人配置，外部发送只由独立任务触发。"""

import asyncio
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import httpx
from sqlalchemy import func, or_, select

from app.config import get_settings
from app.models import (
    ApprovalStep,
    NotificationOutbox,
    OfficeMessage,
    OfficeRequest,
    Organization,
    OrganizationMembership,
    User,
)

EVENT = "office.notice"


class DeliveryRejected(ValueError):
    """平台明确拒收或投递前校验失败，可安全重试。"""


def channels(org, member):
    return set(get_settings().office_channels.get(org, {}).get(member, []))


def enqueue(db, org, member, request_id, key):
    for channel in channels(org, member):
        db.add(
            NotificationOutbox(
                organization_id=org,
                event_type=EVENT,
                event_key=f"office/{channel}/{key}",
                payload={"member": member, "request": request_id, "channel": channel, "key": key},
            )
        )


async def remind_due(db, limit=100):
    from app.services.office_assistant import cleanup
    from app.services.office_monitor import escalate

    await cleanup(db)
    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=get_settings().office_reminder_hours)
    s, r = ApprovalStep, OfficeRequest
    # 每个步骤和审批人每天至多一条。先排除今天已提醒的记录，避免前一批阻塞后续。
    day = (now + timedelta(hours=8)).date().isoformat()
    from sqlalchemy import String, cast, literal

    prefix = literal(f"remind/{day}/") + cast(s.id, String) + "/" + cast(s.reviewer_id, String)
    done = (
        select(OfficeMessage.id)
        .where(
            OfficeMessage.organization_id == s.organization_id, OfficeMessage.event_key == prefix
        )
        .exists()
    )
    from app.services.office_requests import reviewers

    from app.services.flow_actions import office_ids, ACTIVE, message_target, node_of
    from app.models.office_flow import FlowTask, FlowRun
    from app.services.office_flow import candidates

    steps = (
        await db.scalars(
            select(s)
            .join(r, (r.id == s.request_id) & (r.organization_id == s.organization_id))
            .where(
                s.status == "active",
                r.status == "processing",
                s.activated_at <= cutoff,
                ~done,
                s.request_id.not_in(office_ids(s.organization_id).correlate(s)),
            )
            .order_by(s.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    count = 0
    for step in steps:
        org, member = step.organization_id, step.reviewer_id
        if not await db.scalar(reviewers(org).where(OrganizationMembership.id == member)):
            continue
        key = f"remind/{day}/{step.id}/{member}"
        db.add(
            OfficeMessage(
                organization_id=org,
                recipient_id=member,
                request_id=step.request_id,
                event_key=key,
                summary="审批已超时，请及时办理",
            )
        )
        enqueue(db, org, member, step.request_id, key)
        count += 1
    # 新流程催办按成员任务和轮次生成，避免只催到会签第一人。
    t, f = FlowTask, FlowRun
    due_key = literal("due/") + cast(t.id, String) + "/" + day
    sent = (
        select(OfficeMessage.id)
        .where(
            OfficeMessage.organization_id == f.organization_id, OfficeMessage.event_key == due_key
        )
        .exists()
    )
    rows = await db.execute(
        select(t, f)
        .join(f, t.run_id == f.id)
        .where(
            t.organization_id == f.organization_id,
            f.status == "active",
            t.state.in_(ACTIVE),
            t.due_at <= now,
            ~sent,
        )
        .order_by(t.id)
        .limit(max(0, limit - count))
        .with_for_update(skip_locked=True)
    )
    for task, run in rows:
        valid = await candidates(
            db,
            run.organization_id,
            node_of(run, task.position),
            run.applicant_id,
            run.kind,
            strict=False,
        )
        if task.member_id not in valid:
            continue
        await escalate(db, run, task, day)
        key = f"due/{task.id}/{day}"
        db.add(
            OfficeMessage(
                organization_id=run.organization_id,
                recipient_id=task.member_id,
                **message_target(run),
                event_key=key,
                summary="节点已超时，请及时办理",
            )
        )
        enqueue(db, run.organization_id, task.member_id, run.resource_id, key)
        count += 1
    await db.commit()
    return count


def _send_email(cfg, address, text):
    if not all((cfg.smtp_host, cfg.smtp_username, cfg.smtp_password, address)):
        raise ValueError("邮件通道未配置")
    mail = EmailMessage()
    mail["From"] = cfg.smtp_from_email or cfg.smtp_username
    mail["To"] = address
    mail["Subject"] = "Kora 办公提醒"
    mail.set_content(text)
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(
        cfg.smtp_host,
        cfg.smtp_port,
        timeout=cfg.smtp_timeout_seconds,
        context=context,
    ) as client:
        client.login(cfg.smtp_username, cfg.smtp_password.get_secret_value())
        client.send_message(mail)


async def send_notice(channel, org, member, address):
    cfg = get_settings()
    # Webhook 可能连接到群聊，因此仅发送通用提醒，不包含个人信息、审批内容或单号。
    text = "Kora 办公提醒：你有新的站内消息，请登录衡序工作台查看。"
    if channel == "email":
        return await asyncio.to_thread(_send_email, cfg, address, text)
    hook = cfg.office_webhooks.get(org, {}).get(member, {}).get(channel)
    if not hook:
        raise DeliveryRejected("机器人未配置")
    url = hook.get_secret_value()
    if channel == "feishu" and url.startswith("https://open.feishu.cn/open-apis/bot/v2/hook/"):
        data = {"msg_type": "text", "content": {"text": text}}
        field = "code"
    elif channel == "dingtalk" and url.startswith(
        "https://oapi.dingtalk.com/robot/send?access_token="
    ):
        data = {"msgtype": "text", "text": {"content": text}}
        field = "errcode"
    else:
        raise DeliveryRejected("无效的通道地址")
    async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
        res = await client.post(url, json=data)
        if 400 <= res.status_code < 500:
            raise DeliveryRejected("消息平台拒绝投递")
        res.raise_for_status()
        if res.json().get(field) != 0:
            raise DeliveryRejected("消息平台拒绝投递")


async def recipient(db, job):
    from app.services.office_requests import reviewers

    data, org = job.payload, job.organization_id
    member = data["member"]
    if data["channel"] not in channels(org, member):
        return None
    flow_notice = data["key"].startswith(("flow/", "due/"))
    template_notice = data["key"].startswith(("template/", "escalate/template/"))
    external_run = None
    if flow_notice:
        from app.services.flow_actions import OFFICE, ACTIVE, node_of
        from app.models.office_flow import FlowTask, FlowRun
        from app.services.office_flow import candidates

        parts = data["key"].split("/")
        tid = int(parts[2] if parts[0] == "flow" else parts[1])
        pair = (
            await db.execute(
                select(FlowTask, FlowRun)
                .join(FlowRun, FlowRun.id == FlowTask.run_id)
                .where(
                    FlowTask.organization_id == org,
                    FlowTask.id == tid,
                    FlowTask.member_id == member,
                    FlowTask.state.in_(ACTIVE),
                    FlowRun.organization_id == org,
                    FlowRun.status == "active",
                    FlowRun.resource_id == data["request"],
                )
            )
        ).first()
        if not pair:
            return None
        task, run = pair
        if run.kind not in OFFICE:
            external_run = run.id
        if member not in await candidates(
            db, org, node_of(run, task.position), run.applicant_id, run.kind, strict=False
        ):
            return None
    m, r, s = OrganizationMembership, OfficeRequest, ApprovalStep
    return (
        await db.execute(
            select(User.id, User.email)
            .select_from(m)
            .join(User, User.id == m.user_id)
            .join(Organization, Organization.id == m.organization_id)
            .join(
                OfficeMessage,
                (OfficeMessage.recipient_id == m.id) & (OfficeMessage.organization_id == org),
            )
            .outerjoin(r, (r.id == OfficeMessage.request_id) & (r.organization_id == org))
            .where(
                m.organization_id == org,
                m.id == member,
                m.is_active,
                User.is_active,
                Organization.is_active,
                m.member_type == "internal",
                or_(m.expires_at.is_(None), m.expires_at > func.now()),
                OfficeMessage.event_key == data["key"],
                OfficeMessage.read_at.is_(None),
                OfficeMessage.superseded_at.is_(None),
                OfficeMessage.flow_run_id == external_run
                if external_run
                else r.id == data["request"],
                or_(
                    flow_notice,
                    template_notice,
                    r.applicant_id == member,
                    (m.id.in_(reviewers(org).correlate(None)))
                    & select(s.id)
                    .where(
                        s.organization_id == org,
                        s.request_id == r.id,
                        s.reviewer_id == member,
                        s.status == "active",
                    )
                    .exists(),
                ),
            )
        )
    ).first()


async def deliver_due(db, send=send_notice, limit=100):
    count = 0
    for _ in range(limit):
        now = datetime.now(UTC)
        # 每次仅锁一条投递记录。外部故障不占用提交/审批事务。
        job = await db.scalar(
            select(NotificationOutbox)
            .where(
                NotificationOutbox.event_type == EVENT,
                NotificationOutbox.status == "pending",
                or_(
                    NotificationOutbox.next_attempt_at.is_(None),
                    NotificationOutbox.next_attempt_at <= now,
                ),
            )
            .order_by(NotificationOutbox.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not job:
            break
        target = await recipient(db, job)
        if not target:
            job.status = "skipped"
        else:
            job.attempts += 1
            try:
                await send(
                    job.payload["channel"], job.organization_id, job.payload["member"], target.email
                )
            except Exception as error:
                # 外部异常可能包含 Webhook 密钥，禁止原样记录。
                job.status = "failed" if job.attempts >= 5 else "pending"
                job.next_attempt_at = (
                    None if job.attempts >= 5 else now + timedelta(minutes=2**job.attempts)
                )
                # 只保留低敏状态类别，避免异常原文泄露地址、响应正文或密钥。
                job.payload = {
                    **job.payload,
                    "last_outcome": "rejected"
                    if isinstance(error, DeliveryRejected)
                    else "unknown",
                }
            else:
                job.status = "sent"
                count += 1
        await db.commit()
    return count


async def retry_failed(db, ctx, job_ids):
    """只重新排队本组织失败的任务；发送仍由现有后台投递器负责。"""
    ids = sorted(set(job_ids))
    if not ids:
        return {"retried": 0}
    jobs = (
        await db.scalars(
            select(NotificationOutbox)
            .where(
                NotificationOutbox.organization_id == ctx.organization_id,
                NotificationOutbox.event_type == EVENT,
                NotificationOutbox.id.in_(ids),
                NotificationOutbox.status == "failed",
            )
            .with_for_update()
        )
    ).all()
    for job in jobs:
        job.status = "pending"
        job.attempts = 0
        job.next_attempt_at = None
        job.payload = {key: value for key, value in job.payload.items() if key != "last_outcome"}
    await db.commit()
    return {"retried": len(jobs)}


async def failed_jobs(db, organization_id, limit=100):
    rows = await db.scalars(
        select(NotificationOutbox)
        .where(
            NotificationOutbox.organization_id == organization_id,
            NotificationOutbox.event_type == EVENT,
            NotificationOutbox.status == "failed",
        )
        .order_by(NotificationOutbox.id.desc())
        .limit(limit)
    )
    return {
        "items": [
            {
                "id": row.id,
                "channel": row.payload.get("channel", "unknown"),
                "attempts": row.attempts,
                "last_outcome": row.payload.get("last_outcome", "unknown"),
            }
            for row in rows
        ]
    }


async def preview_due(db, limit=None):
    """只读汇总到期的办公通知，不返回收件人、单号或配置凭据。"""
    now = datetime.now(UTC)
    statement = (
        select(NotificationOutbox)
        .where(
            NotificationOutbox.event_type == EVENT,
            NotificationOutbox.status == "pending",
            or_(
                NotificationOutbox.next_attempt_at.is_(None),
                NotificationOutbox.next_attempt_at <= now,
            ),
        )
        .order_by(NotificationOutbox.id)
    )
    if limit is not None:
        statement = statement.limit(limit)
    jobs = (await db.scalars(statement)).all()
    organizations = {}
    for job in jobs:
        data = job.payload
        org_id = job.organization_id
        channel = data.get("channel", "unknown")
        summary = organizations.setdefault(org_id, {}).setdefault(
            channel, {"eligible": 0, "skipped": {}}
        )
        if await recipient(db, job):
            summary["eligible"] += 1
        else:
            skipped = summary["skipped"]
            skipped["recipient_unavailable"] = skipped.get("recipient_unavailable", 0) + 1
    return {
        "organizations": [
            {
                "organization_id": org_id,
                "channels": [
                    {"channel": channel, **counts}
                    for channel, counts in sorted(channel_counts.items())
                ],
            }
            for org_id, channel_counts in sorted(organizations.items())
        ]
    }
