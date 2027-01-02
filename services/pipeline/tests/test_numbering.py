import random

import pytest

from addressing.numbering import (
    LEFT,
    RIGHT,
    Assignment,
    Located,
    NumberingError,
    assign_infill,
    assign_later,
    assign_numbers,
    locate,
)


def labels(assignments):
    return {a.property_id: a.label for a in assignments}


def test_first_properties_get_one_and_two():
    out = assign_numbers([Located("a", 5, LEFT), Located("b", 6, RIGHT)])
    assert labels(out) == {"a": "1", "b": "2"}


def test_sides_use_odd_and_even():
    props = [Located(f"L{i}", 10 * i, LEFT) for i in range(5)]
    props += [Located(f"R{i}", 10 * i + 1, RIGHT) for i in range(5)]
    out = assign_numbers(props)
    for a in out:
        assert a.number % 2 == (1 if a.side == LEFT else 0)


def test_architecture_example_left_one_right_six_gives_five():
    # Left has reached 1 and right has reached 6; the next left property gets 5, not 3.
    props = [
        Located("L1", 0, LEFT),
        Located("R1", 10, RIGHT),
        Located("R2", 20, RIGHT),
        Located("R3", 30, RIGHT),
        Located("L2", 40, LEFT),
    ]
    assert labels(assign_numbers(props)) == {"L1": "1", "R1": "2", "R2": "4", "R3": "6", "L2": "5"}


def test_numbers_rise_with_distance_on_each_side_and_are_unique():
    rng = random.Random(7)
    props = [
        Located(f"p{i}", rng.uniform(0, 2000), rng.choice([LEFT, RIGHT])) for i in range(500)
    ]
    out = assign_numbers(props)
    assert len({a.number for a in out}) == len(out)
    for side in (LEFT, RIGHT):
        on_side = sorted((a for a in out if a.side == side), key=lambda a: a.chainage_m)
        numbers = [a.number for a in on_side]
        assert numbers == sorted(numbers)


def test_facing_properties_have_neighbouring_numbers():
    # A fully built street with one property every 20 m on both sides.
    props = []
    for i in range(50):
        props.append(Located(f"L{i}", 20 * i, LEFT))
        props.append(Located(f"R{i}", 20 * i + 0.5, RIGHT))
    out = {a.property_id: a.number for a in assign_numbers(props)}
    for i in range(50):
        assert abs(out[f"L{i}"] - out[f"R{i}"]) == 1


def test_one_sided_street_does_not_drift_from_the_other_side():
    # Ten properties on the right, then one on the left at the far end.
    props = [Located(f"R{i}", 10 * i, RIGHT) for i in range(10)]
    props.append(Located("L", 95, LEFT))
    out = {a.property_id: a.number for a in assign_numbers(props)}
    assert out["R9"] == 20
    assert out["L"] == 19


def test_result_does_not_depend_on_input_order():
    rng = random.Random(3)
    props = [Located(f"p{i}", rng.uniform(0, 500), rng.choice([LEFT, RIGHT])) for i in range(80)]
    shuffled = props[:]
    rng.shuffle(shuffled)
    assert labels(assign_numbers(props)) == labels(assign_numbers(shuffled))


def test_duplicate_property_is_rejected():
    with pytest.raises(NumberingError):
        assign_numbers([Located("a", 1, LEFT), Located("a", 2, LEFT)])


def test_infill_takes_suffix_from_lower_neighbour_and_changes_nothing():
    existing = assign_numbers([Located("a", 0, LEFT), Located("b", 50, LEFT), Located("c", 100, LEFT)])
    before = labels(existing)
    first = assign_infill(existing, Located("n1", 60, LEFT))
    assert first.label == "3A"
    second = assign_infill(existing + [first], Located("n2", 70, LEFT))
    assert second.label == "3B"
    assert labels(existing) == before


def test_infill_before_the_first_property_needs_an_administrator():
    existing = assign_numbers([Located("a", 30, LEFT)])
    with pytest.raises(NumberingError):
        assign_infill(existing, Located("n", 5, LEFT))


def test_infill_uses_only_the_same_side():
    # ADR 0013 changed this result: past the last number of its side, a property takes the
    # next number instead of a letter. It was "2A".
    existing = assign_numbers([Located("a", 0, LEFT), Located("b", 10, RIGHT)])
    out = assign_infill(existing, Located("n", 20, RIGHT))
    assert out.label == "4"


