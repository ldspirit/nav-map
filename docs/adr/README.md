# Architecture decision records

One numbered Markdown file per decision. A record is never deleted; a later record supersedes it.

## Index

| No. | Decision | Status |
| --- | --- | --- |
| [0001](0001-offline-first-stack.md) | Offline-first stack: MapLibre, Ferrostar, Valhalla, Planetiler | Conditionally accepted |
| [0002](0002-comaps-as-fallback.md) | CoMaps is a fallback, not the foundation | Accepted, pending spike comparison |
| [0003](0003-personal-offline-address-cache.md) | Personal offline address cache | Accepted |
| [0004](0004-voice-guidance.md) | Voice guidance from the phone's built-in speech | Accepted |
| [0005](0005-build-order.md) | Android and web first, then iOS | Accepted |
| [0006](0006-european-hosting.md) | European hosting at launch | Conditionally accepted |
| [0007](0007-p-number-format.md) | P-number identifier format | Proposed, pending security testing |
| [0008](0008-two-databases.md) | Separate proprietary and OpenStreetMap-derived databases | Accepted |
| [0009](0009-engineering-toolchain.md) | Engineering toolchain | Accepted on paper |
| [0010](0010-compound-consolidation.md) | Consolidate compounds before numbering | Accepted |
| [0011](0011-local-build-environment.md) | Local build and test environment without containers | Accepted |
| [0012](0012-map-pipeline-and-pack.md) | Map pipeline and offline pack | Accepted |
| [0013](0013-street-and-numbering-rules.md) | Street, naming and numbering rules for the open cases | Accepted |
| [0014](0014-distance-based-numbers.md) | Distance-based house numbers | Proposed, for the project owner to decide |

## Template

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Conditionally accepted | Superseded by NNNN
- Date: YYYY-MM-DD
- Decided by: project owner | engineering

## Context

## Decision

## Conditions and consequences
```
