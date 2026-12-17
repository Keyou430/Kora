"""统一单据索引。列表、Agent 查询和导出共用同一个可见范围。"""

import csv
import io
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import HTTPException, Response
from pydantic import Field, model_validator
from sqlalchemy import case, func, or_, select

from app.auth.data_scope import member_filter
from app.auth.dependencies import has_permission
from app.models import ApprovalStep, OfficeRequest as Request
from app.models.office_business import BusinessDetail
from app.models.office_flow import FlowRun
from app.schemas.office import Input
from app.services.audit import record_audit
from app.services.flow_actions import disqualified, office_ids

STAGES = {"draft": "草稿", "processing": "审批中", "executing": "办理中",
          "completed": "已办结", "rejected": "已驳回"}


class CenterQuery(Input):
    kind: str = Field(default="", max_length=20)
    number: str = Field(default="", max_length=32)
    stage: Literal["", "draft", "processing", "executing", "completed", "rejected"] = ""
    linked_to: int | None = Field(None, gt=0)
    limit: int = Field(30, ge=1, le=100)
    offset: int = Field(0, ge=0)


async def detail_scope(db, ctx):
    org, member = ctx.organization_id, ctx.membership.id
    denied = await disqualified(db, org, member)
    visible = or_(Request.applicant_id == member,
                  Request.id.in_(office_ids(org, member, denied=denied)))
    if not has_permission(ctx.membership, "office:review"):
        return visible
    # 旧审批只适用于没有模板实例的申请，不能凭兼容步骤绕过实时撤权。
    step = ApprovalStep
    legacy = select(step.id).where(
        step.organization_id == org, step.request_id == Request.id,
        step.request_id.not_in(office_ids(org)), step.reviewer_id == member,
        or_(step.status == "active", step.decided_at.is_not(None)),
    ).exists()
    return visible | legacy


def stage_column():
    return case(
        (Request.status != "approved", Request.status),
        (FlowRun.status == "active", "executing"),
        else_="completed",
    )


def run_link(org):
    return (FlowRun.organization_id == org) & (FlowRun.resource_id == Request.id) & (
        FlowRun.kind == Request.kind
    )


async def scoped_query(db, ctx, filters):
    org = ctx.organization_id
    visible = await detail_scope(db, ctx)
    allowed = visible
    if has_permission(ctx.membership, "org:admin"):
        allowed = allowed | ((Request.status != "draft") & member_filter(
            ctx, Request.organization_id, Request.applicant_id
        ))
    stage = stage_column()
    related = func.coalesce(
        Request.previous_id, BusinessDetail.fields["candidate_id"].as_integer(),
        BusinessDetail.fields["vacancy_id"].as_integer(),
    )
    stmt = (
        select(Request.id, Request.number, Request.kind, Request.submitted_at,
               stage.label("stage"), visible.label("can_view"),
               case((visible, related)).label("related_id"))
        .select_from(Request).outerjoin(FlowRun, run_link(org))
        .outerjoin(BusinessDetail, (BusinessDetail.request_id == Request.id)
                   & (BusinessDetail.organization_id == org))
        .where(Request.organization_id == org, allowed)
    )
    if filters.linked_to:
        # 先确认源单可读，关联两端都要求详情权限，不能用任意编号试探别人的申请。
        source = (await db.execute(stmt.where(Request.id == filters.linked_to, visible))).one_or_none()
        if not source:
            raise HTTPException(404, "找不到关联来源")
        stmt = stmt.where(visible, or_(Request.id == source.related_id, related == source.id))
    if filters.kind:
        stmt = stmt.where(Request.kind == filters.kind)
    if filters.stage:
        stmt = stmt.where(stage == filters.stage)
    if filters.number:
        stmt = stmt.where(Request.number.icontains(filters.number, autoescape=True))
    return stmt


async def page(db, ctx, filters, *, export=False, kinds: tuple[str, ...] | None = None):
    stmt = await scoped_query(db, ctx, filters)
    # 领域白名单只收窄原有授权范围。空白名单必须返回空集合，计数与预览共用条件。
    if kinds is not None:
        stmt = stmt.where(Request.kind.in_(kinds))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    if export and total > 5000:
        raise HTTPException(422, "导出上限为 5000 条，请先缩小筛选范围")
    stmt = stmt.order_by(Request.id.desc())
    stmt = stmt.limit(5001) if export else stmt.limit(filters.limit).offset(filters.offset)
    items = [dict(row) for row in (await db.execute(stmt)).mappings()]
    return {"total": total, "items": items}


async def export_csv(db, ctx, filters):
    items = (await page(db, ctx, filters, export=True))["items"]
    if len(items) > 5000:
        raise HTTPException(422, "导出范围发生变化，请重新筛选")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["业务编号", "业务类型", "状态", "提交时间"])
    for item in items:
        writer.writerow([item["number"], item["kind"], STAGES[item["stage"]], item["submitted_at"]])
    await record_audit(db, ctx.membership, action="office.center.export", resource_type="office_request",
                       resource_id="summary", details={"count": len(items)})
    await db.commit()
    return csv_response(stream)


def csv_response(stream):
    return Response(stream.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=office.csv",
                             "Cache-Control": "no-store"})


class ReportQuery(CenterQuery):
    group: Literal["stage", "kind"] = "kind"
    since: date | None = None
    until: date | None = None

    @model_validator(mode="after")
    def chronological(self):
        if self.since and self.until and self.since > self.until:
            raise ValueError("开始日期不能晚于结束日期")
        if any(d and d.year not in range(1900, 9999) for d in (self.since, self.until)):
            raise ValueError("日期超出可查询范围")
        return self


async def report(db, ctx, filters, *, export=False):
    stmt = (await scoped_query(db, ctx, filters)).where(Request.submitted_at.is_not(None))
    # 按北京时间的自然日统计。结束日期转换为次日零点的开区间。
    if filters.since:
        stmt = stmt.where(Request.submitted_at >= datetime.combine(
            filters.since, datetime.min.time(), UTC) - timedelta(hours=8))
    if filters.until:
        stmt = stmt.where(Request.submitted_at < datetime.combine(
            filters.until, datetime.min.time(), UTC) + timedelta(hours=16))
    rows = stmt.subquery()
    group = rows.c.stage if filters.group == "stage" else rows.c.kind
    results = await db.execute(select(group, func.count()).group_by(group).order_by(group))
    items = [{"key": key, "count": count} for key, count in results]
    if not export:
        return {"items": items}
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["办理进度" if filters.group == "stage" else "业务类型", "单据数"])
    for item in items:
        writer.writerow([STAGES.get(item["key"], item["key"]), item["count"]])
    await record_audit(db, ctx.membership, action="office.report.export", resource_type="office_request",
                       resource_id="summary", details={"group": filters.group, "rows": len(items)})
    await db.commit()
    return csv_response(stream)
