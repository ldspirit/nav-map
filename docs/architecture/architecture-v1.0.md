# Africa Digital Map Platform — Technical Architecture (Version 1.0)

Nov 28, 2026 · @Luc Dialla

## Summary

The recommended architecture is an offline-first Android app (MapLibre Native, Ferrostar and Valhalla running on the phone), a web app, and one TypeScript API on PostgreSQL/PostGIS with a small self-hosted map stack, launched for Ouagadougou.

- **Input:** the frozen Revision 3.2 requirements. Nothing here adds or removes a requirement.
- **Scope:** the Version 1.0 feature set proposed in the requirements, in Ouagadougou. The data model and service boundaries already allow for every approved requirement that ships later.
- **What this document settles:** the items the requirements deferred to design: the CoMaps evaluation, the routing engine, the house-numbering algorithm, the P-number identifier format, country validation, and offline address validity.
- **Status:** this is a desk design. Three choices need a hands-on spike before they are final: Valhalla with Ferrostar on a mid-range Android phone, the quality of roads and building footprints in Ouagadougou, and the mobile money aggregator.
- **Decisions for the project owner:** the five architecture choices were approved on 28 November 2026, two of them conditionally. See Approval status.

## Approval status

Technical Architecture Version 1.0 is conditionally approved by the project owner as of 28 November 2026, and the technical spike is authorized.

| Decision | Status | Condition |
| --- | --- | --- |
| Personal offline address cache | Approved | None. An unfamiliar proprietary address may need one online lookup before it works offline. |
| Voice guidance from the phone's built-in speech, with an open-source fallback | Approved | None |
| Android and web first, then iOS | Approved | All platforms remain in scope |
| Valhalla and Planetiler | Conditionally approved | Successful technical testing, in particular on-device routing with Ferrostar |
| European hosting | Conditionally approved | Legal compliance, latency, security, infrastructure cost and the necessary regulatory authorizations |

Revision 3.2 remains the frozen functional requirements baseline. Nothing in this document has been independently tested yet; the spike results are recorded in the repository and separate tested results from estimates and documentation-based assumptions.

## System overview

The phone does the map drawing, routing and guidance itself, and calls the API only for accounts, addresses and payments.

```mermaid
flowchart TB
    subgraph Clients
        A[Android app<br/>MapLibre Native, Ferrostar,<br/>Valhalla routing on the phone]
        I[iOS app<br/>same stack in Swift,<br/>built after Android]
        W[Web app<br/>MapLibre GL JS; accounts and<br/>payments for payers anywhere]
    end
    subgraph API[Platform API: one TypeScript service, separate modules]
        M[Accounts - Addressing - Activation - Billing<br/>Search - Contribute - Admin and audit]
    end
    subgraph Services[Self-hosted map services]
        T[Tile server<br/>TileServer GL]
        R[Routing server<br/>Valhalla, online routes]
        P[City packs<br/>downloads for offline use]
    end
    subgraph Data[Data stores]
        C[(Proprietary DB<br/>PostGIS)]
        O[(OSM-derived DB<br/>PostGIS, ODbL)]
        K[(Redis)]
        S[(Object storage)]
    end
    subgraph Pipeline[Map data pipeline: scheduled batch jobs in Python]
        IN[Inputs: OpenStreetMap extract,<br/>Open Buildings footprints]
        J[Addressing jobs: street naming,<br/>geographic numbering]
        OUT[Build outputs: tiles,<br/>routing tileset, city packs]
    end
    Clients -->|API calls over HTTPS| API
    API --> Services
    Services --> Data
    Pipeline -->|loads and refreshes| Data
```

Read it top to bottom: clients call one API, the API and the map services read the data stores, and the batch pipeline at the bottom rebuilds the map data that everything above uses. A payment aggregator and an SMS provider sit outside this picture as the only commercial services.

## Technology choices

Every map, routing and navigation component is open source and self-hosted; the commercial services are limited to payments, SMS and the app stores.

