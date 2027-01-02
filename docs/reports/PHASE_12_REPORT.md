# Phase 12 report: production deployment

2027-01-02. Everything needed to run the app in production is in the repository and checked in CI. The acceptance checks need a real server, and no host has been chosen yet (ADR-0017). So M12.1 to M12.3 are **blocked on a host**, not complete. [DEPLOYMENT_GUIDE](../DEPLOYMENT_GUIDE.md) lists what to buy and set, step by step.

## What is ready

| Area | What it does |
|---|---|
| Server | `bootstrap.sh` prepares a fresh Ubuntu or Debian server: Docker, a firewall with only SSH and the web, key-only SSH without root, fail2ban, automatic security updates, a deploy user and the backup timer |
| Services | `compose.prod.yaml`: Caddy, PostgreSQL with WAL-G, Valkey, a migration step, the API (2 processes), the realtime gateway, the worker (memory-limited), the scheduler and the web app. Only Caddy publishes ports. Health checks on every service, and log rotation |
| HTTPS | Caddy gets and renews Let's Encrypt certificates, serves HTTP/3, sets HSTS, routes `/api`, `/ws` and the web app on one origin, and has a maintenance mode |
| Releases | After CI passes on `main`: images tagged with the commit are pushed to the GitHub container registry, scanned by Trivy, and deployed over SSH. The deploy waits for the health checks and starts the previous release again when they fail. A manual run deploys any earlier release, as a rollback |
| Database rights | Migrations run as the owner. The app runs as `app_runtime`: no schema changes, and the audit log can only grow |
| Backups | WAL-G point-in-time recovery for 7 days; an encrypted nightly dump and a weekly copy of the files at a second provider; a ping to a dead man's switch |
| Restore drill | Every week, a workflow restores the latest backup on a CI machine, replays the WAL and checks the data |
| Monitoring | Optional error reports to GlitchTip or Sentry (no personal data); an uptime check every 15 minutes; GitHub emails on failures |

## Checked in CI

From the CI run of pull request #11:

| Check | Result |
|---|---|
| API tests, including the runtime role's rights and the error-reporting settings | 847 passed |
| The database image: WAL-G runs, and the runtime role is created | Passed: WAL-G v3.0.10, `app_runtime` present |
| The production Compose file renders with the templates | Valid (`docker compose config`) |
| Web, end-to-end, image builds, licenses, secrets | Web 280 passed, end-to-end 52 passed, scale 3 passed; the rest clean |

## What needs a server

These are the acceptance checks of the roadmap. None can run without a host:

| Milestone | Check | How, once there is a server |
|---|---|---|
| M12.1 | A release with a migration deploys without failed requests | Merge a migration; watch `/api/readyz` and an open editor during the deploy |
| M12.1 | A failing release rolls back | Deploy a commit whose API does not start; the previous release must be back within 5 minutes |
| M12.2 | A restore drill passes | Turn on `RESTORE_DRILL` and run the workflow |
| M12.2 | An alert fires when the API is stopped | `docker compose stop api`; the uptime check and the outside monitor must alert |
| M12.3 | The app works from outside | An external network, mobile data, a second device, a screen reader (NVDA, VoiceOver) |
| M12.3 | The end-to-end suite passes against production | With a test account |
| M11.1 (moved) | Load test, Lighthouse, bundle sizes | `loadtests/locustfile.py` against the server; Lighthouse on the main screens |

## Changes from the plan

See "Changes made during Phase 12" in the roadmap. In short:

- Deploys restart each service in place and Caddy holds requests meanwhile. Blue-green would need about twice the memory.
- GlitchTip or Sentry is a setting, not a service on the server.
- ClamAV is documented but not included.
- The same files run staging and production.

## What you need to do

1. Choose a server (4 GB of memory at least), a domain, S3-compatible storage (files and backups), a second backup provider, and an SMTP service.
2. Run `bootstrap.sh` on the server, and put the five settings files in `/srv/app` (templates in `infra/compose`).
3. In GitHub, create the `production` environment with the four `DEPLOY_*` secrets, and set `APP_DOMAIN`, `DEPLOY_ENABLED` and `APP_NAME`.
4. Run the Release workflow once, then the checks above.
