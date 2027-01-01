"""Acceptance tests of milestone 2, on the real Burkina Faso extract. Run: scripts/accept.sh M2"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mapdata.area import MapDataError, load_area
from mapdata.pack import FILES, MAP, ROUTING, SEARCH, verify_pack
from mapdata.refresh import refresh
from mapdata.routing import BIN, service_config
from mapdata.serve import export_page, free_port
from m02_tools import (
    FIXTURE, FRENCH, LANDMARKS, PIPELINE, ROUTES, ask_route, check_connected, check_landmark,
    cut_between_blocks, decode_line, environment, find, get, page, post, tile_layers,
)

pytestmark = pytest.mark.acceptance
ADMIN = os.environ.get("NAVMAP_TEST_ADMIN_URL", "")
AREA = load_area("burkina-faso", "testing")


def blocked(test: str, reason: str) -> None:
    print(f"\nBLOCKED-TEST {test} {reason}")  # accept.sh reports it
    pytest.skip(reason)


def record(name: str, value: object) -> None:
    """Measurements for the journal."""
    print(f"\nRECORD {name}: {json.dumps(value, ensure_ascii=False)}")


@pytest.fixture(scope="session")
def extract() -> Path:
    return Path(os.environ["NAVMAP_TEST_EXTRACT"]).resolve(strict=True)


@pytest.fixture(scope="session")
def databases() -> dict[str, str] | None:
    if not ADMIN:
        return None
    made = subprocess.run(["node", PIPELINE.parent / "api" / "tests" / "create-databases.ts"],
                          capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    return json.loads(made.stdout.splitlines()[-1])


def rows(url: str, sql: str) -> list[tuple]:
    import psycopg
    with psycopg.connect(url) as db:
        return db.execute(sql).fetchall()


def everything_in(url: str) -> dict[str, tuple]:
    """Number of rows and a checksum of every table outside PostgreSQL's own."""
    tables = rows(url, "select format('%I.%I', schemaname, tablename) from pg_tables where schemaname"
                       " not in ('pg_catalog', 'information_schema') order by 1")
    assert len(tables) > 20
    return {name: rows(url, "select count(*), md5(coalesce(string_agg(t::text, chr(10) order by t::text), ''))"
                            f" from {name} t")[0] for name, in tables}


class Built:
    """One complete refresh, shared by all tests."""

    def __init__(self, folder: Path, extract: Path, databases: dict[str, str] | None):
        self.data, self.databases, self.platform = folder, databases, None
        self.import_url = databases["import"] if databases else None
        if databases:
            rows_before = "insert into person.account (email) values ('kept@example.test') returning 1"
            assert rows(databases["platformAdmin"], rows_before) == [(1,)]
            self.platform = everything_in(databases["platformAdmin"])
        self.release = refresh(AREA, "testing", folder, self.import_url, extract)
        self.pack = self.release / "pack"
        self.info = json.loads((self.release / "release.json").read_text())


@pytest.fixture(scope="session")
def built(tmp_path_factory, extract, databases) -> Built:
    # A fixed folder when accept.sh asks for it, so that the browser test uses the same version.
    out = os.environ.get("NAVMAP_TEST_OUT")
    result = Built(Path(out) / "map" if out else tmp_path_factory.mktemp("map"), extract, databases)
    if out:
        (Path(out) / "pack-folder").write_text(str(result.pack))
    record("release", result.info)
    return result


@pytest.fixture(scope="session")
def site(built):
    with page(built.pack) as url:
        yield url


