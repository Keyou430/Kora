"""考勤与组织资源台账接口。"""

from typing import Annotated
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field
from app.schemas.office import Input as BaseModel
from sqlalchemy import select, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import OrganizationContext, require_permission, has_permission
from app.database import get_db
from app.routers.portal import require_internal_member
from app.models.office_business import (
    OfficeAsset,
    OfficeAttendance,
    OfficeBudget,
    AssetAssignment,
    BusinessDetail,
)
from app.models.office import OfficeRequest
from app.models.entities import OrganizationMembership, User
from app.services.audit import record_audit
from app.services.office_commands import begin
from app.services.flow_actions import get_run, office_ids, disqualified
from app.services.office_finance import can_reconcile, finance_ledger

router = APIRouter(
    prefix="/api/office/business",
    tags=["Office business"],
    dependencies=[Depends(require_internal_member)],
)
DB = Annotated[AsyncSession, Depends(get_db)]
Apply = Annotated[OrganizationContext, Depends(require_permission("office:apply"))]
Admin = Annotated[OrganizationContext, Depends(require_permission("office:reassign"))]


class AssetInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class BudgetInput(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    budget_cents: int = Field(ge=0, le=2147483647, strict=True)


class ClockInput(BaseModel):
    action: str


class ReturnInput(BaseModel):
    request_id: int = Field(ge=1)


class DispatchInput(BaseModel):
    assignee_id: int = Field(ge=1)


class CompleteInput(BaseModel):
    resolution: str = Field(min_length=1, max_length=500)


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=500)


async def _repair(db, ctx, request_id):
    row = await db.scalar(
        select(OfficeRequest)
        .where(OfficeRequest.organization_id == ctx.organization_id, OfficeRequest.id == request_id)
        .with_for_update()
    )
    detail = await db.scalar(
        select(BusinessDetail)
        .where(
            BusinessDetail.organization_id == ctx.organization_id,
            BusinessDetail.request_id == request_id,
        )
        .with_for_update()
    )
    if not row or row.kind != "repair" or not detail:
        raise HTTPException(404, "找不到报修单")
    if await get_run(db, ctx.organization_id, row.kind, row.id):
        raise HTTPException(409, "请按流程节点办理")
    return row, detail


@router.post("/assets")
async def create_asset(
    data: AssetInput,
    db: DB,
    ctx: Admin,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "asset_create", None, data, key)
    if cmd.result:
        return cmd.result
    row = OfficeAsset(organization_id=ctx.organization_id, **data.model_dump())
    db.add(row)
    await db.flush()
    await record_audit(
        db,
        ctx.membership,
        action="office.asset.create",
        resource_type="office_asset",
        resource_id=str(row.id),
    )
    result = {"id": row.id, **data.model_dump()}
    cmd.result = result
    await db.commit()
    return result


@router.get("/assets")
async def assets(db: DB, ctx: Apply):
    rows = (
        await db.scalars(
            select(OfficeAsset).where(OfficeAsset.organization_id == ctx.organization_id)
        )
    ).all()
    assignments = (
        await db.scalars(
            select(AssetAssignment).where(
                AssetAssignment.organization_id == ctx.organization_id,
                AssetAssignment.returned_at.is_(None),
            )
        )
    ).all()
    busy = {a.asset_id for a in assignments}
    approved = select(OfficeRequest.id).where(
        OfficeRequest.organization_id == ctx.organization_id,
        OfficeRequest.applicant_id == ctx.membership.id,
        OfficeRequest.status == "approved",
        OfficeRequest.kind == "asset",
    )
    approved = approved.where(OfficeRequest.id.not_in(office_ids(ctx.organization_id)))
    mine = set(
        await db.scalars(
            select(AssetAssignment.asset_id).where(
                AssetAssignment.organization_id == ctx.organization_id,
                AssetAssignment.returned_at.is_(None),
                AssetAssignment.request_id.in_(approved),
            )
        )
    )
    request_ids = {
        a.asset_id: a.request_id for a in assignments if a.membership_id == ctx.membership.id
    }
    return {
        "items": [
            {
                "id": x.id,
                "name": x.name,
                "description": x.description,
                "available": x.id not in busy,
                "can_return": x.id in mine,
                "request_id": request_ids.get(x.id),
            }
            for x in rows
        ]
    }


