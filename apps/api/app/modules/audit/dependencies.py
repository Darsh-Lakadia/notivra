from typing import Annotated

from fastapi import Depends

from app.core.db import Database, SessionDep, get_database
from app.modules.audit.service import AuditService


def get_audit_service(
    session: SessionDep, database: Annotated[Database, Depends(get_database)]
) -> AuditService:
    return AuditService(database, session)


AuditDep = Annotated[AuditService, Depends(get_audit_service)]