@pytest.fixture(scope="session")
def routing(built, tmp_path_factory):
    """Routing services over the country's data and over the pack's."""
    programs, urls = [], {}
    for name, archive in {"country": built.release / "routing.tar", "pack": built.pack / ROUTING}.items():
        folder, port = tmp_path_factory.mktemp("r"), free_port()
        config = folder / "routing.json"
        config.write_text(json.dumps(service_config(archive, port, folder)))
        programs.append(subprocess.Popen([BIN / "valhalla_service", config, "1"],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        urls[name] = f"http://127.0.0.1:{port}"
    for url in urls.values():
        for _ in range(100):
            try:
                get(f"{url}/status")
                break
            except OSError:
                time.sleep(0.1)
    yield urls
    for program in programs:
        program.terminate()
    for program in programs:
        program.wait(10)


def test_T1_importing_the_same_extract_twice_gives_identical_data(built, extract, tmp_path):
    if not ADMIN:
        blocked("T1", "needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL.")
    from mapdata.database import TABLES, import_extract
    from mapdata.osmread import data_timestamp, read_extract

    def state() -> dict:
        url = built.databases["osmAdmin"]
        found = {}
        for table in TABLES:
            key = "way_id" if table == "road" else "osm_type, osm_id"
            found[table] = rows(url, f"select count(*), count(distinct ({key})),"
                                     f" md5(string_agg(md5((to_jsonb(t) - 'extract_id')::text), '' order by {key}))"
                                     f" from osm.{table} t")[0]
        return found

    first = state()
    for table, (total, different, _) in first.items():
        assert total == different == built.info["counts"][table + ("es" if table == "address" else "s")]
    counts = read_extract(extract, tmp_path / "again.sqlite")
    import_extract(built.import_url, "testing", AREA.name, AREA.source_url, built.info["source_sha256"],
                   data_timestamp(extract), tmp_path / "again.sqlite")
    assert counts.as_dict() == built.info["counts"]
    assert state() == first
    assert rows(built.databases["osmAdmin"], "select count(*), bool_and(is_current) from osm.extract") == [(1, True)]
    # The services can read the result and change nothing.
    import psycopg
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        rows(built.databases["app"], "delete from osm.extract returning id")
    record("T1 rows in the database", {t: v[0] for t, v in first.items()})


def test_T2_twenty_landmarks_are_found_by_name(site):
    assert len(LANDMARKS) == len({tuple(x["at"]) for x in LANDMARKS}) == 20
    for landmark in LANDMARKS:
        check_landmark(find(site, landmark["query"]), landmark)


def test_T3_twenty_city_routes_and_one_to_bobo_dioulasso_are_connected(site, routing):
    measured = []
    for a, b in ROUTES:
        route = ask_route(site, a, b)
        check_connected(route["line"], route["distance_m"], a["at"], b["at"])
        assert route["distance_m"] > 1000, (a["name"], b["name"])
        measured.append([f"{a['name']} → {b['name']}", round(route["distance_m"] / 1000, 1),
                         round(route["duration_s"] / 60), route["computed_ms"]])
    start, bobo = LANDMARKS[0]["at"], FIXTURE["bobo_dioulasso"]
    started = time.perf_counter()
    trip = post(f"{routing['country']}/route", {
        "locations": [{"lon": p[0], "lat": p[1]} for p in (start, bobo)], "costing": "auto",
        "language": "fr-FR"})["trip"]
    milliseconds = round((time.perf_counter() - started) * 1000)
    line = decode_line(trip["legs"][0]["shape"])
    check_connected(line, trip["summary"]["length"] * 1000, start, bobo)
    assert 300 < trip["summary"]["length"] < 420
    measured.append(["Aéroport → Bobo-Dioulasso", round(trip["summary"]["length"], 1),
                     round(trip["summary"]["time"] / 60), milliseconds])
    record("T3 route, km, minutes, ms", measured)


def test_T3_the_page_gives_a_route_to_every_landmark_as_the_search_returns_it(built, site):
    """What the page does: it asks for the route to the position that its search gave."""
    for landmark in LANDMARKS:
        first = find(site, landmark["query"])[0]
        end = (first["lon"], first["lat"])
        route = ask_route(site, {"at": AREA.center}, {"at": end})
        check_connected(route["line"], route["distance_m"], AREA.center, end)
        # T4 asks the routing service itself. This is what the page gives its reader.
        assert route["language"] == "fr-FR", landmark["query"]
        assert route["steps"], landmark["query"]
        for step in route["steps"]:
            assert FRENCH.match(step["text"]), step
    # Every position is written as OpenStreetMap keeps its points, with seven decimals. The middle
    # of a building once had fifteen, and the page's server refused it.
    search = sqlite3.connect(f"file:{built.pack / SEARCH}?mode=ro", uri=True)
    positions = search.execute("select lon, lat from item").fetchall()
    search.close()
    longest = max(len(repr(value).partition(".")[2]) for position in positions for value in position)
    assert longest <= 7, longest
    record("T3 positions in the search", {"positions": len(positions), "most_decimals": longest})


def test_T4_every_instruction_is_in_french(routing):
    pairs = [("pack", a["at"], b["at"]) for a, b in ROUTES]
    pairs.append(("country", LANDMARKS[0]["at"], FIXTURE["bobo_dioulasso"]))
    checked = 0
    for service, a, b in pairs:
        said = {}
        for language in ("fr-FR", "en-US"):
            trip = post(f"{routing[service]}/route", {
                "locations": [{"lon": p[0], "lat": p[1]} for p in (a, b)], "costing": "auto",
                "language": language})["trip"]
            assert trip["language"] == language
            said[language] = [step["instruction"] for step in trip["legs"][0]["maneuvers"]]
        assert len(said["fr-FR"]) == len(said["en-US"]) >= 2
        for french, english in zip(said["fr-FR"], said["en-US"]):
            assert FRENCH.match(french), french
            assert french != english and not FRENCH.match(english), (french, english)
            checked += 1
    record("T4 instructions checked", checked)


def test_T5_a_damaged_extract_is_rejected_and_the_previous_version_keeps_answering(built, extract, site, tmp_path):
    size = extract.stat().st_size
    middle, blocks, altered = (tmp_path / f"{name}.osm.pbf" for name in ("middle", "blocks", "altered"))
    with extract.open("rb") as file:
        middle.write_bytes(file.read(size * 6 // 10))
    cut_between_blocks(extract, blocks, 0.5)
    shutil.copy(middle, altered)
    altered.with_name(altered.name + ".md5").write_text(hashlib.md5(extract.read_bytes()).hexdigest() + "  x\n")

    in_database = "select id, sha256, is_current, roads, places, buildings, addresses from osm.extract"
    before = rows(built.databases["osmAdmin"], in_database) if built.databases else None
    messages = {}
    for file in (middle, blocks, altered):
        with pytest.raises(MapDataError) as error:
            refresh(AREA, "testing", built.data, built.import_url, file)
        messages[file.stem.split(".")[0]] = str(error.value)[:120]
        home = built.data / AREA.name
        assert (home / "current").resolve() == built.release
        assert [p.name for p in (home / "releases").iterdir()] == [built.release.name]
        assert not [p.name for p in home.iterdir() if p.name.startswith((".build", ".current"))]
        # The page that was already running, and one started now.
        check_landmark(find(site, LANDMARKS[2]["query"]), LANDMARKS[2])
        assert ask_route(site, *ROUTES[3])["distance_m"] > 0
    assert "damaged" in messages["middle"] and "checksum" in messages["altered"], messages
    with page(built.data / AREA.name / "current" / "pack") as restarted:
        check_landmark(find(restarted, LANDMARKS[2]["query"]), LANDMARKS[2])
    if before:
        assert rows(built.databases["osmAdmin"], in_database) == before and len(before) == 1
    record("T5 reasons", messages)
    if not before:
        print("\nBLOCKED-TEST T5 needs PostgreSQL with PostGIS for its database half. The files half passed.")


def test_T6_tiles_have_the_expected_layers_and_attribution(built, site):
    for file in (built.release / "map.mbtiles", built.pack / MAP):
        metadata = dict(sqlite3.connect(file).execute("select name, value from metadata"))
        assert "https://www.openstreetmap.org/copyright" in metadata["attribution"]
        assert "OpenStreetMap contributors" in metadata["attribution"]
    expected = {  # around the city centre, and one overview tile
        (14, 8122, 7624): {"building", "transportation", "transportation_name", "landuse", "poi"},
        (12, 2030, 1906): {"transportation", "place", "water", "landuse"},
        (8, 126, 119): {"transportation", "place", "boundary"},
    }
    database = sqlite3.connect(built.pack / MAP)
    for (zoom, column, row), wanted in expected.items():
        tile, = database.execute("select tile_data from tiles where zoom_level = ? and tile_column = ? and"
                                 " tile_row = ?", (zoom, column, 2 ** zoom - 1 - row)).fetchone()
        layers = tile_layers(gzip.decompress(tile))
        assert wanted <= set(layers) and all(layers[name] > 0 for name in wanted), (zoom, layers)
    licences = get(f"{site}/pack.json")["licences"]
    assert "© OpenStreetMap contributors" in [x["attribution"] for x in licences]


def test_T7_the_proprietary_database_is_unchanged_after_a_full_run(built):
    if not ADMIN:
        blocked("T7", "needs PostgreSQL with PostGIS. Set NAVMAP_TEST_ADMIN_URL.")
    assert everything_in(built.databases["platformAdmin"]) == built.platform
    import psycopg
    with pytest.raises(psycopg.OperationalError, match="permission denied for database"):
        rows(built.databases["importOnPlatform"], "select 1")
    # Even with an account that may enter, the import refuses the wrong database.
    with pytest.raises(MapDataError, match="wrong database"):
        refresh(AREA, "testing", built.data, built.databases["platformOwner"], Path(os.environ["NAVMAP_TEST_EXTRACT"]))
    assert everything_in(built.databases["platformAdmin"]) == built.platform


def test_T8_the_pack_is_verified_and_a_damaged_file_is_rejected(built, tmp_path):
    manifest = verify_pack(built.pack)
    sizes = {f["name"]: f["bytes"] for f in manifest["files"]}
    assert sizes == {name: (built.pack / name).stat().st_size for name in FILES}
    for name in FILES:
        copy = tmp_path / name
        shutil.copytree(built.pack, copy)
        with (copy / name).open("r+b") as file:  # one changed byte, same size
            file.seek(sizes[name] // 2)
            byte = file.read(1)
            file.seek(sizes[name] // 2)
            file.write(bytes([byte[0] ^ 1]))
        with pytest.raises(MapDataError, match=f"damaged: {name}"):
            verify_pack(copy)
        started = subprocess.run([sys.executable, "-m", "mapdata", "serve", "--pack", str(copy)], cwd=PIPELINE,
                                 capture_output=True, text=True, env=environment(), timeout=60)
        assert started.returncode == 1 and "damaged" in started.stderr
        (copy / name).unlink()
        with pytest.raises(MapDataError, match="must hold exactly"):
            verify_pack(copy)
        shutil.rmtree(copy)
    record("T8 pack bytes", {"total": manifest["bytes"], **sizes})


def test_T9_the_pack_alone_works_with_the_network_blocked(built, tmp_path):
    possible = subprocess.run(["unshare", "-rn", "ip", "link", "set", "lo", "up"], capture_output=True, text=True)
    if possible.returncode != 0:
        blocked("T9", f"cannot isolate a program from the network here: {possible.stderr.strip()}")
    pack = tmp_path / "phone"
    shutil.copytree(built.pack, pack)
    script = Path(__file__).with_name("m02_offline.py")
    result = subprocess.run(["unshare", "-rn", "sh", "-c", 'ip link set lo up && exec "$@"', "sh",
                             sys.executable, str(script), str(pack)], capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.count("blocked: ") == 2
    record("T9", json.loads(result.stdout.splitlines()[-1]))


def test_static_page_is_complete_and_its_routes_are_samples(built, tmp_path):
    """Writes the static version of the page; T10 opens it in a browser."""
    out = Path(os.environ.get("NAVMAP_TEST_OUT", tmp_path)) / "static-page"
    export_page(built.pack, out)
    samples = json.loads((out / "samples.json").read_text(encoding="utf-8"))
    assert len(samples) == len(AREA.samples)
    for sample in samples:
        route, end = sample["route"], sample["end"]
        check_connected(route["line"], route["distance_m"], AREA.center, (end["lon"], end["lat"]))
        # A sample that crawls along a runway or a track would mislead whoever looks at it.
        assert route["distance_m"] / 1000 / (route["duration_s"] / 3600) > 12, (end["name"], route["duration_s"])
    facts = json.loads((out / "pack.json").read_text(encoding="utf-8"))
    assert "calculated_at" in facts and facts["tiles"] == "tiles/{z}/{x}/{y}.pbf"
    files = [p for p in out.rglob("*") if p.is_file()]
    record("static page", {"files": len(files), "bytes": sum(p.stat().st_size for p in files)})
    # A page that cannot be finished leaves nothing that could be taken for a page.
    unfinished = tmp_path / "pack"
    shutil.copytree(built.pack, unfinished)
    manifest = json.loads((unfinished / "manifest.json").read_text(encoding="utf-8"))
    manifest["samples"].append("zzz no such place")
    (unfinished / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(MapDataError, match="could not be written"):
        export_page(unfinished, tmp_path / "half")
    assert [p.name for p in tmp_path.iterdir()] == ["pack"]
    with pytest.raises(MapDataError, match="is not empty"):
        export_page(built.pack, out)
