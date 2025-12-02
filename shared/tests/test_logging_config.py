"""Tests for rag_utils logging configuration."""

import logging

from rag_utils import get_logger, setup_logging


def test_get_logger_returns_logger():
    """Test that get_logger returns a logger instance."""
    logger = get_logger("test_module")
    assert isinstance(logger, logging.Logger)
    assert logger.name == "test_module"


def test_setup_logging_configures_logger():
    """Test that setup_logging configures logging correctly."""
    setup_logging(log_level="INFO", json_logs=False)
    logger = get_logger("test_setup")

    # Verify logger level is set correctly
    assert logger.level <= logging.INFO

    # Verify logger can be called without errors
    logger.info("Test message")


def test_setup_logging_with_debug_level():
    """Test that setup_logging works with DEBUG level."""
    setup_logging(log_level="DEBUG", json_logs=False)
    logger = get_logger("test_debug")

    # Verify logger level is set correctly
    assert logger.level <= logging.DEBUG

    # Verify logger can be called without errors
    logger.debug("Debug message")
