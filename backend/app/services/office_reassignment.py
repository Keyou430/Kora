from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext
from app.models import ApprovalStep, OfficeRequest, OrganizationMembership, User
from app.schemas.office import ReassignInput
from app.services.office_requests import reviewers, check_version, load
from app.services.office_commands import begin, finish, notify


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
    return dict(items=rows, total=total, candidates=candidates)


async def reassign(
    db: AsyncSession, ctx: OrganizationContext, request_id: int, data: ReassignInput, key: str
) -> dict:
    cmd = await begin(db, ctx, "reassign", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, steps = await load(db, ctx, request_id, lock=True)
    check_version(row, data.version)
    step = next((s for s in steps if s.id == data.step_id and s.status == "active"), None)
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
    notify(db, row, new, "请假申请已改派给你")
    return await finish(
        db,
        ctx,
        cmd,
        dict(id=row.id, version=row.version, step_id=step.id, reviewer_id=new),
        dict(old=old, new=new, step_order=step.step_order, reason=data.reason),
    )
