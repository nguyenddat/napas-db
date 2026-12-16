from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL

from .settings import get_database_settings, get_database_url


def create_database_engine(url: URL) -> Engine:
    settings = get_database_settings()
    # Phiên PostgreSQL luôn ở UTC để timestamptz đọc ra cùng múi giờ với utc_now() của các service.
    # Chờ pool có giới hạn: hết kết nối thì lỗi lưu trữ (503) thay vì treo request vô hạn.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout,
        connect_args={
            "options": "-c timezone=UTC",
            # Failover: node primary chết không gửi RST nên kết nối cũ có thể treo tới timeout TCP của hệ điều hành (hàng phút).
            # Keepalive phát hiện kết nối rỗi đã chết sau ~11 giây; tcp_user_timeout cắt lệnh đã gửi mà không được ACK sau 10 giây;
            # pool_pre_ping khi đó bỏ kết nối hỏng và mở kết nối mới qua Service tới primary mới.
            "connect_timeout": 5,
            "keepalives": 1,
            "keepalives_idle": 5,
            "keepalives_interval": 2,
            "keepalives_count": 3,
            "tcp_user_timeout": 10000,
        },
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return create_database_engine(get_database_url())
