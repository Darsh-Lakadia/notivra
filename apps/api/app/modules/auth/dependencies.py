from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.csrf import SESSION_COOKIE
from app.core.db import Database, SessionDep, get_database
from app.core.errors import Unauthenticated
from app.core.rate_limit import RateLimiter
from app.core.security import Actor
from app.core.valkey import get_valkey
from app.modules.audit.service import AuditService
from app.modules.auth.service import AuthService
from app.modules.auth.sessions import SessionService
from app.modules.users.service import UserService

ValkeyDep = Annotated[Redis, Depends(get_valkey)]


def get_session_service(session: SessionDep, valkey: ValkeyDep) -> SessionService:
    return SessionService(session, valkey)


SessionServiceDep = Annotated[SessionService, Depends(get_session_service)]


def get_auth_service(
    request: Request,
    session: SessionDep,
    sessions: SessionServiceDep,
    valkey: ValkeyDep,
    database: Annotated[Database, Depends(get_database)],
) -> AuthService:
    settings: Settings = request.app.state.settings
    return AuthService(
        session,
        users=UserService(session),
        sessions=sessions,
        audit=AuditService(database, session),
        limiter=RateLimiter(valkey, enabled=settings.rate_limits_enabled),
        jobs=request.app.state.jobs,
    )


async def get_actor(request: Request, sessions: SessionServiceDep) -> Actor:
    token = request.cookies.get(SESSION_COOKIE)
    actor = await sessions.resolve(token) if token else None
    if actor is None:
        raise Unauthenticated("Sign in to continue.")
    return actor


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
ActorDep = Annotated[Actor, Depends(get_actor)]
