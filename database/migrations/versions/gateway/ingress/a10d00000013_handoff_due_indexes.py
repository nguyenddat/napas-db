import sqlalchemy as sa
from alembic import op

revision = "a10d00000013"
down_revision = "a10d00000012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Chỉ mục một phần cho việc outbox đến hạn: worker claim và KEDA đếm backlog không quét các dòng DELIVERED tích lũy.
    op.create_index(
        "ix_ingress_handoffs_pending_due",
        "ingress_handoffs",
        ["available_at", "id"],
        postgresql_where=sa.text("state = 'PENDING'"),
    )
    op.create_index(
        "ix_ingress_handoffs_leased_expiry",
        "ingress_handoffs",
        ["lease_expires_at"],
        postgresql_where=sa.text("state = 'LEASED'"),
    )


def downgrade() -> None:
    op.drop_index("ix_ingress_handoffs_leased_expiry", table_name="ingress_handoffs")
    op.drop_index("ix_ingress_handoffs_pending_due", table_name="ingress_handoffs")
