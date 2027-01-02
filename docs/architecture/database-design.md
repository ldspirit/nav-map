# Database design

- Status: Milestone 1, with the additions of milestone 4
- Date: 2027-01-01
- Source of truth: the migrations in `db/platform/migrations` and `db/osm/migrations`. This document explains them.

## Two databases

| Database | Holds | Never holds |
| --- | --- | --- |
| `navmap_platform_<environment>` | Properties, units, streets, numbers, P-numbers, people, billing, settings, audit | Rows copied from OpenStreetMap |
| `navmap_osm_<environment>` | Roads, places, buildings and addresses from OpenStreetMap | Anything the platform generated |

- The platform refers to OpenStreetMap only by way number or coordinates (ADR 0008).
- A street whose name belongs to OpenStreetMap has no name in the platform database, only its way numbers. The name is looked up when needed.
- `openstreetmap` is not an accepted source for a platform object.

## Roles

| Role | Can do |
| --- | --- |
| Owner, one per database | Owns the tables and runs migrations. Services never use it |
| `import` (OpenStreetMap only) | Loads extracts. The services cannot write this database |
| `app` | Everyday reads and writes. Cannot read the audit log, write a state, or change a setting, plan or price directly. Since milestone 4 it cannot change a stored property or house number directly either, only add new ones, and of a stored street only the list of its OpenStreetMap ways |
| `state` (platform only) | The only service role that can write the state of a unit or P-number. Used by the state service in M5 |

- Each environment has its own login roles and passwords. Of the project's databases, a role can connect only to its own.
- `app` may call one function that changes states: account deletion. It retires the person's P-numbers, deactivates a unit left without a resolvable one, and records each change in the audit log.

## Platform database

The schemas separate places from people. No table in `place` refers to a person, so deleting a person never touches a property.

### `place`

| Table | Holds | Main rules |
| --- | --- | --- |
| `provenance` | Source, licence and date | Required by every street, property, footprint and contribution |
| `street` | Name or OpenStreetMap reference, type, start and direction | Name, type, start and direction never change. Generated names have at most 50 characters |
| `property` | Location, entrance, confidence | Permanent. `merged_into` records a merge. Merge, split and correction are functions that write the audit event |
| `footprint` | Building outline | Several per property, or none yet (ADR 0010). Moves to another property only through a merge or split |
| `address_number` | Number, suffix, side, distance along the street, and the point that was measured | One property per street, number and suffix, for ever. Odd on the left and even on the right, except for government numbers. The distance is below zero where a road has grown before its start (ADR 0013) |
| `review_task` | A case that the addressing rules leave to an administrator | One per kind and subject. Closing it needs a decision. `current` says whether the last run still found the situation |
| `public_house_number` (view) | Numbers of properties with an active address or one in its grace period | The only source for anything public. A reserved number is not in it |
| `unit` | Designator, residential or commercial, state | Both kinds can exist in one property. No new one at a merged property |
| `p_number` | Every P-number issued at a property, and its state | Never issued twice at a property, and never given to a second person. Residential units only |
| `contribution` | A proposed object and the decision | A rejection needs a reason |

### `person`

Every row disappears with the account.

| Table | Holds | Main rules |
| --- | --- | --- |
| `account` | Contact details, country of residence | An email address or a telephone number is required |
| `device` | Registered devices | |
| `occupancy` | The only link between a person and a P-number | One person per P-number |
| `contribution_author` | Who proposed a contribution | |
| `verification` | Identity, residential, ownership or business | The badge and the kind must match, so a tenant is never recorded as an owner |
| `temporary_share` | Hash of the link token, location, expiry | An expiry is required. It has no column for a P-number, unit or property |

### `billing`

| Table | Holds | Main rules |
| --- | --- | --- |
| `payer` | Who pays | Separate from the member. Loses its account link when the person is deleted |
| `plan`, `price` | Plans, and dated prices per country | No price is supplied by a migration. Services can only read them |
| `country_multiplier`, `exchange_rate` | Dated values for the price calculation (M7) | |
| `family_plan`, `family_member` | One payer, many members | The keys connect a payer to a member, so the API must keep the member's documents and location private |
| `subscription` | Period, and whether it came from a payment, trial or promotion | Points to the unit, which sets the price country |
| `payment` | Provider reference, status, amount | A provider reference is stored once. Wallet numbers are never stored |

### `ops`

| Table | Holds | Main rules |
| --- | --- | --- |
| `environment` | One marker row | A service refuses a database marked as another environment or kind |
| `setting_definition`, `setting` | Known settings, and their values per country | There are no default values. A missing one is an error |
| `audit_event` | Actor, action, row id, reason, values before and after | No service role can change or delete an event, and a trigger also stops the owner. The thing acted on is given by its row id only |
| `audit_visible_field` | Fields of the before and after values shown in clear | Every other field is redacted |

## OpenStreetMap database

`osm.extract` records each import and its counts. Roads, places, buildings, addresses, and the walls, fences and hedges that milestone 4 added belong to an extract, and one extract per area is current. An import is one transaction, so a failed one leaves the previous data in use. It removes the older extract of the area when it succeeds.

## Choices to know about

- **P-numbers of deleted people stay** in `place.p_number`, retired. That table has no link to the person. Without this, the same number could be issued to somebody else.
- **The audit log can still connect a deleted account to its home.** It keeps the account's identifier, and the events written by the deletion name the P-number and unit by their row ids. Only administrators can read it. It keeps only the network part of an internet address.
- **The legal review (gate G8)** should confirm both points above, and how long the audit log is kept.
- **Free text in an audit reason** is cleaned of email addresses, P-numbers and long digit runs. A person's name cannot be detected, so the admin screens must warn about it (M10).
- **Payment records survive deletion** without a person. How long they are kept depends on the law of each country.
- **Grace period per plan:** the requirements ask for it per country and per plan. Settings are per country only so far; M7 adds the plan.
- **Changing plans and prices** needs functions that also write the audit event. They come with M7.
- **Who decided a contribution** is not stored yet. It comes with administrator accounts (M10).
- **Creating a development database** has no command yet; only the tests create databases.
- **Audit retention** is not built yet. It comes with the admin dashboard (M10).
- **Merging properties** that have units which are not retired: the merged property keeps its units, P-numbers and number, and points to the one that is kept (ADR 0013).
- **Who acts** in an audit event of a merge, split, correction or withdrawal is what the calling service says. The database cannot check it before administrator accounts exist (M10).
- **Administrator accounts** and **sessions** are added in M10 and M5.
- **Kysely** (ADR 0009) is not used yet, because this milestone has only a few fixed queries. It arrives with the first real query code.
