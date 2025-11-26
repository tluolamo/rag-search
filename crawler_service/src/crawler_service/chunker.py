"""
Semantic Chunker

Takes a parsed MarkdownDocument and chunks it based on:
- Document semantics (headings, sections)
- Size constraints (min/max chunk size)
- Parent context preservation

Input: MarkdownDocument (from markdown_parser)
Output: List of chunks with text + metadata
"""

import re
from typing import Any

from .markdown_parser import DocumentSection, MarkdownDocument


def _split_by_words(words: list[str], max_len: int) -> list[str]:
    """Split words into chunks respecting max_len."""
    parts: list[str] = []
    buf = ""
    for w in words:
        buf, parts = _process_word(w, buf, parts, max_len)
    if buf:
        parts.append(buf)
    return parts


def _process_word(w: str, buf: str, parts: list, max_len: int) -> tuple[str, list]:
    """Process a single word for chunking."""
    if len(w) > max_len:
        if buf:
            parts.append(buf)
        parts.extend(w[i : i + max_len] for i in range(0, len(w), max_len))
        return "", parts
    if len(buf) + (1 if buf else 0) + len(w) <= max_len:
        return f"{buf} {w}".strip() if buf else w, parts
    if buf:
        parts.append(buf)
    return w, parts


def _split_by_sentences(sentences: list[str], max_len: int) -> list[str]:
    """Split sentences into chunks respecting max_len."""
    parts: list[str] = []
    buf = ""
    for s in sentences:
        if s:
            buf, parts = _process_sentence(s, buf, parts, max_len)
    if buf:
        parts.append(buf)
    return parts


def _process_sentence(s: str, buf: str, parts: list, max_len: int) -> tuple[str, list]:
    """Process a single sentence for chunking."""
    if len(buf) + (1 if buf else 0) + len(s) <= max_len:
        return f"{buf} {s}".strip() if buf else s, parts
    if buf:
        parts.append(buf)
    if len(s) > max_len:
        parts.extend(_split_by_words(s.split(), max_len))
        return "", parts
    return s, parts


def split_text_to_max(text: str, max_len: int) -> list[str]:
    """Split text into pieces no longer than max_len, preferring sentence and word boundaries."""
    if len(text) <= max_len:
        return [text]

    # Try sentence splits first
    sentence_splits = re.split(r"(?<=[\.!?])\s+", text)
    if len(sentence_splits) > 1:
        return _split_by_sentences(sentence_splits, max_len)

    # No sentence boundaries; try word-based split
    words = text.split()
    if words:
        return _split_by_words(words, max_len)

    # No spaces at all; hard split
    return [text[i : i + max_len] for i in range(0, len(text), max_len)]


