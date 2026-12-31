from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings
from app.main import create_app
from tests.conftest import UNREACHABLE


@pytest.mark.parametrize(
    "missing",
    [
        "environment",
        "database_url",
        "valkey_url",
        "web_base_url",
        "email_from",
        "smtp_host",
        "s3_endpoint_url",
        "s3_bucket",
        "s3_access_key_id",
        "s3_secret_access_key",
    ],
)
def test_required_settings_have_no_default(missing: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in UNREACHABLE:
        monkeypatch.delenv(name.upper(), raising=False)
        if name != missing:
            monkeypatch.setenv(name.upper(), str(UNREACHABLE[name]))

    with pytest.raises(ValidationError, match=missing):
        Settings()


@pytest.mark.parametrize(
    "override",
    [
        {"environment": "prod"},
        {"database_url": "postgresql://app@localhost/app"},  # the synchronous driver
        {"valkey_url": "not a url"},
        {"log_level": "LOUD"},
        {"database_pool_size": 0},
    ],
)
def test_invalid_settings_are_rejected(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(UNREACHABLE | override)


DEPLOYED = UNREACHABLE | {
    "environment": Environment.PRODUCTION,
    "web_base_url": "https://app.example.com",
    "s3_endpoint_url": "https://storage.example.com",
}


@pytest.mark.parametrize("environment", [Environment.STAGING, Environment.PRODUCTION])
@pytest.mark.parametrize(
    "insecure",
    [
        {"web_base_url": "http://app.example.com"},
        {"smtp_security": "none"},
        {"rate_limits_enabled": False},
    ],
)
def test_deployments_must_be_secure(environment: Environment, insecure: dict[str, Any]) -> None:
    Settings.model_validate(DEPLOYED | {"environment": environment})

    with pytest.raises(ValidationError, match=next(iter(insecure))):
        Settings.model_validate(DEPLOYED | {"environment": environment} | insecure)


def test_api_docs_are_hidden_in_production() -> None:
    production = Settings.model_validate(DEPLOYED)

    app = create_app(production)

    assert app.openapi_url is None
    assert app.docs_url is None
