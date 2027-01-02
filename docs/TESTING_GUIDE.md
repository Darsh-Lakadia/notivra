# Testing guide

| Level | Tools | Location | Command |
|---|---|---|---|
| Web unit and component | Vitest, Testing Library, MSW | next to the code, `*.test.ts(x)` | `pnpm web test` |
| API unit | pytest | `apps/api/tests/unit` | `uv run pytest tests/unit` |
| API integration | pytest, testcontainers | `apps/api/tests/integration` | `uv run pytest` |
| End to end | Playwright, axe-core | `apps/web/tests/e2e` | `pnpm dev`, then `pnpm web test:e2e` |
| Load | Locust | `apps/api/loadtests` | `uv run --group load locust -f loadtests/locustfile.py` |

Run the API commands in `apps/api`. Add `--cov` for coverage. Before the first end-to-end run: `pnpm web exec playwright install chromium`.

## Rules

- **Integration tests use real PostgreSQL and Valkey**, started by testcontainers, so Docker must be running. Databases are not mocked.
- **Web tests mock the network, not our code.** MSW answers the requests, and a request without a handler fails the test.
- **Every bug fix comes with a test that fails without the fix.**
- **Warnings are errors** in pytest. Fix the cause.
- Find elements by role and text, as a user would. Avoid test ids.
- End-to-end tests cover whole user journeys. Details belong in the faster levels.

## Accessibility, devices and browsers

- `accessibility.spec.ts` runs axe-core with the WCAG 2.2 A and AA rules on the public pages, the workspace, a page with content, and the share, search and settings dialogs, in light and dark. A new screen or dialog gets a scan there.
- Colours must reach 4.5:1 against every background they appear on, including hover and selection greys. Blue text uses the `link` colour, not `primary`, which is for filled buttons.
- The `mobile-chrome` project (Pixel 7) runs `mobile.spec.ts`; other tests assume a desktop.
- `E2E_ALL_BROWSERS=1` adds Firefox, WebKit and an iPhone. The `Browsers` workflow does this every night, and on demand from the Actions tab.

## Performance

- `test_query_plans.py` explains the queries of the main screens with sequential scans turned off. A large table read in full means a missing index, and fails the test.
- `test_scale.py` copies pages with SQL to 10,000 pages in the sidebar, 1,000,000 search chunks and 100,000 rows in a database, then measures the p95 of the main requests. It fails at four times the target, because CI machines are shared. It runs only in the `scale` job (`pytest -m scale`), which prints the times.
- The editor's typing test (`history.spec.ts`) measures 2,000, 5,000 and 20,000 blocks the same way.
- Load tests run only against a server of their own (staging), with an account made for them. See [PERFORMANCE](PERFORMANCE.md).

## What CI runs

| Job | Checks |
|---|---|
| `web` | format, lint, types, unit tests, production build |
| `api` | format, lint, types, import rules, all tests, including migrations up, down and up again |
| `api-client` | the committed OpenAPI file and generated client match the backend |
| `dependencies` | secrets in the whole history (gitleaks), licenses and known vulnerabilities |
| `images` | production Docker images build |
| `e2e` | Playwright (Chromium and a phone) against the Compose stack, then a ZAP baseline scan |
| `Browsers` (nightly) | Playwright in Chromium, Firefox, WebKit, Android and iPhone viewports |
| `scale` | the scale tests; not required for merging |
| `postgres-image` | the production database image builds, WAL-G runs, and the runtime role is created |
| `Release` (after CI on `main`) | images pushed and scanned by Trivy, then deployed when deploying is turned on |
| `Restore drill` (weekly) | the latest production backup restores and holds recent data |
| `Uptime` (every 15 minutes) | the deployed app answers |
