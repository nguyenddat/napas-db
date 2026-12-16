import json
import os
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5

base = "http://127.0.0.1:8003/v1/settlement"
headers = {"X-Admin-Key": os.environ["NAPAS_SETTLEMENT_ADMIN_KEY"], "Content-Type": "application/json"}


def api(path, data=None, request_id=None):
    request_headers = dict(headers)
    if request_id:
        request_headers["Idempotency-Key"] = request_id
    body = json.dumps(data).encode() if data is not None else None
    with urlopen(Request(base + path, data=body, headers=request_headers), timeout=30) as response:
        return json.load(response)


existing = {account["bank"] for account in api("/accounts")}
for letter in "ABCDE":
    bank = f"BANK_{letter}"
    if bank in existing:
        print(f"{bank}: đã có tài khoản quyết toán, giữ nguyên.", flush=True)
        continue
    request_id = str(uuid5(NAMESPACE_URL, f"napas-demo/settlement/initial-funding/v1/{bank}"))
    api("/fundings", {"bank": bank, "amount": 100_000_000}, request_id)
    print(f"{bank}: đã nạp 100.000.000 VND vào sổ quyết toán.", flush=True)

audit = api("/reconciliation")
if not audit["balanced"] or int(audit["balance_difference"]) != 0:
    raise SystemExit("Sổ quyết toán chưa cân bằng sau seed.")
print(json.dumps(audit, ensure_ascii=False), flush=True)
