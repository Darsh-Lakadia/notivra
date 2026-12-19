# ADR-0009: Opaque server-side sessions in httpOnly cookies

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
We need sign-in on many devices, a device list with revocation, and immediate logout everywhere after a password reset. The brief allows JWT or secure-cookie authentication.

## Decision
- A random 256-bit session token in a `HttpOnly; Secure; SameSite=Lax` cookie.
- Its SHA-256 hash is stored in `user_sessions`, with lookups cached in Valkey for 60 s.
- 30-day sliding expiry, 90-day absolute cap.
- CSRF protection: SameSite, an Origin check and a double-submit token.
- Passwords: Argon2id.

## Alternatives considered
- **JWT access tokens with refresh tokens.** Revocation needs a denylist, which brings back server state. Tokens also tend to end up in JavaScript-readable storage.
- **A third-party auth service.** Vendor lock-in and cost, and it conflicts with the self-hostable goal.

## Consequences
- Revocation is simple and immediate, and the device page is trivial.
- Every request does a cache lookup.
- The frontend and API must be same-site (see the hosting doc).
