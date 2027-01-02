# Deployment guide

How to run the app in production on one server, as [HOSTING_EVALUATION](HOSTING_EVALUATION.md) recommends (option C): Docker Compose behind Caddy, PostgreSQL on the same server with continuous backups, and uploaded files in S3-compatible storage. Nothing here depends on one provider. Any Linux server and any S3-compatible storage works.

Everything needed lives in the repository:

| File | What it is |
|---|---|
| `infra/compose/compose.prod.yaml` | The services: Caddy, PostgreSQL, Valkey, migrations, API, realtime gateway, worker, scheduler, web |
| `infra/caddy/Caddyfile` | HTTPS with automatic certificates, routing, security headers, maintenance mode |
| `infra/postgres/` | The database image: PostgreSQL 18 with WAL-G, and the role the app runs as |
| `infra/host/bootstrap.sh` | Prepares a fresh server once |
| `infra/host/deploy.sh` | Deploys one release on the server, and rolls back when it is not healthy |
| `infra/host/backup.sh` | The nightly backups |
| `infra/compose/*.env.example` | Templates of the settings that stay on the server |
| `.github/workflows/release.yml` | Builds, scans and pushes the images after CI passes on `main`, then deploys |
| `.github/workflows/restore-drill.yml` | Restores the latest backup every week and checks it |
| `.github/workflows/uptime.yml` | Checks every 15 minutes that the app answers |

## What you need

| Item | Notes | Example |
|---|---|---|
| A server | Ubuntu 24.04 or Debian 13, 2 vCPUs, **4 GB of memory at least**, 40 GB disk. PDF exports need about 1.5 GB at peak | Hetzner CX32, DigitalOcean 4 GB |
| A domain | An A record (and AAAA, if the server has IPv6) pointing at the server | `app.example.com` |
| S3-compatible storage for files | A bucket, and a key allowed to create it and set its CORS rules | Cloudflare R2 |
| Storage for backups | A second bucket, best with a separate key | R2, a second bucket |
| A second backup provider | A bucket at another company, so that one account problem cannot take every copy | Backblaze B2 |
| An SMTP service | For sign-up, password reset and invitations. Add its SPF and DKIM records to the domain | Resend, Postmark, Amazon SES |
| Optional: error tracking | A DSN from GlitchTip or Sentry | GlitchTip's hosted free plan |
| Optional: a monitor | A dead man's switch for the backups, and an outside uptime check | healthchecks.io, UptimeRobot |

## First deployment

### 1. Prepare the server

Make an SSH key for the deploy job (it only ever deploys):

```sh
ssh-keygen -t ed25519 -N "" -C deploy -f deploy_key
```

On the new server, as root, read the script first, then run it with the public half of that key:

```sh
curl -fsSL https://raw.githubusercontent.com/<owner>/<repo>/main/infra/host/bootstrap.sh -o bootstrap.sh
less bootstrap.sh
sh bootstrap.sh "$(cat deploy_key.pub)"
```

It installs Docker and the security updates (they install themselves, with a restart at 04:00 when needed). It opens only ports 22, 80 and 443 and turns off password logins. It also creates the user `deploy` and `/srv/app`, and sets up the nightly backup timer. **Add your own public key to `/home/deploy/.ssh/authorized_keys` before you log out.** Root can no longer log in over SSH afterwards.

### 2. Put the settings on the server

Copy each template from `infra/compose` to `/srv/app` on the server without `.example`, and fill in every value marked `set`. `.env` comes from `prod.env.example`. The files belong to `deploy`, with mode 600. They are never committed.

| File on the server | Template | Who reads it |
|---|---|---|
| `/srv/app/.env` | `prod.env.example` | Compose: the domain, the certificate email, the image registry and tag, the storage address for the web app |
| `/srv/app/app.env` | `app.env.example` | API, realtime gateway, worker, scheduler |
| `/srv/app/postgres.env` | `postgres.env.example` | PostgreSQL and WAL-G |
| `/srv/app/migrate.env` | `migrate.env.example` | The migration step (as the database owner) |
| `/srv/app/backup.env` | `backup.env.example` | `backup.sh` |

Make the passwords and keys with `openssl rand -hex 32`. Hex keeps them safe inside URLs and SQL. Store `WALG_LIBSODIUM_KEY` and `DUMP_PASSPHRASE` in a password manager as well, because **the backups cannot be read without them**.

If the images stay private in the GitHub registry, log the server in once with a token that can only read packages:

```sh
sudo -u deploy docker login ghcr.io --username <github-user>   # a fine-grained token with read:packages
```

You can also make the three packages (`api`, `web`, `postgres`) public in the repository's package settings. They contain no secrets.

### 3. Turn on deploying in GitHub

In the repository, go to **Settings → Environments → New environment** and name it `production`. You can require a reviewer there, so that every deploy waits for your approval. Then add:

