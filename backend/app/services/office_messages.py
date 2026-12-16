from datetime import datetime, UTC, timedelta
import hashlib
from fastapi import HTTPException
from pydantic import BaseModel, Field, PositiveInt
from sqlalchemy import select, func, or_
from app.models import OfficeMessage, OfficeRequest, OrganizationMembership, User
from app.models.office_notifications import OfficeNotificationReceipt, OfficeNotificationTemplate
from app.models.office_flow import FlowRun
from app.services.office_commands import begin, finish
from app.services.office_delivery import enqueue


class TemplateInput(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")
    title: str = Field(min_length=1, max_length=120, pattern=r".*\S.*")
    body: str = Field(min_length=1, max_length=1000, pattern=r".*\S.*")


class SendTemplateInput(BaseModel):
    request_id: PositiveInt
    recipient_ids: list[PositiveInt] = Field(min_length=1, max_length=100)


class RetryInput(BaseModel):
    job_ids: list[PositiveInt] = Field(min_length=1, max_length=100)


def personal(ctx):
    return select(OfficeMessage).filter_by(
        organization_id=ctx.organization_id, recipient_id=ctx.membership.id
    )


async def messages(db, ctx, offset, limit):
    stmt = personal(ctx)
    total, unread = (
        await db.execute(
            stmt.with_only_columns(
                func.count(OfficeMessage.id),
                func.count(OfficeMessage.id).filter(OfficeMessage.read_at.is_(None)),
            )
        )
    ).one()
    rows = list(
        await db.scalars(stmt.order_by(OfficeMessage.id.desc()).offset(offset).limit(limit))
    )
    run_ids = {m.flow_run_id for m in rows if m.flow_run_id}
    links = (
        {
            r.id: ("/projects?task=" if r.kind == "project" else "/pipeline?review=")
            + str(r.resource_id)
            for r in await db.scalars(
                select(FlowRun).where(
                    FlowRun.id.in_(run_ids), FlowRun.organization_id == ctx.organization_id
                )
            )
        }
        if run_ids
        else {}
    )

    def message_href(message):
        if message.superseded_at or message.event_key.startswith("cc/"):
            return None
        if message.event_key.startswith("escalate/template/"):
            return None
        if message.event_key.startswith("escalate/"):
            return "/services?tab=monitor"
        return links.get(message.flow_run_id)

    return dict(
        total=total,
        unread=unread,
        items=[
            dict(
                id=m.id,
                request_id=m.request_id,
                href=message_href(m),
                summary=(
                    "任务已结束" if m.event_key.startswith(("flow/", "due/")) else "审批已改派"
                )
                if m.superseded_at
                else m.summary,
                actionable=(
                    m.superseded_at is None
                    and not m.event_key.startswith(("cc/", "template/", "escalate/template/"))
                ),
                created_at=m.created_at,
                read_at=m.read_at,
            )
            for m in rows
        ],
    )


async def templates(db, ctx):
    rows = await db.scalars(
        select(OfficeNotificationTemplate)
        .where(OfficeNotificationTemplate.organization_id == ctx.organization_id)
        .order_by(OfficeNotificationTemplate.id.desc())
    )
    return {"items": [dict(id=r.id, name=r.name, title=r.title, body=r.body) for r in rows]}


async def create_template(db, ctx, data, key):
    cmd = await begin(db, ctx, "notice_template", 0, data, key)
    if cmd.result:
        return cmd.result
    exists = await db.scalar(
        select(OfficeNotificationTemplate.id).where(
            OfficeNotificationTemplate.organization_id == ctx.organization_id,
            OfficeNotificationTemplate.name == data.name,
        )
    )
    if exists:
        raise HTTPException(409, "模板名称已存在")
    row = OfficeNotificationTemplate(
        organization_id=ctx.organization_id,
        author_id=ctx.membership.id,
        name=data.name.strip(),
        title=data.title.strip(),
        body=data.body.strip(),
    )
    db.add(row)
    await db.flush()
    return await finish(db, ctx, cmd, {"id": row.id, "name": row.name})


async def update_template(db, ctx, template_id, data, key):
    cmd = await begin(db, ctx, "notice_template_update", template_id, data, key)
    if cmd.result:
        return cmd.result
    row = await db.scalar(
        select(OfficeNotificationTemplate).where(
            OfficeNotificationTemplate.organization_id == ctx.organization_id,
            OfficeNotificationTemplate.id == template_id,
        ).with_for_update()
    )
    if not row:
        raise HTTPException(404, "找不到通知模板")
    duplicate = await db.scalar(
        select(OfficeNotificationTemplate.id).where(
            OfficeNotificationTemplate.organization_id == ctx.organization_id,
            OfficeNotificationTemplate.name == data.name.strip(),
            OfficeNotificationTemplate.id != template_id,
        )
    )
    if duplicate:
        raise HTTPException(409, "模板名称已存在")
    row.name, row.title, row.body = data.name.strip(), data.title.strip(), data.body.strip()
    return await finish(db, ctx, cmd, {"id": row.id, "name": row.name})


async def send_template(db, ctx, template_id, data, key):
    cmd = await begin(db, ctx, "notice_send", template_id, data, key)
    if cmd.result:
        return cmd.result
    template = await db.scalar(
        select(OfficeNotificationTemplate).where(
            OfficeNotificationTemplate.organization_id == ctx.organization_id,
            OfficeNotificationTemplate.id == template_id,
        )
    )
    request = await db.scalar(
        select(OfficeRequest).where(
            OfficeRequest.organization_id == ctx.organization_id,
            OfficeRequest.id == data.request_id,
        )
    )
    if not template or not request:
        raise HTTPException(404, "模板或单据不存在")
    recipient_ids = sorted(set(data.recipient_ids))
    recipients = (
        await db.scalars(
            select(OrganizationMembership)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.id.in_(recipient_ids),
                OrganizationMembership.is_active.is_(True),
                OrganizationMembership.member_type == "internal",
                or_(OrganizationMembership.expires_at.is_(None), OrganizationMembership.expires_at > func.now()),
                User.is_active.is_(True),
            )
        )
    ).all()
    if len(recipients) != len(recipient_ids):
        raise HTTPException(422, "收件人必须是本组织有效的内部成员")
    for membership in recipients:
        summary = f"{template.title}：{template.body}"
        key_fingerprint = hashlib.sha256(key.encode()).hexdigest()[:24]
        event_key = f"template/{template.id}/{key_fingerprint}/{membership.id}"[:100]
        message = OfficeMessage(
            organization_id=ctx.organization_id,
            recipient_id=membership.id,
            request_id=request.id,
            event_key=event_key,
            summary=summary,
        )
        db.add(message)
        await db.flush()
        db.add(
            OfficeNotificationReceipt(
                organization_id=ctx.organization_id,
                message_id=message.id,
                sender_id=ctx.membership.id,
                recipient_id=membership.id,
                sent_at=datetime.now(UTC),
            )
        )
        enqueue(db, ctx.organization_id, membership.id, request.id, event_key)
    return await finish(db, ctx, cmd, {"id": template.id, "sent": len(recipients)})


