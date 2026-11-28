# 0007. P-number identifier format

- Status: Proposed, pending security testing
- Date: 2026-11-28
- Decided by: engineering, direction set by project owner

## Context

Revision 3.2 replaces sequential P-numbers with randomly generated numeric identifiers. Identifier length, collision prevention and security thresholds are left to technical design. Public enumeration is prohibited and guessing must be rate-limited.

## Decision (proposed)

- Shape under evaluation: the letter P, six random digits and one check digit, for example `P4821375`. Five random digits is the shorter alternative.
- Six random digits give 1,000,000 possibilities per property. The check digit detects typing errors and adds no security.
- The check digit uses the Damm algorithm, which detects all single-digit errors and all adjacent transpositions.
- Generation uses a cryptographically secure random generator. A uniqueness rule in the database prevents collisions.
- Scope: unique within its property; never reused for another person at that property.
- A P-number is never a password or an authentication credential.

## Rate limiting

- Limits are layered per account, per device, per network address and per property. Only failed attempts count.
- A property-level limit never refuses a correct lookup outright. When it is reached, lookups for that property require a signed-in account on a registered device, so the limit cannot easily be abused to block legitimate users.
- Error responses are uniform for inactive, suspended, retired and non-existent P-numbers.
- All thresholds are administrator settings.

## Conditions and consequences

- The final length is determined through security testing, balancing usability, memorability and resistance to guessing.
- A reference implementation of generation and the check digit is in `services/pipeline/addressing/pnumber.py`, with tests.
