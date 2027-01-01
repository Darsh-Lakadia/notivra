import uuid
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.core.authz import AccessLevel
from app.core.client_info import ClientInfoDep
from app.core.pagination import CursorPage, PageParams
from app.modules.comments.models import CommentThread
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
    StorageUsage,
)
from app.modules.files.service import DOWNLOAD_SECONDS
from app.modules.pages.dependencies import (
    PageCommentsDep,
    PageDatabasesDep,
    PageFilesDep,
    PageInboxDep,
    PageRevisionsDep,
    PageServiceDep,
    PageSharingDep,
    PageTransferDep,
)
from app.modules.pages.inbox import InboxItem
from app.modules.pages.models import Page
from app.modules.pages.repository import SearchFilter
from app.modules.pages.schemas import (
    CommentRequest,
    CreatePageRequest,
    CreateShareLinkRequest,
    DuplicatePageRequest,
    ExportRequest,
    FoundPage,
    HiddenPage,
    ImportRequest,
    InheritanceRequest,
    JobResponse,
    MoveFavoriteRequest,
    MovePageRequest,
    NewShareLink,
    NotificationParams,
    NotificationResponse,
    PageContent,
    PageCover,
    PageNode,
    PageResponse,
    PageSummary,
    PermissionEntry,
    RecentPage,
    RevisionResponse,
    RevisionSummary,
    SaveRevisionRequest,
    SearchResult,
    SetPermissionRequest,
    SharedPage,
    SharedPageInfo,
    ShareLinkResponse,
    SharingResponse,
    StartThreadRequest,
    ThreadParams,
    ThreadResponse,
    UnreadCount,
    UpdatePageRequest,
)
from app.modules.pages.service import TreeItem
from app.modules.pages.sharing import PublicPage, Sharing
from app.modules.sessions.dependencies import ActorDep
from app.modules.users.schemas import UserSummary

router = APIRouter(prefix="/pages", tags=["pages"])
files_router = APIRouter(prefix="/files", tags=["files"])
revisions_router = APIRouter(prefix="/revisions", tags=["pages"])
lists_router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["pages"])
search_router = APIRouter(prefix="/search", tags=["search"])
links_router = APIRouter(prefix="/share-links", tags=["sharing"])
# Without an account: anyone who has the link.
public_router = APIRouter(prefix="/share", tags=["sharing"])
databases_router = APIRouter(prefix="/databases", tags=["databases"])
properties_router = APIRouter(prefix="/properties", tags=["databases"])
views_router = APIRouter(prefix="/views", tags=["databases"])
rows_router = APIRouter(prefix="/rows", tags=["databases"])
threads_router = APIRouter(prefix="/comment-threads", tags=["comments"])
comments_router = APIRouter(prefix="/comments", tags=["comments"])
jobs_router = APIRouter(prefix="/jobs", tags=["exports"])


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


@lists_router.get("/shared", operation_id="listSharedPages")
async def list_shared_pages(
    workspace_id: uuid.UUID, actor: ActorDep, service: PageServiceDep
) -> list[PageNode]:
    """Pages shared with the user whose parent they cannot open, so the tree does not show them.
    At most 100, by title."""
    return [_node(item) for item in await service.list_shared(actor, workspace_id)]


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


class ContentSearchParams(BaseModel):
    q: str = Field(min_length=1, max_length=200)
    # Left out: every workspace the user is in.
    workspace_id: uuid.UUID | None = None
    kind: Literal["page", "database"] | None = None
    created_by: uuid.UUID | None = None
    edited_by: uuid.UUID | None = None
    edited_after: datetime | None = None
    edited_before: datetime | None = None
    include_archived: bool = False
    sort: Literal["relevance", "edited"] = "relevance"
    limit: int = Field(default=20, ge=1, le=50)


