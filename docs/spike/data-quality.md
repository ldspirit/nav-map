# Geographic data quality in two districts of Ouagadougou

Spike section B, measured in milestone 4 on 1 January 2027. Labels as in [results.md](results.md): **Tested**, **Estimate**, **Documentation-based**, **Unverified**.

- **Districts:** Gounghin (a box round the OpenStreetMap place names Gounghin Nord and Gounghin Sud) and Nioko 2 (a box round 12.430, -1.458). The position of Nioko 2 is "from OpenStreetMap, to be confirmed by Luc".
- **Data:** the OpenStreetMap extract of 1 January 2026, and Google Open Buildings version 3.
- **Measured with:** `python services/pipeline/tests/measure_quality.py <extract> <buildings>`. It prints the figures labelled Tested. Those about the test run itself (streets and properties numbered, and the year of changes) come from `scripts/accept.sh M4`.
- **Not done:** no person has compared anything with the ground or with imagery. That is roadmap test M4 T10, behind gate G9.

## The three findings that matter

1. **Building outlines do not show compounds.** Against 2,217 compounds whose wall a mapper drew, grouping buildings by roads and spacing found exactly one compound in 37 % of cases. It split the compound in 33 % and merged it with a neighbour in 30 %. Other distances give the same picture. **Tested**
2. **The door numbers that Ouagadougou has today may be distances in metres.** On one street with eight doors in OpenStreetMap, the difference between two door numbers is the distance between the doors in metres, within 30 %, for all 27 pairs. Three other streets have two doors each: one pair fits, one does not, one cannot be compared. So **one street** shows the system, and nothing is known about the others. **Tested, far too small a sample to be sure**
3. **The city is renewing its addresses.** A press article of 2 April 2025 says that the Commune, with European Union support, numbers street by street and door by door: arrondissements 1 and 2 done, 5 and 12 starting, about 2,277 streets and 43,000 doors. **Documentation-based:** [one article](https://burkina24.com/?p=399906), not confirmed with the Commune. It does not say which numbering method is used, and names neither Gounghin nor Nioko.

What follows from them is in "What this means" at the end.

## B1. Road coverage

Share of building outlines (confidence 0.75 or more) near an OpenStreetMap road. **Tested**

| Within | Gounghin, any road | Gounghin, a street that can carry addresses | Nioko 2, any road | Nioko 2, a street that can carry addresses |
| --- | --- | --- | --- | --- |
| 30 m | 88.6 % | 85.4 % | 94.5 % | 93.9 % |
| 50 m | 98.2 % | 94.7 % | 98.6 % | 98.2 % |
| 100 m | 99.2 % | 96.7 % | 99.8 % | 99.6 % |

OpenStreetMap roads are good enough to give almost every building a street. The check of 50 roads against imagery is not done.

## B2. Building outlines

| Measure | Gounghin | Nioko 2 |
| --- | --- | --- |
| Outlines in Open Buildings | 24,896 | 32,741 |
| With confidence 0.75 or more, which are used | 14,959 | 21,941 |
| Of these, 0.90 or more | 1,163 | 249 |
| Middle area of those used | 51 m² | 29 m² |
| Buildings in OpenStreetMap | 7,848 | 1 |
| OpenStreetMap buildings that an outline meets | 79.6 % | Too few |
| Outlines that meet an OpenStreetMap building | 42.0 % | Too few |

**Tested.** Nioko 2 has enough outlines to work with, which OpenStreetMap alone did not offer. Whether an outline is a real building, and how many are missing, needs the check by a person.

## B3. Compounds

### Against real walls

OpenStreetMap has closed walls round 2,217 compounds with a building in the whole city. The grouping was run without seeing them. **Tested**

| Buildings closer than this are one group | Exactly the compound | Split into several | Merged with a neighbour |
| --- | --- | --- | --- |
| 0.5 m | 37.4 % | 36.6 % | 26.0 % |
| **1.0 m, used** | **36.8 %** | **33.4 %** | **29.8 %** |
| 1.5 m | 35.6 % | 30.8 % | 33.6 % |

How often a group was right depends on the space round it:

| Nearest other building | Groups | Exactly one compound |
| --- | --- | --- |
| Less than 8 m away | 2,996 | 11.4 % |
| 8 to 10 m | 266 | 19.5 % |
| 10 m or more | 881 | 47.8 % |

These shares are the confidence that the platform stores (rounded: 0.11, 0.20, 0.48). A variant that used the width of street fronts was no better (27 to 39 %, from a script that was not kept).

The walls are not a random sample: mappers draw the walls they can see, often of large or isolated compounds. In dense blocks the share may be lower. **Unverified**

### In the districts

| Measure | Gounghin | Nioko 2 |
| --- | --- | --- |
| Candidate compounds | 7,076 | 12,695 |
| Mean number of buildings in one | 2.1 | 1.7 |
| With confidence 0.48, the highest found here | 244 | 281 |
| Too large for one compound, held back | 125 | 6 |
| Share of buildings in those | 9.7 % | 0.3 % |

No candidate in the two districts has a mapped wall round it.

## B4. Entrances

Nothing is known. No source gives entrances, so a property goes to its nearest street. The list of 50 entrances per district for the check by a person is ready.

## B5. House numbers

In the test run 6,234 properties in Gounghin received a number, on 211 streets, and 12,393 in Nioko 2 on 776. 43 more wait for an administrator because the middle of their buildings lies on the line of a road, so that they are on no side of it. On every street the numbers are unique, odd on the left and even on the right, and rise with the distance. **Tested**, also by measuring 831 streets again on OpenStreetMap's own road lines. Left and right are those of the longest line of a street. On a side branch that has the same name they can look mixed: one named street in Gounghin has such a branch, 533 m long with 21 numbers (counted once with a separate script).

| Measure | Gounghin | Nioko 2 |
| --- | --- | --- |
| Numbers skipped to keep the two sides in step | 18.7 % | 19.7 % |
| One property in ten arrives later: takes a letter | 583 of 657 | 960 of 1,268 |
| One property in ten arrives later: needs an administrator | 16 | 103 |

**How much a number depends on getting every compound right.** The same buildings were grouped at 1.0 m and at 0.5 m, and numbered both times. **Tested**

| Buildings that keep the same address | Gounghin | Nioko 2 |
| --- | --- | --- |
| Numbers in sequence, as built | 22.9 % | 43.0 % |
| Numbers that are the distance in metres | 81.2 % | 81.0 % |

With numbers in sequence, one wrong compound moves every number after it. With distances it changes only its own. 4.4 % and 6.6 % of the distance numbers were taken already, and the property took the next free one.

## B6. Navigation with OpenStreetMap roads only

| Buildings farther from a road for cars than | Gounghin | Nioko 2 |
| --- | --- | --- |
| 50 m | 1.9 % | 1.6 % |
| 100 m | 0.9 % | 0.3 % |
| 200 m | 0.0 % | 0.0 % |

**Tested.** In these two districts missing roads do not limit navigation. Whether each mapped road can really be driven is not checked.

## One year of changes

The districts were numbered with the extract of 1 January 2025 and then run again with that of 1 January 2026. None of 18,653 numbers, 974 streets and 19,771 properties changed. One street and two numbers were added. Six streets need an administrator: five are on hold, completely or for a part that was cut off, and one lost its whole road. One more has another name now. **Tested**

The same was done with one building in ten missing in the first year and all of them in the second. 1,147 properties received a number later. 1,074 of them stand on a street of simple shape and could be measured again on the road as it was in 2025: none is more than 10 m off, on the wrong side or out of order. 987 stand between two numbered houses of one street, and all of them are on that street. 14 properties wait for an administrator because of a road that has changed, and 75 because no number is free before the first one. **Tested**

With a third extract, of 31 December 2026, and more buildings each time, 19,955 properties had a number on 993 streets at the end. 15 streets were on hold, 3 had no road any more, and 96 properties waited because of them. **Tested** once, with a separate script. The houses of a street whose road had changed were also left out one by one and measured again; ADR 0013 has the result.

## What this means

- **No permanent number should be given on today's candidates.** The threshold of 0.05 that the test run uses exists to fill a labelled preview. Most of the compounds behind those numbers are probably not exact. What the threshold should be for real use is a decision for the project owner, after T10.
- **A better source for compounds is needed:** the Commune's survey, the cadastre, or residents who confirm their own compound when they subscribe. They are in the backlog.
- **Distance-based numbers would suit this data much better**, because a wrong compound would change only its own number. Whether they also match the numbers on Ouagadougou's doors is not known. ADR 0014 proposes them. The decision is the project owner's.
- **The Commune should be asked** which districts it is numbering and how to receive its data. Government numbers take precedence, so a generated number on a street that the city numbers next year would be in its way.
