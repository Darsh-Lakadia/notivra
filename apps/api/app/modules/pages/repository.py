import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Integer,
    Select,
    and_,
    delete,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    true,
    tuple_,
    type_coerce,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, aggregate_order_by, array
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload

from app.core.authz import AccessLevel, PageRule, Role
from app.core.ids import new_id
from app.core.pagination import PageParams, fetch_page
from app.modules.databases.models import Item
from app.modules.documents.models import DocumentReference
from app.modules.pages.models import Favorite, Page, PagePermission, PageVisit, ShareLink
from app.modules.search.models import SearchChunk
from app.modules.workspaces.models import WorkspaceMember

_VISIT_INTERVAL = timedelta(minutes=1)


class PageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, item: Page | Favorite) -> None:
        self._session.add(item)

    async def get(self, page_id: uuid.UUID) -> Page | None:
        return await self._session.get(
            Page, page_id, options=[joinedload(Page.creator), joinedload(Page.editor)]
        )

    async def get_workspace_id(self, page_id: uuid.UUID) -> uuid.UUID | None:
        return await self._session.scalar(select(Page.workspace_id).where(Page.id == page_id))

    async def lock_title(self, page_id: uuid.UUID) -> str | None:
        return await self._session.scalar(
            select(Page.title).where(Page.id == page_id).with_for_update(key_share=True)
        )

    async def record_edit(
        self, page_id: uuid.UUID, title: str, edited_by: uuid.UUID | None, now: datetime
    ) -> None:
        """Nobody is known when the title only had to be brought up to date."""
        changes: dict[str, Any] = {"title": title}
        if edited_by is not None:
            changes |= {"updated_by": edited_by, "updated_at": now}
        await self._session.execute(update(Page).where(Page.id == page_id).values(changes))

    async def shows_file(
        self, file_id: uuid.UUID, uploaded_on: uuid.UUID | None, member: WorkspaceMember
    ) -> bool:
        """Whether the member can see a page with this file, or the one it was uploaded on."""
        places = union_all(
            select(DocumentReference.page_id).where(
                DocumentReference.target_type == "file", DocumentReference.target_id == file_id
            ),
            select(Page.id).where(Page.icon_file_id == file_id),
            select(Page.id).where(Page.cover_file_id == file_id),
        )
        return bool(
            await self._session.scalar(
                select(
                    exists().where(
                        Page.workspace_id == member.workspace_id,
                        or_(Page.id == uploaded_on, Page.id.in_(places)),
                        _is_readable(member),
                    )
                )
            )
        )

    async def list_summaries(self, page_ids: Collection[uuid.UUID]) -> Sequence[Page]:
        return (await self._session.scalars(select(Page).where(Page.id.in_(page_ids)))).all()

    async def load_rules(
        self, page_ids: Collection[uuid.UUID], member: WorkspaceMember
    ) -> dict[uuid.UUID, PageRule]:
        """What each of these pages says about the member's access."""
        rows = await self._session.execute(
            select(
                Page.id,
                Page.inherit_permissions,
                func.array_remove(func.array_agg(PagePermission.access_level), None),
            )
            .outerjoin(
                PagePermission, and_(PagePermission.page_id == Page.id, _is_shared_with(member))
            )
            .where(Page.id.in_(page_ids))
            .group_by(Page.id)
        )
        return {
            page_id: PageRule(
                inherits=inherits,
                granted=max(
                    map(AccessLevel, levels),
                    key=lambda level: level.rank,
                    default=AccessLevel.NONE,
                ),
            )
            for page_id, inherits, levels in rows
        }

    async def list_children(
        self,
        workspace_id: uuid.UUID,
        parent_id: uuid.UUID | None,
        member: WorkspaceMember,
        params: PageParams,
    ) -> tuple[list[Page], str | None]:
        """Pages right below a page that the member can see, or at the top of the workspace."""
        return await fetch_page(
            self._session,
            select(Page).where(
                Page.workspace_id == workspace_id,
                Page.parent_id == parent_id,
                _is_listed(),
                _is_readable_child(Page, member, at_top=parent_id is None),
            ),
            keys=[Page.position, Page.id],
            params=params,
        )

    async def filter_parents(
        self, page_ids: Collection[uuid.UUID], member: WorkspaceMember
    ) -> set[uuid.UUID]:
        """Those of the pages that have something below them for this member."""
        child = aliased(Page)
        rows = await self._session.scalars(
            select(Page.id).where(
                Page.id.in_(page_ids),
                exists().where(
                    child.parent_id == Page.id,
                    child.deleted_at.is_(None),
                    child.archived_at.is_(None),
                    child.kind != "row",
                    _is_readable_child(child, member, at_top=False),
                ),
            )
        )
        return set(rows)

    async def get_position(
        self, workspace_id: uuid.UUID, parent_id: uuid.UUID | None, page_id: uuid.UUID
    ) -> str | None:
        return await self._session.scalar(
            select(Page.position).where(
                Page.id == page_id, Page.workspace_id == workspace_id, Page.parent_id == parent_id
            )
        )

    async def get_neighbor_position(
        self, workspace_id: uuid.UUID, parent_id: uuid.UUID | None, after: str | None
    ) -> str | None:
        """The first position after `after`. It can belong to a page in the trash or archive."""
        return await self._session.scalar(
            select(Page.position)
            .where(
                Page.workspace_id == workspace_id,
                Page.parent_id == parent_id,
                Page.position > after if after is not None else true(),
            )
            .order_by(Page.position)
            .limit(1)
        )

    async def get_last_position(
        self, workspace_id: uuid.UUID, parent_id: uuid.UUID | None
    ) -> str | None:
        return await self._session.scalar(
            select(Page.position)
            .where(Page.workspace_id == workspace_id, Page.parent_id == parent_id)
            .order_by(Page.position.desc())
            .limit(1)
        )

    async def move_subtree(self, page: Page, new_parent_path: Sequence[uuid.UUID]) -> None:
        """Replace the part of every path that lies above the page."""
        # PostgreSQL counts from 1, and SQLAlchemy needs to be told where the slice ends.
        kept = Page.path[len(page.path) : func.cardinality(Page.path)]
        await self._session.execute(
            update(Page)
            .where(_is_below(page.id))
            .values(path=func.array_cat(literal(list(new_parent_path), Page.path.type), kept))
            .execution_options(synchronize_session=False)
        )
        await self._session.refresh(page, ["path"])

    async def trash(self, page_id: uuid.UUID, now: datetime) -> None:
        """Pages below that are in the trash already keep their own entry there."""
        await self._session.execute(
            update(Page)
            .where(_is_below(page_id), Page.deleted_at.is_(None))
            .values(deleted_at=now, trash_root_id=page_id)
            .execution_options(synchronize_session=False)
        )

    async def restore(self, page_id: uuid.UUID) -> None:
        await self._session.execute(
            update(Page)
            .where(Page.trash_root_id == page_id)
            .values(deleted_at=None, trash_root_id=None)
            .execution_options(synchronize_session=False)
        )

    async def delete_subtree(self, page_id: uuid.UUID) -> None:
        await self._delete(select(Page.id).where(_is_below(page_id)))

    async def delete_trashed(self, before: datetime) -> None:
        root = aliased(Page)
        old = (
            select(Page.id)
            .join(root, Page.path.contains(array([root.id])))
            .where(root.trash_root_id == root.id, root.deleted_at < before)
        )
        await self._delete(old)

    async def _delete(self, ids: Select[uuid.UUID]) -> None:
        # Relations in other databases point to these rows without a foreign key.
        await self._session.execute(
            delete(Item).where(Item.item_id.in_(ids)).execution_options(synchronize_session=False)
        )
        # In one statement. A cascade from the top would go down one nested trigger per level.
        await self._session.execute(
            delete(Page).where(Page.id.in_(ids)).execution_options(synchronize_session=False)
        )

    async def list_trash(
        self, member: WorkspaceMember, search: str | None, params: PageParams
    ) -> tuple[list[Page], str | None]:
        return await fetch_page(
            self._session,
            select(Page).where(
                Page.workspace_id == member.workspace_id,
                Page.trash_root_id == Page.id,
                _matches(search),
                _is_readable(member),
            ),
            keys=[Page.deleted_at, Page.id],
            params=params,
            descending=True,
        )

    async def list_archive(
        self, member: WorkspaceMember, search: str | None, params: PageParams
    ) -> tuple[list[Page], str | None]:
        return await fetch_page(
            self._session,
            select(Page).where(
                Page.workspace_id == member.workspace_id,
                Page.archived_at.is_not(None),
                Page.deleted_at.is_(None),
                _matches(search),
                _is_readable(member),
            ),
            keys=[Page.archived_at, Page.id],
            params=params,
            descending=True,
        )

    async def search(
        self,
        member: WorkspaceMember,
        search: str | None,
        limit: int,
        *,
        outside_of: Page | None = None,
    ) -> Sequence[Page]:
        """The latest changed first. `outside_of` leaves out a page and those below it."""
        result = await self._session.scalars(
            select(Page)
            .where(
                Page.workspace_id == member.workspace_id,
                ~_is_below(outside_of.id) if outside_of else true(),
                _is_listed(),
                _matches(search),
                _is_readable(member),
            )
            .order_by(Page.updated_at.desc(), Page.id)
            .limit(limit)
        )
        return result.all()

    async def full_text(
        self,
        member: WorkspaceMember,
        terms: str,
        filters: SearchFilter,
        *,
        limit: int,
    ) -> list[tuple[Page, float, int]]:
        """Pages whose words match, the best first, with the rank and the best chunk."""
        query = func.to_tsquery("simple", func.f_unaccent(terms))
        rank = func.ts_rank_cd(SearchChunk.tsv, query)
        best = func.array_agg(aggregate_order_by(SearchChunk.chunk_no, rank.desc()))
        score = func.max(rank)
        statement = (
            select(Page, score, type_coerce(best, ARRAY(Integer))[1])
            .join(SearchChunk, SearchChunk.page_id == Page.id)
            .where(
                Page.workspace_id == member.workspace_id,
                SearchChunk.tsv.op("@@")(query),
                Page.deleted_at.is_(None),
                _is_readable(member),
                *_filtered(filters),
            )
            .group_by(Page.id)
            .order_by(
                *(
                    (Page.updated_at.desc(),)
                    if filters.sort == "edited"
                    else (score.desc(), Page.updated_at.desc())
                ),
                Page.id,
            )
            .limit(limit)
        )
        rows = await self._session.execute(statement)
        return [(page, float(found), int(chunk)) for page, found, chunk in rows]

    async def snippets(
        self, terms: str, chunks: Collection[tuple[uuid.UUID, int]]
    ) -> dict[uuid.UUID, str]:
        """A few words around each match, the matches between \ue000 and \ue001."""
        if not chunks:
            return {}
        query = func.to_tsquery("simple", func.f_unaccent(terms))
        headline = func.ts_headline(
            "simple",
            SearchChunk.body,
            query,
            "StartSel=\ue000, StopSel=\ue001, MaxWords=28, MinWords=10, "
            'MaxFragments=2, FragmentDelimiter=" … "',
        )
        rows = await self._session.execute(
            select(SearchChunk.page_id, headline).where(
                tuple_(SearchChunk.page_id, SearchChunk.chunk_no).in_(list(chunks)),
                SearchChunk.body != "",
            )
        )
        return {page_id: text for page_id, text in rows if "\ue000" in text}

    async def suggest(self, member: WorkspaceMember, text: str, limit: int) -> Sequence[Page]:
        """Pages whose titles look like the text, even with a typo."""
        title = func.f_unaccent(func.lower(Page.title))
        wanted = func.f_unaccent(func.lower(text))
        likeness = func.word_similarity(wanted, title)
        result = await self._session.scalars(
            select(Page)
            .where(
                Page.workspace_id == member.workspace_id,
                or_(title.contains(wanted, autoescape=False), wanted.op("<%")(title)),
                Page.deleted_at.is_(None),
                Page.archived_at.is_(None),
                _is_readable(member),
            )
            .order_by(likeness.desc(), Page.updated_at.desc(), Page.id)
            .limit(limit)
        )
        return result.all()

    async def backlinks(
        self, member: WorkspaceMember, page_id: uuid.UUID, limit: int
    ) -> Sequence[Page]:
        """Pages whose content links to or mentions this one."""
        result = await self._session.scalars(
            select(Page)
            .join(DocumentReference, DocumentReference.page_id == Page.id)
            .where(
                DocumentReference.target_type == "page",
                DocumentReference.target_id == page_id,
                Page.id != page_id,
                Page.deleted_at.is_(None),
                _is_readable(member),
            )
            .order_by(Page.updated_at.desc(), Page.id)
            .limit(limit)
        )
        return result.all()

    async def list_subtree(
        self, page_id: uuid.UUID, member: WorkspaceMember, limit: int
    ) -> Sequence[Page]:
        """The page and all pages below it that are not hidden, rows of databases included.
        Parents come first."""
        shown = and_(Page.deleted_at.is_(None), Page.archived_at.is_(None))
        result = await self._session.scalars(
            select(Page)
            .where(_is_below(page_id), or_(Page.id == page_id, shown), _is_readable(member))
            .order_by(func.cardinality(Page.path))
            .limit(limit)
        )
        return result.all()

    async def list_permissions(self, page_ids: Iterable[uuid.UUID]) -> Sequence[PagePermission]:
        result = await self._session.scalars(
            select(PagePermission).where(PagePermission.page_id.in_(page_ids))
        )
        return result.all()

    async def has_permission(self, page_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(PagePermission.id).where(
                    PagePermission.page_id == page_id, PagePermission.user_id == user_id
                )
            )
        )

    async def get_permission(self, permission_id: uuid.UUID) -> PagePermission | None:
        return await self._session.get(PagePermission, permission_id)

    async def delete_permission(self, permission: PagePermission) -> None:
        await self._session.delete(permission)

    async def pages_showing_file(self, file_id: uuid.UUID) -> Sequence[uuid.UUID]:
        """Pages whose content, icon or cover shows the file."""
        result = await self._session.scalars(
            union_all(
                select(DocumentReference.page_id).where(
                    DocumentReference.target_type == "file", DocumentReference.target_id == file_id
                ),
                select(Page.id).where(Page.icon_file_id == file_id),
                select(Page.id).where(Page.cover_file_id == file_id),
            )
        )
        return result.all()

    async def linked_pages(self, page_id: uuid.UUID) -> Sequence[uuid.UUID]:
        """Pages that the content of this one links to or mentions."""
        result = await self._session.scalars(
            select(DocumentReference.target_id).where(
                DocumentReference.page_id == page_id, DocumentReference.target_type == "page"
            )
        )
        return result.all()

    async def list_public_children(self, parent_id: uuid.UUID) -> Sequence[Page]:
        """The pages a share link shows below this one: visible, and inheriting access."""
        result = await self._session.scalars(
            select(Page)
            .where(
                Page.parent_id == parent_id,
                Page.kind != "row",
                Page.inherit_permissions,
                Page.deleted_at.is_(None),
                Page.archived_at.is_(None),
            )
            .order_by(Page.position, Page.id)
        )
        return result.all()

    # --- Share links ---

    def add_link(self, link: ShareLink) -> None:
        self._session.add(link)

    async def get_link(self, link_id: uuid.UUID) -> ShareLink | None:
        return await self._session.get(ShareLink, link_id)

    async def find_link(self, token_hash: bytes) -> ShareLink | None:
        return await self._session.scalar(
            select(ShareLink).where(ShareLink.token_hash == token_hash)
        )

    async def list_links(self, page_id: uuid.UUID, now: datetime) -> Sequence[ShareLink]:
        """Links that still work."""
        result = await self._session.scalars(
            select(ShareLink)
            .where(
                ShareLink.page_id == page_id,
                ShareLink.revoked_at.is_(None),
                or_(ShareLink.expires_at.is_(None), ShareLink.expires_at > now),
            )
            .order_by(ShareLink.created_at)
        )
        return result.all()

    async def grant(self, page: Page, user_id: uuid.UUID | None, access: AccessLevel) -> None:
        """Share a page with one person, or every member when `user_id` is None, or change
        what was shared with them before."""
        statement = upsert(PagePermission).values(
            id=new_id(),
            workspace_id=page.workspace_id,
            page_id=page.id,
            user_id=user_id,
            access_level=access,
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[PagePermission.page_id, PagePermission.user_id],
                set_={"access_level": access},
            )
        )

    async def insert_all(
        self, pages: Sequence[Mapping[str, Any]], permissions: Sequence[Mapping[str, Any]]
    ) -> None:
        await self._session.execute(insert(Page), pages)
        if permissions:
            await self._session.execute(insert(PagePermission), permissions)

    # --- What one person keeps about pages ---

    async def get_favorite(self, user_id: uuid.UUID, page_id: uuid.UUID) -> Favorite | None:
        return await self._session.get(Favorite, (user_id, page_id))

    async def remove_favorite(self, user_id: uuid.UUID, page_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(Favorite).where(Favorite.user_id == user_id, Favorite.page_id == page_id)
        )

    async def list_favorites(
        self, member: WorkspaceMember, params: PageParams
    ) -> tuple[list[Favorite], str | None]:
        return await fetch_page(
            self._session,
            select(Favorite)
            .join(Favorite.page)
            .where(_owned_by(Favorite, member), Page.deleted_at.is_(None), _is_readable(member))
            .options(joinedload(Favorite.page)),
            keys=[Favorite.position, Favorite.page_id],
            params=params,
        )

    async def list_shared(self, member: WorkspaceMember, limit: int) -> list[Page]:
        """Pages shared with the member themself that are not in their page tree: the member
        cannot open the page above."""
        if _is_manager(member):
            return []
        parent = aliased(Page)
        shared = await self._session.scalars(
            select(Page)
            .join(PagePermission, PagePermission.page_id == Page.id)
            .join(parent, parent.id == Page.parent_id)
            .where(
                Page.workspace_id == member.workspace_id,
                PagePermission.user_id == member.user_id,
                _is_listed(),
                parent.deleted_at.is_(None),
            )
            .order_by(func.lower(Page.title), Page.id)
            .limit(limit)
        )
        pages = list(shared)
        visible = set(
            await self._session.scalars(
                select(Page.id).where(
                    Page.id.in_({page.parent_id for page in pages}), _is_readable(member)
                )
            )
        )
        return [page for page in pages if page.parent_id not in visible]

    async def get_last_favorite_position(self, member: WorkspaceMember) -> str | None:
        return await self._session.scalar(
            select(Favorite.position)
            .where(_owned_by(Favorite, member))
            .order_by(Favorite.position.desc())
            .limit(1)
        )

    async def get_neighbor_favorite_position(
        self, member: WorkspaceMember, after: str | None
    ) -> str | None:
        return await self._session.scalar(
            select(Favorite.position)
            .where(
                _owned_by(Favorite, member),
                Favorite.position > after if after is not None else true(),
            )
            .order_by(Favorite.position)
            .limit(1)
        )

    async def record_visit(self, member: WorkspaceMember, page_id: uuid.UUID) -> None:
        """At most one write per minute, however often the page is opened."""
        statement = upsert(PageVisit).values(
            user_id=member.user_id, page_id=page_id, workspace_id=member.workspace_id
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[PageVisit.user_id, PageVisit.page_id],
                set_={"visited_at": func.now()},
                where=PageVisit.visited_at < func.now() - _VISIT_INTERVAL,
            )
        )

    async def list_recent(
        self, member: WorkspaceMember, params: PageParams
    ) -> tuple[list[PageVisit], str | None]:
        return await fetch_page(
            self._session,
            select(PageVisit)
            .join(PageVisit.page)
            .where(_owned_by(PageVisit, member), Page.deleted_at.is_(None), _is_readable(member))
            .options(joinedload(PageVisit.page)),
            keys=[PageVisit.visited_at, PageVisit.page_id],
            params=params,
            descending=True,
        )


