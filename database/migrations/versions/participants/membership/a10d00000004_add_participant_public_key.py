from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a10d00000004"
down_revision: str | Sequence[str] | None = "a10d00000003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("participants", sa.Column("public_key", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("participants", "public_key")
