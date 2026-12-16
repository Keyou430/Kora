"""办公消息模板与发送回执索引。"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0037"
down_revision = "20261216_0036"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "office_notification_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "name"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.ForeignKeyConstraint(
            ["organization_id", "author_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "office_notification_receipts",
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.Integer(), primary_key=True),
        sa.Column("sender_id", sa.Integer(), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), primary_key=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "message_id", "sender_id", "recipient_id"),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["office_messages.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "sender_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_id"],
            ["organization_memberships.organization_id", "organization_memberships.id"],
            ondelete="CASCADE",
        ),
    )


def downgrade():
    op.drop_table("office_notification_receipts")
    op.drop_table("office_notification_templates")
