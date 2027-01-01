"""Milestone 4 on the two real districts: T3, T5, T6, T8, T9 and the data half of T11.

Reserved numbers and generated names are private, and the log of a CI run of this repository
is public. So these tests compare and print counts only. A failing one never shows an address.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np
import psycopg
import pytest
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point

from addressing.area import load_area
from addressing.footprints import read
from addressing.naming import key, language, refused
from addressing.preview import LABEL, export_preview
from addressing.streets import GROUPS
from m04_tools import (ADMIN, TEST_ATTACH_M, TEST_CONFIDENCE, TO_METRES, change_settings, fresh_databases, load_extract,
                       run_districts)

pytestmark = pytest.mark.acceptance
ROOT = Path(__file__).resolve().parents[3]
AREA = load_area("burkina-faso")
MARK = "from OpenStreetMap, to be confirmed by Luc"


def blocked(tests: str, reason: str) -> None:
    for test in tests.split():
        print(f"\nBLOCKED-TEST {test} {reason}")  # accept.sh reports it
    pytest.skip(reason)


def record(name: str, value: object) -> None:
    """Measurements for the journal: counts only."""
    print(f"\nRECORD {name}: {json.dumps(value)}")


def rows(url: str, sql: str, *values) -> list[tuple]:
    with psycopg.connect(url) as db:
        return db.execute(sql, values).fetchall()


def metres(wkb) -> LineString:
    return LineString([TO_METRES(*p) for p in shapely.get_coordinates(shapely.from_wkb(bytes(wkb)))])


class World:
    """The two districts, numbered in fresh databases."""

    def __init__(self, work: Path, extract: Path) -> None:
        self.work, self.buildings = work, Path(os.environ["NAVMAP_TEST_BUILDINGS"])
        self.urls = fresh_databases()
        self.platform, self.osm = self.urls["platformAdmin"], self.urls["osmAdmin"]
        load_extract(self.urls, extract, work)
        change_settings(self.urls, TEST_CONFIDENCE, TEST_ATTACH_M, "labelled test data")
        self.summaries = self.run()

    def run(self) -> dict[str, dict]:
        return {name: summary.as_dict() for name, summary in run_districts(self.urls, self.buildings).items()}

    def addresses(self) -> dict[str, tuple]:
        """Every building that has a house number, by its name in the dataset."""
        return {ref: tuple(rest) for ref, *rest in rows(
            self.platform, "select v.source_ref, n.number, n.suffix, n.side, n.distance_m, s.name_source, s.name,"
            " s.street_type, s.direction, s.osm_way_ids from place.footprint f join place.provenance v on v.id = f.provenance_id"
            " join place.address_number n on n.property_id = f.property_id and n.superseded_at is null"
            " join place.street s on s.id = n.street_id")}

    def stored(self) -> dict[str, dict]:
        """What a later run must never change."""
        return {
            "numbers": dict(rows(self.platform, "select id, (street_id, property_id, number, suffix, side, distance_m,"
                                                " superseded_at is null)::text from place.address_number")),
            "streets": dict(rows(self.platform, "select id, (name_source, name, street_type, direction, numbering_start)::text"
                                                " from place.street")),
            "properties": dict(rows(self.platform, "select id, (location, confidence, merged_into)::text from place.property")),
            "buildings": dict(rows(self.platform, "select id, property_id::text from place.footprint"))}


@pytest.fixture(scope="session")
def work(tmp_path_factory) -> Path:
    if not ADMIN:
        blocked("T3 T5 T6 T8 T9 T11", "needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL.")
    return tmp_path_factory.mktemp("m4")


@pytest.fixture(scope="session")
def now(work) -> World:
    """The same extract is numbered twice, each time from nothing. The second one stays."""
    extract = Path(os.environ["NAVMAP_TEST_EXTRACT"])
    before = World(work, extract)
    first = before.addresses()
    world = World(work, extract)
    world.first_time = first
    record("run", world.summaries)
    return world


def check_numbers(world: World) -> dict[str, int]:
    """T5: on every numbered street the numbers are unique, have the right parity, and rise."""
    streets = defaultdict(list)
    for street, number, suffix, side, distance in rows(
            world.platform, "select street_id, number, suffix, side, distance_m from place.address_number"):
        streets[street].append((float(distance), number, suffix, side))
    repeated = wrong_side = falling = 0
    for numbers in streets.values():
        labels = [(number, suffix) for _, number, suffix, _ in numbers]
        repeated += len(labels) - len(set(labels))
        wrong_side += sum((number % 2 == 1) != (side == "left") for _, number, _, side in numbers)
        for side in ("left", "right"):
            walk = [number for _, number, _, on in sorted(numbers) if on == side]
            falling += sum(b < a for a, b in zip(walk, walk[1:]))
    return {"streets": len(streets), "numbers": sum(map(len, streets.values())), "repeated": repeated,
            "wrong_side": wrong_side, "falling": falling}


def test_T5_numbers_are_unique_on_the_right_side_and_rise_with_distance(now):
    found = check_numbers(now)
    record("numbers", found)
    assert found["numbers"] > 15_000 and found["streets"] > 900
    assert (found["repeated"], found["wrong_side"], found["falling"]) == (0, 0, 0)
    for name, summary in now.summaries.items():
        assert summary["numbers"] > 5_000, name


def test_T5_the_same_measured_again_on_the_roads_themselves(now):
    """Streets of a single road, measured with OpenStreetMap's own line instead of the stored distances."""
    lines = {way: metres(line) for way, line in rows(
        now.osm, "select way_id, st_asbinary(line) from osm.road where way_id = any(%s)",
        [way for (ways,) in rows(now.platform, "select osm_way_ids from place.street") for way in ways])}
    places = defaultdict(list)
    for way, x, y, number, side, direction, start_x, start_y in rows(
            now.platform, "select s.osm_way_ids[1], st_x(p.location), st_y(p.location), n.number, n.side, s.direction,"
            " st_x(s.numbering_start), st_y(s.numbering_start) from place.address_number n join place.property p"
            " on p.id = n.property_id join place.street s on s.id = n.street_id where cardinality(s.osm_way_ids) = 1"):
        places[way, direction, start_x, start_y].append((Point(TO_METRES(x, y)), number, side))
    streets = numbers = wrong_start = wrong_side = falling = corners = 0
    for (way, direction, *start), houses in places.items():
        line = lines[way]
        if line.is_ring:
            continue
        (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
        north_south = abs(y1 - y0) >= abs(x1 - x0)
        first = max(line.coords[0], line.coords[-1], key=lambda p: p[1] if north_south else p[0])
        wrong_start += math.dist(first, TO_METRES(*start)) > 0.1 or direction != (
            "north_to_south" if north_south else "east_to_west")
        if line.coords[0] != first:
            line = LineString(line.coords[::-1])
        streets += 1
        vertices = [line.project(Point(c)) for c in line.coords]
        walk = {"left": [], "right": []}
        for point, number, side in houses:
            numbers += 1
            at = line.project(point)
            walk[side].append((at, number))
            if min(abs(at - v) for v in vertices) < 0.01:  # opposite a bend or an end both sides are possible
                corners += 1
                continue
            (ax, ay), (bx, by) = (line.interpolate(at + d).coords[0] for d in (-0.005, 0.005))
            left = (bx - ax) * (point.y - ay) - (by - ay) * (point.x - ax) > 0
            wrong_side += left != (side == "left")
        for houses_there in walk.values():
            houses_there.sort()
            falling += sum(b < a and q - p > 0.05 for (p, a), (q, b) in zip(houses_there, houses_there[1:]))
    record("measured on the roads", {"streets": streets, "numbers": numbers, "opposite_a_bend_or_end": corners})
    assert streets > 500 and numbers > 8_000 and corners < numbers / 4
    assert (wrong_start, wrong_side, falling) == (0, 0, 0)


def test_T3_everything_has_a_source_and_nothing_is_from_openstreetmap(now):
    sources = rows(now.platform, "select v.source, v.licence, count(*), count(v.obtained_on), count(v.source_ref)"
                                 " from place.provenance v group by 1, 2 order by 1")
    counts = {table: rows(now.platform, f"select count(*), count(provenance_id) from place.{table}")[0]
              for table in ("footprint", "property", "street")}
    record("provenance", {"sources": sources, **counts})
    assert [row[:2] for row in sources] == [("open_buildings", "CC-BY-4.0"), ("platform_processing", "Proprietary")]
    assert all(total == dated == named for *_, total, dated, named in sources)
    assert all(total == with_source > 0 for total, with_source in counts.values())
    assert sources[0][2] == counts["footprint"][0]  # one record for each building
    # Every stored outline is one of the dataset, and none is an OpenStreetMap building.
    bounds = [d.bounds for d in AREA.districts]
    dataset = {f.ref for b in bounds for f in read(now.buildings, b, AREA.footprints.least_confidence)}
    stored = {ref for (ref,) in rows(now.platform, "select v.source_ref from place.footprint f join place.provenance v"
                                                   " on v.id = f.provenance_id")}
    missing, foreign = len(dataset - stored), len(stored - dataset)
    assert (missing, foreign) == (0, 0)
    mine = np.array([shapely.normalize(shapely.from_wkb(bytes(w))) for (w,) in rows(
        now.platform, "select st_asbinary(outline) from place.footprint")])
    corners = {tuple(np.round(shapely.get_coordinates(shape), 7).ravel()) for shape in mine}
    theirs = [shapely.normalize(shapely.from_wkb(bytes(w))) for w, in (row for b in bounds for row in rows(
        now.osm, "select st_asbinary(outline) from osm.building where outline && st_makeenvelope(%s, %s, %s, %s, 4326)", *b))]
    copied = sum(tuple(np.round(shapely.get_coordinates(shape), 7).ravel()) in corners for shape in theirs)
    record("openstreetmap buildings compared", len(theirs))
    assert len(theirs) > 5_000 and copied == 0


def test_T8_streets_with_house_numbers_are_left_alone_and_nothing_reserved_is_public(now):
    west, south, east, north = AREA.district("gounghin").bounds
    known = rows(now.osm, "select coalesce(street, ''), st_x(location), st_y(location) from osm.address"
                          " where location && st_makeenvelope(%s, %s, %s, %s, 4326)", west, south, east, north)
    roads = [(way, name, metres(line)) for way, name, line in rows(
        now.osm, "select way_id, coalesce(name, ''), st_asbinary(line) from osm.road where class = any(%s)"
        " and line && st_makeenvelope(%s, %s, %s, %s, 4326)", list(GROUPS), west - .01, south - .01, east + .01, north + .01)]
    tree = STRtree([line for *_, line in roads])
    numbered = {way for (ways,) in rows(now.platform, "select osm_way_ids from place.street") for way in ways}
    touched = by_name = beside = 0
    for street, lon, lat in known:
        point = Point(TO_METRES(lon, lat))
        near = [roads[int(i)] for i in tree.query(point, "dwithin", 150)]
        same = [way for way, name, _ in near if street and name and key(name) == key(street)]
        if same:
            by_name += 1
            touched += any(way in numbered for way in same)
        elif near:
            distance, way = min((line.distance(point), way) for way, _, line in near)
            if distance <= 30:
                beside += 1
                touched += way in numbered
    listed = rows(now.platform, "select count(*), count(*) filter (where (details ->> 'numbers_in_openstreetmap')::int > 0)"
                                " from place.review_task where kind = 'street_has_existing_numbers' and status = 'open'")[0]
    public = rows(now.platform, "select count(*) from place.public_house_number")[0][0]
    record("existing numbers", {"in_openstreetmap": len(known), "named_street": by_name, "beside_a_road": beside,
                                "streets_listed": listed[0], "public_numbers": public})
    assert by_name + beside >= 20 and touched == 0
    assert listed[0] == listed[1] > 0 and public == 0
    left_out = now.summaries["gounghin"]["on_street_with_numbers"]
    assert left_out > 0


def test_T9_generated_names(now):
    lang = language(AREA.language)
    streets = [(lang.display(kind, name), key(name), Point(TO_METRES(lon, lat))) for kind, name, lon, lat in rows(
        now.platform, "select street_type, name, st_x(label_point), st_y(label_point) from place.street"
                      " where name_source = 'generated' order by id")]
    refusals = sum(refused(name) is not None for name, *_ in streets)
    too_long = sum(len(name) > 50 for name, *_ in streets)
    points = np.array([point for *_, point in streets])
    close = STRtree(points).query(points, "dwithin", 5000)
    twice = sum(i < j and streets[i][1] == streets[j][1] for i, j in zip(*map(np.ndarray.tolist, close)))
    roads = [(key(name), metres(line)) for name, line in rows(
        now.osm, "select name, st_asbinary(line) from osm.road where name is not null"
                 " and line && st_makeenvelope(-1.72, 12.22, -1.33, 12.52, 4326)")]
    at_street, at_road = STRtree([line for _, line in roads]).query(points, "dwithin", 5000)
    taken = sum(streets[i][1] == roads[j][0] for i, j in zip(at_street.tolist(), at_road.tolist()))
    # The same names, types, directions and numbers when everything starts again from nothing.
    again = now.addresses()
    different = sum(now.first_time.get(ref) != address for ref, address in again.items()) + len(
        now.first_time.keys() ^ again.keys())
    record("names", {"streets": len(streets), "longest": max(len(name) for name, *_ in streets),
                     "median_length": int(np.median([len(name) for name, *_ in streets])),
                     "named_roads_compared": len(roads), "buildings_compared": len(again)})
    assert len(streets) > 900 and (refusals, too_long, twice, taken, different) == (0, 0, 0, 0, 0)


def test_T11_the_private_export_is_labelled_and_stays_private(now):
    out = Path(os.environ["NAVMAP_TEST_OUT"]) / "preview"
    counts = export_preview(now.urls["platformApp"], now.urls["app"], "testing", AREA, out)
    record("preview", counts)
    about = json.loads((out / "preview.json").read_text())
    assert about["label"] == LABEL
    assert [d["key"] for d in about["districts"]] == ["gounghin", "nioko-2"]
    assert about["districts"][1]["position"] == MARK
    (west, south, east, north) = about["districts"][1]["bounds"]
    assert west < -1.458 < east and south < 12.430 < north
    addresses, names = set(), set()
    for district in about["districts"]:
        own = json.loads((out / f"own-{district['key']}.json").read_text())
        roads = json.loads((out / f"osm-{district['key']}.json").read_text())
        assert own["label"] == LABEL
        assert district["numbers"] == counts[district["key"]]["numbers"] > 5_000
        assert sum(s["name"] is not None for s in own["streets"]) > 100
        nameless = sum(s["name"] is None and not any(roads["ways"][str(w)]["name"] for w in s["ways"]) for s in own["streets"])
        assert nameless == 0
        for prop in own["properties"]:
            if prop["number"] and own["streets"][prop["street"]]["name"]:
                names.add(own["streets"][prop["street"]]["name"])
                addresses.add(f"{prop['number']} {own['streets'][prop['street']]['name']}")
        # The lists for the check by a person (T10).
        for subject in ("compounds", "entrances"):
            sheet = (out / f"check-{subject}-{district['key']}.csv").read_text().splitlines()
            assert len(sheet) == 51
    assert len(names) > 900 and len(addresses) > 15_000

    # The folder is ignored, and no committed file holds one of the addresses.
    ignored = subprocess.run(["git", "check-ignore", "-q", str(out / "preview.json")], cwd=ROOT).returncode
    assert ignored == 0
    committed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.splitlines()
    searched = [path for path in committed if (ROOT / path).is_file()]
    hits = sum(holds_one(addresses, names, (ROOT / path).read_bytes()) for path in searched)
    record("files searched", {"committed": len(searched), "addresses": len(addresses)})
    assert len(searched) > 100 and hits == 0

    # Nor does the public page of milestone 2, in any of its files, and it has none of the names.
    page = Path(os.environ["NAVMAP_TEST_PAGE"]) if os.environ.get("NAVMAP_TEST_PAGE") else None
    if page is None:
        blocked("T11", "needs the public page to compare with. Run scripts/accept.sh M2 first.")
    in_osm = {key(name) for (name,) in rows(now.osm, "select distinct name from osm.road where name is not null")}
    own_names = {name for name in names if key(name) not in in_osm}
    files = [path for path in page.rglob("*") if path.is_file()]
    found = sum(any(name.encode() in data for name in own_names) or holds_one(addresses, names, data)
                for data in (path.read_bytes() for path in files))
    record("public page searched", {"files": len(files), "names": len(own_names)})
    assert len(files) > 300 and len(own_names) > 800 and found == 0


def holds_one(addresses: set[str], names: set[str], data: bytes) -> bool:
    text = data.decode("utf-8", "ignore")
    return any(f"{number} {name}" in addresses for name in names if name in text
               for number in re.findall(rf"(\d+[A-Z]?) {re.escape(name)}", text))


def test_T6_a_second_run_and_a_later_extract_change_nothing_that_is_stored(work):
    world = World(work, Path(os.environ["NAVMAP_TEST_EARLIER_EXTRACT"]))
    first = world.stored()
    world.run()
    same = world.stored() == first
    assert same
    load_extract(world.urls, Path(os.environ["NAVMAP_TEST_EXTRACT"]), world.work)
    later = world.run()
    second = world.stored()
    changed = {kind: sum(second[kind].get(row) != value for row, value in first[kind].items()) for kind in first}
    added = {kind: len(second[kind]) - len(first[kind]) for kind in first}
    tasks = dict(rows(world.platform, "select kind, count(*) from place.review_task group by 1 order by 1"))
    record("one year later", {"stored_first": {kind: len(v) for kind, v in first.items()}, "changed": changed,
                              "added": added, "tasks": tasks,
                              "found_again": {k: v["streets_found_again"] for k, v in later.items()}})
    assert set(changed.values()) == {0}
    # The buildings are the same, so there is no new property: none was made twice.
    assert added["properties"] == added["buildings"] == 0 and added["numbers"] > 0
    numbers = check_numbers(world)
    assert (numbers["repeated"], numbers["wrong_side"], numbers["falling"]) == (0, 0, 0)
    world.run()
    unchanged = world.stored() == second
    assert unchanged
