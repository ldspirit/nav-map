# Technical spike results

Labels: **Tested** (run by us), **Estimate** (calculated from tested values), **Documentation-based** (read, not run), **Unverified**.

Status on 28 November 2026: the spike has started. Only the items in the first table below have been tested. No device, data-quality, payment or CoMaps test has been run yet.

## Tested so far

| Date | Item | Result | Where |
| --- | --- | --- | --- |
| 2026-11-28 | B5, numbering algorithm on synthetic streets | 16 unit tests pass: odd and even sides, the keep-in-step rule, numbers rising with distance on each side, uniqueness, independence from input order, facing properties on a fully built street differing by exactly 1, suffixes for later properties, and projection of points onto a bent centre line | Assistant workspace, `services/pipeline/tests/test_numbering.py` |
| 2026-11-28 | P-number format, generation and check digit | 9 unit tests pass: the published Damm example (572 gives 4), every single-digit error detected and every adjacent transposition detected on 300 random identifiers each, shape checks, the five-digit alternative, and avoidance of already-issued values | Assistant workspace, `services/pipeline/tests/test_pnumber.py` |
| 2026-11-28 | Valhalla Python package | `pyvalhalla` 3.9.3 installs and imports on Linux with Python 3.13. No tiles were built and no route was computed | Assistant workspace |
| 2026-11-28 | Source availability | The GitHub repositories of CoMaps (mirror), valhalla-mobile and Ferrostar are reachable | Assistant workspace |
| 2026-11-28 | Workspace limits | The workspace cannot reach the Geofabrik extract server, the Open Buildings storage, the Overpass API, Codeberg or the Android SDK download server | Assistant workspace |

What these tests do not show: the numbering algorithm has not been run on real streets or real consolidated properties, and the P-number tests are correctness tests, not security tests.

## Findings from the first numbering tests

- **Tested:** on a one-sided street, a single property on the other side at the far end receives a number next to its neighbours (19 opposite 20), as intended.
- **Tested:** a later property with no lower neighbour on its side (it sits before the first numbered property) is not handled automatically. The prototype stops and leaves it to an administrator. Technical design must decide this case.
- **Not handled yet:** a later property that sits between a numbered property and one of its existing suffixes (between 5 and 5A) gets the next free letter, so suffix letters are not guaranteed to follow geographic order.

## Not yet tested

| Area | Status | Blocked by |
| --- | --- | --- |
| A. Mapping and navigation on Android | Not started | Write access to the repository for CI builds; physical Android phones for measurements |
| B. Geographic data quality in two districts | Not started | Write access to the repository, so the data jobs can run in GitHub Actions |
| C. Payments | Documentation review not started; sandbox tests not started | Merchant sandbox accounts |
| D. CoMaps build and evaluation | Not started | Write access to the repository for CI builds |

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
