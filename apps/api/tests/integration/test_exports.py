"""Exports and imports, with the worker's part run right here."""

import base64
import io
import json
import uuid
import zipfile

import pypdfium2
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from PIL import Image

from app.core.db import Database
from app.integrations.storage import Storage
from app.modules.convert.imports import parse_import
from app.modules.convert.pdf_render import render_pdf
from app.modules.jobs.service import EXPORT_TASK, IMPORT_TASK, MAX_UNFINISHED, JobService
from app.modules.pages.transfer import JobFailed, run_export, run_import
from tests.integration.conftest import RecordingCelery
from tests.integration.test_files import upload
from tests.integration.test_pages import create
from tests.integration.test_sharing import restrict

pytestmark = pytest.mark.usefixtures("storage")


def png() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), "green").save(output, "PNG")
    return output.getvalue()


MARKDOWN = f"""# 🚀 Plan

Ship **fast** and [read more](https://example.com).

- [x] Done
- [ ] Open

![The logo](data:image/png;base64,{base64.b64encode(png()).decode()})

<script>alert(1)</script>
""".encode()


async def work(app: FastAPI, database: Database, storage: Storage, job_id: str) -> None:
    async with database.unit_of_work() as session:
        job = await JobService(session).start(uuid.UUID(job_id))
        assert job is not None
        realtime = app.state.realtime
        if job.kind == "export":
            await run_export(session, storage, realtime, job, render_pdf)
        else:
            await run_import(session, storage, realtime, app.state.jobs, job, parse_import)


async def downloaded(person: AsyncClient, job_id: str) -> tuple[str, bytes]:
    redirect = await person.get(f"/jobs/{job_id}/download")
    assert redirect.status_code == 302, redirect.text
    async with AsyncClient() as browser:
        response = await browser.get(redirect.headers["location"])
    return response.headers["content-disposition"], response.content


async def test_import_markdown_and_export_it_again(
    app: FastAPI,
    ada: AsyncClient,
    team: str,
    database: Database,
    storage: Storage,
    jobs: RecordingCelery,
) -> None:
    page = await create(ada, team, "plan")
    file_id = await upload(ada, page, MARKDOWN, "plan.md", "text/markdown")

    started = await ada.post(f"/pages/{page}/imports", json={"file_id": file_id})
    assert started.status_code == 202, started.text
    job = started.json()
    assert (job["kind"], job["format"], job["status"]) == ("import", "markdown", "queued")
    assert (IMPORT_TASK, (job["id"],)) in jobs.sent
    await work(app, database, storage, job["id"])

    finished = (await ada.get(f"/jobs/{job['id']}")).json()
    assert finished["status"] == "done"
    details = (await ada.get(f"/pages/{page}")).json()
    assert (details["title"], details["icon"]) == ("Plan", "🚀")
    content = (await ada.get(f"/pages/{page}/content")).json()["content"]
    text = json.dumps(content)
    assert '"bold"' in text
    assert "https://example.com" in text
    assert "alert" not in text
    assert [node["type"] for node in content["content"]] == ["paragraph", "taskList", "image"]
    image = content["content"][2]["attrs"]
    assert image["caption"] == "The logo"
    assert (await ada.get(f"/files/{image['fileId']}")).json()["content_type"] == "image/png"

    exported = await ada.post(f"/pages/{page}/exports", json={"format": "markdown"})
    assert exported.status_code == 202, exported.text
    assert (EXPORT_TASK, (exported.json()["id"],)) in jobs.sent
    await work(app, database, storage, exported.json()["id"])

    disposition, data = await downloaded(ada, exported.json()["id"])
    assert "Plan.zip" in disposition
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        markdown = archive.read("Plan.md").decode()
    assert any(name.startswith("files/") for name in names)
    assert markdown.startswith("# 🚀 Plan\n")
    assert "**fast**" in markdown
    assert "- [x] Done" in markdown

    inbox = (await ada.get(f"/workspaces/{team}/notifications")).json()["data"]
    assert [(item["type"], item["job_id"]) for item in inbox[:2]] == [
        ("export_ready", exported.json()["id"]),
        ("import_done", job["id"]),
    ]


