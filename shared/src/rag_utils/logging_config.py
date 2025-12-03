"""
Shared Logging Configuration

Centralized logging setup for the entire RAG application.
Supports console output, JSON formatting, log rotation, and centralized logging.

Usage:
    from shared import setup_logging, get_logger

    # In your app startup
    setup_logging(log_level="INFO", json_logs=False)

    # In your modules
    logger = get_logger(__name__)
    logger.info("Something happened", extra={"user_id": 123})
"""

import json
import logging
import logging.config
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ClassVar


class JSONFormatter(logging.Formatter):
    """
    Custom JSON formatter for structured logging.

    Outputs logs in JSON format for easy parsing by log aggregation tools
    like Better Stack, Datadog, Elasticsearch, etc.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Add extra fields (e.g., request_id, user_id, etc.)
        if hasattr(record, "extra_fields"):
            log_data.update(record.extra_fields)

        return json.dumps(log_data)


class ColoredConsoleFormatter(logging.Formatter):
    """
    Colored console formatter for development.

    Uses ANSI color codes to make logs easier to read in the terminal.
    """

    # ANSI color codes
    COLORS: ClassVar[dict[str, str]] = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET = "\033[0m"
    BOLD = "\033[1m"

    def format(self, record: logging.LogRecord) -> str:
        """Format log record with colors."""
        # Add color to level name
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{self.BOLD}{levelname}{self.RESET}"

        # Add color to logger name
        record.name = f"{self.BOLD}{record.name}{self.RESET}"

        # Format the message
        return super().format(record)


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

    # Choose formatter based on environment
    if json_logs or os.getenv("LOG_FORMAT", "").lower() == "json":
        formatter_class: type[logging.Formatter] = JSONFormatter
        format_string: str | None = None  # Not used for JSON
    else:
        formatter_class = ColoredConsoleFormatter
        format_string = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"

    # Build logging configuration
    config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "()": formatter_class,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": "ext://sys.stdout",
            },
        },
        "root": {
            "level": log_level,
            "handlers": ["console"],
        },
        "loggers": {
            # Quiet down noisy third-party loggers
            "uvicorn": {"level": "INFO"},
            "uvicorn.access": {"level": "WARNING"},
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
            "chromadb": {"level": "WARNING"},
        },
    }

    # Add file handler if log_file specified
    if log_file or os.getenv("LOG_FILE"):
        resolved_log_file = log_file or os.getenv("LOG_FILE")
        if resolved_log_file is None:
            return
        log_path = Path(resolved_log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        config["handlers"]["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "formatter": "default",
            "filename": str(log_path),
            "maxBytes": max_bytes,
            "backupCount": backup_count,
        }
        config["root"]["handlers"].append("file")

    # If format_string provided (for non-JSON), add it
    if format_string and not json_logs:
        config["formatters"]["default"]["format"] = format_string
        config["formatters"]["default"]["datefmt"] = "%Y-%m-%d %H:%M:%S"

    # Apply configuration
    logging.config.dictConfig(config)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a module.

    Args:
        name: Logger name (typically __name__ of the module)

    Returns:
        Configured logger instance

    Example:
        logger = get_logger(__name__)
        logger.info("Processing started", extra={"request_id": "123"})
    """
    return logging.getLogger(name)


# Convenience function for adding extra context to logs
class LogContext:
    """
    Context manager for adding temporary context to logs.

    Example:
        with LogContext(request_id="abc123"):
            logger.info("Processing request")  # Will include request_id
    """

    def __init__(self, **kwargs):
        self.context = kwargs
        self.old_factory = None

    def __enter__(self):
        self.old_factory = logging.getLogRecordFactory()

        def record_factory(*args, **kwargs):
            record = self.old_factory(*args, **kwargs)
            if not hasattr(record, "extra_fields"):
                record.extra_fields = {}
            record.extra_fields.update(self.context)
            return record

        logging.setLogRecordFactory(record_factory)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        logging.setLogRecordFactory(self.old_factory)


# Initialize logging on module import with sensible defaults
# Can be overridden by calling setup_logging() explicitly
if not logging.getLogger().handlers:
    setup_logging()
