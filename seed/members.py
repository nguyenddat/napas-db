import os
import secrets
import subprocess
import sys
from pathlib import Path

import httpx

from admin import NAMES, activate, add_idempotency_key, client, participant, register

portal, origin, directory = sys.argv[1:]
key_dir = Path(directory)
os.umask(0o077)
with client() as admin:
    for code in NAMES:
        current = participant(admin, code)
        pending = key_dir / f"{code}.pending"
        if current and current["status"] == "ACTIVE" and not pending.exists():
            print(f"{code}: ACTIVE, giữ nguyên.", flush=True)
            continue
        if current and (
            not pending.exists() or current["status"] not in {"INACTIVE", "ACTIVE"} or current["registration_number"] != f"DEV-{code}"
        ):
            raise SystemExit(f"{code}: có hồ sơ khác dữ liệu demo, dừng seed.")

        if not pending.exists():
            pending.write_text(secrets.token_urlsafe(32), encoding="ascii")
        password = pending.read_text(encoding="ascii")
        if current is None:
            register(admin, code, password)
        if current is None or current["status"] == "INACTIVE":
            # Chỉ công bố mật khẩu demo sau khi khóa riêng đã được nhận qua đường nội bộ.
            admin.put(f"/v1/member/credentials/{code}", json={"password": password}).raise_for_status()
            subprocess.run(
                [sys.executable, str(Path(__file__).parent / "bank/onboard.py"), "--portal", portal, "--origin", origin],
                env={
                    **os.environ,
                    "BANK_DEMO_BANK_CODE": code,
                    "BANK_DEMO_SIGNING_KEY_FILE": str(key_dir / f"{code}.pem"),
                    "BANK_DEMO_MEMBER_PASSWORD": password,
                },
                check=True,
            )
            activate(admin, code)
        demo_password = f"Member-{code[-1]}@12345"
        admin.put(f"/v1/member/credentials/{code}", json={"password": demo_password}).raise_for_status()
        with httpx.Client(
            base_url=portal + "/api/member",
            headers={"Origin": origin},
            timeout=15,
            trust_env=False,
            event_hooks={"request": [add_idempotency_key]},
        ) as member:
            member.post("/login", json={"code": code, "password": demo_password}).raise_for_status()
            profile = member.get("/me")
            profile.raise_for_status()
            if profile.json().get("status") != "ACTIVE" or not profile.json().get("key_registered_at"):
                raise SystemExit(f"{code}: hồ sơ demo chưa hoàn thành onboarding.")
            member.post("/logout").raise_for_status()
        print(f"{code}: xác minh đăng nhập và hồ sơ ACTIVE thành công.", flush=True)
        pending.unlink()
