#!/usr/bin/env bash
# Build ooei_tui into a single file and deploy it to frankenserver.
# Usage: ./deploy.sh [user@host]   (defaults to jphelps@192.168.4.28)
set -euo pipefail
cd "$(dirname "$0")"

HOST="${1:-jphelps@192.168.4.28}"
mkdir -p dist

echo "==> building single-file bundle..."
./.venv/bin/shiv -o dist/ooei_tui.pyz -e ooei_tui.app:main -p "/usr/bin/env python3" . >/dev/null

echo "==> copying to $HOST..."
scp -q dist/ooei_tui.pyz "$HOST:~/ooei_tui.pyz"

echo "==> self-test on the server:"
ssh "$HOST" 'python3 ~/ooei_tui.pyz --selftest'

echo "==> done. Run it on the server with:  python3 ~/ooei_tui.pyz"
