"""Streets: which pieces of road form one street, where it starts and what type it is.

OpenStreetMap draws a road as several ways. Most roads of Ouagadougou have no name there,
so a name cannot say which ways belong together. ADR 0013 decides the rules used here.

Everything works on plain coordinates in metres, so it can be tested without a database.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from shapely.geometry import LineString, Point as ShapelyPoint
from shapely.ops import substring

Point = tuple[float, float]

MAJOR, COLLECTOR, LOCAL, LANE = "major", "collector", "local", "lane"
#: The road classes that can carry addresses, and the group each one belongs to.
GROUPS = {"trunk": MAJOR, "primary": MAJOR, "secondary": MAJOR, "tertiary": COLLECTOR,
          "residential": LOCAL, "unclassified": LOCAL, "living_street": LOCAL, "road": LOCAL,
          "pedestrian": LANE, "service": LANE}
MAX_TURN = 30.0  # degrees: a street goes on through a junction when it turns less than this
JOIN_GAP_M = 100.0  # pieces with one name, closer than this, are one street
OVERLAP_M = 30.0  # a piece that runs beside the street for longer than this is not its continuation
CLOSE_MAX_M = 400.0  # a longer road with a dead end is not called a close
STEP_M = 15.0  # bends are measured between points this far apart

#: Words that say what kind of street it is, and little words, in French and English.
TYPE_WORDS = {"rue", "route", "avenue", "av", "boulevard", "bd", "blvd", "impasse", "ruelle", "boucle",
              "allee", "chemin", "voie", "passage", "place", "street", "st", "road", "rd", "close",
              "lane", "crescent", "drive", "way"}
LINKS = {"de", "du", "des", "d", "la", "le", "les", "l", "of", "the"}
#: Short forms. The commonest kind is also left out: "8.28" is "Rue 8.28".
SAME_KIND = {"av": "avenue", "bd": "boulevard", "blvd": "boulevard", "rd": "road", "st": "", "street": "", "rue": ""}

NORTH_TO_SOUTH, EAST_TO_WEST = "north_to_south", "east_to_west"
STREET, ROAD, AVENUE, CLOSE, LANE_TYPE, CRESCENT = "street", "road", "avenue", "close", "lane", "crescent"


@dataclass(frozen=True)
class Way:
    """One OpenStreetMap way that is a road."""

    id: int
    kind: str  # the value of its highway tag
    name: str  # "" when OpenStreetMap has none
    tags: dict
    nodes: tuple[Point, ...]  # longitude and latitude as stored: a shared node is an equal pair
    line: tuple[Point, ...]  # the same points in metres


@dataclass
class Chain:
    """Ways joined end to end."""

    ways: list[int]
    name: str
    line: list[Point]
    nodes: list[Point]
    closed: bool
    group: str


@dataclass
class StreetLine:
    """One street as the numbering sees it."""

    ways: list[int]  # the ways of the backbone, in its order
    name: str  # the name in OpenStreetMap, or ""
    backbone: list[Point]  # distances along the street are measured on this line
    parts: list[list[Point]]  # every piece, to find the street nearest to a property
    closed: bool
    group: str
    end_nodes: tuple[Point, Point] | None = None  # in OpenStreetMap coordinates; None after a join
    beside: list[int] = field(default_factory=list)  # ways that run beside the backbone
    direction: str = ""

    @property
    def length_m(self) -> float:
        return LineString(self.backbone).length

    @property
    def all_ways(self) -> list[int]:
        return self.ways + self.beside

    def turn_round(self) -> None:
        self.backbone = self.backbone[::-1]
        self.ways = self.ways[::-1]
        if self.end_nodes:
            self.end_nodes = self.end_nodes[::-1]


def plain(text: str) -> str:
    """A name without accents, capitals or punctuation, to compare two spellings."""
    letters = unicodedata.normalize("NFKD", text.lower())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in letters if not unicodedata.combining(c))))


def same_name(name: str) -> str:
    """What is equal when two names are one name for a reader: "Rue de Grenoble" and "rue
    Grénoble", "Rue 8.28" and "8.28". An avenue and a street with one name are two streets."""
    words, kind = plain(name).split(), ""
    if words and words[0] in TYPE_WORDS:
        kind = words.pop(0)
    elif words and words[-1] in TYPE_WORDS:
        kind = words.pop()
    while words and words[0] in LINKS:
        words.pop(0)
    # Other alphabets leave nothing behind here: then the name itself is compared.
    return " ".join([SAME_KIND.get(kind, kind), *words]).strip() or plain(name) or name.strip().casefold()


def is_street(way: Way) -> bool:
    """Whether properties can have their address on this way."""
    if way.tags.get("junction") in ("roundabout", "circular"):
        return False  # a roundabout belongs to no street; see join_named
    if way.tags.get("access") in ("private", "no"):
        return False
    if way.kind == "service":
        return way.tags.get("service") == "alley"
    return way.kind in GROUPS


