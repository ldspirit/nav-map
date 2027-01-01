#!/usr/bin/env bash
# Runs a command with an empty PostgreSQL/PostGIS server that exists only meanwhile:
#   scripts/with-test-database.sh scripts/accept.sh M2
# It listens on this machine only, and is stopped and deleted afterwards, also after an error.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
bin="$NAVMAP_ROOT/data/tools/postgis/bin"
[ -x "$bin/postgres" ] || { echo "run scripts/get-test-database.sh first" >&2; exit 3; }
mkdir -p "$NAVMAP_ROOT/data/tmp"
server="$(mktemp -d "$NAVMAP_ROOT/data/tmp/postgres-XXXXXX")"
stop() {
  [ ! -f "$server/data/postmaster.pid" ] || "$bin/pg_ctl" -D "$server/data" -m immediate -w stop >/dev/null
  rm -rf "$server"
}
trap stop EXIT
trap 'exit 130' INT TERM HUP
password="$(python -c 'import secrets; print(secrets.token_urlsafe(18))')"
port="$(python -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
(umask 077 && echo "$password" > "$server/password")
"$bin/initdb" -D "$server/data" -U postgres --pwfile "$server/password" --auth scram-sha-256 \
  --encoding UTF8 --locale C.UTF-8 > "$server/log"
# No crash safety: this data is thrown away.
"$bin/pg_ctl" -D "$server/data" -l "$server/log" -w -o "-p $port -c listen_addresses=127.0.0.1 \
  -c unix_socket_directories='' -c fsync=off -c full_page_writes=off" start >/dev/null ||
  { cat "$server/log" >&2; exit 1; }
NAVMAP_TEST_ADMIN_URL="postgres://postgres:$password@127.0.0.1:$port/postgres" "$@"
