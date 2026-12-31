from typing import Any

import pytest

from app.core.config import Environment, Settings

# Tests must not depend on a developer's .env file.
Settings.model_config["env_file"] = None

REQUIRED_SETTINGS = {
    "web_base_url": "http://test",
    "email_from": "hello@example.com",
    "smtp_host": "127.0.0.1",
    "s3_bucket": "test",
    "s3_access_key_id": "test",
    "s3_secret_access_key": "test-secret",
    # Port 1 refuses connections immediately.
    "s3_endpoint_url": "http://127.0.0.1:1",
}

UNREACHABLE: dict[str, Any] = {
    "environment": Environment.TEST,
    "database_url": "postgresql+asyncpg://app:app@127.0.0.1:1/app",
    "valkey_url": "redis://127.0.0.1:1/0",
    **REQUIRED_SETTINGS,
}


@pytest.fixture(scope="session")
def offline_settings() -> Settings:
    """Valid settings whose dependencies are all down."""
    return Settings.model_validate(UNREACHABLE)
