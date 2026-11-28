# 0008. Separate proprietary and OpenStreetMap-derived databases

- Status: Accepted
- Date: 2026-11-28
- Decided by: project owner (Revision 3 decision 7), engineering

## Context

OpenStreetMap data is under ODbL, which has share-alike terms. The platform's own address data and eligible contributions are to remain proprietary.

## Decision

- An OSM-derived database holds roads, places, OpenStreetMap buildings and existing addresses.
- A proprietary database holds properties, units, generated streets, house numbers, P-numbers, accounts, subscriptions, contributions and provenance.
- Links between them are by coordinates or OpenStreetMap identifiers only.
- Base map tiles are built from OpenStreetMap only; generated street names and house-number labels are a separate overlay tile source.

## Conditions and consequences

- Separation supports the licensing position but does not guarantee exemption from share-alike; a legal review is required before commercial deployment.
- Routing over independently collected roads requires merging them with OpenStreetMap roads in one routing graph. Resolving the licensing and technical questions is a priority before commercial deployment. The first prototype routes over OpenStreetMap roads only, and the spike measures how much that limits navigation.
