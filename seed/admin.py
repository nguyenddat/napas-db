import argparse
import os
import sys
from uuid import uuid4

import httpx

PARTICIPANTS = os.environ.get("NAPAS_ADMIN_PARTICIPANTS_URL", "http://participants:8001").rstrip("/")
NAMES = {f"BANK_{letter}": f"Ngân hàng mô phỏng {letter}" for letter in "ABCDE"}


def add_idempotency_key(request: httpx.Request) -> None:
    # Mỗi lệnh ghi của công cụ là một thao tác mới với Idempotency-Key riêng; chạy lại công cụ dựa vào kiểm tra trạng thái hiện có.
    if request.method in {"POST", "PATCH"} and "idempotency-key" not in request.headers:
        request.headers["Idempotency-Key"] = str(uuid4())


def client() -> httpx.Client:
    key = os.environ.get("NAPAS_PARTICIPANTS_ADMIN_KEY")
    if not key:
        raise SystemExit("Thiếu NAPAS_PARTICIPANTS_ADMIN_KEY.")
    return httpx.Client(
        base_url=PARTICIPANTS, headers={"X-Admin-Key": key}, timeout=15, trust_env=False, event_hooks={"request": [add_idempotency_key]}
    )


def participant(admin: httpx.Client, code: str) -> dict | None:
    response = admin.get(f"/v1/participants/{code}")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def register(admin: httpx.Client, code: str, password: str) -> None:
    # 1. Tạo hồ sơ (dùng lại hồ sơ PENDING cùng số đăng ký) và phê duyệt thành thành viên INACTIVE; khóa nằm trong escrow.
    if participant(admin, code) is None:
        pending = admin.get("/v1/membership-applications", params={"status": "PENDING", "limit": 100})
        pending.raise_for_status()
        matches = [item for item in pending.json() if item["registration_number"] == f"DEV-{code}"]
        if matches:
            identifier = matches[0]["id"]
        else:
            created = admin.post(
                "/v1/membership-applications",
                json={
                    "legal_name": NAMES.get(code, code),
                    "registration_number": f"DEV-{code}",
                    "representative_name": "Đại diện demo",
                    "technical_contact_name": "Kỹ thuật demo",
                    "technical_contact_email": f"{code.lower()}@example.test",
                    "document_refs": ["dev-only"],
                },
            )
            created.raise_for_status()
            identifier = created.json()["id"]
        admin.post(
            f"/v1/membership-applications/{identifier}/approve", json={"participant_code": code, "reason": "Onboarding môi trường dev"}
        ).raise_for_status()
    # 2. Cấp mật khẩu cổng thành viên; NAPAS giao mật khẩu này cho ngân hàng ngoài hệ thống.
    admin.put(f"/v1/member/credentials/{code}", json={"password": password}).raise_for_status()
    print(f"{code}: {participant(admin, code)['status']}, đã cấp mật khẩu cổng thành viên.", flush=True)


def activate(admin: httpx.Client, code: str) -> None:
    # 3. Chỉ kích hoạt được sau khi ngân hàng đã chứng minh sở hữu khóa; participants trả 409 nếu chưa.
    current = participant(admin, code)
    if current is None:
        raise SystemExit(f"{code}: chưa đăng ký.")
    if current["status"] != "ACTIVE":
        response = admin.patch(f"/v1/participants/{code}/status", json={"status": "ACTIVE", "reason": "Onboarding môi trường dev"})
        if response.status_code != 200:
            raise SystemExit(f"{code}: kích hoạt thất bại ({response.status_code}) {response.text}")
    print(f"{code}: ACTIVE", flush=True)


def set_status(admin: httpx.Client, code: str, status: str, reason: str) -> None:
    response = admin.patch(f"/v1/participants/{code}/status", json={"status": status, "reason": reason})
    if response.status_code != 200:
        raise SystemExit(f"{code}: đổi trạng thái thất bại ({response.status_code}) {response.text}")
    print(f"{code}: {status}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Công cụ quản trị thành viên NAPAS cho môi trường dev.")
    commands = parser.add_subparsers(dest="command", required=True)
    register_parser = commands.add_parser("register")
    register_parser.add_argument("code")
    register_parser.add_argument("--password", required=True)
    commands.add_parser("activate").add_argument("code")
    status_parser = commands.add_parser("status")
    status_parser.add_argument("code")
    status_parser.add_argument("state", choices=["ACTIVE", "SUSPENDED", "TERMINATED"])
    status_parser.add_argument("--reason", default="Thao tác quản trị dev")
    commands.add_parser("show").add_argument("code")
    arguments = parser.parse_args()
    with client() as admin:
        if arguments.command == "register":
            register(admin, arguments.code, arguments.password)
        elif arguments.command == "activate":
            activate(admin, arguments.code)
        elif arguments.command == "status":
            set_status(admin, arguments.code, arguments.state, arguments.reason)
        else:
            print(participant(admin, arguments.code) or f"{arguments.code}: chưa đăng ký", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
