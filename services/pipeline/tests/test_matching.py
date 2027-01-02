"""How a stored street is found on a road that has changed, and which new houses wait for an
administrator. Coordinates are metres."""

import os
from collections import Counter

import pytest

from addressing.matching import CUT, DOES_NOT_FIT, House, NO_ROAD, SHARED_ROAD, Stored, fit, match
from addressing.numbering import LEFT, RIGHT, locate
from addressing.streets import StreetLine, orient
from road_changes import play

REACH = 50


def road(way, *line, closed=False, name="") -> StreetLine:
    ways = [way] if isinstance(way, int) else list(way)
    return StreetLine(ways, name, list(line), [list(line)], closed, "local")


def street(line, *places, id="street", ways=(1,)) -> Stored:
    """A street with houses at these places, numbered on a line that began at its first point."""
    found = [(place, locate("", place, line)) for place in places]
    return Stored(id, tuple(ways), line[0], tuple(House(at, where.side, where.chainage_m) for at, where in found))


def put(lines, stored, x, y, index=0):
    """Distance and side of a new house on a line, or None when it waits."""
    found = match(lines, stored, REACH)
    where = locate("", (x, y), lines[index].backbone)
    distance = found.distance(index, (x, y), where.chainage_m, where.side)
    return None if distance is None else (pytest.approx(distance), where.side)


OLD = [(0, -100), (0, -400)]  # it ran south from y = -100: the east is on the left
WEST_EAST = [(x, y) for y in (-150, -250, -350) for x in (-12, 12)]
ROW = [(0, 0), (1000, 0)]
TWENTY = [(50 * i + 25, 12) for i in range(20)]


@pytest.mark.parametrize("grown", [50, 250, 400, 2000])
def test_a_road_that_grows_at_its_start_is_not_turned_round(grown):
    for line in ([(0, -100 + grown), (0, -400)], [(0, -400), (0, -100 + grown)]):
        assert put([road(1, *line)], [street(OLD, *WEST_EAST)], -12, -60) == (-40, RIGHT)
        assert put([road(1, *line)], [street(OLD, *WEST_EAST)], 12, -300) == (200, LEFT)


def test_a_road_that_grows_at_its_end_keeps_its_start():
    assert put([road(1, (0, -2400), (0, -100))], [street(OLD, *WEST_EAST)], 12, -2000) == (1900, LEFT)
    # Also when its last house stood beyond the old end, and was measured there.
    beyond = street(OLD, *WEST_EAST, (12, -430))
    assert beyond.houses[-1].distance_m == 300
    assert put([road(1, (0, -900), (0, -100))], [beyond], 12, -800) == (700, LEFT)


def test_a_road_that_closes_to_a_ring_keeps_its_start_and_its_sides():
    old = street([(0, 0), (200, 0), (200, -200)], (40, 12), (100, 12), (160, 12), (212, -60), (70, -12), (130, -12))
    for ring in ([(0, 0), (200, 0), (200, -200), (0, -200), (0, 0)], [(0, -200), (200, -200), (200, 0), (0, 0), (0, -200)]):
        for x, y, distance, side in ((130, 12, 130, LEFT), (100, -12, 100, RIGHT), (212, -90, 290, LEFT), (100, -212, 500, LEFT)):
            assert put([road(1, *ring, closed=True)], [old], x, y) == (distance, side)


def test_a_road_that_is_somewhere_else_now_gets_no_new_number():
    old = street(OLD, *WEST_EAST)
    for line, x, y in (([(300, -100), (300, -400)], 310, -200),  # 300 m further east
                       ([(-200, -250), (200, -250)], 50, -240)):  # across the old one
        lines = [road(1, *line)]
        assert put(lines, [old], x, y) is None
        assert match(lines, [old], REACH).troubles == {"street": DOES_NOT_FIT}


