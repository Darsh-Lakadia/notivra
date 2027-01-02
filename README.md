# Notivra

> **Working name.** The final product name will be chosen after naming and trademark checks ([research](docs/NAMING_RESEARCH.md)). It is expected to change: another notes app already uses this name. Code identifiers are brand-neutral, so a rename is a configuration change.

Notivra is a web app for notes and knowledge management, in the style of Notion. It gives you one workspace in the cloud where you can write, organize, search and share as many pages as you need, from any device with a browser.

There are no limits in the app on how many notes, blocks or pages you create, or on how long a page can be. Storage is limited only by the infrastructure behind it, and it can grow without changing the architecture.

---

## Project status

| Phase | Status |
| --- | --- |
| Phase 0: Requirements analysis | COMPLETED |
| Phase 1: System architecture | COMPLETED |
| Phase 2: Development roadmap | COMPLETED |
| Phase 3: Project foundation | COMPLETED |
| Phase 4: Accounts, workspaces, staging | IN PROGRESS |
| Phase 5: Pages | COMPLETED |
| Phase 6: Editor, realtime documents, files | IN PROGRESS |
| Phases 7–12 | NOT STARTED |

The foundation is in place: the web app, API, background worker, local environment and CI pipeline. People can create an account, manage it and their devices, and share workspaces with roles and invitations. Pages can be nested, dragged, duplicated, archived, deleted and restored. The editor for their content comes next. See [`PROJECT_STATUS.md`](PROJECT_STATUS.md) for detailed progress.

---

## Getting started

