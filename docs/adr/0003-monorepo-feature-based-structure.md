# ADR-0003: Monorepo with a feature-based structure

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
The brief suggests organizing by technical type (`services/`, `schemas/`, `stores/` at the top level). Current practice for Next.js App Router apps and larger FastAPI apps is to organize **by feature or domain**, which keeps related code together and makes boundaries enforceable.

## Decision
- **One repository:**
  - `apps/web` (Next.js, pnpm);
  - `apps/api` (FastAPI, uv);
  - `infra/` (Compose, Caddy, scripts);
  - `docs/`.
- **Frontend:**
  - `src/app` holds routing only;
  - `src/features/<feature>/{components,hooks,api,schemas,stores,utils,types.ts,index.ts}`;
  - `src/components/ui` holds the shadcn primitives;
  - `src/lib` holds the generated API client, environment config and the query client.
  - ESLint path restrictions enforce the boundaries.
- **Backend:**
  - `app/core` for cross-cutting code;
  - `app/modules/<module>/{router,schemas,models,repository,service,dependencies,exceptions,tasks}.py`;
  - `app/realtime`, `app/workers`, `app/integrations`.
  - import-linter enforces the boundaries.

The full trees are in SYSTEM_ARCHITECTURE §4.

## Alternatives considered
- **Separate repositories for web and api.** Rejected: harder to keep API contract changes atomic.
- **Turborepo or Nx.** Deferred: there is only one JavaScript app, so it's unnecessary until a second JavaScript package exists.

## Consequences
A feature can be found, changed and deleted as a unit. New contributors get a predictable layout.
