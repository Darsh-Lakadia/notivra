# ADR-0013: Celery with a Valkey broker for background jobs

- **Status:** Accepted
- **Date:** 2026-12-16

## Decision
- **Celery 5.7** with Valkey as broker and result backend.
- Separate queues: `realtime`, `default`, `files`, `exports`, `maintenance`.
- Celery beat for schedules.
- **Async bridge:** one event loop per worker process, so tasks reuse the async services. There is no duplicate sync data layer.
- **Retries:** tasks are idempotent (they re-read state by ID), retry with exponential backoff, use `acks_late` for long jobs, and have time limits.

## Alternatives considered
- **Taskiq.** Natively async and integrates with FastAPI, but less mature. The main alternative if the async bridge causes problems.
- **arq / Dramatiq.** Smaller ecosystems, or sync-first.
- **FastAPI BackgroundTasks.** Runs in-process, so jobs are lost on restart. Not acceptable.

## Consequences
- A mature ecosystem: Flower, retries, routing.
- The sync/async bridge needs care and its own tests.
