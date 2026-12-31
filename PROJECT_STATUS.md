# Project Status

**Last updated:** 2026-12-31
**Current phase:** Phase 6 IN PROGRESS
**Current milestone:** M6.5 to M6.7 written, waiting for the test runs on Docker. M4.5 waits for a host
**Branch:** `feat/phase-6-editor`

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
| 6 | Editor, realtime documents, core files | IN PROGRESS | Code complete. Integration and browser tests for M6.5–M6.7 not yet run |
| 7 | Databases | NOT STARTED | |
| 8 | Search and files completion | NOT STARTED | |
| 9 | Collaboration | NOT STARTED | |
| 10 | Export and import | NOT STARTED | |
| 11 | Performance and security | NOT STARTED | |
| 12 | Production deployment | NOT STARTED | |

## Phase 6 milestones

| Milestone | Status | Open point |
|---|---|---|
| M6.1 Collaborative document core | COMPLETED | `/ws/events` moves to Phase 9 |
| M6.2 Blocks and formatting | COMPLETED | |
| M6.3 Editor interaction | COMPLETED | Undo limit with very long histories, see the roadmap |
| M6.4 Autosave states, offline and recovery | COMPLETED | Reloading while offline needs the PWA (Phase 11) |
| M6.5 Core files | IN REVIEW | Integration tests and the browser tests not yet run |
| M6.6 Page history | IN REVIEW | Integration tests and the browser test not yet run |
| M6.7 Long-document performance | IN REVIEW | Measurements at 2k, 5k and 20k blocks not yet run |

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
| Hosting provider | Deferred by the owner. Options in [HOSTING_EVALUATION.md](docs/HOSTING_EVALUATION.md) | M4.5 staging deployment |
| Open-source license | Proposed (ADR-0018): Apache-2.0 recommended, or AGPL-3.0 | Making the repository public / accepting contributions |

## Next actions

1. Run the integration and browser tests of M6.5–M6.7 on the Compose stack, then the Phase 6 report, pull request and merge.
2. Owner chooses a host for M4.5.
