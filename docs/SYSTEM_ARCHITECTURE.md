# System Architecture

| | |
|---|---|
| Phase | 1: System architecture |
| Status | Architecture approved 2026-12-16. This document is in review |
| Related | [REQUIREMENTS](REQUIREMENTS.md) · [DATABASE_SCHEMA](DATABASE_SCHEMA.md) · [HOSTING_EVALUATION](HOSTING_EVALUATION.md) · [ROADMAP](ROADMAP.md) · [ADRs](../ARCHITECTURE_DECISIONS.md) |

The product name isn't decided yet, so this document says "the app". Code identifiers are brand-neutral ([ADR-0016](adr/0016-brand-neutral-identifiers.md)).

---

## Contents

1. [Principles](#1-principles)
2. [High-level architecture](#2-high-level-architecture)
3. [Runtime processes](#3-runtime-processes)
4. [Repository structure](#4-repository-structure)
5. [Frontend architecture](#5-frontend-architecture)
6. [Backend architecture](#6-backend-architecture)
7. [API design and communication flow](#7-api-design-and-communication-flow)
8. [Authentication](#8-authentication)
9. [Authorization model](#9-authorization-model)
10. [Document model, autosave and real-time collaboration](#10-document-model-autosave-and-real-time-collaboration)
11. [Page hierarchy](#11-page-hierarchy)
12. [Database (Notion-style) module](#12-database-notion-style-module)
13. [Search](#13-search)
14. [File storage](#14-file-storage)
15. [Background jobs](#15-background-jobs)
16. [Export and import](#16-export-and-import)
17. [Caching](#17-caching)
18. [Security architecture](#18-security-architecture)
19. [Observability](#19-observability)
20. [Deployment architecture](#20-deployment-architecture)
21. [Backup and recovery](#21-backup-and-recovery)
22. [Risks and mitigations](#22-risks-and-mitigations)
23. [Scaling path](#23-scaling-path)
24. [Technology versions and licenses](#24-technology-versions-and-licenses)

---

## 1. Principles

1. **Modular monolith.** One backend codebase and one container image, with domain modules that have enforced boundaries. It runs as several process types. Microservices only if measurements justify them ([ADR-0002](adr/0002-modular-monolith.md)).
2. **Data integrity first.** The document is a CRDT. Local persistence comes before network persistence. Nothing is silently overwritten.
3. **The server is the authority.** All authorization and validation happen on the backend. The frontend only validates for user experience.
4. **One source of truth per concern.** API types are generated from OpenAPI. Formula logic exists only in Python. The editor schema lives in TipTap, and Python handles documents generically, without its own copy of the schema.
5. **Portable infrastructure.** Plain PostgreSQL, the S3 API, the Redis protocol, SMTP or HTTP email, and OCI images. No proprietary platform APIs.
6. **Measure before optimizing.** Performance budgets are defined, benchmarked in CI where practical, and profiled before any change.

## 2. High-level architecture

```mermaid
flowchart LR
  subgraph Client["Browser - any device"]
    UI["Next.js app<br/>Server Components + client islands"]
    ED["TipTap editor<br/>bound to Y.Doc"]
    IDB[("IndexedDB<br/>y-indexeddb")]
    ED <--> IDB
  end

  subgraph Host["Application host"]
    CADDY["Caddy<br/>TLS, HTTP/2, reverse proxy"]
    WEB["web: Next.js server<br/>standalone output"]
    API["api: FastAPI<br/>REST /api/v1"]
    RT["realtime: FastAPI<br/>/ws/doc and /ws/events"]
    WRK["worker: Celery"]
    BEAT["beat: Celery scheduler"]
    VK[("Valkey<br/>cache, broker,<br/>pub/sub, rate limits")]
  end

  PG[("PostgreSQL 18<br/>pg_trgm, FTS")]
  S3[("S3-compatible<br/>object storage")]
  MAIL["Email provider<br/>SMTP or HTTP API"]

  UI -- HTTPS --> CADDY
  ED <-- WSS --> CADDY
  CADDY -- "/" --> WEB
  CADDY -- "/api" --> API
  CADDY -- "/ws" --> RT
  WEB -- "server-side fetch" --> API
  API --> PG
  API --> VK
  RT --> PG
  RT <--> VK
  BEAT --> VK
  VK --> WRK
  WRK --> PG
  WRK --> S3
  WRK --> MAIL
  UI -- "presigned PUT / GET" --> S3
```

**Same-origin routing.** Caddy serves the web app, the API and the WebSockets from one origin (`/`, `/api`, `/ws`). Session cookies are first-party, CORS is not needed for the app itself, and CSRF protection stays simple.

## 3. Runtime processes

All backend processes run from the **same image** with different commands.

| Process | Command (indicative) | Responsibility | Scaling |
|---|---|---|---|
| `web` | `node server.js` | Server rendering, Server Components, static assets | Stateless, horizontal |
| `api` | `uvicorn app.main:app` | REST API | Stateless, horizontal |
| `realtime` | `uvicorn app.realtime.main:app` | Yjs rooms, events channel, presence | Horizontal with Valkey fan-out |
| `worker` | `celery -A app.workers worker` | Exports, imports, document data derivation, thumbnails, email, GC | Horizontal, with separate queues per workload |
| `beat` | `celery -A app.workers beat` | Scheduled jobs (compaction sweeps, GC, backups check) | **Exactly one** |
| `valkey` | — | Cache, broker, pub/sub, rate limiting | Single, then replica or Sentinel |
| `postgres` | — | System of record | Vertical, then read replicas |
| `caddy` | — | TLS (automatic ACME), routing, compression | Single, then load balancer |

The realtime process is separate from `api` so that long-lived WebSocket connections don't compete with request/response workers and can be scaled or restarted on their own.

## 4. Repository structure

The repository is organized **by feature and domain module**, not by technical type ([ADR-0003](adr/0003-monorepo-feature-based-structure.md)).

```text
/
├── apps/
│   ├── web/                      # Next.js (pnpm)
│   └── api/                      # FastAPI (uv)
├── infra/
│   ├── compose/                  # compose.dev.yaml, compose.prod.yaml
│   ├── caddy/                    # Caddyfile
│   └── scripts/                  # backup, restore, restore drill
├── docs/                         # this documentation, adr/, reports/
├── .github/workflows/            # ci.yml, deploy.yml
├── README.md · CHANGELOG.md · PROJECT_STATUS.md · ARCHITECTURE_DECISIONS.md
└── .editorconfig · .gitignore · lefthook.yml
```

### 4.1 Frontend: `apps/web`

```text
src/
├── app/                          # ROUTING ONLY. Thin route files that compose features
│   ├── (marketing)/              # landing pages (static Server Components)
│   ├── (auth)/                   # login, register, verify-email, forgot/reset-password
│   ├── (app)/[workspaceId]/      # authenticated shell (sidebar layout)
│   │   └── [pageId]/             # page route
│   ├── share/[token]/            # public read-only pages (server-rendered)
│   ├── layout.tsx · providers.tsx · error.tsx · not-found.tsx · global-error.tsx
├── features/                     # one folder per domain, public API via index.ts
│   ├── auth/ · workspaces/ · page-tree/ · editor/ · databases/
│   ├── search/ · files/ · comments/ · sharing/ · realtime/ · export-import/
│   │   └── <feature>/
│   │       ├── components/       # feature UI
│   │       ├── hooks/            # feature hooks
│   │       ├── api/              # query/mutation hooks over the generated client
│   │       ├── schemas/          # Zod form schemas (or re-exports of generated ones)
│   │       ├── stores/           # Zustand slices, only when needed
│   │       ├── utils/
│   │       ├── types.ts
│   │       └── index.ts          # the only import surface for other code
├── components/
│   ├── ui/                       # shadcn/ui primitives (owned source)
│   └── shared/                   # cross-feature composites
├── lib/
│   ├── api/                      # generated OpenAPI client, types, Zod, query options
│   ├── query-client.ts · env.ts (Zod-validated) · utils.ts
├── hooks/                        # generic hooks only (useMediaQuery, useDebounce, ...)
├── styles/
└── proxy.ts                      # Next.js 16 "proxy" (formerly middleware): auth redirects
tests/e2e/                        # Playwright. Unit tests sit next to the code as *.test.ts(x)
```

**Enforced rules** (ESLint `import/no-restricted-paths` plus `no-cycle`):
- `app/` → `features/`, `components/`, `lib/`
- `features/x` → another feature only through `features/y/index.ts`
- `components/ui` → nothing in `features/`
- `lib/` → nothing in `features/` or `app/`

**How this differs from the brief's suggestion, and why:**
- The brief's top-level `services/`, `schemas/` and `stores/` folders scatter one feature across the tree. Here they live inside each feature.
- `providers/` becomes one `app/providers.tsx`.
- `types/` is mostly replaced by generated API types in `lib/api`.

### 4.2 Backend: `apps/api`

```text
app/
├── main.py                       # app factory: middleware, routers, lifespan
├── core/
│   ├── config.py                 # pydantic-settings, environment-based
│   ├── db.py                     # async engine, session factory, unit of work
│   ├── valkey.py                 # client, pub/sub helpers
│   ├── logging.py                # structlog JSON, request/trace IDs
│   ├── errors.py                 # domain exceptions → RFC 9457 problem+json
│   ├── security.py               # hashing, tokens, CSRF
│   ├── authz/                    # policy engine (actions, resources, evaluation)
│   ├── pagination.py · ids.py (uuid7) · clock.py
├── modules/
│   ├── auth/ · users/ · workspaces/ · pages/ · documents/ · databases/
│   ├── search/ · files/ · comments/ · sharing/ · notifications/
│   ├── exports/ · imports/ · audit/
│   │   └── <module>/
│   │       ├── router.py         # HTTP only: parse, call service, serialize
│   │       ├── schemas.py        # Pydantic request/response models
│   │       ├── models.py         # SQLAlchemy ORM models
│   │       ├── repository.py     # queries; no business rules
│   │       ├── service.py        # business logic + authorization calls
│   │       ├── dependencies.py   # FastAPI Depends providers
│   │       ├── exceptions.py
│   │       └── tasks.py          # Celery tasks for this module
├── realtime/                     # WS gateway: Yjs rooms, events, presence, fan-out
├── workers/                      # Celery app, queues, beat schedule, async bridge
└── integrations/                 # storage (S3), email, future search engine
migrations/                       # Alembic (versions/)
tests/{unit,integration,contract,load}/
```

The dependency direction is `router → service → repository → models`. A service may call another module's **service**, but never its repository. **import-linter** contracts in CI enforce this and forbid import cycles.

## 5. Frontend architecture

### 5.1 Rendering strategy

| Surface | Rendering | Reason |
|---|---|---|
| Marketing and auth pages | Server Components, static where possible | Fast first paint, little JavaScript |
| App shell (layout, sidebar skeleton, breadcrumbs, page header) | Server Components fetch data on the server with the user's cookie forwarded. TanStack Query is then **hydrated** for client interactivity | No loading waterfall on first load |
| Editor, database views, command palette, tree drag and drop, comments | Client components loaded with `next/dynamic` | Heavy and interactive. Keeps them out of the shared bundle |
| Public share pages | Server Components render the JSON snapshot with `@tiptap/static-renderer` | Indexable and fast, with no editor bundle |

### 5.2 State ownership

| State | Owner |
|---|---|
| Server data (pages, members, rows) | TanStack Query, with keys from the generated query options |
| Document content | Yjs `Y.Doc`, persisted in IndexedDB |
| Shell UI (sidebar width or collapsed, open dialogs, save status) | Zustand slices inside the feature that owns them |
| View state (filters, sorts, search query) | The URL search parameters |
| Forms | React Hook Form + Zod |

### 5.3 Data access

- `@hey-api/openapi-ts` generates the typed client, Zod schemas and TanStack Query options from the API's OpenAPI document into `lib/api`.
- CI fails if the generated client is out of date with the backend.
- Mutations update the UI before the server confirms, roll back on error, and invalidate the affected keys.
- Real-time events (`/ws/events`) update or invalidate query caches, so lists like the sidebar and comments stay live without polling.

### 5.4 Editor performance on long documents

ProseMirror renders the whole document to the DOM and cannot virtualize it the way a list can. Our approach, measured in **Spike S1** against NFR-PERF-03:

1. `content-visibility: auto` with `contain-intrinsic-size` on top-level block wrappers, so the browser skips layout and paint off-screen.
2. Plain DOM node views by default. React node views only where interaction requires it (database embeds, file blocks).
3. Lazy enhancement: code highlighting (lowlight), images, video and embeds start when an IntersectionObserver sees them.
4. Debounced derived work: table of contents, word count and the outline update at most every 300 ms, off the input path.
5. Yjs batching: updates are merged for about 50 ms before sending. Undo uses the Y.UndoManager tracked origin.
6. The editor bundle is loaded with `next/dynamic` and preloaded on sidebar hover.

**Measured in [Spike S1](reports/spike-s1.md):** the original target was missed at 5k and 20k blocks, so NFR-PERF-03 was relaxed. Most of the delay is in the TipTap–Yjs binding and can be patched. Technique 1 helps, but has a cost per block of its own.

### 5.5 Offline and reconnection

- `y-indexeddb` persists every document the user opens. Edits are written locally first.
- The WebSocket provider reconnects with exponential backoff and jitter, capped at 30 s, plus an immediate retry on the browser's `online` event.
- Non-document mutations made offline (rename, move, cell edits) sit in a small persisted outbox. They replay in order with idempotency keys (client-generated UUIDv7 IDs, and `If-Match` for updates).
- A full PWA offline shell is future scope (RA-05).

## 6. Backend architecture

- **Async I/O** throughout the request path: SQLAlchemy 2 async with asyncpg, and the async Valkey client. CPU-heavy work (PDF rendering, parsing, image processing) **never** runs in a request. It goes to Celery.
- **Dependency injection** through FastAPI `Depends` for request-scoped resources (database session, current actor). Services take their collaborators in their constructors and can be tested without HTTP.
- **Unit of work:** one transaction per request, committed by a dependency. Services never commit.
- **Errors:** services raise typed domain exceptions such as `NotFound`, `PermissionDenied`, `Conflict` and `ValidationFailed`. One exception handler maps them to RFC 9457 responses. Unexpected exceptions are logged with a trace ID and return a generic 500. Broad `except` blocks that swallow errors are not allowed.
- **Logging:** structlog JSON with `request_id`, `user_id`, `workspace_id`, route and latency. Secrets and tokens are scrubbed.
- **Configuration:** `pydantic-settings` reads from environment variables, and the process refuses to start when a required value is missing or invalid.

```mermaid
flowchart TB
  R["router.py<br/>HTTP + schemas"] --> S["service.py<br/>rules + authorize()"]
  S --> RP["repository.py<br/>SQLAlchemy queries"]
  RP --> M["models.py"]
  S --> AZ["core/authz<br/>policy engine"]
  S --> OS["other module's service"]
  S --> T["tasks.py<br/>enqueue jobs"]
  S --> INT["integrations/<br/>storage, email"]
```

## 7. API design and communication flow

| Concern | Convention |
|---|---|
| Style | REST, resource-oriented, JSON |
| Versioning | URL prefix `/api/v1`. Additive changes stay in v1. Breaking changes go to v2, alongside v1 for a deprecation period |
| Success responses | A single resource is returned as an object. Collections are `{ "data": [...], "next_cursor": "..." }` |
| Errors | RFC 9457 `application/problem+json`: `type`, `title`, `status`, `detail`, `instance`, plus `code` and `errors[]` for field validation |
| Pagination | Cursor-based (keyset) everywhere. No `OFFSET` on large tables |
| Concurrency | `ETag` and `If-Match` on mutable non-CRDT resources. A mismatch returns `412` |
| Idempotency | Creates accept client-generated UUIDv7 IDs, so a retry returns the existing resource. Other unsafe operations take an `Idempotency-Key` header |
| Rate limits | Answers include `RateLimit` and `RateLimit-Policy` headers, and a `429` with `Retry-After` when a limit is hit |
| Documentation | OpenAPI 3.1 from FastAPI, published as `API_DOCUMENTATION.md` plus the interactive docs |

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant W as Next.js server
  participant A as FastAPI
  participant D as PostgreSQL
  B->>W: GET /w/123/p/456 (session cookie)
  W->>A: GET /api/v1/pages/456 (cookie forwarded, internal URL)
  A->>A: resolve session → actor
  A->>A: authorize(actor, page.read, 456)
  A->>D: SELECT page and breadcrumbs (single query via the path)
  A-->>W: 200 page JSON
  W-->>B: streamed HTML + dehydrated query cache
  B->>B: hydrate, then dynamic import of the editor
  B->>A: PATCH /api/v1/pages/456 (If-Match, X-CSRF-Token)
  A-->>B: 200 or 412 on version conflict
```

## 8. Authentication

**Model:** opaque server-side sessions ([ADR-0009](adr/0009-opaque-server-side-sessions.md)).

- **Cookie:** `sid` holds 256 bits from a CSPRNG, with `HttpOnly; Secure; SameSite=Lax; Path=/`. Its SHA-256 hash is stored in `user_sessions`.
- **Lifetime:** 30-day sliding expiry with a 90-day absolute cap. The `last_seen_at` timestamp updates at most every 5 minutes, to avoid a database write on every request.
- **Lookup:** `session_hash → {user_id, session_id, expires_at}` is cached in Valkey for 60 s. Revoking a session deletes the cache key.
- **Passwords:** Argon2id (argon2-cffi), rehashed automatically when the parameters change. Breached-password check is optional (k-anonymity range API, off by default).
- **CSRF:** SameSite=Lax, plus a strict `Origin`/`Referer` check, plus a double-submit `X-CSRF-Token` header (a readable `csrf` cookie) on every unsafe method.
- **Rate limits:** login and reset requests are limited per IP and per account (sliding window in Valkey), with growing delays after repeated failures. No information leaks about whether an account exists.
- **Email tokens** (verification, reset, email change) are random and single-use. Only their hashes are stored, with short lifetimes: 24 h for verification, 1 h for reset.

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant A as API
  participant D as PostgreSQL
  participant V as Valkey
  participant M as Email worker
  U->>A: POST /auth/register {email, password}
  A->>D: insert user (unverified), auth_token(verify, hash)
  A->>M: enqueue verification email
  A-->>U: 202 "check your inbox"
  U->>A: POST /auth/verify {token}
  A->>D: consume token, set email_verified_at
  U->>A: POST /auth/login {email, password}
  A->>V: rate-limit check
  A->>D: load user, verify Argon2id
  A->>D: insert user_session (token hash, UA, IP)
  A-->>U: Set-Cookie sid, csrf
  U->>A: any request (cookie)
  A->>V: GET session cache (miss → DB)
  A-->>U: response
```

A password reset revokes every session, and a password change every session except the current one. The device page lists sessions with a readable device name, the IP address and the last-seen time.

**WebSockets:** the upgrade request carries the same cookie. The gateway checks `Origin`, resolves the session, and authorizes per room. Sessions are re-checked every 5 minutes on long-lived connections, so a revoked session is disconnected.

## 9. Authorization model

The model is two layers: **workspace roles** plus a **page access list (ACL)** inherited down the tree ([ADR-0010](adr/0010-authorization-rbac-inherited-acl.md)).

### 9.1 Workspace roles

| Capability | Owner | Admin | Member | Guest |
|---|:-:|:-:|:-:|:-:|
| Delete workspace, transfer ownership | ✓ | | | |
| Manage members and roles, workspace settings | ✓ | ✓ | | |
| Invite members | ✓ | ✓ | configurable | |
| Create top-level pages | ✓ | ✓ | ✓ | |
| Default access to workspace pages | full | full | workspace default (edit) | none |
| Access to explicitly shared pages | ✓ | ✓ | ✓ | ✓ |

### 9.2 Page access levels

`full_access` > `can_edit` > `can_comment` > `can_view` > `none`. Each action needs a minimum level:

| Action | Minimum level |
|---|---|
| read, export | can_view |
| comment | can_comment |
| edit content, create subpage, upload | can_edit |
| share, change permissions, delete, move out of the subtree | full_access |

### 9.3 Effective access resolution

```text
effective(user, page):
  if user is workspace owner/admin: return full_access
  boundary := nearest ancestor-or-self of page with inherit_permissions = false,
              or the workspace root if there is none
  base := (boundary is root) ? workspace_default(role) : none
  grants := all page_permissions for (user OR workspace-wide principal)
            on pages from boundary down to page (inclusive), using the path
  return max(base, max(grants))
```

- **One query:** all grants on the ancestor chain are fetched together (`id = ANY(path)`) and evaluated in memory.
- **Caching:** none. With 20,000 pages, loading a level of the sidebar with its access rules takes 4 to 12 ms (median). If that changes, results can go into Valkey with a **workspace permission epoch** in the key, which invalidates everything at once in O(1).
- **Lists and search** apply the same rule as an SQL condition, so we never filter after pagination. A test compares both versions of the rule on random trees.
- **Share links** (`share_links`) give `can_view`, `can_comment` or `can_edit` to anyone holding the token. Public links are view-only unless `requires_login` is set. Edit links always require login.
- **Enforcement points:** every service method calls `authorize(actor, action, resource)`, and every WebSocket room join and message type is checked. Postgres row-level security is kept as possible future defense in depth.

## 10. Document model, autosave and real-time collaboration

### 10.1 Source of truth: a Yjs CRDT

([ADR-0004](adr/0004-yjs-crdt-document-model.md))

Each page's content is a `Y.Doc` with one `Y.XmlFragment` named `default`, bound to TipTap through the Collaboration extension.

| Storage | Content | Written by |
|---|---|---|
| `document_updates` | Append-only Yjs update blobs | Realtime gateway, on every update it receives |
| `documents.state` | Compacted full Yjs state (`encodeStateAsUpdate`) | Compaction task |
| `documents.snapshot_json` | ProseMirror JSON snapshot, derived from the state | Derivation task |
| `search_chunks` | Plain text in chunks, for full-text search | Derivation task |
| `document_references` | Mentions, page links, file references | Derivation task |
| `page_revisions` | Full Yjs state snapshots used as history | Revision task, and on demand |

**Generic conversion.** Converting the Yjs XML tree to ProseMirror JSON is schema-agnostic: an element name becomes the node type, attributes become `attrs`, and text runs with formatting become text nodes with marks. Python therefore never duplicates the editor schema to read documents. Only the exporters need per-node knowledge, and a **contract test** fails when the editor registers a node or mark type that some exporter doesn't handle.

### 10.2 Realtime gateway

([ADR-0005](adr/0005-python-realtime-gateway.md))

- **Protocol:** `pycrdt` + `pycrdt-websocket` on the y-websocket protocol, with sync step 1 and 2, update and awareness messages. The client uses `y-websocket`'s `WebsocketProvider`.
- **Rooms:** one room per page, at `/ws/doc/{page_id}`.
  - **Join:** authorize `page.read`. Updates are accepted only with `can_edit`. Awareness (presence) is allowed with `can_view`.
  - **Load:** `state` plus newer `document_updates`.
  - **Persist:** each incoming update is appended to `document_updates` (batched, at most 50 ms delay) **before** the gateway acknowledges it to the sender.
  - **Fan-out:** published on Valkey channel `doc:{page_id}` so other gateway instances relay it.
  - **Unload:** the room unloads 60 s after the last client leaves.
- **Events channel** (`/ws/events`) carries workspace-level events: tree changes, comments, notifications and workspace presence. They are typed JSON messages, validated by Pydantic on the server and Zod on the client. Each user subscribes to the workspaces they belong to.
- **Socket.IO is not used.** The native WebSocket protocol is enough, and Yjs requires its own protocol anyway.

```mermaid
sequenceDiagram
  autonumber
  participant A as Editor on device A
  participant L as IndexedDB (A)
  participant G as Realtime gateway
  participant D as PostgreSQL
  participant V as Valkey pub/sub
  participant B as Editor on device B
  participant W as Worker
  A->>L: apply Yjs update locally (works offline)
  A->>G: update (batched)
  G->>G: authorize can_edit
  G->>D: INSERT document_updates
  G-->>A: ack (save status: Saved)
  G->>V: PUBLISH doc:page
  V-->>G: other instances receive
  G->>B: relay update (CRDT merge)
  G->>W: debounce derive(page) 2 s / compact(page) when needed
  W->>D: state, snapshot_json, search_chunks, references
```

### 10.3 Autosave state machine

```mermaid
stateDiagram-v2
  [*] --> Saved
  Saved --> Saving: local edit
  Saving --> Saved: server ack for all pending updates
  Saving --> Offline: socket closed / navigator offline
  Saved --> Offline: socket closed
  Offline --> Synchronizing: socket reopened
  Synchronizing --> Saved: state vectors exchanged, pending acked
  Synchronizing --> SaveFailed: server rejected update or 3 retries failed
  Saving --> SaveFailed: server rejected update (e.g. permission revoked)
  SaveFailed --> Synchronizing: user retry / automatic backoff
```

- **Ack tracking.** The client tracks pending updates by their state-vector delta and only shows "Saved" once the server acknowledges them.
- **Local copy.** Every edit is in IndexedDB **before** it is sent. If the tab crashes, the next load merges the local state.
- **Recovery prompt.** If local state holds changes the server doesn't (for example, access was revoked), a banner offers to **copy unsynced content** into a new page or download it as Markdown. Content is never discarded.

### 10.4 Compaction and history

- **Compaction** runs when a page's `document_updates` passes 500 rows or 1 MB, and also nightly. It merges updates into `documents.state` in one transaction and deletes the rows it merged.
- **Automatic revisions** are taken after 10 minutes of activity, when a session ends, and before any restore or import. Retention is configurable (default: all for 7 days, then hourly for 30 days, then daily). Named revisions are kept forever.
- **Restore** computes the difference between the target revision and the current document and applies it as a **new** update. History is never rewritten, and connected clients converge on their own.
- **Garbage collection.** Yjs GC stays on for live documents. History relies on our own snapshots, not the Yjs delete set, which keeps the live state small.

### 10.5 Non-document data and conflicts

Titles, icons, tree position, database cells and settings are relational and use **optimistic concurrency** (`version` column with `If-Match`). A conflict returns `412` with the current value. The UI re-applies the change on top when it is safe to do so (for example, a different field changed), and otherwise asks the user to choose. Page **titles** are the exception: they live in the Y.Doc (`Y.Text` named `title`) for real-time co-editing and are mirrored to `pages.title` by the derivation task.

## 11. Page hierarchy

([ADR-0006](adr/0006-page-hierarchy-ltree-fractional-index.md))

- **Columns:** `parent_id` (adjacency), `path uuid[]` (materialized ancestor path, including the page), and `position` (a fractional-index string, `COLLATE "C"`).

| Operation | Query | Cost |
|---|---|---|
| Sidebar children | `WHERE workspace_id=$1 AND parent_id=$2 AND deleted_at IS NULL ORDER BY position` | Index range scan |
| Has-children flag | `EXISTS` on the same index | Index-only |
| Breadcrumbs | `WHERE id = ANY(path)` | One query |
| Subtree (trash, export, permissions) | `WHERE path @> ARRAY[$root]` | GIN index |
| Reorder | Update one row's `position` | O(1) |
| Move | One `UPDATE ... SET path = new_prefix \|\| path[old_depth:]` | O(subtree) in one statement |

- **No recursive CTEs** on hot paths.
- **Fractional keys** follow the standard "fractional indexing" algorithm. The server calculates them from "after this page", which is all the client sends.
- **Concurrency:** changes to the tree of one workspace run one after another, by locking the workspace row. Two people moving A into B and B into A can therefore not create a loop.
- **Trash:** deleting a page marks the whole subtree with `deleted_at` and `trash_root_id`. Restoring clears the marks only where `trash_root_id` equals the restored root. Pages trashed separately inside the subtree stay in the trash.

## 12. Database (Notion-style) module

([ADR-0007](adr/0007-database-typed-value-table.md))

- **Structure:**
  - A database is a page with `kind='database'`.
  - Each row is a page with `kind='database_row'`, whose parent is the database, so rows have bodies, history, comments and permissions for free.
  - Properties are defined in `database_properties`.
- **Values** live in **`row_values`**, which has typed columns (`value_text`, `value_number`, `value_date_start`, `value_date_end`, `value_bool`, `value_option_id`). Multi-valued properties use join tables: `row_value_options`, `row_value_people` and `row_relations`.
- **Indexes** are partial, per type, keyed `(property_id, value_x, row_id)`. That makes server-side filter, sort and keyset pagination indexable for any property, which is impossible with one JSONB blob per row.
- **View configuration** is JSONB (`database_views.config`): the filter tree, sorts, group-by, visible and ordered properties, widths, and calendar or gallery settings. It's validated by Pydantic discriminated unions and always read whole, which is a fine fit for JSONB.
- **Query compiler:** a filter tree becomes parameterized SQL through SQLAlchemy Core: a join per referenced property, `EXISTS` for multi-value properties, and keyset pagination on `(sort values…, row_id)`. User strings are never interpolated.
- **Formulas:**
  - A small expression language with a hand-written recursive-descent parser in Python. No `eval`, with a CPU and depth budget per evaluation.
  - Results are **stored** in `row_values` (`is_computed`) and recomputed by workers when the row or a dependency changes.
  - Dependencies are tracked from the parsed expression, and cycles are rejected when the formula is saved.
- **Rollups:**
  - Aggregate over `row_relations` targets.
  - Results are stored and recomputed the same way as formulas, triggered when a target changes through the reverse index on `row_relations.target_row_id`.
- **Board, list, gallery and calendar** use the same query compiler with different projections, plus a per-group cursor for boards.
- **Frontend:** TanStack Table (headless) with TanStack Virtual for rows and columns, and infinite queries over keyset cursors.

## 13. Search

([ADR-0008](adr/0008-postgres-full-text-search.md))

- **`search_chunks` table:**
  - Each page's text is split into chunks of about 2,000 words at block boundaries. A `tsvector` is limited to 1 MB, so long pages need several rows.
  - Chunk 0 carries the title with weight A. Body text gets weight B.
  - `tsv` is a **stored generated column** using the `simple` configuration plus an immutable `unaccent` wrapper, with a GIN index.
- **Suggestions:** a trigram GIN index on `(workspace_id, title)` (`btree_gin` + `pg_trgm`) gives typo-tolerant title suggestions in < 50 ms.
- **Query:** `websearch_to_tsquery`, ranked by `ts_rank_cd` and weighted by recency. `ts_headline` snippets are computed **only for the top N** results, because they are expensive. Permissions are filtered in SQL (§9.3).
- **Freshness:** the derivation task re-indexes a page 2 s after edits stop. Titles are indexed straight away.
- **Escape hatch:** the `SearchPort` interface allows adding Meilisearch or OpenSearch later, only if measurements break NFR-PERF-05.

## 14. File storage

([ADR-0011](adr/0011-direct-to-storage-uploads.md))

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant A as API
  participant S as Object storage
  participant W as Worker
  C->>A: POST /files {name, size, type, page_id}
  A->>A: authorize can_edit, validate size/type
  A-->>C: {file_id, presigned PUT url, headers}
  C->>S: PUT bytes (direct, no API bandwidth)
  C->>A: POST /files/{id}/complete
  A->>W: enqueue process_file
  W->>S: HEAD + read first bytes (magic number check)
  W->>W: thumbnail (Pillow) / PDF preview (pypdfium2)
  W->>A: status ready (or rejected and deleted)
  C->>A: GET /files/{id}/content
  A->>A: authorize can_view
  A-->>C: 302 to presigned GET (short-lived)
```

- **Object keys** are `ws/{workspace_id}/files/{file_id}/original`, with variants stored as siblings. The bucket is private. Large files use S3 multipart presigned uploads.
- **Unsafe types** (HTML, SVG, XML, scripts) are served with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`, and are never served inline.
- **References** come from `document_references`. Files nothing references are deleted after a grace period (default 30 days) that also counts references from trash and revisions.
- **Storage usage** is kept per workspace in `workspaces.storage_bytes`, updated in the same transaction that changes a file's status.

## 15. Background jobs

([ADR-0013](adr/0013-celery-valkey-background-jobs.md))

| Queue | Tasks | Notes |
|---|---|---|
| `realtime` | derive document data, compact, revision snapshot | High priority, short tasks |
| `default` | emails, notifications, recompute formulas and rollups, search reindex | |
| `files` | process upload, thumbnails, previews | Memory-heavy |
| `exports` | PDF, DOCX, MD, HTML, JSON exports; imports | Long-running, `acks_late`, time limits |
| `maintenance` (beat) | file GC, revision thinning, session cleanup, re-spreading position keys | Scheduled |

- **Idempotency:** each task takes the target ID and re-reads state, so retrying is safe.
- **Retries:** exponential backoff. A task that exhausts its retries lands in a failed-job record that is visible to users for exports and imports.
- **Async bridge:** each worker process runs one event loop, so tasks reuse the async services. There is no duplicate sync data layer.
- **Monitoring:** Flower for development and staging, and metrics on queue depth.

## 16. Export and import

([ADR-0012](adr/0012-export-import-pipelines.md))

```mermaid
flowchart LR
  Y["Y.Doc state"] --> PM["ProseMirror JSON<br/>(generic conversion)"]
  PM --> HTML["HTML renderer"]
  PM --> MD["Markdown renderer"]
  PM --> JSON["JSON export<br/>(versioned schema)"]
  PM --> DOCX["python-docx renderer"]
  HTML --> PDF["WeasyPrint<br/>print stylesheet"]
  subgraph Import
    IMD["Markdown<br/>markdown-it-py"] --> IPM["ProseMirror JSON"]
    IHTML["HTML<br/>nh3 sanitize + parse"] --> IPM
    IDOCX["DOCX<br/>mammoth"] --> IHTML
    IPDF["PDF<br/>pdfplumber heuristics"] --> IPM
    IPM --> IY["new Y.Doc"]
  end
```

- **Exports:**
  - Subpages are included recursively, with links rewritten.
  - Images and files are bundled into a ZIP (Markdown and HTML) or embedded (PDF and DOCX).
  - PDF uses a typographic print stylesheet: cover, table of contents, page numbers, code highlighting through Pygments.
- **Imports:**
  - Unknown structures fall back to paragraphs, so nothing is dropped silently, and each import produces a report.
  - PDF import is best effort: it infers headings from font sizes and detects lists and tables heuristically.
- **Fidelity tests:** a fixture corpus is round-tripped through each format. Golden files are compared, and PDF and DOCX are checked structurally, not byte for byte.

## 17. Caching

| Layer | What | Invalidation |
|---|---|---|
| Browser | Static assets (immutable, content-hashed); TanStack Query cache | Query keys; realtime events |
| Next.js | Static marketing pages. App routes are dynamic (per user) | Deploy |
| Valkey | Session lookups (60 s), effective permissions (epoch key), workspace membership, rate-limit counters | Explicit delete or epoch bump |
| PostgreSQL | Shared buffers; well-chosen indexes | — |

The rule: no cache without a named invalidation path. Cache misses must always be correct, just slower.

## 18. Security architecture

The full detail goes in `SECURITY_GUIDE.md` (Phase 3+). Summary:

| Threat | Control |
|---|---|
| Credential attacks | Argon2id, rate limits, growing delays, generic errors, optional breached-password check |
| Session theft | httpOnly/Secure/SameSite cookies, hashed tokens, revocation, device list, re-check on WebSockets |
| CSRF | SameSite + Origin check + double-submit token |
| XSS | React escaping; editor content is a schema-constrained document, never raw HTML; HTML imports sanitized with `nh3`; strict CSP with nonces; unsafe uploads served as downloads |
| SQL injection | SQLAlchemy bound parameters only; the filter compiler builds expressions, not strings |
| IDOR / broken access control | `authorize()` in every service method; tests assert a 403/404 matrix per endpoint |
| Upload abuse | Size limits, magic-byte checks, private bucket, presigned URLs with short lifetimes, optional ClamAV hook |
| SSRF | No fetching of user-supplied URLs on the server, except link previews (future) through an allowlisted egress proxy |
| Secrets | Environment variables only, `.env` git-ignored, secret scanning in CI |
| Dependencies | Renovate or Dependabot; `pip-audit` and `pnpm audit` in CI |
| Audit | `audit_logs` for auth events, sharing and permission changes, member changes, exports, deletions |
| Transport | HTTPS only, HSTS, TLS via Caddy (ACME) |

## 19. Observability

- **Logs:** JSON lines from every process, correlated by `request_id` and `trace_id`. Docker log rotation.
- **Health:**
  - `GET /api/healthz` (liveness).
  - `GET /api/readyz`, which checks the database, Valkey and storage.
  - The realtime process has its own health endpoint.
- **Metrics:** request latency, error rates, WebSocket connections, room count, queue depth, job durations. Prometheus format, exposed internally.
- **Errors:** a Sentry-protocol SDK on the frontend and backend, sending to GlitchTip (self-hosted, open source) or any Sentry-compatible endpoint.
- **Uptime:** an external probe (Uptime Kuma, self-hosted, or a free external monitor) on `/api/readyz` and the web root.

## 20. Deployment architecture

The provider decision is **deferred**. All options are compared in one document, [HOSTING_EVALUATION.md](HOSTING_EVALUATION.md). The architecture below works on any of them ([ADR-0017](adr/0017-hosting-deferred-portability.md)).

```mermaid
flowchart TB
  subgraph Local["Local development (Docker Compose)"]
    L1["web (next dev)"] --- L2["api / realtime / worker (reload)"]
    L2 --- L3[("postgres:18")]
    L2 --- L4[("valkey")]
    L2 --- L5[("SeaweedFS (S3 API)")]
    L2 --- L6["Mailpit (email catcher)"]
  end
  subgraph Prod["Staging / production (single host to start)"]
    P0["Caddy :443"] --> P1["web"]
    P0 --> P2["api x N"]
    P0 --> P3["realtime x N"]
    P4["worker x N"] --- P5[("valkey")]
    P2 --- P5
    P3 --- P5
    P2 --- P6[("PostgreSQL<br/>self-hosted or managed")]
    P3 --- P6
    P4 --- P6
  end
  P4 --- OS[("S3-compatible storage<br/>R2 / B2 / Tigris")]
  P6 -. "WAL + nightly dumps" .-> BK[("Backup bucket<br/>second provider")]
```

- **Images** are built by CI, tagged with the git SHA and pushed to GHCR (free for public repositories).
- **Deployments** run `docker compose pull && docker compose up -d`, driven by a GitHub Actions job over SSH.
- **Migrations** run as a one-off `alembic upgrade head` container **before** new app containers start. Migrations follow expand-and-contract so the previous version keeps working during a rollout.
- **Remote access:** a domain's DNS A/AAAA records point at the host. Caddy gets certificates automatically, and only ports 80 and 443 are open. The deployment guide includes checks from an external network and a mobile device.
- **Local development is never exposed.** Staging and production are separate environments with separate secrets.

## 21. Backup and recovery

| Data | Mechanism | Retention |
|---|---|---|
| PostgreSQL, self-hosted | WAL-G: weekly base backup plus continuous WAL archiving to object storage, giving point-in-time recovery | 7 daily, 4 weekly, 6 monthly restore points |
| PostgreSQL, any host | Nightly encrypted `pg_dump -Fc` (age encryption) to a **second provider** | 30 days |
| Object storage | Bucket versioning plus a weekly `rclone sync` to a second provider | 30 days of versions |
| Configuration and secrets | Encrypted copy stored off the host | Current + previous |

**Restore drill.** A monthly CI job restores the latest dump into a throwaway PostgreSQL and runs integrity checks: row counts, `documents` that decode as Yjs, and foreign-key checks. A failure raises an alert. Restore runbooks live in `DEPLOYMENT_GUIDE.md`.

Targets: **RPO** ≤ 5 min with WAL archiving (≤ 24 h with nightly dumps only); **RTO** ≤ 4 h.

## 22. Risks and mitigations

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | `pycrdt-websocket` is less proven than Hocuspocus (Node) | High | **Spike S1** in Phase 3 runs load, reconnect and persistence tests. Fallback: a Hocuspocus sidecar, which needs approval as an architecture change |
| R2 | Very long documents are slow, because ProseMirror can't virtualize its DOM | High | The §5.4 techniques, benchmarked in CI with a 20k-block fixture. Publish the measured limits |
| R3 | The editor schema (TypeScript) and the Python exporters drift apart | Medium | Generic Yjs-to-JSON conversion, a node-coverage contract test, and round-trip fixtures |
| R4 | Permission inheritance bugs | High | A single policy engine, a full permission-matrix test suite, and property-based tests for move and inherit cases |
| R5 | Offline conflicts on relational data | Medium | `If-Match` with visible conflict handling. Never last-write-wins silently on whole objects |
| R6 | Free-tier terms change (e.g. Oracle halved A1 in 2026) | Medium | Portable stack; hosting deferred; migration runbook |
| R7 | A single host is a single point of failure | Medium | Backups with restore drills, and a documented path to scale out (§23) |
| R8 | Formula engine scope and cost | Medium | A subset language, budgets per evaluation, stored results |
| R9 | Stored XSS through files or imports | High | Sanitization, attachment-only serving, CSP |
| R10 | Email deliverability | Low | Domain with SPF, DKIM and DMARC. A transactional provider |
| R11 | Overall scope (it's a large product) | High | Phased delivery. The app stays deployable at every milestone |
| R12 | License contamination | Low | Dependencies reviewed for license in CI (`pip-licenses`, `license-checker`); no AGPL in the core ([ADR-0014](adr/0014-license-driven-dependency-choices.md)) |

## 23. Scaling path

Each step is taken only when metrics demand it:

1. A bigger single host (vertical).
2. Move PostgreSQL to a dedicated or managed instance, with PgBouncer in transaction mode (asyncpg statement cache configured to match).
3. Several `api` and `realtime` instances behind Caddy or a load balancer. Realtime fans out through Valkey. Optionally, consistent routing by page ID to cut down on fan-out.
4. Read replicas for search and listing queries.
5. Partition `document_updates` and `audit_logs` by time. Archive old revisions to object storage.
6. An external search engine behind `SearchPort`, and a CDN for static assets and public pages.

## 24. Technology versions and licenses

These are the latest stable versions as of 2026-12-16. Exact versions are pinned in lockfiles in Phase 3.

| Layer | Technology | Version | License |
|---|---|---|---|
| Runtime | Node.js LTS | 24 | MIT |
| Runtime | Python | 3.14 (uv-managed) | PSF |
| Frontend | TypeScript (strict mode) | 6.0 (7.x once `typescript-eslint` and `eslint-config-next` support it) | Apache-2.0 |
| Frontend | Next.js / React | 16.5 / 19.3 | MIT |
| Frontend | Tailwind CSS / shadcn/ui | 4.3 / CLI 4.24 | MIT |
| Frontend | TipTap (open-source extensions only) / Yjs / y-prosemirror | 3.35 / 13.6 / 1.3 | MIT |
| Frontend | TanStack Query / Table / Virtual | 5.108 / 9.3 / 3.15 | MIT |
| Frontend | Zustand / Zod / React Hook Form | 5.1 / 4.6 / 7.93 | MIT |
| Frontend | @hey-api/openapi-ts | latest | MIT |
| Backend | FastAPI / Pydantic | 0.168 / 2.14 | MIT |
| Backend | SQLAlchemy / Alembic / asyncpg | 2.1 / 1.20 / 0.32 | MIT / MIT / Apache-2.0 |
| Backend | Celery | 5.7 | BSD |
| Backend | pycrdt / pycrdt-websocket | 0.14 / 0.16 | MIT |
| Backend | argon2-cffi / structlog | 25.1 / 26.1 | MIT / MIT or Apache-2.0 |
| Backend | WeasyPrint / python-docx / mammoth / pdfplumber / pypdfium2 / nh3 / markdown-it-py | 70 / 1.2 / 1.13 / latest / latest / latest / latest | BSD / MIT / BSD / MIT / Apache-2.0 or BSD / MIT / MIT |
| Data | PostgreSQL | 18 | PostgreSQL |
| Data | Valkey | latest stable (pinned in Phase 3) | BSD-3 |
| Storage (local) | SeaweedFS | latest | Apache-2.0 |
| Edge | Caddy | 2.x | Apache-2.0 |
| Testing | Vitest / Testing Library / Playwright / pytest / HTTPX / Locust | 5.1 / latest / 1.66 / 9.2 / 0.29 / latest | MIT / MIT / Apache-2.0 / MIT / BSD / MIT |
| Quality | ESLint + Prettier / ruff / mypy / import-linter | latest / 0.17 / 2.5 / latest | MIT / MIT / MIT / BSD |

**Deliberately excluded:**
- Redis 8 (AGPL/SSPL/RSAL), replaced by Valkey.
- MinIO, whose community edition was archived in February 2026. SeaweedFS replaces it for local development.
- PyMuPDF (AGPL), replaced by pdfplumber and pypdfium2.
- TipTap Pro/Cloud (proprietary).
- Socket.IO (not needed).
