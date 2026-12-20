from celery import shared_task

from app.core.worker import bridge, get_worker_database
from app.modules.sessions.repository import SessionRepository


@shared_task(name="sessions.delete_ended", ignore_result=True)
def delete_ended_sessions() -> None:
    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await SessionRepository(session).delete_ended()

    bridge.run(run())
