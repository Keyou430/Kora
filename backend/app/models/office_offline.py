"""离线业务适配使用的受控附件与设备事件引用。"""

from sqlalchemy import ForeignKeyConstraint, String, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.office import OfficeRow, link


class OfficeControlledAttachment(OfficeRow, Base):
    __tablename__ = "office_controlled_attachments"
    __table_args__ = (
        link("request_id", "office_requests"),
        UniqueConstraint("organization_id", "request_id", "version"),
    )
    request_id: Mapped[int]
    version: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_ref: Mapped[str] = mapped_column(String(500))


class OfficeClockEvent(OfficeRow, Base):
    __tablename__ = "office_clock_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        UniqueConstraint("organization_id", "device_id", "source_event_id"),
        Index("ix_office_clock_membership", "organization_id", "membership_id"),
    )
    membership_id: Mapped[int]
    device_id: Mapped[str] = mapped_column(String(100))
    source_event_id: Mapped[str] = mapped_column(String(150))
    occurred_at: Mapped[str] = mapped_column(String(40))
