# Project Status

**Last updated:** 2027-01-02
**Current phase:** Phase 12 IN REVIEW
**Current milestone:** Phase 12 files in review; M4.5 and M12.1–M12.3 wait for a host
**Branch:** `feat/phase-12-production`

Status values: NOT STARTED · IN PROGRESS · BLOCKED · IN REVIEW · COMPLETED

## Phases

| # | Phase | Status | Notes |
|---|---|---|---|
| 0 | Requirements analysis | COMPLETED | [REQUIREMENTS.md](docs/REQUIREMENTS.md). Approved 2026-12-16 |
| 1 | System architecture | COMPLETED | Approved 2026-12-16, signed off by the start of Phase 3: [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md), [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md), [HOSTING_EVALUATION](docs/HOSTING_EVALUATION.md), [ADRs](ARCHITECTURE_DECISIONS.md), PDFs in `docs/reports/` |
| 2 | Development roadmap | COMPLETED | [ROADMAP.md](docs/ROADMAP.md) |
| 3 | Project foundation (+ Spike S1) | COMPLETED | Merged 2026-12-19. [Report](docs/reports/phase-3-report.pdf) |
| 4 | Authentication, workspaces, authorization, staging | IN PROGRESS | M4.5 (staging) needs a hosting decision |
| 5 | Page management | COMPLETED | [Report](docs/reports/phase-5-report.pdf) |
| 6 | Editor, realtime documents, core files | COMPLETED | Merged 2026-12-31. [Report](docs/reports/phase-6-report.pdf) |
| 7 | Databases | COMPLETED | Merged 2026-12-31. [Report](docs/reports/phase-7-report.pdf) |
| 8 | Search and files completion | COMPLETED | Merged 2026-12-31. [Report](docs/reports/phase-8-report.pdf) |
| 9 | Collaboration | COMPLETED | Merged 2027-01-01. [Report](docs/reports/phase-9-report.pdf) |
| 10 | Export and import | COMPLETED | Merged 2027-01-01. [Report](docs/reports/phase-10-report.pdf) |
| 11 | Performance and security | COMPLETED | Merged 2027-01-02. [Report](docs/reports/phase-11-report.pdf), [SECURITY_REVIEW](docs/SECURITY_REVIEW.md), [PERFORMANCE](docs/PERFORMANCE.md) |
| 12 | Production deployment | BLOCKED | Everything is in the repository ([DEPLOYMENT_GUIDE](docs/DEPLOYMENT_GUIDE.md)); the acceptance checks need a server. [Report](docs/reports/phase-12-report.pdf) |

## Phase 12 milestones

| Milestone | Status | Open point |
|---|---|---|
| M12.1 Production infrastructure and CD | BLOCKED | Compose, Caddy, host script, release and deploy with rollback are done and checked in CI. Deploying a release with a migration needs a server |
| M12.2 Backups and monitoring | BLOCKED | WAL-G, dumps and file copies at a second provider, restore drill, error reports and uptime check are done. A passing drill and a firing alert need a server |
| M12.3 Go-live verification | BLOCKED | DEPLOYMENT_GUIDE is done. Tests from outside, the screen-reader pass and the e2e suite against production need a server |

## Phase 11 milestones

| Milestone | Status | Open point |
|---|---|---|
| M11.1 Performance | COMPLETED | Measured on CI; load tests, Lighthouse and the WebSocket load test need staging (Phase 12) |
| M11.2 Security | COMPLETED | No high or critical findings. No two-factor authentication (a later feature); malware scanning moves to Phase 12 |
| M11.3 Accessibility and devices | COMPLETED | axe-core passes on every main screen. A screen-reader pass and real devices are part of the go-live checks (M12.3) |

## Phase 10 milestones

| Milestone | Status | Open point |
|---|---|---|
| M10.1 Markdown, HTML, JSON and PDF export | COMPLETED | See the Phase 10 changes in the roadmap |
| M10.2 DOCX export | COMPLETED | |
| M10.3 Imports | COMPLETED | PDFs come over as text only |

## Phase 9 milestones

| Milestone | Status | Open point |
|---|---|---|
| M9.1 Sharing and permissions | COMPLETED | Links are read-only and need no account. See the Phase 9 changes in the roadmap |
| M9.2 Comments, mentions, notifications | COMPLETED | Email notifications (CO-08) are not built yet |
| M9.3 Presence and live workspace updates | COMPLETED | |

## Phase 8 milestones

| Milestone | Status | Open point |
|---|---|---|
| M8.1 Search | COMPLETED | NFR-PERF-05 on a 1M-chunk seed is measured in Phase 11 |
| M8.2 Files completion | COMPLETED | Video poster frames need ffmpeg, which needs approval |

## Phase 7 milestones

| Milestone | Status | Open point |
|---|---|---|
| M7.1 Schema, properties, table view | COMPLETED | |
| M7.2 Query engine | COMPLETED | The 100k-row measurement (NFR-PERF-06) moves to Phase 11 |
| M7.3 Board, list, gallery, calendar views | COMPLETED | |
| M7.4 Relations, rollups, formulas | COMPLETED | |

