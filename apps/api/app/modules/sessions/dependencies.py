"""Who is making the request."""

from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.csrf import SESSION_COOKIE
from app.core.db import SessionDep
from app.core.errors import Unauthenticated
from app.core.security import Actor
from app.core.valkey import get_valkey
from app.modules.sessions.service import SessionService


def get_session_service(
    session: SessionDep, valkey: Annotated[Redis, Depends(get_valkey)]
) -> SessionService:
    return SessionService(session, valkey)


SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]


async def get_actor(request: Request, sessions: SessionServiceDep) -> Actor:
    token = request.cookies.get(SESSION_COOKIE)
    actor = await sessions.resolve(token) if token else None
    if actor is None:
        raise Unauthenticated("Sign in to continue.")
    return actor


ActorDep = Annotated[Actor, Depends(get_actor)]
