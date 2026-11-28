# 0003. Personal offline address cache

- Status: Accepted
- Date: 2026-11-28
- Decided by: project owner

## Context

The requirements call for a cached address database for offline lookup, and also prohibit public enumeration of P-numbers. A directory of all proprietary addresses on every phone could be searched offline with no rate limit.

## Decision

Each phone keeps a cache of only the proprietary addresses its user saved, received through a link, or resolved while online. Each record is signed by the server and carries a valid-until time. The complete residential address directory is never distributed.

## Conditions and consequences

- Accepted limitation: an unfamiliar proprietary address may need one online lookup before it is available offline.
- Saved and previously resolved addresses stay usable within their cache validity period.
- Offline maps, GPS positioning and navigation never depend on the cache or its expiry.
- The validity period is an administrator setting, per country.
