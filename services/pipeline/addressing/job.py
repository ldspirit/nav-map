"""The addressing run of one district: building outlines in, reserved house numbers out.

Steps, all in one transaction of the proprietary database:

1. load the building outlines that are not stored yet, each with its provenance;
2. put outlines without a property into candidate compounds (compounds.py);
3. form streets from the roads of the current OpenStreetMap extract, and find again the
   streets that are already stored (streets.py, ADR 0013);
4. attach each candidate above the confidence threshold to its nearest street;
5. leave out streets that already have house numbers, the government's or any in OpenStreetMap;
6. give a new street its direction, type and name, and number its properties; give a later
   property of a stored street a number by the rules for later properties (numbering.py);
7. open an administrator task for every case the rules leave open.

A second run changes nothing that is stored: no number, no name, no direction.
"""

from __future__ import annotations

import json
import math
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import psycopg
import shapely
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import LineString, Point as ShapelyPoint

from . import footprints as building_files
from .area import AddressingError, Area, District, NAME_REACH_M, ROAD_REACH_M, widened
from .compounds import Rules, group
from .naming import NamingError, key as name_key, language, next_name, UNIQUE_WITHIN_M
from .numbering import Assignment, Located, NumberingError, assign_later, assign_numbers, locate
from .osmdata import OsmData, read_osm
from .streets import StreetLine, chain_ways, join_named, orient, start_at, street_type

NAMED_WITHIN_M = 150.0  # an existing house number belongs to a street of its name this near
UNNAMED_WITHIN_M = 30.0  # without a street name, it belongs to the road it stands at
DUPLICATE_SHARE = 0.5  # an outline that covers this much of a stored one is the same building
BOX = "st_makeenvelope(%s, %s, %s, %s, 4326)"


@dataclass
class Summary:
    """What a run did, in counts only: nothing here is an address."""

    district: str
    footprints_new: int = 0
    footprints_duplicate: int = 0
    footprints: int = 0
    properties_new: int = 0
    footprints_joined: int = 0
    properties: int = 0
    held_for_review: int = 0  # below the confidence threshold: they stay Mapped
    no_street_near: int = 0
    on_street_with_numbers: int = 0
    streets_new: int = 0
    streets_generated: int = 0
    streets_found_again: int = 0
    numbers_new: int = 0
    numbers: int = 0
    tasks: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def setting(db: psycopg.Connection, key: str, country: str) -> float:
    row = db.execute("select value from ops.setting where key = %s and country = %s", (key, country)).fetchone()
    if row is None:
        raise AddressingError(f"the setting {key} has no value for {country}")
    return float(row[0])


def assert_platform_database(db: psycopg.Connection, environment: str) -> None:
    found = db.execute("select to_regclass('ops.environment') is not null").fetchone()[0]
    marker = db.execute("select name, kind from ops.environment").fetchone() if found else None
    if marker != (environment, "platform"):
        raise AddressingError(f"wrong database: expected ({environment}, platform), found {marker}")


