import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.client_info import ClientInfo
from app.core.db import Database
from app.modules.audit.models import AuditLog


class AuditService:
    def __init__(self, database: Database, session: AsyncSession) -> None:
        self._database = database
        self._session = session

    def record(
        self,
        action: str,
        *,
        actor_id: uuid.UUID | None,
        client: ClientInfo,
        workspace_id: uuid.UUID | None = None,
        target: tuple[str, uuid.UUID] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Saved together with the change it describes, or not at all."""
        target_type, target_id = target or (None, None)
        self._session.add(
            AuditLog(
                action=action,
                actor_user_id=actor_id,
                ip=client.ip,
                user_agent=client.user_agent,
                workspace_id=workspace_id,
                target_type=target_type,
                target_id=target_id,
                details=details,
            )
        )

    async def record_failure(
        self, action: str, *, actor_id: uuid.UUID | None, client: ClientInfo
    ) -> None:
        """Saved at once, because the request is about to fail and roll back."""
        async with self._database.unit_of_work() as session:
            AuditService(self._database, session).record(action, actor_id=actor_id, client=client)