@router.post("/assets/return")
async def return_asset(
    data: ReturnInput,
    db: DB,
    ctx: Apply,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "asset_return", data.request_id, data, key)
    if cmd.result:
        return cmd.result
    if await get_run(db, ctx.organization_id, "asset", data.request_id):
        raise HTTPException(409, "请按流程节点归还并验收")
    row = await db.scalar(
        select(AssetAssignment)
        .where(
            AssetAssignment.organization_id == ctx.organization_id,
            AssetAssignment.request_id == data.request_id,
            select(OfficeRequest.id)
            .where(
                OfficeRequest.id == data.request_id,
                OfficeRequest.organization_id == ctx.organization_id,
                OfficeRequest.applicant_id == ctx.membership.id,
                OfficeRequest.status == "approved",
                OfficeRequest.kind == "asset",
            )
            .exists(),
            AssetAssignment.membership_id == ctx.membership.id,
            AssetAssignment.returned_at.is_(None),
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "找不到可归还的资产")
    row.returned_at = datetime.now(timezone(timedelta(hours=8)))
    result = {"request_id": data.request_id, "returned": True}
    cmd.result = result
    await record_audit(
        db,
        ctx.membership,
        action="office.asset.return",
        resource_type="office_asset",
        resource_id=str(row.asset_id),
    )
    await db.commit()
    return result


@router.get("/repair/assignees")
async def repair_assignees(db: DB, ctx: Admin):
    rows = (
        await db.execute(
            select(OrganizationMembership.id, User.display_name, User.username)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.is_active.is_(True),
                OrganizationMembership.member_type == "internal",
                User.is_active.is_(True),
                or_(
                    OrganizationMembership.expires_at.is_(None),
                    OrganizationMembership.expires_at > func.now(),
                ),
            )
        )
    ).all()
    return {"items": [{"membership_id": r.id, "name": r.display_name or r.username} for r in rows]}


@router.get("/repair/requests")
async def repair_requests(db: DB, ctx: Apply):
    r, d = OfficeRequest, BusinessDetail
    actor = ctx.membership.id
    admin = has_permission(ctx.membership, "office:reassign")
    # 只取本人申请、派给自己的任务或管理员需要调度的已批准工单。
    stmt = (
        select(r, d)
        .join(d, (d.request_id == r.id) & (d.organization_id == r.organization_id))
        .where(r.organization_id == ctx.organization_id, r.kind == "repair", r.status == "approved")
    )
    if not admin:
        stmt = stmt.where(
            or_(
                r.applicant_id == actor,
                (d.fields["assignee_id"].as_integer() == actor)
                & r.id.not_in(office_ids(ctx.organization_id)),
                r.id.in_(
                    office_ids(
                        ctx.organization_id,
                        actor,
                        denied=await disqualified(db, ctx.organization_id, actor),
                    )
                ),
            )
        )
    result = []
    templated = set(await db.scalars(office_ids(ctx.organization_id)))
    for row, detail in await db.execute(stmt.order_by(r.id.desc())):
        state = detail.fields.get("work_status")
        actions = []
        if admin and not state:
            actions.append("dispatch")
        if state == "dispatched" and detail.fields.get("assignee_id") == actor:
            actions.append("complete")
        if state == "completed" and row.applicant_id == actor:
            actions.append("rating")
        result.append(
            {
                "id": row.id,
                "status": row.status,
                "fields": {"work_status": "waiting", **detail.fields},
                "allowed_actions": [] if row.id in templated else actions,
                "templated": row.id in templated,
            }
        )
    return {"items": result}


