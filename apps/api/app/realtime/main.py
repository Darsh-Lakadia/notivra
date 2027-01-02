"""Realtime process: `uvicorn app.realtime.main:create_app --factory`."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, WebSocket
from starlette.websockets import WebSocketState

import app.models  # noqa: F401
from app.core.celery import create_celery
from app.core.config import Settings, get_settings
from app.core.csrf import SESSION_COOKIE
from app.core.db import Database
from app.core.error_reporting import configure_error_reporting
from app.core.jobs import Jobs
from app.core.logging import configure_logging
from app.core.valkey import create_subscriber, create_valkey
from app.modules.health.router import router as health_router
from app.realtime.events import EventStream
from app.realtime.gateway import Gateway
from app.realtime.protocol import CloseCode

router = APIRouter()


@router.websocket("/ws/doc/{page_id}")
async def edit_document(socket: WebSocket, page_id: uuid.UUID) -> None:
    # Accepted in any case, because a browser cannot see why a connection was refused.
    await socket.accept()
    settings: Settings = socket.app.state.settings
    gateway: Gateway = socket.app.state.gateway
    if socket.headers.get("origin") == settings.web_origin:
        code = await gateway.serve(socket, page_id, socket.cookies.get(SESSION_COOKIE))
    else:
        # Browsers send cookies along with connections from any website.
        code = CloseCode.WRONG_ORIGIN
    if socket.client_state is WebSocketState.CONNECTED:
        await socket.close(code)


@router.websocket("/ws/events")
async def listen_to_events(socket: WebSocket) -> None:
    await socket.accept()
    settings: Settings = socket.app.state.settings
    stream: EventStream = socket.app.state.events
    if socket.headers.get("origin") == settings.web_origin:
        code = await stream.serve(socket, socket.cookies.get(SESSION_COOKIE))
    else:
        code = CloseCode.WRONG_ORIGIN
    if socket.client_state is WebSocketState.CONNECTED:
        await socket.close(code)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    configure_error_reporting(settings, "realtime")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.database = Database(settings)
        app.state.valkey = create_valkey(settings)
        events = create_subscriber(settings)
        listeners = create_subscriber(settings)
        app.state.events = EventStream(
            database=app.state.database, valkey=app.state.valkey, subscriber=listeners
        )
        app.state.gateway = Gateway(
            database=app.state.database,
            valkey=app.state.valkey,
            events=events,
            jobs=Jobs(create_celery(settings)),
        )
        try:
            async with app.state.gateway.running():
                yield
        finally:
            await listeners.aclose()
            await events.aclose()
            await app.state.valkey.aclose()
            await app.state.database.dispose()

    app = FastAPI(title=f"{settings.app_name} realtime", lifespan=lifespan, openapi_url=None)
    app.state.settings = settings
    app.include_router(health_router, prefix="/api")
    app.include_router(router)
    return app
