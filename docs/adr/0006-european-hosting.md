# 0006. European hosting at launch

- Status: Conditionally accepted
- Date: 2026-11-28
- Decided by: project owner

## Context

Navigation runs on the phone, so server distance matters little, and European virtual servers are inexpensive. Burkina Faso's Law No. 001-2021/AN on personal data protection is enforced by the Commission de l'Informatique et des Libertés (CIL).

## Decision

Host the servers with a European provider at launch.

## Conditions and consequences

- Conditional on legal compliance, latency, security, infrastructure cost and the necessary regulatory authorizations.
- Reading of the law (not legal advice; to be confirmed by a lawyer or the CIL): processing is subject by default to a declaration to the CIL (Articles 26 and 27); transferring personal data to another country requires CIL authorization and safeguards including encryption (Articles 31 and 42); only identifiable health data must be hosted in Burkina Faso (Article 37).
- The CIL declaration and the transfer authorization are on the launch checklist.
- Infrastructure stays economical: one small testing server and one pilot production server, split only when measurements justify it, with strict isolation between environments.
