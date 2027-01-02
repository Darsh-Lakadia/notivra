"""Unexpected errors to GlitchTip or Sentry, when SENTRY_DSN is set.

Nothing personal is sent: no user details, cookies, request bodies, query strings, local
variables or query parameters. Headers are sent, except the usual sensitive ones.
"""

import sentry_sdk

from app.core.config import Settings


def configure_error_reporting(settings: Settings, process: str) -> None:
    if settings.sentry_dsn is None:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.environment.value,
        release=settings.release or None,
        server_name=process,
        max_request_body_size="never",
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
    )
