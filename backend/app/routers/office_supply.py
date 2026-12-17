"""供应商目录与按验收批次进行的组织内库存调拨。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import OrganizationContext, has_permission, require_permission
from app.database import get_db
from app.models import OrganizationUnit
from app.models.office_business import BusinessDetail
from app.models.office_operations import OfficeSupplier, OfficeStockLocation, OfficeStockTransfer
from app.routers.portal import require_internal_member
from app.schemas.office import Input
from app.services.office_commands import begin, finish
from app.services.office_stock import batch, location_balances, movements, receipt

router = APIRouter(prefix="/api/office/supply", tags=["Office Supply"],
                   dependencies=[Depends(require_internal_member)])
DB = Annotated[AsyncSession, Depends(get_db)]
Apply = Annotated[OrganizationContext, Depends(require_permission("office:apply"))]
Admin = Annotated[OrganizationContext, Depends(require_permission("org:admin"))]


class SupplierInput(Input):
    name: str = Field(min_length=1, max_length=120)
    contact_name: str | None = Field(None, max_length=80)
    phone: str | None = Field(None, max_length=40)
    email: str | None = Field(None, max_length=254)
    address: str | None = Field(None, max_length=300)


class LocationInput(Input):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    unit_id: int | None = Field(None, strict=True, gt=0)


class TransferInput(Input):
    request_id: int = Field(strict=True, gt=0)
    source_location_id: int = Field(strict=True, gt=0)
    target_location_id: int = Field(strict=True, gt=0)
    quantity: int = Field(strict=True, gt=0, le=1000000)
    reason: str = Field(min_length=1, max_length=300)


class PurchaseSupplierInput(Input):
    request_id: int = Field(strict=True, gt=0)
    supplier_id: int = Field(strict=True, gt=0)


def _supplier(row, details):
    result = {"id": row.id, "name": row.name}
    if details:
        result.update(is_active=row.is_active, contact_name=row.contact_name,
                      phone=row.phone, email=row.email, address=row.address)
    return result


@router.get("/suppliers")
async def suppliers(db: DB, ctx: Apply):
    rows = await db.scalars(select(OfficeSupplier).where(
        OfficeSupplier.organization_id == ctx.organization_id
    ).order_by(OfficeSupplier.name))
    admin = has_permission(ctx.membership, "org:admin")
    return {"items": [_supplier(row, admin) for row in rows]}


@router.post("/suppliers", status_code=201, responses={
    409: {"description": "供应商名称重复"},
})
async def add_supplier(db: DB, ctx: Admin, data: SupplierInput,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")]):
    cmd = await begin(db, ctx, "supplier_create", None, data, key)
    if cmd.result:
        return cmd.result
    row = await db.scalar(select(OfficeSupplier).where(
        OfficeSupplier.organization_id == ctx.organization_id, OfficeSupplier.name == data.name
    ).with_for_update())
    if row:
        raise HTTPException(409, "供应商名称已存在")
    row = OfficeSupplier(organization_id=ctx.organization_id, **data.model_dump())
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "供应商名称已存在") from exc
    return await finish(db, ctx, cmd, _supplier(row, True), {"created": True})


@router.get("/locations")
async def locations(db: DB, ctx: Apply):
    rows = await db.execute(select(OfficeStockLocation.id, OfficeStockLocation.code,
                                   OfficeStockLocation.name, OfficeStockLocation.unit_id)
                            .where(OfficeStockLocation.organization_id == ctx.organization_id,
                                   OfficeStockLocation.is_active.is_(True))
                            .order_by(OfficeStockLocation.id))
    return {"items": [{"id": r.id, "code": r.code, "name": r.name, "unit_id": r.unit_id} for r in rows]}


@router.post("/purchases/supplier", responses={
    404: {"description": "采购单或供应商不可用"},
})
async def link_purchase_supplier(db: DB, ctx: Admin, data: PurchaseSupplierInput,
                                 key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")]):
    cmd = await begin(db, ctx, "purchase_supplier_link", data.request_id, data, key)
    if cmd.result:
        return cmd.result
    fields = await receipt(db, ctx.organization_id, data.request_id, lock=True)
    supplier = await db.scalar(select(OfficeSupplier).where(
        OfficeSupplier.organization_id == ctx.organization_id, OfficeSupplier.id == data.supplier_id,
        OfficeSupplier.is_active.is_(True),
    ))
    if not supplier:
        raise HTTPException(404, "找不到当前组织内的有效供应商")
    detail = await db.scalar(select(BusinessDetail).where(
        BusinessDetail.organization_id == ctx.organization_id, BusinessDetail.request_id == data.request_id
    ).with_for_update())
    detail.fields = {**fields, "supplier_id": supplier.id, "supplier": supplier.name}
    return await finish(db, ctx, cmd, {"id": data.request_id, "request_id": data.request_id,
        "supplier_id": supplier.id, "supplier": supplier.name}, {"supplier_id": supplier.id})


@router.post("/locations", status_code=201, responses={
    404: {"description": "部门不可用"},
    409: {"description": "库位编码重复"},
})
async def add_location(db: DB, ctx: Admin, data: LocationInput,
                       key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")]):
    cmd = await begin(db, ctx, "stock_location_create", None, data, key)
    if cmd.result:
        return cmd.result
    if await db.scalar(select(OfficeStockLocation.id).where(
        OfficeStockLocation.organization_id == ctx.organization_id, OfficeStockLocation.code == data.code
    )):
        raise HTTPException(409, "库位编码已存在")
    if data.unit_id is not None and not await db.scalar(select(OrganizationUnit.id).where(
        OrganizationUnit.organization_id == ctx.organization_id,
        OrganizationUnit.id == data.unit_id, OrganizationUnit.is_active.is_(True)
    )):
        raise HTTPException(404, "部门不存在")
    row = OfficeStockLocation(organization_id=ctx.organization_id, **data.model_dump())
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "库位编码已存在") from exc
    return await finish(db, ctx, cmd, {"id": row.id, "code": row.code, "name": row.name, "unit_id": row.unit_id})


async def _batch_state(db, org, request_id, lock=False):
    fields = await receipt(db, org, request_id, lock=lock)
    latest = await db.scalar(movements(org, request_id).limit(1))
    return batch(request_id, fields, latest)


@router.get("/batches/{request_id}/locations")
async def batch_locations(db: DB, ctx: Admin, request_id: int):
    current = await _batch_state(db, ctx.organization_id, request_id)
    balances = await location_balances(db, ctx.organization_id, request_id, current["available"])
    rows = await db.execute(select(OfficeStockLocation.id, OfficeStockLocation.code, OfficeStockLocation.name)
                            .where(OfficeStockLocation.organization_id == ctx.organization_id,
                                   OfficeStockLocation.is_active.is_(True))
                            .order_by(OfficeStockLocation.id))
    origin = None
    if balances is not None:
        origin = await db.scalar(select(OfficeStockTransfer.source_location_id).where(
            OfficeStockTransfer.organization_id == ctx.organization_id,
            OfficeStockTransfer.request_id == request_id,
        ).order_by(OfficeStockTransfer.id).limit(1))
    needs_return = bool(balances and any(balance < 0 for balance in balances.values()))
    return {"initialized": balances is not None, "needs_return": needs_return,
            "return_to_location_id": origin,
            "unassigned_available": current["available"] if balances is None else 0,
            "items": [{"location_id": r.id, "code": r.code, "name": r.name,
                       "available": 0 if balances is None else max(0, balances.get(r.id, 0))} for r in rows]}


@router.post("/transfers", status_code=201, responses={
    404: {"description": "批次或库位不可用"},
    409: {"description": "调出库位余额不足或需调回原库位"},
    422: {"description": "调出和调入库位必须不同"},
})
async def transfer(db: DB, ctx: Admin,
                   data: TransferInput,
                   key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$")]):
    cmd = await begin(db, ctx, "stock_transfer", data.request_id, data, key)
    if cmd.result:
        return cmd.result
    org = ctx.organization_id
    if data.source_location_id == data.target_location_id:
        raise HTTPException(422, "调出与调入库位必须不同")
    locs = await db.scalars(select(OfficeStockLocation).where(
        OfficeStockLocation.organization_id == org,
        OfficeStockLocation.id.in_([data.source_location_id, data.target_location_id]),
        OfficeStockLocation.is_active.is_(True),
    ).with_for_update())
    if len(list(locs)) != 2:
        raise HTTPException(404, "找不到当前组织内的有效库位")
    current = await _batch_state(db, org, data.request_id, lock=True)
    balances = await location_balances(db, org, data.request_id, current["available"])
    origin = None
    deficit = 0
    if balances is not None:
        origin = await db.scalar(select(OfficeStockTransfer.source_location_id).where(
            OfficeStockTransfer.organization_id == org, OfficeStockTransfer.request_id == data.request_id
        ).order_by(OfficeStockTransfer.id).limit(1))
        deficit = sum(-balance for balance in balances.values() if balance < 0)
    if deficit and (data.target_location_id != origin or data.source_location_id == origin):
        raise HTTPException(409, "当前批次总库存低于其它库位账面数，请先将其它库位库存调回首次调出库位")
    source = current["available"] if balances is None else max(0, balances.get(data.source_location_id, 0))
    if source < data.quantity:
        raise HTTPException(409, "来源库位库存不足，请刷新后重试")
    row = OfficeStockTransfer(organization_id=org, actor_id=ctx.membership.id,
                              request_id=data.request_id, source_location_id=data.source_location_id,
                              target_location_id=data.target_location_id, quantity=data.quantity,
                              reason=data.reason)
    db.add(row)
    await db.flush()
    after = await location_balances(db, org, data.request_id, current["available"])
    return await finish(db, ctx, cmd, {"id": row.id, "request_id": data.request_id,
        "source_location_id": data.source_location_id, "target_location_id": data.target_location_id,
        "quantity": data.quantity, "source_balance": source - data.quantity,
        "target_balance": max(0, after[data.target_location_id]),
        "available": current["available"], "reason": row.reason}, {"transfer_id": row.id, "quantity": row.quantity})


@router.get("/transfers")
async def transfer_history(db: DB, ctx: Admin):
    stmt = (select(OfficeStockTransfer, BusinessDetail.fields)
            .join(BusinessDetail, (BusinessDetail.request_id == OfficeStockTransfer.request_id)
                  & (BusinessDetail.organization_id == ctx.organization_id))
            .where(OfficeStockTransfer.organization_id == ctx.organization_id)
            .order_by(OfficeStockTransfer.id.desc()).limit(100))
    rows = await db.execute(stmt)
    return {"items": [{"id": t.id, "request_id": t.request_id, "item": fields["item"], "unit": fields["unit"],
        "quantity": t.quantity, "source_location_id": t.source_location_id,
        "target_location_id": t.target_location_id, "reason": t.reason, "at": t.created_at}
        for t, fields in rows]}
