"""按组织、系统隔离的连接器快照。"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0034"
down_revision = "20261215_0033"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "connector_states",
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_connector_version"),
    )
    op.create_table(
        "connector_records",
        sa.Column("organization_id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("external_id", sa.String(96), primary_key=True),
        sa.Column("membership_id", sa.Integer, nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("status", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "code"],
            ["connector_states.organization_id", "connector_states.code"], ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "membership_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_connector_owner", "connector_records", ["organization_id", "code", "membership_id"])


def downgrade():
    if op.get_bind().scalar(sa.select(sa.literal(1)).select_from(sa.table("connector_states")).limit(1)):
        raise RuntimeError("请先迁出同步状态和业务记录，再执行降级")
    op.drop_table("connector_records")
    op.drop_table("connector_states")
