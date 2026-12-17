from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Header, Query, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.dependencies import OrganizationContext, require_permission, has_permission
from app.database import get_db
from app.models import OfficeRequest, ApprovalStep
from app.routers.portal import require_internal_member
from app.schemas.office import (
    LeaveInput,
    Version,
    EditInput,
    BusinessInput,
    BusinessEditInput,
    RequestView,
)
from app.services.flow_actions import office_ids
from app.services import office_requests as requests
from app.services import office_exports, office_learning, office_people, office_monitor
from app.services import office_fulfillment, office_metrics, office_recruit, office_stock
from app.services import office_assistant, office_center, office_decisions, office_messages
from app.schemas.office_flow import Submit, TaskAction
from app.schemas.office import DecisionInput, ReassignInput
from app.services import office_reassignment, office_personnel, office_register
from app.services.office_inbox import InboxPage, InboxQuery, list_inbox

router = APIRouter(
    prefix="/api/office", tags=["Office"], dependencies=[Depends(require_internal_member)]
)
DB = Annotated[AsyncSession, Depends(get_db)]
OrgAdmin = Annotated[OrganizationContext, Depends(require_permission("org:admin"))]
Apply = Annotated[OrganizationContext, Depends(require_permission("office:apply"))]
Key = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
]


@router.post("/requests", status_code=201, response_model=RequestView)
async def create(data: LeaveInput | BusinessInput, db: DB, ctx: Apply, key: Key):
    return await requests.draft(db, ctx, data, key)


@router.patch("/requests/{request_id}", response_model=RequestView)
async def edit(request_id: int, data: EditInput | BusinessEditInput, db: DB, ctx: Apply, key: Key):
    return await requests.draft(db, ctx, data, key, request_id)


@router.get("/requests/{request_id}", response_model=RequestView)
async def detail(request_id: int, db: DB, ctx: Apply):
    row = await requests.load_row(db, ctx, request_id)
    return (await requests.views(db, ctx, [row]))[0]


@router.get("/requests/{request_id}/route")
async def route_preview(request_id: int, db: DB, ctx: Apply):
    row = await requests.load_row(db, ctx, request_id)
    if row.applicant_id != ctx.membership.id or row.status != "draft":
        raise HTTPException(404, "找不到草稿")
    route = await requests.route_for(db, row)
    if not route:
        return {"nodes": [], "route_token": None}
    return {
        "route_token": route["route_token"],
        "nodes": [
            {"name": n["name"], "action": n["action"], "mode": n["mode"]} for n in route["nodes"]
        ],
    }


@router.post("/requests/{request_id}/submit", response_model=RequestView)
async def submit(request_id: int, data: Submit, db: DB, ctx: Apply, key: Key):
    return await requests.submit(db, ctx, request_id, data, key)


