"""REST API process: `uvicorn app.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, Depends, FastAPI

import app.models  # noqa: F401
from app.core.celery import create_celery
from app.core.config import Settings, get_settings
from app.core.csrf import verify_csrf
from app.core.db import Database
from app.core.error_reporting import configure_error_reporting
from app.core.errors import PROBLEM_MEDIA_TYPE, ProblemDetails, register_error_handlers
from app.core.jobs import Jobs
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.realtime import Realtime
from app.core.valkey import create_valkey
from app.integrations.storage import connect_storage
from app.modules.auth.router import account_router
from app.modules.auth.router import router as auth_router
from app.modules.health.router import router as health_router
from app.modules.pages.router import (
    comments_router,
    databases_router,
    files_router,
    jobs_router,
    links_router,
    properties_router,
    public_router,
    revisions_router,
    rows_router,
    search_router,
    threads_router,
    views_router,
)
from app.modules.pages.router import lists_router as page_lists_router
from app.modules.pages.router import router as pages_router
from app.modules.sessions.router import me_router, users_router
from app.modules.sessions.router import router as sessions_router
from app.modules.workspaces.router import invitations_router
from app.modules.workspaces.router import router as workspaces_router

API_PREFIX = "/api"


class Api(FastAPI):
    def openapi(self) -> dict[str, Any]:
        """Document errors as problem+json. FastAPI labels every model application/json."""
        if self.openapi_schema is None:
            for path in super().openapi()["paths"].values():
                for operation in path.values():
                    content = operation["responses"]["default"]["content"]
                    content[PROBLEM_MEDIA_TYPE] = content.pop("application/json")
        return super().openapi()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    configure_error_reporting(settings, "api")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.database = Database(settings)
        app.state.valkey = create_valkey(settings)
        app.state.realtime = Realtime(app.state.valkey)
        try:
            async with connect_storage(settings) as app.state.storage:
                yield
        finally:
            await app.state.valkey.aclose()
            await app.state.database.dispose()

    app = Api(
        title=f"{settings.app_name} API",
        version="1",
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/v1/openapi.json" if settings.expose_api_docs else None,
        docs_url=f"{API_PREFIX}/docs" if settings.expose_api_docs else None,
        redoc_url=None,
        # Also replaces FastAPI's built-in 422 schema, which this API never sends.
        responses={"default": {"model": ProblemDetails, "description": "Problem details"}},
    )
    app.state.settings = settings
    app.state.jobs = Jobs(create_celery(settings))
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health_router)
    v1 = APIRouter(prefix="/v1", dependencies=[Depends(verify_csrf)])
    for router in (
        auth_router,
        sessions_router,
        me_router,
        users_router,
        account_router,
        workspaces_router,
        invitations_router,
        pages_router,
        page_lists_router,
        files_router,
        databases_router,
        properties_router,
        views_router,
        links_router,
        public_router,
        threads_router,
        comments_router,
        rows_router,
        jobs_router,
        search_router,
        revisions_router,
    ):
        v1.include_router(router)
    api.include_router(v1)
    app.include_router(api)
    return app
