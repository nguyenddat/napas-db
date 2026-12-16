import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from config import DEMO_BANKS, get_settings
from psycopg.rows import dict_row
from security import hash_password, verify_password

DEMO_ACCOUNTS = {
    "0967231469": "NGUYEN DINH DAT",
    "0867226364": "NGUYEN DINH DAT",
    "0392035115": "NGUYEN CHI MINH HIEU",
}
DEMO_PASSWORD = "1"


class StoreMismatchError(RuntimeError):
    pass


@contextmanager
def connect(*, write: bool = False, initialize: bool = False) -> Iterator[psycopg.Connection]:
    settings = get_settings()
    with psycopg.connect(settings.postgres_url(), row_factory=dict_row, connect_timeout=10) as connection:
        if initialize:
            connection.execute("INSERT INTO bank_meta VALUES ('bank_code', %s) ON CONFLICT DO NOTHING", (settings.bank_code,))
        # Tuần tự hóa các giao dịch ghi trong từng ngân hàng, kể cả khi nhiều tiến trình cùng xử lý.
        query = "SELECT value FROM bank_meta WHERE key='bank_code'"
        owner = connection.execute(query + (" FOR UPDATE" if write else "")).fetchone()
        if not owner or owner["value"] != settings.bank_code:
            raise StoreMismatchError("Kho chưa khởi tạo hoặc thuộc ngân hàng khác.")
        yield connection


def receiver_directory(connection: psycopg.Connection) -> dict[str, str]:
    settings = get_settings()
    if settings.signing_key_file is None:
        return {code: code for code in settings.counterparty_banks if code != settings.bank_code}
    row = connection.execute("SELECT value FROM bank_meta WHERE key='receiver_directory'").fetchone()
    return json.loads(row["value"]) if row else {}


def save_directory(banks: dict[str, str]) -> None:
    with connect(write=True) as connection:
        connection.execute(
            "INSERT INTO bank_meta (key, value) VALUES ('receiver_directory', %s) "
            "ON CONFLICT (key) DO UPDATE SET value=excluded.value WHERE bank_meta.value <> excluded.value",
            (json.dumps(banks, ensure_ascii=False, sort_keys=True),),
        )


def seed() -> None:
    # 1. Chạy lịch sử Alembic riêng của ngân hàng trước khi khởi tạo tài khoản.
    settings = get_settings()
    if settings.bank_code not in DEMO_BANKS:
        raise StoreMismatchError(f"Chưa có dữ liệu demo cho {settings.bank_code}.")
    config = Config(str(Path(__file__).parent / "database/alembic.ini"))
    config.attributes["settings"] = settings
    command.upgrade(config, "head")

    # 2. Bổ sung khách hàng mẫu, giữ nguyên số dư và lịch sử đã có.
    with connect(write=True, initialize=True) as connection:
        for number, name in DEMO_ACCOUNTS.items():
            _insert_customer(connection, number, name, number, 100_000_000, DEMO_PASSWORD)

        # 3. Nhân viên không có tài khoản thanh toán. Không cấp quyền cho người dùng trùng tên.
        staff = connection.execute("SELECT id, user_id FROM users LEFT JOIN staff ON users.id=staff.user_id WHERE username='ops'").fetchone()
        if staff is None:
            cursor = connection.execute(
                "INSERT INTO users (username, name, password_hash) VALUES ('ops', %s, %s) RETURNING id",
                (f"Vận hành {settings.bank_code}", hash_password(DEMO_PASSWORD)),
            )
            connection.execute("INSERT INTO staff VALUES (%s)", (cursor.fetchone()["id"],))
        elif staff["user_id"] is None:
            raise StoreMismatchError("Tên ops đã được sử dụng bởi khách hàng.")

        # 4. Chỉ đổi mật khẩu tài khoản mẫu và thu hồi phiên cũ khi mật khẩu thay đổi.
        users = connection.execute("SELECT id, password_hash FROM users WHERE username = ANY(%s)", ([*DEMO_ACCOUNTS, "ops"],))
        for user in users:
            if not verify_password(DEMO_PASSWORD, user["password_hash"]):
                connection.execute("UPDATE users SET password_hash=%s WHERE id=%s", (hash_password(DEMO_PASSWORD), user["id"]))
                connection.execute("DELETE FROM sessions WHERE user_id=%s", (user["id"],))


ACCOUNT_NUMBER = re.compile(r"[A-Za-z0-9-]{4,34}")


def add_customer(username: str, name: str, number: str, balance: int, password: str) -> bool:
    if not username or len(username) > 64 or not name.strip() or not password or balance < 0 or not ACCOUNT_NUMBER.fullmatch(number):
        raise ValueError("Thông tin khách hàng không hợp lệ.")
    with connect(write=True) as connection:
        return _insert_customer(connection, username, name, number, balance, password)


def _insert_customer(connection: psycopg.Connection, username: str, name: str, number: str, balance: int, password: str) -> bool:
    # 1. Chạy lặp lại không ghi đè mật khẩu, tên, số dư hoặc lịch sử đã có.
    user = connection.execute("SELECT id FROM users WHERE username=%s", (username,)).fetchone()
    account = connection.execute("SELECT user_id FROM accounts WHERE number=%s", (number,)).fetchone()
    if user is not None and account is not None and account["user_id"] == user["id"]:
        return False
    if user is not None or account is not None:
        raise StoreMismatchError("Tên đăng nhập hoặc số tài khoản đã thuộc người dùng khác.")

    # 2. Tạo người dùng và tài khoản thanh toán trong cùng transaction.
    password_hash = hash_password(password)
    cursor = connection.execute(
        "INSERT INTO users (username, name, password_hash) VALUES (%s, %s, %s) RETURNING id", (username, name.strip(), password_hash)
    )
    connection.execute("INSERT INTO accounts (user_id, number, balance) VALUES (%s, %s, %s)", (cursor.fetchone()["id"], number, balance))
    return True
