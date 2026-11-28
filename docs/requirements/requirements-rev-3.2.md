# Africa Digital Map Platform — Master Requirements Document (Revision 3.2)

Nov 27, 2026 · @Luc Dialla

## About this revision

Revision 3.2 is the frozen functional requirements baseline. It incorporates the eight approved design decisions, the audit corrections of Revision 3.1 and seven further approved decisions. The fundamental principle is unchanged: **permanent address reservation does not mean permanent free address activation.**

### Revision history

| Revision | What changed |
| --- | --- |
| 1 | Original requirements document, which ended mid-heading at Abuse Prevention |
| 2 | Modified hybrid model: free mapping and paid address activation; activation states; contribution rules; review corrections |
| 3 | Eight approved design decisions: geographic numbering, mandatory P-number, family accounts across properties and countries, no emergency access at launch, temporary address controls, offline address validity, proprietary contributions, progressive deployment |
| 3.1 | Corrections from the comparative audit: no P-number enumeration in search, resolution during Active and Grace only, occupant-level relocation, limits of link expiry, free basic navigation for every plan and trial, isolated test environments. No new decisions. |
| 3.2 | Frozen functional requirements baseline. Seven approved decisions: web-based international family accounts, pricing by member's country of residence, flexible address length, audit log privacy safeguards, distinct verification types within the four badges, mixed-use properties, random numeric P-numbers. |

### Revision 3 changes

| Decision | What was approved | Sections updated |
| --- | --- | --- |
| 1. Intelligent geographic house numbering | Numbers follow geographic position, with odd and even sides, and are privately reserved before anyone subscribes | Digital address system; Address activation states; Map contribution |
| 2. Mandatory active P-number | An exact proprietary residential address resolves only through an active P-number | Business model; Address activation states; Residential configurations; Navigation |
| 3. Family accounts across properties and countries | One billing account covers members at different properties, cities and countries | Pricing and billing; Regional detection; Residential configurations |
| 4. No special emergency access at launch | Inactive addresses resolve for no one; institutional access is a future proposal | Address activation states; Proposed future features |
| 5. Controlled temporary address generation | Temporary addresses expire, cannot auto-renew and cannot replace a paid address | Location sharing; Admin dashboard |
| 6. Configurable offline address validity | Cached proprietary address records expire until re-synchronized; offline navigation itself never expires | Offline functionality; Admin dashboard |
| 7. Proprietary geographic contributions | Contributed and independently collected data stays in the platform and is not published to OpenStreetMap | Technology stack; Map contribution |
| 8. Progressive development and deployment | Ouagadougou first, then Burkina Faso, West Africa, Africa and beyond; features released in versions | Deployment and app distribution; Admin dashboard |

### Revision 3.2 decisions

| Decision | Sections updated |
| --- | --- |
| 1. International family account management and payments through the web application | Family account system; Deployment and app distribution |
| 2. Pricing by each member's validated country of residence, configurable international processing fees, no mandatory diaspora surcharge, and country validation without premium verification | Regional detection; Family account system |
| 3. Flexible address length, with 75 characters as a display target | Character limits |
| 4. Audit log privacy safeguards | Comprehensive audit trail system |
| 5. Four badge categories preserved, with identity, residential and property ownership verification distinguished | Verification |
| 6. Mixed-use properties with independent commercial and residential units | Residential configurations; Organizational building protection |
| 7. Random numeric P-numbers in place of sequential ones | Privacy P-system; Address activation states |

**Baseline freeze.** Revision 3.2 is frozen. Remaining technical decisions, infrastructure benchmarking, security testing, pricing research and implementation details are handled during architecture design and development, and do not trigger another general requirements review. No additional mandatory feature enters this document without the project owner's explicit approval. Future improvements are recorded in the separate Backlog tab.

### How to read requirement status

- **Approved requirement:** stated as a plain requirement.
- **Proposed implementation detail:** marked "proposed"; not final until the project owner approves it.
- **Future feature:** listed under Proposed future features; not approved for implementation.
- **Unresolved technical decision:** listed under Items deferred to architecture design and development.
- **Configurable parameter:** prices, usage limits, durations and thresholds are never fixed in this document; the administrator sets them.

### Revision 2 changes

Every requirement from the original document is kept unless it appears in the tables in this section.

| Change | Where it lands | Status |
| --- | --- | --- |
| Free mapping, paid address activation | Business model; Address activation states | Decided |
| Activation at residential-unit level; African residential configurations | Residential configurations | Decided |
| All prices admin-configurable, no committed price, verification priced separately | Pricing and billing; Verification | Decided |
| Offline-first navigation, self-hosting, bandwidth optimization, caching, usage limits | Navigation and infrastructure | Decided |
| CoMaps evaluation, cost benchmarking, full operating-cost model, willingness-to-pay validation | Technology stack; Unresolved decisions | Decided |
| Motorcycle navigation and fleet management held as proposals | Proposed future features | Decided |
| Activation state definitions | Address activation states | New, requested |
| Who can create buildings | Map contribution | New, requested |
| Stack corrections: text-to-speech, on-device routing, map renderer, street imagery | Technology stack | Review correction |
| Wording fixes where the original contradicted itself: encryption scope, "works with any navigation app", price lock versus country change, "zero commercial dependency", cost claims | Security; Location sharing; Pricing and billing; Technology stack | Review correction |
| Billing-country detection ranked separately from feature detection | Regional detection | Review correction |
| Localisation: km/h, local emergency numbers, African academic domains, francophone address templates, formal address grammar | Communication; Pricing and billing; Digital address system | Review correction |
| Abuse prevention section completed (the original stopped mid-heading) | API rate limiting | Review correction |
| House numbering method | Digital address system; Unresolved decisions | Resolved in Revision 3 (Decision 1) |

**Status key for the Revision 2 table.** Decided: instructed by the project owner. Review correction: from the requirements review; reverse any that are not wanted. Open: not yet decided, so the original text stands.

## Platform coverage and technology stack

The platform ships as four products on a self-hosted, open-source map stack with no per-request mapping fees.

### Platform coverage

- **Web App** (desktop version)
- **Android App**
- **iOS App**
- **API Service** (for third-party integration)

### Core philosophy

- **No dependency on commercial mapping, routing or geocoding APIs.** Services with no open-source substitute remain commercial: payment processors, app stores, push notifications, SMS, exchange-rate feeds and satellite imagery.
- **Complete technology independence** and cost control for the map stack
- **100% open source** foundation with proprietary enhancements
- **African-optimized** infrastructure and features

### Mapping and visualization

- **OpenStreetMap** - primary map data source, free under the ODbL licence (attribution required)
- **MapLibre GL JS** (web) and **MapLibre Native** (Android, iOS) - open-source vector map rendering with offline packs. This replaces Leaflet as the main renderer; Leaflet stays available for lightweight web embeds.
- **OpenMapTiles** - self-hosted vector tile schema
- **TileServer GL** - open-source tile serving engine
- **CoMaps evaluation** - assess CoMaps (the Apache 2.0 community fork of Organic Maps) and its self-hosted map-generation tools as a possible base for the mobile apps and offline navigation, subject to licensing and technical validation

### Routing and navigation

- **OSRM** (Open Source Routing Machine) - server-side turn-by-turn routing
- **GraphHopper** - alternative open-source routing engine
- **On-device routing engine** - required for offline turn-by-turn, because OSRM runs only on a server. Candidates: Valhalla, GraphHopper, or the CoMaps engine; selected during the CoMaps evaluation.
- **Custom algorithms** for African road conditions and connectivity

### Database and backend

- **PostgreSQL + PostGIS** - spatial database for addresses and geographic data
- **Node.js/Python** - backend API development
- **Redis** - caching and session management

### Street-level imagery

- **OpenStreetCam/KartaView** - optional integration. It is owned by a commercial company, so it must not be a launch dependency.
- **Custom collection system** - own cameras and drone imagery
- **Community contributions** - user-uploaded location photos

### Voice and audio

- **eSpeak NG** - maintained successor of eSpeak, open-source text-to-speech
- **Neural text-to-speech** - Mozilla TTS is discontinued, so a maintained open-source engine must be selected (candidates include Piper and the community fork of Coqui TTS)
- **Festival** - speech synthesis system
- **Selection criterion:** coverage of French and the local languages of each launch country

### Data ownership and licensing

**Ownership:**

- Independently collected geographic information and eligible user-contributed data remain proprietary to the platform.
- OpenStreetMap continues to be used as an external geographic data source.
- Eligible user-contributed roads, buildings, paths and geographic corrections are retained within the proprietary mapping ecosystem.
- The proprietary geographic database is not voluntarily published to OpenStreetMap.
- Generated street names, house numbers, residential unit identifiers, P-numbers and other proprietary addressing information are protected.
- Private customer information and personal verification records are never published to external mapping databases.
- Provenance records identify the source of each geographic object.

