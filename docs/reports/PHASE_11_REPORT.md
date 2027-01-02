# Phase 11 report: performance, security and accessibility

2027-01-02. Milestones M11.1 to M11.3 are complete. Merged in pull request #10 after all seven required CI checks passed.

## What is better now

| Area | Changes |
|---|---|
| Security | A Content-Security-Policy with a nonce per page; strict headers on every API answer; passwords from data breaches are refused; sign-in forms can no longer put a password in the address |
| Checks in CI | Secrets in the whole history (gitleaks), an OWASP ZAP baseline scan of the running app, a test that fails when a main screen's query has no index, and scale tests with large data in a job of their own |
| Accessibility | axe-core (WCAG 2.2 AA) scans of the public pages, the workspace, a page and its dialogs, in light and dark. Contrast fixed on hover and selection backgrounds and in the dark theme. To-do boxes are 24 px targets |
| Devices and browsers | A phone (Pixel 7) on every pull request; Firefox, WebKit and an iPhone every night |
| Speed | Unsorted database pages read only their own rows; Word exports of long pages are about 40% faster |

The review against OWASP ASVS Level 2, chapter by chapter, is in [SECURITY_REVIEW](../SECURITY_REVIEW.md). Every performance target, how it is measured and its result is in [PERFORMANCE](../PERFORMANCE.md).

## Measured on CI

CI machines are shared and run the development build, so these are upper bounds.

| Target | Result |
|---|---|
| Sidebar with 10,000 pages, < 100 ms | 10 ms at the top, 14 ms for the level with 10,000 pages |
| Search over 1,000,000 chunks, p95 < 300 ms | 30–151 ms; 305 ms for a word in about 8,000 chunks (p95) |
| Database with 100,000 rows, p95 < 300 ms per page | 10–255 ms (p95) |
| An edit visible in another browser, < 300 ms | 332 ms, with both browsers and the stack on one CI machine |

## Test results

From the last CI run of pull request #10:

| Suite | Result |
|---|---|
| API, on real PostgreSQL, Valkey and S3 storage | 844 passed |
| Scale tests (10k pages, 1M chunks, 100k rows) | 3 passed in 3 min 21 s |
| Web components and logic | 280 passed |
| End to end, Chromium and a phone, on the whole stack | 52 passed |
| ZAP baseline scan | 0 failures, 60 rules passed |
| Secrets, licenses, dependency audit, image builds | Clean |

## Problems found

| Problem | Found by | Fix |
|---|---|---|
| A sign-in form sent before the page's script ran used `GET`, putting the email address and password in the address | ZAP | All forms with passwords post; a unit test and a failing ZAP rule keep it so |
| Grey text on hover backgrounds (4.25:1) and white text on dark-theme buttons (4.34:1) were below 4.5:1 | Contrast check before axe | Darker grey; a separate link color for blue text |
| To-do boxes were 16 px targets | axe (target-size) | A 24 px target that draws a 16 px box |
| An unsorted page of a 100,000-row database read and sorted all rows | Scale test | Rows are found through the index of children, with the workspace |
| Word exports of 20,000 blocks took 52 s | Measurement | Styles looked up once; 32 s |
| Searching 1,000,000 chunks for a common word took more than 30 s | Scale test | The test's `ANALYZE` was rolled back, so the planner thought the tables were empty and chose a nested loop. It is committed now: 305 ms. In production, autovacuum keeps the statistics current |
| The settings helper of the e2e tests clicked again when the dialog opened slowly, and then could never find the button | A failing e2e run | It clicks only while the dialog is closed |

## Changes from the plan

See "Changes made during Phase 11" in the roadmap. Load tests, Lighthouse, the WebSocket load test and bundle sizes need the production build on a real server and move to Phase 12. Screen-reader passes and real devices are part of the go-live checks. Malware scanning moves to Phase 12 as an optional service.

## Open points

- No two-factor authentication. It is a later feature (AUTH-09) and the main gap against ASVS Level 2.
- `audit_logs` can still be changed by the app's database role. Phase 12 runs the app as a role that can only add entries.
- Sorting a 100,000-row database by a property looks up one value per row: 255 ms on CI, under the target but with little room. The production server will show whether it needs a join instead.
