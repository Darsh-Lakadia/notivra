import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_id
from app.modules.users.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    async def upsert_unverified(
        self, *, email: str, password_hash: str, display_name: str
    ) -> uuid.UUID | None:
        """One statement, so two registrations at the same moment cannot conflict."""
        credentials = {"password_hash": password_hash, "display_name": display_name}
        return await self._session.scalar(
            insert(User)
            .values(id=new_id(), email=email, **credentials)
            .on_conflict_do_update(
                index_elements=[User.email],
                set_={**credentials, "updated_at": func.now()},
                where=User.email_verified_at.is_(None),
            )
            .returning(User.id)
        )

    async def delete(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(User).where(User.id == user_id))

    async def delete_unverified(self, email: str) -> None:
        await self._session.execute(
            delete(User).where(User.email == email, User.email_verified_at.is_(None))
        )
