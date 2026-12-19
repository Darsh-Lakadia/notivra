# Phase 3 report: project foundation

**Date:** 2026-12-19 · **Status:** in review

## Summary

The foundation works: one command starts the whole stack, and automated checks guard every change. Nothing users can do exists yet; that starts with Phase 4.

**Typing speed in very long documents missed its original target.** The owner relaxed the target on 2026-12-19 (see the Spike S1 section that follows).

**Open:** CI had not yet run on GitHub when this report was written. Its commands and its workflow syntax were checked locally.

## Delivered

| Milestone | Result |
|---|---|
| M3.1 Repository and tooling | pnpm and uv with pinned Node 24 and Python 3.14, pre-commit hooks, license rules, Renovate |
| M3.2 Backend | FastAPI app with health checks, uniform errors, structured logs, transactions, migrations, pagination, Celery worker |
| M3.3 Frontend | Next.js in strict TypeScript, themes, generated API client, status page, enforced import rules |
| M3.4 Local environment | `pnpm dev`: PostgreSQL, Valkey, S3 storage, test inbox, API, worker and web, with live reload |
| M3.5 CI | Six jobs: web, API, client drift, dependencies, images, end to end |
| M3.6 Spike S1 | The Python realtime gateway is validated; long-document limits are measured |

## Verification

| Check | Result |
|---|---|
| API tests with real PostgreSQL and Valkey | 53 passed, 95% coverage |
| Web unit tests | 8 passed |
| End-to-end tests | 4 passed |
| Types, lint, import rules | Clean |
| Licenses and known vulnerabilities | Clean |
| Production images | Build, run as non-root, refuse to start without configuration |
| Lighthouse, production image | Performance 99–100; accessibility, best practices and SEO 100 |
| Clean clone | Installs, type-checks and regenerates the API client without differences |

## Differences from the plan

The [roadmap](../ROADMAP.md#changes-made-during-phase-3) lists them with reasons. The main ones: ESLint stays on version 9, four items move to the phase that first needs them, and the realtime gateway uses its own rooms.

## Next: Phase 4

Registration and login, sessions, workspaces, roles and a staging deployment. Staging (M4.5) needs a hosting choice; the milestones before it don't.
