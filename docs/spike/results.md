# Technical spike results

Labels: **Tested** (run by us), **Estimate** (calculated from tested values), **Documentation-based** (read, not run), **Unverified**.

Status on 28 November 2026: the spike has started. Only the items in the first table below have been tested. The payment and CoMaps sections further down are documentation and source reviews, not tests. No device, data-quality, sandbox payment or CoMaps build test has been run yet.

## Tested so far

| Date | Item | Result | Where |
| --- | --- | --- | --- |
| 2026-11-28 | B5, numbering algorithm on synthetic streets | 16 unit tests pass: odd and even sides, the keep-in-step rule, numbers rising with distance on each side, uniqueness, independence from input order, facing properties on a fully built street differing by exactly 1, suffixes for later properties, and projection of points onto a bent centre line | Assistant workspace, `services/pipeline/tests/test_numbering.py` |
| 2026-11-28 | P-number format, generation and check digit | 9 unit tests pass: the published Damm example (572 gives 4), every single-digit error detected and every adjacent transposition detected on 300 random identifiers each, shape checks, the five-digit alternative, and avoidance of already-issued values | Assistant workspace, `services/pipeline/tests/test_pnumber.py` |
| 2026-11-28 | Valhalla Python package | `pyvalhalla` 3.9.3 installs and imports on Linux with Python 3.13. No tiles were built and no route was computed | Assistant workspace |
| 2026-11-28 | Source availability | The GitHub repositories of CoMaps (mirror), valhalla-mobile and Ferrostar are reachable | Assistant workspace |
| 2026-11-28 | CI run of the pipeline tests | The `pipeline-tests` workflow passed on the first push to `main` (run 46117817549, 11 seconds) | GitHub Actions |
| 2026-11-28 | A1, Ouagadougou city pack build | Routing tileset 32.5 MB built in 5.3 s; vector tiles 9 MB; routes found for car, motorcycle and pedestrian on 30 of 30 pairs, motor scooter on 17 of 30. Details in section A1 | GitHub Actions |
| 2026-11-28 | Workspace limits | The workspace cannot reach the Geofabrik extract server, the Open Buildings storage, the Overpass API, Codeberg or the Android SDK download server | Assistant workspace |

What these tests do not show: the numbering algorithm has not been run on real streets or real consolidated properties, and the P-number tests are correctness tests, not security tests.

## Findings from the first numbering tests

- **Tested:** on a one-sided street, a single property on the other side at the far end receives a number next to its neighbours (19 opposite 20), as intended.
- **Tested:** a later property with no lower neighbour on its side (it sits before the first numbered property) is not handled automatically. The prototype stops and leaves it to an administrator. Technical design must decide this case.
- **Not handled yet:** a later property that sits between a numbered property and one of its existing suffixes (between 5 and 5A) gets the next free letter, so suffix letters are not guaranteed to follow geographic order.

## A1. Ouagadougou city pack build (28 November 2026)

**Tested** in GitHub Actions, workflow `spike-city-pack`, run 46118812913 on branch `spike/a1-city-pack`. All figures are from the CI runner, not from a phone.

### Input

| Measure | Value |
| --- | --- |
| Burkina Faso OpenStreetMap extract (Geofabrik) | 82 MB, data timestamp 2026-11-27 |
| Ouagadougou clip, box -1.72, 12.22 to -1.33, 12.52 | 16.7 MB |
| Ways tagged as roads or paths in the clip | 72,829 |
| Ways tagged as buildings in the clip | 380,298 |

### Routing tileset (Valhalla 3.9.3 through its Python package)

| Measure | Value |
| --- | --- |
| Tile build time | 5.3 s |
| Routing tile files | 11 |
| Routing tileset size (tar) | 32.5 MB |

| Profile | Routes found / asked | Median time | 95th percentile | Median length | Longest |
| --- | --- | --- | --- | --- | --- |
| Car | 30 / 30 | 15.2 ms | 38.6 ms | 11.2 km | 32.2 km |
| Motorcycle | 30 / 30 | 14.2 ms | 37.4 ms | 14.7 km | 32.2 km |
| Motor scooter | 17 / 30 | 14.5 ms | 46.4 ms | 17.9 km | 31.1 km |
| Pedestrian | 30 / 30 | 8.1 ms | 34.4 ms | 9.1 km | 24.5 km |

