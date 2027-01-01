# nav-map

Africa Digital Map Platform: digital addressing and offline-first navigation, starting in Ouagadougou, Burkina Faso.

This repository is the only repository for the new build. No code is reused from earlier repositories.

## Status

- **Functional requirements:** Revision 3.2, frozen baseline.
- **Technical architecture:** Version 1.0, conditionally approved on 28 November 2026.
- **Current phase:** technical spike (proof of concept). Nothing in the architecture has been independently tested yet.

## Documentation

| Document | Path |
| --- | --- |
| Master requirements, Revision 3.2 (frozen) | [docs/requirements/requirements-rev-3.2.md](docs/requirements/requirements-rev-3.2.md) |
| Backlog of future improvements | [docs/requirements/backlog.md](docs/requirements/backlog.md) |
| Technical architecture, Version 1.0 | [docs/architecture/architecture-v1.0.md](docs/architecture/architecture-v1.0.md) |
| Database design | [docs/architecture/database-design.md](docs/architecture/database-design.md) |
| Architecture decision records | [docs/adr/](docs/adr/) |
| Version 1.0 roadmap | [docs/roadmap-v1.md](docs/roadmap-v1.md) |
| Technical spike plan | [docs/spike/plan.md](docs/spike/plan.md) |
| Technical spike results | [docs/spike/results.md](docs/spike/results.md) |

## Working on it

Needs Linux, `uv` and, for the database tests, PostgreSQL with PostGIS. Everything else is installed inside the project.

```bash
scripts/setup.sh          # install the pinned packages into .venv and node_modules
scripts/accept.sh M1      # run the tests of milestone 1
scripts/accept.sh M1 T3   # run one acceptance test
```

The database tests need `NAVMAP_TEST_ADMIN_URL`, an administrator address of a PostgreSQL server used only for tests. They drop and recreate the two `navmap_*_testing` databases.

## Rules for this repository

- Revision 3.2 is the functional baseline. A change to functional requirements needs the project owner's explicit approval; future ideas go to the backlog.
- Every significant technical decision gets a decision record in `docs/adr/`.
- Prices, usage limits, durations and thresholds are configuration, never constants in code.
- Proprietary data and OpenStreetMap-derived data are kept in separate databases.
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
