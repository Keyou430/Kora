"""办公通用表单及资源台账模型。"""

from datetime import datetime
from sqlalchemy import (
    JSON,
    DateTime,
    CheckConstraint,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    Index,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.office import OfficeRow, link


class BusinessDetail(OfficeRow, Base):
    __tablename__ = "office_business_details"
    __table_args__ = (
        link("request_id", "office_requests"),
        UniqueConstraint("organization_id", "request_id"),
    )
    request_id: Mapped[int]
    reason: Mapped[str] = mapped_column(String(500))
    fields: Mapped[dict] = mapped_column(JSON, default=dict)


class OfficeAsset(OfficeRow, Base):
    __tablename__ = "office_assets"
    __table_args__ = (UniqueConstraint("organization_id", "id"),)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))


class OfficeBudget(OfficeRow, Base):
    __tablename__ = "office_budgets"
    __table_args__ = (
        UniqueConstraint("organization_id", "category"),
        CheckConstraint("budget_cents >= 0"),
    )
    category: Mapped[str] = mapped_column(String(80))
    budget_cents: Mapped[int]
    reserved_cents: Mapped[int] = mapped_column(default=0)
    spent_cents: Mapped[int] = mapped_column(default=0)


class OfficeAttendance(OfficeRow, Base):
    __tablename__ = "office_attendance"
    membership_id: Mapped[int]
    work_date: Mapped[str] = mapped_column(String(10))
    action: Mapped[str] = mapped_column(String(8))
    clock_time: Mapped[str] = mapped_column(String(5))
    source: Mapped[str] = mapped_column(String(16), default="clock")


class AssetAssignment(OfficeRow, Base):
    __tablename__ = "office_asset_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "asset_id"], ["office_assets.organization_id", "office_assets.id"]
        ),
        ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        UniqueConstraint("organization_id", "request_id"),
        Index(
            "uq_office_asset_occupied",
            "organization_id",
            "asset_id",
            unique=True,
            postgresql_where=text("returned_at IS NULL"),
            sqlite_where=text("returned_at IS NULL"),
        ),
    )
    asset_id: Mapped[int]
    request_id: Mapped[int]
    membership_id: Mapped[int]
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockEvent(OfficeRow, Base):
    """每张验收单为一个批次，库存变化只追加，不改采购原单。"""

    __tablename__ = "office_stock_events"
    __table_args__ = (
        link("request_id", "office_requests"), link("actor_id"),
        CheckConstraint("balance >= 0 AND threshold >= 0 AND returned >= 0"),
        Index("ix_stock_batch", "organization_id", "request_id", "id"),
    )
    request_id: Mapped[int]
    actor_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(300))
    delta: Mapped[int]
    balance: Mapped[int]
    threshold: Mapped[int]
    returned: Mapped[int]


class Course(OfficeRow, Base):
    __tablename__ = "office_courses"
    __table_args__ = (UniqueConstraint("organization_id", "id"),
                      UniqueConstraint("organization_id", "title"), link("author_id"))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(500))
    author_id: Mapped[int]


class TrainingPlan(OfficeRow, Base):
    __tablename__ = "office_training_plans"
    __table_args__ = (link("course_id", "office_courses"), link("author_id"),
                      UniqueConstraint("organization_id", "course_id", "day"),
                      CheckConstraint("capacity > 0"))
    course_id: Mapped[int]
    author_id: Mapped[int]
    day: Mapped[str] = mapped_column(String(10))
    instructor: Mapped[str] = mapped_column(String(80))
    capacity: Mapped[int]
