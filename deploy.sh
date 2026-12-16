#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077

if ! findmnt --mountpoint /srv/napas-db; then
    printf 'Cần mount ổ EBS tại /srv/napas-db trước khi triển khai.\n' >&2
    exit 1
fi

state_dir=${XDG_STATE_HOME:-$HOME/.local/state}/napas-db
install -d -m 0700 "$state_dir"
exec 9>"$state_dir/deploy.lock"
flock -n 9
temp_dir=$(mktemp -d)
trap 'rm -f -- "$temp_dir"/{install-k3s.sh,install-uv.sh,password,ca.crt}; rmdir -- "$temp_dir"' EXIT
sudo -v

if ! command -v k3s >/dev/null; then
    sudo install -d /etc/systemd/system/k3s.service.d
    sudo tee /etc/systemd/system/k3s.service.d/napas-db.conf >/dev/null <<'EOF'
[Unit]
RequiresMountsFor=/srv/napas-db
ConditionPathIsMountPoint=/srv/napas-db
EOF
    curl -fsSLo "$temp_dir/install-k3s.sh" https://get.k3s.io
    sudo env INSTALL_K3S_VERSION='v1.35.11+k3s1' sh "$temp_dir/install-k3s.sh" server \
        --disable traefik --disable servicelb --default-local-storage-path /srv/napas-db/volumes
fi

k() { sudo k3s kubectl "$@"; }
k wait --for=create "node/$(hostname -s)" --timeout=120s
k wait --for=condition=Ready node --all --timeout=180s
k -n kube-system wait --for=create configmap/local-path-config --timeout=120s
k -n kube-system get configmap local-path-config -o 'jsonpath={.data.config\.json}' |
    python3 -c '
import json
import sys

paths = json.load(sys.stdin)["nodePathMap"]
if not paths or any(entry["paths"] != ["/srv/napas-db/volumes"] for entry in paths):
    sys.exit("local-path phải lưu dữ liệu PostgreSQL tại /srv/napas-db/volumes")
'

k apply --server-side -f https://github.com/cloudnative-pg/cloudnative-pg/releases/download/v1.30.3/cnpg-1.30.3.yaml
k -n cnpg-system rollout status deployment/cnpg-controller-manager --timeout=300s
k create namespace napas --dry-run=client -o yaml | k apply -f -

existing_secret=$(k -n napas get secret napas-db-app --ignore-not-found -o name)
if [[ -z $existing_secret ]]; then
    if [[ -n $(k -n napas get clusters.postgresql.cnpg.io napas-db --ignore-not-found -o name) ]]; then
        printf 'Cụm đã tồn tại nhưng thiếu Secret napas-db-app gốc. Hãy khôi phục Secret trước.\n' >&2
        exit 1
    fi
    openssl rand -hex 32 | tr -d '\n' > "$temp_dir/password"
    k -n napas create secret generic napas-db-app --type=kubernetes.io/basic-auth \
        --from-literal=username=napas --from-file=password="$temp_dir/password"
fi

k apply --dry-run=server -f postgres.yaml
k apply -f postgres.yaml
k -n napas wait --for=condition=Ready cluster/napas-db --timeout=300s
k -n napas wait --for='jsonpath={.status.readyInstances}=3' cluster/napas-db --timeout=300s

ca_secret=$(k -n napas get cluster napas-db -o jsonpath='{.status.certificates.serverCASecret}')
test -n "$ca_secret"
k -n napas get secret "$ca_secret" -o jsonpath='{.data.ca\.crt}' | base64 -d > "$temp_dir/ca.crt"
openssl x509 -in "$temp_dir/ca.crt" -noout -fingerprint -sha256
install -m 0644 "$temp_dir/ca.crt" "$PWD/napas-db-ca.crt"
db_ca=$PWD/napas-db-ca.crt

# Alembic dùng đúng bộ revision và model của bản backend này.
schema_commit=896cfed90d96a20f16dc44008459ab43781beeec
schema_dir="$state_dir/schema-$schema_commit"
git init -q "$schema_dir"
if ! git -C "$schema_dir" cat-file -e "$schema_commit^{commit}" 2>/dev/null; then
    git -C "$schema_dir" fetch --depth 1 https://github.com/nguyenddat/napas-app-server.git "$schema_commit"
fi
git -C "$schema_dir" checkout -q --detach "$schema_commit"
test -z "$(git -C "$schema_dir" status --porcelain)"

uv="$state_dir/tools/uv"
if [[ ! -x $uv ]]; then
    curl -fsSLo "$temp_dir/install-uv.sh" https://astral.sh/uv/0.12.7/install.sh
    env UV_NO_MODIFY_PATH=1 UV_INSTALL_DIR="$state_dir/tools" sh "$temp_dir/install-uv.sh"
fi

db_password=$(k -n napas get secret napas-db-app -o jsonpath='{.data.password}' | base64 -d)
if [[ ! $db_password =~ ^[[:xdigit:]]{64}$ ]]; then
    printf 'Secret napas-db-app phải chứa mật khẩu demo gồm 64 ký tự hex.\n' >&2
    exit 1
fi
node_address=$(k get "node/$(hostname -s)" -o 'jsonpath={.status.addresses[?(@.type=="InternalIP")].address}')
test -n "$node_address"
ca_path=$(python3 -c 'from urllib.parse import quote; import sys; print(quote(sys.argv[1], safe="/"))' "$db_ca")

(
    cd "$schema_dir"
    "$uv" sync --locked --no-dev --group database
    export NAPAS_DATABASE_URL="postgresql+psycopg://napas:${db_password}@napas-db.example.internal:30432/napas?hostaddr=${node_address}&sslmode=verify-full&sslrootcert=${ca_path}&connect_timeout=5"
    .venv/bin/alembic -c database/alembic.ini upgrade head
    .venv/bin/alembic -c database/alembic.ini current --check-heads
)

k -n napas get cluster,pods,pvc,svc
