"""
Database Models

SQLAlchemy ORM models for the RAG system.
Pydantic schemas have been moved to backend/schemas/.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from sqlalchemy import JSON, Column, DateTime, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import get_settings

# Ensure parent is on path for imports
_parent = str(Path(__file__).parent.parent)
if _parent not in sys.path:
    sys.path.insert(0, _parent)


# ============================================================================
# Custom Exceptions
# ============================================================================


class DatabaseNotInitializedError(RuntimeError):
    """Raised when database operations are attempted before initialization."""

    def __init__(self):
        super().__init__("Database not initialized. Call init_db() first.")


# ============================================================================
# SQLAlchemy Setup (Lazy Initialization)
# ============================================================================

Base = declarative_base()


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


def init_db(database_url: str | None = None, *, echo: bool = False):
    """
    Initialize database engine and session factory.

    Must be called before using get_session() or get_db().
    Safe to call multiple times (subsequent calls are no-ops).

    Args:
        database_url: Override DATABASE_URL from settings
        echo: Enable SQL echo logging
    """
    if _db_state["initialized"]:
        return

    settings = get_settings()
    db_url = database_url or settings.DATABASE_URL

    # If using SQLite, ensure parent directory of the DB file exists
    if db_url.startswith("sqlite:///"):
        try:
            db_path_str = db_url.replace("sqlite:///", "")
            db_path = Path(db_path_str)
            db_path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            # Best-effort; engine creation may still succeed if path exists
            pass

    # Create SQLAlchemy engine; only pass SQLite-specific connect args when using SQLite
    connect_args = {}
    if db_url.startswith("sqlite:///"):
        connect_args = {"check_same_thread": False}

    _db_state["engine"] = create_engine(
        db_url,
        connect_args=connect_args,
        echo=echo or settings.DATABASE_ECHO,
    )
    _db_state["session_local"] = sessionmaker(autocommit=False, autoflush=False, bind=_db_state["engine"])

    # Create tables
    Base.metadata.create_all(bind=_db_state["engine"])

    _db_state["initialized"] = True


def get_session():
    """
    Get a database session.
    Raises error if DB not initialized.

    Returns:
        SQLAlchemy session
    """
    if not _db_state["initialized"]:
        raise DatabaseNotInitializedError
    return _db_state["session_local"]()


# ============================================================================
# SQLAlchemy ORM Models
# ============================================================================


class ImageDB(Base):  # type: ignore[misc, valid-type]
    """Image database model"""

    __tablename__ = "images"
    id = Column(String, primary_key=True, index=True)
    url = Column(String, index=True)
    alt_text = Column(Text)
    status = Column(String, default="active")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class VideoDB(Base):  # type: ignore[misc, valid-type]
    """Video database model"""

    __tablename__ = "videos"
    id = Column(String, primary_key=True, index=True)
    url = Column(String, index=True)
    alt_text = Column(Text)
    status = Column(String, default="active")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class AgentDB(Base):  # type: ignore[misc, valid-type]
    """Agent database model"""

    __tablename__ = "agents"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(Text)
    source_url = Column(String)
    config = Column(JSON)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class ConversationDB(Base):  # type: ignore[misc, valid-type]
    """Conversation database model"""

    __tablename__ = "conversations"

    id = Column(String, primary_key=True, index=True)
    agent_id = Column(String, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class MessageDB(Base):  # type: ignore[misc, valid-type]
    """Message database model"""

    __tablename__ = "messages"

    id = Column(String, primary_key=True, index=True)
    conversation_id = Column(String, index=True)
    role = Column(String)
    content = Column(Text)
    meta_data = Column(JSON)  # Renamed from 'metadata' (reserved word)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class ConversationSummaryDB(Base):  # type: ignore[misc, valid-type]
    """
    Conversation summary checkpoint model.

    Stores LLM-generated summaries of conversation history to avoid fetching
    thousands of old messages. Each summary is a checkpoint that replaces
    all messages created before summary_until_timestamp.

    Query pattern:
    1. Get latest summary for conversation
    2. Fetch only messages created AFTER summary_until_timestamp
    3. Combine: [summary] + recent_messages
    """

    __tablename__ = "conversation_summaries"

    id = Column(String, primary_key=True, index=True)
    conversation_id = Column(String, index=True)
    summary_content = Column(Text)  # LLM-generated summary
    summary_until_timestamp = Column(DateTime(timezone=True))  # Summary covers messages up to this time
    message_count = Column(String)  # Number of messages summarized (for debugging)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


# ============================================================================
# Database Dependency
# ============================================================================
# Note: Pydantic schemas have been moved to backend/schemas/
# Import from backend.schemas instead


def get_db():
    """FastAPI dependency for database sessions"""
    if not _db_state["initialized"]:
        raise DatabaseNotInitializedError
    db = _db_state["session_local"]()
    try:
        yield db
    finally:
        db.close()
