"""执行已审批单据的后续节点。验收退回只增加办理轮次，绝不重新触发审批结算。"""

from datetime import datetime, UTC
from fastapi import HTTPException
from sqlalchemy import select
from app.models.office_business import BusinessDetail, AssetAssignment
from app.services import office_requests as req, flow_actions as flow
from app.services.office_commands import begin


async def execute(db, ctx, request_id, data, key):
    cmd = await begin(db, ctx, "node", request_id, data, key)
    row, _ = await req.load(db, ctx, request_id, lock=True)
    run = await flow.get_run(db, ctx.organization_id, row.kind, row.id, lock=True)
    if not run or row.status != "approved" or row.kind not in ("repair", "asset"):
        raise HTTPException(409, "当前单据没有可执行的节点")
    if cmd.result:
        return cmd.result
    req.check_version(row, data.version)
    task = flow.current_task(await flow.tasks(db, run), ctx.membership.id)
    if not task:
        raise HTTPException(403, "当前没有您的任务")
    if task.action == "repair" and data.action == "complete" and not data.comment.strip():
        raise HTTPException(422, "请填写维修结果")
    if task.action == "rate" and data.action == "complete" and not data.rating:
        raise HTTPException(422, "请选择评分")
    outcome = await flow.apply(db, ctx, run, data.node_task_id, data.action, data.comment)
    detail = await db.scalar(
        select(BusinessDetail).filter_by(organization_id=ctx.organization_id, request_id=row.id)
    )
    fields = dict(detail.fields)
    if row.kind == "repair":
        if outcome == "claimed":
            fields.update(assignee_id=task.member_id, work_status="dispatched")
        elif outcome == "returned":
            fields.pop("assignee_id", None)
            fields.update(work_status="waiting")
        elif outcome == "approved":
            if task.action == "repair":
                fields.update(work_status="completed", resolution=data.comment)
            if task.action == "rate":
                fields.update(work_status="rated", rating=data.rating, rating_comment=data.comment)
    elif task.action == "inspect" and outcome == "approved":
        assignment = await db.scalar(
            select(AssetAssignment)
            .filter_by(organization_id=ctx.organization_id, request_id=row.id, returned_at=None)
            .with_for_update()
        )
        if not assignment:
            raise HTTPException(409, "资产已归还")
        assignment.returned_at = datetime.now(UTC)
    detail.fields = fields
    row.version += 1
    return await req.complete(db, ctx, row, cmd)
