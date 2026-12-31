"""Workspaces, their members and invitations."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Role, WorkspaceAction, may_grant_role, workspace_allows
from app.core.client_info import ClientInfo
from app.core.errors import Conflict, NotFound, PermissionDenied
from app.core.ids import new_id
from app.core.jobs import Jobs
from app.core.pagination import PageParams
from app.core.rate_limit import Limit, RateLimiter
from app.core.realtime import Realtime
from app.core.security import Actor
from app.modules.audit.service import AuditService
from app.modules.users.models import User
from app.modules.users.service import UserService
from app.modules.workspaces.models import (
    MAX_WORKSPACE_NAME,
    Workspace,
    WorkspaceInvitation,
    WorkspaceMember,
)
from app.modules.workspaces.repository import WorkspaceRepository
from app.modules.workspaces.schemas import UpdateWorkspaceRequest

INVITATION_LIFETIME = timedelta(days=7)
# How long a deleted workspace can be restored.
DELETED_RETENTION = timedelta(days=30)
INVITATION_EMAIL_TASK = "workspaces.send_invitation_email"

HOUR = 3600
INVITES_PER_WORKSPACE = Limit("invites-workspace", ((50, HOUR), (200, 24 * HOUR)))
INVITES_PER_ADDRESS = Limit("invites-address", ((5, HOUR), (20, 24 * HOUR)))


class WorkspaceAccess:
    """Loads the actor's membership and applies the rules. Other modules use this too."""

    def __init__(self, session: AsyncSession) -> None:
        self._workspaces = WorkspaceRepository(session)

    async def find(self, actor: Actor, workspace_id: uuid.UUID) -> WorkspaceMember | None:
        return await self._workspaces.get_membership(workspace_id, actor.user_id)

    async def lock(self, workspace_id: uuid.UUID) -> None:
        await self._workspaces.lock(workspace_id)

    async def membership_of(
        self, user_id: uuid.UUID, workspace_id: uuid.UUID
    ) -> WorkspaceMember | None:
        """Someone else's membership, for example of a person a page is shared with."""
        return await self._workspaces.get_membership(workspace_id, user_id)

    async def memberships(self, actor: Actor) -> Sequence[WorkspaceMember]:
        """Every workspace the actor is in."""
        return await self._workspaces.list_memberships(actor.user_id)

    async def authorize(
        self, actor: Actor, workspace_id: uuid.UUID, action: WorkspaceAction
    ) -> WorkspaceMember:
        member = await self.find(actor, workspace_id)
        if member is None:
            # The same answer as for a workspace that does not exist.
            raise NotFound("This workspace does not exist, or you are not a member.")
        if not workspace_allows(
            Role(member.role), action, members_can_invite=member.workspace.members_can_invite
        ):
            raise PermissionDenied("Your role in this workspace does not allow this.")
        return member


