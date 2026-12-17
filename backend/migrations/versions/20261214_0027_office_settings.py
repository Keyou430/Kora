"""组织级审批设置

Revision ID: 20261214_0027
Revises: 20261213_0026
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261214_0027"
down_revision: Union[str, None] = "20261213_0026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "office_settings",
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("approval_levels", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("organization_id"),
        sa.CheckConstraint("approval_levels IN (1, 2)"),
    )


def downgrade() -> None:
    op.drop_table("office_settings")