def test_locate_straight_street():
    line = [(0.0, 0.0), (100.0, 0.0)]  # heading east
    north = locate("n", (40.0, 12.0), line)
    south = locate("s", (40.0, -12.0), line)
    assert north.side == LEFT and south.side == RIGHT
    assert north.chainage_m == pytest.approx(40.0)
    assert north.offset_m == pytest.approx(12.0)


def test_locate_follows_a_bend():
    line = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)]  # east, then north
    p = locate("p", (90.0, 50.0), line)  # west of the northbound leg
    assert p.side == LEFT
    assert p.chainage_m == pytest.approx(150.0)


def test_locate_on_the_centre_line_is_an_error():
    with pytest.raises(NumberingError):
        locate("p", (50.0, 0.0), [(0.0, 0.0), (100.0, 0.0)])


def test_locate_then_number_end_to_end():
    line = [(0.0, 0.0), (200.0, 0.0)]
    points = {"a": (10, 8), "b": (12, -8), "c": (60, 9), "d": (150, -7)}
    located = [locate(pid, pt, line) for pid, pt in points.items()]
    assert labels(assign_numbers(located)) == {"a": "1", "b": "2", "c": "3", "d": "4"}


def test_assignment_label():
    assert Assignment("x", 5, "A").label == "5A"


# Later properties: the cases decided in ADR 0013.

def street(*properties):
    return assign_numbers([Located(*p) for p in properties])


def test_past_the_last_number_takes_the_next_number_in_step_with_the_other_side():
    # Left side ends early, right side goes on to 12.
    existing = street(("l1", 0, LEFT), ("l2", 20, LEFT), *[(f"r{i}", 20 * i + 1, RIGHT) for i in range(6)])
    assert labels(existing)["r5"] == "12" and labels(existing)["l2"] == "3"
    # Facing number 8 (at 61 m): 7, as the first walk would have given, not 3A and not 13.
    assert assign_infill(existing, Located("n", 70, LEFT)).label == "7"
    # Past both sides: the next numbers.
    assert assign_infill(existing, Located("n", 200, LEFT)).label == "11"
    assert assign_infill(existing, Located("n", 200, RIGHT)).label == "14"


def test_a_side_without_numbers_gets_numbers_not_letters():
    existing = street(("r1", 0, RIGHT), ("r2", 20, RIGHT), ("r3", 40, RIGHT))
    assert assign_infill(existing, Located("n", 30, LEFT)).label == "3"
    assert assign_infill(existing, Located("n", 0, LEFT)).label == "1"
    assert assign_infill([], Located("n", 5, RIGHT)).label == "2"


def test_before_the_first_number_takes_a_lower_number_when_one_is_free():
    # The left side starts at 9, far along the street, because the right side came first.
    existing = street(*[(f"r{i}", 20 * i, RIGHT) for i in range(5)], ("l", 90, LEFT))
    assert labels(existing)["l"] == "9"
    assert assign_infill(existing, Located("n", 30, LEFT)).label == "3"  # faces 4
    assert assign_infill(existing, Located("n", 85, LEFT)).label == "7"  # the walk gives 9: one lower
    assert assign_infill(existing, Located("n", 0, LEFT)).label == "1"


def test_before_number_one_or_two_is_left_to_an_administrator():
    existing = street(("l", 30, LEFT), ("r", 31, RIGHT))
    for side in (LEFT, RIGHT):
        with pytest.raises(NumberingError) as caught:
            assign_infill(existing, Located("n", 5, side))
        assert caught.value.task == "number_before_first"


def test_between_a_number_and_its_letter_takes_the_next_letter():
    existing = street(("a", 0, LEFT), ("b", 50, LEFT), ("c", 100, LEFT))
    a = assign_infill(existing, Located("n1", 80, LEFT))
    b = assign_infill(existing + [a], Located("n2", 60, LEFT))  # between 3 and 3A
    c = assign_infill(existing + [a, b], Located("n3", 90, LEFT))  # between 3A and 5
    assert (a.label, b.label, c.label) == ("3A", "3B", "3C")


