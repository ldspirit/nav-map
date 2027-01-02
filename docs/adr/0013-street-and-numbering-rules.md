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
- Two spellings of one name are the same name: accents, capitals, punctuation, "de" and "la", short forms and the word "rue" do not count. "Rue Grénoble" and "Rue de Grenoble" touch each other in Gounghin, and so do "8.28" and "rue 8.28". An avenue and a street with one name are two streets.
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
- A name is skipped when a street within 5 km has it, whether it was generated, comes from the government or is in OpenStreetMap, and whatever the type. The distance is measured between the nearest points of the two streets: "Avenue du Baobab" and "Rue du Baobab" do not both exist. It is also skipped when the English and French content filter refuses it, or when it is longer than 50 characters with its type.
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

Two kinds of property are left to an administrator in every run, also in the first one, with the task `numbering_problem`. The centre of one is less than half a metre from the line of its road, so it is on no side. The other is far from the street nearest to its buildings, more than twice `street_attach_distance`, as after a merge of two properties that lie apart.

A number that was ever given on the street is not given again on either side. The government may have given one of the other parity.

A building that arrives later joins the property it touches or nearly touches, unless the two together are too large for one compound. Whether a property without a number may have one is judged on the buildings that stand there now.

**This changes the expected result of one test of the prototype by name:** `test_infill_uses_only_the_same_side` expected "2A" for a property past the last number. It now expects "4". The other 24 tests are unchanged.

### A road that changes in a later OpenStreetMap extract

A wrong number can never be changed again. So wherever a changed road leaves a doubt, **nobody is numbered and an administrator decides.** Name, type, start, direction and every number of a stored street stay as they are in any case.

1. **The houses decide where a street goes on, all of them.** Each number keeps the point it was measured from, its side and its distance. The way numbers of a street only say which roads are compared. A road is the street when at least 80 % of all its numbered houses are on the same side as before, at a distance that differs by at most 10 m. A house beyond a dead end counts neither for nor against, because the road may have grown there.
    - New properties are measured from the stored start. The road may run either way, have grown, lost its start or closed to a ring. The distance is below zero before the stored start.
    - Houses within 30 m of each other do not show a direction. Then the stored start must still be on the road, far enough from them, or be its first point.
    - The old road line is not kept (ADR 0008). A road whose way numbers are all new is not recognised, even when it looks the same.
2. **No part of a street becomes another street.** A road waits when it has a way number of a stored street that goes on elsewhere or nowhere, when houses of such a street stand on it that stood on their own road before, when it fits the houses of a street like the second side of a divided road, when it lies on the line of a street, or when it continues such a piece. It waits in every run until an administrator has decided.
3. **A new house gets a number only when its surroundings are clear.** The numbered house before it and the one behind it belong to the same street and stand where their numbers say. Its distance stays between those of its two neighbours on its side. It does not stand where a missing road may have run: between two houses of that road, which cannot have bent farther from the straight line than the distance between their numbers allows. Only a house whose centre is within a quarter of `street_attach_distance` of its own street is clear enough there. And it is not before a start that the road has lost. While a house waits on a road that is no stored street yet, no new street begins on that road.

Numbers are not calculated again when a road is drawn more exactly.

| Situation | Task |
| --- | --- |
| None of its ways exists any more | `street_without_road` |
| The houses fit to none of its roads, or to more than one | `street_on_hold`, reason `houses_do_not_fit` |
| The street goes on, but a part of it is another road now | `street_on_hold`, reason `cut`. Later houses on the part that goes on are numbered |
| Two stored streets lie on one road | `street_on_hold` for both, reason `two_streets_on_one_road` |
| A new house waits because of one of these | `numbering_problem` for the house, with `road_changed` |
| Some ways of a street do not exist any more, and the street goes on | `street_road_changed` |
| A street with a generated name receives a name in OpenStreetMap | `street_named_in_openstreetmap`. The generated name stays. The new one may be the government's |
| The name of a street with an OpenStreetMap name changes or disappears | `street_renamed_in_openstreetmap`. Without a name, new houses wait. The platform keeps a checksum of the name, not the name (ADR 0008) |

A part that received a new way number, and on which no house of the street stands or continues, can become a street of its own. Nobody has an address there yet.

A house beyond the end of a road is measured at that end, in every extract. When the road grows there later, such a house can be out of order with its new neighbours by as much as it stood beyond the end, at most the distance within which a property belongs to a street. When a road with another name or class is drawn there later, that road is a street of its own, and the house keeps the number it has.

