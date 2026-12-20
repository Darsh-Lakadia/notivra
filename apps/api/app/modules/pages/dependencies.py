from typing import Annotated

from fastapi import Depends, Request

from app.core.db import SessionDep
from app.modules.audit.dependencies import AuditDep
from app.modules.pages.service import PageService


def get_page_service(request: Request, session: SessionDep, audit: AuditDep) -> PageService:
    return PageService(session, audit=audit, realtime=request.app.state.realtime)


PageServiceDep = Annotated[PageService, Depends(get_page_service)]
