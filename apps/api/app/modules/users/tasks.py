import uuid

from celery import shared_task

from app.core.config import get_settings
from app.core.worker import bridge
from app.integrations.storage import connect_storage
from app.modules.users.avatars import DELETE_AVATAR_TASK, avatar_key


@shared_task(name=DELETE_AVATAR_TASK, ignore_result=True)
def delete_avatar(user_id: str, avatar_id: str) -> None:
    async def run() -> None:
        async with connect_storage(get_settings()) as storage:
            await storage.delete(avatar_key(uuid.UUID(user_id), uuid.UUID(avatar_id)))

    bridge.run(run())