def test_one_house_alone_does_not_say_where_a_street_lies():
    one, two = street(OLD, (12, -300)), street(OLD, (12, -300), (-12, -350))
    assert put([road(1, (0, 100), (0, -400))], [one], 12, -200) == (100, LEFT)  # the start is still on the road
    assert put([road(1, (3, -100), (0, -400))], [one], 12, -200) is not None  # drawn a little differently
    assert put([road(1, (0, -200), (0, -400))], [one], 12, -250) is None  # the start is gone
    assert put([road(1, (0, -200), (0, -400))], [two], 12, -250) == (150, LEFT)
    # The start is on the line, but the house says that it lies elsewhere.
    assert put([road(1, (0, -100), (-100, -100), (-100, -200), (0, -200), (0, -400))], [one], 12, -250) is None
    # Two houses at one place fit in both directions.
    close = street(OLD, (12, -300), (-12, -310))
    assert put([road(1, (0, -200), (0, -400))], [close], 12, -250) is None


def test_every_numbered_house_counts_and_not_only_the_ones_near_the_line():
    # The road is missing. A side road with its way number passes two of its eleven houses.
    old = street(ROW, *[(x, 10) for x in range(100, 1000, 100)], (460, 10), (520, 10))
    lines = [road(1, (450, -25), (530, -25))]
    assert put(lines, [old], 490, -10) is None and match(lines, [old], REACH).troubles == {"street": DOES_NOT_FIT}


def test_the_part_of_a_cut_street_does_not_become_a_street():
    old = street(ROW, *TWENTY)
    for short, long in ((1, 2), (2, 1)):  # either part may have kept the way number
        lines = [road(short, (900, 0), (1000, 0)), road(long, (0, 0), (900, 0))]
        found = match(lines, [old], REACH)
        assert list(found.fits) in ([1], []) and found.troubles  # only the part with most of its houses
        assert put(lines, [old], 950, -12) is None  # the other part waits
        assert put(lines, [old], 450, -12, index=1) in ((450, RIGHT), None)
    lines = [road(1, (0, 0), (900, 0)), road(2, (900, 0), (1000, 0))]
    assert put(lines, [old], 450, -12) == (450, RIGHT) and put(lines, [old], 950, -12, index=1) is None
    assert match(lines, [old], REACH).troubles == {"street": CUT}
    # Also a part with a way number of the street on which no house stands yet.
    halves = street(ROW, *TWENTY[:10], ways=(1, 2))
    lines = [road(1, (0, 0), (500, 0)), road(2, (500, 0), (1000, 0))]
    assert put(lines, [halves], 700, 12, index=1) is None and put(lines, [halves], 300, -12) == (300, RIGHT)
    # And a part with a new number when the last house stands just behind the cut: it still agrees.
    last = street(ROW, *TWENTY[:18], (906, 12))
    lines = [road(1, (0, 0), (900, 0)), road(2, (900, 0), (1000, 0))]
    assert put(lines, [last], 950, 12, index=1) is None and put(lines, [last], 300, -12) == (300, RIGHT)
    # A piece in the middle on which no house stands belongs to it as well: it joins the others.
    gap = street(ROW, *[(x, 12) for x in (50, 100, 150, 200, 250, 300, 350, 400, 950)])
    lines = [road(1, (0, 0), (500, 0)), road(7, (500, 0), (800, 0)), road(8, (800, 0), (1000, 0))]
    assert put(lines, [gap], 650, 12, index=1) is None and put(lines, [gap], 900, 12, index=2) is None


def test_a_missing_road_may_have_bent_as_far_as_its_length_allows():
    # Only the corner of the street is drawn, with a new number. Its houses are 636 m apart in a
    # straight line, 900 m along the road, and the corner is 318 m from that line.
    bent = street([(0, 0), (500, 0), (500, -500)], (50, 12), (512, -450))
    corner = road(7, (400, 0), (500, 0), (500, -100))
    assert put([corner], [bent], 512, 10) is None and put([corner], [bent], 440, -12) is None
    # A street as long as the straight line between its houses did not run there.
    straight = street([(0, 0), (500, -500)], (50, -38), (460, -448))
    assert put([corner], [straight], 512, 10) is not None


def test_between_a_bent_missing_road_and_another_street_only_the_nearest_houses_are_numbered():
    # The roads are 42 m apart. Both houses are 290 m from the straight line between the houses of
    # the missing street, but its length allows that it ran right there.
    bent = street([(0, 0), (500, 0), (500, -500)], (50, 12), (512, -450))
    other = street([(0, 42), (1000, 42)], (100, 54), (400, 54), (900, 54), id="other", ways=(2,))
    lines = [road(2, (0, 42), (1000, 42))]
    assert put(lines, [other], 450, 18) is not None
    assert put(lines, [bent, other], 450, 18) is None and put(lines, [bent, other], 450, 32) is not None


