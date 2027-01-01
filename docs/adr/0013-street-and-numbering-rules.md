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
- A name is skipped when a street within 5 km has it, generated or in OpenStreetMap, whatever the type: "Avenue du Baobab" and "Rue du Baobab" do not both exist. It is also skipped when the English and French content filter refuses it, or when it is longer than 50 characters with its type.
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

**This changes the expected result of one test of the prototype by name:** `test_infill_uses_only_the_same_side` expected "2A" for a property past the last number. It now expects "4". The other 24 tests are unchanged.

### A road that changes in a later OpenStreetMap extract

- A stored street is found again by its way numbers. When several lines have some of them, the one with most of them is the street. Name, type, start, direction and every number stay as they are. Only the list of way numbers is updated.
- New properties are measured from the stored start. When the road has grown at that end, their distance is below zero.
- Numbers are not calculated again when a road is drawn more exactly.

| Change | Result |
| --- | --- |
| The street loses some of its ways, or its OpenStreetMap name, or another street takes its line | Task `street_road_changed` |
| None of its ways exists any more | The street and its numbers stay. Task `street_without_road` |
| A street with a generated name receives a name in OpenStreetMap | The generated name stays. Task `street_named_in_openstreetmap`, because the new name may be the government's |

### Existing house numbers

A street on which OpenStreetMap has house numbers is not numbered. Each one opens the task `street_has_existing_numbers`. OpenStreetMap does not say who gave a number, so an administrator finds out.

### Merging, splitting and correcting a property

- **Merge:** the merged property stays as a record that points to the one that is kept. Its units and P-numbers are not touched. Its house number goes on working when somebody activated an address there; otherwise it is withdrawn. The property that has the house number is the one to keep.
- **Split:** the chosen buildings go to a new property, which the next run numbers as one that arrived later. The old property keeps its number, units and P-numbers.
- **Correct:** location or entrance changes, the number stays.
- **Withdraw:** a wrong number is withdrawn and used up for ever. It is refused when somebody activated an address at the property, because that person must be told first. The notice comes in a later milestone.
- Each of them is a database function that writes the audit event. The services cannot change a property, a building's property or a number in any other way.

## Conditions and consequences

- A task is opened once for each kind and subject, and a closed one stays closed. The exception is `street_road_changed`: a road can change again, which opens the task again with the earlier decision in it. Milestone 10 gives administrators a screen for them.
- **Streets that the district's edge cuts** are numbered from the first property inside the district. When the neighbouring area is numbered later, properties before that one may find no free number and open tasks. Whole streets, not boxes, must be numbered before permanent use. This is in the backlog.
- Two districts less than 4 km apart are refused, because each run would see another part of the same road.
- "Boucle" is the chosen French word for a crescent. "Croissant" is the literal one, but it is not used for streets in French. The project owner can change it until the first permanent number.
- The content filter covers English and French. The requirements also ask for local languages. That needs a native speaker and is in the backlog.
- These rules number properties in sequence. ADR 0014 proposes another way of numbering, for the project owner to decide.