@router.get("/requests")
async def listing(
    db: DB,
    ctx: Apply,
    scope: Literal["mine", "handled", "exceptions"] = "mine",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    if scope == "exceptions":
        if not has_permission(ctx.membership, "office:reassign"):
            raise HTTPException(403, "无改派权限")
        return await office_reassignment.exceptions(db, ctx, offset, limit)
    stmt = select(OfficeRequest).where(OfficeRequest.organization_id == ctx.organization_id)
    if scope == "mine":
        stmt = stmt.where(OfficeRequest.applicant_id == ctx.membership.id)
    else:
        if not has_permission(ctx.membership, "office:review"):
            raise HTTPException(403, "无办理权限")
        stmt = stmt.where(
            OfficeRequest.id.in_(office_ids(ctx.organization_id, ctx.membership.id, handled=True))
            | OfficeRequest.id.in_(
                select(ApprovalStep.request_id).where(
                    ApprovalStep.organization_id == ctx.organization_id,
                    ApprovalStep.request_id.not_in(office_ids(ctx.organization_id)),
                    ApprovalStep.reviewer_id == ctx.membership.id,
                    ApprovalStep.decided_at.is_not(None),
                )
            )
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = (
        await db.scalars(stmt.order_by(OfficeRequest.id.desc()).offset(offset).limit(limit))
    ).all()
    return {"items": await requests.views(db, ctx, rows), "total": total}


Review = Annotated[OrganizationContext, Depends(require_permission("office:apply", "office:review"))]
Admin = Annotated[OrganizationContext, Depends(require_permission("office:reassign"))]


@router.post("/flows/{run_id}/reassign")
async def reassign_flow(run_id: int, data: ReassignInput, db: DB, ctx: Admin, key: Key):
    if not has_permission(ctx.membership, "org:admin"):
        raise HTTPException(403, "仅管理员可以改派")
    return await office_reassignment.reassign_external(db, ctx, run_id, data, key)


@router.post("/requests/{request_id}/reassign")
async def reassign(request_id: int, data: ReassignInput, db: DB, ctx: Admin, key: Key):
    return await office_reassignment.reassign(db, ctx, request_id, data, key)


@router.post("/requests/{request_id}/actions", response_model=RequestView)
async def execute_node(request_id: int, data: TaskAction, db: DB, ctx: Apply, key: Key):
    from app.services.office_handover import execute

    return await execute(db, ctx, request_id, data, key)


@router.post("/requests/{request_id}/decisions", response_model=RequestView)
async def decide(request_id: int, data: DecisionInput, db: DB, ctx: Review, key: Key):
    return await office_decisions.decide(db, ctx, request_id, data, key)


@router.get("/messages")
async def messages(
    db: DB, ctx: Apply, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    return await office_messages.messages(db, ctx, offset, limit)


@router.post("/messages/{message_id}/read")
async def read(message_id: int, db: DB, ctx: Apply, key: Key):
    return await office_messages.read(db, ctx, message_id, key)


@router.get("/inbox")
async def inbox(db: DB, ctx: Apply, query: Annotated[InboxQuery, Query()]) -> InboxPage:
    return await list_inbox(db, ctx, query)


@router.get("/register")
async def register_page(
    db: DB, ctx: Apply, group: Literal["personnel", "supervision"],
    stage: Literal["all", "active", "archived", "rejected"] = "all",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    return await office_register.register_page(db, ctx, group, stage, offset, limit)


@router.get("/personnel/positions")
async def personnel_positions(db: DB, ctx: Apply):
    rows = await db.execute(office_personnel.positions(ctx.organization_id))
    return {"items": [{"id": row.id, "label": f"{row.name} · {row.title}"} for row in rows]}


@router.post("/requests/{request_id}/urge", responses={
    403: {"description": "仅发起人可催办"}, 404: {"description": "申请不存在"},
    409: {"description": "当前状态不可催办"},
})
async def urge(request_id: int, data: Version, db: DB, ctx: Apply, key: Key):
    return await office_register.urge(db, ctx, request_id, data, key)


@router.post("/exports")
async def request_export(data: office_exports.ExportInput, db: DB, ctx: Apply, key: Key):
    return await office_exports.request_access(db, ctx, data, key)


@router.post("/exports/{request_id}/download")
async def download_export(request_id: int, db: DB, ctx: Apply):
    return await office_exports.download(db, ctx, request_id)


@router.get("/center")
async def center(db: DB, ctx: Apply, filters: Annotated[office_center.CenterQuery, Query()]):
    return await office_center.page(db, ctx, filters)


@router.get("/center/export", responses={422: {"description": "超出导出上限"}})
async def export_center(db: DB, ctx: Apply, filters: Annotated[office_center.CenterQuery, Query()]):
    return await office_center.export_csv(db, ctx, filters)


@router.post("/assistant/preview")
async def assistant_preview(data: office_assistant.Instruction, db: DB, ctx: Apply):
    return await office_assistant.preview(db, ctx, data)


@router.post("/assistant/confirm", response_model=RequestView)
async def assistant_confirm(data: office_assistant.Confirmation, db: DB, ctx: Apply):
    return await office_assistant.confirm(db, ctx, data)


@router.get("/vacancies")
async def vacancies(db: DB, ctx: Apply):
    return await office_recruit.vacancies(db, ctx.organization_id)


@router.get("/inventory")
async def inventory(db: DB, ctx: OrgAdmin):
    return await office_fulfillment.inventory(db, ctx.organization_id)


@router.get("/metrics")
async def metrics(db: DB, ctx: Apply):
    return await office_metrics.metrics(db, ctx)


@router.get("/stock")
async def stock(db: DB, ctx: OrgAdmin):
    return await office_stock.batches(db, ctx.organization_id)


@router.get("/stock/{request_id}/history")
async def stock_history(request_id: int, db: DB, ctx: OrgAdmin):
    return await office_stock.history(db, ctx.organization_id, request_id)


@router.post("/stock")
async def stock_event(data: office_stock.Movement, db: DB, ctx: OrgAdmin, key: Key):
    return await office_stock.record(db, ctx, data, key)


@router.get("/courses")
async def courses(db: DB, ctx: Apply):
    return await office_learning.catalog(db, ctx.organization_id)


@router.post("/courses")
async def new_course(data: office_learning.CourseInput, db: DB, ctx: OrgAdmin, key: Key):
    return await office_learning.create(db, ctx, data, key)


@router.post("/training-plans")
async def new_plan(data: office_learning.PlanInput, db: DB, ctx: OrgAdmin, key: Key):
    return await office_learning.create(db, ctx, data, key)


@router.get("/records/{kind}")
async def records(kind: Literal["training", "candidate"], db: DB, ctx: Apply,
                  q: Annotated[str, Query(max_length=80)] = "",
                  offset: Annotated[int, Query(ge=0)] = 0):
    return await office_people.records(db, ctx, kind, q, offset)


@router.post("/requests/{request_id}/interview")
async def interview(request_id: int, data: office_people.Interview, db: DB, ctx: Review, key: Key):
    return await office_people.schedule(db, ctx, request_id, data, key)


@router.get("/monitor")
async def monitor(db: DB, ctx: OrgAdmin, late: bool = False, offset: Annotated[int, Query(ge=0)] = 0):
    return await office_monitor.page(db, ctx, late, offset)


@router.post("/requests/{request_id}/delegate")
async def delegate(request_id: int, data: office_monitor.Delegation, db: DB, ctx: OrgAdmin, key: Key):
    return await office_monitor.delegate(db, ctx, request_id, data, key)


@router.get("/reports")
async def report(db: DB, ctx: Apply, filters: Annotated[office_center.ReportQuery, Query()]):
    return await office_center.report(db, ctx, filters)


@router.get("/reports/export")
async def export_report(db: DB, ctx: Apply, filters: Annotated[office_center.ReportQuery, Query()]):
    return await office_center.report(db, ctx, filters, export=True)