### Two streets with one name

Streets with one OpenStreetMap name that are more than 100 m apart are two streets, and both would have a number 1. Within 5 km only one of them is numbered: the one that has numbers already, otherwise the one with most properties. The others wait, with the task `street_name_twice`. When two have numbers already, for example after one was renamed, no new house on either gets one.

The same holds when a mapper later gives a road the name that the platform has generated for a street nearby. Here the type does not count: a generated name is never repeated, whatever the type.

### Existing house numbers

A street on which OpenStreetMap has house numbers is not numbered. Each one opens the task `street_has_existing_numbers`. OpenStreetMap does not say who gave a number, so an administrator finds out.

A building within 10 m of such a number gets no generated one either, when another street is nearer to it. It opens the task `numbering_problem` with `number_in_openstreetmap`.

### Merging, splitting and correcting a property

- **Merge:** the merged property stays as a record that points to the one that is kept. Its units and P-numbers are not touched. Its house number goes on working while it has a unit that is not retired, also one that is not activated yet; otherwise it is withdrawn. It gets no new unit, number or building. The location of the property that is kept does not move.
- **Split:** the chosen buildings go to a new property, which the next run numbers as one that arrived later. The old property keeps its number, units and P-numbers. Location and entrance stay with the part they belong to.
- **Undo a merge:** a split into the property that was merged. It gets its buildings back and still has its units, and its number if that was not withdrawn.
- **Correct:** location or entrance changes, by at most 1 km, and the number stays. A merged property can be corrected while its number is in use.
- **Withdraw:** a wrong number is withdrawn and used up for ever. It is refused when the property has a unit that is not retired, because that person must be told first. The notice comes in a later milestone.
- Each of them is a database function that writes the audit event, and locks the units first, so that none is activated in between. It waits for a numbering run of the country, and a run waits for it. The services cannot change a property, a building's property or a number in any other way.
- The service that calls the function says who acts. The database cannot check that; the administrator accounts of milestone 10 will.

## Conditions and consequences

- **How well changed roads are followed** was measured with real extracts. Each numbered house on a street whose road had changed was left out in turn and measured as a new one.

    | Extract of 1 January 2025, compared with | 1 January 2026 | 31 December 2026 |
    | --- | --- | --- |
    | Streets whose road changed, of 974 | 32 | 98 |
    | of them on hold, completely or for a cut part | 6 | 19 |
    | Houses left out | 1,349 | 2,833 |
    | Same side, within 10 m | 1,257 | 2,407 |
    | Would wait for an administrator | 90 | 420 |
    | Farther along than before, by 10 to 43 m | 2 | 6 |

    The houses of the last line stood beyond the end of a road that has grown since. Their new distance is the better one, and still behind the other houses of their side. One of them is on the other side of the longer road.

- **Random towns** test the rules where nobody thought of a case: roads that are cut, joined, turned round, renamed, grown, missing for a while or drawn a little differently, in any order. It is known where each house really stands. A million of these towns ran through the rules alone, and 1,200 through the whole run and the database. No later house got a number of a wrong street, side or place. In the 1,200, no stored number changed either, and a second run on the same map did nothing.
- **The price is work for an administrator.** Three real extracts were run one after the other, of 1 January 2025, 1 January 2026 and 31 December 2026, with more buildings each time. At the end 19,955 properties had a number on 993 streets. 15 streets were on hold, 3 had no road any more, and 96 properties waited because of them: one in 200.
- A task exists once for each kind and subject. A decision closes it, and it stays closed while the situation is the same. It opens again, with the earlier decision in it, when the situation is another one, or had ended and is back, or when a road changes once more. Closing a task does not change a street or a number by itself. Milestone 10 gives administrators a screen for the tasks, and the tool to say how a street lies on its new road.
- **Streets that the district's edge cuts** are numbered from the first property inside the district. When the neighbouring area is numbered later, properties before that one may find no free number and open tasks. Whole streets, not boxes, must be numbered before permanent use. This is in the backlog.
- Two districts less than 4 km apart are refused, because each run would see another part of the same road.
- "Boucle" is the chosen French word for a crescent. "Croissant" is the literal one, but it is not used for streets in French. The project owner can change it until the first permanent number.
- The content filter covers English and French. The requirements also ask for local languages. That needs a native speaker and is in the backlog.
- These rules number properties in sequence. ADR 0014 proposes another way of numbering, for the project owner to decide.
