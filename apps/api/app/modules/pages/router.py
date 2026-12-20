import uuid
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import Field

from app.core.client_info import ClientInfoDep
from app.core.pagination import CursorPage, PageParams
from app.modules.pages.dependencies import PageServiceDep
from app.modules.pages.schemas import (
    CreatePageRequest,
    DuplicatePageRequest,
    FoundPage,
    HiddenPage,
    MoveFavoriteRequest,
    MovePageRequest,
    PageNode,
    PageResponse,
    RecentPage,
    UpdatePageRequest,
)
from app.modules.pages.service import TreeItem
from app.modules.sessions.dependencies import ActorDep

router = APIRouter(prefix="/pages", tags=["pages"])
lists_router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["pages"])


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