async def receipts(db, ctx, message_id):
    rows = await db.execute(
        select(OfficeMessage.id, OfficeMessage.summary, OfficeMessage.read_at,
               OfficeNotificationReceipt.recipient_id, OfficeNotificationReceipt.sent_at)
        .join(OfficeNotificationReceipt, (OfficeNotificationReceipt.organization_id == OfficeMessage.organization_id)
              & (OfficeNotificationReceipt.message_id == OfficeMessage.id))
        .where(OfficeMessage.organization_id == ctx.organization_id,
               OfficeNotificationReceipt.sender_id == ctx.membership.id,
               OfficeMessage.id == message_id)
        .order_by(OfficeNotificationReceipt.recipient_id)
    )
    items = [dict(message_id=r.id, summary=r.summary, recipient_id=r.recipient_id,
                  sent_at=r.sent_at, read_at=r.read_at) for r in rows]
    if not items:
        raise HTTPException(404, "找不到发送记录")
    return {"items": items}


async def sent_messages(db, ctx, limit=30):
    rows = await db.execute(
        select(
            OfficeMessage.id,
            OfficeMessage.summary,
            OfficeMessage.request_id,
            func.max(OfficeNotificationReceipt.sent_at).label("sent_at"),
            func.count(OfficeNotificationReceipt.recipient_id).label("recipient_count"),
            func.count(OfficeNotificationReceipt.recipient_id).filter(OfficeMessage.read_at.is_not(None)).label("read_count"),
        )
        .join(OfficeNotificationReceipt, (OfficeNotificationReceipt.organization_id == OfficeMessage.organization_id)
              & (OfficeNotificationReceipt.message_id == OfficeMessage.id))
        .where(OfficeMessage.organization_id == ctx.organization_id,
               OfficeNotificationReceipt.sender_id == ctx.membership.id)
        .group_by(OfficeMessage.id, OfficeMessage.summary, OfficeMessage.request_id)
        .order_by(func.max(OfficeNotificationReceipt.sent_at).desc(), OfficeMessage.id.desc())
        .limit(limit)
    )
    return {"items": [dict(id=r.id, summary=r.summary, request_id=r.request_id,
                           sent_at=r.sent_at, recipient_count=r.recipient_count,
                           read_count=r.read_count) for r in rows]}


