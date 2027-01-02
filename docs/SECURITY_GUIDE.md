# Security guide

What protects accounts today, where it lives in the code, and what is still missing. The design is in [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) and [ADR-0009](adr/0009-opaque-server-side-sessions.md).

## Passwords

- Argon2id with 19 MiB of memory, 2 iterations and 1 lane (`app/core/security.py`). A hash with older parameters is replaced at the next login.
- 12 to 128 characters. No composition rules.
- Changing the password or the email address and deleting the account ask for the password again. A wrong one gives `403 wrong_password`, not `401`, because the session is still valid.
- Passwords known from data breaches are refused with `422 password_leaked`, when registering, resetting or changing the password (`app/integrations/leaked_passwords.py`). Only the first 5 characters of the password's SHA-1 hash go to Pwned Passwords, and the answer is padded. On by default in staging and production (`CHECK_LEAKED_PASSWORDS`). When the service cannot be reached the password is accepted, so an outage locks nobody out. The API needs outbound HTTPS to `api.pwnedpasswords.com`.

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

## Headers and Content-Security-Policy

- Every page gets a Content-Security-Policy with a new nonce (`apps/web/src/proxy.ts`). Scripts run only with the nonce or when loaded by such a script (`'strict-dynamic'`). There is no `eval` in production, no plugins, no frames, and forms post only to the app. Images and video may come from the storage (`STORAGE_PUBLIC_URL`); the browser connects only to the app and the storage.
- Styles allow `'unsafe-inline'`, because the editor and Radix set `style` attributes. That cannot run scripts.
- `next.config.ts` adds `X-Frame-Options: DENY`, `nosniff`, a referrer policy and a `Permissions-Policy` to every answer of the web app.
- Every API answer has `Cache-Control: no-store`, `nosniff`, `Referrer-Policy: no-referrer`, frame denial and `Content-Security-Policy: default-src 'none'` (`app/core/middleware.py`), except the interactive API docs.
- `e2e/security.spec.ts` fails when the policy blocks anything during sign-up, editing and an upload. CI also runs a ZAP baseline scan; its rules are in `infra/zap/rules.tsv`.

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
- Error reports (GlitchTip or Sentry, optional) carry the error and its stack, never request bodies, cookies, query strings, local variables or user details.

## Files

- Browsers upload straight to the storage with signed addresses that are valid for one hour. A single upload must have exactly the announced size; for uploads in parts, the API checks the total before joining them. The API never receives the bytes, except for profile pictures.
- The type is recognized from the first 4 KB of the stored file, not taken from the browser. A file whose content does not match its name, such as a program renamed to `.png`, is refused and deleted.
- Downloads are a `302` to an address that is valid for 15 minutes (6 hours for video and audio, so that playback does not stop). Only images, video, audio and PDF are shown in the browser. Everything else, including SVG, is sent as an attachment; unknown types as `application/octet-stream`.
- A file can be seen by the person who uploaded it, and by everybody who can see the page it was uploaded on or a page that refers to it.
- The bucket is private. CORS allows only the web app's origin, for `GET` and `PUT`. Deployed environments must use `https` for the storage.
- Uploads are rate limited (`file_upload`: 200 per minute, 3,000 per hour).
- Locked pages are read-only for everybody, also on the realtime connection, until somebody with edit access unlocks them.

## Production

How the server is set up: [DEPLOYMENT_GUIDE](DEPLOYMENT_GUIDE.md).

- **Database roles.** Migrations run as the owner. The API, gateway and worker connect as `app_runtime`, which can read and write the app's tables but not change the schema, and can only add to `audit_logs`.
- **Network.** Only Caddy publishes ports (80 and 443). The database, Valkey and the app containers are on an internal network. The firewall allows only SSH, HTTP and HTTPS.
- **Server.** Key-only SSH, no root login, fail2ban, and security updates that install themselves.
- **Secrets** stay in files on the server with mode 600, never in the repository or in the images. The deploy job's SSH key is a secret of the `production` environment, which can require approval.
- **Images** are tagged with their commit and scanned by Trivy before they are deployed. A manually started deploy accepts only a full commit SHA.
- **Backups** are encrypted on the server before they leave it (WAL-G with libsodium; dumps with AES-256). The guide asks for a key at the second provider that can add files but not delete them.

## Known gaps

The review against OWASP ASVS Level 2 is in [SECURITY_REVIEW](SECURITY_REVIEW.md).

| Gap | Planned |
|---|---|
| No two-factor authentication (AUTH-09, a later feature) | Later: TOTP and passkeys |
| Uploaded files are not scanned for malware. ClamAV needs about 1 GB of memory; files are never run or shown as HTML | Optional; see DEPLOYMENT_GUIDE |
| CVE-2026-137940 in Pillow (ImageMath with crafted TIFF files) has no fix yet. CI ignores it: previews never use ImageMath, and Pillow is limited to PNG, JPEG, GIF, WebP and AVIF | Remove the exception when a fixed Pillow is released |