**Permitted data sources:**

- User contributions
- Independent field surveys
- Legally usable satellite-derived datasets
- Independently collected imagery
- Government datasets where authorized
- Proprietary geographic processing
- Administrative mapping operations

**Legal and licensing safeguards:**

- The database architecture must comply with OpenStreetMap's ODbL licensing obligations.
- Proprietary data must be appropriately separated from externally licensed geographic data.
- Database separation alone does not automatically guarantee exemption from share-alike requirements.
- User contribution terms must grant the platform sufficient rights to use, modify and distribute contributed information.
- Third-party geographic datasets must undergo licensing review before integration.
- A legal review of data ownership, provenance and licensing must be completed before commercial deployment.

### Cost structure

- **No cost figures are committed.** The original estimates (development $100,000-200,000, hosting $1,000-3,000 per month) are unvalidated and kept only for reference.
- **Benchmark first:** measure infrastructure cost at 1,000, 10,000, 100,000 and 1,000,000 active navigation users before any financial projection.
- **No per-request fees** for maps and routing - usage is limited by hosting capacity, not per-call pricing
- **Full operating-cost model** must include hosting and bandwidth, payment processing fees, applicable app-store commissions, verification costs and other operating expenses
- **Independence** from Big Tech pricing control for the map stack

### Competitive advantages

- **Proprietary digital addressing** (the unique P-system)
- **African-specific optimizations** (offline, rural coverage)
- **Technology moat** - cannot be disrupted by external mapping API changes
- **Predictable economics** - costs scale with infrastructure, not with per-call pricing, and are monitored per active user

## Business model: free mapping, paid address activation

Anyone can map and navigate for free; activating a proprietary generated residential address requires a subscription.

### Rules

- **Free mapping:** anyone can contribute buildings, roads and geographic information for free, subject to validation.
- **Paid activation:** activating a generated residential address requires a subscription.
- **Active P-number required:** an exact proprietary residential address resolves only through an active P-number.
- **Permanent records:** physical properties and their unique identifiers remain permanently stored, subject to applicable privacy and retention requirements.
- **Reserved numbers:** house numbers are assigned in geographic order and privately reserved before anyone subscribes, and they remain reserved after a subscription expires.
- **Inactive when unpaid:** if no active subscription exists for a residential unit, its generated address becomes inactive in public address searches.
- **Same address on renewal:** renewing a subscription reactivates the same address.
- **Government addresses stay free:** existing government-issued addresses remain freely searchable.

This prevents someone from subscribing once, obtaining an address, cancelling, and continuing to benefit indefinitely from the addressing service.

### Free and paid features

| Feature | Free | Paid |
| --- | --- | --- |
| Search active digital addresses and government-issued addresses | Yes | Yes |
| Navigate to any active address or map location | Yes | Yes |
| Basic offline navigation | Yes | Yes |
| Temporary location sharing | Yes | Yes |
| Contribute buildings, roads and map information (validated) | Yes | Yes |
| Activate a generated residential address | No | Subscription |
| Personal P-number | No | Subscription |
| Family account | No | Subscription |
| Residential verification and proof-of-address certificate | No | Separate fee |
| Business verification | No | Separate fee |
| Commercial API access | No | Paid tiers |

### Revenue streams

Unlike OkHi, the platform is a complete addressing and navigation ecosystem, so residential subscriptions remain an important potential revenue stream instead of relying only on institutional customers.

1. Residential addressing subscriptions
2. Individual and business verification
3. Commercial API services
4. Government and institutional contracts
5. Delivery and fleet management (proposed, not yet approved)

### Known limits

- Some users will bypass subscriptions by sharing GPS coordinates, using another person's active address, or navigating to a nearby property. This cannot be completely prevented.
- The objective is to minimize freeloading without compromising free navigation.
- Introductory free periods use the existing promotion and trial system; they do not make activation permanently free.

## Address activation states

Every residential unit is in exactly one of seven states, and an exact address resolves only while its unit and its P-number are both Active or in Grace.

```mermaid
stateDiagram-v2
    direction LR
    Mapped --> Reserved: number reserved
    Reserved --> Active: payment or trial
    Active --> Grace: renewal missed
    Grace --> Active: renews
    Grace --> Inactive: grace ends
    Inactive --> Active: renews, same address reactivated
    note right of Inactive
        Suspended and Retired are set only by an
        administrator, from any state.
    end note
```

Only Active and Grace addresses resolve in public search.

A unit moves left to right as a resident activates and later stops paying; renewing from Grace or Inactive returns it to Active with the same address.

### State definitions

| State | Meaning | Public address search | Number and identifiers | Entered when |
| --- | --- | --- | --- | --- |
| Mapped | The building exists on the map and has not been numbered yet | Not searchable by address; visible as a building; reachable by map pin | Permanent property ID; no house number yet | A contribution is validated or data is imported |
| Reserved | A house number has been assigned in geographic order and is held privately; no subscription has activated it | Not searchable and not displayed as an address | House number privately reserved to this property | Geographic numbering runs for the street |
| Active | At least one occupant of the unit has a current subscription, trial or promotional free period | Resolves through each resolvable P-number, entered in full; shareable and navigable | Reserved | Payment succeeds, a trial starts, or a subscription is renewed |
| Grace | The subscription lapsed and the admin-configured grace period is running | Still resolves; renewal reminders are sent | Reserved | A renewal is missed |
| Inactive | The grace period ended with no active subscription | Hidden from search and autocomplete; saved links show an "address not active" notice | Number, street name and identifiers stay reserved; never given to another property | Grace expires, or a cancellation takes effect |
| Suspended | An admin hold for fraud, an open dispute, or a protected organizational building | Hidden | Reserved | Admin action; only an admin can lift it |
| Retired | The unit no longer exists (demolished, merged, or entered in error) | Hidden | Historical record kept; a rebuilt property may keep its original address when the underlying property is unchanged | Admin action |

### Rules

- **Reactivation:** renewing reactivates the same address. A new resident who subscribes for the same unit activates that unit's existing address.
- **Unit and occupant:** a unit is Active while at least one of its P-numbers is active. Each P-number has its own state (Active, Grace, Inactive, Suspended or Retired) and resolves only while Active or in Grace.
- **No free riders in a unit:** one paying occupant does not activate the personal addresses of other occupants.
- **P-numbers are personal:** a P-number assigned to a former occupant is never reassigned to an unrelated individual.
- **Numbers are never reassigned:** subscription expiration never causes a house number to be reassigned to another property.
- **Street names:** generated street names are permanent and stay visible on the map in every state.
- **Map display:** building footprints stay visible in every state. House-number labels are shown only for Active and Grace units.
- **Navigation:** free navigation to a map location or to GPS coordinates always works. Only address-based lookup is gated by state.
- **Government-issued addresses** sit outside this model and remain freely searchable without a P-number.
- **Relocation:** when an occupant moves out, to any destination, only that person's residential association and P-number become Inactive. Other legitimate occupants keep their active addresses, and the unit stays Active while any of them has a resolvable P-number. The person who moved activates a new address at the new residence.
- **Admin-configurable:** grace period length per country and plan, reminder schedule, and the notice shown for inactive addresses.
- **Audit:** every state change is logged with user, time and reason.

### Address resolution and the P-number

A resolvable P-number is mandatory to search for and resolve an exact proprietary residential address. A P-number is resolvable during an active subscription, an authorized trial or promotional period, or a valid grace period; this is what "active P-number" means throughout this document. Inactive, suspended and retired P-numbers never resolve.

| What is searched | Result |
| --- | --- |
| 123 Hope Street | General street or compound information only |
| 123 Hope Street P1 | Exact destination, if P1 is Active or in Grace |
| 123 Hope Street P2 | "Address not active" notice, if P2 is Inactive, Suspended or Retired |
| 123 Hope Street A-P1 | Exact destination for Unit A and its active P1 occupant |

- Every subscribed individual receives a unique P-number associated with their residential unit.
- A valid, active P-number lets visitors, delivery drivers and other users navigate to the destination for free.
- Inactive, suspended and retired P-numbers do not resolve through ordinary public address searches.

**No enumeration of P-numbers:**

- Public autocomplete and search suggestions never display, suggest or list P-numbers, and never reveal how many P-numbers a property or unit has.
- Typing a base property address returns general street or compound information only; it never offers the P-numbered addresses behind it.
- A P-number resolves only when the searcher supplies the complete address including the P-number, or opens a link shared by the occupant.
- Repeated attempts to guess P-numbers at one property are rate-limited under the abuse-prevention controls, with administrator-configurable thresholds.
- Autocomplete may still suggest streets, public places, government-issued addresses, and addresses the user has saved or received.

### Emergency access at launch

Emergency services receive no special access to inactive proprietary residential addresses at launch.

