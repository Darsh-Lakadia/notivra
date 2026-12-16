# ADR-0002: Modular monolith

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
The product has many domains: auth, workspaces, pages, documents, databases, search, files, collaboration, export. The team is small, the budget is minimal, and there are fewer than about 1k users in year 1.

## Decision
- The backend is one codebase built as one container image, organized into **domain modules** with enforced boundaries (import-linter).
- It runs as separate process types: `api`, `realtime`, `worker` and `beat`.
- Modules talk to each other only through service interfaces, never through each other's repositories or tables.

## Alternatives considered
- **Microservices.** Rejected: operational overhead, distributed transactions and network failure modes, none justified at this scale.
- **Unstructured monolith.** Rejected: boundaries erode, and it can't be split later.

## Consequences
- Deployment and local development are simple, and transactions span modules.
- A module can be extracted later if metrics justify it, because its boundaries are already explicit.
