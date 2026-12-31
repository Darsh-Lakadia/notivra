import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload

from app.core.authz import Role
from app.core.pagination import PageParams, fetch_page
from app.modules.users.models import User
from app.modules.workspaces.models import Workspace, WorkspaceInvitation, WorkspaceMember


class WorkspaceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, *items: Workspace | WorkspaceMember | WorkspaceInvitation) -> None:
        self._session.add_all(items)

    async def get_membership(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID, *, deleted: bool = False
    ) -> WorkspaceMember | None:
        return await self._session.scalar(
            select(WorkspaceMember)
            .join(WorkspaceMember.workspace)
            .where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
                Workspace.deleted_at.is_not(None) if deleted else Workspace.deleted_at.is_(None),
            )
            .options(joinedload(WorkspaceMember.workspace))
        )

    async def list_memberships(self, user_id: uuid.UUID) -> Sequence[WorkspaceMember]:
        """Most recently opened first."""
        return await self._memberships(
            WorkspaceMember.user_id == user_id, Workspace.deleted_at.is_(None)
        )

    async def list_restorable(self, user_id: uuid.UUID) -> Sequence[WorkspaceMember]:
        return await self._memberships(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.role == Role.OWNER,
            Workspace.deleted_at.is_not(None),
        )

    async def _memberships(self, *conditions: ColumnElement[bool]) -> Sequence[WorkspaceMember]:
        result = await self._session.scalars(
            select(WorkspaceMember)
            .join(WorkspaceMember.workspace)
            .where(*conditions)
            .order_by(WorkspaceMember.last_opened_at.desc().nulls_last(), Workspace.created_at)
            .options(joinedload(WorkspaceMember.workspace))
        )
        return result.all()

    async def list_members(
        self, workspace_id: uuid.UUID, search: str | None, params: PageParams
    ) -> tuple[list[WorkspaceMember], str | None]:
        query = (
            select(WorkspaceMember)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .options(joinedload(WorkspaceMember.user))
        )
        if search:
            query = query.join(WorkspaceMember.user).where(
                or_(
                    User.display_name.icontains(search, autoescape=True),
                    User.email.icontains(search, autoescape=True),
                )
            )
        return await fetch_page(
            self._session,
            query,
            keys=[WorkspaceMember.joined_at, WorkspaceMember.user_id],
            params=params,
        )

    async def lock(self, workspace_id: uuid.UUID) -> None:
        """Make other changes to the members or the page tree wait until this transaction ends."""
        # FOR NO KEY UPDATE: new rows that refer to the workspace do not have to wait.
        await self._session.execute(
            select(Workspace.id).where(Workspace.id == workspace_id).with_for_update(key_share=True)
        )

    async def get_member(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID
    ) -> WorkspaceMember | None:
        return await self._session.scalar(
            select(WorkspaceMember)
            .where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id)
            .options(joinedload(WorkspaceMember.user))
        )

    async def add_member(self, workspace_id: uuid.UUID, user_id: uuid.UUID, role: str) -> None:
        """Does nothing for someone who is a member already."""
        await self._session.execute(
            insert(WorkspaceMember)
            .values(workspace_id=workspace_id, user_id=user_id, role=role)
            .on_conflict_do_nothing()
        )

    async def remove_member(self, member: WorkspaceMember) -> None:
        await self._session.delete(member)

    async def is_member(self, workspace_id: uuid.UUID, email: str) -> bool:
        found = await self._session.scalar(
            select(WorkspaceMember.user_id)
            .join(WorkspaceMember.user)
            .where(WorkspaceMember.workspace_id == workspace_id, User.email == email)
        )
        return found is not None

    async def owns_workspace_with_others(self, user_id: uuid.UUID) -> bool:
        other = aliased(WorkspaceMember)
        found = await self._session.scalar(
            select(Workspace.id)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .join(other, and_(other.workspace_id == Workspace.id, other.user_id != user_id))
            .where(
                WorkspaceMember.user_id == user_id,
                WorkspaceMember.role == Role.OWNER,
                Workspace.deleted_at.is_(None),
            )
            .limit(1)
        )
        return found is not None

    async def delete_owned(self, user_id: uuid.UUID) -> None:
        owned = select(WorkspaceMember.workspace_id).where(
            WorkspaceMember.user_id == user_id, WorkspaceMember.role == Role.OWNER
        )
        await self._session.execute(delete(Workspace).where(Workspace.id.in_(owned)))

    async def delete_trashed(self, before: datetime) -> None:
        await self._session.execute(delete(Workspace).where(Workspace.deleted_at < before))

    async def close_invitation_to(self, workspace_id: uuid.UUID, email: str) -> None:
        await self._session.execute(
            update(WorkspaceInvitation)
            .where(
                WorkspaceInvitation.workspace_id == workspace_id,
                WorkspaceInvitation.email == email,
                WorkspaceInvitation.closed_at.is_(None),
            )
            .values(closed_at=func.now())
        )

    async def list_invitations(
        self, workspace_id: uuid.UUID, params: PageParams
    ) -> tuple[list[WorkspaceInvitation], str | None]:
        return await fetch_page(
            self._session,
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.workspace_id == workspace_id, _is_open()
            ),
            keys=[WorkspaceInvitation.id],
            params=params,
            descending=True,
        )

    async def get_invitation(
        self, invitation_id: uuid.UUID, *conditions: ColumnElement[bool]
    ) -> WorkspaceInvitation | None:
        """Locked, so that it can be closed only once."""
        return await self._session.scalar(
            select(WorkspaceInvitation)
            .join(WorkspaceInvitation.workspace)
            .where(
                WorkspaceInvitation.id == invitation_id,
                _is_open(),
                Workspace.deleted_at.is_(None),
                *conditions,
            )
            .options(
                joinedload(WorkspaceInvitation.workspace), joinedload(WorkspaceInvitation.inviter)
            )
            .with_for_update(of=WorkspaceInvitation)
        )

    async def list_received_invitations(self, email: str) -> Sequence[WorkspaceInvitation]:
        result = await self._session.scalars(
            select(WorkspaceInvitation)
            .join(WorkspaceInvitation.workspace)
            .where(WorkspaceInvitation.email == email, _is_open(), Workspace.deleted_at.is_(None))
            .options(
                joinedload(WorkspaceInvitation.workspace), joinedload(WorkspaceInvitation.inviter)
            )
            .order_by(WorkspaceInvitation.id.desc())
        )
        return result.all()


def _is_open() -> ColumnElement[bool]:
    return and_(
        WorkspaceInvitation.closed_at.is_(None), WorkspaceInvitation.expires_at > func.now()
    )
