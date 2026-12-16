import argparse
import base64
import os
import sys
from uuid import uuid4

import httpx
from config import get_settings
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def add_idempotency_key(request: httpx.Request) -> None:
    # Mỗi lệnh ghi của onboarding là một thao tác mới với Idempotency-Key riêng; chạy lại onboarding dựa vào kiểm tra trạng thái hiện có.
    if request.method in {"POST", "PATCH"} and "idempotency-key" not in request.headers:
        request.headers["Idempotency-Key"] = str(uuid4())


def main() -> None:
    parser = argparse.ArgumentParser(description="Ngân hàng nhận khóa từ cổng thành viên NAPAS và chứng minh sở hữu khóa.")
    parser.add_argument("--portal", default=os.environ.get("BANK_DEMO_PORTAL_URL", "http://127.0.0.1:3000"))
    parser.add_argument("--origin", default=os.environ.get("BANK_DEMO_PORTAL_ORIGIN"))
    arguments = parser.parse_args()
    settings = get_settings()
    password = os.environ.get("BANK_DEMO_MEMBER_PASSWORD")
    if settings.signing_key_file is None or not password:
        raise SystemExit("Cần BANK_DEMO_SIGNING_KEY_FILE và BANK_DEMO_MEMBER_PASSWORD (mật khẩu cổng thành viên do NAPAS cấp).")
    key_path = settings.signing_key_file
    origin = arguments.origin or arguments.portal.rstrip("/")
    with httpx.Client(
        base_url=arguments.portal.rstrip("/") + "/api/member",
        headers={"Origin": origin},
        timeout=20,
        trust_env=False,
        event_hooks={"request": [add_idempotency_key]},
    ) as portal:
        # 1. Đăng nhập cổng thành viên bằng phiên riêng của ngân hàng; không dùng quyền quản trị NAPAS.
        login = portal.post("/login", json={"code": settings.bank_code, "password": password})
        if login.status_code != 200:
            raise SystemExit(f"{settings.bank_code}: đăng nhập cổng thành viên thất bại ({login.status_code}).")
        profile = portal.get("/me").json()
        if profile.get("key_registered_at") and key_path.exists():
            print(f"{settings.bank_code}: đã chứng minh sở hữu khóa, trạng thái {profile.get('status')}.", flush=True)
            return

        # 2. Nhận khóa riêng một lần và lưu vào kho khóa của ngân hàng; lần chạy lại dùng tệp đã lưu.
        if not key_path.exists():
            claimed = portal.post("/private-key")
            if claimed.status_code != 200:
                raise SystemExit(f"{settings.bank_code}: không nhận được khóa ({claimed.status_code}) và kho khóa chưa có PEM; cần xử lý thủ công.")
            key_path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                stream.write(claimed.text)
        signer = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if not isinstance(signer, Ed25519PrivateKey):
            raise SystemExit(f"{settings.bank_code}: tệp khóa không phải Ed25519.")

        # 3. Ký challenge để NAPAS xác nhận ngân hàng giữ đúng khóa trước khi quản trị kích hoạt.
        challenge = portal.post("/key-challenge")
        challenge.raise_for_status()
        text = challenge.json()["challenge"]
        proof = portal.post("/key-registration", json={"challenge": text, "signature": base64.b64encode(signer.sign(text.encode("ascii"))).decode()})
        if proof.status_code != 200:
            raise SystemExit(f"{settings.bank_code}: NAPAS từ chối bằng chứng sở hữu khóa ({proof.status_code}).")
        print(f"{settings.bank_code}: đã nhận khóa và chứng minh sở hữu; chờ NAPAS kích hoạt ACTIVE.", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
