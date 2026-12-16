"""办公通知模板及发送人与收件人的组织内关联。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.office import OfficeRow


class OfficeNotificationTemplate(OfficeRow, Base):
    __tablename__ = "office_notification_templates"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "author_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("organization_id", "name"),
        UniqueConstraint("organization_id", "id"),
    )

    author_id: Mapped[int]
    name: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)


class OfficeNotificationReceipt(Base):
    __tablename__ = "office_notification_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["message_id"],
            ["office_messages.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "sender_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("organization_id", "message_id", "sender_id", "recipient_id"),
    )

    organization_id: Mapped[int]
    message_id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(primary_key=True)
    recipient_id: Mapped[int] = mapped_column(primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
