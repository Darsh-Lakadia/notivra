# ADR-0016: Brand-neutral identifiers until a name is approved

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
The final product name is deferred. The working name "Notivra" conflicts with an existing notes app at notivra.com ([NAMING_RESEARCH.md](../NAMING_RESEARCH.md)).

## Decision
- Package and app names are generic: `apps/web` (`@app/web`) and `apps/api` (Python package `app`).
- The display name, short name and domain come from configuration: `APP_NAME`, `NEXT_PUBLIC_APP_NAME`, `APP_DOMAIN`.
- Documentation says "the app".
- The README keeps "Notivra" clearly labelled as a working name.

## Consequences
Renaming later means changing configuration plus the README and repository name, with no code refactor.
