# nav-map

Africa Digital Map Platform: digital addressing and offline-first navigation, starting in Ouagadougou, Burkina Faso.

This repository is the only repository for the new build. No code is reused from earlier repositories.

## Status

- **Functional requirements:** Revision 3.2, frozen baseline.
- **Technical architecture:** Version 1.0, conditionally approved on 28 November 2026.
- **Current phase:** building Version 1.0, milestone by milestone ([roadmap](docs/roadmap-v1.md)). What has been tested is in [docs/journal/](docs/journal/).

## Documentation

| Document | Path |
| --- | --- |
| Master requirements, Revision 3.2 (frozen) | [docs/requirements/requirements-rev-3.2.md](docs/requirements/requirements-rev-3.2.md) |
| Backlog of future improvements | [docs/requirements/backlog.md](docs/requirements/backlog.md) |
| Technical architecture, Version 1.0 | [docs/architecture/architecture-v1.0.md](docs/architecture/architecture-v1.0.md) |
| Database design | [docs/architecture/database-design.md](docs/architecture/database-design.md) |
| Map pipeline and phone page | [docs/architecture/map-pipeline.md](docs/architecture/map-pipeline.md) |
| Street names and house numbers | [docs/architecture/addressing.md](docs/architecture/addressing.md) |
| Architecture decision records | [docs/adr/](docs/adr/) |
| Version 1.0 roadmap | [docs/roadmap-v1.md](docs/roadmap-v1.md) |
| Technical spike plan | [docs/spike/plan.md](docs/spike/plan.md) |
| Technical spike results | [docs/spike/results.md](docs/spike/results.md) |
| Geographic data quality | [docs/spike/data-quality.md](docs/spike/data-quality.md) |

## Working on it

Needs Linux and `uv`. Everything else is installed inside the project.

```bash
scripts/setup.sh          # install the pinned packages into .venv and node_modules
scripts/get-test-database.sh   # PostgreSQL with PostGIS for the database tests, 355 MB

scripts/accept.sh M1      # run the tests of milestone 1
scripts/accept.sh M1 T3   # run one acceptance test
scripts/accept.sh M2      # milestone 2; the first run downloads 81 MB of map data
scripts/accept.sh M4      # milestone 4, after milestone 2; the first run downloads 521 MB

scripts/with-test-database.sh scripts/accept.sh M2   # the same, with a throwaway database

scripts/address-preview.sh build   # private preview of generated addresses, test data
scripts/address-preview.sh serve   # shows it on this machine only, http://127.0.0.1:8790
```

The database tests need `NAVMAP_TEST_ADMIN_URL`, an administrator address of a PostgreSQL server used only for tests, and `with-test-database.sh` sets it. They drop and recreate the two `navmap_*_testing` databases. The browser tests of milestones 2 and 4 need Chrome. Exit code 3 means that a test was blocked because something like this is missing.

## Rules for this repository

- Revision 3.2 is the functional baseline. A change to functional requirements needs the project owner's explicit approval; future ideas go to the backlog.
- Every significant technical decision gets a decision record in `docs/adr/`.
- Prices, usage limits, durations and thresholds are configuration, never constants in code.
- Proprietary data and OpenStreetMap-derived data are kept in separate databases.
- Generated names and reserved numbers are private. They never go into a committed file, a public page, or the output of a check.
- Development, testing and production are strictly isolated. No production data in testing.
- Spike results separate what was tested from estimates and documentation-based assumptions.

## Order of work after the spike

1. Finalize technical architecture selections.
2. Design the database architecture and schema.
3. Define API specifications.
4. Establish the secure development environment.
5. Finalize the Version 1.0 implementation roadmap.
6. Begin application development.
7. Conduct security, performance and functional testing.
8. Prepare for the Ouagadougou pilot deployment.
