# Street names and house numbers

- Status: Milestone 4, for review
- Date: 2027-01-01
- Code: `services/pipeline/addressing`, `services/address-preview`, the migration `20270103000100_addressing.sql`
- Decisions: ADR 0010 (compounds), ADR 0013 (rules), ADR 0014 (proposal, not decided)

**Everything produced so far is test data.** It exists only in databases that are deleted after a run, and in a private export on the build machine. No number is assigned for real use, and no setting for real use is decided.

## One run

`python -m addressing run` numbers one or both districts. Each district is one transaction: all of it is stored, or nothing.

| Step | What happens | File |
| --- | --- | --- |
| 1 | Building outlines of the district are loaded, each with its source, licence and date | `footprints.py` |
| 2 | Outlines without a property are put into candidate compounds, each with a confidence | `compounds.py` |
| 3 | Roads of the current OpenStreetMap extract form streets. The houses that have numbers show where each stored street goes on, and which roads have to wait | `streets.py`, `matching.py`, `osmdata.py` |
| 4 | Each candidate above the country's threshold goes to its nearest street. The others stay without a number | `job.py` |
| 5 | Streets and buildings that have house numbers in OpenStreetMap are left out and listed. So are streets whose name another street nearby already has, in whatever way it is written | `job.py` |
| 6 | New streets get a start, direction, type and name, and their properties are numbered. Later properties follow the rules of ADR 0013 | `naming.py`, `numbering.py` |
| 7 | Every case that the rules leave open becomes a task for an administrator | `place.review_task` |

- The run reads the OpenStreetMap database and writes the platform database. No OpenStreetMap row, line, name or building is copied: a street refers to its roads by way number. What is stored about the road is calculated from it: the point where numbering starts, a point for the label, the distance of each house, and a checksum of the street's OpenStreetMap name that shows when it changes.
- It prints counts, never a name or a number.
- The same input gives the same names, numbers and preview files. A second run changes nothing.
- Two settings per country decide what is numbered: `compound_confidence` and `street_attach_distance`. They have no default, so a run without them stops.

## Building outlines

Google Open Buildings, version 3, taken under CC BY 4.0. The area file names the download with its size and SHA-256. A file that differs is refused. Outlines with a confidence below 0.75 are not loaded. An outline that covers at least half of a stored one from another source is the same building and is not stored again.

## Candidate compounds

| Evidence | Confidence |
| --- | --- |
| A closed wall that a mapper drew, 100 to 3,000 m² | 0.9. Not measured: a person saw the wall |
| Buildings of one road block that are less than 1 m apart, nearest other building at least 10 m away | 0.48 |
| The same, nearest other building 8 to 10 m away | 0.20 |
| The same, nearest other building less than 8 m away | 0.11 |
| A group that covers more than 1,500 m² | 0.02. Too large for one compound |

The three values in the middle are measured, not chosen: the share of such groups that were exactly one real compound in the sample of walled compounds ([data quality](../spike/data-quality.md)). A road or a wall between two buildings always separates them.

A building that is loaded later joins a stored property when it is less than 1 m from it with no road or wall between, and the two together are not too large for one compound. Inside one wall the size does not matter. Otherwise it forms a new candidate. Stored properties are never grouped again. Before a property receives its number, its confidence is calculated again from the buildings that stand there by then, and the lower value counts.

A group is a **candidate**. It is not a parcel, and nothing in the product may say so until people have checked samples (roadmap, M4 T10).

## What the database enforces

- One property per street, number and letter, for ever, also after a number is withdrawn.
- No change of a stored number, of the point, side and distance it was measured with, or of a street's name, type, start or direction. A withdrawn number stays withdrawn.
- No new unit, number or building at a property that was merged into another one.
- A merge, split, correction or withdrawal and a numbering run wait for each other.
- A correction moves a property by at most 1 km.
- A merge, split, correction or withdrawal goes through a function that writes the audit event (ADR 0013).
- `place.public_house_number` is the only view for anything public. It holds the numbers of properties where somebody's address is active or in its grace period. A reserved number is not in it.
- One record per object of a dataset, so loading a file twice adds nothing.

## The private preview

`scripts/address-preview.sh build` makes the addresses of both districts in databases that exist only meanwhile, and writes an export into the ignored folder `data/address-preview`. `scripts/address-preview.sh serve` shows it at `http://127.0.0.1:8790`.

- The server listens on this machine's own address and answers only under this machine's names.
- The test-data label is part of the page, above the map and across it. No button hides it. The server does not start with files that lack the label.
- Generated data and OpenStreetMap roads are in separate files. The page draws them together by way number (ADR 0008).
- The public map page of milestone 2 has no part in it. A test searches that page and every committed file for the generated addresses and for the positions of the properties.
- The export has two lists per district for the check by a person: 50 compounds and 50 entrances, chosen at random and always the same. The answers go into the last columns, and `python -m addressing rates <list>` gives the error rate with its margin. The first column opens the property in the preview.

## Limits

- **Compounds:** see the data-quality report. This is the main risk of the whole addressing idea.
- **Entrances** are not known. A property goes to the nearest street, which may not be the one its door faces.
- **Streets cut by the edge of a district** start their numbers inside it (ADR 0013).
- **Compounds at the edge of a district** do not see the buildings outside it, so their confidence can be too high there.
- **Roads that changed** need an administrator more often than strictly necessary. The tool for that decision comes with milestone 10; until then the houses there wait (ADR 0013).
- **Rural rules, vacant land and learning from regional patterns** of the requirements are not built. Both test districts are urban.
- **Lane, avenue and crescent** are read from the road class and shape, because OpenStreetMap rarely has a width here.
- **The word filter** is a list, so it cannot know every word. Generated names come from a fixed list in the repository.
- **Names in local languages** need a native speaker for the list and for the filter.
