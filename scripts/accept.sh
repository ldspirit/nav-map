#!/usr/bin/env bash
# Runs acceptance tests: scripts/accept.sh M1        all of milestone 1
#                        scripts/accept.sh M1 T3     one test
# Exit code 0: passed. 1: failed. 3: blocked, something needed is missing.
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
cd "$NAVMAP_ROOT" || exit 1

milestone="${1:-}"
only="${2:-}"
if [ "$milestone" != "M1" ] || ! [[ "$only" =~ ^(T[1-7])?$ ]]; then
  echo "usage: scripts/accept.sh M1 [T1..T7]" >&2
  exit 1
fi

vitest() { (cd services/api && node ../../node_modules/vitest/vitest.mjs run "$@"); }

failed=0
if [ -z "$only" ]; then
  echo "== Migrations parse"; python db/check_sql.py || failed=1
  echo "== Types"; (cd services/api && node ../../node_modules/typescript/bin/tsc --noEmit -p .) || failed=1
  echo "== Tests without a database"; vitest tests/m01.local.test.ts || failed=1
  echo "== Addressing prototype"; (cd services/pipeline && python -m pytest -q) || failed=1
fi

if [ -z "${NAVMAP_TEST_ADMIN_URL:-}" ]; then
  [ "$failed" = 0 ] || { echo "FAILED"; exit 1; }
  echo "BLOCKED: M1 ${only:-T1 to T7} need PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL." >&2
  exit 3
fi
echo "== Database tests ${only:-T1 to T7}"
vitest tests/m01.db.test.ts ${only:+-t "$only "} || failed=1
[ "$failed" = 0 ] && echo "PASSED" || { echo "FAILED"; exit 1; }
