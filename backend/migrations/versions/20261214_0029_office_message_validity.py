"""撤回失效的审批消息，复用现有 notification_outbox 投递表。"""

from alembic import op
import sqlalchemy as sa

revision = "20261214_0029"
down_revision = "20261214_0028"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("office_messages", sa.Column("superseded_at", sa.DateTime(timezone=True)))
    # 旧的改派消息没有单独标志。仅撤回既非申请人也已不在步骤中的接收者的消息。
    op.execute("""
        UPDATE office_messages
           SET superseded_at = CURRENT_TIMESTAMP, read_at = COALESCE(read_at, CURRENT_TIMESTAMP)
         WHERE NOT EXISTS (
             SELECT 1 FROM office_requests r WHERE r.id=office_messages.request_id
             AND r.organization_id=office_messages.organization_id
             AND r.applicant_id=office_messages.recipient_id
         ) AND NOT EXISTS (
             SELECT 1 FROM office_approval_steps s WHERE s.request_id=office_messages.request_id
             AND s.organization_id=office_messages.organization_id
             AND s.reviewer_id=office_messages.recipient_id
         )
    """)
    op.create_index(
        "ix_office_member_read", "office_messages", ["organization_id", "recipient_id", "read_at"]
    )


def downgrade():
    op.drop_index("ix_office_member_read", table_name="office_messages")
    op.drop_column("office_messages", "superseded_at")
