"""
HTML to Markdown Parser

Converts HTML documents to clean markdown format using markdownify.
This module handles ONLY the conversion, not crawling or further processing.
"""

from bs4 import BeautifulSoup
from markdownify import markdownify


def html_to_markdown(html: str) -> tuple[str, str | None]:
    """Convert HTML to clean markdown using markdownify.

    Args:
        html: Raw HTML content

    Returns:
        Tuple of (markdown_text, title)
        - markdown_text: Converted markdown content
        - title: Extracted page title (from <title> tag) or None
    """
    soup = BeautifulSoup(html, "html.parser")

    # Extract title
    title = None
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    # Convert HTML to markdown using markdownify
    markdown = markdownify(
        html,
        heading_style="ATX",  # Use # style headings
        bullets="-",  # Use - for unordered lists
        strip=["script", "style", "nav", "header", "footer", "aside"],  # Remove noise
        default_title=False,  # Don't add title as heading
        escape_asterisks=False,  # Keep markdown emphasis
        escape_underscores=False,
    ).strip()

    # Fallback if markdownify produces empty output
    if not markdown:
        markdown = soup.get_text(" ", strip=True) or ""

    return markdown, title
