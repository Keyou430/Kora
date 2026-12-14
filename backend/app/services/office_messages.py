from datetime import datetime, UTC
from fastapi import HTTPException
from sqlalchemy import select, func
from app.models import OfficeMessage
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
    rows = await db.scalars(stmt.order_by(OfficeMessage.id.desc()).offset(offset).limit(limit))
    return dict(
        total=total,
        unread=unread,
        items=[
            dict(
                id=m.id,
                request_id=m.request_id,
                summary="审批已改派" if m.superseded_at else m.summary,
                actionable=m.superseded_at is None,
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
