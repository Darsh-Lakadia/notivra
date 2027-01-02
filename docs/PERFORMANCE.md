# Performance

How each performance target of the [requirements](REQUIREMENTS.md) (NFR-PERF) is measured, the latest result, and what is still to be measured on real servers. Measured in Phase 11 (2027-01-01).

CI runs on shared machines (GitHub's `ubuntu-24.04`, 4 vCPUs shared with other jobs), with PostgreSQL in a container and the web app's development build. Those numbers are an upper bound: a server has dedicated CPUs and runs the production build. Tests therefore fail only at four times a target, and the measured times go to each job's summary, so that a slow change shows up as a trend.

## Results

| Target | How it is measured | Result on CI | Status |
|---|---|---|---|
| NFR-PERF-01 API p95 < 200 ms for single-resource CRUD on 2 vCPU | Locust (`apps/api/loadtests`) against staging | Not measured: there is no staging server yet (M4.5) | Open, Phase 12 |
| NFR-PERF-02 Sidebar level < 100 ms with 10k+ pages | `test_scale.py`: 10,000 pages inside one page | Top level: 8 ms, the level with 10,000 pages: 12 ms (p95) | Met |
| NFR-PERF-03 Typing: median < 16 ms at 2k blocks, < 50 ms at 5k | `history.spec.ts`: 40 key presses, from the key to the next frame | 83 ms at 2,000 blocks, 124 ms at 5,000, 395 ms at 20,000 (median) | See below |
| NFR-PERF-04 A remote edit visible in < 300 ms | `editor.spec.ts`: an edit in one browser until another browser shows it, median of 10 | 332 ms (median), with both browsers and the whole stack on one CI machine | Near the target; measured again on staging |
| NFR-PERF-05 Search p95 < 300 ms with about 1M chunks | `test_scale.py`: 50,000 pages, 1,000,000 chunks of 40 words | 30 ms for a rare word, 34 ms for two words, 151 ms for titles as one types, 305 ms for a word in about 8,000 chunks (p95) | Met, except the very common word: 305 ms, at the target. Measured again on the production server |
| NFR-PERF-06 Database filter and sort over 100k rows, p95 < 300 ms per page | `test_scale.py`: 100,000 rows with a number and a select | 255 ms sorted by a number, 54 ms filtered and sorted, 10 ms filtered by an option, 49 ms searched by title (p95) | Met |
| NFR-PERF-07 Core Web Vitals (LCP < 2.5 s, INP < 200 ms, CLS < 0.1) | Lighthouse against the production build on staging | Not measured: CI runs the development build, whose numbers say nothing about production | Open, Phase 12 |

**Typing (NFR-PERF-03).** CI machines take 60 to 75 ms to draw any frame, however small the page, so CI cannot show whether 16 ms is met. The test catches pages that get much slower. A measurement with the production build on a mid-range laptop is part of the go-live checks (M12.3).

## Indexes

`test_query_plans.py` calls the main screens (sidebar, favorites, recent pages, inbox, a page, backlinks, comments, search, suggestions, a database and its query) and explains every `SELECT` they send with sequential scans turned off. A large table still read in full has no usable index, and fails the test. All of them use indexes.

One query was found slow by the scale test and fixed: a database's rows were found by `parent_id` alone, so even an unsorted page of results read and sorted all 100,000 rows. With the workspace added, the index of children returns the rows in their order, and a page reads only its own rows.

The scale test's search for a common word first took more than 30 s. This was a fault in the test, not in the app: its `ANALYZE` ran in a transaction that was rolled back, so the planner thought the new rows were not there and chose a nested loop over them. With the statistics committed, the same search takes 305 ms. In production, autovacuum analyzes tables as they grow.

## Exports

Exports run in a worker with a 10-minute limit. A page of 20,000 blocks (headings, paragraphs with bold text, lists), measured on a laptop:

| Format | Time | Size |
|---|---|---|
| Markdown | 0.3 s | 0.9 MB |
| HTML | 0.1 s | 1.3 MB |
| JSON | 0.1 s | 8.7 MB |
| Word | 32 s (52 s before Phase 11) | 0.1 MB |
| PDF | 73 s | 0.7 MB |

Word took 52 s because python-docx looks a style up through all styles each time one is set. The renderer now looks each style up once, and sets only the text properties that apply. Most of the remaining time is python-docx placing each paragraph by scanning the document, which grows with its length; working around it would mean relying on the library's internals.

## Load tests

`apps/api/loadtests/locustfile.py` simulates people who open pages, expand the sidebar, search, query databases, check the inbox and write pages, with the weights of normal use. It needs an account made for it and must run against staging, never production:

```sh
cd apps/api
LOAD_EMAIL=load@example.com LOAD_PASSWORD=... LOAD_WORKSPACE=<id> \
  uv run --group load locust -f loadtests/locustfile.py --host https://staging.example.com
```

The WebSocket side (many editors on one page) is not in the Locust script yet: it needs a Yjs client in Python. pycrdt, which the server uses, can play that role; this is planned with the staging measurements in Phase 12.

## Not done in Phase 11

| Planned | Why not | When |
|---|---|---|
| Load test results (Locust, API and WebSocket) | No staging server | Phase 12 |
| Lighthouse CI and Core Web Vitals | Needs the production build on a real host | Phase 12 |
| Profiling with py-spy and the React Profiler | The scale tests found the slow query directly; profiling is done when a staging measurement misses a target | When needed |
| Bundle analysis | Turbopack builds no longer print sizes per route. Only the workspace screens import the editor; the landing and sign-in pages load none of it | Phase 12, with Lighthouse |
