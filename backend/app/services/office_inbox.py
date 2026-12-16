"""同一查询合并不同来源，分组计数在游标过滤之前计算。"""

import json
from typing import Literal, get_args

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, String, cast, func, literal, select, union_all, or_, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.office_flow import FlowRun, FlowTask
from app.models import OrganizationPlacement
from app.schemas.office_flow import INDEPENDENT, FlowNode
from app.services.office_flow import eligible_for
from app.services.flow_actions import ACTIVE, OFFICE, office_ids, disqualified
from app.auth.dependencies import OrganizationContext, has_permission
from app.models import ApprovalStep, OfficeRequest, WorkItem, Reminder, User, OrganizationMembership

Source = Literal["approval", "work_item", "reminder", "flow", "project", "report"]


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


async def task_visibility(db, org, mid):
    # 只展开少量常见路径，限制 SQL 复杂度。多取一条检测是否需要通用资格判定。
    limit = 8
    t, r = FlowTask, FlowRun
    snapshot = cast(r.nodes, String)
    routes = (
        await db.execute(
            select(r.kind, t.position, snapshot)
            .join(r, r.id == t.run_id)
            .where(
                t.organization_id == org,
                r.organization_id == org,
                t.member_id == mid,
                t.state.in_(ACTIVE),
                r.status == "active",
            )
            .distinct()
            .limit(limit + 1)
        )
    ).all()
    if not routes:
        return False
    if len(routes) <= limit:
        p = OrganizationPlacement
        reports = select(p.membership_id).where(
            p.organization_id == org, p.manager_membership_id == mid, p.membership_id != mid
        )
        rules = []
        for kind, position, raw in routes:
            spec = json.loads(raw)[position]
            if spec["source"] not in ("manager", "members"):
                break
            node = FlowNode.model_validate({k: v for k, v in spec.items() if k not in ("actors", "branches")})
            # 不同模板可指定同一人，调岗时只撤回依赖主管关系的任务。
            if node.source == "manager":
                relation = r.applicant_id.in_(reports)
            elif mid not in node.members:
                continue
            else:
                relation = r.applicant_id != mid if node.action in INDEPENDENT else True
            # 分页与计数再次绑定原始快照，防止两次查询间新增的路径套用别的资格。
            rules.append(
                and_(
                    r.kind == kind,
                    t.position == position,
                    snapshot == raw,
                    relation,
                    # 外层已限定当前成员，用常量做一次资格检查，避免按任务重复连接权限表。
                    literal(mid).in_(eligible_for(org, node, kind).correlate(None)),
                )
            )
        else:
            return or_(*rules) if rules else False
    return t.id.not_in(await disqualified(db, org, mid))