Routes ran between the same 30 random pairs of points in the central half of the box, with instructions requested in French.

### Vector tiles (Planetiler, OpenMapTiles schema)

| Measure | Value |
| --- | --- |
| Run time, including download of Planetiler's support data | 94 s |
| Vector tile file (MBTiles, all zoom levels) | 9 MB |

### What this shows, and what it does not

- **Tested:** the routing tileset and the vector tiles both build from the public extract in under three minutes of CI time in total.
- **Estimate:** an Ouagadougou city pack is about 41.5 MB uncompressed (32.5 MB routing plus 9 MB map). The two files together compressed to 21.1 MB as a zip in the first run.
- **Tested:** the motor scooter profile failed on 13 of 30 pairs with "No path could be found for input", while the motorcycle and car profiles found all 30. The cause is not yet known. It matters because motorcycles are a proposed future navigation mode.
- **Tested:** OpenStreetMap already holds about 380,000 building outlines in this box. Section B should compare them with Open Buildings before choosing a footprint source.
- **Not shown:** route quality was not checked, only that a route was returned. The tiles were not rendered or inspected. Phone speed, memory and battery are unknown; a phone will be slower than the CI runner.
- **Tooling note:** the Valhalla Python package documents a `--quiet` option that version 3.9.3 rejects.

## C. Payments: documentation review (28 November 2026)

Nothing in this section was tested. No sandbox payment has been made. Each line says where it comes from.

