"""Fast tests of the map data pipeline, with small invented files."""

import json
import sqlite3
import subprocess
from pathlib import Path

import osmium
import pytest

from mapdata import refresh as refreshing
from mapdata import serve as serving
from mapdata.area import MapDataError, load_area
from mapdata.osmread import Counts, data_timestamp, middle, read_extract, with_srid
from mapdata.pack import FILES, verify_pack, write_manifest
from mapdata.refresh import check_against_current, download, md5, refresh
from mapdata.routing import service_config
from mapdata.search import build_search, join_streets
from mapdata.tiles import tile_range

AREA = load_area("burkina-faso", "testing")


def test_the_us_area_can_only_be_built_for_testing():
    assert load_area("us-test", "testing").instruction_language == "en-US"
    for environment in ("development", "production"):
        with pytest.raises(MapDataError, match="not allowed"):
            load_area("us-test", environment)
    for name in ("nowhere", "../burkina-faso", "", "burkina-faso.json"):
        with pytest.raises(MapDataError, match="unknown area"):
            load_area(name, "testing")


@pytest.fixture
def extract(tmp_path):
    path = tmp_path / "small.osm.pbf"
    header = osmium.io.Header()
    header.set("osmosis_replication_timestamp", "2026-01-01T00:00:00Z")
    nodes = {1: (-1.50, 12.30), 2: (-1.50, 12.31), 3: (-1.49, 12.31), 4: (-1.49, 12.30), 5: (-1.5, 12.315)}
    with osmium.SimpleWriter(str(path), header=header) as out:
        for number, place in nodes.items():
            out.add_node(osmium.osm.mutable.Node(id=number, location=place, tags={}))
        for number, tags in {
            10: {"highway": "bus_stop", "name": "Arrêt"},
            11: {"amenity": "school", "name": "École", "name:fr": "École", "alt_name": "Ecole A;École B"},
            12: {"addr:housenumber": "12", "addr:street": "Avenue X"},
            13: {"addr:housenumber": "Night club", "addr:street": "Avenue X"},
            14: {"name": "No kind"},
            15: {"amenity": "bench"},
        }.items():
            out.add_node(osmium.osm.mutable.Node(id=number, location=(-1.495, 12.305), tags=tags))
        for number, points, tags in (
            (20, [1, 2], {"highway": "residential", "name": "Rue N'Dour", "ref": "N 9", "oneway": "yes"}),
            (21, [2, 5], {"highway": "residential", "name": "Rue N'Dour"}),
            (22, [1, 3], {"highway": "construction", "name": "Later"}),
            (23, [1, 2, 3, 4, 1], {"building": "yes", "amenity": "hospital", "name": "Clinique"}),
            (24, [1, 2, 3, 1], {"building": "no"}),
            (25, [1, 2, 3, 4, 1], {}),
            (26, [1, 2, 3, 4, 1], {"barrier": "wall"}),
            (27, [1, 2], {"barrier": "hedge"}),
            (28, [1, 2], {"barrier": "kerb"}),
        ):
            out.add_way(osmium.osm.mutable.Way(id=number, nodes=points, tags=tags))
        out.add_relation(osmium.osm.mutable.Relation(
            id=30, members=[("w", 25, "outer")], tags={"type": "multipolygon", "building": "yes", "name": "Hall",
                                                     "office": "government"}))
    return path


