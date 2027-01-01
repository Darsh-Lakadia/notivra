# Phase 9 report: collaboration

2026-12-31. Milestones M9.1 to M9.3 are complete. Merged in pull request #8 after all seven CI checks passed.

## What works now

| Area | Features |
|---|---|
| Sharing | A Share button on every page. A person, or everyone in the workspace, gets full access, edit, comment or view rights on the page and the pages inside it |
| Only people invited | A page can stop the access that comes from the pages above it. Whoever does it keeps full access |
| Shared with you | Pages shared with a person inside pages they cannot open appear in their sidebar |
| Public links | Anyone with the link can read a page without an account, with or without the pages inside, until a chosen date or until the link is stopped |
| Comments | On selected text, from the formatting toolbar, or on the whole page. Replies, editing, deleting, resolving and reopening. The text of open threads is highlighted, and a click on it opens the thread |
| Mentions | @ a person in a comment or a page, and they are told, if they can open the page |
| Inbox | In the sidebar, with the number of unread notifications: mentions, replies and pages shared with you. Opening one goes to the page and the thread |
| Live updates | The inbox, the comments and the sidebar change as others work, without loading again |
| Presence | The avatars of the others on a page, and their cursors with their names, in the colors of their avatars |
| Conflicts | When two people change the same database value at once, a dialog asks whose change to keep |

## How it is protected

- Public links are read-only and carry a random token that the server keeps only as a hash. They show nothing in the trash or archived, and never a page below one that is for people invited only.
- Notifications reach only people who can open the page, and the inbox hides those about pages a person can no longer open.
- Comment bodies keep only text, simple marks, links to web and mail addresses, line breaks and mentions. Everything else is removed on the server.
- `/ws/events` sends IDs only, and checks the session and the memberships again every minute. The browser loads what changed through the API, with the usual access checks.
- The permission matrix test covers every new endpoint for every role.

## Test results

From the last CI run of pull request #8, on the whole stack in Docker:

| Suite | Result |
|---|---|
| API, on real PostgreSQL, Valkey and S3 storage | 801 passed |
| Web components and logic | 274 passed |
| End to end, in a browser on the whole stack | 43 passed |
| Types, lint, import rules, dependency audit, image builds | Clean |

## Problems found while testing

| Problem | Fix |
|---|---|
| Deleting a thread failed, because the database was asked to keep its comments without a thread | The comments are deleted with the thread |
| Connections that send unsaved pages in the background sent an empty presence when they closed | Only the page that is open takes part in presence |
| A test of mentions did not expect the notification about sharing the page | The test expects both, the latest first |

## Changes from the plan

See "Changes made during Phase 9" in the roadmap. The main ones: public links are read-only and need no account, public pages are drawn in the browser, notifications have their own page and actor columns, there is one inbox per workspace, and presence is passed on by the gateway without being stored.

## Open points

- Email notifications (CO-08) are not built yet. They come with notification settings.
- Comments on a part of the text need edit access, because the mark is part of the content. People who can comment write on the page as a whole.
