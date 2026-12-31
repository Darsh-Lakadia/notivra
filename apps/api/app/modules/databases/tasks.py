import uuid

from celery import shared_task

from app.core.worker import bridge, get_worker_database
from app.modules.databases.service import RECOMPUTE_TASK, DatabaseService


@shared_task(name=RECOMPUTE_TASK, ignore_result=True)
def recompute(database_id: str) -> None:
    """Formulas and rollups of a large database, after its properties changed."""

    async def run() -> None:
        async with get_worker_database().unit_of_work() as session:
            await DatabaseService(session).refresh_all(uuid.UUID(database_id))

    bridge.run(run())