def test_letters_used_up_is_left_to_an_administrator():
    existing = street(("a", 0, LEFT), ("b", 100, LEFT))
    for i in range(26):
        existing.append(assign_infill(existing, Located(f"n{i}", 10 + i, LEFT)))
    assert existing[-1].label == "1Z"
    with pytest.raises(NumberingError) as caught:
        assign_infill(existing, Located("late", 50, LEFT))
    assert caught.value.task == "suffixes_used_up"


def test_a_number_of_the_government_is_never_given_again_whatever_its_side():
    # A withdrawn government number, 5, on the side of the even ones.
    existing = street(("l1", 0, LEFT), ("l2", 20, LEFT), ("r1", 21, RIGHT)) + [Assignment("g", 5, "", RIGHT, 60)]
    assert labels(existing) == {"l1": "1", "l2": "3", "r1": "2", "g": "5"}
    assert assign_infill(existing, Located("n", 40, LEFT)).label == "7"  # 5 is taken, across the street
    assert assign_infill(existing, Located("n", 80, RIGHT)).label == "6"
    with pytest.raises(NumberingError) as caught:  # 5A would be an odd number on the even side
        assign_infill(existing + [Assignment("r2", 8, "", RIGHT, 90)], Located("n", 70, RIGHT))
    assert caught.value.task == "numbering_problem"
    # Before the first number, downwards.
    low = [Assignment("g", 7, "", RIGHT, 30), Assignment("l", 9, "", LEFT, 50), Assignment("x", 6, "", LEFT, 90)]
    assert assign_infill([low[1], low[0]], Located("n", 49, LEFT)).label == "5"
    assert assign_infill([low[0]], Located("n", 10, RIGHT)).label == "2"


def test_several_later_properties_keep_their_own_numbers_where_possible():
    existing = street(*[(f"r{i}", 20 * i, RIGHT) for i in range(5)], ("l", 90, LEFT))
    new = [Located("a", 10, LEFT), Located("b", 50, LEFT), Located("c", 70, LEFT), Located("d", 120, LEFT),
           Located("e", 130, RIGHT), Located("f", 45, RIGHT)]
    added, left = assign_later(existing, new)
    assert not left
    assert labels(added) == {"a": "1", "b": "5", "c": "7", "d": "11", "e": "12", "f": "6A"}
    assert labels(assign_later(existing, new[::-1])[0]) == labels(added)
    # Whatever arrives, numbers stay unique, keep their parity and rise along each side.
    rng = random.Random(5)
    for _ in range(200):
        base = assign_numbers([Located(f"p{i}", rng.uniform(100, 400), rng.choice([LEFT, RIGHT]))
                               for i in range(rng.randint(0, 12))])
        more, _ = assign_later(base, [Located(f"n{i}", rng.uniform(0, 500), rng.choice([LEFT, RIGHT]))
                                      for i in range(rng.randint(1, 25))])
        everything = base + more
        assert len({a.label for a in everything}) == len(everything)
        assert labels(everything) | labels(base) == labels(everything)
        for side, parity in ((LEFT, 1), (RIGHT, 0)):
            numbers = [a.number for a in sorted((a for a in everything if a.side == side),
                                                key=lambda a: (a.chainage_m, a.number))]
            assert all(n % 2 == parity for n in numbers) and numbers == sorted(numbers)


def test_the_side_of_a_house_outside_a_sharp_corner():
    """Its nearest point is the corner itself. Each stretch alone could give either side."""
    hairpin = [(0, 0), (100, 0), (0, 20)]  # it turns left, so everything beyond the corner is on the right
    for line, side in ((hairpin, RIGHT), (hairpin[::-1], LEFT)):
        for point in ((110, 1), (110, 8), (101, 9), (105, -4)):
            assert locate("x", point, line).side == side, (line, point)
    assert locate("x", (50, -5), hairpin).side == RIGHT and locate("x", (50, 5), hairpin).side == LEFT


def test_a_house_in_the_middle_of_the_road_is_on_no_side():
    """A side is for ever. A few centimetres, less than any map knows, must not decide it."""
    for y in (0, 0.01, -0.4):
        with pytest.raises(NumberingError) as caught:
            locate("p", (50, y), [(0, 0), (100, 0)])
        assert caught.value.task == "numbering_problem"
    assert locate("p", (50, 0.6), [(0, 0), (100, 0)]).side == LEFT
