"""按入库单核算可用量，流水和审计同事务提交。"""

from typing import Literal

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import func, select

from app.models import OfficeRequest as Request
from app.models.office_business import BusinessDetail, StockEvent as Event
from app.models.office_operations import OfficeStockTransfer
from app.models.office_flow import FlowRun
from app.schemas.office import Input
from app.services.office_center import run_link
from app.services.office_commands import begin, finish


class Movement(Input):
    request_id: int = Field(strict=True, gt=0)
    action: Literal["issue", "return", "count", "threshold"]
    quantity: int = Field(strict=True, ge=0, le=1000000)
    expected: int | None = Field(None, strict=True, ge=0)
    reason: str = Field(min_length=1, max_length=300)


def receipts(org):
    return (select(Request.id, BusinessDetail.fields).select_from(Request)
            .join(BusinessDetail, (BusinessDetail.request_id == Request.id)
                  & (BusinessDetail.organization_id == org))
            .join(FlowRun, run_link(org))
            .where(Request.organization_id == org, Request.kind == "purchase",
                   FlowRun.status == "completed", BusinessDetail.fields["received_at"].as_string().is_not(None)))


def batch(request_id, fields, event):
    available = event.balance if event else fields["quantity"]
    threshold = event.threshold if event else 0
    return {"request_id": request_id, "order": fields["order_number"], "item": fields["item"],
            "unit": fields["unit"], "received": fields["quantity"], "available": available,
            "threshold": threshold, "low": available <= threshold, "returned": event.returned if event else 0,
            "supplier_id": fields.get("supplier_id"), "supplier": fields.get("supplier")}


async def batches(db, org):
    latest = select(func.max(Event.id)).where(
        Event.organization_id == org, Event.request_id == Request.id
    ).correlate(Request).scalar_subquery()
    query = receipts(org).add_columns(Event).outerjoin(Event, Event.id == latest).order_by(Request.id.desc())
    return {"items": [batch(*row) for row in await db.execute(query)]}


async def receipt(db, org, request_id, *, lock=False):
    query = receipts(org).where(Request.id == request_id)
    row = (await db.execute(query.with_for_update(of=Request) if lock else query)).one_or_none()
    if not row:
        raise HTTPException(404, "找不到已验收的采购单")
    return row.fields


def movements(org, request_id):
    return select(Event).filter_by(organization_id=org, request_id=request_id).order_by(Event.id.desc())


async def location_balances(db, org, request_id, available):
    """按批次调拨流水计算库位账；首次调拨指定原库位。"""
    transfers = list(await db.scalars(select(OfficeStockTransfer).where(
        OfficeStockTransfer.organization_id == org, OfficeStockTransfer.request_id == request_id
    ).order_by(OfficeStockTransfer.id)))
    if not transfers:
        return None
    origin = transfers[0].source_location_id
    balances = {origin: available}
    for transfer in transfers:
        balances[transfer.source_location_id] = balances.get(transfer.source_location_id, 0) - transfer.quantity
        balances[transfer.target_location_id] = balances.get(transfer.target_location_id, 0) + transfer.quantity
    return balances


async def history(db, org, request_id):
    fields = await receipt(db, org, request_id)
    events = await db.scalars(movements(org, request_id))
    rows = [{"id": e.id, "action": e.action, "reason": e.reason, "actor_id": e.actor_id, "delta": e.delta,
             "balance": e.balance, "threshold": e.threshold, "at": e.created_at} for e in events]
    rows.append({"id": 0, "action": "receive", "reason": fields["receipt"], "delta": fields["quantity"],
                 "balance": fields["quantity"], "at": fields["received_at"]})
    return {"items": rows}


def apply_change(current, data):
    before = current["available"]
    returned = current["returned"]
    threshold = current["threshold"]
    balance = before
    if data.action == "count":
        if data.expected != before:
            raise HTTPException(409, "盘点基数已变化，请刷新后复核")
        balance = data.quantity
    elif data.action == "threshold":
        threshold = data.quantity
    else:
        if not data.quantity:
            raise HTTPException(422, "出库或退货数量必须大于零")
        balance -= data.quantity
        if data.action == "return":
            returned += data.quantity
    if balance < 0 or returned > current["received"]:
        raise HTTPException(409, "库存不足或退货数量超过原始入库数量")
    return {"delta": balance - before, "balance": balance, "threshold": threshold, "returned": returned}


async def record(db, ctx, data, key):
    org = ctx.organization_id
    cmd = await begin(db, ctx, "stock", data.request_id, data, key)
    if cmd.result:
        return cmd.result
    # 锁住已办结的原始入库单，再读取末笔流水。首笔出库也有可串行化的锁定对象。
    fields = await receipt(db, org, data.request_id, lock=True)
    last = await db.scalar(movements(org, data.request_id).limit(1))
    current = batch(data.request_id, fields, last)
    changes = apply_change(current, data)
    if data.action in ("issue", "return", "count"):
        locations = await location_balances(db, org, data.request_id, changes["balance"])
        if locations and any(balance < 0 for balance in locations.values()):
            raise HTTPException(409, "该库存操作会使原库位余额不足，请先将其它库位库存调回首次调出库位")
    event = Event(organization_id=org, actor_id=ctx.membership.id, request_id=data.request_id,
                  action=data.action, reason=data.reason, **changes)
    db.add(event)
    await db.flush()
    result = dict(id=data.request_id, **batch(data.request_id, fields, event))
    return await finish(db, ctx, cmd, result, {"event_id": event.id, "action": data.action, **changes})