class SemanticChunker:
    """
    Chunks MarkdownDocument based on semantic structure.

    Does NOT parse markdown (that's done by MarkdownParser).
    Only handles chunking logic: size limits, merging, parent context.
    """

    def __init__(
        self,
        min_chunk_size: int = 100,
        max_chunk_size: int = 2000,
        *,
        merge_small_sections: bool = True,
    ):
        self.min_chunk_size = min_chunk_size
        self.max_chunk_size = max_chunk_size
        self.merge_small_sections = merge_small_sections

    def _create_single_chunk(
        self, content: str, section: DocumentSection, base_metadata: dict[str, Any]
    ) -> dict[str, Any]:
        """Create a single chunk from content."""
        chunk_metadata = section.to_chunk_metadata(base_metadata)
        return {"text": content, "metadata": chunk_metadata}

    def _split_into_paragraph_parts(self, content: str) -> list[str]:
        """Split content into paragraph parts, each <= max_chunk_size."""
        paragraphs = re.split(r"\n\s*\n", content)
        paragraph_parts: list[str] = []
        for para in paragraphs:
            paragraph_parts.extend(split_text_to_max(para, self.max_chunk_size))
        return paragraph_parts

    def _assemble_chunks_from_parts(
        self, paragraph_parts: list[str], section: DocumentSection, base_metadata: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Assemble chunks from paragraph parts."""
        chunks = []
        current_chunk_text: list[str] = []
        current_length = 0
        sub_position = 0

        for part in paragraph_parts:
            part_len = len(part)
            if current_length + part_len > self.max_chunk_size and current_chunk_text:
                # Flush current chunk
                chunk_text = "\n\n".join(current_chunk_text)
                chunk_metadata = section.to_chunk_metadata(base_metadata)
                chunk_metadata["sub_chunk"] = sub_position
                chunks.append({"text": chunk_text, "metadata": chunk_metadata})
                current_chunk_text = []
                current_length = 0
                sub_position += 1

            current_chunk_text.append(part)
            current_length += part_len

        # Save remaining content
        if current_chunk_text:
            chunk_text = "\n\n".join(current_chunk_text)
            chunk_metadata = section.to_chunk_metadata(base_metadata)
            chunk_metadata["sub_chunk"] = sub_position
            chunks.append({"text": chunk_text, "metadata": chunk_metadata})

        return chunks

    def chunk_section(self, section: DocumentSection, base_metadata: dict[str, Any]) -> list[dict[str, Any]]:
        """Convert a section into chunks, splitting if too large."""
        # For heading-only sections, use the heading as content
        content = section.content if section.content.strip() else (section.heading or "")

        # If section is within size limits, return as single chunk
        if len(content) <= self.max_chunk_size:
            return [self._create_single_chunk(content, section, base_metadata)]

        # Split large section and assemble chunks
        paragraph_parts = self._split_into_paragraph_parts(content)
        return self._assemble_chunks_from_parts(paragraph_parts, section, base_metadata)

    def _process_chunk_for_merging(
        self, chunk: dict[str, Any], current_merged: dict[str, Any] | None, merged: list
    ) -> dict[str, Any] | None:
        """Process a single chunk for merging. Returns updated current_merged."""
        should_merge = self._should_merge_chunk(chunk, current_merged)

        if should_merge:
            return self._merge_chunks(current_merged, chunk)
        if current_merged:
            merged.append(current_merged)
        merged.append(chunk)
        return None

    def merge_small_chunks(self, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Merge consecutive small chunks only if they share the same parent heading"""
        if not self.merge_small_sections or not chunks:
            return chunks

        merged: list[dict[str, Any]] = []
        current_merged = None

        for chunk in chunks:
            current_merged = self._process_chunk_for_merging(chunk, current_merged, merged)

        if current_merged:
            merged.append(current_merged)

        return merged

    def _should_merge_chunk(self, chunk: dict[str, Any], current_merged: dict[str, Any] | None) -> bool:
        """Check if chunk should be merged with current_merged."""
        chunk_size = len(chunk["text"])
        if chunk_size >= self.min_chunk_size:
            return False

        if current_merged is None:
            return True

        chunk_meta = chunk.get("metadata", {})
        current_meta = current_merged.get("metadata", {})
        return self._are_siblings(chunk_meta, current_meta)

    def _are_siblings(self, chunk_meta: dict, current_meta: dict) -> bool:
        """Check if two chunks are siblings (same parent)."""
        chunk_level = chunk_meta.get("heading_level", 0)
        current_level = current_meta.get("heading_level", 0)
        if chunk_level != current_level:
            return False

        chunk_path = chunk_meta.get("heading_path", "")
        current_path = current_meta.get("heading_path", "")
        chunk_parent = " > ".join(chunk_path.split(" > ")[:-1]) if " > " in chunk_path else ""
        current_parent = " > ".join(current_path.split(" > ")[:-1]) if " > " in current_path else ""
        return chunk_parent == current_parent

    def _merge_chunks(self, current_merged: dict[str, Any] | None, chunk: dict[str, Any]) -> dict[str, Any]:
        """Merge chunk into current_merged."""
        if current_merged is None:
            return chunk.copy()

        current_merged["text"] += "\n\n" + chunk["text"]
        current_merged["metadata"]["merged_with"] = current_merged["metadata"].get("merged_with", 0) + 1
        return current_merged

    def chunk_document(
        self, doc: MarkdownDocument, base_metadata: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """
        Main entry point: chunk a MarkdownDocument.

        Includes parent section content for better context.
        """
        if base_metadata is None:
            base_metadata = {}

        sections_by_path = {section.get_heading_path(): section for section in doc.sections}
        all_chunks = self._chunk_sections_with_context(doc.sections, sections_by_path, base_metadata)
        all_chunks = self.merge_small_chunks(all_chunks)

        for i, chunk in enumerate(all_chunks):
            chunk["metadata"]["chunk_index"] = i

        return all_chunks

    def _chunk_sections_with_context(
        self, sections: list, sections_by_path: dict, base_metadata: dict
    ) -> list[dict[str, Any]]:
        """Convert sections to chunks with parent context."""
        all_chunks = []
        for section in sections:
            section_chunks = self.chunk_section(section, base_metadata)
            if section.parent_headings:
                parent_context = self._build_parent_context(section, sections_by_path)
                if parent_context:
                    for chunk in section_chunks:
                        chunk["text"] = parent_context + "\n\n" + chunk["text"]
            all_chunks.extend(section_chunks)
        return all_chunks

    def _build_parent_context(self, section, sections_by_path: dict) -> str:
        """Build parent context from parent sections."""
        parent_content_parts = []
        for i in range(len(section.parent_headings)):
            parent_path = " > ".join(section.parent_headings[: i + 1])
            parent_section = sections_by_path.get(parent_path)
            if parent_section and parent_section.content:
                parent_content_parts.append(parent_section.content)
        return "\n\n".join(parent_content_parts)


def get_semantic_chunker(config: dict[str, Any] | None = None) -> SemanticChunker:
    """Factory function to create semantic chunker with config"""
    if config is None:
        config = {}
    return SemanticChunker(
        min_chunk_size=config.get("min_chunk_size", 100),
        max_chunk_size=config.get("max_chunk_size", 2000),
        merge_small_sections=config.get("merge_small_sections", True),
    )
