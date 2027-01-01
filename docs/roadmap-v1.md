# Version 1.0 roadmap

- Status: Approved by the project owner on 2027-01-01 (decision P-121), all twelve milestones and decisions D1 to D6
- Date: 2027-01-01
- Baseline: [requirements Revision 3.2](requirements/requirements-rev-3.2.md) (frozen), [architecture 1.0](architecture/architecture-v1.0.md), [ADR 0001 to 0011](adr/README.md), [spike plan](spike/plan.md) and [results](spike/results.md)

## What was approved

Twelve milestones that cover all Version 1.0 work, from the database to the Ouagadougou pilot, including navigation on the phone without a connection.

Some of that work needs something only the project owner can provide, such as build tools, phones or accounts. It is fully planned here with its own tests, and marked with an **execution gate**. **The approval opened no gate.** It does not permit any installation, account, payment, message, server or publication.

| No. | Question | Decision |
| --- | --- | --- |
| D1 | Which two Ouagadougou districts are used for data quality and numbering? | Gounghin (planned) and Nioko 2 (informal) |
| D2 | Do family plans ship in 1.0? | The database and the price calculation support them from the start. The family screens wait for release 1.1 |
| D3 | Do promotion codes and student, corporate, loyalty and A/B pricing ship in 1.0? | No. Plans, multipliers, trials and grace periods do. The rest stays approved for later releases |
| D4 | May milestone 4 download the Google Open Buildings footprints for the two districts? | Yes, under CC BY 4.0 |
| D5 | How do we test without Docker and without a local Redis? | As described in [ADR 0011](adr/0011-local-build-environment.md) |
| D6 | Is the iOS app part of Version 1.0? | Yes, as the last app. The pilot can start on Android and web before it |

P-121 also added two items: a read-only phone web page in M2, and a private preview of generated names and numbers in M4.

## Execution gates

| Gate | What the project owner provides or permits |
| --- | --- |
| G1 | Android build tools: a Java kit and the Android SDK on a machine, or permission to build the app in CI |
| G2 | At least two Android phones, one low-range and one mid-range, and a person to run the tests |
| G3 | Sandbox merchant accounts with the payment providers |
| G4 | SMS and email provider accounts |
| G5 | Hosting accounts for a test server and a pilot server |
| G6 | A Mac with Xcode, an iPhone and an Apple developer account |
| G7 | A Google Play developer account |
| G8 | A legal review, plus the CIL declaration and the authorization to transfer data abroad |
| G9 | A person to check map samples by hand and walk test routes in Ouagadougou |

- Each gate is opened separately and in writing. The opening is recorded in the journal.
- While a gate is closed, its tests are reported as "blocked by G1", never as passed or skipped.
- A closed gate does not stop the build. Work moves to the next milestone whose dependencies are met.
- A milestone with a gated part is reviewed first for its local part. The gated part gets its own pull request and review when the gate opens. The milestone is complete only when both pass.
- **Reminder due:** when M4 is complete, the project owner is reminded about G1 and G2. They are needed for M3, and M9 cannot start without them.

## Order

| No. | Milestone | Depends on | Gates |
| --- | --- | --- | --- |
| M1 | Foundation and database design | Approval | None |
| M2 | Map pipeline, routing and offline city pack | M1 | None |
| M3 | Android: offline map, on-phone routing and guidance | M2 | G1, G2; G9 for the last test |
| M4 | Properties, street names and house numbers | M2 | G9 for the manual check |
| M5 | Accounts, units and activation states | M4 | G4 for real messages |
| M6 | Search, address resolution and signed offline addresses | M2, M5 | None |
| M7 | Pricing, billing and payment providers | M5 | G3 for real providers |
| M8 | Web app | M6, M7 | None |
| M9 | Android: accounts, addresses, activation and payment | M3, M6, M7 | G1, G2; G3 and G4 for real services |
| M10 | Administration dashboard | M4, M5, M6, M7 | None |
| M11 | iOS app | M9 | G6; G3 and G4 for real services |
| M12 | Security, load, recovery and pilot launch | Local part: M1, M2, M4 to M8, M10. Pilot: also M3 and M9 | G5, G7, G8, G9 for the pilot |

