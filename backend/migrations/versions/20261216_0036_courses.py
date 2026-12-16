"""组织内课程与开班计划。"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0036"
down_revision = "20261216_0035"
branch_labels = None
depends_on = None


def common():
    return (
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        sa.Column("author_id", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id", "author_id"],
                                ["organization_memberships.organization_id", "organization_memberships.id"]),
    )


def upgrade():
    op.create_table(
        "office_courses", *common(),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "title"),
    )
    op.create_table(
        "office_training_plans", *common(),
        sa.Column("course_id", sa.Integer, nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("instructor", sa.String(80), nullable=False),
        sa.UniqueConstraint("organization_id", "course_id", "day"),
        sa.ForeignKeyConstraint(["organization_id", "course_id"], ["office_courses.organization_id", "office_courses.id"]),
        sa.CheckConstraint("capacity > 0"),
    )


def downgrade():
    op.drop_table("office_training_plans")
    op.drop_table("office_courses")
