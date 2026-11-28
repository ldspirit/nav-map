# 0002. CoMaps is a fallback, not the foundation

- Status: Accepted, pending spike comparison
- Date: 2026-11-28
- Decided by: engineering, reviewed by project owner

## Context

The requirements ask for CoMaps and its map-generation tools to be evaluated before a final technical foundation is selected. CoMaps is a complete offline navigation app for Android and iOS under Apache 2.0.

## Decision

Do not build the product on a CoMaps fork. Keep it as a reference and as the fallback if the on-device Valhalla spike fails.

## Reasons (from documentation and source layout, not from a build)

- About two thirds of the codebase is C++; accounts, subscriptions, activation states and P-number resolution would have to be added inside that core and two native interfaces.
- CoMaps uses its own map file format. Its map generator is in the repository and can run on a custom OpenStreetMap-format extract. The obstacles are that the app's list of regions is still hard-coded, that a self-hosted server so far serves the official files, and that generated streets would have to be written into the generator's input and shipped inside map files every user downloads whole. (Corrected on 2026-11-28 after the source review; the earlier text said the generator would have to be modified.)
- It has no web app, and the web app is required for accounts and for payers outside Africa.
- Address records packed into distributed map files would conflict with the ban on P-number enumeration.

## Conditions and consequences

- The spike compiles and evaluates CoMaps and compares practical results with the stack in ADR 0001. This record is revised if the comparison contradicts it.
