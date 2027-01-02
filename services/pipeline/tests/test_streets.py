"""Streets from OpenStreetMap ways: chains, joins by name, start, direction and type."""

from collections import Counter

from addressing.streets import (
    AVENUE, CLOSE, CRESCENT, EAST_TO_WEST, LANE_TYPE, NORTH_TO_SOUTH, ROAD, STREET, Way, bends,
    chain_ways, is_curved, is_street, join_named, orient, plain, same_name, street_type,
)


def way(way_id, points, kind="residential", name="", **tags):
    # In these tests a position in metres is also the OpenStreetMap node.
    points = tuple((float(x), float(y)) for x, y in points)
    return Way(way_id, kind, name, tags, points, points)


def streets_of(ways):
    found = join_named(chain_ways(ways))
    for street in found:
        orient(street)
    return sorted(found, key=lambda s: s.all_ways)


def use(ways):
    return Counter(node for w in ways for node in w.nodes)


def test_unnamed_ways_go_on_through_a_junction_when_they_are_straight():
    ways = [way(1, [(0, 0), (100, 0)]), way(2, [(100, 0), (200, 5)]),  # almost straight on
            way(3, [(100, 0), (100, 100)]), way(4, [(200, 5), (200, 100)])]  # side street, and a corner
    assert [s.ways for s in streets_of(ways)] == [[2, 1], [3], [4]]
    # A way is never cut, and a crossing in its middle does not end the street.
    crossing = [way(1, [(0, 0), (100, 0), (200, 0)]), way(2, [(100, -50), (100, 0), (100, 50)])]
    assert [s.ways for s in streets_of(crossing)] == [[1], [2]]


def test_the_straightest_pair_wins_at_a_fork():
    ways = [way(1, [(0, 0), (100, 0)]), way(2, [(100, 0), (200, 40)]), way(3, [(100, 0), (200, -10)])]
    assert [s.ways for s in streets_of(ways)] == [[2], [3, 1]]


def test_a_street_does_not_go_on_into_a_road_of_another_size_unless_the_name_says_so():
    ways = [way(1, [(0, 0), (100, 0)]), way(2, [(100, 0), (200, 0)], kind="primary")]
    assert [s.ways for s in streets_of(ways)] == [[1], [2]]
    named = [way(1, [(0, 0), (100, 0)], name="Rue 9.78"), way(2, [(100, 0), (200, 0)], "primary", "rue 9.78")]
    assert [s.ways for s in streets_of(named)] == [[2, 1]]
    # A name and no name are never one street, and two names neither.
    mixed = [way(1, [(0, 0), (100, 0)], name="Rue A"), way(2, [(100, 0), (200, 0)]),
             way(3, [(200, 0), (300, 0)], name="Rue B")]
    assert [s.ways for s in streets_of(mixed)] == [[1], [2], [3]]


def test_two_ways_with_one_name_are_joined_round_a_corner():
    ways = [way(1, [(0, 0), (100, 0)], name="Avenue Kadiogo"), way(2, [(100, 0), (100, 100)], name="Avenue Kadiogo"),
            way(3, [(100, 0), (200, 0)])]
    assert [s.ways for s in streets_of(ways)] == [[2, 1], [3]]


def test_roads_that_carry_no_address_are_left_out():
    assert not is_street(way(1, [(0, 0), (1, 0)], junction="roundabout"))
    assert not is_street(way(1, [(0, 0), (1, 0)], access="private"))
    assert not is_street(way(1, [(0, 0), (1, 0)], kind="service"))
    assert is_street(way(1, [(0, 0), (1, 0)], kind="service", service="alley"))
    assert not is_street(way(1, [(0, 0), (1, 0)], kind="trunk_link"))
    assert not is_street(way(1, [(0, 0), (1, 0)], kind="footway"))


def test_a_roundabout_does_not_cut_a_named_street_in_two():
    ways = [way(1, [(0, 0), (200, 0)], name="Avenue de la Liberté"),
            way(2, [(200, 0), (215, 15), (230, 0), (215, -15), (200, 0)], junction="roundabout"),
            way(3, [(230, 0), (500, 0)], name="Avenue de la Liberte")]
    (street,) = streets_of(ways)
    assert street.ways == [3, 1]  # from the east
    assert street.backbone[0] == (500.0, 0.0) and street.backbone[-1] == (0.0, 0.0)
    assert 495 < street.length_m < 505  # the gap is bridged, so distances go on counting
    assert street.direction == EAST_TO_WEST


def test_the_two_sides_of_a_divided_road_are_one_street():
    ways = [way(1, [(0, 0), (400, 0)], "trunk", "Boulevard", oneway="yes"),
            way(2, [(390, 14), (0, 14)], "trunk", "Boulevard", oneway="yes")]
    (street,) = streets_of(ways)
    assert street.ways == [1] and street.beside == [2] and len(street.parts) == 2
    assert street.length_m == 400  # the second side runs beside it and adds no length
    # A side that is longer lengthens the street by what sticks out.
    ways[1] = way(2, [(600, 14), (0, 14)], "trunk", "Boulevard", oneway="yes")
    (street,) = streets_of(ways)
    assert street.backbone[0] == (600.0, 14.0) and 595 < street.length_m < 605


def test_the_same_name_far_away_is_another_street():
    ways = [way(1, [(0, 0), (100, 0)], name="Rue 12.34"), way(2, [(500, 0), (600, 0)], name="Rue 12.34")]
    assert [s.ways for s in streets_of(ways)] == [[1], [2]]


