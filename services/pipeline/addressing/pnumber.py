"""P-number identifiers: reference implementation of the proposed format (ADR 0007).

Status: spike prototype. The final identifier length is determined through security
testing. A P-number is not a password or an authentication credential.

Format under evaluation: the letter P, RANDOM_DIGITS random digits and one check
digit, for example P4821375. The check digit detects typing errors and adds no
security.
"""

from __future__ import annotations

import secrets
from typing import Container

RANDOM_DIGITS = 6  # under evaluation; 5 is the shorter alternative

# Damm algorithm: a totally anti-symmetric quasigroup of order 10. It detects every
# single-digit error and every adjacent transposition.
_DAMM = (
    (0, 3, 1, 7, 5, 9, 8, 6, 4, 2),
    (7, 0, 9, 2, 1, 5, 4, 8, 6, 3),
    (4, 2, 0, 6, 8, 7, 1, 3, 5, 9),
    (1, 7, 5, 0, 9, 8, 3, 4, 2, 6),
    (6, 1, 2, 3, 0, 4, 5, 9, 7, 8),
    (3, 6, 7, 4, 2, 0, 9, 5, 8, 1),
    (5, 8, 6, 9, 7, 2, 0, 1, 3, 4),
    (8, 9, 4, 5, 3, 6, 2, 0, 1, 7),
    (9, 4, 3, 8, 6, 1, 7, 2, 0, 5),
    (2, 5, 8, 1, 4, 3, 6, 7, 9, 0),
)


def check_digit(digits: str) -> str:
    if not digits.isdigit():
        raise ValueError("digits only")
    interim = 0
    for ch in digits:
        interim = _DAMM[interim][int(ch)]
    return str(interim)


def is_well_formed(p_number: str, random_digits: int = RANDOM_DIGITS) -> bool:
    """True if the text has the right shape and a correct check digit.

    This says nothing about whether the P-number exists or is active; only the
    server can answer that.
    """
    text = p_number.strip().upper()
    if not text.startswith("P"):
        return False
    body = text[1:]
    if len(body) != random_digits + 1 or not body.isdigit():
        return False
    return check_digit(body) == "0"


def generate(random_digits: int = RANDOM_DIGITS) -> str:
    """One P-number from the operating system's cryptographic random source."""
    body = "".join(str(secrets.randbelow(10)) for _ in range(random_digits))
    return f"P{body}{check_digit(body)}"


def generate_unique(
    taken: Container[str], random_digits: int = RANDOM_DIGITS, max_attempts: int = 100
) -> str:
    """A P-number not already used at the same property.

    `taken` holds every P-number ever issued at that property, including inactive
    and retired ones, because a P-number is never reused for another person. The
    database also enforces uniqueness; this loop only avoids a failed insert.
    """
    for _ in range(max_attempts):
        candidate = generate(random_digits)
        if candidate not in taken:
            return candidate
    raise RuntimeError("could not find an unused P-number; the property's space may be exhausted")
