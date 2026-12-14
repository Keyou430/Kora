"""当前组织的工作台摘要、可见申请检索和批量已读。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission, require_permission
from app.config import get_settings
from app.database import get_db
from app.models import (
    ApprovalStep,
    NotificationOutbox,
    OfficeMessage,
    OfficeRequest,
    OrganizationMembership,
    OrganizationUnit,
    User,
)
from app.routers.portal import require_internal_member
from app.services.office_commands import begin, finish
from app.services.office_delivery import EVENT
from app.services.office_requests import views
from app.services.flow_actions import office_ids, disqualified

router = APIRouter(
    prefix="/api/office", tags=["Office"], dependencies=[Depends(require_internal_member)]
)
DB = Annotated[AsyncSession, Depends(get_db)]
Apply = Annotated[OrganizationContext, Depends(require_permission("office:apply"))]


@router.get("/capabilities")
async def capabilities(ctx: Apply):
    settings = get_settings()
    return {
        "model": settings.hermes_use_http,
        "retrieval": bool(
            settings.rag_embedding_enabled
            and settings.rag_query_embedding_url
            and settings.rag_query_embedding_token
        ),
        "report": bool(
            settings.hermes_use_http
            and settings.hermes_api_key
            and settings.hermes_api_key.get_secret_value()
        ),
    }


@router.post("/messages/read-all")
async def read_all(
    db: DB,
    ctx: Apply,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")
    ],
):
    cmd = await begin(db, ctx, "read_all", None, None, key)
    if cmd.result:
        return cmd.result
    result = await db.execute(
        update(OfficeMessage)
        .where(
            OfficeMessage.organization_id == ctx.organization_id,
            OfficeMessage.recipient_id == ctx.membership.id,
            OfficeMessage.read_at.is_(None),
        )
        .values(read_at=func.now())
    )
    return await finish(
        db,
        ctx,
        cmd,
        {"id": ctx.membership.id, "count": result.rowcount},
        {"count": result.rowcount},
    )


@router.get("/search")
async def search(db: DB, ctx: Apply, q: str = Query(min_length=1, max_length=64)):
    r, s, m = OfficeRequest, ApprovalStep, OrganizationMembership
    org, member = ctx.organization_id, ctx.membership.id
    visible = or_(
        r.applicant_id == member,
        r.id.in_(office_ids(org, member, denied=await disqualified(db, org, member))),
    )
    if has_permission(ctx.membership, "office:review"):
        visible = or_(
            visible,
            select(s.id)
            .where(
                s.organization_id == org,
                s.request_id == r.id,
                s.request_id.not_in(office_ids(org)),
                s.reviewer_id == member,
                or_(s.status == "active", s.decided_at.is_not(None)),
            )
            .exists(),
        )
    term = q.strip()
    if not term:
        return {"items": []}
    rows = (
        await db.scalars(
            select(r)
            .join(m, m.id == r.applicant_id)
            .join(User, User.id == m.user_id)
            .where(
                r.organization_id == org,
                m.organization_id == org,
                visible,
                or_(
                    r.number.icontains(term, autoescape=True),
                    User.username.icontains(term, autoescape=True),
                    User.display_name.icontains(term, autoescape=True),
                ),
            )
            .order_by(r.id.desc())
            .limit(20)
        )
    ).all()
    return {"items": await views(db, ctx, rows)}


@router.get("/insights")
async def insights(db: DB, ctx: Apply):
    org = ctx.organization_id
    admin = has_permission(ctx.membership, "org:admin")
    r, u = OfficeRequest, OrganizationUnit
    # 个人视角包括草稿。组织统计只使用已提交单据，禁止穿透明细。
    scope = [
        r.organization_id == org,
        r.status != "draft" if admin else r.applicant_id == ctx.membership.id,
    ]

    async def groups(column):
        return dict(
            (await db.execute(select(column, func.count()).where(*scope).group_by(column))).all()
        )

    statuses = await groups(r.status)
    departments = []
    delivery = {}
    if admin:
        grouped = await db.execute(
            select(u.name, func.count())
            .select_from(r)
            .outerjoin(u, (u.id == r.unit_id) & (u.organization_id == org))
            .where(*scope)
            .group_by(u.id, u.name)
            .order_by(func.count().desc())
        )
        departments = [{"name": name or "未分配", "total": n} for name, n in grouped]
        out = NotificationOutbox
        delivery = dict(
            (
                await db.execute(
                    select(out.status, func.count())
                    .where(out.organization_id == org, out.event_type == EVENT)
                    .group_by(out.status)
                )
            ).all()
        )
    return {
        "scope": "organization" if admin else "mine",
        "total": sum(statuses.values()),
        "statuses": statuses,
        "kinds": await groups(r.kind),
        "departments": departments,
        "delivery": delivery,
    }
