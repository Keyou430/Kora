from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission
from app.config import get_settings
from app.models import (
    ApprovalStep,
    LeaveDetail,
    OfficeRequest,
    OrganizationPlacement,
    OrganizationMembership,
    User,
    RolePermission,
    Permission,
)
from app.schemas.office import RequestView
from app.services.office_commands import begin, finish, notify


def reviewers(org):
    m = OrganizationMembership
    return (
        select(m.id)
        .join(User, User.id == m.user_id)
        .join(RolePermission, RolePermission.role_id == m.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            m.organization_id == org,
            m.is_active,
            User.is_active,
            m.member_type == "internal",
            or_(m.expires_at.is_(None), m.expires_at > func.now()),
            Permission.code.in_(["office:review", "*"]),
        )
    )


async def resolve_chain(db: AsyncSession, ctx: OrganizationContext, levels: int) -> list[int]:
    if levels not in (1, 2):
        raise HTTPException(409, "审批层级无效")
    ids = [ctx.membership.id]
    for _ in range(levels):
        manager = await db.scalar(
            select(OrganizationPlacement.manager_membership_id).filter_by(
                organization_id=ctx.organization_id, membership_id=ids[-1]
            )
        )
        if (
            not manager
            or manager in ids
            or not await db.scalar(
                reviewers(ctx.organization_id).where(OrganizationMembership.id == manager)
            )
        ):
            raise HTTPException(409, "主管缺失、无效或存在循环，请联系组织管理员")
        ids.append(manager)
    return ids[1:]


def allowed(ctx, row, steps):
    actor = ctx.membership.id
    if actor == row.applicant_id:
        return {"draft": ["edit", "submit"], "rejected": ["resubmit"]}.get(row.status, ["view"])
    if has_permission(ctx.membership, "office:review"):
        if any(s.reviewer_id == actor and s.status == "active" for s in steps):
            return ["approve", "reject"]
        if any(s.reviewer_id == actor and s.decided_at for s in steps):
            return ["view"]
    return []


async def load(db, ctx, request_id, *, lock=False):
    stmt = select(OfficeRequest).filter_by(organization_id=ctx.organization_id, id=request_id)
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    if not row:
        raise HTTPException(404, "找不到申请")
    steps = list(
        await db.scalars(
            select(ApprovalStep)
            .filter_by(organization_id=ctx.organization_id, request_id=row.id)
            .order_by(ApprovalStep.step_order)
        )
    )
    return row, steps


def check_version(row, version):
    if row.version != version:
        raise HTTPException(409, "申请状态已变更，请刷新后再办理")


async def views(db, ctx, rows):
    if not rows:
        return []
    org = ctx.organization_id
    ids = [r.id for r in rows]
    grouped = {i: [] for i in ids}
    for step in await db.scalars(
        select(ApprovalStep)
        .where(ApprovalStep.organization_id == org, ApprovalStep.request_id.in_(ids))
        .order_by(ApprovalStep.step_order)
    ):
        grouped[step.request_id].append(step)
    details = {
        d.request_id: d
        for d in await db.scalars(
            select(LeaveDetail).where(
                LeaveDetail.organization_id == org, LeaveDetail.request_id.in_(ids)
            )
        )
    }
    people = {r.applicant_id for r in rows} | {
        s.reviewer_id for steps in grouped.values() for s in steps
    }
    names = dict(
        (
            await db.execute(
                select(OrganizationMembership.id, func.coalesce(User.display_name, User.username))
                .join(User, User.id == OrganizationMembership.user_id)
                .where(
                    OrganizationMembership.organization_id == org,
                    OrganizationMembership.id.in_(people),
                )
            )
        ).all()
    )
    result = []
    for row in rows:
        steps = grouped[row.id]
        actions = allowed(ctx, row, steps)
        if not actions:
            raise HTTPException(404, "找不到申请")
        detail = details[row.id]
        # 当前步骤由唯一 active 行推导，不维护第二份可能过期的处理人指针。
        result.append(
            RequestView.model_validate(
                {
                    **{c.name: getattr(row, c.name) for c in row.__table__.columns},
                    "applicant_name": names[row.applicant_id],
                    "allowed_actions": actions,
                    "start_date": detail.start_date,
                    "end_date": detail.end_date,
                    "leave_type": detail.leave_type,
                    "reason": detail.reason,
                    "steps": [
                        {
                            **{c.name: getattr(s, c.name) for c in s.__table__.columns},
                            "reviewer_name": names[s.reviewer_id],
                        }
                        for s in steps
                    ],
                    "current_step_id": next((s.id for s in steps if s.status == "active"), None),
                }
            ).model_dump(mode="json")
        )
    return result


