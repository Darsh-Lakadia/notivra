# Requirements Specification

| | |
|---|---|
| Phase | 0: Requirements analysis |
| Status | Approved, 2026-12-16 |
| Product name | Not decided yet. "Notivra" is only a working name (see [NAMING_RESEARCH.md](NAMING_RESEARCH.md)) |
| Audience | Personal project, open source |

---

## 1. Purpose

Build a web-based productivity and knowledge-management platform in the style of Notion. It is a cloud workspace for creating, organizing, searching, editing and sharing pages. The app imposes no limits on how many pages or blocks you have, or how long a page can be. Only the infrastructure limits storage, and storage can be expanded without changing the architecture.

## 2. Stakeholders and context

| Stakeholder | Interest |
|---|---|
| Owner (personal use) | A reliable, private workspace usable from every device |
| Collaborators (invited) | Shared workspaces, real-time co-editing, comments |
| Open-source community | A readable, maintainable, permissively licensed codebase that is easy to self-host |
| Self-hosters | Simple deployment, documented backups, no vendor lock-in |

## 3. Functional requirements

The IDs here are referenced from [ROADMAP.md](ROADMAP.md) and from tests. Priority: **M** = MVP, **V1** = first full release, **F** = future.

### 3.1 Authentication and user management (AUTH)
| ID | Requirement | Priority |
|---|---|---|
| AUTH-01 | Register with email and password | M |
| AUTH-02 | Verify the email address with a single-use, expiring link | M |
| AUTH-03 | Log in and log out. Sessions use secure, httpOnly cookies | M |
| AUTH-04 | Forgot password and password reset with a single-use, expiring token. A reset revokes all other sessions | M |
| AUTH-05 | Sign in on several devices at once. List sessions and devices, and revoke one or all others | M |
| AUTH-06 | Profile: display name, avatar, locale, timezone | M |
| AUTH-07 | Account settings: change email (with re-verification), change password, delete account | M |
| AUTH-08 | Rate limiting and lockout protection on authentication endpoints | M |
| AUTH-09 | Two-factor authentication (TOTP or passkeys) | F |

### 3.2 Workspaces (WS)
| ID | Requirement | Priority |
|---|---|---|
| WS-01 | Create, rename and delete workspaces. Deletion is soft, with a grace period | M |
| WS-02 | Switch between workspaces. The last-used workspace is remembered | M |
| WS-03 | Invite users by email with a role. Accept or decline an invitation | M |
| WS-04 | Roles: Owner, Admin, Member, Guest. Change roles and remove members | M |
| WS-05 | Private (personal) and shared workspaces | M |
| WS-06 | Workspace settings: name, icon, default access for members | M |

### 3.3 Pages (PG)
| ID | Requirement | Priority |
|---|---|---|
| PG-01 | Create, edit, rename and delete pages | M |
| PG-02 | Nested pages with no depth limit in the app | M |
| PG-03 | Reorder and move pages by drag and drop, including into other parents | M |
| PG-04 | Duplicate a page, with or without its subpages | M |
| PG-05 | Archive and unarchive pages | M |
| PG-06 | Trash: delete, restore and permanently delete. Deleting a page takes its whole subtree with it | M |
| PG-07 | Page icon (emoji or image) and cover image | M |
| PG-08 | Breadcrumb navigation | M |
| PG-09 | Favorites, per user and ordered | M |
| PG-10 | Recently visited pages, per user | M |
| PG-11 | Page history: automatic and named revisions, preview, and restore | M |
| PG-12 | Backlinks ("linked from") | V1 |

### 3.4 Editor (ED)
| ID | Requirement | Priority |
|---|---|---|
| ED-01 | Blocks: paragraph, H1–H3, bulleted, numbered and to-do lists, quote, callout, toggle, divider, code block with syntax highlighting, table, image, video, file attachment, link to page | M |
| ED-02 | Inline formatting: bold, italic, underline, strikethrough, inline code, link, text color, highlight | M |
| ED-03 | Nested blocks, and block drag and drop with a handle | M |
| ED-04 | Slash command menu, Markdown shortcuts and keyboard shortcuts | M |
| ED-05 | Undo and redo, scoped to the local user in collaborative sessions | M |
| ED-06 | Copy and paste rich content (HTML, Markdown, plain text, images) | M |
| ED-07 | Autosave with visible states: *Saving*, *Saved*, *Save failed*, *Offline*, *Synchronizing* | M |
| ED-08 | Content survives network failures, tab crashes and reloads, and changes made offline sync later | M |
| ED-09 | Smooth editing of very long documents (see the performance targets in section 4.2) | M |
| ED-10 | @mentions of users and pages, and inline page links | M |

