"""Candidate compounds from hand-made blocks whose compounds are known."""

from shapely.geometry import LineString, box

from addressing.compounds import OVERSIZE, SPACING, WALLED, Rules, compare_with_walls, group

# Two blocks side by side, with a road all round each and one between them at x = 100.
ROADS = [LineString([(0, 0), (200, 0)]), LineString([(0, 80), (200, 80)]), LineString([(0, 0), (0, 80)]),
         LineString([(100, 0), (100, 80)]), LineString([(200, 0), (200, 80)])]


def house(x, y, width=8, depth=6):
    return box(x, y, x + width, y + depth)


def sets(candidates):
    return sorted(sorted(c.members) for c in candidates)


def test_buildings_close_together_in_one_block_are_one_candidate():
    shapes = [house(10, 10), house(18.5, 10),  # 0.5 m apart: one compound
              house(30, 10),  # 3.5 m further: another
              house(95.7, 40, width=4), house(100.3, 40, width=4)]  # 0.6 m apart, but the road is between them
    found = group(shapes, ROADS, [])
    assert sets(found) == [[0, 1], [2], [3], [4]]
    assert all(c.kind == SPACING for c in found)
    first = found[0]
    assert first.margin_m == 3.5 and first.confidence == 0.11
    assert first.area_m2 == 16.5 * 6


def test_a_wall_round_buildings_makes_them_one_and_keeps_the_neighbour_out():
    shapes = [house(10, 10), house(10, 30),  # 14 m apart, inside one wall
              house(18.4, 10)]  # 0.4 m from the first, outside the wall
    wall = LineString([(8, 8), (18.2, 8), (18.2, 38), (8, 38), (8, 8)])
    found = group(shapes, ROADS, [wall])
    assert sets(found) == [[0, 1], [2]]
    walled = found[0]
    assert walled.kind == WALLED and walled.confidence == 0.9
    assert found[1].kind == SPACING and found[1].margin_m == 0.4
    # Without the wall the spacing alone gets it wrong: that is why a wall counts for more.
    assert sets(group(shapes, ROADS, [])) == [[0, 2], [1]]
    # A wall round a whole school yard is not a compound.
    yard = LineString([(1, 1), (99, 1), (99, 79), (1, 79), (1, 1)])
    assert sets(group(shapes, ROADS, [yard])) == [[0, 2], [1]]


def test_a_wall_between_two_buildings_separates_them():
    shapes = [house(10, 10), house(18.6, 10)]
    assert sets(group(shapes, ROADS, [])) == [[0, 1]]
    assert sets(group(shapes, ROADS, [LineString([(18.3, 0), (18.3, 40)])])) == [[0], [1]]
    assert sets(group(shapes, ROADS, [LineString([(18.3, 30), (18.3, 40)])])) == [[0, 1]]  # the wall is elsewhere


def test_a_row_of_buildings_that_covers_too_much_is_held_back():
    row = [house(5 + 8.5 * i, 10, depth=25) for i in range(10)]  # 85 m of buildings, each 0.5 m from the next
    alone = house(50, 60)
    found = group(row + [alone], ROADS, [])
    assert sets(found) == [list(range(10)), [10]]
    assert found[0].kind == OVERSIZE and found[0].confidence == 0.02
    assert found[1].margin_m == 12.0 and found[1].confidence == 0.48  # nothing within 12 m
    rules = Rules()
    threshold = 0.05
    assert [c.kind for c in found if c.confidence >= threshold] == [SPACING]
    assert rules.confidence(SPACING, 7.9) == 0.11 and rules.confidence(SPACING, 8.0) == 0.20
    assert rules.confidence(SPACING, 9.9) == 0.20 and rules.confidence(SPACING, 10.0) == 0.48


def test_buildings_outside_every_block_are_still_grouped():
    shapes = [house(300, 300), house(308.5, 300), house(400, 300)]
    assert sets(group(shapes, ROADS, [])) == [[0, 1], [2]]
    assert group([], ROADS, []) == []
    assert sets(group(shapes, [], [])) == [[0, 1], [2]]