| Criterion | pawaPay | CinetPay | Ligdicash |
| --- | --- | --- | --- |
| Public technical documentation | Yes, read: [docs.pawapay.io](https://docs.pawapay.io/v2/docs/what_to_know.md) | Yes, read: [docs.cinetpay.com](https://docs.cinetpay.com/api/1.0-en/checkout/tableau) | None found or read |
| Orange Money and Moov Money in Burkina Faso | Both, per its [June 2024 launch note](https://pawapay.io/blog/pawapay-live-in-burkina-faso) | Both listed (codes OMBF and MOOVBF, currency XOF) | Both, per a third-party blog only |
| Sandbox | Yes: a separate sandbox API and dashboard | Not established | Not established |
| Payment confirmation | Asynchronous. The customer approves by entering a PIN on the phone. Final status arrives by callback (up to 8 attempts over about 25 minutes, resendable for 90 days) or by polling. Callbacks can be signed. | Orange Money by a one-time code obtained through a USSD code; Moov Money by a secret code after a push SMS | Hosted checkout page with a signed webhook, per a third-party blog only |
| Refunds | A refund endpoint exists; process details not described on the page read | Not established | Not established |
| Recurring payments | Not mentioned | Not established | Not established |
| International cards | None found in the pages read | No card method is listed for Burkina Faso; cards are listed for Côte d'Ivoire, Cameroon and DR Congo | "Partial", per a third-party blog only |
| Fees | Collection 3.3% on Orange and 3% on Moov (June 2024 launch note) | Not established from its documentation | About 2% to 3.5%, described by the blog as estimates |
| Onboarding | Not established | Not established | Tax ID (IFU), company registration (RCCM), manager's ID, settlement account and site URL, per the blog |

Sources of lower reliability used above: the Ligdicash column comes from [a blog by a web agency that sells payment integration](https://kolonell.com/en/blog/ligdicash-burkina-faso-payment-orange-moov-ouagadougou-2026), which calls its own figures estimates.

### Concerns

- **CinetPay, unverified but material:** a search result from TechCabal reports that in September 2025 CinetPay acknowledged more than 655 million CFA francs in unpaid obligations to clients and cited cyber-fraud incidents in Côte d'Ivoire, Togo and Burkina Faso. The article could not be opened, so this is unverified. It must be checked before any contract.
- **International cards are unresolved for all three.** None of the pages read shows card acceptance for a Burkina Faso merchant. Payers abroad may need a separate card processor on the web checkout.
- **Automatic renewal:** every flow read needs the customer to approve each payment. No page describes an automatic recurring charge for mobile money. This supports, but does not prove, the assumption that renewals need a reminder and a fresh approval.

### Preliminary view (documentation only)

pawaPay is the best documented and the only one with a confirmed sandbox, so it is the natural first sandbox test. Ligdicash is the local provider and should be contacted directly, since its terms could not be reviewed. CinetPay stays on the list pending the check above. No selection is made until sandbox tests are run.

## D. CoMaps: source review (28 November 2026)

Read from the CoMaps GitHub mirror at commit `f4ef288` (27 November 2026). Nothing was compiled.

| Question | Finding | Label |
| --- | --- | --- |
| Licence of the app code | Apache License 2.0; the NOTICE file says most libraries under `3party` and `tools` carry their own licences | Documentation-based (LICENSE and NOTICE read) |
| Is the map generator available? | Yes. The repository contains the C++ `generator` (340 files) and a Python driver, `tools/python/maps_generator` | Documentation-based |
| Can it build maps from our own extract? | Yes on paper. The generator reads an OpenStreetMap file from a configurable location, which can be a local file | Documentation-based |
| Can the app load custom-generated maps? | Limited. The self-hosting document says a custom server serves files from the official source and that the list of regions is still hard-coded in the app. The generator must also match the app's release | Documentation-based |
| Build requirements | At least 4 GB of memory and 20 to 30 GB of disk; the full source is about 3 GB; the Android build uses Android Studio | Documentation-based |
| Fit for proprietary addressing | Poor. Generated streets would have to be written into the generator's input in OpenStreetMap format and shipped inside map files that every user downloads whole; there is no account, subscription or P-number concept and no web app | Assessment from the source layout |

Correction to the architecture document: it said carrying generated streets would mean "running and modifying" the map generator. The generator is in the repository and can run on a custom extract, so the obstacle is not modifying the generator. It is that the app's region list is hard-coded and that proprietary data would be mixed into the OpenStreetMap-format input and distributed in whole map files. ADR 0002 is updated.

Still to do for section D: compile CoMaps for Android in CI and run the generator on the Burkina Faso extract.

## Not yet tested

| Area | Status | Blocked by |
| --- | --- | --- |
| A. Mapping and navigation on Android | A1 (city pack build) done, see above; A2 to A8 not started | The Android prototype and its CI build are next; physical Android phones for measurements |
| B. Geographic data quality in two districts | Not started | Choice of the two districts; the data jobs run in GitHub Actions |
| C. Payments | Documentation review done (above); sandbox tests not started | Merchant sandbox accounts |
| D. CoMaps build and evaluation | Source review done (above); build not started | A CI build job |

Write access to the repository was granted on 28 November 2026, so CI is no longer blocked.

## Documentation-based statements carried from the architecture

These come from documentation read on 28 November 2026 and have not been tested:

- Ferrostar accepts a custom route provider for local route generation on iOS and Android; its documentation does not describe on-device Valhalla.
- valhalla-mobile offers routing and map matching against tiles stored on the device, under the MIT licence.
- Google Open Buildings v3 covers Burkina Faso and is offered under CC BY 4.0 or ODbL at the user's choice.
- A self-hosted CoMaps map server so far has to serve the same files CoMaps provides.
- pawaPay's June 2024 launch note for Burkina Faso lists collection fees of 3.3% on Orange and 3% on Moov.

## Unverified

- That mobile money in Burkina Faso has no automatic recurring charge.
- That app-store rules allow the subscription to be sold by web checkout only.
- Size, memory and battery figures for the city pack and on-device routing: none exist yet.

## Estimated infrastructure requirements

None yet. Estimates will be calculated from the A1 and A8 measurements and the benchmark.

## Recommended final technology selections

Not yet. The selections in ADR 0001 and ADR 0009 stand as conditionally accepted until sections A to D are tested.
