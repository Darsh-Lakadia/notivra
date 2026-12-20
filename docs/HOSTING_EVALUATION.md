# Hosting Evaluation

| | |
|---|---|
| Status | **Decision deferred.** This document holds every option, so the choice can be made later ([ADR-0017](adr/0017-hosting-deferred-portability.md)) |
| Facts verified on | 2026-12-16, from official pricing and docs pages (links below). ⚠ marks things that could not be confirmed on an official page |
| Re-verify | Before choosing. Free tiers change often: in 2026 Oracle halved its free Ampere A1 allowance and Fly.io replaced its free allowance |
| Project context | Personal, open-source project. Non-commercial terms (such as Vercel Hobby) are therefore allowed |

---

## 1. What the app needs from a host

| Need | Why it matters |
|---|---|
| **Long-lived WebSockets** (hours) | Yjs collaboration and the save-status/presence channel. Hosts that cut connections after 5 or 60 minutes force constant reconnects |
| **An always-on background worker** | Exports, imports, document data derivation, thumbnails, email |
| **Redis-protocol broker and cache** | Celery, pub/sub fan-out, rate limits. Hosts that bill per command are a poor fit for Celery's polling |
| **PostgreSQL with `ltree`, `pg_trgm`, `btree_gin`, `unaccent`, `citext`** | Core schema ([DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)). `ltree` only while migrations run |
| **S3-compatible object storage** | Files, exports, backups |
| **Transactional email** | Verification, password reset, invitations |
| **No sleeping** | Cold starts of about a minute break the "works from any device" experience |

## 2. Categories

| Category | Items |
|---|---|
| **Free and open-source software** | Every component of the stack: PostgreSQL, Valkey, SeaweedFS, Caddy, Next.js, FastAPI, Celery, and so on |
| **Free self-hosted infrastructure** | Your own machine, or a VPS you control, running Docker Compose. You are responsible for uptime and backups |
| **Free cloud tiers** | Neon, Oracle Always Free, Cloudflare R2/Workers, Tigris, Backblaze B2 (first 10 GB), Resend, Vercel Hobby, Render Free. **Not permanent; terms can change** |
| **Paid (flat)** | VPS (Hetzner and similar), domain name |
| **Usage-based** | R2/B2 beyond the free allowance, Neon paid plans, Railway, Fly.io, Cloud Run, Amazon SES |

## 3. Provider facts

### 3.1 PostgreSQL

