"""Structured logging. Every log line, including those from libraries, goes through structlog."""

import logging
import sys

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

REDACTED = "[redacted]"
_SENSITIVE_PARTS = ("password", "secret", "token", "cookie", "authorization", "csrf", "api_key")


def redact_sensitive(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
    """Last line of defence: hide values whose key names look like credentials."""
    for key in event_dict:
        if any(part in key.lower() for part in _SENSITIVE_PARTS):
            event_dict[key] = REDACTED
    return event_dict


def _drop_library_extras(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
    """Uvicorn attaches a second copy of each message, with terminal colour codes. Celery attaches
    the task's arguments, which include email addresses."""
    event_dict.pop("color_message", None)
    if str(event_dict.get("logger", "")).startswith("celery."):
        event_dict.pop("data", None)
    return event_dict


def configure_logging(*, level: str, json: bool) -> None:
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.ExtraAdder(),
        _drop_library_extras,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        redact_sensitive,
    ]
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # show_locals=False: local variables in a traceback can hold credentials.
    json_traceback = structlog.processors.ExceptionRenderer(
        structlog.tracebacks.ExceptionDictTransformer(show_locals=False)
    )
    render: list[Processor] = (
        [json_traceback, structlog.processors.JSONRenderer()]
        if json
        else [structlog.dev.ConsoleRenderer(exception_formatter=structlog.dev.plain_traceback)]
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *render],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # Uvicorn installs its own handlers; route them through ours. RequestContextMiddleware
    # already logs each request with more context than the access log.
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    logging.getLogger("uvicorn.access").disabled = True
