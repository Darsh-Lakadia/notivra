import uuid
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Header, Query
from fastapi.responses import RedirectResponse
from pydantic import Field

from app.core.client_info import ClientInfoDep
from app.core.pagination import CursorPage, PageParams
from app.modules.databases.schemas import (
    CreatePropertyRequest,
    CreateRowRequest,
    CreateViewRequest,
    DatabaseResponse,
    GroupsRequest,
    GroupsResponse,
    PropertyResponse,
    QueryRequest,
    RowResponse,
    SetValueRequest,
    UpdatePropertyRequest,
    UpdateViewRequest,
    ViewResponse,
)
from app.modules.files.schemas import (
    CompleteFileRequest,
    CreateFileRequest,
    FileResponse,
    FileUpload,
    SignedPart,
    SignPartsRequest,
)
from app.modules.files.service import DOWNLOAD_SECONDS
from app.modules.pages.dependencies import (
    PageDatabasesDep,
    PageFilesDep,
    PageRevisionsDep,
    PageServiceDep,
)
from app.modules.pages.models import Page
from app.modules.pages.schemas import (
    CreatePageRequest,
    DuplicatePageRequest,
    FoundPage,
    HiddenPage,
    MoveFavoriteRequest,
    MovePageRequest,
    PageContent,
    PageCover,
    PageNode,
    PageResponse,
    RecentPage,
    RevisionResponse,
    RevisionSummary,
    SaveRevisionRequest,
    UpdatePageRequest,
)
from app.modules.pages.service import TreeItem
from app.modules.sessions.dependencies import ActorDep

router = APIRouter(prefix="/pages", tags=["pages"])
files_router = APIRouter(prefix="/files", tags=["files"])
revisions_router = APIRouter(prefix="/revisions", tags=["pages"])
lists_router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["pages"])
databases_router = APIRouter(prefix="/databases", tags=["databases"])
properties_router = APIRouter(prefix="/properties", tags=["databases"])
views_router = APIRouter(prefix="/views", tags=["databases"])
rows_router = APIRouter(prefix="/rows", tags=["databases"])


class ChildrenParams(PageParams):
    # Left out for the top of the workspace.
    parent_id: uuid.UUID | None = None
    # The sidebar needs a whole level at once, and each item is small.
    limit: int = Field(default=50, ge=1, le=500)


class SearchParams(PageParams):
    q: Annotated[str | None, Query(max_length=200)] = None


def _node(item: TreeItem) -> PageNode:
    return PageNode.model_validate(
        {**vars(item.page), "has_children": item.has_children, "access": item.access}
    )


def _cover(page: Page) -> PageCover | None:
    if page.cover_preset is None and page.cover_file_id is None:
        return None
    return PageCover.model_validate(
        {
            "preset": page.cover_preset,
            "file_id": page.cover_file_id,
            "position": page.cover_position,
        }
    )


@router.post("", operation_id="createPage", status_code=HTTPStatus.CREATED)
async def create_page(
    body: CreatePageRequest, actor: ActorDep, service: PageServiceDep
) -> PageNode:
    """Add a page at the end. Repeating the request returns the page that exists by then."""
    return _node(await service.create(actor, body))


