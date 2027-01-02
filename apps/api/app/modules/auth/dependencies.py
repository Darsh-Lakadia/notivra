from typing import Annotated

from fastapi import Depends, Request

from app.core.db import SessionDep
from app.core.rate_limit import LimiterDep
from app.modules.audit.dependencies import AuditDep
from app.modules.auth.service import AuthService
from app.modules.sessions.dependencies import SessionServiceDep
from app.modules.users.service import UserService
from app.modules.workspaces.dependencies import WorkspaceServiceDep


def get_auth_service(
    request: Request,
    session: SessionDep,
    sessions: SessionServiceDep,
    workspaces: WorkspaceServiceDep,
    audit: AuditDep,
    limiter: LimiterDep,
) -> AuthService:
    return AuthService(
        session,
        users=UserService(session),
        sessions=sessions,
        workspaces=workspaces,
        audit=audit,
        limiter=limiter,
        jobs=request.app.state.jobs,
        check_leaked_passwords=request.app.state.settings.checks_leaked_passwords,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
