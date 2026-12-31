from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from redis.asyncio import Redis

from app.core.db import Database, get_database
from app.core.valkey import get_valkey
from app.modules.health.schemas import Liveness, Readiness
from app.modules.health.service import HealthService

router = APIRouter(tags=["health"])


def get_health_service(
    database: Annotated[Database, Depends(get_database)],
    valkey: Annotated[Redis, Depends(get_valkey)],
    request: Request,
) -> HealthService:
    return HealthService(database, valkey, getattr(request.app.state, "storage", None))


@router.get("/healthz", operation_id="getLiveness")
async def liveness() -> Liveness:
    """The process is running. Does not check dependencies, so an outage never restarts it."""
    return Liveness(status="ok")


@router.get(
    "/readyz",
    operation_id="getReadiness",
    responses={HTTPStatus.SERVICE_UNAVAILABLE.value: {"model": Readiness}},
)
async def readiness(
    service: Annotated[HealthService, Depends(get_health_service)], response: Response
) -> Readiness:
    """The process can serve traffic: the database, Valkey and the file storage answer."""
    result = await service.readiness()
    if result.status != "ok":
        response.status_code = HTTPStatus.SERVICE_UNAVAILABLE
    return result
