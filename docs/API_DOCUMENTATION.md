# API documentation

The reference is generated from the code: http://localhost:8000/api/docs while the stack runs, or [`apps/api/openapi.json`](../apps/api/openapi.json). This page explains the conventions ([ADR-0015](adr/0015-rest-api-conventions-generated-client.md)).

## Endpoints so far

| Endpoint | Purpose |
|---|---|
| `GET /api/healthz` | The process runs. Checks no dependencies |
| `GET /api/readyz` | PostgreSQL and Valkey answer. `503` if one doesn't |
| `POST /api/v1/auth/register` | Create an account and send the verification email. Always `202` |
| `POST /api/v1/auth/verify-email` | Verify the address with the token from the email |
| `POST /api/v1/auth/resend-verification` | Send the email again. Always `202` |
| `POST /api/v1/auth/login` | Start a session: sets the `sid` and `csrf` cookies |
| `POST /api/v1/auth/logout` | End the session |
| `POST /api/v1/auth/forgot-password`, `/reset-password` | Send a reset link (always `202`), and use it |
| `POST /api/v1/auth/confirm-email-change` | Use the link sent to a new address |
| `GET`, `DELETE /api/v1/auth/sessions` | List the devices; log out all others |
| `DELETE /api/v1/auth/sessions/{id}` | Log out one device |
| `GET`, `PATCH /api/v1/users/me` | The signed-in user: name, date format, time zone |
| `POST /api/v1/users/me/password`, `/email`, `/delete` | Change the password or address, or delete the account. All need the password |
| `GET`, `POST /api/v1/workspaces` | The user's workspaces, last opened first. `?deleted=true` lists those that can be restored |
| `GET`, `PATCH`, `DELETE /api/v1/workspaces/{id}` | One workspace and its settings |
| `POST /api/v1/workspaces/{id}/restore`, `/open` | Restore it; remember it as the last one used |
| `/api/v1/workspaces/{id}/members` | List, change a role, remove. Giving someone the role `owner` transfers the workspace. Removing yourself is leaving |
| `/api/v1/workspaces/{id}/invitations` | List, invite, withdraw |
| `GET /api/v1/invitations`, `POST …/{id}/accept`, `/decline` | Invitations to the signed-in user's address |
| `GET /api/v1/workspaces/{id}/pages` | One level of the page tree. `?parent_id=` for the pages in a page |
| `GET /api/v1/workspaces/{id}/favorites`, `/recent`, `/trash`, `/archive` | The other lists of pages. The last two can be searched with `?q=` |
| `POST /api/v1/pages` | Add a page. The client chooses the ID, so the request can be repeated |
| `GET`, `PATCH /api/v1/pages/{id}` | A page with its breadcrumbs and the user's access; change the title or icon |
| `POST /api/v1/pages/{id}/move`, `GET …/move-targets` | Change the place; find pages to move it into |
| `POST /api/v1/pages/{id}/duplicate`, `/archive`, `/unarchive` | With or without the pages inside; leave the sidebar and come back |
| `DELETE /api/v1/pages/{id}`, `POST …/restore`, `DELETE …/permanent` | To the trash, back, or gone for good |
| `PUT`, `DELETE /api/v1/pages/{id}/favorite`, `POST …/favorite/move` | The user's own list |
| `POST /api/v1/pages/{id}/visit` | Remember that the user opened the page |
| `GET /api/v1/workspaces/{id}/page-search` | Pages by title, for links and the page picker. Members can be searched with `?q=` on the member list |
| `GET /api/v1/pages/{id}/content` | The content as ProseMirror JSON, for readers without Yjs. `null` until somebody opened the page |
| `GET`, `POST /api/v1/pages/{id}/revisions` | Earlier versions, the latest first; keep the content under a name |
| `GET /api/v1/revisions/{id}`, `POST …/restore` | One version with its content; bring it back. The content from before is kept as a version too |
| `POST /api/v1/files` | Start an upload. The client chooses the ID: calling it again resumes and returns the parts already received |
| `POST /api/v1/files/{id}/parts`, `/complete` | Sign more parts of a large upload; finish it. The type is checked from the first bytes |
| `GET`, `DELETE /api/v1/files/{id}` | The file's details; delete it |
| `GET /api/v1/files/{id}/content` | A `302` to a short-lived address in the storage. `?download=true` asks the browser to save it |
| `GET /api/v1/files/{id}/preview` | A `302` to a WebP picture of an image, or of the first page of a PDF, at most 1600 px wide. Made by a worker after the upload: `has_preview` on the file says when it is there. `404` until then |
| `GET /api/v1/workspaces/{id}/storage` | What the files take up, by kind, and the 20 largest. Owners and admins only |
| `GET /api/v1/search?q=` | Pages by the words in their title and content, the best first, at most 50 (`limit`). Each word matches as a prefix, accents and case are ignored. `snippet` has the words around the matches, each match between U+E000 and U+E001. Filters: `workspace_id` (left out: every workspace of the user), `kind` (`page` or `database`), `created_by`, `edited_by`, `edited_after`, `edited_before`, `include_archived`, and `sort=edited` for the latest first. Pages the user cannot open are never found |
| `GET /api/v1/search/suggest?workspace_id=&q=` | Up to 8 titles that look like what is typed, typos forgiven, for the search box |
| `GET /api/v1/pages/{id}/backlinks` | Pages whose content links to or mentions this one, as far as the user may see them |
| `GET /api/v1/workspaces/{id}/shared` | Pages shared with the user themself whose parent they cannot open, so the tree does not show them. At most 100, by title. Empty for owners and admins |
| `GET /api/v1/pages/{id}/sharing` | Who can open the page: `entries` (a person, or `user: null` for every member), each with `inherited_from` when it comes from a page above. `restricted_by` is the nearest page above, or this one, that stops inheriting. `links` only for people with full access. Members |
| `PUT /api/v1/pages/{id}/permissions` | Gives `user_id` (or every member, with `null`) an access level on the page and the pages below. Only people in the workspace, and never full access for guests (`422 guest_full_access`). Full access |
| `DELETE /api/v1/pages/{id}/permissions/{permission_id}` | Takes it away again. Full access |
| `PUT /api/v1/pages/{id}/inheritance` | `inherit_permissions: false` stops access from the pages above. Whoever does it keeps full access. Full access |
| `POST /api/v1/pages/{id}/share-links` | A link that anyone can read the page with, without an account. `include_subpages` (default true), `expires_at`. The `token` is in this answer only: the server keeps a hash. At most 20 working links a page. Full access |
| `DELETE /api/v1/share-links/{id}` | The link stops working. Full access on its page |
| `GET /api/v1/share/{token}` | No session. The page, its content as ProseMirror JSON, its subpages and the linked pages the link shows. `404` for a link that is unknown, stopped or expired, and for a page in the trash or archived. 300 a minute and 5000 an hour from one address |
| `GET /api/v1/share/{token}/pages/{id}` | A page below, only if the link includes subpages and no page between stops inheriting. Rows of databases are not shown |
| `GET /api/v1/share/{token}/files/{id}` | A `302` to a file that a page the link shows uses |
| `PUT`, `DELETE /api/v1/users/me/avatar` | Set the profile picture (a 256 px JPEG in the body, at most 512 KB), or remove it |
| `GET /api/v1/users/{id}/avatar/{avatar_id}` | A `302` to the picture. The address changes with the picture, so it is cached for 12 hours |
| `POST /api/v1/pages` with `"kind": "database"` | Add a database: a page with a title property, a Tags property and a table view |
| `GET /api/v1/databases/{id}` | Properties (with options, result types and formula problems) and views |
| `POST /api/v1/databases/{id}/properties`, `PATCH`, `DELETE /api/v1/properties/{id}` | Add, change or delete a property. A new type converts the values. `paired_name` makes a relation two-way |
| `POST /api/v1/databases/{id}/views`, `PATCH`, `DELETE /api/v1/views/{id}` | Views and their filters, sorts, groups and columns. The last view cannot be deleted (`409 last_view`) |
| `POST /api/v1/databases/{id}/query` | Rows, filtered, sorted and searched, 50 at a time with `next_cursor`. `group` gives one board column |
| `POST /api/v1/databases/{id}/groups` | How many rows each option, person or checkbox state has |
| `POST /api/v1/databases/{id}/rows`, `GET /api/v1/rows/{id}` | Add a row with values (the client chooses the ID); one row. Rows are pages: move, delete and restore them through `/pages` |
| `PUT /api/v1/rows/{id}/values/{property_id}` | Set one value. With `If-Match: <version>`, a value somebody else changed gives `412 value_changed` |
| `GET /api/v1/pages/{id}/comments` | The threads of the page, open and resolved (`status` to choose one), each with its comments, the oldest first. At most 500. Anyone who can open the page |
| `POST /api/v1/pages/{id}/comments` | Start a thread. The client chooses the `id`, which the `comment` mark in the text carries for a thread on a part of it (`is_inline`, with the `quote`). `409 thread_exists` for an ID in use. Can comment |
| `POST /api/v1/comment-threads/{id}/comments` | Reply. A resolved thread opens again. The others in the thread, and whoever started it, are notified. Can comment |
| `POST /api/v1/comment-threads/{id}/resolve`, `/reopen` | Can comment |
| `DELETE /api/v1/comment-threads/{id}` | The thread and its comments. Whoever started it, or full access |
| `PATCH /api/v1/comments/{id}` | Change a comment. Its author only. People mentioned for the first time are notified |
| `DELETE /api/v1/comments/{id}` | Its author, or full access. Answers with the thread, or `null` when it was the last comment, which deletes the thread |
| `GET /api/v1/workspaces/{id}/notifications` | The user's notifications in the workspace, the latest first, 50 at a time with `next_cursor`. `unread=true` for unread ones only. Notifications about pages the user can no longer open are left out |
| `GET /api/v1/workspaces/{id}/notifications/unread-count` | `{"count": n}` |
| `POST /api/v1/workspaces/{id}/notifications/read`, `POST …/notifications/{nid}/read` | Mark all, or one, as read. `204` |
| `POST /api/v1/pages/{id}/exports` | `202` with a job. `format` is `pdf`, `docx`, `markdown`, `html` or `json`; `include_subpages` adds the pages inside, as far as the user can open them. Markdown and HTML with files or subpages come as a ZIP. At most 500 pages and 500 MB of files. Anyone who can open the page |
| `POST /api/v1/pages/{id}/imports` | `202` with a job. `file_id`: a Markdown, HTML, Word (`.docx`) or PDF file uploaded to the page, at most 50 MB. It replaces the title and content; the previous content is kept as a version. Pictures inside the file become files of the page. `422 unsupported_format`, `409 not_a_document` for databases. Can edit |
| `GET /api/v1/jobs/{id}` | The export or import: `status` (`queued`, `running`, `done`, `failed`), `error`, `warnings`, and for exports `result_name` and `result_size`. Only for whoever started it. At most 3 unfinished jobs a person (`429 too_many_jobs`) |
| `GET /api/v1/jobs/{id}/download` | A `302` to the exported file. Exports are deleted after 7 days. A notification (`export_ready`, `import_done`, with `job_id`) tells the user when a job is done |
| `WS /ws/events` | What changed for the signed-in user, by ID only. See below |
| `WS /ws/doc/{page_id}` | The realtime connection for one page (served by the `realtime` process, port 8001 locally). See below |