| Provider | Free limits | Idle / deletion | Backups | Card | Verdict |
|---|---|---|---|---|---|
| [Neon](https://neon.com/pricing) | 1 GB per project, 100 CU-hours per project per month, up to 2 CU, 5 GB egress, pooled connections | Scales to zero after 5 min (wakes in about a few hundred ms). Not deleted. Hitting the compute or egress cap suspends the project until the next month | **6 h history**, 1 manual snapshot | No | Good for dev and staging. An always-active app can use up 100 CU-hours |
| [Supabase](https://supabase.com/pricing) | 500 MB, shared CPU, 5 GB egress, 2 projects | **Paused after 1 week idle** ([docs](https://supabase.com/docs/guides/platform/free-plan-pausing)) | None | ⚠ | Not as the primary database |
| [Aiven](https://aiven.io/docs/products/postgresql/concepts/pg-free-tier) | 1 CPU, 1 GB RAM, 1 GB disk, **20 connections** | May be powered off when inactive | 1 disaster-recovery backup | No | Fallback only |
| [Render](https://render.com/docs/free) | 1 GB | **Expires after 30 days** | None | ⚠ | No |
| [Prisma Postgres](https://www.prisma.io/pricing) | 2 GB, 200k operations per month | ⚠ | 12 h point-in-time recovery | No | Billing per operation doesn't fit a chatty realtime app |
| Self-hosted (on the VPS) | Limited only by disk | — | **WAL-G point-in-time recovery to object storage**, which we set up ourselves | — | Best value on a VPS. Needs the backup setup in §6 |

### 3.2 Redis-protocol (Valkey/Redis)

| Provider | Free limits | Verdict |
|---|---|---|
| [Upstash](https://upstash.com/pricing/redis) | 250 MB, **500K commands per month** | **Not suitable as a Celery broker**: its polling uses up the quota |
| [Redis Cloud](https://redis.io/docs/latest/operate/rc/subscriptions/view-essentials-subscription/essentials-plan-details/) | 30 MB, 30 connections, 100 ops/s | Development only |
| Aiven Valkey | 1 CPU / 1 GB, may power off when idle ⚠ | Fallback |
| **Self-hosted Valkey** (container next to the app) | Limited by RAM | **Recommended** on any VM option |

### 3.3 Object storage (all S3-compatible, so lock-in is low)

| Provider | Free allowance | Egress | Card | Verdict |
|---|---|---|---|---|
| [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/) | 10 GB-month, 1M Class A and 10M Class B operations | **Free** | ⚠ Yes, according to community threads | **Recommended** for files |
| [Backblaze B2](https://www.backblaze.com/cloud-storage/pricing) | First 10 GB, then about $6.95/TB-month | Free up to 3× stored data | Yes | **Recommended as the second provider for backups** |
| [Tigris](https://www.tigrisdata.com/pricing/) | 5 GB, 10k PUT and 100k GET per month | Free | **No** | Good free option without a card |
| [Supabase Storage](https://supabase.com/pricing) | 1 GB, **50 MB maximum file size** | Within 5 GB | — | No |
| [AWS S3](https://aws.amazon.com/free/) | New accounts get credits; the Free plan **ends after 6 months** or when credits run out | Paid | ⚠ | No, not free long-term |

### 3.4 Compute and app hosting

| Host | Free tier | Limits | WebSockets | Verdict |
|---|---|---|---|---|
| [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | **Ampere A1: 2 OCPU / 12 GB** (cut from 4/24 in 2026, [report](https://linuxiac.com/oracle-quietly-cuts-free-tier-ampere-a1-resources-in-half/)), 200 GB block storage, 10 TB egress | **Idle reclamation**: if CPU, network and memory 95th-percentile usage all stay below 20% over 7 days. Capacity at signup is often limited. Home region only | Full VM, so anything works | **Only realistic $0 option for the whole backend.** Not reliable enough to rely on alone |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | 100 GB transfer, 1M invocations | **Personal or non-commercial only** (fine for this project). Hitting a limit pauses the feature for 30 days | Each connection **closes at 300 s** ([KB](https://vercel.com/kb/guide/do-vercel-serverless-functions-support-websocket-connections)) | OK for the **frontend only**. Breaks Yjs. Needs cross-site cookie setup (see "Note on a split frontend") |
| [Cloudflare Workers](https://developers.cloudflare.com/workers/platform/pricing/) + [OpenNext](https://opennext.js.org/cloudflare) | 100k requests per day, 10 ms CPU per request | Daily reset | Durable Objects only | Frontend only. Python can't run there |
| [Render Free](https://render.com/docs/free) | 750 instance-hours, 512 MB | **Sleeps after 15 min** (about 1 min cold start). **No free workers** | Yes | Demo only |
| [Fly.io](https://docs.fly.io/about/free-plan) | New Free plan: $5/month of usage, **card required** | Going over bills the **whole month** at standard rates | Yes | Possible, but the billing risk is higher |
| [Railway](https://docs.railway.com/reference/pricing/plans) | Free plan: $5/month, services sleep after 5–10 min. Hobby: $5/month including $5 of usage, always on | RAM about $10/GB-month | **Exempt from timeouts** | Good managed option at about $8–15/month |
| [Koyeb](https://www.koyeb.com/docs/reference/instances) | 1 free web service, 0.1 vCPU / 512 MB | Scales to zero after 1 h | ⚠ Unclear | No |
| [Google Cloud Run](https://cloud.google.com/run/pricing) | Request-based free quota | Card required. **60-min WebSocket cap** ([docs](https://docs.cloud.google.com/run/docs/triggering/websockets)); an open socket is billed time | Limited | Poor fit |
| [Hetzner Cloud](https://www.hetzner.com/cloud/cost-optimized/) | Paid: CPX02 (1 vCPU / 1 GB) €5.49 in Helsinki; CX23 (2 vCPU / 4 GB) €5.99 (**out of stock** at check time); CPX12 (2 vCPU / 2 GB) €9.99 | Excludes VAT; 20 TB traffic in the EU | Full VM | **Best value for production** |

### 3.5 Email

| Provider | Free | Notes |
|---|---|---|
| [Resend](https://resend.com/pricing) | 3,000/month, **100/day** | Plenty for a personal project's verification, reset and invite emails |
| [Brevo](https://help.brevo.com/hc/en-us/articles/208580669) | 300/day | Adds a "Sent with Brevo" footer. ⚠ Free transactional API details only confirmed by third parties |
| [Amazon SES](https://aws.amazon.com/ses/pricing/) | Covered only by new-account credits | $0.10 per 1,000 afterwards |
| Any SMTP server | — | The app speaks SMTP, so any provider works |

## 4. Memory sizing (single host, rough estimate)

| Process | RAM |
|---|---|
| Next.js server | 200–300 MB |
| api (2 workers) | 250–350 MB |
| realtime | 150–300 MB (grows with open documents) |
| worker (with WeasyPrint peaks) | 250–600 MB |
| Valkey | 50–100 MB |
| Caddy | about 30 MB |
| PostgreSQL (if self-hosted) | 512 MB–1 GB |
| **Total** | **About 1.5–2.7 GB → a 4 GB host is recommended; 2 GB is the minimum without self-hosted Postgres** |

## 5. Deployment options

### Option A: €0, Oracle Always Free + free services
- **Compute:** an Oracle A1 VM (2 OCPU / 12 GB) running Caddy, web, api, realtime, worker, beat and Valkey in Docker Compose.
- **Database:** self-hosted PostgreSQL on the same VM (200 GB disk is free), or Neon Free.
- **Services:** files on R2 or Tigris, backups to B2 (10 GB free), email through Resend, a free domain or a cheap one.
- **Pros:** no monthly cost, plenty of RAM, persistent WebSockets.
- **Cons:** signup capacity is a lottery, the **7-day idle reclamation** applies, the free tier can be cut again, and there is no support. Back up off the VM.

### Option B: €0, split free tiers
- **Pieces:** frontend on Vercel Hobby; backend on Render Free (web only, sleeps); Neon Free; Redis Cloud 30 MB; R2; Resend.
- **Cons:** no always-on worker (tasks would run inside the API, which is fragile), 1-minute cold starts, WebSocket sleep problems, cross-site cookies. **Demo only. Not recommended.**

### Option C: about €6–12/month, single VPS (recommended for real use)
- **Host:** one VPS with ≥ 4 GB RAM (Hetzner or similar) running everything in Docker Compose behind Caddy, including **self-hosted PostgreSQL 18 with WAL-G point-in-time recovery to R2**.
- **Services:** files on R2, a nightly encrypted `pg_dump` plus a file sync to B2, email through Resend.
- **Cost:** about €6–12/month for the VPS plus about $10–15/year for a domain. Storage stays at $0 until it passes 10 GB on R2, and backups until they pass 10 GB on B2.
- **Pros:** no cold starts and no connection or request caps, a predictable bill, and the setup is identical to local development.
- **Cons:** you maintain the OS (unattended upgrades, firewall, SSH keys). `DEPLOYMENT_GUIDE.md` (Phase 12) will script it.

### Option D: about $8–15/month, managed containers (Railway Hobby)
- **Setup:** web, api/realtime and worker as Railway services; Valkey as a Railway service; Neon (free or paid) or Railway Postgres; R2; Resend.
- **Pros:** no server to maintain, WebSockets exempt from timeouts.
- **Cons:** usage-based billing and more vendor coupling (configuration lives in Railway). Moving away still only needs the same Docker images.

### Comparison

| | A: Oracle free | B: Split free | C: VPS | D: Railway |
|---|---|---|---|---|
| Monthly cost | €0 | €0 | ~€6–12 | ~$8–15 (usage-based) |
| Always-on WebSockets | ✓ | ✗ (sleeps) | ✓ | ✓ |
| Always-on worker | ✓ | ✗ | ✓ | ✓ |
| Point-in-time recovery | ✓ (self-set-up) | ✗ | ✓ (self-set-up) | Depends on the database choice |
| Risk of losing the free tier | **High** | High | None | Low |
| Ops effort | Medium | Low | Medium | Low |
| Lock-in | Low | Medium | Low | Low–medium |

**Recommendation when you're ready to decide:**
- **Option C for production.**
- **Option A** if €0 is a hard requirement, accepting its risks.
- Staging can run on Option A, or on a second small VPS.

### Note on a split frontend (Vercel or Cloudflare for `web`)

If the frontend lives on a different host from the API, it must still be **same-site**: serve `app.example.com` and `api.example.com` from one registrable domain, set cookies with `Domain=example.com`, and configure CORS with credentials for the app origin. Keeping everything behind one Caddy instance avoids this, which is why Options A and C co-locate everything.

## 6. Backup plan per option

| Option | PostgreSQL | Files |
|---|---|---|
| A / C (self-hosted Postgres) | WAL-G continuous archiving to R2 (point-in-time recovery) + nightly `pg_dump` to B2 | R2 versioning + weekly rclone sync to B2 |
| Neon (any option) | Neon's 6 h history + **nightly `pg_dump` to R2/B2** (required, because the history is short) | Same |
| D (Railway Postgres) | Railway backups ⚠ + nightly `pg_dump` to B2 | Same |

## 7. Migrating between hosts

1. Put the app in maintenance mode, which stops writes (one environment flag served by Caddy and the API).
2. Run `pg_dump -Fc` and then `pg_restore` on the target. For a large database, use logical replication to keep downtime short.
3. Object storage: rclone sync, or keep the same bucket. The S3 endpoint is configuration.
4. Point the environment variables at the new services, run `alembic upgrade head`, start the containers.
5. Switch DNS (lower the TTL a day ahead), verify `/api/readyz`, leave maintenance mode.

No code changes are needed for any move between options A–D.
