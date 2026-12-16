"""采购供应商、组织库位与按采购批次记录的库存调拨。"""

from sqlalchemy import Boolean, CheckConstraint, ForeignKeyConstraint, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.office import OfficeRow, link


class OfficeSupplier(OfficeRow, Base):
    __tablename__ = "office_suppliers"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    name: Mapped[str] = mapped_column(String(120))
    contact_name: Mapped[str | None] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class OfficeStockLocation(OfficeRow, Base):
    __tablename__ = "office_stock_locations"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "code"),
        ForeignKeyConstraint(["organization_id", "unit_id"], ["organization_units.organization_id", "organization_units.id"]),
    )

    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    unit_id: Mapped[int | None]
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class OfficeStockTransfer(OfficeRow, Base):
    __tablename__ = "office_stock_transfers"
    __table_args__ = (
        link("request_id", "office_requests"),
        link("actor_id"),
        ForeignKeyConstraint(["organization_id", "source_location_id"], ["office_stock_locations.organization_id", "office_stock_locations.id"]),
        ForeignKeyConstraint(["organization_id", "target_location_id"], ["office_stock_locations.organization_id", "office_stock_locations.id"]),
        CheckConstraint("quantity > 0"),
        CheckConstraint("source_location_id != target_location_id"),
        Index("ix_office_stock_transfer_batch", "organization_id", "request_id", "id"),
    )

    request_id: Mapped[int]
    actor_id: Mapped[int]
    source_location_id: Mapped[int]
    target_location_id: Mapped[int]
    quantity: Mapped[int]
    reason: Mapped[str] = mapped_column(String(300))
