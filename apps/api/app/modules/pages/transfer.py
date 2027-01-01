"""Exports of pages, and imports of files into pages. Both run in a worker."""

import asyncio
import posixpath
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import PageAction, page_allows
from app.core.celery import QueueName
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.ids import new_id
from app.core.jobs import Jobs
from app.core.realtime import Event, EventType, Realtime
from app.core.security import Actor
from app.integrations.storage import Storage
from app.modules.convert.export import ExportFormat, export, file_name
from app.modules.convert.model import Asset, ExportContext, ExportPage, ImportedDocument
from app.modules.convert.nodes import Node, attrs, children, id_of, walk
from app.modules.documents.service import DERIVE_TASK, DocumentService
from app.modules.files.content_types import START_LENGTH, is_image, recognize
from app.modules.files.models import File
from app.modules.files.repository import FileRepository
from app.modules.files.service import PREVIEW_TASK
from app.modules.jobs.models import Job
from app.modules.jobs.service import DOWNLOAD_SECONDS, EXPORT_TASK, IMPORT_TASK, JobService
from app.modules.notifications.service import NotificationService
from app.modules.pages.models import Page
from app.modules.pages.repository import PageRepository
from app.modules.pages.schemas import ExportRequest, ImportRequest
from app.modules.pages.service import FileAccess, PageAccess
from app.modules.search.service import SearchIndex
from app.modules.workspaces.models import WorkspaceMember
from app.modules.workspaces.service import WorkspaceAccess

logger = structlog.stdlib.get_logger(__name__)

MAX_EXPORT_PAGES = 500
MAX_EXPORT_BYTES = 500 * 1024**2
MAX_IMPORT_BYTES = 50 * 1024**2
# What files are read as, by their extension.
IMPORT_FORMATS = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "markdown",
    ".html": "html",
    ".htm": "html",
    ".docx": "docx",
    ".pdf": "pdf",
}
_IMAGE_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/gif": "gif",
    "image/webp": "webp",
}
_FILE_NODES = {"image", "video", "file"}
_LINK_NODES = {"pageLink", "pageMention", "databaseView"}


class JobFailed(Exception):
    """A job that cannot be done, with what the user should know about why."""


class PageTransfer:
    def __init__(self, session: AsyncSession, *, jobs: Jobs, storage: Storage) -> None:
        self._session = session
        self._jobs = jobs
        self._storage = storage
        self._job_service = JobService(session)
        self._access = PageAccess(session)
        self._file_access = FileAccess(session)

    async def start_export(self, actor: Actor, page_id: uuid.UUID, body: ExportRequest) -> Job:
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW, in_trash=True)
        job = await self._job_service.create(
            job_id=new_id(),
            kind="export",
            export_format=body.format,
            workspace_id=grant.page.workspace_id,
            user_id=actor.user_id,
            page_id=page_id,
            params={"include_subpages": body.include_subpages},
        )
        self._jobs.enqueue(self._session, EXPORT_TASK, str(job.id), queue=QueueName.EXPORTS)
        return job

    async def start_import(self, actor: Actor, page_id: uuid.UUID, body: ImportRequest) -> Job:
        grant = await self._access.authorize(actor, page_id, PageAction.EDIT)
        page = grant.page
        if page.kind == "database":
            raise Conflict("Files cannot be imported into a database.", code="not_a_document")
        if page.is_locked:
            raise Conflict("This page is locked. Unlock it first.", code="page_locked")
        file = await self._file_access.authorize(actor, body.file_id)
        if file.completed_at is None:
            raise Conflict("This file is still being uploaded.", code="upload_incomplete")
        if file.size_bytes > MAX_IMPORT_BYTES:
            raise ValidationFailed(
                f"Imported files can have at most {MAX_IMPORT_BYTES // 1024**2} MB.",
                code="file_too_large",
            )
        import_format = import_format_of(file.name)
        if import_format is None:
            raise ValidationFailed(
                "Import Markdown, HTML, Word (.docx) or PDF files.", code="unsupported_format"
            )
        job = await self._job_service.create(
            job_id=new_id(),
            kind="import",
            export_format=import_format,
            workspace_id=page.workspace_id,
            user_id=actor.user_id,
            page_id=page_id,
            params={"file_id": str(file.id)},
        )
        self._jobs.enqueue(self._session, IMPORT_TASK, str(job.id), queue=QueueName.EXPORTS)
        return job

    async def get(self, actor: Actor, job_id: uuid.UUID) -> Job:
        return await self._job_service.get_own(actor.user_id, job_id)

    async def sign_download(self, actor: Actor, job_id: uuid.UUID) -> str:
        job = await self._job_service.get_own(actor.user_id, job_id)
        if job.kind != "export" or job.status != "done" or job.result_name is None:
            raise NotFound("This export has no file to download.")
        return await self._storage.sign_download(
            job.result_key,
            name=job.result_name,
            content_type=job.result_type or "application/octet-stream",
            inline=False,
            seconds=DOWNLOAD_SECONDS,
        )


