"""Where a stored street lies on the road as it is drawn today.

A stored number says how far its house is from the start of the street. Roads change: one
grows past its start, loses its first part, is drawn again, or closes to a ring. The old line
is not kept (ADR 0008), so the houses that have numbers have to show how the new line relates
to the old one. Each of them has the place it was measured from, its side and its distance.

When they do not agree, nobody is numbered and an administrator decides: a wrong number
could never be changed again (ADR 0013).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Sequence

from shapely.geometry import LineString, Point as ShapelyPoint
from shapely.ops import substring

from .numbering import NumberingError, locate
from .streets import Point, StreetLine

AGREE_M = 10.0  # two distances that differ by less are the same place
AGREE_SHARE = 0.8  # of the numbered houses along the line that must agree on one shift
WITNESSES = 2  # a single house always agrees with itself: another one or the stored start must confirm it
ON_LINE_M = 1.0  # the stored start is on today's line when it is nearer than this


@dataclass(frozen=True)
class Anchor:
    """A house that has, or had, a number on the street."""

    at: Point  # the place it was measured from, in metres
    side: str
    distance_m: float


@dataclass(frozen=True)
class _Seen:
    along: float  # on today's line
    agrees: bool
    side: str
    distance_m: float  # as stored


@dataclass(frozen=True)
class Alignment:
    shift_m: float  # where the stored start lies on today's line; below zero when that part is gone
    houses: tuple[_Seen, ...] = ()

    def distance(self, along: float, side: str) -> float | None:
        """The distance from the stored start, for a place on today's line. None when the
        numbered house before it or the one behind it lies elsewhere than the shift says."""
        if not all(house.agrees for house in self._beside(along, self.houses) if house):
            return None
        found = along - self.shift_m
        # Between its two neighbours on its side, it must also be between their distances.
        below, above = self._beside(along, [house for house in self.houses if house.side == side])
        fitted = found if below is None else max(found, below.distance_m)
        fitted = fitted if above is None else min(fitted, above.distance_m - 0.01)
        return fitted if abs(fitted - found) <= AGREE_M else None

    @staticmethod
    def _beside(along: float, houses: Sequence[_Seen]) -> tuple[_Seen | None, _Seen | None]:
        """The last house before a place on the line, and the first one behind it."""
        return (max((h for h in houses if h.along <= along), key=lambda h: (h.along, h.distance_m), default=None),
                min((h for h in houses if h.along > along), key=lambda h: (h.along, h.distance_m), default=None))


def align(street: StreetLine, start: Point, direction: str, anchors: Sequence[Anchor], reach_m: float) -> Alignment | None:
    """Turns a stored street the way it was numbered. Returns where its stored start lies now,
    or None when the numbered houses do not fit to the line."""
    point = ShapelyPoint(start)
    street.direction = direction
    if street.closed:
        ring = LineString(street.backbone)
        cut = ring.project(point)
        if 0 < cut < ring.length:
            street.backbone = [*substring(ring, cut, ring.length).coords, *substring(ring, 0, cut).coords[1:]]
    elif point.distance(ShapelyPoint(street.backbone[-1])) < point.distance(ShapelyPoint(street.backbone[0])):
        street.turn_round()
    if not anchors:
        at_start = point.distance(ShapelyPoint(street.backbone[0])) <= ON_LINE_M
        return Alignment(0.0) if at_start else None

    best, turn = None, False
    for turned in (False, True):
        fit = _fit(street.backbone[::-1] if turned else street.backbone, point, anchors, reach_m)
        if fit and (best is None or fit[:2] > best[:2]):
            best, turn = fit, turned
    if best is None:
        return None
    agree, start_agrees, lies = best
    if agree < AGREE_SHARE * len(lies.houses) or agree + start_agrees < WITNESSES:
        return None
    if turn:
        street.turn_round()
    return lies


def _fit(line: list[Point], start: ShapelyPoint, anchors: Sequence[Anchor], reach_m: float
         ) -> tuple[int, bool, Alignment] | None:
    """The houses that agree, whether the stored start does too, and where that puts the street."""
    shape = LineString(line)
    placed = []
    for anchor in anchors:
        try:
            where = locate("", anchor.at, line)
        except NumberingError:
            continue
        if where.offset_m <= reach_m:
            placed.append((where.chainage_m, where.side == anchor.side, anchor))
    if not placed:
        return None
    # A house beyond an end of a line is measured from that end, so it says little about a line
    # that now ends elsewhere. It counts only when there is no other.
    inside = [p for p in placed if 0.01 < p[0] < shape.length - 0.01 and p[2].distance_m > 0] or placed
    shifts = [along - anchor.distance_m for along, same_side, anchor in inside if same_side]
    if not shifts:
        return None
    away, along_start = shape.distance(start), shape.project(start)
    options = [along_start] if away <= ON_LINE_M else []
    options.append(statistics.median(shifts))
    shift = max(options, key=lambda one: sum(abs(s - one) <= AGREE_M for s in shifts))  # the start, if both fit
    houses = tuple(_Seen(along, same_side and abs(along - anchor.distance_m - shift) <= AGREE_M, anchor.side, anchor.distance_m)
                   for along, same_side, anchor in inside)
    start_agrees = away <= AGREE_M and abs(along_start - shift) <= AGREE_M
    return sum(h.agrees for h in houses), start_agrees, Alignment(shift, houses)
