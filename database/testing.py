from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import URL

from .settings import DatabaseNotConfiguredError, DatabaseSettings, postgresql_url


def admin_url() -> URL:
    # Đọc mới, không qua cache cấu hình: tránh ghim NAPAS_DATABASE_URL cũ trước khi fixture đặt URL database tạm.
    value = DatabaseSettings().test_database_url
    if value is None or not value.get_secret_value().strip():
        raise DatabaseNotConfiguredError(
            "Cần đặt NAPAS_TEST_DATABASE_URL (biến môi trường hoặc database/.env) trỏ tới PostgreSQL dùng riêng cho kiểm thử."
        )
    return postgresql_url(value.get_secret_value(), "NAPAS_TEST_DATABASE_URL")


@contextmanager
def temporary_database() -> Iterator[URL]:
    # Mỗi lần gọi tạo một database trống tên ngẫu nhiên và xóa hẳn khi xong, kể cả còn kết nối treo.
    admin = admin_url()
    name = f"napas_test_{uuid4().hex}"
    engine = create_engine(admin, isolation_level="AUTOCOMMIT", poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            yield admin.set(database=name)
        finally:
            with engine.connect() as connection:
                connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        engine.dispose()