def import_format_of(name: str) -> str | None:
    return IMPORT_FORMATS.get(posixpath.splitext(name.lower())[1])


# --- In the worker ---


async def _member_of(session: AsyncSession, job: Job) -> WorkspaceMember:
    member = await WorkspaceAccess(session).membership_of(job.user_id, job.workspace_id)
    if member is None:
        raise JobFailed("You are not a member of this workspace any more.")
    return member


async def _page_of(
    session: AsyncSession, job: Job, member: WorkspaceMember, action: PageAction
) -> Page:
    page = await PageRepository(session).get(job.page_id) if job.page_id else None
    if page is None:
        raise JobFailed("The page does not exist any more.")
    access = await PageAccess(session).resolve(member, [page])
    if not page_allows(access[page.id], action):
        raise JobFailed("Your access to this page does not allow this any more.")
    return page


async def run_export(
    session: AsyncSession,
    storage: Storage,
    realtime: Realtime,
    job: Job,
    render_pdf: Callable[[str, ExportContext], bytes],
) -> None:
    member = await _member_of(session, job)
    root = await _page_of(session, job, member, PageAction.VIEW)
    export_format = ExportFormat(job.format)
    pages = [root]
    if job.params.get("include_subpages") is True:
        found = await PageRepository(session).list_subtree(root.id, member, MAX_EXPORT_PAGES + 1)
        if len(found) > MAX_EXPORT_PAGES:
            raise JobFailed(f"Exports can have at most {MAX_EXPORT_PAGES} pages.")
        pages = list(found)
    context = await _collect(session, storage, member, root, pages, export_format)
    result = await asyncio.to_thread(export, context, export_format, render_pdf)
    await storage.write(job.result_key, result.data, result.content_type)
    job.result_name, job.result_type, job.result_size = (
        result.name,
        result.content_type,
        len(result.data),
    )
    JobService.finish(job)
    NotificationService(session, realtime).notify(
        [job.user_id],
        type="export_ready",
        workspace_id=job.workspace_id,
        page_id=root.id,
        actor_id=None,
        payload={"job_id": str(job.id)},
    )


async def _collect(
    session: AsyncSession,
    storage: Storage,
    member: WorkspaceMember,
    root: Page,
    pages: list[Page],
    export_format: ExportFormat,
) -> ExportContext:
    documents = DocumentService(session)
    below: dict[uuid.UUID, list[Page]] = defaultdict(list)
    for page in pages:
        if page.id != root.id and page.parent_id is not None:
            below[page.parent_id].append(page)
    ordered: list[tuple[Page, int, str]] = []

    def place(page: Page, depth: int, folder: str, taken: set[str]) -> None:
        name = _unique(file_name(page.title), taken)
        path = f"{folder}/{name}" if folder else name
        ordered.append((page, depth, path))
        inner: set[str] = set()
        for child in sorted(below[page.id], key=lambda item: (item.position, item.id)):
            place(child, depth + 1, path, inner)

    place(root, 0, "", set())
    exported: list[ExportPage] = []
    for page, depth, path in ordered:
        content = await documents.read(page.id) or {"type": "doc", "content": []}
        content = _with_subpages(content, below[page.id])
        exported.append(ExportPage(page.id, page.title, page.icon, content, depth, path))
    nodes = [node for page in exported for node in walk(page.content)]
    titles = await _titles(session, member, nodes, pages)
    assets = await _assets(session, storage, member, nodes, export_format)
    return ExportContext(exported, assets, titles)


def _unique(name: str, taken: set[str]) -> str:
    candidate, number = name, 1
    while candidate.lower() in taken:
        number += 1
        candidate = f"{name} ({number})"
    taken.add(candidate.lower())
    return candidate


def _with_subpages(content: Node, subpages: list[Page]) -> Node:
    """Pages inside a page are linked from it, also when its content does not link them."""
    linked = {id_of(attrs(node).get("id")) for node in walk(content) if node["type"] == "pageLink"}
    missing = [
        {"type": "pageLink", "attrs": {"id": str(page.id)}}
        for page in sorted(subpages, key=lambda item: (item.position, item.id))
        if page.id not in linked
    ]
    return {**content, "content": [*children(content), *missing]} if missing else content


async def _titles(
    session: AsyncSession, member: WorkspaceMember, nodes: Iterable[Node], pages: list[Page]
) -> dict[uuid.UUID, str]:
    """The titles of the pages that the content points to, if the user may see them."""
    known = {page.id: page.title for page in pages}
    wanted = {
        target
        for node in nodes
        if node["type"] in _LINK_NODES and (target := id_of(attrs(node).get("id")))
    } - known.keys()
    if wanted:
        found = [
            page
            for page in await PageRepository(session).list_summaries(wanted)
            if page.workspace_id == member.workspace_id and page.deleted_at is None
        ]
        access = await PageAccess(session).resolve(member, found)
        known |= {
            page.id: page.title for page in found if page_allows(access[page.id], PageAction.VIEW)
        }
    return known


