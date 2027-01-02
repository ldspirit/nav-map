"""Which road of today a stored street is, and where a new house may be numbered.

Roads change in OpenStreetMap: one grows past its start, loses a part, is cut in two, joined to
another one, moved, or missing for a while. A number given on the wrong road could never be
changed again (ADR 0013). So the houses that have numbers decide, all of them: each one has the
place it was measured from, its side and its distance. The ways of a street only say where to
look. The old line of the road is not kept (ADR 0008).

Three rules follow, and wherever they do not hold nobody is numbered and an administrator decides:

1. A street goes on along a road only when its numbered houses stand on it as they did.
2. No road with the houses of a street on it, or with a part of its ways, becomes another street.
3. A new house is numbered only when the numbered houses before it and behind it on the road
   belong to the same street and stand where they should.

Everything works on plain coordinates in metres, so it can be tested without a database.
"""

from __future__ import annotations

import math
import statistics
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Hashable, Sequence

from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, Point as ShapelyPoint
from shapely.ops import substring

from .numbering import NumberingError, locate
from .streets import Point, StreetLine, orient

AGREE_M = 10.0  # two distances that differ by less are the same place
AGREE_SHARE = 0.8  # of all the numbered houses of a street that must agree
MIN_SPAN_M = 30.0  # houses closer together than this do not say in which direction a street runs
ON_LINE_M = 1.0  # the stored start is on today's line when it is nearer than this
TOUCH_M = 0.01

NO_ROAD, DOES_NOT_FIT, SHARED_ROAD, CUT = "no_road", "houses_do_not_fit", "two_streets_on_one_road", "cut"


@dataclass(frozen=True)
class House:
    """A house that has, or had, a number on a street."""

    at: Point  # the place it was measured from
    side: str
    distance_m: float


@dataclass(frozen=True)
class Stored:
    """A street that has been numbered."""

    id: Hashable
    ways: tuple[int, ...]
    start: Point
    houses: tuple[House, ...]


@dataclass(frozen=True)
class _Seen:
    """A numbered house as it stands along today's line."""

    along: float
    settled: bool  # it is a house of this street and stands where its number says
    side: str = ""
    distance_m: float = 0.0


@dataclass
class Fit:
    """How a stored street lies on a line of today."""

    backbone: list[Point]  # in the direction in which the street was numbered
    shift_m: float  # where the stored start lies on it; below zero when that part is gone
    houses: list[_Seen]
    astray: list[House]  # the houses that do not stand where their number says
    past_end: list[House] = field(default_factory=list)  # the ones beyond an end that the line did not have
    strangers: list[_Seen] = field(default_factory=list)  # houses of other streets that now stand here

    def distance(self, along: float, side: str) -> float | None:
        """The distance from the stored start, for a place on the line. None when the numbered
        house before it or the one behind it, whatever its side, does not allow an answer."""
        if not all(house.settled for house in _beside(along, self.houses + self.strangers) if house):
            return None
        found = along - self.shift_m
        if along <= TOUCH_M and self.shift_m < -AGREE_M:
            return None  # the road lost its start, and the house stands where that was
        # Between its two neighbours on its side, it must also be between their distances.
        below, above = _beside(along, [house for house in self.houses if house.side == side])
        fitted = found if below is None else max(found, below.distance_m)
        fitted = fitted if above is None else min(fitted, above.distance_m - 0.01)
        return fitted if abs(fitted - found) <= AGREE_M else None


def _beside(along: float, houses: Sequence[_Seen]) -> tuple[_Seen | None, _Seen | None]:
    """The last house before a place on the line, and the first one behind it. Of several at one
    place, one that is not settled counts."""
    return (max((h for h in houses if h.along <= along), key=lambda h: (h.along, not h.settled, h.distance_m), default=None),
            min((h for h in houses if h.along > along), key=lambda h: (h.along, h.settled, h.distance_m), default=None))


