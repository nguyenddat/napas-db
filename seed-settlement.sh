#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
sudo k3s kubectl -n napas exec -i deployment/settlement -- python - < seed/settlement.py
