"""跨业务统计按公共数据范围汇总，审批结束和后续节点全部办结分别计算。"""

from sqlalchemy import case, extract, func, select

from app.auth.data_scope import member_filter, role_scope
from app.models import OfficeRequest as Request, OrganizationUnit
from app.models.office_business import OfficeBudget
from app.models.office_flow import FlowRun, FlowTask
from app.services.office_center import run_link, stage_column
from app.services.office_finance import can_reconcile


def elapsed_hours(db, end, start):
    if db.get_bind().dialect.name == "sqlite":
        return (func.julianday(end) - func.julianday(start)) * 24
    return extract("epoch", end - start) / 3600


async def metrics(db, ctx):
    org = ctx.organization_id
    scope = member_filter(ctx, Request.organization_id, Request.applicant_id)
    tasks = select(
        FlowTask.run_id, func.max(FlowTask.decided_at).label("last_decision"),
        func.min(case((FlowTask.state.in_(("pending", "claimed")), FlowTask.due_at))).label("due"),
    ).where(FlowTask.organization_id == org).group_by(FlowTask.run_id).subquery()
    stage = stage_column()
    done = func.coalesce(tasks.c.last_decision, Request.completed_at)
    rows = (
        select(Request.unit_id, Request.kind, stage.label("stage"),
               case((stage == "completed", elapsed_hours(db, done, Request.submitted_at))).label("hours"),
               case((tasks.c.due < func.now(), 1), else_=0).label("late"))
        .select_from(Request).outerjoin(FlowRun, run_link(org))
        .outerjoin(tasks, tasks.c.run_id == FlowRun.id)
        .where(Request.organization_id == org, Request.submitted_at.is_not(None), scope)
    ).subquery()
    active = func.count(case((rows.c.stage.in_(("processing", "executing")), 1))).label("active")
    completed = func.count(case((rows.c.stage == "completed", 1))).label("completed")
    columns = [func.count().label("total"), active, completed]
    overall = (await db.execute(select(
        *columns, func.coalesce(func.sum(rows.c.late), 0).label("overdue"),
        func.avg(rows.c.hours).label("average_hours"),
    ).select_from(rows))).mappings().one()
    departments = await db.execute(select(
        func.coalesce(OrganizationUnit.name, "未分配").label("name"), *columns,
    ).select_from(rows).outerjoin(OrganizationUnit, (OrganizationUnit.id == rows.c.unit_id)
                                  & (OrganizationUnit.organization_id == org))
        .group_by(rows.c.unit_id, OrganizationUnit.name).order_by(func.count().desc()))
    kinds = await db.execute(select(rows.c.kind, *columns).group_by(rows.c.kind).order_by(rows.c.kind))
    budget = None
    if can_reconcile(ctx):
        b = OfficeBudget
        budget = dict((await db.execute(select(
            func.coalesce(func.sum(b.budget_cents), 0).label("total_cents"),
            func.coalesce(func.sum(b.reserved_cents), 0).label("reserved_cents"),
            func.coalesce(func.sum(b.spent_cents), 0).label("spent_cents"),
        ).where(b.organization_id == org))).mappings().one())
    return {**overall, "scope": role_scope(ctx.membership), "budget": budget,
            "departments": [dict(item) for item in departments.mappings()],
            "kinds": [dict(item) for item in kinds.mappings()]}