def test_a_piece_between_two_parts_waits_however_the_road_bends():
    line = [(0, 0), (500, 0), (500, -500), (1200, -500)]
    old = street(line, *[(x, 12) for x in range(50, 450, 50)], (1100, -488))
    lines = [road(1, (0, 0), (500, 0)), road(7, (500, 0), (500, -500)), road(8, (500, -500), (1200, -500))]
    assert put(lines, [old], 512, -450, index=1) is None  # 300 m from the nearest numbered house
    assert put(lines, [old], 1000, -488, index=2) is None
    # Behind the last house nothing says how far the street went. A road that goes on there waits too.
    short = street(ROW, *[(x, 12) for x in range(50, 720, 50)])
    lines = [road(1, (0, 0), (600, 0)), road(7, (600, 0), (750, 0)), road(8, (750, 0), (1000, 0)), road(9, (900, 400), (1000, 400))]
    assert put(lines, [short], 900, 12, index=2) is None and put(lines, [short], 950, 412, index=3) is not None
    assert put([*lines, road(9, (1200, -900), (1200, -1300))], [old], 1212, -1100, index=3) is not None  # not connected


def test_the_gap_between_two_parts_with_one_name_is_no_new_street():
    # A bridge without the name, 30 m long, was there from the start, and nobody lived at it.
    whole = street(ROW, *[(x, 12) for x in (100, 300, 600, 900)])
    named = StreetLine([1, 2], "Rue Neuve", list(ROW), [[(0, 0), (450, 0)], [(480, 0), (1000, 0)]], False, "local")
    assert put([named, road(7, (450, 0), (480, 0))], [whole], 465, 12, index=1) is None


def test_a_new_side_road_becomes_a_street_of_its_own():
    old = street(ROW, *TWENTY)
    lines = [road(1, *ROW), road(2, (500, 0), (500, -300))]
    assert put(lines, [old], 512, -200, index=1) == (200, LEFT)
    assert match(lines, [old], REACH).troubles == {}


def test_nothing_waits_while_nothing_has_changed():
    # The last house stands past the end of its street, a little nearer to the main road there.
    side, main = road(1, (0, 0), (300, 0)), road(2, (320, -900), (320, 900))
    old = street([(0, 0), (300, 0)], (100, 12), (200, -12), (311, 5))
    assert old.houses[-1].distance_m == 300
    found = match([side, main], [old], REACH)
    assert not found.troubles and not found.waiting and found.distance(1, (332, 400), 500, LEFT) == 500


def test_the_other_half_of_a_divided_road_is_no_new_street():
    old = street(ROW, *[(x, 30) for x in range(50, 1000, 100)])
    lines = [road(1, *ROW), road(2, (0, 20), (1000, 20))]  # nearer to the houses, and along all of them
    assert put(lines, [old], 480, 30, index=1) is None


def test_two_streets_on_one_road_wait():
    west, east = street([(0, 0), (400, 0)], *TWENTY[:8], id="west"), street([(400, 0), (1000, 0)], *TWENTY[8:], id="east", ways=(2,))
    lines = [road((1, 2), *ROW)]
    assert match(lines, [west, east], REACH).troubles.keys() == {"west", "east"}
    assert put(lines, [west, east], 100, -12) is None and put(lines, [west, east], 900, -12) is None
    twins = [street(ROW, *TWENTY[::2], id="one"), street(ROW, *TWENTY[1::2], id="two")]
    assert match([road(1, *ROW)], twins, REACH).troubles == {"one": SHARED_ROAD, "two": SHARED_ROAD}


def test_nobody_is_numbered_where_a_road_is_missing():
    old, parallel = street(ROW, *[(x, 12) for x in (100, 400, 900)]), street([(0, -60), (1000, -60)], (500, -70), (200, -50), id="p", ways=(2,))
    lines = [road(2, (0, -60), (1000, -60))]
    assert match(lines, [old, parallel], REACH).troubles == {"street": NO_ROAD}
    assert put(lines, [old, parallel], 650, -14) is None  # between two houses of the missing road, far from both
    assert put(lines, [old, parallel], 650, -70) == (650, RIGHT) and put(lines, [old, parallel], 650, -75) is None
    near = street([(0, 30), (1000, 30)], (200, 42), (500, 42), (800, 42), id="near", ways=(3,))
    assert put([road(3, (0, 30), (1000, 30))], [near], 650, 20) is not None  # 10 m from its own street,
    assert put([road(3, (0, 30), (1000, 30))], [old, near], 650, 20) is None  # but 20 m from the missing one


