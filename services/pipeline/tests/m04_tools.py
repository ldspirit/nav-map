"""Databases for the tests of milestone 4: the two real districts, and a hand-made town with
roads, walls and buildings drawn in metres round a point in Burkina Faso."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import psycopg
import pyarrow as pa
import pyarrow.parquet
from pyproj import Transformer

from addressing.area import Area, District, FootprintSource, load_area
from addressing.footprints import COLUMNS
from addressing.job import Summary, run_district

from mapdata.database import import_extract
from mapdata.osmread import data_timestamp, read_extract
from mapdata.pack import sha256

PIPELINE = Path(__file__).resolve().parents[1]
ADMIN = os.environ.get("NAVMAP_TEST_ADMIN_URL", "")
PROJECTION = "EPSG:32630"
TO_METRES = Transformer.from_crs(4326, PROJECTION, always_xy=True).transform
TO_LONLAT = Transformer.from_crs(PROJECTION, 4326, always_xy=True).transform
ORIGIN = TO_METRES(-1.5, 12.4)
DOWNLOAD = "0" * 64  # stands for the checksum of the building file

#: For labelled test data only. Candidates found by spacing have a confidence of 0.11 to 0.48.
#: Numbering them is right for a preview and far too low for permanent numbers: no value for
#: real use has been decided (data-quality report, docs/spike/data-quality.md).
TEST_CONFIDENCE, TEST_ATTACH_M = 0.05, 50


def fresh_databases() -> dict[str, str]:
    """Empty, migrated test databases. Every call throws the previous ones away."""
    made = subprocess.run(["node", PIPELINE.parent / "api" / "tests" / "create-databases.ts"],
                          capture_output=True, text=True)
    assert made.returncode == 0, made.stderr
    return json.loads(made.stdout.splitlines()[-1])


def change_settings(urls: dict[str, str], confidence: float, attach_m: int, reason: str) -> None:
    with psycopg.connect(urls["platformApp"]) as db:
        for key, value in (("compound_confidence", confidence), ("street_attach_distance", attach_m)):
            db.execute("select ops.change_setting(%s, 'BF', %s::jsonb, 'system', null, %s)", (key, str(value), reason))


def load_extract(urls: dict[str, str], pbf: Path, work: Path) -> None:
    """Puts an OpenStreetMap extract of the country into the test database, as a refresh does."""
    staging = work / f"{pbf.stem}.sqlite"
    if not staging.is_file():
        read_extract(pbf, staging)
    import_extract(urls["import"], "testing", "burkina-faso", "https://download.geofabrik.de/", sha256(pbf),
                   data_timestamp(pbf), staging)


def run_districts(urls: dict[str, str], buildings: Path) -> dict[str, Summary]:
    """Numbers the two real districts with the settings for test data."""
    area = load_area("burkina-faso")
    return {district.key: run_district(urls["platformApp"], urls["app"], "testing", area, district, buildings)
            for district in area.districts}


def lonlat(x: float, y: float) -> tuple[float, float]:
    return TO_LONLAT(ORIGIN[0] + x, ORIGIN[1] + y)


def wkt_line(points) -> str:
    return "SRID=4326;LINESTRING(" + ", ".join("%.8f %.8f" % lonlat(*p) for p in points) + ")"


def bounds(west: float, south: float, east: float, north: float) -> tuple[float, float, float, float]:
    (w, s), (e, n) = lonlat(west, south), lonlat(east, north)
    return w, s, e, n


class Town:
    def __init__(self, databases: dict[str, str], folder: Path, district: District) -> None:
        self.urls, self.folder, self.extracts = databases, folder, 0
        self.area = Area("town", "BF", "fr", "town", PROJECTION,
                         FootprintSource("open-buildings-v3", "CC-BY-4.0", "https://example.test/buildings.csv.gz",
                                         DOWNLOAD, 0, 0.75, district.bounds), (district,))
        self.district = district
        self.file = folder / "buildings.parquet"
        self.houses: dict[str, tuple] = {}

    # ---- the world

    def roads(self, ways: dict[int, dict], walls: dict[int, list] | None = None,
              addresses: list[tuple[str, str | None, float, float]] = ()) -> None:
        """A new OpenStreetMap extract replaces the current one, as a refresh does."""
        self.extracts += 1
        with psycopg.connect(self.urls["import"]) as db:
            extract = db.execute(
                "insert into osm.extract (area, source_url, sha256, data_timestamp) values"
                " ('town', 'https://example.test/town.osm.pbf', %s, now()) returning id",
                (f"{self.extracts:064x}",)).fetchone()[0]
            for way_id, way in ways.items():
                db.execute(
                    "insert into osm.road (extract_id, way_id, class, name, tags, line) values (%s, %s, %s, %s, %s, %s)",
                    (extract, way_id, way.get("kind", "residential"), way.get("name"),
                     json.dumps(way.get("tags", {})), wkt_line(way["line"])))
            for way_id, line in (walls or {}).items():
                db.execute("insert into osm.barrier (extract_id, way_id, kind, line) values (%s, %s, 'wall', %s)",
                           (extract, way_id, wkt_line(line)))
            for n, (number, street, x, y) in enumerate(addresses):
                db.execute(
                    "insert into osm.address (extract_id, osm_type, osm_id, house_number, street, location)"
                    " values (%s, 'node', %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326))",
                    (extract, n + 1, number, street, *lonlat(x, y)))
            db.execute("delete from osm.extract where area = 'town' and id <> %s", (extract,))
            db.execute("update osm.extract set is_current = true, roads = %s, places = 0, buildings = 0,"
                       " addresses = %s where id = %s", (len(ways), len(addresses), extract))

    def build(self, **houses: tuple) -> None:
        """Adds buildings to the file of building outlines: name=(x, y) or (x, y, width, depth)
        or (x, y, width, depth, confidence). x and y are the south-west corner."""
        self.houses.update(houses)
        rows = {name: [] for name in COLUMNS}
        for name, house in sorted(self.houses.items()):
            x, y, width, depth, confidence = (*house, *(8, 8, 0.85)[len(house) - 2:])
            corners = [(x, y), (x + width, y), (x + width, y + depth), (x, y + depth), (x, y)]
            lon, lat = lonlat(x + width / 2, y + depth / 2)
            for column, value in zip(COLUMNS, (lat, lon, width * depth, confidence, "POLYGON((" + ", ".join(
                    "%.9f %.9f" % lonlat(*c) for c in corners) + "))", name)):
                rows[column].append(value)
        table = pa.table(rows, schema=pa.schema(list(COLUMNS.items()))).replace_schema_metadata(
            {"source_sha256": DOWNLOAD, "obtained_on": "2027-01-01"})
        pyarrow.parquet.write_table(table, self.file)

    def settings(self, confidence: float, attach_m: int) -> None:
        change_settings(self.urls, confidence, attach_m, "test town")

    def run(self) -> Summary:
        return run_district(self.urls["platformApp"], self.urls["app"], "testing", self.area, self.district, self.file)

    # ---- looking at the result

    def sql(self, query: str, *values, role: str = "platformAdmin") -> list[tuple]:
        with psycopg.connect(self.urls[role]) as db:
            found = db.execute(query, values)
            return found.fetchall() if found.description else []

    def property_of(self, house: str):
        found = self.sql("select f.property_id from place.footprint f join place.provenance v on v.id = f.provenance_id"
                         " where v.source_ref like %s", f"%:{house}:%")
        assert len(found) == 1, (house, found)
        return found[0][0]

    def footprint(self, house: str):
        return self.sql("select f.id from place.footprint f join place.provenance v on v.id = f.provenance_id"
                        " where v.source_ref like %s", f"%:{house}:%")[0][0]

    def address(self, house: str) -> tuple | None:
        """(number with letter, street name as shown, side) of a building's property, or None."""
        found = self.sql(
            "select n.number || n.suffix, s.name, s.street_type, s.name_source, n.side from place.address_number n"
            " join place.street s on s.id = n.street_id where n.property_id = %s and n.superseded_at is null",
            self.property_of(house))
        return found[0] if found else None

    def number(self, house: str) -> str | None:
        found = self.address(house)
        return found[0] if found else None

    def numbers(self) -> dict[str, str]:
        """Every current number, by building."""
        return {name: label for name in self.houses if (label := self.number(name))}

    def stored(self) -> list[tuple]:
        """Everything that must never change, as plain rows."""
        return self.sql(
            "select 'number', n.id::text, n.street_id::text, n.property_id::text, n.number::text, n.suffix, n.side,"
            " n.distance_m::text from place.address_number n union all"
            " select 'street', s.id::text, s.name_source, coalesce(s.name, ''), coalesce(s.street_type, ''),"
            " s.direction, st_astext(s.numbering_start), '' from place.street s union all"
            " select 'property', p.id::text, '', '', '', '', '', '' from place.property p order by 1, 2")

    def tasks(self) -> list[tuple[str, str]]:
        return [tuple(row) for row in self.sql(
            "select kind, split_part(subject, ':', 1) from place.review_task order by kind, subject")]
