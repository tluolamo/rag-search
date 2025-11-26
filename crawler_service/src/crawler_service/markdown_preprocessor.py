"""
Markdown Preprocessor

Cleans and normalizes markdown text before semantic chunking.
Fixes issues found in scraped HTML-to-markdown conversions.
"""

import html
import re
from typing import Any

from rag_utils import get_logger

logger = get_logger(__name__)


class MarkdownPreprocessor:
    """
    Preprocesses markdown text to fix common formatting issues.

    Fixes:
    - Newlines within link text and URLs
    - Non-breaking spaces
    - HTML entities
    - Empty link text
    - Excessive blank lines
    - Orphaned link brackets
    """

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.stats = {
            "newlines_in_links": 0,
            "nbsp_replaced": 0,
            "html_entities_decoded": 0,
            "empty_links_removed": 0,
            "orphaned_brackets_fixed": 0,
            "blank_lines_normalized": 0,
        }

    def preprocess(self, text: str) -> str:
        """
        Apply all preprocessing steps to markdown text.

        Args:
            text: Raw markdown text

        Returns:
            Cleaned markdown text
        """
        if not text or not text.strip():
            return text

        # Reset stats
        self.stats = dict.fromkeys(self.stats, 0)

        # Apply fixes in order
        text = self._replace_non_breaking_spaces(text)
        text = self._decode_html_entities(text)
        text = self._fix_newlines_in_links(text)
        text = self._remove_empty_links(text)
        text = self._normalize_blank_lines(text)

        # Log stats if any changes made
        total_changes = sum(self.stats.values())
        if total_changes > 0:
            logger.debug(f"[PREPROCESS] Applied {total_changes} fixes: {self.stats}")

        return text

    def _replace_non_breaking_spaces(self, text: str) -> str:
        """Replace non-breaking spaces with regular spaces"""
        original = text
        text = text.replace("\u00a0", " ")
        self.stats["nbsp_replaced"] = len(original) - len(text.replace(" ", ""))
        return text

    def _decode_html_entities(self, text: str) -> str:
        """Decode HTML entities like &nbsp;, &amp;, etc."""
        # Common HTML entities in markdown
        entities = {
            "&nbsp;": " ",
            "&amp;": "&",
            "&lt;": "<",
            "&gt;": ">",
            "&quot;": '"',
            "&apos;": "'",
        }

        for entity, char in entities.items():
            if entity in text:
                count = text.count(entity)
                text = text.replace(entity, char)
                self.stats["html_entities_decoded"] += count

        # Decode any remaining numeric entities (&#x...; or &#...;)
        try:
            decoded = html.unescape(text)
            if decoded != text:
                self.stats["html_entities_decoded"] += len(text) - len(decoded)
                text = decoded
        except Exception as e:
            logger.warning(f"[PREPROCESS] Failed to decode HTML entities: {e}")

        return text

    def _fix_newlines_in_links(self, text: str) -> str:
        """
        Remove newlines from within link text and URLs.

        Fixes patterns like:
        - [\\n  text\\n  ](url)  →  [text](url)
        - [text](\\n  url\\n  )  →  [text](url)
        """

        # Fix newlines in link text: [<newlines>text<newlines>](url)
        def fix_link_text(match):
            self.stats["newlines_in_links"] += 1
            link_text = match.group(1)
            url = match.group(2)

            # Collapse all whitespace (including newlines) to single space
            clean_text = " ".join(link_text.split())
            return f"[{clean_text}]({url})"

        # Pattern: [anything-with-newlines](url)
        text = re.sub(r"\[([^\]]*\n[^\]]*)\]\(([^\)]+)\)", fix_link_text, text, flags=re.MULTILINE)

        # Fix newlines in URLs: [text](<newlines>url<newlines>)
        def fix_url(match):
            link_text = match.group(1)
            url = match.group(2)

            # Remove all whitespace from URL
            clean_url = "".join(url.split())
            return f"[{link_text}]({clean_url})"

        # Pattern: [text](<whitespace>url<whitespace>)
        return re.sub(r"\[([^\]]+)\]\(\s*([^\)]+?)\s*\)", fix_url, text)

    def _remove_empty_links(self, text: str) -> str:
        """
        Remove links with empty or whitespace-only text: [](url) or [  ](url) → (deleted)

        These are usually navigation elements with no semantic value.
        """
        original_count = text.count("[](") + len(re.findall(r"\[\s+\]\([^\)]*\)", text))

        # Remove empty links entirely
        text = re.sub(r"\[\]\([^\)]*\)", "", text)

        # Remove whitespace-only links
        text = re.sub(r"\[\s+\]\([^\)]*\)", "", text)

        self.stats["empty_links_removed"] = original_count
        return text

    def _normalize_blank_lines(self, text: str) -> str:
        """Reduce excessive blank lines to max 2 consecutive newlines"""
        original_len = len(text)

        # Replace 3+ newlines with exactly 2 newlines
        text = re.sub(r"\n{3,}", "\n\n", text)

        if len(text) < original_len:
            self.stats["blank_lines_normalized"] = 1

        return text

    def get_stats(self) -> dict[str, int]:
        """Get preprocessing statistics"""
        return self.stats.copy()


def get_preprocessor(config: dict[str, Any] | None = None) -> MarkdownPreprocessor:
    """Factory function to create preprocessor with config"""
    return MarkdownPreprocessor(config)
