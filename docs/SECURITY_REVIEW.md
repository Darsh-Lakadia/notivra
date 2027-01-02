# Security review (Phase 11)

A review against [OWASP ASVS 5.0](https://owasp.org/www-project-application-security-verification-standard/) Level 2 (NFR-SEC-01), made on 2027-01-01 before the first production deployment. The [SECURITY_GUIDE](SECURITY_GUIDE.md) describes the protections; this review lists, chapter by chapter, where each one is and how it is tested.

Status: **met**, **partly met** (with the reason), or **not applicable**. No high or critical finding is open.

## Automated checks in CI

| Check | Where | Fails the build on |
|---|---|---|
| Secrets in the whole git history (gitleaks 8.30) | `dependencies` job | Any finding |
| Known vulnerabilities (pip-audit, pnpm audit) | `dependencies` job | Any advisory, except the one exception below |
| Licenses (ADR-0014 allowlists) | `dependencies` job | A license outside the list |
| Both container images build | `images` job | A failed build |
| Permission matrix: every endpoint as owner, admin, member, guest, outsider and signed out | `api` job | A wrong answer, or an endpoint missing from the table |
| OWASP ZAP baseline scan (2.17) against the running stack | `e2e` job | The rules marked FAIL in `infra/zap/rules.tsv` |
| Content-Security-Policy blocks nothing the app needs, and API headers | `e2e` job (`security.spec.ts`) | A CSP report in the console, a missing header |

## By chapter

### V1 Encoding and sanitization: met
- SQL is built only with SQLAlchemy and bound parameters. The two statements that format text insert column names read from the catalog, in a test (`test_scale.py`).
- The web app never inserts HTML (`dangerouslySetInnerHTML` is not used). Page content is rendered by ProseMirror from a fixed schema.
- Links accept only `http:`, `https:` and `mailto:`, in the editor (TipTap's URI check on input and rendering) and in exports (`convert/nodes.py`).
- Imported HTML, Markdown and Word files go through a whitelist parser (`convert/html_parse.py`) with limits on nodes, images and bytes.
- Formulas are parsed and evaluated by our own interpreter ([FORMULA_LANGUAGE](FORMULA_LANGUAGE.md)); nothing is passed to `eval`.

### V2 Validation and business logic: met
- Every request body and query is a Pydantic model with lengths, ranges and enumerations. Unknown fields are ignored, or rejected where a mistake would lose data (database properties and views).
- Limits that protect the service are configurable (NFR-SCL-01): upload size, export size and pages, import size, unfinished jobs per person, filter depth and conditions.
- Rate limits cover authentication, emails, invitations, uploads and jobs (SECURITY_GUIDE, "Rate limits").

### V3 Web frontend security: met
- **Content-Security-Policy** with a nonce per request and `'strict-dynamic'` (`apps/web/src/proxy.ts`): no inline scripts without the nonce, no `eval` in production, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`. Images and video may also come from the storage's origin. Styles allow `'unsafe-inline'`, because the editor and Radix set `style` attributes; that cannot run scripts.
- `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cross-Origin-Opener-Policy: same-origin`, and a `Permissions-Policy` that turns off camera, microphone and location.
- Forms with passwords use `method="post"`, so that a form sent before the script runs never puts the password in the address.
- Cookies are `HttpOnly` (except `csrf`), `SameSite=Lax`, and `Secure` over HTTPS. The `sid` cookie is host-only.
- HSTS is set by Caddy in production (M4.5 and Phase 12), not by the app, so local HTTP keeps working.

### V4 API and web service: met
- CSRF: an `Origin` check plus a token derived from the session, on every unsafe request (`app/core/csrf.py`).
- The realtime WebSocket refuses other origins (close code 4403) and authenticates with the session cookie on every connection.
- Every API answer has `Cache-Control: no-store`, `nosniff`, `Referrer-Policy: no-referrer`, frame denial, and `Content-Security-Policy: default-src 'none'`, except the interactive docs (`app/core/middleware.py`).
- Errors are RFC 9457 problem details without stack traces. Unexpected errors are logged with a request ID, and the client sees only the ID.

### V5 File handling: partly met
- Uploads go straight to private storage with signed addresses. Sizes are checked, and the type is detected from the content, not the name.
- Only images, video, audio and PDF are shown in the browser; everything else, including SVG, is a download.
- **Not done: malware scanning.** ClamAV needs about 1 GB of memory, more than the planned server can spare. Files are never run or shown as HTML, which limits the risk to people who download them. Moved to Phase 12 as an optional service.

### V6 Authentication: met
- Argon2id (19 MiB, 2 iterations), 12 to 128 characters, no composition rules.
- **New in Phase 11:** passwords known from data breaches are refused when registering, resetting and changing a password (`app/integrations/leaked_passwords.py`). Only the first 5 characters of the SHA-1 hash are sent to Pwned Passwords, with padding. On by default in staging and production (`CHECK_LEAKED_PASSWORDS`). If the service cannot be reached, the password is accepted and a warning is logged.
- Login hides whether an account exists, and is rate limited per account, per IP address, and for both.
- Email links are single-use, short-lived, hashed, and kept after `#` so that they never reach logs.
- **Not in scope:** multi-factor authentication. Level 2 asks for it; the requirements leave it out of V1 (SSO and 2FA are on the "later" list). This is the main gap against Level 2, and a deliberate one.

### V7 Session management: met
- 256-bit random tokens; only the SHA-256 hash is stored. 30 days idle, 90 days absolute.
- Logging out, ending a device's session, and changing or resetting the password revoke sessions on the server at once.

### V8 Authorization: met
- All rules are pure functions in `app/core/authz.py`, called by services. The web app only hides what would fail (NFR-SEC-02).
- Resources of other workspaces answer `404`. Page permissions and share links are checked for every request, including file downloads and realtime connections.
- The permission matrix test covers every endpoint and fails when one is added without a row.

### V9 Self-contained tokens: not applicable
There are no JWTs. Sessions, email links and share links are opaque random values looked up on the server.

### V10 OAuth and OIDC: not applicable
No sign-in with other providers yet.

### V11 Cryptography: met
- Standard libraries only: `secrets` for tokens, `hashlib` and `hmac` for hashes and comparisons, argon2-cffi for passwords.
- Comparisons of secrets use `hmac.compare_digest`.

### V12 Secure communication: met for the app, pending for hosting
- Staging and production refuse to start without HTTPS addresses for the app and the storage, and without encrypted SMTP (`app/core/config.py`).
- TLS itself is terminated by Caddy. Its configuration is checked in Phase 12, when the host is chosen.

### V13 Configuration: met
- Secrets come only from the environment; `.env` files are ignored by git, and CI scans the history.
- Dependencies are locked (`uv.lock`, `pnpm-lock.yaml`), actions and images are pinned by digest, and Renovate proposes updates.
- Containers run as a non-root user.
- **One accepted exception:** CVE-2026-137940 in Pillow has no fix yet. The affected code (ImageMath with crafted TIFF files) is never used. The exception is removed when a fixed Pillow is released.

### V14 Data protection: met
- Passwords, tokens and session IDs are never logged; the logger redacts them, and task arguments with email addresses are left out.
- Exports are private to the person who asked for them, served through signed addresses, and deleted after 7 days.
- Deleted pages stay in the trash for 30 days, then are removed with their files.

### V15 Secure coding and architecture: met
- Module boundaries are enforced by import-linter and ESLint. Strict typing (mypy strict, TypeScript strict, no `any`).
- Background work that parses untrusted files (imports, previews, PDF rendering) runs in workers with time limits, not in the API. WeasyPrint can only load assets of the export itself.

### V16 Security logging and error handling: met
- `audit_logs` records account, session, workspace, member, sharing and permission events with IP address and browser.
- In production the app connects as `app_runtime`, which can add entries to `audit_logs` but not change or delete them, and cannot change the schema (Phase 12, `app/core/runtime_role.py`, tested in `test_runtime_role.py`). Only migrations run as the owner.
- Unexpected errors can go to GlitchTip or Sentry, without request bodies, cookies, query strings, local variables or user details.

### V17 WebRTC: not applicable

## ZAP baseline results

The scan runs passively over the landing page, the login and registration pages and everything they link to (51 addresses). Rules that fail the build are listed in `infra/zap/rules.tsv`; the report of each run is attached to the `e2e` job as `zap-report`.

The first scan found one real problem: **a sign-in form submitted before the page's script ran fell back to `GET`, which put the email address and password in the address**, and so in the browser history and in server logs. All forms with passwords now use `method="post"`, and a unit test checks it.

Result after the fix: 0 failures, 60 rules passed. The warnings left, and why they stay:

| Warning | Why it stays |
|---|---|
| CSP: wildcard directive (`img-src` and `media-src` allow `https:`) | Image and video blocks can show a picture or video from any https address, as in Notion. Images cannot run scripts |
| Suspicious comments, dangerous JS functions | The test stack runs the development build, whose scripts keep comments and use `eval` for hot reloading. The production build has neither, and its CSP has no `'unsafe-eval'` |
| Cross-Origin-Embedder-Policy missing | Requiring it would block the storage's pictures and videos. `Cross-Origin-Opener-Policy: same-origin` is set |
| Non-storable content, authentication request identified | Informational: pages with sessions must not be cached, and the login form is where it should be |
| Strict-Transport-Security (ignored) | The test stack has no TLS; Caddy sets HSTS in production |

## Open items

| Item | Severity | Plan |
|---|---|---|
| No multi-factor authentication | Medium; outside the V1 requirements | Later: TOTP and passkeys |
| No malware scanning of uploads | Low: files are never run or shown as HTML | Documented as an optional ClamAV service (DEPLOYMENT_GUIDE); not included, because it needs about 1 GB of memory |
| Pillow CVE without a fix | Low: the code is not reachable | Remove the exception when fixed |
| Container images are scanned only when released | Low: Trivy stops a release on a high or critical vulnerability with a fix; images already deployed are not rescanned | Rescan the deployed images weekly if needed |
