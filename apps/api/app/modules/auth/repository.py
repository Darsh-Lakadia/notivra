import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import AuthToken, TokenPurpose, UserSession


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, user_session: UserSession) -> None:
        self._session.add(user_session)

    async def get_active(self, token_hash: bytes) -> UserSession | None:
        return await self._session.scalar(
            select(UserSession).where(
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > func.now(),
            )
        )


class TokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(
        self, *, user_id: uuid.UUID, purpose: TokenPurpose, token_hash: bytes, expires_at: datetime
    ) -> None:
        self._session.add(
            AuthToken(
                user_id=user_id, purpose=purpose, token_hash=token_hash, expires_at=expires_at
            )
        )

    async def consume(self, token_hash: bytes, purpose: TokenPurpose) -> uuid.UUID | None:
        """Return the token's user. One statement, so a token cannot be used twice at once."""
        return await self._session.scalar(
            update(AuthToken)
            .where(
                AuthToken.token_hash == token_hash,
                AuthToken.purpose == purpose,
                AuthToken.consumed_at.is_(None),
                AuthToken.expires_at > func.now(),
            )
            .values(consumed_at=func.now())
            .returning(AuthToken.user_id)
        )

    async def delete_all(self, user_id: uuid.UUID, purpose: TokenPurpose) -> None:
        await self._session.execute(
            delete(AuthToken).where(AuthToken.user_id == user_id, AuthToken.purpose == purpose)
        )
