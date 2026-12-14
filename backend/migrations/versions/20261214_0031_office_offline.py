"""离线适配受控附件和设备来源事件。"""

from alembic import op
import sqlalchemy as sa

revision = "20261214_0031"
down_revision = "20261214_0030"
branch_labels = None
depends_on = None


def _base():
    return [
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade():
    op.create_table(
        "office_controlled_attachments",
        sa.Column("request_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_ref", sa.String(500), nullable=False),
        *_base(),
        sa.ForeignKeyConstraint(["organization_id", "request_id"], ["office_requests.organization_id", "office_requests.id"]),
        sa.UniqueConstraint("organization_id", "request_id", "version"),
    )
    op.create_table(
        "office_clock_events",
        sa.Column("membership_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(100), nullable=False),
        sa.Column("source_event_id", sa.String(150), nullable=False),
        sa.Column("occurred_at", sa.String(40), nullable=False),
        *_base(),
        sa.ForeignKeyConstraint(["organization_id", "membership_id"], ["organization_memberships.organization_id", "organization_memberships.id"]),
        sa.UniqueConstraint("organization_id", "device_id", "source_event_id"),
    )
    op.create_index("ix_office_clock_membership", "office_clock_events", ["organization_id", "membership_id"])


def downgrade():
    op.drop_index("ix_office_clock_membership", table_name="office_clock_events")
    op.drop_table("office_clock_events")
    op.drop_table("office_controlled_attachments")
