#!/usr/bin/env bash
# Runs acceptance tests: scripts/accept.sh M1        all of milestone 1
#                        scripts/accept.sh M1 T3     one test
# Exit code 0: passed. 1: failed. 3: blocked, something needed is missing.
# A blocked test is always named. NAVMAP_CHECKED_ELSEWHERE="T9" says that a blocked test is
# run on another machine, so it does not change the exit code. A test behind a closed gate of
# the roadmap is named too and never counts as passed.
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
cd "$NAVMAP_ROOT" || exit 1

milestone="${1:-}"
only="${2:-}"
case "$milestone:$only" in
  M1: | M1:T[1-7] | M2: | M2:T[1-9] | M2:T10 | M4: | M4:T[1-9] | M4:T1[01]) ;;
  *) echo "usage: scripts/accept.sh M1 [T1..T7] | M2 [T1..T10] | M4 [T1..T11]" >&2; exit 1 ;;
esac

failed=0
blocked=0
waiting=""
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
  echo "PASSED${waiting:+, without $waiting}"
  exit 0
}
# An extract of a fixed day, which Geofabrik keeps, so every run sees the same data.
fixed_extract() { # day, SHA-256
  local file="$NAVMAP_ROOT/data/osm/archive/burkina-faso-$1.osm.pbf"
  if [ ! -f "$file" ]; then
    mkdir -p "$(dirname "$file")"
    curl -fsSL -o "$file.part" "https://download.geofabrik.de/africa/burkina-faso-$1.osm.pbf" &&
      mv "$file.part" "$file" || { echo "FAILED: the extract could not be downloaded"; exit 1; }
  fi
  echo "$2  $file" | sha256sum -c - || exit 1
}
extract="$NAVMAP_ROOT/data/osm/archive/burkina-faso-260101.osm.pbf"
extract_sha=7a605d149a3aa64c39c69322e3ebff1a04c347dd058368e102f91dc262f0466d
# Runs pytest, and reports the tests that it could not run.
pytests() { # log, arguments of pytest
  (cd services/pipeline && python -m pytest -q -s -rs -m acceptance "${@:2}") | tee "$1" || failed=1
  while read -r test reason; do blocked "$test" "$reason"; done < <(
    sed -nE 's/^BLOCKED-TEST (T[0-9]+) (.*)$/\1 \2/p' "$1" | sort -u)
}

if [ -z "$only" ]; then
  step "Migrations parse" python db/check_sql.py
  step "Types, API" types services/api
  [ "$milestone" = M1 ] || step "Types, map page" types services/map-page
  [ "$milestone" = M4 ] && step "Types, private preview" types services/address-preview
  step "Fast tests, API" vitest services/api tests/m01.local.test.ts
  step "Fast tests, pipeline" in_folder services/pipeline python -m pytest -q
  [ "$milestone" = M1 ] || step "Fast tests, map page" vitest services/map-page
fi

if [ "$milestone" = M1 ]; then
  if [ -z "${NAVMAP_TEST_ADMIN_URL:-}" ]; then
    blocked "${only:-T1 to T7}" "needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL."
  else
    step "Database tests ${only:-T1 to T7}" vitest services/api tests/m01.db.test.ts ${only:+-t "$only "}
  fi
  finish
fi

if [ "$milestone" = M4 ]; then
  out="$NAVMAP_ROOT/data/accept-m4"
  rm -rf "$out" && mkdir -p "$out"
  export NAVMAP_ENV=testing NAVMAP_TEST_OUT="$out"
  select=(${only:+-k "_${only}_"})
  case "$only" in "" | T4) step "T4, the prototype's tests" in_folder services/pipeline python -m pytest -q \
    tests/test_numbering.py tests/test_pnumber.py ;; esac
  case "$only" in "" | T[1-3] | T[6-8])
    echo "== Acceptance tests on a hand-made town"
    pytests "$out/town.log" tests/test_m04_town.py "${select[@]}" ;;
  esac
  case "$only" in "" | T3 | T5 | T6 | T8 | T9 | T11)
    fixed_extract 260101 "$extract_sha"
    fixed_extract 250101 e580ed1377fc7d5fafe339201c18ca3a3956d005244c49e37a2a6ed18087252d
    export NAVMAP_BUILDINGS="$NAVMAP_ROOT/data/buildings"
    step "Building outlines" in_folder services/pipeline python -m addressing fetch --area burkina-faso
    [ "$failed" = 0 ] || finish
    export NAVMAP_TEST_BUILDINGS="$NAVMAP_BUILDINGS/burkina-faso/buildings.parquet" NAVMAP_TEST_EXTRACT="$extract" \
      NAVMAP_TEST_EARLIER_EXTRACT="$NAVMAP_ROOT/data/osm/archive/burkina-faso-250101.osm.pbf"
    # The public page and its map, as the last run of milestone 2 left them.
    [ ! -d data/accept/static-page ] || export NAVMAP_TEST_PAGE="$NAVMAP_ROOT/data/accept/static-page"
    echo "== Acceptance tests on the two districts"
    # Plain asserts: the log of a CI run is public, and a failing comparison would print addresses.
    pytests "$out/districts.log" tests/test_m04_acceptance.py --assert=plain "${select[@]}" ;;
  esac
  case "$only" in "" | T11)
    step "T11, the preview's server and page" vitest services/address-preview
    if [ -f "$out/preview/preview.json" ] && [ -f data/accept/pack-folder ]; then
      NAVMAP_TEST_PACK="$(cat data/accept/pack-folder)"; export NAVMAP_TEST_PACK
      step "T11, room for names and numbers" vitest services/address-preview --config vitest.labels.config.ts
      if reason="$(in_folder services/map-page node tests/browser.ts 2>&1)"; then
        step "T11, in a browser" vitest services/address-preview --config vitest.browser.config.ts
      else
        blocked T11 "needs a browser for its last part. $reason"
      fi
    else
      blocked T11 "needs the export, and the map of milestone 2 in data/accept"
    fi ;;
  esac
  case "$only" in "" | T10)
    waiting="T10 (gate G9)"
    echo "WAITING: M4 T10 needs a person who checks the two lists per district. Gate G9 is closed." >&2
    [ "$only" != T10 ] || exit 3 ;;
  esac
  finish
fi

fixed_extract 260101 "$extract_sha"
out="$NAVMAP_ROOT/data/accept"
rm -rf "$out" && mkdir -p "$out"
export NAVMAP_TEST_EXTRACT="$extract" NAVMAP_ENV=testing NAVMAP_TEST_OUT="$out"

select=()
case "$only" in "") ;; T10) select=(-k test_static_page) ;; *) select=(-k "test_${only}_") ;; esac
echo "== Acceptance tests ${only:-T1 to T9}"
pytests "$out/pytest.log" tests/test_m02_acceptance.py "${select[@]}"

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
