"""Uploading files, and who can see them. Uses a real S3-compatible storage."""

import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response
from PIL import Image
from sqlalchemy import insert, select, update

from app.core.config import Settings
from app.core.db import Database
from app.core.ids import new_id
from app.integrations.storage import Storage
from app.modules.documents.models import Document, DocumentReference, Revision
from app.modules.files import service as file_service
from app.modules.files.models import File
from app.modules.files.service import PREVIEW_TASK, UNUSED_EXPIRY, UPLOAD_EXPIRY, FileService
from app.modules.pages.models import PagePermission
from tests.integration.conftest import RecordingCelery, SignIn
from tests.integration.test_pages import create

pytestmark = pytest.mark.usefixtures("storage")

PNG = b"\x89PNG\r\n\x1a\n" + b"pixels" * 10
JPEG = b"\xff\xd8\xff\xe0" + b"pixels" * 10


async def send(url: str, content: bytes) -> Response:
    async with AsyncClient() as browser:
        return await browser.put(url, content=content)


async def start(
    person: AsyncClient, page: str, size: int, name: str = "a.png", file_id: str | None = None
) -> tuple[str, Response]:
    file_id = file_id or str(new_id())
    body = {"id": file_id, "page_id": page, "name": name, "size_bytes": size}
    return file_id, await person.post("/files", json=body)


async def upload(
    person: AsyncClient,
    page: str,
    content: bytes = PNG,
    name: str = "a.png",
    content_type: str = "image/png",
) -> str:
    file_id, response = await start(person, page, len(content), name)
    assert response.status_code == 201, response.text
    assert (await send(response.json()["url"], content)).status_code == 200
    done = await person.post(f"/files/{file_id}/complete", json={"content_type": content_type})
    assert done.status_code == 200, done.text
    return file_id


async def download(person: AsyncClient, file_id: str, **params: Any) -> Response:
    redirect = await person.get(f"/files/{file_id}/content", params=params)
    assert redirect.status_code == 302, redirect.text
    async with AsyncClient() as browser:
        return await browser.get(redirect.headers["location"])


async def restrict(database: Database, page: str) -> None:
    """Only people it is shared with, so that members do not see it."""
    async with database.unit_of_work() as session:
        await session.execute(
            update(PagePermission.metadata.tables["pages"])
            .where(PagePermission.metadata.tables["pages"].c.id == uuid.UUID(page))
            .values(inherit_permissions=False)
        )


async def refer(database: Database, page: str, file_id: str) -> None:
    async with database.unit_of_work() as session:
        await session.execute(insert(Document).values(page_id=uuid.UUID(page), state=b"\0\0"))
        session.add(
            DocumentReference(
                page_id=uuid.UUID(page), target_type="file", target_id=uuid.UUID(file_id)
            )
        )


@pytest.fixture
async def page(ada: AsyncClient, team: str) -> str:
    return await create(ada, team, "Page")


async def test_upload_and_download(ada: AsyncClient, bob: AsyncClient, page: str) -> None:
    file_id = await upload(ada, page, name="Übersicht 1.png")

    shown = await download(bob, file_id)
    assert (shown.status_code, shown.content) == (200, PNG)
    assert shown.headers["content-type"] == "image/png"
    assert shown.headers["content-disposition"].startswith("inline")
    saved = await download(bob, file_id, download=True)
    assert saved.headers["content-disposition"] == (
        "attachment; filename*=UTF-8''%C3%9Cbersicht%201.png"
    )
    assert (await bob.get(f"/files/{file_id}")).json() == {
        "id": file_id,
        "name": "Übersicht 1.png",
        "size_bytes": len(PNG),
        "content_type": "image/png",
        "has_preview": False,
    }


async def test_pages_that_could_run_scripts_are_only_downloaded(
    ada: AsyncClient, page: str
) -> None:
    html = await upload(ada, page, b"<script>alert(1)</script>", "a.html", "text/html")
    drawing = await upload(ada, page, b"<svg xmlns=''></svg>", "a.svg", "image/svg+xml")

    answers = [await download(ada, html), await download(ada, drawing)]

    assert [answer.headers["content-type"] for answer in answers] == [
        "application/octet-stream",
        "image/svg+xml",
    ]
    assert all(a.headers["content-disposition"].startswith("attachment") for a in answers)


async def test_a_disguised_file_is_refused(ada: AsyncClient, page: str, storage: Storage) -> None:
    program = b"MZ\x90\0" + b"\0" * 50
    file_id, response = await start(ada, page, len(program))
    await send(response.json()["url"], program)

    done = await ada.post(f"/files/{file_id}/complete", json={"content_type": "image/png"})

    assert (done.status_code, done.json()["code"]) == (422, "file_type_mismatch")
    assert await storage.get_size(f"files/{file_id}/original") is None
    assert (await ada.get(f"/files/{file_id}/content")).status_code == 409


