"""命令占位与业务变更始终在同一事务中提交。"""

import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import OfficeCommand, OfficeMessage
from app.services.audit import record_audit


async def begin(db, ctx, action, target, data, key):
    identity = dict(
        organization_id=ctx.organization_id,
        actor_id=ctx.membership.id,
        action=action,
        idempotency_key=key,
    )
    raw = json.dumps(
        [target, data.model_dump(mode="json", exclude_unset=True) if data else None], sort_keys=True
    )
    digest = hashlib.sha256(raw.encode()).hexdigest()
    # 并发的同键请求先等待首个事务完成，失败回滚则由后一个请求接手。
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    await db.execute(
        insert(OfficeCommand).values(**identity, payload_hash=digest).on_conflict_do_nothing()
    )
    cmd = await db.scalar(select(OfficeCommand).filter_by(**identity))
    if cmd.payload_hash != digest:
        raise HTTPException(409, "同一请求键不能用于不同内容")
    return cmd


async def finish(db, ctx, cmd, result, details=None):
    cmd.result = result
    await record_audit(
        db,
        ctx.membership,
        action="office." + cmd.action,
        resource_type="office_request" if cmd.action != "read" else "office_message",
        resource_id=str(result["id"]),
        details=details or {"version": result.get("version")},
    )
    await db.commit()
    return result


def notify(db, row, recipient, summary):
    db.add(
        OfficeMessage(
            organization_id=row.organization_id,
            request_id=row.id,
            recipient_id=recipient,
            event_key=f"{row.id}/{row.version}/{recipient}",
            summary=summary,
        )
    )
