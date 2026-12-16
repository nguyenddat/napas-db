import sqlalchemy as sa
from alembic import op

revision = "a10d00000011"
down_revision = "a10d00000010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("switch_payments", sa.Column("clearing_sequence", sa.BigInteger(), nullable=True))
    op.add_column("switch_payments", sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True))
    # 1. Giao dịch ACCEPTED cũ nhận sequence theo thứ tự tạo; updated_at là xấp xỉ thời điểm ACCEPTED vì dữ liệu cũ không lưu riêng.
    op.execute(
        "UPDATE switch_payments SET accepted_at = updated_at, clearing_sequence = ("
        "SELECT COUNT(*) FROM switch_payments AS earlier WHERE earlier.processing_state = 'ACCEPTED' AND ("
        "earlier.created_at < switch_payments.created_at OR "
        "(earlier.created_at = switch_payments.created_at AND earlier.id <= switch_payments.id))"
        ") WHERE processing_state = 'ACCEPTED'"
    )
    op.create_index("ix_switch_payments_clearing_sequence", "switch_payments", ["clearing_sequence"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_switch_payments_clearing_sequence", table_name="switch_payments")
    op.drop_column("switch_payments", "accepted_at")
    op.drop_column("switch_payments", "clearing_sequence")
