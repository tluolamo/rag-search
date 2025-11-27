"""
Web Crawler

Handles web crawling: URL discovery, depth management, domain filtering.
Uses html_parser for HTML→markdown conversion.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .html_parser import html_to_markdown
from .url_utils import is_listing_page_html, is_pagination_url


@dataclass
class Page:
    """Represents a crawled page with metadata"""

    url: str
    markdown: str
    title: str | None = None
    is_listing: bool = False  # True if page should be crawled but not stored
    links_found: int = 0  # All non-anchor/mailto/js links on the page
    valid_links: int = 0  # Links passing domain/pagination filters


def normalize_for_visited(url: str) -> str:
    """Normalize URL for deduplication (remove fragment, lowercase)"""
    parsed = urlparse(url)
    return parsed._replace(fragment="").geturl().lower()


def same_domain(u1: str, u2: str) -> bool:
    """Check if two URLs are from the same domain"""
    p1, p2 = urlparse(u1), urlparse(u2)
    return (p1.scheme, p1.netloc) == (p2.scheme, p2.netloc)


def extract_links(base_url: str, html: str) -> list[str]:
    """Extract all valid links from HTML"""
    soup = BeautifulSoup(html, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        href_value = a["href"]
        if isinstance(href_value, str):
            href = href_value.strip()
        else:
            continue
        # Skip anchors, mailto, javascript
        if href.startswith(("#", "mailto:", "javascript:")):
            continue
        # Convert relative to absolute
        abs_url = urljoin(base_url, href)
        links.append(abs_url)
    return links


async def fetch(client: httpx.AsyncClient, url: str, timeout: float) -> str:
    """Fetch HTML content from URL"""
    r = await client.get(url, timeout=timeout)
    r.raise_for_status()
    return r.text


def _filter_valid_links(all_links: list[str], start_url: str, *, restrict_same_domain: bool) -> int:
    """Count valid links based on domain and pagination filters."""
    valid = 0
    for link in all_links:
        if restrict_same_domain and not same_domain(start_url, link):
            continue
        if is_pagination_url(link):
            continue
        valid += 1
    return valid


def _add_links_to_queue(
    queue: deque,
    url: str,
    html: str,
    start_url: str,
    *,
    restrict_same_domain: bool,
    visited: set[str],
    depth: int,
) -> None:
    """Add valid links to crawl queue."""
    for link in extract_links(url, html):
        if restrict_same_domain and not same_domain(start_url, link):
            continue
        if is_pagination_url(link):
            continue
        if normalize_for_visited(link) not in visited:
            queue.append((link, depth + 1))


async def _process_page(
    client: httpx.AsyncClient,
    url: str,
    timeout: float,
    start_url: str,
    *,
    restrict_same_domain: bool,
) -> Page | None:
    """Process a single page: fetch, convert, and extract metadata."""
    try:
        html = await fetch(client, url, timeout)
    except Exception:
        return None

    md, title = html_to_markdown(html)
    is_listing = is_listing_page_html(html, url)

    all_links = extract_links(url, html)
    links_found = len(all_links)
    valid = _filter_valid_links(all_links, start_url, restrict_same_domain=restrict_same_domain)

    return Page(
        url=url,
        markdown=md,
        title=title,
        is_listing=is_listing,
        links_found=links_found,
        valid_links=valid,
    )


async def _crawl_url(
    client: httpx.AsyncClient,
    url: str,
    depth: int,
    timeout: float,
    start_url: str,
    max_depth: int,
    queue: deque,
    visited: set[str],
    *,
    restrict_same_domain: bool,
) -> Page | None:
    """Crawl a single URL and add its links to queue. Returns Page if successful."""
    visit_key = normalize_for_visited(url)
    if visit_key in visited or is_pagination_url(url):
        return None

    visited.add(visit_key)

    page = await _process_page(client, url, timeout, start_url, restrict_same_domain=restrict_same_domain)
    if page is None:
        return None

    # Add links to queue if not at max depth
    if depth < max_depth:
        html = await fetch(client, url, timeout)
        _add_links_to_queue(
            queue,
            url,
            html,
            start_url,
            restrict_same_domain=restrict_same_domain,
            visited=visited,
            depth=depth,
        )

    return page


async def crawl(
    start_url: str,
    max_depth: int,
    max_pages: int,
    *,
    restrict_same_domain: bool = True,
    timeout: float = 10.0,
) -> list[Page]:
    """
    Crawl a website starting from start_url.

    Args:
        start_url: URL to start crawling from
        max_depth: Maximum depth to crawl (0 = only start page)
        max_pages: Maximum number of pages to crawl
        restrict_same_domain: Only crawl pages on same domain
        timeout: HTTP request timeout in seconds

    Returns:
        List of Page objects with markdown content and metadata
    """
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque([(start_url, 0)])
    pages: list[Page] = []

    async with httpx.AsyncClient(follow_redirects=True) as client:
        while queue and len(pages) < max_pages:
            url, depth = queue.popleft()
            page = await _crawl_url(
                client,
                url,
                depth,
                timeout,
                start_url,
                max_depth,
                queue,
                visited,
                restrict_same_domain=restrict_same_domain,
            )
            if page:
                pages.append(page)

    return pages
