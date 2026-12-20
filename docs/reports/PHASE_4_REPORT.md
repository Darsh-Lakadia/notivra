# Phase 4 report: accounts, workspaces and roles

2026-12-20. Milestones M4.1 to M4.4 are complete. M4.5 (staging) waits for a hosting decision.

## What works now

| Area | Features |
|---|---|
| Accounts | Register, verify the email address, log in and out, reset a forgotten password |
| Settings | Name, theme, date format, time zone, password, email address, delete the account |
| Devices | See where you are logged in, log out one device or all others |
| Workspaces | A personal one for everyone, more on request, emoji icon, switcher, delete and restore |
| People | Invite by email, four roles, transfer ownership, remove, leave |
| Design | Notion-like sidebar and settings dialog, light and dark, desktop and phone |

## How it is protected

- Sessions live on the server. Ending one works at once, also on a page that is still open.
- Every endpoint is tested as owner, admin, member, guest, outsider and signed out. A new endpoint without an entry in that table fails the tests.
- Outsiders get the same answer for a workspace they cannot see and for one that does not exist.
- The database guarantees one owner per workspace, also when two changes happen at the same moment.
- Only the invited email address can accept an invitation.

## Test results

| Suite | Result |
|---|---|
| API, on real PostgreSQL and Valkey | 207 passed |
| Web components | 41 passed |
| End to end, in a browser on the whole stack | 12 passed |
| Types, lint, import rules | Clean |

## Problems found while testing

| Problem | Fix |
|---|---|
| Two ownership transfers at the same time ended in a server error | Changes to one workspace's members now run one after another |
| Some pages failed to build because shared hooks were not marked as browser code | Marked, and covered by a production build |
| Two database constraints had a doubled name prefix | Renamed in the migration |
| Linting took over four minutes | Imports are resolved once: now about 30 seconds |

## Differences from the plan

They are listed with reasons in the roadmap, under "Changes made during Phase 4". The main ones: invitations need no secret link, the permission cache is left out until measurements ask for it, and avatar upload comes with file storage.

## Still open

| Item | Needs |
|---|---|
| M4.5: staging, reachable from a phone | A hosting decision |
| A database role that cannot change the audit log | M4.5 |
| A check against common passwords | Phase 11 |