## Realtime connection

`/ws/doc/{page_id}` speaks the y-websocket protocol (sync and awareness) with three more message types, described in `apps/api/app/realtime/protocol.py`:

| Type | Meaning |
|---|---|
| `100` ACK | How many messages with edits the server has stored. The editor shows "Saved" only when all of its messages are counted |
| `101` ACCESS | What the person may do. Sent first and whenever it changes, for example when the page is locked or a role changes |
| `102` PING | Sent back as it is, so that the browser notices a dead connection |

The server closes with `4400` (malformed message), `4401` (signed out), `4403` (wrong origin) or `4404` (no such page, or no access): reconnecting does not help after these. After `1012` and `1013` the browser connects again with a growing delay.

Awareness (type `1`) is passed on to the others on the page as it is, and not stored. A browser that sees somebody new sends its own state again, so the newcomer learns who is there. When a socket closes, the server tells the others that its people left.

### Events

`/ws/events` is served by the realtime process too, with the session cookie and the same origin check (`4401` without a session). It sends JSON text messages with IDs only, and the browser loads what it may see through the API:

| `type` | Sent to | Meaning |
|---|---|---|
| `notifications` | The user | New or read notifications in `workspace_id` |
| `comments` | Everyone in `workspace_id` | The comments of `page_id` changed |
| `pages` | Everyone in `workspace_id` | Pages were added, moved, renamed, deleted or restored |

