import sqlalchemy as sa
from alembic import op

revision = "a10d00000008"
down_revision = "a10d00000007"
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
        "ingress_local_authorizations",
        *audit_columns(),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("ingress_receipts.id"), nullable=False, unique=True),
        sa.Column("participant", sa.String(64), nullable=False),
        sa.Column("message_id", sa.String(35), nullable=False),
        sa.Column("key_fingerprint", sa.String(64), nullable=False),
        sa.UniqueConstraint("participant", "message_id", name="uq_ingress_local_sender_message"),
    )
    op.create_table(
        "ingress_local_nonces",
        *audit_columns(),
        sa.Column("receipt_id", sa.Uuid(), sa.ForeignKey("ingress_receipts.id"), nullable=False),
        sa.Column("participant", sa.String(64), nullable=False),
        sa.Column("nonce", sa.String(128), nullable=False),
        sa.Column("sent_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.UniqueConstraint("participant", "nonce", name="uq_ingress_local_sender_nonce"),
    )


def downgrade() -> None:
    op.drop_table("ingress_local_nonces")
    op.drop_table("ingress_local_authorizations")
