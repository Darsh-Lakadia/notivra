import re
import time
from http import HTTPStatus

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import problem_response
from app.core.ids import new_id

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{8,128}")

logger = structlog.stdlib.get_logger(__name__)


def _endpoint_name(scope: Scope) -> str | None:
    endpoint = scope.get("endpoint")
    return f"{endpoint.__module__}.{endpoint.__qualname__}" if endpoint else None


class RequestContextMiddleware:
    """Gives each request an ID, logs it, and turns unexpected exceptions into a generic 500.

    Plain ASGI rather than BaseHTTPMiddleware, which breaks context variables and streaming.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else str(new_id())
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        status: int | None = None

        async def send_with_request_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        started = time.perf_counter()
        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            logger.exception("unhandled_exception", method=scope["method"], path=scope["path"])
            if status is not None:
                # The response is already under way: let the server close the connection.
                raise
            response = problem_response(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                code="internal_error",
                detail="An unexpected error occurred.",
                instance=scope["path"],
                request_id=request_id,
            )
            await response(scope, receive, send_with_request_id)
        finally:
            logger.info(
                "request",
                method=scope["method"],
                # Groups requests to the same handler, whatever IDs the path contains.
                endpoint=_endpoint_name(scope),
                path=scope["path"],
                status=status,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