The session and the memberships are checked again every minute. A browser that was disconnected loads its inbox and its sidebar again when it is back.

## Authentication

The session is in the `sid` cookie. Requests that change something also need an `Origin` (or `Referer`) header with the web app's address and, with a session, the value of the `csrf` cookie in `X-CSRF-Token`. The web client does this by itself. The reasons are in the [security guide](SECURITY_GUIDE.md).

## Errors

Every error uses [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) with the content type `application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Unprocessable Entity",
  "status": 422,
  "code": "validation_failed",
  "detail": "The request is invalid.",
  "instance": "/api/v1/pages",
  "request_id": "…",
  "errors": [{ "pointer": "/body/title", "code": "string_too_long", "message": "…" }]
}
```

Clients decide by `code`, never by the text. Rejected values are left out, because they may be passwords.

| Status | Default `code` |
|---|---|
| 401 | `unauthenticated` |
| 403 | `permission_denied` |
| 404 | `not_found` |
| 409 | `conflict` |
| 412 | `version_mismatch` (`If-Match` didn't match) |
| 422 | `validation_failed` |
| 429 | `rate_limited` (`Retry-After` says how many seconds to wait) |

Authentication adds `invalid_credentials` (401), `email_not_verified` (403), `csrf_failed` (403), `invalid_token` (422) and `wrong_password` (403). Workspaces add these `409` codes: `already_member`, `personal_workspace`, `workspace_needs_owner` and `owns_shared_workspace`. Pages add `id_taken`, `page_cycle`, `other_workspace`, `page_in_trash`, `parent_in_trash`, `not_in_trash` and `too_many_pages`.

## Collections

Collections return `{"data": [...], "next_cursor": "…"}`. Pass `next_cursor` back as `?cursor=` for the next page; it is `null` on the last one. `limit` is 50 by default and at most 100, or 500 for a level of the page tree. Cursors are opaque: don't build or store them.

## Web client

`pnpm generate` writes the typed client and TanStack Query helpers to `apps/web/src/lib/api/generated`. Don't edit that folder. CI fails when it is out of date.
