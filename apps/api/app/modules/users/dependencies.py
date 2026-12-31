from typing import Annotated

from fastapi import Depends, Request

from app.core.db import SessionDep
from app.modules.users.avatars import AvatarService


def get_avatar_service(request: Request, session: SessionDep) -> AvatarService:
    state = request.app.state
    return AvatarService(session, storage=state.storage, jobs=state.jobs)


AvatarServiceDep = Annotated[AvatarService, Depends(get_avatar_service)]
