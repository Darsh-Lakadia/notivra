"""Large workspaces stay fast: the sidebar with 10,000 pages (NFR-PERF-02), search over 1,000,000
chunks (NFR-PERF-05) and a database with 100,000 rows (NFR-PERF-06).

They take minutes, so they are left out of `pytest` and run in CI's `scale` job:
`uv run pytest -m scale`.

The pages are copies of one page made through the API, inserted with SQL in one statement. CI
machines are shared and slower than a server, so a test fails at four times its target; the
measured times go to the job's summary.
"""

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text

from app.core.db import Database
from tests.integration.test_databases import create_database, prop, row
from tests.integration.test_pages import create
from tests.integration.test_query_plans import Statement, captured

pytestmark = pytest.mark.scale

ROWS = 100_000
PAGES = 10_000
SEARCHED_PAGES = 50_000
CHUNKS_PER_PAGE = 20
RUNS = 20
TIMEOUT_S = 30


async def columns(database: Database, table: str) -> list[str]:
    async with database.engine.connect() as connection:
        result = await connection.execute(
            text(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = 'public' AND table_name = :table AND is_generated = 'NEVER'"
                " ORDER BY ordinal_position"
            ),
            {"table": table},
        )
        return list(result.scalars())


async def copy_page(database: Database, template: str, copies: int, number: str | None) -> None:
    """Copies of the template page or row. Each row gets a number of its own from 0 to 996."""
    replaced = {
        "id": "n.id",
        "path": "array_replace(p.path, p.id, n.id)",
        "position": "p.position || lpad(n.i::text, 7, '0')",
        "title": "'Row ' || n.i",
    }
    page_columns = await columns(database, "pages")
    pages = ", ".join(replaced.get(column, f"p.{column}") for column in page_columns)
    value_columns = await columns(database, "row_values")
    values = ", ".join(
        {
            "row_id": "n.id",
            "value_number": "CASE WHEN v.property_id::text = :number THEN n.i % 997"
            " ELSE v.value_number END",
        }.get(column, f"v.{column}")
        for column in value_columns
    )
    async with database.engine.begin() as connection:
        await connection.execute(
            text(
                "CREATE TEMP TABLE new_rows ON COMMIT DROP AS"
                " SELECT gen_random_uuid() AS id, i FROM generate_series(1, :rows) AS i"
            ),
            {"rows": copies},
        )
        await connection.execute(
            text(
                f"INSERT INTO pages ({', '.join(page_columns)})"  # noqa: S608 - column names
                f" SELECT {pages} FROM pages AS p CROSS JOIN new_rows AS n WHERE p.id = :template"
            ),
            {"template": template},
        )
        await connection.execute(
            text(
                f"INSERT INTO row_values ({', '.join(value_columns)})"  # noqa: S608 - column names
                f" SELECT {values} FROM row_values AS v CROSS JOIN new_rows AS n"
                " WHERE v.row_id = :template"
            ),
            {"template": template, "number": number or ""},
        )
    # Committed: statistics from an ANALYZE that is rolled back are thrown away, and the
    # planner would think the new rows are not there.
    async with database.engine.begin() as connection:
        await connection.execute(text("ANALYZE pages, row_values"))


def p95(milliseconds: list[float]) -> float:
    ordered = sorted(milliseconds)
    return ordered[max(0, round(0.95 * len(ordered)) - 1)]


async def measure(
    name: str, request: Callable[[], Awaitable[Response]], app: FastAPI, database: Database
) -> float:
    """The p95 of RUNS requests, after two that warm the caches.

    A request that takes longer than TIMEOUT_S fails the test with the plans of its queries.
    """
    times = []
    for run in range(RUNS + 2):
        with captured(app) as statements:
            started = time.perf_counter()
            try:
                response = await asyncio.wait_for(request(), TIMEOUT_S)
            except TimeoutError:
                plans = await explain_plans(database, statements)
                # Printed now: the summary at the end would wait for the query to stop.
                print(f"{name} took more than {TIMEOUT_S} s:\n{plans}", flush=True)  # noqa: T201
                await cancel_queries(database)
                pytest.fail(f"{name} took more than {TIMEOUT_S} s")
        elapsed = (time.perf_counter() - started) * 1000
        assert response.status_code == 200, response.text
        found = response.json()
        assert found["data"] if isinstance(found, dict) else found
        if run >= 2:
            times.append(elapsed)
    result = p95(times)
    print(f"{name}: {result:.0f} ms", flush=True)  # noqa: T201
    return result


async def cancel_queries(database: Database) -> None:
    async with database.engine.connect() as connection:
        await connection.execute(
            text(
                "SELECT pg_cancel_backend(pid) FROM pg_stat_activity"
                " WHERE state = 'active' AND pid <> pg_backend_pid()"
                " AND datname = current_database()"
            )
        )


async def explain_plans(database: Database, statements: list[Statement]) -> str:
    plans = []
    async with database.engine.connect() as connection:
        for statement, parameters in statements:
            result = await connection.exec_driver_sql(
                f"EXPLAIN {statement}", tuple(parameters or ())
            )
            plan = "\n".join(str(line) for line in result.scalars())
            plans.append(f"{' '.join(statement.split())[:500]}\n{plan}")
    return "\n\n".join(plans)


def report(title: str, measured: dict[str, float], target_ms: int) -> None:
    table = "\n".join(f"| {name} | {ms:.0f} ms |" for name, ms in measured.items())
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        heading = f"### {title} (p95, target {target_ms} ms)\n\n| Request | p95 |\n|---|---|\n"
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"{heading}{table}\n\n")
    print(table)  # noqa: T201
    assert all(ms < 4 * target_ms for ms in measured.values()), measured


