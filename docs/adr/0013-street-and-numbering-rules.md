# 0013. Street, naming and numbering rules for the open cases

- Status: Accepted
- Date: 2027-01-01
- Decided by: engineering, within roadmap milestone 4

## Context

The architecture describes how to number a street. It leaves open how unnamed roads form a street, how the six types are recognised, what happens to a property that arrives later in four situations, and what happens when a road changes in OpenStreetMap. Milestone 4 needs an answer for each.

Two rules are fixed and decide most cases: a stored number is never changed or given to another property, and a street's name, type and direction never change.

## Decision

### Which roads form one street

- Roads that can carry addresses: trunk, primary, secondary, tertiary, residential, unclassified, living street, pedestrian streets and alleys. Footpaths, tracks, service roads, links, roundabouts and roads closed to the public cannot.
- At a junction, a road continues in the road that turns by less than 30 degrees, when both have the same name, or both have none and the same class group. The straightest pairs are joined first. Two roads that are alone at the junction with their name are joined at any angle.
- Streets with the same name that are less than 100 m apart are one street. This covers a roundabout in the middle, the two sides of a divided road and a side branch. Distances are measured along the longest line. Roads beside it belong to the street without making it longer.
- Every road of a street is stored by its OpenStreetMap way number. The line itself is not copied (ADR 0008).

### Where a street starts

- At its northern end when it runs more north to south than east to west, otherwise at its eastern end, as the architecture says. A ring starts at its most northern point and runs clockwise.

### Type of a generated street

The first rule that fits decides.

| Type | French | Rule |
| --- | --- | --- |
| Crescent | Boucle | The street is a ring |
| Road | Route | Trunk, primary or secondary road |
| Close | Impasse | Local street of at most 400 m with exactly one dead end |
| Crescent | Boucle | No dead end, and it turns by 90 degrees or more, mostly one way and not at one corner |
| Lane | Ruelle | Alley or pedestrian street |
| Avenue | Avenue | Tertiary road |
| Street | Rue | Everything else |

OpenStreetMap rarely gives a width in Ouagadougou, so "wide planned street" and "less than 4 m" are read from the road class.

### Generated names

- A name belongs to the theme of its district and follows a fixed order: the theme's names in alphabetical order, then the same names with one of 20 positive qualifiers. Streets receive names from north to south and from west to east.
- It is stored as it is said after the type, with its article: `du Baobab` gives "Rue du Baobab".
- A name is skipped when a street within 5 km has it, generated or in OpenStreetMap, whatever the type. The distance is measured between the nearest points of the two streets: "Avenue du Baobab" and "Rue du Baobab" do not both exist. It is also skipped when the English and French content filter refuses it, or when it is longer than 50 characters with its type.
- A street that has a name in OpenStreetMap keeps it. The platform stores no name for it.

### A property that arrives after its street was numbered

| Situation | Result |
| --- | --- |
| Between two numbered properties of its side | The number of the lower neighbour with the next free letter: 5A, 5B. **Letters follow the order of arrival, not the position.** A property between 5 and 5A receives 5B |
| Between two, and all 26 letters are used | Task `suffixes_used_up` |
| Past the last number of its side | The next number that the first walk along the street would have given, in step with the other side. Not a letter |
| First property on a side without numbers | The same |
| Before the first number of its side | The number that the walk would have given, when it is lower than the first one. Otherwise the next lower number of its side |
| Before the first number, and its side starts at 1 or 2 | Task `number_before_first` |

A number that was ever given on the street is not given again on either side. The government may have given one of the other parity.

A building that arrives later joins the property it touches or nearly touches, unless the two together are too large for one compound. Whether a property without a number may have one is judged on the buildings that stand there now.

**This changes the expected result of one test of the prototype by name:** `test_infill_uses_only_the_same_side` expected "2A" for a property past the last number. It now expects "4". The other 24 tests are unchanged.

### A road that changes in a later OpenStreetMap extract

