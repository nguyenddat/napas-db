from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a10d00000003"
down_revision: str | Sequence[str] | None = "a10d00000002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def audit_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.current_timestamp(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=True),
        sa.Column("updated_by", sa.String(64), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "membership_applications",
        *audit_columns(),
        sa.Column("legal_name", sa.String(255), nullable=False),
        sa.Column("registration_number", sa.String(64), nullable=False),
        sa.Column("representative_name", sa.String(150), nullable=False),
        sa.Column("technical_contact_name", sa.String(150), nullable=False),
        sa.Column("technical_contact_email", sa.String(254), nullable=False),
        sa.Column("document_refs", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), server_default="PENDING", nullable=False),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.String(64), nullable=True),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED')", name="ck_membership_applications_status"),
    )
    op.create_table(
        "participants",
        *audit_columns(),
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("membership_applications.id"), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("legal_name", sa.String(255), nullable=False),
        sa.Column("registration_number", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), server_default="INACTIVE", nullable=False),
        sa.UniqueConstraint("application_id", name="uq_participants_application_id"),
        sa.UniqueConstraint("code", name="uq_participants_code"),
        sa.UniqueConstraint("registration_number", name="uq_participants_registration_number"),
        sa.CheckConstraint("status IN ('INACTIVE', 'ACTIVE', 'SUSPENDED', 'TERMINATED')", name="ck_participants_status"),
    )
    op.create_table(
        "participant_status_events",
        *audit_columns(),
        sa.Column("participant_id", sa.Uuid(), sa.ForeignKey("participants.id"), nullable=False),
        sa.Column("previous_status", sa.String(16), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
    )
    op.create_index("ix_participant_status_events_participant_id", "participant_status_events", ["participant_id"])


def downgrade() -> None:
    op.drop_index("ix_participant_status_events_participant_id", table_name="participant_status_events")
    op.drop_table("participant_status_events")
    op.drop_table("participants")
    op.drop_table("membership_applications")