- Police, firefighters, ambulance personnel and other emergency organizations navigate to active addresses like ordinary users.
- Government-issued addresses and publicly available institutional locations remain freely searchable.
- No dedicated emergency personnel accounts or emergency address lookup privileges are activated at launch.
- A regular user cannot bypass inactive-address restrictions by declaring an emergency.
- Ordinary GPS navigation and location sharing remain available.
- Special institutional access is a future proposal (see Proposed future features). Any such model must comply with applicable emergency-access obligations, privacy requirements and local laws.

## Map contribution: who can create buildings

Any registered user can add buildings, roads and map information for free, nothing is published until it is validated, and adding a building never activates an address.

### Who can create what

| Who | Can create | Validation before it is public |
| --- | --- | --- |
| Any registered user (free account) | Buildings (pin or footprint), roads and paths, points of interest, corrections | Automated checks, then moderator review |
| Trusted contributor (after an admin-configured number of accepted contributions) | The same objects | Automated checks, then direct publication with sampled review |
| Resident starting activation | Their own building if it is missing, and their own residential unit inside it | Location check at the property, plus the activation checks |
| Verified property owner or landlord | All units of their property in advance (compound, apartment building) | Property document verification |
| Content moderators and regional managers | Any map object in their region; approve, edit, merge or reject | Audit trail |
| Administrators | Bulk imports from OpenStreetMap, open building-footprint datasets and government data | Licence review and import review |
| Anonymous visitors | Nothing | Not applicable |

### Validation checks

- **Duplicate detection** against existing buildings and roads
- **Imagery comparison** with satellite imagery and existing map data
- **Contributor location check** - on-site contributions are preferred; the rule is admin-configurable
- **Organizational building protection** check for government, healthcare and other protected categories
- **Content filter** on any submitted names
- **Rate limits** per account and per device
- **Rejections** return a reason; contested decisions go to dispute resolution

### Rules

- A validated building receives a permanent property ID and enters the Mapped state.
- Contributing a building gives the contributor no ownership, address or activation rights over it.
- Residential unit records are created only by the resident during activation, a verified owner or landlord, or an administrator.
- House numbers are assigned by the platform in geographic order once a street's properties are identified, and are held privately in the Reserved state. A contributor cannot choose, see or claim a number.
- A contributed road receives its generated street name when addresses on it are generated; from then on the name is permanent.
- Eligible contributions remain proprietary to the platform and are not published to OpenStreetMap. The contribution terms must grant the platform sufficient rights to use, modify and distribute them.
- Every contributed object carries a provenance record of its source.

## Residential configurations and unit-level activation

Activation works per residential unit, so one paying resident never activates the other independent units in the same compound.

### Three levels

1. **Property** - the parcel, compound or building. It holds the permanent property ID and the house number.
2. **Residential unit** - one independent dwelling inside the property. It holds the unit designator and the activation state.
3. **Occupant** - one person in a unit. Each occupant holds a P-number.

### Supported configurations

The system must handle residential structures common in Burkina Faso and other African countries.

| Configuration | Units | Address example | What a subscription activates |
| --- | --- | --- | --- |
| Standalone house on an individual plot | 1 | 111 Orange Road P1 | The house |
| Multiple mini-villas within a single compound | One per villa | 111 Orange Road A-P1, 111 Orange Road B-P1 | Only the subscriber's villa |
| Multiple independent studios or small houses on the same parcel | One per studio or house | 111 Orange Road C-P1 | Only the subscriber's studio or house |
| Duplex, triplex, fourplex and larger | One per unit | 111 Orange Road A-P1, B-P1, C-P1 | Only the subscriber's unit |
| Apartment buildings and multistory residential properties | One per apartment | 111 Orange Road Apt5-P1 | Only the subscriber's apartment |
| Multiple occupants within the same residential unit | 1 unit, several P-numbers | 111 Orange Road P1, P2, P3 | The unit, plus the subscriber's own P-number |

### Unit-level rules

- All units in a compound share the property's house number; the unit designator distinguishes them.
- One paying resident does not activate any other independent unit in the same compound. Those units stay Reserved or Inactive until their own residents subscribe.
- Unit records are created as residents activate, or in advance by a verified owner or landlord.
- A unit is identified by its position inside the property and its unit type. Conflicting claims go to dispute resolution.
- Where applicable, the system captures the main property entrance and each unit's entrance to improve delivery and navigation accuracy.
- A family plan can cover members in the same unit, in different units, or at different properties, cities and countries. Each unit keeps its own activation state.

### Mixed-use properties

A property can contain both commercial and residential units, and each unit is handled on its own.

- Every unit is typed as residential or commercial.
- Each unit has independent registration, activation and verification.
- Residential units use residential subscriptions and P-numbers. Commercial units follow the business and organizational registration path.
- A residential unit is not refused because the same property also contains commercial units.
- The database architecture must support mixed-use properties from the beginning.

### Property type system

**Flexible unit naming:**

- **User choice:** "Unit A/B/C" or "Upper/Middle/Lower" or custom descriptions
- **Equivalent terms:** Apartment = Unit = Suite = Apt (all recognized equally)
- **Complex buildings:** "Unit A Apartment 1" or "Upper Unit Apartment 2"

**Property type categories:**

- **Single House** - "111 Orange Road P1"
- **Duplex** - "111 Orange Road A-P1" / "111 Orange Road B-P1"
- **Triplex** - "111 Orange Road A-P1" / "111 Orange Road B-P1" / "111 Orange Road C-P1"
- **Fourplex+** - Unit A, B, C, D system
- **Apartment Buildings** - "111 Orange Road Apt5-P1"
- **Compounds** (mini-villas, studios, small houses on one parcel) - Unit A, B, C system, same as above

### Privacy P-system (multiple residents)

**P-number format:**

- The proprietary P-system is preserved: every subscribed individual has a P-number tied to their residential unit.
- P-numbers are randomly generated numeric identifiers. This replaces the original sequential P1, P2, P3 numbering.
- Identifier length, collision prevention and security thresholds are determined during technical design.
- Public enumeration remains prohibited, and guessing attempts are rate-limited.
- Examples in this document that show P1, P2 or P3 are placeholders for random identifiers.

**Multi-user same location:**

- **P-number system** for privacy protection at the same address
- **Works for both** individual and family accounts
- **Same GPS coordinates** - all P-numbers of a unit resolve to the same location
- **Privacy maintained** - roommates and family members can have separate addresses

**Individual versus family:**

- **Individual accounts:** each person pays the full rate for their own P-number at the same location
- **Family accounts:** shared billing for all members' P-numbers, at the same location or at different properties
- **User choice:** a person can choose an individual account even if others live there
- **Financial incentive:** family plans offer significant cost savings

**Format integration:**

- **Houses:** "123 Hope Street P1, 100001 Lagos, Lagos State, Nigeria"
- **Apartments:** "456 Peace Road Apt5-P2, 00100 Nairobi, Nairobi County, Kenya"
- **Units:** "789 Joy Avenue A-P3, GA184 Accra, Greater Accra Region, Ghana"

## Digital address system

The system generates permanent street names and house numbers where no government address exists, and inserts them into each country's official address format.

### Address generation

- **System-generated street names** (not user-created)
- **Intelligent street type detection** (6 types: Street, Road, Avenue, Close, Lane, Crescent)
- **Persistent street names** - once generated, they remain permanent on the digital map
- **Geographic house numbering** - numbers follow each property's position on the street, not the order in which customers register or subscribe
- **Government addresses take precedence** - existing government-issued addresses and house numbers are used as they are

### Street type classification

- **STREET** - main residential/commercial roads (default)
- **ROAD** - major connectors, highways
- **AVENUE** - wide planned streets
- **CLOSE** - dead-ends, cul-de-sacs (very common in Africa)
- **LANE** - narrow passages (< 4m width)
- **CRESCENT** - curved/semi-circular streets
- **French-language equivalents** of the six types must be defined for francophone countries (for example Rue, Route, Avenue, Impasse, Ruelle)

### Smart street naming logic (non-random)

- **Geographic-based patterns** - themes by area type (urban/rural)
- **Theme consistency** - the same neighborhood uses consistent themes
- **Cultural relevance** - African flora/fauna, local languages, positive concepts
- **Systematic progression** - logical sequences, not random generation
- **Uniqueness verification** - check a 5km radius for existing names

### Intelligent geographic house numbering

House numbers are assigned by geographic position, not by the order in which customers register or subscribe.

