"""统一办公业务明细和台账
Revision ID: 20261214_0028
Revises: 20261214_0027
"""

from alembic import op
import sqlalchemy as sa

revision = "20261214_0028"
down_revision = "20261214_0027"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "office_business_details",
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.UniqueConstraint("organization_id", "request_id"),
    )
    op.create_table(
        "office_assets",
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_table(
        "office_budgets",
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("budget_cents", sa.Integer(), nullable=False),
        sa.Column("reserved_cents", sa.Integer(), nullable=False),
        sa.Column("spent_cents", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("budget_cents >= 0"),
        sa.UniqueConstraint("organization_id", "category"),
    )
    op.create_table(
        "office_attendance",
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("work_date", sa.String(10), nullable=False),
        sa.Column("action", sa.String(8), nullable=False),
        sa.Column("clock_time", sa.String(5), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_table(
        "office_asset_assignments",
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "asset_id"], ["office_assets.organization_id", "office_assets.id"]
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["office_requests.organization_id", "office_requests.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
        ),
        sa.UniqueConstraint("organization_id", "request_id"),
    )
    op.create_index(
        "uq_office_asset_occupied",
        "office_asset_assignments",
        ["organization_id", "asset_id"],
        unique=True,
        postgresql_where=sa.text("returned_at IS NULL"),
        sqlite_where=sa.text("returned_at IS NULL"),
    )


def downgrade():
    op.drop_index("uq_office_asset_occupied", table_name="office_asset_assignments")
    op.drop_table("office_asset_assignments")
    op.drop_table("office_attendance")
    op.drop_table("office_budgets")
    op.drop_table("office_assets")
    op.drop_table("office_business_details")
