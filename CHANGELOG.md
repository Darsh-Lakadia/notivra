# Changelog

All notable changes to this project are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project will use [Semantic Versioning](https://semver.org/spec/v2.0.0.html) once releases begin.

## [Unreleased]

### Security
- In production the app runs as a database role that cannot change the schema and can only add to the audit log, never change or delete its entries.
- Release images are scanned for known vulnerabilities before they are deployed.
- Passwords that appeared in data breaches are refused when deployed. Only the first characters of the password's hash leave the server.
- A Content-Security-Policy with a new nonce for every page, and strict security headers on every answer of the API.
- The sign-in and account forms always post, so a password never ends up in the address, even when the form is sent before the page has loaded.
- CI scans the whole history for secrets and runs an OWASP ZAP baseline scan. The review against OWASP ASVS Level 2 is in `docs/SECURITY_REVIEW.md`.

### Added
- Production on one server: a Compose file with Caddy (automatic HTTPS, HTTP/3, maintenance mode), PostgreSQL with WAL-G, Valkey, the API, realtime gateway, worker and scheduler, and the web app. A script prepares a fresh server. See `docs/DEPLOYMENT_GUIDE.md`.
- Releases: after CI passes on `main`, images tagged with the commit are pushed to the GitHub container registry and deployed over SSH. A deploy that does not become healthy is rolled back to the previous release.
- Backups: point-in-time recovery of the database for 7 days, encrypted nightly dumps and a weekly copy of the files at a second provider, and a weekly workflow that restores the latest backup and checks it.
- Monitoring: optional error reports to GlitchTip or Sentry, an uptime check every 15 minutes, and a ping after each backup.
- Export a page as PDF, Word, Markdown, HTML or JSON from its menu, with the pages inside it if wanted. PDFs have a cover and contents when there are several pages. Markdown and HTML with files or pages inside come as a ZIP file. The inbox says when an export is ready, and it can be downloaded for 7 days.
- Import Markdown, HTML, Word and PDF files: from the sidebar as a new page, or into a page from its menu. Pictures in the file come along. What the page said before stays in its history.
- Comments: select text and choose Comment, or comment on the whole page. Threads have replies, can be edited, deleted, resolved and opened again, and their text is highlighted while they are open.
- Mentions: @ a person in a comment or a page, and they are told, if they can open the page.
- An inbox in the sidebar, with the number of unread notifications: mentions, replies to your threads and pages shared with you. Opening one goes to the page and the thread.
- Live updates: the inbox, the comments and the sidebar change as others work, without loading again.
- Who is here: the avatars of the others on a page, and their cursors with their names.
- When two people change the same database value at once, a dialog asks whose change to keep.
- Sharing: a Share button on every page. Give a person or everyone in the workspace full access, edit, comment or view rights, on the page and the pages inside it.
- "Shared with you" in the sidebar: pages shared with you inside pages you cannot open.
- "Only people invited": a page can stop the access that comes from the pages above it.
- Publish to the web: links that anyone can read a page with, without an account, with or without the pages inside, and with an end date if wanted. A link can be stopped at any time. Pages that are only for people invited are never shown.
- Search with Ctrl+K (⌘K on a Mac): recent pages, titles as you type with typos forgiven, and the words of pages with the matches highlighted.
- A search results page with filters: this workspace or all, pages or databases, when and by whom it was edited, archived pages, and the order. The filters are in the address, so a search can be shared.
- Backlinks: a page shows which pages link to or mention it.
- Previews: pictures of images and of the first page of PDFs are made after the upload. PDFs show their first page in the page.
- Storage in the workspace settings, for owners and admins: what the files take up by kind, and the largest files.
- Files that no page, no version and no icon or cover shows any more are deleted after a week.
- Databases: a page that holds rows with properties (text, number, select, multi-select, date, person, checkbox, URL, email, relation, rollup and formula).
- Database views: table, board, list, gallery and calendar (month and week), with filters, sorts, grouping, search and the shown properties chosen per view.
- Drag cards between board columns and rows to another day in the calendar. Resize table columns.
- Relations between databases, shown on both sides if wanted, and rollups that sum, count, average or show the values of related rows.
- Formulas, with the language described in `docs/FORMULA_LANGUAGE.md`. Renaming a property keeps formulas working.
- Changing a property's type converts the values that fit.
- Databases inside a page, from the slash menu, and "New database" on the home page.
- Each row is a page, with its values above its content.
- Block editor in a Notion-like design: headings, lists, to-dos, toggles, callouts, quotes, code with highlighting, tables, dividers, page links and mentions, text color and highlight.
- Slash menu, Markdown shortcuts and paste, a block handle for dragging and turning blocks into others, and undo of one's own edits.
- Several people can write in a page at the same time. "Saved" appears only when the server has stored the edit.
- Writing offline: changes stay on the device and are sent when the connection is back, with a notice to rescue changes that could not be saved.
- Images, videos and files in pages: upload by slash menu, drop or paste, resize, align, caption, view full size and download. Large files are uploaded in parts and resume after a network drop.
- Page covers (gradients or an uploaded image, with repositioning), image icons, full width and locking a page.
- Profile pictures.
- Page history: versions are kept while people write, can be named, looked at and restored.
- Long pages stay quick to type in: blocks off the screen are not drawn.
- The readiness check includes the file storage.
- Pages that can be nested without a limit, with an emoji icon, a title and breadcrumbs.
- Page tree in the sidebar: drag and drop, full keyboard control, and fast with thousands of pages.
- Trash with search and restore for 30 days, archive, duplicate, move to another page, favorites and recent pages.
- Settings for the profile, date format, time zone, theme, password, email address and account deletion.
- Password reset by email, and a list of devices where sessions can be ended.
- Workspaces with a switcher, an emoji icon, settings, members, four roles, invitations by email, ownership transfer and restore after deletion.
- App shell in a Notion-like design: a sidebar that can be hidden (Ctrl+\), and slides over the page on phones.
- Scheduled cleanup of ended sessions, used email links and deleted workspaces.
- Accounts: registration, email verification, login and logout, with rate limits, CSRF protection and an audit log.
- Security guide (`docs/SECURITY_GUIDE.md`) and a script that creates a local account.
- Monorepo tooling: pnpm and uv workspaces, pre-commit hooks, Renovate, license checks.
- Backend foundation: FastAPI app with health checks, RFC 9457 errors, structured logging, async SQLAlchemy, Alembic migrations, cursor pagination and a Celery worker.
- Frontend foundation: Next.js app in strict TypeScript with light and dark themes, a generated API client and a system status page.
- Local environment with Docker Compose and live reload (`pnpm dev`).
- CI pipeline: checks, tests, client drift, licenses, vulnerabilities, images and end-to-end tests.
- Spike S1: realtime gateway and long-document measurements (`docs/reports/spike-s1.md`).
- Development, testing and API guides.
- Requirements specification (`docs/REQUIREMENTS.md`).
- System architecture (`docs/SYSTEM_ARCHITECTURE.md`) with Mermaid diagrams: high level, API flow, authentication, real-time collaboration, autosave state machine, file uploads, export and import, and deployment.
- Proposed database schema with ERD, indexes and query patterns (`docs/DATABASE_SCHEMA.md`).
- Hosting evaluation covering free, paid and usage-based options (`docs/HOSTING_EVALUATION.md`).
- Detailed development roadmap with milestones and acceptance criteria (`docs/ROADMAP.md`).
- Product naming research (`docs/NAMING_RESEARCH.md`).
- Architecture decision records ADR-0001 to ADR-0018 (`docs/adr/`) and their index (`ARCHITECTURE_DECISIONS.md`).
- Project status tracking (`PROJECT_STATUS.md`).
- PDF exports of the architecture and the planning report (`docs/reports/`).

### Fixed
- Changing a workspace's icon and name quickly after each other no longer shows the old icon.
- Grey text is readable on hover and selection backgrounds, and white text on blue buttons in the dark theme (WCAG AA contrast). To-do checkboxes are easier to hit.
- Large databases answer faster: an unsorted page of rows no longer reads every row first.
- Exporting long pages as Word is about 40% faster.

### Changed
- README now describes the approved repository structure and links to the planning documents.
