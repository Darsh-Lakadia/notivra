"""Databases: properties, values, queries, relations, rollups and formulas."""

import uuid
from typing import Any

from httpx import AsyncClient

from app.core.ids import new_id


async def workspace_of(person: AsyncClient) -> str:
    workspace: str = (await person.get("/workspaces")).json()["data"][0]["id"]
    return workspace


async def create_database(
    person: AsyncClient, title: str = "Tasks", workspace: str | None = None
) -> str:
    database = str(new_id())
    body = {
        "id": database,
        "workspace_id": workspace or await workspace_of(person),
        "kind": "database",
        "title": title,
    }
    response = await person.post("/pages", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "database"
    return database


async def schema(person: AsyncClient, database: str) -> dict[str, Any]:
    response = await person.get(f"/databases/{database}")
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


async def prop(
    person: AsyncClient, database: str, name: str, type_: str, **extra: Any
) -> dict[str, Any]:
    response = await person.post(
        f"/databases/{database}/properties", json={"name": name, "type": type_, **extra}
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def row(person: AsyncClient, database: str, **values: Any) -> dict[str, Any]:
    response = await person.post(
        f"/databases/{database}/rows", json={"id": str(new_id()), "values": values}
    )
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


async def set_value(
    person: AsyncClient, row_id: str, property_id: str, value: Any
) -> dict[str, Any]:
    response = await person.put(f"/rows/{row_id}/values/{property_id}", json={"value": value})
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


async def query(person: AsyncClient, database: str, **body: Any) -> list[dict[str, Any]]:
    response = await person.post(f"/databases/{database}/query", json=body)
    assert response.status_code == 200, response.text
    data: list[dict[str, Any]] = response.json()["data"]
    return data


def titles(rows: list[dict[str, Any]]) -> list[str]:
    return [item["title"] for item in rows]


async def test_a_new_database_has_a_title_tags_and_a_table(ada: AsyncClient) -> None:
    database = await create_database(ada)

    found = await schema(ada, database)

    assert [(item["name"], item["type"]) for item in found["properties"]] == [
        ("Name", "title"),
        ("Tags", "multi_select"),
    ]
    assert [(view["name"], view["type"]) for view in found["views"]] == [("Table", "table")]
    # Rows are not in the sidebar.
    title = found["properties"][0]["id"]
    await row(ada, database, **{title: "First"})
    children = (
        await ada.get(
            f"/workspaces/{await workspace_of(ada)}/pages", params={"parent_id": database}
        )
    ).json()
    assert children["data"] == []


async def test_values_of_every_type(ada: AsyncClient) -> None:
    database = await create_database(ada)
    title = (await schema(ada, database))["properties"][0]["id"]
    number = await prop(
        ada, database, "Estimate", "number", config={"format": "number_with_commas"}
    )
    status = await prop(
        ada,
        database,
        "Status",
        "select",
        options=[{"name": "Todo"}, {"name": "Done", "color": "green"}],
    )
    due = await prop(ada, database, "Due", "date")
    done = await prop(ada, database, "Done", "checkbox")
    link = await prop(ada, database, "Link", "url")
    mail = await prop(ada, database, "Mail", "email")
    owner = await prop(ada, database, "Owner", "person")
    me = (await ada.get("/users/me")).json()["id"]
    todo = status["options"][0]["id"]

    created = await row(
        ada,
        database,
        **{
            title: "Write docs",
            number["id"]: 3.5,
            status["id"]: todo,
            due["id"]: {"start": "2026-02-01", "end": "2026-02-03"},
            done["id"]: True,
            link["id"]: "https://example.com",
            mail["id"]: "ada@example.com",
            owner["id"]: [me],
        },
    )

    values = created["values"]
    assert created["title"] == "Write docs"
    assert values[number["id"]] == 3.5
    assert values[status["id"]] == todo
    assert values[due["id"]] == {"start": "2026-02-01", "end": "2026-02-03", "has_time": False}
    assert values[done["id"]] is True
    assert values[link["id"]] == "https://example.com"
    assert values[owner["id"]] == [me]
    page = (await ada.get(f"/pages/{created['id']}")).json()
    assert (page["kind"], page["title"]) == ("row", "Write docs")

    for bad, value in (
        (number, "three"),
        (link, "javascript:alert(1)"),
        (mail, "nope"),
        (status, str(uuid.uuid4())),
        (owner, [str(uuid.uuid4())]),
    ):
        response = await ada.put(f"/rows/{created['id']}/values/{bad['id']}", json={"value": value})
        assert response.status_code == 422, (bad["name"], response.text)


async def test_a_value_somebody_changed_is_not_overwritten(ada: AsyncClient) -> None:
    database = await create_database(ada)
    notes = await prop(ada, database, "Notes", "text")
    created = await row(ada, database, **{notes["id"]: "one"})
    version = created["versions"][notes["id"]]
    await set_value(ada, created["id"], notes["id"], "two")

    stale = await ada.put(
        f"/rows/{created['id']}/values/{notes['id']}",
        json={"value": "three"},
        headers={"If-Match": str(version)},
    )

    assert (stale.status_code, stale.json()["code"]) == (412, "value_changed")


async def test_filters_sorts_search_and_pages_of_results(ada: AsyncClient) -> None:
    database = await create_database(ada)
    title = (await schema(ada, database))["properties"][0]["id"]
    points = await prop(ada, database, "Points", "number")
    kind = await prop(ada, database, "Kind", "select", options=[{"name": "Bug"}, {"name": "Idea"}])
    bug, idea = (option["id"] for option in kind["options"])
    for name, value, option in (
        ("Alpha", 3, bug),
        ("Beta", 1, idea),
        ("Gamma", None, bug),
        ("Delta", 2, None),
    ):
        values: dict[str, Any] = {title: name, points["id"]: value}
        if option:
            values[kind["id"]] = option
        await row(ada, database, **values)

    by_points = await query(
        ada, database, sorts=[{"property_id": points["id"], "direction": "descending"}]
    )
    assert titles(by_points) == ["Alpha", "Delta", "Beta", "Gamma"]
    bugs = {"conditions": [{"property_id": kind["id"], "operator": "equals", "value": bug}]}
    assert sorted(titles(await query(ada, database, filter=bugs))) == ["Alpha", "Gamma"]
    either = {
        "combinator": "or",
        "conditions": [
            {"property_id": points["id"], "operator": "greater_than", "value": 2},
            {"property_id": kind["id"], "operator": "is_empty"},
        ],
    }
    assert sorted(titles(await query(ada, database, filter=either))) == ["Alpha", "Delta"]
    assert titles(await query(ada, database, search="amm")) == ["Gamma"]

    # Pages of two, with empty values last.
    seen: list[str] = []
    cursor = None
    while True:
        body: dict[str, Any] = {"sorts": [{"property_id": points["id"]}], "limit": 2}
        if cursor:
            body["cursor"] = cursor
        page = (await ada.post(f"/databases/{database}/query", json=body)).json()
        seen += titles(page["data"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == ["Beta", "Delta", "Alpha", "Gamma"]

    groups = (
        await ada.post(f"/databases/{database}/groups", json={"property_id": kind["id"]})
    ).json()["data"]
    assert {(group["value"], group["count"]) for group in groups} == {
        (bug, 2),
        (idea, 1),
        (None, 1),
    }
    column = await query(ada, database, group={"property_id": kind["id"], "value": None})
    assert titles(column) == ["Delta"]


async def test_two_way_relations_rollups_and_formulas(ada: AsyncClient) -> None:
    projects = await create_database(ada, "Projects")
    tasks = await create_database(ada, "Tasks")
    project_title = (await schema(ada, projects))["properties"][0]["id"]
    task_title = (await schema(ada, tasks))["properties"][0]["id"]
    hours = await prop(ada, tasks, "Hours", "number")
    relation = await prop(
        ada, tasks, "Project", "relation", config={"database_id": projects}, paired_name="Tasks"
    )
    paired_id = relation["config"]["paired_property_id"]
    total = await prop(
        ada,
        projects,
        "Total hours",
        "rollup",
        config={
            "relation_property_id": paired_id,
            "target_property_id": hours["id"],
            "function": "sum",
        },
    )
    assert total["result_type"] == "number"
    label = await prop(
        ada,
        projects,
        "Label",
        "formula",
        config={"expression": 'concat(prop("Name"), ": ", format(prop("Total hours")), "h")'},
    )
    assert label["result_type"] == "text"

    project = await row(ada, projects, **{project_title: "Launch"})
    first = await row(
        ada, tasks, **{task_title: "Plan", hours["id"]: 2, relation["id"]: [project["id"]]}
    )
    await row(ada, tasks, **{task_title: "Build", hours["id"]: 5, relation["id"]: [project["id"]]})

    launched = (await ada.get(f"/rows/{project['id']}")).json()
    assert len(launched["values"][paired_id]) == 2
    assert launched["values"][total["id"]] == 7
    assert launched["values"][label["id"]] == "Launch: 7h"

    await set_value(ada, first["id"], hours["id"], 10)
    assert (await ada.get(f"/rows/{project['id']}")).json()["values"][total["id"]] == 15
    await set_value(ada, first["id"], relation["id"], [])
    updated = (await ada.get(f"/rows/{project['id']}")).json()
    assert updated["values"][total["id"]] == 5
    assert len(updated["values"][paired_id]) == 1

    # Renaming a property keeps the formula working.
    renamed = await ada.patch(f"/properties/{total['id']}", json={"name": "Hours"})
    assert renamed.status_code == 200
    formula = next(
        item for item in (await schema(ada, projects))["properties"] if item["id"] == label["id"]
    )
    assert 'prop("Hours")' in formula["config"]["expression"]
    assert formula["problem"] is None


async def test_formulas_that_cannot_work_are_refused(ada: AsyncClient) -> None:
    database = await create_database(ada)
    for expression, code in (('prop("Nope")', "invalid_formula"), ("1 +", "invalid_formula")):
        response = await ada.post(
            f"/databases/{database}/properties",
            json={"name": "F", "type": "formula", "config": {"expression": expression}},
        )
        assert (response.status_code, response.json()["code"]) == (422, code)
    first = await prop(ada, database, "A", "formula", config={"expression": "1"})
    await prop(ada, database, "B", "formula", config={"expression": 'prop("A") + 1'})
    cycle = await ada.patch(
        f"/properties/{first['id']}", json={"config": {"expression": 'prop("B")'}}
    )
    assert (cycle.status_code, cycle.json()["code"]) == (422, "invalid_formula")


async def test_changing_a_type_converts_values(ada: AsyncClient) -> None:
    database = await create_database(ada)
    field = await prop(ada, database, "Size", "text")
    small = await row(ada, database, **{field["id"]: "12"})
    other = await row(ada, database, **{field["id"]: "Large, Red"})

    as_number = await ada.patch(f"/properties/{field['id']}", json={"type": "number"})
    assert as_number.status_code == 200, as_number.text
    assert (await ada.get(f"/rows/{small['id']}")).json()["values"][field["id"]] == 12
    assert field["id"] not in (await ada.get(f"/rows/{other['id']}")).json()["values"]

    await ada.patch(f"/properties/{field['id']}", json={"type": "text"})
    await set_value(ada, other["id"], field["id"], "Large, Red")
    as_tags = (await ada.patch(f"/properties/{field['id']}", json={"type": "multi_select"})).json()
    names = {option["id"]: option["name"] for option in as_tags["options"]}
    values = (await ada.get(f"/rows/{other['id']}")).json()["values"][field["id"]]
    assert [names[item] for item in values] == ["Large", "Red"]


async def test_views_and_duplicates(ada: AsyncClient) -> None:
    database = await create_database(ada)
    status = await prop(ada, database, "Status", "select", options=[{"name": "Open"}])
    board = await ada.post(
        f"/databases/{database}/views",
        json={"name": "Board", "type": "board", "config": {"group_by": status["id"]}},
    )
    assert board.status_code == 201
    only = (await schema(ada, database))["views"][0]["id"]
    await ada.delete(f"/views/{board.json()['id']}")
    last = await ada.delete(f"/views/{only}")
    assert (last.status_code, last.json()["code"]) == (409, "last_view")

    await row(ada, database, **{status["id"]: status["options"][0]["id"]})
    copy = (await ada.post(f"/pages/{database}/duplicate", json={"include_subpages": True})).json()
    copied = await schema(ada, copy["id"])
    copied_status = next(item for item in copied["properties"] if item["name"] == "Status")
    assert copied_status["id"] != status["id"]
    rows = await query(ada, copy["id"])
    assert rows[0]["values"][copied_status["id"]] == copied_status["options"][0]["id"]


async def test_rows_stay_in_their_database(ada: AsyncClient) -> None:
    database = await create_database(ada)
    created = await row(ada, database)
    page = str(new_id())
    await ada.post("/pages", json={"id": page, "workspace_id": await workspace_of(ada)})

    out = await ada.post(f"/pages/{created['id']}/move", json={"parent_id": page})
    assert (out.status_code, out.json()["code"]) == (409, "row_stays")
    into = await ada.post(f"/pages/{page}/move", json={"parent_id": database})
    assert (into.status_code, into.json()["code"]) == (409, "not_a_row")

    assert (await ada.delete(f"/pages/{created['id']}")).status_code == 204
    assert await query(ada, database) == []


async def test_strangers_see_nothing(ada: AsyncClient, sign_in: Any) -> None:
    database = await create_database(ada)
    created = await row(ada, database)
    eve = await sign_in("eve")

    assert (await eve.get(f"/databases/{database}")).status_code == 404
    assert (await eve.post(f"/databases/{database}/query", json={})).status_code == 404
    assert (await eve.get(f"/rows/{created['id']}")).status_code == 404
    title = (await schema(ada, database))["properties"][0]["id"]
    assert (
        await eve.put(f"/rows/{created['id']}/values/{title}", json={"value": "x"})
    ).status_code == 404


async def test_a_row_deleted_for_good_leaves_no_relation_behind(ada: AsyncClient) -> None:
    people = await create_database(ada, "People")
    tasks = await create_database(ada, "Tasks")
    relation = await prop(ada, tasks, "Owner", "relation", config={"database_id": people})
    someone = await row(ada, people)
    task = await row(ada, tasks, **{relation["id"]: [someone["id"]]})

    assert (await ada.delete(f"/pages/{someone['id']}")).status_code == 204
    assert (await ada.delete(f"/pages/{someone['id']}/permanent")).status_code == 204

    after = (await ada.get(f"/rows/{task['id']}")).json()
    assert relation["id"] not in after["values"]
