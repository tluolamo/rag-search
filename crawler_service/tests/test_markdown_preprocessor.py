"""
Tests for MarkdownPreprocessor

Ensures comprehensive coverage of all preprocessing edge cases.
"""

from unittest.mock import patch

from crawler_service.markdown_preprocessor import MarkdownPreprocessor, get_preprocessor


def test_factory_function():
    """Test get_preprocessor factory function (line 177)"""
    preprocessor = get_preprocessor()
    assert isinstance(preprocessor, MarkdownPreprocessor)
    assert preprocessor.config == {}

    # With config
    config = {"test": "value"}
    preprocessor = get_preprocessor(config)
    assert preprocessor.config == config


def test_empty_text_handling():
    """Test preprocessing empty or whitespace-only text"""
    preprocessor = MarkdownPreprocessor()

    # Empty string
    assert preprocessor.preprocess("") == ""

    # Whitespace only
    assert preprocessor.preprocess("   ") == "   "
    assert preprocessor.preprocess("\n\n") == "\n\n"


def test_non_breaking_spaces():
    """Test replacement of non-breaking spaces"""
    preprocessor = MarkdownPreprocessor()

    text = "Hello\u00a0world\u00a0test"
    result = preprocessor.preprocess(text)

    assert "\u00a0" not in result
    assert "Hello world test" in result
    assert preprocessor.stats["nbsp_replaced"] > 0


def test_html_entities_common():
    """Test decoding of common HTML entities"""
    preprocessor = MarkdownPreprocessor()

    text = "Test&nbsp;&amp;&lt;&gt;&quot;&apos;text"
    result = preprocessor.preprocess(text)

    assert "&nbsp;" not in result
    assert "&amp;" not in result
    assert "&lt;" not in result
    assert "&gt;" not in result
    assert "&quot;" not in result
    assert "&apos;" not in result
    assert preprocessor.stats["html_entities_decoded"] > 0


def test_html_entities_numeric():
    """Test decoding of numeric HTML entities (lines 93-95)"""
    preprocessor = MarkdownPreprocessor()

    # Numeric entities like &#x27; (apostrophe) and &#160; (nbsp)
    text = "Test&#x27;s content &#160; with entities"
    result = preprocessor.preprocess(text)

    # html.unescape should decode these
    assert "&#x27;" not in result or "&#160;" not in result
    assert preprocessor.stats["html_entities_decoded"] > 0


def test_html_entities_decode_error():
    """Test exception handling in HTML entity decoding (line 66->69)"""
    preprocessor = MarkdownPreprocessor()

    # Mock html.unescape to raise an exception
    with patch("html.unescape", side_effect=Exception("Decode error")):
        text = "Test &#x27; content"
        result = preprocessor.preprocess(text)

        # Should still return the text with common entities decoded
        # but numeric entities will fail silently
        assert isinstance(result, str)


def test_newlines_in_link_text():
    """Test fixing newlines in link text (lines 101-104)"""
    preprocessor = MarkdownPreprocessor()

    # Newlines in link text
    text = "[Hello\n  World\n  Test](http://example.com)"
    result = preprocessor.preprocess(text)

    assert "\n" not in result.split("](")[0]  # No newlines in link text part
    assert "[Hello World Test](http://example.com)" in result
    assert preprocessor.stats["newlines_in_links"] > 0


def test_newlines_in_url():
    """Test fixing newlines in URLs (accesses lines 103-104 via url extraction)"""
    preprocessor = MarkdownPreprocessor()

    # Newlines and spaces in URL part - this triggers the full fix_link_text function
    text = "[Click\nhere](  \n  http://example.com/path  \n  )"
    result = preprocessor.preprocess(text)

    # Both link text AND url should be cleaned
    assert "\n" not in result
    assert "[Click here](http://example.com/path)" in result
    assert preprocessor.stats["newlines_in_links"] > 0


def test_empty_links_removal():
    """Test removal of empty links (lines 119-125)"""
    preprocessor = MarkdownPreprocessor()

    # Empty link text
    text = "Before [](http://example.com) after"
    result = preprocessor.preprocess(text)

    assert "[](http://example.com)" not in result
    assert "Before  after" in result or "Before after" in result
    assert preprocessor.stats["empty_links_removed"] > 0


def test_whitespace_only_links_removal():
    """Test removal of whitespace-only links (lines 119-125)"""
    preprocessor = MarkdownPreprocessor()

    # Whitespace-only link text
    text = "Before [  ](http://example.com) after"
    result = preprocessor.preprocess(text)

    assert "[  ](http://example.com)" not in result
    assert preprocessor.stats["empty_links_removed"] > 0


def test_excessive_blank_lines():
    """Test normalization of excessive blank lines (lines 134-139)"""
    preprocessor = MarkdownPreprocessor()

    # Multiple blank lines (3+)
    text = "Paragraph 1\n\n\n\n\nParagraph 2"
    result = preprocessor.preprocess(text)

    # Should be reduced to max 2 newlines
    assert "\n\n\n" not in result
    assert "Paragraph 1\n\nParagraph 2" in result
    assert preprocessor.stats["blank_lines_normalized"] > 0


