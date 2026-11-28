# 0001. Offline-first stack: MapLibre, Ferrostar, Valhalla, Planetiler

- Status: Conditionally accepted
- Date: 2026-11-28
- Decided by: project owner

## Context

The requirements call for free, offline-first navigation on a self-hosted open-source map stack. They name OSRM and OpenMapTiles first and allow open-source alternatives to be evaluated. OSRM runs only on a server, so offline turn-by-turn needs a second engine on the phone.

## Decision

- Map rendering: MapLibre GL JS on the web, MapLibre Native on mobile.
- Turn-by-turn guidance: Ferrostar.
- Routing: Valhalla on the server and on the phone (through valhalla-mobile), so one engine and one routing graph serve online and offline use.
- Vector tiles: Planetiler producing the OpenMapTiles schema, served by TileServer GL.

## Conditions and consequences

- The approval is conditional on successful technical testing, in particular on-device routing with Ferrostar. See `docs/spike/plan.md`.
- Ferrostar's documentation describes custom local route providers but does not describe on-device Valhalla; the integration is unproven for this project until the spike shows it working.
- If the spike fails, the fallback is evaluated under ADR 0002.