M3 comes early because on-phone routing is the largest unproven choice (ADR 0001). If it fails, the fallback in ADR 0002 changes M3, M9, M11 and the pack format in M2. If G1 and G2 stay closed, M1, M2, M4 to M8, M10 and the local part of M12 can still be built, and that risk stays open.

### Version 1.0 features and where they are built

| Feature in the proposed release schedule | Milestones |
| --- | --- |
| Mapping infrastructure | M2 |
| Digital addressing engine; intelligent geographic house numbering | M4 |
| Residential property and unit management | M4, M5 |
| P-number system | M5, M6 |
| Address activation and subscription management | M5, M7, M8, M9 |
| Geographic and address search | M6, M8, M9 |
| GPS navigation | M3, M8 |
| Basic offline navigation | M2, M3, M9 |
| Essential payment processing | M7, M8, M9 |
| Essential administration dashboard | M10 |
| Foundational security and privacy controls | M1, M6, M12 |
| iOS version of the app features | M11 |

## How each milestone is run

- **Branch and pull request:** one branch `work/mNN-name` and one pull request into `main`. Only the project owner merges. Until an earlier one is merged, the next branch is stacked on it, and its description names the commit to compare from.
- **Tests first on this machine.** Work-in-progress pushes carry `[skip ci]`.
- **CI (rule A142):** one run when the work is ready for review, and one more only if the final commit changed. CI stops at 2,400 minutes in total. No paid overage.
- **Review:** one independent review of one exact commit. A third failed review parks the work. Each reviewed pull request is brought to the project owner promptly.
- **Evidence:** `docs/journal/mNN.md` records the commit, commands, test output, review verdict, CI minutes used and any closed gate.
- **Data:** invented people, addresses and payment identifiers only. Identifiers are never shaped like phone numbers.
- **The repository is public.** Map downloads, generated street names, house numbers and any report that lists them stay in the ignored `data/` folder and are never committed.
- **No hours are given.** Each milestone is sized as one substantial block of work, but nothing here has been timed.

Every milestone adds its tests to one script. `scripts/accept.sh M4` runs all of milestone 4, and `scripts/accept.sh M4 T3` runs one test. Milestone 1 creates it. A milestone passes only when the tests of earlier completed milestones still pass.

## M1. Foundation and database design

**Depends on:** approval. **Gates:** none.

**Scope**

- Repository layout from the architecture, with the API service, the Python pipeline and pinned project-local packages.
- `docs/architecture/database-design.md`: every entity in the architecture as tables, keys and constraints, including those whose features ship later (verification, temporary shares, family plans, commercial units).
- Migrations for two separate databases, OpenStreetMap-derived and proprietary, each with its own role.
- A configuration store for prices, limits, durations and thresholds, per country.
- An append-only audit log that redacts sensitive values when the event is written.
- A guard that stops a service from starting against another environment's database.
- CI changed to start only on request at review. Today it starts on every pipeline push and again on the pull request.

**Requirements**

- Platform coverage and technology stack › Database and backend; Data ownership and licensing
- Residential configurations › Three levels; Mixed-use properties
- Digital address system › Permanent address database
- Accounts, pricing and billing › Pricing control
- Admin dashboard › Comprehensive audit trail system, with its privacy safeguards
- Security, backup and privacy › Privacy and compliance
- US testing mode › Environment isolation

**Acceptance tests**

| Test | Passes when |
| --- | --- |
| T1 | Both databases migrate from empty, roll back, and migrate again to an identical schema |
| T2 | Each database role is refused by the other database, and no cross-database link extension is installed |
| T3 | The database rejects a duplicate street, number and suffix, and a reused P-number at a property even after the first one is retired. One property accepts residential and commercial units together |
| T4 | Deleting an invented person removes every personal value and leaves the property, unit and reserved number |
| T5 | The application role cannot change or delete an audit event, and a sensitive value never appears in one |
| T6 | A missing price, limit or duration is an explicit error, and a changed setting applies without a code change |
| T7 | A service set to "testing" refuses a database marked as any other environment |

