"""培训、员工关怀与采购的后续节点，复用公共流程的领取、版本锁和审计。"""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import OfficeRequest
from app.models.office_business import BusinessDetail
from app.models.office_flow import FlowRun
from app.services.office_center import run_link


def record_action(row, action, fields, data):
    now = datetime.now(UTC)
    today = (now + timedelta(hours=8)).date().isoformat()
    if action in ("checkin", "feedback") and today < fields["date"]:
        raise HTTPException(409, "尚未到活动日期")
    if action != "checkin" and not data.comment.strip():
        raise HTTPException(422, "请填写办理记录")
    if action == "checkin":
        fields["checked_in_at"] = now.isoformat()
    elif action == "assess":
        if data.score is None:
            raise HTTPException(422, "请填写考核成绩")
        fields.update(score=data.score, assessment=data.comment)
    elif action == "feedback":
        fields["feedback"] = data.comment
    elif action == "quote":
        if data.price_cents is None:
            raise HTTPException(422, "请输入询价单价")
        fields.update(supplier=data.comment, price_cents=data.price_cents,
                      total_cents=fields["quantity"] * data.price_cents)
    elif action == "order":
        fields.update(order_number="PO-" + row.number, order_note=data.comment)
    elif action == "receive":
        fields.update(received_at=now.isoformat(), receipt=data.comment)


async def inventory(db, org):
    # 一个办结流程只对应一条入库记录，重复确认或同一订单的历史任务不会重复计数。
    fields = BusinessDetail.fields
    item, unit = fields["item"].as_string(), fields["unit"].as_string()
    stmt = (
        select(item.label("item"), unit.label("unit"),
               func.sum(fields["quantity"].as_integer()).label("quantity"))
        .select_from(OfficeRequest)
        .join(BusinessDetail, (BusinessDetail.request_id == OfficeRequest.id)
              & (BusinessDetail.organization_id == org))
        .join(FlowRun, run_link(org))
        .where(OfficeRequest.organization_id == org, OfficeRequest.kind == "purchase",
               FlowRun.status == "completed", fields["received_at"].as_string().is_not(None))
        .group_by(item, unit).order_by(item, unit)
    )
    return {"items": [dict(row) for row in (await db.execute(stmt)).mappings()]}
