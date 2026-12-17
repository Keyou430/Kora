"""站内待办和催办可绑定办公申请或项目、报告的流程实例。"""

from alembic import op
import sqlalchemy as sa

revision = "20261214_0032"
down_revision = "20261214_0031"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("office_messages") as batch:
        batch.alter_column("request_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("flow_run_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_message_flow",
            "flow_runs",
            ["organization_id", "flow_run_id"],
            ["organization_id", "id"],
        )
        batch.create_check_constraint(
            "ck_message_target", "(request_id IS NULL) <> (flow_run_id IS NULL)"
        )


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM office_messages WHERE flow_run_id IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError("已有项目或报告消息，禁止降级丢失收件记录")
    with op.batch_alter_table("office_messages") as batch:
        batch.drop_constraint("ck_message_target", type_="check")
        batch.drop_constraint("fk_message_flow", type_="foreignkey")
        batch.drop_column("flow_run_id")
        batch.alter_column("request_id", existing_type=sa.Integer(), nullable=False)