### 3.5 Databases (DB)
| ID | Requirement | Priority |
|---|---|---|
| DB-01 | Create a database, either as a full page or inline in a page | V1 |
| DB-02 | Property types: Text, Number, Select, Multi-select, Date, Checkbox, URL, Email, Person, Relation, Rollup, Formula | V1 |
| DB-03 | Views: Table, Board, List, Gallery, Calendar. Several saved views per database | V1 |
| DB-04 | Sorting, filtering (nested AND/OR) and grouping, all done on the server | V1 |
| DB-05 | Search inside a database, and pagination of large result sets | V1 |
| DB-06 | Column visibility, ordering and resizing, saved per view | V1 |
| DB-07 | Inline cell editing that updates the UI before the server confirms | V1 |
| DB-08 | Each row opens as a full page with its own content | V1 |

### 3.6 Search (SR)
| ID | Requirement | Priority |
|---|---|---|
| SR-01 | Global search across all accessible workspaces, and search within one workspace | M |
| SR-02 | Search by title, with typo-tolerant suggestions as you type | M |
| SR-03 | Full-text search of page content, with highlighted snippets | M |
| SR-04 | Filters: workspace, created or edited by, date range, page or database, include archived | M |
| SR-05 | Results respect permissions | M |

### 3.7 Collaboration and sharing (CO)
| ID | Requirement | Priority |
|---|---|---|
| CO-01 | Share links, private (members only) or public (anyone with the link) | M |
| CO-02 | Access levels: Full access, Can edit, Can comment, Can view | M |
| CO-03 | Page-level permissions inherited down the tree, with overrides | M |
| CO-04 | Real-time co-editing, conflict-free (CRDT) | M |
| CO-05 | Presence: who is viewing a page, with live cursors and selections | M |
| CO-06 | Comments: on a whole page or inline on a text range. Threads, resolve and reopen | M |
| CO-07 | Mentions trigger in-app notifications | M |
| CO-08 | Email notifications for invites and mentions (opt-in) | V1 |

### 3.8 Files and media (FL)
| ID | Requirement | Priority |
|---|---|---|
| FL-01 | Upload images, documents and PDFs, straight to object storage | M |
| FL-02 | Previews: image thumbnails, a PDF first-page preview, video playback | M |
| FL-03 | Download, and delete attachments | M |
| FL-04 | Track which pages reference each file. Garbage-collect files nothing references | M |
| FL-05 | Storage usage per workspace | V1 |
| FL-06 | Size checks and content-type checks on the file's actual bytes (magic numbers) | M |
| FL-07 | Process large files in background jobs | M |

### 3.9 Export and import (EX)
| ID | Requirement | Priority |
|---|---|---|
| EX-01 | Export a page (optionally with subpages) to Markdown, HTML and JSON | M |
| EX-02 | Export to PDF with a professional layout | M |
| EX-03 | Export to DOCX | V1 |
| EX-04 | Import Markdown and HTML | V1 |
| EX-05 | Import DOCX | V1 |
| EX-06 | Import PDF (text and structure, best effort) | V1 |
| EX-07 | Large exports and imports run as background jobs, with progress and a download link | M |

### 3.10 Remote access and sync (RA)
| ID | Requirement | Priority |
|---|---|---|
| RA-01 | Cloud-hosted and reachable over HTTPS from any network | M |
| RA-02 | Responsive UI for desktop, tablet and mobile browsers | M |
| RA-03 | Changes sync across devices in real time | M |
| RA-04 | Offline handling: edit pages you've already opened, show offline state, reconnect automatically with backoff | M |
| RA-05 | A full installable PWA with an offline app shell | F |

## 4. Non-functional requirements

### 4.1 Reliability and data integrity
- **NFR-REL-01:** An edit that has been acknowledged in local storage (IndexedDB) is never lost. It reaches the server once a connection is available.
- **NFR-REL-02:** Concurrent edits never silently overwrite one another. Document text merges through the CRDT. Structured fields use optimistic concurrency and reject conflicting writes.
- **NFR-REL-03:** Backups: RPO ≤ 24 h on the minimal setup and ≤ 5 min with WAL archiving. RTO ≤ 4 h. A restore drill runs monthly.
- **NFR-REL-04:** Availability target of 99.5% for a single-node deployment.

