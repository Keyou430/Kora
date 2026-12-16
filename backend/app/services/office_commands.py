"""命令占位与业务变更始终在同一事务中提交。"""

import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import OfficeCommand, OfficeMessage
from app.services.audit import record_audit
from app.services.office_delivery import enqueue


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
    if db.get_bind().dialect.name == "postgresql":
        # 首次提交直接取回受当前会话跟踪的命令，只有冲突重放才需要再查询。
        created = await db.scalar(
            pg_insert(OfficeCommand)
            .values(**identity, payload_hash=digest)
            .on_conflict_do_nothing()
            .returning(OfficeCommand)
        )
        if created is not None:
            return created
    else:
        await db.execute(
            sqlite_insert(OfficeCommand)
            .values(**identity, payload_hash=digest)
            .on_conflict_do_nothing()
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
        resource_type={
            "course": "course",
            "training_plan": "training_plan",
            "flow_reassign": "flow_run",
            "project_handover": "work_item",
            "read": "office_message",
            "read_all": "organization_membership",
        }.get(cmd.action, "office_request"),
        resource_id=str(result["id"]),
        details=details or {"version": result.get("version")},
    )
    await db.commit()
    return result


def notify(db, row, recipient, summary):
    event_key = f"{row.id}/{row.version}/{recipient}"
    enqueue(db, row.organization_id, recipient, row.id, event_key)
    db.add(
        OfficeMessage(
            organization_id=row.organization_id,
            request_id=row.id,
            recipient_id=recipient,
            event_key=event_key,
            summary=summary,
        )
    )
