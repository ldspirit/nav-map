"""Random towns whose roads change from one extract to the next, without a database.

Each road has a true course that never changes, and each house a true road, place and side. The
extracts show the roads cut, joined, turned round, missing, grown or drawn a little differently.
So for every new number it is known whether it is right."""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field

from shapely import STRtree
from shapely.geometry import LineString, Point

from addressing.matching import House, Stored, match
from addressing.numbering import Assignment, Located, NumberingError, assign_later, assign_numbers, locate
from addressing.streets import Way, chain_ways, join_named

REACH_M = 50.0
TOLERANCE_M = 12.0  # two houses this close may change places when a road is drawn differently


@dataclass
class Piece:
    id: int
    road: int
    first: float
    last: float
    kind: str = "residential"
    name: str = ""
    turned: bool = False


@dataclass
class Number:
    road: int
    place: float
    side: int
    street: int
    label: tuple[int, str]
    drawn_side: str
    distance_m: float
    on_own_road: bool  # the street runs along the road at which the house really stands
    past_end: bool  # it stands beyond the end of the road as it was drawn, and has the distance of that end


@dataclass
class World:
    seed: int
    draw: random.Random = field(init=False)
    roads: list[LineString] = field(default_factory=list)  # the true courses
    pieces: list[Piece] = field(default_factory=list)
    hidden: list[Piece] = field(default_factory=list)  # missing in this extract, back in a later one
    wobble: dict[tuple[int, int], tuple[float, float]] = field(default_factory=dict)
    houses: list[tuple[int, float, int, Point]] = field(default_factory=list)
    numbers: dict[int, Number] = field(default_factory=dict)  # house -> its number
    streets: dict[int, Stored] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)

    def __post_init__(self) -> None:
        draw = self.draw = random.Random(self.seed)
        self._next = 100
        gap = draw.choice([60, 90, 140])
        length = draw.choice([300, 600, 1000])
        for row in range(draw.choice([1, 2, 3])):
            bend = draw.choice([0, 0, 0.0002, 0.001])
            self.roads.append(LineString([(x, -row * gap + bend * x * x) for x in range(0, length + 1, 25)]))
        for x in draw.sample(range(50, length - 20, 50), draw.choice([0, 0, 1, 2])):
            self.roads.append(LineString([(x, y) for y in range(60, -gap * 3 - 1, -20)]))
        for road, course in enumerate(self.roads):
            shown = [0.0, course.length]
            if draw.random() < 0.3:  # only a part is drawn at first
                shown[draw.randrange(2)] = self.cut_at(0, course.length)
            cuts = sorted({*shown, *(c for c in (self.cut_at(0, course.length) for _ in range(draw.randrange(3)))
                                     if shown[0] + 20 < c < shown[1] - 20)})
            self.pieces += [Piece(self.new_id(), road, a, b, turned=draw.random() < 0.5) for a, b in zip(cuts, cuts[1:])]
        self.add_houses(draw.choice([1, 2, 3, 6, 12, 25]))

    def cut_at(self, low: float, high: float) -> float:
        return float(round(self.draw.uniform(low + 0.1 * (high - low), high - 0.1 * (high - low))))

    def new_id(self) -> int:
        self._next += self.draw.choice([1, 1, 7])
        return self._next if self.draw.random() < 0.7 else 100_000 - self._next  # lower or higher than the others

    def point(self, road: int, along: float) -> tuple[float, float]:
        x, y = self.roads[road].interpolate(along).coords[0]
        before = int(along // 25) * 25
        share = (along - before) / 25
        one, other = (self.wobble.get((road, place), (0.0, 0.0)) for place in (before, before + 25))
        return round(x + (1 - share) * one[0] + share * other[0], 3), round(y + (1 - share) * one[1] + share * other[1], 3)

    def ways(self) -> list[Way]:
        found = []
        for piece in self.pieces:
            inside = [a for a in range(0, int(self.roads[piece.road].length), 25) if piece.first < a < piece.last]
            line = [self.point(piece.road, a) for a in (piece.first, *inside, piece.last)]
            line = tuple(line[::-1] if piece.turned else line)
            found.append(Way(piece.id, piece.kind, piece.name, {}, line, line))
        return found

    def add_houses(self, count: int) -> None:
        for _ in range(count):
            piece = self.draw.choice(self.pieces)
            along, side = self.draw.uniform(piece.first, piece.last), self.draw.choice([1, -1])
            course = self.roads[piece.road]
            (x0, y0), (x1, y1) = (course.interpolate(min(course.length, max(0, along + d))).coords[0] for d in (-1, 1))
            span = Point(x0, y0).distance(Point(x1, y1))
            off = self.draw.uniform(8, 18) * side
            x, y = course.interpolate(along).coords[0]
            at = Point(x - (y1 - y0) / span * off, y + (x1 - x0) / span * off)
            others = [other.distance(at) for road, other in enumerate(self.roads) if road != piece.road]
            # Clearly at this road, also when it is drawn a little differently.
            if min(others, default=REACH_M) > course.distance(at) + 8 and all(at.distance(other) > 14 for *_, other in self.houses):
                self.houses.append((piece.road, along, side, at))

    def change(self) -> None:
        """One edit of a mapper."""
        draw, pieces = self.draw, self.pieces
        what = draw.choice(["id", "split", "split", "turn", "grow", "hide", "hide", "hide road", "back", "back", "wobble",
                            "name", "class", "class", "join"])
        piece = draw.choice(pieces)
        if what == "id":
            piece.id = self.new_id()
        elif what == "split" and piece.last - piece.first > 50:
            at = self.cut_at(piece.first, piece.last)
            other = Piece(self.new_id(), piece.road, piece.first, piece.last, piece.kind, piece.name, piece.turned)
            if draw.random() < 0.5:
                other.first = piece.last = at
            else:
                other.last = piece.first = at
            pieces.append(other)
        elif what == "turn":
            piece.turned = not piece.turned
        elif what == "grow":  # a part of the true road that was not drawn yet
            length = self.roads[piece.road].length
            mine = [p for p in pieces + self.hidden if p.road == piece.road]
            first, last = min(p.first for p in mine), max(p.last for p in mine)
            if first > 0:
                pieces.append(Piece(self.new_id(), piece.road, 0.0, first))
            elif last < length:
                pieces.append(Piece(self.new_id(), piece.road, last, length))
        elif what == "hide" and len(pieces) > 1:
            pieces.remove(piece)
            self.hidden.append(piece)
        elif what == "hide road" and any(p.road != piece.road for p in pieces):
            self.hidden += [p for p in pieces if p.road == piece.road]
            self.pieces = [p for p in pieces if p.road != piece.road]
        elif what == "back" and self.hidden:
            back = self.hidden.pop(draw.randrange(len(self.hidden)))
            if draw.random() < 0.3:
                back.id = self.new_id()
            pieces.append(back)
        elif what == "wobble":
            for along in range(0, int(self.roads[piece.road].length), 25):
                if draw.random() < 0.3:
                    self.wobble[piece.road, along] = draw.uniform(-3, 3), draw.uniform(-3, 3)
        elif what == "name":
            piece.name = draw.choice(["Rue Neuve", "Rue du Marché", ""])
        elif what == "class":
            piece.kind = draw.choice(["tertiary", "residential"])
        elif what == "join":
            for other in pieces:
                if other is not piece and other.road == piece.road and other.first == piece.last:
                    piece.last = other.last
                    pieces.remove(other)
                    break
        self.log.append(what)

    def run(self) -> dict[int, Number]:
        """What a numbering run does, in the same order. Returns the new numbers."""
        lines = join_named(chain_ways(self.ways()))
        found = match(lines, list(self.streets.values()), REACH_M)
        parts = [(LineString(part), index) for index, line in enumerate(lines) for part in line.parts]
        tree = STRtree([part for part, _ in parts])
        attached: dict[int, list[Located]] = {}
        past_end, waiting = set(), set()
        for house, (_, _, _, at) in enumerate(self.houses):
            if house in self.numbers:
                continue
            near = tree.query_nearest(at, max_distance=REACH_M)
            if not len(near):
                continue
            index = min(parts[int(i)][1] for i in near)
            try:
                where = locate(str(house), (at.x, at.y), lines[index].backbone)
            except NumberingError:
                continue
            distance = found.distance(index, (at.x, at.y), where.chainage_m, where.side)
            if distance is None:
                self.counts["waiting"] += 1
                waiting.add(index)
                continue
            attached.setdefault(index, []).append(Located(str(house), distance, where.side))
            if not 0 < where.chainage_m < lines[index].length_m:
                past_end.add(house)
        for index in waiting - found.fits.keys():  # no new street begins where a house waits
            self.counts["waiting"] += len(attached.pop(index, []))
        new: dict[int, Number] = {}
        of_way = {way: index for index, line in enumerate(lines) for way in line.all_ways}
        for index, (street, _) in found.fits.items():
            old = self.streets[street]
            cut_off = [way for way in old.ways if of_way.get(way, index) != index and of_way[way] not in found.fits]
            self.streets[street] = Stored(street, (*lines[index].all_ways, *cut_off), old.start, old.houses)
        road_of = {piece.id: piece.road for piece in self.pieces}
        for index, located in attached.items():
            on = {road_of[way] for way in lines[index].all_ways}
            if index in found.fits:
                street = found.fits[index][0]
                existing = [Assignment(f"stored:{h}", *n.label, n.drawn_side, n.distance_m)
                            for h, n in self.numbers.items() if n.street == street]
                given, _ = assign_later(existing, located)
                self.counts["numbers on stored streets"] += len(given)
            else:
                street = len(self.streets)
                self.streets[street] = Stored(street, tuple(lines[index].all_ways), lines[index].backbone[0], ())
                given = assign_numbers(located)
                self.counts["streets"] += 1
            for one in given:
                road, place, side, at = self.houses[int(one.property_id)]
                new[int(one.property_id)] = Number(road, place, side, street, (one.number, one.suffix), one.side,
                                                     one.chainage_m, on == {road}, int(one.property_id) in past_end)
                old = self.streets[street]
                self.streets[street] = Stored(street, old.ways, old.start,
                                              (*old.houses, House((at.x, at.y), one.side, one.chainage_m)))
        self.counts["numbers"] += len(new)
        return new

    def wrong(self, known: dict[int, Number], new: dict[int, Number]) -> list[str]:
        """Everything that is wrong with the new numbers."""
        found, everybody = [], known | new
        for house, mine in new.items():
            # The stretch of road where it stands has houses of one street: no other street begins there.
            # A house that was numbered past the end of its street says nothing, here and below: the road
            # that is drawn there later can be another street, with its own name.
            piece = next((p for p in self.pieces if p.road == mine.road
                          and p.first + TOLERANCE_M < mine.place < p.last - TOLERANCE_M), None)
            if piece and mine.on_own_road:
                there = {n.street for n in known.values() if n.road == piece.road and n.on_own_road and not n.past_end
                         and piece.first + TOLERANCE_M < n.place < piece.last - TOLERANCE_M}
                if there and mine.street not in there:
                    found.append(f"house {house}: on street {mine.street}, on a road with houses of {sorted(there)}")
            # A house whose own road is not drawn goes to the nearest one, and says nothing here.
            beside = sorted((n.place, n.street) for n in known.values()
                            if n.road == mine.road and n.on_own_road and not n.past_end)
            before = [street for place, street in beside if place < mine.place - TOLERANCE_M][-1:]
            behind = [street for place, street in beside if place > mine.place + TOLERANCE_M][:1]
            if before and before == behind and before[0] != mine.street:
                found.append(f"house {house}: on street {mine.street} between two houses of street {before[0]}")
            for other, its in everybody.items():
                if other == house or its.street != mine.street:
                    continue
                if its.label == mine.label:
                    found.append(f"houses {house} and {other}: the same number")
                if its.road != mine.road or not (its.on_own_road and mine.on_own_road):
                    continue
                apart = mine.place - its.place
                if (its.side == mine.side) != (its.drawn_side == mine.drawn_side):
                    found.append(f"houses {house} and {other}: sides")
                if abs(abs(mine.distance_m - its.distance_m) - abs(apart)) > 2 * REACH_M + TOLERANCE_M:  # past an end, all have its distance
                    found.append(f"houses {house} and {other}: {apart:.0f} m apart, numbered as if"
                                 f" {mine.distance_m - its.distance_m:.0f}")
                if its.side == mine.side and abs(apart) > TOLERANCE_M:
                    # Distances on one street all rise the same way. Houses past an end have the
                    # distance of that end, in whatever order they stand there.
                    if mine.past_end or its.past_end:
                        continue
                    for third in everybody.values():
                        if (third.street == mine.street and third.road == mine.road and third.on_own_road and not third.past_end
                                and abs(third.place - its.place) > 2 * TOLERANCE_M):
                            rises = (third.place - its.place) * apart
                            if rises * (third.distance_m - its.distance_m) * (mine.distance_m - its.distance_m) < 0:
                                found.append(f"houses {house} and {other}: order")
                                break
        return found


def play(seed: int, steps: int = 4) -> World:
    """One town over several extracts. Fills `world.log` with the first thing that is wrong."""
    world = World(seed)
    world.numbers |= world.run()
    for _ in range(world.draw.randrange(1, steps + 1)):
        for _ in range(world.draw.choice([1, 1, 2, 3])):
            world.change()
        world.add_houses(world.draw.choice([0, 2, 5]))
        known = dict(world.numbers)
        new = world.run()
        if problems := world.wrong(known, new):
            world.log.append("WRONG: " + "; ".join(problems[:3]))
            world.counts["wrong towns"] += 1
            break
        world.numbers |= new
        world.log.append(f"run: {len(new)} new")
    return world
