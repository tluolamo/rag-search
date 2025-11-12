"""
Agent Schemas

Pydantic models for agent creation, updates, and responses.
"""

from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import ConfigDict, Field, field_validator

from .base import CustomBaseModel


class InvalidURLSchemeError(ValueError):
    """Raised when URL has invalid scheme (not http/https)."""

    def __init__(self):
        super().__init__("Only http and https URLs are allowed")


class InvalidURLFormatError(ValueError):
    """Raised when URL is missing required components."""

    def __init__(self):
        super().__init__("URL must include a hostname (e.g., http://example.com)")


class AgentCreate(CustomBaseModel):
    """
    Schema for creating a new agent.

    Used when POST /api/v1/agents is called to create a new documentation agent.
    """

    # Only fields provided by the frontend are accepted (reject unknown fields)
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Display name for the agent",
        examples=["Product Documentation", "API Reference"],
    )
    description: str | None = Field(
        None,
        max_length=500,
        description="Optional description of the agent's purpose",
        examples=["Agent for answering questions about our API"],
    )
    source_url: str = Field(
        ...,
        description="URL to crawl and index for this agent",
        examples=["https://docs.example.com", "https://api.example.com/docs"],
    )

    @field_validator("source_url")
    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        """
        Ensure only http/https URLs are accepted.

        Security: Prevent file://, ftp://, and other schemes that could
        be exploited for SSRF or local file access.
        """
        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https"):
            raise InvalidURLSchemeError
        if not parsed.netloc:
            raise InvalidURLFormatError
        return v


class AgentUpdate(CustomBaseModel):
    """
    Schema for updating an agent.

    All fields are optional - only provided fields will be updated.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    config: dict[str, Any] | None = Field(None, description="Optional configuration overrides")


class AgentResponse(CustomBaseModel):
    """
    Schema for agent API responses.

    Returned when agents are created, retrieved, or updated.
    """

    id: str = Field(..., description="Unique agent identifier")
    name: str = Field(..., description="Agent display name")
    description: str | None = Field(None, description="Agent description")
    source_url: str = Field(..., description="Source URL being indexed")
    config: dict[str, Any] | None = Field(None, description="Agent configuration settings")
    created_at: datetime = Field(..., description="When the agent was created")
    updated_at: datetime = Field(..., description="When the agent was last updated")
