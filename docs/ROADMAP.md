# Development Roadmap

| | |
|---|---|
| Phase | 2: Development roadmap |
| Status | Plan approved 2026-12-16. This document is in review |
| Related | [REQUIREMENTS](REQUIREMENTS.md) (FR and NFR IDs) · [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) · [DATABASE_SCHEMA](DATABASE_SCHEMA.md) |

**Complexity scale:** S = a few days · M = about 1–2 weeks · L = 2–4 weeks · XL = more than 4 weeks of focused work.

**Rules for every milestone:**
- It ships on a feature branch with Conventional Commits.
- Type checks, linting, unit, integration and relevant E2E tests all pass.
- `PROJECT_STATUS.md` and `CHANGELOG.md` are updated.
- Acceptance criteria are verified by running the code, not by inspecting it.
- A milestone is **COMPLETED** only after all of the above.
- At the end of each phase, a PDF report goes in `docs/reports/`.

## Changes from the brief's phase plan

These were approved on 2026-12-16:

1. **Spike S1** (M3.6) runs at the end of Phase 3, because the two biggest technical risks (the Python Yjs server, and editor performance on long documents) decide whether ADR-0005 holds.
2. **Staging deployment** moves up to Phase 4 (M4.5), so remote access is tested continuously instead of only at the end. Phase 12 hardens production.
3. **Core file upload and download** moves up to Phase 6 (M6.5), because image and file blocks and page covers depend on it. Phase 8 adds previews, usage and garbage collection.
4. **The realtime transport** is built in Phase 6, because the CRDT is how documents are stored. Phase 9 adds the sharing, comments and presence features on top of it.

## Dependency overview

```mermaid
flowchart LR
  P3["Phase 3<br/>Foundation + Spike S1"] --> P4["Phase 4<br/>Auth, workspaces, authz, staging"]
  P4 --> P5["Phase 5<br/>Pages"]
  P5 --> P6["Phase 6<br/>Editor + realtime + core files"]
  P6 --> P7["Phase 7<br/>Databases"]
  P6 --> P8["Phase 8<br/>Search + files"]
  P6 --> P9["Phase 9<br/>Collaboration"]
  P6 --> P10["Phase 10<br/>Export / import"]
  P7 --> P11["Phase 11<br/>Performance + security"]
  P8 --> P11
  P9 --> P11
  P10 --> P11
  P11 --> P12["Phase 12<br/>Production"]
```

Phases 7–10 depend only on Phase 6, so they could be reordered if priorities change. The order below gives the MVP first (Phases 8–10 hold most of the MVP), but **databases (V1) come before search** because that is the order the brief gives. Swapping Phase 7 to after Phase 10 would reach the MVP sooner. That's an easy reorder if you want it.

---

## Phase 3: Project foundation

### M3.1 Repository and tooling (S)
- **Objective:** a working monorepo skeleton with quality gates.
- **Technical:**
  - pnpm (workspace root plus `apps/web`) and uv (`apps/api`), pinned to Node 24 and Python 3.14.
  - `.editorconfig`; lefthook pre-commit (format and lint the staged files).
  - Renovate config.
  - License-check allowlists (ADR-0014).
  - `.env.example` files.
- **Depends on:** nothing.
- **Acceptance:** `pnpm install` and `uv sync` work on a clean clone. The hooks run. There are no secrets in the repo.
- **Risks:** Windows path and line-ending issues. Mitigated with `.gitattributes`.

### M3.2 Backend foundation (M)
- **Objective:** a production-shaped FastAPI skeleton.
- **Technical:**
  - App factory; settings via pydantic-settings; structlog JSON with request IDs.
  - RFC 9457 error handlers; domain exception hierarchy.
  - Async SQLAlchemy engine and unit-of-work dependency.
  - Alembic, with the naming convention and baseline extensions migration (ltree, pg_trgm, btree_gin, unaccent, citext, `f_unaccent`).
  - Valkey client; `/api/healthz` and `/api/readyz`.
  - uuid7 helper; cursor pagination helper.
  - Celery app with the async bridge and queues.
  - import-linter contracts.
- **DB changes:** the baseline extensions migration.
- **API:** `GET /api/healthz`, `GET /api/readyz`, OpenAPI at `/api/v1/openapi.json`.
- **Testing:**
  - pytest with pytest-asyncio and testcontainers (real Postgres and Valkey);
  - httpx `ASGITransport` client fixture;
  - tests for the error format, health checks, settings validation, and migration upgrade → downgrade → upgrade.
- **Acceptance:** mypy --strict and ruff are clean. Tests pass. `alembic upgrade head` works on an empty database.
- **Risks:** the async-bridge design for Celery. It gets an early test.

### M3.3 Frontend foundation (M)
- **Objective:** a Next.js 16 skeleton in TypeScript, following ADR-0003.
- **Technical:**
  - TypeScript in strict mode for all application code, with `allowJs: false`. Pinned to 6.0.x until the ESLint tooling supports 7.x.
  - App Router with route groups; Tailwind 4 with design tokens.
  - shadcn/ui init; light and dark themes.
  - Zod-validated `env.ts`; TanStack Query provider with hydration helpers.
  - `@hey-api/openapi-ts` codegen script.
  - ESLint (flat config, `import/no-restricted-paths`, `no-cycle`) and Prettier with the Tailwind plugin.
  - `proxy.ts` stub; error and not-found pages.
