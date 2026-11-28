import random

import pytest

from addressing.pnumber import (
    RANDOM_DIGITS,
    check_digit,
    generate,
    generate_unique,
    is_well_formed,
)


def test_known_damm_value():
    # Published example for the Damm algorithm: 572 has check digit 4.
    assert check_digit("572") == "4"
    assert check_digit("5724") == "0"


def test_generated_numbers_are_well_formed():
    for _ in range(2000):
        p = generate()
        assert p.startswith("P")
        assert len(p) == 1 + RANDOM_DIGITS + 1
        assert is_well_formed(p)


def test_every_single_digit_error_is_detected():
    rng = random.Random(11)
    for _ in range(300):
        p = generate()
        body = p[1:]
        pos = rng.randrange(len(body))
        for d in "0123456789":
            if d == body[pos]:
                continue
            wrong = "P" + body[:pos] + d + body[pos + 1 :]
            assert not is_well_formed(wrong)


def test_every_adjacent_transposition_is_detected():
    for _ in range(300):
        body = generate()[1:]
        for i in range(len(body) - 1):
            if body[i] == body[i + 1]:
                continue
            swapped = body[:i] + body[i + 1] + body[i] + body[i + 2 :]
            assert not is_well_formed("P" + swapped)


def test_shape_checks():
    good = generate()
    assert is_well_formed(good.lower())
    assert is_well_formed(f"  {good} ")
    assert not is_well_formed(good[1:])  # missing the letter
    assert not is_well_formed(good + "0")  # too long
    assert not is_well_formed("P12A4567")
    assert not is_well_formed("")


def test_five_digit_alternative():
    p = generate(random_digits=5)
    assert len(p) == 7
    assert is_well_formed(p, random_digits=5)
    assert not is_well_formed(p)  # wrong length for the six-digit format


def test_generate_unique_avoids_taken_values():
    taken = {generate() for _ in range(500)}
    for _ in range(200):
        assert generate_unique(taken) not in taken


def test_generate_unique_fails_when_everything_is_taken():
    class Everything:
        def __contains__(self, item):
            return True

    with pytest.raises(RuntimeError):
        generate_unique(Everything(), max_attempts=5)


def test_digits_are_roughly_uniform():
    # A coarse sanity check on the random source, not a security test.
    counts = [0] * 10
    n = 20000
    for _ in range(n):
        for ch in generate()[1 : 1 + RANDOM_DIGITS]:
            counts[int(ch)] += 1
    expected = n * RANDOM_DIGITS / 10
    assert all(abs(c - expected) / expected < 0.05 for c in counts)
