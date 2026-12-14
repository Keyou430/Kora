"""组织内流程版本、业务实例、各轮成员任务。"""

from datetime import datetime
from sqlalchemy import JSON, DateTime, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.office import OfficeRow, link


class FlowTemplate(OfficeRow, Base):
    __tablename__ = "flow_templates"
    __table_args__ = (UniqueConstraint("organization_id", "kind", "unit_id", "revision"),)
    kind: Mapped[str] = mapped_column(String(32))
    unit_id: Mapped[int]
    revision: Mapped[int]
    state: Mapped[str] = mapped_column(String(16))
    nodes: Mapped[list] = mapped_column(JSON)
    author_id: Mapped[int]
    reason: Mapped[str] = mapped_column(String(300))


class FlowRun(OfficeRow, Base):
    __tablename__ = "flow_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "kind", "resource_id", "resource_version"),
        UniqueConstraint("organization_id", "id"),
        link("applicant_id"),
    )
    kind: Mapped[str] = mapped_column(String(32))
    resource_id: Mapped[int]
    resource_version: Mapped[int] = mapped_column(default=1)
    applicant_id: Mapped[int]
    template_id: Mapped[int]
    revision: Mapped[int]
    nodes: Mapped[list] = mapped_column(JSON)
    cursor: Mapped[int] = mapped_column(default=0)
    cycle: Mapped[int] = mapped_column(default=1)
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(16), default="active")


class FlowTask(OfficeRow, Base):
    __tablename__ = "flow_tasks"
    __table_args__ = (
        link("run_id", "flow_runs"),
        link("member_id"),
        UniqueConstraint("run_id", "cycle", "position", "member_id"),
        Index("ix_flow_member", "organization_id", "member_id", "state"),
    )
    run_id: Mapped[int]
    position: Mapped[int]
    cycle: Mapped[int]
    member_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str] = mapped_column(String(500), default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
