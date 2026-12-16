"""子系统的当前同步版本与归属成员明确的业务记录。"""

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ConnectorState(Base):
    __tablename__ = "connector_states"
    __table_args__ = (CheckConstraint("version > 0", name="ck_connector_version"),)

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))


class ConnectorRecord(Base):
    __tablename__ = "connector_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "code"],
            ["connector_states.organization_id", "connector_states.code"], ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
        Index("ix_connector_owner", "organization_id", "code", "membership_id"),
    )

    organization_id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    external_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    membership_id: Mapped[int]
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(64))
