"""
Markdown Parser

Handles markdown preprocessing and AST parsing:
1. Preprocesses markdown (fix links, nbsp, HTML entities, etc.)
2. Parses with mistletoe to create structured MarkdownDocument

Output: MarkdownDocument with hierarchical sections
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from mistletoe import Document
from mistletoe.block_token import Heading, ListItem, Paragraph
from mistletoe.block_token import List as MistletoeList
from mistletoe.span_token import Image, Link

from .markdown_preprocessor import get_preprocessor


class HeadingLevel(Enum):
    """Markdown heading levels"""

    H1 = 1
    H2 = 2
    H3 = 3
    H4 = 4
    H5 = 5
    H6 = 6


@dataclass
class DocumentSection:
    """Represents a section of a document with hierarchical context"""

    content: str
    heading: str | None = None
    level: HeadingLevel | None = None
    parent_headings: list[str] = field(default_factory=list)
    position: int = 0

    def get_heading_path(self) -> str:
        """Get full heading path (H1 > H2 > H3)"""
        if self.heading and (not self.parent_headings or self.heading != self.parent_headings[-1]):
            path = [*list(self.parent_headings), self.heading]
        else:
            path = list(self.parent_headings)
        return " > ".join(path)

    def to_chunk_metadata(self, base_metadata: dict[str, Any]) -> dict[str, Any]:
        metadata = base_metadata.copy()
        metadata.update(
            {
                "heading": self.heading or "",
                "heading_level": self.level.value if self.level else 0,
                "heading_path": self.get_heading_path(),
                "section_position": self.position,
            }
        )
        for i, parent in enumerate(self.parent_headings):
            metadata[f"parent_h{i + 1}"] = parent
        return metadata


@dataclass
class MarkdownDocument:
    """Parsed markdown document with hierarchical structure"""

    sections: list[DocumentSection]
    metadata: dict[str, Any] = field(default_factory=dict)

    def get_section_count(self) -> int:
        return len(self.sections)

    def get_heading_hierarchy(self) -> dict[str, Any]:
        hierarchy = {}
        for section in self.sections:
            if section.heading:
                path = section.get_heading_path()
                hierarchy[path] = {
                    "level": section.level.value if section.level else 0,
                    "content_length": len(section.content),
                }
        return hierarchy


def _extract_heading_text(token) -> str:
    """Extract text from heading token."""
    heading_text = "".join(extract_plain_text(child) for child in token.children)
    return heading_text + "\n"


def _extract_list_text(token) -> str:
    """Extract text from list token."""
    return "\n".join(extract_plain_text(child) for child in token.children) + "\n"


def _extract_list_item_text(token) -> str:
    """Extract text from list item token."""
    return " ".join(extract_plain_text(child) for child in token.children)


def _extract_paragraph_text(token) -> str:
    """Extract text from paragraph token."""
    return "".join(extract_plain_text(child) for child in token.children) + "\n"


def _extract_link_text(token) -> str:
    """Extract text from link token."""
    if hasattr(token, "children") and token.children:
        return "".join(extract_plain_text(child) for child in token.children)
    return ""


def _extract_generic_text(token) -> str:
    """Extract text from generic token."""
    if hasattr(token, "children") and token.children is not None:
        return "".join(extract_plain_text(child) for child in token.children)
    if hasattr(token, "content"):
        return token.content
    return str(token) if token else ""


_TOKEN_EXTRACTORS = {
    Image: lambda _: "",
    Heading: _extract_heading_text,
    MistletoeList: _extract_list_text,
    ListItem: _extract_list_item_text,
    Paragraph: _extract_paragraph_text,
    Link: _extract_link_text,
}


def extract_plain_text(token) -> str:
    """Extract plain text from AST token, preserving structure and skipping images."""
    for token_type, extractor in _TOKEN_EXTRACTORS.items():
        if isinstance(token, token_type):
            return extractor(token)
    return _extract_generic_text(token)


def _save_section(state: dict) -> None:
    """Save current section if it has content or is a heading-only section."""
    content_text = "\n\n".join(state["current_content"]).strip()
    if content_text or state["current_heading"]:
        parent_headings = [h[1] for h in state["heading_stack"][:-1]]
        section = DocumentSection(
            content=content_text if content_text else "",
            heading=state["current_heading"],
            level=state["current_level"],
            parent_headings=parent_headings.copy(),
            position=state["position"],
        )
        state["sections"].append(section)
        state["position"] += 1
    state["current_content"].clear()


def _process_heading(child, state: dict) -> None:
    """Process a heading token and update state."""
    _save_section(state)
    level_num = child.level
    heading_text = extract_plain_text(child).strip()
    while state["heading_stack"] and state["heading_stack"][-1][0] >= level_num:
        state["heading_stack"].pop()
    state["heading_stack"].append((level_num, heading_text))
    state["current_heading"] = heading_text
    state["current_level"] = HeadingLevel(level_num)


def _process_content(child, state: dict) -> None:
    """Process a content token and update state."""
    content = extract_plain_text(child)
    if content and content.strip():
        state["current_content"].append(content.strip())


def parse_markdown(text: str) -> MarkdownDocument:
    """
    Parse markdown text into structured document.

    Pipeline:
    1. Preprocess: Fix links, nbsp, HTML entities, blank lines
    2. Parse: Create AST with mistletoe, extract hierarchical sections

    Args:
        text: Raw markdown text

    Returns:
        MarkdownDocument with hierarchical sections
    """
    preprocessor = get_preprocessor()
    text = preprocessor.preprocess(text)

    sections: list[DocumentSection] = []
    doc = Document(text)

    state = {
        "heading_stack": [],
        "current_heading": None,
        "current_level": None,
        "current_content": [],
        "position": 0,
        "sections": sections,
    }

    for child in doc.children or []:
        if isinstance(child, Heading):
            _process_heading(child, state)
        else:
            _process_content(child, state)

    _save_section(state)
    return MarkdownDocument(sections=sections)
