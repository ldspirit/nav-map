"""How a stored street is found on a road that has changed. Coordinates are metres."""

import math
import random

import pytest
from shapely.geometry import LineString
from shapely.ops import substring

from addressing.alignment import Anchor, align
from addressing.numbering import LEFT, RIGHT, locate
from addressing.streets import NORTH_TO_SOUTH, StreetLine


def street(*line, closed=False) -> StreetLine:
    return StreetLine([1], "", list(line), [list(line)], closed, "local")


def houses(line, *places) -> list[Anchor]:
    """Houses as they were numbered on a line that began at its first point."""
    found = []
    for place in places:
        where = locate("", place, line)
        found.append(Anchor(place, where.side, where.chainage_m))
    return found


OLD = [(0, -100), (0, -400)]  # it ran south from y = -100: the east is on the left
WEST_EAST = [(x, y) for y in (-150, -250, -350) for x in (-12, 12)]


def place_on(changed: StreetLine, anchors, x, y, start=(0, -100)):
    lies = align(changed, start, NORTH_TO_SOUTH, anchors, 100)
    if lies is None:
        return None
    where = locate("", (x, y), changed.backbone)
    return lies.distance(where.chainage_m, where.side), where.side


@pytest.mark.parametrize("grown", [50, 250, 400, 2000])
def test_a_road_that_grows_at_its_start_is_not_turned_round(grown):
    for line in ([(0, -100 + grown), (0, -400)], [(0, -400), (0, -100 + grown)]):
        assert place_on(street(*line), houses(OLD, *WEST_EAST), -12, -60) == (pytest.approx(-40), RIGHT)
        assert place_on(street(*line), houses(OLD, *WEST_EAST), 12, -300) == (pytest.approx(200), LEFT)


def test_a_road_that_grows_at_its_end_keeps_its_start():
    assert place_on(street((0, -2400), (0, -100)), houses(OLD, *WEST_EAST), 12, -2000) == (pytest.approx(1900), LEFT)


def test_a_road_that_loses_its_first_part_is_still_measured_from_the_old_start():
    old = [(0, 500), (0, -500)]
    anchors = houses(old, *[(12, 450 - 100 * i) for i in range(10)])
    assert place_on(street((0, 0), (0, -500)), anchors, 12, -200, start=(0, 500)) == (pytest.approx(700), LEFT)
    assert place_on(street((0, -500), (0, 0)), anchors, -12, -200, start=(0, 500)) == (pytest.approx(700), RIGHT)


def test_a_road_that_closes_to_a_ring_keeps_its_start_and_its_sides():
    old = [(0, 0), (200, 0), (200, -200)]
    anchors = houses(old, (40, 12), (100, 12), (160, 12), (212, -60), (70, -12), (130, -12))
    for ring in ([(0, 0), (200, 0), (200, -200), (0, -200), (0, 0)], [(0, -200), (200, -200), (200, 0), (0, 0), (0, -200)]):
        for x, y, distance, side in ((130, 12, 130, LEFT), (100, -12, 100, RIGHT), (212, -90, 290, LEFT), (100, -212, 500, LEFT)):
            assert place_on(street(*ring, closed=True), anchors, x, y, start=(0, 0)) == (pytest.approx(distance), side)


def test_a_road_that_is_somewhere_else_now_gets_no_new_number():
    anchors = houses(OLD, *WEST_EAST)
    assert place_on(street((300, -100), (300, -400)), anchors, 310, -200) is None  # 300 m further east
    assert place_on(street((-200, -250), (200, -250)), anchors, 50, -240) is None  # across the old one
    assert place_on(street((0, 0), (300, 0)), [], 50, 10) is None  # nobody can say
    assert place_on(street((0, -400), (0, -100)), [], 12, -200) == (pytest.approx(100), LEFT)


