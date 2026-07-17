#!/usr/bin/env bash
# Build servctl into a single file and deploy it to frankenserver.
# Usage: ./deploy.sh [user@host]   (defaults to jphelps@192.168.4.28)
set -euo pipefail
cd "$(dirname "$0")"

HOST="${1:-jphelps@192.168.4.28}"
mkdir -p dist

echo "==> building single-file bundle..."
./.venv/bin/shiv -o dist/servctl.pyz -e servctl.app:main -p "/usr/bin/env python3" . >/dev/null

echo "==> copying to $HOST..."
scp -q dist/servctl.pyz "$HOST:~/servctl.pyz"

echo "==> self-test on the server:"
ssh "$HOST" 'python3 ~/servctl.pyz --selftest'

echo "==> done. Run it on the server with:  python3 ~/servctl.pyz"