def test_numbers_start_in_the_north_or_else_in_the_east():
    (north,) = streets_of([way(1, [(0, 0), (30, 100)])])
    assert north.backbone[0] == (30.0, 100.0) and north.direction == NORTH_TO_SOUTH
    (east,) = streets_of([way(1, [(0, 0), (100, 30)])])
    assert east.backbone[0] == (100.0, 30.0) and east.direction == EAST_TO_WEST
    (diagonal,) = streets_of([way(1, [(0, 0), (100, 100)])])
    assert diagonal.backbone[0] == (100.0, 100.0) and diagonal.direction == NORTH_TO_SOUTH


def test_a_ring_starts_in_the_north_and_goes_round_clockwise():
    for points in ([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)], [(0, 0), (0, 100), (100, 100), (100, 0), (0, 0)]):
        (ring,) = streets_of([way(1, points)])
        assert ring.closed and ring.backbone[0] == ring.backbone[-1] == (100.0, 100.0)
        assert ring.backbone[1] == (100.0, 0.0)  # south along the eastern side: clockwise
        assert street_type(ring, Counter()) == CRESCENT
    # A ring of several ways. A corner between two unnamed ways would end the street.
    import math
    circle = [(round(100 * math.sin(math.radians(a)), 3), round(100 * math.cos(math.radians(a)), 3))
              for a in range(0, 361, 10)]
    (ring,) = streets_of([way(1, circle[:19]), way(2, circle[18:])])
    assert ring.closed and sorted(ring.ways) == [1, 2]
    assert ring.backbone[0] == ring.backbone[-1] == (0.0, 100.0) and ring.backbone[1][0] > 0
    square = [way(1, [(0, 0), (100, 0), (100, 100)]), way(2, [(100, 100), (0, 100), (0, 0)])]
    assert [s.closed for s in streets_of(square)] == [False, False]


def test_types():
    grid = [way(1, [(0, 0), (150, 0), (300, 0)]), way(2, [(0, 100), (150, 100), (300, 100)]), way(3, [(0, 0), (0, 100)]),
            way(4, [(300, 0), (300, 100)]), way(5, [(150, 0), (150, 60)]),  # a dead end
            way(6, [(0, 100), (0, 400)], kind="tertiary"), way(7, [(300, 100), (300, 400)], kind="secondary"),
            way(8, [(0, 0), (-80, 0)], kind="pedestrian"), way(9, [(-80, 0), (-80, 100), (0, 100)], kind="pedestrian"),
            way(10, [(150, 100), (150, 700)])]  # a long road that simply ends
    found = {s.ways[0]: street_type(s, use(grid)) for s in streets_of(grid)}
    assert found[5] == CLOSE and found[6] == AVENUE and found[7] == ROAD and found[1] == STREET
    assert found[10] == STREET  # too long to be called a close
    assert found[8] == LANE_TYPE


def test_a_crescent_is_a_curve_not_a_corner():
    import math
    arc = [(round(100 * math.cos(math.radians(a)), 3), round(100 * math.sin(math.radians(a)), 3))
           for a in range(0, 181, 10)]
    corner = [(0, 0), (150, 0), (150, 150)]
    assert is_curved(arc) and not is_curved(corner) and not is_curved([(0, 0), (300, 0)])
    assert not is_curved([(0, 0), (50, 10), (100, -10), (150, 10), (200, -10), (250, 0)])  # it winds, it does not curve
    assert is_curved([(0, 0), (0, 100), (100, 100), (100, 0)])  # out and back round two corners
    assert max(abs(b) for b in bends(corner)) > 40
    roads = [way(1, arc), way(2, [(-200, 0), (-100, 0), (100, 0), (200, 0)])]
    found = {s.ways[0]: street_type(s, use(roads)) for s in streets_of(roads)}
    assert found[1] == CRESCENT


def test_names_are_compared_without_accents_or_capitals():
    assert plain("Avenue de la Liberté") == plain("avenue de la liberte") == "avenue de la liberte"
    assert plain("Rue 9.78") == "rue 9 78"


def test_two_spellings_of_one_name_are_one_name():
    for one, other in (("Rue Grénoble", "Rue de Grenoble"), ("8.28", "rue 8.28"), ("Av. de la Liberté", "Avenue Liberté"),
                       ("Hope Street", "hope st"), ("Rue de l'Église", "RUE EGLISE"), ("شارع النصر", " شارع النصر")):
        assert same_name(one) == same_name(other) != "", one
    for one, other in (("Avenue de la Liberté", "Rue de la Liberté"), ("Rue 8.28", "Rue 8.29"), ("Rue", "Avenue"),
                       ("Place du Marché", "Rue du Marché"), ("شارع النصر", "شارع الحرية")):
        assert same_name(one) != same_name(other), one


def test_a_street_written_in_two_ways_is_one_street():
    """Both are on the map of Gounghin, and each would have had a number 1."""
    for one, other in (("Rue Grénoble", "Rue de Grenoble"), ("8.28", "rue 8.28")):
        joined, = streets_of([way(1, [(0, 0), (200, 0)], name=one), way(2, [(200, 0), (200, -150)], name=other)])
        assert sorted(joined.all_ways) == [1, 2] and joined.name == one and joined.end_nodes  # one road, round a corner
        apart, = streets_of([way(1, [(0, 0), (200, 0)], name=one), way(2, [(260, 0), (360, 0)], name=other)])
        assert sorted(apart.all_ways) == [1, 2]
