# Technical spike results

Labels: **Tested** (run by us), **Estimate** (calculated from tested values), **Documentation-based** (read, not run), **Unverified**.

Status on 1 January 2027: the items in the first table below have been tested, and details are in section A1 and in the local map-data spike. The payment and CoMaps sections further down are documentation and source reviews, not tests. No device, sandbox payment or CoMaps build test has been run yet, and no result was checked by a person on the ground.

## Tested so far

| Date | Item | Result | Where |
| --- | --- | --- | --- |
| 2026-11-28 | B5, numbering algorithm on synthetic streets | 16 unit tests pass: odd and even sides, the keep-in-step rule, numbers rising with distance on each side, uniqueness, independence from input order, facing properties on a fully built street differing by exactly 1, suffixes for later properties, and projection of points onto a bent centre line | Assistant workspace, `services/pipeline/tests/test_numbering.py` |
| 2026-11-28 | P-number format, generation and check digit | 9 unit tests pass: the published Damm example (572 gives 4), every single-digit error detected and every adjacent transposition detected on 300 random identifiers each, shape checks, the five-digit alternative, and avoidance of already-issued values | Assistant workspace, `services/pipeline/tests/test_pnumber.py` |
| 2026-11-28 | Valhalla Python package | `pyvalhalla` 3.9.3 installs and imports on Linux with Python 3.13. No tiles were built and no route was computed | Assistant workspace |
| 2026-11-28 | Source availability | The GitHub repositories of CoMaps (mirror), valhalla-mobile and Ferrostar are reachable | Assistant workspace |
| 2026-11-28 | CI run of the pipeline tests | The `pipeline-tests` workflow passed on the first push to `main` (run 46117817549, 11 seconds) | GitHub Actions |
| 2026-11-28 | A1, Ouagadougou city pack build | Routing tileset 32.5 MB built in 5.3 s; vector tiles 9 MB; routes found for car, motorcycle and pedestrian on 30 of 30 pairs, motor scooter on 17 of 30. Details in section A1 | GitHub Actions |
| 2027-01-01 | A1 repeated on the build machine, whole country | Routing tileset 132.1 MB built in 15.2 s. 79 of 79 landmark routes found, all instructions in French. Details in the local spike section | Build machine |
| 2027-01-01 | B5, numbering algorithm on real streets | Gounghin: 1,911 candidate properties numbered on 172 streets. Side, order and uniqueness hold within each street the script built, but not across streets with the same name, and existing house numbers were not respected. Nioko 2: not possible, OpenStreetMap has almost no buildings there | Build machine |
| 2026-11-28 | Workspace limits | The workspace cannot reach the Geofabrik extract server, the Open Buildings storage, the Overpass API, Codeberg or the Android SDK download server | Assistant workspace |

What these tests do not show: the numbering algorithm has not been run on compounds checked by a person, and the P-number tests are correctness tests, not security tests.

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

## Local map-data spike (1 January 2027)

**Tested** on the build machine (Linux, 12 processor cores), not on a phone. Input: the Burkina Faso extract from Geofabrik, 81.5 MB, data timestamp 2026-12-31, MD5 `d15466624e9aaeb6a105aaf881c2970a`, which matches the published one. Packages: pyvalhalla 3.9.3, osmium 4.4.0, shapely 2.2.0, pyproj 3.8.0. Scripts: `spike/a1_city_pack/` and `spike/b5_real_streets/`. Two findings come from short scripts that were not kept, and say so. Generated numbers stay in the ignored `data/` folder.

### Routing

| Measure | Result | Label |
| --- | --- | --- |
| Whole-country routing tileset | 503 files, 132.1 MB, built in 15.2 s | Tested |
| The 30 random pairs of test A1 | Same route counts as in CI: car, motorcycle and pedestrian 30 of 30, motor scooter 17 of 30 | Tested |
| Routes between 13 landmarks in Ouagadougou | 78 of 78 found; median 6.4 km; median 5.5 ms, slowest 76 ms | Tested |
| Airport to Bobo-Dioulasso | 359 km, calculated in 27 ms | Tested |
| Instructions | 970 instructions, none in English | Tested |
| Start and end of a route | Median 23 to 30 m from the landmark, at most 146 m | Tested |
| Drawn line against stated distance | Within 0.3% on every route | Tested |
| Travel times | Average 49 km/h across the city, without traffic. Probably too fast for real driving; not compared with real trips | Unverified |
| Route quality | One route was read step by step and is sensible. The others were not checked by a person | Unverified |

