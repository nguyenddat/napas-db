import sqlalchemy as sa
from alembic import op

revision = "a10d00000016"
down_revision = "a10d00000015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Lịch sử lần thử quyết toán: mỗi kỳ có tối đa một lần SETTLED; lần bị từ chối lưu lý do và thiếu hụt từng ngân hàng.
    op.create_table(
        "settlement_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_by", sa.String(64)),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("settlement_clearing_batches.id"), nullable=False),
        sa.Column("trigger", sa.String(10), nullable=False),
        sa.Column("outcome", sa.String(10), nullable=False),
        sa.Column("reason", sa.String(64)),
        sa.Column("shortfalls", sa.JSON()),
        sa.CheckConstraint("outcome IN ('SETTLED','REJECTED')", name="ck_settlement_attempt_outcome"),
        sa.CheckConstraint("trigger IN ('MANUAL','AUTO','LEGACY')", name="ck_settlement_attempt_trigger"),
        sa.CheckConstraint("(outcome = 'SETTLED') = (reason IS NULL)", name="ck_settlement_attempt_reason"),
    )
    op.create_index("ix_settlement_attempts_batch_id", "settlement_attempts", ["batch_id"])
    op.create_index(
        "uq_settlement_attempt_settled", "settlement_attempts", ["batch_id"], unique=True, postgresql_where=sa.text("outcome = 'SETTLED'")
    )
    # Kỳ đã quyết toán trước revision này nhận một lần thử LEGACY để đối soát "mỗi kỳ SETTLED_LOCAL đúng một lần SETTLED".
    op.execute(
        "INSERT INTO settlement_attempts (id, created_at, updated_at, created_by, batch_id, trigger, outcome) "
        "SELECT gen_random_uuid(), updated_at, updated_at, 'migration:a10d00000016', id, 'LEGACY', 'SETTLED' "
        "FROM settlement_clearing_batches WHERE state = 'SETTLED_LOCAL'"
    )


def downgrade() -> None:
    op.drop_index("uq_settlement_attempt_settled", table_name="settlement_attempts")
    op.drop_index("ix_settlement_attempts_batch_id", table_name="settlement_attempts")
    op.drop_table("settlement_attempts")
