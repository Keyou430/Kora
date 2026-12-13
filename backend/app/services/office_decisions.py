from datetime import datetime, UTC
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext
from app.schemas.office import DecisionInput, RequestView
from app.services.office_commands import begin, notify
from app.services.office_requests import allowed, check_version, complete, load


async def decide(
    db: AsyncSession, ctx: OrganizationContext, request_id: int, data: DecisionInput, key: str
) -> RequestView:
    cmd = await begin(db, ctx, "decide", request_id, data, key)
    row, steps = await load(db, ctx, request_id, lock=True)
    actions = allowed(ctx, row, steps)
    if not actions:
        raise HTTPException(404, "找不到申请")
    if cmd.result:
        return RequestView.model_validate(cmd.result)
    check_version(row, data.version)
    active = next((s for s in steps if s.status == "active"), None)
    if data.action not in actions or not active or active.id != data.step_id:
        raise HTTPException(403, "仅当前审批人可办理本步骤")
    now = datetime.now(UTC)
    active.status = "approved" if data.action == "approve" else "rejected"
    active.comment = data.comment
    active.decided_at = now
    row.version += 1
    # 先释放唯一活动位，再激活下一级；两次 flush 间不提交事务。
    await db.flush()
    waiting = [s for s in steps if s.status == "waiting"]
    if waiting and active.status == "approved":
        following = waiting[0]
        following.status = "active"
        following.activated_at = now
        notify(db, row, following.reviewer_id, "请假申请待审批")
    else:
        for s in waiting:
            s.status = "skipped"
        row.status = active.status
        row.completed_at = now
        notify(
            db,
            row,
            row.applicant_id,
            "请假申请已通过" if row.status == "approved" else "请假申请已驳回",
        )
    return RequestView.model_validate(await complete(db, ctx, row, cmd))
