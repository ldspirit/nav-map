# Map pipeline

Built in milestone 2. Decisions: [ADR 0012](../adr/0012-map-pipeline-and-pack.md).

```mermaid
flowchart LR
  A[Geofabrik extract] --> B[Read and count]
  B --> C[Routing tiles: country, city]
  B --> D[Map tiles: country, city]
  B --> E[Place search]
  C & D & E --> F[Pack and checks]
  F --> G[(OpenStreetMap database)]
  G --> H[Switch to the new version]
```

## Commands

Run them in `services/pipeline` after `. ../../scripts/env.sh`.

| Command | Does |
| --- | --- |
| `python -m mapdata refresh --area burkina-faso` | Downloads the newest extract and builds a version |
| `python -m mapdata serve --area burkina-faso` | Runs the phone page on this machine and prints its address |
| `python -m mapdata export --area burkina-faso --out <folder>` | Writes the page as plain files with sample routes |
| `python -m mapdata verify <pack folder>` | Checks a pack against its manifest |

| Setting | Meaning |
| --- | --- |
| `NAVMAP_ENV` | `development`, `testing` or `production` |
| `NAVMAP_DATA` | Folder for versions, for example `data/map` |
| `NAVMAP_OSM_IMPORT_URL` | OpenStreetMap database, with the `import` role. Not needed with `--without-database` |

An area is one file in `services/pipeline/mapdata/areas/`. `us-test` (District of Columbia) can only be built in the testing environment.

## The phone page

- It shows OpenStreetMap data only: no accounts, no platform addresses, no generated names or numbers.
- It is read-only and contacts only the machine that serves it. It is not published.
- The **live page** calculates routes by car, motorcycle or on foot. The **static page** has a fixed set of car routes, labelled as samples with their date, and offers no live routing.
- Travel times exclude traffic and have not been compared with real trips. The page says so.

## Limits of the data

- OpenStreetMap has about 200 addresses in the whole country, so searching for a house number rarely works before milestone 4.
- A route ends at the nearest known road. The page shows the remaining distance as a dashed line.
- An airport is found at its terminal when OpenStreetMap has one. Other large places are found at the middle of their outline.
