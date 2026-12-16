import sqlalchemy as sa
from alembic import op

revision = "a10d00000012"
down_revision = "a10d00000011"
branch_labels = None
depends_on = None

AUDIT = "id, created_at, updated_at, created_by, updated_by"


def audit_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("created_by", sa.String(64)),
        sa.Column("updated_by", sa.String(64)),
    ]


def payments_table(with_batch: bool) -> sa.Table:
    # Định nghĩa switch_payments tại revision này để batch mode chạy được cả online lẫn --sql (không reflect).
    metadata = sa.MetaData()
    if with_batch:
        sa.Table("switch_clearing_batches", metadata, sa.Column("id", sa.Uuid(), primary_key=True))
    return sa.Table(
        "switch_payments",
        metadata,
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
        *([sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("switch_clearing_batches.id"))] if with_batch else []),
        sa.Column("clearing_sequence", sa.BigInteger()),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("source_bank", "message_id", name="uq_switch_payment_source_message"),
        sa.CheckConstraint("amount > 0 AND amount <= 999999999999", name="ck_switch_payment_amount"),
        sa.CheckConstraint("currency = 'VND'", name="ck_switch_payment_currency"),
        sa.CheckConstraint("processing_state IN ('PROCESSING','ACCEPTED','REJECTED','UNKNOWN')", name="ck_switch_payment_state"),
        sa.Index("ix_switch_payments_clearing_sequence", "clearing_sequence", unique=True),
    )