def test_reading_keeps_what_the_platform_uses(extract, tmp_path):
    assert data_timestamp(extract) == "2026-01-01T00:00:00Z"
    counts = read_extract(extract, tmp_path / "out.sqlite")
    db = sqlite3.connect(tmp_path / "out.sqlite")
    assert counts == Counts(roads=2, places=4, buildings=2, addresses=2)
    assert db.execute("select way_id, name, tags from road order by 1").fetchall() == [
        (20, "Rue N'Dour", '{"ref": "N 9", "oneway": "yes"}'), (21, "Rue N'Dour", "{}")]
    assert db.execute("select osm_type, osm_id, kind, name, other_names from place order by 2").fetchall() == [
        ("node", 10, "highway=bus_stop", "Arrêt", ""),
        ("node", 11, "amenity=school", "École", "Ecole A; École B"),
        ("way", 23, "amenity=hospital", "Clinique", ""),
        ("relation", 30, "office=government", "Hall", "")]
    assert db.execute("select lon, lat from place where osm_id = 23").fetchone() == pytest.approx((-1.495, 12.305))
    assert db.execute("select osm_type, osm_id from building order by 2").fetchall() == [("way", 23), ("relation", 30)]

    # Walls help to find compounds (milestone 4). They are kept, and are not among the counts.
    assert db.execute("select way_id, kind from barrier order by 1").fetchall() == [(26, "wall"), (27, "hedge")]

    assert build_search(tmp_path / "out.sqlite", AREA, tmp_path / "search.sqlite") == 6  # 4 places, 1 street, 1 address
    search = sqlite3.connect(tmp_path / "search.sqlite")
    assert search.execute("select name, other_names, osm from item where kind = 'street'").fetchall() == [
        ("Rue N'Dour", "N 9; Rue NDour", "way/21")]  # two pieces that touch are one street
    # A business name in the number field is not an address.
    assert search.execute("select name from item where kind = 'address'").fetchall() == [("12 Avenue X",)]
    assert search.execute("select count(*) from item_text where item_text match 'ecole'").fetchone() == (1,)


def test_a_file_that_is_not_an_extract_is_refused(tmp_path):
    bad = tmp_path / "bad.osm.pbf"
    bad.write_bytes(b"<html>Sign in to the network</html>" * 100)
    with pytest.raises(MapDataError):
        data_timestamp(bad)


def test_the_middle_of_an_outline_has_seven_decimals():
    outline = [(-1.5268543, 12.3619654), (-1.5268544, 12.3619655), (-1.5268547, 12.3619659), (-1.5268543, 12.3619654)]
    plain = sum(lon for lon, _ in outline[:-1]) / 3
    assert len(repr(plain)) > 12  # an average has many more
    assert middle(outline) == (-1.5268545, 12.3619656)
    assert middle(outline[:3]) == outline[1]  # a line: its middle point, unchanged


def test_geometries_carry_their_coordinate_system():
    assert with_srid("0101000000" + "00" * 16) == "0101000020E6100000" + "00" * 16
    with pytest.raises(ValueError):
        with_srid("0000000001" + "00" * 16)


def test_pieces_of_a_street_are_joined_by_neighbourhood():
    def piece(number, start):  # about 1.1 km long
        return number, ((start, 12.3), (start + 0.005, 12.3), (start + 0.01, 12.3))

    chain = [piece(number, -1.5 + number * 0.011) for number in range(4)]
    far = piece(9, -1.4)
    assert join_streets([*reversed(chain), far]) == [chain, [far]]


def test_tiles_of_the_pack():
    west, east, south, north = tile_range((-1.72, 12.22, -1.33, 12.52), 14)
    assert (east - west + 1, north - south + 1) == (19, 15)
    assert west <= 8122 <= east and south <= 2**14 - 1 - 7624 <= north


def test_the_routing_service_listens_on_this_machine_only(tmp_path):
    archive = tmp_path / "routing.tar"
    archive.touch()
    config = service_config(archive, 8002, tmp_path)
    assert config["httpd"]["service"]["listen"] == "tcp://127.0.0.1:8002"
    assert "tile_dir" not in config["mjolnir"]
    assert "tcp://*" not in json.dumps(config) and "/tmp/loki" not in json.dumps(config)
    assert config["loki"]["actions"] == ["route", "status"]


def test_a_download_is_kept_only_if_it_matches_its_checksum(tmp_path):
    remote, local = tmp_path / "remote", tmp_path / "local"
    remote.mkdir()
    source = remote / "area.osm.pbf"
    source.write_bytes(b"first")
    published = remote / "area.osm.pbf.md5"
    published.write_text(f"{md5(source)}  area.osm.pbf\n")
    url = source.as_uri()
    assert download(url, local).read_bytes() == b"first"
    source.write_bytes(b"not the published file")
    assert download(url, local).read_bytes() == b"first"  # already here: not fetched again
    published.write_text("0" * 32 + "  area.osm.pbf\n")
    with pytest.raises(MapDataError, match="does not match"):
        download(url, local)
    # An empty answer, or the sign-in page of a network, is not a checksum.
    for text in ("", "\n", "<html>Sign in to the network</html>", "0" * 31 + "  area.osm.pbf\n", "0" * 33):
        published.write_text(text)
        with pytest.raises(MapDataError, match="cannot be read"):
            download(url, local)
    assert [p.name for p in local.iterdir()] == ["area.osm.pbf"]
    assert (local / "area.osm.pbf").read_bytes() == b"first"


