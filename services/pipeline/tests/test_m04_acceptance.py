"""Milestone 4 on the two real districts: T3, T5, T6, T8, T9 and the data half of T11.

Reserved numbers and generated names are private, and the log of a CI run of this repository
is public. So these tests compare and print counts only, and accept.sh runs them with plain
asserts, which do not print the values that were compared. An error of the database is cut to
its first sentence: the rest can show a row.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import unicodedata
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import shapely
from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import linemerge

from addressing.area import load_area
from addressing.footprints import read
from addressing.naming import key, language, refused
from addressing.preview import LABEL, export_preview
from addressing.streets import GROUPS
from mapdata.pack import sha256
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

    def __init__(self, work: Path, extract: Path, buildings: Path | None = None) -> None:
        self.work, self.buildings = work, buildings or Path(os.environ["NAVMAP_TEST_BUILDINGS"])
        self.urls = fresh_databases()
        self.platform, self.osm = self.urls["platformAdmin"], self.urls["osmAdmin"]
        load_extract(self.urls, extract, work)
        change_settings(self.urls, TEST_CONFIDENCE, TEST_ATTACH_M, "labelled test data")
        self.summaries = self.run()

    def run(self) -> dict[str, dict]:
        try:
            return {name: summary.as_dict() for name, summary in run_districts(self.urls, self.buildings).items()}
        except psycopg.Error as error:
            problem = error.diag.message_primary
        raise RuntimeError(problem)

    def export(self, folder: str) -> dict[str, str]:
        """The checksum of every file of the preview, without the time it was made."""
        out = self.work / folder
        export_preview(self.urls["platformApp"], self.urls["app"], "testing", AREA, out)
        about = json.loads((out / "preview.json").read_text())
        del about["created_at"]
        (out / "preview.json").write_text(json.dumps(about))
        return {path.name: sha256(path) for path in sorted(out.iterdir())}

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
                                                " superseded_at is null, measured_at)::text from place.address_number")),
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
    first, files = before.addresses(), before.export("first-time")
    world = World(work, extract)
    world.first_time, world.first_files = first, files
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


def check_names(world: World) -> dict[str, int]:
    """How many pairs of streets with numbers have one name within 5 km, in whatever way it is written."""
    def read_aloud(name: str) -> str:
        words = re.findall("[a-z0-9]+", unicodedata.normalize("NFKD", name.casefold()).encode("ascii", "ignore").decode())
        return " ".join(word for word in words if word not in ("rue", "de", "du", "des", "d", "la", "le", "les", "l"))

    roads = {way: (name, metres(line)) for way, name, line in rows(
        world.osm, "select way_id, name, st_asbinary(line) from osm.road")}
    lang, named = language("fr"), defaultdict(dict)
    for street, source, name, kind, ways in rows(
            world.platform, "select id, name_source, name, street_type, osm_way_ids from place.street as s"
            " where exists (select 1 from place.address_number where street_id = s.id)"):
        ways = [way for way in ways if way in roads]  # a later extract may lack some
        names = {lang.display(kind, name)} if source == "generated" else {roads[way][0] for way in ways if roads[way][0]}
        for one in names if ways else ():
            named[read_aloud(one)][street] = MultiLineString([roads[way][1] for way in ways])
    twice = sum(a.distance(b) <= 5000 for streets in named.values() for a, b in combinations(streets.values(), 2))
    return {"names": len(named), "twice": twice}


def test_T5_no_address_can_be_read_as_another_one_nearby(now):
    found = check_names(now)
    record("names read aloud", found)
    assert found["names"] > 900 and found["twice"] == 0


def test_T5_the_same_measured_again_on_the_roads_themselves(now):
    """Streets of a single road, measured with OpenStreetMap's own line instead of the stored distances."""
    lines = {way: metres(line) for way, line in rows(
        now.osm, "select way_id, st_asbinary(line) from osm.road where way_id = any(%s)",
        [way for (ways,) in rows(now.platform, "select osm_way_ids from place.street") for way in ways])}
    places = defaultdict(list)
    for way, x, y, number, side, direction, start_x, start_y in rows(
            now.platform, "select s.osm_way_ids[1], st_x(p.location), st_y(p.location), n.number, n.side, s.direction,"
            " st_x(s.numbering_start), st_y(s.numbering_start) from place.address_number n join place.property p"
            " on p.id = n.property_id join place.street s on s.id = n.street_id where cardinality(s.osm_way_ids) = 1"
            " and st_equals(n.measured_at, p.location)"):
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
    ways = {way: metres(line) for way, line in rows(
        now.osm, "select way_id, st_asbinary(line) from osm.road where way_id = any(%s)",
        [way for (one,) in rows(now.platform, "select osm_way_ids from place.street") for way in one])}
    streets = [(lang.display(kind, name), key(name), MultiLineString([ways[way] for way in one])) for kind, name, one in rows(
        now.platform, "select street_type, name, osm_way_ids from place.street where name_source = 'generated' order by id")]
    refusals = sum(refused(name) is not None for name, *_ in streets)
    too_long = sum(len(name) > 50 for name, *_ in streets)
    # From any point of a street to any point of another one, on OpenStreetMap's own lines.
    lines = np.array([line for *_, line in streets], dtype=object)
    twice = sum(i < j and streets[i][1] == streets[j][1]
                for i, j in zip(*STRtree(lines).query(lines, "dwithin", 5000).tolist()))
    roads = [(key(name), metres(line)) for name, line in rows(
        now.osm, "select name, st_asbinary(line) from osm.road where name is not null"
                 " and line && st_makeenvelope(-2.0, 11.9, -1.0, 12.9, 4326)")]
    at_street, at_road = STRtree([line for _, line in roads]).query(lines, "dwithin", 5000)
    taken = sum(streets[i][1] == roads[j][0] for i, j in zip(at_street.tolist(), at_road.tolist()))
    # The same names, types, directions and numbers when everything starts again from nothing.
    again = now.addresses()
    different = sum(now.first_time.get(ref) != address for ref, address in again.items()) + len(
        now.first_time.keys() ^ again.keys())
    enough = len(streets) > 900
    # Also the lists for the check by a person, line by line.
    other_files = sum(now.first_files[name] != checksum for name, checksum in now.export("again").items())
    record("names", {"streets": len(streets), "longest": max(len(name) for name, *_ in streets),
                     "median_length": int(np.median([len(name) for name, *_ in streets])),
                     "named_roads_compared": len(roads), "buildings_compared": len(again)})
    assert enough and (refusals, too_long, twice, taken, different, other_files) == (0, 0, 0, 0, 0, 0)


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
    addresses, names, places = set(), set(), set()
    for district in about["districts"]:
        own = json.loads((out / f"own-{district['key']}.json").read_text())
        roads = json.loads((out / f"osm-{district['key']}.json").read_text())
        assert own["label"] == LABEL
        assert district["numbers"] == counts[district["key"]]["numbers"] > 5_000
        assert sum(s["name"] is not None for s in own["streets"]) > 100
        nameless = sum(s["name"] is None and not any(roads["ways"][str(w)]["name"] for w in s["ways"]) for s in own["streets"])
        assert nameless == 0
        for prop in own["properties"]:
            places.add(place(*prop["at"]))
            if prop["number"] and own["streets"][prop["street"]]["name"]:
                names.add(own["streets"][prop["street"]]["name"])
                addresses.add(f"{prop['number']} {own['streets'][prop['street']]['name']}")
        # The lists for the check by a person (T10).
        for subject in ("compounds", "entrances"):
            sheet = (out / f"check-{subject}-{district['key']}.csv").read_text().splitlines()
            lines = len(sheet)
            assert lines == 51
    enough = len(names) > 900 and len(addresses) > 15_000 and len(places) > 15_000
    assert enough

    # The folder is ignored, and no committed file holds one of the addresses.
    ignored = subprocess.run(["git", "check-ignore", "-q", str(out / "preview.json")], cwd=ROOT).returncode
    assert ignored == 0
    committed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.splitlines()
    searched = [path for path in committed if (ROOT / path).is_file()]
    hits = sum(holds_one(addresses, names, places, (ROOT / path).read_bytes()) for path in searched)
    record("files searched", {"committed": len(searched), "addresses": len(addresses), "places": len(places)})
    enough = len(searched) > 100
    assert enough and hits == 0
    # The same search does find them in the files that have them.
    private = [*out.glob("own-*.json"), *out.glob("check-*.csv")]
    noticed = sum(holds_one(addresses, names, places, path.read_bytes()) for path in private)
    assert noticed == 6

    # Nor does the public page of milestone 2, in any of its files, and it has none of the names.
    page = Path(os.environ["NAVMAP_TEST_PAGE"]) if os.environ.get("NAVMAP_TEST_PAGE") else None
    if page is None:
        blocked("T11", "needs the public page to compare with. Run scripts/accept.sh M2 first.")
    in_osm = {key(name) for (name,) in rows(now.osm, "select distinct name from osm.road where name is not null")}
    own_names = {name for name in names if key(name) not in in_osm}
    files = [path for path in page.rglob("*") if path.is_file()]
    found = sum(any(name.encode() in data for name in own_names) or holds_one(addresses, names, places, data)
                for data in (path.read_bytes() for path in files))
    record("public page searched", {"files": len(files), "names": len(own_names)})
    enough = len(files) > 300 and len(own_names) > 800
    assert enough and found == 0


