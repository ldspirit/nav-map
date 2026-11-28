# 0009. Engineering toolchain

- Status: Accepted on paper; replaced through a new record if the build shows a selection does not fit
- Date: 2026-11-28
- Decided by: engineering, requested by project owner

## Context

The project owner asked for the remaining framework and engineering selections to be finalized or their selection process documented, avoiding unnecessary complexity, commercial dependencies and premature microservices.

## Decision

| Area | Selection | Reserve |
| --- | --- | --- |
| Web application | React with TypeScript, built with Vite as a static site | A server-rendered framework if public pages need it |
| Backend framework | Fastify with TypeScript, each module a plugin, one service | NestJS |
| Database access | Kysely for typed queries, hand-written SQL for PostGIS | Plain SQL throughout |
| Authentication | Passwordless: one-time code by SMS in the apps and by email on the web; administrators use a password plus a time-based second factor | Passkeys later |
| Sessions | Opaque tokens held server-side in Redis; secure cookies on the web, platform keystore on Android | None |
| Secrets | SOPS with age keys, one key per environment; GitHub Actions secrets for CI | HashiCorp Vault if the team grows |
| Object storage | Any S3-compatible store, starting with the hosting provider's | A self-hosted S3-compatible server |
| CI/CD | GitHub Actions; deployment with Docker Compose over SSH | A deployment tool such as Kamal |
| Unit and integration tests | Vitest against a real PostGIS container; pytest for the pipeline; JUnit for Android | None |
| End-to-end tests | Playwright for the web app; Compose UI tests for Android | Maestro |
| Dependency and vulnerability scanning | Dependabot, OSV-Scanner, gitleaks, Trivy | None |
| Monitoring | Prometheus and Grafana with host and PostgreSQL exporters; Uptime Kuma | Loki for logs |
| Database migrations | dbmate with plain SQL files, one set per database | None |
| Backup and recovery | pgBackRest: daily full backups, continuous log archiving to object storage in another location, scheduled restore drills | WAL-G |
| Decision records | Numbered Markdown files in `docs/adr/` | None |

## Conditions and consequences

- Restore drills run inside the production account in a temporary isolated instance that is destroyed afterwards, so production data never enters testing.
- Recovery targets are set after the infrastructure benchmark.
- Commercial services are limited to GitHub, an SMS provider, payment providers and the app stores.