def _heading(line: Sequence[Point], end: int) -> float:
    """Direction in which the way leaves its end, looked at over about 15 metres."""
    points = line if end == 0 else line[::-1]
    x0, y0 = points[0]
    x, y = points[1]
    for x, y in points[1:]:
        if math.hypot(x - x0, y - y0) >= STEP_M:
            break
    return math.atan2(y - y0, x - x0)


def _turn(a: float, b: float) -> float:
    """Degrees by which a traveller turns when leaving along `b` after arriving against `a`."""
    between = abs(math.degrees(a - b)) % 360
    return abs(180 - min(between, 360 - between))


def chain_ways(ways: Iterable[Way]) -> list[Chain]:
    """Joins ways end to end into chains.

    At a junction, two ways continue each other when they have the same name, or none and the
    same group of road class, and the road turns by less than MAX_TURN. The straightest pairs
    are joined first. Two ways that are the only ones of their name at the junction are joined
    whatever the angle. A way is never cut: mappers split a road where it changes.
    """
    ways = sorted((w for w in ways if is_street(w) and len(w.line) >= 2), key=lambda w: w.id)
    ends: dict[Point, list[tuple[int, int]]] = defaultdict(list)
    for i, way in enumerate(ways):
        if way.nodes[0] == way.nodes[-1]:
            continue  # a ring is a street of its own
        ends[way.nodes[0]].append((i, 0))
        ends[way.nodes[-1]].append((i, 1))

    partner: dict[tuple[int, int], tuple[int, int]] = {}
    for node in sorted(ends):
        members = ends[node]
        names = Counter(same_name(ways[i].name) for i, _ in members)
        options = []
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                (i, end_i), (j, end_j) = members[a], members[b]
                one, other = ways[i], ways[j]
                if i == j or same_name(one.name) != same_name(other.name):
                    continue
                if not one.name and GROUPS[one.kind] != GROUPS[other.kind]:
                    continue
                turn = _turn(_heading(one.line, end_i), _heading(other.line, end_j))
                if turn <= MAX_TURN or (one.name and names[same_name(one.name)] == 2):
                    options.append((turn, one.id, other.id, members[a], members[b]))
        for *_, a, b in sorted(options):
            if a not in partner and b not in partner:
                partner[a], partner[b] = b, a

    chains: list[Chain] = []
    seen: set[int] = set()

    def walk(i: int, enter: int) -> Chain:
        ids, line, nodes, closed = [], [], [], False
        while True:
            seen.add(i)
            way = ways[i]
            points = list(zip(way.line, way.nodes)) if enter == 0 else list(zip(way.line, way.nodes))[::-1]
            for point, node in points if not line else points[1:]:
                line.append(point)
                nodes.append(node)
            ids.append(way.id)
            following = partner.get((i, 1 - enter))
            if following is None:
                break
            if following[0] in seen:
                closed = True
                break
            i, enter = following
        lengths: Counter = Counter()
        for way_id in ids:
            way = by_id[way_id]
            lengths[GROUPS[way.kind]] += LineString(way.line).length
        return Chain(ids, by_id[ids[0]].name, line, nodes, closed, lengths.most_common(1)[0][0])

    by_id = {way.id: way for way in ways}
    for i, way in enumerate(ways):  # rings drawn as one way
        if way.nodes[0] == way.nodes[-1]:
            seen.add(i)
            chains.append(Chain([way.id], way.name, list(way.line), list(way.nodes), True, GROUPS[way.kind]))
    for i in range(len(ways)):  # chains with an end first
        if i not in seen:
            for end in (0, 1):
                if (i, end) not in partner:
                    chains.append(walk(i, end))
                    break
    for i in range(len(ways)):  # what is left are rings of several ways
        if i not in seen:
            chains.append(walk(i, 0))
    return chains


def _as_street(chain: Chain) -> StreetLine:
    ends = None if chain.closed else (chain.nodes[0], chain.nodes[-1])
    return StreetLine(list(chain.ways), chain.name, list(chain.line), [list(chain.line)], chain.closed,
                      chain.group, ends)


def join_named(chains: Sequence[Chain]) -> list[StreetLine]:
    """Makes one street of the chains that have the same name and lie close together.

    A roundabout or a short piece without the name interrupts a street, and the two sides of
    a divided road are two chains. Numbered apart, they would repeat the same house numbers.
    """
    streets = [_as_street(c) for c in chains if not c.name]
    named: dict[str, list[Chain]] = defaultdict(list)
    for chain in chains:
        if chain.name:
            named[same_name(chain.name)].append(chain)
    for key in sorted(named):
        group = sorted(named[key], key=lambda c: (-LineString(c.line).length, c.ways[0]))
        shapes = [LineString(c.line) for c in group]
        cluster = list(range(len(group)))  # single linkage on the gap between two chains

        def root(i: int) -> int:
            while cluster[i] != i:
                cluster[i] = cluster[cluster[i]]
                i = cluster[i]
            return i

        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                if shapes[i].distance(shapes[j]) <= JOIN_GAP_M:
                    cluster[root(j)] = root(i)
        clusters: dict[int, list[Chain]] = defaultdict(list)
        for i, chain in enumerate(group):
            clusters[root(i)].append(chain)
        for members in clusters.values():
            streets.append(_join(members) if len(members) > 1 else _as_street(members[0]))
    return streets


