from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, require_permission
from app.database import get_db
from app.models.office import OfficeSetting
from app.services.audit import record_audit
from app.services.office_settings import approval_levels

router = APIRouter(prefix="/api/office/settings", tags=["Office Settings"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
ReadContext = Annotated[OrganizationContext, Depends(require_permission("org:read"))]
AdminContext = Annotated[OrganizationContext, Depends(require_permission("org:admin"))]


class ApprovalSettings(BaseModel):
    approval_levels: Literal[1, 2]


@router.get("/approvals", response_model=ApprovalSettings)
async def get_approval_settings(db: DbSession, context: ReadContext):
    return ApprovalSettings(approval_levels=await approval_levels(db, context.organization_id))


@router.put("/approvals", response_model=ApprovalSettings)
async def set_approval_settings(payload: ApprovalSettings, db: DbSession, context: AdminContext):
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
