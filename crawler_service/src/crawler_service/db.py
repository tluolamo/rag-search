"""
Database setup for the crawler service (SQLAlchemy engine and session).
"""

from __future__ import annotations

from typing import Any, TypedDict

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import get_settings


class _DbState(TypedDict):
    """Database state (private to this module)."""

    engine: Any | None
    session_local: Any | None
    initialized: bool


# Module-level state container (using TypedDict for type safety, dict mutation to avoid global keyword)
_db_state: _DbState = {
    "engine": None,
    "session_local": None,
    "initialized": False,
}


def init_db(database_url: str | None = None, *, echo: bool = False, connect_args: dict | None = None):
    """
    Initialize database engine and session factory.

    Must be called before using get_session().
    Safe to call multiple times (subsequent calls are no-ops).

    Args:
        database_url: Override DATABASE_URL from settings
        echo: Enable SQL echo logging
        connect_args: Additional connection arguments for create_engine
    """
    if _db_state["initialized"]:
        return

    settings = get_settings()
    db_url = database_url or settings.DATABASE_URL

    _db_state["engine"] = create_engine(db_url, connect_args=connect_args or {}, echo=echo)
    _db_state["session_local"] = sessionmaker(autocommit=False, autoflush=False, bind=_db_state["engine"])

    _db_state["initialized"] = True


def get_session():
    """
    Get a database session.
    Ensures DB is initialized first.

    Returns:
        SQLAlchemy session
    """
    init_db()
    return _db_state["session_local"]()


def get_engine():
    """
    Get the database engine.
    Ensures DB is initialized first.

    Returns:
        SQLAlchemy engine
    """
    init_db()
    return _db_state["engine"]


__all__ = ["get_engine", "get_session", "init_db"]
