# Architecture Decisions

This is the log of the project's significant architecture decisions. Each one is a full record in [`docs/adr/`](docs/adr/), following [ADR-0001](docs/adr/0001-record-architecture-decisions.md). Accepted ADRs are never edited. New ADRs supersede them.

**Statuses:** Proposed · Accepted · Superseded · Deprecated

| ADR | Decision | Status | Date |
|---|---|---|---|
| [0001](docs/adr/0001-record-architecture-decisions.md) | Record architecture decisions as ADRs | Accepted | 2026-12-16 |
| [0002](docs/adr/0002-modular-monolith.md) | Modular monolith with separate process types (api, realtime, worker, beat) | Accepted | 2026-12-16 |
| [0003](docs/adr/0003-monorepo-feature-based-structure.md) | Monorepo (`apps/web`, `apps/api`), organized by feature and domain | Accepted | 2026-12-16 |
| [0004](docs/adr/0004-yjs-crdt-document-model.md) | Yjs CRDT is the source of truth for document content | Accepted | 2026-12-16 |
| [0005](docs/adr/0005-python-realtime-gateway.md) | Python realtime gateway (pycrdt-websocket); Hocuspocus as fallback | Accepted, subject to Spike S1 | 2026-12-16 |
| [0006](docs/adr/0006-page-hierarchy-ltree-fractional-index.md) | Page tree: `parent_id` + materialized path (`uuid[]`) + fractional index | Accepted, amended | 2026-12-16 |
| [0007](docs/adr/0007-database-typed-value-table.md) | Database properties in a typed value table; formulas evaluated on the server only | Accepted | 2026-12-16 |
| [0008](docs/adr/0008-postgres-full-text-search.md) | PostgreSQL full-text search with chunking and trigrams; `SearchPort` for later | Accepted | 2026-12-16 |
| [0009](docs/adr/0009-opaque-server-side-sessions.md) | Opaque server-side sessions in httpOnly cookies (not JWT) | Accepted | 2026-12-16 |
| [0010](docs/adr/0010-authorization-rbac-inherited-acl.md) | Workspace RBAC + inherited page ACL, one policy engine | Accepted | 2026-12-16 |
| [0011](docs/adr/0011-direct-to-storage-uploads.md) | Direct-to-storage uploads with presigned URLs | Accepted | 2026-12-16 |
| [0012](docs/adr/0012-export-import-pipelines.md) | Export and import pipelines (WeasyPrint, python-docx, mammoth, pdfplumber) | Accepted | 2026-12-16 |
| [0013](docs/adr/0013-celery-valkey-background-jobs.md) | Celery with a Valkey broker; async bridge | Accepted | 2026-12-16 |
| [0014](docs/adr/0014-license-driven-dependency-choices.md) | Valkey, SeaweedFS, pdfplumber instead of AGPL or archived alternatives | Accepted | 2026-12-16 |
| [0015](docs/adr/0015-rest-api-conventions-generated-client.md) | REST `/api/v1`, RFC 9457 errors, generated TypeScript client | Accepted | 2026-12-16 |
| [0016](docs/adr/0016-brand-neutral-identifiers.md) | Brand-neutral identifiers until a name is approved | Accepted | 2026-12-16 |
| [0017](docs/adr/0017-hosting-deferred-portability.md) | Hosting deferred; portability constraints | Accepted (provider deferred) | 2026-12-16 |
| [0018](docs/adr/0018-project-license.md) | Project license | **Proposed** | 2026-12-16 |
