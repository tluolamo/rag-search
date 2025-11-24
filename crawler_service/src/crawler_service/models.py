"""
Crawler service ORM models
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base

from . import db

Base = declarative_base()


class CrawlLog(Base):  # type: ignore[misc, valid-type]
    __tablename__ = "crawl_logs"
    __table_args__ = (UniqueConstraint("agent_id", "url", name="uq_agent_url"),)

    id = Column(String, primary_key=True)
    agent_id = Column(String, index=True, nullable=False)
    agent_name = Column(String, nullable=True)
    url = Column(String, index=True, nullable=False)
    status = Column(String, default="done")  # done|error
    title = Column(String, nullable=True)
    http_status = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    pages = Column(Integer, nullable=True)  # for root crawl entries
    chunks = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    finished_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


class CrawlPageStat(Base):  # type: ignore[misc, valid-type]
    __tablename__ = "crawl_page_stats"
    __table_args__ = (UniqueConstraint("agent_id", "url", name="uq_stat_agent_url"),)

    id = Column(String, primary_key=True)
    agent_id = Column(String, index=True, nullable=False)
    agent_name = Column(String, nullable=True)
    url = Column(String, index=True, nullable=False)
    title = Column(String, nullable=True)
    is_listing = Column(Boolean, default=False)
    links_found = Column(Integer, nullable=True)
    valid_links = Column(Integer, nullable=True)
    chunks_total = Column(Integer, nullable=True)
    chunks_stored = Column(Integer, nullable=True)
    chunk_len_min = Column(Integer, nullable=True)
    chunk_len_max = Column(Integer, nullable=True)
    finished_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


def init_db() -> None:
    """Initialize database and create tables if needed"""
    db.init_db()
    Base.metadata.create_all(bind=db.get_engine())


__all__ = ["Base", "CrawlLog", "CrawlPageStat", "init_db"]
