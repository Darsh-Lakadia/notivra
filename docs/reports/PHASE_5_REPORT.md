# Phase 5 report: pages

2026-12-20. Milestones M5.1 to M5.4 are complete.

## What works now

| Area | Features |
|---|---|
| Pages | Create, title, emoji icon, breadcrumbs, pages inside pages without a limit |
| Sidebar | A tree with drag and drop. It can be used with the keyboard only |
| Order | Reorder, nest, or pick a target with "Move to…" |
| Trash | Deleted pages can be found and restored for 30 days, or deleted for good |
| Archive | Takes a page out of the sidebar without deleting it |
| Shortcuts | Favorites in your own order, and recently opened pages on the home page |
| Copies | Duplicate a page with everything in it |

## How it is protected

- Access is decided on the server for every page: by role, by what was shared, and by pages that do not inherit.
- The rule exists twice, in Python for single pages and in SQL for lists. A test compares both on random trees.
- Moving a page to where other people can see it needs full access.
- A page without access gives the same answer as a page that does not exist.
- Access ends with the membership in the workspace, and does not come back with a new invitation.

## Test results

| Suite | Result |
|---|---|
| API, on real PostgreSQL and Valkey | 361 passed |
| Web components and logic | 71 passed |
| End to end, in a browser on the whole stack | 17 passed |
| Types, lint, import rules | Clean |

## Speed

| Measured | Result | Target |
|---|---|---|
| One sidebar level, workspace with 20,000 pages | 4 to 12 ms median, 80 ms at most | 100 ms |
| Lines in the document with 1,500 pages at the top | About 30 | |
| Deepest tree tested: read, move, delete, restore | 1,000 levels | 1,000 |

The first row is the time of the database queries, measured on the development machine.

## Problems found while testing

| Problem | Fix |
|---|---|
| The planned column type for paths (`ltree`) failed at about 50 levels | Paths are arrays of IDs. See ADR-0006 |
| The SQL version of the access rule hid every page from members | Corrected. The comparison test found it |
| A page dropped on a closed page could be missing until the next refresh | Lists that are loading during a change are loaded again |
| A new icon could disappear after a quick rename of a workspace (from Phase 4) | Changes are sent one after another |

## Differences from the plan

They are listed with reasons in the roadmap, under "Changes made during Phase 5".

## Still open

| Item | Comes with |
|---|---|
| Content in pages | Phase 6 |
| Image icons and covers | M6.5 |
| A "Shared" section for guests, and sharing itself | Phase 9 |
| Changes by other people appearing live in the sidebar | Phase 9 |
