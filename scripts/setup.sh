#!/usr/bin/env bash
# Installs the pinned packages inside the project. Needs uv; changes nothing on the system.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
cd "$NAVMAP_ROOT"
[ -d .venv ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
. scripts/env.sh # again: Node.js may only exist from this point on
npm ci --no-audit --no-fund
scripts/get-tile-builder.sh
