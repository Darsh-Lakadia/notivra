"""REST API process: `uvicorn app.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, FastAPI

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import PROBLEM_MEDIA_TYPE, ProblemDetails, register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.valkey import create_valkey
from app.modules.health.router import router as health_router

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

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.database = Database(settings)
        app.state.valkey = create_valkey(settings)
        try:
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
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    api = APIRouter(prefix=API_PREFIX)
    api.include_router(health_router)
    app.include_router(api)
    return app