- **Odd and even sides** - odd numbers on one side of the street, even numbers on the opposite side
- **Property identification** - existing residential properties are identified from available geographic data, building footprints, satellite imagery and validated community contributions
- **Assigned before subscription** - house numbers are assigned automatically in geographic order and privately reserved before customers subscribe
- **Private until activated** - reserved numbers are not publicly searchable or displayed as active addresses until the appropriate subscription is activated
- **Government numbers take precedence** - existing government-issued house numbers are kept
- **Never reassigned** - subscription expiration never causes a house number to be reassigned to another property
- **Consistent direction** - a street's numbering direction stays fixed once established
- **Admin corrections** - administrators can correct mapping and numbering errors, subject to audit logging
- **Geographic clustering analysis** - houses within 50-100 meters on the same street alignment
- **Satellite imagery confirmation** of house layout and road connectivity
- **Street direction detection** - North-to-South or East-to-West progression (proposed; the final rule is set in technical design)

**Example:** a street contains 100 identified properties. If the resident of property number 57 becomes the first paying customer, that resident receives 57 Hope Street, not 1 Hope Street. All other property numbers remain privately reserved until activated.

The exact geographic algorithm, collision handling, street direction selection and exceptional numbering scenarios are unresolved and must be defined during technical design.

Superseded in Revision 3: the original rules "first house gets number 1" and "always assign the next sequential number" numbered houses in order of registration and no longer apply.

### Future construction and property changes

- New properties built between existing numbered properties receive alphabetical suffixes, such as 5A, 5B or 5C.
- Existing properties are not unnecessarily renumbered. This replaces the original general renumbering capability; administrators correct errors only.
- Vacant land may receive a reserved number when its parcel boundaries can be reliably identified.
- Demolished properties retain historical records.
- Reconstructed properties may retain their original address when the underlying property remains unchanged.
- Subdivided properties receive appropriate new identifiers or suffixes.
- Independent residential units within a compound use unit designators.
- Multiple occupants within a residential unit use the P-number system.
- Any correction that changes an active subscriber's address triggers a user notification.

### Geographic density intelligence

- **Urban areas:** closer spacing, sequential numbering
- **Rural areas:** wider spacing, sub-numbering for later development
- **Suburban developments:** planned numbering with predictable patterns
- **Algorithm learns** from regional patterns and adjusts accordingly

### Content filtering for generated names

- **PROHIBITED:** demonic, satanic, death, evil, sad, depressing, violent references
- **ALLOWED:** positive religious (Angel, Faith, Grace), nature themes, prosperity concepts
- **FOCUS:** hope, success, community, achievement, uplifting emotions
- **Multi-language filtering** - English, French and local African languages

### Character limits

- **Total address preferred display target:** 75 characters. This is a display target, not a hard database restriction; longer addresses are stored and shown in full.
- **Generated street names maximum:** 50 characters (our control)
- **Target street name length:** 15-25 characters (optimal)
- **Existing street names:** no limit (government controlled, must be used as-is)

### Address grammar

- **Order:** number and infill letter, street name, street type, unit designator, P-number, then postal code, city, region and country in the national format
- **Infill letter** attaches directly to the house number with no space: "1A Orange Road"
- **Unit designator** follows the street type: "111 Orange Road A"
- **P-number** always comes last, joined by a hyphen when a unit designator is present: "111 Orange Road A-P1"
- Parsers must read a letter attached to the number as infill, and a token after the street type as a unit, so "1A Orange Road B-P2" is unambiguous.

### Permanent address database

- **All addresses stored permanently** in the database
- **Activation states instead of deletion** (see Address activation states; this replaces the original two-value ACTIVE/INACTIVE status)
- **Numbers follow geographic order** on each street, and suffixes cover later construction. This replaces the original "sequential numbering preserved" and "no gaps" wording.
- **Reserved numbers stay reserved** before activation and after a subscription expires
- **Immediate reactivation** when a subscriber activates an inactive unit, by renewal or as a new resident
- **Professional addressing** that mimics real street systems

### Country-specific address integration

**Government format compliance:**

- **Auto-detect country** from GPS coordinates
- **Load country-specific address templates** automatically
- **Use existing streets** in exact government format when available
- **Insert generated streets** into the government format when no street exists

**Address format examples by country:**

- **Nigeria:** "\[Number\] \[Street\] \[Unit\], \[6-digit code\] \[City\], \[State\], Nigeria"
- **Kenya:** "\[Number\] \[Street\] \[Unit\], \[5-digit code\] \[City\], \[County\], Kenya"
- **Ghana:** "\[Number\] \[Street\] \[Unit\], \[Alphanumeric code\] \[City\], \[Region\], Ghana"
- **South Africa:** "\[Number\] \[Street\] \[Unit\], \[4-digit code\] \[City\], \[Province\], South Africa"
- **Burkina Faso and other francophone countries:** the Burkina Faso template, in French, is required for the Phase 1 launch in Ouagadougou; other francophone templates are required before launch in each country

**Postal code integration:**

