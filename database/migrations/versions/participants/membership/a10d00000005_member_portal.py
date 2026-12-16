import sqlalchemy as sa
from alembic import op

revision = "a10d00000005"
down_revision = "a10d00000004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column in [
        sa.Column("key_envelope", sa.Text(), nullable=True),
        sa.Column("key_claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("login_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    ]:
        op.add_column("participants", column)
    op.create_table(
        "member_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("participant_id", sa.Uuid(), sa.ForeignKey("participants.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_by", sa.String(64)),
    )
    op.create_index("ix_member_sessions_participant_id", "member_sessions", ["participant_id"])


def downgrade() -> None:
    op.drop_table("member_sessions")
    for name in ["locked_until", "login_failures", "password_hash", "key_claimed_at", "key_envelope"]:
        op.drop_column("participants", name)
