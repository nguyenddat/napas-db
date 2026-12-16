import sqlalchemy as sa
from alembic import op

revision = "a10d00000017"
down_revision = "a10d00000016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("participants", sa.Column("key_revoked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("participants", "key_revoked_at")
