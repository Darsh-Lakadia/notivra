"""Profile pictures. The browser crops them first, so they are small enough to pass through here."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, ValidationFailed
from app.core.ids import new_id
from app.core.jobs import Jobs
from app.integrations.storage import Storage
from app.modules.users.models import User
from app.modules.users.service import UserService

MAX_AVATAR_BYTES = 512 * 1024
DELETE_AVATAR_TASK = "users.delete_avatar"
# A picture never changes, so browsers may keep it.
AVATAR_SECONDS = 24 * 3600

_JPEG = b"\xff\xd8\xff"


def avatar_key(user_id: uuid.UUID, avatar_id: uuid.UUID) -> str:
    return f"avatars/{user_id}/{avatar_id}"


def enqueue_avatar_removal(jobs: Jobs, session: AsyncSession, user: User) -> None:
    if user.avatar_id is not None:
        jobs.enqueue(session, DELETE_AVATAR_TASK, str(user.id), str(user.avatar_id))


class AvatarService:
    def __init__(self, session: AsyncSession, *, storage: Storage, jobs: Jobs) -> None:
        self._session = session
        self._users = UserService(session)
        self._storage = storage
        self._jobs = jobs

    async def replace(self, user_id: uuid.UUID, image: bytes) -> User:
        if not image.startswith(_JPEG) or len(image) > MAX_AVATAR_BYTES:
            raise ValidationFailed("Choose a small JPEG image.", code="not_an_image")
        user = await self._users.require(user_id)
        avatar_id = new_id()
        await self._storage.write(avatar_key(user_id, avatar_id), image, "image/jpeg")
        enqueue_avatar_removal(self._jobs, self._session, user)
        user.avatar_id = avatar_id
        return user

    async def remove(self, user_id: uuid.UUID) -> User:
        user = await self._users.require(user_id)
        enqueue_avatar_removal(self._jobs, self._session, user)
        user.avatar_id = None
        return user

    async def sign(self, user_id: uuid.UUID, avatar_id: uuid.UUID) -> str:
        user = await self._users.get(user_id)
        if user is None or user.avatar_id != avatar_id:
            raise NotFound("This picture does not exist.")
        return await self._storage.sign_download(
            avatar_key(user_id, avatar_id),
            name="picture.jpg",
            content_type="image/jpeg",
            inline=True,
            seconds=AVATAR_SECONDS,
        )