**Not included:** user-facing features, encryption at rest on a server (M12), secrets for real environments.

## M2. Map pipeline, routing and offline city pack

**Depends on:** M1. **Gates:** none.

**Scope**

- Repeatable download and import of the Burkina Faso extract: roads, places, buildings and existing addresses. The area is a setting, so a US test area can be built for the testing environment.
- Valhalla routing tiles for the country, and a local routing service with French instructions. This builds on spike test A1, which already produced both tile sets for Ouagadougou in CI.
- Base vector tiles in the OpenMapTiles schema, from OpenStreetMap only.
- A place-search index of streets, public places and government-issued addresses.
- An Ouagadougou pack for phones: base map, routing tiles and place search, with a manifest, checksums and versions.
- **A read-only web page for phones**, served from this machine: the Ouagadougou map, landmark search and a drawn route. It uses OpenStreetMap data only and has no accounts and no platform addresses.
- A refresh that keeps the previous version if the new one fails.

**Requirements**

- Platform coverage and technology stack › Mapping and visualization; Routing and navigation; Data ownership and licensing
- Navigation and infrastructure › Infrastructure priorities; Mixed address type support; Navigation infrastructure integration
- Offline functionality › Navigation cache system
- US testing mode › Testing capabilities (US map data)

**Acceptance tests**

| Test | Passes when |
| --- | --- |
| T1 | Importing the same extract twice gives identical counts and no duplicates |
| T2 | A fixed list of 20 public landmarks in Ouagadougou is found by name |
| T3 | 20 fixed routes across Ouagadougou and one to Bobo-Dioulasso return a connected path, with distance, duration and calculation time recorded |
| T4 | Every instruction on those routes is in French |
| T5 | A truncated extract is rejected and the previous version keeps answering |
| T6 | Sampled tiles contain the expected layers and the OpenStreetMap attribution |
| T7 | The proprietary database is unchanged after a full run |
| T8 | The pack verifies against its manifest, a damaged file is rejected, and its size is recorded |
| T9 | With the network blocked, the pack alone answers place search and the 20 routes on this machine |
| T10 | At phone screen size, the web page shows the Ouagadougou map with its OpenStreetMap attribution, finds a landmark by name and draws the route to it. It contacts only this machine, offers no sign-in, and contains no generated street name, house number or P-number |

**Not included:** contributed roads in the routing graph (open licensing question, ADR 0008), live traffic, other countries, publishing the web page.

## M3. Android: offline map, on-phone routing and guidance

**Depends on:** M2. **Gates:** G1 to build, G2 for every phone test, G9 for the road test. Nothing in this milestone starts while G1 is closed.

**Scope**

- **Proof first:** a small app that draws Ouagadougou offline, routes on the phone with Valhalla (valhalla-mobile) and passes the route to Ferrostar. Its result is a go or no-go, recorded in ADR 0001. On a no-go, CoMaps is built and compared (ADR 0002, spike section D) and the project owner decides.
- Kotlin app with MapLibre Native, free and without an account.
- Pack download over Wi-Fi, updates, and user control of area and storage.
- Turn-by-turn guidance with arrival time, rerouting on the phone, and French voice from the phone's speech engine, with an open-source fallback.
- Guidance to a destination that is off the road network.
- Sharing the current position as text when there is no connection.
- Measurements per phone model.

**Requirements**

- Platform coverage and technology stack › Routing and navigation (on-device routing engine); Voice and audio
- Navigation and infrastructure › Universal navigation features; Infrastructure priorities (offline-first, bandwidth, smart caching)
- Offline functionality › Navigation cache system; Offline features
- Business model › Free and paid features (basic offline navigation is free)
- Items deferred to architecture design and development › Validation work (routing engine, speech engine, CoMaps)