async def test_the_size_is_checked(
    ada: AsyncClient, page: str, settings: Settings, storage: Storage
) -> None:
    _, too_large = await start(ada, page, settings.max_upload_bytes + 1)
    assert (too_large.status_code, too_large.json()["code"]) == (422, "file_too_large")

    file_id, response = await start(ada, page, 10)
    # The address works for exactly the size that was announced.
    assert (await send(response.json()["url"], PNG)).status_code == 403
    done = await ada.post(f"/files/{file_id}/complete", json={})
    assert (done.status_code, done.json()["code"]) == (409, "upload_incomplete")
    assert await storage.get_size(f"files/{file_id}/original") is None


async def test_large_files_continue_after_an_interruption(
    ada: AsyncClient, page: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    part_size = 5 * 1024**2
    monkeypatch.setattr(file_service, "PART_SIZE", part_size)
    content = b"%PDF-" + bytes(2 * part_size)
    parts = [content[i : i + part_size] for i in range(0, len(content), part_size)]
    file_id, response = await start(ada, page, len(content), "a.pdf")
    assert response.json() == {"url": None, "parts": {"part_size": part_size, "received": []}}

    async def send_parts(numbers: list[int]) -> None:
        signed = await ada.post(f"/files/{file_id}/parts", json={"numbers": numbers})
        for part in signed.json():
            assert (await send(part["url"], parts[part["number"] - 1])).status_code == 200

    await send_parts([1, 3])
    early = await ada.post(f"/files/{file_id}/complete", json={})
    assert (early.status_code, early.json()["code"]) == (409, "upload_incomplete")

    _, again = await start(ada, page, len(content), "a.pdf", file_id)
    assert again.json()["parts"]["received"] == [1, 3]
    await send_parts([2])
    done = await ada.post(f"/files/{file_id}/complete", json={"content_type": "application/pdf"})
    assert done.json()["content_type"] == "application/pdf"
    assert (await download(ada, file_id)).content == content

    beyond = await ada.post(f"/files/{file_id}/parts", json={"numbers": [4]})
    assert beyond.status_code == 409


async def test_requests_can_be_repeated(ada: AsyncClient, bob: AsyncClient, page: str) -> None:
    file_id = await upload(ada, page)

    _, again = await start(ada, page, len(PNG), file_id=file_id)
    assert again.json() == {"url": None, "parts": None}
    done = await ada.post(f"/files/{file_id}/complete", json={"content_type": "image/png"})
    assert done.status_code == 200
    _, taken = await start(bob, page, len(PNG), file_id=file_id)
    assert (taken.status_code, taken.json()["code"]) == (409, "id_taken")


async def test_a_file_is_visible_wherever_it_is_used(
    ada: AsyncClient, bob: AsyncClient, team: str, page: str, database: Database
) -> None:
    file_id = await upload(ada, page)
    await restrict(database, page)
    assert (await bob.get(f"/files/{file_id}")).status_code == 404
    assert (await bob.get(f"/files/{file_id}/content")).status_code == 404

    other = await create(ada, team, "Other")
    await refer(database, other, file_id)

    assert (await bob.get(f"/files/{file_id}")).status_code == 200
    # It was uploaded on a page that Bob cannot see.
    assert (await bob.delete(f"/files/{file_id}")).status_code == 404


async def test_strangers_see_nothing(ada: AsyncClient, sign_in: SignIn, page: str) -> None:
    file_id = await upload(ada, page)
    eve = await sign_in("eve")

    assert (await eve.get(f"/files/{file_id}")).status_code == 404
    assert (await eve.get(f"/files/{file_id}/content")).status_code == 404
    # A link that was passed on ends too.
    url = (await ada.get(f"/files/{file_id}/content")).headers["location"]
    assert int(parse_qs(urlsplit(url).query)["X-Amz-Expires"][0]) <= 15 * 60


async def test_delete(ada: AsyncClient, bob: AsyncClient, page: str, storage: Storage) -> None:
    file_id = await upload(ada, page)

    assert (await bob.delete(f"/files/{file_id}")).status_code == 204

    assert (await ada.get(f"/files/{file_id}")).status_code == 404
    assert await storage.get_size(f"files/{file_id}/original") is None


async def test_abandoned_uploads_are_deleted(
    ada: AsyncClient, page: str, database: Database, storage: Storage
) -> None:
    finished = await upload(ada, page)
    recent, _ = await start(ada, page, 10)
    small, response = await start(ada, page, len(PNG))
    await send(response.json()["url"], PNG)
    large, _ = await start(ada, page, 100 * 1024**2)
    async with database.unit_of_work() as session:
        old = datetime.now(UTC) - UPLOAD_EXPIRY - timedelta(minutes=1)
        ids = [uuid.UUID(item) for item in (finished, small, large)]
        await session.execute(update(File).where(File.id.in_(ids)).values(created_at=old))

    async with database.unit_of_work() as session:
        assert await FileService(session, storage).delete_unfinished(10) == 2
    async with database.unit_of_work() as session:
        left = set(await session.scalars(select(File.id)))

    assert left == {uuid.UUID(finished), uuid.UUID(recent)}
    assert await storage.get_size(f"files/{small}/original") is None


async def test_files_outlive_their_page_until_they_are_cleaned_up(
    ada: AsyncClient, team: str, page: str, database: Database
) -> None:
    file_id = await upload(ada, page)
    await ada.delete(f"/pages/{page}")
    assert (await ada.delete(f"/pages/{page}/permanent")).status_code == 204

    async with database.unit_of_work() as session:
        file = await session.get_one(File, uuid.UUID(file_id))
        assert (file.page_id, file.workspace_id) == (None, uuid.UUID(team))


async def test_icon_and_cover(
    ada: AsyncClient, bob: AsyncClient, team: str, page: str, database: Database
) -> None:
    image = await upload(ada, page)
    document = await upload(ada, page, b"%PDF-1.7", "a.pdf", "application/pdf")
    path = f"/pages/{page}"

    cover = {"preset": None, "file_id": image, "position": 20}
    changed = await ada.patch(path, json={"icon_file_id": image, "cover": cover})
    assert changed.json()["icon_file_id"] == image
    found = (await ada.get(path)).json()
    assert (found["icon"], found["icon_file_id"], found["cover"]) == (None, image, cover)

    await ada.patch(path, json={"icon": "📌", "cover": {"preset": "sky"}})
    found = (await ada.get(path)).json()
    assert (found["icon"], found["icon_file_id"]) == ("📌", None)
    assert found["cover"] == {"preset": "sky", "file_id": None, "position": 50}

    await ada.patch(path, json={"icon": None, "cover": None})
    found = (await ada.get(path)).json()
    assert (found["icon"], found["icon_file_id"], found["cover"]) == (None, None, None)

    refused = await ada.patch(path, json={"icon_file_id": document})
    assert (refused.status_code, refused.json()["code"]) == (422, "not_an_image")
    personal = next(
        item["id"] for item in (await ada.get("/workspaces")).json()["data"] if item["is_personal"]
    )
    elsewhere = await upload(ada, await create(ada, personal, "Private"))
    assert (await ada.patch(path, json={"icon_file_id": elsewhere})).status_code == 422
    # Bob could show himself an image that he has no access to.
    await restrict(database, page)
    own = await create(bob, team, "Bob's")
    stolen = await bob.patch(f"/pages/{own}", json={"cover": {"file_id": image}})
    assert stolen.status_code == 404
    wrong: list[dict[str, Any]] = [
        {"cover": {}},
        {"cover": {"preset": "sky", "file_id": image}},
        {"cover": {"preset": "unknown"}},
        {"icon": "📌", "icon_file_id": image},
    ]
    for body in wrong:
        assert (await ada.patch(path, json=body)).status_code == 422, body


async def test_a_copy_keeps_the_look(ada: AsyncClient, page: str) -> None:
    image = await upload(ada, page)
    look = {"icon_file_id": image, "cover": {"file_id": image, "position": 10}, "full_width": True}
    await ada.patch(f"/pages/{page}", json={**look, "is_locked": True})

    copy = (await ada.post(f"/pages/{page}/duplicate", json={})).json()["id"]

    found = (await ada.get(f"/pages/{copy}")).json()
    assert found["icon_file_id"] == image
    assert found["cover"] == {"preset": None, "file_id": image, "position": 10}
    assert (found["full_width"], found["is_locked"]) == (True, False)


async def test_a_locked_page_keeps_its_title(ada: AsyncClient, page: str) -> None:
    path = f"/pages/{page}"
    await ada.patch(path, json={"is_locked": True})

    refused = await ada.patch(path, json={"title": "New"})
    assert (refused.status_code, refused.json()["code"]) == (409, "page_locked")
    assert (await ada.patch(path, json={"full_width": True})).status_code == 200
    assert (await ada.patch(path, json={"is_locked": False, "title": "New"})).status_code == 200
    assert (await ada.get(path)).json()["title"] == "New"


async def test_profile_picture(
    ada: AsyncClient, bob: AsyncClient, jobs: RecordingCelery, team: str
) -> None:
    first = (await ada.put("/users/me/avatar", content=JPEG)).json()
    second = (await ada.put("/users/me/avatar", content=JPEG + b"2")).json()
    assert second["avatar_id"] not in (None, first["avatar_id"])
    assert jobs.sent[-1] == ("users.delete_avatar", (first["id"], first["avatar_id"]))

    members = (await bob.get(f"/workspaces/{team}/members")).json()["data"]
    assert second["avatar_id"] in [item["user"]["avatar_id"] for item in members]
    redirect = await bob.get(f"/users/{second['id']}/avatar/{second['avatar_id']}")
    async with AsyncClient() as browser:
        assert (await browser.get(redirect.headers["location"])).content == JPEG + b"2"
    gone = await bob.get(f"/users/{first['id']}/avatar/{first['avatar_id']}")
    assert gone.status_code == 404

    for wrong in (PNG, b"", JPEG + bytes(512 * 1024)):
        assert (await ada.put("/users/me/avatar", content=wrong)).status_code == 422
    assert (await ada.delete("/users/me/avatar")).json()["avatar_id"] is None


async def test_images_and_pdfs_get_a_preview(
    ada: AsyncClient, page: str, database: Database, storage: Storage, jobs: RecordingCelery
) -> None:
    output = io.BytesIO()
    Image.new("RGB", (3000, 1500), "blue").save(output, "PNG")
    image = await upload(ada, page, output.getvalue())
    text = await upload(ada, page, b"just words", "notes.txt", "text/plain")

    assert [args for name, args in jobs.sent if name == PREVIEW_TASK] == [(image,)]
    assert (await ada.get(f"/files/{image}/preview")).status_code == 404
    async with database.unit_of_work() as session:
        assert await FileService(session, storage).make_preview(uuid.UUID(image))
        assert not await FileService(session, storage).make_preview(uuid.UUID(text))

    assert (await ada.get(f"/files/{image}")).json()["has_preview"] is True
    redirect = await ada.get(f"/files/{image}/preview")
    assert redirect.status_code == 302
    async with AsyncClient() as browser:
        preview = await browser.get(redirect.headers["location"])
    assert preview.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(preview.content)).size == (1600, 800)


