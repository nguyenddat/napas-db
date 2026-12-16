import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a10d00000014"
down_revision = "a10d00000013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Hạ tầng Idempotency-Key dùng chung: một bản ghi cho mỗi (phạm vi API, bên gọi đã xác thực, khóa), giữ 7 ngày.
    op.create_table(
        "idempotency_records",
        sa.Column("scope", sa.String(64), primary_key=True),
        sa.Column("principal", sa.String(128), primary_key=True),
        sa.Column("request_key", sa.String(36), primary_key=True),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("response_status", sa.SmallInteger(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(), nullable=True),
        sa.Column("replayable", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_idempotency_records_expires_at", "idempotency_records", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_idempotency_records_expires_at", table_name="idempotency_records")
    op.drop_table("idempotency_records")
