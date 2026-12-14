"""办公单据。跨表引用使用组织与实体的组合键。"""

from datetime import date, datetime
from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    Index,
    String,
    text,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.entities import TimestampMixin


def link(column, table="organization_memberships"):
    return ForeignKeyConstraint(
        ["organization_id", column], [table + ".organization_id", table + ".id"]
    )


class OfficeRow(TimestampMixin):
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int]


class OfficeRequest(OfficeRow, Base):
    __tablename__ = "office_requests"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "number"),
        link("applicant_id"),
        link("unit_id", "organization_units"),
        link("previous_id", "office_requests"),
        CheckConstraint("status IN ('draft','processing','approved','rejected')"),
        Index("ix_office_applicant", "organization_id", "applicant_id", "created_at", "id"),
    )
    number: Mapped[str] = mapped_column(String(32))
    applicant_id: Mapped[int]
    unit_id: Mapped[int | None]
    previous_id: Mapped[int | None]
    kind: Mapped[str] = mapped_column(String(20), default="leave")
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LeaveDetail(OfficeRow, Base):
    __tablename__ = "office_leave_details"
    __table_args__ = (
        link("request_id", "office_requests"),
        UniqueConstraint("organization_id", "request_id"),
        CheckConstraint("end_date >= start_date"),
    )
    request_id: Mapped[int]
    leave_type: Mapped[str] = mapped_column(String(24))
    start_date: Mapped[date]
    end_date: Mapped[date]
    reason: Mapped[str]


class ApprovalStep(OfficeRow, Base):
    __tablename__ = "office_approval_steps"
    __table_args__ = (
        link("request_id", "office_requests"),
        link("reviewer_id"),
        UniqueConstraint("organization_id", "request_id", "step_order"),
        CheckConstraint("status IN ('waiting','active','approved','rejected','skipped')"),
        Index(
            "uq_active_office_step",
            "organization_id",
            "request_id",
            unique=True,
            postgresql_where=text("status='active'"),
            sqlite_where=text("status='active'"),
        ),
        Index(
            "ix_inbox_reviewer", "organization_id", "reviewer_id", "status", "activated_at", "id"
        ),
    )
    request_id: Mapped[int]
    step_order: Mapped[int]
    reviewer_id: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str | None]
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OfficeMessage(OfficeRow, Base):
    __tablename__ = "office_messages"
    __table_args__ = (
        link("request_id", "office_requests"),
        link("recipient_id"),
        link("flow_run_id", "flow_runs"),
        CheckConstraint("(request_id IS NULL) <> (flow_run_id IS NULL)", name="ck_message_target"),
        UniqueConstraint("organization_id", "recipient_id", "event_key"),
        Index("ix_office_member_read", "organization_id", "recipient_id", "read_at"),
    )
    recipient_id: Mapped[int]
    event_key: Mapped[str] = mapped_column(String(100))
    request_id: Mapped[int | None]
    flow_run_id: Mapped[int | None]
    summary: Mapped[str]
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OfficeCommand(OfficeRow, Base):
    __tablename__ = "office_commands"
    __table_args__ = (
        link("actor_id"),
        UniqueConstraint("organization_id", "actor_id", "action", "idempotency_key"),
    )
    actor_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(32))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    payload_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict | None] = mapped_column(JSON)


class OfficeSetting(Base, TimestampMixin):
    """组织级办公配置；审批层数在新申请创建时读取。"""

    __tablename__ = "office_settings"
    __table_args__ = (CheckConstraint("approval_levels IN (1, 2)"),)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    approval_levels: Mapped[int] = mapped_column(default=1)
