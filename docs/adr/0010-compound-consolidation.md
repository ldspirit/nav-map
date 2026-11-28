# 0010. Consolidate compounds before numbering

- Status: Accepted
- Date: 2026-11-28
- Decided by: project owner

## Context

Building footprints from satellite imagery are buildings, not land parcels. In Burkina Faso one compound commonly holds several mini-villas, studios, shops and other structures. Numbering each footprint as a property would give one compound several house numbers.

## Decision

- A building footprint is never automatically an independent parcel or residential property.
- Wherever possible, compounds are identified and consolidated before house numbers are permanently assigned.
- Each candidate property carries a confidence score. Blocks below the threshold stay in the Mapped state for review and are not numbered automatically.
- The model supports several footprints in one property, several residential and commercial units, shared and independent entrances, merging, subdivision and administrative corrections.
- Addresses that are already activated are preserved through every merge, split and correction.

## Conditions and consequences

- The spike assesses compound and parcel identification limits in at least two districts of Ouagadougou.
- The numbering algorithm takes consolidated properties as input, never raw footprints.
