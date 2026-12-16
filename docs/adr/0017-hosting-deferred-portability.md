# ADR-0017: Hosting decision deferred; portability constraints

- **Status:** Accepted (provider: **deferred**)
- **Date:** 2026-12-16

## Context
The owner has deferred the hosting choice. All options are compared in [HOSTING_EVALUATION.md](../HOSTING_EVALUATION.md).

## Decision
Until a provider is chosen, the system must:
1. Run entirely from OCI images with Docker Compose.
2. Use only plain PostgreSQL (with standard extensions), the Redis protocol, the S3 API, and SMTP or an HTTP email API.
3. Take all endpoints and credentials from environment variables.
4. Be able to move between hosts with `pg_dump`/`pg_restore`, an rclone sync and DNS, with no code changes.

## Consequences
- No provider-specific SDKs or features: Supabase Auth, Vercel KV, Cloudflare Durable Objects and similar are all out.
- Staging (Phase 4) needs a provider decision first. That gets its own short ADR when it happens.
