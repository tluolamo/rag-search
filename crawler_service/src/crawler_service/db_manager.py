"""
Database Manager for RAG - Functional API

Handles embedding generation and ChromaDB storage.
Accepts pre-chunked documents (chunks already have text + metadata).

Clean separation: This module ONLY does embedding + storage, not chunking/parsing.
"""

from __future__ import annotations

import uuid
from typing import Any

import chromadb
from sentence_transformers import SentenceTransformer

from rag_utils import get_logger

from .config import CrawlerSettings, get_settings

logger = get_logger(__name__)


class ChromaHostNotConfiguredError(RuntimeError):
    """Raised when CHROMA_SERVER_HOST is not configured."""

    def __init__(self):
        super().__init__("CHROMA_SERVER_HOST is required when no host override is provided.")


def create_db_context(
    agent_id: str,
    host: str | None = None,
    port: int | None = None,
    embedding_model: str | None = None,
    settings: CrawlerSettings | None = None,
) -> dict[str, Any]:
    """Create and initialize a database context for an agent.

    Args:
        agent_id: Agent identifier
        host: Optional Chroma host override
        port: Optional Chroma port override
        embedding_model: Optional embedding model name override
        settings: Optional crawler settings object

    Returns:
        Context dictionary containing:
        - agent_id: Agent identifier
        - collection_name: Chroma collection name
        - embedding_model: SentenceTransformer instance
        - chroma_client: ChromaDB HttpClient
        - collection: ChromaDB collection

    Raises:
        ChromaHostNotConfiguredError: When CHROMA_SERVER_HOST is not configured
    """
    # Resolve settings
    s = settings or get_settings()

    # Load embedding model
    model_name = embedding_model or s.EMBEDDING_MODEL
    logger.info(f"[DBManager] Loading embedding model: {model_name}")
    emb_model = SentenceTransformer(model_name)

    # Resolve Chroma target
    target_host = host or s.CHROMA_SERVER_HOST
    target_port = port or s.CHROMA_SERVER_HTTP_PORT

    if not target_host:
        raise ChromaHostNotConfiguredError

    logger.info(f"[DBManager] Connecting to Chroma at {target_host}:{target_port}")
    chroma_client = chromadb.HttpClient(host=target_host, port=target_port)

    # Get or create collection
    collection_name = f"agent_{agent_id}"
    try:
        collection = chroma_client.get_collection(collection_name)
    except Exception:
        collection = chroma_client.create_collection(name=collection_name, metadata={"agent_id": agent_id})

    return {
        "agent_id": agent_id,
        "collection_name": collection_name,
        "embedding_model": emb_model,
        "chroma_client": chroma_client,
        "collection": collection,
    }


def embed(context: dict[str, Any], text: str) -> list[float]:
    """Generate embedding vector for text.

    Args:
        context: Database context from create_db_context()
        text: Text to embed

    Returns:
        Embedding vector as list of floats
    """
    emb_model = context["embedding_model"]
    v = emb_model.encode(text, convert_to_numpy=True, show_progress_bar=False)
    return v.tolist()


def _store_single_chunk(context: dict[str, Any], chunk: dict[str, Any], index: int) -> bool:
    """Store a single chunk in the collection. Returns True if successful."""
    try:
        agent_id = context["agent_id"]
        collection = context["collection"]
        text = chunk["text"]
        meta = chunk["metadata"]
        emb = embed(context, text)
        collection.add(
            embeddings=[emb],
            documents=[text],
            metadatas=[meta],
            ids=[f"{agent_id}_chunk_{index}_{uuid.uuid4().hex[:8]}"],
        )
    except Exception as e:
        logger.warning(f"[DBManager] Failed to store chunk {index}: {e}")
        return False
    else:
        return True


def _log_chunk_progress(agent_id: str, current: int, total: int, stored: int):
    """Log chunk processing progress."""
    if total > 0 and current == 0:
        logger.info(f"[DBManager] Processing {total} chunks for agent {agent_id}")
    if (current + 1) % 200 == 0:
        logger.info(f"[DBManager] Progress: {current + 1}/{total} chunks processed")
    if current == total - 1 and total > 0:
        logger.info(f"[DBManager] Complete: {stored}/{total} chunks stored successfully")


async def add_chunks(context: dict[str, Any], chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Add pre-chunked documents to vector DB.

    Args:
        context: Database context from create_db_context()
        chunks: List of dicts with 'text' and 'metadata' keys
               Metadata should include source_url, chunk_index, heading info, etc.

    Returns:
        Dict with total_chunks and stored_chunks counts
    """
    agent_id = context["agent_id"]
    total_chunks = len(chunks)
    stored = 0

    for i, ch in enumerate(chunks):
        _log_chunk_progress(agent_id, i, total_chunks, stored)
        if _store_single_chunk(context, ch, i):
            stored += 1

    _log_chunk_progress(agent_id, total_chunks - 1, total_chunks, stored)
    return {"total_chunks": total_chunks, "stored_chunks": stored}


def get_collection_stats(context: dict[str, Any]) -> dict[str, Any]:
    """Get statistics about the collection.

    Args:
        context: Database context from create_db_context()

    Returns:
        Dict with agent_id, total_chunks, and optionally error
    """
    agent_id = context["agent_id"]
    collection = context["collection"]

    try:
        count = collection.count()
    except Exception as e:
        logger.exception("[DBManager] Failed to get stats")
        return {"agent_id": agent_id, "total_chunks": 0, "error": str(e)}
    else:
        return {"agent_id": agent_id, "total_chunks": count}
