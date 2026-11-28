"""Geographic house numbering: reference implementation of the proposed algorithm.

Status: spike prototype. Tested on synthetic streets only (see docs/spike/results.md).
The exact algorithm, collision handling, street direction selection and exceptional
scenarios remain subject to technical design (requirements Revision 3.2, decision 1).

Input is consolidated properties, never raw building footprints (ADR 0010).

Rules implemented:
- The left side of the street, seen in the street's stored direction, takes odd
  numbers; the right side takes even numbers.
- Properties are walked in order of distance from the street's start.
- A property receives the smallest number of its side's parity that is higher than
  the last number on its own side and no lower than the last number on the opposite
  side minus one. Facing properties therefore carry neighbouring numbers, and skipped
  numbers are left unused.
- Stored numbers are never recomputed. A property added later between two numbered
  ones takes a letter suffix from its lower neighbour on the same side (5A, 5B).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

LEFT = "left"
RIGHT = "right"
_PARITY = {LEFT: 1, RIGHT: 0}
_SUFFIXES = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

Point = tuple[float, float]


class NumberingError(Exception):
    """A case the automatic rules do not cover; an administrator decides."""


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
    best: tuple[float, float, float] | None = None  # (offset, chainage, cross)
    travelled = 0.0
    px, py = point
    for (ax, ay), (bx, by) in zip(centre_line, centre_line[1:]):
        dx, dy = bx - ax, by - ay
        seg_len = math.hypot(dx, dy)
        if seg_len == 0:
            continue
        t = ((px - ax) * dx + (py - ay) * dy) / (seg_len * seg_len)
        t = min(1.0, max(0.0, t))
        qx, qy = ax + t * dx, ay + t * dy
        offset = math.hypot(px - qx, py - qy)
        cross = dx * (py - ay) - dy * (px - ax)
        if best is None or offset < best[0]:
            best = (offset, travelled + t * seg_len, cross)
        travelled += seg_len
    if best is None:
        raise NumberingError("centre line has no length")
    offset, chainage, cross = best
    if cross == 0:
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


def assign_infill(existing: Sequence[Assignment], new: Located) -> Assignment:
    """Give a later property a suffix from its lower neighbour on the same side.

    Existing assignments are never changed. If the new property has no lower
    neighbour on its side, the case is left to an administrator.
    """
    if any(a.property_id == new.property_id for a in existing):
        raise NumberingError(f"{new.property_id}: already numbered")
    same_side = [a for a in existing if a.side == new.side]
    lower = [a for a in same_side if a.chainage_m <= new.chainage_m]
    if not lower:
        raise NumberingError(
            f"{new.property_id}: no lower neighbour on the {new.side} side; "
            "an administrator decides"
        )
    neighbour = max(lower, key=lambda a: (a.chainage_m, a.number, a.suffix))
    used = {a.suffix for a in same_side if a.number == neighbour.number}
    for letter in _SUFFIXES:
        if letter not in used:
            return Assignment(new.property_id, neighbour.number, letter, new.side, new.chainage_m)
    raise NumberingError(f"{new.property_id}: no suffix left for number {neighbour.number}")
