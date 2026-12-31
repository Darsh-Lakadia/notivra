import uuid
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.client_info import ClientInfoDep
from app.core.pagination import CursorPage, PageParams
from app.modules.sessions.dependencies import ActorDep
from app.modules.workspaces.dependencies import WorkspaceServiceDep
from app.modules.workspaces.models import WorkspaceMember
from app.modules.workspaces.schemas import (
    CreateWorkspaceRequest,
    InvitationResponse,
    InviteRequest,
    MemberResponse,
    ReceivedInvitationResponse,
    UpdateMemberRequest,
    UpdateWorkspaceRequest,
    WorkspaceResponse,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
invitations_router = APIRouter(prefix="/invitations", tags=["workspaces"])

Page = Annotated[PageParams, Query()]


class MemberParams(PageParams):
    # Searches in names and email addresses.
    q: Annotated[str | None, Query(max_length=200)] = None


def _workspace(member: WorkspaceMember) -> WorkspaceResponse:
    return WorkspaceResponse.model_validate({**vars(member.workspace), "role": member.role})


@router.get("", operation_id="listWorkspaces")
async def list_workspaces(
    actor: ActorDep, service: WorkspaceServiceDep, *, deleted: bool = False
) -> CursorPage[WorkspaceResponse]:
    """Most recently opened first. `deleted=true` lists those the user can restore instead."""
    members = await service.list_for_user(actor, deleted=deleted)
    return CursorPage(data=[_workspace(member) for member in members])


@router.post("", operation_id="createWorkspace", status_code=HTTPStatus.CREATED)
async def create_workspace(
    body: CreateWorkspaceRequest,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> WorkspaceResponse:
    return _workspace(await service.create(actor, name=body.name, icon=body.icon, client=client))


@router.get("/{workspace_id}", operation_id="getWorkspace")
async def get_workspace(
    workspace_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep
) -> WorkspaceResponse:
    return _workspace(await service.get(actor, workspace_id))


@router.patch("/{workspace_id}", operation_id="updateWorkspace")
async def update_workspace(
    workspace_id: uuid.UUID,
    body: UpdateWorkspaceRequest,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> WorkspaceResponse:
    return _workspace(await service.update(actor, workspace_id, body, client))


@router.delete("/{workspace_id}", operation_id="deleteWorkspace", status_code=HTTPStatus.NO_CONTENT)
async def delete_workspace(
    workspace_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep, client: ClientInfoDep
) -> None:
    """The owner can restore it for 30 days."""
    await service.delete(actor, workspace_id, client)


@router.post("/{workspace_id}/restore", operation_id="restoreWorkspace")
async def restore_workspace(
    workspace_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep, client: ClientInfoDep
) -> WorkspaceResponse:
    return _workspace(await service.restore(actor, workspace_id, client))


@router.post(
    "/{workspace_id}/open", operation_id="openWorkspace", status_code=HTTPStatus.NO_CONTENT
)
async def open_workspace(
    workspace_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep
) -> None:
    """Remember this workspace as the last one used."""
    await service.mark_opened(actor, workspace_id)


@router.get("/{workspace_id}/members", operation_id="listMembers")
async def list_members(
    workspace_id: uuid.UUID,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    params: Annotated[MemberParams, Query()],
) -> CursorPage[MemberResponse]:
    members, next_cursor = await service.list_members(actor, workspace_id, params.q, params)
    return CursorPage(
        data=[MemberResponse.model_validate(member) for member in members], next_cursor=next_cursor
    )


@router.patch("/{workspace_id}/members/{user_id}", operation_id="updateMember")
async def update_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    body: UpdateMemberRequest,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> MemberResponse:
    member = await service.change_role(actor, workspace_id, user_id, body.role, client)
    return MemberResponse.model_validate(member)


@router.delete(
    "/{workspace_id}/members/{user_id}",
    operation_id="removeMember",
    status_code=HTTPStatus.NO_CONTENT,
)
async def remove_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> None:
    """Members leave by removing themselves."""
    await service.remove_member(actor, workspace_id, user_id, client)


@router.get("/{workspace_id}/invitations", operation_id="listInvitations")
async def list_invitations(
    workspace_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep, page: Page
) -> CursorPage[InvitationResponse]:
    invitations, next_cursor = await service.list_invitations(actor, workspace_id, page)
    return CursorPage(
        data=[InvitationResponse.model_validate(item) for item in invitations],
        next_cursor=next_cursor,
    )


@router.post(
    "/{workspace_id}/invitations", operation_id="inviteMember", status_code=HTTPStatus.CREATED
)
async def invite_member(
    workspace_id: uuid.UUID,
    body: InviteRequest,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> InvitationResponse:
    invitation = await service.invite(
        actor, workspace_id, email=body.email, role=body.role, client=client
    )
    return InvitationResponse.model_validate(invitation)


@router.delete(
    "/{workspace_id}/invitations/{invitation_id}",
    operation_id="withdrawInvitation",
    status_code=HTTPStatus.NO_CONTENT,
)
async def withdraw_invitation(
    workspace_id: uuid.UUID,
    invitation_id: uuid.UUID,
    actor: ActorDep,
    service: WorkspaceServiceDep,
    client: ClientInfoDep,
) -> None:
    await service.withdraw_invitation(actor, workspace_id, invitation_id, client)


@invitations_router.get("", operation_id="listReceivedInvitations")
async def list_received_invitations(
    actor: ActorDep, service: WorkspaceServiceDep
) -> CursorPage[ReceivedInvitationResponse]:
    """Open invitations to the signed-in user's email address."""
    invitations = await service.list_received_invitations(actor)
    return CursorPage(
        data=[ReceivedInvitationResponse.model_validate(item) for item in invitations]
    )


@invitations_router.post("/{invitation_id}/accept", operation_id="acceptInvitation")
async def accept_invitation(
    invitation_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep, client: ClientInfoDep
) -> WorkspaceResponse:
    return _workspace(await service.accept_invitation(actor, invitation_id, client))


@invitations_router.post(
    "/{invitation_id}/decline", operation_id="declineInvitation", status_code=HTTPStatus.NO_CONTENT
)
async def decline_invitation(
    invitation_id: uuid.UUID, actor: ActorDep, service: WorkspaceServiceDep, client: ClientInfoDep
) -> None:
    await service.decline_invitation(actor, invitation_id, client)
