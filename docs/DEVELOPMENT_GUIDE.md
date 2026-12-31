# Development guide

## Requirements

- Docker with Compose 2.33 or later
- [pnpm](https://pnpm.io/installation) 11 (it downloads the right Node.js version for this project by itself)
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (it downloads Python 3.14)

## Start

```sh
pnpm install                       # also installs the Git hooks
uv sync --directory apps/api
pnpm dev                           # the whole stack, with live reload
```

| Service | Address |
|---|---|
| Web app | http://localhost:3000 (system check: `/status`) |
| API | http://localhost:8000/api/healthz, docs at `/api/docs` |
| Realtime gateway | ws://localhost:8001/ws/doc/{page_id} |
| Email inbox (Mailpit) | http://localhost:18025 |
| PostgreSQL | `localhost:15432`, user, password and database `app` |
| Valkey | `localhost:16379` |
| Object storage (S3) | http://localhost:18333, bucket `app-files`, key `app`, secret `app-secret`. The `migrate` service creates the bucket |

Ports are open on this machine only. They stay below 49152, because Windows reserves random blocks above it. To delete all local data: `docker compose -f infra/compose/compose.dev.yaml down --volumes`.

To run one app outside Docker, copy its `.env.example` (`apps/api/.env`, `apps/web/.env.local`). Both apps refuse to start when a required variable is missing or invalid.

## Commands

| Task | Command |
|---|---|
| Regenerate the API client | `pnpm generate` (after any change to an endpoint or schema; commit the result) |
| New migration | in `apps/api`: `uv run alembic revision --autogenerate -m "add pages"` |
| Apply migrations | in `apps/api`: `uv run alembic upgrade head` (`pnpm dev` does this at startup) |
| Create a local account | in `apps/api`: `uv run python -m scripts.seed` (prints the login; needs `.env`) |
| Add a UI primitive | in `apps/web`: `pnpm dlx shadcn@latest add dialog` |
| Web checks | `pnpm web lint`, `typecheck`, `format:check` |
| API checks | in `apps/api`: `uv run ruff check .`, `uv run mypy`, `uv run lint-imports` |

Tests are described in [TESTING_GUIDE.md](TESTING_GUIDE.md).

## Where code goes

The full rules are in [SYSTEM_ARCHITECTURE §4](SYSTEM_ARCHITECTURE.md#4-repository-structure). ESLint and import-linter enforce them.

- **Web:** `src/app` contains routing only. A feature lives in `src/features/<name>` and is imported through its `index.ts`, or `server.ts` for server-only code. Features don't import each other's internals.
- **API:** a module is `app/modules/<name>` with router → service → repository → models. Business rules belong in services. Services raise the exceptions in `app/core/errors.py` and never build HTTP responses.
- **Transactions:** use `SessionDep`. It commits before the response is sent, so a client is never told that a failed write succeeded.
- **Background tasks:** start them with `Jobs.enqueue`, which waits for the commit. Celery tasks are plain functions that run async code through the worker's bridge (`app/core/worker.py`).
- **Names:** use neutral identifiers (`app`, `@app/web`), never the product name. It is expected to change ([ADR-0016](adr/0016-brand-neutral-identifiers.md)).

## Commits

Work on a feature branch with [Conventional Commits](https://www.conventionalcommits.org/). The pre-commit hook formats and lints staged files. CI repeats every check.

## Dependencies

- Only permissive licenses are allowed ([ADR-0014](adr/0014-license-driven-dependency-choices.md)). CI checks this.
- pnpm refuses packages published less than 24 hours ago, as protection against hijacked releases. If an install fails for that reason, use an older version instead of adding an exception.
- Two versions are held back until their tools catch up: TypeScript 6.0 and ESLint 9.