**Acceptance tests.** Built and run with the Android Gradle and `adb` tools through `scripts/accept.sh M3`. Measurements follow the spike plan: three runs per route, median reported.

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | G1 | The app builds from a clean checkout and its unit tests pass |
| T2 | G2 | In airplane mode after a restart, the Ouagadougou map draws at street level (A2) |
| T3 | G2 | In airplane mode, the 20 routes of M2 are calculated on the phone and match the M2 distances within a tolerance fixed before the run; times are recorded (A3) |
| T4 | G2 | Ferrostar follows a phone-calculated route from start to arrival with a simulated position (A4) |
| T5 | G2 | French instructions are spoken before each turn in airplane mode, and the fallback voice works when the phone has no French voice (A5) |
| T6 | G2 | After a simulated missed turn, a new route is calculated on the phone and guidance continues; the time is recorded (A6) |
| T7 | G2 | A full trip completes in airplane mode with no network request attempted for routing, map or voice (A7) |
| T8 | G2 | Memory, processor use, storage, battery per hour and route time are recorded for both phones and labelled Tested (A8) |
| T9 | G2 | An interrupted or damaged pack download resumes or is rejected, and the earlier pack still navigates |
| T10 | G9 | A person completes three real trips in Ouagadougou in airplane mode and records any wrong instruction |

**Not included:** accounts and proprietary addresses (M9), motorcycle profile, local-language voices, live traffic. No limit for memory, battery or route time is approved yet; the project owner sets it from the T8 results.

## M4. Properties, street names and house numbers

**Depends on:** M2. **Gates:** G9 for T10 only.

**Scope**

- Open Buildings footprints for the two districts, loaded into the proprietary database with a provenance record each.
- Candidate compounds from road blocks, mapped walls and building spacing, each with a confidence score. Low scores stay in the Mapped state for review.
- Merge, split and correct operations that preserve activated addresses.
- Street chains, including unnamed roads. The architecture says a street's segments share a name, which does not say how to chain roads that have none.
- The six street types with French equivalents, themed names, the content filter and the 5 km uniqueness check.
- Stored direction, odd and even sides, and numbers held as Reserved.
- **Generated street names and house numbers for both districts, shown in a private preview.** The preview is labelled as test data, is served to this machine only, and is separate from the public page of M2.
- A decision record for the cases the prototype leaves open:
  - a property before the first number;
  - a property past the last number, which the prototype labels as a suffix (19A) instead of giving the next number;
  - a property between 5 and 5A, where letters stop following geographic order;
  - a road that changes or disappears in a later OpenStreetMap extract.
- A data-quality report for spike section B.

**Requirements**

- Map contribution › Validation checks (duplicate detection); Rules (property ID, provenance, numbering)
- Address activation states › State definitions (Mapped, Reserved); Rules
- Residential configurations › Supported configurations; Unit-level rules
- Digital address system › Address generation; Street type classification; Smart street naming logic; Intelligent geographic house numbering; Future construction and property changes; Geographic density intelligence; Content filtering for generated names; Character limits

**Acceptance tests**

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | | Hand-made blocks with known compounds are grouped exactly as expected, and a low-confidence candidate never reaches numbering |
| T2 | | Merge, split and correction keep every activated address, write an audit event and never give a number to another property |
| T3 | | Every object has a source, licence and date, and no OpenStreetMap building is in the proprietary database |
| T4 | | The 25 existing prototype tests still pass, apart from any whose expected result the decision record changes by name |
| T5 | | On every numbered street in both districts, numbers are unique, have the right parity and rise with distance |
| T6 | | A second run, and a run on a modified extract, create no duplicate property and change no stored number or direction |
| T7 | | Each open case above gives the result in the decision record, or a named administrator task |
| T8 | | A street with government numbers is skipped and listed, and no public view contains a Reserved number |
| T9 | | Generated names pass the English and French filter, stay within 50 characters, are unique within 5 km and are the same on a second run |
| T10 | G9 | A person checks 50 sampled compounds and 50 entrances per district, and the error rates are recorded (B2 to B4) |
| T11 | | The private preview shows generated names and numbers in both districts with a visible test-data label, refuses a request from any other machine, and none of its data appears in the public page or in a committed file |

**Not included:** numbering outside the two districts, image analysis, learning from regional patterns. Until T10 is done, no claim is made that compounds match real parcels.

**On completion:** remind the project owner about gates G1 and G2, before M9.

## M5. Accounts, units and activation states

