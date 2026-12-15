"""组织权限矩阵和子系统配置。"""

from alembic import op
import sqlalchemy as sa

revision = "20261215_0033"
down_revision = "20261214_0032"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "system_settings",
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("enabled", sa.Boolean, nullable=False),
    )
    op.create_table(
        "access_policies",
        sa.Column("organization_id", sa.Integer, sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Integer, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.CheckConstraint("scope IN ('ORGANIZATION','DEPARTMENT','SELF','DENY')", name="ck_access_scope"),
        sa.CheckConstraint("revision > 0", name="ck_access_revision"),
    )

    op.create_table(
        "access_grants",
        sa.Column("organization_id", sa.Integer, primary_key=True),
        sa.Column("role_id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(80), sa.ForeignKey("permissions.code"), primary_key=True),
        sa.ForeignKeyConstraint(
            ["organization_id", "role_id"],
            ["access_policies.organization_id", "access_policies.role_id"],
            ondelete="CASCADE",
        ),
    )


def downgrade():
    # 删除配置会隐式恢复默认授权，应先由管理员迁出授权和禁用记录。
    for table in ("access_policies", "system_settings"):
        if op.get_bind().scalar(sa.select(sa.literal(1)).select_from(sa.table(table)).limit(1)):
            raise RuntimeError("存在组织访问配置，禁止直接降级")
    op.drop_table("access_grants")
    op.drop_table("access_policies")
    op.drop_table("system_settings")
