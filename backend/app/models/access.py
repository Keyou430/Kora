"""组织独立的角色配置和子系统开关，不改写跨组织共享的角色种子。"""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SystemSetting(Base):
    __tablename__ = "system_settings"

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean)


class AccessPolicy(Base):
    __tablename__ = "access_policies"
    __table_args__ = (
        CheckConstraint("scope IN ('ORGANIZATION','DEPARTMENT','SELF','DENY')", name="ck_access_scope"),
        CheckConstraint("revision > 0", name="ck_access_revision"),
    )

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int]


class AccessGrant(Base):
    __tablename__ = "access_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "role_id"],
            ["access_policies.organization_id", "access_policies.role_id"],
            ondelete="CASCADE",
        ),
    )

    organization_id: Mapped[int] = mapped_column(primary_key=True)
    role_id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(ForeignKey("permissions.code"), primary_key=True)
