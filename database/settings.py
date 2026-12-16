from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class DatabaseNotConfiguredError(RuntimeError):
    pass


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NAPAS_",
        env_file=Path(__file__).resolve().parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: SecretStr | None = None
    # PostgreSQL quản trị dùng cho kiểm thử: mỗi test tạo rồi xóa một database riêng, không đụng database đang chạy.
    test_database_url: SecretStr | None = None
    # Pool kết nối mỗi tiến trình. Khi autoscale, tổng kết nối ≈ số pod × (pool_size + max_overflow) phải nhỏ hơn
    # max_connections của PostgreSQL (hoặc giới hạn của pooler); xem docs/handbook/kubernetes-nginx.md.
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_pool_timeout: float = Field(default=10, gt=0, le=60)


@lru_cache(maxsize=1)
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()


def postgresql_url(value: str, setting: str) -> URL:
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise DatabaseNotConfiguredError(f"{setting} phải trỏ tới PostgreSQL; database NAPAS không hỗ trợ DBMS khác.")
    # Driver duy nhất được cài là psycopg 3; URL "postgresql://" mặc định của SQLAlchemy sẽ tìm psycopg2.
    return url.set(drivername="postgresql+psycopg") if url.drivername == "postgresql" else url


def get_database_url() -> URL:
    value = get_database_settings().database_url
    if value is None or not value.get_secret_value().strip():
        raise DatabaseNotConfiguredError("Cần đặt NAPAS_DATABASE_URL trước khi truy cập dữ liệu.")
    return postgresql_url(value.get_secret_value(), "NAPAS_DATABASE_URL")