| Kind | Name | Value |
|---|---|---|
| Environment secret | `DEPLOY_HOST` | The server's address |
| Environment secret | `DEPLOY_USER` | `deploy` |
| Environment secret | `DEPLOY_SSH_KEY` | The private key `deploy_key` |
| Environment secret | `DEPLOY_KNOWN_HOSTS` | The output of `ssh-keyscan <server>`, checked against the server's fingerprint |
| Repository variable | `APP_DOMAIN` | `app.example.com` (also turns on the uptime checks) |
| Repository variable | `DEPLOY_ENABLED` | `true` |
| Repository variable | `APP_NAME` | The product name shown in the web app |

From then on, every push to `main` that passes CI is built, scanned and deployed. To deploy for the first time without a new commit, open **Actions → Release → Run workflow** and give the full SHA of a `main` commit whose images were already built. The first deploy takes a few minutes while Caddy gets the certificate.

### 4. Check it

- `https://<domain>/api/readyz` answers `{"status": "ok", ...}`.
- Sign up, confirm the email, and create a page. Then open it on a second device or on mobile data and edit it from both at once.
- `docker compose --file /srv/app/compose.prod.yaml ps` shows every service as healthy.
- The next morning, `systemctl status app-backup` shows a successful run.

## How a deploy works

1. **CI passes on `main`.** The Release workflow builds the `api`, `web` and `postgres` images, tags them with the commit's SHA, and pushes them to `ghcr.io/<owner>/<repo>`. Trivy scans each image and stops the release on a high or critical vulnerability that has a fix.
2. The deploy job copies `compose.prod.yaml`, `Caddyfile`, `deploy.sh` and `backup.sh` to the server and runs `deploy.sh <sha>`.
3. `deploy.sh` writes the tag into `.env` and pulls the images. It then runs `docker compose up --wait`. The `migrate` service runs first: migrations as the owner, the storage bucket and its CORS rules, then the runtime role's rights. The other services start after it, and the command waits until all of them pass their health checks.
4. If a service is not healthy after 5 minutes, `deploy.sh` prints its logs and starts the previous release again. The job fails, and GitHub emails you.
5. The job finally checks `https://<domain>/api/readyz` from outside.

While a container restarts, Caddy holds requests for up to 30 seconds and retries, so a deploy shows as a pause of a few seconds, not as errors. Open WebSocket connections are closed; the editor reconnects by itself and loses nothing, because edits are kept in the browser until the server confirms them.

### Rolling back

Open **Actions → Release → Run workflow** and give the SHA of the earlier release. Images are kept on the server for two weeks and in the registry until deleted. On the server:

```sh
cd /srv/app && sh deploy.sh <earlier sha>
```

### Migrations

A rollback starts the older code but does not undo migrations. So every migration must work with the code before it:

- Add columns as nullable or with a default. Fill them in a later release.
- Remove or rename in two releases: first stop using the column, then drop it.
- Build an index on a large table with `CREATE INDEX CONCURRENTLY` in its own migration.

### Maintenance mode

`touch /srv/app/maintenance/on` makes Caddy answer 503 with a short message. `rm` it to end maintenance mode.

## The database

PostgreSQL runs in the `postgres` container with its data in the `postgres` volume. Two roles:

- **`app_owner`** (`POSTGRES_USER`) owns the tables and runs migrations. Only the `migrate` service uses it.
- **`app_runtime`** is what the API, gateway and worker connect as. It can read and write the app's tables, but it cannot change the schema. It can only add to `audit_logs`, never change or delete entries, so a compromised API cannot erase its tracks. `apps/api/app/core/runtime_role.py` grants these rights after each migration, so new tables are covered.

`psql` on the server:

```sh
docker compose --file /srv/app/compose.prod.yaml exec postgres psql --username app_owner app
```

## Backups

Three copies, in two companies:

| What | How | Kept | Where |
|---|---|---|---|
| Every change to the database | WAL-G archives each write-ahead log segment, at least every 5 minutes | 7 days | The backup bucket (`WALG_S3_PREFIX`) |
| The whole database, nightly | A WAL-G base backup at 03:30 UTC | 7 days | The backup bucket |
| The whole database, nightly | `pg_dump`, encrypted on the server (AES-256, `DUMP_PASSPHRASE`) | 30 days | The second provider |
| Uploaded files, weekly | `rclone copy` of the files bucket on Sundays | 30 days after deletion | The second provider |

WAL-G encrypts everything with `WALG_LIBSODIUM_KEY` before it leaves the server. With the base backup plus the archived segments, the database can be restored to **any moment** of the last 7 days, losing at most the last 5 minutes.

The second provider's key should be allowed to write but not to delete. Give that bucket a lifecycle rule that removes old file versions after 30 days. Then an attacker with the server's keys can add files but cannot destroy earlier copies.

The backup writes to a dead man's switch (`BACKUP_PING_URL`, for example healthchecks.io), which alerts you when a night passes without a ping.

### The weekly restore drill

`restore-drill.yml` restores the latest base backup on a GitHub machine every Monday and replays the archived WAL. It then checks that accounts and pages are there and that the newest entry is recent. To turn it on, create an environment named `restore-drill` with a **read-only** key for the backup bucket:

