"""重置密码后让该用户之前签发的登录凭据失效。"""

from alembic import op
import sqlalchemy as sa

revision = "20261222_0039"
down_revision = "20261216_0038"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("password_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("users", "password_version")
