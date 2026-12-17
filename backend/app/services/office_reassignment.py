from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext
from app.models import (
    WorkItem,
    ApprovalStep,
    OfficeMessage,
    OfficeRequest,
    OrganizationMembership,
    User,
)
from app.schemas.office import ReassignInput
from app.services.office_requests import reviewers, check_version, load
from app.services.office_commands import begin, finish, notify
from app.models.office_flow import FlowTask, FlowRun
from app.services import flow_actions as flow
from app.services.office_flow import candidates as eligible_candidates
from app.auth.dependencies import has_permission


async def options(db, run, task):
    node = flow.node_of(run, task.position)
    ids = await eligible_candidates(
        db, run.organization_id, node, run.applicant_id, run.kind, strict=False
    )
    if task.member_id in ids:
        return None
    assigned = excluded_assignees(run, task, await flow.tasks(db, run))
    return [i for i in ids if i not in assigned]


def excluded_assignees(run, task, tasks):
    assigned = {
        t.member_id for t in tasks
        if t.position == task.position and t.cycle == task.cycle
    }
    if run.kind == "supervision" and task.action in ("handover", "accept"):
        # 改派也必须保持执行和验收分离，包括后续计划节点及曾参与返工的人员。
        opposite = "accept" if task.action == "handover" else "handover"
        assigned.update(mid for n in run.nodes if n["action"] == opposite for mid in n["actors"])
        assigned.update(t.member_id for t in tasks if t.action == opposite)
        if task.action == "handover":
            assigned.add(run.applicant_id)
    if run.kind == "purchase" and task.action in ("quote", "order", "receive"):
        opposite_actions = {"quote", "order"} if task.action == "receive" else {"receive"}
        assigned.update(mid for n in run.nodes if n["action"] in opposite_actions for mid in n["actors"])
        assigned.update(t.member_id for t in tasks if t.action in opposite_actions)
    if run.kind == "candidate" and task.action == "approve":
        assigned.update(mid for i, n in enumerate(run.nodes)
                        if i != task.position and n["action"] == "approve" for mid in n["actors"])
        assigned.update(t.member_id for t in tasks if t.action == "approve" and t.position != task.position)
    return assigned


async def blocked_nodes(db, org):
    r, t, f = OfficeRequest, FlowTask, FlowRun
    rows = await db.execute(
        select(r, t, f)
        .select_from(t)
        .join(f, t.run_id == f.id)
        .outerjoin(r, (r.kind == f.kind) & (r.id == f.resource_id) & (r.organization_id == org))
        .where(f.organization_id == org, t.organization_id == org, t.state.in_(flow.ACTIVE))
        .order_by(t.id)
    )
    out = []
    rows = rows.all()
    invalid = set(await flow.invalid_tasks(db, org, [(task, run) for _, task, run in rows]))
    for row, task, run in rows:
        if task.id not in invalid:
            continue
        ids = await options(db, run, task)
        if ids is None:
            continue
        names = dict(
            (
                await db.execute(
                    select(
                        OrganizationMembership.id, func.coalesce(User.display_name, User.username)
                    )
                    .join(User, User.id == OrganizationMembership.user_id)
                    .where(
                        OrganizationMembership.organization_id == org,
                        OrganizationMembership.id.in_([task.member_id, *ids]),
                    )
                )
            ).all()
        )
        step_id = (
            None
            if row is None
            else await db.scalar(
                select(ApprovalStep.id).filter_by(
                    organization_id=org, request_id=row.id, status="active"
                )
            )
        )
        out.append(
            dict(
                id=row.id if row else run.resource_id,
                run_id=run.id,
                kind=run.kind,
                number=row.number
                if row
                else ("项目交接" if run.kind == "project" else "报告复核") + f" #{run.resource_id}",
                version=row.version if row else run.version,
                step_id=step_id or 0,
                step_order=task.position + 1,
                node_task_id=task.id,
                reviewer_id=task.member_id,
                reviewer_name=names[task.member_id],
                candidates=[dict(id=i, name=names[i]) for i in ids],
            )
        )
    return out


async def exceptions(db, ctx, offset, limit):
    # 管理员只能看到处理异常所需的字段，不加载表单正文或审批意见。
    org = ctx.organization_id
    r, s = OfficeRequest, ApprovalStep
    stmt = (
        select(
            r.id,
            r.number,
            r.version,
            s.id.label("step_id"),
            s.step_order,
            s.reviewer_id,
            func.coalesce(User.display_name, User.username).label("reviewer_name"),
        )
        .join(s, (r.id == s.request_id) & (s.organization_id == org))
        .join(OrganizationMembership, OrganizationMembership.id == s.reviewer_id)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            r.organization_id == org,
            s.status == "active",
            s.request_id.not_in(flow.office_ids(org)),
            s.reviewer_id.not_in(reviewers(org).correlate(None)),
        )
    )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (await db.execute(stmt.order_by(r.id).offset(offset).limit(limit))).mappings().all()
    candidates = (
        (
            await db.execute(
                select(
                    OrganizationMembership.id,
                    func.coalesce(User.display_name, User.username).label("name"),
                )
                .join(User, User.id == OrganizationMembership.user_id)
                .where(OrganizationMembership.id.in_(reviewers(org).correlate(None)))
            )
        )
        .mappings()
        .all()
        if rows
        else []
    )
    # 候选范围因单而异。只回传筛选结果，不回传申请人和审批链。
    excluded = {row.id: set() for row in rows}
    if rows:
        chain = await db.execute(
            select(r.id, r.applicant_id, s.reviewer_id)
            .join(s, (r.id == s.request_id) & (s.organization_id == org))
            .where(r.organization_id == org, r.id.in_(excluded.keys()))
        )
        for request_id, applicant, reviewer in chain:
            excluded[request_id].update((applicant, reviewer))
    blocked = await blocked_nodes(db, org) if has_permission(ctx.membership, "org:admin") else []
    extra = blocked[max(0, offset - total) : max(0, offset + limit - total)]
    return dict(
        items=[
            {**row, "candidates": [p for p in candidates if p.id not in excluded[row.id]]}
            for row in rows
        ]
        + extra,
        total=total + len(blocked),
    )


