#!/usr/bin/env bash
# Puts PostgreSQL with PostGIS for local tests in data/tools/postgis, from the exact packages in
# db/test-database.lock. Nothing is installed on the system and nothing is started.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
target="$NAVMAP_ROOT/data/tools/postgis"
[ -x "$target/bin/postgres" ] && exit 0
installer="$NAVMAP_ROOT/data/tools/micromamba-2.10.0-1/micromamba"
mkdir -p "$(dirname "$installer")" "$NAVMAP_ROOT/data/scratch/conda-home"
curl -fsSL -o "$installer" \
  https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-linux-64
echo "73ffc9f5294c552c6abf3c647a014e3076a19e6dccd01286302e923a1cba9d1d  $installer" | sha256sum -c -
chmod +x "$installer"
# The installer notes its environments in the home folder, so it gets one inside the project.
HOME="$NAVMAP_ROOT/data/scratch/conda-home" MAMBA_ROOT_PREFIX="$NAVMAP_ROOT/data/tools/conda" \
  CONDA_PKGS_DIRS="$NAVMAP_ROOT/data/cache/conda" \
  "$installer" create -y -q --no-rc -p "$target" -f "$NAVMAP_ROOT/db/test-database.lock" </dev/null
"$target/bin/postgres" --version