async def test_files_nothing_shows_are_deleted(
    ada: AsyncClient, page: str, database: Database, storage: Storage
) -> None:
    unused, shown, in_history, icon = [await upload(ada, page) for _ in range(4)]
    recent = await upload(ada, page)
    await refer(database, page, shown)
    async with database.unit_of_work() as session:
        session.add(
            Revision(
                page_id=uuid.UUID(page),
                state=b"\0\0",
                state_vector=b"\0",
                title="",
                file_ids=[uuid.UUID(in_history)],
            )
        )
    assert (await ada.patch(f"/pages/{page}", json={"icon_file_id": icon})).status_code == 200
    async with database.unit_of_work() as session:
        old = datetime.now(UTC) - UNUSED_EXPIRY - timedelta(minutes=1)
        ids = [uuid.UUID(item) for item in (unused, shown, in_history, icon)]
        await session.execute(update(File).where(File.id.in_(ids)).values(created_at=old))

    async with database.unit_of_work() as session:
        assert await FileService(session, storage).delete_unused(10) == 1
    async with database.unit_of_work() as session:
        left = set(await session.scalars(select(File.id)))

    assert left == {uuid.UUID(item) for item in (shown, in_history, icon, recent)}
    assert await storage.get_size(f"files/{unused}/original") is None


async def test_storage_usage(ada: AsyncClient, bob: AsyncClient, team: str, page: str) -> None:
    await upload(ada, page)
    await upload(ada, page, JPEG, "b.jpg", "image/jpeg")
    await upload(ada, page, b"%PDF-1.7 text", "c.pdf", "application/pdf")

    response = await ada.get(f"/workspaces/{team}/storage")

    assert response.status_code == 200
    usage = response.json()
    assert usage["count"] == 3
    assert usage["size_bytes"] == len(PNG) + len(JPEG) + len(b"%PDF-1.7 text")
    assert [(kind["kind"], kind["count"]) for kind in usage["by_kind"]] == [
        ("image", 2),
        ("pdf", 1),
    ]
    assert [file["name"] for file in usage["largest"]] == ["a.png", "b.jpg", "c.pdf"]
    assert (await bob.get(f"/workspaces/{team}/storage")).status_code == 403
