"""Candidate compounds: which building outlines may be one property (ADR 0010).

A building outline is never a property by itself. Outlines are put together from three kinds
of evidence: the blocks that roads form, walls that a mapper drew, and the space between
buildings. Every candidate gets a confidence, and only candidates above the country's
threshold are numbered.

The confidence of a candidate found by spacing is a measured value: the share of such
candidates that were exactly one compound among the walled compounds of Ouagadougou that
OpenStreetMap contains (see `compare_with_walls` and the data-quality report). It is low.
Nothing here claims that a candidate is a real parcel.

Plain shapes in metres, so it can be tested without a database.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Hashable, Sequence

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union

WALLED, SPACING, OVERSIZE = "walled", "spacing", "oversize"


@dataclass(frozen=True)
class Rules:
    gap_m: float = 1.0  # buildings of one block that are closer than this are one candidate
    largest_m2: float = 1500.0  # a candidate that covers more is not one compound
    look_m: float = 12.0  # how far round a candidate other buildings are looked for
    wall_m2: tuple[float, float] = (100.0, 3000.0)  # a closed wall of this size is a compound
    walled: float = 0.9  # a person drew the wall; not measured
    oversize: float = 0.02
    #: Confidence by the distance to the nearest building outside the candidate: (at least
    #: so many metres, confidence). Measured on 1 January 2027, see the data-quality report.
    isolated: tuple[tuple[float, float], ...] = ((10.0, 0.48), (8.0, 0.20), (0.0, 0.11))

    def confidence(self, kind: str, margin_m: float) -> float:
        if kind == WALLED:
            return self.walled
        if kind == OVERSIZE:
            return self.oversize
        return next(value for least, value in self.isolated if margin_m >= least)

    def spaced(self, area_m2: float, margin_m: float) -> tuple[str, float]:
        """Kind and confidence of a group that no wall confirms."""
        kind = OVERSIZE if area_m2 > self.largest_m2 else SPACING
        return kind, self.confidence(kind, margin_m)


@dataclass(frozen=True)
class Candidate:
    members: tuple[int, ...]  # positions in the list of outlines that was given
    kind: str
    margin_m: float  # distance to the nearest building outside it, at most Rules.look_m
    area_m2: float  # of the smallest convex shape round its buildings
    confidence: float
    joins: Hashable | None = None  # the existing property that these buildings are added to


class _Sets:
    def __init__(self, count: int) -> None:
        self.parent = list(range(count))

    def root(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def join(self, i: int, j: int) -> None:
        a, b = self.root(i), self.root(j)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def road_blocks(roads: Sequence[LineString]) -> list[Polygon]:
    """The areas that roads enclose."""
    return list(polygonize(unary_union(list(roads)))) if roads else []


def walled_areas(walls: Sequence[LineString], rules: Rules) -> list[Polygon]:
    """Closed walls of the size of a compound."""
    low, high = rules.wall_m2
    found = []
    for wall in walls:
        if wall.is_ring:
            area = Polygon(wall.coords).buffer(0)
            if low <= area.area <= high:
                found.append(area)
    return found


def _inside(areas: Sequence[Polygon], points) -> np.ndarray:
    """For each point the smallest area that contains it, or -1."""
    which = np.full(len(points), -1)
    if len(areas):
        hit_point, hit_area = STRtree(list(areas)).query(points, "within")
        order = np.argsort([-areas[a].area for a in hit_area], kind="stable")  # the smallest one last
        which[hit_point[order]] = hit_area[order]
    return which


def spread(array: np.ndarray, tree: STRtree, members: Sequence[int], rules: Rules) -> tuple[float, float]:
    """The area that a group of outlines covers, and the distance to the nearest outline outside it."""
    union, inside = shapely.union_all(array[list(members)]), set(members)
    around = [j for j in tree.query(union, "dwithin", rules.look_m).tolist() if j not in inside]
    margin = min([rules.look_m, *shapely.distance(union, array[around]).tolist()]) if around else rules.look_m
    return float(union.convex_hull.area), float(margin)


def group(shapes: Sequence[Polygon], roads: Sequence[LineString], walls: Sequence[LineString],
          rules: Rules = Rules(), owner: Sequence[Hashable | None] | None = None) -> list[Candidate]:
    """Puts the outlines that have no property yet into candidates.

    `owner` names the property of each outline that already has one. Those are never
    regrouped. A new group next to one of them, with no road or wall between, joins it, unless
    the two together are too large for one compound.
    """
    count = len(shapes)
    owner = list(owner) if owner is not None else [None] * count
    if count == 0:
        return []
    array = np.array(list(shapes), dtype=object)
    tree = STRtree(array)
    centres = shapely.point_on_surface(array)
    block = _inside(road_blocks(roads), centres)
    yard = _inside(walled_areas(walls, rules), centres)
    wall_tree = STRtree(list(walls)) if walls else None

    def parted(i: int, j: int) -> bool:
        """Whether a road or a wall lies between two outlines."""
        if block[i] != block[j] or yard[i] != yard[j]:
            return True
        if wall_tree is None:
            return False
        between = shapely.shortest_line(array[i], array[j])
        return len(wall_tree.query(between, "crosses")) > 0

    sets = _Sets(count)
    near_owned: dict[int, list[int]] = defaultdict(list)  # new outline -> owned outlines beside it
    left, right = tree.query(array, "dwithin", rules.gap_m)
    for i, j in zip(left.tolist(), right.tolist()):
        if i >= j or parted(i, j):
            continue
        if owner[i] is None and owner[j] is None:
            sets.join(i, j)
        elif owner[i] is None:
            near_owned[i].append(j)
        elif owner[j] is None:
            near_owned[j].append(i)
    by_yard: dict[int, list[int]] = defaultdict(list)
    for i in range(count):
        if yard[i] >= 0:
            by_yard[int(yard[i])].append(i)
    for members in by_yard.values():  # a wall round them makes them one, whatever the space between
        new = [i for i in members if owner[i] is None]
        for i in new[1:]:
            sets.join(new[0], i)
        for i in new:
            near_owned[i].extend(j for j in members if owner[j] is not None)

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(count):
        if owner[i] is None:
            clusters[sets.root(i)].append(i)
    owned: dict[Hashable, list[int]] = defaultdict(list)
    for i in range(count):
        if owner[i] is not None:
            owned[owner[i]].append(i)
    candidates = []
    for members in sorted(clusters.values()):
        area, margin = spread(array, tree, members, rules)
        walled = yard[members[0]] >= 0
        kind, confidence = (WALLED, rules.walled) if walled else rules.spaced(area, margin)
        union = shapely.union_all(array[members])
        beside = sorted({j for i in members for j in near_owned.get(i, [])},
                        key=lambda j: (float(union.distance(array[j])), j))
        joins = owner[beside[0]] if beside else None
        if joins is not None:
            together = owned[joins] + members
            if walled or spread(array, tree, together, rules)[0] <= rules.largest_m2:
                owned[joins] = together
            else:  # one group too large for a compound, as if all of it had arrived at once
                joins, kind, confidence = None, OVERSIZE, rules.oversize
        candidates.append(Candidate(tuple(members), kind, round(margin, 2), round(area, 1), confidence, joins))
    return candidates


@dataclass(frozen=True)
class Comparison:
    """Candidates found without walls, held against compounds whose wall a mapper drew."""

    compounds: int  # walled compounds with at least one building
    exact: int  # one candidate holds exactly the buildings inside the wall
    split: int  # the buildings inside the wall are in several candidates
    merged: int  # a candidate also holds buildings outside the wall
    #: (least margin, candidates that touch a walled compound, of which exactly one compound)
    by_margin: tuple[tuple[float, int, int], ...]


def compare_with_walls(shapes: Sequence[Polygon], roads: Sequence[LineString],
                       walls: Sequence[LineString], rules: Rules = Rules()) -> Comparison:
    """Measures how often grouping by road blocks and spacing alone finds a real compound.

    The walls are not shown to the grouping. Each wall of the size of a compound is then
    looked at: are the buildings inside it exactly one candidate?
    """
    yards = walled_areas(walls, rules)
    array = np.array(list(shapes), dtype=object)
    if not len(array) or not yards:
        return Comparison(0, 0, 0, 0, ())
    inside = _inside(yards, shapely.point_on_surface(array))
    truth: dict[int, set[int]] = defaultdict(set)
    for i, yard in enumerate(inside.tolist()):
        if yard >= 0:
            truth[yard].add(i)
    candidates = group(shapes, roads, [], rules)
    of = {i: c for c in candidates for i in c.members}
    exact = split = merged = 0
    correct: set[tuple[int, ...]] = set()
    for members in truth.values():
        found = {of[i].members for i in members}
        if any(not set(c) <= members for c in found):
            merged += 1
        elif len(found) == 1:
            exact += 1
            correct.add(next(iter(found)))
        else:
            split += 1
    steps = sorted({least for least, _ in rules.isolated})
    rows = []
    for k, least in enumerate(steps):
        upper = steps[k + 1] if k + 1 < len(steps) else float("inf")
        touching = [c for c in candidates if c.kind == SPACING and least <= c.margin_m < upper
                    and any(inside[i] >= 0 for i in c.members)]
        rows.append((least, len(touching), sum(c.members in correct for c in touching)))
    return Comparison(len(truth), exact, split, merged, tuple(rows))
