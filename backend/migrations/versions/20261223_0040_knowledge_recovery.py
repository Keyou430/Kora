"""知识文件上传去重及索引任务领取租期。"""
from alembic import op
import sqlalchemy as sa

revision = "20261223_0040"
down_revision = "20261222_0039"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("knowledge_entries", sa.Column("upload_id", sa.String(36)))
    op.create_index("uq_knowledge_upload", "knowledge_entries",
                    ["organization_id", "user_id", "upload_id"], unique=True)
    op.add_column("knowledge_ingestion_jobs", sa.Column("claim_token", sa.String(32)))
    op.add_column("knowledge_ingestion_jobs", sa.Column("lease_until", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("knowledge_ingestion_jobs", "lease_until")
    op.drop_column("knowledge_ingestion_jobs", "claim_token")
    op.drop_index("uq_knowledge_upload", table_name="knowledge_entries")
    op.drop_column("knowledge_entries", "upload_id")