def fit(line: StreetLine, start: Point | None, houses: Sequence[House], near_m: float) -> Fit | None:
    """How a street lies on a line, or None when its houses do not say so clearly. The line must
    be oriented. Without a start, only the houses count."""
    options = [line.backbone, line.backbone[::-1]]
    point = ShapelyPoint(start) if start else None
    if line.closed and point:
        ring = LineString(line.backbone)
        cut = ring.project(point)
        if 0 < cut < ring.length:
            turned = [*substring(ring, cut, ring.length).coords, *substring(ring, 0, cut).coords[1:]]
            options = [turned, turned[::-1]]
    parts, best = MultiLineString(line.parts), None
    for backbone in options:
        # A street that begins where it always began has kept its direction. Both ends of a ring are
        # one point, but a house is on the same side as before in only one of its directions.
        begins = point is not None and point.distance(ShapelyPoint(backbone[0])) <= ON_LINE_M
        found = _try(backbone, parts, point, begins, houses, near_m)
        if found and (best is None or found[0] > best[0]):
            best = found
    return best[1] if best else None


def _try(backbone: list[Point], parts: MultiLineString, start: ShapelyPoint | None, begins: bool,
         houses: Sequence[House], near_m: float) -> tuple[int, Fit] | None:
    """The same for one direction. Returns also how many houses agree."""
    shape = LineString(backbone)
    if not houses:
        return (0, Fit(backbone, 0.0, [], [])) if begins else None
    placed = []  # house, its place along the line, whether it is near and on its side
    for house in houses:
        try:
            where = locate("", house.at, backbone)
        except NumberingError:
            placed.append((house, shape.project(ShapelyPoint(house.at)), False))
        else:
            placed.append((house, where.chainage_m,
                           where.side == house.side and parts.distance(ShapelyPoint(house.at)) <= near_m))
    shifts = [along - house.distance_m for house, along, right in placed if right]
    if not shifts:
        return None
    shifts.sort()
    # The value of one of the houses, not one in between that fits to none of them.
    options = sorted(shifts, key=lambda one: abs(one - statistics.median(shifts)))
    if start is not None and shape.distance(start) <= ON_LINE_M:
        options.insert(0, shape.project(start))  # the start itself, when both fit
    shift = max(options, key=lambda one: bisect_right(shifts, one + AGREE_M) - bisect_left(shifts, one - AGREE_M))

    # A house beyond an end of the road was measured at that end. When the road has grown there,
    # the house stands farther along than its number says. It speaks neither for nor against.
    first, last = min(0.0, *(h.distance_m for h in houses)), max(h.distance_m for h in houses)
    seen, agreeing, astray, past_end = [], [], [], []
    for house, along, right in placed:
        beyond = along - shift - house.distance_m
        agrees = right and abs(beyond) <= AGREE_M
        at_an_end = (house.distance_m <= first + TOUCH_M and -near_m <= beyond <= 0) or (
            house.distance_m >= last - TOUCH_M and 0 <= beyond <= near_m)
        if agrees:
            agreeing.append(house)
        elif not at_an_end:
            astray.append(house)
        seen.append(_Seen(along, agrees or at_an_end, house.side, house.distance_m))
        if (agrees or at_an_end) and not TOUCH_M < along < shape.length - TOUCH_M and abs(beyond) > ON_LINE_M:
            past_end.append(house)  # with the distance of this very end, it stood past it from the start
    if not agreeing or len(agreeing) < AGREE_SHARE * (len(agreeing) + len(astray)):
        return None
    along_it = [house.distance_m for house in agreeing]
    if not (begins and abs(shift) <= AGREE_M) and max(along_it) - min(along_it) < MIN_SPAN_M:
        # The stored start may be the second point, when it is still on the road.
        on_it = start is not None and shape.distance(start) <= AGREE_M and abs(shape.project(start) - shift) <= AGREE_M
        if not on_it or max(0.0, *along_it) - min(0.0, *along_it) < MIN_SPAN_M:
            return None
    return len(agreeing), Fit(backbone, shift, seen, astray, past_end)


