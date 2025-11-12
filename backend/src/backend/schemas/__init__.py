"""
Pydantic Schemas

All API request/response schemas for the RAG system.
Organized by domain for better maintainability.
"""

from .agent import AgentCreate, AgentResponse, AgentUpdate
from .base import CustomBaseModel
from .chat import ChatRequest, ChatResponse
from .document import DocumentUpload

__all__ = [
    # Agent schemas
    "AgentCreate",
    "AgentResponse",
    "AgentUpdate",
    # Chat schemas
    "ChatRequest",
    "ChatResponse",
    # Base
    "CustomBaseModel",
    # Document schemas
    "DocumentUpload",
]
