"""组织内办公通知管理 API。所有发送只写站内消息与事务发件箱。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, require_permission
from app.database import get_db
from app.routers.portal import require_internal_member
from app.services import office_delivery, office_messages

router = APIRouter(
    prefix="/api/office/notifications",
    tags=["Office Notifications"],
    dependencies=[Depends(require_internal_member)],
)
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[OrganizationContext, Depends(require_permission("org:admin"))]
Apply = Annotated[OrganizationContext, Depends(require_permission("office:apply"))]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")]


@router.get("/templates")
async def list_templates(db: DB, ctx: Admin):
    return await office_messages.templates(db, ctx)


@router.post("/templates", status_code=201)
async def create_template(data: office_messages.TemplateInput, db: DB, ctx: Admin, key: Key):
    return await office_messages.create_template(db, ctx, data, key)


@router.patch("/templates/{template_id}")
async def update_template(
    template_id: int, data: office_messages.TemplateInput, db: DB, ctx: Admin, key: Key
):
    return await office_messages.update_template(db, ctx, template_id, data, key)


@router.post("/templates/{template_id}/send")
async def send_template(
    template_id: int, data: office_messages.SendTemplateInput, db: DB, ctx: Admin, key: Key
):
    return await office_messages.send_template(db, ctx, template_id, data, key)


@router.get("/messages/{message_id}/receipts")
async def receipts(message_id: int, db: DB, ctx: Apply):
    return await office_messages.receipts(db, ctx, message_id)


@router.get("/sent")
async def sent(db: DB, ctx: Apply):
    return await office_messages.sent_messages(db, ctx)


@router.post("/messages/{message_id}/escalate")
async def escalate(
    message_id: int,
    db: DB,
    ctx: Apply,
    key: Key,
):
    return await office_messages.escalate(db, ctx, message_id, key)


@router.post("/retry")
async def retry(data: office_messages.RetryInput, db: DB, ctx: Admin):
    return await office_delivery.retry_failed(db, ctx, data.job_ids)


@router.get("/retry")
async def list_failed(db: DB, ctx: Admin):
    return await office_delivery.failed_jobs(db, ctx.organization_id)
