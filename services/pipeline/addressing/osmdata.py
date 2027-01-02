"""What the addressing reads from the OpenStreetMap database: roads, walls, existing house
numbers and road names. It only reads. Nothing from there is copied into the proprietary
database, which refers to a road by its way number (ADR 0008)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable

import psycopg
import shapely
from shapely.geometry import LineString

from mapdata.database import assert_osm_database

from .area import AddressingError, Bounds, widened
from .naming import UNIQUE_WITHIN_M
from .streets import Point, Way


@dataclass
class OsmData:
    extract: int
    ways: list[Way]  # every road within reach, whatever its class
    node_use: Counter  # how many roads meet at each node
    walls: list[LineString]  # in metres
    addresses: list[tuple[str, str, Point]]  # house number, street name or "", position in metres
    names: list[tuple[str, LineString]]  # every named road in the area of names, in metres
    names_within: Bounds  # where a name counts: all the ways, and as far round them as it must be unique


def read_osm(url: str, environment: str, osm_area: str, bounds: Bounds, reach_m: float,
             to_metres: Callable) -> OsmData:
    """Reads the current extract of an area round the bounds."""
    box = "st_makeenvelope(%s, %s, %s, %s, 4326)"
    near = widened(bounds, reach_m)
    with psycopg.connect(url) as db:
        # One view of the data for all the queries, and no way to change anything.
        db.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        db.read_only = True
        assert_osm_database(db, environment)
        row = db.execute("select id from osm.extract where area = %s and is_current", (osm_area,)).fetchone()
        if row is None:
            raise AddressingError(f"the OpenStreetMap database has no extract of {osm_area}")
        extract = row[0]
        roads = db.execute(
            "select way_id, class, coalesce(name, ''), tags, st_asbinary(line)"
            f" from osm.road where extract_id = %s and line && {box} order by way_id", (extract, *near)).fetchall()
        # A road may run far out of the district, and its name must be unique along all of it.
        shapes = shapely.from_wkb([bytes(row[-1]) for row in roads])
        far = widened(tuple(shapely.total_bounds(shapes).tolist()) if roads else near, 1.02 * UNIQUE_WITHIN_M)
        named = db.execute(f"select name, st_asbinary(line) from osm.road where extract_id = %s and line && {box}"
                           " and name <> '' order by way_id", (extract, *far)).fetchall()
        walls = db.execute(f"select st_asbinary(line) from osm.barrier where extract_id = %s and line && {box}"
                           " order by way_id", (extract, *widened(bounds, 100))).fetchall()
        addresses = db.execute(
            "select house_number, coalesce(street, ''), st_x(location), st_y(location) from osm.address"
            f" where extract_id = %s and location && {box} order by osm_type, osm_id",
            (extract, *near)).fetchall()

    def metres(wkb: bytes) -> tuple[tuple[Point, ...], tuple[Point, ...]]:
        nodes = tuple(map(tuple, shapely.get_coordinates(shapely.from_wkb(bytes(wkb))).tolist()))
        xs, ys = to_metres([n[0] for n in nodes], [n[1] for n in nodes])
        return nodes, tuple(zip(xs, ys))

    ways, node_use = [], Counter()
    for way_id, kind, name, tags, wkb in roads:
        nodes, line = metres(wkb)
        ways.append(Way(way_id, kind, name, tags or {}, nodes, line))
        node_use.update(set(nodes))
    return OsmData(extract, ways, node_use, [LineString(metres(wkb)[1]) for (wkb,) in walls],
                   [(number, street, tuple(to_metres(lon, lat))) for number, street, lon, lat in addresses],
                   [(name, LineString(metres(wkb)[1])) for name, wkb in named], far)
