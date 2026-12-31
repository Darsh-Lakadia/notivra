"""The page tree: creating, moving, deleting and finding pages."""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import (
    AccessLevel,
    PageAction,
    PageRule,
    Role,
    WorkspaceAction,
    page_access,
    page_allows,
)
from app.core.client_info import ClientInfo
from app.core.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from app.core.ids import new_id
from app.core.ordering import key_between
from app.core.pagination import PageParams
from app.core.realtime import Event, EventType, Realtime
from app.core.security import Actor
from app.modules.audit.service import AuditService
from app.modules.databases.service import CopiedPage, DatabaseService
from app.modules.documents.service import DocumentService
from app.modules.files.content_types import is_image
from app.modules.files.models import File
from app.modules.files.repository import FileRepository
from app.modules.pages.models import MAX_TITLE, Favorite, Page, PageVisit
from app.modules.pages.repository import PageRepository, SearchFilter
from app.modules.pages.schemas import CreatePageRequest, UpdatePageRequest
from app.modules.search.service import SearchIndex
from app.modules.workspaces.models import WorkspaceMember
from app.modules.workspaces.service import WorkspaceAccess

# How long a deleted page can be restored.
TRASH_RETENTION = timedelta(days=30)
MAX_DUPLICATED_PAGES = 2000
MAX_RESULTS = 20
MAX_SUGGESTIONS = 8
# In the sidebar. More would need a page of their own.
MAX_SHARED = 100
MAX_SEARCH_WORDS = 10


@dataclass(frozen=True)
class SearchHit:
    page: Page
    breadcrumbs: list[Page]
    # The words around the matches, which are between \ue000 and \ue001.
    snippet: str | None


@dataclass(frozen=True, slots=True)
class PageGrant:
    """A page that the actor may use, and how."""

    page: Page
    member: WorkspaceMember
    access: AccessLevel
    # The nearest page, going up, that has its own list of people. None: the whole workspace.
    boundary: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class PageDetails:
    page: Page
    access: AccessLevel
    breadcrumbs: list[Page]
    is_favorite: bool


@dataclass(frozen=True, slots=True)
class TreeItem:
    page: Page
    access: AccessLevel
    has_children: bool


