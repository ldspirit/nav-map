# Technical spike plan

Authorized by the project owner on 28 November 2026. The spike is a practical proof of concept before full application development. Its code is throwaway unless a result says otherwise.

Every result is recorded in [results.md](results.md) under one of four labels:

- **Tested:** run by us, with the measurement or output recorded.
- **Estimate:** calculated from tested values.
- **Documentation-based:** taken from a project's documentation or source, not run.
- **Unverified:** a claim nobody has checked.

## Where tests can run

| Place | What it can do | Limits |
| --- | --- | --- |
| Assistant workspace | Unit tests, Python and Node tooling, Valhalla through its Python package, reading source from GitHub | Cannot download the OpenStreetMap extract, the Open Buildings data or the Android SDK; no phone |
| GitHub Actions | Download map data, build routing tiles and vector tiles, build the Android app, build CoMaps, run data-quality jobs | No physical phone; needs write access to this repository |
| A physical Android phone | Real memory, CPU, battery, GPS, voice and offline behaviour | Needs a person to install the build and drive or walk test routes |
| Payment sandboxes | Real payment flows without real money | Each provider needs a merchant account opened by the project owner |

## Prerequisites

| Prerequisite | Why | Owner |
| --- | --- | --- |
| Write access for the assistant to `ldspirit/nav-map` (install the Claude GitHub App on the repository, or reconnect GitHub in claude.ai settings) | Push commits and run CI | Project owner |
| At least two representative Android phones, one low-range and one mid-range, with their models recorded | Device measurements | Project owner |
| Sandbox or test merchant accounts with Ligdicash, CinetPay and pawaPay | Payment tests | Project owner |
| Choice of two representative districts of Ouagadougou, one planned and one informal | Data-quality tests | Project owner, with a proposal from engineering |

## A. Mapping and navigation

| No. | Test | Pass criterion | Runs on |
| --- | --- | --- | --- |
| A1 | Build an Ouagadougou city pack: vector tiles and a Valhalla routing tileset | Both build from the Burkina Faso extract; sizes recorded | GitHub Actions |
| A2 | Display the downloaded map on Android with MapLibre Native | Map renders with the network off | Phone |
| A3 | Calculate routes entirely on the phone with Valhalla (valhalla-mobile) | 20 test routes across the city return without network; times recorded | Phone |
| A4 | Feed local routes to Ferrostar through a custom route provider | Guidance starts and follows the route | Phone |
| A5 | Turn-by-turn voice guidance in French from the phone's speech engine | Instructions are spoken at the right moments, offline | Phone |
| A6 | Recalculate after a missed turn | A new route is computed on the phone within a recorded time | Phone, on the road or with simulated location |
| A7 | Full offline run | Airplane mode from start to arrival | Phone |
| A8 | Measurements | Recorded per phone model: memory in use, storage for the pack and app, CPU during routing, battery use per hour of guidance, route calculation time by route length | Phone |

Measurement method for A8: Android Studio profiler or `adb shell dumpsys meminfo` and `batterystats`, three runs per route, the median reported.

## B. Geographic data quality

Two districts of Ouagadougou, one planned and one informal.

| No. | Test | Measure | Runs on |
| --- | --- | --- | --- |
| B1 | Road coverage | Share of buildings within 30 m and 100 m of an OpenStreetMap road; a manual check of 50 sampled roads against imagery | GitHub Actions plus manual review |
| B2 | Open Buildings footprint accuracy | For 200 sampled footprints per district: real building or not, merged or split buildings, by confidence score | GitHub Actions plus manual review |
| B3 | Compound and parcel identification | How often one compound appears as several footprints; how well grouping by road blocks, mapped walls and spacing recovers compounds | GitHub Actions plus manual review |
| B4 | Entrances and road connectivity | Share of properties whose nearest road is the one the entrance actually faces, on a sampled set | Manual review |
| B5 | House-numbering algorithm | Run on consolidated properties for whole streets; check order, parity, facing numbers and stability when properties are added | Workspace (synthetic) and GitHub Actions (real data) |
| B6 | Limits of OpenStreetMap-only routing | Share of buildings whose nearest routable road is farther than a set distance; list of areas where navigation quality is materially affected | GitHub Actions |

## C. Payments

Ligdicash, CinetPay and pawaPay, compared on the same grid.

| Criterion | How it is established |
| --- | --- |
| Orange Money and Moov Money collection in Burkina Faso | Documentation, then a sandbox payment |
| Transaction fees | Provider's published or quoted fees, with the date |
| Payment confirmation | Server callback tested in the sandbox; behaviour on timeouts and duplicates |
| Refunds | Documentation, then a sandbox refund |
| Other wallets in Burkina Faso | Whether Wave and Coris Money can be collected, through the same provider or another. The central bank's list of electronic money services for Burkina Faso includes Orange Money, Moov Money, Coris Money, Wave and Wizall |
| Recurring payments | Whether any automatic renewal exists for mobile money; otherwise the reminder and payment-request flow |
| International card payments | Whether cards are accepted, in which currencies, and with which fees |
| Onboarding | Documents required, time to a live account, settlement currency and delay |

## D. Alternative navigation foundation

| No. | Test | Runs on |
| --- | --- | --- |
| D1 | Compile CoMaps for Android from source; record time, toolchain and problems | GitHub Actions |
| D2 | Confirm the licence of the app code and of the map data files | Source review |
| D3 | Run the map generator on the Burkina Faso extract; check whether custom data can be added | GitHub Actions |
| D4 | Assess suitability for proprietary addressing: where address records would live, and whether they would be exposed | Source review |
| D5 | Compare practical results with the MapLibre, Ferrostar and Valhalla stack | Results document |

## Deliverables

Recorded in [results.md](results.md):

- Tests performed.
- Actual results and performance measurements.
- Successful and unsuccessful integrations.
- Technical limitations.
- Security and licensing concerns.
- Estimated infrastructure requirements.
- Recommended final technology selections.
- Alternative solutions where necessary.

Each item carries one of the four labels above.
