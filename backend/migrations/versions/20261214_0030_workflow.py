"""创建公共流程表，原审批历史保持不变。"""

from alembic import op
import sqlalchemy as sa

revision = "20261214_0030"
down_revision = "20261214_0029"
branch_labels = None
depends_on = None


def base():
    return [
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("organization_id", sa.Integer, nullable=False),
        *[
            sa.Column(key, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
            for key in ("created_at",)
        ],
    ]


def cols(**fields):
    return [sa.Column(k, v, nullable=False) for k, v in fields.items()]


def link(key, table="organization_memberships"):
    return sa.ForeignKeyConstraint(
        ["organization_id", key], [table + ".organization_id", table + ".id"]
    )


def upgrade():
    S = sa.String
    op.create_table(
        "flow_templates",
        *base(),
        *cols(
            kind=S(32),
            unit_id=sa.Integer,
            revision=sa.Integer,
            state=S(16),
            nodes=sa.JSON,
            author_id=sa.Integer,
            reason=S(300),
        ),
        sa.UniqueConstraint("organization_id", "kind", "unit_id", "revision"),
    )
    op.create_table(
        "flow_runs",
        *base(),
        *cols(
            kind=S(32),
            resource_id=sa.Integer,
            resource_version=sa.Integer,
            applicant_id=sa.Integer,
            template_id=sa.Integer,
            revision=sa.Integer,
            nodes=sa.JSON,
            cursor=sa.Integer,
            cycle=sa.Integer,
            version=sa.Integer,
            status=S(16),
        ),
        sa.UniqueConstraint("organization_id", "kind", "resource_id", "resource_version"),
        sa.UniqueConstraint("organization_id", "id"),
        link("applicant_id"),
    )
    op.create_table(
        "flow_tasks",
        *base(),
        *cols(
            run_id=sa.Integer,
            position=sa.Integer,
            cycle=sa.Integer,
            member_id=sa.Integer,
            action=S(32),
            name=S(80),
            state=S(16),
            comment=S(500),
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        link("run_id", "flow_runs"),
        link("member_id"),
        sa.UniqueConstraint("run_id", "cycle", "position", "member_id"),
    )
    op.create_index("ix_flow_member", "flow_tasks", ["organization_id", "member_id", "state"])


def downgrade():
    for table in ("flow_tasks", "flow_runs", "flow_templates"):
        op.drop_table(table)