| Component | Choice | Why | Kept in reserve |
| --- | --- | --- | --- |
| Map rendering, web | MapLibre GL JS | Listed in the requirements; vector tiles | Leaflet for light embeds |
| Map rendering, mobile | MapLibre Native | Vector tiles and offline regions on Android and iOS | CoMaps renderer |
| Turn-by-turn guidance | [Ferrostar](https://stadiamaps.github.io/ferrostar/route-providers.html) (BSD-3-Clause) | Open-source navigation SDK for iOS and Android that accepts a custom route provider for local route generation | Guidance built in-house |
| Routing engine | Valhalla, on the server and on the phone through [valhalla-mobile](https://github.com/Rallista/valhalla-mobile) (MIT) | One engine and one routing graph for online and offline use; routing and map matching run against tiles stored on the device | OSRM (server only), GraphHopper |
| Mobile apps | Native Kotlin for Android first, native Swift for iOS second | Ferrostar and valhalla-mobile are Kotlin and Swift libraries | A cross-platform shell, revisited after launch |
| Vector tiles | Planetiler producing the OpenMapTiles schema, served by TileServer GL | Builds a country extract on one machine; schema and server are the ones in the requirements | The OpenMapTiles toolchain |
| API | Node.js with TypeScript, one service split into modules | Listed in the requirements; shares types with the web app | Python |
| Pipeline jobs | Python with PostGIS | Mature geospatial libraries for footprints, street geometry and numbering | None |
| Database | PostgreSQL with PostGIS | Listed in the requirements | None |
| Caching and rate limits | Redis | Listed in the requirements | None |
| Place search | PostgreSQL full-text and trigram search over imported OpenStreetMap places | No extra service to run at launch | A dedicated open-source geocoder later |
| Building footprints | [Google Open Buildings v3](https://sites.research.google/open-buildings/), taken under CC BY 4.0 | Covers Burkina Faso; offered under CC BY 4.0 or ODbL at the user's choice, so the attribution-only licence can be used for proprietary data | OpenStreetMap buildings (ODbL, kept separate), field surveys |
| Voice guidance | The phone's built-in text-to-speech in French, with eSpeak NG as the open-source fallback (proposed) | Works offline at no server cost | A neural open-source engine for local languages |
| Payments | A mobile money aggregator covering Orange Money and Moov Money, plus card checkout on the web | One integration for both wallets; the aggregator is chosen in the spike | Direct operator integrations at higher volume |
| Hosting | A European virtual server provider at launch (proposed) | Low cost; navigation runs on the phone, so server distance matters little | Hosting in the region if law or latency requires |

Two choices differ from the stack named in the requirements, within the allowance to evaluate open-source alternatives: Valhalla becomes the primary routing engine in place of OSRM, and Planetiler builds the tiles.

## CoMaps evaluation

Recommendation: do not build the product on a CoMaps fork; keep it as a reference and as the fallback if the on-device Valhalla spike fails.

### What CoMaps offers

- A complete offline app for Android and iOS: maps, search, turn-by-turn navigation and voice guidance.
- An Apache 2.0 licence on the [app code](https://github.com/comaps/comaps), which permits a proprietary fork.
- Self-hosting of map files, supported since late 2025.

### What it would cost to build on

- **Language:** about two thirds of the codebase is C++. Accounts, subscriptions, activation states and P-number resolution would have to be added inside that core and in two native interfaces.
- **Map format:** CoMaps uses its own map file format. Its [self-hosting guide](https://www.comaps.app/support/how-can-i-host-a-custom-map-server-for-downloads/) says a self-hosted server so far has to serve the same files CoMaps provides, and the list of regions is still hard-coded in the app. The map generator is in the repository and can run on a custom extract, but our generated streets would have to be written into its input and shipped inside map files every user downloads whole.
- **Web:** there is no web app, and the web app is required for accounts and for payers outside Africa.
- **Proprietary data:** address records would have to be packed into map files that are distributed whole, which conflicts with the rule that P-numbers are never enumerable.

### Why the recommended stack is the better fit

- The same capabilities come from smaller parts (MapLibre, Ferrostar, Valhalla) with the product logic written in Kotlin, Swift and TypeScript.
- Proprietary addresses stay on the server and in a per-device cache, outside the map files.
- One tile set and one routing graph serve the web app, the mobile apps and the API.

This evaluation is from documentation and source layout, not from a build. The spike includes compiling CoMaps once, so the fallback is known to be real.

## Map data pipeline

A scheduled batch pipeline turns open data and validated contributions into map tiles, a routing graph, reserved addresses and offline city packs.

1. **Fetch the OpenStreetMap extract** for Burkina Faso on a schedule.
2. **Load OpenStreetMap roads, places and existing addresses** into the OSM-derived database.
3. **Load Open Buildings footprints** for the launch area into the proprietary database, filtered by the dataset's confidence score. The dataset gives each building a footprint polygon and a confidence score, and no address or building type.
4. **Merge validated contributions** (buildings, roads, corrections) into the proprietary layer, each with a provenance record.
5. **Run the addressing jobs:** property identification, street naming and geographic numbering (see Addressing engine).
6. **Build the outputs:** vector tiles, the Valhalla routing tileset and the offline city packs.
7. **Publish with a version stamp.** Phones pick up new packs on Wi-Fi.

### Keeping the two data families apart in the outputs

- **Base map tiles** are built from OpenStreetMap only.
- **Generated street names and house-number labels** are served as a second, separate overlay tile source built from the proprietary database. The map draws both sources together.
- **House-number labels** in the overlay include only units in the Active or Grace state.

### Routing data

- The first prototype routes over OpenStreetMap roads only.
- **Priority item:** the platform must eventually navigate over validated roads that are absent from OpenStreetMap. The licensing and technical questions of adding independently collected roads to the routing graph are to be resolved before commercial deployment.
- **Measure the gap:** in each test district the spike measures the share of buildings farther than a set distance from the OpenStreetMap road network. Where the gap materially affects navigation quality, it must be closed before commercial deployment.
- **Options to assess:** one merged routing graph, with legal advice on whether merging affects the proprietary status of contributed roads; or contributing selected roads to OpenStreetMap, which would need an owner decision because contributions are otherwise kept proprietary.
- Until then, where the destination is off the road network, navigation ends at the nearest road point and shows the remaining distance and direction to the entrance.

## Addressing engine

The addressing engine assigns every identified property a permanent house number from its position along its street, and gives every subscribed occupant a random P-number.

### Property and compound identification

- A building footprint is never treated as a land parcel or a property on its own. In Burkina Faso one compound commonly holds several mini-villas, studios, shops and other structures.
- **Consolidate first:** footprints are grouped into candidate compounds before any house number is permanently assigned. Grouping uses the blocks formed by roads, mapped walls and fences where they exist, and the spacing between buildings.
- **Confidence gate:** each candidate carries a confidence score. Blocks below the threshold stay in the Mapped state for review and are not numbered automatically.
- **Review tools:** residents, verified owners and administrators can merge, split and correct properties.
- **What the model supports:** several footprints in one property, several residential and commercial units, shared and independent entrances, merging, subdivision and administrative corrections.
- **Activated addresses are preserved** through every merge, split and correction; changes use suffixes and unit designators.

### House-numbering algorithm (proposed)

1. **Define the street.** A street is a connected chain of road segments that share a name, whether government-issued or generated.
2. **Fix its direction once.** Numbers start at the northern end of a street that runs mostly north to south, and at the eastern end otherwise. The direction is stored with the street and never changes.
3. **Attach each property to one street:** the street its entrance faces when an entrance point is known, otherwise the nearest street to the footprint.
4. **Measure position.** Project the attachment point onto the street centre line to get the distance from the start and the side, left or right.
5. **Walk the properties in order of distance.** The left side takes odd numbers and the right side even numbers.
6. **Keep the two sides in step.** A property receives the smallest number of its side's parity that is higher than the last number on its own side and no lower than the last number on the opposite side minus one. Facing properties therefore carry neighbouring numbers, and skipped numbers are left unused.
7. **Store the result as Reserved.** A stored number is never recomputed. A property added later between two numbered ones takes a letter suffix from its lower neighbour on the same side (5A, 5B).

Example of step 6: if the left side has reached 1 and the right side has reached 6, the next left-side property receives 5, not 3.

### Rules around the algorithm

- **Government numbers win.** A street that already carries government house numbers is not numbered automatically; an administrator handles it.
- **Collisions are impossible by construction.** The database enforces one property per combination of street, number and suffix.
- **Street names** stay unique within 5 km, as the requirements state.
- **No street nearby.** A property with no street within a configurable distance stays in the Mapped state until a road is contributed.
- **Corrections** by administrators are logged, and they never reassign a number to another property.

### P-number format (proposed)

- **Shape under evaluation:** the letter P, six random digits and one check digit, for example P4821375. The earlier proposal of five random digits is the shorter alternative.
- **Security:** six random digits give 1,000,000 possibilities per property. The check digit only detects typing errors and adds no security.
- **Final length** is set by security testing, balancing usability, memorability and resistance to guessing.
- **Generation:** a cryptographically secure random generator, with collisions prevented by a uniqueness rule in the database.
- **Scope:** unique within its property, never reused for another person at that property.
- **Not a credential:** a P-number is never treated as a password or used to authenticate anyone. Knowing one only lets a person navigate to the address.
- **Guessing arithmetic:** at 10 failed attempts per property per hour, trying 1,000,000 combinations would take 100,000 hours, more than 11 years. The limit is an administrator setting.
- **Typos:** the app checks the check digit before calling the server, so an honest typing mistake does not count as a guessing attempt.

## Search and address resolution

A proprietary residential address resolves only on an exact match that includes a resolvable P-number, and no search path ever lists P-numbers.

### How a search is answered

1. **Parse** the text with the address grammar from the requirements.
2. **No P-number in the text:** return the street and the approximate block only, never the property's entrance.
3. **P-number present:** the app validates the check digit, then the server looks up the exact combination of street, number, unit and P-number.
4. **Resolvable** (Active or Grace): return the destination.
5. **Anything else:** return the same "address not active" answer whether the P-number is inactive, suspended, retired or does not exist, so the answer reveals nothing.

### Protections

- **Autocomplete index:** holds streets, public places and government-issued addresses. Unit addresses and P-numbers are never loaded into it.
- **Saved and received addresses** are suggested from the phone's own cache, not from the server index.
- **Rate limits** are layered per account, per device, per network address and per property, counted in Redis with administrator-set thresholds. Only failed attempts are counted.
- **Shared links** carry a random token, not the address text. A link resolves only while the P-number behind it is resolvable.
- **Government-issued addresses** and ordinary places resolve freely through the OpenStreetMap-derived data.

### Protecting legitimate users from lockout

- A property-level limit never refuses a correct lookup outright. When it is reached, lookups for that property require a signed-in account on a registered device, and anonymous guessing stops.
- Shared links and addresses already in a phone's cache keep working, because they do not pass through the guessing limits.
- Answers to anonymous clients stay uniform, so they reveal neither that a limit was reached nor whether a P-number exists.

## Accounts, activation and payments

Activation is driven by one state service, payments go through a provider-neutral billing module, and a member's country is validated by a free on-site check.

### Accounts

- **Sign-in:** phone number with a one-time code by SMS in the apps, and email for web payers (proposed).
- **Three separate records:** the payer, the member who lives at the unit, and the unit itself. A family plan links one payer to many members.
- **Billing is not access:** the payer's record holds no link to a member's documents, messages or location.

### Activation states

- One service owns every state change for units and P-numbers; no other module writes those fields.
- A scheduled job moves subscriptions from Active to Grace and from Grace to Inactive using the administrator's settings.
- Every transition writes an audit event with the actor and the reason.

### Payments

- **Configuration in the database:** plans, prices, multipliers, fees, trials and grace periods are rows an administrator edits. None is in code.
- **Mobile money** through one aggregator that covers Orange Money and Moov Money. Payment is confirmed by the aggregator's server callback, never by the app alone.
- **Card checkout on the web** for international payers.
- **Renewals:** mobile money generally has no automatic recurring charge, so a renewal is a reminder followed by a payment request the member approves. This is to be confirmed with the chosen aggregator; the grace period absorbs late approvals.
- **Aggregator candidates** for the spike: Ligdicash, CinetPay and pawaPay. As one reference point, [pawaPay's Burkina Faso launch note](https://pawapay.io/blog/pawapay-live-in-burkina-faso) from June 2024 lists collection fees of 3.3% on Orange and 3% on Moov.
- **App stores:** whether a subscription sold inside the Android or iOS app must use the store's own billing has to be checked against current store policies before launch. Web checkout works either way.

### Country validation (proposed)

- **The price follows the unit's country.** A unit is a physical place, so its country is a fact of the map, not a claim by the payer.
- **On-site activation check:** at activation the member's phone must be at the unit's location, within an administrator-set radius, with checks against simulated locations.
- **No fee and no documents:** this is not a verification product and never requires premium verification.
- **Payers abroad** cannot complete activation remotely; the member, or someone acting for the member at the unit, completes the check. This is what prevents a payer from buying low-priced addresses that nobody lives at.

## Offline design

Maps and navigation work fully offline from a city pack, while proprietary addresses work offline only from a signed, expiring cache held on each phone.

### City pack

- **Contents:** the vector map tiles, the Valhalla routing tileset and a place-search index of streets, public places and government-issued addresses.
- **No proprietary residential addresses** are inside a pack.
- **Never expires for navigation:** positioning, routing and turn-by-turn guidance keep working from an old pack.

### Per-device address cache

- **What it holds:** only the proprietary addresses this user saved, received through a link, or resolved while online.
- **Signed records:** each record carries an issue time and a valid-until time and is signed by the server. The app accepts a record only if the signature verifies.
- **Expiry:** after valid-until, the record stops resolving until the phone synchronizes. The validity period is an administrator setting, per country.
- **Refresh:** on every connection the phone re-checks the activation status of its cached records.
- **Clock changes:** the app stores the last server time it saw. If the phone's clock reads earlier than that, cached records are treated as expired until the next synchronization.

### Why a personal cache and not a regional directory

A directory of all proprietary addresses on every phone could be searched offline with no rate limit, which would defeat the ban on P-number enumeration. The personal cache is the approved design. Its accepted limitation is that an unfamiliar proprietary address may need one online lookup before it is available offline. Saved and previously resolved addresses stay usable for their validity period, and offline maps, positioning and navigation never depend on the cache.

## Data architecture

OpenStreetMap-derived data and proprietary data live in two separate databases that are never joined into shared tables.

### Two databases

- **OSM-derived database:** roads, places, OpenStreetMap buildings and existing addresses, refreshed from extracts and kept under ODbL.
- **Proprietary database:** properties, units, generated streets, house numbers, P-numbers, accounts, subscriptions, contributions and provenance.
- **Links between them** are by coordinates or OpenStreetMap identifiers only, never by copying rows across.
- Separation supports the licensing position but does not guarantee it; the legal review in the requirements still applies.

### Main entities in the proprietary database

| Entity | Holds | Notes |
| --- | --- | --- |
| Property | Permanent ID, footprint, entrance point, street attachment | Place data only; no personal data |
| Unit | Unit designator, type (residential or commercial), activation state | Supports mixed-use properties from the start |
| Street | Name, source (government, OpenStreetMap or generated), stored direction | Generated names are permanent |
| Address number | Number, suffix, side, distance along the street | Unique per street; never reassigned |
| Occupant link | Person, unit, P-number, state, validity dates | Personal; removed on a deletion request |
| Account and family plan | Payer, members, plan, billing country rules | Payer and member are separate records |
| Subscription and payment | Plan, period, provider reference, status | Prices come from configuration tables |
| Verification | Type (identity, residential or ownership), badge category, expiry | A residential record never implies ownership |
| Contribution | Proposed object, status, reviewer | Feeds the proprietary layer after validation |
| Provenance | Source, licence and date for each geographic object | Required for every object |
| Temporary share | Token, location, expiry | Never linked to a P-number |
| Audit event | Actor, action, redacted before and after values | Append-only |
| Configuration | Prices, multipliers, limits, durations, thresholds | Edited by administrators |

Place records and personal records are kept in different tables, so a deletion request removes the person's links and leaves the property and its reserved number intact. The database design document turns this list into tables, keys and constraints.

## Security, privacy and audit

Personal data is encrypted in transit and at rest, administrative access is role-based with multi-factor sign-in, and Burkina Faso's data protection law requires formalities before launch.

### Controls

- **Transport and storage:** TLS on every connection; database and backups encrypted at rest; verification documents encrypted file by file.
- **Administrative access:** role-based permissions and multi-factor authentication, as the requirements state.
- **Audit log:** an append-only store. Sensitive values are redacted when the event is written, the log is encrypted, access is limited by role, exports are redacted, and retention is a setting.
- **Enumeration defences:** exact-match resolution, uniform "not active" answers and layered rate limits (see Search and address resolution).
- **Location checks:** the on-site activation check rejects simulated locations where the platform can detect them.
- **Secrets:** payment keys, signing keys and database credentials are held in a secrets manager, separate for each environment.

### Data protection law in Burkina Faso

This is a reading of [Law No. 001-2021/AN](https://assembleenationale.bf/storage/Loi/kDsWHXOTUCQFVESChh8BlBdiZnCrdTsOpXe1rzmH.pdf), not legal advice; a lawyer or the regulator must confirm it.

- **Regulator:** the Commission de l'Informatique et des Libertés (CIL).
- **Formalities:** processing is subject by default to a declaration to the CIL before it starts (Articles 26 and 27).
- **Transfers abroad:** sending personal data to another country requires CIL authorization, an adequate level of protection in the destination, and safeguards including encryption (Articles 31 and 42).
- **Localization:** the text requires hosting in Burkina Faso for identifiable health data only (Article 37); it sets no general localization rule.
- **Consequence:** hosting in Europe is a transfer abroad, so the CIL declaration and the transfer authorization belong on the launch checklist.

## Infrastructure and environments

Three fully separate environments run the same small set of servers, and the launch setup is the baseline for the cost benchmark.

### Environments

- **Development, testing and production** each have their own servers, databases, storage, credentials and API keys.
- **Testing never touches production:** no production database access, synthetic accounts only, payment providers in test mode, and test addresses that cannot reach the production address database.
- **US testing mode** from the requirements runs in the testing environment.

### Launch setup (a starting point to measure, not a cost estimate)

- **Development** runs on the developer's machine and in CI, with synthetic data only.
- **Testing:** one small virtual server running every service with Docker Compose, in its own account.
- **Pilot production:** one server for the API, the databases and the map services, in a separate account with separate credentials.
- **No early scaling:** workloads move onto more servers only when security, reliability or performance measurements justify it.
- **Object storage** for documents, backups and city packs, with separate buckets and keys per environment.
- **A content delivery layer** in front of tiles and packs once download volume justifies it.
- **Isolation stays strict** on this economical setup: no shared databases, credentials, keys or networks between development, testing and production.

### Benchmark plan

The requirements call for costs at 1,000, 10,000, 100,000 and 1,000,000 active navigation users before any price is set.

| What is measured | How |
| --- | --- |
| Bandwidth per active user per month | City pack downloads and updates, tile requests from the web app |
| API requests per active user per day | Search, address resolution, status synchronization |
| Share of routes computed on the server | Should stay small, because routing runs on the phone |
| Database and storage growth | Properties, addresses, documents and packs per city |
| Cost per active user | Server, storage and bandwidth cost divided by active users at each level |

The benchmark runs a synthetic load against the testing environment at each user level and reports cost per active user.

## Engineering selections

Each selection below is open source or already part of the project's tooling, runs on one server, and avoids microservices.

| Area | Selection | Why | Reserve |
| --- | --- | --- | --- |
| Web application | React with TypeScript, built with Vite as a static site | No server runtime to operate; MapLibre GL JS integrates directly | A server-rendered framework if public pages need it |
| Backend framework | Fastify with TypeScript, each module a plugin | Small, with schema-validated routes and an OpenAPI description generated from the same schemas | NestJS |
| Database access | Kysely for typed queries, with hand-written SQL for PostGIS | Keeps spatial SQL explicit | Plain SQL throughout |
| Authentication | Passwordless sign-in: a one-time code by SMS in the apps and by email on the web. Administrators use a password plus a time-based second factor. | No user passwords to store; meets the multi-factor requirement for administrators | Passkeys later |
| Sessions | Opaque session tokens held server-side in Redis; secure cookies on the web and the platform keystore on Android | A session can be revoked at once; no long-lived signed tokens | None |
| Secrets | SOPS with age keys, one key per environment; GitHub Actions secrets for CI | Encrypted in the repository, with no secrets server to run | HashiCorp Vault if the team grows |
| Object storage | Any S3-compatible store, starting with the hosting provider's | A standard interface, so the provider can change | A self-hosted S3-compatible server |
| CI/CD | GitHub Actions for tests, scans and builds; deployment with Docker Compose over SSH | The repository is already on GitHub; one deployment unit per environment | A deployment tool such as Kamal |
| Unit and integration tests | Vitest for the API against a real PostGIS container; pytest for the pipeline; JUnit for Android | Tests run against the real database engine | None |
| End-to-end tests | Playwright for the web app; Compose UI tests for Android | Covers sign-up, activation, payment and search flows | Maestro for Android flows |
| Dependency and vulnerability scanning | Dependabot, OSV-Scanner and gitleaks in CI; Trivy on container images | Covers dependencies, known vulnerabilities, leaked secrets and images | None |
| Monitoring | Prometheus and Grafana with host and PostgreSQL exporters; Uptime Kuma for availability checks | Open source and light enough for one server | Loki for logs when volume justifies it |
| Database migrations | dbmate with plain SQL migration files, one set per database | One tool for both databases, usable from the API and the pipeline | None |
| Backup and recovery | pgBackRest with daily full backups and continuous log archiving to object storage in another location, plus a scheduled restore drill | Point-in-time recovery, and backups that are proven to restore | WAL-G |
| Architecture decision records | Numbered Markdown files in `docs/adr/`, one per decision, with status and date | Decisions stay with the code | None |

### Notes on the selections

- **Restore drills** run inside the production account in a temporary, isolated instance that is destroyed afterwards, so production data never enters the testing environment.
- **Recovery targets** (how much data may be lost and how fast service returns) are set after the benchmark.
- **Commercial services** in this list are limited to GitHub and an SMS provider, on top of payments and the app stores named earlier.
- These are selections on paper. A selection is replaced through a decision record if the build shows it does not fit.

## Technical spike

The spike is authorized, and its plan and results are kept in the repository under `docs/spike/`.

| Area | What is validated | Where it can run |
| --- | --- | --- |
| Mapping and navigation | Offline Ouagadougou map on Android; routes computed on the phone with Valhalla; Ferrostar guidance with voice; rerouting after a missed turn; operation with no connectivity; memory, storage, CPU, battery and routing time | CI builds the app; the measurements need representative Android phones in someone's hands |
| Geographic data quality | Road coverage in two districts; Open Buildings accuracy; compound identification limits; entrances and road connectivity; the numbering algorithm | A computer that can download the OpenStreetMap extract and the footprints |
| Payments | Ligdicash, CinetPay and pawaPay: Orange Money and Moov Money, fees, payment confirmation, refunds, recurring limits, international cards | Documentation review first; sandbox tests need a merchant account with each provider |
| Alternative foundation | A CoMaps build, its licence, its map generation and its fit for proprietary addressing | A build machine or CI |

Results distinguish what was tested from estimates, documentation-based assumptions and unverified claims.

## Repository layout and build order

The nav-map repository holds every part of the platform in one place, and the build starts with a short spike that tests the three unproven choices.

### Layout

- `docs/` - requirements, this architecture, the database design
- `services/api/` - the TypeScript API and its modules
- `services/pipeline/` - the Python map and addressing jobs
- `apps/android/` - the Kotlin app
- `apps/web/` - the web app
- `apps/ios/` - the Swift app
- `apps/admin/` - the administration dashboard
- `packages/shared/` - types and the address grammar shared by the API and the web app
- `db/` - migrations for both databases
- `infra/` - environment definitions and deployment scripts

### Build order

1. **Spike:** a throwaway Android prototype that draws Ouagadougou offline, computes a route on the phone with Valhalla and guides it with Ferrostar; a check of road and footprint quality in two districts; a test payment in an aggregator's sandbox; one CoMaps build.
2. **Database design** and migrations.
3. **Map pipeline:** OpenStreetMap import, footprints, tiles and routing tileset for Ouagadougou.
4. **Addressing engine:** street naming and numbering for one pilot district, reviewed by hand.
5. **API core:** accounts, activation states, search and resolution with rate limits.
6. **Payments and configuration:** aggregator integration, plans and prices as settings.
7. **Android app:** map, search, navigation, city packs, activation with the on-site check.
8. **Web app:** accounts, family plans and payments, plus map search.
9. **Administration dashboard:** the essential controls for Version 1.0.
10. **iOS app.**
11. **Benchmark and security testing,** then pricing research.

No dates are attached; the spike result decides how long steps 3 and 7 take.

## Risks and owner decisions

The five architecture choices are approved, two of them conditionally (see Approval status), and five technical risks are handled by the spike or the launch checklist.

### Technical risks

| Risk | Why it matters | Handling |
| --- | --- | --- |
| Valhalla on the phone with Ferrostar is unproven for this project | Ferrostar's documentation covers custom local route providers but does not describe on-device Valhalla | Spike first; CoMaps is the fallback |
| Footprints are buildings, not parcels | Compounds appear as several properties until merged | Consolidate compounds before numbering; measure the limits in two districts during the spike |
| Routing over contributed roads may affect their licence status | They would be merged with OpenStreetMap data in one graph | Prototype on OpenStreetMap roads only; resolve the licensing and technical questions before commercial deployment |
| Mobile money renewals are not automatic | Each renewal needs the member's approval | Reminders, a payment request and the grace period |
| App-store rules on in-app subscriptions | Store billing could be mandatory inside the apps | Check current policies before launch; web checkout exists in any case |

## Sources

Pages opened for this document on 28 November 2026:

- [Google Open Buildings](https://sites.research.google/open-buildings/) - licence, coverage and dataset contents
- [CoMaps: hosting a custom map server](https://www.comaps.app/support/how-can-i-host-a-custom-map-server-for-downloads/) - limits of self-hosted map files
- [Ferrostar: route providers](https://stadiamaps.github.io/ferrostar/route-providers.html) - custom and local route providers
- [valhalla-mobile](https://github.com/Rallista/valhalla-mobile) - on-device routing capabilities and licence
- [Law No. 001-2021/AN](https://assembleenationale.bf/storage/Loi/kDsWHXOTUCQFVESChh8BlBdiZnCrdTsOpXe1rzmH.pdf) - personal data protection in Burkina Faso
- [pawaPay live in Burkina Faso](https://pawapay.io/blog/pawapay-live-in-burkina-faso) - operators covered and collection fees

The CoMaps licence and language mix come from its repository listing. Statements about Valhalla, Planetiler, MapLibre and mobile money renewals that carry no link are from general knowledge and are to be confirmed in the spike.
