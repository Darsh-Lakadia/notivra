"""The permission matrix: every endpoint, called by every kind of person.

A new endpoint makes `test_every_endpoint_is_in_the_matrix` fail until it has a row here.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.db import Database
from app.core.ids import new_id
from app.modules.documents.service import DocumentService
from app.modules.files.models import File
from tests.integration.conftest import SignIn, join

ROLES = ("owner", "admin", "member", "guest")


@dataclass(frozen=True)
class Rule:
    """Which roles may call an endpoint. Others get 403, and people outside always 404."""

    method: str
    path: str
    allowed: tuple[str, ...]
    body: dict[str, Any] | None = None
    # Answers other than 2xx that prove the request got past the permission check.
    accepted: tuple[int, ...] = field(default=())
    # Guests get 404 as well: they have no access to a page that is not shared with them.
    page: bool = False


EVERYONE = ROLES
MANAGERS = ("owner", "admin")
MEMBERS = ("owner", "admin", "member")
W = "/workspaces/{workspace}"
P = "/pages/{page}"
F = "/files/{file}"
R = "/revisions/{revision}"
D = "/databases/{database}"
FILE = {"name": "a.png", "size_bytes": 1}
NEW_ID = "01a28dd5-c262-7634-b59b-7adf84468eb0"
COMMENT = {
    "type": "doc",
    "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Hi"}]}],
}

MATRIX = [
    Rule("GET", W, EVERYONE),
    Rule("PATCH", W, MANAGERS, {"name": "New"}),
    Rule("DELETE", W, ("owner",)),
    Rule("POST", f"{W}/open", EVERYONE),
    Rule("GET", f"{W}/members", ("owner", "admin", "member")),
    Rule("PATCH", f"{W}/members/{{target}}", MANAGERS, {"role": "guest"}),
    Rule("PATCH", f"{W}/members/{{target}}", ("owner",), {"role": "owner"}),
    Rule("DELETE", f"{W}/members/{{target}}", MANAGERS),
    Rule("DELETE", f"{W}/members/{{self}}", EVERYONE, accepted=(409,)),
    Rule("GET", f"{W}/invitations", MANAGERS),
    Rule("POST", f"{W}/invitations", MANAGERS, {"email": "x@example.com", "role": "admin"}),
    Rule("DELETE", f"{W}/invitations/{{invitation}}", MANAGERS),
    Rule("GET", f"{W}/pages", EVERYONE),
    Rule("GET", f"{W}/favorites", EVERYONE),
    Rule("GET", f"{W}/shared", EVERYONE),
    Rule("GET", f"{W}/recent", EVERYONE),
    Rule("GET", f"{W}/page-search", EVERYONE),
    Rule("GET", f"{W}/trash", EVERYONE),
    Rule("GET", f"{W}/archive", EVERYONE),
    Rule("POST", "/pages", MEMBERS, {"id": NEW_ID, "workspace_id": "{workspace}"}),
    Rule("GET", P, MEMBERS, page=True),
    Rule("PATCH", P, MEMBERS, {"title": "New"}, page=True),
    Rule("DELETE", P, MEMBERS, page=True),
    Rule("POST", f"{P}/move", MEMBERS, {"parent_id": None, "after_id": None}, page=True),
    Rule("GET", f"{P}/move-targets", MEMBERS, page=True),
    Rule("POST", f"{P}/duplicate", MEMBERS, {}, page=True),
    Rule("POST", f"{P}/archive", MEMBERS, page=True),
    Rule("POST", f"{P}/unarchive", MEMBERS, page=True),
    Rule("POST", f"{P}/restore", MEMBERS, page=True),
    Rule("DELETE", f"{P}/permanent", MANAGERS, accepted=(409,), page=True),
    Rule("PUT", f"{P}/favorite", MEMBERS, page=True),
    Rule("POST", f"{P}/favorite/move", MEMBERS, {"after_id": None}, accepted=(404,), page=True),
    Rule("POST", f"{P}/visit", MEMBERS, page=True),
    Rule("GET", f"{P}/content", MEMBERS, page=True),
    Rule("GET", f"{P}/revisions", MEMBERS, page=True),
    Rule("POST", f"{P}/revisions", MEMBERS, {"name": "Draft"}, page=True),
    Rule("GET", R, MEMBERS, page=True),
    Rule("POST", f"{R}/restore", MEMBERS, page=True),
    Rule("POST", "/files", MEMBERS, {"id": NEW_ID, "page_id": "{page}", **FILE}, page=True),
    Rule("GET", F, MEMBERS, page=True),
    Rule("GET", f"{F}/content", MEMBERS, accepted=(302,), page=True),
    Rule("GET", f"{F}/preview", MEMBERS, accepted=(302,), page=True),
    Rule("GET", f"{W}/storage", MANAGERS),
    Rule("DELETE", F, MEMBERS, page=True),
    # Only for the person who uploads the file.
    Rule("POST", f"{F}/parts", ("owner",), {"numbers": [1]}, accepted=(409,), page=True),
    Rule("POST", f"{F}/complete", ("owner",), {}, page=True),
    Rule("GET", f"{P}/backlinks", MEMBERS, page=True),
    Rule("POST", f"{P}/exports", MEMBERS, {"format": "json"}, page=True),
    # Past the access checks, the picture is refused as something to import.
    Rule("POST", f"{P}/imports", MEMBERS, {"file_id": "{file}"}, accepted=(422,), page=True),
    Rule("GET", f"{P}/sharing", MEMBERS, page=True),
    Rule("GET", f"{P}/comments", MEMBERS, page=True),
    Rule("POST", f"{P}/comments", MEMBERS, {"id": "{new}", "body": COMMENT}, page=True),
    Rule("POST", "/comment-threads/{thread}/comments", MEMBERS, {"body": COMMENT}, page=True),
    Rule("POST", "/comment-threads/{thread}/resolve", MEMBERS, page=True),
    Rule("POST", "/comment-threads/{thread}/reopen", MEMBERS, page=True),
    # Who started it, or people with full access.
    Rule("DELETE", "/comment-threads/{thread}", MANAGERS, page=True),
    Rule("PATCH", "/comments/{comment}", ("owner",), {"body": COMMENT}, page=True),
    Rule("DELETE", "/comments/{comment}", MANAGERS, page=True),
    Rule("GET", f"{W}/notifications", EVERYONE),
    Rule("GET", f"{W}/notifications/unread-count", EVERYONE),
    Rule("POST", f"{W}/notifications/read", EVERYONE),
    Rule("POST", f"{W}/notifications/{{notification}}/read", EVERYONE),
    Rule(
        "PUT",
        f"{P}/permissions",
        MANAGERS,
        {"user_id": "{target}", "access_level": "can_edit"},
        page=True,
    ),
    Rule("DELETE", f"{P}/permissions/{{permission}}", MANAGERS, page=True),
    Rule("PUT", f"{P}/inheritance", MANAGERS, {"inherit_permissions": False}, page=True),
    Rule("POST", f"{P}/share-links", MANAGERS, {}, page=True),
    Rule("DELETE", "/share-links/{link}", MANAGERS, page=True),
    # Guests search too, and find only what is shared with them.
    Rule("GET", "/search?q=Page&workspace_id={workspace}", EVERYONE),
    Rule("GET", "/search/suggest?q=Pag&workspace_id={workspace}", EVERYONE),
    Rule("GET", D, MEMBERS, page=True),
    Rule("POST", f"{D}/properties", MEMBERS, {"name": "Notes", "type": "text"}, page=True),
    Rule("PATCH", "/properties/{property}", MEMBERS, {"name": "Phase"}, page=True),
    Rule("DELETE", "/properties/{property}", MEMBERS, page=True),
    Rule("POST", f"{D}/views", MEMBERS, {"name": "Board", "type": "board"}, page=True),
    Rule("PATCH", "/views/{view}", MEMBERS, {"name": "All"}, page=True),
    # The last view stays.
    Rule("DELETE", "/views/{view}", MEMBERS, accepted=(409,), page=True),
    Rule("POST", f"{D}/query", MEMBERS, {}, page=True),
    Rule("POST", f"{D}/groups", MEMBERS, {"property_id": "{property}"}, page=True),
    Rule("POST", f"{D}/rows", MEMBERS, {"id": NEW_ID}, page=True),
    Rule("GET", "/rows/{row}", MEMBERS, page=True),
    Rule("PUT", "/rows/{row}/values/{property}", MEMBERS, {"value": None}, page=True),
]

# Endpoints without a workspace role: for everyone who is signed in, about their own account.
PERSONAL = {
    ("GET", "/users/me"),
    ("PATCH", "/users/me"),
    ("PUT", "/users/me/avatar"),
    ("DELETE", "/users/me/avatar"),
    ("GET", "/users/{user_id}/avatar/{avatar_id}"),
    ("POST", "/users/me/password"),
    ("POST", "/users/me/email"),
    ("POST", "/users/me/delete"),
    ("GET", "/auth/sessions"),
    ("DELETE", "/auth/sessions"),
    ("DELETE", "/auth/sessions/{session_id}"),
    ("GET", "/workspaces"),
    ("POST", "/workspaces"),
    # Only the owner of a deleted workspace: covered in test_workspaces.py.
    ("POST", "/workspaces/{workspace_id}/restore"),
    ("GET", "/invitations"),
    ("POST", "/invitations/{invitation_id}/accept"),
    ("POST", "/invitations/{invitation_id}/decline"),
    # Also possible after losing access to the page.
    ("DELETE", "/pages/{page_id}/favorite"),
    # Only for the person who started the export or import: covered in test_exports.py.
    ("GET", "/jobs/{job_id}"),
    ("GET", "/jobs/{job_id}/download"),
}

PUBLIC = {
    ("POST", "/auth/register"),
    ("POST", "/auth/verify-email"),
    ("POST", "/auth/resend-verification"),
    ("POST", "/auth/forgot-password"),
    ("POST", "/auth/reset-password"),
    ("POST", "/auth/confirm-email-change"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
    # Anyone with a share link. The token is the permission.
    ("GET", "/share/{token}"),
    ("GET", "/share/{token}/pages/{page_id}"),
    ("GET", "/share/{token}/files/{file_id}"),
}

UNKNOWN_ID = "01a28dd5-c262-7634-b59b-7adf84468ebf"


def _shape(path: str) -> str:
    """The path with every parameter replaced by the same placeholder, without the query."""
    path = path.split("?")[0]
    return "/".join("{}" if part.startswith("{") else part for part in path.split("/"))


def _endpoints(app: FastAPI) -> set[tuple[str, str]]:
    prefix = "/api/v1"
    return {
        (method.upper(), path.removeprefix(prefix))
        for path, operations in app.openapi()["paths"].items()
        if path.startswith(prefix)
        for method in operations
    }


def test_every_endpoint_is_in_the_matrix(app: FastAPI) -> None:
    covered = {(rule.method, _shape(rule.path)) for rule in MATRIX}
    covered |= {(method, _shape(path)) for method, path in PERSONAL | PUBLIC}

    assert {(method, _shape(path)) for method, path in _endpoints(app)} == covered


async def test_signed_out_visitors_reach_only_public_endpoints(
    app: FastAPI, client: AsyncClient
) -> None:
    for method, path in sorted(_endpoints(app) - PUBLIC):
        url = "/api/v1" + "/".join(
            UNKNOWN_ID if part.startswith("{") else part for part in path.split("/")
        )
        response = await client.request(method, url)
        assert response.status_code == 401, (method, path)


@pytest.mark.parametrize("person", [*ROLES, "outsider"])
@pytest.mark.parametrize("rule", MATRIX, ids=lambda rule: f"{rule.method} {rule.path}")
@pytest.mark.usefixtures("storage")
async def test_matrix(sign_in: SignIn, database: Database, rule: Rule, person: str) -> None:
    people = {name: await sign_in(name) for name in ("owner", "target", "outsider", person)}
    owner = people["owner"]
    workspace = (await owner.post("/workspaces", json={"name": "Team"})).json()["id"]
    invitations = f"/workspaces/{workspace}/invitations"
    for name, role in {"target": "member", person: person}.items():
        if name in ("owner", "outsider"):
            continue
        await join(owner, workspace, people[name], role)
    page = {"id": str(new_id()), "workspace_id": workspace, "title": "Page"}
    assert (await owner.post("/pages", json=page)).is_success
    file_id = new_id()
    async with database.unit_of_work() as session:
        session.add(
            File(
                id=file_id,
                workspace_id=uuid.UUID(workspace),
                page_id=uuid.UUID(page["id"]),
                uploaded_by=uuid.UUID((await owner.get("/users/me")).json()["id"]),
                name="a.png",
                size_bytes=1,
                content_type="image/png",
                completed_at=datetime.now(UTC),
                has_preview=True,
            )
        )
    async with database.unit_of_work() as session:
        await DocumentService(session).create(uuid.UUID(page["id"]), "Page")
        revision = await DocumentService(session).save_revision(
            uuid.UUID(page["id"]), name="First", created_by=None
        )
        assert revision is not None
        await session.flush()
    tasks = {**page, "id": str(new_id()), "kind": "database", "title": "Tasks"}
    assert (await owner.post("/pages", json=tasks)).is_success
    schema = (await owner.get(f"/databases/{tasks['id']}")).json()
    stage = await owner.post(
        f"/databases/{tasks['id']}/properties",
        json={"name": "Stage", "type": "select", "options": [{"name": "Open"}]},
    )
    row = await owner.post(f"/databases/{tasks['id']}/rows", json={"id": str(new_id())})
    body = {"email": "someone@example.com", "role": "member"}
    target_id = (await people["target"].get("/users/me")).json()["id"]
    shared = await owner.put(
        f"/pages/{page['id']}/permissions",
        json={"user_id": target_id, "access_level": "can_view"},
    )
    link = await owner.post(f"/pages/{page['id']}/share-links", json={})
    thread = await owner.post(
        f"/pages/{page['id']}/comments", json={"id": str(new_id()), "body": COMMENT}
    )
    ids = {
        "thread": thread.json()["id"],
        "comment": thread.json()["comments"][0]["id"],
        "new": str(new_id()),
        "notification": NEW_ID,
        "permission": next(entry["id"] for entry in shared.json()["entries"] if entry["user"]),
        "link": link.json()["id"],
        "database": tasks["id"],
        "property": stage.json()["id"],
        "view": schema["views"][0]["id"],
        "row": row.json()["id"],
        "revision": str(revision.id),
        "file": str(file_id),
        "workspace": workspace,
        "page": page["id"],
        "invitation": (await owner.post(invitations, json=body)).json()["id"],
        "target": (await people["target"].get("/users/me")).json()["id"],
        "self": (await people[person].get("/users/me")).json()["id"],
    }

    request_body = rule.body and {
        name: value.format(**ids) if isinstance(value, str) else value
        for name, value in rule.body.items()
    }
    response = await people[person].request(rule.method, rule.path.format(**ids), json=request_body)

    if person == "outsider" or (person == "guest" and rule.page):
        assert response.status_code == 404
    elif person in rule.allowed:
        assert response.is_success or response.status_code in rule.accepted, response.text
    else:
        assert (response.status_code, response.json()["code"]) == (403, "permission_denied")


@pytest.mark.parametrize(
    ("setting", "role", "status"),
    [(False, "member", 403), (True, "member", 201), (True, "guest", 201), (True, "admin", 403)],
)
async def test_members_invite_only_when_allowed_and_never_upwards(
    sign_in: SignIn, role: str, status: int, *, setting: bool
) -> None:
    owner, member = await sign_in("owner"), await sign_in("member")
    workspace = (await owner.post("/workspaces", json={"name": "Team"})).json()["id"]
    path = f"/workspaces/{workspace}"
    body = {"email": "member@example.com", "role": "member"}
    invitation = (await owner.post(f"{path}/invitations", json=body)).json()["id"]
    await member.post(f"/invitations/{invitation}/accept")
    await owner.patch(path, json={"members_can_invite": setting})

    body = {"email": "x@example.com", "role": role}
    response = await member.post(f"{path}/invitations", json=body)

    assert response.status_code == status
