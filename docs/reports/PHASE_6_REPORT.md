# Phase 6 report: editor, realtime documents and files

2026-12-31. Milestones M6.1 to M6.7 are complete. Merged in pull request #5 after all seven CI checks passed.

## What works now

| Area | Features |
|---|---|
| Blocks | Headings, lists, to-dos, toggles, callouts, quotes, code with highlighting, tables, dividers, page links and mentions |
| Writing | Slash menu, Markdown shortcuts and paste, text color and highlight, a block handle to drag and turn blocks into others, undo of one's own edits |
| Together | Several people write in a page at once. "Saved" appears only after the server has stored the edit |
| Offline | Changes stay on the device and are sent when the connection is back. Changes that could not be saved can be rescued |
| Files | Images, videos and files by slash menu, drop or paste; resize, align, caption, full-size view, download. Large uploads resume after a network drop |
| Pages | Covers (gradients or images, repositioned by dragging), image icons, full width, locking |
| Account | Profile pictures |
| History | Versions are kept while people write, thinned out over time, can be named, viewed and restored |
| Long pages | Blocks off the screen are not drawn, so typing stays quick in long pages |

## How it is protected

- Every realtime connection checks the page access, and is closed when the access ends.
- File types are checked from the first bytes of the stored file, not from the name or the browser's claim. A file that pretends to be an image is refused.
- Files are served through short-lived signed addresses, with the type and name set by the server.
- A locked page refuses edits from every client, including the realtime connection.

## Test results

From the last CI run of pull request #5, on the whole stack in Docker:

| Suite | Result |
|---|---|
| API, on real PostgreSQL, Valkey and S3 storage | 503 passed |
| Web components and logic | 268 passed |
| End to end, in a browser on the whole stack | 32 passed |
| Types, lint, import rules, dependency audit, image builds | Clean |

## Speed

The typing test measures the time from a key press until the next frame, at 2,000, 5,000 and 20,000 blocks. The targets are 16, 50 and 150 ms on a mid-range laptop. CI runs the development build on shared machines, so the test fails only at four times the target, and the medians are attached to each run's report to follow the trend. All three pass. A measurement with the production build on a laptop is still to be done.

## Problems found while testing

| Problem | Fix |
|---|---|
| Saving a named version answered 500 | The version gets its ID before it is returned |
| Thinning out old versions failed in SQL | The intervals are passed as durations, not text |
| The realtime process reported itself unready | It does not use the file storage, so it no longer checks it |
| Four moderate advisories in a dependency of the UI generator | Patched versions pinned |
| Browser tests typed before the title had focus, and used a broken test image | Fixed in the tests |

## Changes from the plan

See "Changes made during Phase 6" in the roadmap. The main ones: an own small realtime client for the same protocol, a patch to TipTap's Yjs binding for long documents, and file checks when the upload completes instead of in a worker.

## Open points

- One web unit test run failed once with "document is not defined" after the tests had finished, and passed when run again. Something schedules work after a test ends. To be found and fixed.
- Undo of very long histories with tables can differ from what was typed (a known limit of the Yjs undo manager).
- Reloading while offline needs the app to work offline, which comes with the PWA in Phase 11.
