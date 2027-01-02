#!/usr/bin/env bash
# The private preview of generated street names and house numbers. Test data, this machine only.
#   scripts/address-preview.sh build         makes it again, in data/address-preview
#   scripts/address-preview.sh serve [port]  shows it until Ctrl-C (default port 8790)
# "build" needs scripts/get-test-database.sh, a map version made by "python -m mapdata refresh",
# and that version's OpenStreetMap extract. The database exists only while it runs.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
home="$NAVMAP_ROOT/data/address-preview"
case "${1:-}" in
  build)
    pack="$(realpath "$NAVMAP_ROOT/data/map/burkina-faso/current/pack")"
    wanted="$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["source_sha256"])' "$pack/manifest.json")"
    extract=""
    for file in "$NAVMAP_ROOT"/data/osm/*.osm.pbf "$NAVMAP_ROOT"/data/osm/archive/*.osm.pbf \
                "$NAVMAP_ROOT"/data/map/burkina-faso/source/*.osm.pbf; do
      [ -f "$file" ] && [ "$(sha256sum < "$file" | cut -d' ' -f1)" = "$wanted" ] && { extract="$file"; break; }
    done
    [ -n "$extract" ] || { echo "the extract of the current map version was not found" >&2; exit 1; }
    export NAVMAP_BUILDINGS="$NAVMAP_ROOT/data/buildings"
    (cd "$NAVMAP_ROOT/services/pipeline" && python -m addressing fetch --area burkina-faso)
    mkdir -p "$home"
    rm -rf "$home/.new" && mkdir "$home/.new"
    (cd "$NAVMAP_ROOT/services/pipeline" && "$NAVMAP_ROOT/scripts/with-test-database.sh" \
      python tests/make_preview.py "$extract" "$NAVMAP_BUILDINGS/burkina-faso/buildings.parquet" "$home/.new/export")
    echo "$pack" > "$home/.new/pack-folder"
    rm -rf "$home/current" && mv "$home/.new" "$home/current"
    echo "ready: scripts/address-preview.sh serve"
    ;;
  serve)
    [ -d "$home/current" ] || { echo "run scripts/address-preview.sh build first" >&2; exit 1; }
    NAVMAP_PREVIEW="$home/current/export" NAVMAP_PACK="$(cat "$home/current/pack-folder")" \
      NAVMAP_PORT="${2:-8790}" exec node "$NAVMAP_ROOT/services/address-preview/src/main.ts"
    ;;
  *) sed -n '2,6s/^# \{0,1\}//p' "$0" >&2; exit 1 ;;
esac
