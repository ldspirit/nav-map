# 0011. Local build and test environment without containers

- Status: Accepted (roadmap decision D5, P-121)
- Date: 2027-01-01
- Decided by: project owner, on a proposal from engineering

## Context

ADR 0009 selects tests against a real PostGIS container and keeps sessions and rate-limit counters in Redis. The project owner's limits for this phase are: no Docker, no system software installs, no sudo, project-local Python and Node packages, and only the PostgreSQL/PostGIS that already exists on the machine.

## Decision

- Local tests run against the existing PostgreSQL/PostGIS, in databases used by this project only. Development and testing each have two: one OpenStreetMap-derived and one proprietary (ADR 0008).
- Sessions and rate-limit counters sit behind one interface with two implementations. Redis stays the choice for servers. A PostgreSQL implementation is used for local work.
- Both implementations pass the same tests. The Redis one runs in the review CI run, where GitHub provides the service.
- Tools that are neither Python nor Node packages are used only if already installed. Otherwise the step runs in the review CI run or is reported as missing.
- Android, iOS and server tools are outside this record. They are execution gates in the roadmap, opened only by the project owner.

## Conditions and consequences

- This replaces the "real PostGIS container" line of ADR 0009 for local work only. Everything else in ADR 0009 stands.
- Load figures measured with the PostgreSQL implementation do not describe Redis, and results must say which one was used.
- **Pre-check on 2027-01-01:** no PostgreSQL with PostGIS was found on the build machine. Until the project owner provides one, every database test runs in the review CI run only. A database error is therefore found late, and only two CI runs are allowed per review.