- **Testing:** Vitest with Testing Library and MSW; the Playwright config with one smoke test.
- **Acceptance:** `tsc --noEmit`, lint and tests are clean. Lighthouse ≥ 95 on the placeholder landing page.
- **Risks:** shadcn and Tailwind 4 version coupling.

### M3.4 Local environment (S)
- **Objective:** one command gives the whole stack.
- **Technical:**
  - `infra/compose/compose.dev.yaml`: postgres:18, valkey, SeaweedFS (S3), Mailpit, plus api, realtime, worker and web with hot reload.
  - Multi-stage Dockerfiles (api/worker image with WeasyPrint system dependencies; web standalone).
  - A seed script.
- **Acceptance:** `docker compose up` gives a healthy stack, `/api/readyz` returns green, and the web app reaches the API through the same-origin dev proxy.
- **Risks:** SeaweedFS S3 compatibility details, such as presigned multipart. Verified in M6.5.

### M3.5 CI pipeline (S)
- **Objective:** every PR is verified.
- **Technical:** GitHub Actions jobs:
  - lint and typecheck (web, api);
  - unit and integration tests (service containers);
  - OpenAPI client drift check;
  - migration check;
  - license and audit checks (`pip-audit`, `pnpm audit`);
  - Docker build;
  - Playwright smoke test against the Compose stack.
  - Caching for pnpm, uv and Docker layers.
- **Acceptance:** CI goes green on a PR. A deliberately broken PR fails the right job.

### M3.6 Spike S1: realtime gateway and long documents (M)
- **Objective:** validate ADR-0005 and NFR-PERF-03 before building on them.
- **Technical:**
  - A minimal TipTap editor with Collaboration, bound to a pycrdt-websocket room with Postgres persistence and Valkey fan-out.
  - A load script (Python websockets clients).
  - Generated 5k and 20k-block fixtures.
  - Performance measured with Playwright tracing.
- **Exit criteria:** as listed in ADR-0005 (interoperability; 50 editors and 500 rooms; no acknowledged update lost on a kill; the 20k-block budget).
- **Deliverable:** `docs/reports/spike-s1.md` with numbers. If it fails, an architecture-change proposal for a Hocuspocus sidecar, **waiting for approval**.
- **Risks:** this *is* the risk check.

### Changes made during Phase 3
| Planned | Done instead | Reason |
|---|---|---|
| ESLint 10 | ESLint 9 | Next.js' plugins don't support 10 yet |
| `proxy.ts` stub (M3.3) | Moved to M4.1 | It would do nothing before login exists |
| Seed script (M3.4) | Moved to M4.1 | There are no tables to fill yet |
| WeasyPrint libraries in the API image (M3.4) | Moved to M10.1 | Only exports use them |
| `realtime` service in Compose (M3.4) | Moved to M6.1 | The gateway is built there |
| `readyz` checks storage | PostgreSQL and Valkey only until M6.5 | The storage adapter arrives there |
| CI service containers (M3.5) | testcontainers | The tests run the same way locally and in CI |
| `sharp` image optimization | Left out, images unoptimized | It bundles an LGPL library (ADR-0014) |
| `pycrdt-websocket` rooms (M3.6) | Our own rooms on `pycrdt` | The stock room broadcasts before it stores, and never acknowledges |

**Phase 3 report:** `docs/reports/phase-3-report.pdf`.

---

## Phase 4: Authentication, workspaces, authorization, staging

