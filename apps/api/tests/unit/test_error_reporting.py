import pytest
import sentry_sdk

from app.core import error_reporting
from app.core.config import Settings
from tests.conftest import UNREACHABLE


def _settings(**values: object) -> Settings:
    return Settings.model_validate({**UNREACHABLE, **values})


def test_nothing_is_reported_without_a_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    error_reporting.configure_error_reporting(_settings(), "api")

    assert calls == []


def test_reports_leave_out_personal_data(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    error_reporting.configure_error_reporting(
        _settings(sentry_dsn="https://key@errors.example.com/1", release="abc123"), "worker"
    )

    (options,) = calls
    assert options["dsn"] == "https://key@errors.example.com/1"
    assert options["release"] == "abc123"
    assert options["server_name"] == "worker"
    assert options["max_request_body_size"] == "never"
    assert options["data_collection"] == {
        "user_info": False,
        "cookies": {"mode": "off"},
        "http_bodies": [],
        "url_query_params": {"mode": "off"},
        "database_query_data": False,
        "stack_frame_variables": False,
    }
