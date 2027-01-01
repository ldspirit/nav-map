# 0012. Map pipeline and offline pack

- Status: Accepted
- Date: 2027-01-01
- Decided by: engineering, within roadmap milestone 2 (P-121)

## Context

ADR 0001 selects Valhalla, Planetiler and MapLibre. It leaves open how their data is built, updated and given to a phone. ADR 0008 requires OpenStreetMap-derived data to stay apart from proprietary data.

## Decision

- **A version is a folder.** A refresh builds everything in a hidden folder, checks it the way a phone would use it, loads the OpenStreetMap database, and then switches one link. The previous version is kept.
- **A pack is three files and a manifest:** base map (MBTiles), routing tiles (one tar file) and place search (SQLite with full-text search). The manifest holds sizes, SHA-256 checksums, the version, the date of the data and the licences.
- **Base tiles hold OpenStreetMap data only.** Planetiler's OpenMapTiles profile also expects Natural Earth, water polygons and lake lines. It gets empty files for those.
- **Planetiler's Linux bundle is downloaded into the project** and checked against a fixed checksum. It brings its own Java, so nothing is installed on the system.
- **Services listen on this machine only.** Valhalla's default is every network interface, so the setting is fixed in code and tested.

## Conditions and consequences

- An extract is refused if it is damaged, older than the current one, or has lost more than 10% of its roads, places, buildings or addresses.
- Very low zoom levels have no coastline. This does not matter for Burkina Faso, which has none, but a coastal country will need the water polygons.
- **The manifest is not signed.** Its checksums detect damage, not a forged pack. Signing is needed before a phone downloads a pack from a server (M3, M6).
- The database changes just before the link does. If the machine stops between the two, the database is one version ahead until the next refresh.