**Depends on:** M4. **Gates:** G4 for T11 only.

**Scope**

- Sign-in with a one-time code, by SMS in the apps and by email on the web. Locally, codes are written to a file and never sent.
- Revocable sessions and registered devices.
- Property, unit and occupant records. A resident can add their missing building, which waits for review, and their own unit.
- One service that owns all seven states for units and P-numbers, with a scheduled grace job and a test clock.
- Random P-numbers, relocation, and the free on-site check.
- A first organizational-building check from map categories and keywords.

**Requirements**

- Address activation states › all subsections
- Map contribution › Who can create what (registered user, resident starting activation); Rules
- Residential configurations › Unit-level rules; Mixed-use properties; Privacy P-system
- Regional detection system › Billing country (validation without premium verification)
- Comprehensive organizational building protection › Protected building categories; Fraud prevention process (steps 1 to 3 and 6)

**Acceptance tests**

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | | Every transition in the state diagram works and every other transition is refused |
| T2 | | With the clock moved forward, a unit goes Active, Grace, Inactive, then back to Active with the same address |
| T3 | | In a three-villa compound, one activation leaves the other two Reserved |
| T4 | | With two occupants in a unit, one payment does not make the other person's P-number resolvable |
| T5 | | Relocation deactivates only the person who moved |
| T6 | | P-numbers are unique at a property and never reused |
| T7 | | The on-site check refuses a position outside the configured radius |
| T8 | | No other module's database role can write a state |
| T9 | | A hospital is refused as a residence, while a home above a shop is accepted |
| T10 | | Every state change has an audit event with actor, time and reason |
| T11 | G4 | A code sent through the provider's test mode signs in a test account, and delivery failures are handled |

**Not included:** verification products, trusted contributors, disputes beyond an administrator hold.

## M6. Search, address resolution and signed offline addresses

**Depends on:** M2, M5. **Gates:** none.

**Scope**

- One address parser and formatter, with the Burkina Faso template in French, an optional postal code, and a US template for the testing environment only.
- Exact resolution with a resolvable P-number, uniform refusals, and general street information without one.
- Autocomplete over streets, public places and government-issued addresses only.
- Share links with a random token for an active address.
- Limits per account, device, network address and property, and on server routing and search.
- Signed address records with issue and expiry times, a synchronization endpoint, and a reference client with the expiry and clock rules.
- Language-neutral test files for addresses and signed records, which the Android and iOS apps must pass.
- A generated OpenAPI description.

**Requirements**

- Address activation states › Address resolution and the P-number, including No enumeration of P-numbers
- Digital address system › Address grammar; Character limits; Country-specific address integration
- Navigation and infrastructure › Mixed address type support
- Offline functionality › Offline proprietary address validity, with its controls and technical safeguards
- API rate limiting and abuse prevention › Rate limiting controls; Abuse prevention (scraping protection, free navigation limits, logging)
- US testing mode › Testing capabilities (US postal format); Environment isolation

**Acceptance tests**

| Test | Passes when |
| --- | --- |
| T1 | Every address example in the requirements parses and prints back unchanged, including "1A Orange Road B-P2" |
| T2 | The four rows of the requirements' "What is searched" table give exactly the stated results |
| T3 | No search, suggestion or error reveals a P-number or how many exist at a property |
| T4 | Inactive, suspended, retired and non-existent P-numbers give byte-identical answers, and response times are recorded |
| T5 | A guessing attack is throttled, while a signed-in user on a registered device still resolves the correct address |
| T6 | A mistyped check digit is caught before the server and is not counted as an attempt |
| T7 | Government-issued addresses and places resolve without a P-number and never expire offline |
| T8 | A share link stops resolving when its P-number becomes Inactive |
| T9 | A changed address record is rejected, and an expired one stops resolving until synchronization |
| T10 | A clock set back makes cached addresses expire, and synchronization stops an address that became Inactive |
| T11 | A second implementation in Python passes the same test files |
| T12 | No proprietary address, unit or P-number is found in a city pack |

**Not included:** temporary and live location sharing (1.1), commercial API keys and tiers (1.2), other country templates.

