# Security guide

What protects accounts today, where it lives in the code, and what is still missing. The design is in [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) and [ADR-0009](adr/0009-opaque-server-side-sessions.md).

## Passwords

- Argon2id with 19 MiB of memory, 2 iterations and 1 lane (`app/core/security.py`). A hash with older parameters is replaced at the next login.
- 12 to 128 characters. No composition rules.

## Sessions

- The `sid` cookie holds a random 256-bit token. The database stores only its SHA-256 hash.
- Cookies are `HttpOnly` (except `csrf`, which the web app must read), `SameSite=Lax`, and `Secure` whenever the site uses HTTPS.
- A session ends after 30 days without use, and after 90 days in any case.
- Logging in replaces the browser's previous session. Logging out revokes the session on the server at once, including the cached copy.
- Sessions are cached in Valkey. When Valkey is down, they are read from PostgreSQL.

## Cross-site requests (CSRF)

Every request that changes something must pass both checks (`app/core/csrf.py`):

1. `Origin`, or `Referer` if there is no `Origin`, is the web app's own address.
2. With a session cookie, `X-CSRF-Token` matches a value derived from the session token. The web client adds it from the `csrf` cookie.

## Accounts cannot be discovered

- Registering and asking for a new email always give the same answer. The email says whether an account exists.
- Login gives one error for an unknown address and for a wrong password, and hashes a password in both cases.
- "Email not verified" appears only after the right password.

## Email links

- Links work once, for 24 hours. Only the token's hash is stored.
- The token comes after the `#`, so it never reaches server logs or `Referer` headers.
- Opening the link changes nothing until the button is clicked, because mail scanners open links.
- Registering an unverified address again replaces the first attempt, so nobody can reserve someone else's address.

## Rate limits

Sliding windows in Valkey (`app/core/rate_limit.py`). A refused request gets `429` with `Retry-After`.

| Action | Limit |
|---|---|
| Login, per account and IP address | 5 per minute, 10 per 15 minutes, 20 per 2 hours |
| Login, per account | 100 per hour |
| Login, per IP address | 60 per 15 minutes |
| Register, resend (each, per IP address) | 20 per hour |
| Verify, per IP address | 30 per 15 minutes |
| Emails to one address | 3 per 15 minutes, 10 per day |

Limits are off in the local Compose stack (`RATE_LIMITS_ENABLED=false`). Staging and production refuse to start without rate limits, HTTPS or encrypted SMTP.

## Logs and audit

- `audit_logs` records registrations, verifications, logins, failed logins and logouts, with IP address and browser.
- Application logs redact credentials and leave out the arguments of background tasks, which contain email addresses.

## Known gaps

| Gap | Planned |
|---|---|
| Common or leaked passwords are accepted. The architecture lists a check as optional | Not scheduled |
| The database does not yet stop the app from changing `audit_logs`. This needs a separate database role | M4.5 |
| Expired sessions and email tokens are rejected, but not deleted. The architecture plans a cleanup job | Not scheduled |
| Password reset, and seeing or ending sessions on other devices | M4.2 |
