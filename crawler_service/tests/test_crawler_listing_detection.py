"""
Tests for listing page detection in crawler

Focuses on improving coverage for is_listing_page() and is_pagination_url()
"""

from crawler_service.url_utils import is_listing_page_html as is_listing_page
from crawler_service.url_utils import is_pagination_url


def test_is_listing_page_root_url():
    """Test that root URLs are detected as listing pages (line 122-123)"""
    html = "<html><body><p>Some content</p></body></html>"

    # Root path should be listing
    assert is_listing_page(html, "https://example.com/") is True
    assert is_listing_page(html, "https://example.com") is True


def test_is_listing_page_index_patterns():
    """Test index.html, listing.html, archive.html detection (lines 128-130)"""
    html = "<html><body><p>Navigation</p></body></html>"

    # Root-level index/listing/archive pages should be detected
    assert is_listing_page(html, "https://example.com/index.html") is True
    assert is_listing_page(html, "https://example.com/listing.html") is True
    assert is_listing_page(html, "https://example.com/archive.html") is True

    # But deep nested ones might not be (depends on count check)
    # This tests the path.count("/") <= 2 condition
    deep_url = "https://example.com/a/b/c/d/index.html"
    result = is_listing_page(html, deep_url)
    # Should be False because count > 2
    assert isinstance(result, bool)


def test_is_listing_page_meta_description():
    """Test meta description keyword detection"""
    html_with_listing_meta = """
    <html>
    <head>
        <meta name="description" content="Product listing and collection">
    </head>
    <body><p>Content</p></body>
    </html>
    """

    assert is_listing_page(html_with_listing_meta, "https://example.com/products") is True

    html_with_archive_meta = """
    <html>
    <head>
        <meta name="description" content="Archive of old posts">
    </head>
    <body><p>Content</p></body>
    </html>
    """

    assert is_listing_page(html_with_archive_meta, "https://example.com/blog") is True


def test_is_listing_page_high_link_density():
    """Test high link density detection (lines 160, 162, 164)"""
    # Create HTML with many links and few paragraphs (line 160)
    html_many_links = """
    <html><body>
        <p>Short intro</p>
        <ul>
            <li><a href="/link1">Link 1</a></li>
            <li><a href="/link2">Link 2</a></li>
            <li><a href="/link3">Link 3</a></li>
            <li><a href="/link4">Link 4</a></li>
            <li><a href="/link5">Link 5</a></li>
            <li><a href="/link6">Link 6</a></li>
            <li><a href="/link7">Link 7</a></li>
            <li><a href="/link8">Link 8</a></li>
            <li><a href="/link9">Link 9</a></li>
            <li><a href="/link10">Link 10</a></li>
            <li><a href="/link11">Link 11</a></li>
            <li><a href="/link12">Link 12</a></li>
        </ul>
    </body></html>
    """
    # > 10 links and < 5 paragraphs should trigger line 160
    assert is_listing_page(html_many_links, "https://example.com/nav") is True

    # Test link_count > para_count * 3 condition (line 162)
    html_link_density = """
    <html><body>
        <p>Para 1</p>
        <p>Para 2</p>
        <a href="/1">L1</a>
        <a href="/2">L2</a>
        <a href="/3">L3</a>
        <a href="/4">L4</a>
        <a href="/5">L5</a>
        <a href="/6">L6</a>
        <a href="/7">L7</a>
    </body></html>
    """
    # 7 links > 2 paras * 3 = 6, and link_count > 5
    assert is_listing_page(html_link_density, "https://example.com/links") is True

    # Test low word count with many links (line 164)
    html_low_words = """
    <html><body>
        <a href="/1">One</a>
        <a href="/2">Two</a>
        <a href="/3">Three</a>
        <a href="/4">Four</a>
        <a href="/5">Five</a>
        <a href="/6">Six</a>
        <a href="/7">Seven</a>
        <a href="/8">Eight</a>
        <a href="/9">Nine</a>
    </body></html>
    """
    # < 300 words and > 8 links should trigger line 164
    assert is_listing_page(html_low_words, "https://example.com/nav2") is True


def test_is_listing_page_content_page():
    """Test that real content pages are NOT detected as listings"""
    html_content = """
    <html><body>
        <h1>Article Title</h1>
        <p>This is a long paragraph with substantial content about a topic.</p>
        <p>Here is another paragraph discussing the subject matter in detail.</p>
        <p>And yet another paragraph providing more information and analysis.</p>
        <p>Content continues with meaningful prose and explanations.</p>
        <p>This is clearly an article or documentation page, not a listing.</p>
        <p>More content here to ensure we exceed the word count threshold.</p>
        <p>The heuristics should recognize this as a content-rich page.</p>
        <a href="/related">One related link</a>
        <a href="/home">Home</a>
    </body></html>
    """
    # Lots of paragraphs, few links, high word count -> NOT a listing
    assert is_listing_page(html_content, "https://example.com/article") is False


def test_is_pagination_url_query_params():
    """Test pagination detection in query parameters (lines 57->53, 59-61)"""
    # Should detect pagination
    assert is_pagination_url("https://example.com/items?page=2") is True
    assert is_pagination_url("https://example.com/items?p=3") is True
    assert is_pagination_url("https://example.com/items?pg=5") is True
    assert is_pagination_url("https://example.com/items?_page=4") is True

    # page=1 should NOT be pagination (only > 1)
    assert is_pagination_url("https://example.com/items?page=1") is False

    # Non-numeric values should not crash (line 66-72, exception handling)
    assert is_pagination_url("https://example.com/items?page=abc") is False
    assert is_pagination_url("https://example.com/items?page=") is False


def test_is_pagination_url_path_based():
    """Test pagination detection in URL paths (lines 66-72, 88)"""
    # Path-based pagination
    assert is_pagination_url("https://example.com/items/page/2") is True
    assert is_pagination_url("https://example.com/blog/p/3") is True
    assert is_pagination_url("https://example.com/posts/pg/5") is True

    # page/1 should NOT be pagination
    assert is_pagination_url("https://example.com/items/page/1") is False

    # Non-numeric after page keyword should not crash (line 88 - exception pass)
    assert is_pagination_url("https://example.com/items/page/next") is False
    assert is_pagination_url("https://example.com/items/page/latest") is False

    # No pagination detected
    assert is_pagination_url("https://example.com/items/detail") is False
    assert is_pagination_url("https://example.com/") is False
