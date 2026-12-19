# Testing guide

| Level | Tools | Location | Command |
|---|---|---|---|
| Web unit and component | Vitest, Testing Library, MSW | next to the code, `*.test.ts(x)` | `pnpm web test` |
| API unit | pytest | `apps/api/tests/unit` | `uv run pytest tests/unit` |
| API integration | pytest, testcontainers | `apps/api/tests/integration` | `uv run pytest` |
| End to end | Playwright | `apps/web/tests/e2e` | `pnpm dev`, then `pnpm web test:e2e` |

Run the API commands in `apps/api`. Add `--cov` for coverage. Before the first end-to-end run: `pnpm web exec playwright install chromium`.

## Rules

- **Integration tests use real PostgreSQL and Valkey**, started by testcontainers, so Docker must be running. Databases are not mocked.
- **Web tests mock the network, not our code.** MSW answers the requests, and a request without a handler fails the test.
- **Every bug fix comes with a test that fails without the fix.**
- **Warnings are errors** in pytest. Fix the cause.
- Find elements by role and text, as a user would. Avoid test ids.
- End-to-end tests cover whole user journeys. Details belong in the faster levels.

## What CI runs

| Job | Checks |
|---|---|
| `web` | format, lint, types, unit tests, production build |
| `api` | format, lint, types, import rules, all tests, including migrations up, down and up again |
| `api-client` | the committed OpenAPI file and generated client match the backend |
| `dependencies` | licenses and known vulnerabilities |
| `images` | production Docker images build |
| `e2e` | Playwright against the Compose stack |
