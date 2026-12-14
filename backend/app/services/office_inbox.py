"""同一查询合并不同来源，分组计数在游标过滤之前计算。"""

import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, literal, select, union_all, or_, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission
from app.models import ApprovalStep, OfficeRequest, WorkItem, Reminder, User, OrganizationMembership

Source = Literal["approval", "work_item", "reminder"]


class InboxQuery(BaseModel):
    source: Source | None = None
    limit: int = Field(30, ge=1, le=100)
    cursor: str | None = Field(None, max_length=512)


class InboxItem(BaseModel):
    source_type: Source
    source_id: int
    title: str
    href: str
    allowed_actions: list[str]
    at: str


class InboxPage(BaseModel):
    items: list[InboxItem]
    total: int
    counts: dict[str, int]
    next_cursor: str | None


def sources(ctx):
    org, mid = ctx.organization_id, ctx.membership.id
    a, r, w, m = ApprovalStep, OfficeRequest, WorkItem, Reminder
    if has_permission(ctx.membership, "office:review"):
        yield (
            select(
                literal("approval").label("kind"),
                a.id.label("sid"),
                a.request_id.label("target"),
                (func.coalesce(User.display_name, User.username) + "的" + case({
                    "leave": "请假申请", "expense": "费用报销", "certificate": "人事证明",
                    "attendance": "考勤补签", "general": "通用申请", "seal": "用印申请",
                    "repair": "报修工单", "asset": "资产借用",
                }, value=r.kind, else_="申请")).label("title"),
                cast(a.activated_at, String).label("at"),
            )
            .select_from(a)
            .join(r, r.id == a.request_id)
            .join(OrganizationMembership, OrganizationMembership.id == r.applicant_id)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                a.organization_id == org,
                r.organization_id == org,
                a.status == "active",
                a.reviewer_id == mid,
            )
        )
    if has_permission(ctx.membership, "work_items:read"):
        yield select(
            literal("work_item").label("kind"),
            w.id.label("sid"),
            w.id.label("target"),
            w.title.label("title"),
            cast(w.created_at, String).label("at"),
        ).where(
            w.organization_id == org,
            w.assignee_membership_id == mid,
            w.status.in_(("pending", "in_progress")),
        )
    if has_permission(ctx.membership, "reminders:read"):
        yield select(
            literal("reminder").label("kind"),
            m.id.label("sid"),
            m.id.label("target"),
            m.title.label("title"),
            cast(m.created_at, String).label("at"),
        ).where(m.organization_id == org, m.user_id == ctx.user_id, m.status == "active")


async def list_inbox(db: AsyncSession, ctx: OrganizationContext, query: InboxQuery) -> InboxPage:
    counts = dict(approval=0, work_item=0, reminder=0)
    parts = list(sources(ctx))
    if not parts:
        return InboxPage(items=[], total=0, counts=counts, next_cursor=None)
    index = union_all(*parts).subquery()
    stmt = select(index)
    c = index.c
    if query.source:
        stmt = stmt.where(c.kind == query.source)
    counts.update(
        dict(
            (await db.execute(stmt.with_only_columns(c.kind, func.count()).group_by(c.kind))).all()
        )
    )
    if query.cursor:
        try:
            value = json.loads(query.cursor)
            if not isinstance(value, list) or len(value) != 3:
                raise ValueError
            at, source, sid = value
            if (
                not isinstance(at, str)
                or source not in counts
                or type(sid) is not int
                or not 0 < sid <= 2147483647
            ):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(422, "无效分页游标") from None
        # 同一时刻的同号记录依靠类型区分。游标只控制顺序，不能放宽组织范围。
        stmt = stmt.where(
            or_(
                c.at < at,
                and_(c.at == at, c.kind > source),
                and_(c.at == at, c.kind == source, c.sid > sid),
            )
        )
    rows = (
        await db.execute(stmt.order_by(c.at.desc(), c.kind, c.sid).limit(query.limit + 1))
    ).all()
    items = []
    for row in rows[: query.limit]:
        href = {
            "approval": "/office?requestId=",
            "work_item": "/work-items?id=",
            "reminder": "/reminders?id=",
        }[row.kind] + str(row.target)
        actions = ["view"]
        if row.kind != "approval" and has_permission(ctx.membership, row.kind + "s:write"):
            actions.append("complete")
        items.append(
            InboxItem(
                source_type=row.kind,
                source_id=row.sid,
                title=row.title,
                href=href,
                allowed_actions=actions,
                at=row.at,
            )
        )
    cursor = None
    if len(rows) > query.limit:
        last = rows[query.limit - 1]
        cursor = json.dumps([last.at, last.kind, last.sid])
    return InboxPage(items=items, counts=counts, total=sum(counts.values()), next_cursor=cursor)
