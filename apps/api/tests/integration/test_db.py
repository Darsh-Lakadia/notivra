"""The unit of work and keyset pagination, on a table that exists only for these tests."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi import Query
from httpx import AsyncClient
from sqlalchemy import ForeignKey, MetaData, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import Settings
from app.core.db import Database, SessionDep, after_commit
from app.core.errors import Conflict
from app.core.ids import new_id
from app.core.pagination import CursorPage, PageParams, fetch_page
from app.main import create_app
from tests.client import running_client


class ScratchBase(DeclarativeBase):
    """Separate metadata, so Alembic never sees these tables."""

    metadata = MetaData()


class Item(ScratchBase):
    __tablename__ = "scratch_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    rank: Mapped[int]
    # Checked at COMMIT, which lets a test make the commit itself fail.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scratch_items.id", deferrable=True, initially="DEFERRED")
    )


@pytest.fixture(autouse=True)
async def scratch_table(database: Database) -> AsyncIterator[None]:
    async with database.engine.begin() as connection:
        await connection.run_sync(ScratchBase.metadata.create_all)
    yield
    async with database.engine.begin() as connection:
        await connection.run_sync(ScratchBase.metadata.drop_all)


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)

    @app.post("/items", status_code=201)
    async def create(session: SessionDep, parent_id: uuid.UUID | None = None) -> None:
        session.add(Item(rank=1, parent_id=parent_id))

    @app.post("/items/conflict")
    async def create_then_fail(session: SessionDep) -> None:
        session.add(Item(rank=1))
        await session.flush()
        raise Conflict

    @app.get("/items")
    async def list_items(
        session: SessionDep, params: Annotated[PageParams, Query()]
    ) -> CursorPage[int]:
        items, cursor = await fetch_page(
            session, select(Item), keys=[Item.rank, Item.id], params=params
        )
        return CursorPage(data=[item.rank for item in items], next_cursor=cursor)

    async with running_client(app) as client:
        yield client


async def _count(database: Database) -> int:
    async with database.sessions() as session:
        return await session.scalar(select(func.count()).select_from(Item)) or 0


async def test_success_commits(client: AsyncClient, database: Database) -> None:
    assert (await client.post("/items")).status_code == 201
    assert await _count(database) == 1


async def test_domain_error_rolls_back(client: AsyncClient, database: Database) -> None:
    assert (await client.post("/items/conflict")).status_code == 409
    assert await _count(database) == 0


@pytest.mark.parametrize("fails", [False, True])
async def test_follow_up_work_runs_only_after_a_commit(database: Database, *, fails: bool) -> None:
    visible: list[int] = []

    async def look() -> None:
        visible.append(await _count(database))

    async def work() -> None:
        async with database.unit_of_work() as session:
            session.add(Item(rank=1))
            after_commit(session, look)
            assert visible == []
            if fails:
                raise Conflict

    if fails:
        with pytest.raises(Conflict):
            await work()
    else:
        await work()

    assert visible == ([] if fails else [1])


async def test_failed_commit_is_never_reported_as_success(
    client: AsyncClient, database: Database
) -> None:
    response = await client.post("/items", params={"parent_id": str(uuid.uuid7())})

    assert response.status_code == 500
    assert await _count(database) == 0


async def test_keyset_pagination_visits_every_row_once(
    client: AsyncClient, database: Database
) -> None:
    # Duplicate ranks make the ID tie-breaker matter.
    ranks = [3, 1, 2, 2, 2, 1, 3]
    async with database.sessions.begin() as session:
        session.add_all([Item(rank=rank) for rank in ranks])

    seen: list[int] = []
    cursor: str | None = None
    pages = 0
    while pages == 0 or cursor:
        params = {"limit": 3} | ({"cursor": cursor} if cursor else {})
        page = (await client.get("/items", params=params)).json()
        seen += page["data"]
        cursor = page["next_cursor"]
        pages += 1

    assert seen == sorted(ranks)
    assert pages == 3


async def test_descending_pagination(database: Database) -> None:
    async with database.sessions.begin() as session:
        session.add_all([Item(rank=rank) for rank in (1, 2, 3)])

    async with database.sessions() as session:
        first, cursor = await fetch_page(
            session,
            select(Item),
            keys=[Item.rank, Item.id],
            params=PageParams(limit=2),
            descending=True,
        )
        second, end = await fetch_page(
            session,
            select(Item),
            keys=[Item.rank, Item.id],
            params=PageParams(limit=2, cursor=cursor),
            descending=True,
        )

    assert [item.rank for item in first + second] == [3, 2, 1]
    assert end is None


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"cursor": "garbage"}])
async def test_invalid_page_parameters(client: AsyncClient, params: dict[str, str]) -> None:
    assert (await client.get("/items", params=params)).status_code == 422


async def test_concurrent_requests_use_separate_transactions(
    client: AsyncClient, database: Database
) -> None:
    responses = await asyncio.gather(
        *(client.post("/items" if n % 2 else "/items/conflict") for n in range(20))
    )

    assert sorted(response.status_code for response in responses) == [201] * 10 + [409] * 10
    assert await _count(database) == 10
