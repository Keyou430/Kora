"""office

Revision ID: 20261213_0026
Revises: 20260831_0025
Create Date: 2026-12-13 22:14:58.666930
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261213_0026"
down_revision: Union[str, None] = "20260831_0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 保留已有权限分配，仅为内置角色补齐本次新增的办公权限。
    bind = op.get_bind()
    for code, description in (
        ("office:apply", "Create personal office requests"),
        ("office:review", "Review assigned office steps"),
        ("office:reassign", "Reassign blocked office steps"),
    ):
        bind.execute(
            sa.text(
                "INSERT INTO permissions(code, description) VALUES (:code,:description) "
                "ON CONFLICT(code) DO NOTHING"
            ),
            dict(code=code, description=description),
        )
        bind.execute(
            sa.text(
                "INSERT INTO role_permissions(role_id,permission_id) "
                "SELECT r.id,p.id FROM roles r CROSS JOIN permissions p WHERE p.code=:code "
                "AND (r.name='admin' OR (r.name IN ('user','manager') AND :limited=0)) "
                "ON CONFLICT(role_id,permission_id) DO NOTHING"
            ),
            dict(code=code, limited=int(code == "office:reassign")),
        )
    op.create_table(
        "office_commands",
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "actor_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "actor_id", "action", "idempotency_key"),
    )
    op.create_table(
        "office_requests",
        sa.Column("number", sa.String(length=32), nullable=False),
        sa.Column("applicant_id", sa.Integer(), nullable=False),
        sa.Column("unit_id", sa.Integer(), nullable=True),
        sa.Column("previous_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('draft','processing','approved','rejected')"),
        sa.ForeignKeyConstraint(
            ["organization_id", "applicant_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "previous_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "unit_id"],
            ["organization_units.organization_id", "organization_units.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "number"),
    )
    op.create_index(
        "ix_office_applicant",
        "office_requests",
        ["organization_id", "applicant_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "office_approval_steps",
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.String(), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('waiting','active','approved','rejected','skipped')"),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "reviewer_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "request_id", "step_order"),
    )
    op.create_index(
        "ix_inbox_reviewer",
        "office_approval_steps",
        ["organization_id", "reviewer_id", "status", "activated_at", "id"],
        unique=False,
    )
    op.create_index(
        "uq_active_office_step",
        "office_approval_steps",
        ["organization_id", "request_id"],
        unique=True,
        postgresql_where=sa.text("status='active'"),
        sqlite_where=sa.text("status='active'"),
    )
    op.create_table(
        "office_leave_details",
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("leave_type", sa.String(length=24), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_date >= start_date"),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "request_id"),
    )
    op.create_table(
        "office_messages",
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("event_key", sa.String(length=100), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("summary", sa.String(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "recipient_id", "event_key"),
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    bind = op.get_bind()
    for code in ("office:apply", "office:review", "office:reassign"):
        bind.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN (SELECT id FROM permissions WHERE code=:code)"
            ),
            dict(code=code),
        )
        bind.execute(sa.text("DELETE FROM permissions WHERE code=:code"), dict(code=code))
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_table("office_messages")
    op.drop_table("office_leave_details")
    op.drop_index(
        "uq_active_office_step",
        table_name="office_approval_steps",
        postgresql_where=sa.text("status='active'"),
        sqlite_where=sa.text("status='active'"),
    )
    op.drop_index("ix_inbox_reviewer", table_name="office_approval_steps")
    op.drop_table("office_approval_steps")
    op.drop_index("ix_office_applicant", table_name="office_requests")
    op.drop_table("office_requests")
    op.drop_table("office_commands")
    # ### end Alembic commands ###
