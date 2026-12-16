from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.orm import Session


def lock_key(scope: str) -> int:
    return int.from_bytes(sha256(f"napas:{scope}".encode()).digest()[:8], "big", signed=True)


def begin_write(session: Session, scope: str) -> None:
    # Khóa tư vấn mức transaction, phải là lệnh đầu tiên: các transaction ghi cùng phạm vi chạy tuần tự (thay BEGIN IMMEDIATE của SQLite),
    # tự nhả khi commit/rollback. READ COMMITTED nên sau khi có khóa, mỗi câu lệnh thấy dữ liệu bên giữ khóa trước đã commit.
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key(scope)})


def begin_read(session: Session) -> None:
    # Đọc nhiều câu lệnh trên cùng một snapshot, phải gọi trước câu lệnh đầu tiên của transaction.
    session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