## M7. Pricing, billing and payment providers

**Depends on:** M5. **Gates:** G3 for T9 to T11.

**Scope**

- Plans, country multipliers, currencies, trials and grace periods as settings. Exchange rates are typed in by an administrator.
- Price calculation, pro-rating, and a member price that follows the unit's country, not the payer's.
- A provider-neutral payment module with a local simulator. It copies the asynchronous behaviour described in the pawaPay documentation: pending, signed callback, retries and timeouts.
- Renewal by reminder and payment request, and the link from payment to activation.
- **Gated:** sandbox integration and comparison of the shortlisted mobile money providers, a card provider for payers abroad, and a decision record choosing them (spike section C).

**Requirements**

- Accounts, pricing and billing › Pricing control; Flexible base currency system; Smart multiplier and currency system; Advanced free trial system (duration, expiry, reminders); Grace periods
- Accounts, pricing and billing › Family account system (international pricing rules only)
- Regional detection system › Billing country; Fallback strategy
- Security, backup and privacy › Data security (secure payment processing)
- US testing mode › Environment isolation (No live payments)

**Acceptance tests**

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | | A table of worked examples gives the expected price in XOF and two other currencies, rounded to each currency's smallest unit |
| T2 | | Changing a price, multiplier or trial length in settings changes the next quote only |
| T3 | | Success, refusal, timeout, duplicate, late and out-of-order callbacks each end in the correct state, and an address activates exactly once |
| T4 | | A callback with a bad signature changes nothing and is logged |
| T5 | | A renewal approved during grace keeps the address resolving throughout |
| T6 | | A trial ends in Grace, then Inactive |
| T7 | | A payer in the United States gets the Burkina Faso price for a unit in Ouagadougou |
| T8 | | The local suite passes with outbound network access blocked, and no live mode can be configured |
| T9 | G3 | An Orange Money and a Moov Money sandbox payment each activate a test address, and a refusal does not |
| T10 | G3 | T3 and T4 pass with the chosen provider's sandbox callbacks, and a sandbox refund is recorded |
| T11 | G3 | A test card pays for a unit in Ouagadougou from a payer abroad |

**Not included:** live payments (M12 pilot only), live exchange rates, and the items in D3. All prices used are placeholders.

## M8. Web app

**Depends on:** M6, M7. **Gates:** none.

**Scope**

- React web app with MapLibre: base map, plus a separate overlay for generated street names and Active or Grace house numbers.
- Search, route, French step list, position tracking and recalculation in the browser, free and without an account.
- Sign-in, choosing or adding a building and unit, the on-site check, payment through the simulator and the resulting address.
- Subscription status, renewal, relocation, sharing an active address, data export and deletion request.
- French interface first, with all text in translation files.

**Requirements**

- Business model › Rules; Free and paid features
- Address activation states › Rules (Map display; Navigation; Reactivation; Relocation)
- Map contribution › Who can create what (resident starting activation)
- Navigation and infrastructure › Universal navigation features; Mixed address type support; Navigation infrastructure integration
- Accounts, pricing and billing › Advanced free trial system; Grace periods
- Security, backup and privacy › Privacy and compliance

**Acceptance tests** (browser tests with a simulated position)

| Test | Passes when |
| --- | --- |
| T1 | The map works with every host except this machine blocked, and shows the OpenStreetMap attribution |
| T2 | A visitor without an account finds a landmark and gets a route with French steps, and a simulated drive that leaves the route gets a new one |
| T3 | A full address with an active P-number leads to its entrance, and an inactive one shows the "address not active" notice |
| T4 | House-number labels appear only for Active and Grace units |
| T5 | A destination off the road network shows the remaining distance and direction |
| T6 | A new invented resident goes from sign-in to an active address, and a second anonymous browser then navigates to it |
| T7 | A building added by a resident is not public until it is approved |
| T8 | With the clock moved, the resident sees the reminder, the grace notice and the inactive notice, then renews the same address |
| T9 | A payer far from the unit cannot complete the on-site check |
| T10 | Each user is refused on every other user's records, and signing out ends the session at once on the server |
| T11 | Export contains all of a person's data and nobody else's, and deletion keeps the property and number |