async def test_exports_leave_out_pages_the_person_cannot_see(
    app: FastAPI,
    ada: AsyncClient,
    bob: AsyncClient,
    team: str,
    database: Database,
    storage: Storage,
) -> None:
    parent = await create(ada, team, "Handbook")
    await create(ada, team, "Welcome", parent)
    secret = await create(ada, team, "Salaries", parent)
    await restrict(ada, secret)

    body = {"format": "html", "include_subpages": True}
    job = (await bob.post(f"/pages/{parent}/exports", json=body)).json()
    await work(app, database, storage, job["id"])

    _, data = await downloaded(bob, job["id"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert sorted(archive.namelist()) == ["Handbook.html", "Handbook/Welcome.html"]
        handbook = archive.read("Handbook.html").decode()
    assert 'href="Handbook/Welcome.html"' in handbook
    assert "Salaries" not in handbook


async def test_pdf_exports_have_the_pages_and_their_pictures(
    app: FastAPI, ada: AsyncClient, team: str, database: Database, storage: Storage
) -> None:
    page = await create(ada, team, "Report")
    await create(ada, team, "Appendix", page)
    file_id = await upload(ada, page, MARKDOWN, "report.md", "text/markdown")
    job = (await ada.post(f"/pages/{page}/imports", json={"file_id": file_id})).json()
    await work(app, database, storage, job["id"])

    body = {"format": "pdf", "include_subpages": True}
    job = (await ada.post(f"/pages/{page}/exports", json=body)).json()
    await work(app, database, storage, job["id"])

    disposition, data = await downloaded(ada, job["id"])
    assert "Plan.pdf" in disposition
    document = pypdfium2.PdfDocument(data)
    try:
        text = "".join(
            document[index].get_textpage().get_text_range() for index in range(len(document))
        )
        pictures = sum(
            1
            for index in range(len(document))
            for item in document[index].get_objects()
            if item.type == pypdfium2.raw.FPDF_PAGEOBJ_IMAGE
        )
    finally:
        document.close()
    assert "Plan" in text
    assert "Appendix" in text
    assert "fast" in text
    assert pictures >= 1


async def test_json_and_word_exports(
    app: FastAPI, ada: AsyncClient, team: str, database: Database, storage: Storage
) -> None:
    page = await create(ada, team, "Notes")
    for export_format, name in (("json", "Notes.json"), ("docx", "Notes.docx")):
        job = (await ada.post(f"/pages/{page}/exports", json={"format": export_format})).json()
        await work(app, database, storage, job["id"])
        disposition, data = await downloaded(ada, job["id"])
        assert name in disposition
        if export_format == "json":
            assert json.loads(data)["pages"][0]["title"] == "Notes"
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                assert "word/document.xml" in archive.namelist()


async def test_jobs_belong_to_the_person_who_started_them(
    ada: AsyncClient, bob: AsyncClient, team: str
) -> None:
    page = await create(ada, team, "Page")
    job = (await ada.post(f"/pages/{page}/exports", json={"format": "pdf"})).json()

    assert (await bob.get(f"/jobs/{job['id']}")).status_code == 404
    assert (await bob.get(f"/jobs/{job['id']}/download")).status_code == 404
    # Not finished yet.
    assert (await ada.get(f"/jobs/{job['id']}/download")).status_code == 404


async def test_one_person_has_few_jobs_at_a_time(ada: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Page")
    for _ in range(MAX_UNFINISHED):
        response = await ada.post(f"/pages/{page}/exports", json={"format": "json"})
        assert response.status_code == 202
    refused = await ada.post(f"/pages/{page}/exports", json={"format": "json"})
    assert (refused.status_code, refused.json()["code"]) == (429, "too_many_jobs")


async def test_imports_need_a_document_and_a_known_format(ada: AsyncClient, team: str) -> None:
    page = await create(ada, team, "Page")
    picture = await upload(ada, page)
    refused = await ada.post(f"/pages/{page}/imports", json={"file_id": picture})
    assert (refused.status_code, refused.json()["code"]) == (422, "unsupported_format")

    database = str(uuid.uuid4())
    body = {"id": database, "workspace_id": team, "title": "Tasks", "kind": "database"}
    assert (await ada.post("/pages", json=body)).status_code == 201
    notes = await upload(ada, page, b"# Hi", "notes.md", "text/markdown")
    refused = await ada.post(f"/pages/{database}/imports", json={"file_id": notes})
    assert (refused.status_code, refused.json()["code"]) == (409, "not_a_document")


async def test_a_file_that_cannot_be_read_fails_the_import(
    app: FastAPI, ada: AsyncClient, team: str, database: Database, storage: Storage
) -> None:
    page = await create(ada, team, "Page")
    broken = await upload(ada, page, b"not a zip", "report.docx", "application/octet-stream")
    job = (await ada.post(f"/pages/{page}/imports", json={"file_id": broken})).json()

    async with database.unit_of_work() as session:
        started = await JobService(session).start(uuid.UUID(job["id"]))
        assert started is not None
        with pytest.raises(JobFailed, match="not a Word document"):
            await run_import(
                session, storage, app.state.realtime, app.state.jobs, started, parse_import
            )
