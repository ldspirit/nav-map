# 0014. Distance-based house numbers

- Status: Proposed, for the project owner to decide. Nothing is built on it
- Date: 2027-01-01
- Decided by: not decided

## Context

The requirements describe numbers in sequence: of 100 properties on a street, the 57th has number 57. Milestone 4 builds that. Its measurements ([data quality](../spike/data-quality.md)) show two things that were not known when it was decided:

- Building outlines show about one compound in three correctly. With numbers in sequence, one wrong compound moves every number after it. When the same buildings were grouped in two slightly different ways, 23 % of them kept their address in Gounghin and 43 % in Nioko 2.
- The door numbers that exist in Ouagadougou today may be distances in metres. The evidence is thin: it is clear on **one** street with eight doors. Three other streets have two doors each: one pair fits, one does not, and on one the doors are too close together to compare. This is a reason to ask the Commune, not a proof.

## Proposal

The house number is the distance in metres from the start of the street to the property, odd on the left and even on the right. When that number is taken, the property receives the next free one of its side.

Everything else in ADR 0013 stays: how streets are formed, where they start, names, and that a stored number never changes.

| | In sequence, as built | By distance, proposed |
| --- | --- | --- |
| A compound was grouped wrongly | Every number after it is affected | Its own number is affected, and sometimes the next one: in the test, 4.4 % of the addresses in Gounghin and 6.6 % in Nioko 2 took the next free number because their own was taken |
| A house is built between 5 and 7 | 5A, and 5B for the next one | Its own number, without a letter |
| What a number says | The position in the row | "57" is 57 m from the start, which helps to find it offline |
| Houses that face each other | Neighbouring numbers, such as 57 and 58 | Close numbers, such as 57 and 60 |
| Length of numbers | Short | Longer: three digits from 100 m, four from 1 km |
| Existing numbers in Ouagadougou | Another system on the one street that shows a system | The same system on that street. Unknown elsewhere |

## Conditions and consequences

- It changes the frozen requirements: the example of 57 Hope Street, and the letters for later properties, which would become rare. Only the project owner can approve that.
- The change is one function and its tests. All numbers so far are test data, so nothing has to be moved.
- **It must be decided before the first permanent number.** Afterwards it is not possible, because numbers never change.
- It does not solve the recognition of compounds. It limits the damage of an error to one property, or a few next to each other.
- A street that grows before its start has the same difficulty in both systems: nothing is lower than 1.
- The first reason, the damage done by a wrong compound, is measured on 33,938 buildings and stands on its own. The second, the existing door numbers, does not: 27 of the 29 pairs of doors that were compared are on one street. The Commune of Ouagadougou should be asked for its method before the decision.
