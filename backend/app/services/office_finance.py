"""报销台账查询；所有金额使用整数分，不触发付款或外部结算。"""

from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission
from app.models.entities import OrganizationMembership, User
from app.models.office_flow import FlowRun, FlowTask
from app.models.office import ApprovalStep, OfficeRequest
from app.models.office_business import BusinessDetail, OfficeBudget


def can_reconcile(ctx):
    return has_permission(ctx.membership, "office:reassign") and has_permission(ctx.membership, "org:admin")


async def _summary(db, base, org, admin):
    # 按科目汇总，数据量与科目数相关。两侧在同一条 SQL 内读取，防止审批并发造成瞬时差额。
    bills = base.with_only_columns(
        BusinessDetail.fields["category"].as_string().label("category"),
        BusinessDetail.fields["amount_cents"].as_integer().label("amount"),
        OfficeRequest.status,
    ).where(OfficeRequest.status.in_(("processing", "approved"))).subquery()
    expected = select(
        bills.c.category, literal(0), literal(0), literal(0),
        func.sum(case((bills.c.status == "processing", bills.c.amount), else_=0)),
        func.sum(case((bills.c.status == "approved", bills.c.amount), else_=0)),
    ).group_by(bills.c.category)
    if not admin:
        rows = (await db.execute(expected)).all()
        return {
            "reserved_cents": sum(r[4] for r in rows), "spent_cents": sum(r[5] for r in rows),
            "budget_cents": None, "available_cents": None, "reconciled": None,
            "reserved_variance_cents": None, "spent_variance_cents": None,
        }
    budget = OfficeBudget
    combined = expected.union_all(select(
        budget.category, budget.budget_cents, budget.reserved_cents, budget.spent_cents,
        literal(0), literal(0),
    ).where(budget.organization_id == org))
    differences = {}
    total = reserved = spent = 0
    for category, amount, held, paid, expected_held, expected_paid in await db.execute(combined):
        total += amount
        reserved += held
        spent += paid
        prior_held, prior_paid = differences.get(category, (0, 0))
        differences[category] = prior_held + held - expected_held, prior_paid + paid - expected_paid
    # 分科目取绝对差额后再求和，避免两个科目的正负误差相抵。
    held_diff = sum(abs(held) for held, _ in differences.values())
    paid_diff = sum(abs(paid) for _, paid in differences.values())
    return {
        "reserved_cents": reserved, "spent_cents": spent, "budget_cents": total,
        "available_cents": total - reserved - spent, "reconciled": not (held_diff or paid_diff),
        "reserved_variance_cents": held_diff, "spent_variance_cents": paid_diff,
    }


async def finance_ledger(db: AsyncSession, ctx: OrganizationContext, offset: int, limit: int):
    org = ctx.organization_id
    admin = can_reconcile(ctx)
    scope = [OfficeRequest.organization_id == org, OfficeRequest.kind == "expense"]
    own = OfficeRequest.applicant_id == ctx.membership.id
    # 草稿只对本人开放，管理员从提交时起对账。
    scope.append((own | (OfficeRequest.status != "draft")) if admin else own)
    base = (
        select(OfficeRequest, BusinessDetail)
        .join(
            BusinessDetail,
            (BusinessDetail.organization_id == OfficeRequest.organization_id)
            & (BusinessDetail.request_id == OfficeRequest.id),
        )
        .where(*scope)
    )
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.execute(base.order_by(OfficeRequest.id.desc()).offset(offset).limit(limit))).all()
    ids = [row.id for row, _ in rows]
    steps = {}
    applicant_names = {}
    if ids:
        entries = await db.execute(
            select(
                ApprovalStep.id, ApprovalStep.request_id,
                ApprovalStep.step_order,
                func.coalesce(User.display_name, User.username),
                ApprovalStep.status,
                ApprovalStep.comment,
                ApprovalStep.decided_at,
            )
            .join(OrganizationMembership, OrganizationMembership.id == ApprovalStep.reviewer_id)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(ApprovalStep.organization_id == org, OrganizationMembership.organization_id == org,
                   ApprovalStep.request_id.in_(ids))
            .order_by(ApprovalStep.request_id, ApprovalStep.step_order)
        )
        for step_id, request_id, order, name, status, comment, decided_at in entries:
            steps.setdefault(request_id, []).append({
                "id": step_id, "step_order": order, "reviewer_name": name, "status": status,
                "comment": comment, "decided_at": decided_at,
            })
        names = await db.execute(
            select(OrganizationMembership.id, func.coalesce(User.display_name, User.username))
            .join(User, User.id == OrganizationMembership.user_id)
            .where(OrganizationMembership.organization_id == org,
                   OrganizationMembership.id.in_([row.applicant_id for row, _ in rows]))
        )
        applicant_names = dict(names.all())
        # 固定模板可能有多人会签，兼容审批步骤只存首人，台账优先展示实际任务。
        actual = await db.execute(
            select(FlowTask.id, FlowRun.resource_id, FlowTask.position, func.coalesce(User.display_name, User.username),
                   FlowTask.state, FlowTask.comment, FlowTask.decided_at)
            .join(FlowTask, FlowTask.run_id == FlowRun.id)
            .join(OrganizationMembership, OrganizationMembership.id == FlowTask.member_id)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(FlowRun.organization_id == org, FlowRun.kind == "expense",
                   FlowRun.resource_id.in_(ids), FlowTask.organization_id == org,
                   OrganizationMembership.organization_id == org, FlowTask.action == "approve")
            .order_by(FlowTask.position, FlowTask.id)
        )
        traces = {}
        for task_id, rid, position, name, status, comment, decided_at in actual:
            traces.setdefault(rid, []).append({
                "id": task_id, "step_order": position + 1, "reviewer_name": name, "status": status,
                "comment": comment, "decided_at": decided_at,
            })
        steps.update(traces)
    summary = await _summary(db, base, org, admin)
    return {
        "items": [
            {
                "request_id": row.id, "number": row.number,
                "can_view": row.applicant_id == ctx.membership.id,
                "applicant_name": applicant_names.get(row.applicant_id, ""),
                "category": detail.fields.get("category"),
                "amount_cents": detail.fields.get("amount_cents"),
                "purpose": detail.fields.get("purpose"), "status": row.status,
                "created_at": row.created_at, "submitted_at": row.submitted_at,
                "completed_at": row.completed_at, "approval_steps": steps.get(row.id, []),
            }
            for row, detail in rows
        ],
        "total": total, "offset": offset, "limit": limit,
        "period": "cumulative", "summary": summary,
    }
