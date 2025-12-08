"""
Centralized logging configuration using structlog.

Usage:
    from rag_utils import get_logger, setup_logging

    # In your app startup
    setup_logging(log_level="INFO", json_logs=False)

    # In your modules
    logger = get_logger(__name__)
    logger.info("Something happened", key="value")
"""

import logging
import logging.config
import os
import sys
from typing import Any

import structlog


def setup_logging(
    log_level: str = "INFO",
    *,
    json_logs: bool = False,
    log_file: str | None = None,
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
) -> None:
    """
    Configure logging for the application.

    Args:
        log_level: Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_logs: If True, use JSON formatter; otherwise use colored console
        log_file: Optional file path for logging to file with rotation
        max_bytes: Maximum size of log file before rotation (default 10MB)
        backup_count: Number of backup log files to keep (default 5)
    """
    # Get log level from environment variable, fallback to parameter
    log_level = os.getenv("LOG_LEVEL", log_level).upper()

    # Determine output format
    use_json = json_logs or os.getenv("LOG_FORMAT", "").lower() == "json"

    # Configure standard library logging first (for third-party loggers)
    logging_config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "plain": {
                "format": "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "plain",
                "stream": "ext://sys.stdout",
            },
        },
        "root": {
            "level": log_level,
            "handlers": ["console"],
        },
        "loggers": {
            # Quiet down noisy third-party loggers
            "uvicorn": {"level": "INFO", "propagate": True},
            "uvicorn.access": {"level": "WARNING", "propagate": True},
            "httpx": {"level": "WARNING", "propagate": True},
            "httpcore": {"level": "WARNING", "propagate": True},
            "chromadb": {"level": "WARNING", "propagate": True},
        },
    }

    # Add file handler if specified
    if log_file or os.getenv("LOG_FILE"):
        resolved_log_file = log_file or os.getenv("LOG_FILE")
        if resolved_log_file:
            logging_config["handlers"]["file"] = {
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "plain",
                "filename": resolved_log_file,
                "maxBytes": max_bytes,
                "backupCount": backup_count,
            }
            logging_config["root"]["handlers"].append("file")

    # Apply standard library config
    logging.config.dictConfig(logging_config)

    # Configure structlog
    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
    ]

    if use_json:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.extend(
            [
                structlog.dev.ConsoleRenderer(colors=True),
            ]
        )

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(log_level)),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    """
    Get a logger instance for a module.

    Args:
        name: Logger name (typically __name__ of the module)

    Returns:
        Configured structlog logger instance

    Example:
        logger = get_logger(__name__)
        logger.msg("Processing started", request_id="123")
    """
    return structlog.get_logger(name)


# Initialize logging on module import with sensible defaults
if not logging.getLogger().handlers:
    setup_logging()