class Run:
    """One district, one transaction."""

    def __init__(self, db: psycopg.Connection, area: Area, district: District, rules: Rules) -> None:
        self.db, self.area, self.district, self.rules = db, area, district, rules
        self.summary = Summary(district.key)
        forward = Transformer.from_crs(4326, area.projection, always_xy=True)
        back = Transformer.from_crs(area.projection, 4326, always_xy=True)
        self.to_metres, self.to_lonlat = forward.transform, back.transform
        self._provenance: int | None = None

    # ---- small helpers

    def provenance(self) -> int:
        """One record for everything this run creates itself."""
        if self._provenance is None:
            self._provenance = self.db.execute(
                "insert into place.provenance (source, licence, obtained_on, source_ref)"
                " values ('platform_processing', 'Proprietary', current_date, %s) returning id",
                (f"addressing:{self.district.key}",)).fetchone()[0]
        return self._provenance

    def task(self, kind: str, subject: str, at: tuple[float, float], details: dict,
             street: uuid.UUID | None = None, prop: uuid.UUID | None = None) -> None:
        """Opens a task, once for each subject. Only a road can change again after its task was
        closed: then the task is opened again, and keeps what was decided before."""
        lon, lat = self.to_lonlat(*at)
        opened = self.db.execute(
            "insert into place.review_task (kind, country, subject, street_id, property_id, location, details)"
            " values (%s, %s, %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326), %s)"
            " on conflict on constraint review_task_once do update set status = 'open', decision = null, decided_at = null,"
            " details = review_task.details || excluded.details"
            "   || jsonb_strip_nulls(jsonb_build_object('earlier_decision', review_task.decision))"
            " where excluded.kind = 'street_road_changed' and not review_task.details @> excluded.details"
            " returning id",
            (kind, self.area.country, subject, street, prop, lon, lat, json.dumps(details))).fetchone()
        if opened:
            self.summary.tasks[kind] = self.summary.tasks.get(kind, 0) + 1

    def projected(self, wkb: bytes):
        shape = shapely.from_wkb(bytes(wkb))
        return shapely.transform(shape, lambda c: np.column_stack(self.to_metres(c[:, 0], c[:, 1])))

    # ---- step 1

    def load_footprints(self, extracted: Path) -> None:
        source = self.area.footprints
        checksum, obtained = building_files.origin(extracted)
        if checksum != source.sha256:
            raise AddressingError("the building file does not come from the download named in the area file")
        new = building_files.read(extracted, self.district.bounds, source.least_confidence)
        known = {ref for (ref,) in self.db.execute(
            "select source_ref from place.provenance where source = %s and source_ref = any(%s)",
            (building_files.SOURCE, [f.ref for f in new]))}
        new = [f for f in new if f.ref not in known]
        if not new:
            return
        # An outline from another source that is the same building is not stored twice.
        stored = [self.projected(wkb) for (wkb,) in self.db.execute(
            f"select st_asbinary(outline) from place.footprint where outline && {BOX}", self.district.bounds)]
        if stored:
            shapes = shapely.make_valid(shapely.transform(
                shapely.from_wkt([f.wkt for f in new]), lambda c: np.column_stack(self.to_metres(c[:, 0], c[:, 1]))))
            tree = STRtree(stored)
            mine, theirs = tree.query(shapes, "intersects")
            same = {int(i) for i, j in zip(mine, theirs)
                    if shapes[i].intersection(stored[j]).area >= DUPLICATE_SHARE * min(shapes[i].area, stored[j].area)}
            self.summary.footprints_duplicate = len(same)
            new = [f for i, f in enumerate(new) if i not in same]
        added = self.db.execute(
            """with record as (
                 insert into place.provenance (source, licence, obtained_on, source_ref)
                   select %s, %s, %s, ref from unnest(%s::text[]) as ref
                   returning id, source_ref)
               insert into place.footprint (outline, confidence, provenance_id)
                 select st_multi(st_collectionextract(st_makevalid(st_geomfromtext(f.wkt, 4326)), 3)),
                        f.confidence, record.id
                   from record join unnest(%s::text[], %s::text[], %s::numeric[]) as f(ref, wkt, confidence)
                     on f.ref = record.source_ref""",
            (building_files.SOURCE, source.licence, obtained, [f.ref for f in new],
             [f.ref for f in new], [f.wkt for f in new], [round(f.confidence, 3) for f in new]))
        self.summary.footprints_new = added.rowcount

    # ---- step 2

    def group_footprints(self, osm: OsmData) -> None:
        rows = self.db.execute(
            "select f.id, f.property_id, st_asbinary(f.outline) from place.footprint as f"
            " join place.provenance as v on v.id = f.provenance_id"
            f" where st_intersects(f.outline, {BOX}) order by v.source_ref, f.id", self.district.bounds).fetchall()
        self.footprint_ids = [row[0] for row in rows]
        self.shapes = [self.projected(row[2]) for row in rows]
        owner = [row[1] for row in rows]
        self.summary.footprints = len(rows)
        roads = [LineString(way.line) for way in osm.ways]
        candidates = group(self.shapes, roads, osm.walls, self.rules, owner)
        properties, moves = [], []
        for candidate in candidates:
            if candidate.joins is not None:
                target = candidate.joins
                self.summary.footprints_joined += len(candidate.members)
            else:
                target = uuid.uuid4()
                centre = shapely.union_all([self.shapes[i] for i in candidate.members]).centroid
                lon, lat = self.to_lonlat(centre.x, centre.y)
                properties.append((target, self.area.country, lon, lat, candidate.confidence, self.provenance()))
            for i in candidate.members:
                owner[i] = target
                moves.append((target, self.footprint_ids[i]))
        if properties:
            self.db.cursor().executemany(
                "insert into place.property (id, country, location, confidence, provenance_id)"
                " values (%s, %s, st_setsrid(st_makepoint(%s, %s), 4326), %s, %s)", properties)
        if moves:
            self.db.execute(
                "update place.footprint as f set property_id = m.property from"
                " unnest(%s::uuid[], %s::uuid[]) as m(property, footprint) where f.id = m.footprint",
                ([m[0] for m in moves], [m[1] for m in moves]))
        self.summary.properties_new = len(properties)
        self.owner = owner

    # ---- step 3

    def form_streets(self, osm: OsmData) -> None:
        lines = join_named(chain_ways(osm.ways))
        of_way = {way: index for index, line in enumerate(lines) for way in line.all_ways}
        # The stored streets that have one of these roads, and those that stand here without one.
        stored = self.db.execute(
            "select id, name_source, direction, st_x(numbering_start), st_y(numbering_start), osm_way_ids"
            f" from place.street where country = %s and (osm_way_ids && %s::bigint[] or label_point && {BOX})"
            " order by id",
            (self.area.country, list(of_way), *widened(self.district.bounds, ROAD_REACH_M / 2))).fetchall()
        claims = []
        for street_id, source, direction, lon, lat, ways in stored:
            shared = Counter(of_way[way] for way in ways if way in of_way)
            if not shared:
                x, y = self.to_metres(lon, lat)
                self.task("street_without_road", f"street:{street_id}", (x, y), {"ways_lost": list(ways)}, street_id)
                continue
            index, count = min(shared.items(), key=lambda item: (-item[1], lines[item[0]].all_ways))
            claims.append((-count, str(street_id), street_id, index, source, direction, (lon, lat), ways))
        self.stored: dict[int, tuple[uuid.UUID, float]] = {}  # line -> street, and where its start lies on it
        for _, _, street_id, index, source, direction, (lon, lat), ways in sorted(claims):
            line = lines[index]
            start = self.to_metres(lon, lat)
            if index in self.stored:  # a street with more of this road took it
                self.task("street_road_changed", f"street:{street_id}", start, {"road_taken_by_another_street": True},
                          street_id)
                continue
            self.stored[index] = (street_id, start_at(line, start, direction))
            self.summary.streets_found_again += 1
            now, changed = line.all_ways, {}
            if now != list(ways):
                self.db.execute("update place.street set osm_way_ids = %s where id = %s", (now, street_id))
                if lost := sorted(set(ways) - set(now)):
                    changed = {"ways_lost": lost, "ways_new": sorted(set(now) - set(ways))}
            if source == "openstreetmap" and not line.name:
                changed["name_lost"] = True
            if changed:
                self.task("street_road_changed", f"street:{street_id}", start, changed, street_id)
            if source == "generated" and line.name:
                self.task("street_named_in_openstreetmap", f"street:{street_id}", start, {}, street_id)
        for index, line in enumerate(lines):
            if index not in self.stored:
                orient(line)  # a street that is not stored yet gets its start and direction here
        self.lines = lines

    # ---- steps 4 and 5

    def attach(self, osm: OsmData, threshold: float, reach_m: float) -> dict[int, list[tuple[uuid.UUID, Located]]]:
        numbered = {row[0] for row in self.db.execute(
            "select property_id from place.address_number where superseded_at is null and property_id = any(%s)",
            (list({p for p in self.owner if p is not None}),))}
        facts = {row[0]: row[1:] for row in self.db.execute(
            "select id, confidence, merged_into, st_x(entrance), st_y(entrance) from place.property where id = any(%s)",
            (list({p for p in self.owner if p is not None}),))}
        members: dict[uuid.UUID, list[int]] = defaultdict(list)
        for i, prop in enumerate(self.owner):
            if prop is not None:
                members[prop].append(i)
        self.summary.properties = len(members)
        self.summary.numbers = len(numbered)

        parts, part_line = [], []
        for index, line in enumerate(self.lines):
            for part in line.parts:
                parts.append(LineString(part))
                part_line.append(index)
        tree = STRtree(parts) if parts else None
        with_numbers = self.streets_with_numbers(osm, parts, part_line, tree)

        attached: dict[int, list[tuple[uuid.UUID, Located]]] = defaultdict(list)
        # Always the same order: by the first building of each property, as the dataset names it.
        for position, prop in enumerate(sorted(members, key=lambda p: members[p][0])):
            confidence, merged_into, entrance_lon, entrance_lat = facts[prop]
            if prop in numbered or merged_into is not None:
                continue
            if confidence is None or float(confidence) < threshold:
                self.summary.held_for_review += 1
                continue
            shape = shapely.union_all([self.shapes[i] for i in members[prop]])
            # The street its entrance faces when the entrance is known, otherwise the nearest one.
            point = (ShapelyPoint(self.to_metres(entrance_lon, entrance_lat)) if entrance_lon is not None
                     else shape.centroid)
            probe = point if entrance_lon is not None else shape
            found = tree.query_nearest(probe, max_distance=reach_m, all_matches=True) if tree is not None else []
            if not len(found):
                self.summary.no_street_near += 1
                continue
            index = min(part_line[int(i)] for i in found)
            if index in with_numbers:
                self.summary.on_street_with_numbers += 1
                continue
            try:
                # The position in the order says which of two properties at one place comes first.
                where = locate(f"{position:09d}", (point.x, point.y), self.lines[index].backbone)
            except NumberingError as error:
                self.task(error.task, f"property:{prop}", (point.x, point.y), {}, prop=prop)
                continue
            attached[index].append((prop, where))
        return attached

    def streets_with_numbers(self, osm: OsmData, parts, part_line, tree) -> set[int]:
        """Streets that already have house numbers. They are not numbered here. A stored number
        says whether it is the government's. For one in OpenStreetMap, an administrator finds out."""
        government = dict(self.db.execute(
            "select street_id, count(*) from place.address_number where source = 'government'"
            " and superseded_at is null and street_id = any(%s) group by 1",
            ([street_id for street_id, _ in self.stored.values()],)).fetchall())
        counts: Counter = Counter({index: 0 for index, (street_id, _) in self.stored.items() if street_id in government})
        for _, street, at in osm.addresses if tree is not None else ():
            point = ShapelyPoint(at)
            near = [(parts[int(i)].distance(point), part_line[int(i)])
                    for i in tree.query(point, "dwithin", NAMED_WITHIN_M)]
            same = [item for item in near if street and name_key(self.lines[item[1]].name) == name_key(street)]
            beside = [item for item in near if item[0] <= UNNAMED_WITHIN_M]
            if same or beside:
                counts[min(same or beside)[1]] += 1
        for index, count in sorted(counts.items()):
            line = self.lines[index]
            middle = LineString(line.backbone).interpolate(0.5, normalized=True)
            street_id = self.stored[index][0] if index in self.stored else None
            subject = f"street:{street_id}" if street_id else f"way:{min(line.all_ways)}"
            self.task("street_has_existing_numbers", subject, (middle.x, middle.y),
                      {"numbers_in_openstreetmap": count, "government_numbers": government.get(street_id, 0),
                       "ways": len(line.all_ways)}, street_id)
        return set(counts)

    # ---- step 6

    def number(self, osm: OsmData, attached: dict[int, list[tuple[uuid.UUID, Located]]]) -> None:
        lang = language(self.area.language)
        in_osm, osm_roads = [name_key(name) for name, _ in osm.names], STRtree([line for _, line in osm.names])
        taken = self.generated_names()
        rows = []  # street, property, number, suffix, side, distance

        def keep(street_id: uuid.UUID, assignments: list[Assignment], who: dict[str, uuid.UUID]) -> None:
            rows.extend((street_id, who[a.property_id], a.number, a.suffix, a.side, round(a.chainage_m, 2))
                        for a in assignments)

        def reading_order(index: int) -> tuple[float, float]:
            middle = LineString(self.lines[index].backbone).interpolate(0.5, normalized=True)
            return -round(middle.y / 100), middle.x  # rows of 100 m from the north, each from the west

        for index in sorted(attached, key=reading_order):
            line, located = self.lines[index], attached[index]
            who = {where.property_id: prop for prop, where in located}
            if index in self.stored:
                street_id, offset = self.stored[index]
                existing = [Assignment(f"stored:{n}", number, suffix, side, distance) for n, (number, suffix, side, distance)
                            in enumerate(self.db.execute(
                                "select number, suffix, side, distance_m from place.address_number"
                                " where street_id = %s order by id", (street_id,)))]
                moved = [Located(w.property_id, w.chainage_m - offset, w.side, w.offset_m) for _, w in located]
                added, left = assign_later(existing, moved)
                keep(street_id, added, who)
                for where, error in left:
                    point = LineString(line.backbone).interpolate(max(0.0, where.chainage_m + offset))
                    self.task(error.task, f"property:{who[where.property_id]}", (point.x, point.y), {},
                              street_id, who[where.property_id])
                continue
            kind = street_type(line, osm.node_use)
            middle = LineString(line.backbone).interpolate(0.5, normalized=True)
            name = None
            if not line.name:
                near = {k for k, x, y in taken if math.hypot(x - middle.x, y - middle.y) <= UNIQUE_WITHIN_M}
                near |= {in_osm[int(i)] for i in osm_roads.query(middle, "dwithin", UNIQUE_WITHIN_M)}
                try:
                    name = next_name(lang, self.district.theme, kind, near)
                except NamingError:
                    self.task("no_name_left", f"way:{min(line.all_ways)}", (middle.x, middle.y),
                              {"theme": self.district.theme})
                    continue
                taken.append((name_key(name), middle.x, middle.y))
                self.summary.streets_generated += 1
            street_id = uuid.uuid4()
            start_lon, start_lat = self.to_lonlat(*line.backbone[0])
            label_lon, label_lat = self.to_lonlat(middle.x, middle.y)
            self.db.execute(
                "insert into place.street (id, country, name_source, name, street_type, numbering_start, direction,"
                " label_point, osm_way_ids, provenance_id) values (%s, %s, %s, %s, %s,"
                " st_setsrid(st_makepoint(%s, %s), 4326), %s, st_setsrid(st_makepoint(%s, %s), 4326), %s, %s)",
                (street_id, self.area.country, "generated" if name else "openstreetmap", name,
                 kind if name else None, start_lon, start_lat, line.direction, label_lon, label_lat,
                 line.all_ways, self.provenance()))
            self.summary.streets_new += 1
            keep(street_id, assign_numbers([where for _, where in located]), who)
        if rows:
            self.db.cursor().executemany(
                "insert into place.address_number (street_id, property_id, source, number, suffix, side, distance_m)"
                " values (%s, %s, 'platform', %s, %s, %s, %s)", rows)
        self.summary.numbers_new = len(rows)
        self.summary.numbers += len(rows)

    def generated_names(self) -> list[tuple[str, float, float]]:
        """The keys of the names generated before round the district, and where those streets are."""
        return [(name_key(name), *self.to_metres(lon, lat)) for name, lon, lat in self.db.execute(
            "select name, st_x(label_point), st_y(label_point) from place.street where name_source = 'generated'"
            f" and label_point && {BOX}", widened(self.district.bounds, NAME_REACH_M))]

    # ---- the whole run

    def run(self, osm: OsmData, extracted: Path) -> Summary:
        country = self.area.country
        self.db.execute("select pg_advisory_xact_lock(hashtext('addressing:' || %s))", (country,))
        threshold = setting(self.db, "compound_confidence", country)
        reach = setting(self.db, "street_attach_distance", country)
        self.load_footprints(extracted)
        self.group_footprints(osm)
        self.form_streets(osm)
        self.number(osm, self.attach(osm, threshold, reach))
        s = self.summary
        self.db.execute(
            "select ops.write_audit('system', null, 'addressing.run', 'addressing_run', null, %s, null, %s::jsonb)",
            ("scheduled addressing run", json.dumps({
                "district": self.district.key, "footprints": s.footprints_new, "properties": s.properties_new,
                "streets": s.streets_new, "numbers": s.numbers_new, "tasks": sum(s.tasks.values())})))
        return s


def run_district(platform_url: str, osm_url: str, environment: str, area: Area, district: District,
                 extracted: Path, rules: Rules = Rules()) -> Summary:
    """Runs one district. Either everything of the run is stored, or nothing."""
    forward = Transformer.from_crs(4326, area.projection, always_xy=True)
    osm = read_osm(osm_url, environment, area.osm_area, district.bounds, ROAD_REACH_M, forward.transform)
    with psycopg.connect(platform_url) as db:
        assert_platform_database(db, environment)
        return Run(db, area, district, rules).run(osm, extracted)