def place(a: float, b: float) -> tuple[float, float]:
    """A position to about 10 cm, whatever is written first."""
    return tuple(sorted((round(a, 6), round(b, 6))))


def holds_one(addresses: set[str], names: set[str], places: set[tuple], data: bytes) -> bool:
    """An address as people write it, or the position of a property, as the export has it."""
    text = data.decode("utf-8", "ignore")
    return any(f"{number} {name}" in addresses for name in names if name in text
               for number in re.findall(rf"(\d+[A-Z]?) {re.escape(name)}", text)) or any(
        place(float(a), float(b)) in places
        for a, b in re.findall(r"(-?\d{1,3}\.\d{4,15})[\s,;]{1,3}(?=(-?\d{1,3}\.\d{4,15}))", text))


def test_T6_a_second_run_and_a_later_extract_change_nothing_that_is_stored(work):
    world = World(work, Path(os.environ["NAVMAP_TEST_EARLIER_EXTRACT"]))
    first = world.stored()
    opened = sum(sum(summary["tasks"].values()) for summary in world.run().values())
    same = world.stored() == first
    assert same and opened == 0  # nothing has changed, so nothing waits that did not wait before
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
    assert check_names(world)["twice"] == 0
    opened = sum(sum(summary["tasks"].values()) for summary in world.run().values())
    unchanged = world.stored() == second
    assert unchanged and opened == 0


