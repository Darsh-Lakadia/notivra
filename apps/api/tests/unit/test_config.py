from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings
from app.main import create_app
from tests.conftest import UNREACHABLE


@pytest.mark.parametrize("missing", ["environment", "database_url", "valkey_url"])
def test_required_settings_have_no_default(missing: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(Settings.model_config, "env_file", None)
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


def test_api_docs_are_hidden_in_production() -> None:
    production = Settings.model_validate(UNREACHABLE | {"environment": Environment.PRODUCTION})

    app = create_app(production)

    assert app.openapi_url is None
    assert app.docs_url is None
