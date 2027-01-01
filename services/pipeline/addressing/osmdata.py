"""What the addressing reads from the OpenStreetMap database: roads, walls, existing house
numbers and road names. It only reads. Nothing from there is copied into the proprietary
database, which refers to a road by its way number (ADR 0008)."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Callable

import psycopg
import shapely
from shapely.geometry import LineString

from mapdata.database import assert_osm_database

from .area import AddressingError, Bounds
from .streets import Point, Way

NAME_REACH_M = 5500.0  # a little more than the 5 km in which a street name must be unique


@dataclass
class OsmData:
    extract: int
    ways: list[Way]  # every road within reach, whatever its class
    node_use: Counter  # how many roads meet at each node
    walls: list[LineString]  # in metres
    addresses: list[tuple[str, str, Point]]  # house number, street name or "", position in metres
    names: list[tuple[str, Point]]  # every named road within 5 km: name and a point of it, in metres


def widened(bounds: Bounds, metres: float) -> Bounds:
    west, south, east, north = bounds
    d_lat = metres / 111_320
    d_lon = metres / (111_320 * math.cos(math.radians((south + north) / 2)))
    return west - d_lon, south - d_lat, east + d_lon, north + d_lat


def read_osm(url: str, environment: str, osm_area: str, bounds: Bounds, reach_m: float,
             to_metres: Callable) -> OsmData:
    """Reads the current extract of an area round the bounds."""
    box = "st_makeenvelope(%s, %s, %s, %s, 4326)"
    near, far = widened(bounds, reach_m), widened(bounds, NAME_REACH_M)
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
            f"select way_id, class, coalesce(name, ''), tags, st_asbinary(line), line && {box}"
            f" from osm.road where extract_id = %s and line && {box} order by way_id",
            (*near, extract, *far)).fetchall()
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

    ways, node_use, names = [], Counter(), []
    for way_id, kind, name, tags, wkb, within_reach in roads:
        nodes, line = metres(wkb)
        if name:
            names.append((name, line[len(line) // 2]))
        if within_reach:
            ways.append(Way(way_id, kind, name, tags or {}, nodes, line))
            node_use.update(set(nodes))
    return OsmData(extract, ways, node_use, [LineString(metres(wkb)[1]) for (wkb,) in walls],
                   [(number, street, tuple(to_metres(lon, lat))) for number, street, lon, lat in addresses], names)