async def _assets(
    session: AsyncSession,
    storage: Storage,
    member: WorkspaceMember,
    nodes: Iterable[Node],
    export_format: ExportFormat,
) -> dict[uuid.UUID, Asset]:
    """The files the pages show. Documents hold pictures only; bundles hold every file."""
    if export_format is ExportFormat.JSON:
        return {}
    bundle = export_format in {ExportFormat.MARKDOWN, ExportFormat.HTML}
    wanted = {
        file_id
        for node in nodes
        if node["type"] in _FILE_NODES
        and (node["type"] == "image" or bundle)
        and (file_id := id_of(attrs(node).get("fileId")))
    }
    files, pages = FileRepository(session), PageRepository(session)
    assets: dict[uuid.UUID, Asset] = {}
    total = 0
    taken: set[str] = set()
    for file_id in sorted(wanted):
        file = await files.get(file_id)
        if (
            file is None
            or file.workspace_id != member.workspace_id
            or file.content_type is None
            or not await pages.shows_file(file.id, file.page_id, member)
        ):
            continue
        total += file.size_bytes
        if total > MAX_EXPORT_BYTES:
            raise JobFailed(
                f"The files on these pages are larger than {MAX_EXPORT_BYTES // 1024**2} MB "
                "together. Export fewer pages."
            )
        name = _unique(file_name(file.name), taken)
        assets[file.id] = Asset(
            file.id, file.name, file.content_type, await storage.read(file.key), f"files/{name}"
        )
    return assets


async def run_import(
    session: AsyncSession,
    storage: Storage,
    realtime: Realtime,
    jobs: Jobs,
    job: Job,
    parse: Callable[[bytes, str, str], ImportedDocument],
) -> None:
    """`parse` reads the file's bytes in a format, with a title to use if it has none."""
    member = await _member_of(session, job)
    page = await _page_of(session, job, member, PageAction.EDIT)
    if page.is_locked:
        raise JobFailed("The page was locked.")
    file = await FileRepository(session).get(uuid.UUID(str(job.params.get("file_id"))))
    if file is None or file.completed_at is None:
        raise JobFailed("The file was deleted.")
    data = await storage.read(file.key)
    fallback = page.title or posixpath.splitext(file.name)[0] or "Untitled"
    try:
        document = await asyncio.to_thread(parse, data, job.format, fallback)
    except ValueError as exc:
        raise JobFailed(str(exc) or "The file could not be read.") from exc
    content, warnings = await _store_images(session, storage, jobs, job, page, document)
    await DocumentService(session).write(
        realtime, page.id, title=document.title, content=content, written_by=job.user_id
    )
    page.title = document.title
    if page.icon is None and page.icon_file_id is None:
        page.icon = document.icon
    page.updated_at, page.updated_by = datetime.now(UTC), job.user_id
    await SearchIndex(session).set_title(page.id, document.title)
    jobs.enqueue(session, DERIVE_TASK, str(page.id))
    realtime.notify_workspace(session, Event(type=EventType.PAGES, workspace_id=page.workspace_id))
    JobService.finish(job, warnings=[*document.warnings, *warnings])
    NotificationService(session, realtime).notify(
        [job.user_id],
        type="import_done",
        workspace_id=job.workspace_id,
        page_id=page.id,
        actor_id=None,
        payload={"job_id": str(job.id)},
    )


async def _store_images(
    session: AsyncSession,
    storage: Storage,
    jobs: Jobs,
    job: Job,
    page: Page,
    document: ImportedDocument,
) -> tuple[Node, list[str]]:
    """Pictures that were inside the file become files of the page."""
    files = FileRepository(session)
    stored: dict[str, str] = {}
    for number, image in enumerate(document.images, start=1):
        content_type = recognize(image.data[:START_LENGTH], image.content_type)
        if content_type is None or not is_image(content_type):
            continue
        file = File(
            id=new_id(),
            workspace_id=page.workspace_id,
            page_id=page.id,
            uploaded_by=job.user_id,
            name=f"Image {number}.{_IMAGE_EXTENSIONS.get(content_type, 'img')}",
            size_bytes=len(image.data),
            content_type=content_type,
            completed_at=datetime.now(UTC),
        )
        await storage.write(file.key, image.data, content_type)
        files.add(file)
        jobs.enqueue(session, PREVIEW_TASK, str(file.id), queue=QueueName.FILES)
        stored[image.placeholder] = str(file.id)
    warnings = (
        ["Some pictures in the file could not be read."]
        if len(stored) < len(document.images)
        else []
    )
    return _replace_placeholders(document.content, stored), warnings


def _replace_placeholders(node: Node, stored: dict[str, str]) -> Node:
    result: dict[str, Any] = dict(node)
    if node.get("type") == "image" and "fileId" in attrs(node):
        placeholder = str(attrs(node)["fileId"])
        result["attrs"] = {**attrs(node), "fileId": stored.get(placeholder)}
    if "content" in node:
        result["content"] = [
            _replace_placeholders(child, stored)
            for child in children(node)
            if not (
                child.get("type") == "image"
                and "fileId" in attrs(child)
                and str(attrs(child)["fileId"]) not in stored
            )
        ]
    return result