### House numbering on real streets

Buildings came from OpenStreetMap. They were grouped only by road block and a gap under 3 m, which is a first approximation of a compound.

| Measure | Gounghin | Nioko 2 |
| --- | --- | --- |
| Buildings in OpenStreetMap | 7,818 | 11 |
| Buildings within 30 m / 100 m of any road, paths included | 92.9% / 99.3% | Too few buildings |
| The same, for roads that carry street traffic only | 91.6% / 98.7% | Too few buildings |
| Streets with no name, including streets up to about 400 m outside the box | 320 of 460 | 1,172 of 1,183 |
| Building outlines that carry a house number | 0 | 0 |
| Separate address points with a house number and a street | 30 | 0 |
| Candidate properties numbered | 1,911 on 172 streets | 6 on 5 streets |
| Candidates left out because they are over 50 m from a street | 146 | 5 |
| Duplicate, wrong-side or out-of-order numbers within one street as built by the script | 0 | 0 |
| Properties that share street name and number with another property on a separate piece of a same-named street | 37 | 0 |
| Same result when the input is shuffled | Yes | Yes |
| Highest number | 127 | 2 |

All figures in this table are **Tested**. An independent review reproduced them on 1 January 2027 and added the address points, the 37 shared addresses and the street-traffic row. The address points, the 37 shared addresses, and below the 11 letters out of order and "no duplicate number", come from the reviewer's own runs, not from the committed scripts.

Adding one building in ten later, in Gounghin, gave no duplicate number. The prototype cannot change an existing number when it adds one, so that is a property of its design, not a test result. In 11 of 160 cases the new letter is out of geographic order, a limit already listed above.

**The rule "government numbers win" was not applied.** The architecture says a street that already has government-issued numbers is not numbered automatically. The script looked for such numbers on building outlines only and missed the 30 address points. It numbered the streets next to them. Of the five streets nearest to the address points, two carry the same name as an address point; four numbered streets do in total. OpenStreetMap does not say whether these numbers were issued by the government. Milestone 4 must read address points as well.

### What was learned

- **Nioko 2 needs another building source.** OpenStreetMap has hundreds of residential roads there and almost no buildings, in every cell between 12.40 and 12.43 north around the place names (checked with a script that was not kept). Open Buildings is planned for M4.
- **The exact place of Nioko 2 is uncertain.** OpenStreetMap has no outline for either district. It puts "Nioko II" near 12.430, -1.458 and the "Marché de Nioko 2" near 12.402, -1.442, about 3.6 km apart. The boxes used here must be confirmed by the project owner.
- **Spacing alone does not find compounds.** In Gounghin 116 candidates were too large to be one compound, and they hold 2,973 of the 7,818 buildings. Walls and other evidence are needed (ADR 0010).
- **Most streets have no name.** In the whole city box, 97% of residential road pieces are unnamed (counted with a script that was not kept), so chaining unnamed roads decides most street numbering. The architecture does not define it. This spike continued a street through a junction when it turned by less than 30 degrees.
- **Two road shapes need a rule:** one of the four roundabouts became several streets, one per arc, while three stayed whole, and the two sides of a divided road became two streets. Pieces of one named street then repeat its house numbers. That explains part of the 37 shared addresses, not all of them: at least 12 are on a side branch of a same-named street, which needs its own rule in milestone 4. A street must be joined by name before it is numbered.
- **Buildings added later:** of 213, 160 fell between two numbers and took a letter. 24 past the last number also took a letter, 22 before the first number needed an administrator, and 7 were on a side or street with no numbers yet.
- **Unused numbers:** on streets with at least ten properties, a median of 23% of numbers are skipped to keep the two sides in step.
- **Tooling note:** the Valhalla package finds its programs only when the Python environment is activated.

Corrected on 1 January 2027, after this spike was merged: the two Nioko 2 cells that said "Not recorded" and "Not checked", the sentence on streets named like an address point, the sentence on roundabouts, the cause of the 37 shared addresses, and where the reviewer's figures come from. Pull request 3 lists the sentences as they were.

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
| B. Geographic data quality in two districts | B5 run for Gounghin with OpenStreetMap buildings, see above. B1 and B6 partly: distances to roads only. The manual check of 50 roads, the nearest routable road and the list of affected areas are not done. B2 to B4 not started | Open Buildings footprints (milestone 4) and a person for the manual checks |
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
