# Project Status

**Last updated:** 2026-12-16
**Current phase:** Phases 1–2 IN REVIEW (planning documents delivered)
**Current milestone:** none (implementation not started)
**Branch:** `docs/planning-phase-0-2`

Status values: NOT STARTED · IN PROGRESS · BLOCKED · IN REVIEW · COMPLETED

## Phases

| # | Phase | Status | Notes |
|---|---|---|---|
| 0 | Requirements analysis | COMPLETED | [REQUIREMENTS.md](docs/REQUIREMENTS.md). Approved 2026-12-16 |
| 1 | System architecture | IN REVIEW | Architecture approved in principle on 2026-12-16. Documents delivered for review: [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md), [DATABASE_SCHEMA](docs/DATABASE_SCHEMA.md), [HOSTING_EVALUATION](docs/HOSTING_EVALUATION.md), [ADRs](ARCHITECTURE_DECISIONS.md), PDFs in `docs/reports/` |
| 2 | Development roadmap | IN REVIEW | [ROADMAP.md](docs/ROADMAP.md) |
| 3 | Project foundation (+ Spike S1) | NOT STARTED | Starts after sign-off on Phases 1–2 |
| 4 | Authentication, workspaces, authorization, staging | NOT STARTED | M4.5 (staging) needs a hosting decision |
| 5 | Page management | NOT STARTED | |
| 6 | Editor, realtime documents, core files | NOT STARTED | |
| 7 | Databases | NOT STARTED | |
| 8 | Search and files completion | NOT STARTED | |
| 9 | Collaboration | NOT STARTED | |
| 10 | Export and import | NOT STARTED | |
| 11 | Performance and security | NOT STARTED | |
| 12 | Production deployment | NOT STARTED | |

## Features

- **Completed:** none (no application code yet).
- **In progress:** none.
- **Pending:** every feature in [REQUIREMENTS.md §3](docs/REQUIREMENTS.md#3-functional-requirements), scheduled in [ROADMAP.md](docs/ROADMAP.md).

## Test results

No code exists, so there are no tests yet. Test infrastructure arrives in Phase 3 (M3.2, M3.3, M3.5).

## Known bugs

None.

## Technical decisions

See [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md) (ADR-0001 to ADR-0018). Highlights:
- Yjs CRDT for documents (ADR-0004), with a Python realtime gateway that Spike S1 must validate (ADR-0005).
- `ltree` + fractional indexing for the page tree (ADR-0006). Typed value table for databases (ADR-0007).
- Opaque server-side sessions (ADR-0009). RBAC + inherited page ACL (ADR-0010).
- Valkey, SeaweedFS and pdfplumber instead of AGPL or archived alternatives (ADR-0014).

## Open decisions and blockers

| Item | Status | Blocks |
|---|---|---|
| Product name | Deferred by the owner. Research in [NAMING_RESEARCH.md](docs/NAMING_RESEARCH.md) | `BRAND_IDENTITY.md`, final branding. Development is **not** blocked (ADR-0016) |
| Hosting provider | Deferred by the owner. Options in [HOSTING_EVALUATION.md](docs/HOSTING_EVALUATION.md) | M4.5 staging deployment |
| Open-source license | Proposed (ADR-0018): Apache-2.0 recommended, or AGPL-3.0 | Making the repository public / accepting contributions |

## Next actions

1. Owner reviews the Phase 1–2 documents and PDFs.
2. On sign-off, merge `docs/planning-phase-0-2` and start **Phase 3, M3.1** (repository and tooling).
3. Owner picks a license (ADR-0018) whenever convenient.
