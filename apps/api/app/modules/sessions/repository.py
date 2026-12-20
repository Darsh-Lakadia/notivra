import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.sessions.models import UserSession


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, user_session: UserSession) -> None:
        self._session.add(user_session)

    async def get_active(self, token_hash: bytes) -> UserSession | None:
        return await self._session.scalar(
            select(UserSession).where(UserSession.token_hash == token_hash, _is_active())
        )

    async def list_active(self, user_id: uuid.UUID) -> Sequence[UserSession]:
        result = await self._session.scalars(
            select(UserSession)
            .where(UserSession.user_id == user_id, _is_active())
            .order_by(UserSession.last_seen_at.desc())
        )
        return result.all()

    async def revoke(self, *conditions: ColumnElement[bool]) -> Sequence[UserSession]:
        result = await self._session.scalars(
            update(UserSession)
            .where(*conditions, _is_active())
            .values(revoked_at=func.now())
            .returning(UserSession)
        )
        return result.all()

    async def delete_ended(self) -> None:
        await self._session.execute(
            delete(UserSession).where(
                or_(UserSession.revoked_at.is_not(None), UserSession.expires_at <= func.now())
            )
        )


def _is_active() -> ColumnElement[bool]:
    return and_(UserSession.revoked_at.is_(None), UserSession.expires_at > func.now())
