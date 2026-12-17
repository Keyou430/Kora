"""交接授权限定于一项工作，不隐式扩充项目成员或其他资源的可见范围。"""

from fastapi import HTTPException
from sqlalchemy import cast, select, String, or_
from app.models import ProjectResourceLink as Link, WorkItem, WorkItemEvent
from app.models.office_flow import FlowRun as Run, FlowTask as Task
from app.services import flow_actions as flow, office_commands as commands
from app.services.office_flow import selected_template


def linked(org):
    return (
        select(Run, Link.project_id, WorkItem)
        .select_from(Run)
        .join(WorkItem, WorkItem.id == Run.resource_id)
        .join(Link, Link.ref_id == cast(WorkItem.id, String))
        .where(
            Run.kind == "project",
            Run.organization_id == org,
            WorkItem.organization_id == org,
            Link.organization_id == org,
            Link.resource_type == "work_item",
        )
    )


async def list_handovers(db, ctx):
    org, mid = ctx.organization_id, ctx.membership.id
    template, _ = await selected_template(db, org, "project", mid)
    denied = await flow.disqualified(db, org, mid)
    assigned = select(Task.run_id).where(
        Task.organization_id == org,
        Task.member_id == mid,
        Task.id.not_in(denied),
        Task.state.in_((*flow.ACTIVE, "approved", "returned")),
    )
    rows = (
        await db.execute(
            linked(org)
            .where(or_(Run.applicant_id == mid, Run.id.in_(assigned)))
            .order_by(Run.id.desc())
        )
    ).all()
    grouped = {run.id: [] for run, _, _ in rows}
    if rows:
        for t in await db.scalars(
            select(Task)
            .where(Task.organization_id == org, Task.run_id.in_(grouped.keys()))
            .order_by(Task.id)
        ):
            if t.id not in denied:
                grouped[t.run_id].append(t)
    return dict(
        fixed=template is not None,
        items=[
            dict(project_id=p, id=w.id, title=w.title, workflow=flow.view(r, grouped[r.id], mid))
            for r, p, w in rows
        ],
    )


async def act(db, ctx, project_id, item_id, data, key):
    org = ctx.organization_id
    row = (
        await db.execute(
            linked(org)
            .where(Link.project_id == project_id, Run.resource_id == item_id)
            .with_for_update()
        )
    ).one_or_none()
    if not row:
        raise HTTPException(404, "未找到交接任务")
    run, _, item = row
    cmd = await commands.begin(db, ctx, "project_handover", [project_id, item_id], data, key)
    if cmd.result:
        return cmd.result
    if run.version != data.version:
        raise HTTPException(409, "交接进度已更新，请刷新")
    if data.rating is not None:
        raise HTTPException(422, "项目交接不支持评分")
    await flow.apply(db, ctx, run, data.node_task_id, data.action, data.comment)
    # 工作项只在最后一名验收人确认后计入完成数。事件与流程共用事务。
    status = "completed" if run.status == "completed" else "in_progress"
    if item.status != status:
        db.add(
            WorkItemEvent(
                organization_id=org,
                work_item_id=item.id,
                actor_membership_id=ctx.membership.id,
                from_status=item.status,
                to_status=status,
            )
        )
        item.status = status
    return await commands.finish(
        db,
        ctx,
        cmd,
        dict(id=item.id, status=status, version=run.version),
        dict(
            project_id=project_id, task=data.node_task_id, action=data.action, version=run.version
        ),
    )
