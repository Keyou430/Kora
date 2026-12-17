"""按已验收采购批次记录库存流水。"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0035"
down_revision = "20261216_0034"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "office_stock_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        *[sa.Column(name, sa.Integer, nullable=False) for name in (
            "organization_id", "request_id", "actor_id", "delta", "balance", "threshold", "returned"
        )],
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "request_id"],
                                ["office_requests.organization_id", "office_requests.id"]),
        sa.ForeignKeyConstraint(["organization_id", "actor_id"],
                                ["organization_memberships.organization_id", "organization_memberships.id"]),
        sa.CheckConstraint("balance >= 0 AND threshold >= 0 AND returned >= 0"),
    )
    op.create_index("ix_stock_batch", "office_stock_events", ["organization_id", "request_id", "id"])


def downgrade():
    op.drop_table("office_stock_events")