async def escalate(db, ctx, message_id, key):
    cmd = await begin(db, ctx, "notice_escalate", message_id, None, key)
    if cmd.result:
        return cmd.result
    original = await db.scalar(
        select(OfficeMessage).join(
            OfficeNotificationReceipt,
            (OfficeNotificationReceipt.organization_id == OfficeMessage.organization_id)
            & (OfficeNotificationReceipt.message_id == OfficeMessage.id),
        ).where(
            OfficeMessage.organization_id == ctx.organization_id,
            OfficeMessage.id == message_id,
            OfficeNotificationReceipt.sender_id == ctx.membership.id,
        ).with_for_update()
    )
    if not original:
        raise HTTPException(404, "找不到发送记录")
    pending = await db.scalars(
        select(OfficeNotificationReceipt.recipient_id)
        .join(OfficeMessage, (OfficeMessage.organization_id == OfficeNotificationReceipt.organization_id)
              & (OfficeMessage.id == OfficeNotificationReceipt.message_id))
        .where(OfficeNotificationReceipt.organization_id == ctx.organization_id,
               OfficeNotificationReceipt.message_id == message_id,
               OfficeNotificationReceipt.sender_id == ctx.membership.id,
               OfficeMessage.read_at.is_(None))
    )
    from app.models import OrganizationPlacement
    from app.services.office_requests import reviewers

    day = (datetime.now(UTC) + timedelta(hours=8)).date().isoformat()
    count = 0
    for recipient_id in pending:
        manager_id = await db.scalar(
            select(OrganizationPlacement.manager_membership_id).where(
                OrganizationPlacement.organization_id == ctx.organization_id,
                OrganizationPlacement.membership_id == recipient_id,
            )
        )
        if (
            not manager_id
            or manager_id == recipient_id
            or not await db.scalar(
                reviewers(ctx.organization_id).where(OrganizationMembership.id == manager_id)
            )
        ):
            continue
        event_key = f"escalate/template/{message_id}/{day}"
        if await db.scalar(
            select(OfficeMessage.id).where(
                OfficeMessage.organization_id == ctx.organization_id,
                OfficeMessage.recipient_id == manager_id,
                OfficeMessage.event_key == event_key,
            )
        ):
            continue
        db.add(OfficeMessage(
            organization_id=ctx.organization_id, recipient_id=manager_id,
            request_id=original.request_id, flow_run_id=original.flow_run_id,
            event_key=event_key, summary="有一条办公通知仍未阅读，请在工作台查看相关单据。",
        ))
        enqueue(db, ctx.organization_id, manager_id, original.request_id, event_key)
        count += 1
    return await finish(db, ctx, cmd, {"id": message_id, "created": count})


async def read(db, ctx, message_id, key):
    cmd = await begin(db, ctx, "read", message_id, None, key)
    if cmd.result:
        return cmd.result
    message = await db.scalar(personal(ctx).filter_by(id=message_id).with_for_update())
    if not message:
        raise HTTPException(404, "找不到消息")
    if not message.read_at:
        message.read_at = datetime.now(UTC)
    return await finish(db, ctx, cmd, {"id": message.id, "read": True})
