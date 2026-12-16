"""管理员监控只显示节点摘要。代理人来自已发布模板，不能由调用者传入。"""

from datetime import UTC, datetime

from fastapi import HTTPException
from pydantic import Field, PositiveInt
from sqlalchemy import func, select

from app.auth.dependencies import has_permission
from app.models import OfficeMessage, OfficeRequest as Request, OrganizationMembership as Member, User
from app.models.office_flow import FlowRun, FlowTask
from app.schemas.office import ReassignInput, Version, utc_time
from app.services import flow_actions as flow, office_reassignment as reassignment
from app.services.office_commands import begin
from app.services.office_branches import branch
from app.services.office_flow import eligible, eligible_for
from app.services.office_requests import check_version, load


class Delegation(Version):
    task_id: PositiveInt
    reason: str = Field(min_length=1, max_length=300)


async def escalate(db, run, task, day):
    recipient = branch(run.nodes[task.position], task.member_id).get("escalation_id")
    if recipient and await db.scalar(eligible(run.organization_id, "org:admin").where(Member.id == recipient)):
        db.add(OfficeMessage(organization_id=run.organization_id, recipient_id=recipient,
                             **flow.message_target(run), event_key=f"escalate/{task.id}/{day}",
                             summary="流程节点已超时，请在流程监控中核查"))


async def page(db, ctx, late, offset):
    org, t, f = ctx.organization_id, FlowTask, FlowRun
    query = (select(t, f, Request.number, Request.version, func.coalesce(User.display_name, User.username))
             .select_from(t).join(f, f.id == t.run_id)
             .join(Member, (Member.organization_id == org) & (Member.id == t.member_id))
             .join(User, User.id == Member.user_id)
             .outerjoin(Request, (Request.organization_id == org) & (Request.id == f.resource_id)
                        & (Request.kind == f.kind))
             .where(t.organization_id == org, f.organization_id == org, f.status == "active",
                    t.state.in_(flow.ACTIVE)))
    now = datetime.now(UTC)
    if late:
        query = query.where(t.due_at <= now)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    items = []
    for task, run, number, version, name in await db.execute(query.order_by(t.due_at, t.id).offset(offset).limit(30)):
        node = run.nodes[task.position]
        items.append({
            "id": task.id, "number": number, "kind": run.kind, "request_id": run.resource_id,
            "name": task.name, "assignee": name, "version": version, "due_at": task.due_at,
            "late": bool(task.due_at and utc_time(task.due_at) <= now),
            "deputy_id": node.get("deputy_id"),
            "can_delegate": bool(number and node.get("deputy_id")
                                 and has_permission(ctx.membership, "office:reassign")),
        })
    return {"items": items, "total": total}


async def delegate(db, ctx, request_id, data, key):
    if not has_permission(ctx.membership, "office:reassign"):
        raise HTTPException(403, "缺少改派权限")
    cmd = await begin(db, ctx, "delegate", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, steps = await load(db, ctx, request_id, lock=True)
    check_version(row, data.version)
    run = await flow.get_run(db, ctx.organization_id, row.kind, row.id, lock=True)
    step = next((s for s in steps if s.status == "active"), None)
    if not run or not step or run.status != "active":
        raise HTTPException(409, "当前无可委托审批")
    node = flow.node_of(run, run.cursor)
    tasks = await flow.tasks(db, run)
    task = next((t for t in tasks if t.id == data.task_id and t.state == "pending"), None)
    deputy = node.deputy_id
    if not task or not deputy or task.action != "approve" or step.reviewer_id != task.member_id:
        raise HTTPException(409, "任务已变化或模板未配置代理人")
    blocked = reassignment.excluded_assignees(run, task, tasks) | {row.applicant_id}
    if deputy in blocked or not await db.scalar(eligible_for(ctx.organization_id, node, row.kind)
                                               .where(Member.id == deputy)):
        raise HTTPException(409, "代理人资格失效或与当前流程冲突")
    # 仅替换该实例当前节点，保留已发布模板及其他节点。资格复核和待办按固定成员路径执行。
    nodes = list(run.nodes)
    nodes[run.cursor] = {**nodes[run.cursor], "source": "members", "members": [deputy],
                         "actors": [deputy], "deputy_id": None}
    run.nodes = nodes
    replacement = ReassignInput(version=data.version, step_id=step.id, reviewer_id=deputy,
                                node_task_id=task.id, reason=data.reason)
    return await reassignment.transfer_task(db, ctx, run, task, replacement, cmd, row, step)
