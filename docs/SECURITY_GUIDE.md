# Security guide

What protects accounts today, where it lives in the code, and what is still missing. The design is in [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) and [ADR-0009](adr/0009-opaque-server-side-sessions.md).

## Passwords

- Argon2id with 19 MiB of memory, 2 iterations and 1 lane (`app/core/security.py`). A hash with older parameters is replaced at the next login.
- 12 to 128 characters. No composition rules.
- Changing the password or the email address and deleting the account ask for the password again. A wrong one gives `403 wrong_password`, not `401`, because the session is still valid.

## Sessions

- The `sid` cookie holds a random 256-bit token. The database stores only its SHA-256 hash.
- Cookies are `HttpOnly` (except `csrf`, which the web app must read), `SameSite=Lax`, and `Secure` whenever the site uses HTTPS.
- A session ends after 30 days without use, and after 90 days in any case.
- Logging in replaces the browser's previous session. Logging out revokes the session on the server at once, including the cached copy.
- The settings list every device. Ending another session works at once, and an open page on that device goes to the login page with its next request.
- Changing the password ends all other sessions. Resetting it ends all sessions.
- Sessions are cached in Valkey. When Valkey is down, they are read from PostgreSQL.

## Cross-site requests (CSRF)

Every request that changes something must pass both checks (`app/core/csrf.py`):

1. `Origin`, or `Referer` if there is no `Origin`, is the web app's own address.
2. With a session cookie, `X-CSRF-Token` matches a value derived from the session token. The web client adds it from the `csrf` cookie.

## Accounts cannot be discovered

- Registering, asking for a new verification email and asking for a password reset always give the same answer. The email says whether an account exists.
- Login gives one error for an unknown address and for a wrong password, and hashes a password in both cases.
- "Email not verified" appears only after the right password.

## Email links

- Links work once: for 24 hours, or 1 hour to reset a password. Only the token's hash is stored.
- The token comes after the `#`, so it never reaches server logs or `Referer` headers.
- Opening the link changes nothing until the button is clicked, because mail scanners open links.
- Registering an unverified address again replaces the first attempt, so nobody can reserve someone else's address.
- A new email address counts only after its own link was used. The old address is told about the change, and about every password change.

## Workspaces and roles

- The rules are pure functions in `app/core/authz.py`. Every service asks them before it does anything; the web app only uses them to hide what would fail.
- Someone who is not a member gets `404`, the same as for a workspace that does not exist.
- `tests/integration/test_permissions.py` calls every endpoint as owner, admin, member, guest, outsider and signed out. It fails when a new endpoint is missing from its table.
- Every workspace has exactly one owner, which the database enforces. Changes to members of one workspace run one after another, so two at the same time cannot break this.
- An invitation has no secret link. Only the account with the invited, verified address can accept it, so a forwarded email is worthless. It ends after 7 days.
- A deleted workspace can be restored for 30 days. Deleting an account is final, and refused while the person owns a workspace that others use.

## Rate limits

Sliding windows in Valkey (`app/core/rate_limit.py`). A refused request gets `429` with `Retry-After`.

| Action | Limit |
|---|---|
| Login, per account and IP address | 5 per minute, 10 per 15 minutes, 20 per 2 hours |
| Login, per account | 100 per hour |
| Login, per IP address | 60 per 15 minutes |
| Register, per IP address | 20 per hour |
| Ask for a verification or reset email, per IP address | 20 per hour |
| Use a link from an email, per IP address | 30 per 15 minutes |
| Confirm with the password, per user | 5 per minute, 20 per hour |
| Emails to one address | 3 per 15 minutes, 10 per day |
| Invitations, per workspace | 50 per hour, 200 per day |
| Invitations to one address | 5 per hour, 20 per day |

Limits are off in the local Compose stack (`RATE_LIMITS_ENABLED=false`). Staging and production refuse to start without rate limits, HTTPS or encrypted SMTP.

## Logs and audit

- `audit_logs` records account events (logins, failed logins, password and email changes, ended sessions, deletion) and workspace events (settings, invitations, members, roles), with IP address and browser.
- Ended sessions and email links are deleted every hour by a scheduled job.
- Application logs redact credentials and leave out the arguments of background tasks, which contain email addresses.

## Files

- Browsers upload straight to the storage with signed addresses that are valid for one hour. A single upload must have exactly the announced size; for uploads in parts, the API checks the total before joining them. The API never receives the bytes, except for profile pictures.
- The type is recognized from the first 4 KB of the stored file, not taken from the browser. A file whose content does not match its name, such as a program renamed to `.png`, is refused and deleted.
- Downloads are a `302` to an address that is valid for 15 minutes (6 hours for video and audio, so that playback does not stop). Only images, video, audio and PDF are shown in the browser. Everything else, including SVG, is sent as an attachment; unknown types as `application/octet-stream`.
- A file can be seen by the person who uploaded it, and by everybody who can see the page it was uploaded on or a page that refers to it.
- The bucket is private. CORS allows only the web app's origin, for `GET` and `PUT`. Deployed environments must use `https` for the storage.
- Uploads are rate limited (`file_upload`: 200 per minute, 3,000 per hour).
- Locked pages are read-only for everybody, also on the realtime connection, until somebody with edit access unlocks them.

## Known gaps

| Gap | Planned |
|---|---|
| Common or leaked passwords are accepted. The architecture lists a check as optional | Phase 11 |
| The database does not yet stop the app from changing `audit_logs`. This needs a separate database role | M4.5 |
| No Content Security Policy yet. It must allow the storage's origin for images and video | Phase 11 |
| Uploaded files are not scanned for malware | Phase 11 |
| CVE-2026-137940 in Pillow (ImageMath with crafted TIFF files) has no fix yet. CI ignores it: previews never use ImageMath, and Pillow is limited to PNG, JPEG, GIF, WebP and AVIF | Remove the exception when a fixed Pillow is released |
