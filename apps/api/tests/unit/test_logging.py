import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
import structlog

from app.core.config import Settings
from app.core.logging import REDACTED, configure_logging
from app.main import create_app
from tests.client import running_client


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers, root.level = handlers, level


def _lines(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_library_logs_use_the_same_json_format(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json=True)

    logging.getLogger("some.library").warning("retrying %s", "now")

    [line] = _lines(capsys)
    assert line["event"] == "retrying now"
    assert line["level"] == "warning"
    assert line["logger"] == "some.library"


def test_task_arguments_are_not_logged(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json=True)

    # What Celery does for every task it receives.
    logging.getLogger("celery.worker.strategy").info(
        "Task received", extra={"data": {"args": "('ada@example.com',)"}}
    )

    [line] = _lines(capsys)
    assert line["event"] == "Task received"
    assert "data" not in line


def test_credentials_are_redacted(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json=True)

    structlog.stdlib.get_logger("test").info("login", reset_token="abc", user_id="42")

    [line] = _lines(capsys)
    assert line["reset_token"] == REDACTED
    assert line["user_id"] == "42"


def test_tracebacks_do_not_include_local_variables(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging(level="INFO", json=True)

    def fail() -> None:
        password = "hunter2"
        raise RuntimeError(f"length {len(password)}")

    try:
        fail()
    except RuntimeError:
        structlog.stdlib.get_logger("test").exception("failed")

    output = capsys.readouterr().out
    assert "length 7" in output
    assert "hunter2" not in output


@pytest.mark.parametrize(
    ("sent", "kept"),
    [("trace-12345678", True), ("short", False), ('x"} forged log line', False)],
)
async def test_request_log_carries_a_safe_request_id(
    offline_settings: Settings, capsys: pytest.CaptureFixture[str], sent: str, kept: bool
) -> None:
    async with running_client(create_app(offline_settings)) as client:
        response = await client.get("/api/healthz", headers={"X-Request-ID": sent})

    request_id = response.headers["x-request-id"]
    assert (request_id == sent) is kept
    [line] = [line for line in _lines(capsys) if line["event"] == "request"]
    assert line["request_id"] == request_id
    assert line["endpoint"] == "app.modules.health.router.liveness"
    assert line["status"] == 200
