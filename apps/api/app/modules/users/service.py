import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Unauthenticated
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UpdateProfileRequest


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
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

    def mark_email_verified(self, user: User) -> bool:
        """False when it already was."""
        if user.email_verified_at is not None:
            return False
        user.email_verified_at = datetime.now(UTC)
        return True

    async def change_email(self, user: User, email: str) -> bool:
        """False when another verified account took the address in the meantime."""
        # Someone may have registered with the address without being able to verify it.
        await self._users.delete_unverified(email)
        try:
            async with self._session.begin_nested():
                user.email = email
                user.email_verified_at = datetime.now(UTC)
        except IntegrityError:
            return False
        return True

    async def require(self, user_id: uuid.UUID) -> User:
        """The user of a session. Missing only if the account was deleted a moment ago."""
        user = await self._users.get(user_id)
        if user is None:
            raise Unauthenticated("Sign in to continue.")
        return user

    async def update_profile(self, user_id: uuid.UUID, body: UpdateProfileRequest) -> User:
        user = await self.require(user_id)
        for field, value in body.model_dump(exclude_unset=True).items():
            # A name is required. The other settings can go back to the browser's.
            if value is not None or field != "display_name":
                setattr(user, field, value)
        return user

    async def delete(self, user_id: uuid.UUID) -> None:
        await self._users.delete(user_id)