def test_an_older_or_much_smaller_extract_is_refused(tmp_path):
    (tmp_path / "release.json").write_text(json.dumps({
        "data_timestamp": "2026-06-01T00:00:00Z",
        "counts": {"roads": 1000, "places": 1000, "buildings": 1000, "addresses": 10}}))
    same = Counts(1000, 1000, 1000, 10)
    check_against_current(None, same, "2026-01-01T00:00:00Z")
    check_against_current(tmp_path, same, "2026-06-01T00:00:00Z")
    check_against_current(tmp_path, Counts(900, 1000, 2000, 9), "2026-06-02T00:00:00Z")
    with pytest.raises(MapDataError, match="older"):
        check_against_current(tmp_path, same, "2026-05-31T23:59:59Z")
    with pytest.raises(MapDataError, match="too many roads"):
        check_against_current(tmp_path, Counts(899, 1000, 1000, 10), "2026-06-02T00:00:00Z")


def test_most_routes_must_work_but_one_closed_road_does_not_stop_a_refresh(tmp_path, monkeypatch):
    def fake_route(_archive, _work, points):
        if points[1] in closed:
            raise MapDataError("No path could be found")
        return 1.0

    monkeypatch.setattr(refreshing, "ask_route", fake_route)
    ends = [(number, 12.3) for number in range(5)]
    closed = ends[:2]
    refreshing.check_routes(tmp_path / "routing.tar", tmp_path, (0, 0), ends)
    closed = ends[:3]
    with pytest.raises(MapDataError, match="3 of 5 routes failed in routing.tar: No path"):
        refreshing.check_routes(tmp_path / "routing.tar", tmp_path, (0, 0), ends)


def make_pack(folder):
    folder.mkdir(parents=True)
    for name in FILES:
        (folder / name).write_bytes(name.encode())
    return write_manifest(folder, AREA, "v1", "2026-01-01T00:00:00Z", "0" * 64)


def test_a_pack_is_complete_unchanged_and_nothing_more(tmp_path):
    pack = tmp_path / "pack"
    assert make_pack(pack) | {"bounds": 0, "center": 0, "samples": 0} == verify_pack(pack) | {
        "bounds": 0, "center": 0, "samples": 0}
    (pack / "extra").touch()
    with pytest.raises(MapDataError, match="exactly"):
        verify_pack(pack)
    (pack / "extra").unlink()
    manifest = (pack / "manifest.json").read_text()
    # The manifest is not signed, so every field the page and the commands read is checked.
    facts = json.loads(manifest)
    for change in ({"title": None}, {"title": ""}, {"version": 1}, {"bounds": [1, 2, 3]}, {"bounds": [3, 2, 1, 4]},
                   {"center": [0, 0]}, {"center": "x"}, {"bytes": "big"}, {"samples": "yalgado"}, {"licences": []},
                   {"licences": [{"attribution": "<img src=x onerror=alert(1)>", "url": "https://example.org"}]},
                   {"licences": [{"attribution": "© OpenStreetMap contributors", "url": "javascript:alert(1)"}]},
                   {"licences": [{"attribution": "© OpenStreetMap contributors"}]}):
        changed = {key: value for key, value in (facts | change).items() if value is not None}
        (pack / "manifest.json").write_text(json.dumps(changed))
        with pytest.raises(MapDataError, match="not complete"):
            verify_pack(pack)
    for damaged in ("", "[]", "{}", manifest[:-20], manifest.replace('"format": 1', '"format": 2')):
        (pack / "manifest.json").write_text(damaged)
        with pytest.raises(MapDataError):
            verify_pack(pack)


