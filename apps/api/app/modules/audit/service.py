import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import ClientInfo
from app.core.db import Database
from app.modules.audit.models import AuditLog


class AuditService:
    def __init__(self, database: Database, session: AsyncSession) -> None:
        self._database = database
        self._session = session

    def record(self, action: str, *, actor_id: uuid.UUID | None, client: ClientInfo) -> None:
        """Saved together with the change it describes, or not at all."""
        self._session.add(_entry(action, actor_id, client))

    async def record_failure(
        self, action: str, *, actor_id: uuid.UUID | None, client: ClientInfo
    ) -> None:
        """Saved at once, because the request is about to fail and roll back."""
        async with self._database.unit_of_work() as session:
            session.add(_entry(action, actor_id, client))


def _entry(action: str, actor_id: uuid.UUID | None, client: ClientInfo) -> AuditLog:
    return AuditLog(
        action=action, actor_user_id=actor_id, ip=client.ip, user_agent=client.user_agent
    )
