# Notivra

> **Working name.** The final product name will be chosen after naming and trademark checks. It may change before release.

Notivra is a web app for notes and knowledge management, in the style of Notion. It gives you one workspace in the cloud where you can write, organize, search and share as many pages as you need, from any device with a browser.

There are no limits in the app on how many notes, blocks or pages you create, or on how long a page can be. Storage is limited only by the infrastructure behind it, and it can grow without changing the architecture.

---

## Project status

| Phase | Status |
| --- | --- |
| Phase 0: Requirements analysis | IN PROGRESS |
| Phase 1: System architecture | NOT STARTED |
| Phase 2: Development roadmap | NOT STARTED |
| Phases 3–12: Implementation | NOT STARTED |

The project is still in planning. No application code exists yet. Each phase is implemented only after the architecture, tech stack, database choice and roadmap are approved. See `PROJECT_STATUS.md` (added in Phase 3) for detailed progress.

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
| Tables | TanStack Table |
| Real-time | WebSocket client (Yjs provider) |

### Backend
| Concern | Choice |
| --- | --- |
| Language and framework | Python, FastAPI |
| Validation | Pydantic |
| ORM and migrations | SQLAlchemy 2.x, Alembic |
| Database | PostgreSQL |
| Cache and coordination | Redis |
| Background jobs | Celery (or an equivalent worker queue) |
| Real-time | WebSockets |

### Infrastructure
| Concern | Choice |
| --- | --- |
| Object storage | S3-compatible (MinIO for local development) |
| Local environment | Docker and Docker Compose |
| Deployment | Self-hosted or free and low-cost cloud tiers. Providers must be portable to avoid vendor lock-in. |

All core dependencies are free and open source. Hosting choices, with their real free-tier limits on storage, bandwidth, connections and backups, are compared in `SYSTEM_ARCHITECTURE.md` during Phase 1.

---

## Architecture principles

- **Modular monolith first.** It is split into services only if measurements show a clear need.
- **Thin API layer.** Business logic lives in reusable service modules, and data access lives in repositories.
- **Authorization enforced by the backend.** Every protected resource is checked on the server, never only in the frontend.
- **Clean separation.** Frontend and backend have separate jobs, inject their dependencies, and have no circular imports.
- **Versioned API** with consistent response shapes and central error handling.
- **Structured logging** and configuration by environment. No secrets in code.
- **Measured performance.** Profile before optimizing, index tables for the actual queries, paginate, and avoid N+1 queries.

### Planned repository layout

```
notivra/
├── frontend/
│   └── src/
│       ├── app/          # Next.js App Router routes
│       ├── components/   # Shared UI components
│       ├── features/     # Feature modules (pages, editor, databases, ...)
│       ├── hooks/
│       ├── services/     # API clients
│       ├── lib/
│       ├── stores/
│       ├── schemas/      # Zod schemas
│       ├── types/
│       ├── providers/
│       └── config/
├── backend/
│   ├── app/
│   │   ├── api/          # Versioned routers (thin)
│   │   ├── core/         # Config, security, logging
│   │   ├── models/       # SQLAlchemy models
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── repositories/
│   │   ├── services/     # Business logic
│   │   ├── domain/
│   │   ├── middleware/
│   │   ├── workers/      # Background jobs
│   │   ├── integrations/ # Storage, email, etc.
│   │   └── utils/
│   ├── migrations/       # Alembic
│   └── tests/
└── docs/
```

This layout may change once the architecture is approved.

---

## Development roadmap

Each phase is delivered and verified separately, and the next phase starts only after approval.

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

These documents will be added and kept up to date as the project moves forward:

| Document | Purpose |
| --- | --- |
| `SYSTEM_ARCHITECTURE.md` | System design, diagrams, hosting evaluation |
| `DATABASE_SCHEMA.md` | Data model, ERD, indexes |
| `API_DOCUMENTATION.md` | Versioned API reference |
| `DEVELOPMENT_GUIDE.md` | Local setup and conventions |
| `DEPLOYMENT_GUIDE.md` | Production deployment and remote access |
| `TESTING_GUIDE.md` | Test strategy and commands |
| `SECURITY_GUIDE.md` | Security controls and practices |
| `PROJECT_STATUS.md` | Current progress tracking |
| `ARCHITECTURE_DECISIONS.md` | Architecture decision records |
| `CHANGELOG.md` | Notable changes |
| `BRAND_IDENTITY.md` | Name, positioning and visual direction (after the name is approved) |

## Contributing

- Use feature branches and focused commits in the [Conventional Commits](https://www.conventionalcommits.org/) format.
- Never commit secrets. Configuration comes from environment variables.
- Database migrations are kept under version control.

## License

To be decided.