def sources(ctx, visibility):
    org, mid = ctx.organization_id, ctx.membership.id
    a, w, m = ApprovalStep, WorkItem, Reminder
    if has_permission(ctx.membership, "office:review"):
        yield (
            select(
                literal("approval").label("kind"),
                a.id.label("sid"),
                a.request_id.label("target"),
                literal(None, String).label("title"),
                cast(a.activated_at, String).label("at"),
            )
            .select_from(a)
            .where(
                a.organization_id == org,
                a.status == "active",
                a.reviewer_id == mid,
                a.request_id.not_in(office_ids(org)),
            )
        )
    t, f = FlowTask, FlowRun
    source = case(
        (f.kind == "project", "project"),
        (f.kind == "report", "report"),
        (t.action == "approve", "approval"),
        else_="flow",
    )
    yield (
        select(
            source.label("kind"),
            case((source == "approval", cast(t.id, BigInteger) + 2147483647), else_=t.id).label(
                "sid"
            ),
            f.resource_id.label("target"),
            t.name.label("title"),
            cast(t.created_at, String).label("at"),
        )
        .select_from(t)
        .join(f, f.id == t.run_id)
        .where(
            f.organization_id == org,
            t.organization_id == org,
            t.member_id == mid,
            visibility,
            t.state.in_(ACTIVE),
            f.status == "active",
            or_(
                and_(
                    f.kind == "report",
                    has_permission(ctx.membership, "pipeline:read"),
                    has_permission(ctx.membership, "decisions:decide"),
                    has_permission(ctx.membership, "decisions:read"),
                ),
                and_(
                    f.kind == "project",
                    has_permission(ctx.membership, "projects:read"),
                    has_permission(ctx.membership, "work_items:write"),
                ),
                and_(
                    f.kind.in_(OFFICE),
                    (t.action != "approve") | has_permission(ctx.membership, "office:review"),
                ),
            ),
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
            w.id.not_in(select(f.resource_id).where(f.organization_id == org, f.kind == "project")),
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
    parts = list(sources(ctx, await task_visibility(db, ctx.organization_id, ctx.membership.id)))
    if not parts:
        return InboxPage(items=[], total=0, counts=counts, next_cursor=None)
    index = union_all(*parts).subquery()
    stmt = select(index)
    c = index.c
    if query.source:
        stmt = stmt.where(c.kind == query.source)
    # 计数与分页共用当前成员可见的数据集，游标只影响页内数据。
    visible = stmt.cte("visible_inbox")
    c = visible.c
    totals = select(c.kind, func.count().label("n")).group_by(c.kind).subquery()
    stmt = select(visible)
    if query.cursor:
        try:
            value = json.loads(query.cursor)
            if not isinstance(value, list) or len(value) != 3:
                raise ValueError
            at, source, sid = value
            if (
                not isinstance(at, str)
                or source not in get_args(Source)
                or type(sid) is not int
                or not 0 < sid <= 4294967294
            ):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(422, "无效分页游标") from None
        # 同一时刻的同号记录依靠类型区分。游标只控制顺序，不能放宽组织范围。
        stmt = stmt.where(
            or_(
                c.at < at,
                and_(c.at == at, c.kind > source),
                # UNION 首列来自旧审批步骤，自动推断的 INTEGER 容不下模板任务的偏移编号。
                and_(c.at == at, c.kind == source, c.sid > literal(sid, BigInteger)),
            )
        )
    page = stmt.order_by(c.at.desc(), c.kind, c.sid).limit(query.limit + 1).subquery()
    # 未出现在本页的来源仍要返回计数，外连接产生的空行不参与游标计算。
    result = await db.execute(
        select(page, totals.c.kind.label("count_kind"), totals.c.n)
        .select_from(totals.outerjoin(page, page.c.kind == totals.c.kind))
        .order_by(page.c.at.desc(), page.c.kind, page.c.sid)
    )
    rows = []
    for row in result:
        counts[row.count_kind] = row.n
        if row.sid is not None:
            rows.append(row)
    # 先从任务表取本页标识，再批量读取申请标题。避免计数和排序重复连接十万条业务记录。
    r = OfficeRequest
    ids = [
        row.target for row in rows[: query.limit] if row.kind == "approval" and row.title is None
    ]
    titles = {}
    if ids:
        titles = dict(
            (
                await db.execute(
                    select(
                        r.id,
                        (
                            func.coalesce(User.display_name, User.username)
                            + "的"
                            + case(
                                {
                                    "data_export": "明细导出",
                                    "leave": "请假申请",
                                    "expense": "费用报销",
                                    "certificate": "人事证明",
                                    "attendance": "考勤补签",
                                    "general": "通用申请",
                                    "seal": "用印申请",
                                    "repair": "报修工单",
                                    "asset": "资产借用",
                                    "vacancy": "招聘需求",
                                    "candidate": "应聘申请",
                                    "training": "培训报名",
                                    "care": "关怀活动",
                                    "purchase": "采购申请",
                                    "supervision": "督办任务",
                                    "onboard": "入职登记",
                                    "regularize": "转正申请",
                                    "transfer": "调岗申请",
                                    "offboard": "离职申请",
                                },
                                value=r.kind,
                                else_="申请",
                            )
                        ).label("title"),
                    )
                    .join(OrganizationMembership, OrganizationMembership.id == r.applicant_id)
                    .join(User, User.id == OrganizationMembership.user_id)
                    .where(
                        r.organization_id == ctx.organization_id,
                        OrganizationMembership.organization_id == ctx.organization_id,
                        r.id.in_(ids),
                    )
                )
            ).all()
        )
    items = []
    for row in rows[: query.limit]:
        href = {
            "approval": "/office?requestId=",
            "flow": "/office?requestId=",
            "project": "/projects?task=",
            "report": "/pipeline?review=",
            "work_item": "/work-items?id=",
            "reminder": "/reminders?id=",
        }[row.kind] + str(row.target)
        actions = ["view"]
        if row.kind in ("work_item", "reminder") and has_permission(
            ctx.membership, row.kind + "s:write"
        ):
            actions.append("complete")
        items.append(
            InboxItem(
                source_type=row.kind,
                source_id=row.sid,
                title=row.title or titles.get(row.target, "申请"),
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
