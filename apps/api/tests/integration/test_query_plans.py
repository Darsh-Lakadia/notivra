"""The main screens' queries can use an index on every table that grows with the content.

Test data is small, so PostgreSQL would read whole tables anyway. With sequential scans made as
expensive as possible, a plan that still reads a whole table has no index it could use: with
millions of rows, that query would be slow (NFR-PERF-01 to 06).
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import event, text

from app.core.db import Database
from app.core.ids import new_id
from tests.integration.test_pages import create
from tests.integration.test_permissions import COMMENT

# Tables that grow with the content. The others hold a few rows per workspace or person.
LARGE_TABLES = {
    "comment_threads",
    "comments",
    "document_references",
    "document_updates",
    "documents",
    "favorites",
    "files",
    "jobs",
    "notifications",
    "page_permissions",
    "page_revisions",
    "page_visits",
    "pages",
    "row_value_items",
    "row_values",
    "search_chunks",
}

type Statement = tuple[str, Any]


@contextmanager
def captured(app: FastAPI) -> Iterator[list[Statement]]:
    """The SELECT statements the app sends meanwhile, with their parameters."""
    statements: list[Statement] = []
    engine = app.state.database.engine.sync_engine

    def remember(
        _connection: object,
        _cursor: object,
        statement: str,
        parameters: Any,
        _context: object,
        executemany: bool,
    ) -> None:
        if not executemany and statement.lstrip().upper().startswith(("SELECT", "WITH")):
            statements.append((statement, parameters))

    event.listen(engine, "before_cursor_execute", remember)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", remember)


def full_scans(plan: dict[str, Any]) -> Iterator[str]:
    if plan.get("Node Type") == "Seq Scan" and plan.get("Relation Name") in LARGE_TABLES:
        yield str(plan["Relation Name"])
    for child in plan.get("Plans", []):
        yield from full_scans(child)


async def explain(database: Database, statements: list[Statement]) -> dict[str, list[str]]:
    """Statement, shortened, → the large tables its plan reads whole."""
    found: dict[str, list[str]] = {}
    async with database.engine.connect() as connection:
        await connection.execute(text("SET enable_seqscan = off"))
        for statement, parameters in statements:
            result = await connection.exec_driver_sql(
                f"EXPLAIN (FORMAT JSON) {statement}", tuple(parameters or ())
            )
            raw = result.scalar_one()
            plan = (json.loads(raw) if isinstance(raw, str) else raw)[0]["Plan"]
            if tables := sorted(set(full_scans(plan))):
                found[" ".join(statement.split())[:300]] = tables
        await connection.rollback()
    return found


@pytest.mark.usefixtures("storage")
async def test_the_main_screens_can_use_indexes(
    app: FastAPI, ada: AsyncClient, team: str, database: Database
) -> None:
    parent = await create(ada, team, "Handbook")
    child = await create(ada, team, "Welcome", parent)
    await ada.put(f"/pages/{child}/favorite")
    await ada.post(f"/pages/{child}/visit")
    tasks = {"id": str(new_id()), "workspace_id": team, "title": "Tasks", "kind": "database"}
    assert (await ada.post("/pages", json=tasks)).status_code == 201
    await ada.post(f"/databases/{tasks['id']}/rows", json={"id": str(new_id())})
    await ada.post(f"/pages/{child}/comments", json={"id": str(new_id()), "body": COMMENT})

    with captured(app) as statements:
        for path in (
            f"/workspaces/{team}/pages",
            f"/workspaces/{team}/pages?parent_id={parent}",
            f"/workspaces/{team}/favorites",
            f"/workspaces/{team}/recent",
            f"/workspaces/{team}/notifications",
            f"/pages/{child}",
            f"/pages/{child}/backlinks",
            f"/pages/{child}/comments",
            f"/search?q=Welcome&workspace_id={team}",
            f"/search/suggest?q=Wel&workspace_id={team}",
            f"/databases/{tasks['id']}",
        ):
            assert (await ada.get(path)).status_code == 200, path
        query = await ada.post(f"/databases/{tasks['id']}/query", json={})
        assert query.status_code == 200, query.text

    assert statements
    assert await explain(database, statements) == {}
