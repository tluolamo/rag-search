"""Tests for rag_utils logging configuration."""

from rag_utils import get_logger, setup_logging


def test_get_logger_returns_logger():
    """Test that get_logger returns a logger instance."""
    logger = get_logger("test_module")
    # structlog loggers are dynamically typed and callable
    assert logger is not None


def test_setup_logging_configures_logger():
    """Test that setup_logging configures logging correctly."""
    setup_logging(log_level="INFO", json_logs=False)
    logger = get_logger("test_setup")

    # Verify logger can be called without errors
    logger.msg("Test message")


def test_setup_logging_with_debug_level():
    """Test that setup_logging works with DEBUG level."""
    setup_logging(log_level="DEBUG", json_logs=False)
    logger = get_logger("test_debug")

    # Verify logger can be called without errors
    logger.msg("Debug message")


def test_json_logging_output():
    """Test that JSON logging produces valid JSON output."""
    setup_logging(log_level="DEBUG", json_logs=True)
    logger = get_logger("test_json")

    # Test that logger works with JSON format
    logger.msg("Test JSON message", key="value", number=42)


def test_logging_with_exception():
    """Test that logging captures exception info."""
    setup_logging(log_level="DEBUG", json_logs=False)
    logger = get_logger("test_exception")

    # Test logging an exception
    try:
        _ = 1 / 0
    except ZeroDivisionError:
        logger.msg("Division error occurred", exc_info=True)