def test_properties_that_exist_are_never_regrouped():
    shapes = [house(10, 10), house(18.5, 10), house(27, 10), house(60, 10), house(68.5, 10)]
    # The first two are already two different properties, although they are close together.
    found = group(shapes, ROADS, [], owner=["P1", "P2", None, None, None])
    assert sets(found) == [[2], [3, 4]]
    assert found[0].joins == "P2"  # the new building beside P2 is added to it
    assert found[1].joins is None  # a new candidate
    # Between two properties, the nearer one takes it.
    between = group([house(10, 10), house(18.3, 10), house(27, 10)], ROADS, [], owner=["P1", None, "P2"])
    assert [c.joins for c in between] == ["P1"]
    # Nothing new: nothing to do.
    assert group(shapes[:2], ROADS, [], owner=["P1", "P2"]) == []


def test_later_buildings_join_only_while_the_whole_is_small_enough():
    row = [house(18.5 + 8.5 * i, 10, 8, 25) for i in range(20)]  # roofs that touch, 170 m long
    (held,) = group([house(10, 10), *row], [], [], owner=["P1", *[None] * 20])
    assert held.joins is None and held.kind == OVERSIZE and held.confidence == 0.02
    # Two groups that fit one by one, but not both.
    near, far = [house(18.5 + 8.5 * i, 10, 8, 40) for i in range(3)], [house(1.5 - 8.5 * i, 10, 8, 40) for i in range(3)]
    found = group([house(10, 10), *near, *far], [], [], owner=["P1", *[None] * 6])
    assert [c.joins for c in found] == ["P1", None] and found[1].kind == OVERSIZE
    # Inside one wall they are one compound, whatever their size.
    wall = LineString([(5, 5), (62, 5), (62, 52), (5, 52), (5, 5)])
    far_apart = [house(10, 10, 8, 35), house(50, 10, 8, 35)]  # 48 m by 35 m together
    assert [c.joins for c in group(far_apart, [], [wall], owner=["P1", None])] == ["P1"]
    assert [c.joins for c in group(far_apart, [], [], owner=["P1", None])] == [None]
    # A wall between two buildings that nearly touch keeps a later one out.
    wall = LineString([(18.25, 0), (18.25, 40)])
    assert [c.joins for c in group([house(10, 10), house(18.5, 10)], [], [wall], owner=["P1", None])] == [None]


def test_the_result_does_not_depend_on_chance():
    shapes = [house(10 + 9 * (i % 9), 10 + 9 * (i // 9), 8, 8) for i in range(36)]
    assert group(shapes, ROADS, []) == group(shapes, ROADS, [])
    # A new building that touches two properties: their random ids do not decide.
    between = [house(10, 10), house(18, 10), house(26, 10)]
    for first, second in (("a", "b"), ("b", "a")):
        assert [c.joins for c in group(between, [], [], owner=[first, None, second])] == [first]


def test_grouping_is_measured_against_walled_compounds():
    # Three walled compounds: one found exactly, one split in two, one merged with its neighbour.
    shapes = [house(10, 10), house(18.5, 10),  # compound 1: two buildings close together
              house(10, 40), house(10, 60),  # compound 2: two buildings 14 m apart
              house(60, 10), house(68.4, 10)]  # compound 3 and a neighbour 0.4 m away
    walls = [LineString([(8, 8), (28, 8), (28, 20), (8, 20), (8, 8)]),
             LineString([(8, 38), (28, 38), (28, 68), (8, 68), (8, 38)]),
             LineString([(58, 8), (68.2, 8), (68.2, 20), (58, 20), (58, 8)])]
    result = compare_with_walls(shapes, ROADS, walls)
    assert (result.compounds, result.exact, result.split, result.merged) == (3, 1, 1, 1)
    assert sum(row[1] for row in result.by_margin) == 4 and sum(row[2] for row in result.by_margin) == 1
