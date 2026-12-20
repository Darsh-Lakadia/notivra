# API documentation

The reference is generated from the code: http://localhost:8000/api/docs while the stack runs, or [`apps/api/openapi.json`](../apps/api/openapi.json). This page explains the conventions ([ADR-0015](adr/0015-rest-api-conventions-generated-client.md)).

## Endpoints so far

| Endpoint | Purpose |
|---|---|
| `GET /api/healthz` | The process runs. Checks no dependencies |
| `GET /api/readyz` | PostgreSQL and Valkey answer. `503` if one doesn't |
| `POST /api/v1/auth/register` | Create an account and send the verification email. Always `202` |
| `POST /api/v1/auth/verify-email` | Verify the address with the token from the email |
| `POST /api/v1/auth/resend-verification` | Send the email again. Always `202` |
| `POST /api/v1/auth/login` | Start a session: sets the `sid` and `csrf` cookies |
| `POST /api/v1/auth/logout` | End the session |
| `GET /api/v1/auth/me` | The signed-in user |

## Authentication

The session is in the `sid` cookie. Requests that change something also need an `Origin` (or `Referer`) header with the web app's address and, with a session, the value of the `csrf` cookie in `X-CSRF-Token`. The web client does this by itself. The reasons are in the [security guide](SECURITY_GUIDE.md).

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
| 429 | `rate_limited` (`Retry-After` says how many seconds to wait) |

Authentication adds `invalid_credentials` (401), `email_not_verified` (403), `csrf_failed` (403) and `invalid_token` (422).

## Collections

Collections return `{"data": [...], "next_cursor": "…"}`. Pass `next_cursor` back as `?cursor=` for the next page; it is `null` on the last one. `limit` is 50 by default and at most 100. Cursors are opaque: don't build or store them.

## Web client

`pnpm generate` writes the typed client and TanStack Query helpers to `apps/web/src/lib/api/generated`. Don't edit that folder. CI fails when it is out of date.
