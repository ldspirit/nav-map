# Geographic data quality in two districts of Ouagadougou

Spike section B, measured in milestone 4 on 1 January 2027. Labels as in [results.md](results.md): **Tested**, **Estimate**, **Documentation-based**, **Unverified**.

- **Districts:** Gounghin (a box round the OpenStreetMap place names Gounghin Nord and Gounghin Sud) and Nioko 2 (a box round 12.430, -1.458). The position of Nioko 2 is "from OpenStreetMap, to be confirmed by Luc".
- **Data:** the OpenStreetMap extract of 1 January 2026, and Google Open Buildings version 3.
- **Measured with:** `python services/pipeline/tests/measure_quality.py <extract> <buildings>`. It prints the figures labelled Tested. Those about the test run itself (streets and properties numbered, and the year of changes) come from `scripts/accept.sh M4`.
- **Not done:** no person has compared anything with the ground or with imagery. That is roadmap test M4 T10, behind gate G9.

## The three findings that matter

1. **Building outlines do not show compounds.** Against 2,217 compounds whose wall a mapper drew, grouping buildings by roads and spacing found exactly one compound in 37 % of cases. It split the compound in 33 % and merged it with a neighbour in 30 %. Other distances give the same picture. **Tested**
2. **The door numbers that Ouagadougou has today are distances in metres.** On the four streets where OpenStreetMap has two or more of them, the difference between two door numbers is the distance between the doors in metres, within 30 %, for 28 of 29 pairs (middle value 0.97 per metre). **Tested, on a very small sample**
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

In the test run 6,255 properties in Gounghin received a number, on 215 streets, and 12,435 in Nioko 2 on 776. On every street the numbers are unique, on the right side and rise with the distance. **Tested**, also by measuring 836 streets again on OpenStreetMap's own road lines.

| Measure | Gounghin | Nioko 2 |
| --- | --- | --- |
| Numbers skipped to keep the two sides in step | 18.6 % | 19.6 % |
| One property in ten arrives later: takes a letter | 582 of 657 | 939 of 1,271 |
| One property in ten arrives later: needs an administrator | 15 | 98 |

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

The districts were numbered with the extract of 1 January 2025 and then run again with that of 1 January 2026. None of 18,715 numbers, 978 streets and 19,771 properties changed. One street and two numbers were added. Four tasks for an administrator were opened: three streets lost a part of their road, and one lost all of it. **Tested**

## What this means

- **No permanent number should be given on today's candidates.** The threshold of 0.05 that the test run uses exists to fill a labelled preview. Most of the compounds behind those numbers are probably not exact. What the threshold should be for real use is a decision for the project owner, after T10.
- **A better source for compounds is needed:** the Commune's survey, the cadastre, or residents who confirm their own compound when they subscribe. They are in the backlog.
- **Distance-based numbers would suit this data much better** and match the numbers already on Ouagadougou's doors. ADR 0014 proposes them. The decision is the project owner's.
- **The Commune should be asked** which districts it is numbering and how to receive its data. Government numbers take precedence, so a generated number on a street that the city numbers next year would be in its way.
