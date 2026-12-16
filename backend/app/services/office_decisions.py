from datetime import datetime, UTC
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext
from app.schemas.office import DecisionInput, RequestView
from app.services import office_branches
from app.services import flow_actions as flow, office_recruit
from app.services.office_commands import begin, notify
from app.services.office_requests import allowed, check_version, complete, load
from app.models.office_business import BusinessDetail, OfficeBudget, AssetAssignment
from app.models.office_business import OfficeAttendance
from sqlalchemy import select


async def decide(
    db: AsyncSession, ctx: OrganizationContext, request_id: int, data: DecisionInput, key: str
) -> RequestView:
    cmd = await begin(db, ctx, "decide", request_id, data, key)
    row, steps = await load(db, ctx, request_id, lock=True)
    run = await flow.get_run(db, ctx.organization_id, row.kind, row.id, lock=True)
    actions = allowed(ctx, row, steps, await flow.tasks(db, run) if run else None)
    if office_branches.can_return(run, actions):
        actions.append("back")
    if not actions:
        raise HTTPException(404, "找不到申请")
    if cmd.result:
        # 旧审批结果包含当时的字段快照，重放时按现在的办理关系重新裁剪。
        if row.kind in ("candidate", "training"):
            from app.services.office_requests import views
            return RequestView.model_validate((await views(db, ctx, [row]))[0])
        return RequestView.model_validate(cmd.result)
    check_version(row, data.version)
    active = next((s for s in steps if s.status == "active"), None)
    if data.action not in actions or not active or active.id != data.step_id:
        raise HTTPException(403, "仅当前审批人可办理本步骤")
    if row.kind == "candidate" and active.step_order == 1 and not data.comment.strip():
        raise HTTPException(422, "请先填写面试评价")
    now = datetime.now(UTC)
    if run:
        outcome = await flow.apply(db, ctx, run, data.node_task_id, data.action, data.comment)
        if outcome == "returned":
            await office_branches.reopen(db, run, steps, now)
        if outcome in ("pending", "returned"):
            row.version += 1
            return RequestView.model_validate(await complete(db, ctx, row, cmd))
        active.status = outcome
        active.reviewer_id = ctx.membership.id
    else:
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
        if not run:
            notify(db, row, following.reviewer_id, "新申请待审批")
    else:
        for s in waiting:
            s.status = "skipped"
        row.status = active.status
        row.completed_at = now
        detail = await db.scalar(
            select(BusinessDetail).where(
                BusinessDetail.organization_id == ctx.organization_id,
                BusinessDetail.request_id == row.id,
            )
        )
        if row.kind == "candidate" and active.status == "approved":
            await office_recruit.require_slot(db, ctx.organization_id, detail.fields["vacancy_id"], row.id)
        if detail and row.kind == "expense":
            budget = await db.scalar(
                select(OfficeBudget)
                .where(
                    OfficeBudget.organization_id == ctx.organization_id,
                    OfficeBudget.category == detail.fields.get("category"),
                )
                .with_for_update()
            )
            amount = detail.fields.get("amount_cents", 0)
            if not budget or budget.reserved_cents < amount:
                raise HTTPException(409, "预算预占不符，请先核对台账")
            budget.reserved_cents -= amount
            if row.status == "approved":
                budget.spent_cents += amount
        if detail and row.kind == "attendance" and row.status == "approved":
            from datetime import date as calendar_date

            fields = detail.fields
            try:
                work_date = calendar_date.fromisoformat(fields["date"]).isoformat()
            except (KeyError, TypeError, ValueError):
                raise HTTPException(422, "补签日期格式无效")
            db.add(
                OfficeAttendance(
                    organization_id=ctx.organization_id,
                    membership_id=row.applicant_id,
                    work_date=work_date,
                    action=fields["action"],
                    clock_time=fields["clock_time"],
                    source="supplement",
                )
            )
        if row.kind == "asset" and row.status == "rejected":
            assignment = await db.scalar(
                select(AssetAssignment)
                .where(
                    AssetAssignment.organization_id == ctx.organization_id,
                    AssetAssignment.request_id == row.id,
                )
                .with_for_update()
            )
            if assignment:
                assignment.returned_at = now
        notify(
            db,
            row,
            row.applicant_id,
            "申请已通过" if row.status == "approved" else "申请已驳回",
        )
    return RequestView.model_validate(await complete(db, ctx, row, cmd))
