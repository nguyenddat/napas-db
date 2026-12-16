from alembic import context
from config import get_settings
from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import make_url

settings = context.config.attributes.get("settings") or get_settings()
url = make_url(settings.postgres_url()).set(drivername="postgresql+psycopg")
with create_engine(url, poolclass=pool.NullPool).begin() as connection:
    # Không chạy lịch sử ngân hàng trên PostgreSQL trung tâm.
    if connection.scalar(text("SELECT to_regclass('ingress_receipts') IS NOT NULL")):
        raise RuntimeError("Không được chạy migration ngân hàng trên database NAPAS.")
    connection.execute(text("SELECT pg_advisory_xact_lock(824901)"))
    context.configure(connection=connection, version_table="bank_alembic_version")
    context.run_migrations()
