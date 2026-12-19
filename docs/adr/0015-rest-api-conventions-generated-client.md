# ADR-0015: REST API conventions and a generated TypeScript client

- **Status:** Accepted
- **Date:** 2026-12-16

## Decision
- **Routing:** REST under `/api/v1`.
- **Errors:** RFC 9457 Problem Details.
- **Responses:** collections are `{data, next_cursor}` with keyset pagination; single resources are plain objects.
- **Concurrency:** `ETag` / `If-Match` on mutable non-CRDT resources.
- **Idempotency:** creates accept client-generated UUIDv7 IDs, and other unsafe operations accept an `Idempotency-Key`.
- **Rate limits:** `RateLimit` headers.
- **Typed client:** `@hey-api/openapi-ts` generates TypeScript types, the SDK, Zod schemas and TanStack Query options from FastAPI's OpenAPI 3.1 document. **CI fails if the generated client is out of date.**

## Alternatives considered
- **GraphQL.** Flexible, but adds caching complexity and makes authorization per resolver harder. Not needed.
- **tRPC.** TypeScript-only, so it doesn't fit a Python backend.
- **Hand-written TypeScript types.** Drift and duplication.

## Consequences
The API contract has one source of truth. Pydantic models drive the docs, the TypeScript types and client-side validation.