| Kind | Name |
|---|---|
| Environment secret | `WALG_S3_PREFIX`, `BACKUP_S3_ENDPOINT`, `BACKUP_ACCESS_KEY_ID`, `BACKUP_SECRET_ACCESS_KEY`, `WALG_LIBSODIUM_KEY` |
| Repository variable | `RESTORE_DRILL` = `true` |

### Restoring production

To a moment before a mistake (for example, `2027-03-01 14:05 UTC`):

```sh
cd /srv/app
touch maintenance/on
docker compose --file compose.prod.yaml stop api realtime worker beat web
docker compose --file compose.prod.yaml stop postgres
# Keep the current data until the restore is checked.
docker run --rm -v app_postgres:/from -v app_postgres_before:/to alpine cp -a /from/. /to/
docker compose --file compose.prod.yaml run --rm --user postgres --entrypoint sh postgres -c '
  rm -rf "$PGDATA" && wal-g backup-fetch "$PGDATA" LATEST &&
  touch "$PGDATA/recovery.signal" &&
  echo "restore_command = '\''wal-g wal-fetch %f %p'\''" >> "$PGDATA/postgresql.auto.conf" &&
  echo "recovery_target_time = '\''2027-03-01 14:05:00+00'\''" >> "$PGDATA/postgresql.auto.conf" &&
  echo "recovery_target_action = '\''promote'\''" >> "$PGDATA/postgresql.auto.conf"'
docker compose --file compose.prod.yaml up --detach --wait
rm maintenance/on
```

Leave out `recovery_target_time` to restore up to the last archived segment. Afterwards, remove the three recovery lines from `postgresql.auto.conf`. From the second provider instead, fetch the newest dump, decrypt it with `openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:DUMP_PASSPHRASE`, and load it into an empty database with `pg_restore`.

Files are restored from the second provider with `rclone copy secondary:<bucket>/files primary:<files bucket>`.

## Monitoring

| What | How |
|---|---|
| Unexpected errors in the API, gateway and worker | GlitchTip or Sentry, when `SENTRY_DSN` is set in `app.env`. Reports include the error and the stack, never request bodies, cookies, query strings, local variables or user details. Each carries the release's SHA |
| Is it up? | `uptime.yml` every 15 minutes. GitHub's scheduled runs can be late, so also add an outside monitor (UptimeRobot, healthchecks.io) for `https://<domain>/api/readyz` |
| Did the backup run? | The dead man's switch (`BACKUP_PING_URL`) |
| Certificates | Caddy renews them. It emails `ACME_EMAIL` when renewal keeps failing |
| Logs | `docker compose --file /srv/app/compose.prod.yaml logs --since 1h api`. JSON lines, with the request ID, and passwords and tokens removed. Docker keeps at most 100 MB per service |
| Disk and memory | `df -h`, `docker stats`. Keep at least 20 % of the disk free for the WAL |

## Updates

- **The app:** merge to `main`.
- **Server packages:** automatic.
- **Pinned images (Caddy, Valkey, PostgreSQL's minor version, rclone, Trivy):** Renovate opens pull requests.
- **A PostgreSQL major version** needs `pg_upgrade` or a dump and restore; plan it as maintenance.

## Optional: scanning uploads for malware

Files are never run and are never shown as HTML from the app's domain (SECURITY_GUIDE, "Files"). A ClamAV service was considered, but it needs about 1 GB of memory and is not included. If you need it, add a `clamav/clamav` service to the compose file and have the worker scan a file before marking it ready.

## Settings reference

Every setting of the API, gateway and worker, with its default: `apps/api/app/core/config.py`. The ones to know:

| Setting | Where | Notes |
|---|---|---|
| `ENVIRONMENT` | app.env | `production`: no API docs page, leaked-password check on. Cookies are secure because `WEB_BASE_URL` is HTTPS |
| `DATABASE_URL` | app.env / migrate.env | The runtime role in app.env, the owner in migrate.env |
| `VALKEY_URL` | app.env | `redis://valkey:6379/0` |
| `WEB_BASE_URL` | app.env | `https://<domain>`: links in emails, the CSRF origin check, the files bucket's CORS rule |
| `EMAIL_FROM`, `SMTP_*` | app.env | The SMTP service |
| `S3_*` | app.env | The files bucket. `S3_PUBLIC_URL` if browsers reach it at another address |
| `STORAGE_PUBLIC_URL` | .env | The same browser address, for the web app's Content-Security-Policy |
| `CHECK_LEAKED_PASSWORDS` | app.env | On by default in production. Needs outbound HTTPS to `api.pwnedpasswords.com`. Only the first 5 characters of a password's SHA-1 leave the server |
| `SENTRY_DSN` | app.env | Optional error tracking |
| `LOG_LEVEL` | app.env | `INFO` |
| `APP_NAME` | app.env, repository variable | The product name in emails and in the web app (the web app's is built in) |
