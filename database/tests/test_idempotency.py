import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.idempotency import IdempotencyBase, IdempotencyError, IdempotencyRecord, IdempotentRequest, lookup, parse_key, purge_expired, remember
from database.session import create_database_engine
from database.testing import temporary_database


class IdempotencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_database_engine(self.enterContext(temporary_database()))
        self.addCleanup(self.engine.dispose)
        IdempotencyBase.metadata.create_all(self.engine)

    def test_key_format_accepts_canonical_uuid_and_sf_string_only(self) -> None:
        key = str(uuid4())
        self.assertEqual(parse_key(key), key)
        self.assertEqual(parse_key(f' "{key}" '), key)
        for value, code in [(None, "IDEMPOTENCY_KEY_REQUIRED"), ("  ", "IDEMPOTENCY_KEY_REQUIRED")] + [
            (bad, "IDEMPOTENCY_KEY_INVALID") for bad in [key.upper(), key.replace("-", ""), "{" + key + "}", "urn:uuid:" + key, "abc"]
        ]:
            with self.assertRaises(IdempotencyError) as caught:
                parse_key(value)
            self.assertEqual((caught.exception.status_code, caught.exception.code), (400, code))

    def test_scope_and_principal_isolate_keys_and_expired_records_are_replaced(self) -> None:
        key = str(uuid4())
        request = IdempotentRequest("svc:op", "bank-a", key, "a" * 64)
        with Session(self.engine) as session, session.begin():
            self.assertIsNone(lookup(session, request))
            self.assertFalse(remember(session, request, 201, {"id": 1}).replayed)
        with Session(self.engine) as session, session.begin():
            stored = lookup(session, request)
            self.assertEqual((stored.status_code, stored.body, stored.replayed), (201, {"id": 1}, True))
            # Cùng khóa ở bên gọi hoặc API khác là yêu cầu độc lập.
            self.assertIsNone(lookup(session, IdempotentRequest("svc:op", "bank-b", key, "b" * 64)))
            self.assertIsNone(lookup(session, IdempotentRequest("svc:other", "bank-a", key, "b" * 64)))
            with self.assertRaises(IdempotencyError) as caught:
                lookup(session, IdempotentRequest("svc:op", "bank-a", key, "b" * 64))
            self.assertEqual(caught.exception.code, "IDEMPOTENCY_KEY_REUSED")
        # Quá 7 ngày lưu giữ: lần gửi lại được coi là yêu cầu mới và dọn theo lô.
        later = datetime.now(UTC) + timedelta(days=7, seconds=1)
        with Session(self.engine) as session, session.begin():
            self.assertIsNone(lookup(session, request, later))
            remember(session, request, 201, {"id": 2})
        with Session(self.engine) as session, session.begin():
            remember(session, IdempotentRequest("svc:op", "bank-c", key, "c" * 64), 200, None, replayable=False)
            with self.assertRaises(IdempotencyError) as caught:
                lookup(session, IdempotentRequest("svc:op", "bank-c", key, "c" * 64))
            self.assertEqual((caught.exception.status_code, caught.exception.code), (409, "IDEMPOTENCY_RESPONSE_NOT_REPLAYABLE"))
            self.assertEqual(purge_expired(session, datetime.now(UTC) + timedelta(days=8), batch_size=1), 1)
            self.assertEqual(purge_expired(session, datetime.now(UTC) + timedelta(days=8)), 1)
            self.assertEqual(session.scalar(select(func.count()).select_from(IdempotencyRecord)), 0)


if __name__ == "__main__":
    unittest.main()
