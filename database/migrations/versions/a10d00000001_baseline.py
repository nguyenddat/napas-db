from collections.abc import Sequence

# Mốc bắt đầu lịch sử migration; chưa tạo bảng nghiệp vụ.
revision: str = "a10d00000001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
