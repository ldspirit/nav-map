# Project-local tools only. Source this file: . scripts/env.sh
# Python comes from .venv; Node.js comes from the nodejs-wheel-binaries package in it
# when the system has none. Caches stay in the ignored data/ folder.
NAVMAP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export NAVMAP_ROOT
export UV_CACHE_DIR="$NAVMAP_ROOT/data/cache/uv"
export npm_config_cache="$NAVMAP_ROOT/data/cache/npm"
# The map tile builder is one program that brings its own Java and unpacks it in its cache.
export PLANETILER_CACHE_DIR="$NAVMAP_ROOT/data/cache/planetiler"
export NAVMAP_PLANETILER="$NAVMAP_ROOT/data/tools/planetiler-0.12.0/planetiler"
[ -d "$NAVMAP_ROOT/.venv/bin" ] && export PATH="$NAVMAP_ROOT/.venv/bin:$PATH"

_navmap_node="$(echo "$NAVMAP_ROOT"/.venv/lib/python3*/site-packages/nodejs_wheel)"
# A Windows npm found through WSL is never used: it would run outside Linux.
if [ -x "$_navmap_node/bin/node" ] && ! node --version >/dev/null 2>&1; then
  export PATH="$_navmap_node/bin:$PATH"
  # The npm shortcut in that package is broken; call npm's own entry point.
  npm() { node "$_navmap_node/lib/node_modules/npm/bin/npm-cli.js" "$@"; }
  export _navmap_node
  export -f npm
fi
