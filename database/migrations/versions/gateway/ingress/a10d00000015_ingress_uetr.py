import sqlalchemy as sa
from alembic import op

revision = "a10d00000015"
down_revision = "a10d00000014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Lớp chống trùng nghiệp vụ: UETR của lệnh ký local là duy nhất toàn hệ thống; dữ liệu cũ trước profile V2 để trống.
    op.add_column("ingress_local_authorizations", sa.Column("uetr", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_ingress_local_uetr", "ingress_local_authorizations", ["uetr"])


def downgrade() -> None:
    op.drop_constraint("uq_ingress_local_uetr", "ingress_local_authorizations", type_="unique")
    op.drop_column("ingress_local_authorizations", "uetr")
