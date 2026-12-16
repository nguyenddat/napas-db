import sqlalchemy as sa
from alembic import op

revision = "a10d00000007"
down_revision = "a10d00000006"
branch_labels = None
depends_on = None


def audit_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_by", sa.String(64)),
    ]


def upgrade() -> None:
    op.create_table(
        "switch_operator_login_states",
        *audit_columns(),
        sa.Column("username", sa.String(64), unique=True, nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.CheckConstraint("failures >= 0 AND failures < 5", name="ck_switch_operator_failures"),
    )
    op.create_table(
        "switch_operator_sessions",
        *audit_columns(),
        sa.Column("token_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("credential_version", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("switch_operator_sessions")
    op.drop_table("switch_operator_login_states")
