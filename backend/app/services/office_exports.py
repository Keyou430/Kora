"""含申请事由的明细导出，使用公共审批、命令幂等和一次性下载。"""

import csv
import io
from uuid import uuid4

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import func, select

from app.auth.office_fields import current_scope, export_grants, export_open
from app.models import LeaveDetail, OfficeRequest as Request
from app.models.office_business import BusinessDetail
from app.schemas.office import Input
from app.schemas.office_flow import Submit
from app.services import office_center as center, office_requests as requests
from app.services.audit import record_audit
from app.services.office_commands import begin


class ExportInput(Input):
    filters: center.CenterQuery
    reason: str = Field(min_length=1, max_length=300)


class ExportForm(Input):
    # 只有服务端可以创建此种单据，普通草稿 API 不接受该类型。
    kind: str = "data_export"
    previous_id: None = None
    reason: str
    fields: dict


async def request_access(db, ctx, data, key):
    cmd = await begin(db, ctx, "export_access", None, data, key)
    if cmd.result:
        return {"id": cmd.result["id"]}
    scoped = await center.scoped_query(db, ctx, data.filters)
    query = scoped.where(Request.submitted_at.is_not(None), Request.kind != "data_export",
                         await current_scope(db, ctx)).order_by(Request.id).limit(501)
    ids = list(await db.scalars(query))
    if not 1 <= len(ids) <= 500:
        raise HTTPException(422, "请选择 1 至 500 条本人或当前办理的已提交单据")
    filters = data.filters.model_dump(exclude={"limit", "offset"}, exclude_none=True)
    scope = "、".join(f"{k}={v}" for k, v in filters.items() if v) or "全部可见单据"
    form = ExportForm(reason=data.reason, fields={"scope": scope, "records": len(ids)})
    row = await requests.create_row(db, ctx, form)
    route = await requests.route_for(db, row)
    # 服务端保留原单 ID，不持久化导出正文。提交失败时和业务单据一起回滚。
    cmd.result = {"id": row.id, "ids": ids}
    await record_audit(db, ctx.membership, action="office.export.request", resource_type="office_request",
                       resource_id=str(row.id), details={"count": len(ids)})
    await requests.submit(db, ctx, row.id, Submit(version=1, route_token=route["route_token"]), uuid4().hex)
    return {"id": row.id}


def safe_cell(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


async def download(db, ctx, request_id):
    ticket = await requests.load_row(db, ctx, request_id, lock=True)
    if ticket.kind != "data_export" or ticket.applicant_id != ctx.membership.id:
        raise HTTPException(404, "找不到导出申请")
    if not export_open(ticket):
        raise HTTPException(409, "申请尚未通过或已超过 24 小时下载期限")
    cmd = await db.scalar(export_grants(ctx, [ticket.id]).with_for_update())
    if not cmd or not cmd.result.get("ids"):
        raise HTTPException(409, "下载授权已使用或不存在")
    ids = cmd.result["ids"]
    org = ctx.organization_id
    rows = (await db.execute(
        select(Request.number, Request.kind, func.coalesce(LeaveDetail.reason, BusinessDetail.reason))
        .outerjoin(LeaveDetail, (LeaveDetail.organization_id == org) & (LeaveDetail.request_id == Request.id))
        .outerjoin(BusinessDetail, (BusinessDetail.organization_id == org) & (BusinessDetail.request_id == Request.id))
        .where(Request.organization_id == org, Request.id.in_(ids), await current_scope(db, ctx))
        .order_by(Request.id)
    )).all()
    if len(rows) != len(ids):
        raise HTTPException(403, "部分单据已不在当前授权范围，请重新申请")
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["业务编号", "类型", "申请事由"])
    writer.writerows((number, kind, safe_cell(reason)) for number, kind, reason in rows)
    cmd.result = {"id": ticket.id, "used": True}
    await record_audit(db, ctx.membership, action="office.export.download", resource_type="office_request",
                       resource_id=str(ticket.id), details={"count": len(rows)})
    await db.commit()
    return center.csv_response(stream)