@search_router.get("", operation_id="searchContent")
async def search_content(
    actor: ActorDep, service: PageServiceDep, params: Annotated[ContentSearchParams, Query()]
) -> list[SearchResult]:
    """Pages by the words in their title and content, the best matches first. Only pages the
    user can open are found."""
    filters = SearchFilter(
        kind=params.kind,
        created_by=params.created_by,
        edited_by=params.edited_by,
        edited_after=params.edited_after,
        edited_before=params.edited_before,
        include_archived=params.include_archived,
        sort=params.sort,
    )
    hits = await service.full_text(actor, params.q, params.workspace_id, filters, params.limit)
    return [
        SearchResult.model_validate(
            {**vars(hit.page), "breadcrumbs": hit.breadcrumbs, "snippet": hit.snippet}
        )
        for hit in hits
    ]


@search_router.get("/suggest", operation_id="suggestPages")
async def suggest_pages(
    actor: ActorDep,
    service: PageServiceDep,
    workspace_id: uuid.UUID,
    q: Annotated[str, Query(max_length=200)] = "",
) -> list[FoundPage]:
    """Titles that look like what is typed, for the search box. Typos are forgiven."""
    return [
        FoundPage.model_validate({**vars(page), "breadcrumbs": breadcrumbs})
        for page, breadcrumbs in await service.suggest(actor, workspace_id, q)
    ]


