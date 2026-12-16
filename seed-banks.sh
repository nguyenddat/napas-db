#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077

k() { sudo k3s kubectl -n napas "$@"; }
state_dir=${XDG_STATE_HOME:-$HOME/.local/state}/napas-db
install -d -m 0700 "$state_dir"
exec 9>"$state_dir/seed-banks.lock"
flock -n 9
test -f napas-db-ca.crt && test -x .venv/bin/python

primary=$(k get cluster napas-db -o jsonpath='{.status.currentPrimary}')
node_address=$(k get node "$(hostname -s)" -o 'jsonpath={.status.addresses[?(@.type=="InternalIP")].address}')
test -n "$primary" && test -n "$node_address"

password_file=$state_dir/demo-bank-password
if [[ ! -s $password_file ]]; then
    openssl rand -hex 32 > "$password_file"
fi
read -r db_password < "$password_file"
[[ $db_password =~ ^[[:xdigit:]]{64}$ ]]

{
    printf "\\\\set seed_password '%s'\n" "$db_password"
    cat <<'SQL'
SELECT format('CREATE ROLE napas_demo_banks LOGIN PASSWORD %L', :'seed_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'napas_demo_banks')
\gexec

DO $$ BEGIN
    IF EXISTS (
        SELECT FROM pg_database
        WHERE datname IN ('napas_bank_a', 'napas_bank_b', 'napas_bank_c', 'napas_bank_d', 'napas_bank_e')
          AND pg_get_userbyid(datdba) <> 'napas_demo_banks'
    ) THEN
        RAISE EXCEPTION 'Database demo đã tồn tại với chủ sở hữu khác';
    END IF;
END $$;

SELECT format('CREATE DATABASE %I OWNER napas_demo_banks', name)
FROM unnest(ARRAY['napas_bank_a', 'napas_bank_b', 'napas_bank_c', 'napas_bank_d', 'napas_bank_e']) AS name
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = name)
\gexec

SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', datname)
FROM pg_database
WHERE datname IN ('napas_bank_a', 'napas_bank_b', 'napas_bank_c', 'napas_bank_d', 'napas_bank_e')
\gexec
SQL
} | k exec -i "$primary" -- psql -X -U postgres -d postgres -v ON_ERROR_STOP=1 -q

ca_path=$(.venv/bin/python -c 'from urllib.parse import quote; import sys; print(quote(sys.argv[1], safe="/"))' "$PWD/napas-db-ca.crt")
for letter in a b c d e; do
    BANK_DEMO_BANK_CODE="BANK_${letter^^}" \
    BANK_DEMO_DATABASE_URL="postgresql://napas_demo_banks:${db_password}@napas-db.example.internal:30432/napas_bank_${letter}?hostaddr=${node_address}&sslmode=verify-full&sslrootcert=${ca_path}&connect_timeout=5" \
    PYTHONPATH="$PWD/seed/bank" .venv/bin/python - <<'PY'
from config import get_settings
from store import DEMO_ACCOUNTS, connect, seed

seed()
with connect() as connection:
    accounts = connection.execute("SELECT count(*) FROM accounts WHERE number = ANY(%s)", (list(DEMO_ACCOUNTS),)).fetchone()["count"]
    staff = connection.execute("SELECT count(*) FROM staff JOIN users ON users.id = staff.user_id WHERE username = 'ops'").fetchone()["count"]
    if accounts != len(DEMO_ACCOUNTS) or staff != 1:
        raise SystemExit("Thiếu tài khoản demo sau khi seed.")
    print(f"{get_settings().bank_code}: {accounts} tài khoản khách hàng, {staff} tài khoản vận hành nội bộ.")
PY
done