async def complete(db, ctx, row, cmd):
    await db.flush()
    return await finish(db, ctx, cmd, (await views(db, ctx, [row]))[0])


async def draft(db, ctx, data, key, request_id=None):
    cmd = await begin(db, ctx, "edit" if request_id else "create", request_id, data, key)
    if cmd.result:
        return cmd.result
    org = ctx.organization_id
    if request_id is not None:
        row, _ = await load(db, ctx, request_id, lock=True)
        if row.applicant_id != ctx.membership.id:
            raise HTTPException(404, "找不到申请")
        check_version(row, data.version)
        if row.status != "draft":
            raise HTTPException(409, "仅草稿可编辑")
        detail = await db.scalar(
            select(LeaveDetail).filter_by(organization_id=org, request_id=row.id)
        )
        for field, value in data.model_dump(exclude={"version"}, exclude_none=True).items():
            setattr(detail, field, value)
        if detail.end_date < detail.start_date:
            raise HTTPException(422, "结束日期不能早于开始日期")
        row.version += 1
    else:
        if data.previous_id is not None:
            old, _ = await load(db, ctx, data.previous_id)
            if old.applicant_id != ctx.membership.id or old.status != "rejected":
                raise HTTPException(404, "找不到可重提申请")
        row = OfficeRequest(
            organization_id=org,
            applicant_id=ctx.membership.id,
            number="HX" + datetime.now(UTC).strftime("%Y%m%d") + "-" + uuid4().hex[:12],
            previous_id=data.previous_id,
        )
        db.add(row)
        await db.flush()
        db.add(
            LeaveDetail(
                organization_id=org,
                request_id=row.id,
                **data.model_dump(exclude={"kind", "previous_id"}),
            )
        )
    return await complete(db, ctx, row, cmd)


async def submit(db, ctx, request_id, data, key):
    cmd = await begin(db, ctx, "submit", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, _ = await load(db, ctx, request_id, lock=True)
    if row.applicant_id != ctx.membership.id:
        raise HTTPException(404, "找不到申请")
    check_version(row, data.version)
    if row.status != "draft":
        raise HTTPException(409, "请勿重复提交")
    if not await db.scalar(
        select(LeaveDetail.reason).filter_by(organization_id=ctx.organization_id, request_id=row.id)
    ):
        raise HTTPException(422, "请填写申请事由")
    chain = await resolve_chain(
        db, ctx, get_settings().office_approval_levels.get(ctx.organization_id, 1)
    )
    row.unit_id = await db.scalar(
        select(OrganizationPlacement.unit_id).filter_by(
            organization_id=ctx.organization_id, membership_id=ctx.membership.id
        )
    )
    row.status = "processing"
    row.submitted_at = datetime.now(UTC)
    row.version += 1
    for i, member in enumerate(chain):
        db.add(
            ApprovalStep(
                organization_id=ctx.organization_id,
                request_id=row.id,
                step_order=i + 1,
                reviewer_id=member,
                status="waiting" if i else "active",
                activated_at=None if i else row.submitted_at,
            )
        )
    notify(db, row, chain[0], "请假申请待审批")
    return await complete(db, ctx, row, cmd)