def _join(members: Sequence[Chain]) -> StreetLine:
    """One street of several chains. The longest one is its backbone, lengthened by the chains
    that continue it. Chains that run beside it belong to the street without lengthening it."""
    first, rest = members[0], list(members[1:])
    backbone = list(first.line)
    order = list(first.ways)
    changed = True
    while changed and rest:
        changed = False
        line = LineString(backbone)
        for chain in list(rest):
            piece = LineString(chain.line)
            a, b = line.project(ShapelyPoint(chain.line[0])), line.project(ShapelyPoint(chain.line[-1]))
            for at_end in (False, True):
                edge = line.length if at_end else 0.0
                beyond = [abs(p - edge) < 1e-6 for p in (a, b)]
                if not any(beyond):
                    continue
                # The part of the chain that lies past this end of the backbone.
                tip = ShapelyPoint(backbone[-1] if at_end else backbone[0])
                far_is_last = beyond[1] and (not beyond[0] or piece.project(tip) < piece.length / 2)
                start = piece.project(tip)
                covered = start if far_is_last else piece.length - start
                if all(beyond):
                    covered = 0.0
                if covered > OVERLAP_M and not all(beyond):
                    tail = substring(piece, start, piece.length) if far_is_last else substring(piece, 0, start)
                else:
                    tail = piece
                points = list(tail.coords)
                if not far_is_last:
                    points = points[::-1]
                if len(points) < 2 or tip.distance(ShapelyPoint(points[0])) > JOIN_GAP_M:
                    continue
                backbone = backbone + points if at_end else points[::-1] + backbone
                order = order + chain.ways if at_end else chain.ways + order
                rest.remove(chain)
                changed = True
                break
            if changed:
                break
    lengths: Counter = Counter()
    for chain in members:
        lengths[chain.group] += LineString(chain.line).length
    return StreetLine(order, first.name, backbone, [list(c.line) for c in members], False,
                      lengths.most_common(1)[0][0], None, [way for chain in rest for way in chain.ways])


def orient(street: StreetLine) -> None:
    """Fixes where the numbers start: at the northern end of a street that runs more north to
    south than east to west, otherwise at its eastern end. A ring starts at its most northern
    point and goes round clockwise."""
    line = street.backbone
    if street.closed:
        ring = line[:-1] if line[0] == line[-1] else line
        north = max(range(len(ring)), key=lambda i: (ring[i][1], ring[i][0]))
        ring = ring[north:] + ring[:north]
        area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]))
        if area > 0:  # counter-clockwise
            ring = ring[:1] + ring[1:][::-1]
        street.backbone = ring + ring[:1]
        street.direction = NORTH_TO_SOUTH
        return
    (x0, y0), (x1, y1) = line[0], line[-1]
    north_south = abs(y1 - y0) >= abs(x1 - x0)
    if (y0 < y1) if north_south else (x0 < x1):
        street.turn_round()
    street.direction = NORTH_TO_SOUTH if north_south else EAST_TO_WEST


def bends(line: Sequence[Point]) -> list[float]:
    """Signed turns in degrees between successive stretches of STEP_M along the line."""
    shape = LineString(line)
    count = int(shape.length // STEP_M)
    if count < 2:
        return []
    points = [shape.interpolate(i * shape.length / count) for i in range(count + 1)]
    headings = [math.atan2(b.y - a.y, b.x - a.x) for a, b in zip(points, points[1:])]
    return [math.degrees((b - a + math.pi) % (2 * math.pi) - math.pi) for a, b in zip(headings, headings[1:])]


def is_curved(line: Sequence[Point]) -> bool:
    """A street that turns by a quarter circle or more, mostly one way and not at one corner."""
    turns = bends(line)
    total = sum(abs(t) for t in turns)
    if total < 90 or abs(sum(turns)) < 0.8 * total:
        return False
    corner = max(abs(a + b) for a, b in zip(turns, turns[1:] + [0.0]))
    return corner <= 0.6 * total


def street_type(street: StreetLine, node_use: Counter) -> str:
    """One of the six types of the requirements.

    `node_use` says how many roads of any kind meet at each OpenStreetMap node. An end of the
    street where only the street itself arrives is a dead end.
    """
    if street.closed:
        return CRESCENT
    if street.group == MAJOR:
        return ROAD
    dead_ends = sum(node_use[node] <= 1 for node in street.end_nodes) if street.end_nodes else 0
    if dead_ends == 1 and street.group in (LOCAL, LANE) and street.length_m <= CLOSE_MAX_M:
        return CLOSE
    if dead_ends == 0 and is_curved(street.backbone):
        return CRESCENT
    if street.group == LANE:
        return LANE_TYPE
    return AVENUE if street.group == COLLECTOR else STREET