async def test_the_sidebar_with_10k_pages(
    app: FastAPI, ada: AsyncClient, team: str, database: Database
) -> None:
    parent = await create(ada, team, "Archive")
    template = await create(ada, team, "Note", parent)
    await copy_page(database, template, PAGES, None)
    await create(ada, team, "Inbox")

    inside = f"a page with {PAGES:,} pages inside"
    measured = {
        "top level": await measure(
            "top level", lambda: ada.get(f"/workspaces/{team}/pages"), app, database
        ),
        inside: await measure(
            inside,
            lambda: ada.get(f"/workspaces/{team}/pages", params={"parent_id": parent}),
            app,
            database,
        ),
    }
    report(f"Sidebar with {PAGES:,} pages", measured, 100)


async def add_chunks(database: Database, parent: str) -> str:
    """CHUNKS_PER_PAGE chunks for every page in `parent`, and the word that is in about 8,000.

    The chunks share 1,000 bodies of 40 words, taken from 5,000 made-up ones. One chunk of the
    page "Row 4242" also has "quartzite". The search index is built once the rows are in, which
    is many times faster than adding a million rows to it one by one.
    """
    started = time.perf_counter()
    async with database.engine.begin() as connection:
        await connection.execute(text("SET LOCAL maintenance_work_mem = '256MB'"))
        await connection.execute(text("DROP INDEX ix_search_chunks_tsv"))
        await connection.execute(
            text(
                "CREATE TEMP TABLE words ON COMMIT DROP AS SELECT i,"
                " substr(md5(i::text), 1, 5 + i % 5) AS word FROM generate_series(0, 4999) AS i"
            )
        )
        await connection.execute(
            text(
                "CREATE TEMP TABLE bodies ON COMMIT DROP AS"
                " SELECT picks.b, string_agg(words.word, ' ') AS body FROM ("
                "  SELECT b, floor(random() * 5000)::int AS k"
                "  FROM generate_series(0, 999) AS b, generate_series(1, 40) AS n"
                " ) AS picks JOIN words ON words.i = picks.k GROUP BY picks.b"
            )
        )
        await connection.execute(
            text(
                "INSERT INTO search_chunks (page_id, chunk_no, title, body)"
                " SELECT p.id, c, CASE WHEN c = 0 THEN p.title END,"
                "  bodies.body"
                "  || CASE WHEN p.title = 'Row 4242' AND c = 7 THEN ' quartzite' ELSE '' END"
                " FROM pages AS p CROSS JOIN generate_series(0, :last) AS c"
                " JOIN bodies ON bodies.b = (hashtext(p.id::text || c) & 2147483647) % 1000"
                " WHERE p.parent_id = :parent"
                # The template page was indexed when it was made.
                " ON CONFLICT (page_id, chunk_no) DO NOTHING"
            ),
            {"parent": parent, "last": CHUNKS_PER_PAGE - 1},
        )
        inserted = time.perf_counter()
        # As the model defines it.
        await connection.execute(
            text("CREATE INDEX ix_search_chunks_tsv ON search_chunks USING gin (tsv)")
        )
    async with database.engine.begin() as connection:
        await connection.execute(text("ANALYZE pages, search_chunks"))
        common = await connection.scalar(text("SELECT substr(md5('42'), 1, 5 + 42 % 5)"))
    print(  # noqa: T201
        f"chunks: {inserted - started:.0f} s to insert, "
        f"{time.perf_counter() - inserted:.0f} s to index",
        flush=True,
    )
    return str(common)


async def test_search_over_a_million_chunks(
    app: FastAPI, ada: AsyncClient, team: str, database: Database
) -> None:
    parent = await create(ada, team, "Library")
    template = await create(ada, team, "Book", parent)
    await copy_page(database, template, SEARCHED_PAGES - 1, None)
    common = await add_chunks(database, parent)

    def search(q: str) -> Callable[[], Awaitable[Response]]:
        return partial(ada.get, "/search", params={"q": q, "workspace_id": team})

    requests: dict[str, Callable[[], Awaitable[Response]]] = {
        "a word in one chunk": search("quartzite"),
        "a word in about 8,000 chunks": search(common),
        "two words": search(f"{common} Row"),
        "titles as one types": partial(
            ada.get, "/search/suggest", params={"q": "Row 424", "workspace_id": team}
        ),
    }
    measured = {
        name: await measure(name, request, app, database) for name, request in requests.items()
    }
    report(f"Search over {SEARCHED_PAGES * CHUNKS_PER_PAGE:,} chunks", measured, 300)


async def test_filtering_and_sorting_100k_rows(
    app: FastAPI, ada: AsyncClient, database: Database
) -> None:
    tasks = await create_database(ada)
    points = await prop(ada, tasks, "Points", "number")
    status = await prop(ada, tasks, "Status", "select", options=[{"name": "Open"}])
    open_ = status["options"][0]["id"]
    template = await row(ada, tasks, **{points["id"]: 1, status["id"]: open_})
    await copy_page(database, template["id"], ROWS, points["id"])

    queries: dict[str, dict[str, Any]] = {
        "sorted by a number": {"sorts": [{"property_id": points["id"], "direction": "descending"}]},
        "filtered by a number, sorted": {
            "filter": {
                "conditions": [
                    {"property_id": points["id"], "operator": "greater_than", "value": 900}
                ]
            },
            "sorts": [{"property_id": points["id"]}],
        },
        "filtered by an option": {
            "filter": {
                "conditions": [{"property_id": status["id"], "operator": "equals", "value": open_}]
            }
        },
        "searched by title": {"search": "Row 4242"},
    }
    measured = {}
    for name, body in queries.items():
        query = partial(ada.post, f"/databases/{tasks}/query", json=body)
        measured[name] = await measure(name, query, app, database)
    report(f"Database queries over {ROWS:,} rows", measured, 300)
