"""The figures of docs/spike/data-quality.md (spike section B), measured again from the files.

    python tests/measure_quality.py <extract.osm.pbf> <buildings.parquet>

It needs no database, writes nothing but counts and shares, and takes a few minutes.
"""

from __future__ import annotations

import json
import random
import sqlite3
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet
import shapely
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import LineString, Point

from addressing.area import load_area, widened
from addressing.compounds import OVERSIZE, Rules, compare_with_walls, group, walled_areas
from addressing.footprints import inside, read
from addressing.naming import key
from addressing.numbering import LEFT, NumberingError, assign_later, assign_numbers, locate
from addressing.streets import GROUPS, Way, chain_ways, is_street, join_named, orient
from mapdata.osmread import read_extract

AREA = load_area("burkina-faso")
CITY = AREA.footprints.city_bounds
LEAST = AREA.footprints.least_confidence
TO_METRES = Transformer.from_crs(4326, AREA.projection, always_xy=True).transform
CAR = set(GROUPS) | {"service", "motorway", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


def metres(shapes):
    return shapely.transform(shapes, lambda c: np.column_stack(TO_METRES(c[:, 0], c[:, 1])))


def share(part, whole) -> float:
    return round(100 * float(part) / max(1, whole), 1)


class Osm:
    """Roads, walls, buildings and addresses of the city, straight from the extract."""

    def __init__(self, pbf: Path) -> None:
        with tempfile.TemporaryDirectory() as work:
            read_extract(pbf, Path(work) / "osm.sqlite")
            db = sqlite3.connect(Path(work) / "osm.sqlite")
            box = shapely.box(*CITY)

            def shapes(sql: str) -> list[tuple]:
                found = db.execute(sql).fetchall()
                geometry = shapely.from_wkb([row[-1] for row in found])
                return [(*row[:-1], shape) for row, shape, ok in zip(found, geometry, shapely.intersects(geometry, box)) if ok]

            self.roads = shapes("select way_id, class, coalesce(name, ''), tags, line from road order by way_id")
            self.walls = [LineString(metres(shape)) for _, shape in shapes("select way_id, line from barrier order by way_id")]
            self.buildings = [shape for _, shape in shapes("select osm_id, outline from building order by osm_type, osm_id")]
            self.addresses = [(number, street, Point(TO_METRES(lon, lat))) for number, street, lon, lat in db.execute(
                "select house_number, coalesce(street, ''), lon, lat from address order by osm_type, osm_id")
                if CITY[0] <= lon <= CITY[2] and CITY[1] <= lat <= CITY[3]]
            db.close()

    def near(self, bounds) -> list[tuple]:
        box = shapely.box(*bounds)
        return [road for road in self.roads if road[-1].intersects(box)]


def as_ways(roads) -> list[Way]:
    return [Way(way, kind, name, json.loads(tags), tuple(map(tuple, line.coords)), tuple(map(tuple, metres(line).coords)))
            for way, kind, name, tags, line in roads]


def number_all(shapes, candidates, streets, metric: bool, later: float = 0.0):
    """Numbers candidates on their nearest street. Returns building -> (street, label), and counts."""
    parts = [(LineString(part), i) for i, street in enumerate(streets) for part in street.parts]
    tree = STRtree([part for part, _ in parts])
    on = defaultdict(list)
    for n, candidate in enumerate(candidates):
        if candidate.kind == OVERSIZE:
            continue
        shape = shapely.union_all([shapes[i] for i in candidate.members])
        near = tree.query_nearest(shape, max_distance=50)
        if not len(near):
            continue
        street = min(parts[int(i)][1] for i in near)
        try:
            on[street].append(locate(f"{n:06d}", (shape.centroid.x, shape.centroid.y), streets[street].backbone))
        except NumberingError:
            continue
    labels, counts, draw = {}, Counter(), random.Random(1)
    for street, houses in sorted(on.items()):
        if metric:  # the distance in metres, odd on the left and even on the right; the next free one if taken
            used, given = set(), []
            for house in sorted(houses, key=lambda h: (h.chainage_m, h.side, h.property_id)):
                number = max(1, round(house.chainage_m))
                number += (number % 2 == 1) != (house.side == LEFT)
                counts["moved_on"] += number in used
                while number in used:
                    number += 2
                used.add(number)
                given.append((house.property_id, str(number)))
        else:
            chosen = {h.property_id for h in houses if later and draw.random() < later}
            first = assign_numbers([h for h in houses if h.property_id not in chosen])
            added, left = assign_later(first, [h for h in houses if h.property_id in chosen])
            counts["later"] += len(chosen)
            counts["letters"] += sum(bool(a.suffix) for a in added)
            counts["new_numbers"] += sum(not a.suffix for a in added)
            counts.update(error.task for _, error in left)
            given = [(a.property_id, a.label) for a in first + added]
            counts["highest"] += sum(max((a.number for a in first if a.side == s), default=0) + (s == LEFT) for s in ("left", "right")) // 2
        counts["numbered"] += len(given)
        for prop, label in given:
            for i in candidates[int(prop)].members:
                labels[i] = (street, label)
    return labels, counts


def district(osm: Osm, buildings: Path, one) -> dict:
    everything = read(buildings, one.bounds)
    prints = [f for f in everything if f.confidence >= LEAST]
    shapes = shapely.make_valid(metres(shapely.from_wkt([f.wkt for f in prints])))
    roads = osm.near(widened(one.bounds, 2000))
    lines = {name: metres(np.array([road[-1] for road in roads if keep(road)])) for name, keep in {
        "any_road": lambda r: True, "car_road": lambda r: r[1] in CAR,
        "street": lambda r: is_street(Way(0, r[1], r[2], json.loads(r[3]), (), ()))}.items()}
    away = {name: STRtree(some).query_nearest(shapes, return_distance=True, all_matches=False)[1] for name, some in lines.items()}
    box = shapely.box(*one.bounds)
    in_osm = metres(np.array([b for b in osm.buildings if b.intersects(box)]))
    met = STRtree(shapes).query(in_osm, "intersects")
    ways = [LineString(metres(road[-1])) for road in roads]
    streets = join_named(chain_ways(as_ways(roads)))
    for street in streets:
        orient(street)
    candidates = group(shapes, ways, osm.walls, Rules())
    other = group(shapes, ways, osm.walls, replace(Rules(), gap_m=0.5))
    stable = {}
    for name, metric in (("sequential", False), ("distance", True)):
        one_way, counts = number_all(shapes, candidates, streets, metric)
        other_way, _ = number_all(shapes, other, streets, metric)
        both = one_way.keys() & other_way.keys()
        stable[name] = {"buildings": len(both), "same_address_percent": share(sum(one_way[i] == other_way[i] for i in both), len(both)),
                        **({"took_the_next_free_number_percent": share(counts["moved_on"], counts["numbered"])} if metric else
                           {"numbers_skipped_percent": share(counts["highest"] - counts["numbered"], counts["highest"])})}
    _, late = number_all(shapes, candidates, streets, False, later=0.1)
    sizes = [len(c.members) for c in candidates]
    return {
        "footprints": len(everything), "footprints_used": len(prints),
        "by_confidence": {f"{low:.2f}": sum(low <= f.confidence < high for f in everything)
                          for low, high in ((0.65, 0.70), (0.70, 0.75), (0.75, 0.80), (0.80, 0.90), (0.90, 1.01))},
        "median_area_m2": round(statistics.median(f.area_m2 for f in prints), 1),
        "B1_within_percent": {name: {m: share((d <= m).sum(), len(d)) for m in (30, 50, 100)} for name, d in away.items()},
        "B6_farther_percent": {name: {m: share((away[name] > m).sum(), len(shapes)) for m in (50, 100, 200)}
                               for name in ("any_road", "car_road")},
        "B2_openstreetmap_buildings": len(in_osm),
        "B2_openstreetmap_buildings_met_percent": share(len(set(met[0].tolist())), len(in_osm)),
        "B2_footprints_met_percent": share(len(set(met[1].tolist())), len(shapes)) if len(in_osm) else None,
        "B3_candidates": len(candidates), "B3_kinds": dict(Counter(c.kind for c in candidates)),
        "B3_confidence": {str(k): v for k, v in sorted(Counter(c.confidence for c in candidates).items())},
        "B3_buildings_per_candidate": {"median": statistics.median(sizes), "mean": round(statistics.mean(sizes), 2)},
        "B3_buildings_in_oversize_percent": share(sum(len(c.members) for c in candidates if c.kind == OVERSIZE), len(shapes)),
        "B5_same_input_other_grouping": stable, "B5_one_in_ten_later": dict(late)}


def walls(osm: Osm, buildings: Path) -> dict:
    """B3: candidates found without walls, against the compounds whose wall a mapper drew."""
    table = pyarrow.parquet.read_table(buildings)
    table = table.filter(pc.and_(inside(table, CITY), pc.greater_equal(table["confidence"], LEAST)))
    points = shapely.points(*TO_METRES(table["longitude"].to_numpy(), table["latitude"].to_numpy()))
    roads, result = [LineString(metres(road[-1])) for road in osm.roads], {}
    for gap in (0.5, 1.0, 1.5):
        rules = replace(Rules(), gap_m=gap)
        yards = walled_areas(osm.walls, rules)
        near = np.unique(STRtree(yards).query(points, "dwithin", 80)[0])
        shapes = shapely.make_valid(metres(shapely.from_wkt(table["geometry"].take(near).to_pylist())))
        found = compare_with_walls(list(shapes), roads, osm.walls, rules)
        result[f"gap_{gap}_m"] = {
            "walled_compounds_with_a_building": found.compounds,
            **{name: share(getattr(found, name), found.compounds) for name in ("exact", "split", "merged")},
            "right_by_distance_to_next_building": {
                f"from {least:g} m": {"candidates": n, "percent": share(ok, n)} for least, n, ok in found.by_margin}}
    return result


def official_numbers(osm: Osm) -> dict:
    """Are the door numbers that exist today distances along the street, in metres?"""
    streets = [s for s in join_named(chain_ways(as_ways(osm.roads))) if s.name]
    named, lines = defaultdict(list), [LineString(s.backbone) for s in streets]
    for i, street in enumerate(streets):
        named[key(street.name)].append(i)
    doors = defaultdict(list)
    for number, street, point in osm.addresses:
        near = sorted((lines[i].distance(point), i) for i in named.get(key(street), []) if street)
        if number.isdigit() and near and near[0][0] <= 150:
            doors[near[0][1]].append((int(number), lines[near[0][1]].project(point)))
    spread, pairs, close, each = [], 0, 0, []
    for i, found in doors.items():
        if len({n for n, _ in found}) < 2:
            continue
        here = {"doors": len(found), "pairs": 0, "pairs_between_0.7_and_1.3": 0}
        each.append(here)
        # Two doors of one street: is the difference of their numbers the distance between them?
        for a in range(len(found)):
            for b in range(a + 1, len(found)):
                (n, at), (m, to) = found[a], found[b]
                if abs(at - to) >= 30 and n != m:
                    pairs += 1
                    ratio = abs(n - m) / abs(at - to)
                    spread.append(ratio)
                    close += 0.7 <= ratio <= 1.3
                    here["pairs"] += 1
                    here["pairs_between_0.7_and_1.3"] += 0.7 <= ratio <= 1.3
    spread.sort()
    return {"addresses_in_the_city": len(osm.addresses), "with_number_and_street_found": sum(map(len, doors.values())),
            "streets_with_two_or_more": sum(len({n for n, _ in f}) > 1 for f in doors.values()),
            "pairs_of_doors": pairs, "number_difference_per_metre_median": round(statistics.median(spread), 2) if spread else None,
            "pairs_between_0.7_and_1.3_percent": share(close, pairs),
            # Pairs of one street are not independent of each other, so the streets count, not the pairs.
            "each_street": sorted(each, key=lambda one: (-one["pairs"], -one["doors"]))}


if __name__ == "__main__":
    extract, parquet = Path(sys.argv[1]), Path(sys.argv[2])
    data = Osm(extract)
    print(json.dumps({"extract": extract.name, "city_roads": len(data.roads),
                      "official_numbers": official_numbers(data),
                      "B3_walls": walls(data, parquet),
                      **{one.key: district(data, parquet, one) for one in AREA.districts}}, indent=1, ensure_ascii=False))