@dataclass(frozen=True)
class Gap:
    """A stretch of a street between two of its houses, where its road is not there now."""

    one: Point
    other: Point
    length_m: float  # along the road

    def may_pass(self, at: Point, aside_m: float) -> bool:
        """Whether a house here can be at that road. A road that is hardly longer than the straight
        line between the two houses cannot have gone far from that line. `aside_m` allows for the
        places of all three houses, which are beside the road and not on it."""
        return math.dist(self.one, at) + math.dist(at, self.other) <= self.length_m + aside_m


@dataclass
class Matching:
    fits: dict[int, tuple[Hashable, Fit]] = field(default_factory=dict)  # line -> the street that goes on there
    waiting: dict[int, set] = field(default_factory=lambda: defaultdict(set))  # line -> the streets that stop it
    troubles: dict[Hashable, str] = field(default_factory=dict)  # street -> why new houses wait for it
    _reach_m: float = 0.0
    _shapes: list[MultiLineString] = field(default_factory=list)
    _gaps: list[Gap] = field(default_factory=list)  # where roads ran that are not there now
    _gap_lines: STRtree | None = None

    def distance(self, line: int, at: Point, along: float, side: str) -> float | None:
        """How far a new house is from the start of the street on this line, or None when it waits."""
        if line in self.waiting:
            return None
        if self._gap_lines is not None:
            # A road that it may belong to is not there. Roughly is all that is known about where
            # that road ran, so only a house that is clearly at its own street gets a number.
            point = ShapelyPoint(at)
            own = self._shapes[line].distance(point) if line in self.fits else math.inf
            missing = self._gap_lines.geometries[self._gap_lines.nearest(point)].distance(point)
            if missing <= 2 * self._reach_m and not own <= self._reach_m / 2 < missing - own:
                return None
            if own > self._reach_m / 4 and any(gap.may_pass(at, self._reach_m) for gap in self._gaps):
                return None
        return self.fits[line][1].distance(along, side) if line in self.fits else along