def create_settlement_tables() -> None:
    op.create_table(
        "settlement_clearing_batches",
        *audit_columns(),
        sa.Column("request_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("cycle_number", sa.Integer(), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_trigger", sa.String(10), nullable=False),
        sa.Column("feed_watermark", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("transaction_count", sa.Integer(), nullable=False),
        sa.Column("gross_amount", sa.BigInteger(), nullable=False),
        sa.Column("positions", sa.JSON(), nullable=False),
        sa.Column("obligations", sa.JSON(), nullable=False),
        sa.Column("carry_over", sa.JSON()),
        sa.Column("settlement_reference", sa.String(64)),
        sa.UniqueConstraint("business_date", "cycle_number", name="uq_settlement_batch_cycle"),
        sa.CheckConstraint("state IN ('CLEARED','SETTLED_LOCAL')", name="ck_settlement_batch_state"),
        sa.CheckConstraint("cutoff_trigger IN ('MANUAL','AUTO','LEGACY')", name="ck_settlement_batch_trigger"),
        sa.CheckConstraint("cycle_number > 0 AND transaction_count > 0 AND gross_amount > 0", name="ck_settlement_batch_totals"),
    )
    op.create_table(
        "settlement_clearing_items",
        *audit_columns(),
        sa.Column("sequence", sa.BigInteger(), unique=True, nullable=False),
        sa.Column("payment_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("receipt_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.String(35), nullable=False),
        sa.Column("source_bank", sa.String(64), nullable=False),
        sa.Column("destination_bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("settlement_clearing_batches.id")),
        sa.CheckConstraint("amount > 0 AND amount <= 999999999999", name="ck_settlement_item_amount"),
        sa.CheckConstraint("currency = 'VND'", name="ck_settlement_item_currency"),
    )
    op.create_index("ix_settlement_clearing_items_batch_id", "settlement_clearing_items", ["batch_id"])
    op.create_table(
        "settlement_accounts",
        *audit_columns(),
        sa.Column("bank", sa.String(64), unique=True, nullable=False),
        sa.Column("balance", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("balance >= 0 AND balance <= 9000000000000000", name="ck_settlement_account_balance"),
    )
    op.create_table(
        "settlement_fundings",
        *audit_columns(),
        sa.Column("request_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("amount > 0 AND amount <= 999999999999", name="ck_settlement_funding_amount"),
    )
    op.create_table(
        "settlement_ledger_entries",
        *audit_columns(),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("bank", sa.String(64), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("reference", "bank", name="uq_settlement_entry_reference_bank"),
        sa.CheckConstraint("amount <> 0", name="ck_settlement_entry_amount"),
    )


def create_switching_tables() -> None:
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


def upgrade() -> None:
    # 1. Service settlement sở hữu kỳ bù trừ, bản sao giao dịch đã chốt kết quả và sổ quyết toán giả.
    create_settlement_tables()

    # 2. Chuyển kỳ cũ: số phiên theo thứ tự tạo trong ngày, cutoff_at = created_at, nghĩa vụ tính lại từ giao dịch của kỳ.
    # Dùng hàm JSON của PostgreSQL (DBMS duy nhất của database NAPAS); carry_over NULL nghĩa là kỳ cũ không ghi nhận chuyển kỳ.
    op.execute(
        f"INSERT INTO settlement_clearing_batches ({AUDIT}, request_id, business_date, cycle_number, cutoff_at, cutoff_trigger, "
        "feed_watermark, state, transaction_count, gross_amount, positions, obligations, carry_over, settlement_reference) "
        "SELECT b.id, b.created_at, b.updated_at, b.created_by, b.updated_by, b.request_id, b.business_date, "
        "(SELECT COUNT(*) FROM switch_clearing_batches AS e WHERE e.business_date = b.business_date "
        "AND (e.created_at < b.created_at OR (e.created_at = b.created_at AND e.id <= b.id))), "
        "b.created_at, 'LEGACY', "
        "(SELECT COALESCE(MAX(p.clearing_sequence), 0) FROM switch_payments AS p WHERE p.batch_id = b.id), b.state, "
        "(SELECT COUNT(*) FROM switch_payments AS p WHERE p.batch_id = b.id), "
        "(SELECT COALESCE(SUM(p.amount), 0) FROM switch_payments AS p WHERE p.batch_id = b.id), b.positions, "
        "(SELECT COALESCE(json_object_agg(bank, json_build_object('payable', payable, 'receivable', receivable, 'net', receivable - payable, "
        "'sent_count', sent_count, 'received_count', received_count) ORDER BY bank), '{}'::json) FROM ("
        "SELECT bank, SUM(payable) AS payable, SUM(receivable) AS receivable, SUM(sent) AS sent_count, SUM(received) AS received_count FROM ("
        "SELECT p.source_bank AS bank, p.amount AS payable, 0 AS receivable, 1 AS sent, 0 AS received FROM switch_payments AS p "
        "WHERE p.batch_id = b.id UNION ALL "
        "SELECT p.destination_bank, 0, p.amount, 0, 1 FROM switch_payments AS p WHERE p.batch_id = b.id) AS legs GROUP BY bank) AS totals), "
        "NULL, b.settlement_reference FROM switch_clearing_batches AS b"
    )
    op.execute(
        f"INSERT INTO settlement_clearing_items ({AUDIT}, sequence, payment_id, receipt_id, message_id, source_bank, destination_bank, "
        "amount, currency, accepted_at, batch_id) SELECT id, created_at, updated_at, created_by, updated_by, clearing_sequence, id, receipt_id, "
        "message_id, source_bank, destination_bank, amount, currency, accepted_at, batch_id FROM switch_payments "
        "WHERE clearing_sequence IS NOT NULL"
    )
    for source, target, columns in [
        ("switch_settlement_accounts", "settlement_accounts", "bank, balance"),
        ("switch_fundings", "settlement_fundings", "request_id, bank, amount"),
        ("switch_ledger_entries", "settlement_ledger_entries", "reference, bank, amount"),
    ]:
        op.execute(f"INSERT INTO {target} ({AUDIT}, {columns}) SELECT {AUDIT}, {columns} FROM {source}")

    # 3. Switching không còn khóa ngoại tới kỳ bù trừ và không giữ bảng của settlement.
    with op.batch_alter_table("switch_payments", copy_from=payments_table(with_batch=True), recreate="always") as batch:
        batch.drop_column("batch_id")
    for table in ["switch_ledger_entries", "switch_fundings", "switch_settlement_accounts", "switch_clearing_batches"]:
        op.drop_table(table)


def downgrade() -> None:
    create_switching_tables()
    op.execute(
        f"INSERT INTO switch_clearing_batches ({AUDIT}, request_id, business_date, state, positions, settlement_reference) "
        f"SELECT {AUDIT}, request_id, business_date, state, positions, settlement_reference FROM settlement_clearing_batches"
    )
    for target, source, columns in [
        ("switch_settlement_accounts", "settlement_accounts", "bank, balance"),
        ("switch_fundings", "settlement_fundings", "request_id, bank, amount"),
        ("switch_ledger_entries", "settlement_ledger_entries", "reference, bank, amount"),
    ]:
        op.execute(f"INSERT INTO {target} ({AUDIT}, {columns}) SELECT {AUDIT}, {columns} FROM {source}")
    with op.batch_alter_table("switch_payments", copy_from=payments_table(with_batch=False), recreate="always") as batch:
        batch.add_column(sa.Column("batch_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_switch_payments_batch_id", "switch_clearing_batches", ["batch_id"], ["id"])
    op.execute(
        "UPDATE switch_payments SET batch_id = (SELECT i.batch_id FROM settlement_clearing_items AS i WHERE i.payment_id = switch_payments.id)"
    )
    op.drop_index("ix_settlement_clearing_items_batch_id", table_name="settlement_clearing_items")
    for table in [
        "settlement_ledger_entries",
        "settlement_fundings",
        "settlement_accounts",
        "settlement_clearing_items",
        "settlement_clearing_batches",
    ]:
        op.drop_table(table)
