#!/usr/bin/env bash
# Runs acceptance tests: scripts/accept.sh M1        all of milestone 1
#                        scripts/accept.sh M1 T3     one test
# Exit code 0: passed. 1: failed. 3: blocked, something needed is missing.
# A blocked test is always named. NAVMAP_CHECKED_ELSEWHERE="T9" says that a blocked test is
# run on another machine, so it does not change the exit code.
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
cd "$NAVMAP_ROOT" || exit 1

milestone="${1:-}"
only="${2:-}"
case "$milestone:$only" in
  M1: | M1:T[1-7] | M2: | M2:T[1-9] | M2:T10) ;;
  *) echo "usage: scripts/accept.sh M1 [T1..T7] | M2 [T1..T10]" >&2; exit 1 ;;
esac

failed=0
blocked=0
step() { echo "== $1"; shift; "$@" || failed=1; }
in_folder() { (cd "$1" && shift && "$@"); }
vitest() { in_folder "$1" node ../../node_modules/vitest/vitest.mjs run "${@:2}"; }
types() { in_folder "$1" node ../../node_modules/typescript/bin/tsc --noEmit -p .; }
blocked() { # test, reason
  echo "BLOCKED: $milestone $1 $2" >&2
  case " ${NAVMAP_CHECKED_ELSEWHERE:-} " in *" $1 "*) echo "  ($1 is checked on another machine, see the journal)" ;; *) blocked=1 ;; esac
}
finish() {
  [ "$failed" = 0 ] || { echo "FAILED"; exit 1; }
  [ "$blocked" = 0 ] || { echo "NOT COMPLETE: the tests above are blocked, everything else passed"; exit 3; }
  echo "PASSED"
  exit 0
}

if [ -z "$only" ]; then
  step "Migrations parse" python db/check_sql.py
  step "Types, API" types services/api
  [ "$milestone" = M2 ] && step "Types, map page" types services/map-page
  step "Fast tests, API" vitest services/api tests/m01.local.test.ts
  step "Fast tests, pipeline" in_folder services/pipeline python -m pytest -q
  [ "$milestone" = M2 ] && step "Fast tests, map page" vitest services/map-page
fi

if [ "$milestone" = M1 ]; then
  if [ -z "${NAVMAP_TEST_ADMIN_URL:-}" ]; then
    blocked "${only:-T1 to T7}" "needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL."
  else
    step "Database tests ${only:-T1 to T7}" vitest services/api tests/m01.db.test.ts ${only:+-t "$only "}
  fi
  finish
fi

# Milestone 2 uses one fixed extract, which Geofabrik keeps, so every run sees the same data.
extract="$NAVMAP_ROOT/data/osm/archive/burkina-faso-260101.osm.pbf"
if [ ! -f "$extract" ]; then
  mkdir -p "$(dirname "$extract")"
  curl -fsSL -o "$extract.part" https://download.geofabrik.de/africa/burkina-faso-260101.osm.pbf &&
    mv "$extract.part" "$extract" || { echo "FAILED: the extract could not be downloaded"; exit 1; }
fi
echo "7a605d149a3aa64c39c69322e3ebff1a04c347dd058368e102f91dc262f0466d  $extract" | sha256sum -c - || exit 1
out="$NAVMAP_ROOT/data/accept"
rm -rf "$out" && mkdir -p "$out"
export NAVMAP_TEST_EXTRACT="$extract" NAVMAP_ENV=testing NAVMAP_TEST_OUT="$out"

select=()
case "$only" in "") ;; T10) select=(-k test_static_page) ;; *) select=(-k "test_${only}_") ;; esac
echo "== Acceptance tests ${only:-T1 to T9}"
(cd services/pipeline && python -m pytest -q -s -rs -m acceptance tests/test_m02_acceptance.py "${select[@]}") |
  tee "$out/pytest.log" || failed=1
while read -r test reason; do blocked "$test" "$reason"; done < <(
  sed -nE 's/^BLOCKED-TEST (T[0-9]+) (.*)$/\1 \2/p' "$out/pytest.log")

if [ -z "$only" ] || [ "$only" = T10 ]; then
  if [ "$failed" = 0 ]; then
    echo "== Acceptance test T10, in a browser"
    if reason="$(in_folder services/map-page node tests/browser.ts 2>&1)"; then
      vitest services/map-page --config vitest.browser.config.ts || failed=1
    else
      blocked T10 "needs a browser. $reason"
    fi
  fi
fi
finish
