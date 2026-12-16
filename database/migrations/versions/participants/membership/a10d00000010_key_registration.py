import sqlalchemy as sa
from alembic import op

revision = "a10d00000010"
down_revision = "a10d00000009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("participants", sa.Column("key_registered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("participants", sa.Column("key_registration_public_key", sa.Text(), nullable=True))
    op.add_column("participants", sa.Column("key_registration_required", sa.Boolean(), nullable=False, server_default=sa.true()))
    # 1. Giữ quyền hoạt động cũ, không tạo bằng chứng sở hữu giả cho dữ liệu lịch sử.
    op.execute("UPDATE participants SET key_registration_required = false WHERE status IN ('ACTIVE', 'SUSPENDED')")
    op.add_column("member_sessions", sa.Column("key_challenge", sa.String(512), nullable=True))
    op.add_column("member_sessions", sa.Column("key_challenge_expires_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for name in ["key_challenge_expires_at", "key_challenge"]:
        op.drop_column("member_sessions", name)
    for name in ["key_registration_required", "key_registration_public_key", "key_registered_at"]:
        op.drop_column("participants", name)