def match(lines: Sequence[StreetLine], stored: Sequence[Stored], reach_m: float) -> Matching:
    """Finds the stored streets on the lines of today. Turns every line in the direction in which
    it is numbered. `reach_m` is how far a building may be from its street."""
    near_m = 2 * reach_m  # the middle of a compound is farther away than its nearest wall
    for line in lines:
        orient(line)
    of_way = {way: index for index, line in enumerate(lines) for way in line.all_ways}
    result = Matching(_reach_m=reach_m, _shapes=[MultiLineString(line.parts) for line in lines])
    holders: dict[int, list[tuple[Stored, Fit]]] = defaultdict(list)
    astray: list[tuple[House, Stored]] = []
    past_end: list[tuple[House, Stored]] = []
    left_over: list[tuple[int, Stored]] = []  # lines with ways of a street that goes on elsewhere
    for street in stored:
        mine = sorted({of_way[way] for way in street.ways if way in of_way})
        fitting = [(index, found) for index in mine if (found := fit(lines[index], street.start, street.houses, near_m))]
        if len(fitting) == 1:
            index, found = fitting[0]
            holders[index].append((street, found))
            astray.extend((house, street) for house in found.astray)
            past_end.extend((house, street) for house in found.past_end)
            left_over.extend((other, street) for other in mine if other != index)
        else:
            result.troubles[street.id] = DOES_NOT_FIT if mine else NO_ROAD
            for index in mine:
                result.waiting[index].add(street.id)
            astray.extend((house, street) for house in street.houses)
    for index, here in holders.items():
        if len(here) > 1:
            for street, _ in here:
                result.troubles[street.id] = SHARED_ROAD
                result.waiting[index].add(street.id)
        else:
            (street, found), = here
            result.fits[index] = street.id, found
            lines[index].backbone = found.backbone
    for index, street in left_over:
        if index not in holders:
            result.waiting[index].add(street.id)
            result.troubles.setdefault(street.id, CUT)
    if not stored:
        return result

    # The houses that do not stand where they should mark the roads on which they stand now.
    parts = [(LineString(part), index) for index, line in enumerate(lines) for part in line.parts]
    tree = STRtree([part for part, _ in parts]) if parts else None

    def nearest(house: House) -> int | None:
        found = tree.query_nearest(ShapelyPoint(house.at), max_distance=near_m) if tree is not None else []
        return min(parts[int(i)][1] for i in found) if len(found) else None

    for house, street in astray:
        index = nearest(house)
        if index is None:
            continue
        if index not in holders:
            result.waiting[index].add(street.id)
            result.troubles.setdefault(street.id, CUT)
        elif index in result.fits and result.fits[index][0] != street.id:
            at = ShapelyPoint(house.at)
            if result._shapes[index].distance(at) <= reach_m:
                line = LineString(lines[index].backbone)
                result.fits[index][1].strangers.append(_Seen(line.project(at), False))
    for house, street in past_end:  # the road may have ended farther on, and that part is another line now
        index = nearest(house)
        if index is not None and index not in holders:
            result.waiting[index].add(street.id)
            result.troubles.setdefault(street.id, CUT)
    # A new line on which the houses of a street stand in their order and on their side is that
    # street's road too, drawn a second time: the other half of a divided road, for example.
    beside: dict[tuple[int, int], list[House]] = defaultdict(list)
    for number, street in enumerate(stored):
        for house in street.houses:
            index = nearest(house)
            if index is not None and index not in holders and index not in result.waiting:
                beside[index, number].append(house)
    for (index, number), houses in beside.items():
        if fit(lines[index], None, houses, near_m):
            result.waiting[index].add(stored[number].id)
            result.troubles.setdefault(stored[number].id, CUT)
    # So is a piece that lies on the street: the gap between two parts that have its name.
    fitted = [(LineString(found.backbone), street_id) for street_id, found in result.fits.values()]
    streets = STRtree([line for line, _ in fitted]) if fitted else None
    for index, shape in enumerate(result._shapes) if streets is not None else ():
        if index not in holders and index not in result.waiting:
            for i in sorted(streets.query(shape, "dwithin", AGREE_M)):
                line, street_id = fitted[int(i)]
                if all(line.distance(ShapelyPoint(at)) <= AGREE_M for part in lines[index].parts for at in part):
                    result.waiting[index].add(street_id)
    _spread(lines, holders, result, {street.id for _, street in astray})
    lost = defaultdict(list)
    for house, street in astray:
        lost[street.id].append(house)
    result._gaps = [gap for street in stored if street.id in lost for gap in _gaps(street, lost[street.id])]
    if result._gaps:
        result._gap_lines = STRtree([LineString([gap.one, gap.other]) for gap in result._gaps])
    return result


def _gaps(street: Stored, lost: Sequence[House]) -> list[Gap]:
    """Roughly where the road of these houses ran: from house to house, in the order of their
    distances, up to the next houses whose road is there."""
    stops = sorted([(0.0, street.start, False), *((h.distance_m, h.at, h in lost) for h in street.houses)])
    return [Gap(a, b, to - since) for (since, a, one), (to, b, other) in zip(stops, stops[1:]) if (one or other) and a != b]


def _spread(lines: Sequence[StreetLine], holders: dict, result: Matching, disturbed: set) -> None:
    """A piece of road that continues a street which was cut may be the part between its houses,
    also when none of them stands on it. It waits as well."""
    ends: dict[tuple[float, float], list[int]] = defaultdict(list)
    for index, line in enumerate(lines):
        for part in line.parts:
            for x, y in {part[0], part[-1]}:
                ends[round(x, 2), round(y, 2)].append(index)
    todo = [(index, streets & disturbed) for index, streets in result.waiting.items() if streets & disturbed]
    todo += [(index, {street}) for index, (street, _) in result.fits.items() if street in disturbed]
    while todo:
        index, streets = todo.pop()
        for part in lines[index].parts:
            for x, y in {part[0], part[-1]}:
                for other in ends[round(x, 2), round(y, 2)]:
                    if other not in holders and not streets <= result.waiting.get(other, set()):
                        result.waiting[other] |= streets
                        todo.append((other, streets))
