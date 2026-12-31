"""Write the OpenAPI document that the web client is generated from.

Usage: uv run python -m scripts.export_openapi
"""

import json
from pathlib import Path

from app.core.config import Environment, Settings
from app.main import create_app

OUTPUT = Path(__file__).parent.parent / "openapi.json"


def main() -> None:
    # Fixed settings, so the result does not depend on the machine. Nothing connects to these.
    settings = Settings.model_validate(
        {
            "environment": Environment.TEST,
            "app_name": "App",
            "database_url": "postgresql+asyncpg://unused@localhost/unused",
            "valkey_url": "redis://localhost",
            "web_base_url": "http://localhost",
            "email_from": "unused@example.com",
            "smtp_host": "localhost",
            "s3_endpoint_url": "http://localhost",
            "s3_bucket": "unused",
            "s3_access_key_id": "unused",
            "s3_secret_access_key": "unused",
        }
    )
    document = json.dumps(create_app(settings).openapi(), indent=2, ensure_ascii=False)
    OUTPUT.write_text(document + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
