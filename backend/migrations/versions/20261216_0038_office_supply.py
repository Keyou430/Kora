"""供应商目录、组织库位与库存调拨。"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0038"
down_revision = "20261216_0037"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "office_suppliers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("contact_name", sa.String(80)),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(254)),
        sa.Column("address", sa.String(300)),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "name"),
    )
    op.create_table(
        "office_stock_locations",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("unit_id", sa.Integer),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id", "unit_id"], ["organization_units.organization_id", "organization_units.id"]),
        sa.UniqueConstraint("organization_id", "code"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_table(
        "office_stock_transfers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("request_id", sa.Integer, nullable=False),
        sa.Column("actor_id", sa.Integer, nullable=False),
        sa.Column("source_location_id", sa.Integer, nullable=False),
        sa.Column("target_location_id", sa.Integer, nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id", "request_id"], ["office_requests.organization_id", "office_requests.id"]),
        sa.ForeignKeyConstraint(["organization_id", "actor_id"], ["organization_memberships.organization_id", "organization_memberships.id"]),
        sa.ForeignKeyConstraint(["organization_id", "source_location_id"], ["office_stock_locations.organization_id", "office_stock_locations.id"]),
        sa.ForeignKeyConstraint(["organization_id", "target_location_id"], ["office_stock_locations.organization_id", "office_stock_locations.id"]),
        sa.CheckConstraint("quantity > 0"),
        sa.CheckConstraint("source_location_id != target_location_id"),
    )
    op.create_index("ix_office_stock_transfer_batch", "office_stock_transfers", ["organization_id", "request_id", "id"])


def downgrade():
    op.drop_table("office_stock_transfers")
    op.drop_table("office_stock_locations")
    op.drop_table("office_suppliers")