@router.get("/{page_id}", operation_id="getPage")
async def get_page(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> PageResponse:
    details = await service.get(actor, page_id)
    return PageResponse.model_validate(
        {
            **vars(details.page),
            "access": details.access,
            "breadcrumbs": details.breadcrumbs,
            "is_favorite": details.is_favorite,
            "cover": _cover(details.page),
        }
    )


@router.patch("/{page_id}", operation_id="updatePage")
async def update_page(
    page_id: uuid.UUID, body: UpdatePageRequest, actor: ActorDep, service: PageServiceDep
) -> PageNode:
    return _node(await service.update(actor, page_id, body))


@router.post("/{page_id}/move", operation_id="movePage")
async def move_page(
    page_id: uuid.UUID, body: MovePageRequest, actor: ActorDep, service: PageServiceDep
) -> PageNode:
    to_end = "after_id" not in body.model_fields_set
    return _node(await service.move(actor, page_id, body.parent_id, body.after_id, to_end=to_end))


@router.get("/{page_id}/move-targets", operation_id="listMoveTargets")
async def list_move_targets(
    page_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[FoundPage]:
    """Pages to move this page into, the latest changed first. Search to find more of them."""
    return [
        FoundPage.model_validate({**vars(page), "breadcrumbs": breadcrumbs})
        for page, breadcrumbs in await service.list_move_targets(actor, page_id, q)
    ]


@router.post("/{page_id}/duplicate", operation_id="duplicatePage", status_code=HTTPStatus.CREATED)
async def duplicate_page(
    page_id: uuid.UUID, body: DuplicatePageRequest, actor: ActorDep, service: PageServiceDep
) -> PageNode:
    return _node(await service.duplicate(actor, page_id, include_subpages=body.include_subpages))


@router.post("/{page_id}/archive", operation_id="archivePage", status_code=HTTPStatus.NO_CONTENT)
async def archive_page(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> None:
    await service.set_archived(actor, page_id, archived=True)


@router.post(
    "/{page_id}/unarchive", operation_id="unarchivePage", status_code=HTTPStatus.NO_CONTENT
)
async def unarchive_page(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> None:
    await service.set_archived(actor, page_id, archived=False)


@router.delete("/{page_id}", operation_id="trashPage", status_code=HTTPStatus.NO_CONTENT)
async def trash_page(
    page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep, client: ClientInfoDep
) -> None:
    """Move the page and everything below it to the trash, for 30 days."""
    await service.trash(actor, page_id, client)


@router.post("/{page_id}/restore", operation_id="restorePage", status_code=HTTPStatus.NO_CONTENT)
async def restore_page(
    page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep, client: ClientInfoDep
) -> None:
    await service.restore(actor, page_id, client)


@router.delete("/{page_id}/permanent", operation_id="deletePage", status_code=HTTPStatus.NO_CONTENT)
async def delete_page(
    page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep, client: ClientInfoDep
) -> None:
    """Delete a page that is in the trash. This cannot be undone."""
    await service.delete(actor, page_id, client)


@router.put("/{page_id}/favorite", operation_id="addFavorite", status_code=HTTPStatus.NO_CONTENT)
async def add_favorite(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> None:
    await service.add_favorite(actor, page_id)


@router.delete(
    "/{page_id}/favorite", operation_id="removeFavorite", status_code=HTTPStatus.NO_CONTENT
)
async def remove_favorite(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> None:
    await service.remove_favorite(actor, page_id)


@router.post(
    "/{page_id}/favorite/move", operation_id="moveFavorite", status_code=HTTPStatus.NO_CONTENT
)
async def move_favorite(
    page_id: uuid.UUID, body: MoveFavoriteRequest, actor: ActorDep, service: PageServiceDep
) -> None:
    await service.move_favorite(actor, page_id, body.after_id)


@router.post("/{page_id}/visit", operation_id="visitPage", status_code=HTTPStatus.NO_CONTENT)
async def visit_page(page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep) -> None:
    """Remember that the user opened this page, for the list of recent pages."""
    await service.record_visit(actor, page_id)


@lists_router.get("/pages", operation_id="listPages")
async def list_pages(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    params: Annotated[ChildrenParams, Query()],
) -> CursorPage[PageNode]:
    """One level of the page tree, in order."""
    items, cursor = await service.list_children(actor, workspace_id, params.parent_id, params)
    return CursorPage(data=[_node(item) for item in items], next_cursor=cursor)


@lists_router.get("/favorites", operation_id="listFavorites")
async def list_favorites(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    params: Annotated[PageParams, Query()],
) -> CursorPage[PageNode]:
    items, cursor = await service.list_favorites(actor, workspace_id, params)
    return CursorPage(data=[_node(item) for item in items], next_cursor=cursor)


@lists_router.get("/recent", operation_id="listRecentPages")
async def list_recent_pages(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    params: Annotated[PageParams, Query()],
) -> CursorPage[RecentPage]:
    visits, cursor = await service.list_recent(actor, workspace_id, params)
    data = [
        RecentPage.model_validate({**vars(visit.page), "visited_at": visit.visited_at})
        for visit in visits
    ]
    return CursorPage(data=data, next_cursor=cursor)


@lists_router.get("/page-search", operation_id="searchPages")
async def search_pages(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[FoundPage]:
    """Pages with this text in their title, the latest changed first."""
    return [
        FoundPage.model_validate({**vars(page), "breadcrumbs": breadcrumbs})
        for page, breadcrumbs in await service.search(actor, workspace_id, q)
    ]


@lists_router.get("/trash", operation_id="listTrash")
async def list_trash(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    params: Annotated[SearchParams, Query()],
) -> CursorPage[HiddenPage]:
    """Deleted pages, the latest first. Pages that were deleted with their parent are left out."""
    items, cursor = await service.list_trash(actor, workspace_id, params.q, params)
    data = [
        HiddenPage.model_validate({**vars(page), "hidden_at": page.deleted_at, "access": access})
        for page, access in items
    ]
    return CursorPage(data=data, next_cursor=cursor)


@lists_router.get("/archive", operation_id="listArchive")
async def list_archive(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: PageServiceDep,
    params: Annotated[SearchParams, Query()],
) -> CursorPage[HiddenPage]:
    items, cursor = await service.list_archive(actor, workspace_id, params.q, params)
    data = [
        HiddenPage.model_validate({**vars(page), "hidden_at": page.archived_at, "access": access})
        for page, access in items
    ]
    return CursorPage(data=data, next_cursor=cursor)


# --- Files ---


@files_router.post("", operation_id="createFile", status_code=HTTPStatus.CREATED)
async def create_file(body: CreateFileRequest, actor: ActorDep, files: PageFilesDep) -> FileUpload:
    """Start an upload. The content goes straight to the storage.

    Repeat the request to continue an upload that was interrupted.
    """
    return await files.start(actor, body)


@files_router.post("/{file_id}/parts", operation_id="signFileParts")
async def sign_file_parts(
    file_id: uuid.UUID, body: SignPartsRequest, actor: ActorDep, files: PageFilesDep
) -> list[SignedPart]:
    """Addresses for the next parts. Each works for an hour."""
    return await files.sign_parts(actor, file_id, body.numbers)


@files_router.post("/{file_id}/complete", operation_id="completeFile")
async def complete_file(
    file_id: uuid.UUID, body: CompleteFileRequest, actor: ActorDep, files: PageFilesDep
) -> FileResponse:
    """Say that everything was sent. The file is checked, and can be used from then on."""
    return FileResponse.model_validate(await files.complete(actor, file_id, body.content_type))


@files_router.get("/{file_id}", operation_id="getFile")
async def get_file(file_id: uuid.UUID, actor: ActorDep, files: PageFilesDep) -> FileResponse:
    return FileResponse.model_validate(await files.get(actor, file_id))


@files_router.get(
    "/{file_id}/content",
    operation_id="getFileContent",
    status_code=HTTPStatus.FOUND,
    response_class=RedirectResponse,
)
async def get_file_content(
    file_id: uuid.UUID, actor: ActorDep, files: PageFilesDep, *, download: bool = False
) -> RedirectResponse:
    """Go to the content. The address in the storage works for a short time only."""
    url = await files.sign_download(actor, file_id, as_download=download)
    # Shorter than the address works, so that the browser never goes to one that expired.
    return RedirectResponse(
        url, HTTPStatus.FOUND, {"Cache-Control": f"private, max-age={DOWNLOAD_SECONDS // 2}"}
    )


@files_router.delete("/{file_id}", operation_id="deleteFile", status_code=HTTPStatus.NO_CONTENT)
async def delete_file(file_id: uuid.UUID, actor: ActorDep, files: PageFilesDep) -> None:
    """Pages that show the file keep a note that it is gone. Also cancels an upload."""
    await files.delete(actor, file_id)


# --- Content and history ---


@router.get("/{page_id}/content", operation_id="getPageContent")
async def get_page_content(
    page_id: uuid.UUID, actor: ActorDep, revisions: PageRevisionsDep
) -> PageContent:
    """The content as it is now, for readers that do not speak Yjs. Editors use the realtime
    connection instead."""
    return PageContent(content=await revisions.read_current(actor, page_id))


@router.get("/{page_id}/revisions", operation_id="listRevisions")
async def list_revisions(
    page_id: uuid.UUID,
    actor: ActorDep,
    revisions: PageRevisionsDep,
    params: Annotated[PageParams, Query()],
) -> CursorPage[RevisionSummary]:
    """Earlier versions, the latest first."""
    items, cursor = await revisions.list(actor, page_id, params)
    return CursorPage(
        data=[RevisionSummary.model_validate(item) for item in items], next_cursor=cursor
    )


@router.post("/{page_id}/revisions", operation_id="saveRevision", status_code=HTTPStatus.CREATED)
async def save_revision(
    page_id: uuid.UUID, body: SaveRevisionRequest, actor: ActorDep, revisions: PageRevisionsDep
) -> RevisionSummary:
    """Keep the content as it is now, under a name. Named versions are never thinned out."""
    return RevisionSummary.model_validate(await revisions.save(actor, page_id, body.name))


@revisions_router.get("/{revision_id}", operation_id="getRevision")
async def get_revision(
    revision_id: uuid.UUID, actor: ActorDep, revisions: PageRevisionsDep
) -> RevisionResponse:
    revision, content = await revisions.get(actor, revision_id)
    return RevisionResponse.model_validate({**vars(revision), "content": content})


@revisions_router.post(
    "/{revision_id}/restore", operation_id="restoreRevision", status_code=HTTPStatus.NO_CONTENT
)
async def restore_revision(
    revision_id: uuid.UUID, actor: ActorDep, revisions: PageRevisionsDep
) -> None:
    """The page gets this content again. What it had before is kept as a version too."""
    await revisions.restore(actor, revision_id)


# --- Databases ---


@databases_router.get("/{database_id}", operation_id="getDatabase")
async def get_database(
    database_id: uuid.UUID, actor: ActorDep, databases: PageDatabasesDep
) -> DatabaseResponse:
    """Properties and views. The page itself comes from GET /pages/{id}."""
    return await databases.get(actor, database_id)


@databases_router.post(
    "/{database_id}/properties", operation_id="createProperty", status_code=HTTPStatus.CREATED
)
async def create_property(
    database_id: uuid.UUID,
    body: CreatePropertyRequest,
    actor: ActorDep,
    databases: PageDatabasesDep,
) -> PropertyResponse:
    return await databases.add_property(actor, database_id, body)


@properties_router.patch("/{property_id}", operation_id="updateProperty")
async def update_property(
    property_id: uuid.UUID,
    body: UpdatePropertyRequest,
    actor: ActorDep,
    databases: PageDatabasesDep,
) -> PropertyResponse:
    """Changing the type converts the values that can be converted."""
    return await databases.update_property(actor, property_id, body)


@properties_router.delete(
    "/{property_id}", operation_id="deleteProperty", status_code=HTTPStatus.NO_CONTENT
)
async def delete_property(
    property_id: uuid.UUID, actor: ActorDep, databases: PageDatabasesDep
) -> None:
    await databases.delete_property(actor, property_id)


@databases_router.post(
    "/{database_id}/views", operation_id="createView", status_code=HTTPStatus.CREATED
)
async def create_view(
    database_id: uuid.UUID, body: CreateViewRequest, actor: ActorDep, databases: PageDatabasesDep
) -> ViewResponse:
    return await databases.add_view(actor, database_id, body)


@views_router.patch("/{view_id}", operation_id="updateView")
async def update_view(
    view_id: uuid.UUID, body: UpdateViewRequest, actor: ActorDep, databases: PageDatabasesDep
) -> ViewResponse:
    return await databases.update_view(actor, view_id, body)


@views_router.delete("/{view_id}", operation_id="deleteView", status_code=HTTPStatus.NO_CONTENT)
async def delete_view(view_id: uuid.UUID, actor: ActorDep, databases: PageDatabasesDep) -> None:
    await databases.delete_view(actor, view_id)


@databases_router.post("/{database_id}/query", operation_id="queryDatabase")
async def query_database(
    database_id: uuid.UUID, body: QueryRequest, actor: ActorDep, databases: PageDatabasesDep
) -> CursorPage[RowResponse]:
    """Rows, filtered and sorted on the server. A POST, because filters can be long."""
    rows, cursor = await databases.query(actor, database_id, body)
    return CursorPage(data=rows, next_cursor=cursor)


@databases_router.post("/{database_id}/groups", operation_id="groupDatabase")
async def group_database(
    database_id: uuid.UUID, body: GroupsRequest, actor: ActorDep, databases: PageDatabasesDep
) -> GroupsResponse:
    """How many rows each option, person or checkbox state has, for board columns."""
    return GroupsResponse(data=await databases.groups(actor, database_id, body))


@databases_router.post(
    "/{database_id}/rows", operation_id="createRow", status_code=HTTPStatus.CREATED
)
async def create_row(
    database_id: uuid.UUID, body: CreateRowRequest, actor: ActorDep, databases: PageDatabasesDep
) -> RowResponse:
    """The client chooses the ID, so the request can be repeated. Rows are pages: they are moved,
    deleted and restored through /pages."""
    return await databases.add_row(actor, database_id, body)


@rows_router.get("/{row_id}", operation_id="getRow")
async def get_row(row_id: uuid.UUID, actor: ActorDep, databases: PageDatabasesDep) -> RowResponse:
    return await databases.get_row(actor, row_id)


@rows_router.put("/{row_id}/values/{property_id}", operation_id="setValue")
async def set_value(
    row_id: uuid.UUID,
    property_id: uuid.UUID,
    body: SetValueRequest,
    actor: ActorDep,
    databases: PageDatabasesDep,
    if_match: Annotated[int | None, Header(description="The value's version.")] = None,
) -> RowResponse:
    """One cell. With If-Match, a value somebody else changed in the meantime gives 412."""
    return await databases.set_value(actor, row_id, property_id, body.value, if_match)
