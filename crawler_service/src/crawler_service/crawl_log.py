"""Crawl logging utilities."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert

from .crawler import Page
from .db import get_engine
from .models import CrawlLog, CrawlPageStat

AGENT_NAME_MAP: dict[str, str] = {}


def record_crawl_log(db, agent_id: str, url: str, title: str, http_status: int, pages: int, chunks: int | None) -> None:
    """Record crawl log entry (idempotent per agent_id, url)."""
    values = {
        "id": str(uuid.uuid4()),
        "agent_id": agent_id,
        "agent_name": AGENT_NAME_MAP.get(agent_id),
        "url": url,
        "status": "done",
        "title": title,
        "http_status": http_status,
        "pages": pages,
        "chunks": chunks,
        "finished_at": datetime.now(UTC),
    }

    try:
        if get_engine().dialect.name == "postgresql":
            stmt = pg_insert(CrawlLog).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[
                    CrawlLog.__table__.c.agent_id,
                    CrawlLog.__table__.c.url,
                ],
                set_={
                    "status": "done",
                    "title": values["title"],
                    "http_status": values["http_status"],
                    "pages": values["pages"],
                    "chunks": values["chunks"],
                    "finished_at": values["finished_at"],
                },
            )
            db.execute(stmt)
        else:
            try:
                db.add(CrawlLog(**values))
                db.flush()
            except Exception:
                db.rollback()
    finally:
        db.commit()


def record_page_stats(db, pages_to_process: list[Page], agent_id: str, per_doc: dict) -> None:
    """Record page statistics in database."""
    for p in pages_to_process:
        stats = per_doc.get(p.url, {}) if not p.is_listing else {}
        svalues = {
            "id": str(uuid.uuid4()),
            "agent_id": agent_id,
            "agent_name": AGENT_NAME_MAP.get(agent_id),
            "url": p.url,
            "title": p.title,
            "is_listing": bool(p.is_listing),
            "links_found": int(p.links_found or 0),
            "valid_links": int(p.valid_links or 0),
            "chunks_total": stats.get("total_chunks"),
            "chunks_stored": stats.get("stored_chunks"),
            "chunk_len_min": stats.get("min_chunk_size"),
            "chunk_len_max": stats.get("max_chunk_size"),
            "finished_at": datetime.now(UTC),
        }

        if get_engine().dialect.name == "postgresql":
            sstmt = pg_insert(CrawlPageStat).values(**svalues)
            sstmt = sstmt.on_conflict_do_update(
                index_elements=[
                    CrawlPageStat.__table__.c.agent_id,
                    CrawlPageStat.__table__.c.url,
                ],
                set_={
                    "title": svalues["title"],
                    "is_listing": svalues["is_listing"],
                    "links_found": svalues["links_found"],
                    "valid_links": svalues["valid_links"],
                    "chunks_total": svalues["chunks_total"],
                    "chunks_stored": svalues["chunks_stored"],
                    "chunk_len_min": svalues["chunk_len_min"],
                    "chunk_len_max": svalues["chunk_len_max"],
                    "finished_at": svalues["finished_at"],
                },
            )
            db.execute(sstmt)
        else:
            try:
                db.add(CrawlPageStat(**svalues))
                db.flush()
            except Exception:
                db.rollback()
