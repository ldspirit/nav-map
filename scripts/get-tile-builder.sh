#!/usr/bin/env bash
# Downloads Planetiler (Apache 2.0) into the project, checked against its known checksum.
# It is one program that brings its own Java. Nothing is installed on the system.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
[ -x "$NAVMAP_PLANETILER" ] && exit 0
archive="$NAVMAP_ROOT/data/tools/planetiler.tar.gz"
mkdir -p "$(dirname "$NAVMAP_PLANETILER")"
curl -fsSL -o "$archive" \
  https://github.com/onthegomap/planetiler/releases/download/v0.12.0/planetiler_linux_amd64.tar.gz
echo "ded5291e8236268d99f7be7679896e68ab5c3a16196a92dfa0c218b9db9bba1b  $archive" | sha256sum -c -
tar xzf "$archive" -C "$(dirname "$NAVMAP_PLANETILER")"
rm "$archive"