## Phase 6 milestones

| Milestone | Status | Open point |
|---|---|---|
| M6.1 Collaborative document core | COMPLETED | `/ws/events` moves to Phase 9 |
| M6.2 Blocks and formatting | COMPLETED | |
| M6.3 Editor interaction | COMPLETED | Undo limit with very long histories, see the roadmap |
| M6.4 Autosave states, offline and recovery | COMPLETED | Reloading while offline needs the PWA offline shell, a later feature (REQUIREMENTS, scope) |
| M6.5 Core files | COMPLETED | Previews and the remaining file features come in Phase 8 |
| M6.6 Page history | COMPLETED | |
| M6.7 Long-document performance | COMPLETED | Measured in CI on the development build. A laptop measurement of the production build is still to be done |

## Phase 5 milestones

| Milestone | Status | Open point |
|---|---|---|
| M5.1 Page hierarchy core | COMPLETED | |
| M5.2 Sidebar tree | COMPLETED | Changes by other people appear after a refetch. Live updates come in Phase 9 |
| M5.3 Trash, archive, duplicate | COMPLETED | |
| M5.4 Favorites, recent pages, icons, breadcrumbs | COMPLETED | Image icons and covers added in M6.5 |

## Phase 4 milestones

| Milestone | Status | Open point |
|---|---|---|
| M4.1 Registration, verification, login | COMPLETED | |
| M4.2 Password reset, profile, account, devices | COMPLETED | Avatar upload added in M6.5 |
| M4.3 Workspaces and membership | COMPLETED | |
| M4.4 Authorization engine | COMPLETED | |
| M4.5 Staging deployment | BLOCKED | Hosting decision |

Known security gaps are listed in the [security guide](docs/SECURITY_GUIDE.md#known-gaps).

## Phase 3 milestones

| Milestone | Status | Open point |
|---|---|---|
| M3.1 Repository and tooling | COMPLETED | |
| M3.2 Backend foundation | COMPLETED | |
| M3.3 Frontend foundation | COMPLETED | |
| M3.4 Local environment | COMPLETED | |
| M3.5 CI pipeline | COMPLETED | Passes on GitHub. Not tried: that a broken pull request fails the right job |
| M3.6 Spike S1 | COMPLETED | Typing target relaxed by the owner ([report](docs/reports/spike-s1.md)) |

Differences from the plan are listed in the [roadmap](docs/ROADMAP.md#changes-made-during-phase-6).

## Features

- **Completed:** AUTH-01 to 08 (accounts, sessions, devices) except avatar upload, WS-01 to 06 (workspaces, members, invitations), and PG-01 to 10 (pages) except image icons and covers.
- **Pending:** every other feature in [REQUIREMENTS.md §3](docs/REQUIREMENTS.md#3-functional-requirements), scheduled in [ROADMAP.md](docs/ROADMAP.md).

## Test results

| Suite | Result |
|---|---|
| API (pytest, real PostgreSQL and Valkey) | 361 passed |
| Web (Vitest) | 71 passed |
| End to end (Playwright on the Compose stack) | 17 passed |
| Sidebar level with 20,000 pages (NFR-PERF-02, target 100 ms) | 4 to 12 ms median, 80 ms at most |
| Types, lint, import rules, licenses, vulnerabilities | Clean |
| Lighthouse (production image, Phase 3) | Performance 99–100, other categories 100 |

## Known bugs

None.

## Technical decisions

See [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (ADR-0001 to ADR-0018). Highlights:
- Yjs CRDT for documents (ADR-0004), with a Python realtime gateway, validated by Spike S1 (ADR-0005).
- Materialized paths (`uuid[]`) + fractional indexing for the page tree (ADR-0006). Typed value table for databases (ADR-0007).
- Opaque server-side sessions (ADR-0009). RBAC + inherited page ACL (ADR-0010).
- Valkey, SeaweedFS and pdfplumber instead of AGPL or archived alternatives (ADR-0014).

## Open decisions and blockers

| Item | Status | Blocks |
|---|---|---|
| Product name | Deferred by the owner. Research in [NAMING_RESEARCH.md](docs/NAMING_RESEARCH.md) | `BRAND_IDENTITY.md`, final branding. Development is **not** blocked (ADR-0016) |
| Hosting provider | Deferred by the owner. Options in [HOSTING_EVALUATION.md](docs/HOSTING_EVALUATION.md) | M4.5 staging, M12.1–M12.3 go-live |
| Open-source license | Proposed (ADR-0018): Apache-2.0 recommended, or AGPL-3.0 | Making the repository public / accepting contributions |

## Next actions

1. Owner chooses a server, domain, storage, second backup provider and SMTP service (DEPLOYMENT_GUIDE, "What you need").
2. Follow DEPLOYMENT_GUIDE's first deployment, then the checks in the Phase 12 report.