@router.post("/repair/{request_id}/dispatch")
async def dispatch_repair(
    request_id: int,
    data: DispatchInput,
    db: DB,
    ctx: Admin,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "repair_dispatch", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, detail = await _repair(db, ctx, request_id)
    if row.status != "approved":
        raise HTTPException(409, "仅已审批报修可派工")
    if detail.fields.get("work_status"):
        raise HTTPException(409, "工单已派工或完成")
    exists = await db.scalar(
        select(OrganizationMembership.id).where(
            OrganizationMembership.organization_id == ctx.organization_id,
            OrganizationMembership.id == data.assignee_id,
            OrganizationMembership.user_id.in_(select(User.id).where(User.is_active)),
            or_(
                OrganizationMembership.expires_at.is_(None),
                OrganizationMembership.expires_at > func.now(),
            ),
            OrganizationMembership.is_active.is_(True),
            OrganizationMembership.member_type == "internal",
        )
    )
    if not exists:
        raise HTTPException(422, "派工人员无效")
    detail.fields = {**detail.fields, "assignee_id": data.assignee_id, "work_status": "dispatched"}
    result = {
        "request_id": request_id,
        "work_status": "dispatched",
        "assignee_id": data.assignee_id,
    }
    cmd.result = result
    await record_audit(
        db,
        ctx.membership,
        action="office.repair.dispatch",
        resource_type="office_request",
        resource_id=str(request_id),
    )
    await db.commit()
    return result


@router.post("/repair/{request_id}/complete")
async def complete_repair(
    request_id: int,
    data: CompleteInput,
    db: DB,
    ctx: Apply,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "repair_complete", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, detail = await _repair(db, ctx, request_id)
    if (
        detail.fields.get("assignee_id") != ctx.membership.id
        or detail.fields.get("work_status") != "dispatched"
    ):
        raise HTTPException(403, "仅派工人员可完成工单")
    detail.fields = {**detail.fields, "work_status": "completed", "resolution": data.resolution}
    result = {"request_id": request_id, "work_status": "completed"}
    cmd.result = result
    await record_audit(
        db,
        ctx.membership,
        action="office.repair.complete",
        resource_type="office_request",
        resource_id=str(request_id),
    )
    await db.commit()
    return result


@router.post("/repair/{request_id}/rating")
async def rate_repair(
    request_id: int,
    data: RatingInput,
    db: DB,
    ctx: Apply,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "repair_rating", request_id, data, key)
    if cmd.result:
        return cmd.result
    row, detail = await _repair(db, ctx, request_id)
    if row.applicant_id != ctx.membership.id or detail.fields.get("work_status") != "completed":
        raise HTTPException(403, "仅申请人可评价已完成工单")
    if "rating" in detail.fields:
        raise HTTPException(409, "工单已评价")
    detail.fields = {
        **detail.fields,
        "rating": data.rating,
        "rating_comment": data.comment,
        "work_status": "rated",
    }
    result = {"request_id": request_id, "work_status": "rated"}
    cmd.result = result
    await record_audit(
        db,
        ctx.membership,
        action="office.repair.rate",
        resource_type="office_request",
        resource_id=str(request_id),
    )
    await db.commit()
    return result


@router.post("/budgets")
async def set_budget(
    data: BudgetInput,
    db: DB,
    ctx: Admin,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "budget_set", data.category, data, key)
    if cmd.result:
        return cmd.result
    row = await db.scalar(
        select(OfficeBudget)
        .where(
            OfficeBudget.organization_id == ctx.organization_id,
            OfficeBudget.category == data.category,
        )
        .with_for_update()
    )
    if row is None:
        row = OfficeBudget(organization_id=ctx.organization_id, **data.model_dump())
        db.add(row)
    else:
        if data.budget_cents < row.reserved_cents + row.spent_cents:
            raise HTTPException(409, "额度不能低于已用与预占之和")
        row.budget_cents = data.budget_cents
    await record_audit(
        db,
        ctx.membership,
        action="office.budget.set",
        resource_type="office_budget",
        resource_id=data.category,
    )
    result = {"category": row.category, "budget_cents": row.budget_cents}
    cmd.result = result
    await db.commit()
    return result


@router.get("/ledger")
async def ledger(db: DB, ctx: Apply):
    rows = (
        await db.scalars(
            select(OfficeBudget).where(OfficeBudget.organization_id == ctx.organization_id)
        )
    ).all()

    if not can_reconcile(ctx):
        return {"period": "cumulative", "items": [{"category": r.category} for r in rows]}
    return {
        "period": "cumulative",
        "items": [
            {
                "category": r.category,
                "budget_cents": r.budget_cents,
                "reserved_cents": r.reserved_cents,
                "spent_cents": r.spent_cents,
                "available_cents": r.budget_cents - r.reserved_cents - r.spent_cents,
            }
            for r in rows
        ],
    }


@router.get("/finance-ledger", responses={422: {"description": "分页参数无效"}})
async def detailed_finance_ledger(
    db: DB,
    ctx: Apply,
    offset: int = 0,
    limit: int = 30,
):
    if offset < 0 or limit < 1 or limit > 100:
        raise HTTPException(422, "分页参数无效")
    return await finance_ledger(db, ctx, offset, limit)


@router.post("/attendance/clock")
async def clock(
    data: ClockInput,
    db: DB,
    ctx: Apply,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    if data.action not in ("in", "out"):
        raise HTTPException(422, "action 必须是 in 或 out")
    command = await begin(db, ctx, "attendance_clock", None, data, key)
    if command.result:
        return command.result
    now = datetime.now(timezone(timedelta(hours=8)))
    row = OfficeAttendance(
        organization_id=ctx.organization_id,
        membership_id=ctx.membership.id,
        work_date=now.date().isoformat(),
        action=data.action,
        clock_time=now.strftime("%H:%M"),
        source="clock",
    )
    db.add(row)
    await db.flush()
    await record_audit(
        db,
        ctx.membership,
        action="office.attendance.clock",
        resource_type="office_attendance",
        resource_id=str(row.id),
        details={"action": data.action},
    )
    result = {
        "id": row.id,
        "date": row.work_date,
        "action": row.action,
        "clock_time": row.clock_time,
        "source": row.source,
    }
    command.result = result
    await db.commit()
    return result


@router.get("/attendance/mine")
async def my_attendance(db: DB, ctx: Apply):
    rows = (
        await db.scalars(
            select(OfficeAttendance)
            .where(
                OfficeAttendance.organization_id == ctx.organization_id,
                OfficeAttendance.membership_id == ctx.membership.id,
            )
            .order_by(OfficeAttendance.id.desc())
            .limit(100)
        )
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "date": x.work_date,
                "action": x.action,
                "clock_time": x.clock_time,
                "source": x.source,
            }
            for x in rows
        ]
    }
