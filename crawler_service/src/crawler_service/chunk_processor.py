"""Chunk processing utilities."""

from typing import TYPE_CHECKING, Any

from .chunker import SemanticChunker
from .markdown_parser import parse_markdown

if TYPE_CHECKING:
    from .crawler import Page


def process_pages_to_chunks(
    pages: list["Page"], chunk_size: int
) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    """Convert pages to chunks with metadata tracking.

    Returns:
        (chunks, per_doc_stats) where per_doc_stats maps url -> {doc_count, chunk_count}
    """
    all_chunks = []
    per_doc = {}

    for page in pages:
        doc = parse_markdown(page.content)  # type: ignore[attr-defined]
        chunker = SemanticChunker(max_chunk_size=chunk_size)
        chunks = chunker.chunk(doc)  # type: ignore[attr-defined]

        for chunk in chunks:
            chunk["metadata"]["source_url"] = page.url
            chunk["metadata"]["url"] = page.url

        all_chunks.extend(chunks)
        per_doc[page.url] = {"doc_count": 1, "chunk_count": len(chunks)}

    return all_chunks, per_doc