### M4.1 Registration, verification, login (M)
- **Features:** AUTH-01, 02, 03, 08.
- **DB:** `users`, `user_sessions`, `auth_tokens`, `audit_logs`.
- **API:** `POST /auth/register`, `POST /auth/verify-email`, `POST /auth/resend-verification`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`.
- **Frontend:** `(auth)` routes with React Hook Form and Zod; the `proxy.ts` redirect for unauthenticated users; the session-aware server fetch helper.
- **Technical:** Argon2id; the session cookie and CSRF token; Valkey rate limiting; the email integration (SMTP, Mailpit locally) and email templates.
- **Testing:**
  - Unit: hashing, token lifecycle.
  - Integration: every endpoint's success path, validation errors, duplicate email, wrong password, rate-limit hits, expired or reused tokens, a CSRF failure.
  - E2E: register, verify (through the Mailpit API), log in, log out.
- **Acceptance:** all of the above pass. The cookie flags are verified. No email-existence leak (identical responses and timing within a tolerance).
- **Risks:** email deliverability (staging uses a real provider).

### M4.2 Password reset, profile, account, devices (M)
- **Features:** AUTH-04, 05, 06, 07.
- **API:** `POST /auth/forgot-password`, `POST /auth/reset-password`, `GET/PATCH /users/me`, `POST /users/me/password`, `POST /users/me/email`, `GET /auth/sessions`, `DELETE /auth/sessions/{id}`, `DELETE /auth/sessions` (all others), `DELETE /users/me`.
- **Frontend:** settings pages (profile, account, devices).
- **Testing:** a reset revokes other sessions; revoking a session invalidates the cache immediately; changing email re-verifies; account deletion cascades and is audited.
- **Acceptance:** E2E tests cover a session revoked on device A and rejected on device B (two browser contexts).

### M4.3 Workspaces and membership (M)
- **Features:** WS-01 to 06.
- **DB:** `workspaces`, `workspace_members`, `workspace_invitations`.
- **API:** `/workspaces` CRUD, `/workspaces/{id}/members` (list, change role, remove), `/workspaces/{id}/invitations` (create, list, revoke), `POST /invitations/{token}/accept`.
- **Frontend:** the workspace switcher, creation dialog, settings pages, member management, the invite-accept route.
- **Testing:** role changes (no removing the last owner; an admin can't demote the owner); invites by email (existing user and new user); expired invites.
- **Acceptance:** one personal workspace is created automatically on signup. Switching remembers the last workspace.

### M4.4 Authorization engine (M)
- **Objective:** `core/authz` as in SYSTEM_ARCHITECTURE §9, used by everything from here on.
- **Technical:** an actions and resources registry; workspace-role evaluation now; page-ACL evaluation is stubbed until pages exist and completed in M5.1; Valkey caching with the permission epoch.
- **Testing:** a **permission matrix test harness** (a table-driven role × action × resource → expected result) that later modules extend; property-based tests with Hypothesis.
- **Acceptance:** every existing endpoint is covered by the matrix, including 401, 403 and 404 cases (404 when the resource's existence must not be revealed).

### M4.5 Staging deployment (S, needs the hosting decision)
- **Objective:** working remote access from day one.
- **Technical:** pick a provider from [HOSTING_EVALUATION.md](HOSTING_EVALUATION.md) (a new ADR); `compose.prod.yaml`; Caddy with automatic HTTPS; GitHub Actions deploy over SSH; staging secrets.
- **Acceptance:** register, log in and create a workspace from a **phone on mobile data** and from another network over HTTPS.
- **Risks:** the decision is blocked until you pick a host. Development continues locally in the meantime.

### Changes made during Phase 4

| Planned | Now | Why |
|---|---|---|
| All columns of `users`, `user_sessions` and `auth_tokens` (M4.1) | Only those in use. `avatar_key`, `locale`, `timezone`, `is_active`, `deleted_at`, `device_label`, `payload` and the other token purposes come with M4.2 | Nothing reads them yet |
| `is_active`, `deleted_at` on users, `device_label`, `payload` (M4.2) | Left out. The new address has its own column, `new_email` | Nothing needs them: accounts are deleted at once, and the web app names devices |
| `DELETE /users/me` (M4.2) | `POST /users/me/delete` | It needs the password, and a `DELETE` with a body is not reliable |
| `GET /auth/me` (M4.1) | `GET /users/me` | One address for reading and changing the profile |
| `POST /invitations/{token}/accept` (M4.3) | `POST /invitations/{id}/accept`, without a token | Only the invited, verified address can accept, so a forwarded email gives no access |
| Valkey cache with a permission epoch (M4.4) | Not built | The role is one primary-key lookup. M5.1 measures page access |
| Property-based tests with Hypothesis (M4.4) | Moved to M5.1 | Role rules have few combinations, and the matrix tests all of them. Inherited page access has many |
| Avatar upload (M4.2) | Moved to M6.5 | It needs file storage. Initials on a color are shown until then |
| Append-only `audit_logs` enforced by the database (M4.1) | Moved to M4.5 | It needs a separate database role, which is set up with the deployment |

**Phase 4 report:** `docs/reports/phase-4-report.pdf`.

---

## Phase 5: Page management

### M5.1 Page hierarchy core (M)
- **Features:** PG-01, 02, 08.
- **DB:** `pages`, `page_permissions` (schema only), `favorites`, `page_visits`.
- **API:** `POST /pages` (client ID), `GET /pages/{id}` (with breadcrumbs), `PATCH /pages/{id}` (title, icon, settings, with If-Match), `GET /workspaces/{id}/pages?parent_id=` (children with has-children flags), `POST /pages/{id}/move` (new parent and position).
- **Technical:** ltree path maintenance; fractional indexing (shared algorithm with matching test vectors in TypeScript and Python); page-ACL evaluation finished in authz.
- **Testing:**
  - Moves: into its own descendant → rejected; across workspaces → rejected; deep trees (depth 1,000).
  - Ordering: concurrent reorders converge.
  - Breadcrumbs come from one query (asserted by counting queries).
- **Acceptance:** NFR-PERF-02 is benchmarked on a seeded 10k-page workspace.

### M5.2 Sidebar tree UI (M)
- **Features:** PG-03.
- **Frontend:** a virtualized tree (TanStack Virtual) with lazy-loaded children; drag and drop with dnd-kit (reorder, nest, keyboard drag); updates that apply before the server confirms, with rollback; tree updates from other sessions refetch on focus for now (live updates come in Phase 9).
- **Testing:** RTL for keyboard navigation (ARIA tree pattern); E2E for drag reorder and nesting persisting after reload.
- **Acceptance:** usable with the keyboard only. No layout shift when expanding.

### M5.3 Trash, archive, duplicate (M)
- **Features:** PG-04, 05, 06.
- **API:** `POST /pages/{id}/archive|unarchive`, `DELETE /pages/{id}` (to trash), `POST /pages/{id}/restore`, `DELETE /pages/{id}/permanent`, `GET /workspaces/{id}/trash`, `POST /pages/{id}/duplicate` (a background job for large subtrees).
- **Testing:** restoring a subtree that has independently trashed descendants; duplicating with and without subpages; permanent delete cascades (documents, files, references); authorization for each operation.
- **Acceptance:** the trash UI with search and restore. A scheduled job empties the trash after the configured retention.

### M5.4 Favorites, recent, icons, breadcrumbs UI (S)
- **Features:** PG-07 (emoji icons; image icons and covers arrive in M6.5), 09, 10.
- **API:** `PUT/DELETE /pages/{id}/favorite`, `POST /favorites/reorder`, `GET /me/recent?workspace_id=`.
- **Acceptance:** favorites are ordered per user and per workspace. Recent pages are throttled (one write per minute per page).

### Changes made during Phase 5

| Planned | Now | Why |
|---|---|---|
| `ltree` path with a GiST index | `uuid[]` with a GIN index ([ADR-0006](adr/0006-page-hierarchy-ltree-fractional-index.md)) | `ltree` failed at about 50 levels. 1,000 are required |
| Fractional indexing in TypeScript and Python | On the server only. The client sends `after_id` | One implementation cannot disagree with itself |
| `PATCH /pages/{id}` with If-Match | Without. Each request changes only the fields it contains | Two people changing the title and the icon do not conflict. Titles become part of the shared document in Phase 6 |
| `cover`, `is_full_width`, `is_locked`, `kind` columns | Come with M6.5 and Phase 7 | Nothing reads them yet |
| Duplicating large pages in the background | At once, up to 2,000 pages | One insert statement is fast enough |
| `POST /favorites/reorder` | `POST /pages/{id}/favorite/move {after_id}` | The same shape as moving a page |
| `GET /me/recent?workspace_id=` | `GET /workspaces/{id}/recent` | Next to the other lists of a workspace |
| Keyboard dragging with dnd-kit | Alt+Shift+arrow keys | Moves in one step, also to lines that are not on the screen |
| RTL tests for keyboard navigation | Unit tests for the logic, and an end-to-end test in a real browser | The list depends on real sizes, which the test DOM does not have |

Guests see a shared page in their sidebar only when it is at the top of the workspace. Since M9.1, pages shared with someone below a page they cannot open are in a "Shared with you" section of the sidebar.

**Phase 5 report:** `docs/reports/phase-5-report.pdf`.

---

## Phase 6: Editor, realtime documents, core files

### M6.1 Collaborative document core (L)
- **Objective:** a production version of the S1 spike.
- **DB:** `documents`, `document_updates`, `document_references`.
- **Technical:**
  - The realtime process: rooms with authz on join and per message, persistence before acknowledgement, Valkey fan-out, room unload.
  - Compaction and derivation tasks (generic Yjs → ProseMirror JSON, references, title mirror).
  - The `/ws/events` channel skeleton.
- **API:** `WS /ws/doc/{page_id}`; `GET /pages/{id}/content` (snapshot JSON for server rendering).
- **Testing:** two-client convergence; an interleaved offline-edit merge; a gateway killed between persist and ack; permission revoked mid-session (the connection drops to read-only); compaction correctness (state equals the merged updates).
- **Acceptance:** no acknowledged update is ever lost in the fault-injection tests.

### M6.2 Blocks and formatting (L)
- **Features:** ED-01, ED-02, ED-03 (nesting), ED-10.
- **Frontend:** TipTap open-source extensions plus custom nodes: callout, toggle, page link, mention, file and video blocks. Code blocks use lowlight with lazy grammars. Tables use the TipTap table extension. Text color and highlight.
- **Testing:** an editor test per node type (create, serialize, render); a contract test asserting the list of node types the editor registers.

### M6.3 Editor interaction (M)
- **Features:** ED-03 (block drag and drop), ED-04, ED-05, ED-06.
- **Frontend:** the slash menu (filterable, keyboard-driven), Markdown input rules, a documented shortcut map, a drag handle, paste handling (HTML sanitized to the schema, Markdown detected, images uploaded through M6.5), Y.UndoManager.
- **Testing:** Playwright for slash insertion, shortcuts, pasting from fixture clipboard payloads, and undo after a collaborator's edit (only your own changes are undone).

### M6.4 Autosave states, offline and recovery (M)
- **Features:** ED-07, ED-08, RA-03, RA-04.
- **Frontend:** the save-status state machine (SYSTEM_ARCHITECTURE §10.3); y-indexeddb; reconnection backoff; the outbox for non-document mutations; the "unsynced changes" recovery banner.
- **Testing:** Playwright `context.setOffline()` (edit offline → reload → still there → go online → synced); server down → "Save failed" → automatic recovery; permission revoked while offline → recovery copy offered.
- **Acceptance:** **zero content loss** across the whole fault-injection suite.

### M6.5 Core files (M)
- **Features:** FL-01, FL-03, FL-06, PG-07 (covers and image icons), image, video and file blocks.
- **DB:** `files`.
- **API:** `POST /files` (presign), `POST /files/{id}/complete`, `GET /files/{id}` (metadata), `GET /files/{id}/content` (302), `DELETE /files/{id}`.
- **Technical:** an S3 storage adapter (aioboto3) against SeaweedFS locally; multipart for large files; a magic-byte check in the worker.
- **Testing:** an oversized file is rejected; a disguised type is rejected (an .exe renamed to .png); unauthorized download → 403/404; an expired presigned URL.
- **Acceptance:** a 1 GB upload completes with multipart and resumes after a network drop.

### M6.6 Page history (M)
- **Features:** PG-11.
- **DB:** `page_revisions`.
- **API:** `GET /pages/{id}/revisions`, `GET /revisions/{id}` (rendered snapshot), `POST /revisions/{id}/restore`, `POST /pages/{id}/revisions` (named).
- **Testing:** restoring while another user is connected (both converge); the retention-thinning job.

### M6.7 Long-document performance pass (M)
- **Objective:** meet NFR-PERF-03 in the full editor with the techniques in SYSTEM_ARCHITECTURE §5.4 and the binding patch from Spike S1 (also offered to TipTap).
- **Testing:** an automated performance test on the 5k and 20k-block fixtures in CI (trend tracking; it fails on a large regression).
- **Acceptance:** targets met, or measured limits and mitigations documented and approved.

### Changes made during Phase 6

| Planned | Now | Why |
|---|---|---|
| The `y-websocket` provider in the browser | Our own small client (`features/editor/connection.ts`) for the same protocol | It needs the three added messages: stored, access and ping |
| "Saved" from the provider's sync state | From the number of stored messages the server acknowledges | Only an acknowledgement means the edit is in the database |
| `/ws/events` channel skeleton | Phase 9 | Nothing sends events before collaboration features exist |
| Columns such as `workspace_id`, `state_vector`, `compacted_through` on `documents`, `user_id` on `document_updates`, `kind` on `document_references` | Left out | Nothing reads them. They can be derived or added when needed |
| An outbox for non-document changes | Title, icon and similar changes wait in memory and are sent again; the document itself is stored in IndexedDB | A reload while offline needs the app shell offline too, which is a PWA feature (Phase 11) |
| TipTap's binding unchanged | A patch to `@tiptap/y-tiptap` (`patches/`) that finds the edited block directly | Spike S1: typing at 5k blocks took 34–42 ms without it |
| Unlimited undo | Undo covers one's own edits of the session; two fuzz seeds (169 and 472) show that undoing very long histories with tables can differ from what was typed | A known limit of the Yjs undo manager. Recorded, not hidden |
| Magic-byte check in a worker | When the upload is completed, from the first 4 KB in the storage | The client learns at once that a file was refused, and no file is visible before it is checked |
| `status`, `width`, `height`, `checksum_sha256`, `has_preview` on `files` | `content_type` is NULL until complete; the rest comes with previews in Phase 8 | Nothing reads them yet |
| aioboto3 | aiobotocore, which aioboto3 wraps | The smaller library is enough |
| Avatars uploaded straight to storage | Through the API, cropped by the browser to a 256 px JPEG of at most 512 KB | Small enough to check and store in one request |
| Pasted pictures as data URIs | Pictures that are files are uploaded; data URIs in pasted HTML are left out | They can be megabytes inside a document |
| `page_revisions.kind`, `content_hash` | `name` (NULL = automatic) and `state_vector` | The vector tells whether the content changed, which a hash of the bytes cannot |
| A performance test at 5k and 20k blocks | At 2k, 5k and 20k blocks, failing at four times the target, and never below 100 ms, after ten warm-up key presses | CI runs the development build on shared machines. The medians are attached to each run |

Files are not copied when a page moves to another workspace; they stay readable through the reference. Somebody who knows a file's ID and can see a page that refers to it can open the file: the ID is random and only appears in pages one can see.

**Phase 6 report:** `docs/reports/phase-6-report.pdf`.

---

## Phase 7: Databases

### M7.1 Schema, properties, table view (L)
- **Features:** DB-01, DB-02 (text, number, select, multi-select, date, checkbox, URL, email, person), DB-07, DB-08.
- **DB:** `database_properties`, `property_options`, `row_values`, `row_value_options`, `row_value_people`, `database_views`.
- **API:** `/databases/{id}/properties` CRUD; `/databases/{id}/rows` (create, list); `PATCH /rows/{id}/values` (per cell, If-Match); `/databases/{id}/views` CRUD.
- **Frontend:** TanStack Table with virtual rows and columns; a cell editor per type; property menus; an inline database block in the editor.
- **Testing:** value validation per type; a type change converts values (number to text and back); cell conflict → 412 handling.

### M7.2 Query engine (L)
- **Features:** DB-04, DB-05, DB-06.
- **Technical:** the filter-tree → SQLAlchemy compiler; keyset pagination over multi-column sorts; group-by; search within the database; per-view column width, order and visibility.
- **Testing:** compiler unit tests for every operator and type; Hypothesis tests checking that SQL results match an in-memory evaluator; NFR-PERF-06 on a 100k-row seed (`EXPLAIN` plans saved).

### M7.3 Board, list, gallery, calendar views (L)
- **Features:** DB-03.
- **Frontend:** board (dnd-kit columns, paginated per group), list, gallery (card covers from files), calendar (month and week views; dragging changes dates).
- **Testing:** E2E for each view: create, edit, drag.

### M7.4 Relations, rollups, formulas (XL)
- **Features:** DB-02 (relation, rollup, formula).
- **DB:** `row_relations`.
- **Technical:** two-way relations; rollup functions (count, sum, avg, min, max, show original, percent checked, and so on); the formula language (grammar documented, recursive-descent parser, type checker, evaluator with budgets); a dependency graph with cycle detection; recompute tasks.
- **Testing:** fuzzing the formula parser; malicious-input budget tests; recomputation fan-out tests; correctness tables per function.
- **Risks:** scope. The formula function set will be **frozen in a spec document** before implementation.

**Phase 7 report.**

### Changes made during Phase 7

| Planned | Now | Why |
|---|---|---|
| `row_value_options`, `row_value_people`, `row_relations` | One table, `row_value_items`, for every multi-valued property | The three tables had the same shape and the same queries. One table means one code path for filters, groups and copies (ADR-0007, amended) |
| `kind = database_row` | `kind = row` | Shorter, and the parent always is a database |
| `workspace_id`, `version`, `deleted_at` on properties and views; `is_computed` on values | Left out | The database page has the workspace; deleted properties are gone with their values; computed values are known from the property type |
| `PATCH /rows/{id}/values` | `PUT /rows/{id}/values/{property_id}`, one value per request | `If-Match` names the version of one value. Several values are set when a row is created |
| `If-Match` on every value | On single values only | A multi-select or relation is replaced as a whole, so there is nothing to merge |
| Recompute tasks | Computed in the same request for databases of up to 1,000 rows; the task `databases.recompute` for larger ones | People see their result at once in the usual case |
| `now()` in formulas | Left out | A stored result would be wrong a moment later. See [FORMULA_LANGUAGE.md](FORMULA_LANGUAGE.md) |
| Date filters by moment | By UTC day | "Is on 31 January" should match every time of that day |
| TanStack Table | Our own table on TanStack Virtual, with virtual rows and columns | Sorting, filtering and grouping happen on the server, so the table library would only lay out cells. One fewer dependency |
| Hypothesis tests comparing SQL with an in-memory evaluator; `EXPLAIN` plans on 100k rows | Not done yet | To be added with the Phase 11 performance work. Integration tests cover each operator |

---

## Phase 8: Search and files completion

### M8.1 Search (M)
- **Features:** SR-01 to 05, PG-12 (backlinks UI).
- **DB:** `search_chunks`.
- **Technical:** chunking in the derivation task; the permission-filtered query; trigram suggestions; snippets for the top N only.
- **API:** `GET /search?q=&workspace_id=&filters…`, `GET /search/suggest?q=`.
- **Frontend:** a command palette (⌘K) with suggestions, a full results page with filters, highlighting.
- **Testing:** a page the user can't access never appears (matrix test); a 3 MB page is searchable at its end; NFR-PERF-05 on a 1M-chunk seed.

### M8.2 Files completion (M)
- **Features:** FL-02, FL-04, FL-05, FL-07.
- **Technical:** thumbnails (Pillow, WebP), a PDF first-page preview (pypdfium2), video poster frames (optional ffmpeg in the worker image, needs approval if added); reference-based GC; a storage usage view.
- **Testing:** GC never deletes a file referenced from a revision or trashed page; usage stays consistent after concurrent uploads and deletes.

**Phase 8 report.**

### Changes made during Phase 8

| Planned | Now | Why |
|---|---|---|
| `workspace_id` on `search_chunks` | Left out | Every query joins `pages` for the access rules, and the page has the workspace. One fewer value to keep in step when a page moves |
| `GET /search/suggest?q=` | `GET /search/suggest?workspace_id=&q=` | The search box searches the workspace it is opened in. The results page can search every workspace |
| Snippets for the top N | `ts_headline` on the best chunk of each of the results shown (at most 50) | The same thing: no headline is made for a page that is not shown |
| Typo-tolerant search | Typos are forgiven in titles (trigrams). Content matches words and their beginnings | Trigrams on whole pages would make the index many times larger |
| Reference-based GC | Daily, for files a week old that no content, no version, no trashed page and no icon or cover shows. Versions remember their files in `page_revisions.file_ids` | Versions are stored as Yjs updates, which SQL cannot read. Older versions were given every file of their page, to be safe |
| Video poster frames | Not done | They need ffmpeg in the worker image, which was not approved. Videos show their first frame in the browser |
| NFR-PERF-05 on a 1M-chunk seed | Not measured yet | With the Phase 11 performance work |

---

## Phase 9: Collaboration

### M9.1 Sharing and permissions (M)
- **Features:** CO-01, CO-02, CO-03.
- **DB:** `share_links` (+ `page_permissions` in use).
- **API:** `/pages/{id}/permissions` CRUD; `/pages/{id}/share-links` CRUD; `GET /share/{token}` (public resolution).
- **Frontend:** a share dialog (invite a person, access level, link settings); the public `share/[token]` route rendered on the server.
- **Testing:** inheritance, boundaries and overrides across deep trees; link expiry and revocation; a public page leaks no private subpages.

### M9.2 Comments, mentions, notifications (M)
- **Features:** CO-06, CO-07, CO-08.
- **DB:** `comment_threads`, `comments`, `notifications`.
- **API:** threads and comments CRUD, resolve and reopen; `/notifications` (list, mark read).
- **Frontend:** the comment mark and side panel, mention autocomplete, a notification inbox, live updates over `/ws/events`.
- **Testing:** an inline thread anchor survives concurrent edits; a mention notifies only users who can access the page.

### M9.3 Presence and live workspace updates (M)
- **Features:** CO-04 (polish), CO-05.
- **Frontend:** avatars and cursors from awareness, live sidebar and title updates, a conflict dialog for 412 on structured data.
- **Testing:** multi-context Playwright (3 users): cursors, presence leaving on disconnect, tree moves propagating.

**Phase 9 report.**

### Changes made during Phase 9

| Planned | Now | Why |
|---|---|---|
| `access_level` and `requires_login` on `share_links`: links that give comment or edit rights after signing in | Links are read-only and need no account | CO-01 asks for members-only and public links. A members-only link is the page's own address ("Copy link"). Edit links for people outside the workspace would need the token in every access check, the realtime connection included. They can come back as a later feature |
| Public pages rendered on the server | Rendered in the browser from the public API, with the editor's own schema, read-only | The same nodes and styles as in the app, and the API keeps the only access rule. The page is marked `noindex` |
| Databases on public pages | A note that the rows are in the app | Showing rows would need the query engine without a session |
| `notifications` with only `payload` | `page_id` and `actor_id` columns too | The inbox can hide what the user may no longer open in the same query, and a page that is deleted takes its notifications with it |
| Comments on text by anyone who can comment | Threads on text need edit access, page comments need comment access | The `comment` mark is part of the content, which only editors may change. People who can comment write on the page as a whole |
| An inbox for all workspaces | One inbox per workspace, in its sidebar | Matches the sidebar, which is per workspace, and keeps each query on one workspace |
| Email notifications (CO-08) | Not built yet | In-app notifications came first. Email digests come with the notification settings |
| Presence through a separate store | Awareness passes through the gateway and is not stored | Somebody new learns who is there from the others, who send their state again. Nothing to clean up after a crash |

---

## Phase 10: Export and import

### M10.1 Markdown, HTML, JSON and PDF export (L)
- **Features:** EX-01, EX-02, EX-07.
- **DB:** `jobs`.
- **API:** `POST /pages/{id}/exports {format, include_subpages}`, `GET /jobs/{id}`, download via the result file.
- **Technical:** renderers per node type (covered by the contract test); WeasyPrint print CSS (cover, table of contents, page numbers, Pygments); ZIP bundles with assets.
- **Testing:** golden-file tests on the fixture corpus; a 20k-block export within its memory and time limits; a failed job shows its error.

### M10.2 DOCX export (M)
- **Features:** EX-03.
- **Testing:** structural checks (headings, lists, tables, images, code) with python-docx reading the result back.

### M10.3 Imports (L)
- **Features:** EX-04, 05, 06.
- **Testing:** round trips (export Markdown → import Markdown is equivalent); malicious HTML is sanitized; DOCX fixtures from Word and LibreOffice; a PDF best-effort report.

**Phase 10 report.**

### Changes made during Phase 10

| Planned | Now | Why |
|---|---|---|
| `result_file_id` → `files`, `progress`, a `cancelled` status, `error` as problem details | The result is stored by key (`exports/{id}/result`) with its name, type and size; statuses `queued`, `running`, `done`, `failed`; `error` is a message; `warnings` for imports | Results are not files of a page, so the file rules (usage, previews, cleanup) should not apply. Jobs take seconds, so progress and cancelling would add little |
| nh3 to clean imported HTML | A whitelist reader on the standard library's HTML parser | It builds the editor's nodes directly and keeps nothing else, so there is no HTML left to clean. One dependency fewer |
| pdfplumber for PDF imports | pypdfium2, already used for previews | Same text quality for this use; no new dependency |
| Pygments highlighting in PDFs | Code in a monospace block, without colors | The editor does not color code either |
| Databases in exports | Rows are exported as pages inside the database page, which links to them | A table of values needs the query engine in the worker. Rows as pages keep their content |
| An import creates a page | An import fills a page: the sidebar's Import makes a new page, the page menu's Import uses the open one | One path for both, with the usual upload and access rules. The previous content stays in the page history |
| Golden-file tests on a fixture corpus; a 20k-block export test | A contract test that every renderer handles every node and mark of the editor (checked against the editor's schema), round trips, sanitizing tests and integration tests through the worker code | Catches a new node type in either place. A load test belongs to Phase 11 |

---

## Phase 11: Performance and security hardening

| Milestone | Scope | Acceptance |
|---|---|---|
| M11.1 Performance (M) | Profiling (py-spy, React Profiler, Lighthouse CI); `EXPLAIN ANALYZE` review of every key query; Locust load test (API + WebSocket); bundle analysis | All NFR-PERF targets met or deviations documented |
| M11.2 Security (M) | Review against OWASP ASVS L2; ZAP baseline scan; dependency audit; CSP tightening; secrets scan; permission-matrix completeness | No high or critical findings open |
| M11.3 Accessibility and devices (M) | axe-core in Playwright; screen-reader passes; Playwright on Chromium, Firefox and WebKit; mobile viewports | WCAG 2.2 AA checks pass; works on iOS Safari and Android Chrome |

### Changes made during Phase 11

| Planned | Now | Why |
|---|---|---|
| `EXPLAIN ANALYZE` review of every key query | A test that explains every query of the main screens with sequential scans off, plus scale tests at 10k pages, 1M search chunks and 100k rows in their own CI job | Runs on every pull request, so a missing index is caught when it is introduced, not in a later review |
| Locust load test (API + WebSocket), Lighthouse CI, py-spy, bundle analysis | A Locust script for the API; results, the WebSocket script, Lighthouse and bundle sizes move to Phase 12 | They need the production build on a real server; CI's numbers would mislead ([PERFORMANCE](PERFORMANCE.md)) |
| Screen-reader passes | axe-core (WCAG 2.2 AA) on every main screen and dialog, in both themes; a pass with NVDA and VoiceOver is part of the go-live checks (M12.3) | Needs a person; automated checks catch most structural problems |
| Playwright on Chromium, Firefox and WebKit | Chromium and a phone on every pull request; Firefox, WebKit and an iPhone every night | The other engines double the e2e time of each pull request |
| Malware scanning of uploads (SECURITY_GUIDE) | Moved to Phase 12 as an optional ClamAV service | ClamAV needs about 1 GB of memory. Files are never run or shown as HTML |
| — | Leaked passwords are refused (Pwned Passwords) | Listed as optional in the architecture; cheap, and ASVS Level 2 asks for it |

**Phase 11 report:** `docs/reports/phase-11-report.pdf`.

---

## Phase 12: Production deployment

| Milestone | Scope | Acceptance |
|---|---|---|
| M12.1 Production infrastructure and CD (M) | Production Compose; host hardening (firewall, SSH keys, unattended upgrades); GHCR images by SHA; deploy job with a migration step; rollback procedure | Zero-downtime deploy of a migration-bearing release on staging |
| M12.2 Backups and monitoring (M) | WAL-G point-in-time recovery; nightly dumps to a second provider; file sync; restore-drill workflow; GlitchTip; uptime probe; log rotation; alerts | A restore drill passes; an alert fires when the API is stopped |
| M12.3 Go-live verification (S) | DEPLOYMENT_GUIDE completed; tests from an external network, mobile data, a second device; the full E2E suite against production (with a test account) | All checks are documented in the final report |

**Final report:** `docs/reports/phase-12-report.pdf`.

### Changes made during Phase 12

| Planned | Now | Why |
|---|---|---|
| Zero-downtime deploy | One container of each service, restarted in place; Caddy holds and retries requests for up to 30 s, and the editor reconnects | Two copies of every service with a switch between them would need about twice the memory on a 4 GB server; a pause of a few seconds loses no request or edit |
| GHCR images by SHA | As planned, plus a Trivy scan that stops the release on a high or critical vulnerability with a fix | The open item from the Phase 11 review |
| A staging server (M4.5) first | The same files run staging and production; both wait for a server to be chosen | No host is chosen yet (ADR-0017). Nothing in the files is specific to a provider |
| GlitchTip | Optional error reports to GlitchTip or Sentry, through one setting | Either service works with the same SDK; hosting GlitchTip on the same server would need about 1 GB more |
| Alerts | GitHub's failure emails (deploy, uptime, restore drill) and a backup ping; an outside uptime monitor is recommended | Works without another service; GitHub's scheduled runs can start late, so the guide adds an outside monitor |
| Malware scanning (from Phase 11) | Documented as an optional ClamAV service, not included | About 1 GB of memory; files are never run or shown as HTML |
| — | The app runs as a database role that can only add to `audit_logs` | The open item from M4.5 and the Phase 11 review |

---

## Documentation produced along the way

| Document | First created | Updated |
|---|---|---|
| README, CHANGELOG, PROJECT_STATUS, ARCHITECTURE_DECISIONS | Phase 0–2 | Every milestone |
| SYSTEM_ARCHITECTURE, DATABASE_SCHEMA, HOSTING_EVALUATION, REQUIREMENTS, ROADMAP | Phase 0–2 | When a design changes |
| DEVELOPMENT_GUIDE, TESTING_GUIDE | Phase 3 | Every phase |
| API_DOCUMENTATION (generated + narrative) | Phase 3 | Every API change |
| SECURITY_GUIDE | Phase 4 | Phases 4, 9, 11 |
| SECURITY_REVIEW, PERFORMANCE | Phase 11 | Phase 12 |
| DEPLOYMENT_GUIDE | Phase 4 (staging) | Phase 12 |
| BRAND_IDENTITY | After the name is approved | — |
