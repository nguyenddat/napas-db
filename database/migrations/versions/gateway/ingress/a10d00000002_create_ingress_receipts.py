from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Hồ sơ tiếp nhận message đã qua kiểm tra định dạng, chưa xác thực nguồn gửi.
revision: str = "a10d00000002"
down_revision: str | Sequence[str] | None = "a10d00000001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ingress_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("updated_by", sa.String(64), nullable=True),
        sa.Column("message_id", sa.String(35), nullable=False),
        sa.Column("message_type", sa.String(35), server_default="pacs.008.001.08", nullable=False),
        sa.Column("claimed_participant_id", sa.String(64), nullable=False),
        sa.Column("nonce", sa.String(128), nullable=False),
        sa.Column("sent_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provided_signature", sa.Text(), nullable=True),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("verification_status", sa.String(16), server_default="PENDING", nullable=False),
        sa.CheckConstraint("sent_at_ms > 0", name="ck_ingress_receipts_sent_at_positive"),
        sa.CheckConstraint("length(payload_sha256) = 64", name="ck_ingress_receipts_hash_length"),
        sa.CheckConstraint("verification_status = 'PENDING'", name="ck_ingress_receipts_verification_status"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("ingress_receipts")
