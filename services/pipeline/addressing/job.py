"""The addressing run of one district: building outlines in, reserved house numbers out.

Steps, all in one transaction of the proprietary database:

1. load the building outlines that are not stored yet, each with its provenance;
2. put outlines without a property into candidate compounds (compounds.py);
3. form streets from the roads of the current OpenStreetMap extract, and find again the
   streets that are already stored (streets.py, ADR 0013) by the houses that have their numbers
   (matching.py);
4. attach each candidate above the confidence threshold to its nearest street;
5. leave out streets that already have house numbers, the government's or any in OpenStreetMap;
6. give a new street its direction, type and name, and number its properties; give a later
   property of a stored street a number by the rules for later properties (numbering.py);
7. open an administrator task for every case the rules leave open.

A second run changes nothing that is stored: no number, no name, no direction.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import psycopg
import shapely
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, Point as ShapelyPoint

from . import footprints as building_files
from .area import AddressingError, Area, District, ROAD_REACH_M, widened
from .compounds import Rules, group, spread
from .matching import House, NO_ROAD, Stored, match
from .naming import NamingError, TYPES, key as name_key, language, next_name, sequence, UNIQUE_WITHIN_M
from .numbering import Assignment, Located, NumberingError, assign_later, assign_numbers, locate
from .osmdata import OsmData, read_osm
from .streets import StreetLine, chain_ways, join_named, same_name, street_type

NAMED_WITHIN_M = 150.0  # an existing house number belongs to a street of its name this near
UNNAMED_WITHIN_M = 30.0  # without a street name, it belongs to the road it stands at
AT_BUILDING_M = 10.0  # and it is the number of a building this near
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
    on_changed_road: int = 0  # the houses with numbers do not allow a new one here: they wait
    on_repeated_name: int = 0  # on another street nearby that has the same name in OpenStreetMap
    with_existing_number: int = 0  # OpenStreetMap has a house number at the building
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


def hash_of(name: str) -> str | None:
    """A checksum of a street name of OpenStreetMap. The name itself is not copied (ADR 0008);
    this shows that it has changed, or that two streets have the same one."""
    return hashlib.sha256(same_name(name).encode()).hexdigest() if name.strip() else None


class Run:
    """One district, one transaction."""

    def __init__(self, db: psycopg.Connection, area: Area, district: District, rules: Rules) -> None:
        self.db, self.area, self.district, self.rules = db, area, district, rules
        self.summary = Summary(district.key)
        forward = Transformer.from_crs(4326, area.projection, always_xy=True)
        back = Transformer.from_crs(area.projection, 4326, always_xy=True)
        self.to_metres, self.to_lonlat = forward.transform, back.transform
        self._provenance: int | None = None
        self.measured_at: dict[uuid.UUID, tuple[float, float]] = {}  # of the properties to be numbered
        self.raised: set[tuple[str, str]] = set()  # the tasks that this run has found

    # ---- small helpers

    def provenance(self) -> int:
        """One record for everything this run creates itself."""
        if self._provenance is None:
            self._provenance = self.db.execute(
                "insert into place.provenance (source, licence, obtained_on, source_ref)"
                " values ('platform_processing', 'Proprietary', current_date, %s) returning id",
                (f"addressing:{self.district.key}",)).fetchone()[0]
        return self._provenance

    def task(self, kind: str, subject: str, at: tuple[float, float], details: dict, street: uuid.UUID | None = None,
             prop: uuid.UUID | None = None, event: bool = False, counts: dict | None = None) -> None:
        """Opens a task, one for each kind and subject. A decision closes it, and it stays closed
        while the situation is the same. It opens again, with the earlier decision in it, when
        the situation is another one (the details differ), or had ended and is back, or when the
        same event happens once more. Counts are only kept up to date."""
        self.raised.add((kind, subject))
        row = self.db.execute("select id, status = 'done', current, details, decision from place.review_task"
                              " where kind = %s and subject = %s for update", (kind, subject)).fetchone()
        if row is None:
            lon, lat = self.to_lonlat(*at)
            self.db.execute(
                "insert into place.review_task (kind, country, subject, street_id, property_id, location, details)"
                " values (%s, %s, %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326), %s)",
                (kind, self.area.country, subject, street, prop, lon, lat, json.dumps(details | (counts or {}))))
            opens = True
        else:
            task_id, done, current, known, decision = row
            situation = {key: value for key, value in known.items() if key != "earlier_decision" and key not in (counts or {})}
            opens = done and (event or not current or situation != details)
            earlier = decision if opens else known.get("earlier_decision")
            merged = details | (counts or {}) | ({"earlier_decision": earlier} if earlier else {})
            if opens:
                self.db.execute("update place.review_task set status = 'open', decision = null, decided_at = null,"
                                " current = true, details = %s where id = %s", (json.dumps(merged), task_id))
            elif not current or merged != known:
                self.db.execute("update place.review_task set current = true, details = %s where id = %s",
                                (json.dumps(merged), task_id))
        if opens:
            self.summary.tasks[kind] = self.summary.tasks.get(kind, 0) + 1

    def end_tasks(self) -> None:
        """Marks the tasks of this area whose situation this run did not find any more."""
        over = [task_id for task_id, kind, subject in self.db.execute(
            "select id, kind, subject from place.review_task where current and kind <> 'street_road_changed'"
            f" and (location && {BOX} or street_id = any(%s))",
            (*widened(self.district.bounds, ROAD_REACH_M), self.street_ids)) if (kind, subject) not in self.raised]
        if over:
            self.db.execute("update place.review_task set current = false where id = any(%s)", (over,))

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

    def form_streets(self, osm: OsmData, reach_m: float) -> None:
        self.lines = lines = join_named(chain_ways(osm.ways))
        # The stored streets that have one of these roads or stand here. Nowhere does the order
        # of row ids decide: they are random, and a run must be repeatable.
        stored = self.db.execute(
            "select id, name_source, osm_name_hash, st_x(numbering_start), st_y(numbering_start), osm_way_ids"
            f" from place.street as s where country = %s and (osm_way_ids && %s::bigint[] or label_point && {BOX}"
            f" or exists (select 1 from place.address_number where street_id = s.id and measured_at && {BOX}))"
            " order by osm_way_ids, st_x(numbering_start), st_y(numbering_start)",
            (self.area.country, [way for line in lines for way in line.all_ways],
             *widened(self.district.bounds, ROAD_REACH_M / 2), *widened(self.district.bounds, ROAD_REACH_M / 2))).fetchall()
        self.street_ids = [row[0] for row in stored]
        houses = self.houses(self.street_ids)
        start_of = {street_id: self.to_metres(lon, lat) for street_id, _, _, lon, lat, _ in stored}
        self.match = match(lines, [Stored(street_id, tuple(ways), start_of[street_id], tuple(houses[street_id]))
                                   for street_id, *_, ways in stored], reach_m)
        #: line -> the stored street that goes on there
        self.street_on = {index: street_id for index, (street_id, _) in self.match.fits.items()}
        self.summary.streets_found_again = len(self.street_on)
        line_of = {street_id: index for index, street_id in self.street_on.items()}
        of_way = {way: index for index, line in enumerate(lines) for way in line.all_ways}
        self.own_name = set()  # the lines whose street has a name of the platform or the government
        for street_id, source, name_hash, _, _, ways in stored:
            subject, start, trouble = f"street:{street_id}", start_of[street_id], self.match.troubles.get(street_id)
            if trouble == NO_ROAD:
                self.task("street_without_road", subject, start, {"ways_lost": list(ways)}, street_id)
            elif trouble:
                self.task("street_on_hold", subject, start, {"reason": trouble}, street_id)
            if street_id not in line_of:
                continue  # its ways stay as they are, so that it is found again when its road is back
            index = line_of[street_id]
            name = lines[index].name
            # A part that was cut off and that no street goes on along stays noted, so that it waits in
            # every run until somebody decides.
            now = lines[index].all_ways + [
                way for way in ways if of_way.get(way, index) != index and of_way[way] not in self.street_on]
            if set(now) != set(ways):
                self.db.execute("update place.street set osm_way_ids = %s where id = %s", (now, street_id))
                if gone := sorted(set(ways) - set(now)):
                    self.task("street_road_changed", subject, start,
                              {"ways_lost": gone, "ways_new": sorted(set(now) - set(ways))}, street_id, event=True)
            if source != "openstreetmap":
                self.own_name.add(index)
                if name:
                    self.task("street_named_in_openstreetmap", subject, start, {"name_hash": hash_of(name)}, street_id)
            elif name_hash != hash_of(name):
                self.task("street_renamed_in_openstreetmap", subject, start,
                          {"has_a_name": bool(name), "name_hash": hash_of(name)}, street_id)
                if not name:  # an address without a street name is not one
                    self.match.waiting[index].add(street_id)

    def houses(self, streets: list[uuid.UUID]) -> dict[uuid.UUID, list[House]]:
        """The houses that have or had a number on each street, where they were measured."""
        found: dict[uuid.UUID, list[House]] = defaultdict(list)
        for street, lon, lat, side, distance in self.db.execute(
                "select street_id, st_x(measured_at), st_y(measured_at), side, distance_m from place.address_number"
                " where street_id = any(%s) and measured_at is not null order by distance_m, number, suffix", (streets,)):
            found[street].append(House(self.to_metres(lon, lat), side, distance))
        return found

    # ---- steps 4 and 5

    def attach(self, osm: OsmData, threshold: float, reach_m: float) -> dict[int, list[tuple[uuid.UUID, Located]]]:
        numbered = {row[0] for row in self.db.execute(
            "select property_id from place.address_number where superseded_at is null and property_id = any(%s)",
            (list({p for p in self.owner if p is not None}),))}
        facts = {row[0]: row[1:] for row in self.db.execute(
            "select id, confidence, merged_into, st_x(location), st_y(location), st_x(entrance), st_y(entrance)"
            " from place.property where id = any(%s)",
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

        outlines = np.array(self.shapes, dtype=object)
        around = STRtree(outlines)
        with_number = self.buildings_with_numbers(osm, outlines, around)
        attached: dict[int, list[tuple[uuid.UUID, Located]]] = defaultdict(list)
        waiting: dict[int, list[uuid.UUID]] = defaultdict(list)
        # Always the same order: by the first building of each property, as the dataset names it.
        for position, prop in enumerate(sorted(members, key=lambda p: members[p][0])):
            confidence, merged_into, lon, lat, entrance_lon, entrance_lat = facts[prop]
            if prop in numbered or merged_into is not None:
                continue
            confidence = float(confidence or 0)
            if confidence < self.rules.walled:
                # Buildings that arrived later count as if they had been there from the start.
                confidence = min(confidence, self.rules.spaced(*spread(outlines, around, members[prop], self.rules))[1])
            if confidence < threshold:
                self.summary.held_for_review += 1
                continue
            # The street its entrance faces when the entrance is known, otherwise the one nearest to
            # its buildings, or to its location when a person has put that somewhere else.
            shape = shapely.union_all(outlines[members[prop]])
            measured_at = (lon, lat) if entrance_lon is None else (entrance_lon, entrance_lat)
            point = ShapelyPoint(self.to_metres(*measured_at))
            probe = shape if entrance_lon is None and shape.convex_hull.distance(point) <= 1 else point
            found = tree.query_nearest(probe, max_distance=reach_m, all_matches=True) if tree is not None else []
            if not len(found):
                self.summary.no_street_near += 1
                continue
            index = min(part_line[int(i)] for i in found)
            if index in with_numbers:
                self.summary.on_street_with_numbers += 1
                continue
            if prop in with_number:
                self.summary.with_existing_number += 1
                self.task("numbering_problem", f"property:{prop}", (point.x, point.y), {"number_in_openstreetmap": True},
                          prop=prop)
                continue
            if MultiLineString(self.lines[index].parts).distance(point) > 2 * reach_m:
                # Two properties far apart were merged: the street of one building, the place of another.
                self.task("numbering_problem", f"property:{prop}", (point.x, point.y), {"far_from_its_street": True},
                          self.street_on.get(index), prop)
                continue
            try:
                # The position in the order says which of two properties at one place comes first.
                where = locate(f"{position:09d}", (point.x, point.y), self.lines[index].backbone)
            except NumberingError as error:
                self.task(error.task, f"property:{prop}", (point.x, point.y), {}, prop=prop)
                continue
            distance = self.match.distance(index, (point.x, point.y), where.chainage_m, where.side)
            self.measured_at[prop] = measured_at
            if distance is None:
                waiting[index].append(prop)
            else:
                attached[index].append((prop, Located(where.property_id, distance, where.side, where.offset_m)))
        # No new street begins on a road while one of its houses waits. The next run would take it
        # for the street of that house, and nobody had decided anything.
        for index in [index for index in waiting if index not in self.street_on]:
            waiting[index] += [prop for prop, _ in attached.pop(index, [])]
        for index, houses in waiting.items():
            for prop in houses:
                self.summary.on_changed_road += 1
                self.task("numbering_problem", f"property:{prop}", self.to_metres(*self.measured_at[prop]),
                          {"road_changed": True}, self.street_on.get(index), prop)
        return attached

    def buildings_with_numbers(self, osm: OsmData, outlines: np.ndarray, around: STRtree) -> set[uuid.UUID]:
        """The properties at which OpenStreetMap has a house number, whatever its street."""
        points = np.array([ShapelyPoint(at) for *_, at in osm.addresses], dtype=object)
        if not len(points) or not len(outlines):
            return set()
        return {self.owner[int(i)] for i in around.query_nearest(points, max_distance=AT_BUILDING_M)[1]} - {None}

    def one_street_of_each_name(self, attached: dict[int, list[tuple[uuid.UUID, Located]]]) -> None:
        """Two streets with one name would give one address twice. Of several within the distance in
        which a name must be unique, one is numbered: the one that has numbers already, otherwise
        the one with most properties. The others wait.

        Two streets of OpenStreetMap differ when one is an avenue and the other a street. The names
        of the platform are never repeated in any kind of street, so a mapper's road that gets one
        of them later waits as well."""
        same: dict[str, list[int]] = defaultdict(list)  # the lines with a name of OpenStreetMap
        for index, line in enumerate(self.lines):
            if line.name and index not in self.own_name:
                same[same_name(line.name)].append(index)
                same["any kind", name_key(line.name)].append(index)
        own = {street_id: (name_key(name), where) for street_id, name, where in self.stored_near("name", "name is not null")}

        def rank(index: int) -> tuple:
            return -len(attached[index]), self.lines[index].all_ways

        waiting = []
        for index in list(attached):
            line = self.lines[index]
            if index in self.own_name:
                name, key = None, own.get(self.street_on[index], ("", None))[0]
            elif line.name:
                name, key = same_name(line.name), name_key(line.name)
            else:
                continue
            whole = MultiLineString(line.parts)
            others = [other for other in same["any kind", key] if name is None or other in same[name]]
            others = [other for other in others if other != index
                      and whole.distance(MultiLineString(self.lines[other].parts)) <= UNIQUE_WITHIN_M]
            elsewhere = [] if name is None else [where for known, where in self.names_missing if known == hash_of(line.name)]
            elsewhere += [] if name is None else [where for known, where in own.values() if known == key]
            if (any(other in self.street_on for other in others)
                    or any(where.distance(whole) <= UNIQUE_WITHIN_M for where in elsewhere)
                    or index not in self.street_on and any(other in attached and rank(other) < rank(index) for other in others)):
                waiting.append(index)
        for index in waiting:
            line, street_id = self.lines[index], self.street_on.get(index)
            middle = LineString(line.backbone).interpolate(0.5, normalized=True)
            self.task("street_name_twice", f"street:{street_id}" if street_id else f"way:{min(line.all_ways)}",
                      (middle.x, middle.y), {}, street_id)
            self.summary.on_repeated_name += len(attached.pop(index))

    def streets_with_numbers(self, osm: OsmData, parts, part_line, tree) -> set[int]:
        """Streets that already have house numbers. They are not numbered here. A stored number
        says whether it is the government's. For one in OpenStreetMap, an administrator finds out."""
        government = dict(self.db.execute(
            "select street_id, count(*) from place.address_number where source = 'government'"
            " and superseded_at is null and street_id = any(%s) group by 1",
            (list(self.street_on.values()),)).fetchall())
        counts: Counter = Counter({index: 0 for index, street_id in self.street_on.items() if street_id in government})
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
            street_id = self.street_on.get(index)
            subject = f"street:{street_id}" if street_id else f"way:{min(line.all_ways)}"
            self.task("street_has_existing_numbers", subject, (middle.x, middle.y), {}, street_id,
                      counts={"numbers_in_openstreetmap": count, "government_numbers": government.get(street_id, 0),
                              "ways": len(line.all_ways)})
        return set(counts)

    # ---- step 6

    def number(self, osm: OsmData, attached: dict[int, list[tuple[uuid.UUID, Located]]]) -> None:
        lang = language(self.area.language)
        in_osm, osm_roads = [name_key(name) for name, _ in osm.names], STRtree([line for _, line in osm.names])
        taken = [(name_key(name), where) for _, name, where in self.stored_near("name", "name is not null")]
        if self.names_missing:  # of these streets only a checksum of the name is known
            ours = {hash_of(lang.display(kind, name)): name_key(name)
                    for name in sequence(lang, self.district.theme) for kind in TYPES}
            taken += [(ours[checksum], where) for checksum, where in self.names_missing if checksum in ours]
        rows = []  # street, property, number, suffix, side, distance, longitude, latitude

        def keep(street_id: uuid.UUID, assignments: list[Assignment], who: dict[str, uuid.UUID]) -> None:
            rows.extend((street_id, who[a.property_id], a.number, a.suffix, a.side, round(a.chainage_m, 2),
                         *self.measured_at[who[a.property_id]]) for a in assignments)

        def reading_order(index: int) -> tuple[float, float]:
            middle = LineString(self.lines[index].backbone).interpolate(0.5, normalized=True)
            return -round(middle.y / 100), middle.x  # rows of 100 m from the north, each from the west

        for index in sorted(attached, key=reading_order):
            line, located = self.lines[index], attached[index]
            who = {where.property_id: prop for prop, where in located}
            if index in self.street_on:
                street_id = self.street_on[index]
                existing = [Assignment(f"stored:{n}", number, suffix, side, distance) for n, (number, suffix, side, distance)
                            in enumerate(self.db.execute(
                                "select number, suffix, side, distance_m from place.address_number"
                                " where street_id = %s order by number, suffix", (street_id,)))]
                added, left = assign_later(existing, [where for _, where in located])
                keep(street_id, added, who)
                for where, error in left:
                    prop = who[where.property_id]
                    self.task(error.task, f"property:{prop}", self.to_metres(*self.measured_at[prop]), {}, street_id, prop)
                continue
            kind = street_type(line, osm.node_use)
            middle = LineString(line.backbone).interpolate(0.5, normalized=True)
            whole, name = MultiLineString(line.parts), None
            if not line.name:
                # From any point of one street to any point of the other.
                near = {k for k, where in taken if where.distance(whole) <= UNIQUE_WITHIN_M}
                near |= {in_osm[int(i)] for i in osm_roads.query(whole, "dwithin", UNIQUE_WITHIN_M)}
                try:
                    name = next_name(lang, self.district.theme, kind, near)
                except NamingError:
                    self.task("no_name_left", f"way:{min(line.all_ways)}", (middle.x, middle.y),
                              {"theme": self.district.theme})
                    continue
                taken.append((name_key(name), whole))
                self.summary.streets_generated += 1
            street_id = uuid.uuid4()
            start_lon, start_lat = self.to_lonlat(*line.backbone[0])
            label_lon, label_lat = self.to_lonlat(middle.x, middle.y)
            self.db.execute(
                "insert into place.street (id, country, name_source, name, street_type, numbering_start, direction,"
                " label_point, osm_way_ids, osm_name_hash, provenance_id) values (%s, %s, %s, %s, %s,"
                " st_setsrid(st_makepoint(%s, %s), 4326), %s, st_setsrid(st_makepoint(%s, %s), 4326), %s, %s, %s)",
                (street_id, self.area.country, "generated" if name else "openstreetmap", name,
                 kind if name else None, start_lon, start_lat, line.direction, label_lon, label_lat,
                 line.all_ways, None if name else hash_of(line.name), self.provenance()))
            self.summary.streets_new += 1
            keep(street_id, assign_numbers([where for _, where in located]), who)
        if rows:
            self.db.cursor().executemany(
                "insert into place.address_number (street_id, property_id, source, number, suffix, side, distance_m,"
                " measured_at) values (%s, %s, 'platform', %s, %s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326))", rows)
        self.summary.numbers_new = len(rows)
        self.summary.numbers += len(rows)

    def stored_near(self, column: str, which: str) -> list[tuple]:
        """Stored streets in the area of names: id, one column, and where the street is."""
        line_of = {street_id: self.lines[index] for index, street_id in self.street_on.items()}
        found = []
        for street_id, value, *points in self.db.execute(
                f"select id, {column}, st_x(label_point), st_y(label_point), st_x(numbering_start), st_y(numbering_start)"
                f" from place.street where {which}"
                f" and label_point && st_expand({BOX}, 2 * st_distance(label_point, numbering_start))",
                self.names_within):
            if street_id in line_of:
                where = MultiLineString(line_of[street_id].parts)
            else:  # its road is not at hand: a circle round its middle, wider than to its start
                middle, start = (ShapelyPoint(self.to_metres(*points[i:i + 2])) for i in (0, 2))
                where = middle.buffer(1.5 * middle.distance(start) + 1)
            found.append((street_id, value, where))
        return found

    # ---- the whole run

    def run(self, osm: OsmData, extracted: Path) -> Summary:
        country = self.area.country
        self.db.execute("select pg_advisory_xact_lock(hashtext('addressing:' || %s))", (country,))
        threshold = setting(self.db, "compound_confidence", country)
        reach = setting(self.db, "street_attach_distance", country)
        self.load_footprints(extracted)
        self.group_footprints(osm)
        self.names_within = osm.names_within
        self.form_streets(osm, reach)
        attached = self.attach(osm, threshold, reach)
        # Streets with a name of OpenStreetMap whose road is not in this extract: checksum and place.
        self.names_missing = [(checksum, where) for street_id, checksum, where in self.stored_near(
            "osm_name_hash", "name_source = 'openstreetmap'") if street_id not in self.street_on.values()]
        self.one_street_of_each_name(attached)
        self.number(osm, attached)
        self.end_tasks()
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