- A stored street is found again by its way numbers. When several lines have some of them, the one with most of them is the street. Name, type, start, direction and every number stay as they are. Only the list of way numbers is updated.
- **New properties are measured from the stored start, and the houses that have numbers say where it lies on the new line.** Each number keeps the point it was measured from, its side and its distance. The old road line is not kept (ADR 0008).
- The new line may run either way, have grown or lost its start, or have closed to a ring. It is accepted when at least 80 % of those houses agree on one direction and one start: the same side, and a distance that differs by at most 10 m. At least two witnesses are needed, and the stored start counts as one while it is on the road: a single house always agrees with itself. The distance is below zero before the stored start, and right when the start itself is gone.
- A new property also needs the agreement of the numbered house before it and of the one behind it. Its distance stays between those of its two neighbours on its side.
- **Without agreement, nobody is numbered and an administrator decides.** A wrong number could never be changed again.
- A street whose ways are all gone is looked for on the roads that are left: one that fits its houses in the same way is the same street, drawn again.
- Numbers are not calculated again when a road is drawn more exactly.

| Change | Result |
| --- | --- |
| The street loses some of its ways, or its OpenStreetMap name, or another street takes its line | Task `street_road_changed` |
| The houses with numbers do not fit to the new line | The street and its numbers stay. New properties wait, in one task `street_road_changed` with the note `numbering_on_hold` |
| They fit, but not near a new property | That property waits. Task `numbering_problem` |
| None of its ways exists any more, and no other road fits | The street and its numbers stay. Task `street_without_road` |
| A street with a generated name receives a name in OpenStreetMap | The generated name stays. Task `street_named_in_openstreetmap`, because the new name may be the government's |

### Existing house numbers

A street on which OpenStreetMap has house numbers is not numbered. Each one opens the task `street_has_existing_numbers`. OpenStreetMap does not say who gave a number, so an administrator finds out.

### Merging, splitting and correcting a property

- **Merge:** the merged property stays as a record that points to the one that is kept. Its units and P-numbers are not touched. Its house number goes on working while it has a unit that is not retired, also one that is not activated yet; otherwise it is withdrawn. Nobody can register a new unit there. The location of the property that is kept does not move.
- **Split:** the chosen buildings go to a new property, which the next run numbers as one that arrived later. The old property keeps its number, units and P-numbers. Location and entrance stay with the part they belong to.
- **Undo a merge:** a split into the property that was merged. It gets its buildings back and still has its units, and its number if that was not withdrawn.
- **Correct:** location or entrance changes, the number stays. A merged property can be corrected while its number is in use.
- **Withdraw:** a wrong number is withdrawn and used up for ever. It is refused when the property has a unit that is not retired, because that person must be told first. The notice comes in a later milestone.
- Each of them is a database function that writes the audit event, and locks the units first, so that none is activated in between. The services cannot change a property, a building's property or a number in any other way.
- The service that calls the function says who acts. The database cannot check that; the administrator accounts of milestone 10 will.

## Conditions and consequences

- **How well changed roads are followed** was measured with the extracts of 2025 and 2026. 31 of 977 streets had another line. Each of their 1,340 numbered houses was left out in turn and numbered as a new one: 1,320 received their distance within 10 m, 8 would wait, and for 12 the road had been drawn elsewhere just there (7 distances differ by 16 to 77 m, 5 are on the other side). Those still stand between the numbers of their neighbours.
- A task is opened once for each kind and subject, and a closed one stays closed. The exception is `street_road_changed`: a road can change again, which opens the task again with the earlier decision in it. Milestone 10 gives administrators a screen for them.
- **Streets that the district's edge cuts** are numbered from the first property inside the district. When the neighbouring area is numbered later, properties before that one may find no free number and open tasks. Whole streets, not boxes, must be numbered before permanent use. This is in the backlog.
- Two districts less than 4 km apart are refused, because each run would see another part of the same road.
- "Boucle" is the chosen French word for a crescent. "Croissant" is the literal one, but it is not used for streets in French. The project owner can change it until the first permanent number.
- The content filter covers English and French. The requirements also ask for local languages. That needs a native speaker and is in the backlog.
- These rules number properties in sequence. ADR 0014 proposes another way of numbering, for the project owner to decide.
