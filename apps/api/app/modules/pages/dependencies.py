from typing import Annotated

from fastapi import Depends

from app.core.db import SessionDep
from app.modules.audit.dependencies import AuditDep
from app.modules.pages.service import PageService


def get_page_service(session: SessionDep, audit: AuditDep) -> PageService:
    return PageService(session, audit=audit)


PageServiceDep = Annotated[PageService, Depends(get_page_service)]
