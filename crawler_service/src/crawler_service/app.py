#!/usr/bin/env python3
"""
Crawler Service API (FastAPI)
- POST /ingest : Ingest a URL (HTML crawl) into agent collection
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from .config import get_settings
from .crawl_log import AGENT_NAME_MAP
from .ingest_html import ingest_html_url
from .models import init_db
from .status_routes import get_status_html_response, get_status_json_response


class InvalidURLSchemeError(ValueError):
    """Raised when URL has invalid scheme (not http/https)."""

    def __init__(self):
        super().__init__("Only http and https URLs are allowed")


class InvalidURLFormatError(ValueError):
    """Raised when URL is missing required components."""

    def __init__(self):
        super().__init__("URL must include a hostname (e.g., http://example.com)")


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    url: str = Field(..., min_length=3, max_length=2048)
    agent_name: str | None = Field(default=None, min_length=1, max_length=100)
    embedding_model: str | None = Field(default=None, description="Embedding model to use for this agent")

    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https"):
            raise InvalidURLSchemeError
        if not parsed.netloc:
            raise InvalidURLFormatError
        return v

    def model_post_init(self, __context: Any) -> None:  # type: ignore[override]
        self.url = self.validate_url_scheme(self.url)


class IngestResponse(BaseModel):
    success: bool
    details: dict[str, Any]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()

    settings = get_settings()
    logger = logging.getLogger(__name__)
    logger.info("=" * 80)
    logger.info("Crawler Service Started")
    logger.info("=" * 80)
    logger.info(f"Service:         http://{settings.HOST}:{settings.PORT}")
    logger.info(f"Embedding Model: {settings.EMBEDDING_MODEL}")
    logger.info(f"Chroma Server:   {settings.CHROMA_SERVER_HOST}:{settings.CHROMA_SERVER_HTTP_PORT}")
    logger.info(f"Database:        {settings.DATABASE_URL.split('@')[-1] if '@' in settings.DATABASE_URL else 'local'}")
    logger.info("=" * 80)
    logger.info("")

    yield


app = FastAPI(
    title="Crawler Service",
    version="1.0.0",
    description="Web crawler and document ingestion service for RAG system",
    lifespan=lifespan,
)


async def fetch_text(url: str, timeout: float) -> str:
    """Download text with size limit and redirects allowed."""
    settings = get_settings()
    max_bytes = settings.MAX_DOWNLOAD_SIZE_BYTES
    async with httpx.AsyncClient(follow_redirects=True) as client:
        r = await client.get(url, timeout=timeout)
        r.raise_for_status()
        _check_content_length_header(r, max_bytes)
        content = await _get_response_content(r)
        if len(content) > max_bytes:
            raise HTTPException(status_code=413, detail="Download too large")
    enc = r.encoding if isinstance(getattr(r, "encoding", None), str) else "utf-8"
    if enc is None:
        enc = "utf-8"
    return content.decode(enc, errors="replace")


def _check_content_length_header(r, max_bytes: int):
    """Check if content-length header exceeds max size."""
    content_length = r.headers.get("Content-Length") or r.headers.get("content-length")
    try:
        if content_length and int(content_length) > max_bytes:
            raise HTTPException(status_code=413, detail="Download too large")
    except ValueError:
        pass


async def _get_response_content(r) -> bytes:
    """Get response content from various response types."""
    if asyncio.iscoroutinefunction(getattr(r, "aread", None)):
        return await r.aread()
    if hasattr(r, "content") and r.content is not None:
        content = r.content
    else:
        content = (getattr(r, "text", "") or "").encode("utf-8", errors="ignore")
    if not isinstance(content, (bytes, bytearray)):
        content = (getattr(r, "text", "") or "").encode("utf-8", errors="ignore")
    return content


@app.post("/ingest", response_model=IngestResponse, tags=["Ingestion"])
async def ingest(req: IngestRequest) -> IngestResponse:
    """
    Ingest URL - Crawl and process documents

    Crawls a website, processes the content, and stores document chunks
    in the vector database for the specified agent.

    **Request Body:**
    - `agent_id` (required): Agent identifier (alphanumeric, dash, underscore; 1-64 chars)
    - `url` (required): HTTP/HTTPS URL to crawl (3-2048 chars)

    **Supported Sources:**
    - **Websites**: Any HTML pages accessible via HTTP/HTTPS
      - Automatically detects listing pages (navigation) vs content pages
      - Follows links up to configured depth (default: 1 level)
      - Respects domain restrictions (default: same domain only)
      - Maximum pages per crawl: 20 (configurable via environment)

    **Processing:**
    - Converts HTML to markdown preserving structure (headings, paragraphs)
    - Performs semantic chunking based on document structure
    - Generates embeddings using SentenceTransformers
    - Stores chunks in ChromaDB vector database
    - Deduplicates: won't re-crawl same URL for same agent

    **Security:**
    - Only http:// and https:// URLs accepted
    - Download size limited to 5MB per file
    - No runtime configuration overrides (depth, pages, domain set via environment)
    - Agent ID restricted to alphanumeric characters

    **Example Request:**
    ```json
    {
        "agent_id": "docs-bot-1",
        "url": "https://docs.example.com/"
    }
    ```

    **Example Response:**
    ```json
    {
        "success": true,
        "details": {
            "processed_pages": 15,
            "skipped_pages": 0,
            "content_pages": 12,
            "listing_pages": 3,
            "total_documents": 12,
            "stored_chunks": 245,
            "per_document": {
                "https://docs.example.com/guide": {
                    "total_chunks": 18,
                    "stored_chunks": 18,
                    "min_chunk_size": 234,
                    "max_chunk_size": 1856
                }
            }
        }
    }
    ```

    **Errors:**
    - `422`: Invalid request (non-HTTP URL, invalid agent_id, missing fields)
    - `413`: Download too large (>5MB)
    - `500`: Processing error

    **Notes:**
    - Ingestion is idempotent: re-submitting same URL won't duplicate data
    - Processing is synchronous; large sites may take several seconds
    - Check `/status.json` to monitor crawl history
    - Semantic chunking preserves document structure for better retrieval
    """
    settings = get_settings()
    url = req.url
    if req.agent_name:
        AGENT_NAME_MAP[req.agent_id] = req.agent_name

    max_depth = settings.CRAWL_MAX_DEPTH
    same_domain = settings.CRAWL_SAME_DOMAIN
    max_pages = settings.CRAWL_MAX_PAGES

    details = await ingest_html_url(
        req.agent_id,
        url,
        max_depth,
        same_domain=same_domain,
        max_pages=max_pages,
        force=False,
        embedding_model=req.embedding_model,
    )

    return IngestResponse(success=True, details=details)


@app.get("/status.json", tags=["Status"])
def get_status_json(limit: int = 200) -> dict[str, Any]:
    """
    Get Status (JSON) - View crawl history

    Returns recent crawl operations with detailed statistics including page counts,
    chunk metrics, and link analysis.

    **Query Parameters:**
    - `limit` (optional): Maximum number of results to return (default: 200, max: 500)

    **Returns:**
    - `success`: Boolean indicating success
    - `data`: Array of crawl records with agent_id, url, status, chunks, etc.

    **Example Response:**
    ```json
    {
        "success": true,
        "data": [
            {
                "agent_id": "docs-bot-1",
                "url": "https://docs.example.com/guide",
                "status": "done",
                "title": "User Guide",
                "finished_at": "2025-10-22T10:35:42Z",
                "pages": 1,
                "chunks": 18,
                "is_listing": false,
                "links_found": 5,
                "valid_links": 3,
                "chunks_total": 18,
                "chunks_stored": 18,
                "chunk_len_min": 234,
                "chunk_len_max": 1856
            }
        ]
    }
    ```
    """
    return get_status_json_response(limit)


@app.get("/status", response_class=HTMLResponse, tags=["Status"])
def get_status_page(limit: int = 200) -> HTMLResponse:
    """
    Get Status (HTML) - View crawl history in browser

    Returns an HTML page displaying recent crawl operations with detailed statistics
    in a sortable table format.

    **Query Parameters:**
    - `limit` (optional): Maximum number of results to return (default: 200, max: 500)

    **Access:**
    Navigate to `http://localhost:8090/status` in a web browser
    """
    return get_status_html_response(limit)


if __name__ == "__main__":
    import uvicorn

    s = get_settings()
    uvicorn.run("crawler_service.app:app", host=s.HOST, port=s.PORT, reload=False)