You need Docker, [pnpm](https://pnpm.io/installation) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
pnpm install
uv sync --directory apps/api
pnpm dev
```

Then open http://localhost:3000. Details are in the [development guide](docs/DEVELOPMENT_GUIDE.md). To run it on a server, see the [deployment guide](docs/DEPLOYMENT_GUIDE.md).

---

## Planned features

### Accounts and workspaces
- Registration, login and logout, email verification, and password reset
- Secure sessions in httpOnly cookies, login from multiple devices, and a page to manage sessions and devices
- Multiple workspaces with invitations, membership, roles and permissions
- Private and shared workspaces

### Pages
- Nested pages with no app-level depth limit
- Ordering by drag and drop, breadcrumbs, favorites and recently opened pages
- Page icons and cover images
- Duplicate, archive, trash and restore
- Page history and revisions

### Block editor (TipTap / ProseMirror)
- Headings, paragraphs, lists, to-dos, quotes, callouts, toggles and dividers
- Code blocks with syntax highlighting, tables, images, videos and file attachments
- Slash commands, Markdown shortcuts, keyboard shortcuts, blocks moved by drag and drop, undo and redo
- Fast with very long documents
- Autosave status: *Saving*, *Saved*, *Save failed*, *Offline* and *Synchronizing*
- Local recovery, so content is never lost to network failures

### Databases
- Views: Table, Board (Kanban), List, Gallery and Calendar
- Property types: Text, Number, Select, Multi-select, Date, Checkbox, URL, Email, Person, Relation, Rollup and Formula
- Sorting, filtering, grouping, search, pagination, column visibility and resizing, editing in place, and saved custom views

### Search
- Search across all workspaces or within one, by page title and by full text
- Filters and search suggestions
- Built on PostgreSQL Full Text Search first. External search engines are considered only if PostgreSQL proves too slow.

### Collaboration
- Share links, public or private, with read-only or edit access
- Email invitations, comments and @mentions
- Real-time co-editing based on CRDTs (Yjs), with presence indicators, so concurrent edits never overwrite each other silently
- Version history

### Files and media
- Upload and preview images, documents and PDFs
- Files stored in S3-compatible object storage, not in the database
- Secure, time-limited file access, size checks, and a view of storage usage
- Large files processed in background jobs

### Import and export
- **Export:** PDF, DOCX, Markdown, HTML and JSON
- **Import:** Markdown, HTML, DOCX, and PDF where practical
- Large exports run as background jobs

### Remote access and sync
- Hosted in the cloud over HTTPS, usable from any device and network
- Responsive layout for desktop, tablet and mobile
- Sync across devices in real time, offline handling and automatic reconnection

---

## Technology stack

### Frontend
| Concern | Choice |
| --- | --- |
| Framework | Next.js (App Router, Server Components by default) |
| Language | TypeScript (strict mode) |
| Styling and UI | Tailwind CSS, shadcn/ui |
| Forms and validation | React Hook Form, Zod |
| Server state | TanStack Query |
| Client state | Zustand (only where global state is needed) |
| Editor | TipTap / ProseMirror |
| Tables | TanStack Virtual (rows and columns) |
| Real-time | Yjs over the y-websocket protocol, with `y-indexeddb` (offline) |
| API client | Generated from OpenAPI (`@hey-api/openapi-ts`) |

### Backend
| Concern | Choice |
| --- | --- |
| Language and framework | Python, FastAPI |
| Validation | Pydantic |
| ORM and migrations | SQLAlchemy 2.x, Alembic |
| Database | PostgreSQL 18 (`pg_trgm`, full-text search) |
| Cache and coordination | Valkey (BSD-licensed, Redis-protocol compatible) |
| Background jobs | Celery |
| Real-time | WebSockets, with a Yjs CRDT server (`pycrdt`) |

### Infrastructure
| Concern | Choice |
| --- | --- |
| Object storage | S3-compatible (SeaweedFS for local development; R2, B2 or Tigris in the cloud) |
| Local environment | Docker and Docker Compose |
| Reverse proxy | Caddy (automatic HTTPS) |
| Deployment | Self-hosted or free and low-cost cloud tiers. The provider is not chosen yet, and everything must stay portable. |

All core dependencies are free and open source with permissive licenses. Hosting options, with their real free-tier limits on storage, bandwidth, connections and backups, are compared in [`docs/HOSTING_EVALUATION.md`](docs/HOSTING_EVALUATION.md).

---

## Architecture principles

- **Modular monolith first.** It is split into services only if measurements show a clear need.
- **Thin API layer.** Business logic lives in reusable service modules, and data access lives in repositories.
- **Authorization enforced by the backend.** Every protected resource is checked on the server, never only in the frontend.
- **Clean separation.** Frontend and backend have separate jobs, inject their dependencies, and have no circular imports.
- **Versioned API** with consistent response shapes and central error handling.
- **Structured logging** and configuration by environment. No secrets in code.
- **Measured performance.** Profile before optimizing, index tables for the actual queries, paginate, and avoid N+1 queries.

### Repository layout

The code is organized by feature and domain module ([ADR-0003](docs/adr/0003-monorepo-feature-based-structure.md)):

```
/
├── apps/
│   ├── web/                      # Next.js
│   │   └── src/
│   │       ├── app/              # routing only (route groups, layouts)
│   │       ├── features/         # auth, workspaces, page-tree, editor, databases, search, ...
│   │       │   └── <feature>/    # components, hooks, api, schemas, stores, index.ts
│   │       ├── components/ui/    # shadcn/ui primitives
│   │       ├── lib/              # generated API client, env, query client
│   │       └── hooks/            # generic hooks only
│   └── api/                      # FastAPI
│       ├── app/
│       │   ├── core/             # config, db, logging, errors, security, authz
│       │   ├── modules/          # auth, workspaces, pages, documents, databases, ...
│       │   │   └── <module>/     # router, schemas, models, repository, service, tasks
│       │   ├── realtime/         # Yjs + events WebSocket gateway
│       │   ├── workers/          # Celery app and schedules
│       │   └── integrations/     # S3 storage, email
│       ├── migrations/           # Alembic
│       └── tests/
├── infra/                        # Docker Compose, Caddy, backup scripts
└── docs/                         # architecture, schema, roadmap, ADRs, reports
```

The full trees and boundary rules are in [`docs/SYSTEM_ARCHITECTURE.md` §4](docs/SYSTEM_ARCHITECTURE.md#4-repository-structure).

---

## Development roadmap

Each phase is delivered and verified separately, and the next phase starts only after approval. Milestones, acceptance criteria and risks are in [`docs/ROADMAP.md`](docs/ROADMAP.md).

| # | Phase | Scope |
| --- | --- | --- |
| 0 | Requirements analysis | Specification, scope, assumptions, risks, MVP and future scope |
| 1 | System architecture | Diagrams, ERD, auth and authorization model, real-time design, hosting comparison |
| 2 | Development roadmap | Milestones with acceptance criteria, risks and complexity |
| 3 | Project foundation | Frontend and backend setup, Docker, migrations, logging, linting, tests, CI |
| 4 | Authentication and workspaces | Users, sessions, workspaces, roles and permissions |
| 5 | Page management | Page hierarchy, sidebar, favorites, trash, history |
| 6 | Block editor | Editor, slash commands, shortcuts, autosave, recovery |
| 7 | Database module | Properties, views, sorting, filtering, relations, formulas |
| 8 | Search and files | Full-text search, uploads, storage, previews |
| 9 | Collaboration | Sharing, comments, real-time co-editing, presence |
| 10 | Export and import | PDF, DOCX, Markdown, HTML, JSON |
| 11 | Performance and security | Profiling, load tests, security review, accessibility and responsiveness checks |
| 12 | Production deployment | Production Docker, CI/CD, HTTPS, backups, monitoring |

---

## Quality and testing

Testing is required for every feature.

- **Frontend:** Vitest, React Testing Library, Playwright (end to end)
- **Backend:** Pytest, HTTPX, database integration tests, authentication and authorization tests
- Tests cover normal use, validation failures, unauthorized access, large documents, concurrent edits, network and database failures, uploads and exports
- Every bug fix comes with a regression test

A feature is **done** only when type checks, linting and all relevant tests pass, its security impact is reviewed, the documentation is updated, and its acceptance criteria are verified.

## Security

The project follows OWASP guidance. It uses strong password hashing, secure cookies, CSRF and XSS protection, queries with bound parameters, input validation and output sanitization, rate limiting, strict CORS, safe file uploads, audit logging, and tested backup and restore procedures.

---

## Documentation

| Document | Purpose | Status |
| --- | --- | --- |
| [`PROJECT_STATUS.md`](PROJECT_STATUS.md) | Current progress tracking | Available |
| [`ARCHITECTURE_DECISIONS.md`](ARCHITECTURE_DECISIONS.md) | Index of architecture decision records (`docs/adr/`) | Available |
| [`CHANGELOG.md`](CHANGELOG.md) | Notable changes | Available |
| [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) | Functional and non-functional requirements, scope | Available |
| [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md) | System design and diagrams ([PDF](docs/reports/SYSTEM_ARCHITECTURE.pdf)) | Available |
| [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md) | Data model, ERD, indexes | Available |
| [`docs/HOSTING_EVALUATION.md`](docs/HOSTING_EVALUATION.md) | Hosting options and limits, all in one document | Available |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Milestones, acceptance criteria, risks | Available |
| [`docs/NAMING_RESEARCH.md`](docs/NAMING_RESEARCH.md) | Product name research | Available |
| [`docs/reports/`](docs/reports/) | Phase reports (PDF), [Spike S1](docs/reports/spike-s1.md) | Phases 0–12 available |
| [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md) | API conventions and reference | Available |
| [`docs/DEVELOPMENT_GUIDE.md`](docs/DEVELOPMENT_GUIDE.md) | Local setup and conventions | Available |
| [`docs/TESTING_GUIDE.md`](docs/TESTING_GUIDE.md) | Test strategy and commands | Available |
| [`docs/SECURITY_GUIDE.md`](docs/SECURITY_GUIDE.md) | Security controls and known gaps | Available |
| [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md) | Running it on a server: setup, deploys, backups, monitoring | Available |
| `docs/BRAND_IDENTITY.md` | Name, positioning and visual direction | After the name is approved |

## Contributing

- Use feature branches and focused commits in the [Conventional Commits](https://www.conventionalcommits.org/) format.
- Never commit secrets. Configuration comes from environment variables.
- Database migrations are kept under version control.

## License

Open source. The license hasn't been chosen yet ([ADR-0018](docs/adr/0018-project-license.md)).
