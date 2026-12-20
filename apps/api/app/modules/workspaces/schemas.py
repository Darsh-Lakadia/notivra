import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints

from app.core.authz import AccessLevel, Role
from app.modules.users.schemas import UserSummary
from app.modules.workspaces.models import MAX_WORKSPACE_NAME

WorkspaceName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_WORKSPACE_NAME)
]
# One emoji, which can consist of many code points.
Emoji = Annotated[str, StringConstraints(min_length=1, max_length=32)]
DefaultAccess = Literal[
    AccessLevel.CAN_VIEW, AccessLevel.CAN_COMMENT, AccessLevel.CAN_EDIT, AccessLevel.FULL_ACCESS
]
InvitableRole = Literal[Role.ADMIN, Role.MEMBER, Role.GUEST]


class CreateWorkspaceRequest(BaseModel):
    name: WorkspaceName
    icon: Emoji | None = None


class UpdateWorkspaceRequest(BaseModel):
    """Fields that are left out do not change. Only the icon can be removed, with `null`."""

    name: WorkspaceName | None = None
    icon: Emoji | None = None
    member_default_access: DefaultAccess | None = None
    members_can_invite: bool | None = None


class WorkspaceResponse(BaseModel):
    """A workspace as one of its members sees it."""

    id: uuid.UUID
    name: str
    icon: str | None
    is_personal: bool
    member_default_access: AccessLevel
    members_can_invite: bool
    role: Role
    deleted_at: datetime | None


class MemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user: UserSummary
    role: Role
    joined_at: datetime


class UpdateMemberRequest(BaseModel):
    """Giving someone the `owner` role transfers the workspace. The old owner becomes an admin."""

    role: Role


class InviteRequest(BaseModel):
    email: EmailStr
    role: InvitableRole


class InvitationResponse(BaseModel):
    """An open invitation as the workspace's members see it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Role
    expires_at: datetime


class InvitedWorkspace(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    icon: str | None


class ReceivedInvitationResponse(BaseModel):
    """An open invitation as the invited person sees it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Role
    workspace: InvitedWorkspace
    inviter: UserSummary | None
    expires_at: datetime
