import pytest

from crawler_service.chunker import SemanticChunker
from crawler_service.markdown_parser import parse_markdown

# Example markdown documents for edge cases
docs = [
    # Empty document
    ("", []),
    # Only headings
    (
        "# Heading 1\n## Heading 2\n### Heading 3",
        ["Heading 1", "Heading 2", "Heading 3"],
    ),
    # No headings, just text
    (
        "This is a paragraph.\nAnother paragraph.",
        ["This is a paragraph.", "Another paragraph."],
    ),
    # Mixed headings and text
    (
        "# H1\nText under H1.\n## H2\nText under H2.",
        ["Text under H1.", "Text under H2."],
    ),
    # Large section exceeding max_chunk_size
    ("# Large\n" + "A" * 3000, ["A" * 2400, "A" * 600]),
    # Section smaller than min_chunk_size
    ("# Small\nShort text.", ["Short text."]),
    # Headings with no content
    ("# H1\n## H2\n", ["H1", "H2"]),
    # Multiple consecutive headings
    ("# H1\n## H2\n### H3\nText.", ["Text."]),
    # Markdown with code blocks
    ("# Code\n```python\nprint('hi')\n```", ["print('hi')"]),
    # Non-markdown input
    ("Just plain text without markdown.", ["Just plain text without markdown."]),
]


def test_chunker_edge_cases():
    chunker = SemanticChunker(min_chunk_size=50, max_chunk_size=2400)
    for doc, expected_chunks in docs:
        markdown_doc = parse_markdown(doc)
        chunks = chunker.chunk_document(markdown_doc, base_metadata={})
        chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunks]
        _verify_chunks(chunk_texts, expected_chunks)


def _verify_chunks(chunk_texts: list, expected_chunks: list):
    """Verify chunk texts match expected chunks."""
    if not expected_chunks:
        assert all(t.strip() == "" for t in chunk_texts) or len(chunk_texts) == 0
        return
    if all(e.startswith("Heading") for e in expected_chunks):
        _verify_heading_chunks(chunk_texts, expected_chunks)
    elif any(len(e) > 2400 for e in expected_chunks):
        _verify_large_chunks(chunk_texts, expected_chunks)
    else:
        _verify_text_chunks(chunk_texts, expected_chunks)


def _verify_heading_chunks(chunk_texts: list, expected_chunks: list):
    """Verify heading-only chunks."""
    assert len(chunk_texts) == len(expected_chunks)
    for expected in expected_chunks:
        assert any(expected in t for t in chunk_texts), f"Expected '{expected}' in chunks: {chunk_texts}"


def _verify_large_chunks(chunk_texts: list, expected_chunks: list):
    """Verify large chunks by total length."""
    assert sum(len(t) for t in chunk_texts) >= sum(len(e) for e in expected_chunks)


def _verify_text_chunks(chunk_texts: list, expected_chunks: list):
    """Verify text chunks contain expected content."""
    for expected in expected_chunks:
        assert any(expected in t for t in chunk_texts), f"Expected '{expected}' in chunks: {chunk_texts}"


# Additional edge case: headings with special characters
def test_headings_with_special_chars():
    chunker = SemanticChunker()
    doc = "# Heading!@#\nText under heading.\n## Another *Heading*\nMore text."
    markdown_doc = parse_markdown(doc)
    chunks = chunker.chunk_document(markdown_doc, base_metadata={})
    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunks]
    assert "Text under heading." in chunk_texts[0]
    assert "More text." in chunk_texts[1]


# Edge case: deeply nested headings
def test_deeply_nested_headings():
    chunker = SemanticChunker()
    doc = "# H1\n## H2\n### H3\n#### H4\nText."
    markdown_doc = parse_markdown(doc)
    chunks = chunker.chunk_document(markdown_doc, base_metadata={})
    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunks]
    assert "Text." in chunk_texts[-1]


# Edge case: chunk size boundaries
def test_chunk_size_boundaries():
    chunker = SemanticChunker(min_chunk_size=10, max_chunk_size=20)
    doc = "# H1\n" + "A" * 50
    markdown_doc = parse_markdown(doc)
    chunks = chunker.chunk_document(markdown_doc, base_metadata={})
    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunks]
    # Should not produce any chunk larger than max_chunk_size
    assert all(len(t) <= 20 for t in chunk_texts), f"Chunk(s) exceed max_chunk_size: {[len(t) for t in chunk_texts]}"


if __name__ == "__main__":
    pytest.main()
