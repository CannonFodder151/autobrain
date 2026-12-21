"""Structured logging setup."""

import logging
import sys

import structlog

from app.core.config import settings


class _RedactHistoryPackToken(logging.Filter):
    """AUT-1666: redact share tokens from uvicorn access log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                "/api/v1/history-packs/[REDACTED]"
                if isinstance(arg, str) and arg.startswith("/api/v1/history-packs/")
                else arg
                for arg in record.args
            )
        return True

def setup_logging() -> None:
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=settings.LOG_LEVEL.upper(),
    )
    logging.getLogger("uvicorn.access").addFilter(_RedactHistoryPackToken())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(settings.LOG_LEVEL.upper())
        ),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "autobrain") -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
