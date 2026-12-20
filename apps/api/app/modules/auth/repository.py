import uuid

from sqlalchemy import delete, func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import AuthToken, TokenPurpose


class TokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, token: AuthToken) -> None:
        self._session.add(token)

    async def consume(self, token_hash: bytes, purpose: TokenPurpose) -> AuthToken | None:
        """One statement, so a token cannot be used twice at once."""
        return await self._session.scalar(
            update(AuthToken)
            .where(
                AuthToken.token_hash == token_hash,
                AuthToken.purpose == purpose,
                AuthToken.consumed_at.is_(None),
                AuthToken.expires_at > func.now(),
            )
            .values(consumed_at=func.now())
            .returning(AuthToken)
        )

    async def delete_all(self, user_id: uuid.UUID, purpose: TokenPurpose) -> None:
        await self._session.execute(
            delete(AuthToken).where(AuthToken.user_id == user_id, AuthToken.purpose == purpose)
        )

    async def delete_ended(self) -> None:
        await self._session.execute(
            delete(AuthToken).where(
                or_(AuthToken.consumed_at.is_not(None), AuthToken.expires_at <= func.now())
            )
        )
