from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import PROBLEM_MEDIA_TYPE, NotFound, RateLimited
from app.main import create_app
from tests.client import running_client


class Credentials(BaseModel):
    password: int


@pytest.fixture
async def client(offline_settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(offline_settings)
    _add_failing_routes(app)
    async with running_client(app) as client:
        yield client


def _add_failing_routes(app: FastAPI) -> None:
    @app.get("/missing")
    async def missing() -> None:
        raise NotFound("No such page.", code="page_not_found")

    @app.get("/limited")
    async def limited() -> None:
        raise RateLimited(headers={"Retry-After": "30"})

    @app.post("/validated")
    async def validated(body: Credentials) -> None: ...

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError("connection string: hunter2")


async def test_domain_error_becomes_a_problem_document(client: AsyncClient) -> None:
    response = await client.get("/missing")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "code": "page_not_found",
        "detail": "No such page.",
        "instance": "/missing",
        "request_id": response.headers["x-request-id"],
    }


async def test_domain_error_headers_are_sent(client: AsyncClient) -> None:
    response = await client.get("/limited")

    assert response.status_code == 429
    assert response.headers["retry-after"] == "30"


async def test_validation_error_names_the_field_but_not_its_value(client: AsyncClient) -> None:
    response = await client.post("/validated", json={"password": "hunter2"})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_failed"
    assert [error["pointer"] for error in response.json()["errors"]] == ["/body/password"]
    assert "hunter2" not in response.text


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [("GET", "/nope", 404, "not_found"), ("POST", "/missing", 405, "method_not_allowed")],
)
async def test_framework_errors_use_the_same_format(
    client: AsyncClient, method: str, path: str, status: int, code: str
) -> None:
    response = await client.request(method, path)

    assert response.status_code == status
    assert response.headers["content-type"] == PROBLEM_MEDIA_TYPE
    assert response.json()["code"] == code


async def test_unexpected_error_is_logged_but_not_leaked(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    response = await client.get("/broken")

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert response.json()["request_id"] == response.headers["x-request-id"]
    assert "hunter2" not in response.text
    assert "unhandled_exception" in caplog.text


async def test_every_answer_has_the_security_headers(client: AsyncClient) -> None:
    for path in ("/missing", "/broken"):
        response = await client.get(path)
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["content-security-policy"].startswith("default-src 'none'")
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-frame-options"] == "DENY"
