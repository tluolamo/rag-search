"""HTML ingestion logic."""

from typing import Any

from .chunker import SemanticChunker
from .config import get_settings
from .crawl_log import record_crawl_log, record_page_stats
from .crawler import Page, crawl
from .db import get_session
from .db_manager import add_chunks, create_db_context
from .markdown_parser import parse_markdown
from .models import CrawlLog


def check_already_crawled(agent_id: str, url: str) -> bool:
    """Check if URL has already been crawled for this agent."""
    db = get_session()
    try:
        existing = db.query(CrawlLog).filter(CrawlLog.agent_id == agent_id, CrawlLog.url == url).first()
        return existing is not None
    finally:
        db.close()


def filter_already_crawled_pages(agent_id: str, pages: list[Page], *, force: bool) -> tuple[list[Page], set[str]]:
    """Filter out pages already crawled and deduplicate URLs."""
    if force:
        already = set()
    else:
        db = get_session()
        try:
            urls = [p.url for p in pages]
            existing_rows = db.query(CrawlLog).filter(CrawlLog.agent_id == agent_id, CrawlLog.url.in_(urls)).all()
            already = {row.url for row in existing_rows}
        finally:
            db.close()

    pages_to_process: list[Page] = []
    _seen_urls = set()
    for p in pages:
        if p.url in already or p.url in _seen_urls:
            continue
        _seen_urls.add(p.url)
        pages_to_process.append(p)

    return pages_to_process, already


def process_pages_to_chunks(
    content_pages: list[Page], agent_id: str, embedding_model: str | None
) -> tuple[list[dict], dict, dict]:
    """Parse pages to markdown and create chunks."""
    chunker = SemanticChunker()
    db_ctx = create_db_context(agent_id, embedding_model=embedding_model)

    all_chunks = []
    page_chunk_map = {}
    for p in content_pages:
        base_metadata = {"source_url": p.url, "title": p.title or ""}
        markdown_doc = parse_markdown(p.markdown)
        chunks = chunker.chunk_document(markdown_doc, base_metadata=base_metadata)
        all_chunks.extend(chunks)

        page_chunk_map[p.url] = {
            "total_chunks": len(chunks),
            "stored_chunks": len(chunks),
            "min_chunk_size": min(len(ch["text"]) for ch in chunks) if chunks else None,
            "max_chunk_size": max(len(ch["text"]) for ch in chunks) if chunks else None,
        }

    return all_chunks, page_chunk_map, db_ctx


async def ingest_html_url(
    agent_id: str,
    url: str,
    max_depth: int,
    *,
    same_domain: bool,
    max_pages: int,
    force: bool = False,
    embedding_model: str | None = None,
) -> dict[str, Any]:
    """Ingest HTML pages from URL."""
    settings = get_settings()

    # Dedup root URL
    if not force and check_already_crawled(agent_id, url):
        return {"skipped": True, "reason": "already crawled", "url": url}

    # Crawl pages
    pages: list[Page] = await crawl(
        start_url=url,
        max_depth=max_depth,
        max_pages=max_pages,
        restrict_same_domain=same_domain,
        timeout=settings.REQUEST_TIMEOUT,
    )

    # Filter and deduplicate pages
    pages_to_process, already = filter_already_crawled_pages(agent_id, pages, force=force)

    # Separate listing pages from content pages
    content_pages = [p for p in pages_to_process if not p.is_listing]

    # Process pages to chunks
    all_chunks, page_chunk_map, db_ctx = process_pages_to_chunks(content_pages, agent_id, embedding_model)

    # Store chunks in vector DB
    res = await add_chunks(db_ctx, all_chunks)

    # Record crawl logs and stats
    db = get_session()
    try:
        for p in pages_to_process:
            record_crawl_log(db, agent_id, p.url, p.title or "", 200, 1, None)

        record_page_stats(db, pages_to_process, agent_id, page_chunk_map)
        db.commit()
    finally:
        db.close()

    res.update(
        {
            "processed_pages": len(pages_to_process),
            "skipped_pages": len(already),
            "content_pages": len(content_pages),
            "listing_pages": len([p for p in pages_to_process if p.is_listing]),
        }
    )
    return res