@router.get("/{page_id}/backlinks", operation_id="listBacklinks")
async def list_backlinks(
    page_id: uuid.UUID, actor: ActorDep, service: PageServiceDep
) -> list[FoundPage]:
    """Pages that link to or mention this one, as far as the user can see them."""
    return [
        FoundPage.model_validate({**vars(page), "breadcrumbs": breadcrumbs})
        for page, breadcrumbs in await service.backlinks(actor, page_id)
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


@files_router.get(
    "/{file_id}/preview",
    operation_id="getFilePreview",
    status_code=HTTPStatus.FOUND,
    response_class=RedirectResponse,
)
async def get_file_preview(
    file_id: uuid.UUID, actor: ActorDep, files: PageFilesDep
) -> RedirectResponse:
    """A smaller picture of an image, or of the first page of a PDF, as WebP. It is made in the
    background after the upload, so it may not be there yet."""
    url = await files.sign_preview(actor, file_id)
    return RedirectResponse(
        url, HTTPStatus.FOUND, {"Cache-Control": f"private, max-age={DOWNLOAD_SECONDS // 2}"}
    )


@lists_router.get("/storage", operation_id="getStorageUsage")
async def get_storage_usage(
    workspace_id: uuid.UUID, actor: ActorDep, files: PageFilesDep
) -> StorageUsage:
    """What the files of the workspace take up, by kind, and the largest ones. For owners and
    admins."""
    return await files.usage(actor, workspace_id)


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


# --- Sharing ---


def _sharing(sharing: Sharing) -> SharingResponse:
    return SharingResponse(
        inherit_permissions=sharing.page.inherit_permissions,
        member_default_access=sharing.default_access,
        restricted_by=sharing.restricted_by and PageSummary.model_validate(sharing.restricted_by),
        entries=[
            PermissionEntry.model_validate(
                {
                    "id": entry.permission.id,
                    "user": entry.user and UserSummary.model_validate(entry.user),
                    "access_level": entry.permission.access_level,
                    "inherited_from": entry.inherited_from
                    and PageSummary.model_validate(entry.inherited_from),
                }
            )
            for entry in sharing.entries
        ],
        links=None
        if sharing.links is None
        else [ShareLinkResponse.model_validate(link) for link in sharing.links],
    )


@router.get("/{page_id}/sharing", operation_id="getSharing")
async def get_sharing(
    page_id: uuid.UUID, actor: ActorDep, sharing: PageSharingDep
) -> SharingResponse:
    """Who can open the page and how, and its links. Links only for those with full access."""
    return _sharing(await sharing.get(actor, page_id))


@router.put("/{page_id}/permissions", operation_id="setPermission")
async def set_permission(
    page_id: uuid.UUID,
    body: SetPermissionRequest,
    actor: ActorDep,
    sharing: PageSharingDep,
    client: ClientInfoDep,
) -> SharingResponse:
    """Share the page with a person, or with every member, or change their access. It applies
    to the pages below too, except those that stop inheriting."""
    await sharing.set_permission(
        actor, page_id, body.user_id, AccessLevel(body.access_level), client
    )
    return _sharing(await sharing.get(actor, page_id))


@router.delete(
    "/{page_id}/permissions/{permission_id}",
    operation_id="removePermission",
    status_code=HTTPStatus.NO_CONTENT,
)
async def remove_permission(
    page_id: uuid.UUID,
    permission_id: uuid.UUID,
    actor: ActorDep,
    sharing: PageSharingDep,
    client: ClientInfoDep,
) -> None:
    await sharing.remove_permission(actor, page_id, permission_id, client)


@router.put("/{page_id}/inheritance", operation_id="setInheritance")
async def set_inheritance(
    page_id: uuid.UUID,
    body: InheritanceRequest,
    actor: ActorDep,
    sharing: PageSharingDep,
    client: ClientInfoDep,
) -> SharingResponse:
    """`false` restricts the page to the people it is shared with directly. Whoever does it
    keeps full access."""
    await sharing.set_inheritance(actor, page_id, inherit=body.inherit_permissions, client=client)
    return _sharing(await sharing.get(actor, page_id))


@router.post(
    "/{page_id}/share-links", operation_id="createShareLink", status_code=HTTPStatus.CREATED
)
async def create_share_link(
    page_id: uuid.UUID,
    body: CreateShareLinkRequest,
    actor: ActorDep,
    sharing: PageSharingDep,
    client: ClientInfoDep,
) -> NewShareLink:
    """A link that anyone can read the page with, without an account. The token is shown once."""
    link, token = await sharing.create_link(
        actor,
        page_id,
        include_subpages=body.include_subpages,
        expires_at=body.expires_at,
        client=client,
    )
    return NewShareLink.model_validate({**vars(link), "token": token})


@links_router.delete(
    "/{link_id}", operation_id="revokeShareLink", status_code=HTTPStatus.NO_CONTENT
)
async def revoke_share_link(
    link_id: uuid.UUID, actor: ActorDep, sharing: PageSharingDep, client: ClientInfoDep
) -> None:
    """The link stops working at once."""
    await sharing.revoke_link(actor, link_id, client)


def _public(shared: PublicPage) -> SharedPage:
    page = shared.page
    return SharedPage(
        page=SharedPageInfo.model_validate(
            {**vars(page), "cover": _cover(page), "full_width": page.full_width}
        ),
        content=shared.content,
        children=[PageSummary.model_validate(child) for child in shared.children],
        breadcrumbs=[PageSummary.model_validate(item) for item in shared.breadcrumbs],
        linked_pages=[PageSummary.model_validate(item) for item in shared.linked],
    )


@public_router.get("/{token}", operation_id="openSharedPage")
async def open_shared_page(
    token: str, sharing: PageSharingDep, client: ClientInfoDep
) -> SharedPage:
    """The shared page, for anyone with the link."""
    return _public(await sharing.open(token, None, client))


@public_router.get("/{token}/pages/{page_id}", operation_id="openSharedSubpage")
async def open_shared_subpage(
    token: str, page_id: uuid.UUID, sharing: PageSharingDep, client: ClientInfoDep
) -> SharedPage:
    """A page below the shared one, when the link includes them."""
    return _public(await sharing.open(token, page_id, client))


@public_router.get(
    "/{token}/files/{file_id}",
    operation_id="getSharedFile",
    status_code=HTTPStatus.FOUND,
    response_class=RedirectResponse,
)
async def get_shared_file(
    token: str, file_id: uuid.UUID, sharing: PageSharingDep, client: ClientInfoDep
) -> RedirectResponse:
    """An image or file that a shared page shows."""
    url = await sharing.sign_file(token, file_id, client)
    return RedirectResponse(
        url, HTTPStatus.FOUND, {"Cache-Control": f"private, max-age={DOWNLOAD_SECONDS // 2}"}
    )


# --- Comments ---


@router.get("/{page_id}/comments", operation_id="listThreads", tags=["comments"])
async def list_threads(
    page_id: uuid.UUID,
    actor: ActorDep,
    comments: PageCommentsDep,
    params: Annotated[ThreadParams, Query()],
) -> list[ThreadResponse]:
    """The page's threads, the oldest first, each with its comments. At most 500."""
    return [_thread(thread) for thread in await comments.list(actor, page_id, params.status)]


@router.post(
    "/{page_id}/comments",
    operation_id="startThread",
    status_code=HTTPStatus.CREATED,
    tags=["comments"],
)
async def start_thread(
    page_id: uuid.UUID, body: StartThreadRequest, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse:
    """A thread with its first comment, on the page or, `is_inline`, on a part of its text.
    People who are mentioned and can open the page get a notification."""
    thread = await comments.start(
        actor,
        page_id,
        thread_id=body.id,
        is_inline=body.is_inline,
        quote=body.quote,
        body=body.body,
    )
    return _thread(thread)


@threads_router.post("/{thread_id}/comments", operation_id="replyToThread")
async def reply_to_thread(
    thread_id: uuid.UUID, body: CommentRequest, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse:
    """Opens a resolved thread again. The others in the thread get a notification."""
    return _thread(await comments.reply(actor, thread_id, body.body))


@threads_router.post("/{thread_id}/resolve", operation_id="resolveThread")
async def resolve_thread(
    thread_id: uuid.UUID, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse:
    return _thread(await comments.set_status(actor, thread_id, resolved=True))


@threads_router.post("/{thread_id}/reopen", operation_id="reopenThread")
async def reopen_thread(
    thread_id: uuid.UUID, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse:
    return _thread(await comments.set_status(actor, thread_id, resolved=False))


@threads_router.delete(
    "/{thread_id}", operation_id="deleteThread", status_code=HTTPStatus.NO_CONTENT
)
async def delete_thread(thread_id: uuid.UUID, actor: ActorDep, comments: PageCommentsDep) -> None:
    """By who started it, or by people with full access."""
    await comments.delete_thread(actor, thread_id)


@comments_router.patch("/{comment_id}", operation_id="editComment")
async def edit_comment(
    comment_id: uuid.UUID, body: CommentRequest, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse:
    """Only by who wrote it. People mentioned for the first time get a notification."""
    return _thread(await comments.edit(actor, comment_id, body.body))


@comments_router.delete("/{comment_id}", operation_id="deleteComment")
async def delete_comment(
    comment_id: uuid.UUID, actor: ActorDep, comments: PageCommentsDep
) -> ThreadResponse | None:
    """By who wrote it, or by people with full access. Null when the thread had no other
    comments: it is deleted with it."""
    thread = await comments.delete(actor, comment_id)
    return _thread(thread) if thread else None


def _thread(thread: CommentThread) -> ThreadResponse:
    return ThreadResponse.model_validate(thread)


# --- Notifications ---


@lists_router.get("/notifications", operation_id="listNotifications", tags=["notifications"])
async def list_notifications(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    inbox: PageInboxDep,
    params: Annotated[NotificationParams, Query()],
) -> CursorPage[NotificationResponse]:
    """The user's notifications in the workspace, the newest first. `unread=true` for the
    unread ones only. Those about pages the user cannot open any more are left out."""
    items, cursor = await inbox.list(actor, workspace_id, params, unread_only=params.unread)
    return CursorPage(data=[_notification(item) for item in items], next_cursor=cursor)


@lists_router.get(
    "/notifications/unread-count", operation_id="countUnreadNotifications", tags=["notifications"]
)
async def count_unread_notifications(
    workspace_id: uuid.UUID, actor: ActorDep, inbox: PageInboxDep
) -> UnreadCount:
    return UnreadCount(count=await inbox.count_unread(actor, workspace_id))


@lists_router.post(
    "/notifications/read",
    operation_id="markAllNotificationsRead",
    status_code=HTTPStatus.NO_CONTENT,
    tags=["notifications"],
)
async def mark_all_notifications_read(
    workspace_id: uuid.UUID, actor: ActorDep, inbox: PageInboxDep
) -> None:
    await inbox.mark_read(actor, workspace_id, None)


@lists_router.post(
    "/notifications/{notification_id}/read",
    operation_id="markNotificationRead",
    status_code=HTTPStatus.NO_CONTENT,
    tags=["notifications"],
)
async def mark_notification_read(
    workspace_id: uuid.UUID, notification_id: uuid.UUID, actor: ActorDep, inbox: PageInboxDep
) -> None:
    await inbox.mark_read(actor, workspace_id, notification_id)


def _notification(item: InboxItem) -> NotificationResponse:
    notification, payload = item.notification, item.notification.payload
    return NotificationResponse(
        id=notification.id,
        type=notification.type,
        created_at=notification.created_at,
        read_at=notification.read_at,
        actor=UserSummary.model_validate(notification.actor) if notification.actor else None,
        page=PageSummary.model_validate(item.page) if item.page else None,
        thread_id=payload.get("thread_id"),
        comment_id=payload.get("comment_id"),
        excerpt=payload.get("excerpt"),
        access_level=payload.get("access_level"),
        job_id=payload.get("job_id"),
    )


# --- Exports and imports ---


@router.post(
    "/{page_id}/exports",
    operation_id="exportPage",
    status_code=HTTPStatus.ACCEPTED,
    tags=["exports"],
)
async def export_page(
    page_id: uuid.UUID, body: ExportRequest, actor: ActorDep, transfer: PageTransferDep
) -> JobResponse:
    """Start an export, which runs in the background. Ask for the job until it is `done`, then
    download it. A notification tells the user when it is ready, too. Anyone who can see the
    page can export it; pages inside it that they cannot see are left out."""
    return JobResponse.model_validate(
        await transfer.start_export(actor, page_id, body), from_attributes=True
    )


@router.post(
    "/{page_id}/imports",
    operation_id="importIntoPage",
    status_code=HTTPStatus.ACCEPTED,
    tags=["exports"],
)
async def import_into_page(
    page_id: uuid.UUID, body: ImportRequest, actor: ActorDep, transfer: PageTransferDep
) -> JobResponse:
    """Replace the page's title and content with those of a Markdown, HTML, Word or PDF file
    that was uploaded to the page. What was there before is kept as a version."""
    return JobResponse.model_validate(
        await transfer.start_import(actor, page_id, body), from_attributes=True
    )


@jobs_router.get("/{job_id}", operation_id="getJob")
async def get_job(job_id: uuid.UUID, actor: ActorDep, transfer: PageTransferDep) -> JobResponse:
    """Only the person who started it can see it."""
    return JobResponse.model_validate(await transfer.get(actor, job_id), from_attributes=True)


@jobs_router.get(
    "/{job_id}/download",
    operation_id="downloadExport",
    status_code=HTTPStatus.FOUND,
    response_class=RedirectResponse,
)
async def download_export(
    job_id: uuid.UUID, actor: ActorDep, transfer: PageTransferDep
) -> RedirectResponse:
    """Go to the exported file. Exports can be downloaded for 7 days."""
    url = await transfer.sign_download(actor, job_id)
    return RedirectResponse(url, HTTPStatus.FOUND, {"Cache-Control": "no-store"})
