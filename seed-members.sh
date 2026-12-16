#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077

origin=${1:?Cần địa chỉ cổng thành viên đang chạy, gồm giao thức và cổng.}
k() { sudo k3s kubectl -n napas "$@"; }
state_dir=${XDG_STATE_HOME:-$HOME/.local/state}/napas-seed
install -d -m 0700 "$state_dir/keys"
exec 9>"$state_dir/members.lock"
flock -n 9

run_dir=$(mktemp -d)
forward_pid=
cleanup() {
    if [[ -n $forward_pid ]]; then
        kill "$forward_pid" 2>/dev/null || true
    fi
    rm -f -- "$run_dir"/{admin.env,forward.log}
    rmdir -- "$run_dir"
}
trap cleanup EXIT

admin_key=$(k get secret participants-secrets -o 'jsonpath={.data.NAPAS_PARTICIPANTS_ADMIN_KEY}' | base64 -d)
test -n "$admin_key"
printf 'NAPAS_PARTICIPANTS_ADMIN_KEY=%s\nNAPAS_ADMIN_PARTICIPANTS_URL=http://127.0.0.1:18001\n' "$admin_key" > "$run_dir/admin.env"
unset admin_key

sudo k3s kubectl -n napas port-forward --address 127.0.0.1 svc/participants 18001:8001 > "$run_dir/forward.log" 2>&1 &
forward_pid=$!
for _ in {1..10}; do
    kill -0 "$forward_pid"
    if curl --fail --silent http://127.0.0.1:18001/health >/dev/null; then break; fi
    sleep 1
done
curl --fail --silent http://127.0.0.1:18001/health >/dev/null

portal_ip=$(k get svc member-web -o jsonpath='{.spec.clusterIP}')
portal_port=$(k get svc member-web -o jsonpath='{.spec.ports[0].port}')
image=$(k get deploy participants -o jsonpath='{.spec.template.spec.containers[0].image}')
sudo podman run --pull=never --rm --network host --user "$(id -u):$(id -g)" \
    --env-file "$run_dir/admin.env" -v "$PWD/seed:/seed:ro" -v "$state_dir/keys:/keys" \
    "$image" python /seed/members.py "http://${portal_ip}:${portal_port}" "$origin" /keys
