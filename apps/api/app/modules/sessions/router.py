"""The signed-in user: who they are and where they are signed in."""

import uuid
from http import HTTPStatus

from fastapi import APIRouter

from app.core.client_info import ClientInfoDep
from app.core.db import SessionDep
from app.core.errors import NotFound
from app.core.pagination import CursorPage
from app.modules.audit.dependencies import AuditDep
from app.modules.sessions.dependencies import ActorDep, SessionServiceDep
from app.modules.sessions.schemas import SessionResponse
from app.modules.users.schemas import CurrentUser, UpdateProfileRequest
from app.modules.users.service import UserService

router = APIRouter(prefix="/auth/sessions", tags=["auth"])
me_router = APIRouter(prefix="/users/me", tags=["account"])


@me_router.get("", operation_id="getCurrentUser")
async def get_current_user(actor: ActorDep, session: SessionDep) -> CurrentUser:
    return CurrentUser.model_validate(await UserService(session).require(actor.user_id))


@me_router.patch("", operation_id="updateCurrentUser")
async def update_current_user(
    body: UpdateProfileRequest, actor: ActorDep, session: SessionDep
) -> CurrentUser:
    user = await UserService(session).update_profile(actor.user_id, body)
    return CurrentUser.model_validate(user)


@router.get("", operation_id="listSessions")
async def list_sessions(
    actor: ActorDep, sessions: SessionServiceDep
) -> CursorPage[SessionResponse]:
    """Where the user is signed in, most recently used first."""
    return CursorPage(
        data=[
            SessionResponse.model_validate(
                {**vars(item), "is_current": item.id == actor.session_id}
            )
            for item in await sessions.list_active(actor.user_id)
        ]
    )


@router.delete("/{session_id}", operation_id="revokeSession", status_code=HTTPStatus.NO_CONTENT)
async def revoke_session(
    session_id: uuid.UUID,
    actor: ActorDep,
    sessions: SessionServiceDep,
    audit: AuditDep,
    client: ClientInfoDep,
) -> None:
    if not await sessions.revoke_one(actor.user_id, session_id):
        raise NotFound("This session has already ended.")
    audit.record("auth.session_revoked", actor_id=actor.user_id, client=client)


@router.delete("", operation_id="revokeOtherSessions", status_code=HTTPStatus.NO_CONTENT)
async def revoke_other_sessions(
    actor: ActorDep, sessions: SessionServiceDep, audit: AuditDep, client: ClientInfoDep
) -> None:
    """Sign out everywhere except here."""
    await sessions.revoke_all(actor.user_id, keep=actor.session_id)
    audit.record("auth.other_sessions_revoked", actor_id=actor.user_id, client=client)