def test_beyond_an_end_that_is_missing_an_administrator_decides():
    old = street(ROW, *TWENTY)
    lines = [road(1, (40, 0), (960, 0))]
    assert put(lines, [old], 300, -12) == (300, RIGHT)
    assert put(lines, [old], 10, -12) is None and put(lines, [old], 990, -12) is None
    assert put([road(1, *ROW)], [old], 1020, -12) == (1000, RIGHT)  # a street may have houses past its end
    # Nothing but the missing start itself says that a house there has no road.
    inner = street(ROW, *[(x, 12) for x in range(100, 950, 50)])
    assert put(lines, [inner], 10, -12) is None and put(lines, [inner], 60, -12) == (60, RIGHT)


def test_the_houses_before_and_behind_a_new_one_must_be_of_its_street():
    """Each check alone, without the one that looks for missing roads."""
    old = street(ROW, *TWENTY)
    detour = road(1, (0, 0), (880, 0), (880, -60), (920, -60), (920, 0), (1000, 0))
    orient(detour)
    lies = fit(detour, old.start, old.houses, 2 * REACH)
    assert [round(house.distance_m) for house in lies.astray] == [925, 975]
    assert lies.distance(400, RIGHT) == 400 and lies.distance(1060, RIGHT) is None and lies.distance(1119, RIGHT) is None
    # The road of another street belongs to this one now. Its first house is 200 m behind the last one here.
    west = street([(0, 0), (500, 0)], *TWENTY[:8], id="west")
    east = street([(1000, 0), (500, 0)], (700, 12), (900, 12), id="east", ways=(2,))
    lines = [road(1, *ROW)]
    assert put(lines, [west, east], 560, 12) is None and put(lines, [west, east], 300, -12) == (300, RIGHT)


def test_behind_a_detour_an_administrator_decides():
    old = street(ROW, *TWENTY)
    detour = [road(1, (0, 0), (880, 0), (880, -60), (920, -60), (920, 0), (1000, 0))]  # 120 m longer, near the end
    assert put(detour, [old], 400, 12) == (400, LEFT) and put(detour, [old], 400, -12) == (400, RIGHT)
    assert put(detour, [old], 960, 12) is None and put(detour, [old], 960, -12) is None
    nearer = [road(1, (0, 0), (400, 0), (400, -60), (440, -60), (440, 0), (1000, 0))]  # more than every fifth house
    assert put(nearer, [old], 200, 12) is None


def test_distances_that_differ_by_more_than_ten_metres_are_not_the_same():
    for longer, waits in ((8, False), (25, True)):  # a bend in the middle makes the road longer
        found = put([road(1, (0, 0), (500, 0), (500, -longer / 2), (500, 0), (1000, 0))], [street(ROW, *TWENTY)], 300, 12)
        assert (found is None) == waits


def test_a_new_house_stays_between_its_neighbours_when_the_road_is_drawn_a_little_differently():
    old = street([(0, 0), (500, 0)], (100, 12), (106, 12), (200, 12), (300, 12), (400, 12))
    bent = [road(1, (0, 0), (50, 20), (103, 0), (500, 0))]  # about 7 m longer before the second house
    where = locate("", (104, 12), match(bent, [old], REACH).fits[0][1].backbone)
    found = match(bent, [old], REACH).distance(0, (104, 12), where.chainage_m, where.side)
    assert where.side == LEFT and where.chainage_m > 106 and 100 <= found < 106


def test_whatever_happens_to_the_roads_no_later_house_gets_a_wrong_number():
    """Random towns in which it is known where every house really stands: see road_changes.py."""
    counts, wrong = Counter(), []
    for seed in range(int(os.environ.get("NAVMAP_ROAD_CHANGES", "1500"))):
        town = play(seed)
        counts += town.counts
        if town.counts["wrong towns"]:
            wrong.append((seed, town.log))
    assert wrong == []
    assert counts["numbers on stored streets"] > 2000 and counts["waiting"] > 2000
