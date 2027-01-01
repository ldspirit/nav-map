"""Reads an OpenStreetMap extract once and stores what the platform uses in a SQLite file.

The database import and the place search are both built from that file, so they always
hold the same objects.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

import osmium

from .area import MapDataError

# The first of these keys that an object has says what kind of place it is.
PLACE_KEYS = ("amenity", "tourism", "leisure", "healthcare", "historic", "aeroway", "shop", "office",
              "railway", "public_transport", "craft", "man_made", "sport", "emergency", "place",
              "natural", "waterway", "landuse", "building", "boundary")
OTHER_NAMES = ("name:fr", "name:en", "official_name", "short_name", "alt_name", "old_name", "loc_name")
ROAD_TAGS = ("ref", "oneway", "junction", "surface", "maxspeed", "lanes", "bridge", "tunnel",
             "access", "service")
BARRIERS = {"wall", "fence", "hedge"}
NOT_A_ROAD = {"bus_stop", "platform", "rest_area", "services", "street_lamp", "proposed",
              "construction", "razed", "abandoned"}
SRID_4326 = "E6100000"

SCHEMA = """
create table road (way_id integer primary key, class text, name text, other_names text,
  tags text, lon real, lat real, line text);
create table place (osm_type text, osm_id integer, kind text, name text, other_names text,
  lon real, lat real, primary key (osm_type, osm_id));
-- The entrance to an airport: its own position is the middle of the runway.
create table terminal (osm_id integer primary key, lon real, lat real);
create table building (osm_type text, osm_id integer, kind text, outline text,
  primary key (osm_type, osm_id));
create table address (osm_type text, osm_id integer, house_number text, street text,
  lon real, lat real, primary key (osm_type, osm_id));
-- Walls, fences and hedges: where one goes round a compound, it shows which buildings
-- belong together.
create table barrier (way_id integer primary key, kind text, line text);
"""


@dataclass(frozen=True)
class Counts:
    roads: int
    places: int
    buildings: int
    addresses: int

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def data_timestamp(pbf: Path) -> str:
    """When the data was current, as written in the extract itself."""
    try:
        header = osmium.io.Reader(str(pbf), osmium.osm.osm_entity_bits.NOTHING).header()
    except RuntimeError as error:
        raise MapDataError(f"not a readable extract: {error}") from error
    stamp = header.get("osmosis_replication_timestamp", "")
    if not stamp:
        raise MapDataError("the extract does not say when its data is from")
    return stamp


def with_srid(wkb_hex: str) -> str:
    """PostGIS form of a geometry: the same bytes plus the coordinate system."""
    if not wkb_hex.startswith("01"):
        raise ValueError("expected little-endian WKB")
    return wkb_hex[:8] + "20" + SRID_4326 + wkb_hex[10:]


def other_names(tags, name: str) -> str:
    found: list[str] = []
    for key in OTHER_NAMES:
        for value in tags.get(key, "").split(";"):
            value = value.strip()
            if value and value != name and value not in found:
                found.append(value)
    return "; ".join(found)


def place_kind(tags) -> str | None:
    if tags.get("highway") == "bus_stop":
        return "highway=bus_stop"
    for key in PLACE_KEYS:
        if key in tags:
            return f"{key}={tags[key]}"
    return None


def middle(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Centre of a closed outline, or the middle point of a line.

    With seven decimals, as OpenStreetMap keeps its own points. A plain average has fifteen,
    which say nothing and which other programs may refuse.
    """
    if len(points) > 3 and points[0] == points[-1]:
        points = points[:-1]
        return (round(sum(p[0] for p in points) / len(points), 7),
                round(sum(p[1] for p in points) / len(points), 7))
    return points[len(points) // 2]


def read_extract(pbf: Path, out: Path) -> Counts:
    """Reads the whole file, so damage anywhere in it is noticed here."""
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript("pragma journal_mode = off; pragma synchronous = off;" + SCHEMA)
    wkb = osmium.geom.WKBFactory()
    seen = {"n": 0, "w": 0, "r": 0}
    rows: dict[str, list[tuple]] = {"road": [], "place": [], "terminal": [], "building": [], "address": [],
                                    "barrier": []}

    def add(table: str, row: tuple) -> None:
        rows[table].append(row)
        if len(rows[table]) >= 20_000:
            flush(table)

    def flush(table: str) -> None:
        if rows[table]:
            db.executemany(f"insert into {table} values ({','.join('?' * len(rows[table][0]))})", rows[table])
            rows[table].clear()

    def add_point_data(osm_type: str, osm_id: int, tags, lon: float, lat: float) -> None:
        name, kind = tags.get("name", "").strip(), place_kind(tags)
        if name and kind:
            add("place", (osm_type, osm_id, kind, name, other_names(tags, name), lon, lat))
        number = tags.get("addr:housenumber", "").strip()
        if number:
            add("address", (osm_type, osm_id, number, tags.get("addr:street"), lon, lat))

    objects = (osmium.FileProcessor(str(pbf))
               .with_areas(osmium.filter.KeyFilter("building", "name", "addr:housenumber"))
               .with_filter(osmium.filter.EmptyTagFilter()))
    try:
        for obj in objects:
            tags = obj.tags
            if obj.is_node():
                seen["n"] += 1
                add_point_data("node", obj.id, tags, obj.lon, obj.lat)
            elif obj.is_way():
                seen["w"] += 1
                points = [(n.lon, n.lat) for n in obj.nodes if n.location.valid()]
                if len(points) < 2:
                    continue
                road = tags.get("highway")
                if road is None:
                    add_point_data("way", obj.id, tags, *middle(points))
                    if tags.get("aeroway") == "terminal":
                        add("terminal", (obj.id, *middle(points)))
                    if tags.get("barrier") in BARRIERS:
                        with contextlib.suppress(RuntimeError, osmium.InvalidLocationError):
                            add("barrier", (obj.id, tags["barrier"], with_srid(wkb.create_linestring(obj))))
                elif road not in NOT_A_ROAD:
                    try:
                        line = with_srid(wkb.create_linestring(obj))
                    except (RuntimeError, osmium.InvalidLocationError):
                        continue  # every point is the same, or one is missing
                    kept = {key: tags[key] for key in ROAD_TAGS if key in tags}
                    name = tags.get("name", "").strip() or None
                    add("road", (obj.id, road, name, other_names(tags, name or ""),
                                 json.dumps(kept, ensure_ascii=False), *points[len(points) // 2], line))
            elif obj.is_relation():
                seen["r"] += 1
            elif obj.is_area():
                osm_type = "way" if obj.from_way() else "relation"
                if osm_type == "relation":
                    outer = max(obj.outer_rings(), key=len, default=None)
                    if outer is not None:
                        add_point_data(osm_type, obj.orig_id(), tags,
                                       *middle([(n.lon, n.lat) for n in outer]))
                if tags.get("building", "no") != "no":
                    add("building", (osm_type, obj.orig_id(), tags["building"],
                                     with_srid(wkb.create_multipolygon(obj))))
    except RuntimeError as error:
        raise MapDataError(f"the extract is damaged: {error}") from error
    for table in rows:
        flush(table)
    db.commit()
    # A file cut exactly between two blocks still reads without an error.
    if not all(seen.values()):
        raise MapDataError(f"the extract is incomplete: nodes, ways, relations = {tuple(seen.values())}")
    counts = Counts(*(db.execute(f"select count(*) from {t}").fetchone()[0]
                      for t in ("road", "place", "building", "address")))
    db.close()
    return counts
