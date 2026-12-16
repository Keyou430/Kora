from datetime import datetime, UTC
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models import OfficeMessage
from app.models.office_flow import FlowRun
from app.services.office_commands import begin, finish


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
                actionable=m.superseded_at is None and not m.event_key.startswith("cc/"),
                created_at=m.created_at,
                read_at=m.read_at,
            )
            for m in rows
        ],
    )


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