def test_T6_houses_that_come_later_get_the_number_of_their_place(work):
    """One building in ten is left out of the first run, with the roads of a year before. Then
    they all arrive, on the roads of today."""
    table = pq.read_table(os.environ["NAVMAP_TEST_BUILDINGS"])
    part = work / "nine-of-ten.parquet"
    pq.write_table(table.filter(pa.array(np.random.default_rng(7).random(table.num_rows) >= 0.1)), part)

    def one_year_apart() -> tuple[World, dict, dict, dict]:
        world = World(work, Path(os.environ["NAVMAP_TEST_EARLIER_EXTRACT"]), part)
        first = world.stored()
        before = {way: metres(line) for way, line in rows(world.osm, "select way_id, st_asbinary(line) from osm.road")}
        was = dict(rows(world.platform, "select id, osm_way_ids from place.street"))
        load_extract(world.urls, Path(os.environ["NAVMAP_TEST_EXTRACT"]), work)
        world.buildings = Path(os.environ["NAVMAP_TEST_BUILDINGS"])
        world.summaries = world.run()
        return world, first, before, was

    once = one_year_apart()[0].addresses()
    world, first, before, was = one_year_apart()
    summaries, again = world.summaries, world.addresses()
    different = sum(once.get(ref) != address for ref, address in again.items()) + len(once.keys() ^ again.keys())
    second = world.stored()
    changed = {kind: sum(second[kind].get(row) != value for row, value in first[kind].items())
               for kind in ("numbers", "streets", "properties", "buildings")}
    numbers = check_numbers(world)

    # Measured on the road as it was when the street was numbered.
    streets = defaultdict(list)
    for number_id, street, number, side, distance, lon, lat in rows(
            world.platform, "select id, street_id, number, side, distance_m, st_x(measured_at), st_y(measured_at)"
                            " from place.address_number"):
        streets[street].append((number_id in first["numbers"], number, side, float(distance), Point(TO_METRES(lon, lat))))
    starts = {street: Point(TO_METRES(lon, lat)) for street, lon, lat in rows(
        world.platform, "select id, st_x(numbering_start), st_y(numbering_start) from place.street")}
    later = on_simple_roads = far_off = wrong_side = out_of_order = 0
    for street, houses in streets.items():
        new = [house for house in houses if not house[0]]
        if street not in was or not new:
            continue
        later += len(new)
        line = linemerge(MultiLineString([before[way] for way in was[street]]))
        if line.geom_type != "LineString" or line.is_ring:
            continue
        if Point(line.coords[-1]).distance(starts[street]) < Point(line.coords[0]).distance(starts[street]):
            line = LineString(line.coords[::-1])
        at = [line.project(house[-1]) for house in houses]
        for (old, number, side, distance, point), here in zip(houses, at):
            if old or not 0.01 < here < line.length - 0.01:  # beyond an end of the road as it was
                continue
            on_simple_roads += 1
            far_off += abs(here - distance) > 10
            (ax, ay), (bx, by) = (line.interpolate(here + d).coords[0] for d in (-0.005, 0.005))
            cross = (bx - ax) * (point.y - ay) - (by - ay) * (point.x - ax)
            square = abs(cross) > 0.009 * line.distance(point)  # opposite a bend both sides are possible
            wrong_side += square and (cross > 0) != (side == "left")
            out_of_order += any(there < here - 1 and other > number or there > here + 1 and other < number
                                for (_, other, on, *_), there in zip(houses, at) if on == side)

    outlines = defaultdict(list)
    for prop, shape in rows(world.platform, "select f.property_id, st_asbinary(f.outline) from place.footprint f"
                                            " join place.address_number n on n.property_id = f.property_id"):
        outlines[prop].append(shapely.from_wkb(bytes(shape)))
    compounds = {prop: shapely.transform(shapely.union_all(shapes), lambda c: np.column_stack(
        TO_METRES(c[:, 0], c[:, 1]))) for prop, shapes in outlines.items()}
    too_large = sum(shape.convex_hull.area > 1500 for shape in compounds.values())

    # A later house between two houses of one street is on that street, or it waits. Its road is
    # the one nearest to its buildings, in the extract of the time when the street was numbered.
    today = {way: metres(line) for way, line in rows(world.osm, "select way_id, st_asbinary(line) from osm.road"
                                                                " where class = any(%s)", list(GROUPS))}
    of_way = {way: street for street, ways in was.items() for way in ways}
    trees = [(list(roads), STRtree(list(roads.values()))) for roads in (before, today)]
    between = elsewhere = 0
    for prop, street, number_id in rows(world.platform, "select property_id, street_id, id from place.address_number"):
        if number_id in first["numbers"]:
            continue
        (then, _), (at_present, _) = (min((roads[way].distance(compounds[prop]), way) for way in (
            ids[int(i)] for i in tree.query_nearest(compounds[prop])))[::-1] for roads, (ids, tree) in zip((before, today), trees))
        if then not in of_way or at_present not in before:  # a street without numbers, or a road that was not there
            continue
        line = linemerge(MultiLineString([before[way] for way in was[of_way[then]]]))
        if line.geom_type != "LineString" or line.is_ring:
            continue
        here = line.project(compounds[prop].centroid)
        places = [line.project(house[-1]) for house in streets[of_way[then]] if house[0]]
        if min(places, default=here) < here - 1 and max(places, default=here) > here + 1:
            between += 1
            elsewhere += street != of_way[then]
    record("one building in ten later", {
        "runs": summaries, "changed": changed, "later_numbers": later, "compared_with_the_old_road": on_simple_roads,
        "far_off": far_off, "wrong_side": wrong_side, "out_of_order": out_of_order, "numbered_and_too_large": too_large,
        "between_two_houses": between, "of_them_on_another_street": elsewhere,
        "different_the_second_time": different, "numbers": numbers})
    assert set(changed.values()) == {0} and different == 0
    assert (numbers["repeated"], numbers["wrong_side"], numbers["falling"]) == (0, 0, 0)
    assert later > 1000 and on_simple_roads > 800 and too_large == 0
    assert (far_off, wrong_side, out_of_order) == (0, 0, 0)
    assert between > 800 and elsewhere == 0
    waiting = sum(summary["on_changed_road"] for summary in summaries.values())
    assert waiting < later / 50
