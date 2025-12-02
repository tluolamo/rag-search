"""
Tests for URL utilities module

Covers normalize_url, is_pagination_url, is_listing_page, and _is_listing_url_path functions
"""

from crawler_service.url_utils import (
    _is_listing_url_path,
    is_listing_page,
    is_listing_page_html,
    is_pagination_url,
    normalize_url,
)


def test_comprehensive_url_utils():
    """Single comprehensive test to maximize coverage of url_utils.py"""

    # Test normalize_url with empty URL (lines 19-20)
    assert normalize_url("") == ""
    assert normalize_url(None) is None

    # Test normalize_url with pagination params (lines 21-27)
    url_with_pagination = "https://example.com/search?page=2&category=tech&start=10"
    normalized = normalize_url(url_with_pagination)
    assert "page=" not in normalized
    assert "start=" not in normalized
    assert "category=tech" in normalized

    # Test is_pagination_url exception handling (lines 39-42)
    assert is_pagination_url("https://example.com/items?page=abc") is False
    assert is_pagination_url("https://example.com/items?page=") is False

    # Test path-based pagination exception handling (lines 52-54)
    assert is_pagination_url("https://example.com/items/page/next") is False

    # Test is_listing_page with pagination URL (lines 75-76)
    assert is_listing_page("https://example.com/items?page=2") is True

    # Test resource-center detection (lines 78-82)
    assert is_listing_page("https://example.com/resource-center?pageNum=1") is True

    # Test _is_listing_url_path with root URLs (lines 92-94)
    assert _is_listing_url_path("https://example.com/") is True
    assert _is_listing_url_path("https://example.com") is True

    # Test _is_listing_url_path with index patterns (lines 96-102)
    assert _is_listing_url_path("https://example.com/index.html") is True
    assert _is_listing_url_path("https://example.com/listing.html") is True
    assert _is_listing_url_path("https://example.com/archive.html") is True

    # Test deep nested paths (should return False due to count > 2)
    assert _is_listing_url_path("https://example.com/a/b/c/index.html") is False

    # Test non-listing paths
    assert _is_listing_url_path("https://example.com/article") is False
    assert is_listing_page("https://example.com/article") is False

    # Test HTML listing detection
    html_with_many_links = "<html><body>" + "".join(f"<a href='/{i}'>{i}</a>" for i in range(1, 12)) + "</body></html>"
    assert is_listing_page_html(html_with_many_links, "https://example.com/nav") is True

    # Test HTML content page
    html_content = "<html><body><p>Long content</p><p>More content</p><p>Even more content</p></body></html>"
    assert is_listing_page_html(html_content, "https://example.com/article") is False
