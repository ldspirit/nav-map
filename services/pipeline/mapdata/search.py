"""The offline place search of a pack: streets, public places and government-issued addresses.

It is one SQLite file with a full-text index, so a phone and a small server can both read it.
"""

from __future__ import annotations

import math
import re
import sqlite3
import struct
from pathlib import Path

from .area import Area

FORMAT = 1
SAME_STREET_M = 150  # pieces with the same name and this close to each other are one street
TERMINAL_MAX_M = 4000  # from the middle of an airport
DISTRICTS = ("suburb", "quarter", "neighbourhood", "village", "town", "hamlet")
DISTRICT_MAX_M = 2500
# How prominent a place is. It decides between results that match equally well.
WEIGHT = {
    "aeroway=aerodrome": 10, "aeroway=terminal": 10, "amenity=university": 9, "amenity=hospital": 9,
    "leisure=stadium": 9, "place=city": 9, "amenity=marketplace": 8, "tourism=museum": 8,
    "historic=monument": 8, "historic=memorial": 8, "amenity=townhall": 8, "office=government": 7,
    "railway=station": 8, "amenity=bus_station": 7, "amenity=embassy": 7, "office=diplomatic": 7,
    "amenity=place_of_worship": 5, "amenity=theatre": 6, "amenity=library": 6, "amenity=college": 6,
    "leisure=park": 6, "place=suburb": 7, "place=quarter": 6, "place=neighbourhood": 6,
    "place=village": 6, "place=town": 8, "tourism=hotel": 5, "amenity=school": 4,
    "highway=bus_stop": 0, "amenity=pharmacy": 4, "amenity=clinic": 5, "amenity=police": 5, "amenity=bank": 4,
}
SCHEMA = """
create table meta (name text primary key, value text);
create table item (
  id integer primary key,
  kind text not null check (kind in ('street', 'place', 'address')),
  category text not null,
  name text not null,
  other_names text not null,
  district text not null,
  lon real not null,
  lat real not null,
  weight integer not null,
  osm text not null              -- the OpenStreetMap object the item comes from
);
create virtual table item_text using fts5 (name, other_names, district, content = 'item',
  content_rowid = 'id', prefix = '2 3', tokenize = 'unicode61 remove_diacritics 2');
"""


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat = math.radians((a[1] + b[1]) / 2)
    return 6_371_000 * math.hypot(math.radians(b[0] - a[0]) * math.cos(lat), math.radians(b[1] - a[1]))


#: One piece of a street: its OpenStreetMap number, and its two ends and middle.
Piece = tuple[int, tuple[tuple[float, float], ...]]


def ends_and_middle(line: str) -> tuple[tuple[float, float], ...]:
    """From the stored geometry: byte order, type, coordinate system, count, then the points."""
    raw = bytes.fromhex(line)
    count = struct.unpack_from("<I", raw, 9)[0]
    return tuple(struct.unpack_from("<2d", raw, 13 + 16 * index) for index in (0, count // 2, count - 1))


def join_streets(pieces: list[Piece]) -> list[list[Piece]]:
    """Groups pieces of one name into streets: neighbours of neighbours belong together."""
    def close(a: Piece, b: Piece) -> bool:
        return any(distance_m(p, q) <= SAME_STREET_M for p in a[1] for q in b[1])

    left, streets = sorted(pieces), []
    while left:
        group, waiting = [], [left.pop(0)]
        while waiting:
            piece = waiting.pop()
            group.append(piece)
            near = [p for p in left if close(p, piece)]
            left = [p for p in left if p not in near]
            waiting += near
        streets.append(sorted(group))
    return streets


def with_joined_spelling(name: str, other: str) -> str:
    """Adds the spelling without apostrophes, so that Nkrumah also finds N'Krumah."""
    joined = re.sub("['’]", "", name)
    return other if joined == name else "; ".join(filter(None, [other, joined]))


def build_search(staging: Path, area: Area, out: Path) -> int:
    source = sqlite3.connect(f"file:{staging}?mode=ro", uri=True)
    west, south, east, north = area.bounds
    inside = f"lon between {west} and {east} and lat between {south} and {north}"
    districts = [(name, (lon, lat)) for name, lon, lat in source.execute(
        f"select name, lon, lat from place where {inside} and kind in "
        f"({','.join('?' * len(DISTRICTS))}) order by osm_id", [f"place={d}" for d in DISTRICTS])]

    def district(lon: float, lat: float, name: str) -> str:
        near = min(((distance_m((lon, lat), at), n) for n, at in districts if n != name), default=None)
        return near[1] if near and near[0] <= DISTRICT_MAX_M else ""

    # Inside the pack only: the page gives no route to a place outside it.
    terminals = source.execute(f"select lon, lat from terminal where {inside} order by osm_id").fetchall()
    items: list[tuple] = []
    for osm_type, osm_id, kind, name, other, lon, lat in source.execute(
            f"select osm_type, osm_id, kind, name, other_names, lon, lat from place where {inside}"
            " order by osm_type, osm_id"):
        if kind == "aeroway=aerodrome":
            near = [t for t in terminals if distance_m(t, (lon, lat)) <= TERMINAL_MAX_M]
            lon, lat = near[0] if near else (lon, lat)
        items.append(("place", kind, name, with_joined_spelling(name, other), district(lon, lat, name), lon, lat,
                      WEIGHT.get(kind, 2), f"{osm_type}/{osm_id}"))

    streets: dict[str, list[Piece]] = {}
    details: dict[int, tuple[str, str]] = {}
    for way_id, kind, name, other, line in source.execute(
            "select way_id, class, name, other_names || coalesce('; ' || (tags ->> 'ref'), ''), line"
            f" from road where name is not null and {inside} order by way_id"):
        streets.setdefault(name, []).append((way_id, ends_and_middle(line)))
        details[way_id] = (kind, other)
    for name, pieces in streets.items():
        for group in join_streets(pieces):
            way_id, (_, (lon, lat), _) = group[len(group) // 2]
            kind, _ = details[way_id]
            other = "; ".join(sorted({d for w, *_ in group for d in details[w][1].split("; ") if d}))
            items.append(("street", f"highway={kind}", name, with_joined_spelling(name, other), district(lon, lat, name), lon, lat,
                          min(6, 2 + len(group) // 3), f"way/{way_id}"))

    for osm_type, osm_id, number, street, lon, lat in source.execute(
            "select osm_type, osm_id, house_number, street, lon, lat from address"
            f" where street is not null and {inside} order by osm_type, osm_id"):
        # Mappers sometimes write a business name in the number field.
        if re.fullmatch(r"\d[\w /-]{0,9}", number):
            items.append(("address", "address", f"{number} {street}", "", district(lon, lat, ""),
                          lon, lat, 3, f"{osm_type}/{osm_id}"))

    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    db.execute("insert into meta values ('format', ?)", (str(FORMAT),))
    db.executemany("insert into item (kind, category, name, other_names, district, lon, lat, weight, osm)"
                   " values (?, ?, ?, ?, ?, ?, ?, ?, ?)", items)
    db.execute("insert into item_text (item_text) values ('rebuild')")
    db.execute("insert into item_text (item_text) values ('optimize')")
    db.commit()
    db.execute("vacuum")
    db.close()
    return len(items)