### 4.2 Performance (measured, not assumed)
| ID | Target |
|---|---|
| NFR-PERF-01 | API p95 < 200 ms for single-resource CRUD on 2 vCPU |
| NFR-PERF-02 | Sidebar: each level expands in < 100 ms with 10k+ pages in a workspace |
| NFR-PERF-03 | Editor typing latency: median < 16 ms up to 2k blocks, < 50 ms at 5k blocks (mid-range laptop). Longer documents work, but typing may feel slower. Relaxed on 2026-12-19 after [Spike S1](reports/spike-s1.md) |
| NFR-PERF-04 | Remote edit visible to other clients in < 300 ms within the same region |
| NFR-PERF-05 | Search p95 < 300 ms with about 1M indexed chunks |
| NFR-PERF-06 | Database view: filter and sort over 100k rows, p95 < 300 ms per page of results |
| NFR-PERF-07 | Core Web Vitals: LCP < 2.5 s, INP < 200 ms, CLS < 0.1 |

### 4.3 Security
- **NFR-SEC-01:** Target OWASP ASVS Level 2.
- **NFR-SEC-02:** Every protected resource is authorized on the server. The frontend never enforces authorization on its own.
- **NFR-SEC-03:** Passwords hashed with Argon2id. No secrets in code or git.
- **NFR-SEC-04:** Security-relevant actions are recorded in an audit log.

### 4.4 Scalability and portability
- **NFR-SCL-01:** No limits in the app on pages, blocks, depth or document length. Operational safety limits (request size, upload size, rate limits) are configurable.
- **NFR-SCL-02:** Storage grows by changing configuration, not architecture.
- **NFR-SCL-03:** API and realtime processes are stateless enough to run several instances behind a load balancer.
- **NFR-SCL-04:** Moving to another host only needs a database dump and restore plus environment variables. No proprietary APIs.

### 4.5 Maintainability
- **NFR-MNT-01:** Strict typing in TypeScript (strict mode) and Python (mypy strict).
- **NFR-MNT-02:** Module boundaries are enforced in CI (import-linter and ESLint path restrictions).
- **NFR-MNT-03:** Every feature ships with tests. A bug fix ships with a regression test.

### 4.6 Usability and accessibility
- **NFR-UX-01:** WCAG 2.2 AA. Full keyboard operation of the editor, sidebar and menus.
- **NFR-UX-02:** Light and dark themes. Support for the system reduced-motion setting.

## 5. Constraints

- **Stack:** the stack named in the project brief (Next.js / React / TypeScript / Tailwind / shadcn front end, FastAPI / SQLAlchemy / PostgreSQL / Redis-compatible / Celery back end).
- **Licenses:** free and open-source software is preferred. Because the project is open source, dependencies should be permissively licensed (MIT, BSD or Apache-2.0) where practical, so we stay free to choose the project license later.
- **Budget:** €0 to low-cost hosting. The hosting choice is deferred (see [HOSTING_EVALUATION.md](HOSTING_EVALUATION.md)).

## 6. Assumptions

1. Year one has fewer than about 1k users, mostly one person and small groups of collaborators. The design still scales out.
2. The app runs in the browser only. Native apps are future scope.
3. The UI is in English. Search works for any language (`simple` text configuration, `unaccent`, trigrams).
4. A single production region.
5. A domain name will be bought before production, for HTTPS and email deliverability.

## 7. Risks

Risks are tracked in [SYSTEM_ARCHITECTURE.md §22](SYSTEM_ARCHITECTURE.md#22-risks-and-mitigations).

## 8. Scope summary

| MVP | V1 | Future |
|---|---|---|
| Auth, sessions and devices; workspaces, roles and invites; page tree, trash, favorites, recent pages, breadcrumbs and history; full block editor; offline-safe autosave; real-time co-editing and presence; files; search; share links; comments and mentions; Markdown, HTML, JSON and PDF export | Databases (all views and properties, formulas, relations, rollups); DOCX export; all imports; storage dashboard; backlinks; email notifications | 2FA and passkeys, SSO, templates, public API and webhooks, publish-to-web, external search engine (if measurements justify it), native apps, PWA offline shell, AI features |

## 9. Open decisions

| Decision | Status |
|---|---|
| Product name | Deferred. Code identifiers stay brand-neutral ([ADR-0016](adr/0016-brand-neutral-identifiers.md)) |
| Hosting provider | Deferred ([HOSTING_EVALUATION.md](HOSTING_EVALUATION.md), [ADR-0017](adr/0017-hosting-deferred-portability.md)) |
| Open-source license | Proposed ([ADR-0018](adr/0018-project-license.md)) |
