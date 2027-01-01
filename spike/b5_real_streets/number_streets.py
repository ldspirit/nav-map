"""Spike test B5 on real data: number real streets in the two approved districts.

Throwaway spike code. It reads OpenStreetMap roads and buildings, groups buildings
into candidate compounds by spacing only, chains road pieces into streets, and runs
the prototype numbering algorithm from services/pipeline/addressing.

Usage:
    python -I number_streets.py <extract.osm.pbf> <out_dir>

Prints totals only. The generated numbers are written to <out_dir>, which must be
inside the ignored data/ folder: they are test data and are never published.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import osmium
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import polygonize, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "pipeline"))
from addressing.numbering import (  # noqa: E402
    LEFT, Located, NumberingError, assign_infill, assign_numbers, locate)

# min_lon, min_lat, max_lon, max_lat. OpenStreetMap has no outline for either
# district, so these boxes are drawn around its place names and need confirming.
DISTRICTS = {
    "Gounghin": (-1.562, 12.349, -1.537, 12.367),
    "Nioko 2": (-1.468, 12.419, -1.443, 12.437),
}
MARGIN = 0.004  # degrees of road kept around a district
STREET_CLASSES = {"residential", "living_street", "unclassified", "tertiary", "secondary",
                  "primary", "trunk", "road", "pedestrian"}
MAX_TURN = 30.0  # degrees; an unnamed street continues through a junction if straighter
GAP_M = 3.0  # buildings closer than this, in one road block, form one candidate
MAX_COMPOUND_M2 = 2000.0  # larger candidates are treated as low confidence
MAX_ATTACH_M = 50.0  # farther from any street: stays Mapped

TO_UTM = Transformer.from_crs(4326, 32630, always_xy=True)
TO_WGS = Transformer.from_crs(32630, 4326, always_xy=True)


def read(pbf: Path):
    roads = {d: [] for d in DISTRICTS}
    buildings = {d: [] for d in DISTRICTS}
    house_numbers = Counter()
    for way in osmium.FileProcessor(str(pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations():
        if not way.is_way():
            continue
        highway, building = way.tags.get("highway"), way.tags.get("building")
        if not highway and not building:
            continue
        nodes = [(n.ref, n.location.lon, n.location.lat) for n in way.nodes if n.location.valid()]
        if len(nodes) < 2:
            continue
        for name, (x0, y0, x1, y1) in DISTRICTS.items():
            if highway and any(x0 - MARGIN <= lon <= x1 + MARGIN and y0 - MARGIN <= lat <= y1 + MARGIN
                               for _, lon, lat in nodes):
                points = [(ref, *TO_UTM.transform(lon, lat)) for ref, lon, lat in nodes]
                roads[name].append((way.id, highway, way.tags.get("name", ""), points))
            elif building and len(nodes) >= 4:
                lon = sum(n[1] for n in nodes) / len(nodes)
                lat = sum(n[2] for n in nodes) / len(nodes)
                if x0 <= lon <= x1 and y0 <= lat <= y1:
                    shape = Polygon([TO_UTM.transform(a, b) for _, a, b in nodes]).buffer(0)
                    if shape.area > 0:
                        buildings[name].append(shape)
                        house_numbers[name] += "addr:housenumber" in way.tags
    return roads, buildings, house_numbers


def split_at_junctions(roads):
    """Cut ways at shared nodes, so every edge runs between two junctions or ends."""
    uses = Counter(ref for *_, points in roads for ref, _, _ in points)
    edges = []
    for _, highway, name, points in roads:
        part = [points[0]]
        for point in points[1:]:
            part.append(point)
            if uses[point[0]] > 1 or point is points[-1]:
                if LineString([p[1:] for p in part]).length > 0:
                    edges.append((name, part))
                part = [point]
    return edges


def chain(edges):
    """Join edges into streets: same name, and for each junction the straightest pairs."""
    ends = defaultdict(list)
    for i, (_, points) in enumerate(edges):
        ends[points[0][0]].append((i, 0))
        ends[points[-1][0]].append((i, 1))

    def heading(i, end):  # direction leaving the junction, over the first 15 m or so
        points = edges[i][1] if end == 0 else edges[i][1][::-1]
        x0, y0 = points[0][1:]
        for _, x, y in points[1:]:
            if math.hypot(x - x0, y - y0) >= 15:
                break
        return math.atan2(y - y0, x - x0)

    partner = {}
    for members in ends.values():
        options = []
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                (i, ei), (j, ej) = members[a], members[b]
                if i == j or edges[i][0] != edges[j][0]:
                    continue
                turn = abs(math.degrees(heading(i, ei) - heading(j, ej))) % 360
                turn = abs(180 - min(turn, 360 - turn))  # 0 means straight on
                same_name_only_pair = edges[i][0] and sum(
                    edges[k][0] == edges[i][0] for k, _ in members) == 2
                if turn <= MAX_TURN or same_name_only_pair:
                    options.append((turn, members[a], members[b]))
        for _, a, b in sorted(options):
            if a not in partner and b not in partner:
                partner[a], partner[b] = b, a

    streets, seen = [], set()

    def walk(i, enter):
        line = []
        while i not in seen:
            seen.add(i)
            points = edges[i][1] if enter == 0 else edges[i][1][::-1]
            line.extend(p[1:] for p in (points if not line else points[1:]))
            following = partner.get((i, 1 - enter))
            if following is None:
                return line, False
            i, enter = following
        return line, True

    for loops in (False, True):  # open streets first, then closed loops
        for i in range(len(edges)):
            if i in seen:
                continue
            for end in (0, 1):
                if loops or (i, end) not in partner:
                    line, closed = walk(i, end)
                    streets.append({"name": edges[i][0], "line": line, "loop": closed})
                    break
    return streets


def orient(street):
    """Architecture step 2: start at the north end, or at the east end otherwise."""
    (x0, y0), (x1, y1) = street["line"][0], street["line"][-1]
    north_south = abs(y1 - y0) >= abs(x1 - x0)
    if (y0 < y1) if north_south else (x0 < x1):
        street["line"].reverse()
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    street["near_diagonal"] = min(dx, dy) > 0.9 * max(dx, dy, 1e-9)


def group_buildings(buildings, blocks):
    """One candidate compound: buildings in one road block, closer than GAP_M."""
    block_tree = STRtree(blocks) if blocks else None
    block_of = []
    for shape in buildings:
        hits = block_tree.query(shape.representative_point(), "within") if blocks else []
        block_of.append(int(hits[0]) if len(hits) else -1)
    parent = list(range(len(buildings)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    left, right = STRtree(buildings).query(buildings, "dwithin", GAP_M)
    for i, j in zip(left.tolist(), right.tolist()):
        if i < j and block_of[i] == block_of[j]:
            parent[root(j)] = root(i)
    groups = defaultdict(list)
    for i in range(len(buildings)):
        groups[root(i)].append(buildings[i])
    return list(groups.values())


def check_street(assigned):
    problems = []
    if len({a.number for a in assigned}) != len(assigned):
        problems.append("duplicate number")
    for side, parity in ((LEFT, 1), ("right", 0)):
        own = sorted((a for a in assigned if a.side == side), key=lambda a: a.chainage_m)
        numbers = [a.number for a in own]
        if any(n % 2 != parity for n in numbers):
            problems.append("wrong parity")
        if any(b <= a for a, b in zip(numbers, numbers[1:])):
            problems.append("numbers do not rise")
    return problems


def run_district(name, roads, buildings, house_numbers, out):
    report = {"district": name, "buildings": len(buildings), "building_house_numbers": house_numbers}
    report["road_pieces_by_class"] = dict(Counter(r[1] for r in roads).most_common(8))
    every_line = [LineString([p[1:] for p in r[3]]) for r in roads]
    usable = [r for r in roads if r[1] in STREET_CLASSES]
    street_lines = [LineString([p[1:] for p in r[3]]) for r in usable]

    for label, lines in (("any_road", every_line), ("street_class_road", street_lines)):
        tree = STRtree(lines)
        near = tree.query_nearest(buildings, return_distance=True, all_matches=False)[1]
        report[f"buildings_within_30m_of_{label}"] = round(100 * float((near <= 30).mean()), 1)
        report[f"buildings_within_100m_of_{label}"] = round(100 * float((near <= 100).mean()), 1)

    streets = chain(split_at_junctions(usable))
    for street in streets:
        orient(street)
        street["shape"] = LineString(street["line"])
    report["streets"] = len(streets)
    report["unnamed_streets"] = sum(not s["name"] for s in streets)
    report["closed_loops"] = sum(s["loop"] for s in streets)
    report["streets_near_45_degrees"] = sum(s["near_diagonal"] for s in streets)

    blocks = list(polygonize(unary_union(every_line)))
    groups = group_buildings(buildings, blocks)
    sizes = [len(g) for g in groups]
    areas = [MultiPoint([c for s in g for c in s.exterior.coords]).convex_hull.area
             if all(s.geom_type == "Polygon" for s in g) else unary_union(g).convex_hull.area
             for g in groups]
    report.update({
        "road_blocks": len(blocks), "candidate_compounds": len(groups),
        "buildings_per_candidate_median": statistics.median(sizes),
        "buildings_per_candidate_largest": max(sizes),
        "candidates_over_area_limit": sum(a > MAX_COMPOUND_M2 for a in areas),
        "buildings_in_candidates_over_area_limit": sum(
            n for n, a in zip(sizes, areas) if a > MAX_COMPOUND_M2),
    })

    tree = STRtree([s["shape"] for s in streets])
    per_street, reasons, where = defaultdict(list), Counter(), {}
    for k, (group, area) in enumerate(zip(groups, areas)):
        if area > MAX_COMPOUND_M2:
            reasons["low confidence, too large"] += 1
            continue
        shape = unary_union(group)
        found, distance = tree.query_nearest(shape, return_distance=True, all_matches=False)
        if distance[0] > MAX_ATTACH_M:
            reasons["no street within limit"] += 1
            continue
        index, centre = int(found[0]), shape.centroid
        try:
            per_street[index].append(locate(f"c{k}", (centre.x, centre.y), streets[index]["line"]))
        except NumberingError:
            reasons["centre lies on the street line"] += 1
            continue
        where[f"c{k}"] = shape
    report["not_numbered"] = dict(reasons)

    started = time.perf_counter()
    numbered = {i: assign_numbers(props) for i, props in per_street.items()}
    report["numbering_ms"] = round((time.perf_counter() - started) * 1000, 1)
    report["numbered_properties"] = sum(len(a) for a in numbered.values())
    report["numbered_streets"] = len(numbered)
    problems = Counter(p for a in numbered.values() for p in check_street(a))
    report["rule_violations"] = dict(problems)
    highest = {i: max(a.number for a in assigned) for i, assigned in numbered.items()}
    report["highest_number"] = max(highest.values())
    counts = [len(a) for a in numbered.values()]
    report["properties_per_street_median"] = statistics.median(counts)
    report["properties_per_street_largest"] = max(counts)
    skipped = [1 - len(a) / highest[i] for i, a in numbered.items() if len(a) >= 10]
    report["unused_numbers_percent_median"] = round(100 * statistics.median(skipped), 1) if skipped else None

    # A repeat with the input shuffled must give the same numbers.
    rng = random.Random(1)
    same = all({a.property_id: a.label for a in assign_numbers(rng.sample(p, len(p)))}
               == {a.property_id: a.label for a in numbered[i]} for i, p in per_street.items())
    report["same_when_shuffled"] = same

    # Hold back one property in ten, number the rest, then add them as later buildings.
    infill = Counter()
    for props in per_street.values():
        later = [p for p in props if rng.random() < 0.1]
        first = [p for p in props if p not in later]
        if not first:
            infill["street had no numbers yet"] += len(later)
            continue
        current = assign_numbers(first)
        before = {a.property_id: a.label for a in current}
        for prop in later:
            own = [a.chainage_m for a in current if a.side == prop.side]
            try:
                result = assign_infill(current, prop)
            except NumberingError as error:
                infill["side had no numbers yet" if not own else
                       "before the first number: administrator" if "no lower" in str(error)
                       else "letters used up"] += 1
                continue
            infill["past the last number, got a letter" if prop.chainage_m >= max(own)
                   else "between two numbers, got a letter"] += 1
            current.append(result)
        if any(before[a.property_id] != a.label for a in current if a.property_id in before):
            infill["an existing number changed"] += 1
    report["later_buildings"] = dict(infill)

    features = [{"type": "Feature", "geometry": mapping_wgs(where[a.property_id]),
                 "properties": {"number": a.label, "street": i, "test_data": True}}
                for i, assigned in numbered.items() for a in assigned]
    features += [{"type": "Feature", "geometry": mapping_wgs(s["shape"]),
                  "properties": {"street": i, "name": s["name"]}} for i, s in enumerate(streets)]
    slug = name.lower().replace(" ", "_")
    (out / f"{slug}.geojson").write_text(json.dumps(
        {"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return report


def mapping_wgs(shape):
    from shapely import transform
    from shapely.geometry import mapping
    import numpy as np

    return mapping(transform(shape, lambda c: np.column_stack(TO_WGS.transform(c[:, 0], c[:, 1]))))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pbf", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if "data" not in args.out.resolve().parts:
        parser.error("the output folder must be inside data/")
    args.out.mkdir(parents=True, exist_ok=True)
    roads, buildings, house_numbers = read(args.pbf)
    reports = [run_district(d, roads[d], buildings[d], house_numbers[d], args.out) for d in DISTRICTS]
    (args.out / "report.json").write_text(json.dumps(reports, indent=1), encoding="utf-8")
    print(json.dumps(reports, indent=1))


if __name__ == "__main__":
    main()
