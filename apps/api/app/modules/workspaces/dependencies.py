from typing import Annotated

from fastapi import Depends, Request

from app.core.db import SessionDep
from app.core.rate_limit import LimiterDep
from app.modules.audit.dependencies import AuditDep
from app.modules.workspaces.service import WorkspaceService


def get_workspace_service(
    request: Request, session: SessionDep, audit: AuditDep, limiter: LimiterDep
) -> WorkspaceService:
    return WorkspaceService(
        session,
        audit=audit,
        limiter=limiter,
        jobs=request.app.state.jobs,
        realtime=request.app.state.realtime,
    )


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]
