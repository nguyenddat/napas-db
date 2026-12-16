import sqlalchemy as sa
from alembic import op

revision = "a10d00000009"
down_revision = "a10d00000008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ingress_handoffs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_by", sa.String(64)),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("ingress_receipts.id"), unique=True, nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.String(36)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(64)),
        sa.Column("payment_id", sa.Uuid()),
        sa.Column("processing_state", sa.String(16)),
        sa.CheckConstraint("state IN ('PENDING','LEASED','DELIVERED','FAILED')", name="ck_ingress_handoff_state"),
        sa.CheckConstraint("attempts >= 0 AND attempts <= 8", name="ck_ingress_handoff_attempts"),
    )
    # Chỉ đưa receipt có bằng chứng ký local vào backlog; không nâng quyền receipt legacy.
    op.execute(
        sa.text(
            "INSERT INTO ingress_handoffs (id, created_at, updated_at, receipt_id, state, attempts, available_at) "
            "SELECT id, created_at, updated_at, receipt_id, 'PENDING', 0, CURRENT_TIMESTAMP FROM ingress_local_authorizations"
        )
    )


def downgrade() -> None:
    op.drop_table("ingress_handoffs")
