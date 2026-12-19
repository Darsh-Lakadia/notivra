# Project Status

**Last updated:** 2026-12-19
**Current phase:** Phase 3 IN REVIEW
**Current milestone:** none. Phase 4 starts after approval
**Branch:** `feat/phase-3-foundation` (local, not pushed)

Status values: NOT STARTED · IN PROGRESS · BLOCKED · IN REVIEW · COMPLETED

## Phases

| # | Phase | Status | Notes |
|---|---|---|---|
| 0 | Requirements analysis | COMPLETED | [REQUIREMENTS.md](docs/REQUIREMENTS.md). Approved 2026-12-16 |
| 1 | System architecture | COMPLETED | Approved 2026-12-16, signed off by the start of Phase 3: [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md), [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md), [HOSTING_EVALUATION](docs/HOSTING_EVALUATION.md), [ADRs](ARCHITECTURE_DECISIONS.md), PDFs in `docs/reports/` |
| 2 | Development roadmap | COMPLETED | [ROADMAP.md](docs/ROADMAP.md) |
| 3 | Project foundation (+ Spike S1) | IN REVIEW | See the milestones below. [Report](docs/reports/phase-3-report.pdf) |
| 4 | Authentication, workspaces, authorization, staging | NOT STARTED | M4.5 (staging) needs a hosting decision |
| 5 | Page management | NOT STARTED | |
| 6 | Editor, realtime documents, core files | NOT STARTED | |
| 7 | Databases | NOT STARTED | |
| 8 | Search and files completion | NOT STARTED | |
| 9 | Collaboration | NOT STARTED | |
| 10 | Export and import | NOT STARTED | |
| 11 | Performance and security | NOT STARTED | |
| 12 | Production deployment | NOT STARTED | |

## Phase 3 milestones

| Milestone | Status | Open point |
|---|---|---|
| M3.1 Repository and tooling | COMPLETED | |
| M3.2 Backend foundation | COMPLETED | |
| M3.3 Frontend foundation | COMPLETED | |
| M3.4 Local environment | COMPLETED | |
| M3.5 CI pipeline | IN REVIEW | Has never run on GitHub, because nothing is pushed |
| M3.6 Spike S1 | IN REVIEW | The typing target needs a decision ([report](docs/reports/spike-s1.md)) |

Differences from the plan are listed in the [roadmap](docs/ROADMAP.md#changes-made-during-phase-3).

## Features

- **Completed:** no product features yet. The foundation is in place.
- **Pending:** every feature in [REQUIREMENTS.md §3](docs/REQUIREMENTS.md#3-functional-requirements), scheduled in [ROADMAP.md](docs/ROADMAP.md).

## Test results

| Suite | Result |
|---|---|
| API (pytest, real PostgreSQL and Valkey) | 53 passed, 95% coverage |
| Web (Vitest) | 8 passed |
| End to end (Playwright on the Compose stack) | 4 passed |
| Types, lint, import rules, licenses, vulnerabilities | Clean |
| Lighthouse (production image) | Performance 99–100, other categories 100 |

## Known bugs

None.

## Technical decisions

See [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (ADR-0001 to ADR-0018). Highlights:
- Yjs CRDT for documents (ADR-0004), with a Python realtime gateway, validated by Spike S1 (ADR-0005).
- `ltree` + fractional indexing for the page tree (ADR-0006). Typed value table for databases (ADR-0007).
- Opaque server-side sessions (ADR-0009). RBAC + inherited page ACL (ADR-0010).
- Valkey, SeaweedFS and pdfplumber instead of AGPL or archived alternatives (ADR-0014).

## Open decisions and blockers

| Item | Status | Blocks |
|---|---|---|
| Typing speed in long documents | Waiting for the owner: relax the target (recommended) or render only part of the document ([options](docs/reports/spike-s1.md#options-for-the-typing-target-owner-decision)) | M6.7 only |
| Product name | Deferred by the owner. Research in [NAMING_RESEARCH.md](docs/NAMING_RESEARCH.md) | `BRAND_IDENTITY.md`, final branding. Development is **not** blocked (ADR-0016) |
| Hosting provider | Deferred by the owner. Options in [HOSTING_EVALUATION.md](docs/HOSTING_EVALUATION.md) | M4.5 staging deployment |
| Open-source license | Proposed (ADR-0018): Apache-2.0 recommended, or AGPL-3.0 | Making the repository public / accepting contributions |

## Next actions

1. Owner reviews Phase 3 and decides on the typing target.
2. Owner approves pushing the branch, so that CI can be checked on GitHub.
3. On approval, start **Phase 4, M4.1** (registration, verification, login).
