"""Crawl tracking and deduplication."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from .db import get_session

if TYPE_CHECKING:
    from .crawler import Page


def check_already_crawled(agent_id: str, url: str) -> bool:
    """Check if URL was already crawled for this agent."""
    db = get_session()
    result = db.execute(
        "SELECT 1 FROM crawl_log WHERE agent_id = ? AND url = ? LIMIT 1",
        (agent_id, url),
    ).fetchone()
    return result is not None


def filter_already_crawled_pages(agent_id: str, pages: list["Page"], *, force: bool) -> tuple[list["Page"], set[str]]:
    """Filter out already-crawled pages unless force=True."""
    if force:
        return pages, set()

    already_crawled = set()
    new_pages = []
    for page in pages:
        if check_already_crawled(agent_id, page.url):
            already_crawled.add(page.url)
        else:
            new_pages.append(page)
    return new_pages, already_crawled


def record_crawl_log(
    agent_id: str,
    url: str,
    status: str,
    doc_count: int,
    chunk_count: int,
    error_msg: str | None = None,
) -> None:
    """Record crawl attempt in database."""
    db = get_session()
    db.execute(
        """
        INSERT INTO crawl_log (agent_id, url, status, doc_count, chunk_count, error_msg, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            agent_id,
            url,
            status,
            doc_count,
            chunk_count,
            error_msg,
            datetime.now(UTC).isoformat(),
        ),
    )
    db.commit()


def record_page_stats(db: Any, pages_to_process: list["Page"], agent_id: str, per_doc: dict[str, Any]) -> None:
    """Record per-page statistics in database."""
    for page in pages_to_process:
        stats = per_doc.get(page.url, {})
        db.execute(
            """
            INSERT INTO page_stats (agent_id, url, doc_count, chunk_count, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                agent_id,
                page.url,
                stats.get("doc_count", 0),
                stats.get("chunk_count", 0),
                datetime.now(UTC).isoformat(),
            ),
        )
    db.commit()


def get_crawl_history(limit: int = 200) -> list[dict[str, Any]]:
    """Get recent crawl history."""
    db = get_session()
    rows = db.execute(
        """
        SELECT agent_id, url, status, doc_count, chunk_count, error_msg, timestamp
        FROM crawl_log
        ORDER BY timestamp DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        {
            "agent_id": r[0],
            "url": r[1],
            "status": r[2],
            "doc_count": r[3],
            "chunk_count": r[4],
            "error_msg": r[5],
            "timestamp": r[6],
        }
        for r in rows
    ]
