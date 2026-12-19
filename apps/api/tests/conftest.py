from typing import Any

import pytest

from app.core.config import Environment, Settings

UNREACHABLE: dict[str, Any] = {
    "environment": Environment.TEST,
    # Port 1 refuses connections immediately.
    "database_url": "postgresql+asyncpg://app:app@127.0.0.1:1/app",
    "valkey_url": "redis://127.0.0.1:1/0",
}


@pytest.fixture(scope="session")
def offline_settings() -> Settings:
    """Valid settings whose dependencies are all down."""
    return Settings.model_validate(UNREACHABLE)
