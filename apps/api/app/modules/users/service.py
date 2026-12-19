import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User
from app.modules.users.repository import UserRepository


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._users = UserRepository(session)

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self._users.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self._users.get_by_email(email)

    async def register(
        self, *, email: str, password_hash: str, display_name: str
    ) -> uuid.UUID | None:
        """Create an account, or return None when the address belongs to a verified one.

        An unverified account is overwritten: until someone proves they own the address, the
        latest registration counts, and an earlier one by somebody else leaves no password behind.
        """
        return await self._users.upsert_unverified(
            email=email, password_hash=password_hash, display_name=display_name
        )

    async def mark_email_verified(self, user_id: uuid.UUID) -> None:
        user = await self._users.get(user_id)
        if user is not None and user.email_verified_at is None:
            user.email_verified_at = datetime.now(UTC)