def test_one_house_alone_does_not_say_where_a_street_lies():
    one, two = houses(OLD, (12, -300)), houses(OLD, (12, -300), (-12, -350))
    assert place_on(street((0, 100), (0, -400)), one, 12, -200) == (pytest.approx(100), LEFT)  # the start is still there
    assert place_on(street((3, -100), (0, -400)), one, 12, -200) == (pytest.approx(100, abs=1), LEFT)  # drawn a little differently
    assert place_on(street((0, -200), (0, -400)), one, 12, -250) is None  # the start is gone
    assert place_on(street((0, -200), (0, -400)), two, 12, -250) == (pytest.approx(150), LEFT)
    # The start is on the line, but the house says that it lies elsewhere.
    assert place_on(street((0, -100), (-100, -100), (-100, -200), (0, -200), (0, -400)), one, 12, -250) is None


def test_behind_a_detour_an_administrator_decides():
    old = [(0, 0), (1000, 0)]
    anchors = houses(old, *[(50 * i + 25, 12) for i in range(20)])
    detour = [(0, 0), (880, 0), (880, -60), (920, -60), (920, 0), (1000, 0)]  # 120 m longer, near the end
    assert place_on(street(*detour), anchors, 400, 12, start=(0, 0)) == (pytest.approx(400), LEFT)
    assert place_on(street(*detour), anchors, 960, 12, start=(0, 0)) == (None, LEFT)
    assert place_on(street(*detour), anchors, 960, -12, start=(0, 0)) == (None, RIGHT)  # no neighbour on its own side
    assert place_on(street(*detour), anchors, 400, -12, start=(0, 0)) == (pytest.approx(400), RIGHT)
    nearer = [(0, 0), (400, 0), (400, -60), (440, -60), (440, 0), (1000, 0)]  # more than every fifth house
    assert place_on(street(*nearer), anchors, 200, 12, start=(0, 0)) is None


def test_a_new_house_stays_between_its_neighbours_when_the_road_is_drawn_a_little_differently():
    old = [(0, 0), (500, 0)]
    anchors = houses(old, (100, 12), (106, 12), (200, 12), (300, 12), (400, 12))
    bent = [(0, 0), (50, 15), (103, 0), (500, 0)]  # about 4 m longer before the second house
    found, side = place_on(street(*bent), anchors, 104, 12, start=(0, 0))
    assert side == LEFT and 100 <= found < 106


def test_whatever_part_of_a_road_is_left_or_new_the_distance_is_the_true_one():
    """A long road of which one part was numbered and another part exists today."""
    draw = random.Random(7)
    found = given_up = 0
    for _ in range(400):
        heading, points = draw.uniform(0, 2 * math.pi), [(0.0, 0.0)]
        for _ in range(12):
            heading += draw.uniform(-0.4, 0.4)
            points.append((points[-1][0] + 150 * math.cos(heading), points[-1][1] + 150 * math.sin(heading)))
        whole = LineString(points)
        first, last = sorted(draw.sample(range(0, 1800, 100), 2))
        left, right = sorted(draw.sample(range(0, 1800, 100), 2))
        if min(last, right) - max(first, left) < 200:
            continue
        old = list(substring(whole, first, last).coords)

        def house(at):
            (x0, y0), (x1, y1) = (whole.interpolate(at + d).coords[0] for d in (-0.5, 0.5))
            sign, off = draw.choice((-1, 1)), draw.uniform(8, 25)
            x, y = whole.interpolate(at).coords[0]
            return x - (y1 - y0) * sign * off, y + (x1 - x0) * sign * off

        anchors = houses(old, *[house(draw.uniform(first + 1, last - 1)) for _ in range(int((last - first) / 25))])
        today = list(substring(whole, left, right).coords)
        changed = street(*(today if draw.random() < 0.5 else today[::-1]))
        lies = align(changed, old[0], NORTH_TO_SOUTH, anchors, 100)
        if lies is None:
            given_up += 1
            continue
        for _ in range(5):
            place = house(draw.uniform(left + 30, right - 30))
            truth, where = locate("", place, points), locate("", place, changed.backbone)
            distance = lies.distance(where.chainage_m, where.side)
            assert where.side == truth.side
            if distance is not None:
                found += 1
                assert distance == pytest.approx(truth.chainage_m - first, abs=10)
    assert found > 500 and given_up < 10
