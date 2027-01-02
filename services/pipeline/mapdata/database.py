"""Loads one extract into the OpenStreetMap database.

Everything happens in one transaction: readers see the old data until the new data is
complete, and an error leaves the old data in place.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import psycopg

from .area import MapDataError
from .osmread import Counts

TABLES = {
    "road": "way_id, class, name, other_names, tags, line",
    "place": "osm_type, osm_id, kind, name, other_names, location",
    "building": "osm_type, osm_id, kind, outline",
    "address": "osm_type, osm_id, house_number, street, location",
}
#: Loaded with the extract, but not part of the counts that say whether an extract is whole.
UNCOUNTED = {"barrier": "way_id, kind, line"}
POINT = "'SRID=4326;POINT(' || lon || ' ' || lat || ')'"


def assert_osm_database(db: psycopg.Connection, environment: str) -> None:
    """Refuses any database that is not the OpenStreetMap database of this environment."""
    found = db.execute("select to_regclass('ops.environment') is not null").fetchone()[0]
    marker = db.execute("select name, kind from ops.environment").fetchone() if found else None
    if marker != (environment, "osm"):
        raise MapDataError(f"wrong database: expected ({environment}, osm), found {marker}")


def import_extract(url: str, environment: str, area: str, source_url: str, sha256: str,
                   timestamp: str, staging: Path) -> Counts:
    source = sqlite3.connect(f"file:{staging}?mode=ro", uri=True)
    with psycopg.connect(url) as db:
        assert_osm_database(db, environment)
        # Two imports of one area wait for each other.
        db.execute("select pg_advisory_xact_lock(hashtext('osm-import:' || %s))", (area,))
        extract = db.execute(
            "insert into osm.extract (area, source_url, sha256, data_timestamp)"
            " values (%s, %s, %s, %s) returning id", (area, source_url, sha256, timestamp)).fetchone()[0]
        for table, columns in (TABLES | UNCOUNTED).items():
            selected = columns.replace("location", POINT)
            with db.cursor().copy(f"copy osm.{table} (extract_id, {columns}) from stdin") as copy:
                for row in source.execute(f"select {selected} from {table}"):
                    copy.write_row((extract, *row))
        counts = Counts(*(db.execute(f"select count(*) from osm.{table} where extract_id = %s",
                                     (extract,)).fetchone()[0] for table in TABLES))
        expected = Counts(*(source.execute(f"select count(*) from {t}").fetchone()[0] for t in TABLES))
        if counts != expected:
            raise MapDataError(f"the database holds {counts}, the extract {expected}")
        db.execute("delete from osm.extract where area = %s and id <> %s", (area, extract))
        db.execute("update osm.extract set is_current = true, roads = %s, places = %s, buildings = %s,"
                   " addresses = %s where id = %s", (*counts.as_dict().values(), extract))
    return counts
