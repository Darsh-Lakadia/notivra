# Phase 0–2 Planning Report

| | |
|---|---|
| Report date | 2026-12-16 |
| Phases covered | 0 (Requirements), 1 (System architecture), 2 (Development roadmap) |
| Product name | Deferred. "Notivra" is a working name only |
| Status | Phase 0 COMPLETED · Phases 1–2 IN REVIEW |

## 1. Work completed

- Inspected the repository. It contained only a README and `.gitignore`. Checked the development environment: Node 22, pnpm 11, Python 3.13, uv, Docker.
- Checked the current stable version of every planned library against the npm and PyPI registries.
- Researched hosting providers on official pricing and documentation pages: PostgreSQL, Redis-protocol, object storage, compute and email.
- Researched product names: web, app stores, registry RDAP for domains, GitHub, and trademark aggregators.
- Wrote the requirements specification, system architecture, database schema, hosting evaluation, development roadmap, naming research, and ADR-0001 to ADR-0018.

## 2. Key architecture decisions

| Area | Decision |
|---|---|
| Overall | Modular monolith; processes `web`, `api`, `realtime`, `worker`, `beat`; same-origin behind Caddy |
| Documents | Yjs CRDT as the source of truth; local-first (IndexedDB); data for search, export and server rendering derived on the server |
| Realtime | Python gateway (pycrdt-websocket), to be validated by Spike S1; Hocuspocus is the fallback (needs approval) |
| Page tree | `parent_id` + `ltree` path + fractional index; no recursive queries on hot paths |
| Databases | Typed value table with partial indexes per type; formulas and rollups evaluated on the server and stored |
| Search | PostgreSQL full-text search with chunking (avoids the 1 MB `tsvector` limit) + trigram suggestions |
| Auth | Opaque server-side sessions in httpOnly cookies; Argon2id; CSRF double-submit |
| Authorization | Workspace RBAC + inherited page ACL; one policy engine; epoch-based cache |
| Files | Presigned direct-to-storage uploads; magic-byte validation; reference-based GC |
| Licenses | Valkey (not Redis 8), SeaweedFS (not the archived MinIO), pdfplumber (not AGPL PyMuPDF) |

## 3. Features implemented

None. These are planning phases, and no application code was written, as the project brief requires.

## 4. Database changes

None applied. The proposed schema is in DATABASE_SCHEMA.md and will be implemented module by module through Alembic migrations, starting in Phase 3 (baseline extensions) and Phase 4 (identity and workspaces).

## 5. API changes

None. API conventions are defined (REST `/api/v1`, RFC 9457 errors, cursor pagination, ETag/If-Match, generated TypeScript client). Endpoints per milestone are listed in ROADMAP.md.

## 6. Test results

There is no code to test yet. The test strategy for every milestone is in ROADMAP.md. Test infrastructure is built in Phase 3.

## 7. Known issues and open decisions

| Item | Status |
|---|---|
| Product name | Deferred by the owner. Notivra conflicts with an existing notes app; Orvanote and Noteweft are the lowest-risk candidates. Trademark search is not completed |
| Hosting provider | Deferred by the owner. All options are in HOSTING_EVALUATION.md. The decision is needed before M4.5 (staging) |
| Open-source license | Proposed (ADR-0018): Apache-2.0 recommended, or AGPL-3.0 |
| Technical risk R1/R2 | Python Yjs server maturity and long-document performance, both checked by Spike S1 (M3.6) |

## 8. Next phase

**Phase 3, Project foundation:** monorepo and tooling, backend and frontend skeletons, Docker Compose environment, CI pipeline, then Spike S1. It starts after the owner signs off on the Phase 1–2 documents.

The rest of this report contains the full planning documents.
