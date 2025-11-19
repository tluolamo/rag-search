"""
Query Engine Module

Modular RAG pipeline with:
- engine.py: Main QueryEngine orchestrator
- retriever.py: Document retrieval strategies
        (text-only mode; no asset handling)
- generator.py: LLM response generation
- history_manager.py: Conversation history management
- input_validator.py: Security and input normalization
"""

from .engine import QueryEngine, get_chroma, get_http_client
from .llm_helpers import normalize_model_name

__all__ = ["QueryEngine", "get_chroma", "get_http_client", "normalize_model_name"]
