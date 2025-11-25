"""HTTP fetching utilities."""

import httpx

from .config import get_settings

MAX_RESPONSE_SIZE = 50 * 1024 * 1024


class ContentTooLargeError(Exception):
    """Raised when content exceeds size limit."""

    def __init__(self, size: int, limit: int):
        super().__init__(f"Content size {size} exceeds limit {limit}")
        self.size = size
        self.limit = limit


async def fetch_text(url: str, timeout: float) -> str:
    """Download text with size limit and redirects allowed."""
    settings = get_settings()
    async with (
        httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client,
        client.stream("GET", url) as r,
    ):
        r.raise_for_status()
        _check_content_length_header(r, settings.MAX_DOWNLOAD_SIZE_BYTES)
        content = await _get_response_content(r)
        return content.decode("utf-8", errors="replace")


def _check_content_length_header(r, max_bytes: int):
    """Check Content-Length header if present."""
    content_length = r.headers.get("content-length")
    if content_length and int(content_length) > max_bytes:
        raise ContentTooLargeError(int(content_length), max_bytes)


async def _get_response_content(r) -> bytes:
    """Stream response content with size limit."""
    chunks = []
    total = 0
    async for chunk in r.aiter_bytes():
        total += len(chunk)
        if total > MAX_RESPONSE_SIZE:
            raise ContentTooLargeError(total, MAX_RESPONSE_SIZE)
        chunks.append(chunk)
    return b"".join(chunks)