**Not included:** offline navigation in the browser, voice guidance, family screens, verification uploads, messaging.

## M9. Android: accounts, addresses, activation and payment

**Depends on:** M3, M6, M7. **Gates:** G1 to build, G2 for every phone test, G3 and G4 for the real services.

**Scope**

- Sign-in, with the session held in the phone's secure key storage.
- Address search online, and offline from the personal signed cache of saved, received and resolved addresses (ADR 0003).
- Navigation from a proprietary address to the entrance, using the M3 guidance.
- Activation on the phone: building and unit, the on-site check with detection of simulated positions, payment, renewal and relocation.
- Notices for cache refresh, grace and inactive addresses.
- A decision record on whether the app store requires its own billing, from the store's current policy.

**Requirements**

- Address activation states › Address resolution and the P-number; Rules
- Offline functionality › Offline features; Offline proprietary address validity
- Map contribution › Who can create what (resident starting activation)
- Regional detection system › Priority order; Billing country; Edge cases handled
- Accounts, pricing and billing › Advanced free trial system; Grace periods
- Security, backup and privacy › Data security

**Acceptance tests.** Services run on the development machine and the phone reaches them over a local connection.

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | G1 | The app passes every address and signed-record test file from M6 |
| T2 | G2 | An address resolved once online is found in airplane mode and navigated to its entrance |
| T3 | G2 | After expiry, or with the clock set back, that address stops resolving while map, routing and guidance still work |
| T4 | G2 | After synchronization, an address that became Inactive no longer resolves |
| T5 | G2 | Search suggests only public places and the user's own saved or received addresses |
| T6 | G2 | A resident activates an address on the phone with a simulated payment, and the web app then resolves it |
| T7 | G2 | The on-site check refuses a position outside the radius and one the phone reports as simulated |
| T8 | G2 | A changed cache file is rejected, and no session token or address is readable in the app's plain files or logs |
| T9 | G2, G3, G4 | Sign-in by SMS and a mobile money payment both work in the providers' test modes |

**Not included:** temporary and live sharing, messaging, driving-mode message lock (it ships with messaging), verification.

## M10. Administration dashboard

**Depends on:** M4, M5, M6, M7. **Gates:** none.

**Scope**

- Administrator sign-in with a password and a time-based second factor.
- The six named roles, and protection of higher roles from lower ones.
- Activation management, numbering corrections, compound review and the contribution queue.
- Settings for prices, trials, grace, limits, on-site radius and offline validity, per country.
- Country and feature switches.
- Audit log search and redacted export.

**Requirements**

- Admin dashboard › Controls added in Revisions 2 and 3 (pricing, activation, numbering, contribution moderation, offline validity, usage limits, geographic controls, feature toggles); Role-based access control; Admin user management (roles and multi-factor); Comprehensive audit trail system
- Map contribution › Validation checks (rejections return a reason)
- Digital address system › Future construction and property changes (notify on a correction)

**Acceptance tests**

| Test | Passes when |
| --- | --- |
| T1 | A table of every role against every action matches what the server allows, called directly and not only through the screens |
| T2 | No administrator action works without the second factor |
| T3 | A state change without a reason is refused, and one with a reason is logged with before and after values |
| T4 | Changes to price, grace, limits and offline validity take effect in the API |
| T5 | A reviewer merges and splits compounds from the queue |
| T6 | Correcting an active address notifies its resident through the local outbox |
| T7 | A rejected contribution returns its reason to the contributor |
| T8 | Audit search and export are limited by role and contain no sensitive value |

**Not included:** custom roles, bulk user upload, analytics, content scheduling, verification review.

## M11. iOS app

**Depends on:** M9. **Gates:** G6 for everything, G3 and G4 for the real services.

**Scope**

- Swift app with the same features as M3 and M9, using MapLibre Native, Ferrostar and Valhalla on the phone.
- The same city pack, API and test files, with no iOS-only change to the server.

**Requirements**

- Platform coverage and technology stack › Platform coverage (iOS App)
- All requirement sections listed under M3 and M9

