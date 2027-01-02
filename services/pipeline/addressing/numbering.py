"""Geographic house numbering.

The rules for a street that has no numbers yet come from the architecture. The rules for a
property that arrives later are decided in ADR 0013.

Input is consolidated properties, never raw building footprints (ADR 0010).

Rules implemented:
- The left side of the street, seen in the street's stored direction, takes odd
  numbers; the right side takes even numbers.
- Properties are walked in order of distance from the street's start.
- A property receives the smallest number of its side's parity that is higher than
  the last number on its own side and no lower than the last number on the opposite
  side minus one. Facing properties therefore carry neighbouring numbers, and skipped
  numbers are left unused.
- Stored numbers are never recomputed. A property added later:
  - between two numbered ones takes a letter from its lower neighbour on the same side
    (5A, 5B). The letters follow the order of arrival, not the position;
  - past the last number of its side, or on a side without numbers, takes the number that
    the walk would have given it;
  - before the first number of its side takes that number too when it is lower than the
    first one, otherwise the next lower number of its side. When the side already starts
    at 1 or 2, an administrator decides.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

LEFT = "left"
RIGHT = "right"
_PARITY = {LEFT: 1, RIGHT: 0}
_SUFFIXES = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CENTRE_M = 0.5  # a place this near to the centre line is on neither side

Point = tuple[float, float]


class NumberingError(Exception):
    """A case the automatic rules do not cover; an administrator decides.

    `task` names the administrator task that the case opens.
    """

    def __init__(self, message: str, task: str = "numbering_problem") -> None:
        super().__init__(message)
        self.task = task


@dataclass(frozen=True)
class Located:
    """Where a property sits relative to its street."""

    property_id: str
    chainage_m: float  # distance from the street's start, along the centre line
    side: str  # LEFT or RIGHT
    offset_m: float = 0.0  # distance from the centre line


@dataclass(frozen=True)
class Assignment:
    property_id: str
    number: int
    suffix: str = ""
    side: str = LEFT
    chainage_m: float = 0.0

    @property
    def label(self) -> str:
        return f"{self.number}{self.suffix}"


def locate(property_id: str, point: Point, centre_line: Sequence[Point]) -> Located:
    """Project a point onto a street centre line given in metres (projected coordinates).

    Returns the distance along the line from its first vertex, the side of the line
    the point lies on, and its distance from the line.
    """
    if len(centre_line) < 2:
        raise NumberingError("a centre line needs at least two vertices")
    best: tuple[float, float, int, float] | None = None  # offset, chainage, segment, place on it from 0 to 1
    travelled = 0.0
    px, py = point
    segments = [(a, b, math.dist(a, b)) for a, b in zip(centre_line, centre_line[1:]) if math.dist(a, b) > 0]
    for i, ((ax, ay), (bx, by), length) in enumerate(segments):
        dx, dy = bx - ax, by - ay
        t = min(1.0, max(0.0, ((px - ax) * dx + (py - ay) * dy) / (length * length)))
        offset = math.hypot(px - ax - t * dx, py - ay - t * dy)
        if best is None or offset < best[0]:
            best = (offset, travelled + t * length, i, t)
        travelled += length
    if best is None:
        raise NumberingError("centre line has no length")
    offset, chainage, i, t = best
    # At the outside of a corner both stretches say which side it is. One alone would be wrong
    # when the line turns back sharply.
    first = i - 1 if t == 0.0 and i > 0 else i
    last = i + 1 if t == 1.0 and i + 1 < len(segments) else i
    dx, dy = (sum((segments[k][1][axis] - segments[k][0][axis]) / segments[k][2] for k in {first, last})
              for axis in (0, 1))
    corner = segments[i][1] if t == 1.0 else segments[i][0]
    cross = dx * (py - corner[1]) - dy * (px - corner[0])
    if cross == 0 or offset < CENTRE_M:
        raise NumberingError(f"{property_id}: point lies on the centre line; side undefined")
    return Located(property_id, chainage, LEFT if cross > 0 else RIGHT, offset)


def assign_numbers(properties: Iterable[Located]) -> list[Assignment]:
    """Number every property on one street that has no numbers yet."""
    ordered = sorted(properties, key=lambda p: (p.chainage_m, p.side, p.property_id))
    seen: set[str] = set()
    last = {LEFT: -1, RIGHT: 0}
    result: list[Assignment] = []
    for prop in ordered:
        if prop.side not in _PARITY:
            raise NumberingError(f"{prop.property_id}: unknown side {prop.side!r}")
        if prop.property_id in seen:
            raise NumberingError(f"{prop.property_id}: listed twice on the same street")
        seen.add(prop.property_id)
        other = RIGHT if prop.side == LEFT else LEFT
        number = max(last[prop.side] + 1, last[other] - 1)
        if number % 2 != _PARITY[prop.side]:
            number += 1
        last[prop.side] = number
        result.append(Assignment(prop.property_id, number, "", prop.side, prop.chainage_m))
    return result


def _walked_before(a: Assignment, new: Located) -> bool:
    """Whether the first numbering of the street would have reached `a` before `new`."""
    return (a.chainage_m, a.side) < (new.chainage_m, new.side)


def assign_infill(existing: Sequence[Assignment], new: Located) -> Assignment:
    """Number a property that arrives after its street was numbered (ADR 0013).

    Existing assignments are never changed.
    """
    if new.side not in _PARITY:
        raise NumberingError(f"{new.property_id}: unknown side {new.side!r}")
    if any(a.property_id == new.property_id for a in existing):
        raise NumberingError(f"{new.property_id}: already numbered")
    # The government may have given a number of the other parity, so both sides are looked at.
    taken = {(a.number, a.suffix) for a in existing}
    same_side = [a for a in existing if a.side == new.side]
    lower = [a for a in same_side if a.chainage_m <= new.chainage_m]
    if lower and len(lower) < len(same_side):  # between two numbered properties
        neighbour = max(lower, key=lambda a: (a.chainage_m, a.number, a.suffix))
        if neighbour.number % 2 != _PARITY[new.side]:
            raise NumberingError(f"{new.property_id}: its neighbour {neighbour.number} is on the wrong side")
        for letter in _SUFFIXES:
            if (neighbour.number, letter) not in taken:
                return Assignment(new.property_id, neighbour.number, letter, new.side, new.chainage_m)
        raise NumberingError(f"{new.property_id}: no letter left for number {neighbour.number}",
                             "suffixes_used_up")

    # What the first walk along the street would have given at this place.
    facing = max((a.number for a in existing if a.side != new.side and _walked_before(a, new)),
                 default=0 if new.side == LEFT else -1)
    own = max((a.number for a in lower), default=-1 if new.side == LEFT else 0)
    number = max(own + 1, facing - 1)
    if number % 2 != _PARITY[new.side]:
        number += 1
    before_first = same_side and not lower
    if before_first:
        first = min(a.number for a in same_side)
        if number >= first:
            number = first - 1 if (first - 1) % 2 == _PARITY[new.side] else first - 2
    while (number, "") in taken:
        number += -2 if before_first else 2
    if before_first:
        if number < 1:
            raise NumberingError(
                f"{new.property_id}: before number {first}, the first one on the {new.side} side; "
                "an administrator decides", "number_before_first")
    return Assignment(new.property_id, number, "", new.side, new.chainage_m)


def assign_later(existing: Sequence[Assignment], new: Iterable[Located]
                 ) -> tuple[list[Assignment], list[tuple[Located, NumberingError]]]:
    """Number several later properties of one street, in an order that keeps numbers free.

    Properties before the first number of their side are taken from the far end towards the
    start of the street. So a nearer one does not use up the numbers that are left for the
    ones before it, as long as there are enough. Returns the new assignments, and the
    properties that are left to an administrator with the reason.
    """
    first = {side: min((a.chainage_m for a in existing if a.side == side), default=None)
             for side in _PARITY}
    before, others = [], []
    for prop in sorted(new, key=lambda p: (p.chainage_m, p.side, p.property_id)):
        start = first.get(prop.side)
        (before if start is not None and prop.chainage_m < start else others).append(prop)
    known, added, left = list(existing), [], []
    for prop in before[::-1] + others:
        try:
            assignment = assign_infill(known, prop)
        except NumberingError as error:
            left.append((prop, error))
            continue
        known.append(assignment)
        added.append(assignment)
    return added, left