class WorkspaceService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        audit: AuditService,
        limiter: RateLimiter,
        jobs: Jobs,
        realtime: Realtime,
    ) -> None:
        self._session = session
        self._workspaces = WorkspaceRepository(session)
        self._users = UserService(session)
        self._access = WorkspaceAccess(session)
        self._audit = audit
        self._limiter = limiter
        self._jobs = jobs
        self._realtime = realtime

    async def list_for_user(self, actor: Actor, *, deleted: bool) -> Sequence[WorkspaceMember]:
        if deleted:
            return await self._workspaces.list_restorable(actor.user_id)
        return await self._workspaces.list_memberships(actor.user_id)

    async def get(self, actor: Actor, workspace_id: uuid.UUID) -> WorkspaceMember:
        return await self._access.authorize(actor, workspace_id, WorkspaceAction.VIEW)

    async def create(
        self, actor: Actor, *, name: str, icon: str | None, client: ClientInfo
    ) -> WorkspaceMember:
        workspace_id = await _create(self._session, actor.user_id, name=name, icon=icon)
        self._record("workspace.created", actor, workspace_id, client)
        return await self.get(actor, workspace_id)

    async def update(
        self,
        actor: Actor,
        workspace_id: uuid.UUID,
        body: UpdateWorkspaceRequest,
        client: ClientInfo,
    ) -> WorkspaceMember:
        member = await self._access.authorize(actor, workspace_id, WorkspaceAction.UPDATE)
        changes = {
            field: value
            for field, value in body.model_dump(exclude_unset=True).items()
            if value is not None or field == "icon"
        }
        for field, value in changes.items():
            setattr(member.workspace, field, value)
        self._record(
            "workspace.updated", actor, workspace_id, client, details={"fields": sorted(changes)}
        )
        if "member_default_access" in changes:
            self._realtime.access_changed(self._session, workspace_id=workspace_id)
        return member

    async def mark_opened(self, actor: Actor, workspace_id: uuid.UUID) -> None:
        member = await self._access.authorize(actor, workspace_id, WorkspaceAction.VIEW)
        member.last_opened_at = datetime.now(UTC)

    async def delete(self, actor: Actor, workspace_id: uuid.UUID, client: ClientInfo) -> None:
        member = await self._access.authorize(actor, workspace_id, WorkspaceAction.DELETE)
        if member.workspace.is_personal:
            raise Conflict(
                "Your personal workspace is deleted together with your account.",
                code="personal_workspace",
            )
        member.workspace.deleted_at = datetime.now(UTC)
        self._record("workspace.deleted", actor, workspace_id, client)
        self._realtime.access_changed(self._session, workspace_id=workspace_id)

    async def restore(
        self, actor: Actor, workspace_id: uuid.UUID, client: ClientInfo
    ) -> WorkspaceMember:
        member = await self._workspaces.get_membership(workspace_id, actor.user_id, deleted=True)
        if member is None or member.role != Role.OWNER:
            raise NotFound("There is no deleted workspace to restore.")
        member.workspace.deleted_at = None
        self._record("workspace.restored", actor, workspace_id, client)
        return member

    async def list_members(
        self, actor: Actor, workspace_id: uuid.UUID, search: str | None, params: PageParams
    ) -> tuple[list[WorkspaceMember], str | None]:
        await self._access.authorize(actor, workspace_id, WorkspaceAction.VIEW_MEMBERS)
        return await self._workspaces.list_members(workspace_id, search, params)

    async def change_role(
        self,
        actor: Actor,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        role: Role,
        client: ClientInfo,
    ) -> WorkspaceMember:
        # Before the permission check, which must see who the owner is now.
        await self._workspaces.lock(workspace_id)
        me = await self._access.authorize(actor, workspace_id, WorkspaceAction.MANAGE_MEMBERS)
        target = await self._get_member(workspace_id, user_id)
        if target.role == role:
            return target
        if target.role == Role.OWNER:
            raise Conflict("Make someone else the owner first.", code="workspace_needs_owner")
        if role is Role.OWNER:
            if me.role != Role.OWNER:
                raise PermissionDenied("Only the owner can transfer the workspace.")
            me.role = Role.ADMIN
            # First, because there can never be two owners.
            await self._session.flush()
        details = {"from": target.role, "to": role.value}
        target.role = role
        self._record(
            "member.role_changed", actor, workspace_id, client, target=user_id, details=details
        )
        # Everyone's: a new owner also changes the role of the old one.
        self._realtime.access_changed(self._session, workspace_id=workspace_id)
        return target

    async def remove_member(
        self, actor: Actor, workspace_id: uuid.UUID, user_id: uuid.UUID, client: ClientInfo
    ) -> None:
        """Members can remove themselves, which is how they leave."""
        leaving = user_id == actor.user_id
        await self._workspaces.lock(workspace_id)
        await self._access.authorize(
            actor, workspace_id, WorkspaceAction.VIEW if leaving else WorkspaceAction.MANAGE_MEMBERS
        )
        target = await self._get_member(workspace_id, user_id)
        if target.role == Role.OWNER:
            raise Conflict("Make someone else the owner first.", code="workspace_needs_owner")
        await self._workspaces.remove_member(target)
        action = "member.left" if leaving else "member.removed"
        self._record(action, actor, workspace_id, client, target=user_id)
        self._realtime.access_changed(self._session, workspace_id=workspace_id, user_id=user_id)

    async def invite(
        self, actor: Actor, workspace_id: uuid.UUID, *, email: str, role: Role, client: ClientInfo
    ) -> WorkspaceInvitation:
        """Inviting an address again replaces the earlier invitation and sends a new email."""
        member = await self._access.authorize(actor, workspace_id, WorkspaceAction.INVITE)
        if member.workspace.is_personal:
            raise Conflict(
                "A personal workspace is only for you. Create a shared one to work together.",
                code="personal_workspace",
            )
        if not may_grant_role(Role(member.role), role):
            raise PermissionDenied("You cannot invite someone with this role.")
        if await self._workspaces.is_member(workspace_id, email):
            raise Conflict("This person is already a member.", code="already_member")
        await self._limiter.hit(INVITES_PER_WORKSPACE, str(workspace_id))
        await self._limiter.hit(INVITES_PER_ADDRESS, email.casefold())

        await self._workspaces.close_invitation_to(workspace_id, email)
        invitation = WorkspaceInvitation(
            id=new_id(),
            workspace_id=workspace_id,
            email=email,
            role=role,
            invited_by=actor.user_id,
            expires_at=datetime.now(UTC) + INVITATION_LIFETIME,
        )
        self._workspaces.add(invitation)
        self._record("member.invited", actor, workspace_id, client, details={"role": role.value})
        self._jobs.enqueue(self._session, INVITATION_EMAIL_TASK, str(invitation.id))
        return invitation

    async def list_invitations(
        self, actor: Actor, workspace_id: uuid.UUID, params: PageParams
    ) -> tuple[list[WorkspaceInvitation], str | None]:
        await self._access.authorize(actor, workspace_id, WorkspaceAction.INVITE)
        return await self._workspaces.list_invitations(workspace_id, params)

    async def withdraw_invitation(
        self, actor: Actor, workspace_id: uuid.UUID, invitation_id: uuid.UUID, client: ClientInfo
    ) -> None:
        await self._access.authorize(actor, workspace_id, WorkspaceAction.INVITE)
        invitation = await self._workspaces.get_invitation(
            invitation_id, WorkspaceInvitation.workspace_id == workspace_id
        )
        if invitation is None:
            raise NotFound("This invitation is no longer open.")
        invitation.closed_at = datetime.now(UTC)
        self._record("member.invitation_withdrawn", actor, workspace_id, client)

    async def list_received_invitations(self, actor: Actor) -> Sequence[WorkspaceInvitation]:
        user = await self._users.require(actor.user_id)
        return await self._workspaces.list_received_invitations(user.email)

    async def accept_invitation(
        self, actor: Actor, invitation_id: uuid.UUID, client: ClientInfo
    ) -> WorkspaceMember:
        invitation = await self._close_received(actor, invitation_id)
        await self._workspaces.add_member(invitation.workspace_id, actor.user_id, invitation.role)
        self._record("member.joined", actor, invitation.workspace_id, client)
        return await self.get(actor, invitation.workspace_id)

    async def decline_invitation(
        self, actor: Actor, invitation_id: uuid.UUID, client: ClientInfo
    ) -> None:
        invitation = await self._close_received(actor, invitation_id)
        self._record("member.invitation_declined", actor, invitation.workspace_id, client)

    async def delete_for_account(self, user_id: uuid.UUID) -> None:
        """Before an account is deleted: remove the workspaces that only this person uses."""
        if await self._workspaces.owns_workspace_with_others(user_id):
            raise Conflict(
                "You own a workspace that other people use. Transfer it or delete it first.",
                code="owns_shared_workspace",
            )
        await self._workspaces.delete_owned(user_id)

    async def _close_received(self, actor: Actor, invitation_id: uuid.UUID) -> WorkspaceInvitation:
        user = await self._users.require(actor.user_id)
        invitation = await self._workspaces.get_invitation(
            invitation_id, WorkspaceInvitation.email == user.email
        )
        if invitation is None:
            raise NotFound("This invitation is no longer open, or it is for another account.")
        invitation.closed_at = datetime.now(UTC)
        return invitation

    async def _get_member(self, workspace_id: uuid.UUID, user_id: uuid.UUID) -> WorkspaceMember:
        target = await self._workspaces.get_member(workspace_id, user_id)
        if target is None:
            raise NotFound("This person is not a member.")
        return target

    def _record(
        self,
        action: str,
        actor: Actor,
        workspace_id: uuid.UUID,
        client: ClientInfo,
        *,
        target: uuid.UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self._audit.record(
            action,
            actor_id=actor.user_id,
            client=client,
            workspace_id=workspace_id,
            target=("user", target) if target else None,
            details=details,
        )


async def create_personal_workspace(session: AsyncSession, user: User) -> None:
    """Everyone gets one when their account becomes active."""
    name = f"{user.display_name}'s space"[:MAX_WORKSPACE_NAME]
    await _create(session, user.id, name=name, is_personal=True)


async def _create(
    session: AsyncSession,
    owner_id: uuid.UUID,
    *,
    name: str,
    icon: str | None = None,
    is_personal: bool = False,
) -> uuid.UUID:
    workspaces = WorkspaceRepository(session)
    workspace = Workspace(
        id=new_id(), name=name, icon=icon, is_personal=is_personal, created_by=owner_id
    )
    workspaces.add(workspace)
    await session.flush()
    workspaces.add(WorkspaceMember(workspace_id=workspace.id, user_id=owner_id, role=Role.OWNER))
    await session.flush()
    return workspace.id
