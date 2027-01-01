"""Who a page is shared with, and links that anyone can open."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import AccessLevel, PageAction, Role
from app.core.client_info import ClientInfo
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.rate_limit import Limit, RateLimiter
from app.core.realtime import Realtime
from app.core.security import Actor, hash_token, new_token
from app.integrations.storage import Storage
from app.modules.audit.service import AuditService
from app.modules.documents.service import DocumentService
from app.modules.files.service import FileService
from app.modules.notifications.service import NotificationService
from app.modules.pages.models import Page, PagePermission, ShareLink
from app.modules.pages.repository import PageRepository
from app.modules.pages.service import PageAccess
from app.modules.users.models import User
from app.modules.workspaces.service import WorkspaceAccess

# Generous for people reading, tight for anyone guessing links.
SHARED_VIEWS = Limit("share_view", ((300, 60), (5000, 3600)))
MAX_LINKS = 20


@dataclass(frozen=True)
class Entry:
    permission: PagePermission
    user: User | None
    # The page above it was shared on, or None for this page.
    inherited_from: Page | None


@dataclass(frozen=True)
class Sharing:
    page: Page
    default_access: AccessLevel
    restricted_by: Page | None
    entries: list[Entry]
    links: list[ShareLink] | None


@dataclass(frozen=True)
class PublicPage:
    page: Page
    content: dict[str, Any] | None
    children: list[Page]
    breadcrumbs: list[Page]
    # The pages it links to that the link shows too.
    linked: list[Page]


class PageSharing:
    def __init__(
        self,
        session: AsyncSession,
        *,
        storage: Storage,
        audit: AuditService,
        realtime: Realtime,
        limiter: RateLimiter,
    ) -> None:
        self._session = session
        self._pages = PageRepository(session)
        self._access = PageAccess(session)
        self._workspaces = WorkspaceAccess(session)
        self._documents = DocumentService(session)
        self._files = FileService(session, storage)
        self._audit = audit
        self._realtime = realtime
        self._limiter = limiter
        self._notifications = NotificationService(session, realtime)

    # --- People ---

    async def get(self, actor: Actor, page_id: uuid.UUID) -> Sharing:
        """Everyone who can see the page knows who else can."""
        grant = await self._access.authorize(actor, page_id, PageAction.VIEW)
        page = grant.page
        # The permissions that apply: on this page, and above it up to where inheriting stops.
        applying: list[uuid.UUID] = []
        for ancestor in reversed(page.path):
            applying.append(ancestor)
            if ancestor == grant.boundary:
                break
        above = {item.id: item for item in await self._pages.list_summaries(applying)}
        permissions = await self._pages.list_permissions(applying)
        users = await self._users({item.user_id for item in permissions if item.user_id})
        # The nearest grant wins for each person: one entry per person.
        order = {page_id: index for index, page_id in enumerate(applying)}
        nearest: dict[uuid.UUID | None, PagePermission] = {}
        for permission in sorted(permissions, key=lambda item: order[item.page_id]):
            nearest.setdefault(permission.user_id, permission)
        entries = [
            Entry(
                permission,
                users.get(permission.user_id) if permission.user_id else None,
                None if permission.page_id == page.id else above[permission.page_id],
            )
            for permission in nearest.values()
        ]
        entries.sort(
            key=lambda entry: (entry.user is not None, entry.user and entry.user.display_name)
        )
        manages = grant.access is AccessLevel.FULL_ACCESS
        links = list(await self._pages.list_links(page.id, datetime.now(UTC))) if manages else None
        restricted_by = above.get(grant.boundary) if grant.boundary else None
        return Sharing(
            page,
            AccessLevel(grant.member.workspace.member_default_access),
            restricted_by,
            entries,
            links,
        )

    async def set_permission(
        self,
        actor: Actor,
        page_id: uuid.UUID,
        user_id: uuid.UUID | None,
        access: AccessLevel,
        client: ClientInfo,
    ) -> None:
        grant = await self._access.authorize(actor, page_id, PageAction.MANAGE)
        page = grant.page
        if user_id is not None:
            member = await self._workspaces.membership_of(user_id, page.workspace_id)
            if member is None:
                raise ValidationFailed(
                    "Only members and guests of the workspace can be given access. "
                    "Invite them first.",
                    code="not_a_member",
                )
            if member.role == Role.GUEST and access is AccessLevel.FULL_ACCESS:
                raise ValidationFailed(
                    "Guests can edit at most. Make them a member to give them full access.",
                    code="guest_full_access",
                )
        is_new = user_id is not None and not await self._pages.has_permission(page.id, user_id)
        await self._pages.grant(page, user_id, access)
        if is_new and user_id is not None:
            self._notifications.notify(
                [user_id],
                type="share",
                workspace_id=page.workspace_id,
                page_id=page.id,
                actor_id=actor.user_id,
                payload={"access_level": access.value},
            )
        self._realtime.access_changed(self._session, page_id=page.id)
        self._record("page.shared", actor, page, client, user_id=user_id, access=access)

    async def remove_permission(
        self, actor: Actor, page_id: uuid.UUID, permission_id: uuid.UUID, client: ClientInfo
    ) -> None:
        grant = await self._access.authorize(actor, page_id, PageAction.MANAGE)
        permission = await self._pages.get_permission(permission_id)
        if permission is None or permission.page_id != page_id:
            raise NotFound("This person has no access of their own to this page.")
        await self._pages.delete_permission(permission)
        self._realtime.access_changed(self._session, page_id=page_id)
        self._record("page.unshared", actor, grant.page, client, user_id=permission.user_id)

    async def set_inheritance(
        self, actor: Actor, page_id: uuid.UUID, *, inherit: bool, client: ClientInfo
    ) -> None:
        """Without inheriting, only the people the page itself is shared with can open it."""
        grant = await self._access.authorize(actor, page_id, PageAction.MANAGE)
        page = grant.page
        if page.inherit_permissions == inherit:
            return
        if not inherit and grant.member.role not in (Role.OWNER, Role.ADMIN):
            # Whoever restricts a page keeps it.
            await self._pages.grant(page, actor.user_id, AccessLevel.FULL_ACCESS)
        page.inherit_permissions = inherit
        self._realtime.access_changed(self._session, page_id=page_id)
        self._record("page.restricted" if not inherit else "page.unrestricted", actor, page, client)

    # --- Links ---

    async def create_link(
        self,
        actor: Actor,
        page_id: uuid.UUID,
        *,
        include_subpages: bool,
        expires_at: datetime | None,
        client: ClientInfo,
    ) -> tuple[ShareLink, str]:
        grant = await self._access.authorize(actor, page_id, PageAction.MANAGE)
        now = datetime.now(UTC)
        if expires_at is not None and expires_at <= now:
            raise ValidationFailed("The link would have expired already.", code="expired")
        if len(await self._pages.list_links(page_id, now)) >= MAX_LINKS:
            raise Conflict(
                f"A page can have at most {MAX_LINKS} links. Delete one first.",
                code="too_many_links",
            )
        token = new_token()
        link = ShareLink(
            workspace_id=grant.page.workspace_id,
            page_id=page_id,
            token_hash=hash_token(token),
            include_subpages=include_subpages,
            expires_at=expires_at,
            created_by=actor.user_id,
            created_at=now,
        )
        self._pages.add_link(link)
        await self._session.flush()
        self._record("page.link_created", actor, grant.page, client)
        return link, token

    async def revoke_link(self, actor: Actor, link_id: uuid.UUID, client: ClientInfo) -> None:
        link = await self._pages.get_link(link_id)
        if link is None or link.revoked_at is not None:
            raise NotFound("This link does not exist.")
        grant = await self._access.authorize(actor, link.page_id, PageAction.MANAGE)
        link.revoked_at = datetime.now(UTC)
        self._record("page.link_revoked", actor, grant.page, client)

    # --- What anyone with a link sees ---

    async def open(self, token: str, page_id: uuid.UUID | None, client: ClientInfo) -> PublicPage:
        link = await self._link(token, client)
        page = await self._shared_page(link, page_id or link.page_id)
        children = (
            list(await self._pages.list_public_children(page.id)) if link.include_subpages else []
        )
        trail = page.path[page.path.index(link.page_id) : -1]
        breadcrumbs = {item.id: item for item in await self._pages.list_summaries(trail)}
        linked = []
        for linked_id in await self._pages.linked_pages(page.id):
            try:
                linked.append(await self._shared_page(link, linked_id))
            except NotFound:
                continue
        return PublicPage(
            page,
            await self._documents.read(page.id),
            children,
            [breadcrumbs[item] for item in trail],
            linked,
        )

    async def sign_file(self, token: str, file_id: uuid.UUID, client: ClientInfo) -> str:
        """A file that one of the shared pages shows."""
        link = await self._link(token, client)
        file = await self._files.find(file_id)
        if file is None or file.completed_at is None:
            raise NotFound("This file does not exist.")
        for page_id in await self._pages.pages_showing_file(file_id):
            try:
                await self._shared_page(link, page_id)
            except NotFound:
                continue
            return await self._files.sign_download(file, as_download=False)
        raise NotFound("This file does not exist.")

    async def _link(self, token: str, client: ClientInfo) -> ShareLink:
        await self._limiter.hit(SHARED_VIEWS, client.ip or "unknown")
        link = await self._pages.find_link(hash_token(token))
        now = datetime.now(UTC)
        if (
            link is None
            or link.revoked_at is not None
            or (link.expires_at is not None and link.expires_at <= now)
        ):
            raise NotFound("This link does not work any more. Ask for a new one.")
        return link

    async def _shared_page(self, link: ShareLink, page_id: uuid.UUID) -> Page:
        """The page, if the link shows it. Pages that stop inheriting are never shown below."""
        missing = NotFound("This page does not exist, or it is not shared.")
        page = await self._pages.get(page_id)
        if page is None or link.page_id not in page.path:
            raise missing
        if page.id != link.page_id and (not link.include_subpages or page.kind == "row"):
            raise missing
        trail = page.path[page.path.index(link.page_id) :]
        pages = {item.id: item for item in await self._pages.list_summaries(trail)}
        for index, item_id in enumerate(trail):
            item = pages.get(item_id)
            if item is None or item.deleted_at is not None or item.archived_at is not None:
                raise missing
            if index > 0 and not item.inherit_permissions:
                raise missing
        return page

    async def _users(self, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, User]:
        if not user_ids:
            return {}
        result = await self._session.scalars(select(User).where(User.id.in_(user_ids)))
        return {user.id: user for user in result}

    def _record(
        self, action: str, actor: Actor, page: Page, client: ClientInfo, **details: object
    ) -> None:
        self._audit.record(
            action,
            actor_id=actor.user_id,
            workspace_id=page.workspace_id,
            target=("page", page.id),
            client=client,
            details={key: str(value) for key, value in details.items() if value is not None},
        )