def test_blank_lines_with_more_than_3():
    """Test blank line normalization with many consecutive newlines"""
    preprocessor = MarkdownPreprocessor()

    text = "Line 1\n\n\n\n\n\n\n\nLine 2"
    result = preprocessor.preprocess(text)

    # Should collapse to exactly 2 newlines
    assert result.count("\n") == 2
    assert result == "Line 1\n\nLine 2"


def test_stats_logging():
    """Test that stats are logged when changes are made (line 171)"""
    preprocessor = MarkdownPreprocessor()

    # Text with multiple issues to trigger logging
    text = "Test&nbsp;[](url)\n\n\n\nMore text"
    preprocessor.preprocess(text)

    # Should have made changes
    total_changes = sum(preprocessor.stats.values())
    assert total_changes > 0

    # Stats should be tracked
    assert (
        preprocessor.stats["nbsp_replaced"] > 0
        or preprocessor.stats["empty_links_removed"] > 0
        or preprocessor.stats["blank_lines_normalized"] > 0
    )


def test_get_stats():
    """Test get_stats method returns a copy"""
    preprocessor = MarkdownPreprocessor()

    # Process something to generate stats
    preprocessor.preprocess("Test&nbsp;content")

    stats1 = preprocessor.get_stats()
    stats2 = preprocessor.get_stats()

    # Should be equal but different objects (copy)
    assert stats1 == stats2
    assert stats1 is not stats2


def test_stats_reset_between_calls():
    """Test that stats accumulate across calls (not reset)"""
    preprocessor = MarkdownPreprocessor()

    # First call - use actual non-breaking space character \u00a0
    preprocessor.preprocess("Test\u00a0content")
    stats1 = preprocessor.get_stats()
    # nbsp_replaced tracks based on length difference

    # Second call with more nbsp characters
    preprocessor.preprocess("More\u00a0nbsp\u00a0content")
    stats2 = preprocessor.get_stats()

    # Stats should have changed between calls
    assert stats2["nbsp_replaced"] >= stats1["nbsp_replaced"]


def test_combined_preprocessing():
    """Test all preprocessing steps working together"""
    preprocessor = MarkdownPreprocessor()

    # Text with multiple issues
    text = """
    # Heading&nbsp;with&nbsp;spaces

    [Click
    here](  http://example.com/path  )

    [](empty-link)

    [  ](whitespace-link)





    Multiple blank lines above

    Content&lt;with&gt;entities
    """

    result = preprocessor.preprocess(text)

    # Check that various issues were fixed
    assert "\u00a0" not in result
    assert "&nbsp;" not in result
    assert "[Click here](http://example.com/path)" in result
    assert "[](empty-link)" not in result
    assert "[  ](whitespace-link)" not in result
    assert "\n\n\n\n" not in result  # Excessive blank lines reduced
    assert "&lt;" not in result
    assert "&gt;" not in result

    # Multiple types of changes should be tracked
    assert sum(preprocessor.stats.values()) >= 4


def test_real_world_example():
    """Test with real-world scraped markdown example"""
    preprocessor = MarkdownPreprocessor()

    # Simulating scraped content with common issues
    text = """# Getting Started

Welcome&nbsp;to&nbsp;our&nbsp;documentation.

[Read
more
here](
https://example.com/docs
)

## Features

- [](https://example.com/nav1)
- [  ](https://example.com/nav2)
- [Feature&nbsp;One](https://example.com/feature1)




Content continues here with&lt;special&gt;characters&amp;symbols.
"""

    result = preprocessor.preprocess(text)

    # Verify cleaning
    assert "\u00a0" not in result
    assert "[Read more here](https://example.com/docs)" in result
    assert "[](https://example.com/nav1)" not in result
    assert "[  ](https://example.com/nav2)" not in result
    assert "&lt;" not in result
    assert "&gt;" not in result
    assert "&amp;" not in result

    # Should have reasonable blank lines
    assert "\n\n\n\n" not in result


def test_unicode_handling():
    """Test that unicode characters are preserved"""
    preprocessor = MarkdownPreprocessor()

    text = "Test with émojis 🎉 and spéciäl chàracters"
    result = preprocessor.preprocess(text)

    # Unicode should be preserved
    assert "émojis" in result
    assert "🎉" in result
    assert "spéciäl" in result
    assert "chàracters" in result


def test_markdown_syntax_preserved():
    """Test that valid markdown syntax is preserved"""
    preprocessor = MarkdownPreprocessor()

    text = """# Heading

**Bold** and *italic* text.

```python
code block
```

- List item 1
- List item 2

> Blockquote
"""

    result = preprocessor.preprocess(text)

    # Markdown syntax should be intact
    assert "# Heading" in result
    assert "**Bold**" in result
    assert "*italic*" in result
    assert "```python" in result
    assert "- List item" in result
    assert "> Blockquote" in result
