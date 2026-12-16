import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Index, SmallInteger, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .transactions import begin_write

HEADER = "Idempotency-Key"
REPLAYED_HEADER = "Idempotent-Replayed"
RETENTION = timedelta(days=7)


class IdempotencyBase(DeclarativeBase):
    pass


class IdempotencyRecord(IdempotencyBase):
    # Bản ghi idempotency dùng chung cho mọi service: khóa theo (phạm vi API, bên gọi đã xác thực, Idempotency-Key).
    # Chỉ lưu kết quả thành công đã commit; lỗi không lưu để bên gọi sửa và thử lại với cùng khóa.
    __tablename__ = "idempotency_records"
    __table_args__ = (Index("ix_idempotency_records_expires_at", "expires_at"),)
    scope: Mapped[str] = mapped_column(String(64), primary_key=True)
    principal: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_key: Mapped[str] = mapped_column(String(36), primary_key=True)
    request_sha256: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int] = mapped_column(SmallInteger)
    response_body: Mapped[object | None] = mapped_column(JSONB)
    replayable: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdempotencyError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def key_required() -> IdempotencyError:
    return IdempotencyError(400, "IDEMPOTENCY_KEY_REQUIRED", "Thiếu header Idempotency-Key cho API ghi.")


def key_invalid() -> IdempotencyError:
    return IdempotencyError(400, "IDEMPOTENCY_KEY_INVALID", "Idempotency-Key phải là UUID dạng chuẩn chữ thường.")


def key_reused() -> IdempotencyError:
    return IdempotencyError(422, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key đã dùng cho yêu cầu có nội dung khác.")


def not_replayable() -> IdempotencyError:
    return IdempotencyError(409, "IDEMPOTENCY_RESPONSE_NOT_REPLAYABLE", "Kết quả của khóa này chỉ giao một lần, không phát lại.")


def parse_key(value: str | None) -> str:
    # Nhận UUID chuẩn chữ thường, cho phép dạng sf-string có ngoặc kép theo bản nháp IETF; không tự chuẩn hóa dạng khác.
    if value is None or not value.strip():
        raise key_required()
    raw = value.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        raw = raw[1:-1]
    try:
        key = str(UUID(raw))
    except ValueError as error:
        raise key_invalid() from error
    if key != raw:
        raise key_invalid()
    return key


def canonical_json(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode()


def fingerprint(method: str, path: str, body: bytes = b"") -> str:
    return sha256("\n".join([method.upper(), path, sha256(body).hexdigest()]).encode()).hexdigest()


@dataclass(frozen=True)
class IdempotentRequest:
    scope: str
    principal: str
    key: str
    request_sha256: str

    @property
    def lock_scope(self) -> str:
        return f"idempotency:{self.scope}:{self.principal}:{self.key}"


@dataclass(frozen=True)
class StoredResponse:
    status_code: int
    body: object
    replayed: bool


def lookup(session: Session, request: IdempotentRequest, now: datetime | None = None) -> StoredResponse | None:
    # 1. Khóa theo khóa idempotency trước mọi khóa nghiệp vụ: yêu cầu đồng thời cùng khóa chờ nhau rồi phát lại kết quả.
    begin_write(session, request.lock_scope)
    record = session.get(IdempotencyRecord, (request.scope, request.principal, request.key))
    if record is None:
        return None
    # 2. Bản ghi hết hạn lưu giữ coi như chưa có; xóa ngay để chèn lại trong cùng transaction.
    if record.expires_at <= (now or datetime.now(UTC)):
        session.delete(record)
        session.flush()
        return None
    # 3. Cùng khóa nhưng khác nội dung là lỗi của bên gọi; kết quả chứa bí mật không được phát lại.
    if record.request_sha256 != request.request_sha256:
        raise key_reused()
    if not record.replayable:
        raise not_replayable()
    return StoredResponse(record.response_status, record.response_body, True)


def remember(session: Session, request: IdempotentRequest, status_code: int, body: object, *, replayable: bool = True) -> StoredResponse:
    # Ghi kết quả trong transaction của tác động nghiệp vụ; nếu bên khác đã ghi trước (luồng nhiều transaction) thì trả kết quả đã lưu.
    existing = lookup(session, request)
    if existing is not None:
        return existing
    now = datetime.now(UTC)
    session.add(
        IdempotencyRecord(
            scope=request.scope,
            principal=request.principal,
            request_key=request.key,
            request_sha256=request.request_sha256,
            response_status=status_code,
            response_body=body if replayable else None,
            replayable=replayable,
            created_at=now,
            expires_at=now + RETENTION,
        )
    )
    session.flush()
    return StoredResponse(status_code, body, False)


def purge_expired(session: Session, now: datetime | None = None, batch_size: int = 1000) -> int:
    # Xóa theo lô để không giữ khóa dòng lâu; gọi lặp tới khi trả 0.
    result = session.execute(
        text("DELETE FROM idempotency_records WHERE ctid IN (SELECT ctid FROM idempotency_records WHERE expires_at <= :now LIMIT :limit)"),
        {"now": now or datetime.now(UTC), "limit": batch_size},
    )
    return result.rowcount
