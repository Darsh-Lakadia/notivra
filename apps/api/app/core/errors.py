"""Domain exceptions and their mapping to RFC 9457 problem details."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

PROBLEM_MEDIA_TYPE = "application/problem+json"


class FieldError(BaseModel):
    """One invalid input. `pointer` is a JSON pointer such as `/body/email`."""

    pointer: str
    code: str
    message: str


class ProblemDetails(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    code: str
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    errors: list[FieldError] | None = None


class AppError(Exception):
    """Base class for expected failures. Services raise these and never build HTTP responses."""

    status: ClassVar[HTTPStatus]
    default_code: ClassVar[str]

    def __init__(
        self,
        detail: str | None = None,
        *,
        code: str | None = None,
        errors: list[FieldError] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(detail or self.status.phrase)
        self.detail = detail
        self.code = code or self.default_code
        self.errors = errors
        self.headers = headers


class Unauthenticated(AppError):
    status = HTTPStatus.UNAUTHORIZED
    default_code = "unauthenticated"


class PermissionDenied(AppError):
    status = HTTPStatus.FORBIDDEN
    default_code = "permission_denied"


class NotFound(AppError):
    status = HTTPStatus.NOT_FOUND
    default_code = "not_found"


class Conflict(AppError):
    status = HTTPStatus.CONFLICT
    default_code = "conflict"


class PreconditionFailed(AppError):
    """The resource changed since the client read it (`If-Match` mismatch)."""

    status = HTTPStatus.PRECONDITION_FAILED
    default_code = "version_mismatch"


class ValidationFailed(AppError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    default_code = "validation_failed"


class RateLimited(AppError):
    status = HTTPStatus.TOO_MANY_REQUESTS
    default_code = "rate_limited"


def problem_response(
    status: HTTPStatus,
    *,
    code: str,
    instance: str,
    request_id: str | None,
    detail: str | None = None,
    errors: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    problem = ProblemDetails(
        title=status.phrase,
        status=status,
        code=code,
        detail=detail,
        instance=instance,
        request_id=request_id,
        errors=errors,
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return problem_response(
        exc.status,
        code=exc.code,
        detail=exc.detail,
        errors=exc.errors,
        headers=exc.headers,
        instance=request.url.path,
        request_id=_request_id(request),
    )


async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # The rejected input is deliberately left out: it may contain a password.
    errors = [
        FieldError(
            pointer="/" + "/".join(str(part) for part in error["loc"]),
            code=error["type"],
            message=error["msg"],
        )
        for error in exc.errors()
    ]
    return problem_response(
        ValidationFailed.status,
        code=ValidationFailed.default_code,
        detail="The request is invalid.",
        errors=errors,
        instance=request.url.path,
        request_id=_request_id(request),
    )


async def _handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    """Errors raised by the framework itself, such as an unknown route or method."""
    status = HTTPStatus(exc.status_code)
    return problem_response(
        status,
        code=status.name.lower(),
        detail=exc.detail if exc.detail != status.phrase else None,
        headers=exc.headers,
        instance=request.url.path,
        request_id=_request_id(request),
    )


def register_error_handlers(app: FastAPI) -> None:
    """Unexpected exceptions are handled by RequestContextMiddleware instead."""
    app.exception_handler(AppError)(_handle_app_error)
    app.exception_handler(RequestValidationError)(_handle_validation_error)
    app.exception_handler(HTTPException)(_handle_http_exception)