async def reassign(
    db: AsyncSession, ctx: OrganizationContext, request_id: int, data: ReassignInput, key: str
) -> dict:
    cmd = await begin(db, ctx, "reassign", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, steps = await load(db, ctx, request_id, lock=True)
    check_version(row, data.version)
    step = next((s for s in steps if s.id == data.step_id and s.status == "active"), None)
    run = await flow.get_run(db, ctx.organization_id, row.kind, row.id, lock=True)
    if run:
        return await replace_task(db, ctx, run, data, cmd, row, step)
    if not step:
        raise HTTPException(409, "步骤已变化")
    old, new = step.reviewer_id, data.reviewer_id
    valid = set(
        await db.scalars(
            reviewers(ctx.organization_id).where(OrganizationMembership.id.in_([old, new]))
        )
    )
    if (
        old in valid
        or new not in valid
        or new in {row.applicant_id, *(s.reviewer_id for s in steps)}
    ):
        raise HTTPException(409, "只能改派失效步骤，且新负责人不能是申请人或原审批链成员")
    step.reviewer_id = new
    step.activated_at = datetime.now(UTC)
    row.version += 1
    # 调整负责人和撤下原消息在同一事务，失败时一起回滚。
    await db.execute(
        update(OfficeMessage)
        .where(
            OfficeMessage.organization_id == ctx.organization_id,
            OfficeMessage.request_id == request_id,
            OfficeMessage.recipient_id == old,
            OfficeMessage.superseded_at.is_(None),
        )
        .values(
            superseded_at=step.activated_at,
            read_at=func.coalesce(OfficeMessage.read_at, step.activated_at),
        )
    )
    notify(db, row, new, "申请已改派给你")
    return await finish(
        db,
        ctx,
        cmd,
        dict(id=row.id, version=row.version, step_id=step.id, reviewer_id=new),
        dict(old=old, new=new, step_order=step.step_order, reason=data.reason),
    )


async def reassign_external(db, ctx, run_id, data, key):
    cmd = await begin(db, ctx, "flow_reassign", run_id, data, key)
    if cmd.result:
        return cmd.result
    run = await db.scalar(
        select(FlowRun)
        .where(
            FlowRun.id == run_id,
            FlowRun.organization_id == ctx.organization_id,
            FlowRun.kind.in_(("project", "report")),
        )
        .with_for_update()
    )
    if not run:
        raise HTTPException(404, "流程不存在")
    if run.status != "active" or run.version != data.version:
        raise HTTPException(409, "流程已变更")
    return await replace_task(db, ctx, run, data, cmd)


async def replace_task(db, ctx, run, data, cmd, row=None, step=None):
    if not has_permission(ctx.membership, "org:admin"):
        raise HTTPException(403, "仅管理员可以改派")
    task = next(
        (
            t
            for t in await flow.tasks(db, run)
            if t.id == data.node_task_id and t.state in flow.ACTIVE
        ),
        None,
    )
    if not task or data.reviewer_id not in (await options(db, run, task) or []):
        raise HTTPException(409, "节点已变化或办理人不符合模板")
    return await transfer_task(db, ctx, run, task, data, cmd, row, step)


async def transfer_task(db, ctx, run, task, data, cmd, row, step):
    old = task.member_id
    await flow.retire(db, run, task)
    task.state = "reassigned"
    new_task = FlowTask(
        organization_id=run.organization_id,
        run_id=run.id,
        member_id=data.reviewer_id,
        cycle=run.cycle,
        position=run.cursor,
        action=task.action,
        name=task.name,
        state="pending",
        due_at=task.due_at,
    )
    db.add(new_task)
    if row is not None:
        row.version += 1
    run.version += 1
    if step and step.reviewer_id == old:
        step.reviewer_id = data.reviewer_id
    if run.kind == "project" and task.action == "handover":
        # 保持旧任务持有人与交接角色一致，避免原人从工作项详情取得内容。
        await db.execute(
            update(WorkItem)
            .where(
                WorkItem.organization_id == run.organization_id,
                WorkItem.id == run.resource_id,
                WorkItem.assignee_membership_id == old,
            )
            .values(assignee_membership_id=data.reviewer_id)
        )
    await db.flush()
    await flow.signal(db, run, new_task)
    return await finish(
        db,
        ctx,
        cmd,
        dict(
            id=row.id if row else run.id,
            version=row.version if row else run.version,
            node_task_id=new_task.id,
            reviewer_id=data.reviewer_id,
        ),
        dict(old=old, new=data.reviewer_id, reason=data.reason, node_task_id=task.id),
    )
