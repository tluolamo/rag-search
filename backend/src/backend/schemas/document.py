"""
Document Schemas

Pydantic models for document upload and management.
"""

from typing import Any

from pydantic import Field

from .base import CustomBaseModel


class DocumentUpload(CustomBaseModel):
    """
    Schema for document upload requests.

    Used when uploading documents directly to an agent (alternative to URL crawling).
    """

    documents: list[dict[str, Any]] = Field(
        ...,
        description="List of documents to upload, each with content and metadata",
        examples=[
            [
                {
                    "content": "This is the document content",
                    "metadata": {"title": "Example Doc", "source": "manual"},
                }
            ]
        ],
    )