def test_versions_switch_only_when_a_build_succeeds(tmp_path, monkeypatch):
    versions = iter(["v1", "v2", "v3", "v4"])

    def fake_build(build, area, environment, pbf, version, current, url):
        make_pack(build / "pack")
        if pbf.read_text() == "fail":
            raise MapDataError("the last step failed")
        return {"pack_bytes": 1}

    class Clock:
        @staticmethod
        def now(_zone=None):
            return next(versions, None) and Clock()

        def __format__(self, _spec):
            return Clock.name

    monkeypatch.setattr(refreshing, "build_release", fake_build)
    monkeypatch.setattr(refreshing, "log", lambda text: None)
    monkeypatch.setattr(refreshing, "datetime", Clock)
    good, bad = tmp_path / "good", tmp_path / "bad"
    good.write_text("ok")
    bad.write_text("fail")
    home = tmp_path / "map" / AREA.name

    def names():
        return sorted(p.name for p in (home / "releases").iterdir()), (home / "current").resolve().name

    for Clock.name, kept in (("v1", ["v1"]), ("v2", ["v1", "v2"]), ("v3", ["v2", "v3"])):
        refresh(AREA, "testing", tmp_path / "map", None, good)
        assert names() == (kept, Clock.name)
    Clock.name = "v4"
    (home / ".build-killed" / "work").mkdir(parents=True)  # left by a refresh that was killed
    with pytest.raises(MapDataError, match="last step"):
        refresh(AREA, "testing", tmp_path / "map", None, bad)
    assert names() == (["v2", "v3"], "v3")
    assert sorted(p.name for p in home.iterdir()) == [".lock", "current", "releases"]


def test_an_airport_leads_to_its_terminal(tmp_path):
    db = sqlite3.connect(tmp_path / "in.sqlite")
    from mapdata.osmread import SCHEMA
    db.executescript(SCHEMA)
    db.executemany("insert into place values ('way', ?, ?, ?, '', ?, ?)", [
        (1, "aeroway=aerodrome", "Aéroport", -1.5155, 12.351), (2, "amenity=bar", "Bar", -1.5155, 12.351)])
    db.executemany("insert into terminal values (?, ?, ?)", [(5, -1.4, 12.3), (6, -1.5139, 12.3551)])
    db.commit()
    build_search(tmp_path / "in.sqlite", AREA, tmp_path / "out.sqlite")
    found = sqlite3.connect(tmp_path / "out.sqlite").execute("select name, lon, lat from item order by osm").fetchall()
    assert found == [("Aéroport", -1.5139, 12.3551), ("Bar", -1.5155, 12.351)]


def test_an_airport_keeps_its_place_when_its_terminal_is_outside_the_pack(tmp_path):
    db = sqlite3.connect(tmp_path / "in.sqlite")
    from mapdata.osmread import SCHEMA
    db.executescript(SCHEMA)
    east = AREA.bounds[2]
    db.execute("insert into place values ('way', 1, 'aeroway=aerodrome', 'Aéroport', '', ?, 12.3)", (east - 0.01,))
    db.execute("insert into terminal values (5, ?, 12.3)", (east + 0.01,))  # 2 km away, outside the bounds
    db.commit()
    build_search(tmp_path / "in.sqlite", AREA, tmp_path / "out.sqlite")
    found = sqlite3.connect(tmp_path / "out.sqlite").execute("select lon, lat from item").fetchall()
    assert found == [(east - 0.01, 12.3)]


def test_an_interrupted_export_leaves_no_page(tmp_path, monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def no_routing(pack):
        yield None, {}

    def write(stop):
        def run(command, stdin, env):
            folder = Path(env["NAVMAP_OUT"])
            folder.mkdir()
            (folder / "index.html").write_text("page")
            if stop:
                raise stop
            return subprocess.CompletedProcess(command, 0)
        return run

    monkeypatch.setattr(serving, "checked", lambda pack: pack)
    monkeypatch.setattr(serving, "routing_service", no_routing)
    out = tmp_path / "page"
    for stop in (KeyboardInterrupt(), OSError("disk full")):
        monkeypatch.setattr(serving.subprocess, "run", write(stop))
        with pytest.raises(type(stop)):
            serving.export_page(tmp_path / "pack", out)
        assert list(tmp_path.iterdir()) == []
    out.mkdir()  # an empty folder that is already there is used
    monkeypatch.setattr(serving.subprocess, "run", write(None))
    serving.export_page(tmp_path / "pack", out)
    assert [p.name for p in tmp_path.iterdir()] == ["page"] and (out / "index.html").read_text() == "page"
    with pytest.raises(MapDataError, match="is not empty"):
        serving.export_page(tmp_path / "pack", out)
