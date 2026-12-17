from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, require_permission
from app.database import get_db
from app.models.office import OfficeSetting
from app.services.audit import record_audit
from app.services.office_settings import approval_levels
from app.services import office_flow as flows
from app.schemas.office_flow import Kind, Preview, Template, Scope

router = APIRouter(prefix="/api/office/settings", tags=["Office Settings"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
ReadContext = Annotated[OrganizationContext, Depends(require_permission("org:read"))]
TemplateManager = Annotated[OrganizationContext, Depends(require_permission("workflow:manage"))]
TemplatePublisher = Annotated[OrganizationContext, Depends(require_permission("workflow:publish"))]


@router.get("/flows")
async def list_flows(db: DbSession, context: TemplateManager, kind: Kind, unit_id: int = 0):
    rows = await flows.versions(db, context.organization_id, kind, unit_id)
    return {
        "revision": rows[0].revision if rows else 0,
        "draft": next((flows.public(t) for t in rows if not t.revision), None),
        "history": [flows.public(t) for t in rows if t.revision],
    }


@router.post("/flows/draft")
async def save_draft(data: Template, db: DbSession, context: TemplateManager):
    return await flows.save(db, context, data, "draft")


@router.post("/flows/publish")
async def publish(data: Template, db: DbSession, context: TemplatePublisher):
    return await flows.save(db, context, data, "published")


@router.post("/flows/disable")
async def disable(data: Scope, db: DbSession, context: TemplateManager):
    return await flows.save(db, context, data, "disabled")


@router.post("/flows/preview")
async def preview(data: Preview, db: DbSession, context: TemplateManager):
    org = context.organization_id
    await flows.validate_definition(db, org, data)
    unit = await flows.unit_of(db, org, data.applicant_id)
    if data.unit_id and data.unit_id != unit:
        flows.invalid("发起人不属于模板部门")
    return {
        "nodes": await flows.resolve(
            db, org, data.kind, data.applicant_id, unit, data.amount_cents, data.nodes, data.quantity
        )
    }


class ApprovalSettings(BaseModel):
    approval_levels: Literal[1, 2]


@router.get("/approvals", response_model=ApprovalSettings)
async def get_approval_settings(db: DbSession, context: ReadContext):
    return ApprovalSettings(approval_levels=await approval_levels(db, context.organization_id))


@router.put("/approvals", response_model=ApprovalSettings)
async def set_approval_settings(payload: ApprovalSettings, db: DbSession, context: TemplateManager):
    setting = await db.get(OfficeSetting, context.organization_id)
    if setting is None:
        setting = OfficeSetting(
            organization_id=context.organization_id, approval_levels=payload.approval_levels
        )
        db.add(setting)
    else:
        setting.approval_levels = payload.approval_levels
    await record_audit(
        db,
        context.membership,
        action="office.settings.approvals.update",
        resource_type="office_settings",
        resource_id=str(context.organization_id),
        details={"approval_levels": payload.approval_levels},
    )
    await db.commit()
    return payload
