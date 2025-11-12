"""
Chat Schemas

Pydantic models for chat requests and responses.
"""

from typing import Any

from pydantic import ConfigDict, Field

from .base import CustomBaseModel


class ChatRequest(CustomBaseModel):
    """
    Schema for chat requests.

    Used when POST /api/v1/agents/{agent_id}/chat is called.
    No runtime overrides allowed - all configuration is on the agent.
    """

    # Reject unknown fields for security
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    message: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="User's question or message",
        examples=["How do I authenticate?", "What are the rate limits?"],
    )
    conversation_id: str | None = Field(
        None,
        description="Optional conversation ID to continue existing conversation",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )
    stream: bool = Field(
        default=False,
        description="Whether to stream the response (not yet implemented)",
    )


class ChatResponse(CustomBaseModel):
    """
    Schema for chat responses.

    Returned when a chat message is processed successfully.
    """

    success: bool = Field(..., description="Whether the chat request was successful")
    data: dict[str, Any] = Field(
        ...,
        description="Chat response data including answer, confidence, conversation_id",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata like processing time, model used",
    )