**Acceptance tests.** Run with the Xcode test tools.

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | G6 | The app builds from a clean checkout and passes every M6 test file |
| T2 | G6 | In airplane mode, the 20 routes of M2 are calculated on the iPhone, with voice, rerouting and arrival (as M3 T2 to T7) |
| T3 | G6 | Memory, storage, battery per hour and route time are recorded and labelled Tested |
| T4 | G6 | M9 T2 to T8 pass on the iPhone |
| T5 | G6, G3, G4 | M9 T9 passes on the iPhone |

**Not included:** features that Android does not have.

## M12. Security, load, recovery and pilot launch

**Depends on:** M1, M2, M4 to M8 and M10 for the local part; also M3 and M9 for the pilot. M11 is not required for the pilot. **Gates:** G5, G7, G8 and G9 for the pilot part.

**Scope, local part**

- Attack simulations on P-number guessing, harvesting and access control, and the final P-number length in ADR 0007.
- Load tests on this machine and a first operating-cost model.
- Backup and point-in-time restore with the tools PostgreSQL includes.
- Deployment files, monitoring settings and a launch checklist, written but not deployed.

**Scope, gated part**

- A test server, then a separate pilot server, with encryption at rest, monitoring and backups in another location.
- App-store listing limited to the launch country, and a pilot in the two districts.
- The cost benchmark on real hosting, and the price decision by the project owner.

**Requirements**

- API rate limiting and abuse prevention › all subsections that apply to features built here
- Security, backup and privacy › all subsections, apart from end-to-end encryption of messages (2.0)
- Platform coverage and technology stack › Cost structure; Data ownership and licensing (legal review before commercial deployment)
- Deployment and app distribution › Geographic deployment sequence (Phase 1); App-store distribution; Africa-only distribution strategy
- Items deferred to architecture design and development › Validation work; P-number identifiers; First public release

**Acceptance tests**

| Test | Gate | Passes when |
| --- | --- | --- |
| T1 | | Guessing simulations with five and six digits are recorded, and ADR 0007 is updated with the chosen length |
| T2 | | From empty databases, one command runs the whole journey: import, number, activate, pay, resolve, navigate, expire |
| T3 | | Load equal to 1,000 and 10,000 active users is run and labelled Tested; 100,000 and 1,000,000 are calculated and labelled Estimate |
| T4 | | A database restored to a chosen minute matches the original row for row |
| T5 | | Dependency and secret scans have no unresolved high finding |
| T6 | | The launch checklist names an owner and a status for every open item, and every closed gate is on it |
| T7 | G5 | The test server deploys from a clean checkout, T2 passes on it, and it cannot reach the pilot server's data or keys |
| T8 | G5 | A restore drill from the remote backup succeeds, and a stopped service raises an alert |
| T9 | G8 | The legal review, the CIL declaration and the transfer authorization are on file before any real person's data is accepted |
| T10 | G5, G7, G8 | The Android app is offered only in Burkina Faso and installs from the store on a phone |
| T11 | G9 and all above | Pilot residents in both districts activate addresses, and a second person navigates to each one offline. The project owner then decides on public release |

**Not included:** expansion beyond Ouagadougou, releases 1.1 to 2.0. Prices, provider contracts and publication remain decisions of the project owner.

## Pre-check results (2027-01-01)

Checked on the build machine. Nothing was installed on the system.

| Need | Found | Effect |
| --- | --- | --- |
| PostgreSQL with PostGIS | None available | Database tests cannot run locally. Under ADR 0011 they run in the review CI run, until the project owner provides a local one |
| Python | 3.12 and 3.14, with the `uv` package tool | Enough for the pipeline |
| Node.js | None in Linux | A project-local packaged copy is used if it works; otherwise reported |
| Java, for Planetiler | None | The full tile build runs in the review CI run, unless a project-local packaged copy works |
| Browser test libraries | Incomplete | Browser tests (M2 T10, M8) run in the review CI run unless the libraries appear |
| Disk, memory | 952 GB free, 15 GB | Enough |
| GitHub access | Signed in, able to read | Branches and pull requests can be used |