- **Nigeria:** 6-digit numeric codes
- **Kenya:** 5-digit numeric codes
- **South Africa:** 4-digit numeric codes
- **Ghana:** alphanumeric codes (e.g., GA184)
- **Burkina Faso:** the [UPU addressing sheet](https://www.upu.int/UPU/media/upu/PostalEntitiesFiles/addressingUnit/bfaFr.pdf) lists a five-digit code before the locality; confirm current practice with La Poste before launch
- **Countries without postal codes:** the postal code field in a template must be optional

## Regional detection system

The app detects the user's region from five signals to choose payment methods and features, and uses a stricter rule to set the billing country.

### Priority order for payment methods and features

1. **Device Region** (phone/device system settings)
2. **SIM Country** (mobile carrier country)
3. **GPS Location** (current physical coordinates)
4. **IP Location** (internet provider location)
5. **Manual Selection** (user override)

### Billing country

- For an individual account, the billing country, which sets the price, is determined by payment-method country and SIM country first, then GPS location. Device region alone never sets it, because a user can change that setting freely.
- For a family account, each member's residential subscription price is based on that member's validated country of residence, not on the payer's country.
- International processing fees are administrator-configurable. There is no mandatory diaspora surcharge.
- Validating a member's country of residence must not require purchasing premium verification.
- Manual selection cannot lower the price without the country-change verification described under Pricing and billing.

### Smart conflict resolution

- **Traveling vs Resident Detection** - ask user intent when conflicts are detected
- **Multiple Region Conflicts** - present a clear choice dialog
- **User Intent Capture** - "Are you visiting or relocating?"

### Fallback strategy

- **Universal payment options** always available (Visa, Mastercard)
- **Graceful degradation** when detection fails
- **No dead-ends** - users never get stuck without payment options

### Edge cases handled

- **No SIM devices** (tablets, WiFi-only) - GPS + IP + Manual
- **VPN Users** - device region takes priority for features and payment-method display
- **International Travelers** - smart conflict resolution
- **Roaming Users** - SIM vs GPS location dialog
- **Expats/Residents** - manual override always available

## Accounts, pricing and billing

No price is committed: every amount in this section is an illustrative placeholder, and the administrator sets all real values.

### Pricing control

- **No subscription price is permanently approved** - not 2,000 CFA annually, not $29, not any other figure
- **Administrator controls** monthly and annual subscription prices, base currencies, country-specific pricing, regional multipliers, individual plans, family plans, business plans, verification fees, additional property fees, promotions, discounts, free trials, grace periods and commercial API pricing
- **Verification is priced separately** from ordinary residential subscriptions
- **Prices are established following** infrastructure benchmarking, operating-cost analysis and customer willingness-to-pay research
- **Cost model** behind any price must include payment processing fees, applicable app-store commissions, verification costs and other operating expenses
- **Nothing hard-coded:** prices, usage limits and configurable business parameters are never fixed in code

### Family account system

**Family account features:**

- **Primary account holder** (family head/admin) manages family membership and subscription payments
- **Add/remove family members** to the same billing account; each change updates subscription coverage and billing
- **Individual digital addresses** - each family member receives an independent residential address and P-number
- **Different properties, cities and countries** - family members are not required to reside at the same property
- **Per-unit activation** - each residential unit maintains its own activation status
- **Shared billing** - one payment method for the entire family
- **Individual privacy** - each member's address/deliveries remain separate, and each member keeps control of their personal information and privacy
- **Billing is not access** - centralized billing does not grant access to another member's private documents, messages or live location
- **Family member management** - the primary holder controls who can join
- **Transition to individual** - a family member can move to an individual subscription
- **Example:** an account holder living in the United States pays for their mother's residential address in Ouagadougou, their sister's address in Bobo-Dioulasso, and other eligible family members living elsewhere

**Family pricing structure:**

- **Base price** for the primary account holder
- **Additional member pricing** (discounted from individual rates)
- **Additional property fees** where members live at different properties
- **Illustrative example only:** a base amount plus a smaller amount per additional family member (the original example was $29 + $5)
- **Cost savings** compared to individual accounts
- **Maximum family size** and **maximum number of properties** (admin configurable)

**Family account benefits:**

- **Centralized billing** and account management
- **Cost-effective** for large families
- **Easy onboarding** for family members
- **Bulk verification** processes for related individuals
- **Shared admin notifications** and account updates

**Dynamic family plan management:**

- **Automatic plan adjustments** when family size changes
- **Auto-downgrade to individual** when the family becomes too small (< 2 people)
- **Dynamic pricing updates** when members leave/join
- **Pro-rating for mid-month changes** with automatic billing adjustments
- **Seamless re-joining** - members can leave and rejoin family plans
- **Minimum family size** enforcement (default: 2 people)

**Administrator-configurable family controls:**

- Maximum number of family members
- Maximum number of residential properties
- Base family subscription price
- Additional member fees
- Additional property fees
- Monthly and annual billing options
- Cross-country family account eligibility
- Regional pricing and currency rules
- Family discounts and promotions

**International families:**

- A payer anywhere in the world manages the family account and makes payments through the web application.
- Each member's price follows that member's validated country of residence, not the payer's country.
- International processing fees remain configurable, with no mandatory diaspora surcharge.
- Country validation does not require purchasing premium verification.
- Cross-country billing rules must prevent regional pricing abuse without penalizing legitimate international families.

### Flexible base currency system

**Base currency controls:**

- **Choose any currency as base** (not locked to USD)
- **Popular options:** USD, XOF (CFA Franc), EUR, ZAR (South African Rand), any African currency
- **Base currency selector** dropdown in the admin dashboard
- **Auto-conversion** when switching base currencies
- **Regional currency recommendations** based on the primary target market

**Base currency examples (illustrative):**

- **XOF base:** 25,000 CFA - apply multipliers - convert to local currencies
- **USD base:** $25 - apply multipliers - convert to local currencies
- **ZAR base:** R450 - apply multipliers - convert to local currencies

### Smart multiplier and currency system

**Calculation order:** Base Currency x Country Multiplier x Exchange Rate = Final Local Price

**Regional multiplier examples (illustrative, admin-configurable):**

- **Nigeria:** 0.17 multiplier (83% discount from base)
- **Kenya:** 0.15 multiplier (85% discount from base)
- **Ghana:** 0.20 multiplier (80% discount from base)
- **South Africa:** 0.40 multiplier (60% discount from base)
- **Developed countries:** 1.00 multiplier (full base price)

**54 African countries currency support:**

- **Auto-detect country** and apply the appropriate currency/multiplier
- **All major African currencies** supported with live exchange rates
- **Currency display** in local format with proper symbols
- **Payment processing** in local currency but base-currency-pegged pricing logic
- **Billing country lock** - price locked to the signup country (prevents arbitrage)

### Comprehensive promotion management system

**Promotion types:**

- **Percentage discounts** (20% off, 50% off subscriptions)
- **Fixed amount discounts** ($5 off, $10 off monthly pricing)
- **Free months promotions** (first 3 months free, 6 months free)
- **Family-specific discounts** (family plans 30% off for the first year)
- **Country-specific promotions** (Nigeria users 40% off, Ghana 25% off)
- **User type targeting** (new users vs returning vs expired users)
- **Seasonal campaigns** (holiday specials, back-to-school, new year)

**Promotion targeting and controls:**

- **Plan type targeting:** individual plans, family plans, or both
- **Geographic targeting:** specific countries, regions, or global
- **User status targeting:** new signups, existing subscribers, lapsed users
- **Duration controls:** start/end dates, ongoing promotions
- **Usage limitations:** maximum uses per promotion code, per-user limits
- **Stackable vs exclusive** promotions management

**Promotion code management:**

- **Custom promotion codes** (HOLIDAY2025, FAMILY50, NIGERIA30, STUDENT25)
- **Auto-generation** of unique promo codes
- **Code validation** and expiration handling
- **Usage tracking** and analytics per promotion
- **Automatic application** based on user criteria or manual code entry
- **Bulk promotion creation** for large campaigns

### Advanced free trial system

**Flexible trial duration:**

- **Standard options:** 3 days, 7 days, 1 week, 2 weeks, 1 month
- **Custom duration** (any number of days/weeks/months)
- **Per-country trial settings** (different trial lengths by region)
- **User-type specific trials** (students get longer trials)

**Trial type options:**

- **Full access trials** (complete feature access)
- **Limited feature trials** (basic features only)
- **Address-only trials** (can get an address with paid extras limited; basic navigation stays free)
- **Trial extension** capabilities for specific users

**Trial management:**

- **Trial-to-paid conversion** tracking and analytics
- **Automatic trial expiration** handling - at expiry the address follows the activation states (Grace, then Inactive)
- **Trial reminder notifications** (3 days before expiry, 1 day before)
- **Easy trial extension** for customer service purposes
- **Regional trial optimization** based on conversion data

### Grace periods

- **Admin-configurable grace period** after a missed renewal, per country and per plan
- **Reminder notifications** during grace
- **Address stays searchable** during grace and becomes Inactive when it ends

### Advanced pricing features

**Student discount system:**

- **Student verification** (upload student ID, or academic email verification using African university domains such as .edu.ng and .ac.ke as well as .edu)
- **Percentage discounts** for verified students (25-50% off)
- **Automatic renewal** at student rates
- **Graduation handling** (transition to regular pricing)
- **Institution partnerships** for bulk student discounts

**Corporate and bulk pricing:**

- **Business account tiers** (small business, enterprise)
- **Volume discounts** (10+ users, 50+ users, 100+ users)
- **Corporate billing** and invoice management
- **Bulk address allocation** for businesses
- **API usage tiers** with volume discounts

**Loyalty and retention pricing:**

- **Long-term user discounts** (after 1 year, 2 years, 5 years)
- **Loyalty point system** for reduced pricing
- **Retention offers** for users about to cancel
- **Referral discounts** (discounts for referring new users)
- **Anniversary pricing** (special rates on the signup anniversary)

**A/B testing framework:**

- **Pricing experiment management** (test different price points)
- **Regional pricing tests** (test different multipliers)
- **Promotion effectiveness testing** (compare discount strategies)
- **Conversion optimization** testing (different trial lengths)
- **Statistical significance** tracking for pricing decisions

### Country change and migration system

**Billing country lock:**

- **Price locked to the signup country** unless an admin approves a country change (prevents arbitrage)
- **Manual country change** requests (rare, admin-approved only)
- **One-time billing country** change allowed per account by default
- **Family plans:** a member can live in a different country from the payer, and a member who relocates stays in the family plan, subject to the cross-country rules. This replaces the original rule that a member must leave the family to change countries.

**Country change process:**

- **Individual users:** submit request - new country verification - admin approval - price change
- **Family members:** submit request - new country verification - admin approval - the member's address and price update within the family plan
- **Address migration:** only the relocating person's residential association and P-number become inactive, and that person activates a new address in the new country; other occupants of the old unit keep their active addresses
- **Same account throughout** - no new signups required

**Pro-rating for country changes:**

- **Immediate relief** when moving to a cheaper country (refund the difference)
- **Pay additional** when moving to a more expensive country
- **Fair daily rate calculations** based on actual location
- **No waiting periods** for price adjustments
- **Transparent billing** with clear explanations

## Navigation and infrastructure

Free basic navigation is essential to the project, and it is kept affordable by doing as much work as possible on the user's device.

### Universal navigation features

- **Free navigation for ALL users** - no subscription required for navigation, whatever the user's subscription status or trial type
- **Anyone can search and navigate** to active digital addresses
- **ETA Calculation** and GPS integration with turn-by-turn directions
- **Voice Navigation** (step-by-step audio using open source TTS)
- **Autocomplete suggestions** across all platforms, never revealing or listing P-numbers
- **Offline navigation** for cached areas
- **Only address activation requires a subscription** - navigation is universal

### Infrastructure priorities

- **Offline-first navigation:** positioning, turn-by-turn instructions, voice guidance and offline route recalculation run on the user's device
- **Self-hosted infrastructure** for tiles, routing and address lookup
- **Bandwidth optimization:** users download a city or country once instead of streaming maps continuously
- **Smart caching:** identical geographic data is not downloaded repeatedly
- **Configurable usage limits:** admin-set limits protect servers against automated and excessive requests
- **Commercial usage restrictions:** businesses cannot use free personal navigation for commercial fleet operations
- **Country-by-country activation:** expand only where it is financially and technically sustainable
- **Infrastructure spending alerts:** monitor bandwidth, storage, processing and cost per active user

### Mixed address type support

**Digital addresses (our platform):**

- "123 Hope Street P1, Lagos, Nigeria" - navigate via our system
- System-generated addresses with smart street naming
- P-number system for privacy at the same location

**Physical/government addresses:**

- "US Embassy, 123 Independence Ave, Accra, Ghana" - navigate via OpenStreetMap data
- Government buildings, hospitals, schools, businesses
- **Smart detection** - check our database first, then OpenStreetMap/government databases

**Seamless navigation logic:**

1. **User types an address** in search
2. **Check our database** first (digital addresses with an active P-number)
3. **If not found** - check OpenStreetMap/government databases
4. **Route accordingly** - our system vs OpenStreetMap integration
5. **Universal navigation** regardless of address type

### Navigation infrastructure integration

- **Hybrid route calculation** - uses existing streets (OpenStreetMap, government data) for routing
- **Destination naming** - our generated permanent streets for final destinations
- **Detour handling** - recalculates using all available street data (OpenStreetMap + our permanent streets)
- **Seamless integration** - users don't distinguish between data sources

### Global navigation capability

- **Works anywhere in the world** - not limited to Africa
- **Cross-country navigation** supported (US to Ghana, etc.)
- **Cost-controlled** through geo-restricted app distribution and usage limits

## Location sharing

Sharing a location is free for everyone and never activates a residential address.

### Option 1: "Quick Share" (auto-generated)

- **3-tap process** - tap share, select duration, send
- **Auto-generates temporary addresses** with a real address format instead of coordinates
- **Example formats:** "23 Sunset Market, Temp Location" or "45 Blue Coffee Spot, Temp Location"
- **Auto-expires** after the chosen time (30 min, 1 hour, 2 hours, 1 day)
- **Share link carries the coordinates,** so a recipient can open it in our app, on our website, or in any other maps app. The typed temporary address itself resolves only in our app and website, because other navigation apps do not know our generated addresses.
- **Universal compatibility** - no app installation required for recipients

### Option 2: "Custom Share" (user creates)

- **Custom names with emojis:** for example "Sarah's Birthday Party" or "Mom's House" with an emoji
- **User-defined duration** and expiration settings, within the administrator's maximum duration
- **Social media friendly** sharing and memorable names
- **Searchable within the app** by custom name
- **Perfect for events** and special occasions

### Temporary address management

- **Grid-based numbering** - streets divided into 50-meter segments with sequential number ranges
- **Sub-identifier overflow** - when a segment is full, uses the 1A, 1B, 1C system for unlimited scaling
- **Geographic logic** - nearby locations get similar numbers within segment ranges
- **Street name permanence** - generated street names become permanent after first use
- **Number temporality** - temporary address numbers expire with the sharing session and are separate from reserved residential house numbers

### Temporary address controls

Temporary addresses and ordinary location sharing stay free, but a temporary address must never become a permanent substitute for a paid residential address.

- Every temporary address has an expiration date and time.
- The maximum duration is administrator-configurable; 24 hours is the proposed default.
- Automatic renewal is prohibited. Users may manually create new temporary sharing sessions within the applicable usage limits.
- Temporary addresses are clearly identified as temporary.
- Temporary addresses never receive permanent P-numbers, never qualify for permanent residential verification certificates, and never appear in permanent residential address directories.
- An expired temporary address or sharing link stops resolving through its identifier. Coordinates that a recipient already obtained or saved cannot be revoked.
- Ordinary GPS coordinate sharing remains free, subject to reasonable infrastructure and abuse-prevention controls.

**Abuse prevention:**

The system must detect users who repeatedly generate temporary addresses at the same residential location to avoid buying a subscription. A customer must not be able to generate a new 24-hour temporary address for the same residence every day indefinitely.

Administrator-configurable controls (no numerical limit is committed at this stage):

- Maximum temporary addresses per day, per week and per month
- Maximum duration per temporary address
- Maximum repeated generations at the same location
- Location-specific cooldown periods
- Account-level and device-level abuse prevention
- Geographic proximity thresholds for detecting repeated generation at slightly modified coordinates

**Legitimate recurring activities:**

The controls must accommodate church services, sporting activities, community gatherings, family events, meetings and temporary commercial events. Users may save frequently visited locations and create new temporary sharing sessions when permitted.

### Temporary live location sharing

**Share live location feature:**

- **Share current GPS coordinates** from any location (no address needed)
- **Custom expiration times:** 30 minutes, 1 hour, 2 hours, 1 day
- **Admin-configurable** duration options
- **Send shareable links** via SMS, WhatsApp, email, in-app sharing
- **Auto-expiring links** for privacy protection; expiry stops the link but cannot revoke coordinates a recipient already obtained or saved
- **Optional password protection** for sensitive locations

**Use cases:**

- **"I'm lost, come find me"** - 1 hour emergency share
- **"Meet me here"** - 2 hour temporary meetup
- **"Party location"** - 1 day event share
- **"Delivery to current location"** - 30 minute delivery share

**Features:**

- **Real-time location updates** if the user moves (optional)
- **Privacy controls** - who can access the shared location
- **Works without subscription** - universal feature
- **Recipients navigate** to exact GPS coordinates via the app

## Verification

Verification is a separate paid service with four levels, priced independently of the residential subscription.

### Pricing

- **Separate fee per verification level,** admin-configurable by country and currency
- **Not bundled** with ordinary residential subscriptions
- **Fee must cover** the cost of document review, including manual review time

### Verification levels

- **Basic Verification** (ID/Passport) - blue checkmark for identity confirmation
- **Gold Verified** (property documents) - gold star for residential verification or property ownership verification, always labelled as one or the other
- **Business Verified** (commercial documents) - diamond icon for verified businesses
- **Premium Verified** (enhanced documentation) - platinum badge for the highest verification level

**Verification types:**

The four badge categories (Basic, Gold, Business and Platinum) are preserved. Within them, three kinds of verification are kept distinct:

- **Identity verification** confirms who the person is.
- **Residential verification** confirms that the person lives at the unit, for example as a tenant.
- **Property ownership verification** confirms that the person owns the property.
- Every badge, profile and certificate states which of these verifications the holder has passed.
- A verified tenant must never be presented as a verified property owner.

### Property document verification

- **Lease agreements** with current address and valid dates
- **Property deeds** and official ownership documents
- **Mortgage statements** showing current residence and payment history
- **Utility bills** in the user's name (electricity, water, gas, internet)
- **Business licenses** for commercial properties and professional addresses
- **Rental receipts** or official tenancy agreements with landlord verification
- **Property tax statements** and municipal documentation
- **Home insurance documents** with current address confirmation

### Instant verification process

- **AI-powered document scanning** with OCR technology for paid users
- **Real-time processing** with instant approval for standard documents
- **Document authenticity** checks against government APIs and registries where they exist; manual review is the default path elsewhere. Blockchain-based verification from the original is optional and not required for launch.
- **Manual review queue** for complex cases and edge scenarios
- **Gold badge display** immediately after successful approval
- **Verification expiration** with annual renewal requirements
- **Document storage** with encrypted security and privacy protection
- **Verification appeal** process for disputed decisions

### Gold verification benefits

- **Priority customer support** with dedicated help channels
- **Enhanced profile visibility** in search results and directories
- **Trust indicator** displayed to other users and businesses
- **Special features access** including premium navigation and analytics
- **Verification badge** prominently displayed on shared locations
- **Higher address limits** and expanded functionality access
- **Partner discounts** and exclusive offers from verified merchants
- **API priority** access with enhanced rate limits

### Business verification features

- **Company registration** documents and business licenses
- **Professional credentials** and industry certifications
- **Multiple location verification** for business chains and franchises
- **Corporate account** management with employee sub-accounts
- **Business hours** integration and automatic status updates
- **Commercial address** differentiation from residential listings
- **Business analytics** and customer insights dashboard

### Verification security

- **Document encryption** and secure storage protocols
- **Privacy protection** with minimal data retention
- **Fraud detection** using machine learning and pattern recognition
- **Identity verification** cross-referencing with government databases where available
- **Periodic re-verification** to maintain accuracy and security
- **Suspicious activity** monitoring and automatic flag systems

## Admin dashboard and management

The admin dashboard controls roles, pricing, activation, contributions, content and system configuration, with every action audited.

### Controls added in Revisions 2 and 3

- **Pricing configuration:** monthly and annual prices, multipliers, currencies, plans, verification fees, additional property fees, discounts, promotions, trials and grace periods
- **Activation management:** view and change a unit's activation state, with a required reason
- **Numbering corrections:** correct mapping and numbering errors, subject to audit logging
- **Contribution moderation:** review queue, approve, edit, merge and reject; trusted-contributor thresholds
- **Family controls:** member and property limits, fees and cross-country eligibility
- **Temporary address limits:** counts per day, week and month, maximum duration, repeat-location limits, cooldowns and proximity thresholds
- **Offline validity:** address validity duration, synchronization intervals, country and regional adjustments, refresh notifications and grace periods
- **Usage limits:** configurable navigation and API limits
- **Infrastructure and usage monitoring:** bandwidth, storage, processing and cost per active user, with spending alerts
- **Geographic controls:** country-by-country activation, regional service activation, country-specific feature availability, regional pricing and currencies, country-specific address formats, regional language settings and regional payment methods
- **Feature toggles** per country and per release
- **Environments:** separate development, testing and production environments

### Role-based access control

- **Super Admin** (owner) - complete system access and control
- **Regional Managers** - country/region specific management and oversight
- **Content Moderators** - address approval, content filtering, dispute resolution
- **Customer Support** - user assistance, account management, basic troubleshooting
- **Data Analysts** - reports, analytics, insights, and business intelligence
- **System Administrators** - technical management, server maintenance, updates
- **Custom Roles** - create specific permission sets for unique requirements
- **Role inheritance** - assign roles based on organizational hierarchy

### Admin user management

- **Create users directly** from the admin panel with full profile setup
- **Assign multiple roles** with granular permission control
- **Bulk user creation** with CSV upload and automated onboarding
- **Role delegation** and temporary permission assignment
- **User suspension/activation** controls and account management
- **Password reset** and security management for admin users
- **Admin user verification** with multi-factor authentication
- **Hierarchical permissions** preventing lower-level admin overrides

### Comprehensive audit trail system

- **Every action logged** with precise timestamp and details
- **User attribution** - complete record of who made what change
- **Before/after values** for all data modifications and updates
- **IP address tracking** and session management
- **Searchable audit logs** with advanced filtering and sorting
- **Export audit reports** in multiple formats for compliance
- **Real-time change notifications** to relevant administrators
- **Data retention policies** with configurable log storage periods
- **Security event logging** for access attempts and system changes

**Audit log privacy safeguards:**

- **Role-based access** - only authorized roles can read audit logs
- **Sensitive data redaction** in log entries and exported reports
- **Encryption** of audit logs at rest and in transit
- **Configurable retention policies,** subject to applicable laws

### Content management features

- **Address approval workflow** with a multi-stage review process
- **Bulk content operations** for efficiency and speed
- **Content categorization** and tagging system
- **Automated content rules** with machine learning assistance
- **Version control** for content changes and rollback capabilities
- **Content scheduling** and publication management
- **Multi-language content** support and translation workflows
- **Content performance analytics** and optimization recommendations

### System configuration

- **Feature toggles** for enabling/disabling functionality
- **Automated workflows** with customizable triggers and actions
- **System monitoring** dashboards with real-time metrics
- **Performance optimization** tools and recommendations
- **Backup and recovery** management with automated scheduling
- **API management** with rate limiting and access control

## Internal communication system

The app includes its own messaging built around location sharing, and it locks messaging while the user is driving.

### Fun internal communication

- **Built-in messaging** within the app (no external WhatsApp/SMS needed)
- **Location sharing buttons** - tap to send an address instantly to contacts
- **Emoji reactions** to shared locations
- **Voice messages** with location attachment capabilities
- **Group chats** for families, friends, and events
- **Location history** in chat threads for easy reference
- **Contact management** within the app (friends, family, colleagues)
- **Message status** indicators (sent, delivered, seen)

### Smart safety system

- **Driving mode detection** - GPS speed triggers automatic safety mode
- **Auto-disables messaging** when moving faster than about 30 km/h (the original 20 mph; admin configurable)
- **Voice-only commands** while driving for hands-free operation
- **"Pull over to message"** notification with nearby safe stops
- **Emergency override** for urgent situations (the local emergency number of the user's country, family emergency)
- **Hands-free navigation** announcements only during driving
- **Passenger mode** option when not driving
- **Safety reminder notifications** and driving tips

### Chat features

- **Location quick-share** from any conversation
- **Event planning** with shared locations and RSVPs
- **Photo sharing** with location tags
- **Message scheduling** for later delivery
- **Chat backup** and sync across devices
- **Privacy controls** for location sharing preferences

## Deployment and app distribution

The platform uses a globally scalable architecture and is released progressively, starting in Ouagadougou.

### Fundamental principle

Progressive development does not mean abandoning approved requirements. All approved requirements stay in this document, and the architecture must accommodate the complete approved ecosystem from the beginning, even when a feature ships in a later release.

### Geographic deployment sequence (proposed)

1. **Phase 1:** Ouagadougou, Burkina Faso
2. **Phase 2:** nationwide expansion throughout Burkina Faso
3. **Phase 3:** expansion into additional West African countries
4. **Phase 4:** progressive expansion across all 54 African countries
5. **Phase 5:** potential international expansion beyond Africa

The order of additional countries is determined by market demand, infrastructure costs, regulatory requirements, mapping quality, payment availability and commercial viability.

### Feature release schedule (proposed)

These version assignments are proposed implementation priorities, not an approved release schedule. The project owner must separately approve the exact features in the first public release.

| Version | Theme | Features |
| --- | --- | --- |
| 1.0 | Core platform | Mapping infrastructure; digital addressing engine; intelligent geographic house numbering; residential property and unit management; P-number system; address activation and subscription management; geographic and address search; GPS navigation; basic offline navigation; essential payment processing; essential administration dashboard; foundational security and privacy controls |
| 1.1 | Residential ecosystem | Advanced family accounts; residential verification; verification certificates; temporary location sharing; live location sharing; expanded offline functionality |
| 1.2 | Commercial ecosystem | Business verification; commercial APIs; institutional integrations; community mapping expansion; advanced contribution management |
| 2.0 | Advanced platform | Internal messaging; advanced analytics; street-level imagery; additional approved advanced functionality |

### App-store distribution

App-store availability follows the deployment sequence: the apps are offered only in countries where the service is active, within the Africa-only limits below.

### Africa-only distribution strategy

- **Africa-only App Store** distribution (54 African countries)
- **Blocks downloads** from non-African app stores for cost control
- **Users who download in Africa** can travel anywhere and continue using the app
- **Prevents global free usage** while serving traveling customers

### Global expansion capability (deployment Phase 5 - future)

- **Technical infrastructure** ready for worldwide deployment
- **Remove app store restrictions** when strategically appropriate
- **Global addressing market** identified (India, Latin America, Southeast Asia, rural areas worldwide)
- **Competitive advantage** over existing solutions with real street names and P-system privacy
- **Expansion decision** to be made when the Africa market is established

### Implementation

- **iOS App Store:** country-specific availability settings
- **Google Play Store:** regional targeting controls
- **Traveling users maintain access** - good customer experience
- **Cost protection** from worldwide free API usage
- App-store restrictions do not limit the web app or the API; those are protected by the usage limits and abuse controls in this document.

A family payer living outside Africa subscribes, pays and manages the family account through the web application, which the Africa-only app-store restriction does not affect.

## Comprehensive organizational building protection

Institutional buildings cannot be registered as residential addresses; they go through a separate organizational path.

### Protected building categories

- **Government:** embassies, police stations, courts, military bases, municipal buildings
- **Healthcare:** hospitals, clinics, medical centers, health departments, laboratories
- **Educational:** universities, schools, libraries, research institutes, training centers
- **Business/Corporate:** bank headquarters, corporate offices, shopping malls, major retail
- **Religious/Cultural:** churches, mosques, temples, cultural centers, museums, NGOs
- **Infrastructure:** airports, power plants, telecommunications, data centers

### Multi-layer detection system

**1. Official database cross-reference:**

- Business registration APIs and tax authority databases
- Healthcare facility registries (Ministry of Health)
- Educational institution lists (Ministry of Education)
- Religious organization and NGO registries
- Import official addresses and GPS coordinates

**2. Third-party data integration:**

- OpenStreetMap business data (identifies business types automatically)
- Local business directories and Yellow Pages equivalents
- Real estate commercial property databases

**3. AI image analysis:**

- Satellite imagery analysis for building size and architecture
- Large parking lot detection (indicates commercial/institutional)
- Official signage and government symbol recognition
- Building pattern analysis (institutional vs residential design)

**4. Smart pattern recognition:**

- GPS coordinate clustering in business districts
- Commercial zoning data integration
- Keyword detection ("Hospital," "University," "Embassy," "Corporation")
- Multi-language business term recognition for African languages

### Fraud prevention process

1. **User attempts** to register a residential address
2. **System checks** all databases and runs AI analysis
3. **Flags suspicious** locations for manual review
4. **Requires photo verification** and proof of residence
5. **Admin reviews** evidence and building type
6. **Rejects residential** registration if an institutional building is confirmed
7. **Offers organizational** verification process instead

The same checks run on contributed buildings, and a unit under review is held in the Suspended state.

Mixed-use properties are not rejected under this process: a residential unit can be registered in a property that also contains commercial units, with each unit registered separately. Protected institutional categories still apply.

### Organizational registration path

- **Separate verification** process for legitimate organizations
- **Business documentation** and official authorization required
- **Different address format** (clearly marked as organizational)
- **Higher verification standards** and manual admin approval

## Offline functionality

Maps, routing and address lookup must work without a connection, which is essential in rural Africa.

### Navigation cache system

- **Pre-download map data** for areas around user addresses
- **Turn-by-turn directions** work without an internet connection, using the on-device routing engine
- **Cached address database** for offline address lookup
- **Essential for rural Africa** with poor connectivity
- **Automatic cache updates** when connected to WiFi
- **User-controlled cache** size and area selection

### Offline features

- **Address validation** from cached data
- **Basic navigation** without live traffic
- **GPS coordinate resolution** for cached addresses
- **Emergency address** sharing without internet
- **Sync when connection** is restored

### Offline proprietary address validity

Offline navigation stays free, but downloaded proprietary residential address records are valid only for a configurable period.

- Downloaded maps, GPS positioning, offline route calculation and turn-by-turn navigation keep working without a connection.
- Government-issued addresses never expire because of residential subscription status.
- Cached proprietary address records have a defined validity period, and cached P-number activation statuses are refreshed periodically.
- Devices synchronize proprietary address activation statuses whenever they are connected.
- Once the validity period expires, proprietary address records must synchronize before they resolve again through address search.
- Expiry of proprietary address data never disables ordinary offline navigation.

**Administrator-configurable controls:**

- Offline address validity duration (7, 15 or 30 days are possible values; none is approved)
- Synchronization intervals
- Country-specific validity periods
- Regional adjustments for areas with limited internet connectivity
- Cache refresh notifications
- Grace periods where appropriate

**Technical safeguards:**

- Separate ordinary geographic map data from proprietary address activation data.
- Prevent unauthorized changes to cached activation statuses.
- Consider device clock manipulation and outdated cache files during technical design.
- Use secure validation mechanisms for offline address records.

The objective is to stop users from keeping expired proprietary addresses indefinitely by refusing to update their downloaded address database. Previously obtained coordinates and independently saved locations cannot be guaranteed to become inaccessible.

## Dispute resolution system

When two parties claim the same location or unit, the system detects the conflict, gathers evidence and an admin panel decides, with a right of appeal.

### Address conflict handling

- **Appeal process** when two people claim the same physical location
- **Evidence submission** system (photos, documents, proof of residence)
- **Admin review panel** for dispute resolution
- **Clear resolution policies** and procedures
- **Escalation process** for complex disputes

### Conflict types handled

- **Multiple claimants** for the same GPS coordinates
- **GPS precision issues** in dense areas
- **Landlord vs tenant** disputes
- **Business vs residential** conflicts
- **Fraudulent address** claims
- **Unit conflicts within a compound** - two residents claiming the same villa, studio or apartment
- **Contribution disputes** - contested rejections or edits of contributed buildings and roads

### Resolution process

- **Automatic conflict detection** when multiple users claim the same precise location
- **Evidence gathering** from all parties
- **Admin investigation** with photo/document review
- **Decision notification** to all parties
- **Appeal mechanism** for unsatisfied users
- **Optional photo verification** for disputed cases only
- A disputed unit can be placed in the Suspended state until the decision.

## Security, backup and privacy

All user data is encrypted in transit and at rest, messages are end-to-end encrypted, and the platform complies with GDPR and African data protection laws.

### Data security

- **End-to-end encryption** for in-app messages. Other user data cannot be end-to-end encrypted, because address search, document verification and admin review need server-side access.
- **Database encryption** at rest and in transit for all user data
- **API key protection** with secure access controls
- **Secure payment processing** with PCI compliance
- **Multi-factor authentication** for admin access

### Backup and recovery

- **Daily automated backups** of all address and user data
- **Geographically distributed** backup storage
- **Point-in-time recovery** capabilities
- **Disaster recovery** procedures and testing
- **Data integrity** verification and monitoring

### Privacy and compliance

- **GDPR compliance** for international users
- **African data protection** law compliance
- **User data export** capabilities (download your data)
- **Right to deletion** (GDPR Article 17) - personal data is deleted on request, while the property record and its reserved house number are kept because they describe the place, not the person
- **Data minimization** - only collect necessary information
- **Privacy by design** principles throughout the system

## US testing mode

A testing mode lets the full platform be developed and tested from the United States.

### Development and testing features

- **Enable US testing** for development and QA purposes
- **Generate US addresses** using the same logic as the African system
- **Separate testing and production environments.** The original "switch between testing/production modes in the admin dashboard" is implemented as a separate dashboard per environment, never as a switch acting on live data.
- **Test payment processing** with US payment methods, using the payment provider's test mode only
- **Full feature testing** while living in the US

### Testing capabilities

- **US address generation** following US postal format
- **US GPS coordinate** handling and mapping
- **Payment integration** testing with US banks/cards
- **Navigation testing** with US map data
- **Multi-platform testing** (web, iOS, Android) from a US location

### Environment isolation

Development and testing environments are fully isolated from production.

- **No production databases:** test environments cannot read or write them
- **No customer accounts:** test accounts and synthetic data only, never real customer accounts or personal data
- **No live payments:** payment provider test credentials only
- **No production address records:** test addresses are never written to, or resolvable from, the production address database
- **Separate credentials,** API keys and configuration for each environment

## API rate limiting and abuse prevention

Every API key and every free endpoint is rate-limited, and the address database is protected against bulk harvesting.

### Rate limiting controls

- **Per-API key limits** (calls per minute, hour, day)
- **Tiered rate limits** based on subscription level
- **Burst allowances** for temporary high usage
- **Geographic rate limiting** if needed
- **Custom limits** for enterprise customers

### Abuse prevention

The original document ended at this heading; the requirements below complete it.

- **Key management:** key rotation and revocation, with per-key quotas tied to the subscription tier
- **Scraping protection:** limits on bulk address lookups and enumeration, so the address database cannot be harvested through free search
- **Free navigation limits:** admin-configurable per-device and per-account limits on server-side routing and search requests
- **Commercial use detection:** fleet-like usage patterns on free personal accounts are flagged and directed to commercial API plans
- **Account abuse:** caps on address creation and contributions per account and per device; detection of repeated free-trial signups
- **Enforcement ladder:** throttling first, then temporary suspension, then termination, with an appeal path
- **Logging:** every enforcement action is written to the audit trail

## Proposed future features

These features are proposals only and are not part of the approved requirements until formally approved.

- **Motorcycle-specific navigation** - a routing profile for motorcycles
- **Fleet management** - delivery and fleet tools for businesses
- **Advanced delivery management**
- **Live traffic services**
- **Institutional and emergency-service access to inactive addresses** - through paid contracts, commercial agreements or government partnerships. Possible elements: verified institutional accounts, authorized personnel accounts, role-based permissions, restricted address lookup portals, dedicated institutional APIs, multifactor authentication, and audit logs with access monitoring. Any such model must comply with applicable emergency-access obligations, privacy requirements and local laws.
- **Other subsequently approved features**

## Items deferred to architecture design and development

Revision 3.2 freezes the functional requirements. The validation tasks and technical decisions below, together with infrastructure benchmarking, security testing and pricing research, are settled during architecture design and development, and none of them reopens the requirements.

### Validation work

- [ ] Benchmark infrastructure cost at 1,000, 10,000, 100,000 and 1,000,000 active navigation users
- [ ] Validate customer willingness to pay for digital addresses before setting subscription prices
- [ ] Evaluate CoMaps and its self-hosted map generation for licensing and technical fit
- [ ] Build the operating-cost model: payment processing fees, app-store commissions, verification costs and other operating expenses
- [ ] Select the on-device routing engine and the text-to-speech engine, and test language coverage
- [ ] Complete the legal review of OpenStreetMap data separation and of data protection obligations in each launch country

### Technical and commercial decisions for the design phase

| Topic | What the requirements settle | What is decided during design |
| --- | --- | --- |
| House numbering algorithm | Geographic order, odd and even sides, private reservation before subscription | The exact geographic algorithm, collision handling, street direction selection, exceptional scenarios, and how to number areas where building footprints are missing or inaccurate |
| P-number identifiers | Random numeric identifiers; no public enumeration; guessing attempts rate-limited | Identifier length, collision prevention and security thresholds |
| International family pricing | Each member's price follows the member's validated country of residence; processing fees are configurable; no mandatory diaspora surcharge | The country validation method and the safeguards against regional pricing abuse |
| Mixed-use properties | Commercial and residential units are registered, activated and verified independently, and the database supports them from the beginning | The unit typing model in the database design |
| Verification display | Four badge categories; identity, residential and ownership verification kept distinct | How each badge and certificate displays the verification types |
| Temporary address limits | The controls exist and are configurable | The actual values for counts, durations, cooldowns and proximity thresholds |
| Offline address validity | Cached proprietary records expire until re-synchronized | The validity duration, the synchronization interval and the tamper-resistance design |
| Audit log privacy | Role-based access, redaction, encryption and configurable retention | Retention periods under the applicable laws of each launch country |
| Contribution licensing | Contributions stay proprietary | The legal review of ODbL obligations, including contributions that are derived from or correct OpenStreetMap data |
| First public release | Features are released progressively | The exact features in the first public release, to be approved by the project owner |
