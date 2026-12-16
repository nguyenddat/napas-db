import sqlalchemy as sa
from alembic import op

revision = "a10d00000006"
down_revision = "a10d00000005"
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
        "switch_clearing_batches",
        *audit_columns(),
        sa.Column("request_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("positions", sa.JSON(), nullable=False),
        sa.Column("settlement_reference", sa.String(64)),
        sa.CheckConstraint("state IN ('CLEARED','SETTLED_LOCAL')", name="ck_switch_batch_state"),
    )
    op.create_table(
        "switch_payments",
        *audit_columns(),
        sa.Column("receipt_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("message_id", sa.String(35), nullable=False),
        sa.Column("source_bank", sa.String(64), nullable=False),
        sa.Column("destination_bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("instruction", sa.JSON(), nullable=False),
        sa.Column("processing_state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(64)),
        sa.Column("bank_reference", sa.String(64)),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("switch_clearing_batches.id")),
        sa.UniqueConstraint("source_bank", "message_id", name="uq_switch_payment_source_message"),
        sa.CheckConstraint("amount > 0 AND amount <= 999999999999", name="ck_switch_payment_amount"),
        sa.CheckConstraint("currency = 'VND'", name="ck_switch_payment_currency"),
        sa.CheckConstraint("processing_state IN ('PROCESSING','ACCEPTED','REJECTED','UNKNOWN')", name="ck_switch_payment_state"),
    )
    op.create_table(
        "switch_settlement_accounts",
        *audit_columns(),
        sa.Column("bank", sa.String(64), unique=True, nullable=False),
        sa.Column("balance", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("balance >= 0 AND balance <= 9000000000000000", name="ck_switch_account_balance"),
    )
    op.create_table(
        "switch_fundings",
        *audit_columns(),
        sa.Column("request_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount > 0 AND amount <= 999999999999", name="ck_switch_funding_amount"),
    )
    op.create_table(
        "switch_ledger_entries",
        *audit_columns(),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("reference", "bank", name="uq_switch_entry_reference_bank"),
        sa.CheckConstraint("amount <> 0", name="ck_switch_entry_amount"),
    )


def downgrade() -> None:
    for table in ["switch_ledger_entries", "switch_fundings", "switch_settlement_accounts", "switch_payments", "switch_clearing_batches"]:
        op.drop_table(table)