def _owned_by(
    model: type[Favorite] | type[PageVisit], member: WorkspaceMember
) -> ColumnElement[bool]:
    return and_(model.workspace_id == member.workspace_id, model.user_id == member.user_id)


@dataclass(frozen=True)
class SearchFilter:
    kind: str | None = None
    created_by: uuid.UUID | None = None
    edited_by: uuid.UUID | None = None
    edited_after: datetime | None = None
    edited_before: datetime | None = None
    include_archived: bool = False
    sort: str = "relevance"


def _filtered(filters: SearchFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if not filters.include_archived:
        conditions.append(Page.archived_at.is_(None))
    if filters.kind == "database":
        conditions.append(Page.kind == "database")
    elif filters.kind == "page":
        conditions.append(Page.kind != "database")
    if filters.created_by:
        conditions.append(Page.created_by == filters.created_by)
    if filters.edited_by:
        conditions.append(Page.updated_by == filters.edited_by)
    if filters.edited_after:
        conditions.append(Page.updated_at >= filters.edited_after)
    if filters.edited_before:
        conditions.append(Page.updated_at < filters.edited_before)
    return conditions


def _matches(search: str | None) -> ColumnElement[bool]:
    return Page.title.icontains(search, autoescape=True) if search else true()


def _is_below(page_id: uuid.UUID) -> ColumnElement[bool]:
    """The page itself counts too."""
    return Page.path.contains([page_id])


def _is_listed() -> ColumnElement[bool]:
    """In the sidebar. The rows of databases are shown by their database instead."""
    return and_(Page.deleted_at.is_(None), Page.archived_at.is_(None), Page.kind != "row")


# --- The rules of app/core/authz.py as SQL conditions, for lists ---


def _is_manager(member: WorkspaceMember) -> bool:
    return member.role in (Role.OWNER, Role.ADMIN)


def _is_shared_with(member: WorkspaceMember) -> ColumnElement[bool]:
    to_member = PagePermission.user_id == member.user_id
    if member.role == Role.GUEST:
        return to_member
    return or_(to_member, PagePermission.user_id.is_(None))


def _is_readable_child(
    child: type[Page], member: WorkspaceMember, *, at_top: bool
) -> ColumnElement[bool]:
    """For pages whose parent the member can see, which makes the answer simple."""
    if _is_manager(member):
        return true()
    shared = exists().where(PagePermission.page_id == child.id, _is_shared_with(member))
    if at_top and member.role == Role.GUEST:
        return shared
    return or_(child.inherit_permissions, shared)


def _is_readable(member: WorkspaceMember) -> ColumnElement[bool]:
    """For any page of the workspace."""
    if _is_manager(member):
        return true()
    source, blocker, boundary = aliased(Page), aliased(Page), aliased(Page)
    stopped = (
        exists()
        .where(
            blocker.id == func.any(Page.path),
            blocker.inherit_permissions.is_(False),
            func.cardinality(blocker.path) > func.cardinality(source.path),
        )
        # Without this, the innermost query would look at all pages instead of this one.
        .correlate_except(blocker)
    )
    # Shared on the page or above it, and no page in between stops the inheritance.
    shared = exists().where(
        PagePermission.page_id == source.id,
        _is_shared_with(member),
        source.id == func.any(Page.path),
        ~stopped,
    )
    if member.role == Role.GUEST:
        return shared
    restricted = exists().where(
        boundary.id == func.any(Page.path), boundary.inherit_permissions.is_(False)
    )
    return or_(~restricted, shared)
