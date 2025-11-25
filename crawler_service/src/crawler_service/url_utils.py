"""
URL utilities for crawler.

Shared functions for URL normalization and listing page detection.
"""

import re
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup


def normalize_url(url: str) -> str:
    """Normalize URL for deduplication, stripping common pagination params."""
    if not url:
        return url
    parsed = urlparse(url)
    # Remove common pagination/query params for deduplication
    query = parse_qs(parsed.query)
    query = {k: v for k, v in query.items() if not re.match(r"^(page|_page|p|start|offset)$", k, re.IGNORECASE)}
    new_query = urlencode(query, doseq=True)
    normalized = parsed._replace(query=new_query)
    return urlunparse(normalized)


def is_pagination_url(url: str) -> bool:
    """Detect obvious pagination/listing pages to skip (e.g., ?page=2 or /page/3)."""
    parsed = urlparse(url)
    if _has_pagination_query_param(parsed):
        return True
    return _has_pagination_path_segment(parsed)


def _has_pagination_query_param(parsed) -> bool:
    """Check if URL has pagination query parameters."""
    params = parse_qs(parsed.query)
    for key in ("page", "p", "pg", "_page"):
        if key in params:
            try:
                val = int(params[key][0]) if params[key] else 1
                if val > 1:
                    return True
            except Exception:
                pass
    return False


def _has_pagination_path_segment(parsed) -> bool:
    """Check if URL has pagination path segments like /page/2."""
    segments = [seg for seg in parsed.path.split("/") if seg]
    for i, seg in enumerate(segments):
        if seg in ("page", "p", "pg") and i + 1 < len(segments):
            try:
                val = int(segments[i + 1])
                if val > 1:
                    return True
            except Exception:
                pass
    return False


def is_listing_page(url: str) -> bool:
    """Enhanced listing page detection.

    Args:
        url: Page URL

    Returns:
        True if page appears to be a listing/index page
    """
    # 1) Fast URL-based pagination detection
    if is_pagination_url(url):
        return True

    # 1b) Explicit resource-center listing page detection by query param
    parsed = urlparse(url)
    if parsed.path.startswith("/resource-center"):
        params = parse_qs(parsed.query)
        for key in params:
            if re.search(r"page", key, re.IGNORECASE):
                return True

    # 2) Simple URL path heuristic (no LLM)
    return _is_listing_url_path(url)


def _has_listing_meta_description(soup) -> bool:
    """Check if meta description indicates a listing page."""
    meta_desc = soup.find("meta", attrs={"name": "description"})
    if meta_desc and meta_desc.get("content"):
        desc = meta_desc["content"].lower()
        return any(kw in desc for kw in ["listing", "collection", "archive", "directory"])
    return False


def _is_meaningful_link(link) -> bool:
    """Check if link is meaningful (not anchor/mailto/javascript)."""
    href = link["href"].strip()
    return not href.startswith(("#", "mailto:", "javascript:"))


def _check_listing_heuristics(link_count: int, para_count: int, body_word_count: int) -> bool:
    """Apply heuristics to determine if page is a listing."""
    if link_count > 10 and para_count < 5:
        return True
    if link_count > para_count * 3 and link_count > 5:
        return True
    return body_word_count < 300 and link_count > 8


def is_listing_page_html(html: str, url: str) -> bool:
    """Detect if HTML page is primarily a listing/navigation page vs content page.

    Heuristics:
    - High link density (many links relative to text content)
    - Low paragraph count (mostly lists, few prose blocks)
    - URL patterns like /index.html, /listing.html at root or with pagination params
    - Meta description contains "listing", "collection", "archive"

    Returns True if page should be crawled for links but not stored in vector DB.
    """
    if _is_listing_url_path(url):
        return True

    soup = BeautifulSoup(html, "html.parser")
    if _has_listing_meta_description(soup):
        return True

    body = soup.body or soup
    paragraphs = body.find_all("p")
    links = body.find_all("a", href=True)
    meaningful_links = [a for a in links if _is_meaningful_link(a)]

    link_count = len(meaningful_links)
    para_count = len(paragraphs)
    body_text = body.get_text(" ", strip=True)
    body_word_count = len(body_text.split()) if body_text else 0

    return _check_listing_heuristics(link_count, para_count, body_word_count)


def _is_listing_url_path(url: str) -> bool:
    """Simple URL path-based listing detection."""
    parsed = urlparse(url)
    path_lower = parsed.path.lower()

    # Root URL (just /) or root-level index/listing pages
    if path_lower in ("/", ""):
        return True

    # Cloudflare email protection pages
    if "/cdn-cgi/l/email-protection" in path_lower:
        return True

    return (
        any(pattern in path_lower for pattern in ["/index.html", "/listing.html", "/archive.html"])
        and path_lower.count("/") <= 2
    )  # / or /index.html or /dir/index.html
