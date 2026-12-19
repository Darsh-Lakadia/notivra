# API documentation

The reference is generated from the code: http://localhost:8000/api/docs while the stack runs, or [`apps/api/openapi.json`](../apps/api/openapi.json). This page explains the conventions ([ADR-0015](adr/0015-rest-api-conventions-generated-client.md)).

## Endpoints so far

| Endpoint | Purpose |
|---|---|
| `GET /api/healthz` | The process runs. Checks no dependencies |
| `GET /api/readyz` | PostgreSQL and Valkey answer. `503` if one doesn't |

Product endpoints start in Phase 4, under `/api/v1`.

## Errors

Every error uses [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) with the content type `application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Unprocessable Entity",
  "status": 422,
  "code": "validation_failed",
  "detail": "The request is invalid.",
  "instance": "/api/v1/pages",
  "request_id": "…",
  "errors": [{ "pointer": "/body/title", "code": "string_too_long", "message": "…" }]
}
```

Clients decide by `code`, never by the text. Rejected values are left out, because they may be passwords.

| Status | Default `code` |
|---|---|
| 401 | `unauthenticated` |
| 403 | `permission_denied` |
| 404 | `not_found` |
| 409 | `conflict` |
| 412 | `version_mismatch` (`If-Match` didn't match) |
| 422 | `validation_failed` |
| 429 | `rate_limited` |

## Collections

Collections return `{"data": [...], "next_cursor": "…"}`. Pass `next_cursor` back as `?cursor=` for the next page; it is `null` on the last one. `limit` is 50 by default and at most 100. Cursors are opaque: don't build or store them.

## Web client

`pnpm generate` writes the typed client and TanStack Query helpers to `apps/web/src/lib/api/generated`. Don't edit that folder. CI fails when it is out of date.
