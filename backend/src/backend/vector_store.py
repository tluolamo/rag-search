"""
Vector Store Service

Centralized Chroma client construction and common helpers.
Enforces HTTP-only usage of a shared Chroma server (no local persistence).
"""

from __future__ import annotations

from functools import lru_cache

import chromadb

from .config import get_settings


@lru_cache
def get_chroma_client():
    """Return a shared Chroma client instance using HTTP-only configuration.

    Raises:
        RuntimeError: if CHROMA_SERVER_HOST is not configured.
    """
    settings = get_settings()

    return chromadb.HttpClient(host=settings.CHROMA_SERVER_HOST, port=settings.CHROMA_SERVER_HTTP_PORT)


def collection_name_for_agent(agent_id: str) -> str:
    return f"agent_{agent_id}"


def get_collection(name: str):
    client = get_chroma_client()
    return client.get_collection(name=name)


def count_collection(name: str) -> int:
    coll = get_collection(name)
    return coll.count()


def get_unique_source_urls(name: str) -> int:
    """Get count of unique source URLs from collection metadata."""
    try:
        coll = get_collection(name)
        result = coll.get(include=["metadatas"])  # type: ignore[call-arg]
        metadatas = result.get("metadatas", [])
        flat_meta = _flatten_metadatas(metadatas)
        unique_urls = _extract_unique_urls(flat_meta)
        return len(unique_urls)
    except Exception:
        return 0


def _flatten_metadatas(metadatas: list) -> list:
    """Flatten possibly nested metadata lists."""
    flat_meta = []
    for item in metadatas:
        if isinstance(item, list):
            flat_meta.extend(item)
        else:
            flat_meta.append(item)
    return flat_meta


def _extract_unique_urls(flat_meta: list) -> set:
    """Extract unique URLs from flattened metadata."""
    unique_urls = set()
    for md in flat_meta:
        if isinstance(md, dict):
            url = md.get("source_url") or md.get("source") or md.get("url")
            if isinstance(url, str) and url:
                unique_urls.add(url)
    return unique_urls


def delete_collection(name: str) -> None:
    client = get_chroma_client()
    client.delete_collection(name=name)


__all__ = [
    "collection_name_for_agent",
    "count_collection",
    "delete_collection",
    "get_chroma_client",
    "get_collection",
    "get_unique_source_urls",
]