class PageAccess:
    """Decides who may do what with a page. Other modules use this too."""

    def __init__(self, session: AsyncSession) -> None:
        self._pages = PageRepository(session)
        self._workspaces = WorkspaceAccess(session)

    async def authorize(
        self, actor: Actor, page_id: uuid.UUID, action: PageAction, *, in_trash: bool = False
    ) -> PageGrant:
        """`in_trash` also accepts pages in the trash, which otherwise cannot be changed."""
        page = await self._pages.get(page_id)
        if page is None:
            raise _not_found()
        member = await self._workspaces.find(actor, page.workspace_id)
        if member is None:
            raise _not_found()
        rules = await self.load_rules(member, [page])
        chain = [rules[ancestor] for ancestor in page.path]
        access = _evaluate(member, chain)
        if not page_allows(access, PageAction.VIEW):
            # The same answer as for a page that does not exist.
            raise _not_found()
        if not page_allows(access, action):
            raise PermissionDenied("Your access to this page does not allow this.")
        if page.deleted_at is not None and not in_trash and action is not PageAction.VIEW:
            raise Conflict("This page is in the trash. Restore it first.", code="page_in_trash")
        boundary = next(
            (ancestor for ancestor in reversed(page.path) if not rules[ancestor].inherits), None
        )
        return PageGrant(page, member, access, boundary)

    async def load_rules(
        self, member: WorkspaceMember, pages: Iterable[Page]
    ) -> dict[uuid.UUID, PageRule]:
        ids = {ancestor for page in pages for ancestor in page.path}
        return await self._pages.load_rules(ids, member)

    async def readers(self, page: Page, user_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        """Those of the people who can open the page, for example to tell them about it."""
        found = set()
        for user_id in set(user_ids):
            member = await self._workspaces.membership_of(user_id, page.workspace_id)
            if member is None:
                continue
            if page_allows((await self.resolve(member, [page]))[page.id], PageAction.VIEW):
                found.add(user_id)
        return found

    async def resolve(
        self, member: WorkspaceMember, pages: Sequence[Page]
    ) -> dict[uuid.UUID, AccessLevel]:
        rules = await self.load_rules(member, pages)
        return {
            page.id: _evaluate(member, [rules[ancestor] for ancestor in page.path])
            for page in pages
        }


class FileAccess:
    """Files can be used by everyone who can see a page that shows them."""

    def __init__(self, session: AsyncSession) -> None:
        self._files = FileRepository(session)
        self._pages = PageRepository(session)
        self._workspaces = WorkspaceAccess(session)

    async def authorize(self, actor: Actor, file_id: uuid.UUID) -> File:
        file = await self._files.get(file_id)
        if file is None or file.workspace_id is None:
            raise NotFound("This file does not exist.")
        member = await self._workspaces.find(actor, file.workspace_id)
        if member is None or (
            file.uploaded_by != actor.user_id
            and not await self._pages.shows_file(file_id, file.page_id, member)
        ):
            # The same answer as for a file that does not exist.
            raise NotFound("This file does not exist.")
        return file


class PageService:
    def __init__(self, session: AsyncSession, *, audit: AuditService, realtime: Realtime) -> None:
        self._session = session
        self._pages = PageRepository(session)
        self._access = PageAccess(session)
        self._workspaces = WorkspaceAccess(session)
        self._audit = audit
        self._realtime = realtime
        self._documents = DocumentService(session)
        self._files = FileAccess(session)
        self._databases = DatabaseService(session)
        self._search = SearchIndex(session)

    # --- Reading ---

    async def get(self, actor: Actor, page_id: uuid.UUID) -> PageDetails:
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW)
        breadcrumbs = await self._load_breadcrumbs(grant.member, [grant.page])
        return PageDetails(
            page=grant.page,
            access=grant.access,
            breadcrumbs=breadcrumbs[page_id],
            is_favorite=await self._pages.get_favorite(actor.user_id, page_id) is not None,
        )

    async def list_children(
        self,
        actor: Actor,
        workspace_id: uuid.UUID,
        parent_id: uuid.UUID | None,
        params: PageParams,
    ) -> tuple[list[TreeItem], str | None]:
        if parent_id is None:
            member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        else:
            grant = await self._access.authorize(actor, parent_id, PageAction.VIEW)
            member = grant.member
            if member.workspace_id != workspace_id:
                raise _not_found()
        pages, cursor = await self._pages.list_children(workspace_id, parent_id, member, params)
        return await self._with_children(member, pages), cursor

    async def list_trash(
        self, actor: Actor, workspace_id: uuid.UUID, search: str | None, params: PageParams
    ) -> tuple[list[tuple[Page, AccessLevel]], str | None]:
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        pages, cursor = await self._pages.list_trash(member, search, params)
        access = await self._access.resolve(member, pages)
        return [(page, access[page.id]) for page in pages], cursor

    async def list_archive(
        self, actor: Actor, workspace_id: uuid.UUID, search: str | None, params: PageParams
    ) -> tuple[list[tuple[Page, AccessLevel]], str | None]:
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        pages, cursor = await self._pages.list_archive(member, search, params)
        access = await self._access.resolve(member, pages)
        return [(page, access[page.id]) for page in pages], cursor

    # --- Changing ---

    async def create(self, actor: Actor, body: CreatePageRequest) -> TreeItem:
        await self._workspaces.lock(body.workspace_id)
        member, parent_path = await self._authorize_parent(actor, body.workspace_id, body.parent_id)
        existing = await self._pages.get(body.id)
        if existing is not None:
            # A repeated request, after the first answer got lost.
            if (existing.created_by, existing.workspace_id) == (actor.user_id, body.workspace_id):
                return (await self._with_children(member, [existing]))[0]
            raise Conflict("A page with this ID exists already.", code="id_taken")
        page = Page(
            id=body.id,
            workspace_id=body.workspace_id,
            parent_id=body.parent_id,
            path=[*parent_path, body.id],
            position=await self._end_position(body.workspace_id, body.parent_id),
            kind=body.kind,
            title=body.title,
            icon=body.icon,
            icon_file_id=None,
            created_by=actor.user_id,
            updated_by=actor.user_id,
        )
        self._pages.add(page)
        await self._session.flush()
        await self._search.add(page.id, page.title)
        if body.kind == "database":
            await self._databases.create_defaults(page.id, actor.user_id)
        await self._keep_access(page, member, AccessLevel.FULL_ACCESS)
        self._tree_changed(page.workspace_id)
        return (await self._with_children(member, [page]))[0]

    async def add_row(
        self,
        actor: Actor,
        database_id: uuid.UUID,
        row_id: uuid.UUID,
        *,
        title: str,
        after_id: uuid.UUID | None,
    ) -> tuple[Page, bool]:
        """A row of a database. Returns it, and False when it existed already."""
        grant = await self._access.authorize(actor, database_id, PageAction.EDIT)
        database = grant.page
        if database.kind != "database":
            raise NotFound("This database does not exist.")
        if database.is_locked:
            raise Conflict("This database is locked. Unlock it first.", code="page_locked")
        existing = await self._pages.get(row_id)
        if existing is not None:
            if (existing.created_by, existing.parent_id) == (actor.user_id, database_id):
                return existing, False
            raise Conflict("A page with this ID exists already.", code="id_taken")
        row = Page(
            id=row_id,
            workspace_id=database.workspace_id,
            parent_id=database_id,
            path=[*database.path, row_id],
            position="",
            kind="row",
            title=title,
            created_by=actor.user_id,
            updated_by=actor.user_id,
        )
        row.position = (
            await self._position_after(row, after_id)
            if after_id is not None
            else await self._end_position(database.workspace_id, database_id)
        )
        self._pages.add(row)
        await self._session.flush()
        await self._search.add(row.id, title)
        self._tree_changed(row.workspace_id)
        return row, True

    async def update(self, actor: Actor, page_id: uuid.UUID, body: UpdatePageRequest) -> TreeItem:
        grant = await self._access.authorize(actor, page_id, PageAction.EDIT)
        page, given = grant.page, body.model_fields_set
        if page.is_locked and given - {"is_locked", "full_width"} and body.is_locked is not False:
            raise Conflict("This page is locked. Unlock it first.", code="page_locked")
        if body.title is not None:
            page.title = body.title
        if given & {"icon", "icon_file_id"}:
            await self._check_image(actor, page, body.icon_file_id)
            page.icon, page.icon_file_id = body.icon, body.icon_file_id
        if "cover" in given:
            cover = body.cover
            if cover is not None:
                await self._check_image(actor, page, cover.file_id)
                page.cover_position = cover.position
            page.cover_preset = cover.preset if cover else None
            page.cover_file_id = cover.file_id if cover else None
        if body.full_width is not None:
            page.full_width = body.full_width
        if body.is_locked is not None and body.is_locked != page.is_locked:
            page.is_locked = body.is_locked
            self._realtime.access_changed(self._session, page_id=page_id)
        page.updated_at = datetime.now(UTC)
        page.updated_by = actor.user_id
        if body.title is not None:
            # Locks the page, so that a document created right now gets the new title too.
            await self._session.flush()
            await self._documents.set_title(self._realtime, page_id, body.title)
            await self._search.set_title(page_id, body.title)
        self._tree_changed(page.workspace_id)
        return (await self._with_children(grant.member, [page]))[0]

    async def move(
        self,
        actor: Actor,
        page_id: uuid.UUID,
        parent_id: uuid.UUID | None,
        after_id: uuid.UUID | None,
        *,
        to_end: bool = False,
    ) -> TreeItem:
        grant = await self._authorize_structure(actor, page_id, PageAction.EDIT)
        page = grant.page
        if parent_id != page.parent_id:
            if page.kind == "row":
                raise Conflict("Rows stay in their database.", code="row_stays")
            await self._change_parent(actor, grant, parent_id)
            to_end = to_end or after_id == page_id
        if to_end:
            page.position = await self._end_position(page.workspace_id, parent_id)
        elif after_id != page_id:
            page.position = await self._position_after(page, after_id)
        self._tree_changed(page.workspace_id)
        return (await self._with_children(grant.member, [page]))[0]

    async def list_move_targets(
        self, actor: Actor, page_id: uuid.UUID, search: str | None
    ) -> list[tuple[Page, list[Page]]]:
        grant = await self._access.authorize(actor, page_id, PageAction.EDIT)
        # Some may turn out to be read-only, so look at more than are needed.
        pages = await self._pages.search(
            grant.member, search, MAX_RESULTS * 3, outside_of=grant.page
        )
        access = await self._access.resolve(grant.member, pages)
        targets = [page for page in pages if page_allows(access[page.id], PageAction.EDIT)]
        targets = targets[:MAX_RESULTS]
        breadcrumbs = await self._load_breadcrumbs(grant.member, targets)
        return [(page, breadcrumbs[page.id]) for page in targets]

    async def search(
        self, actor: Actor, workspace_id: uuid.UUID, search: str | None
    ) -> list[tuple[Page, list[Page]]]:
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        pages = await self._pages.search(member, search, MAX_RESULTS)
        breadcrumbs = await self._load_breadcrumbs(member, pages)
        return [(page, breadcrumbs[page.id]) for page in pages]

    async def full_text(
        self,
        actor: Actor,
        text: str,
        workspace_id: uuid.UUID | None,
        filters: SearchFilter,
        limit: int,
    ) -> list[SearchHit]:
        """Pages by their words, in one workspace or in all of the actor's."""
        words = re.findall(r"\w+", text)[:MAX_SEARCH_WORDS]
        if not words:
            return []
        terms = " & ".join(f"{word}:*" for word in words)
        if workspace_id is not None:
            members = [await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)]
        else:
            members = list(await self._workspaces.memberships(actor))
        found: list[tuple[WorkspaceMember, Page, float, int]] = []
        for member in members:
            for page, rank, chunk in await self._pages.full_text(
                member, terms, filters, limit=limit
            ):
                found.append((member, page, rank, chunk))
        if filters.sort == "edited":
            found.sort(key=lambda item: item[1].updated_at, reverse=True)
        else:
            found.sort(key=lambda item: (item[2], item[1].updated_at), reverse=True)
        found = found[:limit]
        snippets = await self._pages.snippets(
            terms, [(page.id, chunk) for _, page, _, chunk in found]
        )
        hits = []
        for member in members:
            mine = [page for owner, page, _, _ in found if owner is member]
            breadcrumbs = await self._load_breadcrumbs(member, mine)
            hits += [SearchHit(page, breadcrumbs[page.id], snippets.get(page.id)) for page in mine]
        order = {page.id: index for index, (_, page, _, _) in enumerate(found)}
        return sorted(hits, key=lambda hit: order[hit.page.id])

    async def suggest(
        self, actor: Actor, workspace_id: uuid.UUID, text: str
    ) -> list[tuple[Page, list[Page]]]:
        """Titles like the text, for the search box. Typos are forgiven."""
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        if not text.strip():
            return []
        pages = await self._pages.suggest(member, text.strip(), MAX_SUGGESTIONS)
        breadcrumbs = await self._load_breadcrumbs(member, pages)
        return [(page, breadcrumbs[page.id]) for page in pages]

    async def backlinks(self, actor: Actor, page_id: uuid.UUID) -> list[tuple[Page, list[Page]]]:
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW)
        pages = await self._pages.backlinks(grant.member, page_id, MAX_RESULTS)
        breadcrumbs = await self._load_breadcrumbs(grant.member, pages)
        return [(page, breadcrumbs[page.id]) for page in pages]

    async def duplicate(
        self, actor: Actor, page_id: uuid.UUID, *, include_subpages: bool
    ) -> TreeItem:
        """Put a copy right after the original, for the same people."""
        grant = await self._authorize_structure(actor, page_id, PageAction.VIEW)
        page, member = grant.page, grant.member
        if page.deleted_at is not None:
            raise Conflict("This page is in the trash. Restore it first.", code="page_in_trash")
        await self._authorize_parent(actor, page.workspace_id, page.parent_id)
        sources: Sequence[Page] = [page]
        if include_subpages:
            sources = await self._pages.list_subtree(page_id, member, MAX_DUPLICATED_PAGES + 1)
        if len(sources) > MAX_DUPLICATED_PAGES:
            raise Conflict(
                f"At most {MAX_DUPLICATED_PAGES} pages can be duplicated at once.",
                code="too_many_pages",
            )
        position = await self._position_after(page, page.id)
        # Parents come first. A page whose parent was left out is left out too.
        paths = {page.id: [*page.path[:-1], new_id()]}
        rows = []
        for source in sources:
            if source.id != page.id:
                if source.parent_id not in paths:
                    continue
                paths[source.id] = [*paths[source.parent_id], new_id()]
            path = paths[source.id]
            rows.append(
                {
                    "id": path[-1],
                    "workspace_id": page.workspace_id,
                    "parent_id": path[-2] if len(path) > 1 else None,
                    "path": path,
                    "position": position if source.id == page.id else source.position,
                    "kind": source.kind,
                    "title": _copy_title(source.title) if source.id == page.id else source.title,
                    "icon": source.icon,
                    "icon_file_id": source.icon_file_id,
                    "cover_preset": source.cover_preset,
                    "cover_file_id": source.cover_file_id,
                    "cover_position": source.cover_position,
                    "full_width": source.full_width,
                    "inherit_permissions": source.inherit_permissions,
                    "created_by": actor.user_id,
                    "updated_by": actor.user_id,
                }
            )
        permissions = [
            {
                "id": new_id(),
                "workspace_id": item.workspace_id,
                "page_id": paths[item.page_id][-1],
                "user_id": item.user_id,
                "access_level": item.access_level,
            }
            for item in await self._pages.list_permissions(paths)
        ]
        await self._pages.insert_all(rows, permissions)
        await self._documents.copy({source: path[-1] for source, path in paths.items()})
        await self._search.copy({source: path[-1] for source, path in paths.items()})
        await self._databases.copy(
            [
                CopiedPage(source.id, paths[source.id][-1], source.kind)
                for source in sources
                if source.id in paths
            ]
        )
        copy_id = paths[page.id][-1]
        await self._documents.set_title(self._realtime, copy_id, _copy_title(page.title))
        copy = await self._pages.get(copy_id)
        assert copy is not None  # noqa: S101
        self._tree_changed(copy.workspace_id)
        return (await self._with_children(member, [copy]))[0]

    async def set_archived(self, actor: Actor, page_id: uuid.UUID, *, archived: bool) -> None:
        """Archived pages leave the sidebar, with everything below them, but stay usable."""
        grant = await self._access.authorize(actor, page_id, PageAction.EDIT)
        grant.page.archived_at = datetime.now(UTC) if archived else None
        self._tree_changed(grant.page.workspace_id)

    async def trash(self, actor: Actor, page_id: uuid.UUID, client: ClientInfo) -> None:
        grant = await self._authorize_structure(actor, page_id, PageAction.EDIT)
        await self._pages.trash(page_id, datetime.now(UTC))
        self._record("page.trashed", actor, grant.page, client)
        self._realtime.access_changed(self._session, page_id=page_id)
        self._tree_changed(grant.page.workspace_id)

    async def restore(self, actor: Actor, page_id: uuid.UUID, client: ClientInfo) -> None:
        grant = await self._authorize_structure(actor, page_id, PageAction.EDIT, in_trash=True)
        page = grant.page
        if page.deleted_at is None:
            return
        parent = await self._pages.get(page.parent_id) if page.parent_id else None
        if page.trash_root_id != page.id or (parent and parent.deleted_at is not None):
            # Restoring it elsewhere could show it to people who had no access before.
            raise Conflict(
                "The page above this one is in the trash too. Restore that one first.",
                code="parent_in_trash",
            )
        await self._pages.restore(page_id)
        self._record("page.restored", actor, page, client)
        self._realtime.access_changed(self._session, page_id=page_id)
        self._tree_changed(page.workspace_id)

    async def delete(self, actor: Actor, page_id: uuid.UUID, client: ClientInfo) -> None:
        """Delete a page in the trash for good, with everything below it."""
        grant = await self._authorize_structure(actor, page_id, PageAction.MANAGE, in_trash=True)
        if grant.page.deleted_at is None:
            raise Conflict("Move the page to the trash first.", code="not_in_trash")
        await self._pages.delete_subtree(page_id)
        self._record("page.deleted", actor, grant.page, client)
        self._realtime.access_changed(self._session, page_id=page_id)
        self._tree_changed(grant.page.workspace_id)

    def _tree_changed(self, workspace_id: uuid.UUID) -> None:
        """Browsers load the sidebar again."""
        self._realtime.notify_workspace(
            self._session, Event(type=EventType.PAGES, workspace_id=workspace_id)
        )

    # --- What one person keeps about pages ---

    async def list_favorites(
        self, actor: Actor, workspace_id: uuid.UUID, params: PageParams
    ) -> tuple[list[TreeItem], str | None]:
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        favorites, cursor = await self._pages.list_favorites(member, params)
        return await self._with_children(member, [item.page for item in favorites]), cursor

    async def list_shared(self, actor: Actor, workspace_id: uuid.UUID) -> list[TreeItem]:
        """Pages shared with the user that the page tree does not show."""
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        return await self._with_children(member, await self._pages.list_shared(member, MAX_SHARED))

    async def add_favorite(self, actor: Actor, page_id: uuid.UUID) -> None:
        grant = await self._authorize_structure(actor, page_id, PageAction.VIEW)
        if await self._pages.get_favorite(actor.user_id, page_id) is None:
            last = await self._pages.get_last_favorite_position(grant.member)
            self._pages.add(
                Favorite(
                    user_id=actor.user_id,
                    page_id=page_id,
                    workspace_id=grant.page.workspace_id,
                    position=key_between(last, None),
                )
            )

    async def remove_favorite(self, actor: Actor, page_id: uuid.UUID) -> None:
        await self._pages.remove_favorite(actor.user_id, page_id)

    async def move_favorite(
        self, actor: Actor, page_id: uuid.UUID, after_id: uuid.UUID | None
    ) -> None:
        grant = await self._authorize_structure(actor, page_id, PageAction.VIEW)
        favorite = await self._pages.get_favorite(actor.user_id, page_id)
        if favorite is None:
            raise NotFound("This page is not one of your favorites.")
        if after_id == page_id:
            return
        before = after_id and await self._pages.get_favorite(actor.user_id, after_id)
        if after_id is not None and not before:
            favorite.position = key_between(
                await self._pages.get_last_favorite_position(grant.member), None
            )
            return
        low = before.position if before else None
        favorite.position = key_between(
            low, await self._pages.get_neighbor_favorite_position(grant.member, low)
        )

    async def record_visit(self, actor: Actor, page_id: uuid.UUID) -> None:
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW)
        await self._pages.record_visit(grant.member, page_id)

    async def list_recent(
        self, actor: Actor, workspace_id: uuid.UUID, params: PageParams
    ) -> tuple[list[PageVisit], str | None]:
        member = await self._workspaces.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        return await self._pages.list_recent(member, params)

    # --- Steps ---

    async def _check_image(self, actor: Actor, page: Page, file_id: uuid.UUID | None) -> None:
        """Everyone who sees the page will see the image, so the actor must be able to."""
        if file_id is None or file_id in (page.icon_file_id, page.cover_file_id):
            return
        file = await self._files.authorize(actor, file_id)
        if file.workspace_id != page.workspace_id or not is_image(file.content_type):
            raise ValidationFailed("Choose an image from this workspace.", code="not_an_image")

    async def _authorize_structure(
        self, actor: Actor, page_id: uuid.UUID, action: PageAction, *, in_trash: bool = False
    ) -> PageGrant:
        """For changes to the tree. They run one after another in each workspace.

        Otherwise two people could move A into B and B into A at the same moment.
        """
        workspace_id = await self._pages.get_workspace_id(page_id)
        if workspace_id is None:
            raise _not_found()
        await self._workspaces.lock(workspace_id)
        return await self._access.authorize(actor, page_id, action, in_trash=in_trash)

    async def _authorize_parent(
        self, actor: Actor, workspace_id: uuid.UUID, parent_id: uuid.UUID | None
    ) -> tuple[WorkspaceMember, list[uuid.UUID]]:
        """Check that the actor may add a page here. Returns the path of the parent."""
        if parent_id is None:
            action = WorkspaceAction.CREATE_PAGE
            return await self._workspaces.authorize(actor, workspace_id, action), []
        grant = await self._access.authorize(actor, parent_id, PageAction.EDIT)
        if grant.page.workspace_id != workspace_id:
            raise Conflict("Pages cannot move between workspaces.", code="other_workspace")
        return grant.member, grant.page.path

    async def _change_parent(
        self, actor: Actor, grant: PageGrant, parent_id: uuid.UUID | None
    ) -> None:
        page = grant.page
        _, parent_path = await self._authorize_parent(actor, page.workspace_id, parent_id)
        if parent_id is not None and (await self._pages.get(parent_id) or page).kind == "database":
            raise Conflict("Only rows can be in a database.", code="not_a_row")
        if page.id in parent_path:
            raise Conflict("A page cannot be moved into itself.", code="page_cycle")
        boundary = None
        if grant.boundary == page.id:
            boundary = page.id
        elif parent_id is not None:
            target = await self._access.authorize(actor, parent_id, PageAction.EDIT)
            boundary = target.boundary
        if boundary != grant.boundary and not page_allows(grant.access, PageAction.MANAGE):
            raise PermissionDenied(
                "Other people would get access to this page. Only someone with full access "
                "can move it there."
            )
        await self._pages.move_subtree(page, parent_path)
        page.parent_id = parent_id
        await self._session.flush()
        await self._keep_access(page, grant.member, grant.access)
        self._realtime.access_changed(self._session, page_id=page.id)

    async def _keep_access(self, page: Page, member: WorkspaceMember, access: AccessLevel) -> None:
        """At the top, members get the workspace's default. Nobody loses their own page by it."""
        default = AccessLevel(member.workspace.member_default_access)
        if page.parent_id is None and member.role == Role.MEMBER and access.rank > default.rank:
            await self._pages.grant(page, member.user_id, access)

    async def _end_position(self, workspace_id: uuid.UUID, parent_id: uuid.UUID | None) -> str:
        return key_between(await self._pages.get_last_position(workspace_id, parent_id), None)

    async def _position_after(self, page: Page, after_id: uuid.UUID | None) -> str:
        place = page.workspace_id, page.parent_id
        low = await self._pages.get_position(*place, after_id) if after_id else None
        if after_id is not None and low is None:
            return await self._end_position(*place)
        return key_between(low, await self._pages.get_neighbor_position(*place, low))

    async def _with_children(
        self, member: WorkspaceMember, pages: Sequence[Page]
    ) -> list[TreeItem]:
        parents = await self._pages.filter_parents([page.id for page in pages], member)
        access = await self._access.resolve(member, pages)
        return [TreeItem(page, access[page.id], page.id in parents) for page in pages]

    async def _load_breadcrumbs(
        self, member: WorkspaceMember, pages: Sequence[Page]
    ) -> dict[uuid.UUID, list[Page]]:
        """The pages above each page, from the top, as far as the member can see them."""
        ids = {ancestor for page in pages for ancestor in page.path[:-1]}
        ancestors = {page.id: page for page in await self._pages.list_summaries(ids)}
        access = await self._access.resolve(member, list(ancestors.values()))
        return {
            page.id: [
                ancestors[ancestor]
                for ancestor in page.path[:-1]
                if page_allows(access[ancestor], PageAction.VIEW)
            ]
            for page in pages
        }

    def _record(self, action: str, actor: Actor, page: Page, client: ClientInfo) -> None:
        self._audit.record(
            action,
            actor_id=actor.user_id,
            client=client,
            workspace_id=page.workspace_id,
            target=("page", page.id),
        )


def _not_found() -> NotFound:
    return NotFound("This page does not exist, or you do not have access to it.")


def _evaluate(member: WorkspaceMember, rules: Iterable[PageRule]) -> AccessLevel:
    return page_access(
        Role(member.role), AccessLevel(member.workspace.member_default_access), rules
    )


def _copy_title(title: str) -> str:
    suffix = " (copy)"
    return title[: MAX_TITLE - len(suffix)] + suffix if title else ""
