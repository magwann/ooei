#!/usr/bin/env bash
# Launch ooei_tui using the project's virtual environment.
set -euo pipefail
cd "$(dirname "$0")"
exec ./.venv/bin/python -m ooei_tui
